"""What arrives past an obstacle (FR-47, soundstage/engine/barrier.py): the gains against ISO 9613-2, the filter
against the gains, renders against both, the far field, the report."""

import numpy as np
import pytest
from scipy.signal import csd, welch

from soundstage.engine import barrier, render
from soundstage.engine.control import ControlGrid
from soundstage.engine.geometry import SceneGeometry
from soundstage.engine.scene import SceneError

from conftest import RATE, rms_db

C = 343.0
BANDS = [250.0, 1000.0, 4000.0]
NONE = np.inf
PLAIN = {"pan_reference": "camera", "panner": "amplitude", "air_absorption": 0.0, "cull_db": None, "detail_voices": None}
THROUGH = {"through_db": -30.0, "through_cutoff_hz": 1500.0, "speed_of_sound": C}
OCTAVES = np.array([62.5, 125, 250, 500, 1000, 2000, 4000])


def db(gain):
    return 20 * np.log10(gain)


def gains(v, detour, freqs=OCTAVES, **more):
    """For one source: the same open share in all bands, its ways (over, left, right, under)."""
    v = np.broadcast_to(np.asarray(v, dtype=float), (1, 3))
    return barrier.gains(v, np.array([detour], dtype=float), BANDS, **{**THROUGH, **more}, freqs_hz=tuple(freqs))[0]


def test_one_edge_attenuates_as_in_the_standard():
    """ISO 9613-2: 10 log10(3 + 20 N), N = 2 delta f / c, as long as scatter and transmission are far below."""
    for delta in (0.01, 0.1, 0.4):
        expected = -10 * np.log10(3 + 40 * delta * OCTAVES / C)
        found = db(gains(0.0, (delta, NONE, NONE, NONE)))
        shallow = expected > -14
        assert shallow.any()
        np.testing.assert_allclose(found[shallow], expected[shallow], atol=0.4)


def test_the_ways_add_up_in_power_and_the_deepest_shadow_is_scattered():
    one, two = gains(0.0, (0.1, NONE, NONE, NONE)), gains(0.0, (NONE, 0.1, 0.1, NONE))
    rest = 10 ** (barrier.SCATTERED_DB / 10) + 1e-3 / (1 + (OCTAVES / 1500) ** 2)
    np.testing.assert_allclose(two ** 2 - rest, 2 * (one ** 2 - rest), rtol=1e-9)
    deep = db(gains(0.0, (50.0, NONE, NONE, NONE), through_db=-80.0))
    assert deep[-1] == pytest.approx(barrier.SCATTERED_DB, abs=0.2)


def test_without_a_way_only_what_passes_through_arrives():
    np.testing.assert_allclose(gains(0.0, (NONE,) * 4), 10 ** (-30 / 20) / np.sqrt(1 + (OCTAVES / 1500) ** 2))
    np.testing.assert_allclose(gains(0.0, (NONE,) * 4, through_db=0.0, through_cutoff_hz=1e9), 1.0)


def test_the_open_share_counts_where_the_line_of_sight_is_open():
    assert gains(1.0, (0.0,) * 4) == pytest.approx(1.0)
    v = np.array([0.6, 0.8, 1.0])
    through = 10 ** (-30 / 20) / np.sqrt(1 + (np.array(BANDS) / 1500) ** 2)
    np.testing.assert_allclose(gains(v, (0.0,) * 4, BANDS), v + (1 - v) * through)
    # behind a thin post nearly all paths are open: it does not shadow more than they say
    assert gains(0.8, (0.5, 0.5, 0.5, NONE)).min() >= 0.8


def test_entering_the_shadow_is_no_step():
    """At the edge half of the zone is still open (0.6 of five paths) and one way is no longer than the line."""
    lit, hidden = db(gains(0.6, (0.0,) * 4)), db(gains(0.0, (1e-4, NONE, NONE, NONE)))
    assert np.abs(lit - hidden).max() < 0.9


@pytest.mark.parametrize("detour", [(0.02, NONE, NONE, NONE), (0.5, 0.5, 3.0, NONE), (5.0, 3.0, 30.0, NONE), (NONE,) * 4])
def test_the_shelf_follows_the_gains(detour):
    """Exact at its three anchors, within 1.5 dB at the octaves between them."""
    g = gains(0.0, detour, barrier.ANCHORS_HZ)
    gain, pole, rho = (float(x[0]) for x in barrier.shelf(g[None]))
    t = (OCTAVES / pole) ** 2
    found = db(gain * np.sqrt((1 + (1 - rho) ** 2 * t) / (1 + t)))
    assert np.abs(found - db(gains(0.0, detour))).max() < 1.5
    np.testing.assert_allclose(found[[0, 3, 6]], db(g), atol=0.05)


def test_the_shelf_never_amplifies():
    rng = np.random.default_rng(5)
    gain, pole, rho = barrier.shelf(rng.uniform(0.02, 1.0, (4000, 3)))
    assert gain.max() <= 1.0 and (gain * (1 - rho)).max() <= 1.0 + 1e-12
    assert pole.min() >= barrier.POLES_HZ[0] and pole.max() <= barrier.POLES_HZ[1]
    low, high = barrier.ends(rng.uniform(0.02, 1.0, (4000, 3)), 500.0)
    assert 0.0 <= min(low.min(), high.min()) and max(low.max(), high.max()) <= 1.0


@pytest.fixture
def noise(wav):
    return wav("noise.wav", 0.1 * np.random.default_rng(4).standard_normal(RATE * 4))


def shadow(make_scene, sample, detour, settings=None, sources=1, **more):
    """A scene with the ways ``detour`` around what hides all of its sources, or None for open ones."""
    v = np.full((2, sources, 3), 1.0 if detour is None else 0.0)
    ways = np.zeros((2, sources, 4)) + (0.0 if detour is None else np.asarray(detour))
    return make_scene([{"sample": sample, "loop_phase": 0.0, "doppler": 0.0, **more} for _ in range(sources)],
                      [[0, 10, 0]] * sources, frame_end=90, settings={**PLAIN, **(settings or {})},
                      visibility=(np.array([1.0, 91.0]), v, ways))


def response(reference, output, freqs):
    a, b = (x[RATE // 2:, 0] for x in (reference, output))
    f, cross = csd(a, b, fs=RATE, nperseg=8192)
    _, power = welch(a, fs=RATE, nperseg=8192)
    return db(np.abs(np.interp(freqs, f, cross / power)))


@pytest.mark.parametrize("detour", [(0.1, NONE, NONE, NONE), (3.0, 5.0, 8.0, NONE)])
def test_rendered_level_behind_a_building(make_scene, noise, detour):
    open_, hidden = (render.render(shadow(make_scene, noise, d)) for d in (None, detour))
    np.testing.assert_allclose(response(open_.audio, hidden.audio, OCTAVES), db(gains(0.0, detour)), atol=1.5)
    level = db(gains(0.0, detour, (500.0,)))[0]
    assert hidden.sources[0]["occlusion_db"] == pytest.approx([level, level], abs=0.1)
    assert open_.sources[0]["occlusion_db"] == [0.0, 0.0]


def test_the_far_field_agrees_at_the_ends(make_scene, noise, tiers):
    """Its one pole for all sources leaves up to 5 dB in the middle; the lowest and the highest octave are right."""
    detour, out = (0.5, 2.0, NONE, NONE), {}
    for far in (False, True):
        settings = {"detail_voices": 1 if far else None}
        if far:
            tiers(lambda i, c: False)
        levels = [render.render(shadow(make_scene, noise, d, settings, 3)).audio for d in (None, detour)]
        out[far] = response(*levels, OCTAVES)
    np.testing.assert_allclose(out[True][[0, -1]], out[False][[0, -1]], atol=1.0)
    assert np.abs(out[True] - out[False]).max() < 5.0


def test_the_send_is_dulled_in_the_next_room_only(make_scene, noise):
    send = {}
    for mode in ("obstruction", "occlusion"):
        scene = shadow(make_scene, noise, (NONE,) * 4, {"reverb": "hangar"}, occlusion_mode=mode)
        send[mode] = render.render(scene, stems=True).stems["reverb"]
    drop = rms_db(send["occlusion"][RATE:]) - rms_db(send["obstruction"][RATE:])
    assert -36.0 < drop < -31.0  # -30 dB at the bottom, less above 1500 Hz


def test_gains_are_taken_where_they_were_baked(make_scene, noise):
    """Between two samples the gain is interpolated, not the detour: an infinite one next to an open path is fine."""
    v = np.array([1.0, 0.0])[:, None, None] * np.ones((1, 1, 3))
    ways = np.stack([np.zeros((1, 4)), np.full((1, 4), NONE)])
    scene = make_scene([{"sample": noise}], [[0, 10, 0]], settings=PLAIN, visibility=(np.array([1.0, 61.0]), v, ways))
    passed = SceneGeometry(scene, ControlGrid.covering(0, RATE, RATE)).passed
    assert np.isfinite(passed).all() and passed.shape == (2, 1, 3)
    assert passed[0].min() == 1.0 and passed[1].max() < 0.04
    assert np.isfinite(render.render(scene).audio).all()


@pytest.mark.parametrize("ways, why", [(np.zeros((2, 1, 3)), "shape"), (np.full((2, 1, 4), np.nan), "nan"),
                                       (np.full((2, 1, 4), -1.0), "negative")])
def test_broken_detours_are_refused(make_scene, noise, ways, why):
    with pytest.raises(SceneError, match="src_detour"):
        make_scene([{"sample": noise}], [[0, 10, 0]], visibility=(np.array([1.0, 61.0]), np.ones((2, 1, 3)), ways))


def test_tracks_followed_together_and_in_parts():
    """The far field's kernel against np.interp and the near field's follower, whatever the parts."""
    rng = np.random.default_rng(6)
    at = np.cumsum(rng.uniform(0.05, 0.15, 30))
    x, tracks = rng.uniform(0.0, 1.0, (30, 5, 3)), np.array([3, 0, 3])
    dt = 1e-3
    t = np.concatenate([[at[4]], np.arange(int((at[-1] + 0.5) / dt)) * dt])
    state = np.full((3, 3), np.nan)
    got = np.concatenate([barrier.follow_tracks(part, at, x, tracks, dt, state) for part in np.split(t, [1, 700, 701])])
    for b, track in enumerate(tracks):
        read = np.stack([np.interp(t, at, x[:, track, f]) for f in range(3)], axis=1)
        np.testing.assert_allclose(got[:, b], barrier.follow(read, dt), rtol=0, atol=1e-13)
