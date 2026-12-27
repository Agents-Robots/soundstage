"""Where the sources were when they emitted what is heard now: the ends of the paths that the bake checks for
obstacles and reflects from the ground.

The engine solves the same equation exactly (engine/geometry.py, for sources faster than sound
engine/branches.py); here the positions are linear between the samples, which is enough for rays.

Numpy only. Spec: docs/spec/signal-model.md#occlusion.
"""

from __future__ import annotations

import numpy as np

STEPS = 4
"""Newton steps for the retarded time."""
SONIC = 0.95
"""Share of the speed of sound from which on a source is searched for in all samples."""
JUMP = 3.0
"""Steps faster than this times the speed of sound are teleports."""
HALVINGS = 16


def overtaking(times: np.ndarray, positions: np.ndarray, speed_of_sound: float) -> np.ndarray:
    """Which sources (S,) move about as fast as sound or faster at some of the samples ``times`` (K,)."""
    if len(times) < 2:
        return np.zeros(positions.shape[1], dtype=bool)
    mach = np.linalg.norm(np.diff(positions, axis=0), axis=2) / (np.diff(times)[:, None] * speed_of_sound)
    return np.any((mach >= SONIC) & (mach <= JUMP), axis=0)


def retarded_positions(times: np.ndarray, positions: np.ndarray, listener: np.ndarray, speed_of_sound: float,
                       fast: np.ndarray | None = None, cols: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Where the sources were when they emitted the sound the listener hears at ``times[-1]``, and their
    velocities there.

    Solves ``tau = |x(t - tau) - listener| / c`` by Newton steps (as the engine's far field), with positions
    linear between the samples so far: ``times`` (K,), ``positions`` (K, S, 3) and ``listener`` (3,) in metres.
    Before the first sample: the first. The sources ``fast`` (S,), see ``overtaking``, are heard from several
    places at once or not at all: theirs is the latest one, or the one that will be heard first. ``cols`` are the
    columns of ``positions`` that hold the sources, all by default.
    """
    cols = np.arange(positions.shape[1]) if cols is None else cols
    x = positions[-1, cols]
    if len(times) < 2:
        return x, np.zeros_like(x)
    tau = np.linalg.norm(x - listener, axis=1) / speed_of_sound
    for _ in range(STEPS):
        te = times[-1] - tau
        i = np.clip(np.searchsorted(times, te), 1, len(times) - 1)
        dt = times[i] - times[i - 1]
        w = (te - times[i - 1]) / dt
        step = positions[i, cols] - positions[i - 1, cols]
        rel = positions[i - 1, cols] + step * np.clip(w, 0.0, 1.0)[:, None] - listener
        dist = np.maximum(np.linalg.norm(rel, axis=1), 1e-12)
        speed = np.where((w >= 0.0) & (w <= 1.0), np.sum(rel * step, axis=1) / (dist * dt), 0.0)
        tau = np.maximum(tau - (tau - dist / speed_of_sound) / np.maximum(1.0 + speed / speed_of_sound, 0.05), 0.0)
    te = times[-1] - tau
    i = np.clip(np.searchsorted(times, te), 1, len(times) - 1)
    dt = times[i] - times[i - 1]
    w = (te - times[i - 1]) / dt
    moving = ((w >= 0.0) & (w <= 1.0)) / dt
    w = np.clip(w, 0.0, 1.0)[:, None]
    a, b = positions[i - 1, cols], positions[i, cols]
    places, velocities = a * (1 - w) + b * w, (b - a) * moving[:, None]
    if fast is not None and fast.any():
        places[fast], velocities[fast] = _latest(times, positions[:, cols[fast]], listener, speed_of_sound)
    return places, velocities


def _latest(times: np.ndarray, positions: np.ndarray, listener: np.ndarray, c: float) -> tuple[np.ndarray, np.ndarray]:
    """``retarded_positions`` for sources faster than sound: the last step in which something was emitted that
    has arrived by now. The arrival is a convex function of the time within a step, so it is halved down to there."""
    cols = np.arange(positions.shape[1])
    late = times[:, None] + np.linalg.norm(positions - listener, axis=2) / c - times[-1]  # arrival from now on
    arrived = late <= 0.0
    heard = arrived.any(axis=0)
    i = np.where(heard, len(times) - 1 - arrived[::-1].argmax(axis=0), late.argmin(axis=0))
    i = np.minimum(i, len(times) - 2)
    a, step, dt = positions[i, cols], positions[i + 1, cols] - positions[i, cols], times[i + 1] - times[i]
    lo, hi = np.zeros(len(cols)), np.ones(len(cols))
    for _ in range(HALVINGS):
        w = 0.5 * (lo + hi)
        early = times[i] + w * dt + np.linalg.norm(a + w[:, None] * step - listener, axis=1) / c <= times[-1]
        lo, hi = np.where(early, w, lo), np.where(early, hi, w)
    w = np.where(heard, lo, late[i, cols] > late[i + 1, cols])
    return a + w[:, None] * step, step / dt[:, None]
