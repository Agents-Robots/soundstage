"""E36: what puts a sound outside the head on headphones. (1) How far the direct sound is above the reverberation in the
place itself and in a mix. (2) Two rooms, computed wall by wall and heard through the head of ``panner=binaural``: how much the
level difference between the ears moves, the cue that goes with sounds outside the head. (3) The same in renders, with the
reverberation as in a mix, 5 dB louder and at the level of the place, for ``hybrid`` and ``binaural``. (4) Other environments.
"""

from __future__ import annotations

import math

import matplotlib
import numpy as np
from scipy.signal import oaconvolve

from soundstage.engine import hrtf, reverb

from common import RATE, render, sample, save, scene, table

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

DISTANCE = 2.5
PRESETS = ("livingroom", "room", "wooden_smallroom", "bathroom", "stoneroom", "hangar", "city_streets", "forest")
ROOMS = {"small": ((5.0, 8.0, 2.5), 0.4), "large": ((10.0, 16.0, 4.0), 1.2)}
"""Size (m) and reverberation time (s) of the two rooms of Hoppe et al. 2024."""
SENDS = {"none": None, "as in a mix": 0.0, "+5 dB": 5.0, "+10 dB, as in the place": 10.0}
WINDOW = int(0.020 * RATE)
HIGH_HZ = 1000.0
SPEED = 343.0
INK, MUTED, GRID = "#0b0b0b", "#6b6a65", "#e4e3de"
ROOM, RENDER = "#eb6834", "#2a78d6"


def erb(f):
    return 21.4 * np.log10(1 + 0.00437 * f)


F = np.fft.rfftfreq(WINDOW, 1 / RATE)
CENTRES = np.arange(erb(HIGH_HZ), erb(16000.0))
BANDS = np.clip(1 - np.abs(erb(F)[None] - CENTRES[:, None]), 0, None)


def pink(seconds: float) -> np.ndarray:
    rng = np.random.default_rng(1)
    spectrum = np.fft.rfft(rng.standard_normal(int(seconds * RATE)))
    f = np.fft.rfftfreq(int(seconds * RATE), 1 / RATE)
    x = np.fft.irfft(spectrum / np.sqrt(np.maximum(f, 50.0)))
    return 0.1 * x / x.std()


def in_windows(x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Power (windows, bands, ears) and cross spectrum (windows, bands) in windows of 20 ms, above 1 kHz."""
    at = np.arange(0, len(x) - WINDOW, WINDOW // 2)
    spectra = np.fft.rfft(np.stack([x[i:i + WINDOW] for i in at]) * np.hanning(WINDOW)[None, :, None], axis=1)
    return (np.einsum("nfe,bf->nbe", np.abs(spectra) ** 2, BANDS),
            np.einsum("nf,bf->nb", spectra[..., 0] * spectra[..., 1].conj(), BANDS))


def at_the_ears(x: np.ndarray) -> tuple[float, float]:
    """Standard deviation (dB) of the level difference between the ears from window to window, and their coherence (0 to 1);
    means over the bands above 1 kHz."""
    power, cross = in_windows(x)
    moves = (10 * np.log10(power[..., 0] / power[..., 1])).std(axis=0).mean()
    alike = np.abs(cross.sum(axis=0)) / np.sqrt(power[..., 0].sum(axis=0) * power[..., 1].sum(axis=0))
    return float(moves), float(alike.mean())


def above(direct: np.ndarray, rest: np.ndarray) -> float:
    """dB by which the one is above the other, over the bands above 1 kHz."""
    a, b = (in_windows(x)[0].mean(axis=0).sum(axis=1) for x in (direct, rest))
    return float(np.mean(10 * np.log10(a / b)))


def room(size, t60: float, distance: float, head: hrtf.Head) -> tuple[np.ndarray, np.ndarray]:
    """Responses (n, ears) of the direct sound and of the reflections of a box with equal walls, from its mirror images, for a
    source ahead. The listener is off the middle: there both ears would hear the walls alike."""
    size = np.asarray(size)
    area = 2 * (size[0] * size[1] + size[1] * size[2] + size[0] * size[2])
    keeps = math.sqrt(math.exp(-0.161 * size.prod() / (area * t60)))  # Eyring
    ear = np.array([0.42 * size[0], 1.0, 1.3])
    source = ear + [0.0, distance, 0.0]
    reach = SPEED * min(t60, 0.6)
    rooms = np.stack(np.meshgrid(*(np.arange(-(n := int(reach / (2 * s)) + 1), n + 1) for s in size), indexing="ij"), -1).reshape(-1, 3)
    images, walls = [], []
    for mirrored in np.ndindex(2, 2, 2):
        mirrored = np.array(mirrored)
        images.append((1 - 2 * mirrored) * source + 2 * rooms * size - ear)
        walls.append(np.abs(rooms - mirrored).sum(axis=1) + np.abs(rooms).sum(axis=1))
    images, walls = np.concatenate(images), np.concatenate(walls)
    far = np.linalg.norm(images, axis=1)
    images, walls, far = images[far < reach], walls[far < reach], far[far < reach]
    towards = np.stack([images[:, 0], images[:, 2], -images[:, 1]], axis=1) / far[:, None]  # right, up, back
    grid = hrtf.sphere(2400)
    nearest = np.concatenate([np.argmax(part @ grid.T, axis=1) for part in np.array_split(towards, max(len(far) // 4000, 1))])
    late, level = head.delay(grid), keeps ** walls / far
    direct, rest = np.zeros((int(reach / SPEED * RATE) + 1000, 2)), np.zeros((int(reach / SPEED * RATE) + 1000, 2))
    first = int(np.argmin(far))
    others = np.arange(len(far)) != first
    for e in range(2):
        filters = head.filters(grid, e)
        t = (far / SPEED + late[nearest, e]) * RATE
        i, part = t.astype(int), t - t.astype(int)
        for which, out in ((~others, direct), (others, rest)):
            for tap in range(filters.shape[1]):
                a = level[which] * filters[nearest[which], tap]
                np.add.at(out[:, e], i[which] + tap, a * (1 - part[which]))
                np.add.at(out[:, e], i[which] + tap + 1, a * part[which])
    return direct, rest


def places() -> None:
    print(f"\n(1) direct sound above the reverberation, {DISTANCE} m away, 500 Hz to 2 kHz (dB)\n")
    rows = []
    for name in PRESETS:
        place = 20 * math.log10(reverb.critical_distance(name) / DISTANCE)
        rows.append([f"`{name}`", f"{reverb.critical_distance(name):.1f}", f"{place:+.1f}", f"{place + reverb.MIX_DB:+.1f}"])
    print(table(["environment", "equally loud at (m)", "in the place", "in a mix"], rows))


def rooms(noise: np.ndarray) -> list[tuple[float, float]]:
    print("\n(2) pink noise ahead in two rooms, through the head; bands above 1 kHz\n")
    head, rows, points = hrtf.head(None, RATE), [], []
    for name, (size, t60) in ROOMS.items():
        for distance in (1.0, DISTANCE, 5.0):
            direct, rest = (oaconvolve(noise[:, None], ir, axes=0)[RATE:5 * RATE] for ir in room(size, t60, distance, head))
            ratio, (moves, alike) = above(direct, rest), at_the_ears(direct + rest)
            points.append((ratio, moves))
            rows.append([name, " × ".join(f"{s:g}" for s in size), t60, distance, f"{ratio:+.1f}", f"{moves:.2f}", f"{alike:.2f}"])
    print(table(["room", "size (m)", "reverberation (s)", "distance (m)", "direct above reflections (dB)", "level difference moves by (dB)", "coherence"], rows))
    return points


def heard(path, panner: str, angle: float, environment: str | None, send: float) -> np.ndarray:
    """``send``: reverberation (dB) above that of a mix for loudspeakers, whichever the panner."""
    a = math.radians(angle)
    send -= reverb.MIX_DB if panner == "binaural" else 0.0
    s = scene([{"id": "noise", "sample": path, "mode": "loop"}], [[DISTANCE * math.sin(a), DISTANCE * math.cos(a), 0.0]],
              frame_end=150, settings={"panner": panner, "reverb": environment, "reverb_send_db": send})
    return render.render(s).audio[RATE:5 * RATE]


def renders(noise: np.ndarray) -> list[tuple[float, float]]:
    print(f"\n(3) renders, {DISTANCE} m away, `livingroom`; bands above 1 kHz: direct above reverberation (dB) / "
          "level difference moves by (dB) / coherence\n")
    path, points = sample("pink.wav", noise), []
    sides = {"ahead": 0.0, "30° right": 30.0, "right": 90.0, "behind": 180.0}
    rows = []
    for panner in ("binaural", "hybrid"):
        for side, angle in sides.items():
            dry, row = heard(path, panner, angle, None, 0.0), [f"`{panner}`", side]
            for send in SENDS.values():
                x = dry if send is None else heard(path, panner, angle, "livingroom", send)
                moves, alike = at_the_ears(x)
                ratio = "–" if send is None else f"{above(dry, x - dry):+.1f}"
                if send is not None and (panner, side) == ("binaural", "ahead"):
                    points.append((above(dry, x - dry), moves))
                row.append(f"{ratio} / {moves:.2f} / {alike:.2f}")
            rows.append(row)
    print(table(["panner", "source", *SENDS], rows))

    print(f"\n(4) `binaural`, ahead, {DISTANCE} m away, other environments; as in (3)\n")
    dry, rows = heard(path, "binaural", 0.0, None, 0.0), []
    for name in PRESETS:
        row = [f"`{name}`"]
        for send in (0.0, 5.0, 10.0):
            x = heard(path, "binaural", 0.0, name, send)
            row.append("{:+.1f} / {:.2f} / {:.2f}".format(above(dry, x - dry), *at_the_ears(x)))
        rows.append(row)
    print(table(["environment", *list(SENDS)[1:]], rows))
    return points


def figure(walls: list[tuple[float, float]], mixes: list[tuple[float, float]]) -> None:
    fig, ax = plt.subplots(figsize=(8, 4.6), facecolor="white")
    ax.plot(*np.array(walls).T, color=ROOM, lw=0, marker="s", ms=9, mec="white", mew=1.5, label="two rooms, wall by wall, 1 to 5 m")
    ax.plot(*np.array(mixes).T, color=RENDER, lw=2, marker="o", ms=9, mec="white", mew=1.5, label=f"renders, livingroom, {DISTANCE} m")
    for at, what in zip(mixes, ("as in a mix", "+5 dB", "+10 dB, as in the place"), strict=True):
        ax.annotate(what, at, (-10, -4), textcoords="offset points", color=INK, fontsize=10, ha="right")
    ax.set_xlabel("direct sound above the reverberation (dB), above 1 kHz", color=MUTED)
    ax.set_ylabel("level difference between the ears moves by (dB)", color=MUTED)
    ax.set_title("A sound ahead, on headphones: what the room does to the two ears", loc="left", color=INK, fontsize=12)
    ax.set_ylim(0, None)
    ax.grid(color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(colors=MUTED, length=0)
    ax.spines[:].set_visible(False)
    ax.legend(frameon=False, labelcolor=INK)
    save(fig, "e36_outside_the_head.png")


if __name__ == "__main__":
    noise = pink(6.0)
    places()
    figure(rooms(noise), renders(noise))
