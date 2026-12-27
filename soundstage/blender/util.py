"""Shared helpers for the Blender-side scripts (bake, scan). Runs inside Blender's Python."""

from __future__ import annotations

import json
import runpy
import sys
from collections.abc import Callable
from pathlib import Path

import bpy

import soundstage

PREFIX = "[soundstage]"
DETAIL_PREFIX = "[soundstage.detail]"
PROGRESS_PREFIX = "[soundstage.progress]"
HIDE_UNNEEDED = True
"""Hide what the bake's sampling loop does not read (``hide_unneeded``; False: evaluate everything, tests)."""
PHYSICS_MODIFIERS = {"CLOTH", "SOFT_BODY", "COLLISION", "FLUID", "DYNAMIC_PAINT", "PARTICLE_SYSTEM", "SURFACE"}


def log(msg: str) -> None:
    """Print a line the CLI wrapper picks out of Blender's output. ``WARNING``, ``HINT`` or ``ERROR`` as
    the first word make it one of the command line's own."""
    print(f"{PREFIX} {msg}", flush=True)


def detail(msg: str) -> None:
    """A line for ``--verbose``: counts and timings of the bake's own steps."""
    print(f"{DETAIL_PREFIX} {msg}", flush=True)


def progress(msg: str) -> None:
    """A line that the next one replaces."""
    print(f"{PROGRESS_PREFIX} {msg}", flush=True)


def run(main: Callable, args) -> None:
    """Call a script's ``main``. A ``SystemExit`` with a text ends as an ERROR line, and a Blender that is
    too old says so before anything else fails in it."""
    try:
        if bpy.app.version < soundstage.MIN_BLENDER:
            raise SystemExit(f"this is Blender {blender_version()}; SoundStage needs "
                             f"{'.'.join(map(str, soundstage.MIN_BLENDER))} or newer")
        main(args)
    except SystemExit as e:
        if isinstance(e.code, str):
            log(f"ERROR {e.code}")
            sys.exit(1)
        raise


def absolute(path: str, base: str | None = None) -> str:
    """A path of the .blend as this system finds it; ``base`` is the folder that ``//`` stands for (default: the
    .blend's). A file saved on Windows may have ``\\`` between the folders after it."""
    return bpy.path.abspath(path.replace("\\", "/") if path.startswith("//") else path, start=base)


def script_args() -> list[str]:
    """Arguments after ``--`` on the Blender command line."""
    return sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def run_scripts(paths: list[str]) -> None:
    """Run tagging or generator scripts in the current Blender session (not saved to the .blend). One that
    ends in ``sys.exit()`` or ``sys.exit(0)`` is done; with anything else it has failed."""
    for p in paths:
        log(f"running {p}")
        try:
            runpy.run_path(str(Path(p).resolve()), run_name="__main__")
        except SystemExit as e:
            if e.code not in (None, 0):
                raise SystemExit(f"{p} ended with: {e.code}") from None


def activate_scene(name: str | None):
    """Make the named scene the context scene (for --run scripts too); None keeps the active one."""
    if name:
        scene = bpy.data.scenes.get(name)
        if scene is None:
            raise SystemExit(f"scene {name!r} not found; scenes: {', '.join(s.name for s in bpy.data.scenes)}")
        window = bpy.context.window or next(iter(bpy.context.window_manager.windows), None)
        if window is None:
            raise SystemExit("cannot switch scenes: the file has no window")
        window.scene = scene
    return bpy.context.scene


def parse_frames(text: str | None, scene) -> tuple[int, int]:
    """``--frames A-B`` (or ``A``), default the scene's frame range."""
    if not text:
        return scene.frame_start, scene.frame_end
    a, _, b = text.partition("-")
    try:
        first, last = int(a), int(b or a)
    except ValueError:
        raise SystemExit(f"--frames expects A-B, got {text!r}") from None
    if last < first:
        raise SystemExit(f"--frames {text}: the last frame is before the first")
    return first, last


def fps(scene) -> float:
    return scene.render.fps / round(scene.render.fps_base, 6)


def set_frame(scene, frame: float) -> None:
    """Set a (possibly fractional) frame and update the depsgraph."""
    whole = int(frame // 1)
    scene.frame_set(whole, subframe=frame - whole)


def listener_object(scene, name: str | None):
    if name:
        obj = scene.objects.get(name)
        if obj is None:
            raise SystemExit(f"listener object {name!r} not found")
        return obj
    return scene.camera


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def hide_unneeded(scene, needed: list) -> list:
    """Hide in the viewport, and so leave out of the depsgraph that ``frame_set`` evaluates, every
    object of the scene that none of ``needed`` depends on: ``frame_set`` costs time per object even
    when nothing moves (E15, #28). Dependencies are followed through every ID reference
    (``bpy.data.user_map``: parents, constraints, drivers, modifiers, node trees, instanced
    collections), except through the scene: a driver that reads a scene property (``render.fps``)
    does not need the scene's objects, which the scene references. Cameras stay (markers switch between
    them), and so do objects that take part in physics, which acts on other objects without a
    reference. Returns the hidden objects (``unhide``)."""
    if not HIDE_UNNEEDED:
        return []
    uses: dict = {}
    for used, users in bpy.data.user_map().items():
        for user in users:
            uses.setdefault(user, set()).add(used)
    keep: set = set()
    todo = [o for o in needed if o is not None]
    todo += [o for o in scene.objects if o.type == "CAMERA" or o.rigid_body or o.rigid_body_constraint
             or (o.field and o.field.type != "NONE") or any(m.type in PHYSICS_MODIFIERS for m in o.modifiers)]
    while todo:
        idb = todo.pop()
        if idb not in keep:
            keep.add(idb)
            if not isinstance(idb, bpy.types.Scene):
                todo.extend(uses.get(idb, ()))
    hidden = [o for o in scene.objects if o not in keep and not o.hide_viewport]
    for o in hidden:
        o.hide_viewport = True
    return hidden


def unhide(hidden: list) -> None:
    for o in hidden:
        o.hide_viewport = False


def _curves(user) -> list:
    """The F-curves of the action of an ID's animation data or NLA strip (its slot's, where actions have slots)."""
    try:
        from bpy_extras import anim_utils

        bag = anim_utils.action_get_channelbag_for_slot(user.action, user.action_slot)
        return list(bag.fcurves) if bag else []
    except Exception:  # before Blender 5.0
        return list(getattr(user.action, "fcurves", []))


def fcurves(idb) -> list:
    """The F-curves an ID's own action animates it with."""
    ad = idb.animation_data
    return _curves(ad) if ad and ad.action else []


def animation_of(idb, path: str) -> list:
    """The curves that change a property of an ID: keyframes, in its action or in an NLA strip, and drivers."""
    ad = idb.animation_data
    if not ad:
        return []
    strips = [s for track in ad.nla_tracks for s in track.strips if s.type == "CLIP" and s.action]
    return [c for c in [*fcurves(idb), *ad.drivers, *(c for s in strips for c in _curves(s))] if c.data_path == path]


def collections_of(obj) -> list[str]:
    return [c.name for c in obj.users_collection]


def blender_version() -> str:
    return ".".join(str(v) for v in bpy.app.version)
