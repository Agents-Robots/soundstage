"""Films a racer getting a Speaker object in Blender's own window: the Add menu, the speaker, its sound chosen in
the properties. The menus are the real ones, driven by simulated mouse and key events. Runs inside Blender
on a virtual display (``trailer.py speaker``); nothing is saved.

    blender --enable-event-simulate ... film_test.blend --python speaker.py -- --out <dir>

Writes ``<frame>.png`` and ``info.json`` (per frame: where the speaker is, and the pointer, which the virtual
display does not draw). The file dialog shows folders, so the sounds are loaded beforehand and one is chosen from the list
of the file's sounds, which shows names only.
"""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).parent))
import speaker_shot as shot  # noqa: E402
import window as win  # noqa: E402
from cut import MOMENT, PICK, SPEAKER_FRAMES  # noqa: E402

MENU, ADD, LIST, DISTANCE = 20, 48, 68, 116
"""Frames of the clicks: the Add menu, its Speaker, the list of sounds (``cut.PICK`` takes one), the Distance panel."""
AT = {"rest": (900, 420), "menu": (620, 300), "speaker": (560, 1128), "list": (2292, 388), "sound": (2420, 504), "distance": (2340, 627)}
"""Pointer positions in the window's pixels, from the top left."""
WAY = ((0, "rest"), (MENU - 4, "menu"), (MENU + 3, "menu"), (ADD - 8, "speaker"), (ADD, "speaker"), (LIST - 5, "list"), (LIST + 2, "list"),
       (PICK - 9, "sound"), (PICK, "sound"), (PICK + 6, "sound"), (DISTANCE - 4, "distance"), (SPEAKER_FRAMES, "distance"))


def pointer(i: int) -> tuple[int, int]:
    (a, p), (b, q) = next((u, v) for u, v in zip(WAY, WAY[1:]) if u[0] <= i <= v[0])
    t = (i - a) / (b - a)
    t = t * t * (3 - 2 * t)
    return tuple(round(x + (y - x) * t) for x, y in zip(AT[p], AT[q]))


def event(kind: str, value: str, at: tuple[int, int], **keys) -> None:
    w = win.window()
    w.event_simulate(type=kind, value=value, x=at[0], y=w.height - at[1], **keys)


def click(at: tuple[int, int]) -> None:
    event("LEFTMOUSE", "PRESS", at)
    event("LEFTMOUSE", "RELEASE", at)


def look(view, ship, i: int) -> None:
    at, turn, distance = shot.view(ship, i)
    view.view_location, view.view_rotation, view.view_distance = at, turn.to_quaternion(), distance


def lay_out() -> None:
    """The viewport and the racers as this shot shows them: no lines and axes but the speaker's own."""
    space = win.viewport()
    space.shading.show_object_outline = False
    space.lens, space.region_3d.view_perspective, space.overlay.show_extras = shot.LENS, "PERSP", True
    win.hide([o for o in bpy.data.objects if o.type in ("CAMERA", "LIGHT")])
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    for o in bpy.data.objects:  # those inside instances too
        if o.type == "EMPTY":
            o.empty_display_size = 1e-4
    for m in bpy.data.materials:  # black hulls have no shape in a solid view
        if max(m.diffuse_color[:3]) < 0.06:
            m.diffuse_color = (0.07, 0.08, 0.1, 1)


def film(out: Path, only: set[int]):
    bpy.context.preferences.system.viewport_aa = "FXAA"  # the same for every picture, however often it is drawn
    bpy.context.preferences.view.show_tooltips = False
    ship = shot.hold()
    camera = win.prepare()
    win.cull(camera, [MOMENT], 1430)
    for p in sorted(Path(bpy.path.abspath(shot.SAMPLES)).glob("pod_roar_?.wav")):
        bpy.data.speakers.new(p.stem).sound = bpy.data.sounds.load(str(p))  # the list marks sounds that nothing uses
    yield 1
    yield from win.two_panes("PROPERTIES")
    lay_out()
    scene = bpy.context.scene
    scene.frame_set(MOMENT)
    place = scene.cursor.location = ship @ shot.PLACE
    view = win.area("VIEW_3D").spaces.active.region_3d
    racer = bpy.data.objects[shot.SHIP]
    racer.select_set(True)
    bpy.context.view_layer.objects.active = racer
    yield 1
    info = {}
    for i in range(max(only, default=SPEAKER_FRAMES - 1) + 1):
        at = pointer(i)
        event("MOUSEMOVE", "NOTHING", at)
        if i == MENU:
            event("A", "PRESS", at, shift=True)
            event("A", "RELEASE", at, shift=True)
        elif i in (ADD, LIST, PICK, DISTANCE):
            click(at)
        elif i == PICK - 7:  # the list does not follow simulated moves of the mouse
            event("DOWN_ARROW", "PRESS", at)
            event("DOWN_ARROW", "RELEASE", at)
        yield 0.1
        if i == ADD:
            speaker = bpy.context.view_layer.objects.active
            speaker.parent, speaker.matrix_parent_inverse = racer, ship.inverted()
            win.area("PROPERTIES").spaces.active.context = "DATA"
        look(view, ship, i)
        bpy.context.view_layer.update()
        if only and i not in only:
            continue
        yield 0.3
        info[i] = {"pointer": at, "speaker": win.pixel(place)}
        size = f"{win.window().width}x{win.window().height}"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "x11grab", "-draw_mouse", "0", "-video_size", size,
                        "-i", os.environ["DISPLAY"], "-frames:v", "1", str(out / f"{i:06d}.png")], check=True)
        print(f"frame {i}", flush=True)
    (out / "info.json").write_text(json.dumps(info))
    speaker = bpy.data.objects["Speaker"]
    print("speaker:", speaker.parent.name, speaker.data.sound and speaker.data.sound.name, flush=True)
    os._exit(0)  # without asking to save


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--only", type=int, nargs="*", default=[], help="pictures to take (all)")
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1:])
    win.run(film(a.out, set(a.only)))
