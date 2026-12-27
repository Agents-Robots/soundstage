"""Loudspeakers around the listener: the surround formats of films, 5.1 and 7.1 (``layout.SURROUND``).

- ``gains``: a point source sounds from the two loudspeakers on either side of its direction, by the tangent law and at
  constant power (vector base amplitude panning, Pulkki 1997, in the horizontal plane). There is no loudspeaker
  above or below: the steeper a direction, beyond 45 degrees, the more of the sound comes from all around. The same
  happens to a source that passes through the listener, whose direction gets shorter than 1.
- ``diffuse``: how strong every loudspeaker is in a sound that comes from all sides at once (reverberation).
  The centre is left to what is seen there, and the LFE channel stays empty: it is for effects made for it.
- ``bed``: a stereo sound in the two front loudspeakers.
- ``decoder``: what makes loudspeaker signals of ambisonics (All-Round Ambisonic Decoding, Zotter and Frank
  2012): the sound field is sampled in many directions, and each is panned as a source.

Model and choices: research/models/surround.md; spec: docs/spec/signal-model.md#surround; decision: ADR 0025.
"""

from __future__ import annotations

import functools
import math

import numpy as np
from scipy.special import eval_legendre

from soundstage.engine import ambisonics, hrtf
from soundstage.engine.layout import Layout

DIRECTIONS = 5000
"""Directions in which ``decoder`` samples the sound field."""


@functools.cache
def _ring(azimuths: tuple[float | None, ...]) -> tuple[np.ndarray, np.ndarray]:
    """The loudspeakers from the left round the front to the right: azimuths (rad) and channels, with the last one again
    before the first and the first one after the last."""
    placed = sorted((math.radians(a), c) for c, a in enumerate(azimuths) if a is not None)
    placed = [(placed[-1][0] - 2 * math.pi, placed[-1][1]), *placed, (placed[0][0] + 2 * math.pi, placed[0][1])]
    return np.array([a for a, _ in placed]), np.array([c for _, c in placed])


@functools.cache
def diffuse(layout: Layout) -> np.ndarray:
    """Amplitude of every channel in a sound from all sides: the same power from each loudspeaker but the
    centre, 1 in all."""
    used = np.array([bool(a) for a in layout.azimuths])  # neither 0 degrees nor None
    return used / math.sqrt(used.sum())


def gains(q: np.ndarray, layout: Layout) -> np.ndarray:
    """Gains (..., channels) of point sources in the directions ``q`` (..., 3): camera space (X right, Y up, -Z
    ahead), length 1 for a full direction. The sum of their squares is 1."""
    at, channel = _ring(layout.azimuths)
    x, z = q[..., 0].ravel(), q[..., 2].ravel()
    theta = np.arctan2(x, -z)
    right = np.clip(np.searchsorted(at, theta, side="right"), 1, len(at) - 1)
    a, b = np.sin(at[right] - theta) ** 2, np.sin(theta - at[right - 1]) ** 2
    around = np.maximum(1.0 - 2.0 * (x * x + z * z), 0.0) ** 2  # 0 up to an elevation of 45 degrees, 1 overhead
    beam = (1.0 - around) / (a + b)
    power = around[:, None] * diffuse(layout) ** 2
    each = np.arange(len(theta))
    power[each, channel[right - 1]] += a * beam
    power[each, channel[right]] += b * beam
    return np.sqrt(power).reshape(*q.shape[:-1], layout.count)


def bed(x: np.ndarray, layout: Layout) -> np.ndarray:
    """A stereo sound (n, 2) in the front loudspeakers, as in a stereo file."""
    out = np.zeros((len(x), layout.count))
    out[:, :2] = x
    return out


@functools.cache
def decoder(order: int, layout: Layout) -> np.ndarray:
    """Gains (channels of ambisonics, loudspeakers). A sound from all sides alike keeps the power of its first
    channel. The higher degrees are tapered so that the energy of a direction points there as strongly as the
    order allows ("max rE": Legendre polynomials at the largest root of the next one)."""
    towards = hrtf.sphere(DIRECTIONS)
    concentration = np.polynomial.legendre.leggauss(order + 1)[0].max()
    taper = np.concatenate([[(2 * degree + 1) * eval_legendre(degree, concentration)] * (2 * degree + 1)
                            for degree in range(order + 1)])
    matrix = (ambisonics.encode(towards, order) * taper).T @ gains(towards, layout)
    return matrix / np.linalg.norm(ambisonics.diffuse(order)[:, None] * matrix)
