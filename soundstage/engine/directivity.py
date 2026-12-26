"""How loud and how bright a source sounds in the direction of the listener (FR-7).

A cone gives the gain ``g`` towards the listener by the angle to the emitter's forward axis
(``filters.cone_gain``). Without a size it holds for all frequencies. With one (``cone_size_m``, the width
of what the sound comes out of) it holds for wavelengths that are short against it; long ones go around
it, in all directions alike: a first-order shelf from 1 to ``g`` with its corner at ``c / (pi size)``.

- ``radiated_gain``: the cone's mean over all directions, in power: what an environment gets of the source.
- ``Directivity``: gains and filters of one source on the control grid, for its direct sound and its
  reverb send.
- ``share_below`` and ``broadband``: the same as one gain for the spectrum of a sample, for the far field.

Spec: docs/spec/signal-model.md#directivity; model: research/models/directivity.md, E29, ADR 0021.
"""

from __future__ import annotations

import functools
import math
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from soundstage.engine import filters
from soundstage.engine.barrier import BarrierStage


def directed(params: dict) -> bool:
    """Whether a source's parameters make it sound different by direction."""
    return params["cone_inner_deg"] < 360.0 or params["cone_outer_deg"] < 360.0


def corner_hz(size_m: float, speed_of_sound: float) -> float:
    """Where a body of this width starts to keep the sound in front of it: the wavelength is its circumference."""
    return speed_of_sound / (math.pi * size_m)


def beam(params: dict, cos_angle: np.ndarray) -> np.ndarray:
    """The cone's gain at angles to the forward axis."""
    return filters.cone_gain(cos_angle, params["cone_inner_deg"], params["cone_outer_deg"], params["cone_outer_gain_db"])


def radiated_gain(params: dict) -> float:
    """Root mean square of the cone's gain over all directions, in closed form.

    With ``h = 1 + m (b - a)`` between the half angles, the integral of ``h^2 sin b`` is
    ``-h^2 cos b + 2 m h sin b + 2 m^2 cos b``.
    """
    inner, outer = params["cone_inner_deg"], params["cone_outer_deg"]
    a, b = math.radians(inner) / 2.0, math.radians(max(inner, outer)) / 2.0
    outside = float(filters.db_to_gain(params["cone_outer_gain_db"]))
    power = 1.0 - math.cos(a) + outside ** 2 * (1.0 + math.cos(b))
    if b > a:
        m = (outside - 1.0) / (b - a)
        power += (-outside ** 2 * math.cos(b) + 2.0 * m * outside * math.sin(b) + 2.0 * m ** 2 * math.cos(b)
                  + math.cos(a) - 2.0 * m * math.sin(a) - 2.0 * m ** 2 * math.cos(a))
    return math.sqrt(max(power, 0.0) / 2.0)


def share_below(params: dict, freqs_hz: np.ndarray, shares: np.ndarray, speed_of_sound: float) -> float:
    """Share of a sound's power (``shares`` at ``freqs_hz``, as emitted) that goes in all directions alike."""
    if params["cone_size_m"] is None:
        return 0.0
    return float(np.sum(shares / (1.0 + (freqs_hz / corner_hz(params["cone_size_m"], speed_of_sound)) ** 2)))


def broadband(gain: np.ndarray | float, below: float) -> np.ndarray | float:
    """The level of a sound of which the cone's gain does not reach the share ``below``."""
    return np.sqrt(below + np.square(gain) * (1.0 - below)) if below > 0.0 else gain


@dataclass
class Directivity:
    """What its direction does to one source, on the control grid."""

    gain: np.ndarray  # (n,) at 0 Hz, towards the listener
    level: np.ndarray  # (n,) of the whole sound towards the listener, for the plot
    send_gain: np.ndarray | float  # at 0 Hz, of what the environment gets
    stage: Callable[[], BarrierStage] | None = None  # makes the filter for one channel; None: the gain is all
    send_stage: Callable[[], BarrierStage] | None = None

    @classmethod
    def of(cls, params: dict, cos_angle: np.ndarray, by_power: bool, spectrum: tuple[np.ndarray, np.ndarray],
           speed_of_sound: float, grid, playback_rate: np.ndarray, rate: int, jumps: np.ndarray) -> Directivity:
        """``cos_angle`` (n,) of the direction to the listener; ``by_power``: the send gets what goes in all
        directions, otherwise what goes to the listener; ``spectrum`` of the sound as emitted (Hz, share);
        ``playback_rate`` (n,): the Doppler factor, which moves the corner to the received frequency."""
        towards = beam(params, cos_angle)
        everywhere = radiated_gain(params) if by_power else towards
        if params["cone_size_m"] is None:
            return cls(towards, towards, everywhere)
        ones = np.ones(len(towards))
        corner = corner_hz(params["cone_size_m"], speed_of_sound) * np.maximum(playback_rate, 1e-6)
        stage, send_stage = (functools.partial(BarrierStage, grid, corner, 1.0 - g * ones, rate, jumps)
                             for g in (towards, everywhere))
        below = share_below(params, *spectrum, speed_of_sound)
        return cls(ones, broadband(towards, below), 1.0, stage, send_stage)
