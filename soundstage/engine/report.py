"""Render report (``<mix>.report.json``).

Metrics: sample peak, true peak (4x oversampling), integrated loudness and loudness range (loudness.py),
per group (stems) and per source, plus the render's warnings and hints (advice.py). The report is how agents verify renders without listening (NFR-6).

Format: docs/spec/cli.md#report-mixreportjson.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

import numpy as np

from soundstage.engine import advice, loudness, mix
from soundstage.engine.filters import gain_to_db
from soundstage.engine.layout import STEREO, Layout
from soundstage.engine.render import RenderResult
from soundstage.engine.scene import Scene


def _db(value: float) -> float | None:
    """dB value rounded for JSON; None for silence (or a non-finite value: JSON has no NaN)."""
    return None if not np.isfinite(value) or value <= 0 else round(float(gain_to_db(value)), 2)


def metrics(audio: np.ndarray, rate: int, layout: Layout = STEREO) -> dict:
    peak = float(np.abs(audio).max()) if audio.size else 0.0
    true_peak = float(mix.true_peak(audio).max()) if audio.size else 0.0
    lufs, lra = -np.inf, None
    if peak > 0:
        power = loudness.weighted_power(audio, rate, layout)
        lufs = loudness.integrated(loudness.windows(power, rate, loudness.BLOCK_S))
        lra = loudness.loudness_range(loudness.windows(power, rate, loudness.SHORT_TERM_S))
    return {"peak_dbfs": _db(peak), "true_peak_dbtp": _db(true_peak),
            "lufs_integrated": round(lufs, 2) if np.isfinite(lufs) else None,
            "loudness_range_lu": None if lra is None else round(lra, 2)}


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
