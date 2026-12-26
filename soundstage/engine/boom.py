"""The sonic boom of a source faster than sound: the N-wave that its Mach cone carries past the listener.

- ``Boom.of``: overpressure, duration and rise time from the speed, the length of the thing and how far away it
  passes (NASA TP-1122 for the first two, PCBoom for the third).
- ``Boom.gain``: how loud the wave is in the mix, where sounds have no absolute level: at ``ref_distance``
  beside the source as loud as the full scale of its file, and weaker with the 3/4 power of the distance.
- ``Boom.samples``: the wave as samples, computed from its spectrum: no aliasing of the shocks, and exact in time.

Where and when a cone passes comes from ``branches.Cone``; ``source.make_renderers`` plays the wave from there.
Spec: docs/spec/signal-model.md#sonic-boom; model: research/models/supersonic.md, E30.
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
RISE_PA_S = 0.04788
"""Rise time times overpressure of a steady shock: 1 ms at 1 lb/ft^2."""
RISE_SHARE = 0.05
"""Longest rise time in relation to the duration: short waves, as from bullets, keep their two shocks."""
TAPER = 5.0 / 6.0
"""Share of the band of the output up to which the spectrum is complete; above, it goes to 0."""
MARGIN_S = 0.002
"""Room on both sides of the wave for the ringing of that."""


@dataclass(frozen=True)
class Boom:
    """An N-wave in the open air: without the reflection from the ground, which nearly doubles it there."""

    mach: float
    beside_m: float  # distance at which the source passes
    overpressure_pa: float  # of either shock
    duration_s: float  # from one to the other
    rise_s: float  # T of the shock 1/2 (1 + tanh(t / T))

    @classmethod
    def of(cls, cone: Cone, length_m: float, speed_of_sound: float) -> Boom:
        mach = max(cone.mach, MACH_LEAST)
        square = mach * mach - 1.0
        beside = max(cone.distance_m * math.sqrt(square) / mach, length_m)
        pressure = AIR_PA * SHAPE * square ** 0.125 * (length_m / beside) ** 0.75
        duration = 3.42 / speed_of_sound * SHAPE * mach / square ** 0.375 * beside ** 0.25 * length_m ** 0.75
        return cls(mach, beside, pressure, duration, min(RISE_PA_S / pressure, RISE_SHARE * duration))

    def gain(self, ref_distance: float) -> float:
        """Linear peak of the wave at the listener, relative to full scale."""
        return (self.mach ** 2 - 1.0) ** 0.125 * min(ref_distance / self.beside_m, 1.0) ** 0.75

    def samples(self, rate: int, band: int, late: float = 0.0) -> tuple[np.ndarray, int]:
        """The wave with shocks of height 1 at ``rate``, without anything above half of ``band`` (Hz), and the
        index of the sample that lies ``late`` samples before its middle."""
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
