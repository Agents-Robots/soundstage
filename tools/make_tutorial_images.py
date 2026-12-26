"""Take the pictures of docs/tutorial-extension.md in Blender's own window (run in the repo venv).

    python tools/build_extension.py --platform linux-x64
    python tools/make_tutorial_images.py                  # site/img/panel-*.webp

Builds a small harbour (a motorboat passes a pier, a lighthouse stands behind), installs the extension into a
user folder of its own, does what the tutorial says and takes a picture after each step. Needs ``xvfb-run`` and
ffmpeg; the window is drawn by software OpenGL. The pictures show no path and no name of a user: the title bar,
where Blender writes the path of the file, is not part of the virtual display.

The same file is the script that runs inside Blender (``film``).
"""

from __future__ import annotations

import math
import os
import shutil
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
IMG = REPO / "site" / "img"
SIZE = (1600, 1120)
UI_SCALE = 1.1
SOUNDS = {"engine.wav": "engine_hum.wav", "horn.wav": "whoosh.wav", "waves.wav": "noise_pink.wav"}
"""Names in the pictures and the test sounds behind them (``tools/make_test_samples.py``)."""
COLORS = {"water": (0.05, 0.16, 0.22), "rock": (0.16, 0.15, 0.14), "hill": (0.10, 0.17, 0.13), "wood": (0.30, 0.19, 0.11),
          "white": (0.75, 0.74, 0.70), "red": (0.55, 0.07, 0.05), "roof": (0.20, 0.08, 0.06), "dark": (0.03, 0.04, 0.05)}


def main() -> None:
    from PIL import Image

    zips = sorted((REPO / "out" / "extension").glob("soundstage-*-linux_x64.zip"), key=os.path.getmtime)
    if not zips:
        sys.exit("run tools/build_extension.py --platform linux-x64 first")
    with tempfile.TemporaryDirectory(prefix="tutorial-") as tmp:
        work, shots, user = Path(tmp) / "harbour", Path(tmp) / "shots", Path(tmp) / "user"
        for folder in (work, shots, user):  # without a user folder Blender takes the user's own one
            folder.mkdir()
        for name, sample in SOUNDS.items():
            shutil.copy(REPO / "samples" / sample, work / name)
        env = {**os.environ, "BLENDER_USER_RESOURCES": str(user)}
        subprocess.run(["blender", "--command", "extension", "install-file", "-r", "user_default", "-e", str(zips[-1])],
                       check=True, env=env, stdout=subprocess.DEVNULL)
        w, h = SIZE
        subprocess.run(["xvfb-run", "-a", "-s", f"-screen 0 {w}x{h}x24 +extension GLX", "blender", "--factory-startup",
                        "--gpu-backend", "opengl", "--window-geometry", "0", "0", str(w), str(h), "--python", __file__, "--", str(work), str(shots)],
                       check=True, env=env)
        for shot in sorted(shots.glob("*.png")):
            Image.open(shot).convert("RGB").save(IMG / f"{shot.stem}.webp", quality=88, method=6)
            print(IMG / f"{shot.stem}.webp")


# inside Blender


def material(name: str):
    import bpy

    if name not in bpy.data.materials:
        bpy.data.materials.new(name).diffuse_color = (*COLORS[name], 1)
    return bpy.data.materials[name]


def solid(name: str, color: str, points, faces, at=(0, 0, 0), parent=None):
    """A mesh object of one colour."""
    import bpy

    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(points, [], faces)
    mesh.materials.append(material(color))
    obj = bpy.data.objects.new(name, mesh)
    obj.location, obj.parent = at, parent
    bpy.context.scene.collection.objects.link(obj)
    return obj


def box(name: str, color: str, size, at=(0, 0, 0), parent=None):
    """A box that stands on ``at``."""
    x, y, z = size[0] / 2, size[1] / 2, size[2]
    points = [(sx * x, sy * y, sz) for sz in (0, z) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    return solid(name, color, points, [(3, 2, 1, 0), (4, 5, 6, 7), *((i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in range(4))],
                 at, parent)


def cone(name: str, color: str, r0: float, r1: float, height: float, at=(0, 0, 0), parent=None, n: int = 24, rough: float = 0.0):
    """A cone or tapered cylinder; ``rough`` makes a hill or a rock of it."""
    ring = [(math.cos(2 * math.pi * i / n), math.sin(2 * math.pi * i / n)) for i in range(n)]
    uneven = [1 + rough * math.sin(2.7 * i) * math.cos(1.3 * i) for i in range(n)]
    points = [(r0 * k * c, r0 * k * s, 0) for (c, s), k in zip(ring, uneven, strict=True)] + \
             [(r1 * k * c, r1 * k * s, height * k) for (c, s), k in zip(ring, uneven, strict=True)]
    return solid(name, color, points, [tuple(range(n - 1, -1, -1)), tuple(range(n, 2 * n)),
                                       *((i, (i + 1) % n, (i + 1) % n + n, i + n) for i in range(n))], at, parent)


def harbour() -> None:
    """The scene: 10 s at 24 fps, seen from the end of a pier."""
    import bpy

    scene = bpy.context.scene
    for obj in [o for o in scene.objects if o.type != "CAMERA"]:
        bpy.data.objects.remove(obj)
    scene.frame_start, scene.frame_end, scene.render.fps = 1, 240, 24
    camera = scene.camera
    camera.location, camera.rotation_euler, camera.data.lens = (0, 0, 3.2), (math.radians(91), 0, 0), 32
    camera.data.clip_end, camera.data.passepartout_alpha = 5000, 0.6

    box("Water", "water", (3000, 3000, 0.1), (0, 1400, -0.1))
    for i, (x, y, r, z) in enumerate(((-420, 900, 260, 90), (-90, 1100, 330, 130), (330, 1000, 280, 80), (620, 900, 240, 120))):
        cone(f"Hill {i + 1}", "hill", r, r * 0.12, z, (x, y, -1), rough=0.12)
    cone("Rock", "rock", 17, 9, 5, (22, 170, -1), n=13, rough=0.25)
    tower = cone("Lighthouse", "white", 3.6, 2.3, 22, (22, 170, 3))
    cone("Band", "red", 3.15, 2.75, 5, (0, 0, 9), tower)
    cone("Gallery", "dark", 3.1, 3.1, 0.6, (0, 0, 22), tower)
    cone("Lamp", "white", 1.7, 1.7, 3, (0, 0, 22.6), tower)
    cone("Cap", "red", 2.2, 0.1, 2, (0, 0, 25.6), tower)

    pier = box("Pier", "wood", (3.2, 24, 0.25), (-7.5, 14, 1.2))
    for i in range(6):
        for side in (-1.4, 1.4):
            cone(f"Pile {i}{side:+.0f}", "wood", 0.16, 0.16, 3, (side, -10 + 4 * i, -1.9), pier, n=8)
    house = box("Boathouse", "red", (8, 9, 4.2), (-21, 46, 0.6))
    solid("Roof", "roof", [(-4.6, -5, 0), (4.6, -5, 0), (4.6, 5, 0), (-4.6, 5, 0), (0, -5, 3), (0, 5, 3)],
          [(0, 1, 4), (2, 3, 5), (1, 2, 5, 4), (3, 0, 4, 5), (3, 2, 1, 0)], (0, 0, 4.2), house)

    boat = solid("Motorboat", "white", [(-3.6, -1.2, 0), (1.6, -1.2, 0), (4.6, 0, 0.5), (1.6, 1.2, 0), (-3.6, 1.2, 0),
                                       (-3.8, -1.5, 1.3), (1.6, -1.6, 1.5), (5.6, 0, 1.9), (1.6, 1.6, 1.5), (-3.8, 1.5, 1.3)],
                 [(4, 3, 2, 1, 0), (5, 6, 7, 8, 9), *((i, (i + 1) % 5, (i + 1) % 5 + 5, i + 5) for i in range(5))])
    box("Cabin", "red", (2.6, 2, 1.3), (0.4, 0, 1.4), boat)
    box("Window", "dark", (2.7, 1.7, 0.5), (0.45, 0, 1.95), boat)
    box("Motor", "dark", (0.7, 0.7, 1.5), (-4, 0, 0.5), boat)
    for frame, x in ((1, -70), (240, 90)):
        boat.location = (x, 48, 0)
        boat.keyframe_insert("location", frame=frame)
    from bpy_extras import anim_utils

    data = boat.animation_data
    for curve in anim_utils.action_get_channelbag_for_slot(data.action, data.action_slot).fcurves:
        for key in curve.keyframe_points:
            key.interpolation = "LINEAR"


def film(work: Path, shots: Path):
    """The steps of the tutorial. Yields the seconds that Blender gets for drawing before the next one."""
    import addon_utils
    import bpy

    addon_utils.enable("bl_ext.user_default.soundstage", default_set=True)
    from bl_ext.user_default.soundstage import job

    window = bpy.context.window_manager.windows[0]
    bpy.context.preferences.view.ui_scale = UI_SCALE

    def area(kind: str):
        return next(a for a in window.screen.areas if a.type == kind)

    def region(kind: str):
        return next(r for r in area("VIEW_3D").regions if r.type == kind)

    def ops(operator: str, **options):
        with bpy.context.temp_override(window=window, area=area("VIEW_3D"), region=region("WINDOW")):
            getattr(bpy.ops.soundstage, operator)(**options)
        region("UI").tag_redraw()

    def select(name: str | None) -> None:
        for obj in bpy.context.scene.objects:
            obj.select_set(obj.name == name)
        bpy.context.view_layer.objects.active = bpy.data.objects.get(name or "")

    def picture(name: str, height: int | None = None) -> None:
        """The window, or the upper part of the sidebar."""
        x, y, (w, h) = 0, 0, (window.width, window.height)
        if height:
            side = region("UI")
            x, y, w, h = side.x, window.height - side.y - side.height, side.width, min(height, side.height)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "x11grab", "-draw_mouse", "0", "-video_size", f"{w}x{h}",
                        "-i", f"{os.environ['DISPLAY']}+{x},{y}", "-frames:v", "1", str(shots / f"{name}.png")], check=True)

    def file(name: str) -> dict:
        return {"directory": str(work), "files": [{"name": name}]}

    harbour()
    yield 0.5
    view = area("VIEW_3D").spaces.active
    view.shading.color_type, view.shading.show_cavity, view.shading.cavity_type = "MATERIAL", True, "BOTH"
    view.shading.background_type, view.shading.background_color = "VIEWPORT", (0.30, 0.38, 0.44)
    view.clip_end, view.show_region_ui = 5000, True
    for overlay in ("floor", "axis_x", "axis_y", "cursor", "relationship_lines", "object_origins"):
        setattr(view.overlay, f"show_{overlay}", False)
    view.region_3d.view_perspective = "CAMERA"
    bpy.context.scene.frame_set(97)
    bpy.ops.wm.save_as_mainfile(filepath=str(work / "harbour.blend"))
    select("Motorboat")
    yield 1
    region("UI").active_panel_category = "SoundStage"
    with bpy.context.temp_override(window=window, area=area("VIEW_3D"), region=region("WINDOW")):
        bpy.ops.view3d.view_center_camera()
    view.region_3d.view_camera_offset = (0.12, 0)
    yield 1.5
    picture("panel-start")

    ops("add_sound", **file("engine.wav"), plays="loop", distance="8")
    yield 1
    picture("panel-loop", 402)
    select("Lighthouse")
    ops("add_sound", **file("horn.wav"), plays="once", distance="30")
    yield 1
    picture("panel-once", 402)
    ops("add_ambience", **file("waves.wav"))
    ops("set_environment", name="outdoors_valley")
    select(None)
    before = set(window.screen.areas)
    with bpy.context.temp_override(window=window, area=area("VIEW_3D"), region=region("WINDOW")):
        bpy.ops.screen.area_split(direction="HORIZONTAL", factor=0.12)
    lower = min((*(set(window.screen.areas) - before), area("VIEW_3D")), key=lambda a: a.y)
    lower.type = "SEQUENCE_EDITOR"
    yield 1.5
    ops("render")
    while job.current.running:
        yield 0.5
    strips = area("SEQUENCE_EDITOR")
    with bpy.context.temp_override(window=window, area=strips, region=next(r for r in strips.regions if r.type == "WINDOW")):
        strips.spaces.active.show_region_footer = strips.spaces.active.show_region_toolbar = False
        strips.spaces.active.show_region_channels = False
        bpy.ops.sequencer.select_all(action="SELECT")
        bpy.ops.sequencer.view_selected()
        bpy.ops.sequencer.select_all(action="DESELECT")
    yield 2
    picture("panel-done")


def run(steps) -> None:
    """Take the next step each time the seconds that the last one yielded are over."""
    import bpy

    def step():
        try:
            return next(steps)
        except StopIteration:
            os._exit(0)  # without asking to save
        except Exception:
            traceback.print_exc()
            os._exit(1)

    bpy.context.preferences.view.show_splash = False
    bpy.app.timers.register(step, first_interval=2, persistent=True)


if __name__ == "__main__":
    if "bpy" in sys.modules:
        run(film(*map(Path, sys.argv[sys.argv.index("--") + 1:])))
    else:
        main()
