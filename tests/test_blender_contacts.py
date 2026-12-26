"""Sounds at contacts (mode "contact"), on motions whose answer is known (marker ``blender``)."""

import numpy as np
import pytest
from test_blender_animated import bake  # noqa: F401
from test_blender_sources import blender

from soundstage.cli import main

pytestmark = pytest.mark.blender

G, FPS = 9.81, 24

HELPERS = """
from mathutils import Matrix, Vector
from math import cos, pi, radians, sin, sqrt
def sfx(o, **tag):
    o["sfx"] = json.dumps([{"sample": SOUND, "occlusion": False, "mode": "contact", **tag}])
    return o
def named(name):
    o = bpy.context.object
    o.name = o.data.name = name
    return o
def box(name, size, at):
    bpy.ops.mesh.primitive_cube_add(size=1, location=at)
    o = named(name)
    o.data.transform(Matrix.Diagonal((*size, 1)))
    return o
def ball(name, radius, at):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=radius, location=at, segments=32, ring_count=16)
    return named(name)
def floor(name="Floor", at=(0, 0, 0), size=40):
    bpy.ops.mesh.primitive_plane_add(size=size, location=at)
    return named(name)
def key(o, path, values):
    # exact values at every quarter of a frame, so that the motion between keys is the one that is meant
    for f, value in values:
        setattr(o, path, value)
        o.keyframe_insert(path, frame=f)
    for c in curves(o):
        for point in c.keyframe_points:
            point.interpolation = "LINEAR"
def quarters(first, last):
    return [first + i / 4 for i in range((last - first) * 4 + 1)]
"""


@pytest.fixture
def touch(bake, sine):  # noqa: F811
    """Bake a few lines with the helpers; returns the sources by id, and the manifest."""

    def run(lines, *options, name="shot"):
        scene, _, _ = bake(HELPERS + lines, sine, "--substeps", "4", *options,
                           name=name)
        return {s["id"].split(":")[0]: s for s in scene["sources"]}, scene

    return run


def test_simulated_balls_and_boxes(touch):
    got, scene = touch("""
s.gravity = (0, 0, -9.81)
ground = floor()
bpy.ops.rigidbody.object_add(type="PASSIVE")
ground.rigid_body.restitution = 1.0
ground.rigid_body.collision_shape = "BOX"
for name, height, restitution in (("Ball", 2.0, 0.7), ("Stone", 1.0, 0.0)):
    o = sfx(ball(name, 0.2, (len(name) - 4, 5, height + 0.2)))
    bpy.ops.rigidbody.object_add()
    o.rigid_body.restitution, o.rigid_body.collision_shape = restitution, "SPHERE"
    o.rigid_body.linear_damping = o.rigid_body.angular_damping = 0.0
    o.rigid_body.use_margin = True
    o.rigid_body.collision_margin = 0.0
""")
    ball, stone = got["Ball"], got["Stone"]
    v = np.sqrt(2 * G * 2.0)
    fall = v / G
    assert ball["mode"] == "once" and len(ball["frame"]) >= 3
    assert ball["contacts"]["with"] == ["Floor"] * len(ball["frame"])
    assert ball["frame"][0] == pytest.approx(1 + fall * FPS, abs=1.0)
    assert ball["contacts"]["speed"][0] == pytest.approx(v, rel=0.08)
    # every bounce is as much slower as the ball springs back; the time between two is that of its flight
    speeds = np.array(ball["contacts"]["speed"])
    assert speeds[1:3] / speeds[:2] == pytest.approx([0.7, 0.7], rel=0.12)
    assert np.diff(ball["frame"])[:2] / FPS == pytest.approx(2 * speeds[1:3] / G, rel=0.12)
    assert ball["frame_gain_db"] == pytest.approx(20 * np.log10(speeds / speeds.max()), abs=0.02)
    assert len(stone["frame"]) == 1
    assert stone["contacts"]["speed"][0] == pytest.approx(np.sqrt(2 * G), rel=0.1)


def test_what_rolls_makes_no_contacts_and_what_topples_makes_one(touch):
    got, scene = touch("""
floor()
roll = sfx(ball("Roll", 0.3, (0, 5, 0.3)))
key(roll, "location", [(1, (-5, 5, 0.3)), (60, (5, 5, 0.3))])
roll.rotation_mode = "XYZ"
key(roll, "rotation_euler", [(1, (0, 0, 0)), (60, (0, 10 / 0.3, 0))])
bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=0.35, depth=0.2, rotation=(pi / 2, 0, 0))
wheel = sfx(named("Wheel"))
bpy.ops.object.transform_apply(rotation=True)
low = 0.35 * cos(pi / 12)
def at(turn):
    # on its corners, as a wheel with twelve of them rolls
    a = (turn + pi / 12) % (pi / 6) - pi / 12
    return 0.35 * cos(a)
key(wheel, "location", [(f, (0.35 * (f - 1) / 5, 8, at((f - 1) / 5))) for f in quarters(1, 60)])
wheel.rotation_mode = "XYZ"
key(wheel, "rotation_euler", [(f, (0, (f - 1) / 5, 0)) for f in quarters(1, 60)])
# a pole of 8 m that falls over its foot, faster and faster, and lies there
pole = sfx(box("Pole", (0.2, 0.2, 8), (0, 0, 0)))
pole.data.transform(Matrix.Translation((0, 0, 4)))
pole.location = (-3, 12, 0)
pole.rotation_mode = "XYZ"
key(pole, "rotation_euler", [(f, (0, pi / 2 * min((f - 1) / 36, 1) ** 2, 0)) for f in quarters(1, 60)])
# a box of 1 m that is tipped over its edge three times, resting in between
crate = sfx(box("Crate", (1, 1, 1), (0, 0, 0)))
crate.rotation_mode = "QUATERNION"
places, turns = [], []
for f in quarters(1, 60):
    n, part = divmod((f - 1) / 18, 1)
    angle = pi / 2 * min(part / 0.75, 1) ** 2 if n < 3 else 0
    edge = Vector((min(n, 3) + 0.5, 3, 0))
    turn = Matrix.Rotation(angle, 4, "Y")
    places.append((f, edge + turn @ Vector((-0.5, 0, 0.5))))
    turns.append((f, (turn @ Matrix.Rotation(pi / 2 * min(n, 3), 4, "Y")).to_quaternion()))
key(crate, "location", places)
key(crate, "rotation_quaternion", turns)
""")
    said = "\n".join(scene["warnings"])
    assert "Roll:0: contact: it never lands faster than contact_min_speed 0.1 m/s" in said and "Roll" not in got
    assert "Wheel:0: contact: it never lands faster than contact_min_speed" in said and "Wheel" not in got
    pole = got["Pole"]
    assert pole["frame"] == pytest.approx([37], abs=0.5)
    assert pole["contacts"]["speed"] == pytest.approx([8 * np.pi / 36 * FPS], rel=0.05)  # of its tip
    crate = got["Crate"]
    assert crate["frame"] == pytest.approx([1 + 13.5, 19 + 13.5, 37 + 13.5], abs=0.5)
    assert crate["contacts"]["speed"] == pytest.approx([1.0 * np.pi / 13.5 * FPS] * 3, rel=0.1)


CHARACTER = """
def character(name, at):
    # two boxes on two leg bones, a foot below each, skinned; the feet are 3 cm above the origin's height
    arm = bpy.data.armatures.new(name)
    rig = link(bpy.data.objects.new(name, arm), at=at)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    for side, x in (("L", 0.1), ("R", -0.1)):
        leg = arm.edit_bones.new("leg." + side)
        leg.head, leg.tail = (x, 0, 1.0), (x, 0, 0.1)
        foot = arm.edit_bones.new("foot." + side)
        foot.head, foot.tail, foot.parent = (x, 0, 0.1), (x, 0.2, 0.05), leg
    bpy.ops.object.mode_set(mode="OBJECT")
    verts, faces, groups = [], [], {}
    for side, x in (("L", 0.1), ("R", -0.1)):
        for part, lo, hi in (("leg." + side, (x - 0.05, -0.05, 0.1), (x + 0.05, 0.05, 1.0)),
                             ("foot." + side, (x - 0.05, -0.05, 0.0), (x + 0.05, 0.2, 0.1))):
            n = len(verts)
            verts += [(a, b, c) for a in (lo[0], hi[0]) for b in (lo[1], hi[1]) for c in (lo[2], hi[2])]
            faces += [tuple(n + i for i in f) for f in ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4),
                                                       (1, 5, 7, 3))]
            groups[part] = range(n, n + 8)
    mesh = bpy.data.meshes.new(name + "Skin")
    mesh.from_pydata(verts, [], faces)
    skin = link(bpy.data.objects.new(name + "Skin", mesh), at=(0, 0, 0))
    skin.parent = rig
    for part, indices in groups.items():
        skin.vertex_groups.new(name=part).add(list(indices), 1.0, "REPLACE")
    skin.modifiers.new("Armature", "ARMATURE").object = rig
    return rig
def walk(rig, first, steps, lift=0.15, climb=0.0, stride=0.0):
    # the legs go up and come down in turn, 12 frames each, with Blender's eased keyframes
    for side in "LR":
        bone = rig.pose.bones["leg." + side]
        ahead = bone.bone.matrix_local.to_3x3().inverted() @ Vector((0, 1, 0))
        forward = max(range(3), key=lambda axis: abs(ahead[axis]))
        z = y = 0.0
        for i in range(steps):
            if "LR"[i % 2] == side:
                f, up, on = first + 12 * i, climb * (i + 1), stride * (i + 1)
                for frame, height in ((f, z), (f + 6, max(z, up) + lift), (f + 12, up)):
                    bone.location[1] = -height  # the bone's Y points down
                    bone.keyframe_insert("location", index=1, frame=frame)
                for frame, way in ((f + 3, y), (f + 9, on)):
                    bone.location[forward] = way * ahead[forward]
                    bone.keyframe_insert("location", index=forward, frame=frame)
                z, y = up, on
"""


def test_the_steps_of_a_character(touch):
    got, scene = touch(CHARACTER + """
floor()
rig = character("Walker", (0, 5, 0))
walk(rig, 1, 4)
tags = [{"sample": SOUND, "occlusion": False, "mode": "contact", "bone": "foot." + side, "id": side} for side in "LR"]
rig["sfx"] = json.dumps(tags)
# the same with a speaker on the bone, and an empty at the sole that is not quite on the floor
spk = speaker("Heel", sfx_mode="contact")
del spk["sfx_loop"]
spk.parent, spk.parent_type, spk.parent_bone = rig, "BONE", "foot.L"
spk.location = (0, 0, 0)
sole = sfx(link(bpy.data.objects.new("Sole", None), at=(0, 0, -0.17)))
sole.parent, sole.parent_type, sole.parent_bone = rig, "BONE", "foot.R"
# up a flight of stairs, 20 cm each
climber = character("Climber", (4, 5, 0))
walk(climber, 1, 4, climb=0.2, stride=0.4)
for i in range(1, 5):
    box(f"Tread{i}", (1, 0.4, 0.05), (4, 5.075 + 0.4 * i, 0.2 * i - 0.025))
climber["sfx"] = json.dumps([{"sample": SOUND, "occlusion": False, "mode": "contact", "bone": "foot." + side,
                              "id": "up" + side} for side in "LR"])
""")
    for sid, frames in (("L", [13, 37]), ("R", [25, 49]), ("Heel", [13, 37])):
        assert got[sid]["frame"] == pytest.approx(frames, abs=1.5), sid
        assert got[sid]["contacts"]["with"] == ["Floor", "Floor"], sid
        assert got[sid]["frame_gain_db"] == pytest.approx([0, 0], abs=0.3), sid
    assert got["Sole"]["frame"] == pytest.approx([25, 49], abs=1.5)
    # the fastest part of an eased way down of 15 cm in 6 frames is half as fast again as the mean
    assert got["L"]["contacts"]["speed"] == pytest.approx([1.5 * 0.15 / 6 * FPS] * 2, rel=0.1)
    for sid, frames, treads in (("upL", [13, 37], ["Tread1", "Tread3"]), ("upR", [25, 49], ["Tread2", "Tread4"])):
        assert got[sid]["frame"] == pytest.approx(frames, abs=1.5), sid
        assert got[sid]["contacts"]["with"] == treads, sid
        assert got[sid]["contacts"]["speed"] == pytest.approx([1.5 * 0.15 / 6 * FPS] * 2, rel=0.1), sid


def test_a_hammer_on_a_nail_and_a_table_that_comes_up(touch):
    got, scene = touch("""
floor()
nail = box("Nail", (0.01, 0.01, 0.1), (0.05, 5, 1.05))
hammer = sfx(box("Hammer", (0.3, 0.2, 0.1), (0, 5, 1.15)), contact_with="Nail")
strokes = [(1, 1.45), (7, 1.45), (13, 1.15), (14, 1.15), (25, 1.45), (37, 1.15), (38, 1.15), (49, 1.45), (60, 1.45)]
key(hammer, "location", [(f, (0, 5, z)) for f, z in strokes])
# nothing of the cup moves, the table does
cup = sfx(ball("Cup", 0.05, (3, 5, 1.0)))
table = box("Table", (1, 1, 0.05), (3, 5, 0.5))
key(table, "location", [(1, (3, 5, 0.425)), (25, (3, 5, 0.925)), (60, (3, 5, 0.925))])
""")
    hammer, cup = got["Hammer"], got["Cup"]
    assert hammer["contacts"]["with"] == ["Nail", "Nail"]
    assert hammer["frame"] == pytest.approx([13, 37], abs=0.3)
    assert hammer["contacts"]["speed"] == pytest.approx([0.3 / 6 * FPS, 0.3 / 12 * FPS], rel=0.03)
    assert hammer["frame_gain_db"] == pytest.approx([0, -6.02], abs=0.2)
    assert cup["contacts"]["with"] == ["Table"]
    assert cup["frame"] == pytest.approx([25], abs=0.5)
    assert cup["contacts"]["speed"] == pytest.approx([0.5 / 24 * FPS], rel=0.05)


def test_on_a_slope_only_the_way_towards_it_counts(touch):
    got, scene = touch("""
hill = floor("Hill")
hill.rotation_euler = (0, radians(30), 0)
down, up = Vector((cos(radians(30)), 0, -sin(radians(30)))), Vector((sin(radians(30)), 0, cos(radians(30))))
for name, y, places in (("Slides", 5, [(1, -2 * down), (49, 2 * down), (60, 2 * down)]),
                        ("Drops", 8, [(1, Vector((0, 0, 1))), (25, Vector()), (60, Vector())])):
    o = sfx(box(name, (0.4, 0.4, 0.4), (0, 0, 0)))
    o.rotation_euler = (0, radians(30), 0)
    key(o, "location", [(f, place + 0.2 * up + Vector((0, y, 0))) for f, place in places])
""")
    assert "Slides:0: contact: it never lands faster than contact_min_speed" in "\n".join(scene["warnings"])
    assert got["Drops"]["frame"] == pytest.approx([25], abs=0.3)
    assert got["Drops"]["contacts"]["speed"] == pytest.approx([1.0 * np.cos(np.radians(30))], rel=0.03)


def test_what_is_and_what_is_not_ground(touch):
    got, scene = touch("""
def drop(name, x, height=1.0, **tag):
    o = sfx(box(name, (0.4, 0.4, 0.4), (x, 5, 0)), **tag)
    key(o, "location", [(1, (x, 5, height + 0.2)), (25, (x, 5, 0.2)), (60, (x, 5, 0.2))])
    return o
# a floor of tiles that a collection holds and an empty shows; fog and a helper in the way
tiles = bpy.data.collections.new("Tiles")
tile = box("Tile", (1, 1, 0.1), (0, 0, -0.05))
tile.users_collection[0].objects.unlink(tile)
tiles.objects.link(tile)
for i in range(-4, 5):
    show = link(bpy.data.objects.new(f"Show{i}", None), at=(i, 5, 0))
    show.instance_type, show.instance_collection = "COLLECTION", tiles
drop("OnTiles", 0)
fog = box("Fog", (1, 1, 0.6), (2, 5, 0.3))
fog.data.materials.append(bpy.data.materials.new("Fog"))
fog.active_material.use_nodes = True
nodes = fog.active_material.node_tree
nodes.nodes.clear()
nodes.links.new(nodes.nodes.new("ShaderNodeVolumePrincipled").outputs[0],
                nodes.nodes.new("ShaderNodeOutputMaterial").inputs["Volume"])
drop("InFog", 2)
box("Helper", (1, 1, 0.6), (-2, 5, 0.3)).hide_render = True
drop("Through", -2)
# a cart that a group of parts makes up lands as one, and its cargo is no ground for it
cart = link(bpy.data.objects.new("Cart", None), at=(4, 5, 1))
for name, z in (("Bed", 0.5), ("Cargo", 0.8), ("Axle", 0.1)):
    box(name, (0.3, 0.3, 0.2), (0, 0, z)).parent = cart
sfx(cart)
key(cart, "location", [(1, (4, 5, 1)), (13, (4, 5, 0)), (60, (4, 5, 0))])
# outside of everything
o = drop("Lost", 100)
short = drop("Short", 3.2)
key(short, "location", [(1, (3, 5, 1.7)), (25, (3, 5, 0.7)), (60, (3, 5, 0.7))])
""")
    for name in ("OnTiles", "InFog", "Through"):
        assert got[name]["contacts"]["with"] == ["Tile"], name
        assert got[name]["frame"] == pytest.approx([25], abs=0.3), name
        assert got[name]["contacts"]["speed"] == pytest.approx([1.0], rel=0.03), name
    assert got["Cart"]["frame"] == pytest.approx([13], abs=0.3)
    assert got["Cart"]["contacts"]["speed"] == pytest.approx([2.0], rel=0.03)
    said = "\n".join(scene["warnings"])
    assert "Lost:0: contact: there is nothing below it in this shot" in said
    assert "Short:0: contact: it touches nothing, the closest it comes to Tile is 0.5 m, at frame 25" in said


def test_settings_of_contacts(touch, capsys):
    got, scene = touch("""
floor()
for i, tag in enumerate(({}, {"contact_speed": 2.0}, {"contact_level": 0}, {"contact_level": 2}, {"contact_min_speed": 0.7},
                         {"spatial": False}, {"variants": [SOUND], "gain_jitter_db": 2})):
    o = sfx(box(f"Box{i}", (0.4, 0.4, 0.4), (i - 3, 5, 0)), **tag)
    heights = [(1, 1.2), (25, 0.2), (30, 0.2), (31, 0.7), (55, 0.2), (60, 0.2)]
    key(o, "location", [(f, (i - 3, 5, z)) for f, z in heights])
""")
    assert "touching Floor at 0.5 to 1 m/s" in capsys.readouterr().out
    levels = [got[f"Box{i}"]["frame_gain_db"] for i in range(7)]
    assert [len(x) for x in levels] == [2, 2, 2, 2, 1, 2, 2]
    for level, known in zip(levels, ([0, -6.02], [-6.02, -12.04], [0, 0], [0, -12.04], [0], [0, -6.02], [0, -6.02])):
        assert level == pytest.approx(known, abs=0.25)


def test_what_a_source_names_has_to_be_there(tmp_path, sine, capsys):
    from test_blender_animated import CAMERA
    from test_blender_animated import HELPERS as MORE

    path = tmp_path / "names.blend"
    blender(f"""
SOUND = {sine!r}
{CAMERA}{MORE}{HELPERS}
floor()
sfx(box("One", (1, 1, 1), (0, 5, 0)), bone="hand")
sfx(box("Two", (1, 1, 1), (0, 5, 0)), contact_with="Flor")
sfx(box("Three", (1, 1, 1), (0, 5, 0)), contact_with="Camera")
sfx(box("Four", (1, 1, 1), (0, 5, 0)), frame=3)
arm = bpy.data.armatures.new("Rig")
rig = link(bpy.data.objects.new("Rig", arm))
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
arm.edit_bones.new("hand.L").tail = (0, 0, 1)
bpy.ops.object.mode_set(mode="OBJECT")
sfx(rig, bone="hand")
bpy.ops.wm.save_as_mainfile(filepath={str(path)!r})
""", tmp_path, "names")
    assert main(["bake", str(path), "--out", str(tmp_path / "out")])
    said = "".join(capsys.readouterr())
    for line in ("One[0]: bone: One is no armature, and none deforms it or is among its parents",
                 "Two[0]: contact_with: no object or collection 'Flor'; did you mean Floor",
                 "Three[0]: contact_with: Cam", "Four[0]: frame: not for mode 'contact'",
                 "Rig[0]: bone: Rig has no bone 'hand'; did you mean hand.L"):
        assert line in said, said
