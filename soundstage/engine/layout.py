"""The channels of an output: their names and order in the file, and which of them make up its loudness.

A panner (``engine/panning.py``) states the layout it renders. Everything after it (buses, reverb, loudness,
files) takes the channels from there. For loudspeakers around the listener the layout says where they stand:
the positions and the weights of ITU-R BS.2051 (systems B and I) and BS.1770.

Spec: docs/spec/signal-model.md#channels.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Layout:
    name: str
    channels: tuple[str, ...]  # in the order of the file
    weights: tuple[float, ...]  # of each channel's power in the loudness (ITU-R BS.1770); 0: not measured
    order: int | None = None  # of ambisonics; None: every channel is a loudspeaker's
    azimuths: tuple[float | None, ...] = ()  # of the loudspeakers in surround (degrees, to the right); None: LFE
    mask: int = 0  # the loudspeakers as a WAV file names them (dwChannelMask); 0: none

    @property
    def count(self) -> int:
        return len(self.channels)

    def heard(self, x: np.ndarray) -> np.ndarray:
        """The channels of ``x`` (n, channels) that say together how loud it is."""
        return x if min(self.weights) > 0 else x[:, [c for c, w in enumerate(self.weights) if w > 0]]


STEREO = Layout("stereo", ("L", "R"), (1.0, 1.0), mask=0x3)
SURROUND = {
    "5.1": Layout("5.1", ("L", "R", "C", "LFE", "Ls", "Rs"), (1.0, 1.0, 1.0, 0.0, 1.41, 1.41),
                  azimuths=(-30.0, 30.0, 0.0, None, -110.0, 110.0), mask=0x3F),
    "7.1": Layout("7.1", ("L", "R", "C", "LFE", "Lrs", "Rrs", "Lss", "Rss"), (1.0, 1.0, 1.0, 0.0, 1.0, 1.0, 1.41, 1.41),
                  azimuths=(-30.0, 30.0, 0.0, None, -135.0, 135.0, -90.0, 90.0), mask=0x63F),
}
"""Loudspeakers around the listener, by the setting ``channels``, in the order of WAV and FLAC files."""


def ambisonic(order: int) -> Layout:
    """AmbiX: the harmonics of an order in the order of their channel numbers (ACN). The first one is the sound at
    the listener from all directions alike: how loud it is."""
    names = tuple(f"{degree}{m:+d}" if degree > 1 else ("W", "Y", "Z", "X")[degree * (degree + 1) + m]
                  for degree in range(order + 1) for m in range(-degree, degree + 1))
    return Layout("ambisonic", names, (1.0,) + (0.0,) * (len(names) - 1), order)
