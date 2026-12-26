"""When a source emits, in seconds from the start of the shot, before any travel.

- ``Automation``: the volume and pitch of a source over time, from the baked samples: linear between
  them, held outside. The pitch bends the time of the material: ``position`` is how much of it has been
  played, the integral of the pitch.
- ``sounding``: from when to when each take of a source plays, and how loud its file is: what culling and
  the report need to know without setting the source up.

Spec: docs/spec/signal-model.md#dry-timeline, #animated-volume-and-pitch.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from soundstage.engine import signals
from soundstage.engine.scene import Scene, Source
from soundstage.takes import takes


@dataclass(frozen=True)
class Automation:
    times: np.ndarray  # of the baked samples
    gain: np.ndarray | None  # linear, relative to the source's gain_db; None: not animated
    pitch: np.ndarray | None  # playback speed, relative to the source's pitch; None: not animated

    def gain_at(self, t: np.ndarray) -> np.ndarray:
        return np.ones(np.shape(t)) if self.gain is None else np.interp(t, self.times, self.gain)

    def pitch_at(self, t: np.ndarray) -> np.ndarray:
        return np.ones(np.shape(t)) if self.pitch is None else np.interp(t, self.times, self.pitch)

    def _knots(self) -> np.ndarray:
        """Position at the baked samples."""
        steps = 0.5 * (self.pitch[1:] + self.pitch[:-1]) * np.diff(self.times)
        return np.concatenate([[0.0], np.cumsum(steps)])

    def position(self, t: np.ndarray) -> np.ndarray:
        """Seconds of material played from the first baked sample to ``t`` (negative before it)."""
        t = np.asarray(t, dtype=np.float64)
        if self.pitch is None:
            return t
        times, pitch, knots = self.times, self.pitch, self._knots()
        if len(times) < 2:
            return (t - times[0]) * pitch[0]
        k = np.clip(np.searchsorted(times, t, side="right") - 1, 0, len(times) - 2)
        length = times[k + 1] - times[k]
        x = t - times[k]
        u = np.clip(x, 0.0, length)
        inside = knots[k] + u * (pitch[k] + 0.5 * u / length * (pitch[k + 1] - pitch[k]))
        return inside + (x - u) * np.where(x < 0.0, pitch[k], pitch[k + 1])

    def time_of(self, position: float) -> float:
        """The time at which ``position`` seconds of material are played (linear between the baked samples)."""
        if self.pitch is None:
            return float(position)
        times, pitch, knots = self.times, self.pitch, self._knots()
        if position <= knots[0]:
            return float(times[0] + (position - knots[0]) / pitch[0])
        if position >= knots[-1]:
            return float(times[-1] + (position - knots[-1]) / pitch[-1])
        return float(np.interp(position, knots, times))


@dataclass(frozen=True)
class Sounding:
    """One take of a source: when it plays, and its mean square (mean, and highest in 10 ms), with the
    gain of the take but not with the source's."""

    start: float
    end: float
    mean: float
    peak: float


def automation(scene: Scene, source: Source) -> Automation | None:
    """The animated volume and pitch of ``source``, None if neither is animated."""
    if source.automation is None:
        return None
    column = [None if x is None else x[:, source.automation] for x in (scene.src_gain, scene.src_pitch)]
    gain, pitch = (None if x is None or np.all(x == 1.0) else x for x in column)
    if gain is None and pitch is None:
        return None
    return Automation(np.asarray(scene.seconds(scene.frames), dtype=np.float64), gain, pitch)


def sounding(scene: Scene, source: Source) -> list[Sounding]:
    """When each take of ``source`` plays: a loop from its start (or ever) to the end of its fade."""
    p, auto, out = source.params, automation(scene, source), []
    for take in takes(p):
        mean, peak, length = signals.sample_stats(take.sample)
        if not np.isfinite(peak):  # a broken file must be rendered to be reported
            mean = peak = 1.0
        start = -np.inf if take.frame is None else float(scene.seconds(take.frame))
        if p["mode"] == "once":
            length /= take.pitch
            end = start + length if auto is None else auto.time_of(float(auto.position(start)) + length)
        else:
            end = np.inf if p["end_frame"] is None else float(scene.seconds(p["end_frame"])) + p["fade_out"]
        g2 = take.gain * take.gain
        out.append(Sounding(start, end, mean * g2, peak * g2))
    return out
