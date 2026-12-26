"""Animated volume and pitch (FR-10), and sounds that are disabled in viewports, baked with Blender (marker
``blender``)."""

import json

import numpy as np
import pytest
import soundfile as sf
from test_blender_sources import CAMERA, blender

from soundstage.cli import main

from conftest import RATE, frequency, rms_db

pytestmark = pytest.mark.blender

HELPERS = """
import json
def link(o, to=None, at=(0, 5, 0)):
    (to or s.collection).objects.link(o)
    o.location = at
    return o
def empty(name, to=None, at=(0, 5, 0), **tag):
    o = link(bpy.data.objects.new(name, None), to, at)
    if tag:
        o["sfx"] = json.dumps([{"sample": SOUND, "occlusion": False, **tag}])
    return o
def speaker(name, **props):
    o = link(bpy.data.objects.new(name, bpy.data.speakers.new(name)))
    o.data.sound = bpy.data.sounds.load(SOUND, check_existing=True)
    o["sfx_loop"] = True
    for key, value in props.items():
        o[key] = value
    return o
def ramp(idb, path, first, last, at=(1, 60), index=-1):
    # a straight line over the shot
    for frame, value in zip(at, (first, last)):
        if path.startswith('['):
            idb[path[2:-2]] = value
        else:
            setattr(idb, path, value) if index < 0 else getattr(idb, path).__setitem__(index, value)
        idb.keyframe_insert(path, index=index, frame=frame)
    for curve in curves(idb):
        for point in curve.keyframe_points:
            point.interpolation = 'LINEAR'
def curves(idb):
    action, slot = idb.animation_data.action, idb.animation_data.action_slot
    return [c for layer in action.layers for strip in layer.strips for c in strip.channelbag(slot).fcurves]
"""


@pytest.fixture
def bake(tmp_path):
    """Build a scene from a few lines and bake it. Returns the manifest, the arrays and the folder."""

    def run(lines, sound, *options, name="shot"):
        path = tmp_path / f"{name}.blend"
        blender(f"SOUND = {sound!r}\n{CAMERA}{HELPERS}{lines}\nbpy.ops.wm.save_as_mainfile(filepath={str(path)!r})\n",
                tmp_path, name)
        out = tmp_path / name
        done = main(["bake", str(path), "--out", str(out), "--substeps", "1", "--set", "pad_seconds=0", *options])
        if done:
            return None, None, out
        with np.load(out / "scene.npz") as arrays:
            return json.loads((out / "scene.json").read_text()), dict(arrays), out

    return run


def curve(scene, arrays, sid, what):
    """The baked values of a source's volume or pitch."""
    source = next(s for s in scene["sources"] if s["id"] == sid)
    return arrays[f"src_{what}"][:, source["automation"]]


def test_volume_and_pitch_from_where_blender_has_them(bake, sine):
    scene, arrays, out = bake("""
o = speaker("Fade")
ramp(o.data, "volume", 0.0, 1.0)
ramp(o.data, "pitch", 1.0, 2.0)
strips = speaker("Strips")
ramp(strips.data, "volume", 0.0, 1.0)
data = strips.data.animation_data
action, slot = data.action, data.action_slot
data.action = None
strip = data.nla_tracks.new().strips.new("Fade", 1, action)
strip.action_slot = slot
driven = speaker("Driven", rpm=0.0)
ramp(driven, '["rpm"]', 0.0, 2.0)
driver = driven.data.driver_add("pitch").driver
driver.type = "SCRIPTED"
var = driver.variables.new()
var.name, var.targets[0].id, var.targets[0].data_path = "rpm", driven, '["rpm"]'
driver.expression = "rpm + 0.5"
speaker("Steady")

car = empty("Car", at=(0, 9, 0))
ramp(car, '["throttle"]', -20.0, 0.0)
engine = empty("Engine", gain_prop="throttle", pitch_prop="location[0]")
engine.parent = car
ramp(engine, "location", 0.0, 10.0, index=0)
empty("Bed", spatial=False, gain_prop="level")["level"] = -6.0

arm = bpy.data.armatures.new("Rig")
rig = link(bpy.data.objects.new("Rig", arm))
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
bone = arm.edit_bones.new("throttle")
bone.head, bone.tail = (0, 0, 0), (0, 0, 1)
bpy.ops.object.mode_set(mode="OBJECT")
rig.pose.bones["throttle"]["rpm"] = 1.5
rig["sfx"] = json.dumps([{"sample": SOUND, "pitch_prop": 'pose.bones["throttle"]["rpm"]'}])

asset = bpy.data.collections.new("Asset")
part = empty("Part", asset, at=(0, 0, 0), gain_prop="level")
part["level"] = -10.0
for i, own in enumerate((None, -3.0)):
    copy = empty(f"Copy{i}")
    copy.instance_type, copy.instance_collection = "COLLECTION", asset
    if own is not None:
        copy["level"] = own
""", sine)
    frames = np.arange(1, 61)
    along = (frames - 1) / 59

    def read(sid, what):
        return curve(scene, arrays, sid, what)

    assert read("Fade:speaker", "gain") == pytest.approx(along, abs=1e-5)
    assert read("Fade:speaker", "pitch") == pytest.approx(1 + along, abs=1e-5)
    assert read("Strips:speaker", "gain") == pytest.approx(along, abs=1e-5)
    assert read("Driven:speaker", "pitch") == pytest.approx(0.5 + 2 * along, abs=1e-5)
    assert read("Engine:0", "gain") == pytest.approx(10 ** ((20 * along - 20) / 20), rel=1e-4)
    assert read("Engine:0", "pitch") == pytest.approx(np.maximum(10 * along, 0.01), rel=1e-4)
    assert read("Bed:0", "gain") == pytest.approx(np.full(60, 10 ** (-6 / 20)), rel=1e-5)
    assert read("Rig:0", "pitch") == pytest.approx(np.full(60, 1.5))
    assert read("Copy0/Part:0", "gain") == pytest.approx(np.full(60, 10 ** (-10 / 20)), rel=1e-5)
    assert read("Copy1/Part:0", "gain") == pytest.approx(np.full(60, 10 ** (-3 / 20)), rel=1e-5)
    sources = {s["id"]: s for s in scene["sources"]}
    assert "automation" not in sources["Steady:speaker"] and arrays["src_gain"].shape == (60, len(sources) - 1)
    assert sources["Fade:speaker"]["gain_db"] == 0.0 and sources["Fade:speaker"]["pitch"] == 1.0
    assert "animated" not in "\n".join(scene["warnings"])

    # and to the ear: a fade that ends an octave up
    assert main(["render", str(out / "scene.json"), "-o", str(out / "fade.wav"), "--solo", "Fade:speaker",
                 "--set", "doppler_factor=0"]) == 0
    audio = sf.read(out / "fade.wav")[0]
    assert rms_db(audio[-RATE // 4:]) - rms_db(audio[RATE // 4:RATE // 2]) > 12
    assert frequency(audio[-RATE // 10:, 0]) == pytest.approx(2000 * (1 - 0.05 * 24 / 59 / 2), rel=0.01)


@pytest.mark.parametrize("name, message", [
    ("trottle", "gain_prop: no number 'trottle' on Hum, its data or its parents; did you mean throttle?"),
    ("sound", "gain_prop: no number 'sound' on Hum"),
])
def test_a_property_that_is_not_there_stops_the_bake(bake, sine, capsys, name, message):
    assert bake(f"o = empty('Hum', gain_prop={name!r})\no['throttle'], o['sound'] = 1.0, 'loud'", sine)[0] is None
    assert message in capsys.readouterr().err


def test_a_pitch_below_zero_is_said(bake, sine):
    scene, arrays, _ = bake("ramp(empty('Hum', pitch_prop='rpm'), '[\"rpm\"]', 1.0, -1.0)", sine)
    assert "Hum:0: its animated pitch goes below 0" in "\n".join(scene["warnings"])
    assert arrays["src_pitch"].min() == pytest.approx(0.01)


def test_culling_goes_by_the_animated_volume(bake, sine):
    scene, _, _ = bake("""
for name, x in (("Faded", -3), ("Loud", 0), ("Slow", 3)):
    o = empty(name, at=(x, 5, 0), occlusion=True, gain_prop="level", **(
        {"mode": "once", "frame": 1, "pitch_prop": "speed"} if name == "Slow" else {}))
    o["level"], o["speed"] = 0.0, 0.5
ramp(bpy.data.objects["Faded"], '["level"]', 0.0, -120.0, at=(20, 30))
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 2.5, 0))
bpy.context.object.scale = (20, 0.2, 5)
""", sine, "--set", "cull_db=-40")
    # rays for all until the one that fades is gone, at half the shot; the 2 s of the one-shot last 4 s at half speed
    behind = {sid: share for sid, ((_, share),) in scene["occlusion"]["blockers"].items()}
    assert behind == {"Loud:0": 1.0, "Slow:0": 1.0, "Faded:0": pytest.approx(0.45, abs=0.05)}


DISABLED = """
def far(name, to=None, **tag):
    o = empty(name, to, **tag)
    ramp(o, "location", 1.0, 60.0, index=0)
    return o
far("Plain", ref_distance=1)
far("Off", ref_distance=1).hide_viewport = True
o = far("Blinks", ref_distance=1)
for frame, off in ((1, False), (20, True), (50, False)):
    o.hide_viewport = off
    o.keyframe_insert("hide_viewport", frame=frame)
outer, inner = bpy.data.collections.new("Outer"), bpy.data.collections.new("Inner")
s.collection.children.link(outer)
outer.children.link(inner)
far("Within", inner, ref_distance=1)
outer.hide_viewport = True
asset = bpy.data.collections.new("Asset")
part = empty("Part", asset, at=(0, 0, 0), ref_distance=1)
part.hide_viewport = True
asset.hide_viewport = True
copy = far("Copy")
copy.instance_type, copy.instance_collection = "COLLECTION", asset
copy.hide_set(True)
cam.hide_viewport = True
ramp(cam, "location", 0.0, 59.0, index=1)
"""


def test_what_is_disabled_in_viewports_is_followed_all_the_same(bake, sine, tmp_path):
    scene, arrays, _ = bake(DISABLED, sine)
    tracks = {s["id"]: arrays["src_pos"][:, s["track"], 0] for s in scene["sources"]}
    assert set(tracks) == {"Plain:0", "Off:0", "Blinks:0", "Within:0", "Copy/Part:0"}
    for sid, x in tracks.items():
        assert x == pytest.approx(np.arange(1, 61), abs=1e-4), sid
    assert arrays["listener_matrix"][:, 1, 3] == pytest.approx(np.arange(60), abs=1e-4)

    assert main(["scan", str(tmp_path / "shot.blend"), "--out", str(tmp_path / "scan.json")]) == 0
    assert "Off" in (tmp_path / "scan.json").read_text()
