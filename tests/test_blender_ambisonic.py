"""A 360° picture and its sound agree on where things are (FR-53, marker ``blender``)."""

import json
import math

import numpy as np
import pytest
import soundfile as sf
from test_ambisonics import aim
from test_blender_animated import HELPERS
from test_blender_sources import CAMERA, blender

from soundstage.cli import main

pytestmark = pytest.mark.blender

PANORAMA = """
# a camera that is turned about all three axes, and three lamps around it, each of a colour of its own
cam.location, cam.rotation_euler = (1, 2, 3), [math.radians(a) for a in (70, 25, 130)]
cam.data.type = "PANO"
(cam.data if hasattr(cam.data, "panorama_type") else cam.data.cycles).panorama_type = "EQUIRECTANGULAR"
for name, at, colour in (("Red", (9, 6, 5), (1, 0, 0)), ("Green", (-6, 4, -2), (0, 1, 0)), ("Blue", (3, -7, 9), (0, 0, 1))):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.6, location=at)
    o = bpy.context.object
    o.name = name
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.node_tree.nodes.clear()
    light, out = (m.node_tree.nodes.new(f"ShaderNode{t}") for t in ("Emission", "OutputMaterial"))
    light.inputs["Color"].default_value = (*colour, 1)
    m.node_tree.links.new(light.outputs[0], out.inputs[0])
    o.data.materials.append(m)
    o["sfx"] = json.dumps([{"sample": SOUND, "occlusion": False, "ref_distance": 5.0}])
s.world = None
s.render.engine = "CYCLES"
s.cycles.samples, s.cycles.use_denoising, s.cycles.device = 16, False, "CPU"
s.view_settings.view_transform = "Raw"
s.render.dither_intensity = 0  # its noise covers the whole picture
s.render.resolution_x, s.render.resolution_y, s.render.resolution_percentage = 512, 256, 100
s.render.image_settings.file_format, s.render.filepath = "PNG", PICTURE
bpy.ops.render.render(write_still=True)
image = bpy.data.images.load(PICTURE)
image.colorspace_settings.name = "Non-Color"
pixels = [0.0] * len(image.pixels)
image.pixels.foreach_get(pixels)
import numpy as np
np.save(PICTURE + ".npy", np.array(pixels).reshape(256, 512, -1)[:, :, :3])  # from the bottom up
"""


def seen(image: np.ndarray) -> tuple[float, float]:
    """Azimuth and elevation of the bright spot in one colour of a 360° picture."""
    rows, columns = image.shape
    elevation = (np.arange(rows)[:, None] + 0.5) / rows * math.pi - math.pi / 2
    azimuth = math.pi - (np.arange(columns)[None] + 0.5) / columns * 2 * math.pi  # the left half is the listener's left
    weight = image * np.cos(elevation)
    x, y, z = (float(np.sum(weight * v)) for v in (np.cos(elevation) * np.cos(azimuth), np.cos(elevation) * np.sin(azimuth),
                                                   np.sin(elevation)))
    return math.degrees(math.atan2(y, x)), math.degrees(math.atan2(z, math.hypot(x, y)))


def test_sounds_come_from_where_things_are_seen(tmp_path, sine, capsys):
    picture, path = str(tmp_path / "picture.png"), tmp_path / "pano.blend"
    blender(f"SOUND = {sine!r}\nPICTURE = {picture!r}\n{CAMERA}{HELPERS}{PANORAMA}\n"
            f"bpy.ops.wm.save_as_mainfile(filepath={str(path)!r})\n", tmp_path, "pano")
    image = np.load(picture + ".npy")
    assert main(["bake", str(path), "--out", str(tmp_path / "bake"), "--substeps", "1", "--set", "pad_seconds=0.1"]) == 0
    render = ["render", str(tmp_path / "bake" / "scene.json"), "--report", "-o"]
    places = []
    for colour, name in enumerate(("Red", "Green", "Blue")):
        out = tmp_path / f"{name}.wav"
        assert main([*render, str(out), "--solo", f"{name}:0", "--set", "channels=ambisonic"]) == 0
        report = json.loads((tmp_path / f"{name}.report.json").read_text())
        assert report["channels"] == "ambisonic" and not report["warnings"]
        heard, spot = aim(sf.read(out)[0]), seen(image[:, :, colour])
        assert heard == pytest.approx(spot, abs=0.1), name  # a pixel is 0.7
        places.append(heard)
    assert min(math.dist(a, b) for i, a in enumerate(places) for b in places[:i]) > 30  # three different ones
    capsys.readouterr()
    assert main([*render, str(tmp_path / "stereo.wav")]) == 0
    assert "channels=ambisonic" in capsys.readouterr().err
