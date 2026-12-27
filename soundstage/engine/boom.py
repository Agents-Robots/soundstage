"""The sonic boom of a source faster than sound: the N-wave that its Mach cone carries past the listener.

- ``Boom.of``: overpressure, duration and rise time from the speed, the length of the thing and how far away it
  passes (NASA TP-1122 for the first two, measurements near the ground for the third). The shocks of an aircraft
  are kept far enough apart to be heard as two.
- ``Boom.gain``: how loud the wave is in the mix, where sounds have no absolute level: at ``ref_distance``
  beside the source as loud as the full scale of its file, and weaker with the 3/4 power of the distance.
- ``Boom.wave``: the N-wave as samples, computed from its spectrum: no aliasing of the shocks, and exact in time.
- ``Boom.rumble``: what the turbulence of the air leaves behind a shock, a noise that fades and gets duller.
- ``Boom.samples``: the wave with the same rumble behind both shocks.

Where and when a cone passes comes from ``branches.Cone``; ``source.make_renderers`` plays the wave from there.
Spec: docs/spec/signal-model.md#sonic-boom; model: research/models/supersonic.md, E30, E35.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy.fft import irfft, next_fast_len

from soundstage.engine.branches import Cone

SHAPE = 0.087
"""Shape factor K_S of an aircraft with its volume and lift (TP-1122: 0.087 and 0.088 in its two examples)."""
AIR_PA = 101325.0
MACH_LEAST = 1.05
"""Cones of slower sources count as of this Mach number: the laws have no limit at Mach 1."""
RISE_S, RISE_PA, RISE_POWER = 2.5e-3, 55.0, 0.35
"""Time from 10 to 90 % of a shock of ``RISE_PA`` near the ground, and how fast it falls with the pressure."""
LONG_M, GAP_S = 5.0, 0.12
"""Things from this length on are heard with two bangs, as one knows it from aircraft: least time between the shocks."""
RISE_SHARE = 0.05
"""Longest T in relation to the duration: short waves, as from bullets, keep their two shocks."""
TAPER = 5.0 / 6.0
"""Share of the band of the output up to which the spectrum is complete; above, it goes to 0."""
MARGIN_S = 0.002
"""Room on both sides of the wave for the ringing of that."""

# the rumble, in durations of the wave and cycles per duration
TURBULENCE = 0.012
"""Crow's time t_c: the rms behind a shock falls with (t_c / t)^(7/12). 1.2 ms for a boom of 0.1 s."""
RUMBLE = 20.0
"""How long it lasts; the last quarter fades to 0."""
CORNER, CORNER_POWER = 10.0, 0.75
"""Its power per Hz falls with f^2, as that of a shock, up to ``CORNER (CORNER / t)^CORNER_POWER``, and 12 dB per
octave faster above."""
LOWEST, OCTAVES = 2.0, 24
"""Its bands."""


@dataclass(frozen=True)
class Boom:
    """An N-wave in the open air: without the reflection from the ground, which nearly doubles it there."""

    mach: float
    beside_m: float  # distance at which the source passes
    overpressure_pa: float  # of either shock
    duration_s: float  # from one to the other
    physical_s: float  # the same as it follows from speed, length and distance
    rise_s: float  # T of the shock 1/2 (1 + tanh(t / T))

    @classmethod
    def of(cls, cone: Cone, length_m: float, speed_of_sound: float, gap_s: float | None = None) -> Boom:
        """``gap_s``: the time between the shocks; 0: as it follows from the others; None: that, and at least ``GAP_S``
        for things from ``LONG_M`` on."""
        mach = max(cone.mach, MACH_LEAST)
        square = mach * mach - 1.0
        beside = max(cone.distance_m * math.sqrt(square) / mach, length_m)
        pressure = AIR_PA * SHAPE * square ** 0.125 * (length_m / beside) ** 0.75
        physical = 3.42 / speed_of_sound * SHAPE * mach / square ** 0.375 * beside ** 0.25 * length_m ** 0.75
        duration = gap_s or (max(physical, GAP_S) if gap_s is None and length_m >= LONG_M else physical)
        rise = RISE_S * (RISE_PA / pressure) ** RISE_POWER / (2.0 * math.atanh(0.8))
        return cls(mach, beside, pressure, duration, physical, min(rise, RISE_SHARE * duration))

    @property
    def after_s(self) -> float:
        """How long it is heard after the middle of the wave."""
        return (0.5 + RUMBLE) * self.duration_s

    def gain(self, ref_distance: float) -> float:
        """Linear peak of the wave at the listener, relative to full scale."""
        return (self.mach ** 2 - 1.0) ** 0.125 * min(ref_distance / self.beside_m, 1.0) ** 0.75

    def samples(self, rate: int, band: int, late: float = 0.0, seed: int = 0) -> tuple[np.ndarray, int]:
        """The boom with shocks of height 1 at ``rate``, without anything above half of ``band`` (Hz), and the
        index of the sample that lies ``late`` samples before the middle of the wave."""
        wave, middle = self.wave(rate, band, late)
        out = np.concatenate([wave, np.zeros(int(math.ceil(self.after_s * rate)) + 3)])
        for shock in (-0.5, 0.5):
            at = middle + late + shock * self.duration_s * rate
            tail = self.rumble(rate, band, at - math.floor(at), seed)
            out[math.floor(at):][:len(tail)] += tail
        return out, middle

    def wave(self, rate: int, band: int, late: float = 0.0) -> tuple[np.ndarray, int]:
        """The N-wave alone, as ``samples`` gives it."""
        half = 0.5 * self.duration_s
        middle = int(math.ceil((half + 10.0 * self.rise_s + MARGIN_S) * rate))
        n = next_fast_len(2 * middle + 2, real=True)
        w = 2.0 * np.pi * np.arange(n // 2 + 1) * rate / n
        with np.errstate(divide="ignore", invalid="ignore"):
            wave = 2j / half * (np.sin(w * half) / w - half * np.cos(w * half)) / w  # of -t / half between the shocks
            x = 0.5 * np.pi * self.rise_s * w
            shock = np.where(x > 700.0, 0.0, x / np.sinh(np.minimum(x, 700.0)))
        wave[0], shock[0] = 0.0, 1.0
        top = np.pi * band
        above = np.clip((w / top - TAPER) / (1.0 - TAPER), 0.0, 1.0)
        spectrum = wave * shock * 0.5 * (1.0 + np.cos(np.pi * above)) * np.exp(-1j * w * (middle + late) / rate)
        return irfft(spectrum * rate, n)[:2 * middle + 1], middle

    def rumble(self, rate: int, band: int, late: float = 0.0, seed: int = 0) -> np.ndarray:
        """What follows a shock of height 1 that lies ``late`` samples after the first sample: noise in octaves whose
        levels fall over time. The same at every ``rate``, as its spectrum is what is drawn."""
        period = math.ceil(125.0 * RUMBLE * self.duration_s) / 100.0  # hundredths of a second: whole samples
        n, bins = int(round(period * rate)), period / self.duration_s
        t = np.maximum(np.arange(int(RUMBLE * self.duration_s * rate) + 2) - late, 0.0) / rate / self.duration_s
        corner = CORNER * (CORNER / np.maximum(t, 1e-6)) ** CORNER_POWER
        rng = np.random.default_rng([seed, 0x626F6F6D])
        out, power = np.zeros(len(t)), np.zeros(len(t))
        for low in LOWEST * 2.0 ** np.arange(OCTAVES):
            middle = low * math.sqrt(2.0)
            share = 1.0 / (middle * (1.0 + (middle / corner) ** 4))
            power += share
            k = np.arange(math.ceil(low * bins), min(math.ceil(2.0 * low * bins), int(0.5 * TAPER * band * period) + 1))
            if len(k):
                spectrum = np.zeros(n // 2 + 1, dtype=np.complex128)
                spectrum[k] = rng.standard_normal((len(k), 2)) @ [1.0, 1.0j] / k * np.exp(-2j * np.pi * k * late / n)
                # the squares of the whole octave add up to 2 (1 / low - 1 / (2 low)) / bins
                out += np.sqrt(share * low * bins / 2.0) * n * irfft(spectrum, n)[:len(t)]
        s = t / TURBULENCE
        fade = 0.5 * (1.0 + np.cos(np.pi * np.clip(4.0 * t / RUMBLE - 3.0, 0.0, 1.0)))
        return out / np.sqrt(power) * s / (1.0 + s) ** (19.0 / 12.0) * fade
