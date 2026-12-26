"""E28: a source close to the head. (1) The level difference between the ears of a rigid sphere, by distance and
frequency, and what the nearness adds. (2) The same by direction, against the engine's pan. (3) Rendered: noise at
the side, against the sphere. (4) The direction close to the listener, and (5) a tone carried through the head: does the
panning click? (6) What it costs.
"""

from __future__ import annotations

import time
from contextlib import contextmanager

import matplotlib
import numpy as np
from scipy.signal import butter, sosfilt
from scipy.special import eval_legendre, spherical_jn, spherical_yn

from soundstage.blender import schema
from soundstage.engine import panning

from common import RATE, render, sample, save, scene, sine, table

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

A, C = 0.0875, 343.2
FAR = 100.0
"""A distant source (m): the head adds 0.02 dB there."""
DISTANCES = (0.12, 0.15, 0.2, 0.25, 0.35, 0.5, 1.0, 2.0, 5.0, 10.0)
OCTAVES = (125, 500, 1000, 2000, 4000)
HALF = schema.SCENE_SETTINGS["near_ild"].default
"""How much of the sphere's difference the engine takes unless told otherwise."""
SOUND, PAPER, WARM, MUTED, GRID = "#2a78d6", "#1baf7a", "#eb6834", "#6b6a65", "#e4e3de"


def ear_db(f: float, r: float, cosine: float) -> float:
    """Pressure at the surface of a rigid sphere from a point source at r (m), relative to the free field at the
    sphere's centre; ``cosine`` of the angle between the ear and the source. The series is summed until
    its terms have died away; beyond that order the Hankel functions of the near sphere overflow."""
    ka, kr = 2 * np.pi * f * A / C, 2 * np.pi * f * r / C
    total, small = 0.0 + 0.0j, 0
    for m in range(400):
        at_ear = spherical_jn(m, ka, True) + 1j * spherical_yn(m, ka, True)
        at_source = spherical_jn(m, kr) + 1j * spherical_yn(m, kr)
        term = (2 * m + 1) * eval_legendre(m, cosine) * at_source / at_ear
        if not np.isfinite(term):
            break
        total += term
        small = small + 1 if abs((2 * m + 1) * at_source / at_ear) < 1e-7 * abs(total) else 0
        if small > 3:
            break
    return 20 * np.log10(abs(kr / ka * total) / ka)


def ears_db(f: float, r: float, lateral: float) -> float:
    """Level of the ear nearer to the source over the other one."""
    return ear_db(f, r, lateral) - ear_db(f, r, -lateral)


def added_db(f: float, r: float, lateral: float = 1.0) -> float:
    """What the distance adds to the difference that a distant source has at this frequency."""
    return ears_db(f, r, lateral) - ears_db(f, FAR, lateral)


def by_distance() -> None:
    print("\nLevel difference between the ears of a sphere, source straight to the side: distant source (dB)\n")
    print(table([f"{f} Hz" for f in OCTAVES], [[f"{ears_db(f, FAR, 1.0):.1f}" for f in OCTAVES]]))
    print("\nWhat the distance adds to it (dB)\n")
    now, whole = ear_model(), ear_model(near_ild=1.0)
    print(table(["distance (m)", *(f"{f} Hz" for f in OCTAVES), "0 Hz (engine)", "pan with half of it", "with all of it"],
                [[r, *(f"{added_db(f, r):.1f}" for f in OCTAVES), f"{panning.near_ild_db(np.array(r), A):.1f}",
                  f"{pan_db(now, 1.0, r):.1f}", f"{pan_db(whole, 1.0, r):.1f}"] for r in DISTANCES]))


def power_db(f: float, r: float) -> float:
    """Power at both ears, source at the side, over that of a distant source as loud at the head's centre."""
    both = [sum(10 ** (ear_db(f, d, side) / 10) for side in (1.0, -1.0)) for d in (r, FAR)]
    return 10 * np.log10(both[0] / both[1])


def louder() -> None:
    near = (0.12, 0.15, 0.2, 0.25, 0.5, 1.0)
    print("\nPower at both ears beyond what the distance law gives, source at the side (dB)\n")
    print(table(["", *(f"{r:g} m" for r in near)],
                [[f"{f} Hz", *(f"{power_db(f, r):.1f}" for r in near)] for f in (125, 500, 2000)]))


def ear_model(**settings) -> panning.HybridPanner:
    return panning.HybridPanner({"pan_law": "sine", "ild_limit_db": 12.0, "screen_edge_deg": 16.5, "near_ild": HALF,
                                 "head_radius": A, **settings})


def pan_db(panner: panning.HybridPanner, lateral: float, r: float) -> float:
    left, right = panner.pan_gains(np.array([lateral]), np.array([r]))
    return 20 * np.log10(right / left)[0]


def by_direction() -> None:
    now = ear_model()
    print("\nLevel difference by direction: sphere at 500 Hz / pan (dB)\n")
    print(table(["from the front", *(f"{r:g} m" for r in (0.12, 0.15, 0.2, 0.25, 0.5, FAR))],
                [[f"{degrees}°", *(f"{ears_db(500, r, side):.1f} / {pan_db(now, side, r):.1f}"
                                   for r in (0.12, 0.15, 0.2, 0.25, 0.5, FAR))]
                 for degrees in (10, 20, 30, 45, 60, 75, 90) for side in (np.sin(np.radians(degrees)),)]))


def octave_db(x: np.ndarray, f: float) -> float:
    y = sosfilt(butter(4, [f / 2 ** 0.5, f * 2 ** 0.5], "band", fs=RATE, output="sos"), x)
    return float(10 * np.log10(np.mean(y[RATE // 4:] ** 2)))


def difference(r: float, **settings) -> list[float]:
    """Right ear over left, rendered: noise r (m) to the right, per octave."""
    noise = sample("noise.wav", 0.1 * np.random.default_rng(28).standard_normal(2 * RATE))
    shot = scene([{"sample": noise, "ref_distance": 0.1}], [[r, 0.0, 0.0]], frame_end=60,
                 settings={"pan_reference": "camera", "air_absorption": 0.0, **settings})
    y = render.render(shot).audio
    return [octave_db(y[:, 1], f) - octave_db(y[:, 0], f) for f in OCTAVES]


def rendered() -> dict:
    print("\nRendered, noise straight to the side: before / half / all / sphere, right ear over left (dB)\n")
    rows, out = [], {}
    for r in DISTANCES:
        out[r] = [*(difference(r, near_ild=share) for share in (0.0, HALF, 1.0)), [ears_db(f, r, 1.0) for f in OCTAVES]]
        rows.append([r, *(" / ".join(f"{v:.1f}" for v in octave) for octave in zip(*out[r]))])
    print(table(["distance (m)", *(f"{f} Hz" for f in OCTAVES)], rows))
    return out


@contextmanager
def direction(form):
    """The engine with another ``direction_distance``."""
    kept = panning.direction_distance
    panning.direction_distance = form
    try:
        yield
    finally:
        panning.direction_distance = kept


FORMS = {"softened over 0.25 m (before)": lambda r, a: np.sqrt(r * r + 0.0625),
         "exact down to one head radius": lambda r, a: np.maximum(r, a),
         "faded within two head radii (now)": panning.direction_distance}


def directions() -> None:
    print("\nA source straight to the side: the direction it is panned to (degrees)\n")
    at = np.array([0.1, 0.15, 0.175, 0.25, 0.5, 1.0, 2.0])
    print(table(["", *(f"{r:g} m" for r in at)],
                [[name, *(f"{v:.0f}" for v in np.degrees(np.arcsin(np.minimum(at / form(at, A), 1.0))))]
                 for name, form in FORMS.items()]))


def through(speed: float, near_ild: float) -> tuple[float, float]:
    """A tone of 1 kHz that passes through the head from left to right: the fastest change of an ear's level (dB in
    1 ms), and the power more than 200 Hz beside the tone (dB)."""
    x = (np.arange(1, 62) - 31) / 30 * speed
    path = np.stack([x, 0 * x, 0 * x], axis=1)[:, None, :]
    shot = scene([{"sample": sample("tone.wav", sine()), "doppler": 0.0}], path, frame_end=60,
                 settings={"pan_reference": "camera", "near_ild": near_ild})
    y = render.render(shot).audio[RATE // 2:-RATE // 2, 1]
    level = 10 * np.log10(np.mean(y[:len(y) // 48 * 48].reshape(-1, 48) ** 2, axis=1) + 1e-18)
    power = np.abs(np.fft.rfft(y * np.blackman(len(y)))) ** 2
    beside = np.abs(np.fft.rfftfreq(len(y), 1 / RATE) - 1000) > 200
    return float(np.abs(np.diff(level)).max()), float(10 * np.log10(power[beside].sum() / power.sum()))


def passing() -> None:
    print("\nA tone carried through the head: steepest change of level (dB per ms) / power beside the tone (dB)\n")
    rows = []
    for (name, form), near in zip(FORMS.items(), (0.0, HALF, HALF)):
        with direction(form):
            rows.append([name, *("{:.2f} / {:.1f}".format(*through(v, near)) for v in (2, 10, 30))])
    print(table(["", "2 m/s", "10 m/s", "30 m/s"], rows))


def cost() -> None:
    rng = np.random.default_rng(0)
    lateral, took = rng.uniform(-1, 1, 500_000), []
    for panner, distance in ((ear_model(near_ild=0.0), 100.0), (ear_model(), 100.0), (ear_model(), 1.0)):
        best = np.inf
        for _ in range(7):
            start = time.perf_counter()
            panner.pan_gains(lateral, np.full(len(lateral), distance))
            best = min(best, time.perf_counter() - start)
        took.append(best / len(lateral) * 1e9)
    print("\nPan gains of one source and control point: {:.0f} ns without the head's part, {:.0f} ns with it for a distant "
          "source, {:.0f} ns for a near one".format(*took))


def figure(measured: dict) -> None:
    fig, axes = plt.subplots(1, 3, figsize=(12.4, 3.9), layout="constrained")
    r = np.array(DISTANCES)
    for ax, j in zip(axes, (0, 2, 4)):
        for k, color, name, style in ((3, "#0b0b0b", "sphere", "-"), (0, WARM, "before", "-"), (1, SOUND, "half (default)", "-"),
                                      (2, SOUND, "all", ":")):
            ax.plot(r, [measured[d][k][j] for d in DISTANCES], style, color=color, lw=0.9 if k == 3 else 2, label=name)
        ax.set(xscale="log", ylim=(0, 36), xlabel="distance of a source at the side (m)", title=f"{OCTAVES[j]} Hz octave")
        ax.set_xticks([0.12, 0.25, 0.5, 1, 2, 5, 10], ["0.12", "0.25", "0.5", "1", "2", "5", "10"])
        ax.minorticks_off()
        ax.grid(color=GRID, lw=0.6)
        ax.spines[["top", "right"]].set_visible(False)
        ax.tick_params(colors=MUTED)
        ax.title.set_fontsize(11)
    axes[0].set(ylabel="near ear over far ear (dB)")
    axes[0].legend(frameon=False)
    save(fig, "e28_near_the_head.png")


if __name__ == "__main__":
    by_distance()
    louder()
    by_direction()
    directions()
    passing()
    cost()
    figure(rendered())
