"""What a render says beyond its numbers: why a source is not heard, hints, cut-off peaks."""

import json

import numpy as np
import pytest

from soundstage.cli import main
from soundstage.engine import render
from soundstage.engine.scene import load_scene

from conftest import RATE


@pytest.fixture
def report(tmp_path, capsys):
    """Render a scene file; exit code, report and what was printed."""

    def run(scene, *options, output="m.wav"):
        out = tmp_path / output
        code = main(["render", str(scene.path), "-o", str(out), "--report", *options])
        path = out.with_suffix(".report.json")
        return code, json.loads(path.read_text()) if path.exists() else None, capsys.readouterr()

    return run


LATER = {"frame": 1}  # emits nothing before the baked range: needs no positions from there
SCREENLESS = {"cull_db": None, "pan_reference": "camera"}  # synthetic scenes have no frame edges


def unheard(rep):
    return [w for w in rep["warnings"] if "never audible" in w]


@pytest.mark.parametrize("source, reason", [
    ({"gain_db": -90.0}, "its gain is -90 dB"),
    ({"ref_distance": 0.01}, "lost over the distance"),
    ({"ref_distance": 1.0, "max_distance": 5.0, "distance_model": "linear_clamped"}, "beyond its max_distance of 5 m"),
])
def test_the_reason_a_source_is_not_heard(make_scene, sine, report, source, reason):
    scene = make_scene([{"sample": sine, **source}], [[0, 50, 0]], settings={"cull_db": None})
    _, rep, said = report(scene)
    assert len(unheard(rep)) == 1 and reason in unheard(rep)[0]
    assert reason in said.err


def test_a_silent_file_and_a_source_outside_the_shot(make_scene, wav, sine, report):
    silent = wav("silent.wav", np.zeros(RATE))
    scene = make_scene([{"sample": silent}, {"sample": sine, "mode": "once", "frame": 500}], [[0, 10, 0], [0, 10, 0]],
                       settings={"cull_db": None})
    _, rep, _ = report(scene)
    assert "its file is silent" in unheard(rep)[0] and "outside the rendered frames" in unheard(rep)[1]


def test_no_warning_for_a_source_of_another_part_of_the_shot(make_scene, sine, report):
    scene = make_scene([{"sample": sine, **LATER}, {"sample": sine, "mode": "once", "frame": 50}],
                       [[0, 10, 0], [0, 10, 0]], settings=SCREENLESS)
    _, rep, _ = report(scene, "--frames", "1-20")
    assert rep["warnings"] == []


def test_a_scene_without_sources_says_so(make_scene, report):
    _, rep, _ = report(make_scene([]))
    assert any("no sources" in w for w in rep["warnings"])


def test_faint_sources_are_named(make_scene, sine, report):
    scene = make_scene([{"sample": sine, "id": "near", **LATER}, {"sample": sine, "id": "far", "gain_db": -45.0, **LATER}],
                       [[0, 1, 0], [0, 1, 0]], settings=SCREENLESS)
    code, rep, said = report(scene, "--strict")
    assert code == 0  # a hint is no warning
    assert len(rep["hints"]) == 1 and "1 of 2 sources stays more than 40 dB below" in rep["hints"][0]
    assert ": far." in rep["hints"][0] and f"hint: {rep['hints'][0]}" in said.err


def test_a_quiet_mix_is_named_unless_normalized(make_scene, sine, report):
    scene = make_scene([{"sample": sine}], [[0, 50, 0]])
    _, rep, _ = report(scene)
    assert any("the mix is quiet" in h and "--normalize" in h for h in rep["hints"])
    _, rep, _ = report(scene, "--normalize", "-16")
    assert rep["hints"] == [] and rep["processing"]["normalize_lufs"] == -16.0


def test_audible_after_normalization(make_scene, sine, report):
    """A scene that lies below -60 dBFS as a whole is heard once its loudness is raised."""
    scene = make_scene([{"sample": sine, "ref_distance": 0.02}], [[0, 50, 0]], settings={"cull_db": None})
    _, rep, _ = report(scene)
    before = rep["sources"][0]
    assert unheard(rep) and before["audible_frames"] == 0
    _, rep, _ = report(scene, "--normalize", "-16")
    after = rep["sources"][0]
    assert not unheard(rep) and after["audible_frames"] == 60
    assert after["peak_dbfs"] - before["peak_dbfs"] == pytest.approx(rep["processing"]["normalize_gain_db"], abs=0.02)


def test_reverb_louder_than_the_sounds_is_named(make_scene, sine, report):
    scene = make_scene([{"sample": sine}], [[0, 50, 0]], settings={"reverb": "hangar"})
    _, rep, _ = report(scene, "--normalize", "-16")
    hint = next(h for h in rep["hints"] if "louder than the direct sound" in h)
    send = hint.split("reverb_send_db=")[1].split()[0]
    _, rep, _ = report(scene, "--set", f"reverb_send_db={send}", "--normalize", "-16")
    assert rep["hints"] == []
    levels = {g: m["lufs_integrated"] for g, m in rep["groups"].items()}
    assert levels["reverb"] == pytest.approx(levels["sfx"], abs=0.6)  # as the hint promised


def test_a_missed_loudness_is_named(make_scene, wav, report):
    """Short peaks over a quiet bed: the limiter keeps the mix below the loudness asked for."""
    x = 0.001 * np.random.default_rng(1).standard_normal((2 * RATE, 2))
    x[::RATE // 4] = 1.0
    scene = make_scene([{"sample": wav("peaks.wav", x), "spatial": False}])
    _, rep, _ = report(scene, "--normalize", "-10", "--limit", "-1")
    assert rep["master"]["lufs_integrated"] < -10.5 and rep["processing"]["limiter_dbtp"] == -1.0
    assert any("not at -10" in h for h in rep["hints"])


def test_a_loudness_that_cannot_be_measured_is_named(make_scene, sine, report):
    scene = make_scene([{"sample": sine}], [[0, 1, 0]])
    _, rep, said = report(scene, "--frames", "1-6", "--normalize", "-16")
    assert any("cannot be measured" in h for h in rep["hints"]) and "too short" in said.out
    assert rep["processing"] == {"normalize_lufs": -16.0}


def test_peaks_above_full_scale(make_scene, sine, report):
    scene = make_scene([{"sample": sine, "gain_db": 20.0, **LATER}], [[0, 1, 0]], settings=SCREENLESS)
    _, rep, _ = report(scene)
    assert not rep["warnings"] and any("32-bit float WAV keeps that" in h for h in rep["hints"])
    code, rep, _ = report(scene, "--strict", output="m.flac")
    assert code == 1 and any("above full scale" in w and "--limit -1" in w for w in rep["warnings"])
    code, rep, _ = report(scene, "--strict", "--limit", "-1", output="m.flac")
    assert code == 0 and not rep["warnings"]


def test_render_reports_its_progress(make_scene, sine):
    scene = make_scene([{"sample": sine}], [[0, 10, 0]], frame_end=300)  # 10 s, chunks of 4 s
    seen = []
    render.render(load_scene(scene.path), progress=seen.append)
    assert len(seen) == 3 and seen == sorted(seen) and seen[-1] == 1.0
