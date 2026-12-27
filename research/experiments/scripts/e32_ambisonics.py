"""E32: ambisonic output (AmbiX) for 360° videos. (1) Direction and level of sources all around, as rendered, and the
harmonics against scipy. (2) A panorama rendered by Blender and the sound of the same scene: are things heard where they
are seen? (needs Blender on PATH). (3) What each order resolves, holds and costs. (4) Reverberation from all sides,
over all presets. (5) A stereo sound without a place (music) in an ambisonic file: played back in stereo, and its loudness.
"""

from __future__ import annotations

import json
import math
import os
import resource
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import matplotlib
import numpy as np
import pyloudnorm
import soundfile as sf
from scipy.special import eval_legendre, sph_harm_y

from soundstage.cli import main as soundstage
from soundstage.engine import ambisonics, layout, reverb
from soundstage.presets import preset, presets

from common import RATE, REPO, SCRATCH, render, sample, save, scene, sine, table

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

PICTURE = (1024, 512)
LAMPS = 12
VOICES, COST_S, ORDERS = 800, 8, (1, 2, 3, 5, 7)
INK, MUTED, GRID, MARK = "#0b0b0b", "#6b6a65", "#e4e3de", "#eb6834"
BLUES = {1: "#86b6ef", 3: "#2a78d6", 7: "#104281"}  # more is darker

BLEND = """
import bpy, json, math, random
import numpy as np
SOUND, PICTURE, (WIDTH, HEIGHT), LAMPS, BLEND = {arguments!r}
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)
s = bpy.context.scene
s.frame_start, s.frame_end = 1, 10
cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
s.collection.objects.link(cam)
s.camera = cam
cam.location, cam.rotation_euler = (1, 2, 3), [math.radians(a) for a in (70, 25, 130)]
cam.data.type = "PANO"
cam.data.panorama_type = "EQUIRECTANGULAR"
for i in range(LAMPS):  # spread evenly over the sphere (Fibonacci), 8 to 16 m away; red says which one it is
    up, turn = 1 - (2 * i + 1) / LAMPS, i * math.pi * (3 - math.sqrt(5))
    away = 8 + 8 * i / LAMPS
    at = [c + away * v for c, v in zip(cam.location, (math.sqrt(1 - up * up) * math.cos(turn), math.sqrt(1 - up * up) * math.sin(turn), up))]
    bpy.ops.mesh.primitive_uv_sphere_add(segments=64, ring_count=32, radius=0.8, location=at)
    o = bpy.context.object
    o.name = f"Lamp{{i:02d}}"
    m = bpy.data.materials.new(o.name)
    m.use_nodes = True
    m.node_tree.nodes.clear()
    light, out = (m.node_tree.nodes.new(f"ShaderNode{{t}}") for t in ("Emission", "OutputMaterial"))
    light.inputs["Color"].default_value = ((i + 1) / LAMPS, 1, 0, 1)
    m.node_tree.links.new(light.outputs[0], out.inputs[0])
    o.data.materials.append(m)
    o["sfx"] = json.dumps([{{"sample": SOUND, "occlusion": False, "ref_distance": 5.0}}])
s.world = None
s.render.engine = "CYCLES"
s.cycles.samples, s.cycles.use_denoising, s.cycles.device = 64, False, "CPU"
s.render.resolution_x, s.render.resolution_y, s.render.resolution_percentage = WIDTH, HEIGHT, 100
s.render.image_settings.file_format, s.render.filepath = "OPEN_EXR", PICTURE
bpy.ops.render.render(write_still=True)
image = bpy.data.images.load(PICTURE)
pixels = np.empty(len(image.pixels), np.float32)
image.pixels.foreach_get(pixels)
np.save(PICTURE + ".npy", pixels.reshape(HEIGHT, WIDTH, -1)[:, :, :2])  # from the bottom up
bpy.ops.wm.save_as_mainfile(filepath=BLEND)
"""


def to_db(power) -> np.ndarray:
    return 10 * np.log10(power)


def sphere(n: int, seed: int = 1) -> np.ndarray:
    q = np.random.default_rng(seed).standard_normal((n, 3))
    return q / np.linalg.norm(q, axis=1, keepdims=True)


def aim(audio: np.ndarray) -> np.ndarray:
    """The direction (ahead, left, up) that the first four channels point to: the mean intensity."""
    v = np.array([np.sum(audio[:, 0] * audio[:, c]) for c in (3, 1, 2)])
    return v / np.linalg.norm(v)


def between(a: np.ndarray, b: np.ndarray) -> float:
    return math.degrees(2 * math.asin(min(1.0, float(np.linalg.norm(a - b)) / 2)))


def degrees(v: np.ndarray) -> tuple[float, float]:
    """Azimuth to the left and elevation."""
    return math.degrees(math.atan2(v[1], v[0])), math.degrees(math.atan2(v[2], math.hypot(v[0], v[1])))


def directions() -> None:
    q = sphere(2000)
    got, azimuth, polar, worst = ambisonics.encode(q, 7), np.arctan2(-q[:, 0], -q[:, 2]), np.arccos(q[:, 1]), 0.0
    for degree in range(8):
        for m in range(-degree, degree + 1):  # scipy: orthonormal, with the Condon-Shortley sign
            y = sph_harm_y(degree, abs(m), polar, azimuth) * (-1) ** m * math.sqrt(4 * math.pi / (2 * degree + 1))
            y = (y.real if m >= 0 else y.imag) * (1.0 if m == 0 else math.sqrt(2.0))
            worst = max(worst, float(np.abs(got[:, ambisonics.channel(degree, m)] - y).max()))
    print(f"(1) harmonics up to order 7 against scipy, 2000 directions: at most {worst:.1e} off")
    tone, angles, levels = sample("tone.wav", sine(1000.0, 2.0)), [], []
    middle = slice(RATE // 4, RATE // 2)
    plain = render.render(scene([{"id": "it", "sample": tone}], [[0, 10, 0]], frame_end=20, settings={
        "panner": "amplitude", "pan_reference": "camera"})).audio[middle]
    for v in sphere(100, 2):  # world: X right, Y ahead, Z up; the camera looks along Y
        audio = render.render(scene([{"id": "it", "sample": tone}], [10 * v], frame_end=20, settings={
            "channels": "ambisonic"})).audio[middle]
        angles.append(between(aim(audio), np.array([v[1], -v[0], v[2]])))
        levels.append(float(to_db(np.mean(audio[:, 0] ** 2) / np.mean(np.sum(plain ** 2, axis=1)))))
    print(f"rendered sources in 100 directions, 10 m away: direction at most {max(angles):.1e}° off, "
          f"level of W against both channels in stereo at most {np.abs(levels).max():.4f} dB off")


def panorama() -> None:
    folder = Path(tempfile.mkdtemp(dir=SCRATCH.name))
    picture, blend = str(folder / "picture.exr"), str(folder / "pano.blend")
    script = folder / "pano.py"
    script.write_text(BLEND.format(arguments=(sample("tone.wav", sine(1000.0, 2.0)), picture, PICTURE, LAMPS, blend)), encoding="utf-8")
    subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(script)],
                   check=True, capture_output=True)
    image = np.load(picture + ".npy")
    with open(os.devnull, "w", encoding="utf-8") as quiet:
        out, sys.stdout = sys.stdout, quiet
        try:
            assert soundstage(["bake", blend, "--out", str(folder / "bake"), "--substeps", "1", "--set", "pad_seconds=0.1"]) == 0
            for i in range(LAMPS):
                assert soundstage(["render", str(folder / "bake" / "scene.json"), "-o", str(folder / f"{i}.wav"),
                                   "--solo", f"Lamp{i:02d}", "--set", "channels=ambisonic"]) == 0
        finally:
            sys.stdout = out
    elevation = ((np.arange(PICTURE[1]) + 0.5) / PICTURE[1] - 0.5)[:, None] * math.pi
    azimuth = (0.5 - (np.arange(PICTURE[0]) + 0.5) / PICTURE[0])[None] * 2 * math.pi  # the left half is the viewer's left
    x, y, z = np.broadcast_arrays(np.cos(elevation) * np.cos(azimuth), np.cos(elevation) * np.sin(azimuth), np.sin(elevation))
    lit, area = image[:, :, 1], np.broadcast_to(np.cos(elevation), x.shape)
    which = np.where(lit > 0.02, np.rint(LAMPS * image[:, :, 0] / np.maximum(lit, 1e-9)) - 1, -1)
    rows, places = [], []
    for i in range(LAMPS):
        weight = np.where(which == i, lit * area, 0.0)
        seen = np.array([np.sum(weight * v) for v in (x, y, z)])
        seen /= np.linalg.norm(seen)
        heard = aim(sf.read(folder / f"{i}.wav")[0])
        places.append(degrees(heard))
        rows.append([i + 1, *(f"{a:+.1f}" for a in (*degrees(seen), *degrees(heard))), f"{between(seen, heard):.3f}"])
    print(f"\n(2) lamps in a panorama of {PICTURE[0]} x {PICTURE[1]} pixels ({360 / PICTURE[0]:.2f}° each), camera turned about three axes\n")
    print(table(["lamp", "seen at: azimuth (°)", "elevation (°)", "heard at: azimuth (°)", "elevation (°)", "apart (°)"], rows))
    fig, ax = plt.subplots(figsize=(8.4, 4.4), layout="constrained")
    ax.imshow(np.where(lit > 0.02, lit, 0.0), extent=(180, -180, -90, 90), origin="lower", cmap="gray", vmin=0, vmax=1.2)
    ax.scatter(*zip(*places), marker="+", s=130, color=MARK, linewidths=1.6, label="where the sound file points to")
    ax.set_xlabel("azimuth, to the left (°)", color=MUTED)
    ax.set_ylabel("elevation (°)", color=MUTED)
    ax.set_xticks(range(180, -181, -60))
    ax.set_yticks(range(-90, 91, 30))
    ax.tick_params(colors=MUTED)
    ax.set_title("Lamps in Blender's panorama, and where each is heard", loc="left", fontsize=11, color=INK)
    fig.legend(*ax.get_legend_handles_labels(), frameon=False, loc="outside lower right")
    save(fig, "e32_panorama.png")


def weights(order: int) -> np.ndarray:
    """Weights of the degrees that bundle the energy most (max rE), as decoders use them; Zotter and Frank 2012."""
    return eval_legendre(np.arange(order + 1), math.cos(math.radians(137.9 / (order + 1.51))))


def beam(order: int, angle: np.ndarray) -> np.ndarray:
    """What loudspeakers all around play of one source, over the angle from it; 1 at the source."""
    n = np.arange(order + 1)
    return np.sum((2 * n + 1) * weights(order) * eval_legendre(n[None], np.cos(angle)[:, None]), axis=1) / np.sum((2 * n + 1) * weights(order))


def cost(order: int) -> None:
    """Prints seconds and GB for a crowded scene; ``order`` 0 is stereo. Runs in a process of its own."""
    rng = np.random.default_rng(1)
    noise = [sample(f"noise{i}.wav", 0.1 * rng.standard_normal(RATE + 5000 * i)) for i in range(4)]
    fps, frames = 30, 30 * COST_S
    t = np.arange(frames + 1)[:, None, None] / fps
    places = rng.uniform(-300, 300, (VOICES, 3))[None] + t * rng.uniform(-20, 20, (VOICES, 3))[None]
    s = scene([{"id": f"n{i}", "sample": noise[i % 4], "ref_distance": 5.0} for i in range(VOICES)], places, frame_end=frames, fps=fps,
              settings={"detail_voices": 24, "reverb": "forest",
                        **({"channels": "ambisonic", "ambisonic_order": order} if order else {"pan_reference": "camera"})})
    render.render(s, (1, 5))  # compiles
    took = []
    for _ in range(2):
        at = time.perf_counter()
        render.render(s)
        took.append(time.perf_counter() - at)
    print(json.dumps([min(took), resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6]))


def orders() -> None:
    angle = np.linspace(0, math.pi, 18001)
    rows = []
    for order in (0, *ORDERS):
        env = {**os.environ, "PYTHONPATH": str(REPO)}
        got = subprocess.run([sys.executable, __file__, "--cost", str(order)], check=True, capture_output=True, text=True, env=env)
        seconds, memory = json.loads(got.stdout.splitlines()[-1])
        channels = layout.ambisonic(order).count if order else 2
        row = [order or "stereo", channels]
        if order:
            b = beam(order, angle) ** 2
            energy = np.trapezoid(b * np.cos(angle) * np.sin(angle), angle) / np.trapezoid(b * np.sin(angle), angle)
            row += [f"{2 * math.degrees(angle[np.argmax(b < 0.5)]):.0f}", f"{math.degrees(math.acos(energy)):.0f}"]
        else:
            row += ["–", "–"]
        rows.append([*row, f"{channels * 4 * RATE * 60 / 1e6:.0f}", f"{seconds:.1f}", f"{memory:.1f}"])
    print(f"\n(3) orders; render of {COST_S} s with {VOICES} moving sources, 24 of them near, and reverb\n")
    print(table(["order", "channels", "beam, -3 dB (°)", "spread (°)", "MB per minute", "render (s)", "memory (GB)"], rows))
    beams(angle)


def beams(angle: np.ndarray) -> None:
    fig, ax = plt.subplots(figsize=(7.2, 3.8), layout="constrained")
    for order, colour in BLUES.items():
        y = 20 * np.log10(np.maximum(np.abs(beam(order, angle)), 1e-6))
        ax.plot(np.degrees(angle), y, color=colour, lw=2, label=f"order {order}, {(order + 1) ** 2} channels")
    ax.set(xlim=(0, 180), ylim=(-50, 2), xticks=range(0, 181, 30))
    ax.set_xlabel("loudspeaker away from the source's direction (°)", color=MUTED)
    ax.set_ylabel("level (dB)", color=MUTED)
    ax.set_title("How wide one source is played", loc="left", fontsize=11, color=INK)
    ax.grid(color=GRID, lw=0.6)
    ax.set_axisbelow(True)
    ax.tick_params(colors=MUTED)
    for side in ax.spines.values():
        side.set_visible(False)
    ax.legend(frameon=False, loc="upper right")
    save(fig, "e32_orders.png")


def reverberation() -> None:
    names, order = presets(), 2
    levels, shares, alike = [], [], []
    for name in names:
        stereo, env = (reverb.environment(name, RATE, layout=at) for at in (layout.STEREO, layout.ambisonic(order)))
        wanted = (reverb.critical_distance(name) / (reverb.OPEN_AIR_DISTANCE if name in reverb.OPEN_AIR else 1)) ** 2
        w = env.layout.heard(env.ir)
        levels.append([to_db(reverb.mid_band_energy(stereo.ir, RATE) * wanted), to_db(reverb.mid_band_energy(w, RATE) * wanted),
                       to_db(np.sum(w ** 2) / np.sum(stereo.ir ** 2))])
        power = np.sum(env.ir ** 2, axis=0)
        shares.append(to_db(power / power[0]))
        p = preset(name)
        late = env.ir[int((p["reflections_delay"] + p["late_reverb_delay"]) * RATE):]
        alike.append([np.abs(np.corrcoef(x.T) - np.eye(env.layout.count)).max() for x in (env.ir, late)])
    levels, shares = np.array(levels), np.array(shares)
    print(f"\n(4) impulse responses of {len(names)} presets\n")
    print(table(["", "mean (dB)", "standard deviation", "lowest", "highest"], [
        [what, *(f"{f(levels[:, i]):+.2f}" if f is not np.std else f"{f(levels[:, i]):.2f}" for f in (np.mean, np.std, np.min, np.max))]
        for i, what in enumerate(("stereo: 500 Hz to 2 kHz against the preset's gains and decay times", "W: the same",
                                  "W against stereo, all frequencies"))]))
    print()
    print(table(["degree", "a sound from all sides has (dB re W)", "mean over presets and channels", "standard deviation"], [
        [n, f"{-to_db(2 * n + 1):.2f}", f"{shares[:, n * n:(n + 1) ** 2].mean():.2f}", f"{shares[:, n * n:(n + 1) ** 2].std():.2f}"]
        for n in range(1, order + 1)]))
    whole, late = np.array(alike).T
    print(f"\nlargest correlation between two channels: median over the presets {np.median(whole):.2f}, highest {whole.max():.2f}; "
          f"after the early reflections {np.median(late):.2f}, and above 0.1 in {np.sum(late > 0.1)} presets")


def beds() -> None:
    rng = np.random.default_rng(3)
    a, b = 0.1 * rng.standard_normal((2, 6 * RATE))
    meter, rows = pyloudnorm.Meter(RATE), []
    for what, x in {"the same left and right": (a, a), "independent": (a, b), "left only": (a, 0 * a),
                    "half of each (correlation 0.5)": (a, 0.5 * a + math.sqrt(0.75) * b), "opposite": (a, -a)}.items():
        path = sample("bed.wav", np.stack(x, axis=1))
        both = [render.render(scene([{"id": "bed", "sample": path, "spatial": False}], [[0, 0, 0]], frame_end=150, settings=more)).audio
                for more in ({}, {"channels": "ambisonic"})]
        stereo, w = both[0], both[1]
        back = 0.5 * np.stack([w[:, 0] + w[:, 1], w[:, 0] - w[:, 1]], axis=1)
        loud = [meter.integrated_loudness(x) for x in (stereo, w[:, :1])]
        rows.append([what, f"{np.abs(back - stereo).max():.0e}", "silent" if not np.isfinite(loud[1]) else f"{loud[1] - loud[0]:+.2f}"])
    print("\n(5) a stereo sound without a place\n")
    print(table(["left and right", "played back in stereo: largest difference", "loudness of W against stereo (LU)"], rows))


def main() -> None:
    directions()
    if shutil.which("blender"):
        panorama()
    else:
        print("\n(2) needs Blender on PATH")
    orders()
    reverberation()
    beds()


if __name__ == "__main__":
    if "--cost" in sys.argv:
        cost(int(sys.argv[-1]))
    else:
        main()
