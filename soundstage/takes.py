"""What a source plays at each of its starts: which file, how loud, how fast.

A door that closes ten times is not the same recording ten times. ``takes`` gives every trigger of a
one-shot its own file (``variants``), level (``frame_gain_db``, ``gain_jitter_db``) and pitch
(``pitch_jitter``); a loop has one take, so that a hundred engines from one recording can differ.
The draws depend on the source's id and on the number of the trigger alone (NFR-2): a trigger added at
the end leaves the others as they were, and switching one kind of variation on leaves the others.

numpy only (no bpy, no scipy): the engine plays the takes, and the bake's culling needs their levels.
Spec: docs/spec/signal-model.md#takes; model: research/models/loops-and-one-shots.md.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

import numpy as np

PITCH_STEPS = 64
"""A varied pitch takes one of so many steps over its range: each needs its own resampled copy of the file."""


@dataclass(frozen=True)
class Take:
    """One start of a source. ``gain`` is linear and relative to the source's ``gain_db``; ``pitch`` is
    the source's own with the variation."""

    frame: float | None
    sample: str
    gain: float = 1.0
    pitch: float = 1.0


def seed_for(source_id: str) -> int:
    """Stable random seed from a source id (NFR-2)."""
    return int.from_bytes(hashlib.sha256(source_id.encode()).digest()[:8], "little")


def takes(params: dict) -> list[Take]:
    """One take per trigger of a source with these (resolved) parameters; for a loop a single one."""
    frames = params["frame"] if isinstance(params["frame"], list) else [params["frame"]]
    levels = params["frame_gain_db"] or [0.0] * len(frames)
    variants, gain_db, pitch = params["variants"], params["gain_jitter_db"], params["pitch_jitter"]
    if not (variants or gain_db or pitch):
        return [Take(f, params["sample"], 10.0 ** (level / 20.0), params["pitch"]) for f, level in zip(frames, levels)]
    draws = np.random.default_rng(seed_for(f"{params['id']}/takes")).uniform(size=(len(frames), 3))
    files = _files([params["sample"], *variants], draws[:, 0])
    u = 2.0 * draws[:, 1:] - 1.0
    gains = 10.0 ** ((np.array(levels) + gain_db * u[:, 0]) / 20.0)
    steps = np.round(u[:, 1] * (PITCH_STEPS / 2)) / (PITCH_STEPS / 2)
    pitches = params["pitch"] * (1.0 + pitch) ** steps
    return [Take(*take) for take in zip(frames, files, gains.tolist(), pitches.tolist())]


def _files(files: list[str], draws: np.ndarray) -> list[str]:
    """One of ``files`` per draw in [0, 1), never the same twice in a row."""
    n, out, last = len(files), [], None
    for u in draws:
        if last is None:
            last = int(u * n)
        elif n > 1:
            last = (last + 1 + int(u * (n - 1))) % n
        out.append(files[last])
    return out
