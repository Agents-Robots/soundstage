"""E30: a source faster than sound. (1) The engine against the sound field of straight flights, an acceleration through
the speed of sound and a moving listener, computed the other way round: every emitted sample is put where it is
received, so nothing has to be solved. The same with one solution of the retarded time, as for slower sources. (2) When
and where the Mach cone passes, against its closed form. (3) Pitch and level of both sounds that are heard at once. (4) The
sonic boom's law against published examples for aircraft and the law for bullets. (5) The boom's samples against
the wave they stand for, and the boom in the mix. (6) What it costs.
"""

from __future__ import annotations

import time

import matplotlib
import numpy as np

from soundstage.engine import boom
from soundstage.engine.boom import AIR_PA, SHAPE, Boom
from soundstage.engine.branches import Cone
from soundstage.engine.control import CONTROL_STEP, ControlGrid
from soundstage.engine.geometry import SceneGeometry
from soundstage.engine.propagation import LIMITED_S, read_delays

from common import RATE, frequency, listener_at, render, rms_db, sample, save, scene, table

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

C, FPS, SECONDS = 343.0, 60, 6.0
PLAIN = {"panner": "amplitude", "pan_reference": "camera", "air_absorption": 0.0, "cull_db": None, "speed_of_sound": C}
MIDDLE = np.sqrt(0.5)  # of the amplitude panner
FINE = 4 * RATE
"""Rate at which the reference emits."""
HALF = 48
"""Half length of its interpolation kernel in samples: a low-pass at 20 kHz."""
FLOORS = 0.75, 0.25, 0.5
"""|1 - M| below which the engine holds the level of a source: its own Mach number less the first, between the others."""
TONES = np.random.default_rng(5).integers(100, 5000, 40).astype(float)
PHASES = np.random.default_rng(6).uniform(0.0, 2.0 * np.pi, 40)
PSF_PA = 47.88
"""One pound per square foot."""
SOUND, WARM, MUTED, GRID = "#2a78d6", "#eb6834", "#6b6a65", "#e4e3de"


def dry(e: np.ndarray) -> np.ndarray:
    """What the source emits: 40 tones of whole Hz, so a loop of 1 s."""
    return 0.05 * sum(np.sin(2.0 * np.pi * f * e + p) for f, p in zip(TONES, PHASES))


def line(mach: float, beside: float, at: float = 3.0):
    return lambda t: np.stack([0 * t, mach * C * (t - at), 0 * t + beside], axis=1)


def accelerating(t: np.ndarray) -> np.ndarray:
    """Mach 0.2 at first, Mach 1 at 2.3 s, Mach 1.8 where it passes the listener at 4.5 s."""
    return np.stack([0 * t, C * (0.2 * t + 0.175 * t ** 2 - 4.5), 0 * t + 100.0], axis=1)


CASES = {  # name: (source, listener, first emission, s: the bake's, or before what can be heard)
    "at rest, 112 m": (lambda t: np.stack([0 * t, 0 * t + 50.0, 0 * t + 100.0], axis=1), None, 0.0),
    "Mach 0.6, 100 m beside": (line(0.6, 100.0), None, 0.0),
    "Mach 1.5, 100 m beside": (line(1.5, 100.0), None, -40.0),
    "Mach 2, 5 m beside": (line(2.0, 5.0), None, -40.0),
    "Mach 2.9, 60 m beside": (line(2.9, 60.0), None, -40.0),
    "through Mach 1, 100 m beside": (accelerating, None, 0.0),
    "Mach 1.5, listener at 80 m/s": (line(1.5, 100.0), lambda t: np.stack([0 * t, 80.0 * t, 0 * t], axis=1), -40.0),
}


def scattered(place, ears, first: float) -> np.ndarray:
    """The sound at the listener: every emission since ``first`` at the time it is received, with the level of its
    distance and motion, times the stretch of time (which turns the sum into the sound's own amplitude)."""
    n, step, h = int(SECONDS * RATE), 1.0 / FINE, 1e-6
    y = np.zeros(n + 4 * HALF)

    def received(e):
        s, r = place(e), e
        for _ in range(60 if ears else 1):
            r = e + np.linalg.norm(s - (ears(r) if ears else 0.0), axis=1) / C
        return r

    for a in np.arange(first, SECONDS, 0.5):
        e = a + np.arange(FINE // 2) * step
        r, stretch = received(e), (received(e + h) - received(e - h)) / (2.0 * h)
        away = (ears(r) if ears else np.zeros((len(e), 3))) - place(e)
        dist = np.linalg.norm(away, axis=1)
        velocity = (place(e + h) - place(e - h)) / (2.0 * h) / C
        toward = np.einsum("ni,ni->n", away, velocity) / dist
        floor = np.clip(np.linalg.norm(velocity, axis=1) - FLOORS[0], *FLOORS[1:])
        w = dry(e) * np.sign(1.0 - toward) / np.maximum(np.abs(1.0 - toward), floor) ** 2
        w *= np.abs(stretch) * step * RATE / np.maximum(dist, 1.0)
        x = r * RATE + 2 * HALF
        ok = (x > HALF) & (x < n + 3 * HALF)
        x, w = x[ok], w[ok]
        k0 = np.floor(x).astype(np.int64)
        for k in range(-HALF + 1, HALF + 1):
            off = k0 + k - x
            window = np.where(np.abs(off) < HALF, 0.5 + 0.5 * np.cos(np.pi * off / HALF), 0.0)
            y += np.bincount(k0 + k, w * np.sinc(off * 5 / 6) * 5 / 6 * window, minlength=len(y))[:len(y)]
    return y[2 * HALF:2 * HALF + n] * MIDDLE


def flight(place, ears=None, *, sound=None, settings=None, **source):
    """The scene file of a flight, a baked position per frame."""
    end = int(SECONDS * FPS)
    t = np.arange(end + 1) / FPS
    params = {"sample": sound or SAMPLE, "loop_crossfade": 0.0, "loop_phase": 0.0, "ref_distance": 1.0, **source}
    return scene([params], place(t)[:, None, :], frame_end=end, fps=FPS, settings={**PLAIN, **(settings or {})},
                 listener=listener_at(ears(t)) if ears else None)


def single_path(shot) -> np.ndarray:
    """The render with one solution of the retarded time, found as for a slower source."""
    paths, SceneGeometry.paths = SceneGeometry.paths, lambda self, track, doppler=1.0: [self.path(track)]
    out = render.render(shot).audio[:, 0]
    SceneGeometry.paths = paths
    return out


def held(geo: SceneGeometry) -> np.ndarray:
    """Control points at which a sound would have to be played at more than 4 times its speed."""
    out = np.zeros(len(geo.t), dtype=bool)
    for path in geo.paths(0):
        mirror = geo.t if path.backwards else None
        wanted = 2.0 * geo.t - path.tau if path.backwards else path.tau
        played = read_delays(path.tau, CONTROL_STEP / RATE, path.jumps, k=1.0, tau0=0.0, sync=False, mirror=mirror)
        out |= path.audible & (wanted - played.centre > LIMITED_S)
    return out


def level(x: np.ndarray) -> str:
    return "silent" if np.abs(x).max() < 1e-7 else f"{rms_db(x):.1f}"


def geometry(shot) -> SceneGeometry:
    return SceneGeometry(shot, ControlGrid(0, int(SECONDS * RATE) // CONTROL_STEP + 1, RATE))


def compare() -> dict:
    """Part 1; the sounds of the case in the figure."""
    rows, shown = [], {}
    t = np.arange(int(SECONDS * RATE)) / RATE
    for name, (place, ears, first) in CASES.items():
        shot = flight(place, ears)
        want, out, single = scattered(place, ears, first), render.render(shot).audio[:, 0], single_path(shot)
        geo = geometry(shot)
        found = geo.arrivals(0)
        starts = [x for b in (found.branches if found else []) for x in (b.received[0], b.received[-1]) if 0 < x < SECONDS]
        clear = (t > 0.05) & (t < SECONDS - 0.05)
        for x in starts:
            clear &= np.abs(t - x) > 0.05
        fast = held(geo)
        clear &= np.repeat(np.convolve(fast, np.ones(5), "same") == 0, CONTROL_STEP)[:len(t)]
        cone = min((c.received_s for c in geo.cones(0)), default=0.0)
        if first == 0.0:  # what was emitted before the bake is unknown
            clear &= t > np.linalg.norm(place(np.zeros(1))) / C + 0.05
        before, after = clear & (t < cone), clear & (t > cone)
        row = [name, f"{cone:.3f}" if cone else "–", f"{fast.sum() * CONTROL_STEP / RATE:.3f}"]
        row += [level(x[before]) if cone else "–" for x in (want, out, single)]
        row += [level(want[after])]
        for x in (out, single):
            gone = not np.abs(x[after]).max()
            row += ["silent", "0"] if gone else [f"{rms_db(x[after]) - rms_db(want[after]):+.3f}",
                                                 f"{rms_db(x[after] - want[after]) - rms_db(want[after]):.0f}"]
        rows.append(row)
        if name.startswith("Mach 1.5, 100"):
            shown = {"want": want, "out": out, "single": single, "cone": cone, "geo": geo}
    print("1. Before the cone: level (dBFS). After it: level (dBFS), and difference and residual (dB) of the engine and of "
          "one solution\n")
    print(table(["Flight", "cone heard (s)", "rate held (s)", "before: reference", "engine", "one solution", "after: reference", "engine",
                 "residual", "one solution", "residual"], rows))
    return shown


def cones() -> None:
    """Part 2."""
    rows = []
    for mach, beside in ((1.05, 100.0), (1.2, 300.0), (1.5, 100.0), (2.0, 5.0), (2.9, 60.0)):
        cone, = geometry(flight(line(mach, beside, 2.0))).cones(0)
        root = np.sqrt(mach ** 2 - 1.0)
        want = 2.0 + beside / C * root / mach, 2.0 - beside / C / (root * mach), beside * mach / root
        rows.append([f"{mach:g}", f"{beside:g}", f"{want[0]:.4f}", f"{(cone.received_s - want[0]) * 1e6:+.3f}",
                     f"{(want[0] - want[1]) * 1e3:.0f}", f"{(cone.emitted_s - want[1]) * 1e6:+.1f}",
                     f"{want[2]:.1f}", f"{cone.distance_m - want[2]:+.4f}"])
    print("\n2. The cone of a straight flight that passes the listener at 2 s\n")
    print(table(["Mach", "beside (m)", "heard (s)", "error (µs)", "travels (ms)", "emitted, error (µs)", "from (m)",
                 "error (m)"], rows))


def both_sounds() -> None:
    """Part 3: a tone of 1 kHz, straight on (1 m beside), each of the two sounds alone."""
    tone = sample("tone.wav", 0.5 * np.sin(2.0 * np.pi * 1000.0 * np.arange(RATE) / RATE))
    paths, rows = SceneGeometry.paths, []
    for mach in (1.1, 1.2, 1.5, 2.0, 2.5, 2.9):
        row = [f"{mach:g}"]
        for backwards in (True, False):
            SceneGeometry.paths = lambda self, track, doppler=1.0: [
                p for p in paths(self, track, doppler) if p.backwards == backwards]
            shot = flight(line(mach, 1.0, 2.0), sound=tone)
            out = render.render(shot).audio[int(3.9 * RATE):int(4.1 * RATE), 0]
            path, = SceneGeometry.paths(geometry(shot), 0)
            dist = path.distance[4000]
            want = 1000.0 / abs(1.0 - mach if backwards else 1.0 + mach)
            row += [f"{want:.0f}", f"{frequency(out):.1f}",
                    f"{40.0 * np.log10(want / 1000.0):+.1f}",
                    f"{rms_db(out) - 20.0 * np.log10(0.5 * np.sqrt(0.5) * MIDDLE / dist):+.1f}"]
        rows.append(row)
    SceneGeometry.paths = paths
    print("\n3. A tone of 1 kHz that flies past 1 m beside the listener, 2 s later: theory and engine\n")
    print(table(["Mach", "approach, backwards (Hz)", "engine", "level (dB)", "engine", "flight away (Hz)", "engine",
                 "level (dB)", "engine"], rows))


def boom_law() -> None:
    """Part 4."""
    rows = []
    for name, mach, length, height, pv, pg, av, kp, kt, stated in (
            ("supersonic airliner, 14.5 km below it", 1.99, 32.7, 14480.0, 11.6e3, 92.3e3, 295.0, 1.10, 0.85, (74.0, 0.17)),
            ("bomber, 35.1 km to the side", 2.0, 30.0, 35100.0, 6.88e3, 92.3e3, 296.0, 1.42, 0.82, (36.1, 0.19))):
        b = Boom.of(Cone(0.0, 0.0, mach, height * mach / np.sqrt(mach ** 2 - 1.0), np.zeros(3), 0, 0), length, av)
        rows.append([name, f"{stated[0]:g}", f"{b.overpressure_pa / AIR_PA * 2.0 * kp * np.sqrt(pv * pg):.1f}",
                     f"{stated[1]:g}", f"{b.physical_s * kt:.3f}", f"{b.overpressure_pa:.1f}"])
    print("\n4. The boom's law: the examples of TP-1122 with its factors for ground and atmosphere\n")
    print(table(["Aircraft", "stated (Pa)", "ours x factors (Pa)", "stated (s)", "ours x factor (s)", "ours, even air (Pa)"], rows))
    rows = []
    for mach in (1.05, 1.1, 1.2):
        b = Boom.of(Cone(0.0, 0.0, mach, 30.5 * mach / np.sqrt(mach ** 2 - 1.0), np.zeros(3), 0, 0), 19.0, C)
        rows.append([f"{mach:g}", f"{2.0 * b.overpressure_pa:.0f}", f"{20.0 * np.log10(2.0 * b.overpressure_pa / (144.0 * PSF_PA)):+.1f}"])
    print(f"\nA fighter 19 m long, 30.5 m above hard ground, against the strongest boom measured, {144.0 * PSF_PA:.0f} Pa\n")
    print(table(["Mach", "ours x 2 (Pa)", "difference (dB)"], rows))
    rows = []
    for name, diameter, length, mach in (("rifle, 7.8 mm, 30 mm long", 7.8e-3, 30e-3, 2.4), ("rifle, 5.7 mm, 23 mm long", 5.7e-3, 23e-3, 2.6),
                                         ("blunt .50 bullet, 12.7 mm, 19 mm long", 12.7e-3, 19e-3, 1.55)):
        for beside in (2.0, 20.0):
            b = Boom.of(Cone(0.0, 0.0, mach, beside * mach / np.sqrt(mach ** 2 - 1.0), np.zeros(3), 0, 0), length, C)
            whitham = 0.53 * AIR_PA * (mach ** 2 - 1.0) ** 0.125 * beside ** -0.75 * diameter / length ** 0.25
            same = length * (0.53 * diameter / length / SHAPE) ** (4.0 / 3.0)
            rows.append([name, f"{mach:g}", f"{beside:g}", f"{whitham:.0f}", f"{b.overpressure_pa:.0f}",
                         f"{20.0 * np.log10(b.overpressure_pa / whitham):+.1f}", f"{b.physical_s * 1e6:.0f}", f"{same / length:.1f}"])
    print("\nBullets: Whitham's law against ours, and the boom_length_m with which ours gives the same\n")
    print(table(["Bullet", "Mach", "beside (m)", "Whitham (Pa)", "ours (Pa)", "difference (dB)", "duration (µs)", "times its length"], rows))


def smoothed(b: Boom, t: np.ndarray) -> np.ndarray:
    """The N-wave with its shocks spread to tanh: its mean over shifts that are spread like the slope of tanh."""
    half = 0.5 * b.duration_s
    shifts = b.rise_s * np.arctanh((np.arange(20000) + 0.5) / 10000.0 - 1.0)
    return np.array([np.mean(np.where(np.abs(x - shifts) < half, (shifts - x) / half, 0.0)) for x in t])


def boom_samples() -> None:
    """Part 5: the wave alone, with the time between the shocks that its law gives."""
    turbulence, boom.TURBULENCE = boom.TURBULENCE, 1e-15
    silence = sample("silence.wav", np.full(RATE, 1e-9))
    rows = []
    for name, mach, beside, length in (("jet, 15 m long, 100 m beside", 1.5, 100.0, 15.0), ("jet, 300 m beside", 1.2, 300.0, 15.0),
                                       ("rocket, 1 m long, 50 m beside", 2.5, 50.0, 1.0), ("rifle bullet, 5 m beside", 2.4, 5.0, 0.055)):
        shot = flight(line(mach, beside, 2.0), sound=silence, boom_length_m=length, boom_gap_s=0.0, ref_distance=20.0)
        out = render.render(shot).audio[:, 0] / MIDDLE
        cone, = geometry(shot).cones(0)
        b = Boom.of(cone, length, C, 0.0)
        x, middle = b.wave(2 * RATE, RATE, 0.3)
        error = np.abs(x - smoothed(b, (np.arange(len(x)) - middle - 0.3) / (2 * RATE))).max()
        first, last = out.argmax() / RATE, out.argmin() / RATE
        rows.append([name, f"{b.overpressure_pa:.0f}", f"{b.rise_s * 1e6:.0f}", f"{error:.4f}",
                     f"{(0.5 * (first + last) - cone.received_s) * 1e3:+.3f}", f"{b.duration_s * 1e3:.2f}",
                     f"{(last - first) * 1e3:.2f}", f"{b.gain(20.0):.3f}", f"{out.max():.3f}", f"{-out.min():.3f}"])
    boom.TURBULENCE = turbulence
    print("\n5. The boom: its samples against the wave (error in shares of the shock), and in the mix at ref_distance 20 m\n")
    print(table(["What", "Pa", "T (µs)", "error", "middle − cone (ms)", "duration (ms)", "in the mix", "gain", "highest", "lowest"], rows))


def cost() -> None:
    """Part 6."""
    rows = []
    for name, place, more in (("Mach 0.6", line(0.6, 100.0), {}), ("Mach 1.5", line(1.5, 100.0), {}),
                              ("Mach 1.5 with boom", line(1.5, 100.0), {"boom_length_m": 15.0})):
        shot = flight(place, **more)
        render.render(shot)
        times = []
        for _ in range(5):
            t0 = time.perf_counter()
            render.render(shot, workers=1)
            times.append(time.perf_counter() - t0)
        rows.append([name, f"{np.median(times) * 1e3:.0f}"])
    print(f"\n6. Render of one source, {SECONDS:g} s, one thread (ms)\n")
    print(table(["Flight", "median of 5"], rows))


def figure(shown: dict) -> None:
    t = np.arange(len(shown["out"])) / RATE
    fig, (top, below) = plt.subplots(1, 2, figsize=(12.4, 4.3), layout="constrained")
    for b, color, name in zip(sorted(shown["geo"].arrivals(0).branches, key=lambda b: b.backwards), (SOUND, WARM),
                              ("flying away", "approaching: heard backwards")):
        ok = (b.received > 0) & (b.received < SECONDS)
        top.plot(b.received[ok], b.emitted[ok], color=color, lw=2, label=name)
    top.set(xlabel="heard at (s)", ylabel="emitted at (s)", title="Mach 1.5, passing 100 m beside the listener at 3 s", ylim=(-1.0, 4.5))
    size = int(0.02 * RATE)
    centre = t[:len(t) // size * size].reshape(-1, size).mean(axis=1)
    for key, color, name, lw in (("single", MUTED, "with one solution", 1.4), ("out", SOUND, "engine", 3.0), ("want", "#0b0b0b", "reference", 0.9)):
        x = shown[key][:len(t) // size * size].reshape(-1, size)
        level = 10.0 * np.log10(np.maximum(np.mean(x * x, axis=1), 1e-20))
        below.plot(centre, np.where(level > -150.0, level, np.nan), color=color, lw=lw, label=name)
    below.set(xlabel="heard at (s)", ylabel="level (dBFS, 20 ms)", title="Its level", ylim=(-75.0, -15.0))
    for ax, place in ((top, "center right"), (below, "upper right")):
        ax.axvline(shown["cone"], color=MUTED, lw=0.8, ls=":")
        ax.annotate("the cone passes", (shown["cone"], ax.get_ylim()[0]), (-4, 6), textcoords="offset points", ha="right",
                    color=MUTED, fontsize=9)
        ax.set_xlim(2.0, SECONDS)
        ax.grid(color=GRID, lw=0.6)
        ax.spines[["top", "right"]].set_visible(False)
        ax.tick_params(colors=MUTED)
        ax.title.set_fontsize(11)
        ax.legend(frameon=False, fontsize=9, loc=place)
    save(fig, "e30_faster_than_sound.png")


SAMPLE = sample("tones.wav", dry(np.arange(RATE) / RATE))
if __name__ == "__main__":
    drawn = compare()
    cones()
    both_sounds()
    boom_law()
    boom_samples()
    cost()
    figure(drawn)
