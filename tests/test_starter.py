"""The starter sounds: what the package synthesizes, against known values of physics and as files to use."""

import subprocess
import sys
from functools import lru_cache

import numpy as np
import pyloudnorm
import pytest
import soundfile as sf

from soundstage import starter
from soundstage.blender import schema
from soundstage.cli import main
from soundstage.engine.render import render
from soundstage.starter import basics, flows, grains, machines, struck

from conftest import RATE, rms_db

LOOPS = [name for name, sound in starter.SOUNDS.items() if sound.plays == "loop"]
ONCE = [name for name in starter.SOUNDS if name not in LOOPS]


@lru_cache
def takes(name):
    return starter.takes(name)


def spectrum(x):
    return np.fft.rfftfreq(len(x), 1 / RATE), np.abs(np.fft.rfft(x, axis=0)) ** 2


@pytest.mark.parametrize("name", starter.SOUNDS)
def test_every_sound_is_clean(name):
    sound, made = starter.SOUNDS[name], takes(name)
    assert len(made) == sound.takes and all(np.isfinite(x).all() for x in made)
    assert all(x.ndim == (2 if sound.distance is None else 1) for x in made)
    assert max(np.abs(x).max() for x in made) <= 10 ** (starter.PEAK_DBFS / 20) + 1e-9
    assert not any(np.array_equal(a, b) for a, b in zip(made, made[1:]))


@pytest.mark.parametrize("name", LOOPS)
def test_a_loop_has_no_seam(name):
    x = takes(name)[0]
    bend = np.abs(np.diff(np.concatenate([x[-2:], x, x[:2]]), n=2, axis=0))  # around the end, as anywhere else
    seam = np.concatenate([bend[:3], bend[-3:]])
    assert seam.max() <= np.quantile(bend, 0.9999)
    assert np.abs(x.mean(axis=0)).max() < 1e-9  # no offset: it would click where the loop starts and stops


@pytest.mark.parametrize("name", LOOPS)
def test_loops_are_equally_loud(name):
    x = takes(name)[0]
    level = pyloudnorm.Meter(RATE).integrated_loudness(np.concatenate([x, x]))
    aim = starter.AMBIENCE_LUFS if starter.SOUNDS[name].distance is None else starter.LOOP_LUFS
    full = np.abs(x).max() > 0.999 * 10 ** (starter.PEAK_DBFS / 20)  # crackling: its peaks limit it
    assert aim - 8 < level < aim + 0.2 if full else level == pytest.approx(aim, abs=0.2)


@pytest.mark.parametrize("name", ONCE)
def test_a_one_shot_starts_at_once_and_ends_in_silence(name):
    for x in takes(name):
        peak = np.abs(x).max()
        assert x[0] == 0 and np.abs(x[-10:]).max() < 1e-4 * peak
        heard = np.nonzero(np.abs(x) > 0.1 * peak)[0][0] / RATE
        assert heard < (0.2 if name == "whoosh" else 0.012)  # the contact, and not some time before it
        levels = [basics.loudness(y) for y in takes(name)]
        assert np.ptp(levels) < 0.01


def test_the_same_samples_every_time():
    for name in ("wood", "stream"):
        for a, b in zip(takes(name), starter.takes(name)):
            np.testing.assert_array_equal(a, b)


@pytest.mark.parametrize("ratio, low, high", [
    (1.0, [13.092, 66.508, 75.146, 145.57, 196.46, 207.87], [13.474, 69.576, 77.411, 153.12, 205.17, 214.81]),
    (1.5, [8.6667, 36.651, 64.844, 94.147, 103.32, 166.83], [8.9351, 38.294, 66.965, 98.648, 108.18, 176.56])])
def test_the_modes_of_a_free_plate(ratio, low, high):
    """Leissa 1969, table 4.75: bounds of the frequencies of the modes that are odd in both directions."""
    side, thick = 0.2, 0.002
    steel = struck.Material(7800, 200e9, 200e9, 200e9 / 2.6, 0.3, 1e-3)
    stiff = 200e9 * thick**3 / 12 / (1 - 0.3**2)
    plate = struck.plate((side, ratio * side, thick), steel)
    size = np.abs(plate.shapes)
    odd = np.maximum(size[:, ::2].max(axis=(1, 2)), size[:, :, ::2].max(axis=(1, 2))) < 1e-4 * size.max(axis=(1, 2))
    found = 2 * np.pi * plate.hz[odd][:6] * side**2 * np.sqrt(7800 * thick / stiff)
    assert (low < found).all() and (found < high).all()


def test_a_narrow_plate_is_a_bar():
    bar = struck.plate((0.5, 0.02, 0.004), struck.Material(7800, 200e9, 200e9, 77e9, 0.0, 1e-3))
    first = 22.373 / (2 * np.pi * 0.5**2) * np.sqrt(200e9 * 0.004**2 / 12 / 7800)
    np.testing.assert_allclose(bar.hz[:3] / first, [1, 2.756, 5.404], rtol=5e-3)


def test_decay_follows_the_friction_of_the_material():
    """A mode of 1 kHz loses 60 dB in ln(1000) / (pi f tan(phi)): 3 s in steel, 0.1 s in wood."""
    n = RATE
    for friction, seconds in ((0.7e-3, 3.14), (20e-3, 0.11)):
        x = basics.partials(4 * n, np.array([1000.0]), np.array([np.pi * friction * 1000]), np.array([1.0]))
        t60 = np.nonzero(np.abs(x) > 1e-3)[0][-1] / RATE
        assert t60 == pytest.approx(seconds, rel=0.03)


def test_a_bubble_of_one_millimetre():
    assert grains.bubble_hz(np.array([0.001]))[0] == pytest.approx(3260, rel=0.01)  # Minnaert
    out = np.zeros(RATE // 10)
    grains.bubbles(out, np.array([0]), np.array([0.001]), np.array([1.0]), np.array([0.0]), False)
    f, power = spectrum(out)
    assert f[power.argmax()] == pytest.approx(3260, rel=0.02)


def test_the_noise_of_a_jet_has_the_shape_that_was_measured():
    ratio = np.array([0.05, 0.15, 1.0, 10.0, 30.0])
    level = flows.fine_scale(ratio)
    np.testing.assert_allclose(flows.fine_scale(ratio * (1 - 1e-6)), level, atol=0.06)  # the pieces meet
    assert level[2] == 0 and level.max() == 0
    f, power = spectrum(takes("jet")[0])
    third = {hz: power[(f > hz / 2 ** (1 / 6)) & (f < hz * 2 ** (1 / 6))].mean() for hz in (150, 1500)}
    drop = 10 * np.log10(third[1500] / third[150])  # the spectrum is per third of an octave: 10 dB less per hertz
    assert drop == pytest.approx(level[3] - 10, abs=1.5)


def test_eddies_come_at_the_rate_of_strouhal():
    f = np.arange(1.0, 5000)
    for speed, width in ((10, 0.01), (30, 0.014)):
        assert f[flows.eddies(f, speed, width).argmax()] == pytest.approx(0.2 * speed / width, rel=0.1)


def test_machines_run_at_their_speed():
    f, power = spectrum(takes("engine")[0])
    turns = 22.5 * np.arange(1, 17)  # half of 2700 rpm: every cylinder fires once in two turns
    level = np.array([power[np.abs(f - hz) < 3].sum() for hz in turns])
    assert level[3::4].sum() > 0.5 * power.sum() and level[3::4].sum() > 3 * np.delete(level, np.s_[3::4]).sum()
    f, power = spectrum(takes("siren")[0])
    for hz in (435, 580):
        near = np.abs(f - hz) < 40
        assert f[near][power[near].argmax()] == pytest.approx(hz, abs=2)


def test_noise_keeps_its_level_when_its_spectrum_flows():
    rng = np.random.default_rng(1)
    x = basics.flowing(512 * 200, rng, lambda f, t: np.ones_like(f))
    assert rms_db(x) == pytest.approx(0, abs=0.1)
    quiet = basics.flowing(512 * 200, rng, lambda f, t: np.full_like(f, 1.0 if t < 1 else 0.1))
    assert rms_db(quiet[int(1.1 * RATE):int(2.0 * RATE)]) == pytest.approx(-20, abs=0.3)


def test_a_filter_does_not_sound_before_its_cause():
    shape = basics.band(200, 2000)
    response = basics.minimum_phase(shape)
    assert np.abs(response).argmax() < 20
    f = np.fft.rfftfreq(8192, 1 / RATE)
    np.testing.assert_allclose(np.abs(np.fft.rfft(response, 8192))[10:2000], shape(f)[10:2000], rtol=0.02)


def test_files(tmp_path):
    files = starter.write("wood", tmp_path / "new" / "folder")
    assert [f.name for f in files] == ["wood_1.wav", "wood_2.wav", "wood_3.wav", "wood_4.wav"]
    with sf.SoundFile(files[0]) as f:
        assert (f.samplerate, f.channels, f.subtype) == (RATE, 1, "PCM_24")
        assert f.title == "Wooden Crate" and "CC0" in f.copyright
        np.testing.assert_allclose(f.read(), takes("wood")[0], atol=1e-6)
    files[1].write_bytes(b"edited")
    files[2].unlink()
    starter.write("wood", tmp_path / "new" / "folder")
    assert files[1].read_bytes() == b"edited" and files[2].stat().st_size > 1000
    assert sorted(f.name for f in files[0].parent.iterdir()) == [f.name for f in files]


@pytest.mark.parametrize("name", starter.SOUNDS)
def test_tags_are_valid(name, tmp_path, monkeypatch):
    monkeypatch.setattr(starter, "takes", lambda name: [np.zeros(8)] * starter.SOUNDS[name].takes)
    entry = starter.tag(name, tmp_path)
    assert schema.validate_source(entry | ({"frame": 1} if entry["mode"] == "once" else {})) == []
    assert 1 + len(entry.get("variants", ())) == starter.SOUNDS[name].takes


def test_they_can_be_rendered(make_scene, tmp_path):
    foot = starter.tag("footsteps_hard", tmp_path / "sounds") | {"id": "foot", "mode": "once", "frame": [1, 20, 40]}
    wind = starter.tag("wind", tmp_path / "sounds") | {"id": "wind"}
    out = render(make_scene([foot, wind], [[0.5, 2, 0]]))
    assert not any("foot" in w or "wind" in w for w in out.warnings) and all(s["audible_frames"] > 0 for s in out.sources)


def test_nothing_but_numpy_is_needed():
    """They are made in Blender, whose Python has numpy alone."""
    code = ("import sys, soundstage.starter as s; s.takes('ball'); "
            "sys.exit(any(m in sys.modules for m in ('scipy', 'soundfile', 'numba', 'soxr', 'pyloudnorm')))")
    assert subprocess.run([sys.executable, "-c", code]).returncode == 0


def test_the_command_lists_them(capsys):
    assert main(["sounds"]) == 0
    out = capsys.readouterr().out
    assert all(name in out and sound.title in out for name, sound in starter.SOUNDS.items()) and "CC0" in out


def test_the_command_writes_them(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(starter, "takes", lambda name: [np.zeros(8)] * starter.SOUNDS[name].takes)
    assert main(["sounds", "bell", "glass*"]) == 0
    assert "7 new files in starter_sounds" in capsys.readouterr().out
    assert main(["sounds", "bell", "hum"]) == 0
    out = capsys.readouterr().out
    assert "kept" in out and "1 new file in" in out
    assert main(["sounds", "--all", "-o", "all"]) == 0
    assert len(list((tmp_path / "all").iterdir())) == sum(s.takes for s in starter.SOUNDS.values())
    capsys.readouterr()
    assert main(["sounds", "bel"]) == 1
    assert "did you mean bell" in capsys.readouterr().err
    (tmp_path / "file").write_text("")
    assert main(["sounds", "bell", "-o", "file/below"]) == 1
    assert "cannot write bell" in capsys.readouterr().err


def test_an_unknown_name():
    with pytest.raises(ValueError, match="did you mean footsteps_hard"):
        starter.tag("footstep_hard", "nowhere")


def test_every_function_that_makes_a_sound_is_in_the_list():
    listed = {sound.make for sound in starter.SOUNDS.values()}
    for module in (struck, grains, flows, machines):
        makers = {f for f in vars(module).values() if callable(f) and getattr(f, "__module__", "") == module.__name__
                  and getattr(f, "__code__", None) is not None and f.__code__.co_varnames[:2] == ("take", "rng")}
        assert makers <= listed
