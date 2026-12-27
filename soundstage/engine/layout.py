"""The channels of an output: their names and order in the file, and which of them make up its loudness.

A panner (``engine/panning.py``) states the layout it renders. Everything after it (buses, reverb, loudness,
files) takes the number of channels from there.

Spec: docs/spec/signal-model.md#channels.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Layout:
    name: str
    channels: tuple[str, ...]  # in the order of the file
    weights: tuple[float, ...]  # of each channel's power in the loudness (ITU-R BS.1770); 0: not measured

    @property
    def count(self) -> int:
        return len(self.channels)

    @property
    def heard(self) -> list[int]:
        """The channels that say how loud a sound is."""
        return [c for c, w in enumerate(self.weights) if w > 0]


STEREO = Layout("stereo", ("L", "R"), (1.0, 1.0))
