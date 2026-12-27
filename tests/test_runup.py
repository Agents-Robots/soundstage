"""Sources that are in full motion from the first frame of a shot on (soundstage/blender/runup.py)."""

import numpy as np
import pytest

from soundstage.blender import runup

SUBSTEPS, PAD = 4, 6
AT = np.arange(-PAD * SUBSTEPS, 2 * SUBSTEPS + 1) / SUBSTEPS  # frames, 0 = first of the shot
FIRST = PAD * SUBSTEPS


def continued(track, opening=0):
    """``runup.continued`` of one source with the positions ``track`` (samples, 3) at ``AT``."""
    track = np.asarray(track, dtype=float)[:, None]
    positions, full = runup.continued(track[:FIRST + 1], track[[FIRST + SUBSTEPS, FIRST + 2 * SUBSTEPS]], SUBSTEPS,
                                      (opening + PAD) * SUBSTEPS)
    return positions[:, 0], bool(full[0])


def along(way):
    """A track that is ``way`` further along a slanted line."""
    return np.array([5.0, -40.0, 2.0]) + np.asarray(way, dtype=float)[:, None] * np.array([0.6, 0.8, 0.0])


@pytest.mark.parametrize("begins, opening", [(0, 0), (-3, 0), (-3, -3), (0, -PAD - 100)])
def test_a_motion_that_starts_at_full_speed_is_followed_back(begins, opening):
    track, full = continued(along(2.0 * np.maximum(AT - begins, 0.0)), opening)
    assert full
    np.testing.assert_allclose(track, along(2.0 * (AT[:FIRST + 1] - begins)), atol=1e-9)


@pytest.mark.parametrize("way", [
    np.zeros(len(AT)),  # stands still
    2.0 * AT,  # in motion long before
    0.01 * np.maximum(AT, 0.0) ** 2,  # a fall, keys that ease in
    np.where(AT >= 1, 8.0, 0.0),  # jumps from key to key
    2.0 * np.clip(AT, 0.0, 1.0),  # one frame long
    2.0 * np.maximum(AT - 1, 0.0),  # starts after the first frame
    2e-4 * np.maximum(AT, 0.0),  # barely moves
])
def test_other_motions_stay_as_they_are(way):
    track, full = continued(along(way))
    assert not full
    np.testing.assert_array_equal(track, along(way)[:FIRST + 1])


def test_what_is_seen_standing_still_did_stand_still():
    """A part of a longer scene is baked: before its padding ends, the car stands there in the picture."""
    way = 2.0 * np.maximum(AT + 3, 0.0)
    assert not continued(along(way), opening=-5)[1] and continued(along(way), opening=-3)[1]


def test_a_curve_is_left_along_its_tangent():
    angle = 0.1 * np.maximum(AT, 0.0)
    track, full = continued(np.stack([10 * np.sin(angle), 10 * np.cos(angle), 0 * angle], axis=1))
    assert full
    step = np.diff(track[::SUBSTEPS], axis=0)
    np.testing.assert_allclose(step, np.tile([10 * np.sin(0.1), 10 * np.cos(0.1) - 10, 0.0], (PAD, 1)), atol=1e-9)


def test_each_source_by_itself():
    tracks = np.stack([along(2.0 * np.maximum(AT, 0.0)), along(np.zeros(len(AT))), along(3.0 * np.maximum(AT, 0.0))], axis=1)
    positions, full = runup.continued(tracks[:FIRST + 1], tracks[[FIRST + SUBSTEPS, FIRST + 2 * SUBSTEPS]], SUBSTEPS, FIRST)
    assert full.tolist() == [True, False, True]
    np.testing.assert_allclose(positions[0, :, 0] - 5.0, [-0.6 * 2 * PAD, 0.0, -0.6 * 3 * PAD], atol=1e-9)


def test_what_is_not_there_yet_stays_away():
    tracks = np.stack([along(np.full(len(AT), np.nan)), along(np.where(AT < -2, np.nan, 0.0))], axis=1)
    begins, way = runup.run_ups(tracks[:FIRST + 1], tracks[[FIRST + SUBSTEPS, FIRST + 2 * SUBSTEPS]], SUBSTEPS, FIRST)
    assert not way.any()


def test_a_shot_without_padding():
    here, ahead = np.zeros((1, 1, 3)), np.array([[[1.0, 0, 0]], [[2.0, 0, 0]]])
    positions, full = runup.continued(here, ahead, SUBSTEPS, 0)
    assert not full[0] and np.array_equal(positions, here)
