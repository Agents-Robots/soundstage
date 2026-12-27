"""Loudness of a sound of any layout: integrated (ITU-R BS.1770-4) and loudness range (EBU Tech 3342).

Both rest on the power of the K-weighted channels, summed with the weights of the layout (``weighted_power``), over
windows that overlap (``windows``). A gain only scales these powers, so that a mix is filtered once, however
often its loudness is asked for (``mix.normalize_gain``). The two filter stages are pyloudnorm's.

Spec: docs/spec/signal-model.md#mixing-and-output.
"""

from __future__ import annotations

import math

import numpy as np
from pyloudnorm.iirfilter import IIRfilter

from soundstage.engine.layout import STEREO, Layout

BLOCK_S = 0.4
"""Window of the integrated loudness."""
SHORT_TERM_S = 3.0
"""Window of the loudness range."""
STEP_S = 0.1
GATE_LUFS = -70.0


def weighted_power(audio: np.ndarray, rate: int, layout: Layout = STEREO) -> np.ndarray:
    """Power (n,) of a sound (n, channels) after the K-weighting, its channels summed with their weights."""
    stages = IIRfilter(4.0, 1 / np.sqrt(2), 1500.0, rate, "high_shelf"), IIRfilter(0.0, 0.5, 38.0, rate, "high_pass")
    power = np.zeros(len(audio))
    for weight, x in zip(layout.weights, audio.T):
        if weight > 0:
            x = x.astype(np.float64)
            for stage in stages:
                x = stage.apply_filter(x)
            power += weight * x * x
    return power


def windows(power: np.ndarray, rate: int, length_s: float) -> np.ndarray:
    """Mean of ``power`` in windows that begin every ``STEP_S``; one that is not complete at the end does not count."""
    size = int(round(length_s * rate))
    starts = (np.arange(int(len(power) / (STEP_S * rate)) + 1) * STEP_S * rate).astype(np.int64)
    starts = starts[starts + size <= len(power)]
    total = np.concatenate([[0.0], np.cumsum(power)])
    return (total[starts + size] - total[starts]) / size


def lufs(power: np.ndarray | float) -> np.ndarray | float:
    return -0.691 + 10.0 * np.log10(np.maximum(power, 1e-20))


def integrated(blocks: np.ndarray) -> float:
    """Integrated loudness (LUFS) of the windows of ``BLOCK_S``: the mean of those above -70 LUFS and above 10 LU below
    the mean of these. -inf: none is."""
    for gate in (lambda _: GATE_LUFS, lambda mean: lufs(mean) - 10.0):
        blocks = blocks[lufs(blocks) > gate(blocks.mean() if len(blocks) else 0.0)]
    return float(lufs(blocks.mean())) if len(blocks) else -math.inf


def loudness_range(short_term: np.ndarray) -> float | None:
    """Loudness range (LU) of the windows of ``SHORT_TERM_S``: from the 10th to the 95th percentile of those above -70
    LUFS and above 20 LU below the mean of these."""
    level = lufs(short_term)
    level = level[level > GATE_LUFS]
    if len(level) < 2:
        return None
    level = level[level > lufs(np.mean(10 ** ((level + 0.691) / 10))) - 20.0]
    if len(level) < 2:
        return None
    return float(np.percentile(level, 95) - np.percentile(level, 10))
