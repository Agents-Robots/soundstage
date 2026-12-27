"""Known answers of ``boom`` (README.md): silence until the Mach cone reaches the camera, two bangs then, and the two
tones of the flight away and of the approach.

    .venv/bin/python examples/showcase/sections/boom/check.py [--dir out/showcase/boom]
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[3]), str(HERE.parents[1]), str(HERE)]

import numpy as np  # noqa: E402
from kit import measure  # noqa: E402
from kit.checks import Check  # noqa: E402
from section import PASS_S, cone_s, frequencies  # noqa: E402

GAP_S = 0.12
"""Least time between the two bangs of things of 5 m and more (docs/spec/tagging.md, ``boom_gap_s``)."""


def run(c: Check) -> None:
    rate, cone = c.rate, cone_s()
    bang = cone - GAP_S / 2  # the two bangs lie evenly around the moment the cone passes

    jet = c.stem("jet", "jet")
    before = np.abs(jet[:c.t("jet", bang - 0.02)]).max()
    c.expect("nothing of the jet before the first bang", f"max {before:.1e}", "below 1e-6", before < 1e-6)
    c.near("silence after the jet has passed", measure.onsets(jet, rate, -40.0)[0] - PASS_S, bang - PASS_S, 0.005, "s")

    x = measure.mono(c.probe("jet", "boom", extra={"reverb": None}).audio)
    step = np.convolve(x, np.r_[np.ones(48), -np.ones(48)], "same")  # rises of the pressure within 2 ms
    first = int(np.argmax(step[:c.t("jet", cone)]))
    second = c.t("jet", cone) + int(np.argmax(step[c.t("jet", cone):c.t("jet", cone + GAP_S)]))
    c.near("middle of the two bangs: the Mach cone, after the pass", (first + second) / 2 / rate - PASS_S, cone - PASS_S, 0.005, "s")
    c.near("second bang after the first", (second - first) / rate, GAP_S, 0.005, "s")

    x = measure.mono(c.probe("jet", "sine", extra={"reverb": None}).audio)
    for after in (0.5, 1.0, 1.5):
        t = cone + after
        part = x[c.t("jet", t - 0.05):c.t("jet", t + 0.05)]
        for what, factor in zip(("flight away", "approach, backwards"), frequencies(t)):
            c.near(f"{what}: 1 kHz heard {after} s after the boom", measure.frequency(part, rate, 1000 * factor),
                   1000 * factor, 5.0, "Hz", 1)

    report = next(s for s in c.pass_report("jet")["sources"] if s["id"] == "boom.jet.engine")
    c.near("report: Mach number", report["mach_max"], 1.5, 0.01)


if __name__ == "__main__":
    Check.main(run, "boom")
