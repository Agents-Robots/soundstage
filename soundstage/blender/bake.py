"""Bake a Blender shot into a scene file (scene.json + scene.npz) for the engine.

Run headless (or through ``soundstage bake``)::

    blender -b shot.blend --factory-startup -y --python-exit-code 1 \
        --python soundstage/blender/bake.py -- --out audio/bake/shot1 \
        [--frames A-B] [--substeps N] [--pad SECONDS] [--run tag_script.py ...] [--set KEY=VALUE ...] \
        [--skip-invalid] [--copy-of ORIGINAL.blend]

Steps: run tagging scripts (``--run``, not saved to the .blend), read the settings and the sources with
their sound files (collect.py), step through frames and sub-frames over the shot plus padding, note the
listener (active camera per frame) and every source's place (tracks.py), its volume and pitch where they
change (animated.py) and how much of its sound arrives (visibility.py), write the scene file
(docs/spec/scene-format.md).

Uses bpy, stdlib and Blender's bundled numpy only.
"""

from __future__ import annotations

import argparse
import importlib.util
import sys
import time
from datetime import datetime, timezone
from pathlib import Path


def _import_package() -> None:
    """Import ``soundstage`` from its own folder. Putting the folder above it on ``sys.path`` would
    expose the venv's site-packages after ``pip install``, whose numpy (built for the venv's Python)
    then shadows Blender's own (#49)."""
    if "soundstage" in sys.modules:
        return
    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("soundstage", root / "__init__.py",
                                                  submodule_search_locations=[str(root)])
    module = importlib.util.module_from_spec(spec)
    sys.modules["soundstage"] = module
    spec.loader.exec_module(module)


_import_package()

import bpy  # noqa: E402
import numpy as np  # noqa: E402

from soundstage.blender import collect, physics, util, viewport  # noqa: E402
from soundstage.blender.animated import Animated  # noqa: E402
from soundstage.blender.contacts import Contacts  # noqa: E402
from soundstage.blender.emitters import Places  # noqa: E402
from soundstage.blender.tracks import Shot, Tracks, padding_warning, shot_of  # noqa: E402
from soundstage.blender.util import detail, log  # noqa: E402
from soundstage.blender.visibility import Visibility  # noqa: E402
from soundstage.console import count  # noqa: E402

FORMAT = "soundstage.scene"
VERSION = 2
LISTED_SOURCES = 20
"""Sources named one by one at the end; the rest only with ``--verbose``."""
PROGRESS_EVERY_S = 0.5


def parse_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="bake.py")
    p.add_argument("--out", required=True, help="output directory for scene.json and scene.npz")
    p.add_argument("--frames", help="frame range A-B (default: scene range)")
    p.add_argument("--substeps", type=int, help="sub-frames per frame (default: scene setting)")
    p.add_argument("--pad", type=float, help="padding in seconds before and after (default: scene setting)")
    p.add_argument("--run", action="append", default=[], help="script to run before baking")
    p.add_argument("--scene", help="scene name (default: the active scene)")
    p.add_argument("--set", action="append", default=[], metavar="KEY=VALUE",
                   help="scene setting for this bake, or SOUNDS.KEY=VALUE for the sounds that a pattern names")
    p.add_argument("--skip-invalid", action="store_true", help="drop invalid tags instead of failing")
    p.add_argument("--copy-of", metavar="FILE", help="the .blend that this one is a copy of: // in sounds and settings "
                   "is its folder, and the scene file names it")
    p.add_argument("--need-sounds", action="store_true", help="fail on a scene without sounds")
    return p.parse_args(argv)


def follow(scene, shot: Shot, tracks: Tracks, changes: Animated, contacts: Contacts, visibility: Visibility | None,
           listener: str | None) -> None:
    """Step through the shot and note every sample. Objects that nothing baked depends on are hidden
    meanwhile, and the scene is left at the frame it was at."""
    original_frame = scene.frame_current
    needed = [obj for em in [*tracks.owners, *changes.owners] for obj in (em.obj, em.instancer)]
    needed += [*contacts.needed, util.listener_object(scene, listener)]
    if visibility is not None:
        needed += visibility.occluders.evaluated_objects()
    hidden = util.hide_unneeded(scene, needed)
    n, sources, places = len(shot.frames), len(tracks.owners), Places([*tracks.owners, *contacts.owners])
    followed = f"{count(sources, 'sound source')} and the camera" if sources else "the camera"
    log(f"following {followed} over frames {shot.start} to {shot.end} "
        f"({(shot.end - shot.start + 1) / shot.fps:.1f} s at {shot.fps:g} fps)")
    detail(f"baking frames {shot.first}..{shot.last} x{shot.substeps} ({n} samples), {sources} spatial sources"
           + (f"; {len(hidden)} of {len(scene.objects)} objects hidden while sampling (nothing baked depends on them)"
              if hidden else ""))
    started = shown = time.perf_counter()
    for k, f in enumerate(shot.frames):
        now = time.perf_counter()
        if k and now - shown > PROGRESS_EVERY_S:
            util.progress(f"  {100 * k // n} %, about {(now - started) * (n - k) / k:.0f} s to go")
            shown = now
        if k and k % max(1, n // 10) == 0:
            detail(f"  {k}/{n} samples, {now - started:.0f} s, about {(now - started) * (n - k) / k:.0f} s to go")
        util.set_frame(scene, float(f))
        depsgraph = bpy.context.evaluated_depsgraph_get()
        ear = util.listener_object(scene, listener)
        if ear is None:
            raise SystemExit(f"no camera is active at frame {f:g}")
        places.step(depsgraph)
        at = tracks.sample(k, places, ear)
        changes.sample(k, depsgraph)
        contacts.sample(places)
        if visibility is not None:
            visibility.sample(k, depsgraph, at, tracks.src_pos[:k + 1])
    util.unhide(hidden)
    scene.frame_set(original_frame)


def bake(args: argparse.Namespace) -> None:
    util.activate_scene(args.scene)
    util.run_scripts(args.run)
    scene = bpy.context.scene
    settings, sounds = collect.read_settings(scene, args.set)
    if args.substeps is not None:
        settings["substeps"] = args.substeps
    if args.pad is not None:
        settings["pad_seconds"] = args.pad
    shot, out = shot_of(scene, args.frames, settings), Path(args.out).resolve()
    blend = args.copy_of or bpy.data.filepath
    base = str(Path(blend).parent) if blend else None
    settings["reverb"] = collect.resolve_reverb(settings["reverb"], settings["samples_root"], base)
    collect.check_listener(scene, settings["listener"])
    viewport.enable(scene, [scene.objects[settings["listener"]]] if settings["listener"] else [])
    physics.run(scene, shot.last)

    warnings = []

    def warn(message: str | None) -> None:
        if message:
            log(f"WARNING {message}")
            warnings.append(message)

    sources, owners, doubts = collect.collect_sources(scene, settings, sounds, args.skip_invalid, out,
                                                      (shot.start, shot.end), shot.scale, base)
    for w in doubts:
        warn(w)
    if not sources:
        what_to_do = collect.nothing_to_hear(scene, settings["read_speakers"])
        if args.need_sounds:
            raise SystemExit(what_to_do)
        log(f"WARNING {what_to_do}")
    for hint in collect.hints(scene, shot, sources, owners):
        log(f"HINT {hint}")

    spatial = [s for s in sources if s["spatial"]]
    for s in sources:
        s["track"] = None
    for track, s in enumerate(spatial):
        s["track"] = track
    tracks = Tracks(shot, spatial, [em for em, s in zip(owners, sources) if s["spatial"]])
    changes, contacts = Animated(shot, sources, owners), Contacts(scene, shot, sources, owners)
    visibility = Visibility.of(scene, shot, spatial, settings, changes)
    warn(visibility and visibility.problem)
    follow(scene, shot, tracks, changes, contacts, visibility, settings["listener"])
    seen, occlusion = visibility.finish() if visibility else ({}, None)
    warn(tracks.missing())
    for doubt in [*changes.doubts(), *contacts.finish(sources, owners)]:
        warn(doubt)
    warn(padding_warning(shot, spatial, tracks, settings["speed_of_sound"]))

    out.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out / "scene.npz", **tracks.arrays(), **changes.arrays(), **seen)
    util.write_json(out / "scene.json", {
        "format": FORMAT,
        "version": VERSION,
        "created": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "generator": {"tool": "soundstage.blender.bake", "blender_version": util.blender_version()},
        "blend_file": blend,
        "scene": scene.name,
        "time": {
            "fps": scene.render.fps,
            "fps_base": round(scene.render.fps_base, 6),  # stored as float32 in Blender
            "frame_start": shot.start,
            "frame_end": shot.end,
            "substeps": shot.substeps,
            "pad_frames_before": shot.pad,
            "pad_frames_after": shot.pad,
        },
        "units": {"scale_length": shot.scale},
        "settings": settings,
        "listener": {"objects": tracks.listeners},
        "occlusion": occlusion,
        "sources": sources,
        "arrays": "scene.npz",
        "warnings": warnings,
    })
    for i, s in enumerate(sources):
        (log if i < LISTED_SOURCES else detail)(f"  {collect.describe(s)}")
    if len(sources) > LISTED_SOURCES:
        log(f"  and {len(sources) - LISTED_SOURCES} more (--verbose lists them all)")
    (detail if args.need_sounds else log)(f"wrote {out / 'scene.json'}")  # one step of many in "make"


if __name__ == "__main__":
    util.run(bake, parse_args(util.script_args()))
