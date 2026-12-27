"""Sources that are in full motion from the first frame of a shot on, baked with Blender (marker ``blender``)."""

import json
import subprocess
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from soundstage.cli import main

from conftest import RATE, frequency

REPO = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.blender

SCENE = """
import bpy, sys
sys.path.insert(0, {repo!r})
from soundstage.blender import tag
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)
s = bpy.context.scene
s.render.fps, s.frame_start, s.frame_end = 24, 1, 48
cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
s.collection.objects.link(cam)
s.camera = cam
cam.rotation_euler = (1.5707963, 0, 0)  # looking along +Y

def moving(name, keys, interpolation="LINEAR"):
    e = bpy.data.objects.new(name, None)
    s.collection.objects.link(e)
    for f, x in keys:
        e.location = (x, 100, 0)
        e.keyframe_insert("location", frame=f)
    for curve in e.animation_data.action.layers[0].strips[0].channelbag(e.animation_data.action_slot).fcurves:
        for key in curve.keyframe_points:
            key.interpolation = interpolation
    tag.add_sound(e, {sample!r}, occlusion=name in ("Car", "Early"))

moving("Car", [(1, -60), (49, 0)])  # 30 m/s
moving("Early", [(-191, -300), (49, 0)])  # the same, on its way for eight seconds
moving("Eased", [(1, -60), (49, 0)], "BEZIER")
moving("Later", [(21, -60), (45, -30)])
bpy.ops.mesh.primitive_cube_add(size=1, location=(-36, 50, 0))  # hides the track from x = -76 to -68 m
bpy.context.object.scale = (4, 1, 20)
bpy.ops.wm.save_as_mainfile(filepath={path!r})
"""


BODIES = """
import bpy, sys
sys.path.insert(0, {repo!r})
from soundstage.blender import tag
s = bpy.context.scene
s.render.fps, s.frame_start, s.frame_end = 24, 1, 48
bpy.data.objects.remove(bpy.data.objects["Cube"])
s.camera.location, s.camera.rotation_euler = (0, 0, 0), (1.5707963, 0, 0)

def moving(name, x, y, speed, size):
    bpy.ops.mesh.primitive_cube_add(size=1)
    o = bpy.context.object
    o.name, o.scale = name, size
    for f in ({start}, 49):
        o.location = (x + speed * (f - 1) / 24, y, 0)
        o.keyframe_insert("location", frame=f)
    for curve in o.animation_data.action.layers[0].strips[0].channelbag(o.animation_data.action_slot).fcurves:
        for key in curve.keyframe_points:
            key.interpolation = "LINEAR"
    return o

tag.add_sound(moving("Racer", -130, 10, 60, (4, 2, 1)), {sample!r})
tag.add_sound(moving("Car", -60, 100, 30, (4, 2, 1)), {sample!r})
moving("Truck", -54, 60, 30, (12, 3, 8))  # hides the car now and then
bpy.ops.wm.save_as_mainfile(filepath={path!r})
"""


@pytest.fixture(scope="module")
def blend(tmp_path_factory):
    folder = tmp_path_factory.mktemp("runup")
    sf.write(folder / "tone.wav", 0.5 * np.sin(2 * np.pi * 1000 * np.arange(10 * RATE) / RATE), RATE, subtype="FLOAT")
    script, path = folder / "scene.py", folder / "scene.blend"
    script.write_text(SCENE.format(repo=str(REPO), sample=str(folder / "tone.wav"), path=str(path)))
    subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(script)],
                   check=True, capture_output=True)
    return path


def bake(blend: Path, out: Path, *args: str) -> tuple[dict, dict, dict]:
    assert main(["bake", "--verbose", str(blend), "--out", str(out), "--pad", "1", *args]) == 0
    manifest, arrays = json.loads((out / "scene.json").read_text()), np.load(out / "scene.npz")
    tracks = {s["object"]: s["track"] for s in manifest["sources"]}
    return manifest, arrays, tracks


def test_a_source_in_motion_from_the_first_frame_on(blend, tmp_path, capfd):
    manifest, arrays, tracks = bake(blend, tmp_path)
    assert manifest["motion"]["continued"] == ["Car:0"]
    assert "followed straight back before it: 1 sound source" in "".join(capfd.readouterr())
    pos, before = arrays["src_pos"], arrays["frames"] < 1
    np.testing.assert_allclose(pos[:, tracks["Car"]], pos[:, tracks["Early"]], atol=1e-4)
    assert np.all(pos[before][:, [tracks["Eased"], tracks["Later"]], 0] == -60)
    # what is heard at the first frame was emitted 0.36 s earlier, at x = -71 m, most of it behind the wall
    seen = arrays["src_visibility"][arrays["vis_frames"] >= 1]
    np.testing.assert_allclose(seen[:, tracks["Car"]], seen[:, tracks["Early"]], atol=1e-6)
    assert seen[0, tracks["Car"]].max() < 0.7 and seen[-1, tracks["Car"]].min() == 1.0


def test_bodies_and_obstacles_come_along(tmp_path):
    """What hides a source, its own body included, was in motion before the first frame as well."""
    sf.write(tmp_path / "tone.wav", np.ones(RATE) * 0.1, RATE)
    seen = []
    for start in (1, -191):
        script, path = tmp_path / "scene.py", tmp_path / f"scene{start}.blend"
        script.write_text(BODIES.format(repo=str(REPO), sample=str(tmp_path / "tone.wav"), path=str(path), start=start))
        subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(script)],
                       check=True, capture_output=True)
        manifest, arrays, tracks = bake(path, tmp_path / f"bake{start}")
        assert manifest["motion"]["continued"] == (["Car:0", "Racer:0"] if start == 1 else [])
        seen.append(arrays["src_visibility"][arrays["vis_frames"] >= 1][:, [tracks["Racer"], tracks["Car"]]])
        assert arrays["vis_frames"][arrays["vis_frames"] >= 1][0] == 1.0
    np.testing.assert_allclose(seen[0], seen[1], atol=1e-6)
    assert seen[0][:, 0].min() == 1.0 and seen[0][:, 1].min() == 0.0 and seen[0][:, 1].max() == 1.0


def test_its_pitch_is_there_from_the_start(blend, tmp_path):
    bake(blend, tmp_path)
    for name in ("Car", "Early"):
        assert main(["render", str(tmp_path / "scene.json"), "-o", str(tmp_path / f"{name}.wav"), "--solo", name,
                     "--set", "reverb=none"]) == 0
    car, early = (sf.read(tmp_path / f"{name}.wav")[0].mean(axis=1) for name in ("Car", "Early"))
    assert frequency(car[:RATE // 5]) == pytest.approx(1000 / (1 - 30 * 0.56 / 343), rel=0.01)
    assert frequency(car[:RATE // 5]) == pytest.approx(frequency(early[:RATE // 5]), rel=5e-4)


def test_what_starts_within_the_scene_stays_where_it_is_seen(blend, tmp_path):
    """Frames 31 to 48 only: the padding reaches back to frame 7, and the picture shows ``Later`` standing until 21."""
    manifest, arrays, tracks = bake(blend, tmp_path / "part", "--frames", "31-48")
    assert manifest["motion"]["continued"] == []
    assert np.all(arrays["src_pos"][arrays["frames"] <= 21][:, tracks["Later"], 0] == -60)
    manifest, arrays, tracks = bake(blend, tmp_path / "shot", "--frames", "21-48")  # a shot of its own
    assert manifest["motion"]["continued"] == ["Car:0", "Later:0"]
    assert arrays["src_pos"][0, tracks["Later"], 0] == pytest.approx(-90, abs=1e-3)
