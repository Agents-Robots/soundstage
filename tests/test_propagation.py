"""Delay, Doppler, ITD, rate clamp, pre-roll and chunking (Phase 2 known answers)."""

import numpy as np
import pytest
from scipy.signal import correlate, resample_poly

from soundstage.engine import output, propagation, render

from conftest import RATE, frequency, listener_at, peak_index, rms_db

PLAIN = {"panner": "amplitude", "air_absorption": 0.0}
C, V = 343.0, 34.3


def _flyby(make_scene, sample, *, moving="source", settings=None):
    """Source (or camera) moving along x at 34.3 m/s, passing 3 m from the other at t = 6.4 s."""
    frames = np.arange(1, 392, dtype=float)
    x = -220.0 + V * (frames - 1) / 30
    line = np.stack([x, np.zeros_like(x), np.zeros_like(x)], axis=1)
    s = {**PLAIN, **(settings or {})}
    if moving == "source":
        return make_scene([{"sample": sample}], (line + [0, 3, 0])[:, None, :], frame_end=390, settings=s)
    return make_scene([{"sample": sample}], [[0, 3, 0]], frame_end=390, settings=s, listener=listener_at(line))


def _approach_recede(out):
    mono = out.sum(axis=1)
    return frequency(mono[int(2.0 * RATE): int(2.5 * RATE)]), frequency(mono[int(11.5 * RATE): int(12.0 * RATE)])


def test_moving_source_doppler(make_scene, sine):
    up, down = _approach_recede(render.render(_flyby(make_scene, sine)).audio)
    assert up == pytest.approx(1000 * C / (C - V), rel=0.005)  # 1111 Hz
    assert down == pytest.approx(1000 * C / (C + V), rel=0.005)  # 909 Hz


def test_moving_camera_doppler(make_scene, sine):
    up, down = _approach_recede(render.render(_flyby(make_scene, sine, moving="camera")).audio)
    assert up == pytest.approx(1000 * (C + V) / C, rel=0.005)  # 1100 Hz
    assert down == pytest.approx(1000 * (C - V) / C, rel=0.005)  # 900 Hz


@pytest.mark.parametrize("k", [0.0, 2.0])
def test_doppler_factor_scales_the_shift(make_scene, sine, k):
    up, down = _approach_recede(render.render(_flyby(make_scene, sine, settings={"doppler_factor": k})).audio)
    assert up == pytest.approx(1000 * (1 + k * V / (C - V)), rel=0.005)
    assert down == pytest.approx(1000 * (1 - k * V / (C + V)), rel=0.005)


def test_source_at_343_m_is_heard_one_second_late(make_scene, click):
    scene = make_scene([{"sample": click, "mode": "once", "frame": 10}], [[0, 343, 0]], frame_end=90, settings=PLAIN)
    assert abs(peak_index(render.render(scene).audio) - (9 * 1600 + RATE)) <= 1


@pytest.mark.parametrize("settings, late", [({"air_temperature_c": -20.0}, 343 / 318.74), ({"air_temperature_c": 40.0}, 343 / 354.51),
                                            ({"air_temperature_c": 40.0, "speed_of_sound": 343.0}, 1.0)])
def test_cold_air_carries_the_sound_more_slowly(make_scene, click, settings, late):
    scene = make_scene([{"sample": click, "mode": "once", "frame": 10}], [[0, 343, 0]], frame_end=90, settings={**PLAIN, **settings})
    assert abs(peak_index(render.render(scene).audio) - (9 * 1600 + late * RATE)) <= 2


def test_sync_to_picture_puts_the_onset_on_its_frame(make_scene, click):
    scene = make_scene([{"sample": click, "mode": "once", "frame": [10, 40], "sync_to_picture": True}],
                       [[0, 343, 0]], frame_end=90, settings=PLAIN)
    out = render.render(scene).audio
    assert peak_index(out[: 30 * 1600]) == 9 * 1600 and peak_index(out[30 * 1600:]) + 30 * 1600 == 39 * 1600


@pytest.mark.parametrize("itd_scale", [1.0, 0.5])
def test_itd_at_90_degrees(make_scene, wav, itd_scale):
    noise = wav("noise.wav", np.random.default_rng(3).standard_normal(RATE // 4) * 0.3)
    s = {"panner": "hybrid", "head_shadow": 0.0, "itd_scale": itd_scale, "air_absorption": 0.0, "rear_gain_db": 0.0}
    out = render.render(make_scene([{"sample": noise, "mode": "once", "frame": 5}], [[100, 0, 0]], settings=s)).audio
    left, right = (resample_poly(out[:, i], 4, 1) for i in (0, 1))
    lag = np.argmax(correlate(left, right, mode="full")) - (len(right) - 1)  # left lags right
    assert lag == pytest.approx(0.656e-3 * itd_scale * 4 * RATE, abs=1.0)


def test_approach_near_the_speed_of_sound_is_clamped_and_reported(make_scene, sine):
    frames = np.arange(1, 62, dtype=float)
    pos = np.stack([np.zeros_like(frames), 300 - 330 * (frames - 1) / 30, np.zeros_like(frames)], axis=1)
    result = render.render(make_scene([{"sample": sine}], pos[:, None, :], settings=PLAIN))
    assert np.isfinite(result.audio).all()
    assert result.sources[0]["rate"][1] == pytest.approx(4.0)
    assert any("playback rate clamped" in w for w in result.warnings)


def _pass(make_scene, click, mach, *, trigger_s, source=None, settings=None):
    """A click on a source that flies along y past the listener (5 m beside the line), 800 m before it at
    the first frame; ``trigger_s`` after that."""
    frames = np.arange(1, 302, dtype=float)
    y = 800.0 - mach * C * (frames - 1) / 30
    pos = np.stack([np.full_like(y, 5.0), y, np.zeros_like(y)], axis=1)[:, None, :]
    entry = {"sample": click, "mode": "once", "frame": 1 + 30 * trigger_s, **(source or {})}
    out = render.render(make_scene([entry], pos, frame_end=300, settings={**PLAIN, "cull_db": None, **(settings or {})}))
    return out, np.hypot(5.0, 800.0 - mach * C * trigger_s) / C


@pytest.mark.parametrize("mach", [0.8, 0.9, 0.95])
def test_sounds_after_a_pass_near_the_speed_of_sound_are_on_time(make_scene, click, mach):
    trigger_s = 800 / (mach * C) + 1.0
    out, travel = _pass(make_scene, click, mach, trigger_s=trigger_s)
    assert peak_index(out.audio) / RATE == pytest.approx(trigger_s + travel, abs=1e-4)
    assert any("playback rate clamped" in w for w in out.warnings)
    lo, hi = out.sources[0]["rate"]
    assert lo >= propagation.RATE_MIN and hi == propagation.RATE_MAX


def test_the_rate_limit_is_never_late_and_never_before_the_emission(make_scene, click):
    out, travel = _pass(make_scene, click, 0.95, trigger_s=1.0)
    assert 1.0 < peak_index(out.audio) / RATE < 1.0 + travel


def test_within_rates_is_the_largest_delay_within_the_limits():
    dt = 0.01
    rng = np.random.default_rng(5)
    delay = np.abs(np.cumsum(rng.normal(0, 2.5 * dt, 300))) + rng.uniform(0, 0.05, 300)
    t = np.arange(300) * dt
    lag = t[None, :] - t[:, None]  # sample i seen from sample j: later samples limit the fall, earlier the rise
    cone = np.where(lag >= 0, (propagation.RATE_MAX - 1) * lag, -(1 - propagation.RATE_MIN) * lag)
    reference = (delay[None, :] + cone).min(axis=1)
    limited = propagation.within_rates(delay, dt)
    assert np.allclose(limited, reference, atol=1e-12)
    assert (limited <= delay + 1e-12).all() and (limited >= -1e-12).all()
    slope = np.diff(limited) / dt
    assert slope.min() >= 1 - propagation.RATE_MAX - 1e-9 and slope.max() <= 1 - propagation.RATE_MIN + 1e-9


@pytest.mark.parametrize("mach", [0.3, 0.6, 0.7])
@pytest.mark.parametrize("doppler", [0.0, 0.5])
def test_reduced_doppler_keeps_the_arrival_of_a_fast_source(make_scene, click, mach, doppler):
    out, travel = _pass(make_scene, click, mach, trigger_s=1.0, source={"doppler": doppler})
    assert peak_index(out.audio) / RATE == pytest.approx(1.0 + travel, abs=1e-4)


@pytest.mark.parametrize("mach", [0.3, 0.7])
def test_sync_to_picture_of_a_moving_source(make_scene, click, mach):
    out, _ = _pass(make_scene, click, mach, trigger_s=1.0, source={"sync_to_picture": True})
    assert peak_index(out.audio) == RATE


def test_a_moving_camera_hears_a_reduced_doppler_shot_on_time(make_scene, click):
    frames = np.arange(1, 302, dtype=float)
    y = 0.6 * C * (frames - 1) / 30  # the camera flies at the source, which stands 800 m ahead
    camera = listener_at(np.stack([np.zeros_like(y), y, np.zeros_like(y)], axis=1))
    entry = {"sample": click, "mode": "once", "frame": 31, "doppler": 0.5}
    out = render.render(make_scene([entry], [[0, 800, 0]], frame_end=300, listener=camera, settings=PLAIN))
    assert peak_index(out.audio) / RATE == pytest.approx(1.0 + (800 - 0.6 * C) / (1.6 * C), abs=1e-4)


def test_loop_running_before_the_shot_is_heard_from_the_first_sample(make_scene, sine):
    out = render.render(make_scene([{"sample": sine}], [[0, 343, 0]], frame_end=90, settings=PLAIN)).audio
    assert rms_db(out[: RATE // 10]) == pytest.approx(rms_db(out[RATE: RATE + RATE // 10]), abs=0.2)


@pytest.mark.parametrize("v, pad", [(150.0, 1.8), (-150.0, 0.7), (330.0, 4.0)])
def test_padding_advice_covers_the_travel_time_of_a_moving_source(make_scene, sine, v, pad):
    """343 m away at the first baked sample, approaching at ``v``: heard then is what was emitted
    343 / (343 - v) s before (1.78 s at 150 m/s, 0.70 s when receding; near-sonic: rate clamped at 4)."""
    frames = np.arange(1, 62, dtype=float)
    pos = np.stack([np.zeros_like(frames), 343 - v * (frames - 1) / 30, np.zeros_like(frames)], axis=1)
    result = render.render(make_scene([{"sample": sine}], pos[:, None, :], settings=PLAIN))
    warning = next(w for w in result.warnings if "before the baked range" in w)
    assert f"pad_seconds={pad:g} " in warning


def test_threads_do_not_change_the_output_and_chunks_only_round(make_scene, sine, monkeypatch):
    scene = _flyby(make_scene, sine, settings={"panner": "hybrid", "air_absorption": 1.0})
    reference = render.render(scene, workers=1).audio
    assert np.array_equal(render.render(scene, workers=8).audio, reference)  # bit-identical (NFR-2)
    monkeypatch.setattr(output, "CHUNK_BLOCKS", 377)  # other window alignment: float rounding only
    assert np.abs(render.render(scene, workers=4).audio - reference).max() < 1e-12


def test_report_has_delay_and_rate(make_scene, sine):
    st = render.render(_flyby(make_scene, sine)).sources[0]
    assert st["rate"][0] == pytest.approx(C / (C + V), abs=0.01) and st["rate"][1] == pytest.approx(C / (C - V), abs=0.01)
    assert st["delay_ms"][0] == pytest.approx(3 / C * 1000, abs=1.0)
