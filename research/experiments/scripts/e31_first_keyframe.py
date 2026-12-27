"""E31: a motion that starts at full speed with the first keyframe. (1) What is heard until the first sound of the moving
source arrives: pitch and level with the source standing still before the shot, as Blender has it, and with its motion
followed straight back (soundstage/blender/runup.py), against a source that was on its way before. (2) Which motions
count as such. (3) Where the body of a vehicle is placed for the rays to its sound, and whether it is in their way.
"""

from __future__ import annotations

import matplotlib
import numpy as np
from scipy.signal import hilbert

from soundstage.blender import heard, runup

from common import RATE, render, sample, save, scene, sine, table

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

C, FPS, PAD_S, SECONDS = 343.0, 30, 3, 3
SETTINGS = {"panner": "amplitude", "pan_reference": "camera", "air_absorption": 0.0, "cull_db": None, "speed_of_sound": C}
EDGE_S = 0.03
"""Left out at the start of the shot and around the jump: the window that the pitch is measured over."""
CAR, BESIDE_M, FROM_M = (4.5, 1.8), 15.0, 300.0
SOUND, WARM, MUTED, GRID = "#2a78d6", "#eb6834", "#6b6a65", "#e4e3de"


def line(speed: float, at: float, beside: float, slowing: float = 0.0):
    """Along a road ``beside`` the camera, ``at`` metres before the nearest point at the first frame."""
    return lambda t: np.stack([speed * t - 0.5 * slowing * t ** 2 - at, 0 * t + beside, 0 * t], axis=1)


def circle(speed: float, radius: float, away: float):
    """Around a point ``away`` in front of the camera, coming towards it at the first frame."""
    return lambda t: np.stack([radius * np.cos(speed * t / radius), away - radius * np.sin(speed * t / radius), 0 * t], axis=1)


CASES = {  # name: the motion in seconds from the first frame on
    "car, 24 m/s, 124 m away": line(24.0, 120.0, 30.0),
    "car braking at 5 m/s²": line(24.0, 120.0, 30.0, slowing=5.0),
    "racer, 170 m/s, 300 m away": line(170.0, 300.0, 30.0),
    "car in a curve of 50 m, 20 m/s, 150 m away": circle(20.0, 50.0, 150.0),
    "drone in a circle of 3 m, 9 m/s, 6 m away": circle(9.0, 3.0, 6.0),
    "walker, 1.4 m/s, 5 m away": line(1.4, 4.0, 3.0),
}


def played(track: np.ndarray, tone: str) -> np.ndarray:
    """What the camera hears of a tone on the way ``track``, which begins ``PAD_S`` before the shot."""
    s = scene([{"id": "it", "sample": tone, "mode": "loop"}], track[:, None], frame_end=SECONDS * FPS, fps=FPS,
              first=1 - PAD_S * FPS, settings=SETTINGS)
    return render.render(s).audio[:, 0]


def pitch_and_level(x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Frequency (Hz) and level (dB) of a tone over time, over windows of about 20 ms."""
    z = hilbert(x)
    window = np.hanning(961) / np.hanning(961).sum()
    turns = np.convolve(np.gradient(np.unwrap(np.angle(z))), window, "same") * RATE / (2 * np.pi)
    return turns, 20 * np.log10(np.convolve(np.abs(z), window, "same") + 1e-12)


def until_the_first(motion) -> float:
    """When the sound arrives that the source emits at the first frame."""
    return float(np.linalg.norm(motion(np.zeros(1))[0]) / C)


def main() -> None:
    t = np.arange(-PAD_S * FPS, SECONDS * FPS + 1) / FPS
    first = PAD_S * FPS
    tone = sample("tone.wav", sine(1000.0, 4.0))
    rows, shown = [], {}
    for name, motion in CASES.items():
        true = motion(t)
        still = motion(np.maximum(t, 0.0))
        positions, full = runup.continued(still[:first + 1, None], still[first + 1:first + 3, None], 1, first)
        back = np.concatenate([positions[:, 0], still[first + 1:]])
        assert full[0], name
        arrives = until_the_first(motion)
        a, b = int(EDGE_S * RATE), int((arrives - EDGE_S) * RATE)
        b = max(b, a + 1)
        wanted = pitch_and_level(played(true, tone))
        row = [name, f"{arrives:.3f}"]
        for track in (still, back):
            got = pitch_and_level(played(track, tone))
            cents, level = 1200 * np.log2(got[0] / wanted[0])[a:b], (got[1] - wanted[1])[a:b]
            if arrives < 3 * EDGE_S:
                row += ["–", "–"]
            else:
                row += [f"{cents[np.argmax(np.abs(cents))]:+.1f}", f"{level[np.argmax(np.abs(level))]:+.2f}"]
            shown.setdefault(name, []).append(got[0])
        emitted = (t >= -arrives * 1.5 - 1 / FPS) & (t <= 0)
        rows.append([*row, *(f"{np.linalg.norm(x - true, axis=1)[emitted].max():.2f}" for x in (still, back))])
        shown[name].append(wanted[0])
    print("(1) until the first sound of the moving source arrives: the largest error against a source on its way before\n")
    print(table(["motion", "arrives (s)", "stands still: pitch (cents)", "level (dB)", "followed back: pitch (cents)", "level (dB)",
                 "stands still: place (m)", "followed back: place (m)"], rows))

    print("\n(2) which motions are followed back; way in the first two frames\n")
    rows = []
    x = np.maximum(t, 0.0)
    ease = np.clip(t / SECONDS, 0.0, 1.0)
    for name, way in {
        "keys with straight lines between them, 24 m/s": 24.0 * x,
        "Blender's own keys, which ease in: 72 m in 3 s": 72.0 * (3 * ease ** 2 - 2 * ease ** 3),
        "a car pulling away at 5 m/s²": 2.5 * x ** 2,
        "a fall": 4.905 * x ** 2,
        "a throw straight up at 10 m/s": 10.0 * x - 4.905 * x ** 2,
        "a car braking at 10 m/s² from 10 m/s": 10.0 * x - 5.0 * x ** 2,
        "a step from key to key": np.where(t > 0, 5.0, 0.0),
    }.items():
        track = np.stack([way, 0 * way, 0 * way], axis=1)[:, None]
        full = runup.continued(track[:first + 1], track[first + 1:first + 3], 1, first)[1][0]
        one, two = np.diff(way)[first:first + 2]
        rows.append([name, f"{one:.3f}", f"{two:.3f}", "yes" if full else "no"])
    print(table(["motion", "first frame (m)", "second (m)", "followed back"], rows))

    print(f"\n(3) a car of {CAR[0]} x {CAR[1]} m that comes by {BESIDE_M:.0f} m beside the camera, from {FROM_M:.0f} m away\n")
    print(table(["speed (m/s)", "body ahead of its sound, 100 m away (m)", "in its way (s)", "until the car is heard from (m)",
                 "solved: ahead (m)", "in its way (s)"], [own_body(v) for v in (15.0, 30.0, 40.0, 60.0, 100.0, 170.0)]))
    figure(shown)


def own_body(speed: float) -> list:
    """A body at the time at which the sound now heard would have left it if it had been where it is now, as the bake placed
    it up to 0.2.0, and at the time found by ``heard.retarded_positions``; relative to the source in its middle."""
    listener, rate = np.zeros(3), 10.0
    t = np.arange(0.0, 2 * FROM_M / speed + 1.0, 1 / rate)
    x = np.stack([speed * t - FROM_M, 0 * t + BESIDE_M, 0 * t], axis=1)
    ahead, solved, distance = [], [], []
    for k in range(int(1.5 * FROM_M / C * rate), len(t)):  # from when on its sound arrives
        source = emitted_at(speed, t[k])
        once = speed * (t[k] - np.linalg.norm(x[k] - listener) / C) - FROM_M
        there = heard.retarded_positions(t[:k + 1], x[:k + 1, None], listener, C)[0][0, 0]
        ahead.append(once - source)
        solved.append(there - source)
        distance.append(-source)
    ahead, solved, distance = np.array(ahead), np.array(solved), np.array(distance)
    hidden, still = (np.array([in_the_way(-d, a) for d, a in zip(distance, way)]) for way in (ahead, solved))
    last = np.hypot(distance[hidden], BESIDE_M).min() if hidden.any() else None
    at = np.argmin(np.abs(np.hypot(distance, BESIDE_M) - 100.0) + 1e9 * (distance < 0))
    return [f"{speed:.0f}", f"{ahead[at]:.1f}", f"{hidden.sum() / rate:.1f}", "–" if last is None else f"{last:.0f}",
            f"{np.abs(solved).max():.3f}", f"{still.sum() / rate:.1f}"]


def emitted_at(speed: float, t: float) -> float:
    """Where on its road the car was when it emitted what is heard at ``t`` (closed form)."""
    here, m = speed * t - FROM_M, speed / C
    away = (np.sqrt(here ** 2 + (1 - m ** 2) * BESIDE_M ** 2) - m * here) / (1 - m ** 2)
    return here - m * away


def in_the_way(source: float, ahead: float) -> bool:
    """Whether a body whose middle is ``ahead`` of the source cuts the line from the source to the camera. One around the
    source never does (docs/spec/signal-model.md, occlusion)."""
    half = CAR[0] / 2
    if abs(ahead) <= half:
        return False
    along = np.linspace(0.0, 1.0, 20001)  # from the source to the camera
    return bool(np.any((np.abs(along * source + ahead) < half) & (along * BESIDE_M < CAR[1] / 2)))


def figure(shown: dict) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 3.8), layout="constrained")
    for ax, name in zip(axes, ("car, 24 m/s, 124 m away", "racer, 170 m/s, 300 m away")):
        still, back, true = shown[name]
        at = np.arange(len(true)) / RATE
        ok = (at > 0.02) & (at < 1.8)
        for y, color, label, lw in ((back, SOUND, "followed back", 3.0), (still, WARM, "stands still before the shot", 2.0),
                                    (true, "#0b0b0b", "on its way before the shot", 0.9)):
            ax.plot(at[ok], y[ok], color=color, lw=lw, label=label)
        ax.set_title(name, loc="left", fontsize=11, color="#0b0b0b")
        ax.set_xlabel("time in the shot (s)", color=MUTED)
        ax.set_ylabel("a tone of 1 kHz is heard at (Hz)", color=MUTED)
        ax.grid(color=GRID, lw=0.6)
        ax.set_axisbelow(True)
        ax.tick_params(colors=MUTED)
        for side in ax.spines.values():
            side.set_visible(False)
    axes[0].legend(frameon=False, loc="lower right")
    save(fig, "e31_first_keyframe.png")


if __name__ == "__main__":
    main()
