"""From a scene file to finished files: render, master, write, and say what came out.

Shared by ``soundstage render``, which leaves levels as they are unless asked, and ``soundstage make``,
which starts at the .blend and ends at a file ready to be heard: its loudness is set to
``MAKE_LUFS`` under a true peak of ``MAKE_DBTP``, and everything in between stays in one folder beside
the output (``work_folder``).

The engine is imported when it is needed, so that ``--help`` and the scans stay quick.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path

from soundstage import changes
from soundstage.console import Progress, show, span, table

MAKE_LUFS = -16.0
"""Loudness of ``make``: between online video (about -14) and broadcast (-23), as podcasts and many
players' own levelling."""
MAKE_DBTP = -1.0


@dataclass
class Job:
    """One render and what to write of it."""

    scene: Path
    output: Path | None = None  # None: mix.wav next to the scene file
    overrides: list[str] = field(default_factory=list)  # KEY=VALUE scene settings, SOUNDS.KEY=VALUE for sounds
    gains: list[str] = field(default_factory=list)  # SOUNDS=DB on top of their levels
    quality: str | None = None
    frames: str | None = None
    solo: list[str] = field(default_factory=list)
    mute: list[str] = field(default_factory=list)
    stems: bool = False
    pcm24: bool = False
    normalize: float | None = None
    limit: float | None = None
    louder: str = "--normalize -16 --limit -1"  # the options that raise a quiet mix, for the hint
    report: Path | None = None
    plot: Path | None = None
    strict: bool = False
    warned: list[str] = field(default_factory=list)  # warnings that the bake just showed
    hinted: list[str] = field(default_factory=list)  # the bake's hints, for the report


def work_folder(output: Path) -> Path:
    """Where ``make`` keeps the scene file and the report of an output (``shot.wav.soundstage``: one per
    file, so that a report always belongs to its sound)."""
    return output.with_name(f"{output.name}.soundstage")


def frame_range(text: str | None, scene) -> tuple[int, int] | None:
    """``--frames A-B`` (or ``A``) checked against the scene's frame range; None for the whole shot."""
    if not text:
        return None
    x, _, y = text.partition("-")
    try:
        first, last = int(x), int(y or x)
    except ValueError:
        raise ValueError(f"--frames expects A-B, got {text!r}") from None
    if not scene.frame_start <= first <= last <= scene.frame_end:
        raise ValueError(f"--frames {text}: must lie within the scene's frames {scene.frame_start}-{scene.frame_end}, "
                         "first before last")
    return first, last


def plot_module():
    """The module that draws the plot. ValueError without matplotlib, which is optional."""
    try:
        from soundstage.engine import plot
    except ImportError as e:
        raise ValueError(f"--plot needs matplotlib (pip install 'soundstage[plot]'): {e}") from None
    return plot


def stem_names(scene) -> set[str]:
    """The stems that a render of ``scene`` can have."""
    return {src.group for src in scene.sources} | {"reverb"}


def produce(job: Job) -> int:
    """Render ``job`` and write its files. Returns the exit code."""
    from soundstage.blender import schema
    from soundstage.engine import advice, mix, panning, render, report
    from soundstage.engine.scene import SceneError, load_scene

    try:
        overrides, sounds = changes.parse_set(job.overrides)
        if job.quality:
            overrides["quality"] = job.quality
        scene = load_scene(job.scene, overrides, sounds + changes.parse_gains(job.gains))
        frames = frame_range(job.frames, scene)
        out = job.output or scene.path.parent / "mix.wav"
        mix.check_output(out, scene.sample_rate, panning.panner_for(scene.settings).layout)
        written = {p.resolve(): p for p in [out, *(mix.stem_path(out, g) for g in stem_names(scene) if job.stems)]}
        for src in scene.sources:
            for sound in (src.params["sample"], *src.params["variants"]):
                if p := written.get(Path(sound).resolve()):
                    raise ValueError(f"{p} is the sound of {src.id}: name another output with -o")
        plot = plot_module() if job.plot else None
    except (SceneError, ValueError) as e:
        show("error", str(e))
        return 1

    line = Progress()
    try:
        # group buses also for the report's per-group metrics; written as files only with --stems
        result = render.render(scene, frames=frames, solo=job.solo, mute=job.mute,
                               stems=job.stems or job.report is not None,
                               progress=lambda done: line.update(f"rendering {100 * done:.0f} %"))
    except (OSError, RuntimeError, ValueError) as e:
        line.clear()
        show("error", str(e))
        return 1
    line.clear()
    result.warnings[:0] = [f"--set {k}: a bake setting, it has no effect on a render (bake again)"
                           for k in overrides if k in schema.BAKE_SETTINGS]
    processing = mix.finish(result.audio, result.stems, result.rate, normalize=job.normalize, limit=job.limit,
                            layout=result.layout)
    if "normalize_gain_db" in processing:
        render.measure_sources(scene, result, 10.0 ** (processing["normalize_gain_db"] / 20.0))
    if cut_off := advice.overshoot(result.audio, out, job.pcm24):
        result.warnings.append(cut_off)
    rep = report.build_report(scene, result, out, overrides, groups=job.report is not None, processing=processing,
                              louder=job.louder)
    hints, rep["hints"] = rep["hints"], job.hinted + rep["hints"]
    try:
        mix.write_sound(out, result.audio, result.rate, pcm24=job.pcm24, layout=result.layout)
        for group, audio in result.stems.items() if job.stems else ():
            mix.write_sound(mix.stem_path(out, group), audio, result.rate, pcm24=job.pcm24, layout=result.layout)
        plotted = plot.write_plot(job.plot, scene, result) if plot else None
        if job.report:
            report.write_report(job.report, rep)
    except (OSError, RuntimeError) as e:  # soundfile reports unwritable files as RuntimeError
        show("error", str(e))
        return 1

    print(summary(out, result, rep["master"], processing))
    print(table([[s["id"], s["group"], s["peak_dbfs"], s["audible_frames"], span(s.get("distance_m"))]
                 for s in result.sources], ["source", "group", "peak dBFS", "audible frames", "dist m"]))
    sys.stdout.flush()
    for w in result.warnings:
        if w not in job.warned:
            show("warning", w)
    for h in hints:
        show("hint", h)
    if job.stems:
        print("stems: " + ", ".join(mix.stem_path(out, g).name for g in result.stems))
    c = result.culling
    if c and (c["skipped_entirely"] or (c["rendered_share"] or 1.0) < 0.995):
        share = f", {100 * c['rendered_share']:.0f} % of voice time rendered" if c["rendered_share"] is not None else ""
        print(f"culling ({c['cull_db']:g} dB): {c['skipped_entirely']} of {c['sources']} sources skipped entirely "
              f"({c['skipped_before_setup']} before setup){share}")
    if result.lod:
        d = result.lod
        print(f"far field (detail_voices {d['detail_voices']}): {d['far_sources']} sources ({d['far_voices']} voices) "
              f"far in {100 * d['far_share']:.0f} % of source time; at most {d['near_voices_max']} near voices at a time")
    if job.plot:
        print(f"plot: {plotted}" if plotted else "plot: no spatial source rendered, nothing to plot")
    if job.report:
        print(f"report: {job.report}")
    return 1 if (job.strict and result.warnings) else 0


def summary(out: Path, result, master: dict, processing: dict) -> str:
    """What was written, its levels, and what was done to them."""
    seconds = len(result.audio) / result.rate
    text = f"wrote {out}: {seconds:.2f} s, frames {result.frames[0]}-{result.frames[1]}, "
    if master["peak_dbfs"] is None:
        return text + "silence"
    lufs = "too short or too quiet for a loudness" if master["lufs_integrated"] is None else \
        f"{master['lufs_integrated']} LUFS"
    text += f"peak {master['peak_dbfs']} dBFS, {lufs}"
    done = []
    if "normalize_gain_db" in processing:
        done.append(f"{processing['normalize_gain_db']:+.1f} dB to reach the loudness")
    if processing.get("limiter_active_s"):
        done.append(f"limiter at work for {processing['limiter_active_s']:.2f} s, up to "
                    f"{processing['limiter_max_reduction_db']:.1f} dB")
    return text + (f" ({'; '.join(done)})" if done else "")


def make(blend: Path, output: Path | None, bake_args: list[str], *, loudness: float | None,
         blender: str | None = None, scripts: bool = True, verbose: bool = False, plot: bool = False, **job) -> int:
    """From a .blend to a finished sound file: bake into the work folder, render, set the loudness.

    ``bake_args`` are for ``blender/bake.py``; ``loudness`` None keeps the scene's own level, below
    ``MAKE_DBTP`` in any case; ``scripts``: whether the .blend's own may run; ``job``: further fields of
    ``Job``."""
    from soundstage.engine import mix
    from soundstage.launch import Said, bake, check_blend

    if not check_blend(blend):
        return 1
    out = output or blend.with_suffix(".wav")
    try:
        mix.check_output(out, mix.MP3_RATES[-1])  # the name; the rate once the scene file has it
        changes.parse_gains(job.get("gains", ()))  # like the plot, said before the bake, which may take long
        if plot:
            plot_module()
    except ValueError as e:
        show("error", str(e))
        return 1
    folder, said = work_folder(out), Said()
    if output is None and out.exists() and not (folder / "report.json").exists():  # perhaps a sound of the scene
        show("error", f"{out} exists, and is not from an earlier 'soundstage make': name the output with -o")
        return 1
    if bake(blend, folder, ["--need-sounds", *bake_args], blender, scripts=scripts, verbose=verbose, said=said):
        return 1
    return produce(Job(folder / "scene.json", out, normalize=loudness, limit=MAKE_DBTP,
                       louder=f"--loudness {MAKE_LUFS:g}", report=folder / "report.json",
                       plot=folder / "plot.png" if plot else None, warned=said.warnings, hinted=said.hints, **job))
