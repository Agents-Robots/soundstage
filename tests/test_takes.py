"""Every start of a one-shot with its own file, level and pitch (FR-54)."""

import numpy as np
import pytest

from soundstage.blender import schema
from soundstage.engine import render
from soundstage.engine.scene import load_scene
from soundstage.takes import takes

from conftest import RATE, frequency, onset, rms_db

PLAIN = {"panner": "amplitude", "air_absorption": 0.0, "cull_db": None, "detail_voices": None}
FRAMES = [11 + 30 * k for k in range(8)]  # one second apart at 30 fps


def once(**kw):
    return schema.resolve_source({"sample": "a", "mode": "once", "id": "Door:0", "frame": list(range(1, 400)), **kw})


def tone(hz, seconds=0.5):
    return 0.5 * np.sin(2 * np.pi * hz * np.arange(int(seconds * RATE)) / RATE)


def test_without_variation_every_take_is_the_same():
    assert {(t.sample, t.gain, t.pitch) for t in takes(once(pitch=1.3))} == {("a", 1.0, 1.3)}
    assert [t.frame for t in takes(schema.resolve_source({"sample": "a"}))] == [None]


def test_takes_vary_within_their_ranges():
    t = takes(once(variants=["b", "c"], gain_jitter_db=3.0, pitch_jitter=0.1, pitch=2.0))
    files, gains, pitches = zip(*[(x.sample, 20 * np.log10(x.gain), x.pitch) for x in t])
    assert not any(a == b for a, b in zip(files, files[1:]))  # never twice in a row
    assert all(files.count(f) / len(files) == pytest.approx(1 / 3, abs=0.06) for f in "abc")
    assert -3.0 <= min(gains) < -2.8 and 2.8 < max(gains) <= 3.0 and abs(np.mean(gains)) < 0.3
    assert 2.0 / 1.1 - 1e-9 <= min(pitches) < 1.83 and 2.18 < max(pitches) <= 2.2 + 1e-9
    assert abs(np.corrcoef(gains, pitches)[0, 1]) < 0.15


def test_takes_depend_on_the_source_and_the_number_of_the_trigger_alone():
    full = once(variants=["b", "c"], gain_jitter_db=3.0, pitch_jitter=0.1)
    assert takes(full) == takes(full)
    assert takes({**full, "frame": full["frame"][:20]}) == takes(full)[:20]
    assert [t.sample for t in takes({**full, "gain_jitter_db": 0.0, "pitch_jitter": 0.0})] == [t.sample for t in takes(full)]
    assert [t.gain for t in takes({**full, "id": "Door:1"})] != [t.gain for t in takes(full)]


def test_a_level_per_frame_adds_to_the_variation():
    levels = [0.0, -6.0, -12.0]
    plain = takes(once(frame=[1, 2, 3], frame_gain_db=levels))
    assert [20 * np.log10(t.gain) for t in plain] == pytest.approx(levels)
    varied, same = (takes(once(frame=[1, 2, 3], gain_jitter_db=2.0, frame_gain_db=x)) for x in (levels, None))
    assert [20 * np.log10(a.gain / b.gain) for a, b in zip(varied, same)] == pytest.approx(levels)


@pytest.mark.parametrize("spatial, settings, doppler", [
    (True, PLAIN, 1.0),  # one voice
    (True, PLAIN, 0.5),  # one voice per trigger
    (True, {**PLAIN, "detail_voices": 32}, 1.0),  # far field
    (False, PLAIN, 1.0)])
def test_every_trigger_plays_its_own_take(make_scene, wav, tiers, spatial, settings, doppler):
    tiers(lambda i, c: False)
    files = {wav(f"{hz}.wav", tone(hz)): hz for hz in (400, 700, 1100)}
    first, *variants = files
    entry = {"sample": first, "variants": variants, "mode": "once", "frame": FRAMES, "gain_jitter_db": 4.0,
             "pitch_jitter": 0.15, "frame_gain_db": [-2.0 * k for k in range(8)], "spatial": spatial, "doppler": doppler}
    scene = make_scene([entry], [[0, 1, 0]], frame_end=280, settings=settings)
    result = render.render(scene)
    assert (result.lod is None) == (settings.get("detail_voices") is None)
    out, late = result.audio[:, 0], int(RATE / 343) if spatial else 0
    played = takes(scene.sources[0].params)
    assert len({t.sample for t in played}) == 3
    for t in played:
        a = round((t.frame - 1) * 1600) + late
        part = out[a + 2400: a + 2400 + 9600]
        assert frequency(part) == pytest.approx(files[t.sample] * t.pitch, rel=2e-3)
        assert rms_db(part) == pytest.approx(rms_db(tone(1000)) - 3.01 + 20 * np.log10(t.gain), abs=0.1)
        assert np.abs(out[a - 4800: a - 300]).max() < 1e-4  # silent before it


def test_varied_takes_sound_the_same_near_and_far(make_scene, wav, tiers):
    tiers(lambda i, c: False)
    noise = []
    for i in range(3):
        spectrum = np.fft.rfft(np.random.default_rng(i).standard_normal(RATE // 3))
        spectrum[16000 // 3:] = 0.0  # above it the tiers cut off what the pitch lifts out of the band differently
        noise.append(wav(f"n{i}.wav", 0.3 * np.fft.irfft(spectrum)))
    entry = {"sample": noise[0], "variants": noise[1:], "mode": "once", "frame": FRAMES, "gain_jitter_db": 4.0,
             "pitch_jitter": 0.15}
    scene = make_scene([entry], [[8.0, 6.0, 0.0]], frame_end=280, settings=PLAIN)
    near = render.render(scene).audio
    far = render.render(load_scene(scene.path, {"detail_voices": 32})).audio
    assert 10 * np.log10(np.sum((near - far) ** 2) / np.sum(near ** 2)) < -40.0


def test_a_take_starts_on_its_frame_whatever_its_pitch(make_scene, click):
    entry = {"sample": click, "mode": "once", "frame": FRAMES, "pitch_jitter": 0.3, "sync_to_picture": True}
    out = render.render(make_scene([entry], [[0, 20, 0]], frame_end=280, settings=PLAIN)).audio
    for f in FRAMES:
        a = (f - 1) * 1600
        assert np.argmax(np.abs(out[a - 800: a + 800, 0])) == pytest.approx(800, abs=1)


def test_loops_of_one_recording_differ(make_scene, wav):
    hum = wav("hum.wav", tone(1000, 2.0))
    scene = make_scene([{"sample": hum, "pitch_jitter": 0.1, "gain_jitter_db": 3.0, "id": f"car{i}"} for i in range(4)],
                       [[0, 1, 0]] * 4, settings=PLAIN)
    heard = []
    for src in scene.sources:
        out = render.render(scene, solo=[src.id]).audio[RATE // 2: RATE, 0]
        take, = takes(src.params)
        assert frequency(out) == pytest.approx(1000 * take.pitch, rel=1e-3)
        assert rms_db(out) == pytest.approx(rms_db(tone(1000)) - 3.01 + 20 * np.log10(take.gain), abs=0.1)
        heard.append(frequency(out))
    assert min(np.diff(sorted(heard))) > 1.0


def test_culling_counts_the_level_of_a_take(make_scene, wav):
    noise = wav("n.wav", 0.3 * np.random.default_rng(1).standard_normal(RATE))
    entry = {"sample": noise, "mode": "once", "frame": [1, 241], "frame_gain_db": [0.0, -90.0], "doppler": 0.0}
    scene = make_scene([{"sample": noise}, entry], [[0, 5, 0]] * 2, frame_end=480,
                       settings={**PLAIN, "cull_db": -40.0})
    steady, shots = render.render(scene).sources
    assert steady["culled_s"] == 0.0 and 8.0 <= shots["culled_s"] <= 16.0


def test_onset_of_a_bed_with_variants_keeps_both_channels(make_scene, wav):
    mono, stereo = wav("m.wav", tone(500)), wav("s.wav", np.stack([tone(500), 0.5 * tone(500)], axis=1))
    entry = {"sample": mono, "variants": [stereo], "mode": "once", "frame": [1, 61], "spatial": False}
    scene = make_scene([entry], frame_end=120, settings=PLAIN)
    out = render.render(scene).audio
    for take in takes(scene.sources[0].params):
        part = out[int((take.frame - 1) * 1600) + 2400:][:9600]
        assert rms_db(part[:, 1]) - rms_db(part[:, 0]) == pytest.approx(0.0 if take.sample == mono else -6.02, abs=0.01)
    assert onset(out) <= 1
