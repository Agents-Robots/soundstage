"""Sounds and cameras that are disabled in viewports are followed all the same.

Blender leaves an object that is disabled in viewports out of the evaluation, whether by itself or with
its collection: it would stand at the origin, or, where the switch is keyframed, wherever it was when it
went off. A copy of a collection is not made at all while the object that makes it is hidden. Files with
heavy scenes have much of this, and none of it says anything about the sound. Runs inside Blender.
"""

from __future__ import annotations

import bpy

from soundstage.blender import tag, util

SWITCH = "hide_viewport"


def makes_copies(obj) -> bool:
    """Whether an object is there to show copies of others."""
    return obj.instance_type == "COLLECTION" or any(m.type == "NODES" for m in obj.modifiers)


def enable(scene, followed: list = ()) -> None:
    """Show ``followed`` and all objects with sounds, speakers and cameras in the viewport, together with the
    collections they are in and the objects that make copies of them. The file is not saved with it."""
    users, seen = bpy.data.user_map(), set()
    todo = [*followed, *(o for o in bpy.data.objects if tag.PROP in o or o.type in ("SPEAKER", "CAMERA"))]
    while todo:
        idb = todo.pop()
        if idb not in seen:
            seen.add(idb)
            todo += [user for user in users.get(idb, ()) if isinstance(user, (bpy.types.Collection, bpy.types.NodeTree))
                     or (isinstance(user, bpy.types.Object) and makes_copies(user))]
    layers = [layer.layer_collection for layer in scene.view_layers]
    while layers:
        layer = layers.pop()
        layers += layer.children
        if layer.hide_viewport and layer.collection in seen:
            layer.hide_viewport = False
    for idb in seen:
        if isinstance(idb, bpy.types.Collection) and idb.hide_viewport:
            idb.hide_viewport = False
        elif isinstance(idb, bpy.types.Object):
            for curve in util.animation_of(idb, SWITCH):
                curve.mute = True
            if idb.hide_viewport:
                idb.hide_viewport = False
            if makes_copies(idb):
                for layer in scene.view_layers:
                    if idb.name in layer.objects and idb.hide_get(view_layer=layer):
                        idb.hide_set(False, view_layer=layer)
