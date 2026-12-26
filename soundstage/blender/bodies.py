"""The body of a sound: which geometry it belongs to, and where the points of its surface are.

A sound on a mesh belongs to that mesh, a speaker to what it is parented to, a sound with a ``bone`` to the
part of the character that the bone carries: the vertices that it or the bones below it move, and the
objects parented to them. An empty stands for its children, or for the collection that it shows a copy of.
Where there is no geometry, the body is a point: the origin, or both ends of the bone.

A body that keeps its shape is read once and reduced to the points that can touch something; one that
modifiers or shape keys deform is read at every sample. Runs inside Blender (bpy, Blender's numpy).
"""

from __future__ import annotations

from dataclasses import dataclass

import bpy
import numpy as np
from mathutils import Matrix

from soundstage.blender import emitters

SURFACES = {"MESH", "CURVE", "SURFACE", "FONT", "META"}
FEW_POINTS = 512
"""A surface with more vertices is reduced to its outermost ones, in this many directions."""
MOST_POINTS = 5000
"""Of a surface that changes its shape, at most this many vertices are followed."""
CARRIED = 0.5
"""A vertex belongs to the bones that have at least this weight in it."""


@dataclass(frozen=True)
class Part:
    """A surface that belongs to a body, or, with ``bones``, those of its vertices that they carry."""

    obj: object
    bones: frozenset[str] | None = None


def _below(rig, bone: str) -> frozenset[str]:
    """A bone and all bones below it."""
    return frozenset([bone, *(b.name for b in rig.data.bones[bone].children_recursive)])


def _deformed_by(rig) -> list:
    return [o for o in bpy.data.objects if any(m.type == "ARMATURE" and m.object == rig for m in o.modifiers)]


def _carried(rig, bone: str) -> list[Part]:
    """What a bone of ``rig`` moves."""
    bones = _below(rig, bone)
    skins = [Part(o, bones) for o in _deformed_by(rig)
             if o.type == "MESH" and not o.hide_render and any(g.name in bones for g in o.vertex_groups)]
    return skins + [Part(o) for child in rig.children if child.parent_type == "BONE" and child.parent_bone in bones
                    for o in [child, *child.children_recursive] if o.type in SURFACES and not o.hide_render]


def parts_of(obj, bone: str | None = None) -> list[Part]:
    """The surfaces of the body of a sound on ``obj``; none where it is a point."""
    if bone is not None:
        return _carried(emitters.rig_of(obj), bone)
    if obj.type in SURFACES:
        return [Part(obj)]
    if obj.instance_type == "COLLECTION" and obj.instance_collection is not None:
        below = obj.instance_collection.all_objects
    else:
        below = [*obj.children_recursive, *(_deformed_by(obj) if obj.type == "ARMATURE" else ())]
    parts = [Part(o) for o in dict.fromkeys(below) if o.type in SURFACES and not o.hide_render]
    if parts or obj.type != "SPEAKER" or obj.parent is None:
        return parts
    if obj.parent_type == "BONE" and obj.parent_bone in obj.parent.pose.bones:
        return _carried(obj.parent, obj.parent_bone)
    return parts_of(obj.parent)


def _family(obj) -> set:
    """What is parented to an object, and the whole of a character."""
    rig = emitters.rig_of(obj)
    out = {obj, *obj.children_recursive}
    if rig is not None:
        out |= {rig, *rig.children_recursive}
        for skin in _deformed_by(rig):
            out |= {skin, *skin.children_recursive}
    if obj.instance_type == "COLLECTION" and obj.instance_collection is not None:
        out |= set(obj.instance_collection.all_objects)
    return out


def family_of(obj, parts: list[Part]) -> set:
    """What moves with the body of a sound on ``obj``, and so is no ground for it."""
    return _family(obj).union(*(_family(part.obj) for part in parts))


def _outermost(points: np.ndarray) -> np.ndarray:
    """The points that are the furthest ones in some direction, for directions spread over the sphere."""
    i = np.arange(FEW_POINTS) + 0.5
    z, turn = 1.0 - 2.0 * i / FEW_POINTS, np.pi * (1.0 + 5.0 ** 0.5) * i
    r = np.sqrt(1.0 - z * z)
    ways = np.stack([r * np.cos(turn), r * np.sin(turn), z])
    furthest = set()
    for start in range(0, len(points), 20000):  # a million vertices do not fit in one product
        few = points[start:start + 20000]
        furthest.update((start + np.argmax(few @ ways, axis=0)).tolist())
    some = points[sorted(furthest)]
    return some[np.unique(np.argmax(some @ ways, axis=0))]


def _coordinates(mesh) -> np.ndarray:
    co = np.empty(len(mesh.vertices) * 3, dtype=np.float32)
    mesh.vertices.foreach_get("co", co)
    return co.reshape(-1, 3).astype(np.float64)


def _centres(mesh) -> np.ndarray:
    co = np.empty(len(mesh.polygons) * 3, dtype=np.float32)
    mesh.polygons.foreach_get("center", co)
    return co.reshape(-1, 3).astype(np.float64)


class Body:
    """The body of the sound on the emitter ``em``, or on the ``bone`` of its armature."""

    def __init__(self, em: emitters.Emitter, bone: str | None):
        self.em, self.bone, self.parts = em, bone, parts_of(em.obj, bone)
        self.family = family_of(em.obj, self.parts)
        self.kept: dict[Part, np.ndarray] = {}  # points of parts that keep their shape
        self.chosen: dict[Part, tuple[int, np.ndarray]] = {}  # vertices of the others, for a mesh of so many

    @property
    def objects(self) -> list:
        """What has to be evaluated for ``points``."""
        return [self.em.obj, self.em.instancer, *(part.obj for part in self.parts)]

    def matrix(self, part: Part, places: emitters.Places) -> Matrix:
        """The world matrix of a part."""
        own = part.obj.evaluated_get(places.depsgraph).matrix_world
        obj = self.em.obj
        if part.obj != obj and obj.instance_type == "COLLECTION" and obj.instance_collection is not None:
            return places.of(self.em) @ Matrix.Translation(-obj.instance_collection.instance_offset) @ own
        return places.copy(self.em) @ own

    def points(self, places: emitters.Places) -> np.ndarray:
        """The points of the body (n, 3), in scene units; without ``parts`` after the first call it is a point."""
        clouds = []
        for part in self.parts:
            m = np.array(self.matrix(part, places))
            clouds.append(self._local(part, places.depsgraph) @ m[:3, :3].T + m[:3, 3])
        if sum(map(len, clouds)):
            return np.concatenate(clouds)
        self.parts = []
        if self.bone is None:
            return np.array([places.of(self.em).translation])
        rig = emitters.rig_of(self.em.obj).evaluated_get(places.depsgraph)
        bone, to_world = rig.pose.bones[self.bone], places.copy(self.em) @ rig.matrix_world
        return np.array([to_world @ bone.head, to_world @ bone.tail])

    def _local(self, part: Part, depsgraph) -> np.ndarray:
        if part in self.kept:
            return self.kept[part]
        ob = part.obj.evaluated_get(depsgraph)
        mesh = ob.data if ob.type == "MESH" else ob.to_mesh()
        co = _coordinates(mesh) if mesh is not None else np.zeros((0, 3))
        if part.obj.modifiers or (part.obj.type == "MESH" and part.obj.data.shape_keys) or part.bones is not None:
            if part not in self.chosen or self.chosen[part][0] != len(co):
                self.chosen[part] = len(co), self._choose(part, mesh, len(co))
            co = co[self.chosen[part][1]]
        else:
            if len(co) and len(co) + len(mesh.polygons) <= FEW_POINTS:
                co = np.concatenate([co, _centres(mesh)])
            elif len(co):
                co = _outermost(co)
            self.kept[part] = co
        if ob.type != "MESH":
            ob.to_mesh_clear()
        return co

    @staticmethod
    def _choose(part: Part, mesh, count: int) -> np.ndarray:
        """The vertices of a changing mesh that are followed."""
        chosen = np.arange(count)
        if part.bones is not None:
            groups = {g.index for g in part.obj.vertex_groups if g.name in part.bones}
            chosen = np.array([v.index for v in mesh.vertices
                               if sum(g.weight for g in v.groups if g.group in groups) >= CARRIED], dtype=np.int64)
        return chosen[::max(1, -(-len(chosen) // MOST_POINTS))]
