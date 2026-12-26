"""E26: the reflection from the ground. (1) The spherical-wave coefficient against the solution of the
wave equation, and how large it gets. (2) The filter bank against the coefficient, by its number of poles.
(3) Rendered noise over asphalt, gravel road and grass against the formula. (4) What the turbulence of the
air leaves of the interference, and where its strength comes from. (5) The level that culling and the far
field assume. (6) How much louder or quieter sounds get. (7) What it costs in the render and in the bake.
"""

from __future__ import annotations

import re
import subprocess
import sys
import time

import matplotlib
import numpy as np
from scipy.integrate import quad, quad_vec
from scipy.signal import csd, welch
from scipy.special import j0

from soundstage.blender.schema import GROUNDS
from soundstage.engine import geometry, ground, signals

from common import RATE, REPO, listener_at, render, sample, save, scene, table

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

C = 343.0
EARS = 1.7
KINDS = {name: GROUNDS[name] for name in ("snow", "moss", "soil", "grass", "gravel", "dirt", "asphalt", "water")}
PLAIN = {"pan_reference": "camera", "panner": "amplitude", "air_absorption": 0.0, "cull_db": None, "detail_voices": None}
RENDERS = [("asphalt", (0, 10, 1.0)), ("dirt", (3, 5, 1.0)), ("grass", (0, 20, 0.5)), ("grass", (0, 50, 0.5))]
TERRAIN = """
import bpy, random
bpy.ops.wm.read_factory_settings(use_empty=True)
scene, rng = bpy.context.scene, random.Random(26)
scene.frame_end = 300
scene["sfx_settings"] = {{"ground": {ground!r}, "cull_db": None, "detail_voices": None}}
bpy.ops.mesh.primitive_grid_add(x_subdivisions=700, y_subdivisions=700, size=400)
for v in bpy.context.object.data.vertices:
    v.co.z = rng.uniform(-0.05, 0.05)
camera = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
camera.location, camera.rotation_euler = (0, 0, 1.7), (1.57, 0, 0)
scene.collection.objects.link(camera)
scene.camera = camera
for i in range({count}):
    car = bpy.data.objects.new(f"Car{{i}}", None)
    scene.collection.objects.link(car)
    car["sfx"] = {{"sample": {sample!r}, "mode": "loop"}}
    for frame in (1, 300):
        car.location = rng.uniform(-90, 90), rng.uniform(-90, 90), 0.6
        car.keyframe_insert("location", frame=frame)
"""
"""Run in Blender: sources that move over rough ground of 489,000 faces, 10 s."""
SOUND, PAPER, WARM, MUTED, GRID = "#2a78d6", "#1baf7a", "#eb6834", "#6b6a65", "#e4e3de"


def ways(source: float, ears: float, distance: float) -> tuple[float, float]:
    """Lengths of the direct way and the one by the ground (m)."""
    return np.hypot(distance, source - ears), np.hypot(distance, source + ears)


def exact(f: float, resistivity: float, distance: float, height: float) -> complex:
    """The coefficient from the solution of the wave equation over an impedance plane: the image source plus a
    line of sources below it, at complex depths (``height``: of source and listener together)."""
    k, b, r2 = 2.0 * np.pi * f / C, np.conj(ground.admittance(f, resistivity)), np.hypot(distance, height)

    def line(q):
        r = np.sqrt(distance ** 2 + (height + 1j * q) ** 2 + 0j)
        r = -r if r.imag < 0 else r
        return np.exp(-k * b * q + 1j * k * (r - r2)) / r

    end = 60.0 / (k * b.real)
    total, _ = quad_vec(line, 0.0, end, limit=20000, epsabs=1e-9, epsrel=1e-8, points=[distance] if distance < end else None)
    return np.conj(1.0 - 2.0 * k * b * r2 * total)


def coefficient() -> None:
    rows, freqs = [], (63.0, 250.0, 1000.0, 4000.0)
    for name, flow in KINDS.items():
        row = [f"{name}, {flow:g}"]
        for source, distance in ((0.3, 10.0), (1.0, 10.0), (1.0, 50.0), (3.0, 3.0)):
            _, r2 = ways(source, EARS, distance)
            off = [abs(ground.reflection_coefficient(f, flow, r2, (source + EARS) / r2, C) - exact(f, flow, distance, source + EARS))
                   for f in freqs]
            row.append(f"{20 * np.log10(max(off)):.0f}")
        rows.append(row)
    print("\n## Coefficient against the exact solution: largest difference at 63, 250, 1000 and 4000 Hz (dB re 1)\n")
    print(table(["ground, kPa s/m^2", "0.3 m high, 10 m away", "1 m, 10 m", "1 m, 50 m", "3 m, 3 m"], rows))

    f, rows = np.geomspace(20, 20000, 300), []
    for title, sources, ears, distances in (("source 0.3 m and higher, ears 1 m and higher, up to 300 m", (0.3, 1, 3, 10), (1, 1.7, 5), (2, 5, 10, 50, 100, 300)),
                                            ("source and ears from 0.05 m on, up to 1000 m", (0.05, 0.3, 1, 3, 10), (0.3, 1, 1.7, 5), (2, 5, 10, 50, 100, 300, 1000))):
        most = (0.0,)
        for name, flow in KINDS.items():
            for hs in sources:
                for hl in ears:
                    for d in distances:
                        r1, r2 = ways(hs, hl, d)
                        q = np.abs(ground.reflection_coefficient(f, flow, r2, (hs + hl) / r2, C))
                        most = max(most, (q.max(), name, hs, hl, d, f[q.argmax()]))
        rows.append([title, f"{most[0]:.2f}", f"{most[1]}, {most[2]:g} m, {most[3]:g} m, {most[4]:g} m, {most[5]:.0f} Hz"])
    print("\n## Largest coefficient\n")
    print(table(["places", "|Q|", "ground, heights of source and ears, distance, frequency"], rows))


def bank() -> None:
    f, rows = np.geomspace(31.5, 18000, 400), []
    for poles in (6, 8, 10, 12):
        ground.POLES = poles
        fitted, row, largest = ground.PoleBank(RATE), [f"{poles}"], 0.0
        for d in (5.0, 10.0, 50.0, 300.0):
            errors, levels = [], []
            for hs in (0.3, 1.0, 3.0):
                for hl in (1.0, 1.7, 5.0):
                    r1, r2 = ways(hs, hl, d)
                    turn = r1 / r2 * np.exp(-2j * np.pi * f * (r2 - r1) / C)
                    for flow in KINDS.values():
                        q = ground.reflection_coefficient(f, flow, r2, (hs + hl) / r2, C)
                        gains = fitted.fit(ground.reflection_coefficient(fitted.freqs, flow, r2, (hs + hl) / r2, C)[None])[0]
                        got = fitted.basis(f) @ gains
                        errors.append(np.abs((got - q) * turn) ** 2)
                        levels.append(20 * np.log10(np.abs(1 + got * turn) / np.abs(1 + q * turn)))
                        largest = max(largest, np.abs(gains).max())
            row.append(f"{10 * np.log10(np.mean(errors)):.1f} / {np.percentile(np.abs(levels), 95):.2f}")
        rows.append([*row, f"{largest:.0f}"])
    ground.POLES = 10
    print("\n## Filter bank: rms error (dB re the direct sound) / level error of the sum, 95 % (dB), at 31.5 Hz to 18 kHz\n")
    print(table(["poles", "5 m", "10 m", "50 m", "300 m", "largest gain"], rows))


def standing(frames: int) -> np.ndarray:
    return listener_at(np.tile([0.0, 0.0, EARS], (frames, 1)))


def noise(seconds: float) -> str:
    return sample("noise.wav", 0.2 * np.random.default_rng(1).standard_normal(int(seconds * RATE)))


def pair(name: str, at, flow: float, frames: int = 119, **settings):
    """The renders without and with the ground, both channels together, once they have settled."""
    out = []
    for plane in (None, (0.0, 0.0, 1.0, 0.0, flow)):
        s = scene([{"sample": name, "mode": "loop"}], [at], frame_end=frames, listener=standing(frames + 1),
                  settings={**PLAIN, **settings}, ground=plane)
        out.append(render.render(s).audio.sum(axis=1)[RATE // 2:])
    return out


def formula(f, flow: float, at) -> np.ndarray:
    """What the ground makes of the direct sound: 1 + Q r1/r2 e^(-jk(r2 - r1))."""
    r1, r2 = ways(at[2], EARS, np.hypot(*at[:2]))
    q = ground.reflection_coefficient(f, flow, r2, (at[2] + EARS) / r2, C)
    return 1.0 + q * r1 / r2 * np.exp(-2j * np.pi * f * (r2 - r1) / C)


def still_air(on: bool, kept=(ground.WIND_STRUCTURE, ground.TEMPERATURE_STRUCTURE)) -> None:
    ground.WIND_STRUCTURE, ground.TEMPERATURE_STRUCTURE = (0.0, 0.0) if on else kept


def renders() -> list:
    """Rendered noise with the ground against the same without."""
    still_air(True)
    name, rows, curves = noise(6.0), [], []
    for kind, at in RENDERS:
        flow = KINDS[kind]
        dry, wet = pair(name, at, flow)
        f, cross = csd(dry, wet, RATE, nperseg=4096)
        got = cross / welch(dry, RATE, nperseg=4096)[1]
        want = formula(np.maximum(f, 1.0), flow, at)
        on, low = (f > 40) & (f < 18000), (f > 40) & (f < 8000)
        level = 20 * np.log10(np.abs(got) / np.abs(want))
        r1, r2 = ways(at[2], EARS, np.hypot(*at[:2]))
        fine = np.geomspace(60, 12000, 20000)
        first = fine[1:-1][np.flatnonzero(np.diff(np.sign(np.diff(np.abs(formula(fine, flow, at))))) > 0)[0]]
        near = np.flatnonzero(on & (f < 1.6 * first))
        loud = low & (np.abs(want) >= 1.0)
        rows.append([f"{kind}, {at[2]:g} m high, {np.hypot(*at[:2]):.1f} m away",
                     *(f"{10 * np.log10(np.mean(np.abs(got - want)[part] ** 2)):.1f} / {np.percentile(np.abs(level[part]), 95):.2f}" for part in (low, on)),
                     f"{np.percentile(np.abs(level[loud]), 95):.2f}",
                     f"{20 * np.log10(abs(got[on][0])):+.1f}", f"{f[near[np.abs(got[near]).argmin()]]:.0f}", f"{first:.0f}", f"{C / 2 / (r2 - r1):.0f}"])
        curves.append((kind, at, f, got))
    still_air(False)
    print("\n## Rendered noise against the formula, still air: rms error (dB re the direct sound) / level error, 95 % (dB)\n")
    print(table(["ground, source", "40 Hz to 8 kHz", "40 Hz to 18 kHz", "level error to 8 kHz outside the dips", "gain at 40 Hz (dB)", "first dip rendered (Hz)", "by the formula", "by the ways' lengths alone"], rows))
    return curves


def turbulence() -> None:
    """The constant of the coherence, the outer scale it leaves out, and rendered noise in moving air."""
    kolmogorov = 0.033 * np.pi ** 2 * 3.0 / 8.0 * quad(lambda x: x ** (-8.0 / 3.0) * (1.0 - j0(x)), 0.0, 200.0, limit=2000)[0]
    tail = 0.033 * np.pi ** 2 * 3.0 / 8.0 * 0.6 * 200.0 ** (-5.0 / 3.0)
    print("\n## Turbulence\n")
    print(f"Constant of the variance: 2 x {kolmogorov + tail:.4f} = {2 * (kolmogorov + tail):.3f} (the engine has 0.273)")

    def spectrum(kappa, scale):  # von Karman's for the wind, relative to Kolmogorov's strength 22/3 C_v^2 / c^2
        return 0.033 * kappa ** 2 / (kappa ** 2 + scale ** -2.0) ** (17.0 / 6.0)

    rows = []
    for apart in (0.3, 1.0, 3.0, 10.0):
        row = [f"{apart:g}"]
        for scale in (3.0, 10.0, 30.0):
            inner = quad_vec(lambda z: np.array([quad(lambda k: k * spectrum(k, scale) * (1.0 - j0(k * z * apart)), 0.0, 400.0 / (z * apart + 0.1), limit=800)[0]]),
                             0.02, 1.0, epsrel=1e-3)[0][0]
            row.append(f"{10 * np.log10(inner * np.pi ** 2 / (0.1366 * apart ** (5.0 / 3.0))):+.1f}")
        rows.append(row)
    print("\nVariance with the largest eddies of a given size against the engine's, which has no such limit below 10 m (dB):\n")
    print(table(["ways apart (m)", "3 m", "10 m", "30 m"], rows))

    rows, f = [], np.array([500.0, 1000.0, 2000.0, 4000.0, 8000.0])
    for d in (10.0, 50.0, 200.0):
        flat = (np.zeros((1, 3)) + [0, d, 1.0], np.array([[0.0, 0.0, EARS]]))
        bounce = geometry.Bounce.over(np.array([[0, 0, 1.0, 0, 20000.0]]), *flat, C)
        spread = ground.turbulent_spread(bounce, C)[0]
        rows.append([f"{d:g}", f"{spread * 1e6:.1f}", *(f"{np.exp(-0.5 * (2 * np.pi * x * spread) ** 2):.2f}" for x in f)])
    print("\nStandard deviation of the difference in travel time, and the coherence left; source 1 m high:\n")
    print(table(["distance (m)", "spread (us)", *(f"{x:g} Hz" for x in f)], rows))

    name, rows = noise(12.0), []
    for d in (20.0, 100.0):
        at = (0.0, d, 1.0)
        r1, r2 = ways(1.0, EARS, d)
        g = geometry.Bounce.over(np.array([[0, 0, 1.0, 0, 20000.0]]), np.array([at]), np.array([[0.0, 0.0, EARS]]), C)
        for air in ("still", "moving"):
            still_air(air == "still")
            dry, wet = pair(name, at, 20000.0, frames=1799)
            fr, a = welch(wet, RATE, nperseg=4096)
            level = 10 * np.log10(a / welch(dry, RATE, nperseg=4096)[1])
            q = ground.reflection_coefficient(fr[1:], 20000.0, r2, (1.0 + EARS) / r2, C)
            want = 10 * np.log10(ground.power_ratio(fr[1:], (q * r1 / r2)[None], g.delay, ground.turbulent_spread(g, C), octaves=1e-6)[0])
            row = [f"{d:g}", air]
            for lo, hi in ((250, 1000), (1000, 4000), (4000, 12000)):
                part = (fr[1:] > lo) & (fr[1:] < hi)
                row += [f"{np.percentile(level[1:][part], 95) - np.percentile(level[1:][part], 5):.1f}",
                        f"{np.percentile(want[part], 95) - np.percentile(want[part], 5):.1f}"]
            rows.append(row)
    still_air(False)
    print("\nDepth of the interference over asphalt (95 % less 5 % of the levels in a band, dB), one minute of noise:\n")
    print(table(["distance (m)", "air", "250 to 1000 Hz: rendered", "formula", "1 to 4 kHz: rendered", "formula", "4 to 12 kHz: rendered", "formula"], rows))


def far_field() -> None:
    """The level a far source gets instead of the filter against the level of the filtered one."""
    rng, rows = np.random.default_rng(5), []
    t = np.arange(6 * RATE) / RATE
    hum = sum(np.sin(2 * np.pi * 90 * k * t + rng.uniform(0, 6)) / k for k in range(1, 30))
    white = rng.standard_normal(len(t))
    spectrum = np.fft.rfft(white)
    pink = np.fft.irfft(spectrum / np.sqrt(np.maximum(np.arange(len(spectrum)), 1.0)), len(t))
    for title, x in (("noise", white), ("pink noise", pink), ("engine-like tone, 90 Hz", hum)):
        name, off = sample("x.wav", 0.1 * x / np.abs(x).max()), []
        for kind in ("grass", "gravel", "asphalt"):
            for d in (15.0, 40.0, 100.0, 250.0):
                dry, wet = pair(name, (0.0, d, 1.0), KINDS[kind])
                f, power = signals.sample_bands(name)
                b = geometry.Bounce.over(np.array([[0, 0, 1.0, 0, KINDS[kind]]]), np.array([[0.0, d, 1.0]]), np.array([[0.0, 0.0, EARS]]), C)
                assumed = 20 * np.log10(ground.broadband_gain(f, power / power.sum(), b, C)[0])
                off.append(assumed - 10 * np.log10(np.mean(wet ** 2) / np.mean(dry ** 2)))
        rows.append([title, f"{np.mean(off):+.2f}", f"{np.sqrt(np.mean(np.square(off))):.2f}", f"{max(off, key=abs):+.2f}"])
    print("\n## Far field: level assumed against that of the filtered sound, 3 grounds at 15 to 250 m (dB)\n")
    print(table(["sound", "mean", "rms", "largest"], rows))


def a_weight(f):
    return (12194 ** 2 * f ** 4 / ((f ** 2 + 20.6 ** 2) * np.sqrt((f ** 2 + 107.7 ** 2) * (f ** 2 + 737.9 ** 2)) * (f ** 2 + 12194 ** 2))) ** 2


def levels() -> None:
    """Change of the A-weighted level of pink noise, 100 Hz to 10 kHz, by ground, height and distance."""
    f = np.geomspace(100, 10000, 400)
    for source in (0.5, 2.0):
        rows = []
        for kind in ("snow", "grass", "gravel", "dirt", "asphalt"):
            row = [kind]
            for d in (3.0, 10.0, 30.0, 100.0, 300.0):
                b = geometry.Bounce.over(np.array([[0, 0, 1.0, 0, KINDS[kind]]]), np.array([[0.0, d, source]]), np.array([[0.0, 0.0, EARS]]), C)
                q = ground.reflection_coefficient(f, KINDS[kind], b.distance[0], b.cos_incidence[0], C) * b.ratio[0]
                ratio = ground.power_ratio(f, q[None], b.delay, ground.turbulent_spread(b, C))[0]
                row.append(f"{10 * np.log10((ratio * a_weight(f)).sum() / a_weight(f).sum()):+.1f}")
            rows.append(row)
        print(f"\n## Level with the ground against without, pink noise, A-weighted (dB): source {source:g} m high, ears {EARS:g} m\n")
        print(table(["ground", "3 m", "10 m", "30 m", "100 m", "300 m"], rows))

    f, rows = 1000.0 * 2.0 ** (np.arange(-15, 10) / 3.0), []
    for kind in ("snow", "grass", "gravel", "asphalt"):
        row = [kind]
        for d in (10.0, 50.0, 100.0, 300.0):
            b = geometry.Bounce.over(np.array([[0, 0, 1.0, 0, KINDS[kind]]]), np.array([[0.0, d, 0.5]]), np.array([[0.0, 0.0, EARS]]), C)
            q = ground.reflection_coefficient(f, KINDS[kind], b.distance[0], b.cos_incidence[0], C) * b.ratio[0]
            level = 10 * np.log10(ground.power_ratio(f, q[None], b.delay, ground.turbulent_spread(b, C))[0])
            row.append(f"{level.max():+.1f} at {f[level.argmax()]:.0f} Hz, {level.min():+.1f} at {f[level.argmin()]:.0f} Hz")
        rows.append(row)
    print("\n## Third octaves from 31 Hz to 8 kHz raised and lowered most (dB), source 0.5 m high\n")
    print(table(["ground", "10 m", "50 m", "100 m", "300 m"], rows))


def cost() -> None:
    """Time of a render with 32 moving sources, without and with the ground, on one core."""
    n, count = 601, 32
    rng = np.random.default_rng(3)
    start, v = rng.uniform((-40, 5, 0.5), (40, 60, 3), (count, 3)), rng.uniform((-10, -3, 0), (10, 3, 0), (count, 3))
    pos = start[None] + (np.arange(n) / 30)[:, None, None] * v[None]
    sources, seconds = [{"sample": noise(6.0), "mode": "loop", "id": f"s{i}"} for i in range(count)], []
    for plane in (None, (0.0, 0.0, 1.0, 0.0, 200.0)):
        s = scene(sources, pos, frame_end=n - 1, listener=standing(n), settings={"cull_db": None, "detail_voices": None, "pan_reference": "camera"}, ground=plane)
        render.render(s, workers=1)
        best = np.inf
        for _ in range(3):
            began = time.perf_counter()
            render.render(s, workers=1)
            best = min(best, time.perf_counter() - began)
        seconds.append(best)
    print("\n## Cost\n")
    print(f"Render, {count} moving sources, 20 s, one core: {seconds[0]:.2f} s without, {seconds[1]:.2f} s with the ground "
          f"({1000 * (seconds[1] - seconds[0]) / count / 20:.2f} ms per source and second)\n")
    rows, folder = [], REPO / "out" / "e26"
    folder.mkdir(parents=True, exist_ok=True)
    for count in (10, 100):
        script = folder / "terrain.py"
        script.write_text(f"import sys\nsys.path.insert(0, {str(REPO)!r})\n"
                          + TERRAIN.format(ground="grass", count=count, sample=noise(6.0)))
        subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "--python", script, "--python-expr",
                        f"import bpy; bpy.ops.wm.save_as_mainfile(filepath={str(folder / 'terrain.blend')!r})"],
                       check=True, capture_output=True)
        log = subprocess.run([sys.executable, "-m", "soundstage.cli", "bake", folder / "terrain.blend", "--out", folder / "bake",
                              "--verbose"], check=True, capture_output=True, text=True, cwd=REPO).stdout
        samples, _, search = re.search(r"ground: (\d+) samples x (\d+) sources in ([\d.]+) s", log).groups()
        setup = re.search(r"ground: .* moving \(([\d.]+) s\)", log).group(1)
        rows.append([f"{count}", samples, setup, search, f"{1000 * float(search) / int(samples) / count:.2f}"])
    print("Bake, 10 s, moving sources over rough ground of 489,000 faces:\n")
    print(table(["sources", "samples", "finding the ground (s)", "planes (s)", "per source and sample (ms)"], rows))


def figure(curves) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(12.4, 4.4), layout="constrained")
    ax = axes[0]
    for (kind, at, f, got), color in zip([curves[0], curves[3]], (SOUND, PAPER)):
        on = (f > 40) & (f < 12000)
        ax.semilogx(f[on], 20 * np.log10(np.abs(got[on])), color=color, lw=2, label=f"{kind}, {np.hypot(*at[:2]):g} m away")
        fine = np.geomspace(40, 12000, 3000)
        ax.semilogx(fine, 20 * np.log10(np.abs(formula(fine, KINDS[kind], at))), color="#0b0b0b", lw=0.8)
    ax.plot([], [], color="#0b0b0b", lw=0.8, label="formula")
    ax.set(ylim=(-32, 9), title="Rendered noise with the ground against without")
    ax = axes[1]
    f = np.geomspace(40, 12000, 1500)
    for kind, color in (("asphalt", SOUND), ("gravel", WARM), ("grass", PAPER), ("snow", MUTED)):
        b = geometry.Bounce.over(np.array([[0, 0, 1.0, 0, KINDS[kind]]]), np.array([[0.0, 50.0, 0.5]]), np.array([[0.0, 0.0, EARS]]), C)
        q = ground.reflection_coefficient(f, KINDS[kind], b.distance[0], b.cos_incidence[0], C) * b.ratio[0]
        ax.semilogx(f, 10 * np.log10(ground.power_ratio(f, q[None], b.delay, ground.turbulent_spread(b, C))[0]), color=color, lw=2, label=kind)
    ax.set(ylim=(-32, 9), title="Kinds of ground, 50 m away, third octaves, moving air")
    for ax in axes:
        ax.set_xticks([50, 100, 200, 500, 1000, 2000, 5000, 10000], ["50", "100", "200", "500", "1k", "2k", "5k", "10k"])
        ax.minorticks_off()
        ax.set(xlabel="frequency (Hz)", ylabel="level added by the ground (dB)")
        ax.grid(color=GRID, lw=0.6)
        ax.axhline(0, color=MUTED, lw=0.8)
        ax.spines[["top", "right"]].set_visible(False)
        ax.tick_params(colors=MUTED)
        ax.title.set_fontsize(11)
        ax.legend(frameon=False, loc="lower left" if ax is axes[1] else "lower right")
    save(fig, "e26_ground_reflection.png")


if __name__ == "__main__":
    coefficient()
    bank()
    curves = renders()
    turbulence()
    far_field()
    levels()
    cost()
    figure(curves)
