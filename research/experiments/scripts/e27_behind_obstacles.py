"""E27: how much an obstacle takes away. (1) The formula for one edge against diffraction theory and against
the fixed attenuation of before. (2) Baked and rendered: a wall that rises through the line of sight, and a
source that passes behind a building. (3) The ways around that the bake finds, against the shortest ones
round random buildings. (4) The shelf filter against the gains it stands for. (5) What it costs in the bake.
Needs Blender for (2) and (5).
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import matplotlib
import numpy as np
from scipy.signal import butter, sosfiltfilt
from scipy.special import fresnel

from soundstage.blender import detours
from soundstage.changes import parse_set
from soundstage.engine import barrier
from soundstage.engine.scene import load_scene

from common import RATE, REPO, render, sample, save, table

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

C = 343.0
BANDS = [250.0, 1000.0, 4000.0]
OCTAVES = (125, 500, 1000, 4000)
BEFORE = {"occlusion_gain_db": -12.0}
"""With the ways taken out of the scene file: the engine as it was up to ADR 0019."""
SOUND, PAPER, WARM, MUTED, GRID = "#2a78d6", "#1baf7a", "#eb6834", "#6b6a65", "#e4e3de"
FOLDER = REPO / "out" / "e27"

HEAD = """
import bpy, random, sys
sys.path.insert(0, {repo!r})
bpy.ops.wm.read_factory_settings(use_empty=True)
scene, rng = bpy.context.scene, random.Random(27)
scene.render.fps = 30
scene["sfx_settings"] = {{"cull_db": None, "detail_voices": None, "panner": "amplitude", "pan_reference": "camera",
                         "air_absorption": 0.0, "doppler_factor": 0.0}}


def box(name, place, size):
    bpy.ops.mesh.primitive_cube_add(size=1, location=place)
    bpy.context.object.name, bpy.context.object.scale = name, size
    return bpy.context.object


def move(thing, *places):
    for frame, place in places:
        thing.location = place
        thing.keyframe_insert("location", frame=frame)
    data = thing.animation_data
    for curve in data.action.layers[0].strips[0].channelbag(data.action_slot).fcurves:
        for key in curve.keyframe_points:
            key.interpolation = "LINEAR"


def sound(name, *places):
    thing = bpy.data.objects.new(name, None)
    scene.collection.objects.link(thing)
    thing["sfx"] = {{"sample": {noise!r}, "mode": "loop", "loop_phase": 0.0, "ref_distance": 10.0}}
    move(thing, *places)


def camera(place):
    seen = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
    seen.location, seen.rotation_euler = place, (1.5707963, 0, 0)
    scene.collection.objects.link(seen)
    scene.camera = seen


"""
RISING = """
scene.frame_end = 600
camera((0, 0, 10))
sound("Source", (1, (0, 40, 10)))
move(box("Wall", (0, 20, 0), (2000, 0.3, 40)), (1, (0, 20, -14)), (600, (0, 20, 2)))
"""
"""The top of a wide wall halfway to a source 40 m away goes from 4 m below the line of sight to 12 m above it."""
PASSING = """
scene.frame_end = 600
camera((0, 0, 1.7))
box("House", (0, 24, 4.5), (20, 8, 9))
sound("Source", (1, (-50, 40, 1.7)), (600, (50, 40, 1.7)))
"""
"""A source passes 12 m behind a house 20 m wide, 8 m deep and 9 m high whose front is 20 m away."""
CITY = """
scene.frame_end = 300
camera((0, 0, 1.7))
for i in range(-15, 15):
    for j in range(-15, 15):
        box("House", (40 * i + 20, 40 * j + 20, 0), (rng.uniform(16, 28), rng.uniform(16, 28), rng.uniform(16, 80)))
for i in range({count}):
    street, a = 40 * rng.randint(-5, 5), rng.uniform(-200, 200)
    ends = [(street, a, 1), (street, a + rng.uniform(-100, 100), 1)]
    if i % 2:
        ends = [(y, x, z) for x, y, z in ends]
    sound(f"Car{{i}}", (1, ends[0]), (300, ends[1]))
"""
"""900 houses in a grid of streets, 40 m apart, and sources that drive in the streets."""


def knife_edge(n: np.ndarray) -> np.ndarray:
    """Level (dB) behind the edge of a thin half plane by Fresnel's integrals, for the Fresnel number ``n``
    (negative while the edge is below the line of sight)."""
    s, c = fresnel(np.sign(n) * np.sqrt(2.0 * np.abs(n)))
    return 10.0 * np.log10(((0.5 - s) ** 2 + (0.5 - c) ** 2) / 2.0)


def before(f) -> np.ndarray:
    """Level (dB) of a hidden source up to ADR 0019, whatever hides it."""
    return -12.0 - 10.0 * np.log10(1.0 + (np.asarray(f) / 1500.0) ** 2)


def formulas() -> None:
    rows = []
    for n in (0.0, 0.05, 0.2, 0.5, 1.0, 2.0, 5.0, 10.0, 30.0, 100.0):
        root = np.sqrt(2.0 * np.pi * n)
        kurze = -5.0 - (20.0 * np.log10(root / np.tanh(root)) if n else 0.0)
        iso = -10.0 * np.log10(3.0 + 20.0 * n)
        ours = 10.0 * np.log10(barrier.around(np.array([n / 2.0]), [C], C)[0] + 10.0 ** (barrier.SCATTERED_DB / 10.0))
        rows.append([f"{n:g}", f"{knife_edge(np.array(n)):.1f}", f"{kurze:.1f}", f"{iso:.1f}", f"{ours:.1f}"])
    print("\n## One edge: level behind it against the open way (dB), by the Fresnel number\n")
    print(table(["N", "Fresnel integrals", "Kurze-Anderson", "ISO 9613-2, 3 + 20 N", "engine, with scattering"], rows))
    print("\nBefore, for every hidden source: " + ", ".join(f"{before(f):.1f} dB at {f} Hz" for f in OCTAVES))


def bake(name: str, body: str, *options: str) -> tuple[Path, str]:
    """Builds a scene in Blender and bakes it: the scene file and what the bake printed."""
    FOLDER.mkdir(parents=True, exist_ok=True)
    noise = sample("noise.wav", 0.1 * np.random.default_rng(4).standard_normal(4 * RATE))
    script, blend = FOLDER / f"{name}.py", FOLDER / f"{name}.blend"
    script.write_text(HEAD.format(repo=str(REPO), noise=noise) + body)
    subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "--python", script, "--python-expr",
                    f"import bpy; bpy.ops.wm.save_as_mainfile(filepath={str(blend)!r})"], check=True, capture_output=True)
    log = subprocess.run([sys.executable, "-m", "soundstage.cli", "bake", blend, "--out", FOLDER / name, "--verbose", *options],
                         check=True, capture_output=True, text=True, cwd=REPO).stdout
    return FOLDER / name / "scene.json", log


def octave_levels(path: Path) -> dict[str, np.ndarray]:
    """Level (dB) per 0.25 s and octave against the render without occlusion: as baked, and as it was before."""
    def rendered(settings=None, without=False):
        s = load_scene(path, settings, parse_set(["*.occlusion=false"])[1] if without else ())
        if settings:
            s.src_detour = None
        return render.render(s).audio.sum(axis=1)

    open_, hop, out = rendered(without=True), RATE // 4, {}
    for name, x in (("now", rendered()), ("before", rendered(BEFORE))):
        rows = []
        for f in OCTAVES:
            sos = butter(4, (f / np.sqrt(2), f * np.sqrt(2)), "bandpass", fs=RATE, output="sos")
            a, b = (np.square(sosfiltfilt(sos, y))[:len(y) // hop * hop].reshape(-1, hop).mean(axis=1) for y in (x, open_))
            rows.append(10.0 * np.log10(a / b))
        out[name] = np.array(rows)
    return out


def rising() -> dict:
    path, _ = bake("rising", RISING)
    levels = octave_levels(path)
    seconds = (np.arange(levels["now"].shape[1]) + 0.5) / 4
    height = np.interp(seconds * 30 + 1, (1, 600), (-4, 12))
    n = np.sign(height) * 2 * (2 * np.hypot(20, height) - 40) / C  # per Hz
    theory = np.array([[knife_edge(n * f)] for f in OCTAVES])[:, 0]
    rows = []
    for h in (-2.0, 0.0, 0.5, 1.0, 2.0, 4.0, 8.0, 11.5):
        i = np.argmin(np.abs(height - h))
        row = [f"{height[i]:.1f}"]
        for j in range(len(OCTAVES)):
            row.append(f"{theory[j, i]:.1f} / {levels['now'][j, i]:.1f} / {levels['before'][j, i]:.1f}")
        rows.append(row)
    print("\n## A wall that rises between camera and source: Fresnel integrals / rendered now / rendered before (dB)\n")
    print(table(["edge above the line (m)", *(f"{f} Hz" for f in OCTAVES)], rows))
    hidden = height > 1.0
    print("\nAbove 1 m, rms difference to the Fresnel integrals (dB): "
          + ", ".join(f"{f} Hz {np.sqrt(np.mean((levels['now'][j] - theory[j])[hidden] ** 2)):.1f} now, "
                      f"{np.sqrt(np.mean((levels['before'][j] - theory[j])[hidden] ** 2)):.1f} before" for j, f in enumerate(OCTAVES)))
    return {"x": height, "theory": theory, **levels}


def passing() -> dict:
    path, _ = bake("passing", PASSING)
    levels, data = octave_levels(path), np.load(path.parent / "scene.npz")
    seconds = (np.arange(levels["now"].shape[1]) + 0.5) / 4
    x, ways, rows = np.interp(seconds * 30 + 1, (1, 600), (-50, 50)), data["src_detour"][:, 0], []
    for at in (-30, -20, -15, -10, -5, 0):
        i, k = np.argmin(np.abs(x - at)), np.argmin(np.abs(data["vis_frames"] - np.interp(at, (-50, 50), (1, 600))))
        rows.append([at, *("-" if not ways[k].any() or np.isinf(w) else f"{w:.2f}" for w in ways[k, :3]),
                     *(f"{levels['now'][j, i]:.1f} / {levels['before'][j, i]:.1f}" for j in range(len(OCTAVES)))])
    print("\n## A source passing behind a house: ways longer than the straight line by (m), rendered now / before (dB)\n")
    print(table(["source at x (m)", "over", "left", "right", *(f"{f} Hz" for f in OCTAVES)], rows))
    return {"x": x, **levels}


class Boxes:
    """Boxes along the axes, with the rays of ``occlusion.Occluders``."""

    def __init__(self, low: np.ndarray, high: np.ndarray):
        self.low, self.high = low, high

    def hits(self, a, b, listener, sources, by=None, around=False, known=None):
        out, ray = np.full(len(a), np.inf), b - a
        ray = np.where(np.abs(ray) < 1e-12, 1e-12, ray)
        for low, high in zip(self.low, self.high):
            t = np.sort(np.stack([(low - a) / ray, (high - a) / ray]), axis=0)
            into, outof = t[0].max(axis=1), t[1].min(axis=1)
            hit = (into < outof) & (into > 0) & (into < 1)
            out = np.where(hit, np.minimum(out, into * np.linalg.norm(ray, axis=1)), out)
        return out

    def corners(self, origin, line, aside):
        """Where the edges of the boxes cross the plane through ``origin`` along ``line`` and ``aside``: (along, aside)."""
        normal, found = np.cross(line, aside), []
        for low, high in zip(self.low, self.high):
            for axis in range(3):
                p, q = np.delete(np.arange(3), axis)
                for u in (low[p], high[p]):
                    for v in (low[q], high[q]):
                        a, b = np.empty(3), np.empty(3)
                        a[[axis, p, q]], b[[axis, p, q]] = (low[axis], u, v), (high[axis], u, v)
                        da, db = (a - origin) @ normal, (b - origin) @ normal
                        if da * db < 0:
                            at = a + (b - a) * da / (da - db) - origin
                            found.append((at @ line, at @ aside))
        return np.array(found).reshape(-1, 2)


def shortest(boxes: Boxes, origin: np.ndarray, line: np.ndarray, aside: np.ndarray, distance: float) -> float:
    """Length of the shortest way from ``origin`` along ``line`` to ``distance`` in the half-plane towards ``aside``,
    from edge to edge of the boxes wherever nothing lies between, that bends one way only: a tight band."""
    at = boxes.corners(origin, line, aside)
    at = at[(at[:, 1] > 0) & (at[:, 0] > 0) & (at[:, 0] < distance)]
    points = np.vstack([[0.0, 0.0], at[np.argsort(at[:, 0])], [distance, 0.0]])
    n, inside = len(points), Boxes(boxes.low + 1e-6, boxes.high - 1e-6)
    a, b = (points[i][:, :1] * line + points[i][:, 1:] * aside + origin for i in np.indices((n, n)).reshape(2, -1))
    open_ = np.isinf(inside.hits(a, b, None, None)).reshape(n, n)
    step = points - points[:, None]  # from, to
    far, way = np.linalg.norm(step, axis=2), np.full((n, n), np.inf)  # way[i, k]: the shortest that ends with i to k
    way[0] = np.where(open_[0], far[0], np.inf)
    for i in range(1, n - 1):
        turn = step[:i, i, 0, None] * step[i, i + 1:, 1] - step[:i, i, 1, None] * step[i, i + 1:, 0]
        before = np.where(turn <= 0, way[:i, i, None], np.inf).min(axis=0)
        way[i, i + 1:] = np.where(open_[i, i + 1:], before + far[i, i + 1:], np.inf)
    return way[:-1, -1].min()


def survey(count: int = 1500) -> None:
    rng, rows = np.random.default_rng(27), []
    for houses in (1, 2, 4):
        errors, gaps, missed, all_ways, done = [], 0, 0, 0, 0
        while done < count:
            listener, distance = np.array([0.0, 0.0, 1.7]), rng.uniform(20, 200)
            source = np.array([[0.0, distance, rng.uniform(0.5, 15)]])
            middle = np.stack([rng.uniform(-15, 15, houses), rng.uniform(0.1, 0.9, houses) * distance], axis=1)
            size = np.minimum(rng.uniform(6, 40, (houses, 2)), [80, 0.16 * distance])
            boxes = Boxes(np.column_stack([middle - size / 2, np.zeros(houses)]),
                          np.column_stack([middle + size / 2, rng.uniform(3, 40, houses)]))
            ends = np.stack([listener, source[0]])
            if any(((boxes.low <= p) & (p <= boxes.high)).all(axis=1).any() for p in ends) \
                    or np.isinf(boxes.hits(listener[None], source, None, None, around=True)[0]):
                continue
            done += 1
            got = detours.detours(boxes, listener, source, 1.0)[0]
            line = (source[0] - listener)
            length = np.linalg.norm(line)
            line /= length
            right = np.cross(line, [0.0, 0.0, 1.0])
            right /= np.linalg.norm(right)
            for way, aside in zip(got, (np.cross(right, line), -right, right)):
                want = shortest(boxes, listener, line, aside, length) - length
                all_ways += 1
                if np.isinf(way) or np.isinf(want):
                    missed += np.isinf(way) != np.isinf(want)
                    continue
                errors.append(abs(10.0 * np.log10((3 + 40 * way * 500 / C) / (3 + 40 * want * 500 / C))))
                if errors[-1] > 2.0:  # is it the way through a gap that closes when the houses are 1 m larger on all sides?
                    grown = shortest(Boxes(boxes.low - [1, 1, 0], boxes.high + [1, 1, 0]), listener, line, aside, length) - length
                    gaps += way < 1.26 * grown
        over = sum(e > 2.0 for e in errors)
        rows.append([houses, f"{np.median(errors):.2f}", f"{np.percentile(errors, 95):.2f}", f"{np.percentile(errors, 99):.2f}",
                     f"{max(errors):.1f}", f"{100 * over / len(errors):.1f}", f"{100 * gaps / max(over, 1):.0f}", f"{100 * missed / all_ways:.1f}"])
    print(f"\n## Ways found by the rays against the shortest, {count} random places each: difference at 500 Hz (dB)\n")
    print(table(["houses between", "median", "95 %", "99 %", "largest", "beyond 2 dB (%)", "of these through a gap under 2 m (%)", "found by one alone (%)"], rows))


def fit(count: int = 20000) -> None:
    rng, f = np.random.default_rng(27), np.array([62.5, 125, 250, 500, 1000, 2000, 4000, 8000, 16000])
    # an edge beside the line of sight: what it leaves of each band's points, whose circles shrink with the wavelength
    turn, edge = np.arange(4) * np.pi / 2 + np.radians(22.5), rng.uniform(-1, 0, count)
    across = np.array([[0.0, *np.sin(turn + np.radians(15 * b)) / 2 ** b] for b in range(3)])
    sight = (across > edge[:, None, None]).mean(axis=2)
    ways = 10.0 ** rng.uniform(-2, 2, (count, 4))
    ways[rng.uniform(size=ways.shape) < 0.5] = np.inf
    rows = []
    for title, v, d in (("hidden", np.zeros((count, 3)), ways), ("partly hidden by an edge, line of sight open", sight, np.zeros((count, 4)))):
        d = np.where(np.isinf(d).all(axis=1, keepdims=True), 1.0, d)
        want = barrier.gains(v, d, BANDS, -30.0, 1500.0, C, tuple(f))
        gain, pole, rho = barrier.shelf(barrier.gains(v, d, BANDS, -30.0, 1500.0, C))
        low = 1.0 / (1.0 + (f / pole[:, None]) ** 2)
        got = gain[:, None] * np.sqrt(low + (1.0 - low) * (1.0 - rho[:, None]) ** 2)
        off = np.abs(20.0 * np.log10(got / want))
        rows.append([title, *(f"{np.median(x):.1f} / {np.percentile(x, 95):.1f}" for x in off.T)])
    print("\n## The shelf against the gains it stands for: median / 95 % of the difference (dB)\n")
    print(table(["source", *(f"{x:g} Hz" for x in f)], rows))


def cost() -> None:
    rows, found = [], {}
    for count, detailed in ((10, None), (100, None), (1000, None), (1000, 64)):
        name = f"city{count}" + ("" if detailed is None else f"_{detailed}")
        path, log = bake(name, CITY.format(count=count), *([] if detailed is None else ["--set", f"detail_voices={detailed}"]))
        line = re.search(r"visibility: (\d+) samples x (\d+) sources in ([\d.]+) s \((\d+) ms per sample, (\d+) ms.*?, "
                         r"(\d+) ms.*? for ([\d.]+) sources", log)
        found[detailed] = path
        per, search, searched = float(line[4]), float(line[6]), float(line[7])
        hidden = (np.load(path.with_suffix(".npz"))["src_detour"] > 0).any(axis=2).sum(axis=1).mean()
        rows.append([count, detailed or "all", line[1], f"{hidden:.0f}", f"{searched:.0f}", f"{per - search:.0f}", f"{search:.0f}",
                     f"{search / searched:.1f}"])
    print("\n## Cost: bake of 10 s among 900 houses\n")
    print(table(["sources", "detailed voices", "visibility samples", "hidden", "searched per sample", "visibility (ms per sample)",
                 "ways around (ms per sample)", "per search (ms)"], rows))
    seldom(*(load_scene(found[detailed]) for detailed in (None, 64)))


def seldom(every, few) -> None:
    """Scene files whose hidden sources were all searched at every sample (``every``) and those of the far field only
    now and then: levels of these, each and together, with the distance law of the engine."""
    ear = np.stack([np.interp(every.vis_frames, every.frames, every.listener_matrix[:, i, 3]) for i in range(3)], axis=1)
    at = np.stack([np.interp(every.vis_frames, every.frames, every.src_pos[:, j, i]) for j in range(every.src_pos.shape[1])
                   for i in range(3)], axis=1).reshape(len(ear), -1, 3)
    power = np.linalg.norm(at - ear[:, None], axis=2) ** -2.0
    far = np.argsort(np.argsort(-power, axis=1), axis=1) >= 2 * 64
    both = far & (every.src_detour > 0).any(axis=2) & (few.src_detour > 0).any(axis=2)
    now, best = (barrier.around(s.src_detour, OCTAVES, C) + 10.0 ** (barrier.SCATTERED_DB / 10.0) for s in (few, every))
    rows = []
    for i, f in enumerate(OCTAVES):
        each = 10.0 * np.log10(now[both][:, i] / best[both][:, i])
        total = 10.0 * np.log10((power * both * now[..., i]).sum(axis=1) / (power * both * best[..., i]).sum(axis=1))
        rows.append([f"{f} Hz", f"{np.sqrt(np.mean(each ** 2)):.1f}", f"{np.mean(each):+.2f}",
                     f"{np.sqrt(np.mean(total ** 2)):.2f}", f"{np.abs(total).max():.2f}"])
    print(f"\n## Searched every 0.8 s: {both.sum(axis=1).mean():.0f} hidden sources of the far field against a search every 0.1 s\n")
    print(table(["octave", "one source, rms (dB)", "mean (dB)", "all together, rms (dB)", "largest (dB)"], rows))


def figure(wall: dict, house: dict) -> None:
    fig, axes = plt.subplots(2, 3, figsize=(12.4, 7.2), layout="constrained", sharey=True)
    for row, data, label in zip(axes, (wall, house), ("edge of the wall above the line of sight (m)", "source at x (m), house from −10 to 10")):
        for ax, j in zip(row, (0, 2, 3)):
            if "theory" in data:
                ax.plot(data["x"], data["theory"][j], color="#0b0b0b", lw=0.9, label="diffraction theory")
            ax.plot(data["x"], data["before"][j], color=WARM, lw=2, label="before")
            ax.plot(data["x"], data["now"][j], color=SOUND, lw=2, label="now")
            ax.set(xlabel=label, title=f"{OCTAVES[j]} Hz octave", ylim=(-31, 4))
            ax.grid(color=GRID, lw=0.6)
            ax.axhline(0, color=MUTED, lw=0.8)
            ax.spines[["top", "right"]].set_visible(False)
            ax.tick_params(colors=MUTED)
            ax.title.set_fontsize(11)
        row[0].set(ylabel="level against the open way (dB)")
    axes[0, 0].legend(frameon=False, loc="lower left")
    axes[1, 0].legend(frameon=False, loc="lower left")
    save(fig, "e27_behind_obstacles.png")


if __name__ == "__main__":
    formulas()
    survey()
    fit()
    wall, house = rising(), passing()
    figure(wall, house)
    cost()
