"""Ambisonics: sound from all around the listener, as the harmonics of its direction.

- Format AmbiX (Nachbar et al. 2011): channels in the order of their number (ACN, ``l (l + 1) + m``), Schmidt
  semi-normalized (SN3D), so that the first one is the sound itself and no other is louder than it.
- Axes: X ahead, Y to the left, Z up, as seen by the listener (the camera, with its pitch and roll).
- ``encode``: a point source. Solid harmonics, homogeneous polynomials of the direction: with a vector shorter than
  1 the higher ones fade first, so that a source passing through the listener turns into sound from all sides.
- ``bed``: a stereo sound as from two loudspeakers at the left and right.
- ``diffuse``: how strong every channel is in a sound that comes from all sides at once (reverberation).

Model and choices: research/models/ambisonics.md; spec: docs/spec/signal-model.md#ambisonics; decision: ADR 0023.
"""

from __future__ import annotations

import functools
import math

import numpy as np

MAX_ORDER = 7


def channel(degree: int, m: int) -> int:
    """Ambisonic channel number (ACN)."""
    return degree * (degree + 1) + m


@functools.cache
def _norm(degree: int, m: int) -> float:
    """SN3D normalization of the associated Legendre function of ``degree`` and ``m`` >= 0."""
    return math.sqrt((1.0 if m == 0 else 2.0) * math.factorial(degree - m) / math.factorial(degree + m))


def encode(q: np.ndarray, order: int) -> np.ndarray:
    """Gains (..., channels) of point sources in the directions ``q`` (..., 3): camera space (X right, Y up, -Z
    ahead), length 1 for a full direction."""
    x, y, z = -q[..., 2], -q[..., 0], q[..., 1]
    r2 = x * x + y * y + z * z
    out = np.empty((*q.shape[:-1], (order + 1) ** 2))
    cos_m, sin_m = np.ones_like(x), np.zeros_like(x)  # (x + i y)^m: horizontal, times r^m
    sectoral = 1.0  # (2 m - 1)!!, without the Condon-Shortley sign
    for m in range(order + 1):
        if m:
            cos_m, sin_m = x * cos_m - y * sin_m, x * sin_m + y * cos_m
            sectoral *= 2 * m - 1
        before, legendre = np.zeros_like(x), np.full_like(x, sectoral)
        for degree in range(m, order + 1):
            if degree > m:
                before, legendre = legendre, ((2 * degree - 1) * z * legendre - (degree + m - 1) * r2 * before) / (degree - m)
            out[..., channel(degree, m)] = _norm(degree, m) * legendre * cos_m
            if m:
                out[..., channel(degree, -m)] = _norm(degree, m) * legendre * sin_m
    return out


def diffuse(order: int) -> np.ndarray:
    """Amplitude of every channel in a diffuse field, relative to the first: the harmonics of a degree share its
    power, which is that of the first channel."""
    return np.array([1.0 / math.sqrt(2 * degree + 1) for degree in range(order + 1) for _ in range(2 * degree + 1)])


def bed(x: np.ndarray, order: int) -> np.ndarray:
    """A stereo sound (n, 2) as from loudspeakers at +-90 degrees. The first two channels are the sum and the difference
    of its own, which gives a player for stereo the sound back as it was (RFC 8486)."""
    left, right = encode(np.array([[-1.0, 0.0, 0.0], [1.0, 0.0, 0.0]]), order)
    return x[:, :1] * left + x[:, 1:] * right
