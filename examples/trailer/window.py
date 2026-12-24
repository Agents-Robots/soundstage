"""Films a race shot in Blender's own window: the viewport through the shot's camera, and the script that
tags the racers being typed beside it. Runs inside Blender on a virtual display (``trailer.py window``);
nothing is saved.

    blender ... film_test.blend --python window.py -- --out <dir> --frames 3996-4204

Writes ``<frame>.png`` and ``info_<first>.json`` (per frame: the corners of the camera's frame in the
window).

A software-rendered window needs seconds per frame, so everything the shot does not show is hidden
first. The window shows no file path and no user name: the outliner and the properties are closed and
Blender keeps the file's name to its title bar, which the virtual display does not draw.
"""

import argparse
import json
import os
import subprocess
import sys
import traceback
from pathlib import Path

import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).parent))
from race_shot import CAMERA, FIRST, LAST  # noqa: E402

SHIPS = [f"ship_{s}" for s in "abcdef"]
TYPE_FROM, TYPE_FRAMES = FIRST - 1, 84
SCRIPT = (Path(__file__).parent / "sounds.py").read_text()
UNSEEN = {"Nature", "Crowds", "Atmosphere", "Staging", "GroundCover", "PackFX", "Gates", "Festival", "AirTraffic", "gg_fires", "gg_dress"}
"""Collections of the race that are heavy and not in this shot, or only glow in a render."""
SMALLEST_PX = 2.0
UI_SCALE, FONT_SIZE, SPLIT, ZOOM = 2.25, 20, 0.56, 29

scene = bpy.context.scene


def window():
    return bpy.context.window_manager.windows[0]


def area(kind: str):
    return next(a for a in window().screen.areas if a.type == kind)


def region(a):
    return next(r for r in a.regions if r.type == "WINDOW")


def in_area(a):
    return bpy.context.temp_override(window=window(), area=a, region=region(a))


def hide(objects) -> None:
    """In the viewport and in the view layer: an animated visibility resets the first."""
    layer = bpy.context.view_layer.objects
    for o in objects:
        o.hide_viewport = True
    for o in objects:
        if o.name in layer:
            o.hide_set(True)


def helper(o) -> bool:
    """Paths, empties, lights, beams and fog volumes, which a solid view shows as lines, boxes and walls."""
    if o.name in SHIPS:
        return False
    if o.name.startswith(("sv_", "ax_", "fw_", "fg_")) or any(s in o.name.lower() for s in ("beam", "xhaust", "spark")):
        return True
    if o.type == "CURVE":
        return o.data.bevel_depth == 0 and o.data.bevel_object is None
    if o.type == "MESH" and not o.data.polygons:
        return True
    return o.display_type in ("BOUNDS", "WIRE") or (o.type in ("LIGHT", "EMPTY") and o.instance_collection is None)


def follow(camera, frame: int) -> None:
    scene.frame_set(frame)
    film = bpy.data.objects[CAMERA]
    camera.matrix_world = film.matrix_world.copy()
    for k in ("lens", "sensor_width", "shift_x", "shift_y"):
        setattr(camera.data, k, getattr(film.data, k))


def cull(camera, frames, width: float) -> None:
    """Hides what is outside the picture, or smaller than ``SMALLEST_PX``, at all of ``frames``."""
    racers = {o for s in SHIPS for o in (bpy.data.objects[s], *bpy.data.objects[s].children_recursive)}
    objects = [o for o in scene.objects if o not in racers and not o.hide_viewport
               and (o.type in ("MESH", "CURVE", "FONT", "SURFACE") or o.instance_collection)]
    size, keep = {}, set()

    def ball(o):
        c = o.instance_collection
        if o.type == "EMPTY" and c:
            if c.name not in size:
                size[c.name] = max(((q.matrix_world @ Vector(b)).length for q in c.all_objects if q.type in ("MESH", "CURVE") for b in q.bound_box), default=0)
            return o.matrix_world.translation, size[c.name] * max(o.matrix_world.to_scale())
        box = [o.matrix_world @ Vector(q) for q in o.bound_box]
        centre = sum(box, Vector()) / 8
        return centre, max((q - centre).length for q in box)

    for f in frames:
        follow(camera, f)
        bpy.context.view_layer.update()
        to_camera, half = camera.matrix_world.inverted(), camera.data.sensor_width / camera.data.lens
        for o in objects:
            if o in keep:
                continue
            centre, r = ball(o)
            q = to_camera @ centre
            depth = max(1.0, -q.z)
            if q.length < r * 1.2:
                keep.add(o)
            elif q.z <= r and 2 * r / q.length * width / half >= SMALLEST_PX and abs(q.x) - r * 1.2 <= depth * 0.56 * half and abs(q.y) - r * 1.2 <= depth * 0.5 * half:
                keep.add(o)
    hide([o for o in objects if o not in keep])
    print(f"{len(keep)} of {len(objects)} objects shown", flush=True)


def prepare():
    """The scene as the window shows it; returns the camera it looks through."""
    preferences = bpy.context.preferences
    preferences.filepaths.use_auto_save_temporary_files = False
    preferences.view.ui_scale, preferences.view.show_developer_ui, preferences.view.show_splash = UI_SCALE, False, False
    for o in scene.objects:
        o.select_set(False)
    for c in scene.collection.children_recursive:
        if c.name.split(".")[0] in UNSEEN:
            c.hide_viewport = True
    hide([o for o in bpy.data.objects if o.hide_viewport or helper(o)])
    for m in list(scene.timeline_markers):
        scene.timeline_markers.remove(m)
    camera = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
    camera.data.clip_end, camera.data.passepartout_alpha, camera.data.sensor_fit = 30000, 0.85, "HORIZONTAL"
    scene.collection.objects.link(camera)
    scene.camera = camera
    return camera


def viewport():
    """The viewport's settings, and the shot on the timeline; returns the viewport."""
    view = area("VIEW_3D").spaces.active
    shading, overlay = view.shading, view.overlay
    shading.type, shading.show_shadows, shading.color_type = "SOLID", False, "MATERIAL"
    shading.show_cavity, shading.cavity_type = True, "WORLD"
    shading.background_type, shading.background_color = "VIEWPORT", (0.012, 0.016, 0.024)
    view.clip_end, view.show_region_ui, view.show_region_toolbar, view.show_gizmo = 30000, False, False, False
    for k in ("floor", "axis_x", "axis_y", "extras", "cursor", "motion_paths", "bones", "object_origins", "relationship_lines"):
        setattr(overlay, f"show_{k}", False)
    scene.frame_start, scene.frame_end = FIRST, LAST
    with in_area(area("DOPESHEET_EDITOR")):
        bpy.ops.anim.scene_range_frame()
    return view


def lay_out() -> None:
    """The shot's camera in the viewport, the racers selected, an empty text beside it."""
    text = area("TEXT_EDITOR").spaces.active
    text.text, text.font_size = bpy.data.texts.new("sounds.py"), FONT_SIZE
    text.show_region_footer, text.show_syntax_highlight, text.show_line_numbers = False, True, True
    view = viewport()
    view.region_3d.view_perspective, view.region_3d.view_camera_zoom, view.region_3d.view_camera_offset = "CAMERA", ZOOM, (0, 0)
    for s in SHIPS:
        bpy.data.objects[s].select_set(True)
    bpy.context.view_layer.objects.active = bpy.data.objects[SHIPS[0]]


def pixel(point) -> tuple[float, float]:
    """A point of the scene in window pixels, from the top left."""
    a = area("VIEW_3D")
    r = region(a)
    p = location_3d_to_region_2d(r, a.spaces.active.region_3d, point)
    return r.x + p.x, window().height - (r.y + p.y)


def corners(camera) -> list[tuple[float, float]]:
    """The camera's frame in window pixels."""
    return [pixel(camera.matrix_world @ c) for c in camera.data.view_frame(scene=scene)]


def two_panes(right: str):
    """The viewport, and an area of the kind ``right`` beside it. One step per ``yield``: Blender crashes when
    areas are closed, split and changed within one."""
    window().workspace = bpy.data.workspaces["Layout"]
    yield 1
    for kind in ("OUTLINER", "PROPERTIES"):
        with in_area(area(kind)):
            bpy.ops.screen.area_close()
        yield 1
    with in_area(area("VIEW_3D")):
        bpy.ops.screen.area_split(direction="VERTICAL", factor=SPLIT)
    yield 1
    max((a for a in window().screen.areas if a.type == "VIEW_3D"), key=lambda a: a.x).type = right
    yield 1


def run(steps) -> None:
    """Takes the next step each time the seconds that the last one yielded are over."""
    def step():
        try:
            return next(steps)
        except Exception:
            traceback.print_exc()
            os._exit(1)

    bpy.app.timers.register(step, first_interval=2)


def film(out: Path, first: int, last: int):
    camera = prepare()
    cull(camera, range(FIRST, LAST + 1, 60), 1430)  # all of the shot, so that a part filmed again shows the same
    yield 1
    yield from two_panes("TEXT_EDITOR")
    lay_out()
    yield 2
    info, text, size = {}, bpy.data.texts["sounds.py"], f"{window().width}x{window().height}"
    for f in range(first, last + 1):
        follow(camera, f)
        text.clear()
        text.write(SCRIPT[:int(len(SCRIPT) * min(1.0, max(0, f - TYPE_FROM) / TYPE_FRAMES))])
        bpy.context.view_layer.update()
        with bpy.context.temp_override(window=window()):
            bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=6 if f == first else 1)
        info[f] = {"frame": corners(camera)}
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "x11grab", "-draw_mouse", "0", "-video_size", size,
                        "-i", os.environ["DISPLAY"], "-frames:v", "1", str(out / f"{f:06d}.png")], check=True)
        print(f"frame {f}", flush=True)
        (out / f"info_{first}.json").write_text(json.dumps(info))
    os._exit(0)  # without asking to save


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--frames", required=True, help="A-B")
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1:])
    run(film(a.out, *(int(n) for n in a.frames.split("-"))))
