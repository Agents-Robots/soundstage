"""Command-line entry point ``soundstage`` with the subcommands make, scan, bake, inspect, render,
presets, sounds, preview, blender-path.

- ``make``: from a .blend to a finished sound file in one step (bake, render, set the loudness).
- ``scan``: runs ``blender/scan.py`` headless and prints the cameras, moving objects and static
  objects near the camera path (sound-source candidates); ``--out`` keeps the full JSON.
- ``bake``: runs ``blender/bake.py`` headless and writes scene.json + scene.npz.
- ``inspect``: summarizes a scene file (sources, distance ranges, visibility, blockers, cuts,
  warnings).
- ``render``: renders a scene file to a sound file, optionally with stems, a JSON report and a debug
  plot.
- ``presets``: lists the reverb environments, or finds them by a word.
- ``sounds``: lists the starter sounds, or makes their files.
- ``preview``: muxes a mix with the shot's frames or a video into an MP4 (ffmpeg), for a sync check.
- ``blender-path``: prints the folder that scripts run in Blender put on ``sys.path`` to import
  ``soundstage.blender``.

``make`` and ``render`` do their work in produce.py, Blender is run by launch.py.
Arguments, exit codes and report format: docs/spec/cli.md.
"""

from __future__ import annotations

import argparse
import fnmatch
import importlib.metadata
import json
import math
import os
import platform
import re
import sys
import tempfile
from pathlib import Path

from soundstage import presets, produce
from soundstage.console import count, frame_list, printable, show, span, table
from soundstage.launch import bake, blender_path, checkout, run_blender

EXAMPLES = """\
start here:
  soundstage make shot.blend                    the sound of the shot, as shot.wav next to it
  soundstage make shot.blend -o shot.mp3 --set reverb=forest
  soundstage preview shot.wav --video shot.mp4  picture and sound together

step by step, for more control:
  soundstage scan shot.blend                    what is in the scene: cameras, moving objects, speakers
  soundstage bake shot.blend --out baked        positions and settings, exported from Blender
  soundstage inspect baked                      distances, speeds and what hides what
  soundstage render baked -o mix.wav --report   the sound; repeat with other settings, without Blender

'soundstage COMMAND --help' explains one command. Documentation: https://github.com/Agents-Robots/soundstage
"""


def version() -> str:
    if project := checkout():  # an editable installation remembers the version of the day it was made
        number = project["version"] + " (checkout)"
    else:
        number = importlib.metadata.version("soundstage")
    return f"soundstage {number}, Python {platform.python_version()}, {platform.system()} {platform.machine()}"


def cmd_scan(a: argparse.Namespace) -> int:
    if a.out:
        return scan(a, Path(a.out))
    with tempfile.TemporaryDirectory(prefix="soundstage-") as folder:
        return scan(a, Path(folder) / "scan.json")


def scan(a: argparse.Namespace, out: Path) -> int:
    args = ["--out", str(out.resolve()), "--samples", str(a.samples), "--max-static", str(a.max_static)]
    args += ["--frames", a.frames] if a.frames else []
    args += ["--scene", a.scene_name] if a.scene_name else []
    for r in a.run:
        args += ["--run", str(Path(r).resolve())]
    if run_blender("scan.py", a.blend, args, a.blender, scripts=not a.no_scripts, verbose=a.verbose):
        return 1
    s = json.loads(out.read_text(encoding="utf-8"))
    print(f"\n{s['blend_file']}  scene {s['scene']}: frames {s['frame_start']}-{s['frame_end']} "
          f"@ {s['fps']:g} fps ({s['duration_s']} s), {s['counts']['objects']} objects")
    print("cameras: " + ", ".join(f"{c['name']} (frames {c['first_sampled_frame']}-{c['last_sampled_frame']})"
                                  for c in s["cameras"]))
    cp = s["camera_path"]
    print(f"camera path: {cp['length_m']} m, max {cp['max_speed_m_s']} m/s")
    moving = [m for m in s["moving"] if not m["moves_with_camera"]]
    attached = len(s["moving"]) - len(moving)
    print(f"\nmoving objects ({len(moving)}" + (f", plus {attached} attached to the camera" if attached else "") + "):")
    print(table([[m["name"], m["type"], span(m["distance_m"]), m["closest_frame"], m["side_at_closest"],
                   m["max_speed_m_s"], span(m["moving_frames"])] for m in moving[: a.limit]],
                 ["object", "type", "dist m", "closest", "side", "max m/s", "moving"]))
    print(f"\nstatic objects nearest to the camera ({min(len(s['static_near']), a.limit)} of {s['counts']['static']}):")
    print(table([[m["name"], m["type"], span(m["distance_m"]), m["closest_frame"], m["side_at_closest"]]
                  for m in s["static_near"][: a.limit]], ["object", "type", "dist m", "closest", "side"]))
    if s["tagged"]:
        print(f"\nalready tagged: {len(s['tagged'])} sounds")
    for spk in s.get("speakers", []):
        state = "muted" if spk["muted"] else f"strips at frames {', '.join(f'{f:g}' for f in spk['strip_frames']) or 'none'}"
        print(f"speaker {spk['name']}: {Path(spk['sound']).name if spk['sound'] else 'no sound'}, {state}")
    for it in s.get("instanced_tags", []):
        print(f"tagged object {it['object']} inside {it['instances']} instances")
    if a.out:
        print(f"\nfull JSON: {out}")
    return 0


def bake_args(a: argparse.Namespace) -> list[str]:
    """The arguments for ``blender/bake.py`` that ``bake`` and ``make`` have in common."""
    args = ["--frames", a.frames] if a.frames else []
    args += ["--scene", a.scene_name] if a.scene_name else []
    args += ["--skip-invalid"] if a.skip_invalid else []
    args += ["--copy-of", str(Path(a.copy_of).resolve())] if a.copy_of else []
    args += ["--keep-motion"] if a.keep_motion else []
    for r in a.run:
        args += ["--run", str(Path(r).resolve())]
    for s in a.set:
        args += ["--set", s]
    return args


def cmd_bake(a: argparse.Namespace) -> int:
    args = bake_args(a)
    args += ["--substeps", str(a.substeps)] if a.substeps else []
    args += ["--pad", str(a.pad)] if a.pad is not None else []
    return bake(a.blend, Path(a.out), args, a.blender, scripts=not a.no_scripts, verbose=a.verbose)


def cmd_make(a: argparse.Namespace) -> int:
    return produce.make(Path(a.blend), Path(a.output) if a.output else None, bake_args(a), loudness=a.loudness,
                        blender=a.blender, scripts=not a.no_scripts, verbose=a.verbose, plot=a.plot, stems=a.stems,
                        pcm24=a.pcm24, strict=a.strict, gains=a.gain)


def cmd_inspect(a: argparse.Namespace) -> int:
    import numpy as np

    from soundstage.engine import geometry
    from soundstage.engine.scene import SceneError, load_scene

    try:
        scene = load_scene(a.scene)
    except SceneError as e:
        show("error", str(e))
        return 1
    inside = (scene.frames >= scene.frame_start) & (scene.frames <= scene.frame_end + 1)
    q = geometry.camera_space(scene.listener_matrix[inside], scene.src_pos[inside])
    dist = np.linalg.norm(q, axis=2)
    dt = np.diff(scene.seconds(scene.frames[inside]))
    same_camera = np.diff(scene.listener_index[inside]) == 0  # steps across a recorded cut are not motion
    vis = None
    if scene.src_visibility is not None and scene.vis_frames is not None and len(scene.vis_frames):
        shot = (scene.vis_frames >= scene.frame_start) & (scene.vis_frames <= scene.frame_end)
        vis = scene.src_visibility[shot].mean(axis=2) if shot.any() else None  # (samples, tracks)
    rows, data = [], []
    for s in scene.sources:
        p = s.params
        row = {"id": s.id, "group": s.group, "sample": os.path.basename(p["sample"]), "mode": p["mode"],
               "frame": p["frame"], "spatial": s.spatial}
        if s.spatial and dist.size:
            d = dist[:, s.track]
            row["distance_m"] = [round(float(d.min()), 2), round(float(d.max()), 2)]
            vr = np.diff(d)[same_camera] / dt[same_camera] if same_camera.any() else np.zeros(1)  # > 0 receding
            c = scene.settings["speed_of_sound"]
            row["max_radial_speed_m_s"] = round(float(np.abs(vr).max()), 2)
            # Doppler factor of a moving source: c / (c + v_r), approximate for a moving camera
            row["rate"] = [round(float(c / (c + vr.max())), 3), round(float(c / max(c + vr.min(), 1e-6)), 3)]
            if vis is not None:
                v = vis[:, s.track]
                row["visibility"] = [round(float(v.min()), 2), round(float(v.max()), 2)]
            blocked = (scene.manifest.get("occlusion") or {}).get("blockers", {}).get(s.id)
            if blocked:
                row["blocked_by"] = blocked
        data.append(row)
        rows.append([row["id"], row["group"], row["sample"], row["mode"],
                     frame_list(p["frame"]),
                     span(row.get("distance_m")) if s.spatial else "bed", row.get("max_radial_speed_m_s", "-"),
                     span(row.get("rate")), span(row.get("visibility"))])
    if a.json:
        print(json.dumps({"sources": data, "cuts": scene.cuts.tolist(), "warnings": scene.warnings}, indent=2))
        return 0
    print(f"{scene.path}: frames {scene.frame_start}-{scene.frame_end} @ {scene.fps:g} fps, "
          f"{len(scene.sources)} sources, listener {', '.join(scene.manifest['listener']['objects'])}")
    print(table(rows, ["id", "group", "sample", "mode", "frame", "dist m", "radial m/s", "rate", "visibility"]))
    blocked = [r for r in data if r.get("blocked_by")]
    if blocked:
        print("\nblocked by (share of the paths to the source over the shot):")
        for r in sorted(blocked, key=lambda r: -r["blocked_by"][0][1]):
            print(f"  {r['id']}: " + ", ".join(f"{name} {share:.0%}" for name, share in r["blocked_by"]))
    if len(scene.cuts):
        print("cuts at frames: " + ", ".join(f"{c:g}" for c in scene.cuts))
    for w in scene.warnings:
        show("warning", w)
    return 0


def cmd_render(a: argparse.Namespace) -> int:
    out = Path(a.output) if a.output else (Path(a.scene) if Path(a.scene).is_dir() else Path(a.scene).parent) / "mix.wav"
    return produce.produce(produce.Job(
        Path(a.scene), out, a.set, a.gain, quality=a.quality, frames=a.frames, solo=a.solo, mute=a.mute, stems=a.stems,
        pcm24=a.pcm24, normalize=a.normalize, limit=a.limit, strict=a.strict,
        report=out.with_suffix(".report.json") if a.report else None,
        plot=out.with_suffix(".plot.png") if a.plot else None))


def cmd_preview(a: argparse.Namespace) -> int:
    from soundstage.preview import PreviewError, preview

    wav = Path(a.mix)
    out = Path(a.output) if a.output else wav.with_name(wav.stem + "_preview.mp4")
    try:
        res = preview(wav, out, frames=a.frames, video=a.video, fps=a.fps, start_frame=a.start_frame,
                      video_start_frame=a.video_start_frame, width=a.width, ffmpeg=a.ffmpeg)
    except PreviewError as e:
        show("error", str(e))
        return 1
    first, last = res.picture_frames
    print(f"wrote {out}: frames {first}-{last} @ {float(res.fps):g} fps ({float((last - first + 1) / res.fps):.2f} s)")
    if res.held_frames:
        print(f"{res.held_frames} missing frames hold the previous image")
    if res.audio_offset_samples:
        what = "skipped" if res.audio_offset_samples > 0 else "of silence inserted"
        print(f"audio: {abs(res.audio_offset_samples)} samples {what} to line up with frame {first}")
    return 0


def cmd_presets(a: argparse.Namespace) -> int:
    from soundstage.engine import reverb

    text = " ".join(a.words)
    names = presets.search(text)
    if not names:
        words = {w for name, text in presets.descriptions().items() for w in [name, *re.findall(r"\w+", text.lower())]}
        close = presets.did_you_mean(text, sorted(words))
        show("error", f"no reverb environment has {text!r} in its name or description{close}")
        return 1
    rows = []
    for name in names:
        low, mid, high = reverb.decay_times(presets.presets()[name])
        rows.append([name, f"{mid:.2f}", f"{low:.2f}", f"{high:.2f}", f"{reverb.mix_distance(name):.1f}",
                     presets.descriptions()[name]])
    print(table(rows, ["preset", "decay s", "low s", "high s", "balance m", "sounds like"]))
    print("\nUse one with --set reverb=<preset>, or as the scene setting reverb. Decay: seconds until the reverb is 60 dB "
          "down,\nat middle, low and high pitch. Balance: how far away a sound is when its reverb is as loud as itself; "
          "the smaller,\nthe more reverb (--set reverb_critical_m=METRES changes it). With --set panner=binaural it is a third of this")
    return 0


PLAYS = {"loop": "all the time", "once": "at a frame", "contact": "at contacts"}


def cmd_sounds(a: argparse.Namespace) -> int:
    from soundstage import starter

    if not a.names and not a.all:
        print(table([[name, s.takes, PLAYS[s.plays], f"{s.distance:g} m" if s.distance else "everywhere", s.title]
                     for name, s in starter.SOUNDS.items()],
                    ["sound", "files", "plays", "full volume to", "what it is"]))
        print("\nMake the files of some with 'soundstage sounds NAME ...', of all with --all. They go into the folder\n"
              f"{starter.FOLDER}, or into the one that -o names. They are synthesized, and free to use for anything (CC0)")
        return 0
    chosen = []
    for pattern in ["*"] if a.all else a.names:
        found = fnmatch.filter(starter.SOUNDS, pattern.lower())
        if not found:
            show("error", f"no starter sound is called {pattern!r}{presets.did_you_mean(pattern, starter.SOUNDS)}")
            return 1
        chosen += found
    folder, made = Path(a.output or starter.FOLDER), 0
    for name in dict.fromkeys(chosen):
        there = {f for f in starter.paths(name, folder) if f.exists()}
        try:
            files = starter.write(name, folder)
        except OSError as e:
            show("error", f"cannot write {name} to {printable(str(folder))}: {e.strerror or e}")
            return 1
        for file in files:
            print(f"kept {printable(str(file))}, which was there" if file in there else f"wrote {printable(str(file))}")
            made += file not in there
    print(f"{count(made, 'new file')} in {printable(str(folder))}, free to use for anything (CC0)")
    return 0


def cmd_blender_path(a: argparse.Namespace) -> int:
    print(blender_path())
    return 0


def loudness(text: str) -> float | None:
    """A loudness target in LUFS, or None for ``off``."""
    if text.lower() == "off":
        return None
    try:
        value = float(text)
    except ValueError:
        value = math.nan
    if not -70.0 < value < 0.0:
        raise argparse.ArgumentTypeError(f"expected LUFS between -70 and 0, for example -16, got {text!r}")
    return value


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="soundstage", description="Physically modelled spatial sound for Blender animations.",
                                epilog=EXAMPLES, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--version", action="version", version=version())
    sub = p.add_subparsers(dest="command", metavar="COMMAND")

    in_blender = argparse.ArgumentParser(add_help=False)
    in_blender.add_argument("blend", help="the .blend file; it is read, never saved")
    in_blender.add_argument("--frames", help="frame range A-B (default: the scene's)")
    in_blender.add_argument("--run", action="append", default=[], metavar="SCRIPT",
                            help="Python script to run in Blender first, for example one that tags objects")
    in_blender.add_argument("--scene", dest="scene_name", help="scene name (default: the file's active scene)")
    in_blender.add_argument("--blender", metavar="PATH",
                            help="Blender program (default: SOUNDSTAGE_BLENDER, then PATH, then the usual folders)")
    in_blender.add_argument("--no-scripts", action="store_true",
                            help="do not run the scripts and Python drivers inside the .blend (one from a stranger)")
    in_blender.add_argument("--verbose", action="store_true", help="also print counts and timings of the steps in Blender")
    for_bake = argparse.ArgumentParser(add_help=False)
    for_bake.add_argument("--set", action="append", default=[], metavar="KEY=VALUE",
                          help="scene setting, for example reverb=forest, or one of single sounds: 'Fan*.ref_distance=5'")
    for_bake.add_argument("--skip-invalid", action="store_true", help="drop sounds with errors instead of stopping")
    for_bake.add_argument("--keep-motion", action="store_true",
                          help="only the sounds have changed: take positions, obstacles and contacts from the last time")
    for_bake.add_argument("--copy-of", metavar="FILE",
                          help="the .blend that this one is a copy of; // in sounds and settings stands for its folder")
    writes = argparse.ArgumentParser(add_help=False)
    writes.add_argument("--gain", action="append", default=[], metavar="SOUNDS=DB",
                        help="louder or quieter by so much: 'Fan*=-6', group:engines=3")
    writes.add_argument("--stems", action="store_true", help="also write <output>_stem_<group> files (and _stem_reverb)")
    writes.add_argument("--pcm24", action="store_true", help="24-bit PCM instead of 32-bit float in a WAV")
    writes.add_argument("--plot", action="store_true",
                        help="draw distance, level, side, delay and pitch over the shot (needs matplotlib)")
    writes.add_argument("--strict", action="store_true", help="exit 1 if there are warnings")

    m = sub.add_parser("make", parents=[in_blender, for_bake, writes],
                       help="from a .blend to a finished sound file in one step",
                       description="Bake, render and set the loudness. The scene file and the report stay in the folder "
                       "<output>.soundstage beside the output, for 'soundstage render' and 'soundstage preview'.")
    m.add_argument("-o", "--output", help="sound file; .wav, .flac, .mp3 or .ogg (default: the .blend's name with .wav)")
    m.add_argument("--loudness", type=loudness, default=produce.MAKE_LUFS, metavar="LUFS|off",
                   help=f"loudness of the result (default {produce.MAKE_LUFS:g}); off: the level as it comes from the scene")
    m.set_defaults(func=cmd_make)

    s = sub.add_parser("scan", parents=[in_blender], help="list cameras and sound-source candidates of a .blend")
    s.add_argument("--out", help="write the full JSON here")
    s.add_argument("--samples", type=int, default=60, help="frames sampled over the shot")
    s.add_argument("--max-static", type=int, default=30, help="static objects to include in the JSON")
    s.add_argument("--limit", type=int, default=25, help="rows per table")
    s.set_defaults(func=cmd_scan)

    b = sub.add_parser("bake", parents=[in_blender, for_bake], help="export a .blend shot to scene.json + scene.npz")
    b.add_argument("--out", required=True, help="output directory")
    b.add_argument("--substeps", type=int, help="sub-frames per frame (default: scene setting, 4)")
    b.add_argument("--pad", type=float, help="padding seconds before/after (default: scene setting, 3)")
    b.set_defaults(func=cmd_bake)

    i = sub.add_parser("inspect", help="summarize a scene file")
    i.add_argument("scene", help="scene.json, or the folder that holds it")
    i.add_argument("--json", action="store_true")
    i.set_defaults(func=cmd_inspect)

    r = sub.add_parser("render", parents=[writes], help="render a scene file to a sound file")
    r.add_argument("scene", help="scene.json, or the folder that holds it")
    r.add_argument("-o", "--output", help="sound file; .wav, .flac, .mp3 or .ogg (default: mix.wav next to scene.json)")
    r.add_argument("--frames", help="sub-range A-B (sample 0 = frame A)")
    r.add_argument("--solo", action="append", default=[], metavar="SOUNDS", help="only these: an id, an object or "
                   "group:NAME, with * for any characters")
    r.add_argument("--mute", action="append", default=[], metavar="SOUNDS", help="all but these")
    r.add_argument("--set", action="append", default=[], metavar="KEY=VALUE",
                   help="change a scene setting, or single sounds: 'Fan*.ref_distance=5'")
    r.add_argument("--quality", choices=("standard", "high"), help="interpolation quality (same as --set quality=)")
    r.add_argument("--report", action="store_true", help="write <output>.report.json")
    r.add_argument("--normalize", type=loudness, metavar="LUFS", help="bring the mix to this loudness, for example -16")
    r.add_argument("--limit", type=float, metavar="DBTP", help="true-peak limiter with this ceiling, for example -1")
    r.set_defaults(func=cmd_render)

    e = sub.add_parser("presets", help="list the reverb environments")
    e.add_argument("words", nargs="*", metavar="WORD", help="only those with all these words in name or description")
    e.set_defaults(func=cmd_presets)

    f = sub.add_parser("sounds", help="list the starter sounds, or make their files")
    f.add_argument("names", nargs="*", metavar="NAME", help="sounds to make, also with *, for example 'footsteps_*'")
    f.add_argument("--all", action="store_true", help="make all of them (about 20 MB)")
    f.add_argument("-o", "--output", metavar="FOLDER", help="where the files go (default: starter_sounds)")
    f.set_defaults(func=cmd_sounds)

    v = sub.add_parser("preview", help="mux a mix with the shot's frames or a video into an MP4")
    v.add_argument("mix", help="sound file from make, or from render --report (first frame and fps are in the report)")
    v.add_argument("-o", "--output", help="output MP4 (default: <mix>_preview.mp4)")
    pic = v.add_mutually_exclusive_group(required=True)
    pic.add_argument("--frames", help="directory of numbered images, or a prefix such as renders/frame_")
    pic.add_argument("--video", help="video file whose first frame is --video-start-frame")
    v.add_argument("--fps", type=float, help="frame rate (default: from the report)")
    v.add_argument("--start-frame", type=int, help="frame of the mix's first sample (default: from the report)")
    v.add_argument("--video-start-frame", type=int, help="frame of the video's first frame (default: --start-frame)")
    v.add_argument("--width", type=int, default=1280, help="output width in pixels; 0 keeps the size (default 1280)")
    v.add_argument("--ffmpeg", metavar="PATH", help="ffmpeg program (default: from PATH)")
    v.set_defaults(func=cmd_preview)

    bp = sub.add_parser("blender-path", help="print the folder Blender scripts put on sys.path to import soundstage")
    bp.set_defaults(func=cmd_blender_path)
    return p


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):  # a Windows pipe may not hold every name; none stops the command
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 2
    try:
        code = args.func(args)
        sys.stdout.flush()
        return code
    except KeyboardInterrupt:
        show("error", "stopped")
        return 130
    except BrokenPipeError:  # the reader, such as head, has seen enough
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 1


if __name__ == "__main__":
    sys.exit(main())
