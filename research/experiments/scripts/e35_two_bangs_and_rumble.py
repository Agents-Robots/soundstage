"""E35: how a sonic boom sounds near the ground: its rise time, its rumble, its two bangs, and the engine that comes with it.

``.venv/bin/python research/experiments/scripts/e35_two_bangs_and_rumble.py [--nasa FILE] [--shuttle FILE]``: with the two
recordings (see the page) the booms are compared with them as well. Nothing of them is kept.

Page: research/experiments/E35-two-bangs-and-rumble.md
"""

from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

import matplotlib
import numpy as np
from scipy.signal import butter, sosfilt

from soundstage import levels, starter
from soundstage.engine import boom
from soundstage.engine.boom import Boom
from soundstage.engine.branches import Cone

from common import RATE, SCRATCH, render, save, scene, table

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

C, FPS, SECONDS = 343.0, 30, 7.0
MACH, BESIDE, LENGTH = 1.5, 150.0, 15.0
"""The flight of the listening comparison: a fighter low over a lake."""
AIRCRAFT = [(575, 0.05, 0.35), (68, 0.5, 3.5), (68, 2, 6), (35, 3, 13), (20, 5, 20)]
"""Rise times of aircraft near the ground: overpressure (Pa), shortest and longest (ms); the areas in figure 22 of the SonicBAT report."""
SLEDS = [(35, 10, 10), (100, 4, 20), (300, 6, 6), (700, 4, 4), (1000, 1.5, 6), (4000, 2, 2)]
"""The same of rocket sleds; figure 23 of Reed's report."""
MEASURED = 1.0 - 0.77 * np.cos(np.radians(35.0))
"""Smallest Doppler factor |1 - M_r| for which the F-15's noise was measured: Mach 0.77, 35 degrees off its nose."""
BANDS = 31.25 * 2.0 ** np.arange(10)
"""Edges of nine octaves (Hz)."""
SOUND, WARM, GREEN, MUTED, GRID = "#2a78d6", "#eb6834", "#1a9a6c", "#6b6a65", "#e4e3de"


def wave_of(mach: float, beside: float, length: float, gap: float | None = None) -> Boom:
    return Boom.of(Cone(0.0, 0.0, mach, beside * mach / np.sqrt(mach ** 2 - 1.0), np.zeros(3), 0, 0), length, C, gap)


def rise_ms(pressure: np.ndarray | float) -> np.ndarray | float:
    """10 to 90 % of a shock, as the engine has it."""
    return 1e3 * boom.RISE_S * (boom.RISE_PA / np.asarray(pressure)) ** boom.RISE_POWER


def steady_ms(pressure: np.ndarray | float) -> np.ndarray | float:
    """The same for a steady shock in calm air: T = 1 ms at 47.88 Pa (PCBoom)."""
    return 2.0 * np.arctanh(0.8) * 47.88 / np.asarray(pressure)


def rise_times() -> None:
    rows = []
    for name, points in (("aircraft", AIRCRAFT), ("sleds", SLEDS), ("both", AIRCRAFT + SLEDS)):
        p, y = np.log([a for a, *_ in points]), np.log([np.sqrt(b * c) for _, b, c in points])
        slope, at0 = np.polyfit(p, y, 1)
        rows.append([name, f"{slope:.2f}", *(f"{np.exp(at0 + slope * np.log(q)):.2f}" for q in (20, 55, 575, 1600))])
    rows.append(["engine", f"{-boom.RISE_POWER:.2f}", *(f"{rise_ms(q):.2f}" for q in (20, 55, 575, 1600))])
    rows.append(["steady shock", "-1.00", *(f"{steady_ms(q):.2f}" for q in (20, 55, 575, 1600))])
    print("1. Rise time, 10 to 90 % (ms): lines through the readings, on logarithmic axes\n")
    print(table(["", "power of the pressure", "20 Pa", "55 Pa", "575 Pa", "1600 Pa"], rows))
    rows = [[kind, f"{p}", f"{a:g} to {b:g}", f"{rise_ms(p):.2f}", f"{steady_ms(p):.2f}"]
            for kind, points in (("aircraft", AIRCRAFT), ("sled", SLEDS)) for p, a, b in points]
    print("\n" + table(["", "pressure (Pa)", "measured (ms)", "engine", "steady shock"], rows))


def octaves(x: np.ndarray, rate: int = RATE) -> np.ndarray:
    """Level of the octaves in dB."""
    size = 1 << 18
    power, f = np.abs(np.fft.rfft(x, size)) ** 2, np.fft.rfftfreq(size, 1.0 / rate)
    with np.errstate(divide="ignore"):
        return 10.0 * np.log10([power[(f >= a) & (f < b)].sum() for a, b in zip(BANDS, BANDS[1:])])


def rumble() -> None:
    b = wave_of(MACH, BESIDE, LENGTH)
    x = np.array([b.rumble(RATE, RATE, 0.0, seed) for seed in range(100)])
    t = np.arange(x.shape[1]) / RATE / b.duration_s
    rows, spectra = [], []
    for q in (0.05, 0.1, 0.3, 1.0, 3.0, 10.0, 14.0):
        i = np.abs(t - q) < 0.1 * q
        got, law = np.sqrt(np.mean(x[:, i] ** 2)), (boom.TURBULENCE / q) ** (7.0 / 12.0)
        rows.append([f"{q:g}", f"{q * b.duration_s * 1e3:.0f}", f"{20 * np.log10(got):.1f}", f"{20 * np.log10(law):.1f}"])
    print(f"\n2. The rumble behind a shock of {b.duration_s * 1e3:.0f} ms waves, 100 seeds: rms relative to the shock\n")
    print(table(["durations after the shock", "ms", "engine (dB)", "Crow's law (dB)"], rows))
    for start, stop in ((0.02, 0.1), (0.1, 0.3), (0.5, 1.0), (1.2, 2.0)):
        part = x[:, int(start * RATE):int(stop * RATE)]
        v = 10.0 * np.log10(np.mean([10.0 ** (octaves(p * np.hanning(len(p))) / 10.0) for p in part], axis=0))
        spectra.append([f"{start:g} to {stop:g} s", *(f"{q:.0f}" for q in v - v[:4].max())])
    print("\nIts octaves, relative to the strongest (dB)\n")
    print(table(["after the shock", *(f"{a * np.sqrt(2.0):.0f} Hz" for a in BANDS[:-1])], spectra))
    even, odd = b.rumble(RATE, RATE, 0.25, 1), b.rumble(2 * RATE, RATE, 0.5, 1)[::2]
    n = min(len(even), len(odd))
    print(f"\nthe same at 48 and 96 kHz: largest difference {np.abs(even[:n] - odd[:n]).max():.1e} of the shock")


def bangs() -> None:
    rows = []
    for name, mach, beside, length in (
            ("fighter, 15 m, 150 m beside", 1.5, 150.0, 15.0), ("the same, 1 km", 1.5, 1000.0, 15.0), ("the same, 10 km", 1.5, 10000.0, 15.0),
            ("airliner, 62 m, 16 km", 2.0, 16000.0, 62.0), ("spaceship, 37 m, 200 m", 1.5, 200.0, 37.0), ("rocket, 2 m, 50 m", 2.0, 50.0, 2.0),
            ("rifle bullet, 0.07 m, 5 m", 2.4, 5.0, 0.07)):
        b, physical = wave_of(mach, beside, length), wave_of(mach, beside, length, 0.0)
        rows.append([name, f"{mach:g}", f"{b.overpressure_pa:.0f}", f"{physical.duration_s * 1e3:.3g}", f"{b.duration_s * 1e3:.3g}",
                     f"{b.rise_s * 2.0 * np.arctanh(0.8) * 1e3:.2g}", f"{b.after_s:.2g}"])
    print("\n3. Time between the shocks: as it follows from length, speed and distance, and by default\n")
    print(table(["What", "Mach", "Pa", "computed (ms)", "default (ms)", "rise, 10 to 90 % (ms)", "heard for (s)"], rows))


def at_the_cone() -> None:
    """Energy of a steady noise that arrives per ms, by the exponent of the Doppler factor and where it is limited."""
    e = np.linspace(-6.0, 6.0, 4_000_001)
    d = np.hypot(MACH * C * e, BESIDE)
    away = np.abs(1.0 + MACH * MACH * C * e / d)
    received = e + d / C
    received -= received.min()
    rows, size = [], int(round(LENGTH / (MACH * C) * 1000))
    for name, power, margin in (("mixing noise, F-15", 1.0, MEASURED), ("Tam's theory", 2.0, MEASURED), ("shock noise, F-15", 2.6, MEASURED),
                                ("small source, +24 dB at most", 4.0, 0.25), ("small source, +12 dB at most: the engine", 4.0, 0.5)):
        w = np.maximum(away, margin) ** -power * away * (e[1] - e[0]) * (BESIDE * MACH / np.sqrt(MACH ** 2 - 1.0) / d) ** 2
        h = 1000.0 * np.histogram(received, bins=np.arange(0.0, 0.5, 0.001), weights=w)[0]
        s = np.convolve(h, np.ones(size) / size)
        rows.append([name, f"{power:g}", *(f"{10.0 * np.log10(s[q:q + 10].mean()):+.0f}" for q in (0, 20, 40, 80, 160, 300))])
    print(f"\n4. The engine after the cone (dB, against one at rest where the cone comes from): Mach {MACH:g}, {BESIDE:g} m beside, a source {LENGTH:g} m long\n")
    print(table(["", "power of the Doppler factor", "0 to 10 ms", "20", "40", "80", "160", "300 ms"], rows))


def steps(x: np.ndarray, rate: int = RATE, size: float = 0.02, count: int = 20) -> np.ndarray:
    """Levels of ``count`` steps of ``size`` seconds (dB)."""
    n = int(round(size * rate))
    x = x if x.ndim == 2 else x[:, None]
    return 10.0 * np.log10(np.mean(x[:n * count].reshape(count, -1) ** 2, axis=1) + 1e-20)


def mixes() -> dict:
    """The flight with the engine's noise, as before and now."""
    folder, end = Path(SCRATCH.name) / "sounds", int(SECONDS * FPS)
    t = np.arange(end + 1) / FPS
    at = np.stack([0 * t + BESIDE, MACH * C * (t - 3.0), 0 * t], axis=1)
    jet = starter.tag("jet", folder)

    def flight(**source) -> np.ndarray:
        shot = scene([{**jet, "gain_db": -12.0, "loop_phase": 0.0, **source}], at[:, None, :], frame_end=end, fps=FPS)
        return render.render(shot).audio

    new = {"boom": "RISE_S RISE_PA RISE_POWER TURBULENCE".split(), "levels": ["SUPERSONIC_MARGIN"]}
    kept = {name: getattr(module, name) for module, names in ((boom, new["boom"]), (levels, new["levels"])) for name in names}
    fly = {"boom_length_m": LENGTH, "boom_db": 6.0}
    boom.RISE_S, boom.RISE_PA, boom.RISE_POWER, boom.TURBULENCE = 2.0 * np.arctanh(0.8) * 1e-3, 47.88, 1.0, 1e-15
    levels.SUPERSONIC_MARGIN = 0.25
    out = {"before: engine alone": flight(), "before": flight(**fly, boom_gap_s=0.0)}
    for name, value in kept.items():
        setattr(levels if name == "SUPERSONIC_MARGIN" else boom, name, value)
    return out | {"engine alone": flight(), "gap as computed": flight(**fly, boom_gap_s=0.0), "default": flight(**fly)}


def in_the_mix(mix: dict) -> None:
    cone = 3.0 + BESIDE * np.sqrt(MACH ** 2 - 1.0) / (MACH * C)
    edge = {name: cone - 0.5 * wave_of(MACH, BESIDE, LENGTH, None if name == "default" else 0.0).duration_s for name in mix}
    rows, bands = [], []
    for name, x in mix.items():
        after = x[int((edge[name] - 0.002) * RATE):]
        rows.append([name, f"{20 * np.log10(np.abs(x).max()):.1f}", *(f"{q:.0f}" for q in steps(after, count=12))])
        v = octaves(after[:int(0.3 * RATE)].mean(axis=1))
        bands.append([name, *(f"{q:.0f}" for q in v - v.max())])
    print(f"\n5. The flight past the listener, boom_db 6: peak (dBFS), and level (dBFS) in steps of 20 ms from the first shock on; the cone at {cone:.3f} s\n")
    print(table(["", "peak", *(f"{k * 20}" for k in range(12))], rows))
    print("\nOctaves of the first 0.3 s, relative to the strongest (dB)\n")
    print(table(["", *(f"{a * np.sqrt(2.0):.0f} Hz" for a in BANDS[:-1])], bands))
    x = sosfilt(butter(2, [30.0, 400.0], "band", fs=RATE, output="sos"), mix["default"].mean(axis=1))
    e = np.sqrt(np.convolve(x * x, np.ones(480) / 480, "same"))
    found = [first + np.argmax(e[first:first + int(0.05 * RATE)]) for first in (int((cone + shift - 0.02) * RATE) for shift in (-0.06, 0.06))]
    dip = e[found[0]:found[1]].min()
    print(f"\ntwo bangs in the default mix, 10 ms rms, 30 to 400 Hz: {(found[1] - found[0]) / RATE * 1e3:.0f} ms apart, "
          f"the level between them {20 * np.log10(dip / e[found].max()):.0f} dB")


def recorded(file: str) -> tuple[np.ndarray, int]:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", file, "-ac", "1", "-ar", "32000", "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32).astype(float), 32000


def recordings(nasa: str | None, shuttle: str | None) -> dict:
    """The booms of recordings, from their first shock on."""
    out, rows, bands = {}, [], []
    for name, file, first, last in (("F-18, two booms (NASA)", nasa, 169.9, 171.4), ("Space Shuttle, STS-116", shuttle, 3.0, 5.5)):
        if file:
            x, rate = recorded(file)
            x = x[int(first * rate):int(last * rate)]
            loud = np.abs(sosfilt(butter(2, 60.0, "high", fs=rate, output="sos"), x))
            start = int(np.argmax(loud > 0.3 * loud.max()))
            out[name] = x[max(start - int(0.002 * rate), 0):], rate
    ours = {}
    for name, gap in (("engine, 0.15 s", 0.15), ("engine, 0.5 s", 0.5)):
        x = wave_of(MACH, 10000.0, LENGTH, gap).samples(RATE, RATE, seed=3)[0]
        ours[name] = x[int(np.argmax(np.abs(x) > 0.3)) - int(0.002 * RATE):], RATE
    for name, (x, rate) in (out | ours).items():
        x = sosfilt(butter(2, 60.0, "high", fs=rate, output="sos"), x)
        rows.append([name, *(f"{q:.0f}" for q in steps(x, rate, 0.05, 16) - 20 * np.log10(np.abs(x).max()))])
        v = octaves(x[:int(0.3 * rate)], rate)
        bands.append([name, *(f"{q:.0f}" if b <= rate / 2 else "–" for q, b in zip(v - v.max(), BANDS[1:]))])
    print("\n6. Booms from high up, above 60 Hz: level in steps of 50 ms from the first shock on, relative to the peak (dB)\n")
    print(table(["", *(f"{k * 50}" for k in range(16))], rows))
    print("\nOctaves of their first 0.3 s, relative to the strongest (dB)\n")
    print(table(["", *(f"{a * np.sqrt(2.0):.0f} Hz" for a in BANDS[:-1])], bands))
    return out | ours


def figure(mix: dict) -> None:
    fig, ((rise, noise), (before, now)) = plt.subplots(2, 2, figsize=(12.4, 8.0), layout="constrained")
    p = np.geomspace(15.0, 5000.0, 50)
    for points, color, name in ((AIRCRAFT, SOUND, "aircraft, shortest to longest"), (SLEDS, GREEN, "rocket sleds")):
        for k, (at, a, b) in enumerate(points):
            shift = at * (1.05 if k == 2 and points is AIRCRAFT else 1.0)
            rise.plot([shift, shift], [a, b], color=color, lw=3, marker="o", ms=5, label=name if k == 0 else None)
    rise.plot(p, rise_ms(p), color=WARM, lw=2, label="engine")
    rise.plot(p, steady_ms(p), color=MUTED, lw=1.4, ls="--", label="steady shock in calm air")
    rise.set(xscale="log", yscale="log", xlabel="overpressure (Pa)", ylabel="rise time, 10 to 90 % (ms)", ylim=(0.02, 40.0),
             title="How long a shock takes near the ground")
    rise.legend(frameon=False, fontsize=9, loc="lower left")
    b = wave_of(MACH, BESIDE, LENGTH)
    x = np.array([b.rumble(RATE, RATE, 0.0, seed) for seed in range(100)])
    t = (np.arange(x.shape[1]) + 0.5) / RATE
    size = np.unique(np.geomspace(20, len(t) - 1, 60).astype(int))
    rms = [20 * np.log10(np.sqrt(np.mean(x[:, i:j] ** 2))) for i, j in zip(size, size[1:])]
    noise.plot(np.sqrt(t[size[:-1]] * t[size[1:]]), rms, color=SOUND, lw=2.4, label="engine, 100 seeds")
    noise.plot(t[20:], 20 * np.log10((boom.TURBULENCE * b.duration_s / t[20:]) ** (7.0 / 12.0)), color="#0b0b0b", lw=0.9, label="Crow's law")
    noise.set(xscale="log", xlabel="after the shock (s)", ylabel="rms, relative to the shock (dB)", ylim=(-60.0, 5.0), xlim=(5e-4, 3.0),
              title="The rumble behind each shock")
    noise.legend(frameon=False, fontsize=9, loc="lower left")
    cone = 3.0 + BESIDE * np.sqrt(MACH ** 2 - 1.0) / (MACH * C)
    for ax, key, color, title in ((before, "before", MUTED, "Before: one crack, and the engine's burst"), (now, "default", SOUND, "Now: two bangs and rumble")):
        part = slice(int((cone - 0.15) * RATE), int((cone + 0.45) * RATE))
        ax.plot((np.arange(part.start, part.stop) / RATE - cone) * 1e3, mix[key][part].mean(axis=1), color=color, lw=0.8)
        ax.set(xlabel="after the cone (ms)", ylabel="pressure (full scale)", ylim=(-0.18, 0.18), title=title)
    for ax in (rise, noise, before, now):
        ax.grid(color=GRID, lw=0.6)
        ax.spines[["top", "right"]].set_visible(False)
        ax.tick_params(colors=MUTED)
        ax.title.set_fontsize(11)
    save(fig, "e35_two_bangs_and_rumble.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--nasa", help="AFRC-2024-14068-3, the film on CarpetDIEM 3")
    parser.add_argument("--shuttle", help="sts116_sonic_boom.wav")
    args = parser.parse_args()
    rise_times()
    rumble()
    bangs()
    at_the_cone()
    drawn = mixes()
    in_the_mix(drawn)
    recordings(args.nasa, args.shuttle)
    figure(drawn)
