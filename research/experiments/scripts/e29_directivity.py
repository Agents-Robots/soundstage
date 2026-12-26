"""E29: a source that faces away. (1) How loud talkers are around their head, by octave (Monson et al. 2012), and
a rigid sphere with a source on its surface. (2) How close a cone comes to both: the same for all frequencies, and
as a shelf whose corner follows from the size of the head. (3) The power in all directions, which is what a room
gets. (4) Rendered: noise that faces away, against the measurement. (5) Direct sound over
reverberation, with the send by the listener's direction and by power. (6) What it costs.
"""

from __future__ import annotations

import time

import matplotlib
import numpy as np
from e28_near_the_head import A, C, ear_db
from scipy.signal import butter, sosfilt

from soundstage.engine import directivity
from soundstage.engine.scene import load_scene

from common import RATE, render, sample, save, scene, table

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

MEASURED = """
0 50.2 56.0 57.4 55.0 51.2 46.3 46.4 38.0
15 51.0 56.7 58.0 54.8 50.2 44.6 45.4 37.9
30 50.1 55.8 57.5 54.3 51.1 45.6 44.7 37.5
45 49.8 55.5 57.4 53.6 50.4 44.7 43.3 35.7
60 49.6 55.2 57.3 53.5 48.7 42.4 40.6 33.6
75 49.1 54.4 56.7 53.6 46.5 41.0 39.4 32.9
90 48.6 53.7 55.8 53.4 44.2 40.0 37.7 30.8
105 48.1 52.9 54.6 52.5 43.6 37.3 34.9 27.9
120 47.5 52.1 53.0 50.4 43.3 33.6 31.4 23.8
135 47.1 51.5 51.9 48.0 41.9 31.8 28.6 20.2
150 46.7 51.1 51.4 47.1 38.2 29.6 24.9 16.3
165 46.6 51.0 51.4 48.1 36.2 25.3 21.4 14.5
180 46.6 50.9 51.5 48.7 38.1 27.4 20.1 11.3
"""
"""Angle to the front, then the level (dB) of normal speech per octave: Monson, Hunter and Story 2012, Table I (15
talkers, microphones 60 cm from the mouth)."""
ROWS = np.array([[float(v) for v in line.split()] for line in MEASURED.split("\n") if line])
ANGLES, TALKERS = ROWS[:, 0], ROWS[:, 1:] - ROWS[0, 1:]
OCTAVES = 125.0 * 2 ** np.arange(8)
MIC = 0.6
SPHERE_OCTAVES = 6
"""Up to 4 kHz: the sphere's series needs too many terms above."""
HEAD = 2 * A
CONE = {"cone_inner_deg": 20.0, "cone_outer_deg": 280.0, "cone_outer_gain_db": -28.0, "cone_size_m": 0.175}
"""What part (2) finds for a talker."""
SHOWN = (45, 90, 135, 180)
QUIET = {"pan_reference": "camera", "air_absorption": 0.0}
SOUND, PAPER, WARM, MUTED, GRID = "#2a78d6", "#1baf7a", "#eb6834", "#6b6a65", "#e4e3de"


def names(count: int = 8) -> list[str]:
    return [f"{f:.0f}" for f in OCTAVES[:count]]


def sphere_db(degrees: float, distance: float | None) -> list[float]:
    """Level around a sphere with a source on its front, by reciprocity from ``ear_db``, per octave; the
    receiver at ``distance`` from the source (None: far away)."""
    cosine, r, spread = np.cos(np.radians(degrees)), 100.0, 0.0
    if distance is not None:
        r = np.sqrt(A * A + distance ** 2 + 2 * A * distance * cosine)
        cosine, spread = (A + distance * cosine) / r, 20 * np.log10(r / distance)
    return [10 * np.log10(np.mean([10 ** (ear_db(f * 2 ** o, r, cosine) / 10) for o in np.linspace(-0.4, 0.4, 5)])) - spread
            for f in OCTAVES[:SPHERE_OCTAVES]]


def around_sphere(distance: float | None) -> np.ndarray:
    level = np.array([sphere_db(a, distance) for a in ANGLES])
    return level - level[0]


def model_db(params: dict, count: int = 8) -> np.ndarray:
    """Level re front (angles, octaves) of a cone, with a size as a shelf."""
    gain = directivity.beam(params, np.cos(np.radians(ANGLES)))[:, None]
    if params["cone_size_m"] is None:
        return np.repeat(20 * np.log10(gain), count, axis=1)
    x2 = (OCTAVES[:count] / directivity.corner_hz(params["cone_size_m"], C)) ** 2
    return 10 * np.log10((1 + gain ** 2 * x2) / (1 + x2))


def error_db(params: dict, target: np.ndarray) -> float:
    return float(np.sqrt(np.mean((model_db(params, target.shape[1]) - target)[1:] ** 2)))


def best(target: np.ndarray, sizes) -> tuple[float, dict]:
    """The cone closest to ``target`` over a grid of angles and outside levels."""
    shapes = [{"cone_inner_deg": float(i), "cone_outer_deg": float(o), "cone_outer_gain_db": float(g), "cone_size_m": size}
              for size in sizes for g in (-3, -6, -9, -12, -15, -20, -25, -28, -30, -35) for i in range(0, 200, 20)
              for o in range(i + 20, 361, 20)]
    errors = [error_db(p, target) for p in shapes]
    return min(errors), shapes[int(np.argmin(errors))]


def power_db(level: np.ndarray) -> np.ndarray:
    """Mean over all directions of levels that are the same all around the front's axis."""
    b = np.radians(ANGLES)
    return 10 * np.log10(np.trapezoid(10 ** (level / 10) * np.sin(b)[:, None], b, axis=0) / 2)


def show(level: np.ndarray) -> str:
    return table(["from the front", *(f"{n} Hz" for n in names(level.shape[1]))],
                 [[f"{a}°", *(f"{v:.1f}" for v in level[ANGLES == a][0])] for a in SHOWN]
                 + [["all directions", *(f"{v:.1f}" for v in power_db(level))]])


def fits() -> dict:
    far = around_sphere(None)
    talkers_far = TALKERS.copy()
    talkers_far[:, :SPHERE_OCTAVES] -= around_sphere(MIC) - far
    targets = {"talkers at 0.6 m": TALKERS, "talkers, taken to a distance": talkers_far, "sphere, far away": far}
    print("\nTalkers at 0.6 m, re front (dB)\n")
    print(show(TALKERS))
    print("\nA sphere of the head's size with the source on its surface, far away, re front (dB)\n")
    print(show(far))
    print("\nWhat the microphones' distance of 0.6 m adds to that, re front (dB)\n")
    print(show(around_sphere(MIC) - far).rsplit("\n", 1)[0])
    print("\nThe closest cone, rms over 15° to 180° and the octaves (dB); full angles, outside level\n")

    def cell(found: tuple[float, dict]) -> str:
        e, p = found
        size = "" if p["cone_size_m"] is None else f", {p['cone_size_m']:.2f} m"
        return f"{e:.1f} ({p['cone_inner_deg']:.0f}°/{p['cone_outer_deg']:.0f}°, {p['cone_outer_gain_db']:.0f} dB{size})"

    sizes = np.geomspace(0.05, 0.8, 25)
    print(table(["", "same for all frequencies", "size of the head", "best size"],
                [[name, cell(best(t, [None])), cell(best(t, [HEAD])), cell(best(t, sizes))] for name, t in targets.items()]))
    print(f"\ncorner for the head: {directivity.corner_hz(HEAD, C):.0f} Hz")
    print("\nThe cone for a talker, re front (dB)\n")
    print(show(model_db(CONE)))
    return targets


def octaves_db(x: np.ndarray) -> np.ndarray:
    return np.array([10 * np.log10(np.mean(sosfilt(
        butter(4, [f / 2 ** 0.5, min(f * 2 ** 0.5, 0.49 * RATE)], "band", fs=RATE, output="sos"), x)[RATE // 2:] ** 2))
        for f in OCTAVES])


def facing(degrees: float) -> tuple[float, float, float]:
    """Direction of a source in front of the listener that turns ``degrees`` away."""
    return (float(np.sin(np.radians(degrees))), -float(np.cos(np.radians(degrees))), 0.0)


def rendered() -> None:
    noise = sample("noise.wav", 0.1 * np.random.default_rng(29).standard_normal(4 * RATE))

    def level(degrees: float, params: dict) -> np.ndarray:
        shot = scene([{"sample": noise, "loop_phase": 0.0, **params}], [[0.0, 3.0, 0.0]], frame_end=120, settings=QUIET,
                     forward=facing(degrees))
        return octaves_db(render.render(shot).audio[:, 0])

    print("\nRendered noise that faces away, re front (dB): cone for all frequencies / with the size / talkers\n")
    whole = best(TALKERS, [None])[1]
    rows = []
    fronts = [level(0, p) for p in (whole, CONE)]
    for a in SHOWN:
        both = [level(a, p) - f for p, f in zip((whole, CONE), fronts)]
        rows.append([f"{a}°", *(" / ".join(f"{v:.1f}" for v in octave)
                                for octave in zip(*both, TALKERS[ANGLES == a][0]))])
    print(table(["from the front", *(f"{n} Hz" for n in names())], rows))


def room() -> None:
    """The send's gain by direction: what the listener's side gives, and the power in all directions."""
    print("\nDirect sound over reverberation, re a source that radiates alike in all directions (dB)\n")
    rows = []
    for name, p in (("talker, below the corner", None), ("talker, treble", CONE),
                    ("racer's exhaust (110°/230°, -10 dB)",
                     {"cone_inner_deg": 110.0, "cone_outer_deg": 230.0, "cone_outer_gain_db": -10.0})):
        for law in ("by the listener's direction", "by power"):
            cells = []
            for a in (0, 90, 180):
                g = 1.0 if p is None else directivity.beam(p, np.array([np.cos(np.radians(a))]))[0]
                sent = 1.0 if p is None else g if law != "by power" else directivity.radiated_gain(p)
                cells.append(f"{20 * np.log10(g / sent):.1f} (reverb {20 * np.log10(sent):.1f})")
            rows.append([name, law, *cells])
    print(table(["source", "send", "facing the listener", "from the side", "from behind"], rows))


def cost() -> None:
    noise = sample("noise.wav", 0.1 * np.random.default_rng(29).standard_normal(4 * RATE))
    took = []
    for params in ({}, {**CONE, "cone_size_m": None}, CONE):
        shot = scene([{"sample": noise, "id": f"s{k}", **params} for k in range(8)], [[k - 4.0, 5.0, 0.0] for k in range(8)],
                     frame_end=600, settings=QUIET, forward=facing(120))
        shot = load_scene(shot.path, {"detail_voices": None})
        render.render(shot)
        best_s = np.inf
        for _ in range(12):
            start = time.perf_counter()
            render.render(shot)
            best_s = min(best_s, time.perf_counter() - start)
        took.append(best_s / 8 / 20 * 60 * 1000)
    print("\nOne source for 60 s, one of 8 at once: {:.0f} ms without a cone, {:.0f} ms with one, {:.0f} ms with a size"
          .format(*took))


def figure(targets: dict) -> None:
    fig, axes = plt.subplots(1, 3, figsize=(12.4, 3.9), layout="constrained")
    whole = model_db(best(TALKERS, [None])[1])
    sized = model_db(CONE)
    for ax, j in zip(axes, (1, 4, 6)):
        ax.plot(ANGLES, TALKERS[:, j], "o", color="#0b0b0b", ms=4, label="talkers, measured")
        ax.plot(ANGLES, whole[:, j], color=WARM, lw=2, label="cone, all frequencies")
        ax.plot(ANGLES, sized[:, j], color=SOUND, lw=2, label="cone with the head's size")
        ax.set(ylim=(-30, 3), xlabel="angle from the front (degrees)", title=f"{names()[j]} Hz octave")
        ax.set_xticks(range(0, 181, 45))
        ax.grid(color=GRID, lw=0.6)
        ax.spines[["top", "right"]].set_visible(False)
        ax.tick_params(colors=MUTED)
    axes[0].set_ylabel("level re front (dB)")
    axes[0].legend(frameon=False, loc="lower left")
    save(fig, "e29_directivity.png")


if __name__ == "__main__":
    targets = fits()
    rendered()
    room()
    cost()
    figure(targets)
