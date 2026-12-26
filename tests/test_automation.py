"""Animated volume and pitch (FR-10): known answers for beds, near and far sources."""

import numpy as np
import pytest

from soundstage.engine import emission, render, signals
from soundstage.engine.scene import load_scene

from conftest import RATE, frequency, onset, rms_db

PLAIN = {"panner": "amplitude", "air_absorption": 0.0, "cull_db": None, "detail_voices": None}
FAR = {**PLAIN, "detail_voices": 32}  # with the tiers set to far
KINDS = pytest.mark.parametrize("spatial, settings", [(True, PLAIN), (True, FAR), (False, PLAIN)], ids=["near", "far", "bed"])
N = 121  # baked samples of frames 1..120 (4 s at 30 fps)


def column(values):
    return np.asarray(values, dtype=np.float64)[:, None]


@pytest.fixture
def animated(make_scene, tiers):
    """The output of one source 1 m away (or of a bed) with animated volume and pitch, and its delay in samples."""
    tiers(lambda i, c: False)

    def make(entry, gain=None, pitch=None, spatial=True, settings=PLAIN, **kw):
        scene = make_scene([{**entry, "spatial": spatial, "automation": 0}], [[0, 1, 0]], frame_end=120, settings=settings,
                           gains=None if gain is None else column(gain), pitches=None if pitch is None else column(pitch), **kw)
        return render.render(scene).audio[:, 0], RATE / 343 if spatial else 0.0

    return make


@KINDS
def test_volume_follows_its_curve(animated, sine, spatial, settings):
    gain = np.interp(np.arange(N), [0, 30, 60, 90], [1.0, 1.0, 0.1, 0.5])
    out, late = animated({"sample": sine}, gain, spatial=spatial, settings=settings)
    for f in (15, 45, 58, 75, 100):
        a = round(f * 1600 + late)
        assert rms_db(out[a - 480: a + 480]) == pytest.approx(
            rms_db([0.5 / np.sqrt(2)]) - 3.01 + 20 * np.log10(np.interp(f, np.arange(N), gain)), abs=0.15)


@KINDS
def test_pitch_follows_its_curve(animated, sine, spatial, settings):
    pitch = np.interp(np.arange(N), [0, 30, 90], [1.0, 1.0, 2.0])
    out, late = animated({"sample": sine}, None, pitch, spatial, settings)
    for f in (15, 45, 60, 75, 100):
        a = round(f * 1600 + late)
        assert frequency(out[a - 960: a + 960]) == pytest.approx(1000 * np.interp(f, np.arange(N), pitch), rel=3e-3)
        assert rms_db(out[a - 480: a + 480]) == pytest.approx(rms_db([0.5 / np.sqrt(2)]) - 3.01, abs=0.1)


@KINDS
@pytest.mark.parametrize("speed", [0.7, 1.6])
def test_a_constant_curve_equals_the_setting(animated, wav, spatial, settings, speed):
    # the file is read at that speed instead of being resampled beforehand
    noise = np.random.default_rng(2).standard_normal(RATE)
    spectrum = np.fft.rfft(noise)
    spectrum[12000:] = 0.0  # up to 12 kHz: the two low-passes differ above 20 kHz
    sample = wav("n.wav", 0.2 * np.fft.irfft(spectrum))
    entry = {"sample": sample, "mode": "once", "frame": [10, 80]}
    read, _ = animated(entry, None, np.full(N, speed), spatial, settings)
    made, _ = animated({**entry, "pitch": speed}, np.ones(N), None, spatial, settings)
    assert 10 * np.log10(np.sum((read - made) ** 2) / np.sum(made ** 2)) < -45.0


@KINDS
def test_ultrasound_does_not_fold_back(animated, wav, spatial, settings):
    # 30 kHz, by an animated pitch, by the pitch of the source, or in the file
    high = wav("high.wav", 0.5 * np.sin(2 * np.pi * 15000 * np.arange(RATE) / RATE))
    higher = wav("higher.wav", 0.5 * np.sin(2 * np.pi * 30000 * np.arange(2 * RATE) / (2 * RATE)), 2 * RATE)
    for entry, pitch in (({"sample": high}, 2.0), ({"sample": high, "pitch": 2.0}, None), ({"sample": higher}, None)):
        out, _ = animated(entry, np.ones(N), None if pitch is None else np.full(N, pitch), spatial, settings)
        assert rms_db(out[RATE:]) < -90.0


def test_the_end_of_a_one_shot_moves_with_its_pitch(make_scene, sine):
    # 2 s of material from frame 1: 1 s at normal speed, the other half at half speed takes 2 s (less half
    # the frame in which the pitch changes)
    pitch = np.where(np.arange(N) <= 30, 1.0, 0.5)
    scene = make_scene([{"sample": sine, "mode": "once", "frame": 1, "spatial": False, "automation": 0}], frame_end=120,
                       settings=PLAIN, pitches=column(pitch))
    played, = emission.sounding(scene, scene.sources[0])
    assert (played.start, played.end) == (0.0, pytest.approx(3.0 - 0.5 / 30, abs=1e-6))
    out = np.abs(render.render(scene).audio[:, 0])
    assert len(out) - onset(out[::-1], 1e-3) == pytest.approx(played.end * RATE, abs=50)


def test_automation_is_its_own_inverse():
    times = np.arange(20) / 10
    auto = emission.Automation(times, None, 1.0 + 0.5 * np.sin(np.arange(20)))
    for t in (-0.5, 0.0, 0.7, 1.2, 1.9, 3.0):
        assert auto.time_of(float(auto.position(t))) == pytest.approx(t, abs=2e-3)
    fine = np.linspace(-0.5, 2.5, 30001)
    speed = np.gradient(auto.position(fine), fine)
    assert np.abs(speed - auto.pitch_at(fine))[1:-1].max() < 1e-3


@pytest.mark.parametrize("mode, frame, end_frame", [("loop", None, None), ("loop", 20, 90), ("once", [10, 40], None)])
def test_energy_and_extent_match_the_window(make_scene, wav, mode, frame, end_frame):
    spectrum = np.fft.rfft(np.random.default_rng(1).standard_normal(RATE))
    spectrum[12000:] = 0.0  # nothing that a pitch of 1.5 lifts out of the band
    noise = wav("n.wav", 0.3 * np.fft.irfft(spectrum))
    pitch, gain = 1.0 + 0.5 * np.sin(np.arange(N) / 9), 1.0 + 0.4 * np.cos(np.arange(N) / 13)
    scene = make_scene([{"sample": noise, "mode": mode, "frame": frame, "end_frame": end_frame, "fade_in": 0.0, "fade_out": 0.0,
                         "spatial": False, "automation": 0}], frame_end=120, gains=column(gain), pitches=column(pitch))
    src = scene.sources[0]
    p, auto = src.params, emission.automation(scene, src)
    frames = frame if isinstance(frame, list) else [frame]
    starts = None if frame is None else [int(scene.seconds(f) * RATE) for f in frames]
    item = signals.clip(signals.load_sample(noise, RATE), p, RATE)
    end = None if end_frame is None else int(scene.seconds(end_frame) * RATE)
    dry = signals.DryGenerator([item] * len(frames), p, RATE, starts, end, src.id, automation=auto)
    a = np.arange(0, 4 * RATE, 960)
    w = dry.window(0, 4 * RATE)
    exact = np.array([np.sum(w[i: i + 960] ** 2) for i in a])
    inside = exact > 0.5 * np.median(exact[exact > 0])
    assert np.abs(dry.energy(a, a + 960)[inside] / exact[inside] - 1).max() < 0.25
    assert dry.energy(a, a + 960).sum() == pytest.approx(exact.sum(), rel=0.02)
    if mode == "once":
        first, last = dry.extent()
        assert not dry.window(first - 4000, first).any() and not dry.window(last, last + 4000).any()
        assert np.abs(dry.window(first, first + 400)).max() > 0 and np.abs(dry.window(last - 400, last)).max() > 0


def test_culling_follows_the_volume(make_scene, wav):
    noise = wav("n.wav", 0.3 * np.random.default_rng(1).standard_normal(RATE))
    gains = np.stack([np.ones(361), np.where(np.arange(361) < 181, 1.0, 1e-4)], axis=1)
    scene = make_scene([{"sample": noise, "automation": 0}, {"sample": noise, "automation": 1}], [[0, 5, 0], [3, 5, 0]],
                       frame_end=360, settings={**PLAIN, "cull_db": -40.0}, gains=gains)
    result = render.render(scene)
    whole = render.render(load_scene(scene.path, {"cull_db": None}))
    steady, faded = result.sources
    assert steady["culled_s"] == 0.0 and 3.0 < faded["culled_s"] <= 6.5
    assert 10 * np.log10(np.sum((result.audio - whole.audio) ** 2) / np.sum(whole.audio ** 2)) < -40.0


def test_curves_of_one_give_the_same_render(make_scene, sine):
    plain = render.render(make_scene([{"sample": sine}], [[0, 5, 0]])).audio
    ones = render.render(make_scene([{"sample": sine, "automation": 0}], [[0, 5, 0]], gains=np.ones((61, 1)))).audio
    assert np.array_equal(plain, ones)
