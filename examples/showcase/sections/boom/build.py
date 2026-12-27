"""Build ``boom`` (README.md) in Blender: a dry lake between hills, a jet at Mach 1.5 low over it, a standing camera that
turns after the jet, and a plan of the jet's Mach cone passing the camera.

    blender -b --factory-startup -y --python examples/showcase/sections/boom/build.py -- [--out DIR]
"""

import argparse
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[3]), str(HERE.parents[1]), str(HERE)]

import bpy  # noqa: E402
import numpy as np  # noqa: E402
from kit.blender import base, overlay  # noqa: E402
from mathutils import Vector, noise  # noqa: E402
from section import (  # noqa: E402
    BOOM_DB,
    CAMERA_Z,
    CLOSEST,
    FADE_IN_S,
    FADE_OUT_S,
    HEIGHT,
    LENGTH,
    MACH,
    NOSE_X,
    NOZZLE_X,
    SECTION,
    SIDE,
    end_s,
    nozzle_x,
)

from soundstage import starter  # noqa: E402
from soundstage.blender import tag  # noqa: E402

S = SECTION
FPS = base.story.FPS
W = S.window("jet")
LENS = 52.0
TURN_MAX = 80.0
"""The camera turns this far to either side (degrees from the closest point of the flight)."""


def patches(name: str, colour_a: str, colour_b: str, scale: float):
    """Ground in two colours that change into each other in patches of 1 / ``scale`` metres."""
    mat = base.surface(name=colour_a, roughness=0.95).copy()
    mat.name = name
    nt = mat.node_tree
    coords, tex, ramp = (nt.nodes.new(f"ShaderNode{n}") for n in ("TexCoord", "TexNoise", "ValToRGB"))
    tex.inputs["Scale"].default_value, tex.inputs["Detail"].default_value = scale, 10.0
    for el, position, c in zip(ramp.color_ramp.elements, (0.35, 0.65), (colour_a, colour_b)):
        el.position, el.color = position, base.colour(c)
    nt.links.new(coords.outputs["Object"], tex.inputs["Vector"])
    nt.links.new(tex.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], nt.nodes["Principled BSDF"].inputs["Base Color"])
    return mat


def lake():
    """The dry lake, hills all around it, and the posts of an old fence, which show how fast the camera turns."""
    v, f = base.box_geometry(16000, 16000, 1, 0, 0, -0.5)
    ground = base.mesh_object("lake", v, f, patches("sand", "sand", "sand_light", 0.08))
    around, deep = 360, 26
    verts = []
    for i in range(around):
        a = 2 * math.pi * i / around
        for k in range(deep):
            r = 3000 + 150 * k
            p = Vector((r * math.cos(a), r * math.sin(a), 0))
            rise = max(0.0, noise.fractal(p / 900, 0.9, 2.1, 7) + 0.55)
            verts.append((p.x, p.y, rise * 420 * math.sin(math.pi * k / (deep - 1)) ** 0.8 - 3))
    faces = [(i * deep + k, i * deep + k + 1, (i + 1) % around * deep + k + 1, (i + 1) % around * deep + k)
             for i in range(around) for k in range(deep - 1)]
    hills = base.mesh_object("hills", verts, faces, patches("rock", "rock", "rock_light", 0.004))
    hills.data.shade_smooth()
    for i in range(-12, 13):
        post = base.cylinder(f"post{i}", 0.08, 1.5, (6 * i + 0.4 * math.sin(5 * i), 17 + 0.5 * math.cos(3 * i), 0.7),
                             base.surface("wood_dark"))
        post.rotation_euler = (0.05 * math.sin(7 * i), 0.06 * math.cos(4 * i), 0)
    return ground


def plate(name: str, points, parent, thick: float = 0.12) -> None:
    """A wing or a fin: a flat polygon with a thickness."""
    obj = base.mesh_object(name, points, [tuple(range(len(points)))], base.surface("jet_grey", 0.4), parent)
    mod = obj.modifiers.new("thickness", "SOLIDIFY")
    mod.thickness, mod.offset = thick, 0.0


def jet():
    """A fighter 15 m long, its nose along +X, and the empty at its nozzle that the sound comes from."""
    root = base.empty("jet")
    profile = [(-6.6, 0.62), (-6.2, 0.72), (-3, 0.92), (0, 0.95), (2.5, 0.85), (4.6, 0.62), (6.6, 0.28), (7.6, 0.02)]
    sides = 24
    angles = [2 * math.pi * j / sides for j in range(sides)]
    verts = [(x, 1.05 * r * math.cos(a), 0.9 * r * math.sin(a)) for x, r in profile for a in angles]
    faces = [(i * sides + j, i * sides + (j + 1) % sides, (i + 1) * sides + (j + 1) % sides, (i + 1) * sides + j)
             for i in range(len(profile) - 1) for j in range(sides)]
    body = base.mesh_object("body", verts, faces, base.surface("jet_grey", 0.4), root)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=1, location=(3.4, 0, 0.72))
    canopy = bpy.context.object
    canopy.name, canopy.scale, canopy.parent = "canopy", (1.5, 0.45, 0.5), root
    canopy.data.materials.append(base.surface("tyre", 0.2))
    for obj in (body, canopy):
        obj.data.shade_smooth()
    for s in (1, -1):
        plate(f"wing{s}", [(2.2, 0.8 * s, -0.1), (-3.6, 5 * s, -0.1), (-4.8, 5 * s, -0.1), (-4.6, 0.8 * s, -0.1)], root)
        plate(f"tailplane{s}", [(-4.6, 0.6 * s, 0), (-6.6, 2.7 * s, 0), (-7.3, 2.7 * s, 0), (-6.6, 0.6 * s, 0)], root)
    plate("fin", [(-2.8, 0, 0.8), (-5.6, 0, 3.4), (-6.7, 0, 3.4), (-6.4, 0, 0.6)], root)
    base.cylinder("flame", 0.05, 5.0, (-9.0, 0, 0), base.surface("flame", emission="flame", strength=1.3), axis="X",
                  sides=24, radius_top=0.5, parent=root)
    return root, base.empty("nozzle", (NOZZLE_X, 0, 0), parent=root)


def turn_after(cam) -> None:
    """The camera follows the jet, a little late and softly, as a person does."""
    t = np.arange(-30, W.frames + 30) / FPS
    x = np.array([nozzle_x(s - 0.04) for s in t]) - NOZZLE_X
    yaw = np.clip(-np.degrees(np.arctan2(x, SIDE)), -TURN_MAX, TURN_MAX)
    up = 2.5 + 0.4 * np.degrees(np.arctan2(HEIGHT - CAMERA_Z, np.hypot(x, SIDE)))
    soft = np.exp(-0.5 * (np.arange(-12, 13) / FPS / 0.07) ** 2)
    yaw, up = (np.convolve(np.pad(a, 12, "edge"), soft / soft.sum(), "valid") for a in (yaw, up))
    for i in range(W.frames):
        base.key(cam, "rotation_euler", W.first + i,
                 (math.radians(90 + up[i + 30]), 0, math.radians(yaw[i + 30])))


def build(out: Path) -> Path:
    scene = base.new_scene(S)
    scene.render.use_motion_blur, scene.render.motion_blur_shutter = True, 0.35  # the jet moves 17 m from frame to frame
    base.world("day")
    ground = lake()
    root, nozzle = jet()
    for frame in (1, W.last):  # it flies through the title page too: its sound from there is still on its way
        base.key(root, "location", frame, (nozzle_x((frame - W.first) / FPS) - NOZZLE_X, SIDE, HEIGHT))

    cam = base.camera("lake_cam", (0, 0, CAMERA_Z), (-100, 10, 10), LENS)
    cam.data.clip_end = 20000
    turn_after(cam)

    sounds = str(base.SOUNDS)
    engine = {"frame": 1, "end_frame": W.at(end_s()), "fade_in": FADE_IN_S, "fade_out": FADE_OUT_S}
    tag.add_sound(nozzle, id=S.source_id("jet", "engine"), boom_length_m=LENGTH, boom_db=BOOM_DB, group="jet", **engine,
                  **starter.tag("jet", sounds))
    tag.add_sound(ground, id=S.source_id("jet", "wind"), gain_db=-26, frame=W.first, end_frame=W.last - 1.4 * FPS,
                  fade_in=0.5, fade_out=1.0, **starter.tag("wind", sounds))
    probe = {"sample": "sine_1k.wav", "loop_phase": 0.0, "ref_distance": 30.0, "group": "probe", **engine}
    tag.add_sound(nozzle, id=S.probe_id("jet", "sine"), **probe)
    # the boom alone: 60 dB over its tone
    tag.add_sound(nozzle, id=S.probe_id("jet", "boom"), **{**probe, "gain_db": -60.0}, boom_length_m=LENGTH, boom_db=60.0)

    overlay.title_page(cam, S, S.title_window)
    overlay.fade_black(cam, "boom.in", (1, 9), None, (1, 9))
    overlay.section_tag(cam, "boom", S.title, [(W.first, W.last)])
    overlay.lower_third(cam, "boom.jet", S.passes[0], W)
    overlay.cone_map(cam, "boom.jet", (W.first, W.last), (-330.0, -70.0, 330.0, 210.0), CLOSEST, math.asin(1 / MACH),
                     [(f, nozzle_x((f - W.first) / FPS) + NOSE_X - NOZZLE_X) for f in range(W.first, W.last + 1)])
    overlay.fade_black(cam, "boom.out", None, (W.last - 8, W.last), (W.last - 8, W.last))
    for o in bpy.data.objects:
        base.no_occlusion(o)
    return base.finish(S, [(1, cam)], out)


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(base.REPO / "out" / "showcase" / S.key))
    build(Path(ap.parse_args(argv).out))
