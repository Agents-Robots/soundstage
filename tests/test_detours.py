"""The ways around an obstacle (soundstage/blender/detours.py): against the exact ones around boxes.
The rays are those of a small stand-in for ``occlusion.Occluders``; Blender's are in test_blender_occlusion.py."""

import numpy as np
import pytest

from soundstage.blender import detours

LISTENER = np.array([0.0, 0.0, 1.7])


class Boxes:
    """Boxes along the axes, (low corner, high corner) each."""

    def __init__(self, *boxes):
        self.boxes = [np.array(box, dtype=float) for box in boxes]

    def hits(self, a, b, listener, sources, by=None, around=False, known=None):
        assert around
        out, ray = np.full(len(a), np.inf), b - a
        ray = np.where(np.abs(ray) < 1e-12, 1e-12, ray)
        for low, high in self.boxes:
            t = np.sort(np.stack([(low - a) / ray, (high - a) / ray]), axis=0)
            into, outof = t[0].max(axis=1), t[1].min(axis=1)
            hit = (into < outof) & (into > 0) & (into < 1)
            out = np.where(hit, np.minimum(out, into * np.linalg.norm(ray, axis=1)), out)
        return out


def longer(*points):
    """Length of the way through the points, less the straight line."""
    points = np.array(points, dtype=float)
    return np.linalg.norm(np.diff(points, axis=0), axis=1).sum() - np.linalg.norm(points[-1] - points[0])


def ways(boxes, source, listener=LISTENER, scale=1.0):
    return dict(zip(detours.WAYS, detours.detours(boxes, listener, np.array([source], dtype=float), scale)[0]))


def test_over_and_around_a_building():
    """Two edges over the roof and two round each side."""
    source = (0.0, 30.0, 1.7)
    found = ways(Boxes(((-8, 10, 0), (12, 18, 9))), source)
    assert found["over"] == pytest.approx(longer(LISTENER, (0, 10, 9), (0, 18, 9), source), rel=0.02)
    assert found["left"] == pytest.approx(longer(LISTENER, (-8, 10, 1.7), (-8, 18, 1.7), source), rel=0.02)
    assert found["right"] == pytest.approx(longer(LISTENER, (12, 10, 1.7), (12, 18, 1.7), source), rel=0.02)
    assert np.isinf(found["under"])


@pytest.mark.parametrize("top", [1.75, 2.0, 3.0, 8.0])
@pytest.mark.parametrize("at", [0.5, 6.0, 19.7])
def test_over_one_edge(top, at):
    """A wall wherever it stands between the two, hardly in the way or high above them."""
    source = (0.0, 20.0, 1.7)
    found = ways(Boxes(((-500, at, 0), (500, at + 0.01, top))), source)
    assert found["over"] == pytest.approx(longer(LISTENER, (0, at, top), source), rel=0.05, abs=1e-3)
    assert np.isinf([found["left"], found["right"]]).all()  # too long


def test_two_buildings_and_a_tower_beyond_the_source():
    """The band over both roofs; what stands behind the source is in no one's way."""
    source = (0.0, 60.0, 1.7)
    boxes = Boxes(((-500, 10, 0), (500, 15, 8)), ((-500, 40, 0), (500, 50, 14)), ((-500, 61, 0), (500, 70, 90)))
    assert ways(boxes, source)["over"] == pytest.approx(longer(LISTENER, (0, 10, 8), (0, 50, 14), source), rel=0.08)


def test_no_way_out_of_a_room():
    walls = [((-3, -3, 2.5), (3, 3, 2.7)), ((-3, -3, -0.2), (3, 3, 0)), ((-3, -3, 0), (-2.8, 3, 2.5)), ((2.8, -3, 0), (3, 3, 2.5)),
             ((-3, -3, 0), (3, -2.8, 2.5)), ((-3, 2.8, 0), (3, 3, 2.5))]
    assert np.isinf(list(ways(Boxes(*walls), (0.0, 12.0, 1.7)).values())).all()


def test_below_something_overhead():
    """The way under is looked for only where the line of sight is steep: the ground is there otherwise."""
    plate = Boxes(((-4, -4, 20), (4, 4, 21)))
    found = ways(plate, (0.0, 1.0, 60.0))
    assert np.isfinite(list(found.values())).all()
    assert found["over"] == pytest.approx(longer(LISTENER, (0, 4, 20), (0, 4, 21), (0, 1, 60)), rel=0.05)
    assert found["under"] == pytest.approx(longer(LISTENER, (0, -4, 20), (0, -4, 21), (0, 1, 60)), rel=0.05)


def test_scale_and_several_sources():
    """Metres whatever the scene's unit, and each source for itself."""
    wall = ((-5, 10, 0), (5, 10.5, 4))
    sources = np.array([[0.0, 20.0, 1.0], [2.0, 30.0, 1.0]])
    metres = detours.detours(Boxes(wall), LISTENER, sources, 1.0)
    small = detours.detours(Boxes(np.array(wall) * 100), LISTENER * 100, sources * 100, 0.01)
    np.testing.assert_allclose(small, metres, rtol=1e-6)
    np.testing.assert_allclose(detours.detours(Boxes(wall), LISTENER, sources[1:], 1.0), metres[1:])
    assert detours.detours(Boxes(wall), LISTENER, sources[:0], 1.0).shape == (0, 4)


def test_between_two_buildings():
    """The way round the farther building passes behind the nearer one, which closes the ray from the source further
    on: the two rays only have to be free until they meet."""
    source = (0.0, 111.0, 1.7)
    near, far = ((-22, 2, 0), (-1.8, 20, 37)), ((-1.8, 63, 0), (28, 81, 26))
    assert ways(Boxes(near, far), source)["left"] == pytest.approx(longer(LISTENER, (-1.8, 63, 1.7), (-1.8, 81, 1.7), source),
                                                                   rel=0.1)


def test_skipped_samples_take_the_nearest():
    """An infinite way cannot be interpolated."""
    skipped = [np.nan, np.nan]
    first = [skipped, [1.0, np.inf], skipped, skipped, skipped, [3.0, 4.0]]
    filled = detours.fill_nearest(np.stack([first, [skipped] * 6], axis=1))
    np.testing.assert_array_equal(filled[:, 0], [[1.0, np.inf]] * 4 + [[3.0, 4.0]] * 2)
    np.testing.assert_array_equal(filled[:, 1], 0.0)  # never computed: in sight


def test_ways_between_two_searches_stay_within_a_time_in_hiding():
    seen, waits, skipped = [0.0, 0.0], [np.nan, np.nan], [np.nan, np.nan]
    a, b, c = [1.0, np.inf], [2.0, 3.0], [4.0, 5.0]
    ways = np.array([seen, a, waits, waits, b, waits, c, waits, waits, seen, skipped])[:, None]
    hiding = np.array([0, 1, 1, 1, 1, 1, 2, 2, 2, 0, 0])[:, None]  # c: after a cut
    filled = detours.fill_nearest(ways, hiding)[:, 0]
    np.testing.assert_array_equal(filled, [seen, a, a, b, b, b, c, c, c, seen, skipped])
