"""The ground that every spatial source and the listener share, which reflects the sound (FR-72).

For the image of a source in the ground (engine/ground.py) the engine needs a plane: how high the source
and the listener are above it, and what it is made of. ``Ground`` finds it at ``RATE_HZ`` and on both sides
of every cut, for the sound heard at that sample, from where it was emitted. Rays go straight down from the
line of sight around the point where the sound is reflected; the highest plane that ``AGREE`` of them find
is the ground, and as that moves the point, the search is repeated. Rough terrain is thus replaced by its
mean plane around the point, as the outdoor propagation methods do; even ground counts exactly, whatever
lies beside it. Sources that the render treats as distant get level ground at the height of a single ray.

Ground is what the custom property ``sfx_ground`` of an object, or of the collection that an empty shows a
copy of, says (``schema.resistivity``). With the scene setting ``ground``, so is every other solid mesh that is
``LEAST_WIDTH_M`` wide and flat, unless the property says no. A source's own body is not its ground. Ground may
move, as the deck of a ship; what changes its shape counts with the one it has where it is first seen.

The search runs after the shot has been followed, with all positions known; only the matrices of moving
ground are noted on the way. Runs inside Blender. Model and choices: research/models/ground-reflection.md.
"""

from __future__ import annotations

import time
from collections import Counter
from dataclasses import dataclass

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

from soundstage.blender import bodies, cull, emitters, heard, occlusion, schema, util
from soundstage.blender.animated import Animated
from soundstage.blender.tracks import Shot, Tracks
from soundstage.blender.util import detail

PROP = "sfx_ground"
RATE_HZ = 10.0
LEAST_WIDTH_M = 3.5
"""Unmarked meshes that are narrower are things on the ground: a bus is 2.6 m wide, a railway carriage 3."""
FLAT = 0.45
"""Unmarked meshes that are higher than this share of their width are none: houses, trees, the dome of a sky."""
LIFT_M = 0.25
"""The rays start this far above the line of sight: an origin on the ground, or a little below, still finds it."""
LONG, LONG_M = 0.25, (0.5, 25.0)
"""Distance of the rays along the way from the one in the middle, as a share of the way's length, and its limits."""
WIDE, WIDE_M = 0.05, (0.5, 3.0)
"""The same across the way."""
AGREE = 3
"""Of the five rays, at least this many find the plane."""
NEAR_M, NEAR_SLOPE = 0.1, 0.05
"""A hit belongs to a plane within this distance, more with the distance from the ray that the plane is guessed from."""
EVEN_M, EVEN = 0.01, 0.99995
"""Hits on even ground: this close to one plane, their faces' normals parallel to its (cosine: 0.6 degrees)."""
STEEPEST = 0.5
"""Vertical part of the normal of what still counts as ground: 60 degrees."""
STEPS = 4
MOST_HITS = 8
"""Surfaces that a ray finds in one mesh, one below the other."""
LEAST_HEIGHT_M = 0.05
"""Heights above the ground are at least this, as in the engine."""
NAMED = 3
"""Objects named per source in the scene file, those that are its ground for longest."""


@dataclass
class Piece:
    """A mesh that reflects, at one place."""

    obj: object  # original
    resistivity: float  # kPa s/m2
    corners: np.ndarray  # of its box (8, 3), local
    matrix: Matrix  # to the world, in metres
    frame: float  # at which it was found
    mover: emitters.Emitter | None = None


def marked() -> list:
    """The objects and collections that say what kind of ground they are."""
    return [x for x in (*bpy.data.objects, *bpy.data.collections) if PROP in x]


def _resistivity(inst, general: float | None) -> tuple[float | None, bool]:
    """Flow resistivity of an instance's object as ground (None: it is none), and whether it is marked."""
    holder = inst.object.original
    if PROP not in holder and inst.is_instance and inst.parent is not None:
        holder = inst.parent.original.instance_collection
    if holder is None or PROP not in holder:
        return general, False
    try:
        return schema.resistivity(holder[PROP]), True
    except ValueError as e:
        raise SystemExit(f"{holder.name}: {PROP}: {e}") from None


def _flat(edges: np.ndarray) -> bool:
    """Whether a box with these edges (3, 3), in metres, is wide and flat enough for a ground."""
    across = np.abs([np.cross(a[:2], b[:2]) for a, b in ((edges[0], edges[1]), (edges[0], edges[2]), (edges[1], edges[2]))])
    width = across.sum() / max(np.linalg.norm(edges[:, :2], axis=1).max(), 1e-9)
    return width >= LEAST_WIDTH_M and np.abs(edges[:, 2]).sum() < FLAT * width


def _curve(inst) -> bool:
    """Whether an instance is the surface of a curve object, which Blender shows as an instance of its own."""
    parent = inst.parent
    return (inst.object.original.type in ("CURVE", "SURFACE") and parent.original == inst.object.original
            and np.allclose(inst.matrix_world, parent.matrix_world))


def _mover(inst) -> emitters.Emitter | None:
    """What gives the matrix of a moving instance at every sample; None for what geometry nodes scatter."""
    obj = inst.object.original
    if not inst.is_instance or inst.parent is None or inst.parent.original == obj:
        return emitters.Emitter(obj.name, obj)
    parent = inst.parent.original
    nested = len(inst.persistent_id) > 1 and inst.persistent_id[1] != emitters.NO_ID
    if nested or parent.instance_type != "COLLECTION" or obj.name not in parent.instance_collection.all_objects:
        return None
    return emitters.Emitter(f"{parent.name}/{obj.name}", obj, parent)


def _pieces(scene, shot: Shot, general: float | None) -> list[Piece]:
    """All ground of the shot, as found at its beginning, middle and end."""
    places: dict[tuple, list] = {}
    pieces: dict[tuple, Piece] = {}
    solid: dict = {}
    to_metres = Matrix.Scale(shot.scale, 4)
    for f in (float(shot.first), (shot.first + shot.last) / 2, float(shot.last)):
        util.set_frame(scene, f)
        for inst in bpy.context.evaluated_depsgraph_get().object_instances:
            ob, obj = inst.object, inst.object.original
            made = inst.is_instance and inst.parent is not None
            if ob.type != "MESH" or obj.hide_render or obj.type == "FONT":
                continue
            if made and inst.parent.original == obj and not _curve(inst):
                continue  # a mesh that geometry nodes scatter without an object of its own
            key = (inst.parent.original if made else None, tuple(inst.persistent_id), obj)
            if key not in pieces:
                resistivity, chosen = _resistivity(inst, general)
                if resistivity is None:
                    continue
                corners = np.array([tuple(c) for c in ob.bound_box])
                matrix = to_metres @ inst.matrix_world
                edges = (corners[[4, 3, 1]] - corners[0]) @ np.array(matrix)[:3, :3].T
                if not chosen and not (_flat(edges) and occlusion.solid(ob, solid)):
                    continue
                pieces[key] = Piece(obj, resistivity, corners, matrix, f, _mover(inst))
            places.setdefault(key, []).append(np.array(to_metres @ inst.matrix_world))
    out = []
    for key, piece in pieces.items():
        if all(np.allclose(m, places[key][0], atol=1e-4) for m in places[key]):
            piece.mover = None
        elif piece.mover is None:
            continue
        out.append(piece)
    return out


class Ground:
    """The ground below the sources ``spatial`` of ``owners`` over the samples of ``shot``; ``None`` from ``of``
    if nothing in the scene is to reflect."""

    @classmethod
    def of(cls, scene, shot: Shot, spatial: list[dict], owners: list[emitters.Emitter], settings: dict,
           changes: Animated) -> Ground | None:
        wanted = spatial and (schema.resistivity(settings["ground"]) is not None or marked())
        return cls(scene, shot, spatial, owners, settings, changes) if wanted else None

    def __init__(self, scene, shot: Shot, spatial: list[dict], owners: list[emitters.Emitter], settings: dict,
                 changes: Animated):
        self.scene, self.shot, self.spatial = scene, shot, spatial
        self.speed_of_sound = schema.speed_of_sound(settings)
        started = time.perf_counter()
        self.pieces = _pieces(scene, shot, schema.resistivity(settings["ground"]))
        self.owners = list({id(p.mover): p.mover for p in self.pieces if p.mover is not None}.values())
        self.moved: list[list[Matrix]] = []  # per sample, of the moving pieces
        self.others = np.ones((len(spatial), len(self.pieces)), dtype=bool)  # the pieces that are not the source's body
        for j, (source, em) in enumerate(zip(spatial, owners)):
            family = bodies.family_of(em.obj, bodies.parts_of(em.obj, source["bone"]))
            self.others[j] = [p.obj not in family for p in self.pieces]
        self.trees: dict = {}
        self.culler = None
        if settings["cull_db"] is not None or settings["detail_voices"] is not None:
            try:
                self.culler = cull.Culler(spatial, list(range(len(spatial))), settings, shot.fps, changes)
            except Exception:  # a sample aud cannot decode: the ground below every source (visibility.py warns)
                pass
        self.found: list[Counter] = [Counter() for _ in spatial]  # samples over each object, per source
        detail(f"ground: {len(self.pieces) - len(self.owners)} still and {len(self.owners)} moving "
               f"({time.perf_counter() - started:.1f} s)")

    def sample(self, places: emitters.Places) -> None:
        """Note where the moving ground is at the next sample of the shot."""
        if self.owners:
            self.moved.append([places.of(em).copy() for em in self.owners])

    def finish(self, tracks: Tracks) -> tuple[dict[str, np.ndarray], dict]:
        """The arrays of the scene file and the entry ``ground`` of its manifest."""
        started = time.perf_counter()
        frames, fps, ears = self.shot.frames, self.shot.fps, tracks.listener_matrix[:, :3, 3]
        cuts = np.searchsorted(frames, tracks.cuts)
        every = max(1, round(fps * self.shot.substeps / RATE_HZ))
        samples = np.unique([*range(0, len(frames), every), len(frames) - 1, *cuts, *(cuts - 1)])
        planes = np.full((len(samples), len(self.spatial), 5), np.nan)
        searched = np.zeros(planes.shape[:2], dtype=bool)
        frame = self.scene.frame_current
        fast = heard.overtaking(frames / fps, tracks.src_pos, self.speed_of_sound)
        for i, k in enumerate(samples):
            emitted, velocity = heard.retarded_positions(frames[:k + 1] / fps, tracks.src_pos[:k + 1], ears[k],
                                                         self.speed_of_sound, fast)
            todo, distant = np.arange(len(self.spatial)), np.zeros(len(self.spatial), dtype=bool)
            if self.culler is not None:
                todo, distant = self.culler.keep(frames[k] / fps, ears[k], emitted, velocity, tracks.src_pos[k])
            self._place(k)
            for j, far in zip(todo, distant):
                searched[i, j] = True
                plane = self._below(emitted[j], ears[k], self.others[j], far)
                if plane is not None:
                    planes[i, j, :4], planes[i, j, 4] = plane[0], self.pieces[plane[1]].resistivity
                    self.found[j][self.pieces[plane[1]].obj.name] += 1
        self.scene.frame_set(frame)
        for j in range(len(self.spatial)):  # a culled sample has the ground of the nearest one that was searched
            done = np.nonzero(searched[:, j])[0]
            if len(done):
                planes[:, j] = planes[done[np.abs(np.arange(len(samples))[:, None] - done).argmin(axis=1)], j]
        detail(f"ground: {len(samples)} samples x {len(self.spatial)} sources in {time.perf_counter() - started:.1f} s")
        share = np.maximum(searched.sum(axis=0), 1)
        return {"ground_frames": frames[samples], "src_ground": planes.astype(np.float32)}, {
            "samples": len(samples),
            "under": {s["id"]: [[name, round(float(n / share[j]), 3)] for name, n in self.found[j].most_common(NAMED)]
                      for j, s in enumerate(self.spatial) if self.found[j]}}

    def problem(self) -> str | None:
        """What to tell someone who asked for a ground that no sound has below it."""
        if any(self.found):
            return None
        return (f"no ground was found below any sound, so none reflects: name it with the custom property {PROP} (for "
                "example \"grass\") on the object" if not self.pieces else
                "no sound has ground below it that reflects: it is too far from the way to the camera, or part of the sound's "
                "own object")

    def _place(self, k: int) -> None:
        """The matrices and boxes of all pieces at sample ``k``."""
        if k and not self.owners and len(self.trees):
            return
        moved = {id(em): m for em, m in zip(self.owners, self.moved[k])} if self.owners else {}
        to_metres = Matrix.Scale(self.shot.scale, 4)
        self.matrices = [piece.matrix if piece.mover is None else to_metres @ moved[id(piece.mover)]
                         for piece in self.pieces]
        self.inverses = [m.inverted_safe() for m in self.matrices]
        boxes = [p.corners @ np.array(m)[:3, :3].T + np.array(m)[:3, 3] for p, m in zip(self.pieces, self.matrices)]
        self.low = np.array([b.min(axis=0) for b in boxes]).reshape(-1, 3)
        self.high = np.array([b.max(axis=0) for b in boxes]).reshape(-1, 3)

    def _tree(self, piece: Piece) -> BVHTree:
        if piece.obj not in self.trees:
            if self.scene.frame_current_final != piece.frame:
                util.set_frame(self.scene, piece.frame)
            self.trees[piece.obj] = BVHTree.FromObject(piece.obj, bpy.context.evaluated_depsgraph_get())
        return self.trees[piece.obj]

    def _down(self, x: float, y: float, start: float, pieces: np.ndarray) -> list[tuple[float, np.ndarray, int]]:
        """What a ray straight down from height ``start`` finds, however deep: height, normal (upwards) and piece,
        the highest first."""
        point = np.array([x, y])
        there = pieces & ((self.low[:, :2] <= point) & (point <= self.high[:, :2])).all(axis=1) & (self.low[:, 2] <= start)
        out = []
        for i in np.nonzero(there)[0]:
            tree, matrix, inverse = self._tree(self.pieces[i]), self.matrices[i], self.inverses[i]
            at, down = inverse @ Vector((x, y, start)), inverse.to_3x3() @ Vector((0.0, 0.0, -1.0))
            turn = inverse.to_3x3().transposed()
            for _ in range(MOST_HITS):
                at, normal, _, _ = tree.ray_cast(at, down)
                if at is None:
                    break
                normal = (turn @ normal).normalized()
                if abs(normal.z) >= STEEPEST:
                    out.append(((matrix @ at).z, np.array(normal) * np.sign(normal.z), int(i)))
                at = at + 0.01 * down
        return sorted(out, key=lambda hit: -hit[0])

    def _below(self, source: np.ndarray, ear: np.ndarray, pieces: np.ndarray, distant: bool) -> tuple | None:
        """The plane that reflects sound from ``source`` to ``ear``, as normal and height (4,), and the piece that
        it is; None if there is none."""
        level = [hits[0][0] if (hits := self._down(*p[:2], p[2] + LIFT_M, pieces)) else None for p in (source, ear)]
        if level == [None, None]:
            return None
        level = [next(z for z in (own, other) if z is not None) for own, other in (level, level[::-1])]
        up = np.maximum([source[2] - level[0], ear[2] - level[1]], LEAST_HEIGHT_M)
        length, share, found = float(np.linalg.norm(ear - source)), up[0] / up.sum(), None
        for _ in range(STEPS):
            found = (self._level if distant else self._plane)(source, ear, share, pieces)
            if found is None:
                return None
            normal, height = found[0][:3], found[0][3]
            up = np.maximum([normal @ source - height, normal @ ear - height], LEAST_HEIGHT_M)
            before, share = share, up[0] / up.sum()
            if abs(share - before) * length < max(0.1, 0.02 * length):
                break
        return found

    def _level(self, source: np.ndarray, ear: np.ndarray, share: float, pieces: np.ndarray) -> tuple | None:
        """Level ground at the height that a single ray finds."""
        x, y, z = source + share * (ear - source)
        hits = self._down(x, y, z + LIFT_M, pieces)
        return (np.array([0.0, 0.0, 1.0, hits[0][0]]), hits[0][2]) if hits else None

    def _plane(self, source: np.ndarray, ear: np.ndarray, share: float, pieces: np.ndarray) -> tuple | None:
        """The highest plane that the rays around the point at ``share`` of the way agree on; of those that pass
        below the point at about the same height, the one that most of them find."""
        way = (ear - source)[:2]
        length = float(np.hypot(*way))
        along = way / length if length > 1e-6 else np.array([1.0, 0.0])
        long, wide = np.clip(LONG * length, *LONG_M), np.clip(WIDE * length, *WIDE_M)
        # not beyond both ends of the way: what is there reflects nothing
        spots = np.array([(0.0, 0.0), (-min(long, share * length + LONG_M[0]), 0.0),
                          (min(long, (1.0 - share) * length + LONG_M[0]), 0.0), (0.0, -wide), (0.0, wide)])
        middle = source + share * (ear - source)
        points = middle[:2] + spots @ np.array([along, (-along[1], along[0])])
        sight = source[2] + np.clip(share + spots[:, 0] / max(length, 1e-6), 0.0, 1.0) * (ear[2] - source[2])
        starts = sight + LIFT_M + 2.0 * NEAR_SLOPE * np.abs(spots).sum(axis=1)
        hits = [self._down(x, y, z, pieces) for (x, y), z in zip(points, starts)]
        apart = np.linalg.norm(points[:, None] - points[None], axis=2)
        first = [k for k, h in enumerate(hits) if h]
        slopes = [_fit(spots[first], [hits[k][0][0] for k in first])[:2] @ np.array([along, (-along[1], along[0])])] if first \
            else []
        guesses = []
        for k in first:
            for z, normal, _ in hits[k]:
                for slope in (np.zeros(2), -normal[:2] / normal[2], *slopes):
                    guesses.append((z - slope @ (points[k] - points[0]), k, slope))
        planes = []  # number of rays that agree, height below the point, plane, piece
        for height, k, slope in sorted(guesses, key=lambda g: -g[0]):
            heights = height + (points - points[0]) @ slope
            near = [next((h for h in hits[n] if abs(h[0] - heights[n]) <= NEAR_M + NEAR_SLOPE * apart[k, n]), None)
                    for n in range(len(points))]
            who = [n for n, h in enumerate(near) if h is not None]
            if len(who) < AGREE:
                continue
            agreed = len(who)
            who = _even(np.array([(*points[n], near[n][0]) for n in who]), np.array([near[n][1] for n in who]), who)
            a, b, c = _fit(spots[who], [near[n][0] for n in who])
            tilt = a * along + b * np.array([-along[1], along[0]])
            normal = np.array([-tilt[0], -tilt[1], 1.0]) / np.sqrt(1.0 + a * a + b * b)
            if normal[2] < STEEPEST:
                continue
            piece = near[0][2] if near[0] is not None else Counter(near[n][2] for n in who).most_common(1)[0][0]
            planes.append((agreed, c, np.array([*normal, normal @ (*points[0], c)]), piece))
            if agreed == len(first):
                break
        if not planes:
            return None
        top = max(c for _, c, _, _ in planes)
        return max((p for p in planes if p[1] >= top - NEAR_M), key=lambda p: p[0])[2:]


def _even(at: np.ndarray, normals: np.ndarray, who: list[int]) -> list[int]:
    """Those of the hits ``who`` that lie on one even surface, if they are enough for a plane, else all."""
    off = np.abs(np.einsum("ijk,ik->ij", at[None] - at[:, None], normals))
    same = (off <= EVEN_M) & (normals @ normals.T >= EVEN)
    best = same[same.sum(axis=1).argmax()]
    return [n for n, on in zip(who, best) if on] if best.sum() >= AGREE else who


def _fit(spots: np.ndarray, heights: list[float]) -> np.ndarray:
    """Slopes along both axes of ``spots`` (n, 2), and the height at their origin; no slope where they say nothing
    about it."""
    a = np.column_stack([spots, np.ones(len(spots))])
    mean = float(np.mean(heights))  # the least slopes, not the least height, where there are several solutions
    a, b, c = np.linalg.lstsq(a, np.asarray(heights) - mean, rcond=None)[0]
    return np.array([a, b, c + mean])
