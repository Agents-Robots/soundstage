"""E23: sounds at contacts. (1) Things that fall: time and level of the landing found in the baked samples, against
the exact ones. (2) Feet that are put down gently, as keyframes do it: how even the levels of equal steps are, and
whether faster ones are louder by as much as they should be. (3) Landings that are none: wheels with corners against
boxes that tumble. (4) What the speed does to the spectrum of a blow (Hertz contact), the limit of a level alone.
(5) In Blender: simulated balls, and what the search costs. Needs Blender.
"""

import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import matplotlib
import numpy as np

from soundstage.blender.landings import Tipping, landings, of_body

from common import REPO, SCRATCH, sample, save, sine, table

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

G, REACH, LEAST = 9.81, 0.04, 0.1  # for a body of 0.4 m
SUBSTEPS = 4


def sample_times(seconds: float, fps: float, substeps: int = SUBSTEPS) -> np.ndarray:
    return np.arange(round(seconds * fps) * substeps + 1) / (fps * substeps)


def by_frames(height, seconds: float, fps: float) -> np.ndarray:
    """Straight lines between whole frames, as simulations come out of Blender."""
    whole = sample_times(seconds, fps, 1)
    return np.interp(sample_times(seconds, fps), whole, height(whole))


def closing_speeds(t: np.ndarray, z: np.ndarray) -> np.ndarray:
    return np.concatenate([[0.0], -np.diff(z) / np.diff(t)])


def first_touch(t: np.ndarray, z: np.ndarray, reach: float = REACH) -> tuple[float, float]:
    """The simple way: the first sample within reach after the gap was open, and the speed of the step to it."""
    away = int(np.argmax(z > reach))
    k = away + int(np.argmax(z[away:] <= reach))
    return t[k], (z[k - 1] - z[k]) / (t[k] - t[k - 1])


def found(t: np.ndarray, z: np.ndarray, fps: float) -> tuple[np.ndarray, np.ndarray]:
    return landings(t, z, closing_speeds(t, z), REACH, LEAST, 1 / fps)


def spread(values: list[float]) -> str:
    """Median and the range of 95 %."""
    v = np.array(values)
    return f"{np.median(v):+.1f} ({np.percentile(v, 2.5):+.1f} to {np.percentile(v, 97.5):+.1f})"


# 1. a ball falls from a random height at a random time, and springs back
rng = np.random.default_rng(0)
rows, errors = [], {}
for fps in (24, 30, 60):
    for simulated in (False, True):
        ours, simple, missed = [], [], 0
        for _ in range(1000):
            h, start, e = 0.05 * 100 ** rng.random(), rng.uniform(0.2, 0.2 + 1 / fps), rng.uniform(0.0, 0.8)
            at, v = start + np.sqrt(2 * h / G), np.sqrt(2 * G * h)

            def height(t):
                up = e * v * (t - at) - 0.5 * G * (t - at) ** 2
                return np.where(t < at, h - 0.5 * G * np.maximum(t - start, 0) ** 2, np.maximum(up, 0.0))

            seconds = np.ceil((at + 2 * e * v / G + 0.3) * fps) / fps
            t = sample_times(seconds, fps)
            z = by_frames(height, seconds, fps) if simulated else height(t)
            hits, speeds = found(t, z, fps)
            if not len(hits) or abs(hits[0] - at) > 0.1:
                missed += 1
                continue
            ours.append((1000 * (hits[0] - at), 20 * np.log10(speeds[0] / v)))
            if (z[int(np.argmax(z > REACH)):] <= REACH).any():
                when, speed = first_touch(t, z)
                simple.append((1000 * (when - at), 20 * np.log10(max(speed, 1e-3) / v)))
        ours, simple = np.array(ours), np.array(simple)
        errors[fps, simulated] = ours, simple
        rows.append([fps, "lines between frames" if simulated else "exact", spread(simple[:, 0]), spread(ours[:, 0]),
                     spread(simple[:, 1]), spread(ours[:, 1]), missed])
print("\n1. A fall from 0.05 to 5 m, found in 4 samples per frame: median error and the range of 95 % of 1000 falls\n")
print(table(["fps", "motion", "time, first sample in reach (ms)", "time, the engine's (ms)",
             "level, speed of the last step (dB)", "level, the engine's (dB)", "missed"], rows))


# 2. feet: down from `lift` in `duration` with Blender's default easing (Bezier, flat at both keys)
def eased(phase: np.ndarray) -> np.ndarray:
    """Blender's Bezier curve between two keys with horizontal handles of a third of the distance: s² (3 − 2 s)."""
    s = np.clip(phase, 0, 1)
    return s * s * (3 - 2 * s)


rows, fps = [], 24
for frames in (3, 4, 6, 9, 12):
    lift, duration, ours, simple, early, misses = 0.15, frames / fps, [], [], [], 0
    for _ in range(300):
        start = 1.0 + rng.random() / fps
        t = sample_times(3.0, fps)
        z = lift * (eased((t - 0.4) / 0.4) - eased((t - start) / duration))
        hits, speeds = found(t, z, fps)
        if len(hits) != 1:
            misses += 1
            continue
        ours.append(20 * np.log10(speeds[0]))
        early.append(1000 * (start + duration - hits[0]))
        when, speed = first_touch(t, z)
        simple.append(20 * np.log10(speed))
    top = 1.5 * lift / duration
    rows.append([f"{frames} frames", f"{top:.2f}", f"{np.mean(early):.0f}", f"{np.ptp(simple):.1f}", f"{np.ptp(ours):.1f}",
                 f"{np.mean(simple) - 20 * np.log10(top):+.1f}", f"{np.mean(ours) - 20 * np.log10(top):+.1f}", misses])
print("\n2. Feet put down from 0.15 m with eased keyframes, at 300 places between the frames (24 fps)\n")
print(table(["way down takes", "highest speed (m/s)", "found before it is at rest (ms)",
             "levels of equal steps differ by, last step's speed (dB)", "the engine's (dB)",
             "mean against the highest speed, last step's (dB)", "the engine's (dB)", "missed"], rows))


# 3. what rolls and what tumbles, on its corners
def turning(corners: int, turns_per_s: float, seconds: float = 4.0) -> int:
    """Landings of a polygon of 1 m radius that rolls over level ground without slipping."""
    t, turn, cells = sample_times(seconds, 24), 2 * np.pi / corners, 3
    a = 2 * np.pi * np.arange(corners) / corners
    outline, tipping, before, rows = np.stack([np.sin(a), np.cos(a)], axis=1), Tipping(), None, []
    for angle in 2 * np.pi * turns_per_s * t:
        n, c, s = np.round(angle / turn), np.cos(angle), np.sin(angle)
        centre = [n * 2 * np.sin(turn / 2) + np.sin(angle - n * turn), np.cos(angle - n * turn)]
        points = outline @ np.array([[c, -s], [s, c]]) + centre
        cell = np.minimum((points[:, 0] - points[:, 0].min()) / np.ptp(points[:, 0]) * cells, cells - 1).astype(int)
        high, row = tipping.step(points, np.array([0.0, 1.0])), np.full((3, cells), [[np.inf], [0.0], [0.0]])
        for i in np.unique(cell):
            mine = np.nonzero(cell == i)[0]
            low = mine[np.argmin(points[mine, 1])]
            row[:, i] = points[low, 1], 0.0 if before is None else before[mine, 1].min() - points[mine, 1].min(), high[low]
        before = points
        rows.append(row)
    gaps, closing, tipped = np.array(rows).transpose(1, 0, 2)
    return len(of_body(t, gaps, closing * 24 * SUBSTEPS, tipped, 2.8, 0.1, LEAST, 1 / 24)[0])


SPEEDS = (0.25, 0.5, 1.0, 2.0)
rows = [[f"{corners} corners", *(f"{turning(corners, turns)} of {round(4 * turns * corners)}" for turns in SPEEDS)]
        for corners in (3, 4, 5, 6, 8, 12, 24, 48)]
print("\n3. Landings heard of a body that rolls for 4 s, of the times one of its sides came down flat\n")
print(table(["cross-section", *(f"{turns:g} turns/s" for turns in SPEEDS)], rows))


# 4. Hertz contact: the force m x'' = −k x^1.5 of a blow, and of one twice as fast
def blow(v: float, m: float = 1.0, k: float = 1.0, dt: float = 1e-4) -> np.ndarray:
    x, force = 0.0, []
    while x >= 0.0:
        f = k * x ** 1.5
        force.append(f)
        v -= f / m * dt / 2
        x += v * dt
        v -= k * max(x, 0.0) ** 1.5 / m * dt / 2
    return np.array(force)


one, two = blow(1.0), blow(2.0)
T = len(one) * 1e-4
rows = []
for share in (0.0, 0.25, 0.5, 1.0):
    f = share / T
    a, b = (abs(np.sum(x * np.exp(-2j * np.pi * f * 1e-4 * np.arange(len(x))))) for x in (one, two))
    rows.append([f"{share:g} / T", f"{20 * np.log10(b / a):+.1f}"])
print(f"\n4. A blow twice as fast: contact time × {len(two) / len(one):.3f}, highest force "
      f"{20 * np.log10(two.max() / one.max()):+.1f} dB; its spectrum at frequency f, T being the contact time of the slow one\n")
print(table(["f", "level (dB)"], rows))

# 5. in Blender
BUILD = r'''
import bpy, json, sys
wav, out, objects, contact = sys.argv[-4], sys.argv[-3], int(sys.argv[-2]), sys.argv[-1] == "1"
bpy.ops.wm.read_factory_settings(use_empty=True)
s = bpy.context.scene
s.render.fps, s.frame_start, s.frame_end = 24, 1, 120
bpy.ops.object.camera_add(location=(0, -10, 2), rotation=(1.5, 0, 0)); s.camera = bpy.context.object
bpy.ops.mesh.primitive_plane_add(size=400); ground = bpy.context.object
tag = {"sample": wav, "occlusion": False, **({"mode": "contact"} if contact else {"mode": "once", "frame": 1})}
if objects:
    mesh = bpy.data.meshes.new_from_object(ground)
    bpy.ops.mesh.primitive_cube_add(size=1); cube = bpy.context.object.data
    for i in range(objects):
        o = bpy.data.objects.new("House", cube); o.location = (5 * (i % 60) - 150, 5 * (i // 60) + 20, 0.5)
        s.collection.objects.link(o)
    for i in range(10):
        bpy.ops.mesh.primitive_cube_add(size=0.4, location=(30 * i - 150, 20, 5)); o = bpy.context.object  # above a roof
        for k in range(12):
            o.location.z = 1.2 + 0.3 * (k % 2); o.keyframe_insert("location", frame=1 + 10 * k)
        o["sfx"] = json.dumps(tag)
else:
    s.gravity = (0, 0, -9.81)
    bpy.ops.object.select_all(action="DESELECT"); ground.select_set(True); bpy.context.view_layer.objects.active = ground
    bpy.ops.rigidbody.object_add(type="PASSIVE")
    ground.rigid_body.restitution, ground.rigid_body.collision_shape = 1.0, "BOX"
    for i, h in enumerate((0.5, 1.0, 2.0, 5.0)):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.2, location=(3 * i, 0, h + 0.2)); o = bpy.context.object
        o.name = f"Ball {h:g}"
        bpy.ops.rigidbody.object_add()
        b = o.rigid_body
        b.restitution, b.collision_shape, b.linear_damping, b.angular_damping = 0.6, "SPHERE", 0.0, 0.0
        b.use_margin, b.collision_margin = True, 0.0
        o["sfx"] = json.dumps(tag)
bpy.ops.wm.save_as_mainfile(filepath=out)
'''


def baked(objects: int, contact: bool) -> tuple[dict, float]:
    folder = Path(tempfile.mkdtemp(dir=SCRATCH.name))
    script, blend = folder / "build.py", folder / "shot.blend"
    script.write_text(BUILD)
    wav = sample("thud.wav", sine(200, 0.2))
    subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(script), "--",
                    wav, str(blend), str(objects), str(int(contact))], check=True, capture_output=True)
    began = time.perf_counter()
    subprocess.run([sys.executable, "-m", "soundstage.cli", "bake", str(blend), "--substeps", str(SUBSTEPS), "--out",
                    str(folder)], check=True, capture_output=True, cwd=REPO)
    return json.loads((folder / "scene.json").read_text()), time.perf_counter() - began


rows = []
for source in baked(0, True)[0]["sources"]:
    h = float(source["id"].split(":")[0].split()[1])
    at, v = (np.array(source["frame"]) - 1) / 24, np.array(source["contacts"]["speed"])
    n = min(3, len(at))
    rows.append([f"{h:g} m", len(at), f"{1000 * (at[0] - np.sqrt(2 * h / G)):+.0f}",
                 f"{20 * np.log10(v[0] / np.sqrt(2 * G * h)):+.2f}",
                 " / ".join(f"{b / a:.2f}" for a, b in zip(v[:n - 1], v[1:n])),
                 " / ".join(f"{g * t / (2 * s):.2f}" for g, t, s in zip([G] * n, np.diff(at)[:n - 1], v[1:n]))])
print("\n5. Rigid bodies in Blender (24 fps, Blender's own 10 simulation steps per frame, bounciness 0.6)\n")
print(table(["dropped from", "landings", "first: time (ms)", "first: level (dB)", "speeds, each to the one before",
             "time between two, to the flight that the speed gives"], rows))

rows = []
for objects in (100, 1000, 3000):
    without = min(baked(objects, False)[1] for _ in range(2))
    (scene, first), (_, second) = baked(objects, True), baked(objects, True)
    counts = [len(s["frame"]) for s in scene["sources"]]
    rows.append([objects, f"{without:.1f}", f"{min(first, second):.1f}", f"{min(counts)} to {max(counts)}"])
print("\n6. Bake of 120 frames with 10 bodies that land every 20 frames among so many objects (s, Blender's start included)\n")
print(table(["objects", "sounds at given frames", "sounds at contacts", "contacts found per body"], rows))

# the figure: one fall as the bake sees it, and the errors of all of them
fig, axes = plt.subplots(1, 2, figsize=(11, 3.8), gridspec_kw={"width_ratios": [1.25, 1]})
ax, fps, h = axes[0], 24, 0.5
start = 0.85 / fps
at, v = start + np.sqrt(2 * h / G), np.sqrt(2 * G * h)


def fall(t):
    up = 0.5 * v * (t - at) - 0.5 * G * (t - at) ** 2
    return np.where(t < at, h - 0.5 * G * np.maximum(t - start, 0) ** 2, np.maximum(up, 0.0))


fine, t = np.linspace(0, 0.75, 2000), sample_times(0.75, fps)
z = by_frames(fall, 0.75, fps)
hits, _ = found(t, z, fps)
ax.plot(fine * fps, fall(fine), color="#c3c2b7", lw=6, label="the motion")
ax.plot(t * fps, z, color="#2a78d6", lw=1.2, marker="o", ms=3.5, label="as baked: lines between frames")
ax.plot(hits * fps, np.zeros(len(hits)), "v", color="#eb6834", ms=9, ls="none", label="landings found", clip_on=False, zorder=5)
ax.set(xlim=(6, 18), ylim=(0, 0.35), xlabel="frame", ylabel="gap to the floor (m)", title="A ball that no sample shows on the floor")
ax.set_xticks(range(6, 19, 2))
ax = axes[1]
ours, simple = errors[24, True]
late = int((simple[:, 0] > 60).sum())
ax.plot(simple[:, 0], simple[:, 1], ".", color="#c3c2b7", ms=3, label=f"first sample in reach\n({late} more are later than 60 ms)")
ax.plot(ours[:, 0], ours[:, 1], ".", color="#2a78d6", ms=3, label="the engine's")
ax.set(xlabel="error of the time (ms)", ylabel="error of the level (dB)", title="1000 simulated falls, 24 fps", xlim=(-60, 60))
for ax in axes:
    ax.grid(color="#e1e0d9", lw=0.6)
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False, markerscale=1.0 if ax is axes[0] else 3.0, loc="upper right" if ax is axes[0] else "lower left")
fig.tight_layout()
save(fig, "e23_contacts.png")
