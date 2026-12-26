"""E22: level of a moving source. (1) The engine's level against the exact sound field of a moving point
source (a monopole with a prescribed volume flow, differentiated numerically at the listener, near field
included), for passes from a car to a jet. (2) The level change itself: ahead, behind, reverb send, and the
energy such a source radiates in all directions. (3) When a pass is loudest, and how long before and after it
is within 10 dB of that. (4) The click of a source that stops from one frame to the next. (5) A side finding: the
tick at the seam of the seamless loops that (1) plays.
"""

import matplotlib
import numpy as np
from scipy.signal import butter, sosfiltfilt

from soundstage.engine import geometry, signals
from soundstage.levels import motion_gains

from common import RATE, render, sample, save, scene, table

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

C, LEAD_S = 343.0, 6.0
PLAIN = {"panner": "amplitude", "air_absorption": 0.0, "cull_db": None}


def emission_time(t: np.ndarray, v: float, beside: float) -> np.ndarray:
    """Emission time of the sound heard at t, closed form: the source passes at t = 0 at distance ``beside``."""
    a = C * C - v * v
    return (C * C * t - np.sqrt((C * C * t) ** 2 - a * (C * C * t * t - beside ** 2))) / a


def monopole(t: np.ndarray, v: float, beside: float, freq: float) -> np.ndarray:
    """Pressure (complex, so its magnitude is the envelope) of a moving monopole whose sound at rest is
    exp(i w t) / r: the time derivative of q(tau) / (r (1 - M_r)) with q' the recorded sound."""
    w, h = 2 * np.pi * freq, 1e-6

    def potential(t):
        tau = emission_time(t, v, beside)
        r = C * (t - tau)
        return np.exp(1j * w * tau) / (1j * w) / (r * (1.0 + v * v * tau / (C * r)))

    return (8 * (potential(t + h) - potential(t - h)) - (potential(t + 2 * h) - potential(t - 2 * h))) / (12 * h)


def engine(t: np.ndarray, v: float, beside: float, freq: float, level: float) -> np.ndarray:
    """Envelope of the engine's output (ref_distance 1 m), from a sine and a cosine; the pass is ``LEAD_S``
    after the first frame, so that everything heard was emitted in the baked range."""
    n = np.arange(RATE)
    y = -v * (np.arange(271) / 30 - LEAD_S)
    pos = np.stack([np.full_like(y, beside), y, 0 * y], axis=1)[:, None, :]
    power = 0.0
    for name, f in (("sin", np.sin), ("cos", np.cos)):
        wav = sample(f"{name}{freq:g}.wav", f(2 * np.pi * freq * n / RATE) * 0.5)
        out = render.render(scene([{"sample": wav, "loop_crossfade": 0.0, "loop_phase": 0.0, "ref_distance": 1.0}], pos,
                                  frame_end=270, settings={**PLAIN, "doppler_level": level})).audio
        power = power + np.square(out / 0.5).sum(axis=1)
    return np.sqrt(np.interp(t, np.arange(len(power)) / RATE - LEAD_S, power))


def radiated(mach: float) -> float:
    """Energy radiated in all directions per second of the source, against the same source at rest: the mean
    over the sphere of pressure squared times the time in which the listener there receives it."""
    x = (np.arange(200000) + 0.5) / 100000 - 1.0  # cosine of the angle to the direction of motion
    return float(np.mean((1.0 - mach * x) ** -4 * (1.0 - mach * x)))


def stop_click(v: float, level: float, smooth: bool) -> float:
    """Highest output above 800 Hz around a dead stop 10 m away, against the steady tone (100 Hz); dB."""
    frames = np.arange(181) / 30
    x = np.minimum(frames - 3.0, 0.0) * v - 10.0
    pos = np.stack([0 * x, -x, 0 * x], axis=1)[:, None, :]
    wav = sample("tone.wav", np.sin(2 * np.pi * 100 * np.arange(RATE) / RATE) * 0.5)
    points, geometry.MACH_POINTS = geometry.MACH_POINTS, geometry.MACH_POINTS if smooth else 1
    out = render.render(scene([{"sample": wav, "loop_crossfade": 0.0}], pos, frame_end=180,
                              settings={**PLAIN, "doppler_level": level})).audio[:, 0]
    geometry.MACH_POINTS = points
    high, k = sosfiltfilt(butter(8, 800, "high", fs=RATE, output="sos"), out), int((3 + 10 / C) * RATE)
    return db(np.abs(high[k - 2400:k + 2400]).max() / np.abs(out[k + 4800:k + 24000]).max())


def seam_tick(freq: float, cyclic: bool) -> float:
    """Highest deviation from a pure tone in 3 s of a seamless loop of 1 s, against the tone; dB."""
    wav = sample("seam.wav", np.sin(2 * np.pi * freq * np.arange(RATE) / RATE) * 0.5)
    seamless, signals.seamless = signals.seamless, signals.seamless if cyclic else lambda params: False
    out = render.render(scene([{"sample": wav, "loop_crossfade": 0.0, "loop_phase": 0.0, "ref_distance": 1.0}],
                              np.array([[0.0, 1.0, 0.0]]), frame_end=120, settings=PLAIN)).audio[RATE // 2:-RATE // 2, 0]
    signals.seamless = seamless
    x = np.exp(2j * np.pi * freq * np.arange(len(out)) / RATE)
    basis = np.stack([x.real, x.imag], axis=1)
    fit = np.linalg.lstsq(basis, out, rcond=None)[0]
    return db(np.abs(out - basis @ fit).max() / np.hypot(*fit))


def db(x):
    return 20 * np.log10(x)


t = np.arange(-1.2, 2.2, 0.002)
rows = []
for name, v, beside, freq in (("car, 30 m/s, 4 m beside", 30.0, 4.0, 200.0), ("the same, 1 kHz", 30.0, 4.0, 1000.0),
                              ("train, 80 m/s, 10 m", 80.0, 10.0, 200.0), ("racer, 170 m/s, 8 m", 170.0, 8.0, 200.0),
                              ("the same, 1 kHz", 170.0, 8.0, 1000.0), ("jet, 250 m/s, 100 m", 250.0, 100.0, 200.0)):
    exact = np.abs(monopole(t, v, beside, freq))
    levels = {x: db(engine(t, v, beside, freq, x)) for x in (0.0, 0.5, 1.0)}
    err = [levels[x] - db(exact) for x in levels]
    rows.append([name, f"{v / C:.2f}", f"{freq:g}"] + [f"{e.min():+.2f} to {e.max():+.2f}" for e in err])
    if (v, freq) == (170.0, 200.0):
        shown = db(exact), levels
print("1. Level of the engine minus the exact field, over 3.4 s around the pass (dB)\n")
print(table(["Pass", "Mach", "Hz", "no level change", "1 / (1 - M)", "1 / (1 - M)^2, the engine's"], rows))

rows = []
for name, v in (("walking, 1.5 m/s", 1.5), ("cycling, 8 m/s", 8.0), ("car in town, 14 m/s", 14.0), ("car, 30 m/s", 30.0),
                ("train, 80 m/s", 80.0), ("racer, 170 m/s", 170.0), ("jet, 250 m/s", 250.0)):
    m = np.array([v / C])
    (ahead, send), (behind, _) = motion_gains(m, m, 1.0), motion_gains(-m, m, 1.0)
    rows.append([name, f"{v / C:.3f}", f"{db(ahead[0]):+.1f}", f"{db(behind[0]):+.1f}", f"{db(ahead[0] / behind[0]):.1f}",
                 f"{db(send[0]):+.2f}", f"{10 * np.log10(radiated(v / C)):+.2f}"])
print("\n2. The level change (dB)\n")
print(table(["Source", "Mach", "ahead", "behind", "contrast", "reverb send", "radiated energy"], rows))

rows = []
for name, v, beside in (("car, 30 m/s, 4 m beside", 30.0, 4.0), ("racer, 170 m/s, 8 m", 170.0, 8.0),
                        ("jet, 250 m/s, 100 m", 250.0, 100.0)):
    tt = np.arange(-8.0, 12.0, 0.0005)
    tau = emission_time(tt, v, beside)
    r = C * (tt - tau)
    toward = -v * v * tau / (C * r)
    row = [name]
    for level in (0.0, 1.0):
        x = db(motion_gains(toward, np.abs(toward), level)[0] / r)
        k = int(np.argmax(x))
        near = tt[x > x[k] - 10.0]
        row += [f"{(tt[k] - beside / C) * 1000:.0f}", f"{tt[k] - near[0]:.3f}", f"{near[-1] - tt[k]:.3f}"]
    rows.append(row)
print("\n3. When the pass is loudest (ms against the arrival of the sound emitted beside the listener), and the time\n"
      "before and after that within 10 dB (s)\n")
print(table(["Pass", "without: loudest", "rise", "fall", "with: loudest", "rise", "fall"], rows))

rows = [[f"{v:g}", f"{stop_click(v, 0.0, True):.1f}", f"{stop_click(v, 1.0, False):.1f}", f"{stop_click(v, 1.0, True):.1f}"]
        for v in (15.0, 50.0, 170.0)]
print("\n4. A source that stops dead: output above 800 Hz against its 100 Hz tone (dB)\n")
print(table(["Speed (m/s)", "no level change", "level change stepped", "averaged over 10 ms (the engine's)"], rows))

rows = [[f"{f:g}", f"{seam_tick(f, False):.0f}", f"{seam_tick(f, True):.0f}"] for f in (200.0, 1000.0, 5000.0)]
print("\n5. Seam of a loop with loop_crossfade 0: highest deviation from the tone (dB)\n")
print(table(["Tone (Hz)", "resampled as a sound of its own (until 0.1.3)", "resampled as a cycle (the engine's)"], rows))

exact, levels = shown
fig, ax = plt.subplots(figsize=(8, 4.2))
ref = exact.max()
ax.plot(t, exact - ref, color="#c3c2b7", lw=6, label="exact field of a moving source")
ax.plot(t, levels[1.0] - ref, color="#2a78d6", lw=2, label="engine")
ax.plot(t, levels[0.0] - ref, color="#eb6834", lw=2, label="engine without the level change")
ax.set(xlim=(-0.6, 1.2), ylim=(-50, 3), xlabel="time from the pass (s)", ylabel="level (dB)",
       title="A racer at 170 m/s passes 8 m beside the listener")
ax.grid(color="#e1e0d9", lw=0.6)
ax.set_axisbelow(True)
ax.spines[["top", "right"]].set_visible(False)
ax.legend(frameon=False, loc="upper right")
save(fig, "e22_source_motion.png")
