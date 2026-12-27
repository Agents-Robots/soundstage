"""Sources faster than sound: what is heard of them, and their sonic boom (known answers of straight flights)."""

import math
from types import SimpleNamespace

import numpy as np
import pytest
from scipy.signal import butter, sosfiltfilt

from soundstage.blender import heard
from soundstage.engine import boom, geometry, propagation, render, report, signals
from soundstage.engine.branches import Cone
from soundstage.engine.control import ControlGrid
from soundstage.engine.geometry import SceneGeometry

from conftest import RATE, frequency, listener_at, rms_db

C = 343.0
PLAIN = {"panner": "amplitude", "pan_reference": "camera", "air_absorption": 0.0, "speed_of_sound": C}
FPS = 30


def _flight(mach, beside, passes, seconds, fps=FPS):
    """Straight up past the listener, ``beside`` metres in front of it: always in the middle."""
    t = np.arange(int(seconds * fps) + 1) / fps
    return np.stack([np.zeros_like(t), np.full_like(t, beside), mach * C * (t - passes)], axis=1)[:, None, :]


def _shot(make_scene, sample, mach=2.0, beside=50.0, passes=1.0, seconds=4.0, settings=None, positions=None, **source):
    pos = _flight(mach, beside, passes, seconds) if positions is None else positions
    return make_scene([{"sample": sample, "loop_crossfade": 0.0, "loop_phase": 0.0, **source}], pos, frame_end=len(pos) - 1,
                      settings={**PLAIN, **(settings or {})})


def _emitted(t, mach, beside, passes):
    """Both times at which a straight flight emitted what is heard at ``t``: the earlier one, heard backwards, and
    the later one. NaN before the Mach cone."""
    s = t - passes  # (s - e)^2 = (beside / C)^2 + (mach e)^2
    square = s * s + (mach * mach - 1.0) * ((beside / C) ** 2 - s * s)
    root = np.sqrt(np.where(square <= s * s * mach * mach, np.maximum(s * s - (1.0 - mach * mach) * (s * s - (beside / C) ** 2),
                                                                       0.0), 0.0))
    late = s >= beside / C * math.sqrt(mach * mach - 1.0) / mach
    return [np.where(late, passes + (-s + sign * root) / (mach * mach - 1.0), np.nan) for sign in (-1.0, 1.0)]


def _toward(e, mach, beside, passes):
    """Mach number of that flight towards the listener at the emission time ``e``, and the distance there."""
    along = mach * C * (e - passes)
    r = np.hypot(along, beside)
    return -mach * along / r, r


def _geometry(shot, seconds=4.0):
    return SceneGeometry(shot, ControlGrid(0, int(seconds * 1000), RATE))


# --- what is heard -----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("mach, beside", [(1.2, 50.0), (2.0, 50.0), (2.9, 5.0)])
def test_the_cone_of_a_straight_flight(make_scene, sine, mach, beside):
    cone, = _geometry(_shot(make_scene, sine, mach, beside)).cones(0)
    square = math.sqrt(mach ** 2 - 1.0)
    assert cone.received_s == pytest.approx(1.0 + beside / C * square / mach, abs=1e-6)
    assert cone.emitted_s == pytest.approx(1.0 - beside / C / square / mach, abs=1e-4)
    assert cone.distance_m == pytest.approx(beside * mach / square, rel=1e-3)
    assert (cone.mach, cone.beside_m) == pytest.approx((mach, beside), rel=1e-3)


def test_a_slower_source_has_one_path_and_no_cones(make_scene, sine):
    geo = _geometry(_shot(make_scene, sine, 0.95))
    assert geo.arrivals(0) is None and geo.cones(0) == []
    path, = geo.paths(0)
    assert not path.share and not path.backwards and path.audible.all()


@pytest.mark.parametrize("mach, beside", [(1.5, 100.0), (2.0, 5.0), (2.9, 60.0)])
def test_both_branches_of_a_tone(make_scene, sine, mach, beside):
    """Sample by sample the sum of the sound emitted at the two times, each with its distance and motion."""
    shot = _shot(make_scene, sine, mach, beside, seconds=5.0)
    out = render.render(shot).audio[:, 0]
    t = np.arange(len(out)) / RATE
    cone = 1.0 + beside / C * math.sqrt(mach ** 2 - 1.0) / mach
    assert np.abs(out[t < cone - 0.02]).max() == 0.0
    sel = (t > cone + 0.1) & (t < 4.9)
    want = np.zeros(sel.sum())
    for e in _emitted(t[sel], mach, beside, 1.0):  # also from before the bake: there it flew on straight
        toward, r = _toward(e, mach, beside, 1.0)
        level = np.sign(1.0 - toward) / np.maximum(np.abs(1.0 - toward), 0.5) ** 2  # at most 12 dB
        want += math.sqrt(0.5) * level * 0.5 * np.sin(2.0 * np.pi * 1000.0 * e) / r
    assert rms_db(out[sel] - want) < rms_db(want) - 60.0


def test_the_approach_is_heard_backwards(make_scene, wav):
    """Mach 2 straight on: what rose from 1000 to 2000 Hz falls from 2000 to 1000."""
    t = np.arange(4 * RATE) / RATE
    chirp = wav("chirp.wav", 0.5 * np.sin(2.0 * np.pi * (1000.0 * t + 125.0 * t * t)))
    out = render.render(_shot(make_scene, chirp, 2.0, 5.0, passes=3.0, seconds=6.0, mode="once", frame=1)).audio[:, 0]
    high = sosfiltfilt(butter(8, 900.0, "high", fs=RATE, output="sos"), out)  # the other branch is at a third
    for at in (3.5, 4.5, 5.5):
        i = int(at * RATE)
        e = _emitted(np.array([at]), 2.0, 5.0, 3.0)[0][0]
        assert frequency(high[i - 2400:i + 2400]) == pytest.approx(1000.0 + 250.0 * e, rel=0.005)


def test_a_moving_camera_can_outrun_the_cone(make_scene, sine):
    """A listener that flies ahead hears the cone later."""
    t = np.arange(4 * FPS + 1) / FPS
    ears = np.stack([np.zeros_like(t), np.zeros_like(t), 100.0 * t], axis=1)
    shot = make_scene([{"sample": sine}], _flight(2.0, 50.0, 1.0, 4.0), frame_end=4 * FPS, settings=PLAIN, listener=listener_at(ears))
    cone, = _geometry(shot).cones(0)
    s = cone.received_s
    along = 100.0 * s - 2.0 * C * (cone.emitted_s - 1.0)
    assert math.hypot(along, 50.0) == pytest.approx(C * (s - cone.emitted_s), abs=0.01)
    assert along / math.hypot(along, 50.0) == pytest.approx(0.5, abs=1e-3)  # on the cone of Mach 2
    out = np.abs(render.render(shot).audio[:, 0])
    assert out[:int((s - 0.02) * RATE)].max() == 0.0 and out[int(s * RATE):int((s + 0.05) * RATE)].max() > 0.01


def test_breaking_the_sound_barrier(make_scene, sine):
    """From rest to Mach 2: heard forwards from before Mach 1, and the cone passes once."""
    t = np.arange(6 * FPS + 1) / FPS
    z = 0.5 * 0.5 * C * t * t - 700.0
    pos = np.stack([np.zeros_like(t), np.full_like(t, 100.0), z], axis=1)[:, None, :]
    shot = _shot(make_scene, sine, positions=pos)
    geo = _geometry(shot, 6.0)
    assert [b.backwards for b in geo.arrivals(0).branches].count(True) == 1 and len(geo.arrivals(0).branches) == 3
    cone, = geo.cones(0)
    out = np.abs(render.render(shot).audio[:, 0])
    assert cone.mach > 1.0 and out[:int((cone.received_s - 0.1) * RATE)].max() > 1e-4


def test_reduced_doppler_plays_one_path(make_scene, sine):
    geo = _geometry(_shot(make_scene, sine))
    assert len(geo.paths(0)) == 2
    path, = geo.paths(0, 0.5)
    assert not path.backwards and not path.audible[:1000].any() and path.audible[1300:].all()
    out = render.render(_shot(make_scene, sine, doppler=0.0)).audio[:, 0]
    assert frequency(out[2 * RATE:3 * RATE]) == pytest.approx(1000.0, abs=1.0)


def test_never_in_the_far_field(make_scene, sine, tiers):
    near = render.render(_shot(make_scene, sine)).audio
    tiers(lambda i, c: False)
    assert np.array_equal(render.render(_shot(make_scene, sine)).audio, near)


def test_not_culled_before_the_cone(make_scene, sine):
    pos = np.concatenate([_flight(2.0, 50.0, 1.0, 4.0), np.tile([[[0.0, 5.0, 0.0]]], (4 * FPS + 1, 1, 1))], axis=1)
    sources = [{"sample": sine, "gain_db": -20.0, "loop_phase": 0.0}, {"sample": sine, "loop_phase": 0.0}]
    full, culled = (render.render(make_scene(sources, pos, frame_end=4 * FPS, settings={**PLAIN, "cull_db": x})).audio
                    for x in (None, -60.0))
    assert np.abs(culled - full).max() < 1e-3 * np.abs(full).max()


def test_a_single_fast_step_is_a_jump():
    def of(*speed):
        return list(geometry.teleports(np.array(speed, dtype=float), 3.0 * C, C))
    assert of(0.0, 500.0, 0.0) == [False, True, False]
    assert of(10.0, 10.0, 2000.0) == [False, False, True]
    assert of(300.0, 400.0, 500.0, 600.0) == [False] * 4
    assert of(500.0, 500.0) == [False, False]


def test_reversed_sound_and_its_delays():
    ramp = SimpleNamespace(window=lambda n0, n1: np.arange(n0, n1) + 5.0, automation=None)
    assert list(signals.Reversed(ramp).window(-3, 3)) == [-8.0, -7.0, -6.0, -5.0, -4.0, -3.0]  # -x(-n)
    t = np.linspace(0.0, 1.0, 101)
    delays = propagation.read_delays(2.0 * t, 0.01, np.zeros(0, dtype=int), k=1.0, tau0=0.0, sync=False, mirror=t)
    assert np.allclose(delays.centre, 0.0) and np.allclose(delays.rate, 1.0)  # t - (2 t - 2 t): read at t from -e


# --- the boom ----------------------------------------------------------------------------------------------------

def _boom(mach, beside, length, gap=0.0):
    return boom.Boom.of(Cone(0.0, 0.0, mach, beside * mach / math.sqrt(mach ** 2 - 1.0), np.zeros(3), 0, 0), length, C, gap)


def test_boom_of_an_airliner_and_of_a_bullet():
    # NASA TP-1122, sample problem 1 in its form for the open air: 74 Pa on the ground (K_R 2, thinner air above)
    high, low = _boom(2.0, 16000.0, 62.0), _boom(2.0, 1000.0, 62.0)
    assert low.overpressure_pa / high.overpressure_pa == pytest.approx(16.0 ** 0.75)
    assert low.duration_s / high.duration_s == pytest.approx(16.0 ** -0.25)
    bullet = _boom(2.3, 5.0, 0.03)
    assert 100.0 < bullet.overpressure_pa < 600.0 and 1e-4 < bullet.duration_s < 4e-4
    assert _boom(1.0001, 100.0, 15.0).overpressure_pa < 2000.0
    assert _boom(2.3, 5.0, 0.03, gap=None) == bullet
    assert bullet.rise_s < 2e-5 and bullet.after_s < 0.01  # one crack, and nothing that rolls


def test_an_aircraft_is_heard_with_two_bangs():
    near, far = _boom(1.5, 150.0, 15.0), _boom(1.5, 100000.0, 15.0)
    assert near.duration_s == near.physical_s == pytest.approx(0.032, abs=0.001)
    apart = _boom(1.5, 150.0, 15.0, gap=None)
    assert (apart.duration_s, apart.physical_s) == (0.12, near.duration_s)
    assert (apart.overpressure_pa, apart.beside_m) == (near.overpressure_pa, near.beside_m)
    assert far.duration_s > 0.12 and _boom(1.5, 100000.0, 15.0, gap=None) == far
    assert _boom(1.5, 150.0, 15.0, gap=0.2).duration_s == 0.2


@pytest.mark.parametrize("beside", [150.0, 1000.0, 14000.0])
def test_a_shock_takes_time_and_less_when_it_is_strong(beside):
    """2.5 ms from 10 to 90 % at 55 Pa, as measured near the ground, and less with the 0.35th power of the pressure."""
    wave = _boom(1.5, beside, 15.0)
    x, middle = wave.wave(2 * RATE, RATE)
    t = (np.arange(len(x)) - middle) / (2 * RATE)
    front = t < -0.3 * wave.duration_s
    shock = x[front] / (-2.0 * t[front] / wave.duration_s)
    ten, ninety = np.interp([0.1, 0.9], np.maximum.accumulate(shock), t[front])
    assert ninety - ten == pytest.approx(2.5e-3 * (55.0 / wave.overpressure_pa) ** 0.35, rel=0.02)


def test_the_wave_as_samples():
    wave = _boom(1.2, 300.0, 15.0)
    x, middle = wave.wave(2 * RATE, RATE, late=0.25)
    t = (np.arange(len(x)) - middle - 0.25) / (2 * RATE)
    half = 0.5 * wave.duration_s
    shocks = 0.5 * (np.tanh((t + half) / wave.rise_s) - np.tanh((t - half) / wave.rise_s))
    clear = np.abs(np.abs(t) - half) > 5.0 * wave.rise_s
    assert np.abs(x - np.where(np.abs(t) < half, -t / half, 0.0))[clear].max() < 2e-3
    assert np.abs(x - -t / half * shocks).max() < 0.02
    assert abs(x.sum()) < 1e-6 * np.abs(x).sum()  # no pressure remains


def test_what_rolls_behind_a_shock():
    """Its level over time, as the mean of many (Crow: the 7/12th power), and duller and duller."""
    wave = _boom(1.5, 150.0, 15.0, gap=0.1)
    many = np.array([wave.rumble(RATE, RATE, 0.0, seed) for seed in range(60)])
    t = np.arange(many.shape[1]) / RATE / 0.1
    for at in (0.1, 0.5, 2.0, 8.0):
        near = np.abs(t - at) < 0.1 * at
        s = at / boom.TURBULENCE
        assert rms_db(many[:, near].ravel()) == pytest.approx(20.0 * math.log10(s / (1.0 + s) ** (19 / 12)), abs=1.0)
    high = sosfiltfilt(butter(4, 500.0, "high", fs=RATE, output="sos"), many, axis=1)
    early, late = (rms_db(high[:, sel].ravel()) - rms_db(many[:, sel].ravel()) for sel in
                   ((t > 0.1) & (t < 0.5), (t > 5.0) & (t < 10.0)))
    assert late < early - 10.0
    assert np.abs(many[:, -10:]).max() < 1e-5


def test_the_same_boom_at_every_rate_and_behind_both_shocks():
    wave = _boom(1.5, 150.0, 15.0, gap=0.1)
    x, middle = wave.samples(RATE, RATE, seed=7)
    fine, there = wave.samples(2 * RATE, RATE, seed=7)
    k = np.arange(-min(middle, there // 2), RATE)
    assert np.abs(fine[there + 2 * k] - x[middle + k]).max() < 1e-6
    assert not np.array_equal(x, wave.samples(RATE, RATE, seed=8)[0])
    rest = x.copy()
    rest[:2 * middle + 1] -= wave.wave(RATE, RATE)[0]
    gap = int(0.1 * RATE)
    assert not rest[:middle - gap // 2].any() and rms_db(rest[middle - gap // 2:middle + gap // 2]) > -30.0
    late = rest[middle + 3 * gap:middle + 10 * gap]
    assert np.corrcoef(late[gap:], late[:-gap])[0, 1] > 0.3  # the noise of the first shock again


@pytest.mark.parametrize("mach, beside, length", [(1.3, 100.0, 15.0), (2.5, 30.0, 5.0)])
def test_the_boom_in_the_mix(make_scene, wav, monkeypatch, mach, beside, length):
    monkeypatch.setattr(boom, "TURBULENCE", 1e9)  # the two shocks alone
    silence = wav("silence.wav", np.full(RATE, 1e-9))
    kw = dict(ref_distance=10.0, boom_length_m=length, boom_gap_s=0.0)
    out = render.render(_shot(make_scene, silence, mach, beside, **kw)).audio[:, 0] / math.sqrt(0.5)
    wave = _boom(mach, beside, length)
    late, at = math.modf((1.0 + beside / C * math.sqrt(mach ** 2 - 1.0) / mach) * RATE)
    x, middle = wave.wave(RATE, RATE, late)
    peak = (mach ** 2 - 1.0) ** 0.125 * (10.0 / beside) ** 0.75
    assert out[int(at) - middle:][:len(x)] == pytest.approx(peak * x, abs=0.03 * peak)
    assert np.abs(out[int(at) + middle + 1:]).max() < 0.001 * peak
    louder = render.render(_shot(make_scene, silence, mach, beside, boom_db=6.0, gain_db=-12.0, doppler=0.0, **kw)).audio[:, 0]
    assert np.allclose(louder / math.sqrt(0.5), out * 10.0 ** (-6.0 / 20.0), atol=1e-6)


def test_the_boom_comes_on_top_of_the_sound(make_scene, sine):
    parts = [render.render(_shot(make_scene, s, **kw)).audio for s, kw in
             ((sine, {"boom_length_m": 10.0}), (sine, {}))]
    assert np.abs(parts[0] - parts[1]).max() > 0.01
    slow = [render.render(_shot(make_scene, sine, 0.9, **kw)).audio for kw in ({"boom_length_m": 10.0}, {})]
    assert np.array_equal(*slow)


def test_only_the_camera_that_the_cone_passes_hears_the_boom(make_scene, wav):
    silence = wav("silence.wav", np.full(RATE, 1e-9))
    n = 4 * FPS + 1
    ears = np.zeros((n, 3))
    ears[31:, 2] = 400.0  # cuts to another camera 1 s into the shot, before the cone of the first
    shot = make_scene([{"sample": silence, "boom_length_m": 10.0, "boom_gap_s": 0.0}], _flight(2.0, 50.0, 1.0, 4.0), frame_end=n - 1,
                      settings=PLAIN, listener=listener_at(ears), cuts=[32])
    out = np.abs(render.render(shot).audio[:, 0])
    want = 1.0 + 400.0 / (2.0 * C) + 50.0 / C * math.sqrt(3.0) / 2.0
    assert out.argmax() / RATE == pytest.approx(want, abs=0.02)
    assert out[:int((want - 0.05) * RATE)].max() < 1e-6


@pytest.mark.parametrize("place, rolls_on", [(-20.0, True), (300.0, False)])
def test_what_rolls_after_a_cut(make_scene, wav, place, rolls_on):
    """Cuts 0.1 s after the cone: a camera that it has passed too hears the rest, one ahead of it nothing yet."""
    silence = wav("silence.wav", np.full(RATE, 1e-9))
    n = 4 * FPS + 1
    cut = math.ceil((1.0 + 50.0 / C * math.sqrt(3.0) / 2.0 + 0.1) * FPS)
    ears = np.zeros((n, 3))
    ears[cut:, 2] = place
    shot = make_scene([{"sample": silence, "boom_length_m": 10.0, "boom_gap_s": 0.1}], _flight(2.0, 50.0, 1.0, 4.0),
                      frame_end=n - 1, settings=PLAIN, listener=listener_at(ears), cuts=[cut + 1])
    out = render.render(shot).audio[:, 0]
    after = int((cut / FPS + 0.02) * RATE)
    rest = np.abs(out[after:after + RATE // 5]).max()
    assert rest > 1e-3 if rolls_on else rest < 1e-6


def test_a_part_of_the_shot_has_the_same_boom(make_scene, wav):
    silence = wav("silence.wav", np.full(RATE, 1e-9))
    shot = _shot(make_scene, silence, 1.5, 100.0, boom_length_m=15.0, boom_gap_s=0.12)
    full = render.render(shot).audio
    part = render.render(shot, (45, 70)).audio  # begins behind the second shock
    assert np.abs(part).max() > 1e-3
    assert np.abs(part - full[44 * RATE // FPS:][:len(part)]).max() < 1e-6
    assert np.array_equal(render.render(shot).audio, full)


# --- report and bake ---------------------------------------------------------------------------------------------

def test_report_and_advice(make_scene, sine, tmp_path):
    def told(**source):
        shot = _shot(make_scene, sine, 1.5, 100.0, **source)
        result = render.render(shot)
        return result, " ".join(report.build_report(shot, result, tmp_path / "m.wav", {})["hints"])

    result, hints = told()
    entry, = result.sources
    cone, = entry["cones"]
    passes = 1.0 + 100.0 / C * math.sqrt(1.25) / 1.5
    assert entry["mach_max"] == pytest.approx(1.5, abs=1e-3)
    assert (cone["frame"], cone["mach"], cone["beside_m"]) == pytest.approx((1.0 + passes * FPS, 1.5, 100.0), abs=0.02)
    assert "boom_pa" not in cone and "boom_length_m" in hints and not result.warnings
    result, hints = told(boom_length_m=15.0)
    assert result.sources[0]["cones"][0]["boom_pa"] > 100.0 and "boom_length_m" not in hints
    physical = pytest.approx(1e3 * _boom(1.5, 100.0, 15.0).duration_s, abs=0.02)
    assert (result.sources[0]["cones"][0]["boom_ms"], result.sources[0]["cones"][0]["boom_physical_ms"]) == (120.0, physical)
    assert "they would be 29 ms apart" in hints and "boom_gap_s=0" in hints
    result, hints = told(boom_length_m=15.0, boom_gap_s=0.0)
    assert result.sources[0]["cones"][0]["boom_ms"] == physical and "boom_gap_s" not in hints
    assert "boom_gap_s" not in told(boom_length_m=0.03)[1]  # a bullet cracks once


def test_a_source_that_outruns_the_shot_is_explained(make_scene, sine):
    result = render.render(_shot(make_scene, sine, 2.0, 500.0, passes=1.0, seconds=2.0))
    assert result.sources[0]["cones"] == [] and np.abs(result.audio).max() == 0.0
    assert any("faster than sound" in w for w in result.warnings)


def test_places_heard_in_the_bake(make_scene, sine):
    """The place whose sound arrives last, as the engine finds it; before the cone the one it comes from."""
    mach, beside = 1.8, 60.0
    pos = _flight(mach, beside, 1.0, 4.0)
    slow = _flight(0.5, beside, 1.0, 4.0)
    both, times = np.concatenate([pos, slow], axis=1), np.arange(len(pos)) / FPS
    fast = heard.overtaking(times, both, C)
    assert list(fast) == [True, False]
    cone = 1.0 + beside / C * math.sqrt(mach ** 2 - 1.0) / mach
    for k in range(40, len(times)):
        places, velocities = heard.retarded_positions(times[:k + 1], both[:k + 1], np.zeros(3), C, fast)
        e = _emitted(times[k:k + 1], mach, beside, 1.0)[1][0]
        if times[k] > cone:
            assert places[0] == pytest.approx([0.0, beside, mach * C * (e - 1.0)], abs=0.02)
        assert velocities[0] == pytest.approx([0.0, 0.0, mach * C])
        alone = heard.retarded_positions(times[:k + 1], both[:k + 1], np.zeros(3), C)
        assert np.array_equal(places[1], alone[0][1]) and np.array_equal(velocities[1], alone[1][1])
    k = int(cone * FPS)  # the last sample before the cone
    place = heard.retarded_positions(times[:k + 1], both[:k + 1], np.zeros(3), C, fast)[0][0]
    assert place[2] == pytest.approx(-beside / math.sqrt(mach ** 2 - 1.0), abs=mach * C / FPS)
