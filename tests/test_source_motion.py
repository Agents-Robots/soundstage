"""Level of moving sources (FR-57): known answers, near and far, reverb send, culling, switches."""

import numpy as np
import pytest

from soundstage.engine import farfield, render
from soundstage.levels import motion_gains

from conftest import RATE, listener_at, rms_db

C = 343.0
PLAIN = {"panner": "amplitude", "air_absorption": 0.0, "cull_db": None}


def _line(mach, *, start=600.0, beside=5.0, seconds=8):
    """Positions of a source that flies along y past the origin, ``beside`` metres from it."""
    frames = np.arange(1, 30 * seconds + 2, dtype=float)
    y = start - mach * C * (frames - 1) / 30
    return np.stack([np.full_like(y, beside), y, np.zeros_like(y)], axis=1)


def _render(make_scene, sample, pos, source=None, *, seconds=8, settings=None, **kw):
    scene = make_scene([{"sample": sample, **(source or {})}], pos[:, None, :] if pos.ndim == 2 else pos,
                       frame_end=30 * seconds, settings={**PLAIN, **(settings or {})}, **kw)
    return render.render(scene, stems=True)


def _levels(result, times, stem=None):
    x = (result.audio if stem is None else result.stems[stem]).sum(axis=1)
    return np.array([rms_db(x[int((t - 0.05) * RATE): int((t + 0.05) * RATE)]) for t in times])


def _change(make_scene, sample, pos, times, source=None, *, settings=None, stem=None, **kw):
    """Level with the motion's effect minus the level without it (dB)."""
    on, off = (_render(make_scene, sample, pos, source, settings={**(settings or {}), "doppler_level": x}, **kw)
               for x in (1.0, 0.0))
    return _levels(on, times, stem) - _levels(off, times, stem)


def test_motion_gains_known_answers():
    toward = np.array([0.0, 0.5, -0.5, 0.75, 0.9])
    direct, send = motion_gains(toward, np.abs(toward), 1.0)
    assert direct == pytest.approx([1.0, 4.0, 1 / 2.25, 16.0, 16.0])  # above Mach 0.75: as at 0.75
    assert send[1] == send[2] == pytest.approx(4 / 3)
    half, _ = motion_gains(toward, np.abs(toward), 0.5)
    assert half ** 2 == pytest.approx(direct)


def test_at_the_cone_a_source_faster_than_sound_gains_12_db():
    direct, _ = motion_gains(np.array([1.0, 1.0, 1.0, 1.4, 0.4, 2.0]), np.array([1.0, 1.125, 1.5, 1.5, 1.5, 2.0]), 1.0)
    assert direct == pytest.approx([16.0, 1.0 / 0.375 ** 2, 4.0, 4.0, 1.0 / 0.36, 1.0])


@pytest.mark.parametrize("mach", [0.1, 0.5])
def test_the_send_is_the_power_radiated_in_all_directions(mach):
    # energy through a sphere around the place of emission, per time of emission: the squared pressure
    # times the received duration, 1 - M cos, averaged over all directions
    cos = (np.arange(200000) + 0.5) / 100000 - 1
    direct, send = motion_gains(mach * cos, np.array([mach]), 1.0)
    assert send[0] ** 2 == pytest.approx(np.mean(direct ** 2 * (1 - mach * cos)), rel=1e-6)


@pytest.mark.parametrize("far", [False, True])
@pytest.mark.parametrize("mach", [30 / C, 0.5])
def test_level_ahead_and_behind(make_scene, sine, monkeypatch, mach, far):
    if far:
        monkeypatch.setattr(farfield, "assign_tiers",
                            lambda e, groups, spatial, spans, n, detail: np.zeros((len(spatial), n), dtype=bool))
    start = 3.0 * mach * C  # passes 3 s after the first frame
    change = _change(make_scene, sine, _line(mach, start=start), [2.0, 7.0])
    assert change == pytest.approx([-40 * np.log10(1 - mach), -40 * np.log10(1 + mach)], abs=0.1)


def test_at_the_side_the_level_is_that_of_a_source_at_rest(make_scene, sine):
    mach, beside = 0.5, 200.0
    pos = _line(mach, start=0.5 * C * 3.0, beside=beside, seconds=6)
    heard = 3.0 + beside / C  # emitted where the motion is across the line to the listener
    assert _change(make_scene, sine, pos, [heard], seconds=6) == pytest.approx([0.0], abs=0.15)


def test_a_moving_camera_changes_no_level(make_scene, sine):
    pos = np.zeros((241, 1, 3))
    change = _change(make_scene, sine, pos, [1.5, 7.0], listener=listener_at(_line(0.3, start=300.0)))
    assert change == pytest.approx([0.0, 0.0], abs=1e-6)


@pytest.mark.parametrize("source, settings, share", [({"doppler": 0.0}, {}, 0.0), ({"doppler": 0.5}, {}, 0.5),
                                                     ({}, {"doppler_factor": 2.0}, 1.0)])
def test_level_follows_a_reduced_but_not_an_exaggerated_doppler(make_scene, sine, source, settings, share):
    change = _change(make_scene, sine, _line(0.3, start=0.9 * C), [1.5], source, settings=settings)
    assert change == pytest.approx([-40 * share * np.log10(0.7)], abs=0.1)


def test_the_reverb_stays_nearly_steady(make_scene, sine):
    # the room gets the power radiated in all directions, not the part that goes to the listener
    change = _change(make_scene, sine, _line(0.5, start=1.5 * C), [2.5], settings={"reverb": "livingroom"},
                     stem="reverb")
    assert change == pytest.approx([-20 * np.log10(1 - 0.25)], abs=0.2)


def test_a_teleport_is_no_motion(make_scene, sine):
    frames = np.arange(1, 242, dtype=float)
    pos = np.where(frames[:, None] < 90, [[0.0, 40.0, 0.0]], [[0.0, 20.0, 0.0]])
    on, off = (_render(make_scene, sine, pos, settings={"doppler_level": x}).audio for x in (1.0, 0.0))
    assert np.array_equal(on, off)


def test_a_sudden_stop_does_not_click(make_scene, wav):
    from scipy.signal import butter, sosfiltfilt

    low = wav("low.wav", 0.5 * np.sin(2 * np.pi * 100 * np.arange(RATE * 2) / RATE))
    frames = 1 + np.arange(150 * 4 + 1) / 4
    y = 10.0 + 50.0 * np.clip(3.0 - (frames - 1) / 30, 0.0, None)  # 50 m/s, then at rest 10 m away
    pos = np.stack([np.zeros_like(y), y, np.zeros_like(y)], axis=1)
    out = _render(make_scene, low, pos, seconds=5, substeps=4).audio[:, 0]
    high = sosfiltfilt(butter(8, 800, "high", fs=RATE, output="sos"), out)
    stop = int((3.0 + 10.0 / C) * RATE)
    assert np.abs(high[stop - 2400: stop + 2400]).max() < 1e-3 * np.abs(out[stop:]).max()


def test_culling_counts_the_level_of_motion(make_scene, wav):
    # 21 dB louder ahead of a source at Mach 0.7: a bound without it would leave the source out
    noise = wav("noise.wav", 0.3 * np.random.default_rng(3).standard_normal(RATE * 3))
    sources = [{"sample": noise}, {"sample": noise, "gain_db": -55.0}]
    pos = np.zeros((241, 2, 3))
    pos[:, 0] = [0.0, 5.0, 0.0]
    pos[:, 1] = _line(0.7, start=0.7 * C * 6.0)
    full, culled = (render.render(make_scene(sources, pos, frame_end=240, settings={**PLAIN, "cull_db": x})).audio
                    for x in (None, -60.0))
    assert rms_db(culled - full) < rms_db(full) - 60.0


def test_the_report_has_the_range(make_scene, sine):
    st = _render(make_scene, sine, _line(0.5, start=1.5 * C)).sources[0]
    lo, hi = st["motion_db"]
    assert lo == pytest.approx(-40 * np.log10(1.5), abs=0.05) and hi == pytest.approx(-40 * np.log10(0.5), abs=0.05)
