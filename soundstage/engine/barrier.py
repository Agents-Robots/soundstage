"""What arrives of a source that something hides (FR-47): around the obstacle, and through it.

The bake says for every visibility sample how much of the first Fresnel zone is open per band and,
where the direct path is closed, how much longer the ways around the obstacle are (over it, left, right
and, for steep lines of sight, below it).

- ``gains``: both turned into the gain at ``ANCHORS_HZ``. With the direct path open the open share
  counts; behind an obstacle the ways around it add up as in ISO 9613-2, ``1 / (3 + 20 N)`` each in
  power with the Fresnel number ``N = 2 delta f / c``, on top of what is scattered into the shadow and
  what passes through the obstacle.
- ``follow``: those gains smoothed over time (the attack and release of ``filters``).
- ``shelf``: the first-order filter with these gains: at low frequencies one level, above its pole
  falling (or rising) towards another. ``BarrierStage`` runs it in the near field; the far field mixes
  the same shelf with one pole for all its sources (``ends``).
- ``Occlusion``: gain and filter of one source on the control grid. Scene files from before the ways were
  baked have none; ``filters.occlusion_filter`` serves them.

Spec: docs/spec/signal-model.md#occlusion; model: research/models/occlusion.md, E27, ADR 0019.
"""

from __future__ import annotations

import functools
import math
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from soundstage.engine import filters, kernels

ANCHORS_HZ = (62.5, 500.0, 4000.0)
SCATTERED_DB = -25.0
"""What reaches the deepest shadow by being scattered (trees, roofs, turbulence): the limit that ISO 9613-2
puts on the attenuation by more than one edge."""
POLES_HZ = (62.5, 16000.0)
"""Range of the shelf's pole."""
FLAT = 1e-3
"""Gains this close to each other (in power) need no filter."""


def _squares(freqs_hz) -> np.ndarray:
    return np.asarray(freqs_hz, dtype=np.float64) ** 2


def around(detours_m: np.ndarray, freqs_hz: np.ndarray, speed_of_sound: float) -> np.ndarray:
    """Power that arrives by the ways ``detours_m`` (..., W) longer than the straight line, relative to the
    open path, at ``freqs_hz`` (F,): (..., F). A way of infinite length brings nothing."""
    n = 2.0 * np.asarray(detours_m, dtype=np.float64)[..., None] * np.asarray(freqs_hz) / speed_of_sound
    return (1.0 / (3.0 + 20.0 * n)).sum(axis=-2)


def gains(visibility: np.ndarray, detours_m: np.ndarray, bands_hz: list[float], through_db: float,
          through_cutoff_hz: float, speed_of_sound: float, freqs_hz: tuple[float, ...] = ANCHORS_HZ) -> np.ndarray:
    """Gain (..., F) at ``freqs_hz`` of what arrives past the obstacles, for ``visibility`` (..., bands) and
    ``detours_m`` (..., W): 0 for every way where the direct path is open, infinite where there is no way.

    Behind an obstacle the open share still counts where it is the larger: a source too wide to be hidden
    (``occlusion_radius``), a gap that the ways have missed.
    """
    f = np.asarray(freqs_hz, dtype=np.float64)
    v = visibility @ np.stack([np.interp(np.log(f), np.log(bands_hz), band) for band in np.eye(len(bands_hz))])
    through = filters.db_to_gain(through_db) / np.sqrt(1.0 + _squares(f / through_cutoff_hz))
    hidden = (detours_m > 0.0).any(axis=-1)
    out = v + (1.0 - v) * through
    if hidden.any():
        way = np.isfinite(detours_m[hidden]).any(axis=1, keepdims=True)
        power = around(detours_m[hidden], f, speed_of_sound) + 10.0 ** (SCATTERED_DB / 10.0) * way + through ** 2
        out[hidden] = np.maximum(v[hidden], np.sqrt(power))
    return np.minimum(out, 1.0)


def _pace(dt: float) -> tuple[float, float]:
    return math.exp(-dt / filters.OCCLUSION_ATTACK_S), math.exp(-dt / filters.OCCLUSION_RELEASE_S)


def follow(x: np.ndarray, dt: float) -> np.ndarray:
    """Gains (n, F) smoothed with the occlusion attack and release."""
    return np.stack([kernels.follow(np.ascontiguousarray(x[:, i]), *_pace(dt), np.empty(len(x)))
                     for i in range(x.shape[1])], axis=1)


def follow_tracks(t: np.ndarray, at: np.ndarray, x: np.ndarray, tracks: np.ndarray, dt: float,
                  state: np.ndarray) -> np.ndarray:
    """``x`` (T, S, F), baked at the times ``at``, read at the times ``t`` (``dt`` apart) for the given tracks, smoothed
    like ``follow``: (n, B, F). ``state`` (B, F), NaN at the start, carries on from one part of ``t`` to the next."""
    return kernels.follow_tracks(t, at, x, tracks, *_pace(dt), state,
                                 np.empty((len(t), len(tracks), x.shape[2])))


def _ends(low: np.ndarray, high: np.ndarray, x: np.ndarray, u: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Powers at 0 Hz and far above the pole of the shelf ``(A + B f^2) / (1 + x f^2)`` that has the powers
    ``low`` and ``high`` at the squared frequencies ``u[0]`` and ``u[-1]``."""
    b = (high * (1.0 + x * u[-1]) - low * (1.0 + x * u[0])) / (u[-1] - u[0])
    a = low * (1.0 + x * u[0]) - b * u[0]
    return np.maximum(a, 0.0), np.maximum(b / x, 0.0)


def shelf(g: np.ndarray, freqs_hz: tuple[float, float, float] = ANCHORS_HZ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The first-order shelf with the gains ``g`` (n, 3) at ``freqs_hz``: its gain at 0 Hz, its pole (Hz) and
    its depth ``rho``, for ``y = gain (x + rho (LP(x) - x))`` with LP a one-pole low-pass.

    Its power ``(A + B f^2) / (1 + X f^2)`` is linear in the unknowns, so three gains give it exactly. Where
    no such filter exists (steeper than one pole, or the middle outside the two ends) the lowest and the
    highest gain are kept and the middle one comes as near as it can. Gains that rise with frequency are
    those of the inverted filter; where that would amplify, it rises to 1 and misses the middle and the highest
    gain by the same ratio.
    """
    u = _squares(freqs_hz)
    p = np.maximum(np.asarray(g, dtype=np.float64), 1e-5) ** 2
    rising = p[:, 2] > p[:, 0]
    q = np.where(rising[:, None], 1.0 / p, p)  # falling now
    low, mid, high = q[:, 0], np.clip(q[:, 1], q[:, 2], q[:, 0]), q[:, 2]
    slope = high * u[2] - low * u[0]
    least = (low - high) / np.maximum(slope, 1e-30)  # one pole, nothing left above it
    most = 1.0 / POLES_HZ[0] ** 2
    least = np.where((slope > 0.0) & (least < most), np.maximum(least, 1.0 / POLES_HZ[1] ** 2), most)
    span, step = u[2] - u[0], u[1] - u[0]
    below = (high * u[2] - low * u[0]) * step - (mid * u[1] - low * u[0]) * span
    above = (mid - low) * span - (high - low) * step
    x = np.where(np.abs(below) > 0.0, above / np.where(below == 0.0, 1.0, below), 0.0)
    a, b = _ends(low, high, np.full_like(low, most), u)
    lowest = (a + b * most * u[1]) / (1.0 + most * u[1])  # the least that the middle can get
    x = np.clip(np.where(mid <= lowest, most, np.where(x > 0.0, x, least)), least, most)
    a, b = _ends(low, high, x, u)
    b = np.maximum(b, a * 1e-6)
    a, b, x = np.where(rising, 1.0 / a, a), np.where(rising, 1.0 / b, b), np.where(rising, x * b / a, x)
    over = b > 1.0
    if over.any():
        a[over], b[over], x[over] = _rising_to_one(p[over], u)
    pole = np.clip(1.0 / np.sqrt(x), *POLES_HZ)
    flat = np.abs(low - high) <= FLAT * low
    a, b = np.minimum(np.where(flat, p[:, 0], a), 1.0), np.minimum(np.where(flat, p[:, 0], b), 1.0)
    return np.sqrt(a), np.where(flat, ANCHORS_HZ[1], pole), 1.0 - np.sqrt(b / a)


def _rising_to_one(p: np.ndarray, u: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """A, B / X and X of the shelf that rises from ``p[:, 0]`` to 1 and whose powers at ``u[1]`` and ``u[2]``
    have the product ``p[:, 1] p[:, 2]``."""
    low, both = p[:, 0], np.minimum(p[:, 1] * p[:, 2], 1.0 - 1e-6)
    second, first, last = u[1] * u[2] * (1.0 - both), (u[1] + u[2]) * (low - both), low ** 2 - both
    x = (-first + np.sqrt(np.maximum(first ** 2 - 4.0 * second * last, 0.0))) / (2.0 * second)
    x = np.clip(x, 1.0 / POLES_HZ[1] ** 2, 0.5 * low / (u[0] * np.maximum(1.0 - low, 1e-6)))
    return low - x * u[0] * (1.0 - low), np.ones(len(p)), x


@dataclass
class Occlusion:
    """What obstacles do to one source, on the control grid."""

    gain: np.ndarray  # (n,) at 0 Hz
    level: np.ndarray  # (n,) gain at 500 Hz, for the report
    stage: Callable[[], object] | None = None  # makes the filter for one channel; None: the gain is all

    @classmethod
    def of(cls, passed: np.ndarray | None, visibility: np.ndarray, bands_hz: list[float], settings: dict, grid,
           rate: int, jumps: np.ndarray) -> Occlusion:
        """From the baked gains ``passed`` (n, 3) or, without them, the open share ``visibility`` (n, bands) alone."""
        dt, middle = grid.step / grid.rate, ANCHORS_HZ[1]
        if passed is None:
            gain, cutoff = filters.occlusion_filter(visibility, bands_hz, settings["occlusion_gain_db"],
                                                    settings["occlusion_cutoff_hz"], dt)
            stage = functools.partial(filters.GridOnePoleStage, grid, cutoff, rate, jumps)
            return cls(gain, gain / np.sqrt(1.0 + (middle / cutoff) ** 2), stage if np.isfinite(cutoff).any() else None)
        smooth = follow(passed, dt)
        gain, pole, rho = shelf(smooth)
        return cls(gain, smooth[:, 1], functools.partial(BarrierStage, grid, pole, rho, rate, jumps) if rho.any() else None)


def ends(g: np.ndarray, pole_hz: float) -> tuple[np.ndarray, np.ndarray]:
    """Gains at 0 Hz and far above the pole (...,), (...,) of the shelf with its pole at ``pole_hz`` that has the
    lowest and the highest of the gains ``g`` (..., 3) at ``ANCHORS_HZ``."""
    a, b = _ends(g[..., 0] ** 2, g[..., 2] ** 2, np.full(g.shape[:-1], 1.0 / pole_hz ** 2), _squares(ANCHORS_HZ))
    return np.sqrt(np.minimum(a, 1.0)), np.sqrt(np.minimum(b, 1.0))


class BarrierStage:
    """Reception-side first-order shelf ``y = x + rho (LP(x) - x)`` with control-rate tracks of its pole and
    depth (per ear); its gain at 0 Hz is part of the source's gain."""

    def __init__(self, grid, pole_hz: np.ndarray, rho: np.ndarray, rate: int, jumps=None):
        self.grid, self.rate, self.jumps, self.rho = grid, rate, jumps, rho
        self.gains = filters.tpt_gain(pole_hz, rate)
        self.state = np.zeros(1)

    def process(self, x: np.ndarray, a: int, b: int) -> np.ndarray:
        """Output samples [a, b)."""
        g = self.grid.linear(self.gains, a, b, self.jumps)
        low = kernels.onepole_cascade(np.ascontiguousarray(x), g[:, None], self.state, np.empty(b - a))
        return x + self.grid.linear(self.rho, a, b, self.jumps) * (low - x)

    def power_response(self, freqs_hz: np.ndarray, idx: np.ndarray) -> np.ndarray:
        """(1 + ((1 - rho) t/g)^2) / (1 + (t/g)^2) at control points ``idx`` (for the culling estimate)."""
        passed = filters._onepole_power(self.gains[idx], filters._warped(freqs_hz, self.rate))
        return passed + (1.0 - passed) * (1.0 - self.rho[idx][:, None]) ** 2

    def held(self, index: int) -> BarrierStage:
        """A copy with the parameters frozen at a control index and the current state (crossfades)."""
        copy = BarrierStage.__new__(BarrierStage)
        copy.grid, copy.rate, copy.jumps = self.grid, self.rate, None
        copy.gains = np.full_like(self.gains, self.gains[index])
        copy.rho = np.full_like(self.rho, self.rho[index])
        copy.state = self.state.copy()
        return copy
