"""Where something was before the first frame of a shot, if it is in full motion from there on.

A shot often begins in the middle of a motion: a car crosses it at one speed, from the first keyframe to the
last. Before the first one Blender holds the car in place. What is heard first was emitted then, by a car that
stood still, and its pitch jumps when the first sound of the moving one arrives. ``run_ups`` finds what is
to come from where its motion leads back to: the sources, their own bodies, and what hides them on the way. What
gathers speed (keyframes that ease in, a fall) did stand still, and stays as it is.

numpy only. Model and choices: research/models/trajectories.md.
"""

from __future__ import annotations

import numpy as np

AT_REST_M = 1e-5
"""What moves less than this from sample to sample stands still."""
MOVES_M = 1e-3
"""It is in motion if it moves further than this in the first frame,"""
SAME = 0.25
"""and in full motion if its way in the second frame differs from that by no more than this share of it."""


def run_ups(positions: np.ndarray, ahead: np.ndarray, substeps: int, opening: int) -> tuple[np.ndarray, np.ndarray]:
    """At which sample (S,) each thing begins to move, and its way (S, 3) in the frame after that: how far it
    came in each frame before; 0 for what stays as it is.

    ``positions`` (samples, S, 3) has ``substeps`` samples per frame and ends with the first frame of the shot;
    ``ahead`` (2, S, 3) are the positions one and two frames later. The motion may begin with the shot, or before
    it up to the sample ``opening``, the first frame of the whole scene: what stands still after that is seen to.
    Lengths in metres. What is not there (NaN) stays as it is."""
    first = len(positions) - 1
    share = np.arange(1, substeps + 1)[:, None, None] / substeps
    track = np.concatenate([positions, positions[-1] + share * (ahead[0] - positions[-1]),
                            ahead[0] + share * (ahead[1] - ahead[0])])
    moves = np.linalg.norm(np.diff(track, axis=0), axis=2) > AT_REST_M
    begins, things = np.minimum(moves.argmax(axis=0), first), np.arange(positions.shape[1])  # 0: moves already, or never
    one, two, three = (track[begins + i * substeps, things] for i in range(3))
    way = np.linalg.norm(two - one, axis=1)
    full = (way > MOVES_M) & (np.linalg.norm((three - two) - (two - one), axis=1) <= SAME * way)
    full &= (begins > 0) & ((begins == first) | (begins <= opening))
    return begins, np.where(full[:, None], two - one, 0.0)


def continued(positions: np.ndarray, ahead: np.ndarray, substeps: int, opening: int) -> tuple[np.ndarray, np.ndarray]:
    """The ``positions`` of ``run_ups`` with what is in full motion followed straight back, and which that is."""
    begins, way = run_ups(positions, ahead, substeps, opening)
    before = np.maximum(begins - np.arange(len(positions))[:, None], 0) / substeps  # frames
    return positions - before[..., None] * way, way.any(axis=1)
