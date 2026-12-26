"""When something lands, and how fast (soundstage/blender/landings.py), on motions whose answer is known."""

import numpy as np
import pytest

from soundstage.blender.landings import Tipping, landings, of_body

G = 9.81
FPS = 24
FRAME = 1 / FPS


def samples(seconds, substeps=4):
    return np.arange(round(seconds * FPS) * substeps + 1) / (FPS * substeps)


def by_frames(height, seconds, substeps=4):
    """As a simulation comes out of Blender: right at whole frames, straight lines between them."""
    whole = np.arange(round(seconds * FPS) + 1) / FPS
    return np.interp(samples(seconds, substeps), whole, height(whole))


def speeds_of(t, z):
    return np.concatenate([[0.0], -np.diff(z) / np.diff(t)])


def bounces(t, height, restitution):
    """A ball dropped from ``height``: its height over time, and when it touches the ground how fast."""
    z, at, v, hits = np.zeros_like(t), np.sqrt(2 * height / G), np.sqrt(2 * G * height), []
    z = np.where(t < at, height - 0.5 * G * t ** 2, 0.0)
    while v > 0.05:
        hits.append((at, v))
        v *= restitution
        up = (t >= at) & (t < at + 2 * v / G)
        z[up] = v * (t[up] - at) - 0.5 * G * (t[up] - at) ** 2
        at += 2 * v / G
    return z, np.array(hits)


def step(t, lift, start, duration):
    """A foot that goes up and comes down again as a keyframed one: at rest at both ends."""
    phase = np.clip((t - start) / duration, 0, 1)
    return lift * 0.5 * (1 - np.cos(2 * np.pi * phase))


@pytest.mark.parametrize("frames_only", [False, True])
@pytest.mark.parametrize("height", [0.3, 1.1, 5.0])
def test_a_bouncing_ball(height, frames_only):
    t = samples(6)
    exact, hits = bounces(t, height, 0.6)
    z = by_frames(lambda x: bounces(x, height, 0.6)[0], 6) if frames_only else exact
    at, speed = landings(t, z, speeds_of(t, z), reach=0.01, least_speed=0.5, frame_s=FRAME)
    # the big ones; those that last less than three frames are not in the picture either
    known = hits[(hits[:, 1] > 1.0) & (np.diff(hits[:, 0], prepend=-1) > 3 * FRAME)]
    assert len(at) >= len(known) >= 2
    long = np.diff(known[:, 0], prepend=-1) > 5 * FRAME  # enough of the fall to know its acceleration
    assert at[:len(known)][long] == pytest.approx(known[long, 0], abs=0.004)
    assert at[:len(known)] == pytest.approx(known[:, 0], abs=FRAME / 2)
    lost_db = 20 * np.log10(speed[:len(known)] / known[:, 1])
    assert np.all(np.abs(lost_db[long]) < 0.3) and np.all(np.abs(lost_db) < (3.5 if frames_only else 1.0))


def test_feet_that_are_put_down_gently():
    t = samples(5)
    z = sum(step(t, 0.15, start, 0.5) for start in (0.5, 1.5, 2.5, 3.5))
    at, speed = landings(t, z, speeds_of(t, z), reach=0.02, least_speed=0.1, frame_s=FRAME)
    assert at == pytest.approx([1.0, 2.0, 3.0, 4.0], abs=0.03)
    assert np.all(at < np.array([1.0, 2.0, 3.0, 4.0]) + 0.001)
    assert speed == pytest.approx(np.full(4, 0.15 * np.pi / 0.5), rel=0.15)  # the highest of the way down is 0.94 m/s


def test_a_foot_that_sinks_into_the_ground_lands_when_it_gets_there():
    t = samples(2)
    z = step(t, 0.2, 0.25, 1.0) - 0.05
    at, _ = landings(t, z, speeds_of(t, z), reach=0.02, least_speed=0.1, frame_s=FRAME)
    crossing = 0.25 + 1.0 - np.arccos(1 - 2 * 0.25) / (2 * np.pi)
    assert at == pytest.approx([crossing], abs=0.003)


def test_what_tips_over_an_edge_lands_below_it_too():
    t = samples(3)
    fallen = np.maximum(t - 1.0, 0.0)
    z = np.maximum(2.7 - 0.2 * np.minimum(t, 1.0) - 0.5 * G * fallen ** 2, 0.0)
    gaps = np.where(t < 1.1, z - 2.5, z)  # the shelf, touched at 1 s, is below it for a while still
    at, speed = landings(t, gaps, speeds_of(t, z), reach=0.05, least_speed=0.05, frame_s=FRAME)
    assert at == pytest.approx([1.0, 1.0 + np.sqrt(2 * 2.5 / G)], abs=0.02)
    assert speed == pytest.approx([0.2, np.sqrt(2 * G * 2.5)], rel=0.1)


def test_stops_in_the_air_are_no_landings():
    t = samples(4)
    gentle = 0.5 + step(t, 1.0, 0.0, 2.0)
    sudden = 0.12 + np.maximum(3.0 - 4.0 * t, 0.0)
    passing = 0.5 + 3 * np.abs(t - 2)
    for z in (gentle, sudden, passing, np.full(len(t), 0.0), 3.0 - 0.02 * t):
        assert len(landings(t, z, speeds_of(t, z), reach=0.02, least_speed=0.1, frame_s=FRAME)[0]) == 0


def test_steps_of_a_stair():
    # the gap drops as the foot comes over the next step, without the foot coming down
    t = samples(3)
    height = np.where(t < 1.0, 0.0, 0.2)  # of the step below the foot
    foot = np.interp(t, [0.0, 0.5, 0.9, 1.2, 1.4], [0.0, 0.0, 0.35, 0.35, 0.2])
    body = speeds_of(t, foot)
    at, speed = landings(t, foot - height, body, reach=0.02, least_speed=0.1, frame_s=FRAME)
    assert at == pytest.approx([1.4], abs=0.002) and speed == pytest.approx([0.75], rel=0.02)
    # and off the edge of a table to the floor, after it has slid along the top
    fall = np.maximum(0.8 - 0.5 * G * np.maximum(t - 1.5, 0) ** 2, 0.0)
    top = np.where(t <= 1.5, 0.8, 0.0)
    at, speed = landings(t, fall - top, speeds_of(t, fall), reach=0.02, least_speed=0.1, frame_s=FRAME)
    assert at == pytest.approx([1.5 + np.sqrt(1.6 / G)], abs=0.003) and speed == pytest.approx([np.sqrt(1.6 * G)], rel=0.05)


def test_one_landing_however_it_settles():
    t = samples(2)
    heel_then_toe = np.interp(t, [0, 0.5, 0.75, 0.85, 1.0], [0.2, 0.2, 0.015, 0.015, 0.0])
    at, _ = landings(t, heel_then_toe, speeds_of(t, heel_then_toe), reach=0.02, least_speed=0.05, frame_s=FRAME)
    assert len(at) == 1
    rolling = 0.0005 * np.abs(np.sin(2 * np.pi * 7 * t))
    assert len(landings(t, rolling, speeds_of(t, rolling), reach=0.02, least_speed=0.1, frame_s=FRAME)[0]) == 0


def test_a_hammer_every_half_second_and_the_shot_that_ends_too_soon():
    t = samples(3)
    phase = t % 0.5
    z = np.interp(phase, [0, 0.35, 0.5], [0.0, 0.5, 0.0])  # up slowly, down at 3.3 m/s
    at, speed = landings(t, z, speeds_of(t, z), reach=0.01, least_speed=0.1, frame_s=FRAME)
    assert at == pytest.approx([0.5, 1.0, 1.5, 2.0, 2.5], abs=0.002) and speed == pytest.approx(np.full(5, 0.5 / 0.15), rel=0.02)


def test_what_is_put_elsewhere_has_not_landed():
    # keyframes without interpolation: on the ground from one sample to the next
    t = samples(2)
    z = np.where(t < 1.0, 1.5, 0.0)
    assert len(landings(t, z, speeds_of(t, z), reach=0.02, least_speed=0.1, frame_s=FRAME)[0]) == 0
    # a very fast blow is a motion all the same
    z = np.interp(t, [0, 1.0, 1.0 + FRAME, 2.0], [0.8, 0.8, 0.0, 0.0])
    at, speed = landings(t, z, speeds_of(t, z), reach=0.02, least_speed=0.1, frame_s=FRAME)
    assert at == pytest.approx([1.0 + FRAME], abs=0.001) and speed == pytest.approx([0.8 * FPS])


def test_the_gap_has_to_open_between_two_landings():
    t = samples(3)
    z = 0.004 * np.abs(np.sin(2 * np.pi * 4 * t)) + step(t, 0.1, 1.0, 0.8)
    assert len(landings(t, z, speeds_of(t, z), reach=0.02, least_speed=0.05, frame_s=FRAME, lift=0.01)[0]) == 1
    assert len(landings(t, z, speeds_of(t, z), reach=0.02, least_speed=0.05, frame_s=FRAME)[0]) > 5


def test_a_speed_that_grows_up_to_the_surface():
    # the tip of a falling tree, and a hammer whose stroke eases in: both faster and faster until they hit
    t = samples(3)
    z = np.maximum(1.0 - 4.0 * np.maximum(t - 1.0, 0) ** 2, 0.0)
    at, speed = landings(t, z, speeds_of(t, z), reach=0.01, least_speed=0.1, frame_s=FRAME)
    assert at == pytest.approx([1.5], abs=0.001) and speed == pytest.approx([4.0], rel=0.005)
    # what goes on through the surface is as fast as it was there
    z = 1.0 - 4.0 * np.maximum(t - 1.0, 0) ** 2
    z[t > 2.0] = z[t <= 2.0][-1]
    at, speed = landings(t, z, speeds_of(t, z), reach=0.01, least_speed=0.1, frame_s=FRAME)
    assert at == pytest.approx([1.5], abs=0.002) and speed == pytest.approx([4.0], rel=0.01)


CELLS = 3


def turned(outline, centre, angles, ground=0.0):
    """``of_body``'s input for an outline (n, 2) that turns about points of ``centre(angle)``, on level ground."""
    gaps, closing, tipped = [], [], []
    tipping, before = Tipping(), None
    for a in angles:
        c, s = np.cos(a), np.sin(a)
        points = outline @ np.array([[c, -s], [s, c]]) + centre(a)
        lo, width = points[:, 0].min(), np.ptp(points[:, 0])
        cell = np.minimum((points[:, 0] - lo) / width * CELLS, CELLS - 1).astype(int)
        high = tipping.step(points, np.array([0.0, 1.0]))
        row = [np.full(CELLS, np.inf), np.zeros(CELLS), np.zeros(CELLS)]
        for i in np.unique(cell):
            mine = np.nonzero(cell == i)[0]
            low = mine[np.argmin(points[mine, 1])]
            row[0][i], row[2][i] = points[low, 1] - ground, high[low]
            row[1][i] = 0.0 if before is None else before[mine, 1].min() - points[mine, 1].min()
        before = points
        for out, value in zip((gaps, closing, tipped), row):
            out.append(value)
    return np.array(gaps), np.array(closing), np.array(tipped)


def polygon(corners, radius=1.0):
    a = 2 * np.pi * np.arange(corners) / corners
    return radius * np.stack([np.sin(a), np.cos(a)], axis=1)


@pytest.mark.parametrize("corners, turns_per_s, sounds", [(4, 0.25, True), (4, 1.0, True), (12, 0.5, False), (12, 3.0, False),
                                                          (32, 1.0, False), (64, 8.0, False)])
def test_a_box_tumbles_and_a_wheel_rolls(corners, turns_per_s, sounds):
    t = samples(4)
    turn = 2 * np.pi / corners

    def on_its_corner(a):
        # the centre moves about the corner that is down at the moment
        n = np.round(a / turn)
        side = 2 * np.sin(turn / 2)
        return np.array([n * side + np.sin(a - n * turn), np.cos(a - n * turn)])

    angles = 2 * np.pi * turns_per_s * t
    gaps, closing, tipped = turned(polygon(corners), on_its_corner, angles)
    assert gaps.min(axis=1) == pytest.approx(np.zeros(len(t)), abs=1e-9)
    at, speed = of_body(t, gaps, closing * FPS * 4, tipped, 2.8, reach=0.1, least_speed=0.1, frame_s=FRAME)
    if not sounds:
        assert len(at) == 0
        return
    flat = (np.arange(1, 4 * 4 * turns_per_s + 1) - 0.5) / (4 * turns_per_s)
    flat = flat[flat < 4 - 2 * FRAME]
    assert at == pytest.approx(flat, abs=0.012)
    assert speed == pytest.approx(np.full(len(flat), np.sqrt(2) * 2 * np.pi * turns_per_s), rel=0.12)


def test_what_wobbles_on_the_ground_has_landed_already():
    t = samples(2)
    tilt = 0.03 * np.abs(np.sin(2 * np.pi * 3 * t)) * np.exp(-t)
    outline = np.array([[0.0, 0.0], [1.0, 0.0], [0.0, 0.05], [1.0, 0.05]])
    gaps, closing, tipped = turned(outline, lambda a: 0.0, -tilt)
    at, _ = of_body(t, gaps, closing * FPS * 4, tipped, 1.0, reach=0.02, least_speed=0.05, frame_s=FRAME)
    assert len(at) == 0
    # a flap that is lifted and dropped is another matter
    angle = np.interp(t, [0, 0.5, 1.0, 1.2], [0, 1.2, 1.2, 0.0])
    gaps, closing, tipped = turned(outline, lambda a: 0.0, -angle)
    at, speed = of_body(t, gaps, closing * FPS * 4, tipped, 1.0, reach=0.02, least_speed=0.05, frame_s=FRAME)
    assert at == pytest.approx([1.2], abs=0.005) and speed == pytest.approx([6.0], rel=0.05)
