"""Simulations that are not baked in the file run once before anything is sampled.

Blender computes a simulation frame by frame while the timeline runs, and keeps it in a cache that is saved
only if it was baked. With both frames in the cache, steps between them are interpolated. Without the next one, a
rigid body stands still until the next whole frame, and simulation nodes move on by a whole frame at every step;
and a shot that begins after the start of a simulation shows nothing of it. Runs inside Blender.
"""

from __future__ import annotations

import bpy

from soundstage.blender import util

CACHED_MODIFIERS = {"CLOTH", "SOFT_BODY", "PARTICLE_SYSTEM"}


def _caches(obj) -> list:
    """The point caches of an object's modifiers."""
    return [m.particle_system.point_cache if m.type == "PARTICLE_SYSTEM" else m.point_cache
            for m in obj.modifiers if m.type in CACHED_MODIFIERS and m.show_viewport]


def _simulates(tree, seen: dict) -> bool:
    """Whether a node tree has a simulation zone, by itself or in its groups; ``seen`` keeps the answers."""
    if tree is None:
        return False
    if tree not in seen:
        seen[tree] = False
        seen[tree] = any(n.bl_idname == "GeometryNodeSimulationOutput" or
                         (n.type == "GROUP" and _simulates(n.node_tree, seen)) for n in tree.nodes)
    return seen[tree]


def simulations(scene) -> tuple[int | None, list]:
    """The frame at which the simulations of ``scene`` begin that are not baked (None if there are none), and
    the objects that have them, apart from rigid bodies."""
    world, starts, objects, seen = scene.rigidbody_world, [], [], {}
    if world and world.enabled and world.collection and world.collection.objects and not world.point_cache.is_baked:
        starts.append(world.point_cache.frame_start)
    for obj in scene.objects:
        own = [cache.frame_start for cache in _caches(obj) if not cache.is_baked]
        own += [scene.frame_start for m in obj.modifiers
                if m.type == "NODES" and m.show_viewport and _simulates(m.node_group, seen)]
        if own:
            starts += own
            objects.append(obj)
    return min(starts, default=None), objects


def run(scene, last: int) -> bool:
    """Step through the frames up to ``last``, so that Blender has the simulations in its cache. Returns
    whether there were any."""
    first, objects = simulations(scene)
    if first is None or first >= last:
        return False
    util.log(f"running the simulations of the scene, which are not baked, over frames {first} to {last}")
    original, hidden = scene.frame_current, util.hide_unneeded(scene, objects)
    for frame in range(first, last + 1):
        scene.frame_set(frame)
        bpy.context.evaluated_depsgraph_get()
    util.unhide(hidden)
    scene.frame_set(original)
    return True
