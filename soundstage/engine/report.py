"""Render report (``<mix>.report.json``).

Metrics: sample peak, true peak (4x oversampling), integrated loudness (pyloudnorm, ITU-R BS.1770),
loudness range (EBU Tech 3342), per group (stems) and per source, plus the render's warnings and
hints (advice.py). The report is how agents verify renders without listening (NFR-6).

Format: docs/spec/cli.md#report-mixreportjson.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pyloudnorm
from pyloudnorm.iirfilter import IIRfilter

from soundstage.engine import advice, mix
from soundstage.engine.filters import gain_to_db
from soundstage.engine.layout import STEREO, Layout
from soundstage.engine.render import RenderResult
from soundstage.engine.scene import Scene


def _db(value: float) -> float | None:
    """dB value rounded for JSON; None for silence (or a non-finite value: JSON has no NaN)."""
    return None if not np.isfinite(value) or value <= 0 else round(float(gain_to_db(value)), 2)


def _k_weighted(audio: np.ndarray, rate: int) -> np.ndarray:
    """BS.1770 K-weighting (the two pyloudnorm filter stages: high shelf, then high-pass) of (n, channels)."""
    x = np.asarray(audio, dtype=np.float64).T  # pyloudnorm filters along the last axis
    for f in (IIRfilter(4.0, 1 / np.sqrt(2), 1500.0, rate, "high_shelf"), IIRfilter(0.0, 0.5, 38.0, rate, "high_pass")):
        x = f.apply_filter(x)
    return x.T


def loudness_range(audio: np.ndarray, rate: int, layout: Layout = STEREO) -> float | None:
    """EBU Tech 3342 loudness range: short-term loudness (3 s windows every 0.1 s), absolute gate
    -70 LUFS, relative gate -20 LU below the gated mean, then the 10th to 95th percentile spread."""
    win, hop = int(3.0 * rate), int(0.1 * rate)
    if len(audio) < win:
        return None
    k = _k_weighted(layout.heard(audio), rate)
    power = (k ** 2).sum(axis=1)
    c = np.concatenate([[0.0], np.cumsum(power)])
    starts = np.arange(0, len(power) - win + 1, hop)
    ms = (c[starts + win] - c[starts]) / win
    st = -0.691 + 10 * np.log10(np.maximum(ms, 1e-20))
    st = st[st > -70.0]
    if len(st) < 2:
        return None
    rel = -0.691 + 10 * np.log10(np.mean(10 ** ((st + 0.691) / 10))) - 20.0
    st = st[st > rel]
    if len(st) < 2:
        return None
    return round(float(np.percentile(st, 95) - np.percentile(st, 10)), 2)


def metrics(audio: np.ndarray, rate: int, layout: Layout = STEREO) -> dict:
    peak = float(np.abs(audio).max()) if audio.size else 0.0
    true_peak = float(mix.true_peak(audio).max()) if audio.size else 0.0
    lufs = None
    if len(audio) >= int(0.4 * rate) and peak > 0:
        value = pyloudnorm.Meter(rate).integrated_loudness(layout.heard(audio))
        lufs = round(float(value), 2) if np.isfinite(value) else None
    return {"peak_dbfs": _db(peak), "true_peak_dbtp": _db(true_peak), "lufs_integrated": lufs,
            "loudness_range_lu": loudness_range(audio, rate, layout) if peak > 0 else None}


def build_report(scene: Scene, result: RenderResult, output: Path, settings_overrides: dict,
                 groups: bool = True, processing: dict | None = None, **advise) -> dict:
    """The render report. ``processing``: what ``mix.finish`` did to the result. ``groups=False`` leaves
    out the per-group metrics (true peak, loudness and range of every group bus, about 1.5 s per group),
    for a render that writes stems but no report. ``advise``: for ``advice.hints``."""
    master, processing = metrics(result.audio, result.rate, result.layout), processing or {}
    by_group = {g: metrics(a, result.rate, result.layout) for g, a in result.stems.items()} if groups else {}
    return {
        "scene": str(scene.path.resolve()),
        "output": str(output.resolve()),
        "sample_rate": result.rate,
        "channels": result.layout.name,
        "channel_names": " ".join(result.layout.channels),
        "frames": list(result.frames),
        "fps": scene.fps,
        "length_samples": len(result.audio),
        "settings": scene.settings,
        "overrides": settings_overrides,
        "changes": [asdict(c) for c in scene.changes],
        "master": master,
        "processing": processing,
        "reverb": result.reverb,
        "reverb_critical_m": result.reverb_critical_m and round(result.reverb_critical_m, 2),
        "groups": by_group,
        "sources": [{k: v for k, v in s.items() if not k.startswith("_")} for s in result.sources],
        "cuts": [float(c) for c in scene.cuts],
        "warnings": result.warnings,
        "hints": advice.hints(scene, result, master, processing, output, by_group, **advise),
        "culling": result.culling,
        "far_field": result.lod,
        "timing_s": result.timing_s,
    }


def write_report(path: str | Path, report: dict) -> Path:
    path = Path(path)
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return path
