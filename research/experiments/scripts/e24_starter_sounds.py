"""E24: are the synthesized starter sounds what their models say, and how close do they come to recordings?
(1) Modes of a free plate against published bounds. (2) Known answers in the finished sounds. (3) Seams of the
loops. (4) Level, spectrum and decay of every sound. (5) Spectra against CC0 recordings of the same things,
which ``examples/showcase/sounds/fetch.py`` downloads (part 5 is left out without them).
"""

import time

import matplotlib
import numpy as np
import soundfile as sf

from soundstage import starter
from soundstage.starter import basics, flows, grains, struck

from common import RATE, REPO, save, table

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

OCTAVES = 31.5 * 2.0 ** np.arange(10)
RECORDED = REPO / "out" / "showcase" / "sounds"
PAIRS = {"footsteps_hard": ("Steps on a hard floor", [f"footstep_{k}" for k in (1, 2, 3, 4)]),
         "ball": ("Basketball on a hard floor", [f"basketball_{k}" for k in (1, 2, 3)]),
         "engine": ("Car engine", ["car_engine", "car_idle", "race_engine"]),
         "jet": ("Jet exhaust", ["jet_roar"])}


def spectrum(x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    return np.fft.rfftfreq(len(x), 1 / RATE), np.abs(np.fft.rfft(x)) ** 2


def octaves(x: np.ndarray) -> np.ndarray:
    """Level of every octave, relative to the whole."""
    f, power = spectrum(x)
    share = [power[(f >= c / np.sqrt(2)) & (f < c * np.sqrt(2))].sum() for c in OCTAVES]
    return 10 * np.log10(np.maximum(np.array(share) / power.sum(), 1e-9))


def centroid(x: np.ndarray) -> float:
    f, power = spectrum(x)
    return (f * power).sum() / power.sum()


def crest(x: np.ndarray) -> float:
    return 20 * np.log10(np.abs(x).max() / np.sqrt(np.mean(x**2)))


def fall_ms(x: np.ndarray, db: float) -> float:
    """From the loudest 5 ms to the last ones that are within ``db`` of it."""
    m = basics.samples(0.005)
    level = np.convolve(x**2, np.ones(m) / m, "same")
    peak = level.argmax()
    return np.nonzero(level[peak:] > level[peak] * 10 ** (-db / 10))[0][-1] / RATE * 1000


def line(x: np.ndarray, near: float, width: float) -> float:
    """The strongest frequency within ``width`` of ``near``, between the bins."""
    f, power = spectrum(x * np.hanning(len(x)))
    k = np.nonzero(np.abs(f - near) <= width)[0]
    k = k[power[k].argmax()]
    a, b, c = np.log(power[k - 1:k + 2])
    return f[k] + 0.5 * (a - c) / (a - 2 * b + c) * f[1]


def mono(x: np.ndarray) -> np.ndarray:
    return x[:, 0] if x.ndim == 2 else x


def span(values, fmt: str = ".0f") -> str:
    low, high = f"{min(values):{fmt}}", f"{max(values):{fmt}}"
    return (low if low == high else f"{low} to {high}").replace("-", "−")


started, sounds, seconds = time.perf_counter(), {}, {}
for name in starter.SOUNDS:
    before = time.perf_counter()
    sounds[name] = starter.takes(name)
    seconds[name] = time.perf_counter() - before

# 1. Leissa 1969, table 4.75: bounds of w a^2 sqrt(rho/D) for the modes that are odd in both directions
BOUNDS = {1.0: ([13.092, 66.508, 75.146, 145.57, 196.46, 207.87], [13.474, 69.576, 77.411, 153.12, 205.17, 214.81]),
          1.5: ([8.6667, 36.651, 64.844, 94.147, 103.32, 166.83], [8.9351, 38.294, 66.965, 98.648, 108.18, 176.56]),
          2.0: ([6.4563, 24.417, 56.151, 63.726, 85.647, 107.66], [6.6464, 25.455, 59.051, 65.392, 89.263, 113.81]),
          4.0: ([3.1463, 10.284, 19.809, 32.952, 49.920, 60.830], [3.2604, 10.728, 20.821, 34.783, 53.194, 62.394])}
side, thick = 0.2, 0.002
steel = struck.Material(7800, 200e9, 200e9, 200e9 / 2.6, 0.3, 1e-3)
stiff = 200e9 * thick**3 / 12 / (1 - 0.3**2)
rows = []
for ratio, (low, high) in BOUNDS.items():
    plate = struck.plate((side, ratio * side, thick), steel)
    size = np.abs(plate.shapes)
    odd = np.maximum(size[:, ::2].max(axis=(1, 2)), size[:, :, ::2].max(axis=(1, 2))) < 1e-4 * size.max(axis=(1, 2))
    found = 2 * np.pi * plate.hz[odd][:6] * side**2 * np.sqrt(7800 * thick / stiff)
    inside = int(((found > low) & (found < high)).sum())
    rows += [[f"{ratio:g}", "published bounds", *(f"{a:.4g} to {b:.4g}" for a, b in zip(low, high)), ""],
             ["", "ours", *(f"{v:.4g}" for v in found), f"{inside} of 6"]]
print("1. Modes of a free plate, odd in both directions (frequency parameter)\n")
print(table(["length/width", "", *(str(k) for k in range(1, 7)), "within"], rows))

# 2. known answers
rows = []


def known(what: str, expected: str, measured: str) -> None:
    rows.append([what, expected, measured])


for radius_mm in (1.0, 3.0, 10.0):
    drop = np.zeros(RATE)
    grains.bubbles(drop, np.array([0]), np.array([radius_mm / 1000]), np.ones(1), np.zeros(1), False)
    expected = 3 * 1.4 * 101325 / 998
    known(f"bubble of {radius_mm:g} mm", f"{np.sqrt(expected) / (2 * np.pi * radius_mm / 1000):.0f} Hz",
          f"{line(drop, grains.bubble_hz(radius_mm / 1000), 60):.0f} Hz")
f, power = spectrum(sounds["engine"][0])
at = [power[np.abs(f - 22.5 * k) < 3].sum() for k in range(1, 17)]
known("engine: firing lines (90 Hz and multiples) over the other multiples of 22.5 Hz, up to 360 Hz", "stronger",
      f"{10 * np.log10(sum(at[3::4]) / (sum(at) - sum(at[3::4]))):+.1f} dB")
f, power = spectrum(sounds["drone"][0])
lines = sorted(line(sounds["drone"][0], hz, 1.5) for hz in (172, 177.5, 184, 189))
known("drone: blade rates of its four rotors", "172, 177.5, 184, 189 Hz", ", ".join(f"{v:.1f}" for v in lines) + " Hz")
known("transformer: twice the mains", "100 Hz", f"{line(sounds['hum'][0], 100, 5):.2f} Hz")
siren = sounds["siren"][0]
known("siren: its two notes", "435, 580 Hz", ", ".join(
    f"{line(siren[basics.samples(a):basics.samples(a + 0.5)], hz, 20):.1f}" for a, hz in ((0.15, 435), (0.9, 580))) + " Hz")
bell = sounds["bell"][0]
known("bell: hum, prime, tierce, quint, nominal", "220, 440, 528, 660, 880 Hz",
      ", ".join(f"{line(bell, hz, 5):.1f}" for hz in (220, 440, 528, 660, 880)) + " Hz")
f, power = spectrum(sounds["jet"][0])
third = 150 * 2.0 ** (np.arange(-9, 19) / 3)
level = np.array([power[(f > c * 2 ** (-1 / 6)) & (f < c * 2 ** (1 / 6))].sum() for c in third])
off = 10 * np.log10(level) - flows.fine_scale(third / 150)
known("jet: third octaves from 19 Hz to 7.6 kHz against the similarity spectrum", "0 dB",
      f"{off.std():.2f} dB rms, {np.abs(off - off.mean()).max():.1f} dB at most")
x = sounds["ball"][0]
known("ball: first two resonances of the air inside", "970, 1580 Hz", ", ".join(f"{line(x, hz, 40):.0f}" for hz in (970, 1580)) + " Hz")
print("\n2. Known answers, measured in the finished sounds\n")
print(table(["what", "expected", "measured"], rows))

# 3. the seams: the bend of the curve where the loop starts again, against all other places
rows = []
for name, made in sounds.items():
    if starter.SOUNDS[name].plays == "loop":
        x = mono(made[0])
        bend = np.abs(np.roll(x, 1) - 2 * x + np.roll(x, -1))
        m = basics.samples(0.4)
        short = 10 * np.log10([np.mean(np.take(x, np.arange(k, k + m), mode="wrap") ** 2) for k in range(0, len(x), m // 4)])
        rows.append([name, f"{len(x) / RATE:.1f}", f"{100 * np.mean(bend < bend[[0, -1]].max()):.1f} %", f"{np.ptp(short) / 2:.1f}"])
print("\n3. Loops: share of all places where the curve bends less than at the seam (a click would be at 100 %), and how "
      "much the level moves over 0.4 s (±dB)\n")
print(table(["sound", "s", "bends less than at the seam", "level, ±dB"], rows))

# 4. everything
rows = []
for name, made in sounds.items():
    parts, plays = [mono(x) for x in made], starter.SOUNDS[name].plays
    loud = [basics.loudness(x) for x in made]
    rows.append([name, len(made), span([len(x) / RATE for x in parts], ".1f"),
                 span([20 * np.log10(np.abs(x).max()) for x in made], ".1f"), span(loud, ".1f") if plays == "loop" else "",
                 span([crest(x) for x in parts]), span([centroid(x) for x in parts]),
                 "" if plays == "loop" else span([fall_ms(x, 20) for x in parts]),
                 "" if plays == "loop" else span([fall_ms(x, 40) for x in parts]), f"{seconds[name]:.1f}"])
print(f"\n4. The collection: {sum(len(m) for m in sounds.values())} files, "
      f"{sum(3 * x.size for m in sounds.values() for x in m) / 1e6:.1f} MB, made in {sum(seconds.values()):.0f} s\n")
print(table(["sound", "takes", "s", "peak (dBFS)", "loudness (LUFS)", "crest (dB)", "centroid (Hz)", "20 dB down after (ms)",
             "40 dB down after (ms)", "to make (s)"], rows))

# 5. against recordings
if not (RECORDED / "footstep_1.wav").exists():
    print(f"\n5. left out: no recordings in {RECORDED.relative_to(REPO)} (examples/showcase/sounds/fetch.py)")
    raise SystemExit
rows, levels = [], {}
for name, (_, files) in PAIRS.items():
    real = [mono(sf.read(RECORDED / f"{file}.wav")[0]) for file in files]
    ours = [mono(x) for x in sounds[name]]
    levels[name] = np.array([octaves(x) for x in ours]), np.array([octaves(x) for x in real])
    a, b = levels[name]
    strong = b.mean(axis=0) > -20
    between = np.abs(b - b.mean(axis=0))[:, strong].max() if len(real) > 1 else np.nan
    loop = starter.SOUNDS[name].plays == "loop"
    for who, xs in (("ours", ours), ("recorded", real)):
        rows.append([name if who == "ours" else "", who, len(xs), span([crest(x) for x in xs]), span([centroid(x) for x in xs]),
                     "" if loop else span([fall_ms(x, 20) for x in xs]), "" if loop else span([fall_ms(x, 40) for x in xs]),
                     f"{np.sqrt(np.mean((a.mean(axis=0) - b.mean(axis=0))[strong] ** 2)):.1f}" if who == "ours" else
                     f"{np.sqrt(np.mean((b - b.mean(axis=0))[:, strong] ** 2)):.1f}" if len(real) > 1 else ""])
print("\n5. Against recordings. Last column: rms difference of the octave levels, over the octaves within 20 dB of the "
      "whole, of our mean from theirs, and of the recordings from their own mean\n")
print(table(["sound", "", "files", "crest (dB)", "centroid (Hz)", "20 dB down after (ms)", "40 dB down after (ms)",
             "octaves differ by (dB)"], rows))

fig, axes = plt.subplots(1, 4, figsize=(13, 3.3), sharey=True)
for ax, (name, (title, _)) in zip(axes, PAIRS.items()):
    ours, real = levels[name]
    for y, color, width, label in ((real, "#c3c2b7", 5, "recorded"), (ours, "#2a78d6", 1.6, "synthesized")):
        for k, row in enumerate(y):
            ax.plot(OCTAVES, row, color=color, lw=width, label=None if k else label, solid_capstyle="round")
    ax.set_xscale("log")
    ax.set_xticks([63, 250, 1000, 4000, 16000], ["63", "250", "1k", "4k", "16k"])
    ax.minorticks_off()
    ax.set(title=title, xlabel="octave (Hz)", ylim=(-55, 2))
    ax.grid(color="#e1e0d9", lw=0.6)
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)
axes[0].set_ylabel("level of the octave (dB of the whole)")
axes[0].legend(frameon=False, loc="lower center")
fig.tight_layout()
save(fig, "e24_starter_sounds.png")
