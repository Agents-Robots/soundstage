"""The ground that reflects sound, as a bake finds it (FR-72, marker ``blender``)."""

import json

import numpy as np
import pytest
from test_blender_animated import HELPERS
from test_blender_sources import CAMERA, blender

from soundstage.cli import main

pytestmark = pytest.mark.blender

GROUND = """
s.render.fps = 30
cam.location = (0, 0, 1.7)
def box(name, at, size, ground=None, **tag):
    bpy.ops.mesh.primitive_cube_add(size=1, location=at)
    o = bpy.context.object
    o.name, o.scale = name, size
    if ground is not None:
        o["sfx_ground"] = ground
    if tag:
        o["sfx"] = json.dumps([{"sample": SOUND, "ref_distance": 5.0, **tag}])
    return o
def sound(name, at, to=None):
    o = empty(name, at=at, ref_distance=5.0)
    if to:
        ramp(o, "location", at, to)
def settings(**kw):
    s["sfx_settings"] = json.dumps(kw)
"""


@pytest.fixture
def bake(tmp_path, sine, capsys):
    """Build a scene and bake it: the manifest, frames of the ground samples, their planes per source, and what was said."""

    def run(body, *options, code=0):
        path = tmp_path / "scene.blend"
        blender(f"SOUND = {sine!r}\n{CAMERA}{HELPERS}{GROUND}{body}\nbpy.ops.wm.save_as_mainfile(filepath={str(path)!r})\n",
                tmp_path, "scene")
        assert main(["bake", str(path), "--out", str(tmp_path / "bake"), "--substeps", "1", "--set", "pad_seconds=0",
                     *options]) == code
        said = "".join(capsys.readouterr())
        if code:
            return said
        manifest = json.loads((tmp_path / "bake" / "scene.json").read_text())
        with np.load(tmp_path / "bake" / "scene.npz") as a:
            if "src_ground" not in a:
                return manifest, None, None, said
            return manifest, a["ground_frames"], {
                x["id"].partition(":")[0]: a["src_ground"][:, x["track"]] for x in manifest["sources"]}, said

    return run


def test_planes_below_the_way(bake, tmp_path):
    """Camera 1.7 m above a floor, among things that are no ground."""
    manifest, frames, planes, _ = bake("""
settings(ground="grass")
box("Floor", (0, 0, -0.5), (400, 400, 1))
sound("Bell", (0, 20, 1))
sound("Bell in the Floor", (3, 20, -0.1))
box("Table", (0, 10, 0.7), (2, 2, 0.1))             # too narrow
box("Tower", (0, 14, 0.4), (4, 4, 0.8)).scale.z = 4  # below the way, but no flat thing
box("Raft", (30, 0, 0.3), (6, 4, 0.4), mode="loop")  # its own body
box("Slab", (-40, 0, 0.25), (30, 30, 0.5), ground="concrete")
sound("On the Slab", (-50, 0, 1.0))
box("Carpet", (0, -30, 0.1), (30, 30, 0.2), ground=False)
sound("On the Carpet", (0, -30, 1.0))
bpy.ops.mesh.primitive_uv_sphere_add(radius=900)     # a sky
bpy.context.object.name = "Sky"
""")
    assert manifest["ground"]["samples"] == len(frames) and frames[0] == 1 and frames[-1] == 60
    assert np.allclose(np.diff(frames)[:-1], 3)  # 10 per second at 30 fps
    for name in ("Bell", "Bell in the Floor", "Raft", "On the Carpet"):
        assert np.allclose(planes[name], [0, 0, 1, 0, 200], atol=1e-4), name
    # heights over the slab 0.5 and 1.7 - 0.5: the point is 14.7 m from the bell, still on the slab (-55 .. -25)
    assert np.allclose(planes["On the Slab"], [0, 0, 1, 0.5, 20000], atol=1e-4)
    assert manifest["ground"]["under"]["Bell:0"] == [["Floor", 1.0]]
    assert manifest["ground"]["under"]["On the Slab:0"] == [["Slab", 1.0]]
    # it reaches the engine: a bell over hard ground is louder than without it
    level = {}
    for name, change in (("with", "true"), ("without", "false")):
        out = tmp_path / f"{name}.wav"
        assert main(["render", str(tmp_path / "bake" / "scene.json"), "-o", str(out), "--solo", "On the Slab:0", "--report",
                     "--set", f"*.ground_reflection={change}"]) == 0
        level[name] = json.loads((tmp_path / f"{name}.report.json").read_text())["sources"][0]["peak_dbfs"]
    assert abs(level["with"] - level["without"]) > 1.0


def test_only_what_is_marked(bake):
    """Without the setting: marked objects alone, also through the collection that an empty shows a copy of."""
    manifest, _, planes, _ = bake("""
box("Lawn", (0, 0, -0.5), (100, 100, 1))
sound("Bell", (0, 20, 1))
deck = box("Deck", (0, 0, 0), (12, 12, 0.2))
kit = bpy.data.collections.new("Kit")
for c in list(deck.users_collection):
    c.objects.unlink(deck)
kit.objects.link(deck)
kit["sfx_ground"] = 5000.0
copy = bpy.data.objects.new("Copy", None)
copy.instance_type, copy.instance_collection = "COLLECTION", kit
s.collection.objects.link(copy)
ramp(copy, "location", (0, 0, 0.1), (0, 0, 0.7))
sound("On Deck", (0, 4, 1.7))
""")
    assert np.isnan(planes["Bell"]).all() and "Bell:0" not in manifest["ground"]["under"]
    deck = planes["On Deck"]
    assert np.allclose(deck[:, :3], [0, 0, 1], atol=1e-4) and np.allclose(deck[:, 4], 5000)
    frames = np.linspace(1, 60, len(deck))
    assert np.allclose(deck[:, 3], 0.2 + 0.6 * (frames - 1) / 59, atol=0.02)  # it rises with the deck
    assert manifest["ground"]["under"]["On Deck:0"] == [["Deck", 1.0]]


def test_roads_and_what_is_hidden(bake):
    """The surface of a curve counts; what is hidden in the viewports, too; what is hidden from renders does not."""
    _, _, planes, _ = bake("""
road = bpy.data.objects.new("Road", bpy.data.curves.new("Road", "CURVE"))
s.collection.objects.link(road)
road.data.dimensions, road.data.fill_mode = "2D", "BOTH"
line = road.data.splines.new("POLY")
line.points.add(3)
for p, (x, y) in zip(line.points, ((-4, -40), (4, -40), (4, 40), (-4, 40))):
    p.co = (x, y, 0, 1)
line.use_cyclic_u = True
road.location.z, road["sfx_ground"] = 0.3, "asphalt"
sound("Car", (0, 30, 1.0))
box("Field", (60, 0, 0), (110, 60, 0.2), ground="grass").hide_viewport = True
box("Stage", (60, 0, 0.5), (110, 60, 0.2), ground="concrete").hide_render = True
sound("Cow", (50, 0, 1.5))
""")
    assert np.allclose(planes["Car"], [0, 0, 1, 0.3, 20000], atol=1e-4)
    assert np.allclose(planes["Cow"], [0, 0, 1, 0.1, 200], atol=1e-4)


def test_a_rough_hillside_is_its_mean_plane(bake):
    _, _, planes, _ = bake("""
settings(ground="soil")
slope = math.radians(12)
bpy.ops.mesh.primitive_grid_add(x_subdivisions=200, y_subdivisions=200, size=200)
hill = bpy.context.object
hill.name = "Hill"
for v in hill.data.vertices:
    v.co.z = 0.04 * math.sin(7.0 * v.co.x) * math.cos(5.0 * v.co.y)
hill.rotation_euler.x = slope
sound("Uphill", (0, 30, 30 * math.tan(slope) + 1.5))
""")
    up = planes["Uphill"]
    normal = [0, -np.sin(np.radians(12)), np.cos(np.radians(12))]
    assert np.abs(up[:, :3] @ normal).min() > np.cos(np.radians(2.0)) and np.abs(up[:, 3]).max() < 0.15
    assert np.allclose(up[:, 4], 80)


def test_cuts_and_moving_sounds(bake):
    """Both sides of a cut are sampled; a sound that leaves a roof has the street below it from the edge on."""
    _, frames, planes, _ = bake("""
settings(ground="asphalt")
box("Street", (0, 0, -0.5), (300, 300, 1))
box("Roof", (0, 0, 4.9), (20, 40, 0.2))
cam.location = (0, 0, 6.7)
far = bpy.data.objects.new("Far", bpy.data.cameras.new("Far"))
s.collection.objects.link(far)
far.location = (0, 120, 1.7)
for frame, c in ((1, cam), (41, far)):
    s.timeline_markers.new(c.name, frame=frame).camera = c
sound("Bird", (2, 0, 6.0), (62, 0, 6.0))
""")
    assert {40.0, 41.0} <= set(frames)
    height = planes["Bird"][:, 3]
    x = 2 + 60 * (frames - 1) / 59
    # heard 0.1 s late or less, emitted up to 6 m further back; the point is 1.0 / (1.0 + 1.7) of the way from the
    # bird, above the roof (x < 10) while x < 15.9 m, and 6.0 / 12.7 of it when there is only the street
    before = frames <= 40
    assert np.allclose(height[before & (x < 15.9)], 5.0, atol=1e-3)
    assert np.allclose(height[(before & (x > 15.9 + 6)) | ~before], 0.0, atol=1e-3)
    assert np.allclose(planes["Bird"][:, 2], 1.0, atol=1e-6)


def test_what_is_said(bake):
    _, _, planes, said = bake("""
settings(ground="grass")
sound("Bell", (0, 20, 1))
""")
    assert "warning: no ground was found below any sound" in said and np.isnan(planes["Bell"]).all()
    said = bake("""
box("Floor", (0, 0, -0.5), (400, 400, 1), ground="gras")
sound("Bell", (0, 20, 1))
""", code=1)
    assert "Floor: sfx_ground: 'gras' is neither a kind of ground" in said and "did you mean grass" in said
    manifest, frames, _, _ = bake("""
box("Floor", (0, 0, -0.5), (400, 400, 1))
sound("Bell", (0, 20, 1))
""")
    assert frames is None and manifest["ground"] is None
