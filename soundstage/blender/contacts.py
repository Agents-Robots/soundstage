"""Sounds with mode "contact": when their body touches something in the shot, where and how fast.

``Contacts`` measures over the samples of a bake how far the body of each such sound (bodies.py) is from
what it can touch, and how fast it comes closer: from the surface below it, found with rays from nine
places over its extent, or from the surface that ``contact_with`` names. landings.py turns that into times
and speeds, which make the sound a one-shot with a level per frame. The engine never sees the mode.

Runs inside Blender (bpy, Blender's numpy). Model and choices: research/models/contacts.md.
"""

from __future__ import annotations

from collections import Counter

import bpy
import numpy as np
from mathutils import Matrix, Vector

from soundstage.blender import emitters, occlusion, util, viewport
from soundstage.blender.bodies import SURFACES, Body, parts_of
from soundstage.blender.landings import Tipping, of_body
from soundstage.blender.tracks import Shot
from soundstage.presets import did_you_mean

CELLS = 3
"""The body's extent is divided into this many by this many cells, each with a ray of its own."""
NEAR = 0.1
"""A gap of this share of the body's size counts as touching: animated feet rarely meet the ground exactly,"""
NEAR_M = 0.1
"""but of no more than this."""
POINT_NEAR = 0.25
"""A point has no surface: it touches where it is lowest, within this share of the way it moves up and down,"""
POINT_FAR_M = 0.3
"""provided that this is no further from the ground, or no more than the length of the bone."""
MARGIN_M = 1.0
"""What is this close to a body's way, seen from above, may be below it."""
FEW = 32
"""A body with no more points than this is measured from each of them."""
STEPS = 8
"""From a point of one surface to the closest of the other and back, this many times."""


Measured = tuple[np.ndarray, np.ndarray, np.ndarray, list[str | None]]
"""Gaps, closing speeds, how far tipped, and names of what is there, per part of a body."""


def _numpy(matrix: Matrix) -> np.ndarray:
    return np.array(matrix)


class Below:
    """The surface below a body."""

    def __init__(self, scene, body: Body):
        self.scene, self.body = scene, body
        self.solid: dict[str, bool] = {}
        self.points: np.ndarray | None = None  # at the last sample
        self.under: dict[str, Matrix] = {}  # objects that were below it then, and where they were
        # a foot lands as a whole, heel and toe
        self.tipping = Tipping() if body.parts and all(part.bones is None for part in body.parts) else None

    def measure(self, places: emitters.Places, dt: float) -> Measured:
        """Per cell the gap (scene units, ``inf`` where nothing is below), the speed at which it closed since
        the last sample ``dt`` seconds ago (scene units per second), how high its lowest point was
        (``Tipping``), and the name of what is below."""
        points, before = self.body.points(places), self.points
        lo, extent = points.min(axis=0), np.ptp(points, axis=0)
        cell = np.zeros(len(points), dtype=int)
        if len(points) > 2:
            place = np.minimum((points[:, :2] - lo[:2]) / np.maximum(extent[:2], 1e-9) * CELLS, CELLS - 1).astype(int)
            cell = place[:, 0] * CELLS + place[:, 1]
        moved = 0.0 if before is None else float(np.linalg.norm(points.mean(axis=0) - before.mean(axis=0)))
        least = NEAR_M / self.scene.unit_settings.scale_length
        if self.body.parts:
            least = min(least, float(extent.max()) / 2)
        gaps, closing, tipped = np.full(CELLS * CELLS, np.inf), np.zeros(CELLS * CELLS), np.zeros(CELLS * CELLS)
        names: list[str | None] = [None] * (CELLS * CELLS)
        under: dict[str, Matrix] = {}
        order = np.lexsort((points[:, 2], cell))  # cell by cell, the lowest point first
        first = np.nonzero(np.diff(cell[order], prepend=-1))[0]
        cells, lowest = cell[order[first]], order[first]
        tall = points[order[np.append(first[1:], len(order)) - 1], 2] - points[lowest, 2]
        came: dict[tuple, np.ndarray] = {}  # per normal: how far the body came along it, in every cell
        up = np.array([0.0, 0.0, 1.0])  # the normal under the lowest cell
        for i, c in enumerate(cells):
            above = max(float(tall[i]), 1.5 * moved, least, 1e-4)
            hit = self._cast(places.depsgraph, points[lowest[i]], above)
            if hit is None:
                continue
            at, normal, obj, matrix = hit
            gaps[c], names[c] = float((points[lowest[i]] - at) @ normal), obj.name
            if gaps[c] <= gaps.min():
                up = normal
            rise = self._rise(places.depsgraph, obj, matrix, at, normal, under)
            if before is not None:
                if (key := tuple(normal)) not in came:
                    came[key] = self._came(before, points, order, first, normal)
                closing[c] = (came[key][i] + rise) / dt
        if self.tipping is not None:
            tipped[cells] = self.tipping.step(points, up)[lowest]
        self.points, self.under = points, under
        return gaps, closing, tipped, names

    @staticmethod
    def _came(before: np.ndarray, points: np.ndarray, order: np.ndarray, first: np.ndarray, normal: np.ndarray
              ) -> np.ndarray:
        """How far the body came down along ``normal`` since the last sample, per cell: a run of ``order``."""
        now = np.minimum.reduceat((points @ normal)[order], first)
        if len(before) != len(points):  # they cannot be told apart
            return np.full(len(first), (before @ normal).min() - now.min())
        return np.minimum.reduceat((before @ normal)[order], first) - now

    def _cast(self, depsgraph, point: np.ndarray, above: float) -> tuple | None:
        """Where a ray down from ``above`` a point meets something solid that is not of the body: the place,
        the normal upwards, the object and its matrix."""
        down, origin, passed = Vector((0.0, 0.0, -1.0)), Vector(point) + Vector((0.0, 0.0, above)), None
        for _ in range(occlusion.MAX_RECAST):
            hit, at, normal, _, obj, matrix = self.scene.ray_cast(depsgraph, origin, down)
            if not hit:
                return None
            if obj not in self.body.family and not obj.hide_render and self._is_solid(obj):
                if passed is not None:
                    at, normal = self._at_once(depsgraph, obj, matrix, passed, down) or (at, normal)
                return np.array(at), np.array(normal if normal.z >= 0 else -normal), obj, matrix
            passed, origin = at, at + down * occlusion.CLEARANCE_BU
        return None

    @staticmethod
    def _at_once(depsgraph, obj, matrix: Matrix, passed: Vector, down: Vector) -> tuple[Vector, Vector] | None:
        """The surface of ``obj`` where the ray went through another one at ``passed``: a box that rests on the
        floor has its lowest face in the same place, and the floor's is passed over with it."""
        back, start = matrix.inverted_safe(), passed - down * occlusion.CLEARANCE_BU
        way = back @ (passed + down * occlusion.CLEARANCE_BU) - back @ start
        try:
            hit, at, normal, _ = obj.evaluated_get(depsgraph).ray_cast(back @ start, way, distance=way.length)
        except RuntimeError:  # it has no mesh of its own
            return None
        return (matrix @ at, (back.to_3x3().transposed() @ normal).normalized()) if hit else None

    def _is_solid(self, obj) -> bool:
        return obj.type != "MESH" or occlusion.solid(obj, self.solid)

    def _rise(self, depsgraph, obj, matrix: Matrix, at: np.ndarray, normal: np.ndarray, under: dict[str, Matrix]) -> float:
        """How far the surface at ``at`` came up along ``normal`` since the last sample. Copies in instances
        count as standing: they cannot be told apart from one sample to the next."""
        then = self.under.get(obj.name)
        if then is not None and then == matrix:
            under[obj.name] = then
            return 0.0
        if under.get(obj.name) != matrix:
            own = obj.evaluated_get(depsgraph).matrix_world
            if not np.allclose(_numpy(own), _numpy(matrix), atol=1e-5):
                return 0.0
            under[obj.name] = matrix.copy()
        return 0.0 if then is None else float((at - np.array(then @ (matrix.inverted_safe() @ Vector(at)))) @ normal)


class Against:
    """The surface of the objects ``targets``."""

    def __init__(self, body: Body, targets: list):
        self.body, self.targets = body, [t for t in targets if t not in body.family]
        self.points, self.last = None, np.inf  # at the last sample, and the gap then
        # per target: the points in its space when they were last measured, and how far from it each was at least
        self.known: dict[str, tuple[np.ndarray, np.ndarray]] = {}
        self.changing = {t.name for t in self.targets if t.modifiers or t.data.shape_keys}

    def measure(self, places: emitters.Places, dt: float) -> Measured:
        """As ``Below.measure``, for the body as a whole."""
        points = self.points = self.body.points(places)
        middle = (points.min(axis=0) + points.max(axis=0)) / 2
        radius = float(np.linalg.norm(points - middle, axis=1).max())
        near = []
        for target in self.targets:
            ob = target.evaluated_get(places.depsgraph)
            matrix, corners = _numpy(ob.matrix_world), np.array([tuple(c) for c in ob.bound_box])
            corners = corners @ matrix[:3, :3].T + matrix[:3, 3]
            centre = corners.mean(axis=0)
            reach = float(np.linalg.norm(corners - centre, axis=1).max())
            near.append((max(float(np.linalg.norm(centre - middle)) - reach - radius, 0.0), target.name, ob))
        gap, name = np.inf, None
        for least, target, ob in sorted(near, key=lambda n: n[:2]):
            if least >= gap:
                break
            if (found := self._distance(places, points, target, ob)) < gap:
                gap, name = found, target
        closing = (self.last - gap) / dt if np.isfinite([gap, self.last]).all() else 0.0
        self.last = gap
        return np.array([gap]), np.array([closing]), np.zeros(1), [name]

    def _distance(self, places: emitters.Places, points: np.ndarray, name: str, target) -> float:
        """From the body to an evaluated target."""
        if not len(target.data.polygons):
            return np.inf
        to_world = target.matrix_world
        back = _numpy(to_world.inverted_safe())
        local = points @ back[:3, :3].T + back[:3, 3]
        least = np.zeros(len(points))
        if name in self.known and name not in self.changing and len(self.known[name][0]) == len(local):
            then, least = self.known[name]
            least = np.maximum(least - np.linalg.norm(local - then, axis=1), 0.0)  # none came closer than it moved
        some = local if len(local) <= FEW else None
        best, found = np.inf, []
        order = np.argsort(least, kind="stable")
        if some is None and name in self.changing:
            order = order[::-(-len(order) // 256)]
        for i in order:
            if some is None and least[i] >= best:
                break
            ok, at, _, _ = target.closest_point_on_mesh(Vector(local[i]))
            if ok:
                least[i] = (at - Vector(local[i])).length
                best = min(best, least[i])
                found.append((least[i], i, at))
        self.known[name] = local, least
        gap = np.inf
        for _, i, at in sorted(found, key=lambda f: f[:2])[:4]:
            at = to_world @ at
            gap = min(gap, self._between(places, target, at, float(np.linalg.norm(points[i] - np.array(at)))))
        return gap

    def _between(self, places: emitters.Places, target, at: Vector, gap: float) -> float:
        """The gap between two surfaces near the point ``at`` of the target: vertices alone would miss where the
        middle of a face touches."""
        surfaces = [(part.obj.evaluated_get(places.depsgraph), self.body.matrix(part, places)) for part in self.body.parts
                    if part.bones is None and part.obj.type == "MESH"]
        surfaces = [(ob, m, m.inverted_safe()) for ob, m in surfaces if len(ob.data.polygons)]
        back = target.matrix_world.inverted_safe()
        for _ in range(STEPS if surfaces else 0):
            on_body = [m @ hit[1] for ob, m, inverse in surfaces if (hit := ob.closest_point_on_mesh(inverse @ at))[0]]
            if not on_body:
                break
            mine = min(on_body, key=lambda p: (p - at).length_squared)
            at = target.matrix_world @ target.closest_point_on_mesh(back @ mine)[1]
            closer = (at - mine).length
            if closer > 0.999 * gap:
                return min(gap, closer)
            gap = closer
        return gap


def targets_of(name: str) -> list:
    """The meshes of the object or the collection ``name``."""
    if name in bpy.data.objects:
        parts = [part.obj for part in parts_of(bpy.data.objects[name])]
    elif name in bpy.data.collections:
        parts = [o for o in bpy.data.collections[name].all_objects if not o.hide_render]
    else:
        return []
    return [o for o in parts if o.type == "MESH"]


def problems(obj, source: dict) -> list[str]:
    """What is wrong with the bone and the target that a source on ``obj`` names."""
    out = [problem] if (problem := emitters.bone_problem(obj, source["bone"])) else []
    name = source["contact_with"]
    if source["mode"] == "contact" and name is not None and not targets_of(name):
        names = [*bpy.data.objects.keys(), *bpy.data.collections.keys()]
        out.append(f"contact_with: {name} has no mesh that can be touched" if name in names else
                   f"contact_with: no object or collection {name!r}{did_you_mean(name, names)}")
    return out


def _grounds(scene, shot: Shot, bodies: list[Body]) -> list:
    """The objects that may be below the bodies at some time of the shot, or the objects that make copies of
    them; all others need not be evaluated."""
    frames = emitters.sample_frames(shot.first, shot.last)
    places, boxes, walks = emitters.Places([body.em for body in bodies]), [], []
    for f in frames:
        util.set_frame(scene, f)
        depsgraph = bpy.context.evaluated_depsgraph_get()
        places.step(depsgraph)
        points = [body.points(places)[:, :2] for body in bodies]
        boxes.append([(p.min(axis=0), p.max(axis=0)) for p in points])
        owners, spheres, local = [], [], {}
        for inst in depsgraph.object_instances:
            obj = inst.object.original
            if obj.type not in SURFACES or obj.hide_render:
                continue
            if obj.name not in local:
                corners = np.array([tuple(c) for c in inst.object.bound_box])
                centre = corners.mean(axis=0)
                local[obj.name] = centre, float(np.linalg.norm(corners - centre, axis=1).max())
            centre, radius = local[obj.name]
            m = _numpy(inst.matrix_world)
            owners.append(inst.parent.original if inst.is_instance and inst.parent is not None else obj)
            spheres.append((*(m[:2, :3] @ centre + m[:2, 3]), radius * np.linalg.norm(m[:3, :3], axis=0).max()))
        walks.append((owners, np.array(spheres).reshape(-1, 3)))
    boxes = np.array(boxes)  # (frames, bodies, 2, xy)
    middle = boxes.mean(axis=2)
    steps = np.linalg.norm(np.diff(middle, axis=0), axis=2) if len(frames) > 1 else np.zeros((1, len(bodies)))
    out = {}
    for i, (owners, spheres) in enumerate(walks):
        around = slice(max(i - 1, 0), i + 2)
        lo, hi = boxes[around, :, 0].min(axis=0), boxes[around, :, 1].max(axis=0)
        margin = np.maximum(np.maximum(MARGIN_M / shot.scale, (hi - lo).max(axis=1)), steps[max(i - 1, 0):i + 1].max(axis=0))
        outside = np.maximum(np.maximum(lo[None] - spheres[:, None, :2], spheres[:, None, :2] - hi[None]), 0.0)
        near = (np.linalg.norm(outside, axis=2) <= spheres[:, None, 2] + margin[None]).any(axis=1)
        out.update(dict.fromkeys(owners[j] for j in np.nonzero(near)[0]))
    return list(out)


class Contacts:
    """The sounds of ``sources`` with mode "contact", with their emitters among ``owners``."""

    def __init__(self, scene, shot: Shot, sources: list[dict], owners: list[emitters.Emitter]):
        self.shot, self.owners = shot, []
        self.sources: list[tuple[dict, tuple]] = []  # each with the key of its surface
        self.surfaces: dict[tuple, Below | Against] = {}  # several sounds of one foot share it
        for source, em in zip(sources, owners):
            if source["mode"] == "contact":
                key = id(em), source["bone"], source["contact_with"]
                if key not in self.surfaces:
                    body, name = Body(em, source["bone"]), source["contact_with"]
                    self.surfaces[key] = Below(scene, body) if name is None else Against(body, targets_of(name))
                self.sources.append((source, key))
                self.owners.append(em)
        self.measured: dict[tuple, list[tuple]] = {key: [] for key in self.surfaces}  # Measured, and the size
        self.needed = [obj for s in self.surfaces.values() for obj in s.body.objects if obj is not None]
        self.needed += [obj for s in self.surfaces.values() if isinstance(s, Against) for obj in s.targets]
        if self.needed:
            viewport.enable(scene, self.needed)
        if over := [s.body for s in self.surfaces.values() if isinstance(s, Below)]:
            self.needed += _grounds(scene, shot, over)

    def sample(self, places: emitters.Places) -> None:
        """Measure the next sample of the shot, at which ``places`` stand."""
        scale, dt = self.shot.scale, 1.0 / (self.shot.fps * self.shot.substeps)
        for key, surface in self.surfaces.items():
            gaps, closing, tipped, names = surface.measure(places, dt)
            size = float(np.linalg.norm(np.ptp(surface.points, axis=0)))
            self.measured[key].append((gaps * scale, closing * scale, tipped, names, size * scale))

    def finish(self, sources: list[dict], owners: list[emitters.Emitter]) -> tuple[list[dict], list[str]]:
        """Turn the sounds into one-shots at their contacts, and take those without any out of ``sources`` and
        ``owners``. Returns these, and warnings about them."""
        without, warnings = [], []
        for source, key in self.sources:
            gaps, closing, tipped, names, sizes = zip(*self.measured[key])
            why = self._resolve(source, bool(self.surfaces[key].body.parts), np.array(gaps), np.array(closing),
                                np.array(tipped), names, float(np.median(sizes)))
            if why is not None:
                warnings.append(f"{source['id']}: {why}; it is left out")
                gone = next(i for i, s in enumerate(sources) if s is source)
                without.append({**sources.pop(gone), "frame": [], "contacts": {"speed": [], "with": []}})
                del owners[gone]
        return without, warnings

    def _resolve(self, source: dict, has_surface: bool, gaps: np.ndarray, closing: np.ndarray, tipped: np.ndarray,
                 names: tuple, size: float) -> str | None:
        """Write the contacts into ``source``, or say why there are none."""
        frames, fps = self.shot.frames, self.shot.fps
        lowest = gaps.min(axis=1)
        closest = int(np.argmin(lowest))
        if not np.isfinite(lowest[closest]):
            return "contact: there is nothing below it in this shot"
        name = names[closest][int(np.argmin(gaps[closest]))]
        near = f"the closest it comes to {name} is {max(lowest[closest], 0.0):.3g} m, at frame {frames[closest]:g}"
        reach = source["contact_reach"]
        if reach is None and has_surface:
            reach = min(NEAR * size, NEAR_M)
        elif reach is None:
            finite = lowest[np.isfinite(lowest)]
            reach = min(POINT_NEAR * float(np.ptp(finite)), NEAR_M)
            if lowest[closest] <= max(POINT_FAR_M, size):
                gaps = gaps - lowest[closest]
        times = frames / fps
        if gaps[closest].min() > reach:
            return f"contact: it touches nothing, {near} (contact_reach: how close counts as touching)"
        at, speeds = of_body(times, gaps, closing, tipped, size, reach, source["contact_min_speed"], 1.0 / fps)
        if not len(at):
            return (f"contact: it never lands faster than contact_min_speed {source['contact_min_speed']:g} m/s "
                    f"({near})")
        with_whom = []
        for t in at:
            k = min(int(np.searchsorted(times, t)), len(times) - 1)
            with_whom.append(names[k][int(np.argmin(gaps[k]))])
        write(source, [round(float(t * fps), 3) for t in at],
              {"speed": [round(float(v), 3) for v in speeds], "with": with_whom})
        return None


def write(source: dict, frames: list[float], contacts: dict) -> None:
    """Make a source a one-shot at its contacts, with the levels that follow from their speeds."""
    speeds = np.array(contacts["speed"])
    levels = 20.0 * source["contact_level"] * np.log10(speeds / (source["contact_speed"] or speeds.max()))
    source.update(mode="once", frame=frames, frame_gain_db=[round(float(level), 2) for level in levels],
                  contacts=contacts)


def touched(contacts: dict) -> str:
    """What a source has touched: the names of the two most frequent ones."""
    names = [name for name, _ in Counter(contacts["with"]).most_common(2) if name]
    return " and ".join(names) + (" and others" if len(set(contacts["with"])) > 2 else "")


def describe(contacts: dict) -> str:
    """The contacts of a source for people: how fast, and with what."""
    speeds = contacts["speed"]
    fast = f"{min(speeds):.2g}" if min(speeds) == max(speeds) else f"{min(speeds):.2g} to {max(speeds):.2g}"
    return f"touching {touched(contacts)} at {fast} m/s"
