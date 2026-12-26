"""Render and output with synthetic scenes (no Blender)."""

import time

import numpy as np
import pytest
import soundfile as sf

from soundstage.blender import schema
from soundstage.engine import mix, output, render, source
from soundstage.engine.report import metrics
from soundstage.engine.scene import load_scene

from conftest import RATE, listener_at, peak_index, rms_db

PLAIN = {"panner": "amplitude", "air_absorption": 0.0}  # distance gain and pan only


def test_level_drops_6db_at_twice_the_reference_distance(make_scene, sine):
    near = make_scene([{"sample": sine, "ref_distance": 5}], [[0, 5, 0]], settings=PLAIN)
    far = make_scene([{"sample": sine, "ref_distance": 5}], [[0, 10, 0]], settings=PLAIN)
    a, b = render.render(near).audio, render.render(far).audio
    assert rms_db(b) - rms_db(a) == pytest.approx(-6.02, abs=0.1)


def test_source_in_front_is_centred_at_minus_3db(make_scene, sine):
    out = render.render(make_scene([{"sample": sine, "loop_phase": 0.0}], [[0, 1, 0]], settings=PLAIN)).audio
    assert np.allclose(out[:, 0], out[:, 1])
    assert rms_db(out[:, 0]) == pytest.approx(rms_db(0.5 * np.sin(np.linspace(0, 2000 * np.pi, 96000))) - 3.01, abs=0.05)


def test_source_on_the_right_is_louder_right(make_scene, sine):
    out = render.render(make_scene([{"sample": sine}], [[10, 1, 0]], settings=PLAIN)).audio
    assert rms_db(out[:, 1]) - rms_db(out[:, 0]) > 20
    # hybrid (default): the pan's level difference is limited to 12 dB, the head shadow adds to it
    out = render.render(make_scene([{"sample": sine}], [[10, 1, 0]])).audio
    assert 12 < rms_db(out[:, 1]) - rms_db(out[:, 0]) < 20


def test_one_shot_onset_and_output_length(make_scene, click):
    scene = make_scene([{"sample": click, "mode": "once", "frame": 120, "sync_to_picture": True}], [[0, 1, 0]],
                       frame_end=240, settings=PLAIN)
    result = render.render(scene)
    assert len(result.audio) == 240 * 1600
    assert peak_index(result.audio) == 190400  # band-limited reads ring symmetrically around the click


def test_moving_source_pans_left_to_right(make_scene, sine):
    n = 61  # baked frames 1..61
    x = np.linspace(-50, 50, n)
    pos = np.stack([x, np.full(n, 10.0), np.zeros(n)], axis=1)[:, None, :]
    out = render.render(make_scene([{"sample": sine}], pos)).audio
    first, last = out[: RATE // 4], out[-RATE // 4:]
    assert rms_db(first[:, 0]) > rms_db(first[:, 1]) + 10
    assert rms_db(last[:, 1]) > rms_db(last[:, 0]) + 10


def test_bed_ignores_position_and_keeps_stereo(make_scene, wav):
    path = wav("bed.wav", np.stack([np.full(RATE, 0.5), np.zeros(RATE)], axis=1))
    out = render.render(make_scene([{"sample": path, "spatial": False}])).audio
    assert np.allclose(out[:, 0], 0.5, atol=1e-3) and np.allclose(out[:, 1], 0.0)


def test_frame_subrange_starts_at_its_first_frame(make_scene, click):
    scene = make_scene([{"sample": click, "mode": "once", "frame": 50, "sync_to_picture": True}], [[0, 1, 0]],
                       settings=PLAIN)
    result = render.render(scene, frames=(41, 60))
    assert len(result.audio) == 20 * 1600
    assert peak_index(result.audio) == 9 * 1600


def test_solo_and_mute(make_scene, sine, click):
    scene = make_scene([{"sample": sine, "group": "engines"}, {"sample": click, "mode": "once", "frame": 1}],
                       [[[0, 1, 0], [0, 1, 0]]])
    assert [s["id"] for s in render.render(scene, solo=["group:engines"]).sources] == ["source:0"]
    assert [s["id"] for s in render.render(scene, mute=["source:0"]).sources] == ["source:1"]


def test_render_is_deterministic(make_scene, sine, tmp_path):
    scene = make_scene([{"sample": sine}], [[3, 4, 0]])
    a = mix.write_wav(tmp_path / "a.wav", render.render(scene).audio, RATE)
    time.sleep(1.1)  # files written in different seconds: no timestamp in the output (WAV PEAK chunk)
    b = mix.write_wav(tmp_path / "b.wav", render.render(scene).audio, RATE)
    assert a.read_bytes() == b.read_bytes()


def test_pcm24_output(make_scene, sine, tmp_path):
    path = mix.write_wav(tmp_path / "p.wav", render.render(make_scene([{"sample": sine}], [[0, 1, 0]])).audio,
                         RATE, pcm24=True)
    assert sf.info(path).subtype == "PCM_24"


def test_unimplemented_parameters_are_warned(make_scene, sine, monkeypatch):
    monkeypatch.setattr(schema, "IMPLEMENTED_LATER", schema.IMPLEMENTED_LATER - {"gain_prop"})
    result = render.render(make_scene([{"sample": sine, "gain_prop": "rpm"}], [[0, 1, 0]]))
    assert any("'gain_prop' is not implemented" in w for w in result.warnings)


def test_metrics_of_a_full_scale_sine():
    t = np.arange(RATE * 2) / RATE
    x = np.sin(2 * np.pi * 997 * t)
    m = metrics(np.stack([x, x], axis=1), RATE)
    assert m["peak_dbfs"] == pytest.approx(0.0, abs=0.01)
    assert m["lufs_integrated"] == pytest.approx(0.0, abs=0.5)  # BS.1770: stereo 0 dBFS sine ~ 0 LUFS


def test_zoom_moves_a_source_in_the_stereo_image(make_scene, sine):
    # a static source 5 degrees right; the lens zooms from 24 mm to 200 mm (36 mm sensor)
    n = 61
    half = 18.0 / np.linspace(24.0, 200.0, n)
    a = np.radians(5.0)
    settings = {"panner": "amplitude", "pan_reference": "screen", "air_absorption": 0.0}
    sc = make_scene([{"sample": sine, "mode": "loop"}], [[20 * np.sin(a), 20 * np.cos(a), 0]], settings=settings,
                    frame=np.stack([-half, half], axis=1))
    out = render.render(sc).audio
    first, last = out[4800:14400], out[-14400:-4800]
    balance = [rms_db(x[:, 1]) - rms_db(x[:, 0]) for x in (first, last)]
    assert 1.0 < balance[0] < balance[1]  # nearer the frame edge at 200 mm: further right
    camera = render.render(load_scene(sc.path, {"pan_reference": "camera"})).audio
    assert rms_db(camera[4800:14400, 1]) - rms_db(camera[4800:14400, 0]) == pytest.approx(
        rms_db(camera[-14400:-4800, 1]) - rms_db(camera[-14400:-4800, 0]), abs=0.05)


def test_non_finite_samples_are_silenced_and_reported(make_scene, wav):
    # a sample file with NaN (or a render that diverges) must not poison the WAV or the report (#42)
    x = 0.5 * np.sin(2 * np.pi * 1000 * np.arange(RATE) / RATE)
    x[RATE // 2: RATE // 2 + 100] = np.nan
    bad = wav("bad.wav", x)
    res = render.render(make_scene([{"sample": bad, "mode": "once", "frame": 1}], [[0, 10, 0]], frame_end=60))
    assert np.isfinite(res.audio).all()
    assert any("non-finite" in w for w in res.warnings)
    assert metrics(res.audio, RATE)["peak_dbfs"] is not None
    assert metrics(np.full((RATE, 2), np.nan), RATE)["peak_dbfs"] is None  # JSON has no NaN


@pytest.mark.parametrize("doppler", [1.0, 0.0])
def test_one_shots_render_only_their_span(make_scene, wav, monkeypatch, doppler):
    # a moving one-shot with three triggers, a camera cut to a farther camera and occlusion: rendered
    # only over each voice's span it gives the output of rendering every voice everywhere, up to the
    # rounding of read positions in a delay line restarted at another index (1e-17 here)
    burst = wav("burst.wav", np.random.default_rng(3).standard_normal(RATE // 4) * 0.2)
    frames = np.arange(1, 602, dtype=float)
    pos = np.stack([-60 + 0.2 * frames, np.full_like(frames, 30.0), np.zeros_like(frames)], axis=1)[:, None, :]
    cam = np.zeros((len(frames), 3))
    cam[frames >= 300, 1] = -150.0
    vis = (np.arange(1, 602, 10.0), np.linspace(1.0, 0.2, 61)[:, None, None] * np.ones((1, 1, 3)))
    scene = make_scene([{"sample": burst, "mode": "once", "frame": [40, 290, 520], "doppler": doppler}], pos,
                       frame_end=600, listener=listener_at(cam), cuts=[300], visibility=vis,
                       settings={"reverb": "room", "cull_db": None})  # culling would skip silent chunks too
    monkeypatch.setattr(output, "CHUNK_BLOCKS", 50)  # 50 ms chunks: the span's edges are not rounded to 4 s
    rendered = []
    main = source.SpatialRenderer._main
    monkeypatch.setattr(source.SpatialRenderer, "_main", lambda r, a, b: rendered.append(b - a) or main(r, a, b))
    spans = render.render(scene)
    in_spans = sum(rendered)
    monkeypatch.setattr(source.SpatialRenderer, "_span", lambda r: (-(1 << 62), 1 << 62))
    rendered.clear()
    everywhere = render.render(scene)
    assert np.abs(spans.audio - everywhere.audio).max() <= 1e-12 * np.abs(everywhere.audio).max()
    if doppler != 1.0:  # one voice per trigger, each rendered around its trigger only
        assert in_spans < sum(rendered) / 2


def test_one_shot_after_a_cut_in_the_warm_up(make_scene, click):
    # a frame range that starts at a camera cut, with a reverb: the cut lies in the warm-up of a
    # one-shot that starts later, which must not keep the air absorption of the camera before the cut
    cam = np.zeros((121, 3))
    cam[:30, 1] = -400.0
    scene = make_scene([{"sample": click, "mode": "once", "frame": 45, "group": "fx"}], [[0, 10, 0]], frame_end=120,
                       listener=listener_at(cam), cuts=[31], settings={"reverb": "room"})
    dry = make_scene([{"sample": click, "mode": "once", "frame": 45, "group": "fx"}], [[0, 10, 0]], frame_end=120)
    direct = render.render(scene, (31, 120), stems=True).stems["fx"]
    alone = render.render(dry, (31, 120)).audio
    assert np.abs(direct - alone).max() <= 1e-6 * np.abs(alone).max()
