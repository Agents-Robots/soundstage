"""The ground reflection (FR-72): how the ground changes the sound it sends back, and the filter for it.

Near the ground a sound arrives twice: directly, and from the ground, later by the longer way
(``geometry.Bounce``). What the ground makes of it is the spherical-wave reflection coefficient Q over a
locally reacting plane (Weyl and van der Pol) whose impedance follows from one number, the flow
resistivity (Miki 1990): near 1 for asphalt and water, falling towards -1 at grazing incidence for grass
and snow, which takes the middle frequencies out of distant sounds.

- ``reflection_coefficient``: Q over frequency, distance and angle.
- ``Reflection``: one source's reflection on the control grid. Q and the longer way (r1 / r2) become the
  gains of a bank of one-pole low-passes (``PoleBank``), fitted at knots every ``KNOT_STEP`` control
  points; the reception side reads the delay line a second time, ``delay`` seconds earlier, runs it
  through the bank (``BankStage``, one per ear) and adds it. Turbulence makes that delay wander
  (``Turbulence``), which blurs the comb filter at high frequencies and long distances.
- ``power_ratio``: the power of both together relative to the direct sound, for the far field and the
  culling estimate.

Geometry and filter are those of the middle of the head for both ears: 9 cm change neither the angle
nor the path difference by anything audible.

Spec: docs/spec/signal-model.md#ground-reflection; model: research/models/ground-reflection.md, E26.
"""

from __future__ import annotations

import functools

import numpy as np
from scipy.special import wofz

from soundstage.engine import kernels, signals
from soundstage.engine.control import ControlGrid
from soundstage.engine.geometry import Bounce

POLES = 10
"""One-pole low-passes in the bank, besides the direct term."""
POLE_HZ = (30.0, 12000.0)
FIT_HZ = (31.5, 18000.0)
FIT_POINTS = 48
FIT_RIDGE = 1e-6
"""Tikhonov term that keeps the bank's gains small (below 30) at the price of 1 dB in the deepest notches."""
KNOT_STEP = 8
"""Control points between two fits of the bank."""

WIND_STRUCTURE = 0.12
"""C_v^2 in m^(4/3)/s^2: moderate turbulence, the value Nord2000 uses."""
TEMPERATURE_STRUCTURE = 0.008
"""C_T^2 in K^2/m^(2/3), likewise."""
OUTER_SCALE_M = 10.0
"""Paths farther apart than this do not differ more: the largest eddies near the ground."""
EDDY_M = 1.0
WIND_MS = 2.0
TURBULENCE_TERMS = 16


def admittance(f: np.ndarray, resistivity: np.ndarray) -> np.ndarray:
    """Normalized surface admittance of ground with flow resistivity ``resistivity`` (kPa s/m^2), time
    dependence e^(+jwt)."""
    x = 0.070 * (f / (1000.0 * resistivity)) ** -0.632
    return 1.0 / (1.0 + x - 1j * (0.107 / 0.070) * x)


def reflection_coefficient(f: np.ndarray, resistivity: np.ndarray, distance: np.ndarray, cos_incidence: np.ndarray,
                           speed_of_sound: float) -> np.ndarray:
    """Q for sound that travelled ``distance`` (m) by way of the ground and met it at the angle with cosine
    ``cos_incidence`` from the normal. Arrays broadcast."""
    b = admittance(f, resistivity)
    plane = (cos_incidence - b) / (cos_incidence + b)
    d = np.sqrt(-1j * np.pi * f / speed_of_sound * distance) * (cos_incidence + b)
    return plane + (1.0 - plane) * (1.0 - 1j * np.sqrt(np.pi) * d * wofz(-d))


class PoleBank:
    """y = g0 x + sum g_k LP_k(x): one-pole low-passes at fixed corners, log-spaced over ``POLE_HZ``, whose
    real gains are fitted to a wanted response by least squares (a matrix, applied to all points at once)."""

    def __init__(self, rate: int):
        self.rate = rate
        self.coef = 1.0 - np.exp(-2.0 * np.pi * np.geomspace(*POLE_HZ, POLES) / rate)
        self.freqs = np.geomspace(FIT_HZ[0], min(FIT_HZ[1], 0.45 * rate), FIT_POINTS)
        basis = self.basis(self.freqs)
        a = np.concatenate([basis.real, basis.imag])
        self.solve = np.linalg.solve(a.T @ a + FIT_RIDGE * np.eye(a.shape[1]), a.T)

    def basis(self, f: np.ndarray) -> np.ndarray:
        """Responses (B, 1 + POLES) of the direct term and every low-pass at ``f`` (B,)."""
        z = np.exp(-2j * np.pi * np.minimum(f, 0.49 * self.rate) / self.rate)[:, None]
        return np.concatenate([np.ones((len(f), 1)), self.coef / (1.0 - (1.0 - self.coef) * z)], axis=1)

    def fit(self, response: np.ndarray) -> np.ndarray:
        """Gains (n, 1 + POLES) for wanted responses (n, FIT_POINTS) at ``freqs``."""
        return np.concatenate([response.real, response.imag], axis=1) @ self.solve.T


@functools.lru_cache(maxsize=8)
def pole_bank(rate: int) -> PoleBank:
    return PoleBank(rate)


class Turbulence:
    """A random field of unit variance, frozen in the air that the wind carries past: sines in random
    directions, so its value depends on the place and time alone, not on which part of a shot is rendered.
    Halfway between source and listener it says how the reflected path's travel time deviates."""

    def __init__(self, seed: int):
        rng = np.random.default_rng([seed, 0x67726F])
        self.waves = rng.normal(0.0, 1.0 / EDDY_M, (TURBULENCE_TERMS, 3))
        self.phase = rng.uniform(0.0, 2.0 * np.pi, TURBULENCE_TERMS)

    def __call__(self, place: np.ndarray, t: np.ndarray) -> np.ndarray:
        blown = place - np.array([WIND_MS, 0.0, 0.0]) * t[:, None]
        return np.sqrt(2.0 / TURBULENCE_TERMS) * np.cos(blown @ self.waves.T + self.phase).sum(axis=1)


def turbulent_spread(bounce: Bounce, speed_of_sound: float) -> np.ndarray:
    """Standard deviation (s) of the difference in travel time between the two paths: Kolmogorov
    turbulence between two paths that are farthest apart, by ``2 hs hl / (hs + hl)``, over the bounce."""
    strength = (TEMPERATURE_STRUCTURE / 288.0 ** 2 + 22.0 / 3.0 * WIND_STRUCTURE / speed_of_sound ** 2)
    apart = np.minimum(2.0 * bounce.source_height * bounce.listener_height
                       / (bounce.source_height + bounce.listener_height), OUTER_SCALE_M)
    return np.sqrt(0.273 * strength * bounce.distance * apart ** (5.0 / 3.0)) / speed_of_sound


def power_ratio(f: np.ndarray, response: np.ndarray, delay: np.ndarray, spread: np.ndarray,
                octaves: float = 1.0 / signals.BANDS_PER_OCTAVE) -> np.ndarray:
    """Power of the direct sound and its reflection together relative to the direct sound alone (n, B), in
    bands ``octaves`` wide around ``f``: ``response`` (n, B) is the reflection's, later by ``delay`` (n,)."""
    width = f * (2.0 ** (octaves / 2) - 2.0 ** (-octaves / 2))
    together = np.sinc(width * delay[:, None]) * np.exp(-0.5 * (2.0 * np.pi * f * spread[:, None]) ** 2)
    turned = response * np.exp(-2j * np.pi * f * delay[:, None])
    return 1.0 + np.abs(response) ** 2 + 2.0 * turned.real * together


def broadband_gain(f: np.ndarray, share: np.ndarray, bounce: Bounce, speed_of_sound: float) -> np.ndarray:
    """Level (n,) of a sound with its reflection relative to the sound without: ``share`` (B,) of its power in
    bands around ``f``. What a source of the far field gets in place of the filter."""
    q = reflection_coefficient(f, bounce.resistivity[:, None], bounce.distance[:, None], bounce.cos_incidence[:, None],
                               speed_of_sound)
    ratio = power_ratio(f, q * (bounce.weight * bounce.ratio)[:, None], bounce.delay,
                        turbulent_spread(bounce, speed_of_sound))
    return np.sqrt(np.maximum(ratio @ share, 0.0))


class BankStage:
    """The pole bank for one ear's reflection, its gains linear between ``knots`` (control indices), the next
    knot's where that has ``jump`` set."""

    def __init__(self, grid: ControlGrid, knots: np.ndarray, gains: np.ndarray, jump: np.ndarray):
        self.grid, self.knots, self.gains, self.jump = grid, knots, gains, jump
        self.coef, self.at = pole_bank(grid.rate).coef, grid.samples[knots].astype(np.int64)
        self.state = np.zeros(POLES)

    def process(self, x: np.ndarray, a: int, b: int) -> np.ndarray:
        """Output samples [a, b)."""
        return kernels.pole_bank(np.ascontiguousarray(x), a, self.coef, self.at, self.gains, self.jump,
                                 self.state, np.empty(b - a))

    def held(self, index: int) -> BankStage:
        """A copy with constant gains of a control index and the current state (crossfades)."""
        gains = _between(self.knots, self.gains, np.array([index]))
        copy = BankStage(self.grid, np.array([index, index + 1]), np.repeat(gains, 2, axis=0), np.zeros(2, np.uint8))
        copy.state = self.state.copy()
        return copy


def _between(at: np.ndarray, values: np.ndarray, where: np.ndarray) -> np.ndarray:
    """Rows of ``values`` at ``at``, linear in between."""
    k = np.clip(np.searchsorted(at, where, side="right") - 1, 0, len(at) - 2)
    f = np.clip((where - at[k]) / (at[k + 1] - at[k]), 0.0, 1.0)[:, None]
    return values[k] * (1.0 - f) + values[k + 1] * f


class Reflection:
    """One source's ground reflection on the control grid."""

    def __init__(self, grid: ControlGrid, bounce: Bounce, jumps: np.ndarray, speed_of_sound: float, seed: int):
        """``jumps``: the path's (cuts, teleports), over which nothing is interpolated."""
        self.grid = grid
        self.breaks = np.union1d(jumps, bounce.switches).astype(np.int64)  # where the delay jumps
        self.bank = pole_bank(grid.rate)
        self.extra, self.spread = bounce.delay, turbulent_spread(bounce, speed_of_sound)
        self.delay = bounce.delay + self.spread * Turbulence(seed)(bounce.place, grid.times)
        self.knots = np.unique(np.concatenate([np.arange(0, grid.count, KNOT_STEP), [grid.count - 1],
                                               self.breaks, np.maximum(self.breaks - 1, 0)])).astype(np.int64)
        self.jump = np.isin(self.knots, jumps).astype(np.uint8)
        self.gains = np.zeros((len(self.knots), 1 + POLES))
        on = np.flatnonzero(bounce.weight[self.knots] > 0.0)
        k = self.knots[on]
        q = reflection_coefficient(self.bank.freqs, bounce.resistivity[k, None], bounce.distance[k, None],
                                   bounce.cos_incidence[k, None], speed_of_sound)
        self.gains[on] = self.bank.fit(q * (bounce.weight * bounce.ratio)[k, None])

    def stage(self) -> BankStage:
        return BankStage(self.grid, self.knots, self.gains, self.jump)

    def heard(self, a: int, b: int) -> bool:
        """Whether anything comes from the ground in output samples [a, b)."""
        i = np.searchsorted(self.knots, self.grid.index_of(a), side="right") - 1
        j = np.searchsorted(self.knots, self.grid.index_of(b) + 1)
        return bool(self.gains[max(i, 0):j + 1].any())

    def power_response(self, freqs_hz: np.ndarray, idx: np.ndarray) -> np.ndarray:
        """``power_ratio`` (len(idx), B) at control points ``idx``."""
        response = _between(self.knots, self.gains, idx) @ self.bank.basis(freqs_hz).T
        return power_ratio(freqs_hz, response, self.extra[idx], self.spread[idx])
