"""Output files: the format by the name, exact length, refusals."""

import numpy as np
import pytest
import soundfile as sf

from soundstage.cli import main
from soundstage.engine import mix

from conftest import RATE


@pytest.mark.parametrize("name, fmt", [("m.wav", "WAV"), ("m.flac", "FLAC"), ("m.mp3", "MP3"), ("m.ogg", "OGG"),
                                       ("LOUD.MP3", "MP3")])
def test_formats_keep_length_and_level(make_scene, sine, tmp_path, name, fmt):
    scene = make_scene([{"sample": sine}], [[0, 5, 0]])
    out = tmp_path / name
    assert main(["render", str(scene.path), "-o", str(out), "--stems"]) == 0
    info = sf.info(out)
    assert info.format == fmt and info.frames == 2 * RATE and info.channels == 2
    audio, _ = sf.read(out)
    reference = tmp_path / "reference.wav"
    assert main(["render", str(scene.path), "-o", str(reference)]) == 0
    expected, _ = sf.read(reference)
    middle = slice(RATE // 2, RATE)
    assert np.abs(audio[middle] - expected[middle]).max() < 0.02 * np.abs(expected).max()
    assert (tmp_path / f"{out.stem}_stem_sfx{out.suffix}").exists()


def test_an_unknown_ending_is_refused_before_the_render(make_scene, sine, tmp_path, capsys):
    scene = make_scene([{"sample": sine}], [[0, 5, 0]])
    assert main(["render", str(scene.path), "-o", str(tmp_path / "m.aac")]) == 1
    assert ".wav, .flac, .mp3, .ogg" in capsys.readouterr().err


def test_mp3_does_not_hold_every_rate(make_scene, sine, tmp_path, capsys):
    scene = make_scene([{"sample": sine}], [[0, 5, 0]], settings={"sample_rate": 96000})
    assert main(["render", str(scene.path), "-o", str(tmp_path / "m.mp3")]) == 1
    assert "96000" in capsys.readouterr().err
    assert main(["render", str(scene.path), "-o", str(tmp_path / "m.flac")]) == 0
    assert sf.info(tmp_path / "m.flac").samplerate == 96000


def test_a_sound_of_the_scene_is_not_overwritten(make_scene, sine, capsys):
    scene = make_scene([{"sample": sine}], [[0, 5, 0]])
    before = open(sine, "rb").read()
    assert main(["render", str(scene.path), "-o", sine]) == 1
    assert "name another output" in capsys.readouterr().err
    assert open(sine, "rb").read() == before


def test_long_ogg_files_are_written(tmp_path):
    """libsndfile's Vorbis encoder needs its input in pieces."""
    mix.write_sound(tmp_path / "long.ogg", np.zeros((60 * RATE, 2)), RATE)
    assert sf.info(tmp_path / "long.ogg").frames == 60 * RATE


@pytest.mark.parametrize("text", ["5", "-80", "loud", "0"])
def test_a_loudness_out_of_range_is_refused(text, capsys):
    with pytest.raises(SystemExit):
        main(["render", "scene.json", "--normalize", text])
    assert "expected LUFS" in capsys.readouterr().err
