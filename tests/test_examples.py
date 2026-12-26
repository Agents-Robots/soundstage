"""The example of the README, from its script to the sound file (marker ``blender``)."""

import json
import subprocess
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from soundstage.cli import main

pytestmark = pytest.mark.blender

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def test_the_yard(tmp_path):
    blend = tmp_path / "yard.blend"
    subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "--python",
                    str(EXAMPLES / "yard.py"), "--", "--save", str(blend)], check=True, capture_output=True)
    assert main(["make", str(blend), "--frames", "1-300"]) == 0
    folder = tmp_path / "yard.wav.soundstage"
    sources = {s["id"]: s for s in json.loads((folder / "scene.json").read_text())["sources"]}

    steps = np.sort(np.concatenate([sources[f"Walker:{i}"]["frame"] for i in (0, 1)]))
    assert np.diff(steps) == pytest.approx(np.full(len(steps) - 1, 15.0), abs=0.1)  # two in a second, 30 fps
    ball = sources["Ball:0"]["contacts"]["speed"]
    assert len(ball) >= 4 and np.all(np.diff(ball) < 0)  # every bounce is slower than the one before
    for name in ("Crate 1", "Crate 2", "Crate 3", "Sheet"):  # each falls 2.5 m or a little less
        landed = sources[f"{name}:0"]["contacts"]
        first = landed["with"].index("Ground")
        assert landed["speed"][first] == pytest.approx(np.sqrt(2 * 9.81 * 2.4), rel=0.1), name
    report = json.loads((folder / "report.json").read_text())
    assert not report["warnings"] and all(s["audible_frames"] for s in report["sources"])
    assert sf.info(tmp_path / "yard.wav").duration == pytest.approx(10.0)
