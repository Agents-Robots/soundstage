"""What a render knows of every source afterwards, for the report, the plot and the warnings.

Keys that start with ``_`` stay inside the engine: the report leaves them out.
"""

from __future__ import annotations

import math
import os

import numpy as np

from soundstage.engine import emission, filters, propagation
from soundstage.engine.boom import Boom
from soundstage.engine.control import CONTROL_STEP
from soundstage.engine.geometry import SceneGeometry
from soundstage.engine.output import Output, Window
from soundstage.engine.scene import Scene, Source
from soundstage.engine.schedule import Rendered


def of_sources(geometry: SceneGeometry, selected: list[Source], active: list[Source], done: Rendered,
               out: Output) -> tuple[list[dict], list[str]]:
    """The statistics of every selected source (those not among ``active`` were culled before their setup),
    and warnings. How loud a source is follows from ``render.measure_sources``."""
    scene, window, warnings, non_finite = geometry.scene, out.window, [], []
    before_bake: list[tuple[float, str]] = []
    stats: dict[str, dict] = {}
    chunk_s = np.array([(c1 - c0) / window.rate for c0, c1 in window.chunks])
    total_s = (window.end - window.start) / window.rate
    for i, src in enumerate(active):
        st = stats[src.id] = _entry(src, scene, window)
        if not np.isfinite(out.frame_peak[i]).all():
            non_finite.append(src.id)
        peaks = out.frame_peaks(i)
        st["_frame_peaks"] = np.where(np.isfinite(peaks), peaks, 0.0)
        if done.keep is not None:
            culled = float(np.sum(chunk_s[~done.keep[i].any(axis=0)]))
            st["culled_s"] = round(culled, 2)
            st["_silent"] = culled >= total_s - 1e-9
        if not src.spatial:
            continue
        infos = done.infos[i]
        if infos:
            st |= _ranges(infos)
            clamped = max(x["clamped"] for x in infos)
            if clamped:
                warnings.append(f"{src.id}: playback rate clamped to [{propagation.RATE_MIN:g}, "
                                f"{propagation.RATE_MAX:g}] for {clamped * CONTROL_STEP / window.rate:.2f} s, heard up to "
                                f"{max(x['ahead'] for x in infos):.2f} s early there (an approach near the speed of sound)")
            early = max(x["before_bake"] for x in infos)
            if early:
                before_bake.append((early, src.id))
        # for the debug plot; far-field-only sources have none
        st["_track"] = _merged([x["track"] for x in infos if x.get("track") is not None])
        st |= _hidden(st["_track"], window) | _faster_than_sound(src, geometry, window)
    for src in selected:
        if src.id not in stats:
            stats[src.id] = _entry(src, scene, window) | {"culled_s": round(total_s, 2), "_silent": True}
    if non_finite:
        warnings.append(f"non-finite samples came from {', '.join(non_finite)}")
    if before_bake:
        worst, worst_id = max(before_bake)
        pad = worst - float(scene.seconds(scene.frames[0]))
        warnings.append(f"{len(before_bake)} source(s) need positions from before the baked range (up to "
                        f"{worst:.2f} s, {worst_id}); positions are held there. Bake again "
                        f"with --set pad_seconds={math.ceil(pad * 10) / 10:g} for exact delays and Doppler at the start")
    return [stats[src.id] for src in selected], warnings


def of_culling(sources: list[dict], active: int, done: Rendered, out: Output, cull_db: float) -> dict:
    """The summary of a render with ``cull_db`` (``sources``: the statistics of all selected sources)."""
    skipped = len(sources) - active
    voices = rendered = 0
    if done.keep is not None:
        voices = sum(len(k) for k in done.keep) + skipped
        rendered = sum(int(k.sum()) for k in done.keep)
    share = round(rendered / max(voices * len(out.window.chunks), 1), 4) if done.lod is None else None
    return {"cull_db": cull_db, "sources": len(sources), "skipped_before_setup": skipped,
            "skipped_entirely": sum(bool(st.get("_silent")) for st in sources), "rendered_share": share}


def _entry(src: Source, scene: Scene, window: Window) -> dict:
    return {
        "id": src.id,
        "group": src.group,
        "sample": os.path.basename(src.params["sample"]),
        "mode": src.params["mode"],
        **({"contacts": {"frame": src.params["frame"], **src.contacts}} if src.contacts else {}),
        "gain_db": src.params["gain_db"],
        "spatial": src.spatial,
        "active_frames": _active_frames(src, scene, *window.frames),
        "peak_dbfs": None,  # these two: render.measure_sources
        "audible_frames": 0,
        "_frame_peaks": np.zeros(0),
    }


def _active_frames(src: Source, scene: Scene, fa: int, fb: int) -> list[float] | None:
    """The part of the frames [fa, fb] in which the source plays."""
    plays = emission.sounding(scene, src)
    a = max(scene.frame_start + min(x.start for x in plays) * scene.fps, fa)
    b = min(scene.frame_start + max(x.end for x in plays) * scene.fps, fb)
    return [round(a, 2), round(b, 2)] if a <= b else None


def _ranges(infos: list[dict]) -> dict:
    """Lowest and highest distance, delay, playback rate and level change by motion over a source's voices."""
    if not any(len(info["distance"]) for info in infos):  # faster than sound, and not heard at any time
        return {}

    def span(key: str, digits: int, scale=lambda x: x) -> list[float]:
        x = np.concatenate([info[key] for info in infos])
        return [round(float(scale(v)), digits) for v in (x.min(), x.max())]

    return {"distance_m": span("distance", 2), "delay_ms": span("delay", 1, lambda x: float(x) * 1e3),
            "rate": span("rate", 4), "motion_db": [x + 0.0 for x in span("motion", 2, filters.gain_to_db)]}  # no -0.0


def _faster_than_sound(src: Source, geometry: SceneGeometry, window: Window) -> dict:
    """The speed of a source that overtakes its own sound, and the Mach cones that pass the listener within the
    output's frames, with their sonic booms."""
    if geometry.arrivals(src.track) is None:
        return {}
    if not any(path.audible.any() for path in geometry.paths(src.track)):
        return {"mach_max": round(float(geometry.mach[src.track]), 3), "cones": [], "_silent": False}  # not culled
    scene, cones = geometry.scene, []
    for cone in geometry.cones(src.track):
        frame = scene.frame_start + cone.received_s * scene.fps
        if window.frames[0] <= frame < window.frames[1] + 1:
            cones.append({"frame": round(frame, 2), "mach": round(cone.mach, 3), "distance_m": round(cone.distance_m, 2),
                          "beside_m": round(cone.beside_m, 2)})
            if src.params["boom_length_m"] is not None:
                wave = Boom.of(cone, src.params["boom_length_m"], geometry.c, src.params["boom_gap_s"])
                cones[-1] |= {"boom_pa": round(wave.overpressure_pa, 1), "boom_ms": round(wave.duration_s * 1e3, 2),
                              "boom_physical_ms": round(wave.physical_s * 1e3, 2)}
    return {"mach_max": round(float(geometry.mach[src.track]), 3), "cones": sorted(cones, key=lambda x: x["frame"])}


def _merged(tracks: list[dict]) -> dict | None:
    """The first voice's values per frame, and where that is silent (NaN: one of the paths of a source faster
    than sound) those of the next one that is heard."""
    if not tracks:
        return None
    out = dict(tracks[0])
    for other in tracks[1:]:
        silent = np.isnan(out["distance_m"])
        if not silent.any():
            break
        out = {key: np.where(silent, other[key], x) for key, x in out.items()}
    return out


def _hidden(track: dict | None, window: Window) -> dict:
    """How visible the source is from the listener within the output's frames, and what the obstacles do to its
    level at 500 Hz, if that was baked."""
    if track is None or "visibility" not in track:
        return {}
    fa, fb = window.frames
    inside = (track["frame"] >= fa) & (track["frame"] <= fb) & np.isfinite(track["visibility"])
    v, db = track["visibility"][inside], track["occlusion_db"][inside]
    if not len(v):
        return {}
    return {"visibility": [round(float(v.min()), 2), round(float(v.max()), 2)],
            "occlusion_db": [round(float(db.min()), 1) + 0.0, round(float(db.max()), 1) + 0.0],
            "occluded_frames": int(np.sum(v < 0.5))}
