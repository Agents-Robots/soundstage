"""Render orchestration: scene in, sound and statistics out.

``render`` selects the sources, sets up what all of them share (control grid, scene geometry,
interpolator, panner, reverb environment) and hands them to a schedule (``engine/schedule.py``), which
renders them chunk by chunk into the output (``engine/output.py``). Sources feed their group's bus (stems)
and a mono reverb send; the summed send is convolved once per chunk and the reverb return is its own
stem. Stems sum to the master. ``engine/stats.py`` says afterwards what became of every source.

Supports frame sub-ranges and solo/mute (FR-67). Data flow: docs/architecture.md#data-flow-inside-a-render.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np

from soundstage import changes
from soundstage.blender import schema
from soundstage.engine import advice, cull, filters, kernels, panning, propagation, reverb, schedule, stats
from soundstage.engine.control import ControlGrid
from soundstage.engine.geometry import SceneGeometry
from soundstage.engine.layout import STEREO, Layout
from soundstage.engine.output import Output, Window
from soundstage.engine.scene import Scene, Source
from soundstage.engine.schedule import Job
from soundstage.engine.source import RenderContext

AUDIBLE_DBFS = -60.0


@dataclass
class RenderResult:
    audio: np.ndarray  # (n, channels) float64
    rate: int
    frames: tuple[int, int]
    sources: list[dict]
    warnings: list[str] = field(default_factory=list)
    unheard: list[str] = field(default_factory=list)  # those of the warnings that measure_sources wrote
    timing_s: dict = field(default_factory=dict)
    stems: dict[str, np.ndarray] = field(default_factory=dict)  # group -> (n, channels), and "reverb"
    reverb: str | None = None
    reverb_critical_m: float | None = None  # where it is as loud as the direct sound (None: a file as recorded)
    culling: dict | None = None  # summary when cull_db is set
    lod: dict | None = None  # summary when some source was rendered in the far field (detail_voices)
    layout: Layout = STEREO  # what the channels are


def matches(source: Source, pattern: str) -> bool:
    """Whether a pattern names a source (``changes.matches``)."""
    return changes.matches(pattern, source.id, source.group, source.object)


def select(sources: list[Source], solo: list[str], mute: list[str]) -> list[Source]:
    out = [s for s in sources if not s.params["muted"] and (not solo or any(matches(s, p) for p in solo))]
    return [s for s in out if not any(matches(s, p) for p in mute)]


def render(scene: Scene, frames: tuple[int, int] | None = None, solo: list[str] = (),
           mute: list[str] = (), workers: int | None = None, stems: bool = False,
           progress: Callable[[float], None] | None = None) -> RenderResult:
    """``progress`` is called after every chunk with the share that is done."""
    started = time.perf_counter()
    s, rate = scene.settings, scene.sample_rate
    frames = frames or (scene.frame_start, scene.frame_end)
    warnings = scene.warnings + setting_warnings(scene)
    selected = select(scene.sources, list(solo), list(mute))
    for option, patterns in (("--solo", solo), ("--mute", mute)):
        warnings += filter(None, (changes.unknown(f"{option} {p}", p, scene.names) for p in patterns))
    if not scene.sources:
        warnings.append("the scene file has no sources: the render is silent")
    elif not selected:
        warnings.append("no source selected (--solo/--mute): the render is silent")
    panner = panning.panner_for(s)
    env = None
    if s["reverb"]:
        env = reverb.environment(s["reverb"], rate, s["reverb_room_rolloff"], panner.layout, panner.decoder(rate))
    if env is not None and stems and any(src.group == "reverb" for src in selected):
        warnings.append("group 'reverb' shares its stem with the reverb return")
    send_law = reverb.send_law(env, s)
    window = Window.of(scene, frames, env)

    cull_started = time.perf_counter()
    active, estimate = audible_sources(scene, selected, window, send_law)
    cull_s = time.perf_counter() - cull_started

    grid = ControlGrid.covering(window.preroll_start, window.end, rate)
    ctx = RenderContext(scene=scene, grid=grid, geometry=SceneGeometry(scene, grid),
                        interp=propagation.interpolator_for(s["quality"]), panner=panner, rate=rate, send=send_law,
                        output_start=window.start)
    kernels.warmup()
    filters.AirAbsorption(s["air_temperature_c"], s["air_humidity_pct"], ctx.emission_rate)  # fit once, cached
    for src in active:
        for key in schema.unimplemented(src.params, schema.SOURCE_KEYS):
            warnings.append(f"{src.id}: {key!r} is not implemented yet, ignored")

    groups = list(dict.fromkeys(src.group for src in selected))
    out = Output(scene, window, panner.layout.count, groups, len(active), env, stems, progress)
    job = Job(ctx, active, groups, out, s["cull_db"], estimate, workers)
    near = schedule.tiers(job, s["detail_voices"])
    done = schedule.all_near(job) if near is None else schedule.Tiers(job, near, s["detail_voices"]).render()
    warnings += out.finish(float(filters.db_to_gain(s["master_gain_db"])))
    finished = time.perf_counter()

    sources, more = stats.of_sources(ctx.geometry, selected, active, done, out)
    timing = {"load": round(done.loaded_at - started, 3), "dsp": round(finished - done.loaded_at, 3),
              "workers": job.pool_size(len(active))}
    culling = None
    if s["cull_db"] is not None:
        culling = stats.of_culling(sources, len(active), done, out, s["cull_db"])
        timing["cull"] = round(cull_s + done.cull_s, 3)
    result = RenderResult(audio=out.master, rate=rate, frames=frames, sources=sources, warnings=warnings + more,
                          timing_s=timing, stems=out.buses, reverb=env.name if env else None,
                          reverb_critical_m=send_law.critical_m if env else None, culling=culling, lod=done.lod,
                          layout=panner.layout)
    measure_sources(scene, result)
    return result


def setting_warnings(scene: Scene) -> list[str]:
    """Settings that the scene file cannot fully serve."""
    s, baked, warnings = scene.settings, scene.manifest.get("settings", {}), []
    for key in schema.unimplemented(baked, schema.SCENE_SETTINGS):
        warnings.append(f"setting {key!r} is not implemented yet, ignored")
    if s["reverb"] and s["reverb_critical_m"] and s["reverb_send_law"] != "power":
        warnings.append(f"reverb_critical_m has no effect with reverb_send_law {s['reverb_send_law']!r}: it needs 'power'")
    if s["hrtf"] and not (s["channels"] == "stereo" and s["panner"] == "binaural"):
        warnings.append("hrtf has no effect: it needs panner 'binaural', in stereo")
    if panning.through_lens(s):
        if scene.listener_frame is None:
            warnings.append("pan_reference 'screen': the scene file has no frame edges (baked before scene "
                            "format 2, or made without a camera), panning follows the camera")
        elif not np.isfinite(scene.listener_frame).all():
            warnings.append("pan_reference 'screen': the listener is not a perspective camera at some baked "
                            "samples, panning follows the camera there (a 360-degree video takes channels=ambisonic)")
    if (scene.manifest.get("occlusion") or {}).get("direct_share") and (
            s["detail_voices"] is None or s["detail_voices"] > baked.get("detail_voices")):
        warnings.append(f"visibility was baked from the direct path alone for sources beyond 2 x detail_voices "
                        f"{baked.get('detail_voices')} per group; with detail_voices {s['detail_voices']} some near "
                        "sources get it: bake with the same detail_voices for every path")
    return warnings


def audible_sources(scene: Scene, selected: list[Source], window: Window,
                    send_law: reverb.SendLaw | None) -> tuple[list[Source], np.ndarray | None]:
    """The sources that culling does not drop before their setup, and their estimated level per decision
    block (None where neither culling nor the far field needs it)."""
    cull_db = scene.settings["cull_db"]
    if (cull_db is None and scene.settings["detail_voices"] is None) or not selected or not window.chunks:
        return selected, None
    levels = cull.estimates(scene, selected, window.spans, send_law)
    if cull_db is None:
        return selected, levels[1]
    dropped = cull.before_setup(scene, selected, window.spans, cull_db, send_law, levels)
    return [src for src, gone in zip(selected, dropped) if not gone], levels[1][~dropped]


def measure_sources(scene: Scene, result: RenderResult, gain: float = 1.0) -> None:
    """Fill in how loud every source is in the output (``peak_dbfs``, ``audible_frames``) and warn about
    those never audible. ``gain`` is what normalization put on the mix after the render: a scene far
    below ``AUDIBLE_DBFS`` is heard well once it is raised."""
    sources = {src.id: src for src in scene.sources}
    result.warnings[:] = [w for w in result.warnings if w not in result.unheard]
    result.unheard = []
    whole_shot = result.frames == (scene.frame_start, scene.frame_end)
    threshold = float(filters.db_to_gain(AUDIBLE_DBFS))
    for st in result.sources:
        peaks = st["_frame_peaks"] * gain
        st["peak_dbfs"] = round(float(filters.gain_to_db(peaks.max() if len(peaks) else 0.0)), 2)
        st["audible_frames"] = int(np.sum(peaks > threshold))
        elsewhere = st["active_frames"] is None and not whole_shot  # it plays in a part that is not rendered
        if not st["audible_frames"] and not st.get("_silent") and not elsewhere:
            result.unheard.append(f"{st['id']}: never audible (peak below {AUDIBLE_DBFS:g} dBFS in every frame): "
                                  f"{advice.why_unheard(sources[st['id']], st, scene.settings)}")
    result.warnings += result.unheard
