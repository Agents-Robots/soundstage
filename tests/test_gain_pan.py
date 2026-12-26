"""Distance gain, pan laws, camera space, control-rate interpolation and tracks."""

import numpy as np
import pytest
from scipy.special import eval_legendre, spherical_jn, spherical_yn

from soundstage.engine import filters, geometry, panning
from soundstage.engine.control import ControlGrid

HEAD = 0.0875


def test_inverse_clamped_halves_per_doubling():
    g = filters.distance_gain(np.array([0.5, 1.0, 2.0, 4.0]), "inverse_clamped", 1.0, None, 1.0)
    assert np.allclose(g, [1.0, 1.0, 0.5, 0.25])
    assert filters.gain_to_db(g[2]) == pytest.approx(-6.02, abs=0.01)


def test_max_distance_clamps_inverse_and_zeroes_linear():
    assert filters.distance_gain(np.array([100.0]), "inverse_clamped", 1.0, 10.0, 1.0)[0] == pytest.approx(0.1)
    g = filters.distance_gain(np.array([1.0, 5.5, 10.0, 20.0]), "linear_clamped", 1.0, 10.0, 1.0)
    assert np.allclose(g, [1.0, 0.5, 0.0, 0.0])


def test_exponential_and_none():
    assert filters.distance_gain(np.array([4.0]), "exponential_clamped", 1.0, None, 2.0)[0] == pytest.approx(1 / 16)
    assert filters.distance_gain(np.array([1e6]), "none", 1.0, None, 1.0)[0] == 1.0


def test_constant_power_pan():
    lat = np.linspace(-1, 1, 101)
    gl, gr = panning.sine_law(lat)
    assert np.allclose(gl ** 2 + gr ** 2, 1.0)
    assert gl[0] == pytest.approx(1.0) and gr[-1] == pytest.approx(1.0)
    assert gl[50] == pytest.approx(gr[50]) == pytest.approx(np.sqrt(0.5))


def test_camera_space_convention():
    # Camera at the origin looking along +Y: world +X is right (+x), world +Y is in front (-z).
    m = np.eye(4)
    m[:3, :3] = [[1, 0, 0], [0, 0, -1], [0, 1, 0]]
    q = geometry.camera_space(m[None], np.array([[[5.0, 0, 0], [0, 7.0, 0], [0, 0, 3.0]]]))[0]
    assert np.allclose(q, [[5, 0, 0], [0, 0, -7], [0, 3, 0]])


def test_source_through_camera_pans_smoothly():
    x = np.linspace(-2, 2, 4001)
    q = np.stack([x, np.zeros_like(x), np.zeros_like(x)], axis=1)
    lat = geometry.derived(q, HEAD)["lateral"]
    assert np.abs(np.diff(lat)).max() < 0.011  # per millimetre: over the two head radii on either side
    assert np.abs(np.diff(lat, 2)).max() < 2e-4
    assert np.all(np.diff(lat[np.abs(x) < 2 * HEAD]) > 0)
    beside = np.abs(x) >= 2 * HEAD
    assert np.allclose(lat[beside], np.sign(x[beside]))


def test_control_interpolation_never_crosses_a_jump():
    grid = ControlGrid(start=0, count=5, rate=48000)
    v = np.array([0.0, 0.0, 0.0, 10.0, 10.0])
    lin = grid.linear(v, 0, 4 * 48, jumps=[3])
    cub = grid.cubic(v, 0, 4 * 48, jumps=[3])
    assert np.all(lin[: 2 * 48] == 0.0) and np.all(lin[2 * 48: 3 * 48] == 10.0)  # step before the jump: new value
    assert np.allclose(cub[: 2 * 48], 0.0) and np.all(cub[2 * 48:] == 10.0)
    smooth = grid.cubic(np.arange(5.0) ** 2, 48, 3 * 48)
    assert np.allclose(smooth, (np.arange(48, 3 * 48) / 48) ** 2, atol=0.13)


def test_track_is_piecewise_and_held_at_piece_ends():
    t = np.arange(6.0)
    pos = np.array([[0, 0, 0], [1, 0, 0], [2, 0, 0], [100, 0, 0], [101, 0, 0], [102, 0, 0]], dtype=float)
    starts = geometry.piece_starts(t, pos, max_speed=50.0, speed_of_sound=343.0)
    assert list(starts) == [0, 3]
    track = geometry.Track(t, pos, starts)
    x = track(np.array([1.5, 2.5, 2.99, 3.0, 4.5]))[:, 0]
    assert np.allclose(x, [1.5, 2.0, 2.0, 100.0, 101.5])  # no spline across the teleport


def test_pan_laws_are_constant_power():
    lat = np.linspace(-1, 1, 101)
    for law in panning.PAN_LAWS.values():
        gl, gr = law(lat)
        assert np.allclose(gl ** 2 + gr ** 2, 1.0) and gl[50] == pytest.approx(np.sqrt(0.5))
    gl, gr = panning.power_law(np.array([np.sin(np.radians(76))]))
    assert filters.gain_to_db(gl / gr)[0] == pytest.approx(-18.0, abs=0.5)  # Blender's measured law (#7)


def test_track_reproduces_constant_velocity_and_acceleration_exactly():
    t = np.arange(0, 2.0, 1 / 120)
    for x in (3.0 * t, 1.5 * t ** 2 - 2.0 * t):
        pos = np.stack([x, np.zeros_like(x), np.zeros_like(x)], axis=1)
        track = geometry.Track(t, pos, np.array([0]))
        tt = np.linspace(0.1, 1.8, 777)
        exact = 3.0 * tt if x[1] > 0 else 1.5 * tt ** 2 - 2.0 * tt
        assert np.allclose(track(tt)[:, 0], exact, atol=1e-9)


def test_kinks_split_interpolation_but_smooth_fast_curves_do_not():
    t = np.arange(0, 2.0, 1 / 120)
    start_stop = np.where(t < 1.0, 0.0, 30.0 * (t - 1.0))  # stands still, then 30 m/s
    assert list(geometry.kinks(t, np.stack([start_stop, 0 * t, 0 * t], axis=1))) == [120]
    for speed, radius in ((56.0, 36.0), (170.0, 40.0)):  # 9 g and 74 g
        w = speed / radius
        circle = np.stack([radius * np.cos(w * t), radius * np.sin(w * t), 0 * t], axis=1)
        assert len(geometry.kinks(t, circle)) == 0
        corner = circle + np.stack([0 * t, 0 * t, 20.0 * np.maximum(t - 1.0, 0.0)], axis=1)  # climbs from 1 s on
        assert list(geometry.kinks(t, corner)) == [120]


@pytest.mark.parametrize("rate", [120, 30])
def test_fast_curves_keep_their_velocity_between_the_samples(rate):
    t = np.arange(0, 2.0, 1 / rate)
    w = 170.0 / 40.0
    circle = np.stack([40 * np.cos(w * t), 40 * np.sin(w * t), 0 * t], axis=1)
    tt = np.linspace(0.2, 1.7, 1999)
    velocity = 170.0 * np.stack([-np.sin(w * tt), np.cos(w * tt), 0 * tt], axis=1)
    assert np.abs(geometry.Track(t, circle, np.array([0]))(tt, nu=1) - velocity).max() < 0.02


@pytest.mark.parametrize("n", [1, 2, 3, 4, 5, 6, 7, 12])
def test_kinks_of_short_tracks(n):
    t = np.arange(n) / 120
    x = np.where(t < 1.5 / 120, 0.0, 30.0 * (t - 1 / 120))  # moves from sample 1 on
    found = list(geometry.kinks(t, np.stack([x, 0 * t, 0 * t], axis=1)))
    assert found[:1] == ([1] if n >= 3 else [])
    assert len(found) <= 1 or n in (5, 6)  # the last sample has only the kink itself to compare with


def _heard_deg(lateral: np.ndarray, law=panning.sine_law) -> np.ndarray:
    """Phantom image angle on loudspeakers at +-30 deg (tangent law) for lateral sines."""
    gl, gr = law(lateral)
    return np.degrees(np.arctan(np.tan(np.radians(30)) * (gr - gl) / (gr + gl)))


def _directions(azimuth_deg: np.ndarray, distance: float = 50.0) -> np.ndarray:
    a = np.radians(azimuth_deg)
    return np.stack([distance * np.sin(a), np.zeros_like(a), -distance * np.cos(a)], axis=1)


@pytest.mark.parametrize("law", [panning.sine_law, panning.power_law])
@pytest.mark.parametrize("focal_mm", [24.0, 50.0, 200.0])
def test_screen_panning_places_the_frame_on_the_screen(law, focal_mm):
    half = 18.0 / focal_mm  # 36 mm sensor
    edge = np.degrees(np.arctan(half))
    quarter = np.degrees(np.arctan(half / 2))
    az = np.array([0.0, quarter, edge, -edge])
    n = len(az)
    lat = panning.screen_lateral(_directions(az), np.full(n, -half), np.full(n, half), 16.5, law, HEAD)
    heard = _heard_deg(lat, law)
    target = np.degrees(np.arctan(np.array([0.0, 0.5, 1.0, -1.0]) * np.tan(np.radians(16.5))))
    assert heard == pytest.approx(target, abs=0.05)


def test_screen_panning_follows_lens_shift():
    # frame shifted right: its centre is heard in the middle, a source straight ahead to the left
    lat = panning.screen_lateral(_directions(np.array([np.degrees(np.arctan(0.25)), 0.0])), np.full(2, -0.25),
                                 np.full(2, 0.75), 16.5, panning.sine_law, HEAD)
    assert lat[0] == pytest.approx(0.0, abs=1e-3) and lat[1] < -0.1


def test_screen_panning_is_continuous_and_keeps_the_back():
    az = np.linspace(-179.0, 179.0, 3581)
    n = len(az)
    q = _directions(az)
    lat = panning.screen_lateral(q, np.full(n, -0.36), np.full(n, 0.36), 16.5, panning.sine_law, HEAD)
    assert np.abs(np.diff(lat)).max() < 0.01
    ahead = np.abs(az) <= 90
    assert np.all(np.diff(lat[ahead]) > 0)  # monotonic across the front
    behind = np.abs(az) > 90
    assert lat[behind] == pytest.approx(geometry.derived(q, HEAD)["lateral"][behind])


def test_screen_panning_without_a_frame_follows_the_camera():
    q = _directions(np.array([-60.0, 10.0, 45.0]))
    lat = panning.screen_lateral(q, np.full(3, np.nan), np.full(3, np.nan), 16.5, panning.sine_law, HEAD)
    assert lat == pytest.approx(geometry.derived(q, HEAD)["lateral"])


def _hybrid(**settings) -> panning.HybridPanner:
    return panning.HybridPanner({"pan_law": "sine", "ild_limit_db": 12.0, "screen_edge_deg": 16.5, "near_ild": 0.0,
                                 "head_radius": HEAD, **settings})


FAR = np.array(1e4)
"""A distance (m) at which the head adds nothing to the level difference."""


def test_hybrid_limits_the_level_difference_at_the_side():
    p = _hybrid()
    gl, gr = p.pan_gains(np.array([-1.0, 1.0]), FAR)
    assert filters.gain_to_db(gr / gl) == pytest.approx([-12.0, 12.0], abs=0.01)
    assert np.allclose(gl ** 2 + gr ** 2, 1.0)


def test_hybrid_limit_keeps_the_frame_and_is_monotonic():
    p = _hybrid()
    far = lambda lateral: p.pan_gains(lateral, FAR)  # noqa: E731
    lat = np.linspace(-1, 1, 2001)
    gl, gr = p.pan_gains(lat, FAR)
    ratio = (gr - gl) / (gr + gl)
    assert np.all(np.diff(ratio) > 0)
    inside = np.abs(lat) <= p.knee
    assert _heard_deg(lat[inside], far) == pytest.approx(_heard_deg(lat[inside], panning.sine_law))
    assert _heard_deg(np.array([p.knee]), far)[0] == pytest.approx(16.5, abs=0.05)  # the frame edge


def test_hybrid_limit_below_the_frame_edge_scales_and_none_turns_it_off():
    gl, gr = _hybrid(ild_limit_db=6.0).pan_gains(np.array([0.0, 0.5, 1.0]), FAR)
    db = filters.gain_to_db(gr / gl)
    assert db[0] == pytest.approx(0.0) and 0 < db[1] < db[2] and db[2] == pytest.approx(6.0, abs=0.01)
    lat = np.linspace(-0.99, 0.99, 11)
    assert np.allclose(_hybrid(ild_limit_db=None).pan_gains(lat, FAR), panning.sine_law(lat))


def _sphere_db(rho: float, cos_theta: float, ka: float = 0.01) -> float:
    """Pressure on a rigid sphere from a point source at ``rho`` radii, relative to the free field at its
    centre: the series of Duda and Martens 1998 (as given by Spagnol et al. 2012), low enough to stand for 0 Hz."""
    m = np.arange(60)
    h = lambda n, x, d=False: spherical_jn(n, x, d) + 1j * spherical_yn(n, x, d)  # noqa: E731
    term = (2 * m + 1) * eval_legendre(m, cos_theta) * h(m, ka * rho) / h(m, ka, True)
    return 20 * np.log10(abs(rho / ka * term.sum()))


@pytest.mark.parametrize("distance", [0.15, 0.25, 0.5, 1.0, 5.0])
def test_near_level_difference_is_that_of_a_sphere(distance):
    want = _sphere_db(distance / HEAD, 1.0) - _sphere_db(distance / HEAD, -1.0)
    assert panning.near_ild_db(np.array(distance), HEAD) == pytest.approx(want, abs=0.02)


def test_near_level_difference_at_its_ends():
    inside, nearest, far = panning.near_ild_db(np.array([0.0, panning.NEAREST * HEAD, 1e6]), HEAD)
    assert inside == nearest == pytest.approx(26.53, abs=0.02)  # 18.04 + 8.49 dB (Spagnol et al. 2012, table 1)
    assert 0.0 <= far < 1e-4


def test_near_sources_beside_the_head_leave_the_far_ear():
    p = _hybrid(near_ild=1.0)
    gl, gr = p.pan_gains(np.array([1.0, 1.0, -1.0, 1.0]), np.array([1e4, 0.25, 0.25, 0.12]))
    want = [np.hypot(12.0, sphere) for sphere in (0.0, 9.39, 9.39, 22.8)]
    assert filters.gain_to_db(gr / gl) == pytest.approx(want * np.array([1, 1, -1, 1]), abs=0.05)
    assert np.allclose(gl ** 2 + gr ** 2, 1.0)
    half = _hybrid(near_ild=0.5).pan_gains(np.array([1.0]), np.array([0.25]))
    assert filters.gain_to_db(half[1] / half[0])[0] == pytest.approx((12.0 + want[1]) / 2, abs=0.05)


def test_distance_matters_only_close_to_the_head():
    lat, edge = np.array([-1.0, 0.8, 1.0]), panning.NEAR * HEAD
    p, (gl, gr) = _hybrid(near_ild=1.0), _hybrid().pan_gains(np.array([-1.0, 0.8, 1.0]), FAR)
    beyond, within = p.pan_gains(lat, np.full(3, edge)), p.pan_gains(lat, np.full(3, 0.999 * edge))
    assert np.array_equal(beyond[0], gl) and np.array_equal(beyond[1], gr)
    assert filters.gain_to_db(within[1] / within[0]) == pytest.approx(filters.gain_to_db(gr / gl), abs=0.02)


def test_near_sources_in_the_frame_stay_where_they_are_seen():
    p = _hybrid(near_ild=1.0)
    lat = np.linspace(-1, 1, 4001)
    near, far = p.pan_gains(lat, np.full(len(lat), 0.15)), p.pan_gains(lat, FAR)
    inside = np.abs(lat) <= p.knee
    assert np.array_equal(near[0][inside], far[0][inside])
    db = filters.gain_to_db(near[1] / near[0])
    assert np.all(np.diff(db) > 0) and np.abs(np.diff(db)).max() < 0.05  # one step of 0.0005 in the lateral sine


@pytest.mark.parametrize("setting", [{"near_ild": 0.0}, {"ild_limit_db": None}])
def test_near_level_difference_can_be_off(setting):
    p = _hybrid(**{"near_ild": 1.0, **setting})
    lat = np.linspace(-0.99, 0.99, 11)
    near, far = p.pan_gains(lat, np.full(11, 0.15)), p.pan_gains(lat, FAR)
    assert np.array_equal(near[0], far[0]) and np.array_equal(near[1], far[1])
