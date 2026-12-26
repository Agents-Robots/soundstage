"""Build the yard example from scratch, sounds included (runs inside Blender).

A yard behind a workshop, 14 s at 30 fps, seen by a camera that stands still. No moment of a sound is written
down here. A ball rolls off a roof and bounces, crates and a sheet of metal slide off shelves (rigid bodies), somebody walks
past (bones), and a buggy idles, revs up and drives away (a property ``rpm`` with keyframes): the bake finds
the contacts and follows the property. The sounds are the starter sounds, written beside the .blend.

    blender -b --factory-startup --python examples/yard.py -- --save out/yard/yard.blend
    soundstage make out/yard/yard.blend
"""

import argparse
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from soundstage import starter  # noqa: E402
from soundstage.blender import tag  # noqa: E402

FPS, FRAMES = 30, 420
COLORS = {"concrete": (0.30, 0.30, 0.29), "brick": (0.33, 0.13, 0.09), "wood": (0.42, 0.25, 0.12), "tin": (0.55, 0.60, 0.65),
          "red": (0.70, 0.08, 0.05), "dark": (0.04, 0.04, 0.05), "blue": (0.06, 0.18, 0.42), "skin": (0.60, 0.38, 0.26),
          "flame": (1.00, 0.42, 0.05), "orange": (0.90, 0.35, 0.04)}


def finish(obj, name, color):
    """Name, colour (for the workbench and for Cycles) and what the bake needs to know of it."""
    obj.name = name
    material = bpy.data.materials.get(color) or bpy.data.materials.new(color)
    material.use_nodes = True
    material.diffuse_color = (*COLORS[color], 1)
    material.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*COLORS[color], 1)
    obj.data.materials.append(material)
    return obj


def box(name, color, size, at, turn=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1, location=at, rotation=[math.radians(a) for a in turn])
    obj = bpy.context.object
    obj.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False)
    return finish(obj, name, color)


def cylinder(name, color, radius, depth, at, turn=(0, 0, 0), top=None):
    bpy.ops.mesh.primitive_cone_add(radius1=radius, radius2=radius if top is None else top, depth=depth, location=at,
                                    rotation=[math.radians(a) for a in turn], vertices=24)
    return finish(bpy.context.object, name, color)


def ball(name, color, radius, at):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=radius, location=at, segments=24, ring_count=16)
    bpy.ops.object.shade_smooth()
    return finish(bpy.context.object, name, color)


def rigid(obj, mass=None, bounce=0.0, friction=0.6, shape="BOX"):
    """A rigid body; without a mass it stands still, or moves by its keyframes."""
    with bpy.context.temp_override(object=obj, active_object=obj, selected_objects=[obj]):
        bpy.ops.rigidbody.object_add(type="PASSIVE" if mass is None else "ACTIVE")
    body = obj.rigid_body
    body.collision_shape, body.restitution, body.friction = shape, bounce, friction
    if mass is not None:
        body.mass = mass
    return obj


def keyframes(owner, path, values, interpolation="LINEAR"):
    """Keyframes of a property that is there already, constant or linear in between."""
    from bpy_extras import anim_utils

    for frame, value in values:
        if path.startswith("["):
            owner[path[2:-2]] = value
        else:
            setattr(owner, path, value)
        owner.keyframe_insert(path, frame=frame)
    data = owner.id_data.animation_data
    for curve in anim_utils.action_get_channelbag_for_slot(data.action, data.action_slot).fcurves:
        for key in curve.keyframe_points:
            key.interpolation = interpolation


def shelf(name, width, at, tilts_at):
    """A board on the wall that tips forward, and lets go of what is on it."""
    board = rigid(box(name, "dark", (width, 0.7, 0.05), at), friction=0.35)
    board.rigid_body.kinematic = True
    keyframes(board, "rotation_euler", [(tilts_at, (0, 0, 0)), (tilts_at + 20, (math.radians(35), 0, 0))])


def walker(start, speed=1.4, step_s=0.5, lift=0.10):
    """Somebody who walks along +X: a rig with a bone for each foot, which stays where it is put down."""
    rig = bpy.data.objects.new("Walker", bpy.data.armatures.new("Walker"))
    bpy.context.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    for side, y in (("L", 0.1), ("R", -0.1)):
        foot, leg = (rig.data.edit_bones.new(f"{part}.{side}") for part in ("foot", "leg"))
        foot.head, foot.tail = (0, y, 0.07), (0.22, y, 0.07)
        leg.head, leg.tail = (0, y, 0.86), (0, y, 0.12)
    bpy.ops.object.mode_set(mode="OBJECT")
    for side in "LR":
        stretch = rig.pose.bones[f"leg.{side}"].constraints.new("STRETCH_TO")
        stretch.target, stretch.subtarget = rig, f"foot.{side}"
    bpy.context.view_layer.update()
    for obj, bone in ((box("Shoe L", "dark", (0.28, 0.1, 0.09), (0.07, 0.1, 0.045)), "foot.L"),
                      (box("Shoe R", "dark", (0.28, 0.1, 0.09), (0.07, -0.1, 0.045)), "foot.R"),
                      (cylinder("Leg L", "blue", 0.07, 0.76, (0, 0.1, 0.48)), "leg.L"),
                      (cylinder("Leg R", "blue", 0.07, 0.76, (0, -0.1, 0.48)), "leg.R"),
                      (box("Body", "orange", (0.24, 0.42, 0.62), (0, 0, 1.17)), None),
                      (ball("Head", "skin", 0.13, (0, 0, 1.64)), None)):
        place = obj.matrix_world.copy()
        obj.parent = rig
        if bone:
            obj.parent_type, obj.parent_bone = "BONE", bone
        obj.matrix_world = place

    period, stride = 2 * step_s, 2 * step_s * speed
    keyframes(rig, "location", [(1, start), (FRAMES, Vector(start) + Vector((speed * (FRAMES - 1) / FPS, 0, 0)))])
    for side, late in (("L", 0.0), ("R", 0.5)):
        foot, path = rig.pose.bones[f"foot.{side}"], []
        for frame in range(1, FRAMES + 1):
            t = (frame - 1) / FPS / period + late
            phase = t % 1.0
            swing = max(0.0, (phase - 0.6) / 0.4)  # on the ground for 60 % of the time
            along = stride * (0.3 - phase + (swing if swing > 0 else 0.0))
            path.append((frame, foot.bone.matrix_local.to_3x3().inverted() @ Vector((along, 0, 4 * lift * swing * (1 - swing)))))
        keyframes(foot, "location", path)
    return rig


def buggy(start, off):
    """A small car that idles, is revved up once and drives off along -X at the frame ``off``."""
    car = box("Buggy", "red", (2.6, 1.3, 0.45), start)
    for obj in (box("Hood", "red", (0.8, 1.1, 0.25), (-0.75, 0, 0.33)), box("Seat", "dark", (0.5, 1.0, 0.7), (0.45, 0, 0.5)),
                cylinder("Exhaust", "tin", 0.06, 0.6, (1.45, 0.35, 0.0), (0, 90, 0)),
                *(cylinder(f"Wheel {i}", "dark", 0.33, 0.25, (x, y, -0.17), (90, 0, 0))
                  for i, (x, y) in enumerate(((-0.9, 0.75), (-0.9, -0.75), (0.9, 0.75), (0.9, -0.75))))):
        obj.parent = car
    path = [(1, Vector(start))]
    for frame in range(off, FRAMES + 1):
        path.append((frame, Vector(start) - Vector((2.6 * ((frame - off) / FPS) ** 2, 0, 0))))
    keyframes(car, "location", path)
    # 1 is the engine as it was made, 2700 revolutions a minute; the load is in dB
    revs = [(1, 0.42), (off - 45, 0.42), (off - 35, 1.1), (off - 15, 0.45), (off, 0.6), (off + 32, 1.5), (off + 36, 1.05),
            (off + 70, 1.6), (off + 74, 1.2), (FRAMES, 1.6)]
    load = [(1, -9.0), (off - 45, -9.0), (off - 38, -3.0), (off - 15, -9.0), (off, -3.0), (off + 10, 0.0), (FRAMES, 0.0)]
    car["rpm"], car["load"] = 1.0, 0.0
    keyframes(car, '["rpm"]', revs)
    keyframes(car, '["load"]', load)
    return car


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps, scene.frame_start, scene.frame_end = FPS, 1, FRAMES
    scene.render.resolution_x, scene.render.resolution_y = 1280, 720
    bpy.ops.rigidbody.world_add()
    scene.rigidbody_world.point_cache.frame_end = FRAMES

    camera = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
    scene.collection.objects.link(camera)
    camera.location, camera.rotation_euler, camera.data.lens = (0, -6.5, 1.7), (math.radians(89), 0, 0), 22
    scene.camera = camera
    sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
    sun.data.energy, sun.rotation_euler = 3, (math.radians(45), 0, math.radians(35))
    scene.collection.objects.link(sun)

    rigid(box("Ground", "concrete", (120, 60, 1), (0, 0, -0.5)), bounce=1.0, friction=0.9)
    rigid(box("Workshop", "brick", (16, 5, 4), (-2, 7, 2)), bounce=0.3)
    rigid(box("Door", "wood", (1.4, 0.1, 2.2), (-3.6, 4.48, 1.1)))
    rigid(box("Shed", "wood", (3, 3, 2.3), (6.2, 3.6, 1.15)))
    rigid(box("Shed Roof", "tin", (3.8, 3.6, 0.1), (6.0, 3.6, 2.75), (0, -14, 0)), bounce=0.6)

    bouncing = rigid(ball("Ball", "red", 0.16, (7.0, 2.6, 3.24)), 0.6, bounce=0.8, friction=0.4, shape="SPHERE")
    bouncing.rigid_body.angular_damping = bouncing.rigid_body.linear_damping = 0.02
    shelf("Shelf", 2.2, (-0.9, 4.1, 2.8), tilts_at=120)
    crates = [rigid(box(f"Crate {i + 1}", "wood", (0.55, 0.55, 0.55), at, (0, 0, turn)), 12, bounce=0.2, friction=friction)
              for i, (at, turn, friction) in enumerate((((-1.6, 4.1, 3.105), 4, 0.2), ((-0.3, 4.1, 3.105), -12, 0.9),
                                                        ((-0.95, 4.1, 3.105), 0, 0.6)))]
    shelf("Small Shelf", 1.3, (1.5, 4.1, 2.8), tilts_at=195)
    sheet = rigid(box("Sheet", "tin", (1.0, 0.6, 0.03), (1.5, 4.1, 2.845)), 4, bounce=0.35, friction=0.3)

    barrel = cylinder("Barrel", "dark", 0.3, 0.8, (-4.0, 0.5, 0.4))
    flame = cylinder("Flame", "flame", 0.24, 0.7, (-4.0, 0.5, 1.15), top=0.02)
    flame["sfx_occluder"] = barrel["sfx_occluder"] = False
    person, car = walker((-6.5, 1.6, 0)), buggy((3.3, -1.7, 0.5), off=290)
    air = bpy.data.objects.new("Air", None)
    scene.collection.objects.link(air)
    return {"ball": bouncing, "crates": crates, "sheet": sheet, "barrel": barrel, "walker": person, "car": car, "air": air}


def add_sounds(things, folder):
    """The sounds, with no frame for any of them."""
    def sound(name, **more):
        return {**starter.tag(name, folder), **more}

    tag.set_scene_settings(reverb="castle_courtyard", reverb_critical_m=14)  # as dry as most yards are (research, E25)
    tag.add_sound(things["ball"], **sound("ball", ref_distance=2))
    for crate in things["crates"]:  # one scale for all three: the fastest of them has the full volume
        tag.add_sound(crate, **sound("wood", ref_distance=2, contact_speed=7.0, group="crates"))
    tag.add_sound(things["sheet"], **sound("metal", ref_distance=2, group="crates"))
    for foot in ("foot.L", "foot.R"):
        tag.add_sound(things["walker"], bone=foot, **sound("footsteps_hard", contact_speed=1.0, group="steps"))
    tag.add_sound(things["car"], pitch_prop="rpm", gain_prop="load", **sound("engine", group="engine"))
    tag.add_sound(things["barrel"], offset=(0, 0, 0.6), **sound("fire", group="fire"))
    tag.add_sound(things["air"], **sound("wind", gain_db=-10))


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--save", default="out/yard/yard.blend")
    path = Path(p.parse_args(argv).save).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    add_sounds(build(), path.parent / starter.FOLDER)
    bpy.context.scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=str(path))
    print(f"saved {path}")
