"""Visibility bake (FR-25) in Blender scenes (marker ``blender``)."""

import json
import math
import re
import subprocess
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from soundstage.cli import main

from conftest import RATE, rms_db

REPO = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.blender

SCENE = """
import bpy, math, sys
sys.path.insert(0, {repo!r})
from soundstage.blender import tag
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)
s = bpy.context.scene
s.frame_start, s.frame_end = 1, 60
cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
s.collection.objects.link(cam)
s.camera = cam
cam.rotation_euler = (math.radians(90), 0, 0)

def box(name, loc, size):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object
    o.name = name
    o.scale = size
    return o

def linear(o):
    data = o.animation_data
    for curve in data.action.layers[0].strips[0].channelbag(data.action_slot).fcurves:
        for key in curve.keyframe_points:
            key.interpolation = "LINEAR"

def emitter(name, keys):
    e = bpy.data.objects.new(name, None)
    s.collection.objects.link(e)
    for f, loc in keys:
        e.location = loc
        e.keyframe_insert("location", frame=f)
    linear(e)
    tag.add_sound(e, {sample!r})
    return e

{body}
bpy.ops.wm.save_as_mainfile(filepath={path!r})
"""


def bake(tmp_path: Path, body: str, sine: str, run: list[str] = ()) -> tuple[dict, dict]:
    script = tmp_path / "scene.py"
    blend = tmp_path / "scene.blend"
    if not blend.exists():
        script.write_text(SCENE.format(repo=str(REPO), sample=sine, body=body, path=str(blend)))
        subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(script)],
                       check=True, capture_output=True)
    out = tmp_path / "bake"
    args = [x for r in run for x in ("--run", r)]
    assert main(["bake", "--verbose", str(blend), "--out", str(out), "--substeps", "1", "--pad", "0", *args]) == 0
    manifest = json.loads((out / "scene.json").read_text())
    arrays = np.load(out / "scene.npz")
    vis = {s["id"]: arrays["src_visibility"][:, s["track"]] for s in manifest["sources"]}
    return manifest, vis


def test_source_moving_behind_a_wall(tmp_path, sine):
    manifest, vis = bake(tmp_path, """
box("Wall", (0, 10, 0), (10, 1, 6))
emitter("Src", [(1, (-20, 20, 0)), (60, (0, 20, 0))])
""", sine)
    v = vis["Src:0"]  # (samples, bands 250/1000/4000)
    assert manifest["occlusion"]["bands_hz"] == [250.0, 1000.0, 4000.0]
    assert v[0].min() == 1.0 and v[-1].max() == 0.0  # in view at the start, behind the wall at the end
    assert manifest["occlusion"]["blockers"]["Src:0"][0][0] == "Wall"  # what blocks it, for the agent
    partly = (v[:, 2] > 0) & (v[:, 2] < 1)
    assert partly.any() and np.all(v[partly, 0] >= v[partly, 2])  # low frequencies bend around the edge


def test_visibility_follows_the_emitted_sound(tmp_path, sine):
    _, vis = bake(tmp_path, """
s.frame_end, s.render.fps = 120, 30
box("Wall", (0, 10, 0), (10, 1, 6))
emitter("Far", [(1, (-400, 343, 0)), (121, (0, 343, 0))])
""", sine)
    # 100 m/s; the line of sight reaches the wall's near face (y = 9.5) at x = -180.5 m (t = 2.195 s);
    # that sound, 387.6 m away, is heard 1.130 s later, at 3.325 s (visibility every 0.1 s).
    # Visibility with source and listener at the same instant would close at 2.2 s.
    t = (np.load(tmp_path / "bake" / "scene.npz")["vis_frames"] - 1) / 30
    closed = t[vis["Far:0"][:, 2] == 0.0][0]
    assert 3.3 <= closed <= 3.5


def test_visibility_of_a_source_faster_than_sound(tmp_path, sine, capfd):
    _, vis = bake(tmp_path, """
s.frame_end, s.render.fps = 120, 30
box("Wall", (600, 50, 0), (1000, 1, 1000))
emitter("Jet", [(1, (-686, 100, 0)), (121, (2058, 100, 0))])
""", sine)
    # Mach 2, past the camera after 1 s; its cone is heard 1.253 s into the shot, from x = -57.7 m. The line of
    # sight reaches the wall's near face (y = 49.5) at x = 202 m (t = 1.294 s), which is heard 0.657 s later.
    t = (np.load(tmp_path / "bake" / "scene.npz")["vis_frames"] - 1) / 30
    assert vis["Jet:0"][t < 1.9].min() == 1.0 and vis["Jet:0"][t > 2.0].max() == 0.0
    assert "--set pad_seconds" not in "".join(capfd.readouterr())


def test_own_box_and_cockpit_do_not_occlude(tmp_path, sine):
    _, vis = bake(tmp_path, """
box("CarBody", (0, 20, 0), (4, 2, 1.5))
emitter("Engine", [(1, (0, 20, 0)), (60, (0, 20, 0))])
box("Cockpit", (0, 0, 0), (3, 3, 3))
box("Pebble", (0, 10, 0), (1, 1, 1))
""", sine)
    assert vis["Engine:0"].min() == 1.0  # inside its own body, camera inside a cockpit, a pebble too small


def test_moving_wall(tmp_path, sine):
    manifest, vis = bake(tmp_path, """
w = box("Door", (-30, 10, 0), (10, 1, 6))
w.keyframe_insert("location", frame=1)
w.location = (0, 10, 0)
w.keyframe_insert("location", frame=60)
emitter("Src", [(1, (0, 20, 0)), (60, (0, 20, 0))])
""", sine)
    assert manifest["occlusion"]["occluders"]["moving"] >= 1
    v = vis["Src:0"]
    assert v[0].min() == 1.0 and v[-1].max() == 0.0


def test_rendered_level_behind_a_wall(tmp_path, sine):
    bake(tmp_path, """
box("Wall", (0, 10, 0), (10, 1, 6))
emitter("Src", [(1, (0, 20, 0)), (60, (0, 20, 0))])
""", sine)
    level = {}
    for name, sets in (("occluded", []), ("open", ["occlusion_gain_db=0", "occlusion_cutoff_hz=20000"])):
        wav = tmp_path / f"{name}.wav"
        args = ["render", str(tmp_path / "bake" / "scene.json"), "-o", str(wav)]
        assert main(args + [a for s in sets for a in ("--set", s)]) == 0
        audio, _ = sf.read(wav)
        level[name] = rms_db(audio[RATE // 2: RATE])
    ways = np.load(tmp_path / "bake" / "scene.npz")["src_detour"][:, 0]
    over, side = 2 * math.hypot(9.5, 3) + 1 - 20, 2 * math.hypot(9.5, 5) + 1 - 20
    np.testing.assert_allclose(ways[0], [over, side, side, np.inf], rtol=0.02)
    # 1 kHz behind the wall: over it and round both sides, scattered, and through it at -30 dB; open: all passes.
    # The filter meets the model at 62.5, 500 and 4000 Hz and lies up to 1.5 dB beside it in between
    power = sum(1 / (3 + 40 * way * 1000 / 343) for way in (over, side, side)) + 10 ** -2.5 + 1e-3 / (1 + (1 / 1.5) ** 2)
    assert level["occluded"] - level["open"] == pytest.approx(10 * math.log10(power), abs=1.5)


def test_ways_around_are_baked_where_the_line_of_sight_is_closed(tmp_path, sine):
    bake(tmp_path, """
tag.set_scene_settings(s, cull_db=None, detail_voices=None)
box("Wall", (0, 10, 0), (10, 1, 6))
emitter("Src", [(1, (-20, 20, 0)), (60, (0, 20, 0))])
for name, at, size in (("Low", (0, -30, -2.1), (10, 10, 0.2)), ("High", (0, -30, 2.1), (10, 10, 0.2)),
                       ("West", (-5, -30, 0), (0.2, 10, 4.4)), ("East", (5, -30, 0), (0.2, 10, 4.4)),
                       ("South", (0, -35, 0), (10, 0.2, 4.4)), ("North", (0, -25, 0), (10, 0.2, 4.4))):
    box(name, at, size)
emitter("Indoors", [(1, (0, -30, 0)), (60, (0, -30, 0))])
""", sine)
    manifest = json.loads((tmp_path / "bake" / "scene.json").read_text())
    arrays = np.load(tmp_path / "bake" / "scene.npz")
    track = {source["id"]: source["track"] for source in manifest["sources"]}
    v, ways = (arrays[key][:, track["Src:0"]] for key in ("src_visibility", "src_detour"))
    assert ways.dtype == np.float32 and ways.shape == (len(v), 4)
    open_ = (ways == 0.0).all(axis=1)
    assert open_[0] and not open_[-1] and np.all(open_ | (ways > 0.0).all(axis=1))
    assert np.all(v[open_] >= 0.2) and np.isfinite(ways[~open_][:, :3]).all()
    left = ways[~open_, 1]  # the source goes on behind the wall, away from its left edge
    assert left[0] < 0.2 and np.all(np.diff(left) > 0.0)
    assert np.isinf(arrays["src_detour"][:, track["Indoors:0"]]).all()  # a closed room


def test_a_source_sunk_into_flat_ground_is_not_shut_in(tmp_path, sine):
    _, vis = bake(tmp_path, """
cam.location = (0, 0, 1.7)
bpy.ops.mesh.primitive_plane_add(size=400, location=(0, 0, 0))
emitter("Sunk", [(1, (-5, 20, -0.03)), (60, (-5, 20, -0.03))])
emitter("Cellar", [(1, (5, 20, -2)), (60, (5, 20, -2))])
""", sine)
    assert vis["Sunk:0"].min() == 1.0 and vis["Cellar:0"].max() == 0.0


def test_moving_collection_instance_occludes(tmp_path, sine):
    manifest, vis = bake(tmp_path, """
w = box("DoorAsset", (0, 0, 0), (10, 1, 6))
asset = bpy.data.collections.new("Door")
for c in list(w.users_collection):
    c.objects.unlink(w)
asset.objects.link(w)
e = bpy.data.objects.new("DoorInst", None)
e.instance_type = "COLLECTION"; e.instance_collection = asset
s.collection.objects.link(e)
e.location = (-30, 10, 0)
e.keyframe_insert("location", frame=1)
e.location = (0, 10, 0)
e.keyframe_insert("location", frame=60)
emitter("Src", [(1, (0, 20, 0)), (60, (0, 20, 0))])
lift = box("Lift", (50, 50, 0), (3, 3, 3))  # a plain moving object as well
lift.keyframe_insert("location", frame=1)
lift.location = (50, 50, 20)
lift.keyframe_insert("location", frame=60)
""", sine)
    assert manifest["occlusion"]["occluders"]["moving"] == 2
    v = vis["Src:0"]
    assert v[0].min() == 1.0 and v[-1].max() == 0.0
    # the door instance is moved by its instancer's matrix; the depsgraph walk gives the same visibility
    walk = tmp_path / "walk.py"
    walk.write_text(f"import sys; sys.path.insert(0, {str(REPO)!r})\n"
                    "from soundstage.blender import occlusion; occlusion.BY_INSTANCER = False\n")
    _, walked = bake(tmp_path, "", sine, run=[str(walk)])
    assert np.array_equal(walked["Src:0"], v)


def test_instance_scaled_to_zero_at_a_snapshot_stays_with_its_instancer(tmp_path, sine, capfd):
    # traffic jumps back while scaled to zero: the middle snapshot (frame 30.5) lacks the door
    script = """
w = box("DoorAsset", (0, 0, 0), (10, 1, 6))
asset = bpy.data.collections.new("Door")
for c in list(w.users_collection):
    c.objects.unlink(w)
asset.objects.link(w)
e = bpy.data.objects.new("DoorInst", None)
e.instance_type = "COLLECTION"; e.instance_collection = asset
s.collection.objects.link(e)
for f, x in ((1, -30), (28, -16.5), (34, -13.5), (60, 0)):
    e.location = (x, 10, 0)
    e.keyframe_insert("location", frame=f)
for f, k in ((1, 1), (28, 1), (29, 0), (33, 0), (34, 1)):
    e.scale = (k, k, k)
    e.keyframe_insert("scale", frame=f)
emitter("Src", [(1, (0, 20, 0)), (60, (0, 20, 0))])
"""
    manifest, vis = bake(tmp_path, script, sine)
    assert "0 moving boxes looked up per sample" in capfd.readouterr().out
    assert manifest["occlusion"]["occluders"]["moving"] == 1
    walk = tmp_path / "walk.py"
    walk.write_text(f"import sys; sys.path.insert(0, {str(REPO)!r})\n"
                    "from soundstage.blender import occlusion; occlusion.BY_INSTANCER = False\n")
    _, walked = bake(tmp_path, "", sine, run=[str(walk)])
    assert np.array_equal(walked["Src:0"], vis["Src:0"])
    assert vis["Src:0"][0].min() == 1.0 and vis["Src:0"][-1].max() == 0.0


def test_instance_scaled_to_zero_at_the_first_snapshot_occludes_later(tmp_path, sine, capfd):
    # an instance missing from the first snapshot (scaled to zero at the start) still occludes once
    # its instancer brings it in: its relative matrix comes from the first snapshot that has it
    script = """
w = box("DoorAsset", (0, 0, 0), (10, 1, 6))
asset = bpy.data.collections.new("Door")
for c in list(w.users_collection):
    c.objects.unlink(w)
asset.objects.link(w)
e = bpy.data.objects.new("DoorInst", None)
e.instance_type = "COLLECTION"; e.instance_collection = asset
s.collection.objects.link(e)
for f, x in ((1, -30), (60, 0)):
    e.location = (x, 10, 0)
    e.keyframe_insert("location", frame=f)
for f, k in ((1, 0), (10, 0), (11, 1)):
    e.scale = (k, k, k)
    e.keyframe_insert("scale", frame=f)
emitter("Src", [(1, (0, 20, 0)), (60, (0, 20, 0))])
"""
    manifest, vis = bake(tmp_path, script, sine)
    assert "0 moving boxes looked up per sample" in capfd.readouterr().out
    assert manifest["occlusion"]["occluders"]["moving"] == 1
    walk = tmp_path / "walk.py"
    walk.write_text(f"import sys; sys.path.insert(0, {str(REPO)!r})\n"
                    "from soundstage.blender import occlusion; occlusion.BY_INSTANCER = False\n")
    _, walked = bake(tmp_path, "", sine, run=[str(walk)])
    assert np.array_equal(walked["Src:0"], vis["Src:0"])
    assert vis["Src:0"][0].min() == 1.0 and vis["Src:0"][-1].max() == 0.0


def test_ground_reflects_and_a_low_barrier_occludes(tmp_path, sine):
    _, vis = bake(tmp_path, """
cam.location = (0, 0, 1.7)
bpy.ops.mesh.primitive_plane_add(size=400, location=(0, 0, 0))
emitter("OnGround", [(1, (-5, 60, 1.0)), (60, (-5, 60, 1.0))])
box("Barrier", (20, 30, 0.75), (10, 0.3, 1.5))  # top at 1.5 m, at the path's midpoint
emitter("BehindBarrier", [(1, (40, 60, 3.4)), (60, (40, 60, 3.4))])
""", sine)
    assert vis["OnGround:0"].min() == 1.0  # Fresnel points under the ground are reflected, not blocked
    # the line of sight clears the barrier by 1.05 m: more than the 4 kHz ring radius there (0.88 m),
    # much less than the 250 Hz one (3.5 m)
    v = vis["BehindBarrier:0"][0]
    assert v[2] == 1.0 and v[0] < 1.0


@pytest.mark.parametrize("speed", [60, 150, 500])
def test_fast_vehicle_is_not_occluded_by_its_own_body(tmp_path, sine, speed):
    """Past the camera, 15 m in front, after 1.2 s: at 150 m/s its sound comes from 80 m behind the car."""
    _, vis = bake(tmp_path, """
car = box("Car", (0, 0, 0), (4.5, 2, 1.5))
for f, x in ((1, -1.2 * SPEED), (61, 1.3 * SPEED)):
    car.location = (x, 15, 0)
    car.keyframe_insert("location", frame=f)
linear(car)
tag.add_sound(car, {sample!r})
""".replace("{sample!r}", repr(sine)).replace("SPEED", str(speed)), sine)
    assert vis["Car:0"].min() == 1.0


MATERIALS = """
def material(kind):
    m = bpy.data.materials.new(kind)
    m.use_nodes = True
    nt = m.node_tree
    out = nt.nodes["Material Output"]
    for n in [n for n in nt.nodes if n != out]:
        nt.nodes.remove(n)
    if kind == "fog":
        nt.links.new(nt.nodes.new("ShaderNodeVolumePrincipled").outputs[0], out.inputs["Volume"])
    elif kind == "beam":
        add = nt.nodes.new("ShaderNodeAddShader")
        nt.links.new(nt.nodes.new("ShaderNodeEmission").outputs[0], add.inputs[0])
        nt.links.new(nt.nodes.new("ShaderNodeBsdfTransparent").outputs[0], add.inputs[1])
        nt.links.new(add.outputs[0], out.inputs["Surface"])
    else:
        nt.links.new(nt.nodes.new("ShaderNodeBsdfGlass").outputs[0], out.inputs["Surface"])
    return m

def wall(name, x, kind):
    w = box(name, (x, 10, 0), (6, 1, 6))
    w.data.materials.append(material(kind))
"""


def test_fog_and_light_beams_do_not_occlude_glass_does(tmp_path, sine):
    _, vis = bake(tmp_path, MATERIALS + """
wall("Fog", -20, "fog")
emitter("BehindFog", [(1, (-40, 20, 0)), (60, (-40, 20, 0))])
wall("Beam", 0, "beam")
emitter("BehindBeam", [(1, (0, 20, 0)), (60, (0, 20, 0))])
wall("Glass", 20, "glass")
emitter("BehindGlass", [(1, (40, 20, 0)), (60, (40, 20, 0))])
text = bpy.data.objects.new("Sign", bpy.data.curves.new("Sign", "FONT"))
text.data.body = "HOTEL"
text.data.extrude = 0.2
text.location, text.rotation_euler, text.scale = (-8, 10, -2), (math.radians(90), 0, 0), (4, 4, 4)
s.collection.objects.link(text)
emitter("BehindText", [(1, (0, 40, 0)), (60, (0, 40, 0))])
""", sine)
    assert vis["BehindText:0"].min() == 1.0
    assert vis["BehindFog:0"].min() == 1.0 and vis["BehindBeam:0"].min() == 1.0
    assert vis["BehindGlass:0"][:, 2].max() == 0.0  # 4 kHz blocked; the wide 250 Hz zone passes around the 6 m wall


@pytest.mark.parametrize("unit_m", [1.0, 100.0])
def test_the_cameras_vehicle_does_not_occlude(tmp_path, sine, unit_m):
    # the same scene in metres and in Blender units of 100 m (scale_length): sizes compare in metres
    manifest, vis = bake(tmp_path, f"""
s.unit_settings.scale_length = {unit_m}
u = 1 / {unit_m}
car = box("CameraCar", (0, 0, 0), (2 * u, 5 * u, 1 * u))
for f, y in ((1, 0.0), (60, 60.0)):
    car.location = (0, y * u, 0)
    car.keyframe_insert("location", frame=f)
linear(car)
cam.parent = car
cam.location = (0, 0, 1.5 * u)  # on the roof, outside the car's box
cam.rotation_euler = (0, 0, 0)  # looking down
emitter("Below", [(1, (0, 30 * u, -20 * u)), (60, (0, 30 * u, -20 * u))])
""", sine)
    assert manifest["occlusion"]["occluders"]["carried"] == 1
    assert vis["Below:0"].min() == 1.0


def test_a_box_around_the_listener_does_not_occlude(tmp_path, sine):
    _, vis = bake(tmp_path, """
box("MergedBlock", (0, 30, 0), (100, 100, 40))  # e.g. many buildings in one mesh, camera inside its box
emitter("Outside", [(1, (0, 150, 0)), (60, (0, 150, 0))])
""", sine)
    assert vis["Outside:0"].min() == 1.0


def test_merged_meshes_occlude_by_their_parts(tmp_path, sine):
    manifest, vis = bake(tmp_path, """
import bmesh
def merged(name, parts):
    bm = bmesh.new()
    for centre, size in parts:
        geom = bmesh.ops.create_cube(bm, size=1.0)["verts"]
        bmesh.ops.scale(bm, vec=size, verts=geom)
        bmesh.ops.translate(bm, vec=centre, verts=geom)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    o = bpy.data.objects.new(name, me)
    s.collection.objects.link(o)
merged("TwoBuildings", [((-15, 20, 0), (20, 10, 30)), ((15, 20, 0), (20, 10, 30))])  # a 10 m street between them
emitter("DownTheStreet", [(1, (0, 60, 0)), (60, (0, 60, 0))])
merged("Brackets", [((10 * math.cos(a), -40 + 10 * math.sin(a), 0), (1, 1, 1)) for a in [k * math.pi / 4 for k in range(8)]])
emitter("ThroughTheRing", [(1, (0, -80, 0)), (60, (0, -80, 0))])
merged("Tower", [((80, 20, 0), (20, 10, 30)), ((80, 13.5, 5), (6, 3, 3)), ((80, 13.5, 10), (6, 3, 3))])  # shell, 2 balconies
""", sine)
    assert vis["DownTheStreet:0"][:, 2].min() == 1.0  # one box over both buildings would close the street
    assert vis["ThroughTheRing:0"].min() == 1.0  # 1 m brackets are below occluder_min_size
    # the two buildings by their parts, the tower (its shell fills its box) as one box
    assert manifest["occlusion"]["occluders"]["static"] == 3


def test_bake_skips_visibility_far_below_the_budget(tmp_path, sine):
    manifest, vis = bake(tmp_path, f"""
box("Wall", (0, 10, 0), (10, 1, 6))
emitter("Src", [(1, (-20, 20, 0)), (60, (0, 20, 0))])
far = bpy.data.objects.new("Far", None)
s.collection.objects.link(far)
far.location = (0, 3000, 0)
tag.add_sound(far, {sine!r}, gain_db=-30)  # about 74 dB below Src: skipped (budget -40, margin 20)
""", sine)
    assert manifest["occlusion"]["culled_share"] == pytest.approx(0.5)
    assert np.all(vis["Far:0"] == 1.0)  # never computed: open
    v = vis["Src:0"]
    assert v[0].min() == 1.0 and v[-1].max() == 0.0


def test_far_ranked_sources_get_the_direct_path_only(tmp_path, sine):
    # detail_voices 1: within each group the 2 loudest get every path, the third the direct path
    manifest, vis = bake(tmp_path, f"""
tag.set_scene_settings(s, detail_voices=1, cull_db=None)
box("Wall", (0, 10, 0), (10, 1, 6))
for name, x in (("LoudA", -30), ("LoudB", 30)):
    o = bpy.data.objects.new(name, None)
    s.collection.objects.link(o)
    o.location = (x, 20, 0)
    tag.add_sound(o, {sine!r})
src = bpy.data.objects.new("Src", None)
s.collection.objects.link(src)
for f, x in ((1, -20), (60, 0)):
    src.location = (x, 20, 0)
    src.keyframe_insert("location", frame=f)
tag.add_sound(src, {sine!r}, gain_db=-20)
""", sine)
    v = vis["Src:0"]
    assert v[0].min() == 1.0 and v[-1].max() == 0.0
    assert np.all((v == 0.0) | (v == 1.0)) and np.all(v == v[:, :1])  # no partial values, the same in every band
    assert manifest["occlusion"]["direct_share"] == pytest.approx(1 / 3, abs=1e-3)
    assert manifest["occlusion"]["blockers"]["Src:0"][0][0] == "Wall"


def test_far_ranked_sources_keep_their_ways_for_a_while(tmp_path, sine, capfd):
    # two of the four rank behind 2 x detail_voices: their ways are looked for when they go into hiding, at the
    # cut and every 0.8 s, while the visibility is sampled every 0.1 s
    manifest, _ = bake(tmp_path, f"""
s.frame_end, s.render.fps = 121, 30
tag.set_scene_settings(s, detail_voices=1, cull_db=None)
box("Wall", (0, 10, 0), (10, 1, 6))
for name, x, gain in (("LoudA", -30, 0), ("LoudB", 30, 0), ("Still", 1, -20)):
    o = bpy.data.objects.new(name, None)
    s.collection.objects.link(o)
    o.location = (x, 20, 0)
    tag.add_sound(o, {sine!r}, gain_db=gain)
src = bpy.data.objects.new("Far", None)
s.collection.objects.link(src)
for f, x in ((1, -20), (121, 8)):
    src.location = (x, 20, 0)
    src.keyframe_insert("location", frame=f)
tag.add_sound(src, {sine!r}, gain_db=-20)
high = bpy.data.objects.new("High", bpy.data.cameras.new("High"))
s.collection.objects.link(high)
high.location, high.rotation_euler = (0, 0, 2), cam.rotation_euler
for frame, camera in ((1, cam), (91, high)):
    s.timeline_markers.new(camera.name, frame=frame).camera = camera
""", sine)
    arrays = np.load(tmp_path / "bake" / "scene.npz")
    track = {x["id"]: x["track"] for x in manifest["sources"]}
    still, far = (arrays["src_detour"][:, track[name]] for name in ("Still:0", "Far:0"))
    cut = np.searchsorted(arrays["vis_frames"], 91)
    assert still[:cut, 0] == pytest.approx(2 * np.hypot(9.5, 3) + 1 - 20, rel=0.02)
    assert np.all(still[:cut] == still[0]) and np.all(still[cut:] == still[-1])
    assert still[-1, 0] < 0.5 * still[0, 0]  # from higher up, and right after the cut
    behind = np.nonzero(far[:, 0])[0]
    assert 5 < behind[0] < cut and np.all(np.diff(behind) == 1) and behind[-1] == len(far) - 1
    changes = [k for k in behind[1:] if not np.array_equal(far[k], far[k - 1])]
    assert cut in changes and len(behind) / 9 < len(changes) < len(behind) / 3
    searched = re.search(r"ways around them for ([\d.]+) sources", capfd.readouterr().out)
    assert float(searched[1]) < 0.5  # two of them are hidden most of the time


def test_part_animated_inside_its_instance_is_looked_up(tmp_path, sine, capfd):
    # the door slides inside its collection while the instancer stands still: not rigid with it
    _, vis = bake(tmp_path, """
w = box("DoorAsset", (-30, 0, 0), (10, 1, 6))
w.keyframe_insert("location", frame=1)
w.location = (0, 0, 0)
w.keyframe_insert("location", frame=60)
asset = bpy.data.collections.new("Door")
for c in list(w.users_collection):
    c.objects.unlink(w)
asset.objects.link(w)
e = bpy.data.objects.new("DoorInst", None)
e.instance_type = "COLLECTION"; e.instance_collection = asset
s.collection.objects.link(e)
e.location = (0, 10, 0)
emitter("Src", [(1, (0, 20, 0)), (60, (0, 20, 0))])
""", sine)
    assert "1 moving boxes looked up per sample" in capfd.readouterr().out
    v = vis["Src:0"]
    assert v[0].min() == 1.0 and v[-1].max() == 0.0
