"""``--keep-motion``: a bake that takes over what the last one has worked out (marker ``blender``)."""

import json

import numpy as np
import pytest
from test_blender_sources import CAMERA, blender

from soundstage.cli import main

pytestmark = pytest.mark.blender

SHOT = """
def cube(name, size, at, **tag):
    bpy.ops.mesh.primitive_cube_add(size=1, location=at)
    o = bpy.context.object
    o.name, o.scale = name, size
    if tag:
        o["sfx"] = json.dumps([{"sample": SOUND, **tag}])
    return o
s.gravity = (0, 0, -9.81)
floor, ball = cube("Floor", (40, 40, 1), (0, 0, -3)), cube("Ball", (0.4, 0.4, 0.4), (1, 8, 0), mode="contact")
floor["sfx_ground"] = "grass"
for o, kind in ((floor, "PASSIVE"), (ball, "ACTIVE")):
    bpy.context.view_layer.objects.active = o
    bpy.ops.rigidbody.object_add(type=kind)
cube("Still", (0.3, 0.3, 0.3), (3, 8, 0), mode="contact")
wall = cube("Wall", (3, 0.2, 5), (0, 10, 0))
ship = cube("Ship", (1, 1, 1), (-8, 20, 0), ref_distance=5.0)
for frame, x in ((1, -8), (48, 8)):
    ship.location.x = x
    ship.keyframe_insert("location", frame=frame)
bpy.ops.object.speaker_add(location=(0, 5, 1))
hum = bpy.context.object
hum.name, hum.data.sound, hum["sfx_loop"] = "Hum", bpy.data.sounds.load(SOUND), True
for frame, volume in ((1, 1.0), (48, 0.2)):
    hum.data.volume = volume
    hum.data.keyframe_insert("volume", frame=frame)
s["sfx_settings"] = json.dumps({"pad_seconds": 0.5})
"""


@pytest.fixture
def bake(tmp_path, sine, capsys):
    """Bake the shot into a folder with some options. Returns the manifest, the arrays and what was said."""
    path = tmp_path / "shot.blend"
    blender(f"import json\nSOUND = {sine!r}\n{CAMERA}{SHOT}\nbpy.ops.wm.save_as_mainfile(filepath={str(path)!r})\n",
            tmp_path, "shot")

    def run(folder, *options):
        out = tmp_path / folder
        assert main(["bake", str(path), "--frames", "1-48", "--out", str(out), *options]) == 0
        with np.load(out / "scene.npz") as arrays:
            return json.loads((out / "scene.json").read_text()), dict(arrays), "".join(capsys.readouterr())

    return run


def without_times(manifest):
    motion = {k: v for k, v in manifest["motion"].items() if k == "warnings"}
    return {**{k: v for k, v in manifest.items() if k != "created"}, "motion": motion}


def same(a, b):
    assert set(a) == set(b)
    for key in a:
        assert np.array_equal(a[key], b[key], equal_nan=True), key


def test_changed_sounds_on_the_motion_of_the_last_bake(bake, tmp_path, capsys):
    first, arrays, said = bake("a")
    assert "running the simulations" in said and "following 4 sound sources" in said
    assert first["warnings"] == first["motion"]["warnings"] and "Still:0: contact: it touches nothing" in first["warnings"][0]
    assert first["sources"][0]["contacts"]["with"][0] == "Floor" and first["occlusion"]["blockers"]["Ship:0"][0][0] == "Wall"
    assert first["ground"]["under"]["Ship:0"] == [["Floor", 1.0]] and np.isfinite(arrays["src_ground"]).any()

    changes = [x for text in ("Ship.gain_db=-9", "Ship.occlusion_mode=occlusion", "Ball.contact_level=2", "Ball.contact_speed=20",
                              "Hum.pitch=1.5", "Hum.occlusion=false", "reverb=forest") for x in ("--set", text)]
    written = (tmp_path / "a" / "scene.npz").stat().st_mtime_ns
    kept, _, said = bake("a", "--keep-motion", *changes)
    assert "keeping the motion of the bake of 20" in said and "following" not in said and "simulations" not in said
    assert (tmp_path / "a" / "scene.npz").stat().st_mtime_ns == written \
        and kept["motion"]["baked"] == first["motion"]["baked"]
    whole, same_arrays, _ = bake("b", *changes)
    assert without_times(kept) == without_times(whole)
    assert kept["sources"][0]["frame_gain_db"] != first["sources"][0]["frame_gain_db"]
    same({k: v for k, v in arrays.items() if k != "src_visibility"}, {k: v for k, v in same_arrays.items() if k != "src_visibility"})

    # one sound less, and all of them as they were
    fewer, _, said = bake("a", "--keep-motion", "--set", "Ball.muted=true")
    assert "keeping" in said and [s["id"] for s in fewer["sources"]] == ["Ship:0", "Hum:speaker"]
    assert [s["track"] for s in fewer["sources"]] == [s["track"] for s in first["sources"][1:]]
    assert main(["render", str(tmp_path / "a" / "scene.json"), "-o", str(tmp_path / "mix.wav"), "--frames", "1-5"]) == 0
    capsys.readouterr()
    again, _, said = bake("a", "--keep-motion")
    assert "keeping" in said and without_times(again) == without_times(first)


def test_a_sound_that_is_new(bake):
    bake("a", "--set", "Ball.muted=true")
    _, _, said = bake("a", "--keep-motion")
    assert "the motion had to be followed again: Ball:0 was not in it" in said and "following 4 sound sources" in said


@pytest.mark.parametrize("change, why", [
    (["--set", "Ship.offset=[0, 0, 2]"], "offset of Ship:0 has changed"),
    (["--set", "Ball.contact_with=Floor"], "contact_with of Ball:0 has changed"),
    (["--set", "Hum.gain_prop=location.x"], "gain_prop of Hum:speaker has changed"),
    (["--set", "occlusion_rate=5"], "the setting occlusion_rate has changed"),
    (["--set", "ground=gravel"], "the setting ground has changed"),
    (["--set", "air_temperature_c=-30"], "the speed of sound has changed"),
    (["--substeps", "2"], "the frames, the frame rate or the sampling have changed"),
])
def test_what_needs_a_new_pass(bake, change, why):
    _, _, said = bake("a", "--keep-motion")
    assert "the motion had to be followed again: there is no earlier bake" in said
    again, arrays, said = bake("a", "--keep-motion", *change)
    assert f"the motion had to be followed again: {why}" in said and "running the simulations" in said
    whole, others, _ = bake("b", *change)
    assert without_times(again) == without_times(whole)
    same(arrays, others)
