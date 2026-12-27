"""E34: 5.1 and 7.1 (``channels=5.1``). (1) Where a source is and how loud, rendered. (2) What reaches the ears of a listener
in the middle: the time and the level between them, against a real source there. (3) The reverberation at the ears, by which
loudspeakers play it. (4) Ambisonics on these loudspeakers, for recorded rooms. (5) How strong the reverb presets are, against
stereo. (6) The same mix folded down to stereo. (7) Loudness and the names of the channels, as ffmpeg reads them.
(8) Cost.

The ears are those of the KU 100 that comes with SoundStage (``engine/hrtf.py``). Part 7 needs ffmpeg.
"""

from __future__ import annotations

import math
import resource
import subprocess
import time
from pathlib import Path

import matplotlib
import numpy as np

from soundstage import preview
from soundstage.engine import ambisonics, hrtf, layout, loudness, mix, reverb, surround
from soundstage.presets import presets

from common import RATE, SCRATCH, render, sample, save, scene, sine, table

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

N = 4096
F = np.fft.rfftfreq(N, 1 / RATE)
INK, MUTED, GRID = "#0b0b0b", "#6b6a65", "#e4e3de"
PAIRS = {"C": "#0b0b0b", "L": "#2a78d6", "Ls": "#eb6834", "Lss": "#eb6834", "Lrs": "#1baf7a"}
LAYOUTS = {"stereo": layout.Layout("stereo", ("L", "R"), (1.0, 1.0), azimuths=(-30.0, 30.0)), **layout.SURROUND}


def towards(azimuth, elevation=0.0) -> np.ndarray:
    """Directions in camera space, azimuth in degrees to the right."""
    a, e = np.radians(azimuth), np.radians(elevation)
    return np.stack(np.broadcast_arrays(np.sin(a) * np.cos(e), np.sin(e), -np.cos(a) * np.cos(e)), axis=-1)


def places(at: layout.Layout) -> tuple[list[int], np.ndarray]:
    """The channels with a loudspeaker, and where these stand."""
    used = [c for c, a in enumerate(at.azimuths) if a is not None]
    return used, towards(np.array([at.azimuths[c] for c in used]))


def gains(azimuth: np.ndarray, name: str, law: str = "amplitude") -> np.ndarray:
    """Of the loudspeakers of ``places``. ``law="power"``: the squares of the gains follow the tangent law instead.
    Stereo plays what is outside its loudspeakers from the nearer one, and what is behind as if it were ahead."""
    at = LAYOUTS[name]
    used, _ = places(at)
    if name == "stereo":
        lateral = np.degrees(np.arcsin(np.sin(np.radians(azimuth))))
        azimuth = np.clip(lateral, -30, 30)
        a, b = np.sin(np.radians(30 - azimuth)), np.sin(np.radians(30 + azimuth))
        g = np.stack([a, b], axis=-1) / np.hypot(a, b)[..., None]
    else:
        g = surround.gains(towards(azimuth), at)[..., used]
    return g if law == "amplitude" else np.sqrt(g / g.sum(axis=-1, keepdims=True))


def rendered() -> None:
    rng = np.random.default_rng(1)
    tone = sample("tone.wav", sine(1000.0, 2.0, 0.5))
    q = rng.standard_normal((100, 3))
    q[:50, 1] = 0.0  # half of them level with the listener
    q /= np.linalg.norm(q, axis=1, keepdims=True)
    world = 10 * np.stack([q[:, 0], -q[:, 2], q[:, 1]], axis=1)

    def levels(settings: dict) -> np.ndarray:
        out = []
        for place in world:
            x = render.render(scene([{"sample": tone, "loop_crossfade": 0.0}], [place], frame_end=45,
                                    settings={"pan_reference": "camera", **settings})).audio[RATE // 2: RATE]
            out.append(np.sqrt(2 * (x ** 2).mean(axis=0)))
        return np.array(out)

    stereo = np.sqrt((levels({"panner": "amplitude"}) ** 2).sum(axis=1))
    rows = []
    for name in layout.SURROUND:
        g = levels({"channels": name})
        used, d = places(LAYOUTS[name])
        low = np.abs(q[:, 1]) < math.sin(math.radians(45))
        sums = g[:, used] @ d
        off = np.abs(np.degrees(np.angle(np.exp(1j * (np.arctan2(sums[:, 0], -sums[:, 2]) - np.arctan2(q[:, 0], -q[:, 2]))))))
        level = 20 * np.log10(np.sqrt((g ** 2).sum(axis=1)) / stereo)
        rows.append([name, f"{off[low].max():.1e}", f"{np.abs(level).max():.1e}", f"{g[:, 3].max():.0f}"])
    print("\n(1) a tone from 100 random directions, 10 m away, half of them at the height of the listener\n")
    print(table(["", "azimuth of the loudspeakers' sum: largest error (°), up to 45° of elevation", "power against stereo: largest difference (dB)",
                 "level in LFE"], rows))


class Ears:
    """What the ears of a head get from loudspeakers around it, or from single sources."""

    def __init__(self):
        self.head = hrtf.head(None, RATE)
        self.band = (F > 200) & (F < 1500)
        self.high = (F > 1500) & (F < 16000)
        self.lags = np.arange(-900, 901) * 1e-6
        self.turn = np.exp(2j * np.pi * F[self.band] * self.lags[:, None])

    def of(self, q: np.ndarray) -> np.ndarray:
        """Spectra (ears, directions, f)."""
        late = self.head.delay(q)
        return np.stack([hrtf._spectrum(self.head.filters(q, ear), RATE, F) * np.exp(-2j * np.pi * F * late[:, ear, None]) for ear in range(2)])

    def cues(self, h: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """By how much the left ear hears it later (microseconds: where both ears' signals fit best from 200 Hz to
        1.5 kHz, noise with the same power in every octave), and by how much the right one hears it louder (dB, 1.5 to
        16 kHz, mean over bands as wide as those of hearing)."""
        cross = (h[1] * h[0].conj())[:, self.band] / F[self.band]
        later = self.lags[np.argmax((cross @ self.turn.conj().T).real, axis=1)] * 1e6
        erb = 21.4 * np.log10(1 + 0.00437 * F)
        bands = np.arange(np.ceil(erb[self.high][0]), np.floor(erb[self.high][-1]))
        power = np.stack([[(np.abs(ear[:, (erb >= b) & (erb < b + 1)]) ** 2).mean(axis=1) for b in bands] for ear in h])
        return later, (10 * np.log10(power[1] / power[0])).mean(axis=0)


def at_the_ears(ears: Ears) -> None:
    azimuth = np.arange(0, 181.0)
    real_time, real_level = ears.cues(ears.of(towards(azimuth)))
    rows, times = [], {"a real source": real_time}
    for name in LAYOUTS:
        spectra = ears.of(places(LAYOUTS[name])[1])
        for law in ("amplitude", "power"):
            t, level = ears.cues(np.einsum("ac,ecf->eaf", gains(azimuth, name, law), spectra))
            if law == "amplitude":
                times[name] = t
            if law == "power" and name == "stereo":
                continue
            cells = []
            for a, b in ((0, 30), (31, 90), (91, 180)):
                where = (azimuth >= a) & (azimuth <= b)
                cells.append(" / ".join(f"{np.sqrt(np.mean((x - y)[where] ** 2)):.{digits}f}" for x, y, digits in ((t, real_time, 0), (level, real_level, 1))))
            rows.append([name, {"amplitude": "amplitudes", "power": "powers"}[law], *cells])
    print("\n(2) rms error at the ears against a real source: time between them (µs) / level between them (dB)\n")
    print(table(["loudspeakers", "tangent law for", "0 to 30°", "31 to 90°", "91 to 180°"], rows))
    print("\nby how much the left ear hears it later (µs)\n")
    print(table(["source at (°)", *times], [[a, *(f"{t[a]:.0f}" for t in times.values())] for a in (0, 10, 20, 30, 45, 60, 75, 90, 110, 125, 135, 150, 165, 180)]))
    side = int(np.argmax(real_time))
    print("\na source at the side (90°) is heard with the time of a real one ahead at: " + ", ".join(
        f"{name} {np.interp(t[90], real_time[:side + 1], azimuth[:side + 1]):.0f}°" for name, t in times.items() if name in LAYOUTS))
    for off in (0.2, 0.5):
        path = [math.hypot(2 * math.sin(math.radians(a)) + off, 2 * math.cos(math.radians(a))) for a in (-30, 30)]
        print(f"loudspeakers at 2 m, listener {off} m to the left of the middle: R is {1000 * (path[1] - path[0]) / 343:.2f} ms later than L")
    figures(azimuth, times)


def figures(azimuth: np.ndarray, times: dict) -> None:
    turn = np.arange(-180, 180.5, 0.5)
    fig, axes = plt.subplots(2, 1, figsize=(8.6, 5.2), layout="constrained", sharex=True)
    for ax, name in zip(axes, layout.SURROUND):
        at = layout.SURROUND[name]
        g = surround.gains(towards(turn), at)
        for c, channel in enumerate(at.channels):
            if at.azimuths[c] is None:
                continue
            ax.plot(turn, np.where(g[:, c] > 1e-9, g[:, c], np.nan), lw=2, color=PAIRS[channel if channel == "C" else "L" + channel[1:]])
            ax.annotate(channel, (at.azimuths[c], 1.0), xytext=(0, 4), textcoords="offset points", ha="center", color=INK, fontsize=10)
        ax.set_ylabel("gain", color=MUTED)
        ax.set(ylim=(0, 1.18), xlim=(-180, 180), yticks=[0, 0.5, 1], xticks=range(-180, 181, 45))
        ax.set_title(name, loc="left", fontsize=11, color=INK)
        ax.grid(color=GRID, lw=0.6)
        ax.set_axisbelow(True)
        ax.tick_params(colors=MUTED)
        ax.spines[:].set_visible(False)
    axes[1].set_xlabel("azimuth of the source (°), to the right", color=MUTED)
    fig.suptitle("Which loudspeakers play a source", x=0.01, ha="left", fontsize=12, color=INK)
    save(fig, "e34_gains.png")

    fig, ax = plt.subplots(figsize=(6.6, 4.0), layout="constrained")
    for name, colour in (("a real source", INK), ("stereo", "#1baf7a"), ("5.1", "#2a78d6"), ("7.1", "#eb6834")):
        ax.plot(azimuth, times[name], color=colour, lw=2, label=name, ls="--" if name == "a real source" else "-")
    ax.set_xlabel("azimuth of the source (°)", color=MUTED)
    ax.set_ylabel("the far ear hears it later by (µs)", color=MUTED)
    ax.set(xlim=(0, 180), ylim=(0, 850), xticks=range(0, 181, 30))
    ax.grid(color=GRID, lw=0.6)
    ax.set_axisbelow(True)
    ax.tick_params(colors=MUTED)
    ax.spines[:].set_visible(False)
    ax.legend(frameon=False, loc="upper right")
    ax.set_title("Time between the ears of a listener in the middle", loc="left", fontsize=12, color=INK)
    save(fig, "e34_ears.png")


def echo_at_the_ears(ears: Ears) -> None:
    centres = np.array([63.0, 125, 250, 500, 1000, 2000, 4000, 8000])

    def alike(q: np.ndarray, power: np.ndarray) -> tuple[list[str], np.ndarray]:
        h = ears.of(q)
        coherence, level = [], []
        for f in centres:
            band = (F > f / 2 ** 0.5) & (F < f * 2 ** 0.5)
            a, b = h[0][:, band], h[1][:, band]
            cross = np.abs((power[:, None] * a * b.conj()).sum(axis=0).mean())
            own = [(power[:, None] * np.abs(x) ** 2).sum(axis=0).mean() for x in (a, b)]
            coherence.append(cross / math.sqrt(own[0] * own[1]))
            level.append(own[0])
        return [f"{c:.2f}" for c in coherence], 10 * np.log10(level)

    sphere = hrtf.sphere(hrtf.POINTS)
    row, true = alike(sphere, np.full(len(sphere), 1 / len(sphere)))
    rows = [["all directions", *row, "–"]]
    for name, at in LAYOUTS.items():
        used, d = places(at)
        for centre in (False, True) if name != "stereo" else (True,):
            share = np.array([1.0 if at.azimuths[c] or centre else 0.0 for c in used])
            row, level = alike(d, share / share.sum())
            rows.append([name + ("" if name == "stereo" else ", with C" if centre else ", without C"), *row, f"{np.abs(level - true).max():.1f}"])
    print("\n(3) independent noise of equal power from the loudspeakers: how alike both ears' signals are (coherence, 0 to 1)\n")
    print(table(["octave round (Hz)", *(f"{v:.0f}" for v in centres), "level at an ear against all directions: largest difference (dB)"], rows))


def ambisonics_on_loudspeakers() -> None:
    q, level_ones = hrtf.sphere(20_000), towards(np.arange(0, 360.0))
    rows = []
    for name, at in layout.SURROUND.items():
        used, d = places(at)
        for order in (1, 2, 3):
            plain = ambisonics.encode(d, order)  # what each loudspeaker hears of the field, as a microphone that points there
            plain = plain * np.concatenate([[2 * n + 1] * (2 * n + 1) for n in range(order + 1)])
            matrix = np.zeros(((order + 1) ** 2, at.count))
            matrix[:, used] = plain.T
            matrix /= np.linalg.norm(ambisonics.diffuse(order)[:, None] * matrix)
            for what, m in (("sampled at the loudspeakers", matrix), ("all-round", surround.decoder(order, at))):
                power = 10 * np.log10(((ambisonics.encode(q, order) @ m) ** 2).sum(axis=1))
                g2 = (ambisonics.encode(level_ones, order) @ m)[:, used] ** 2
                energy = g2 @ d / g2.sum(axis=1, keepdims=True)
                off = np.degrees(np.angle(np.exp(1j * (np.arctan2(energy[:, 0], -energy[:, 2]) - np.radians(np.arange(0, 360.0))))))
                spread = np.degrees(np.arccos(np.clip(np.linalg.norm(energy, axis=1), 0, 1)))
                rows.append([name, order, what, f"{power.min():+.1f} to {power.max():+.1f}", f"{np.sqrt((off ** 2).mean()):.0f}", f"{np.abs(off).max():.0f}", f"{spread.mean():.0f}"])
    print("\n(4) ambisonics on the loudspeakers\n")
    print(table(["", "order", "decoder", "power by direction (dB)", "direction of the energy, level sounds: rms error (°)", "largest (°)", "spread (°)"], rows))


def presets_against_stereo() -> None:
    more = {name: [] for name in layout.SURROUND}
    loud = {name: [] for name in layout.SURROUND}
    shares = {name: [] for name in layout.SURROUND}
    for preset in presets():
        stereo = reverb.environment(preset, RATE).ir
        for name, at in layout.SURROUND.items():
            ir = reverb.environment(preset, RATE, layout=at).ir
            more[name].append(10 * math.log10((ir ** 2).sum() / (stereo ** 2).sum()))
            weighted = [loudness.weighted_power(x, RATE, a).sum() for x, a in ((ir, at), (stereo, layout.STEREO))]
            loud[name].append(10 * math.log10(weighted[0] / weighted[1]))
            shares[name].append((ir ** 2).sum(axis=0) / (ir ** 2).sum())
    print(f"\n(5) reverberation of {len(more['5.1'])} presets against stereo\n")
    rows = [[name, what, f"{np.mean(v):+.2f}", f"{np.std(v):.2f}", f"{np.min(v):+.2f}", f"{np.max(v):+.2f}"]
            for name in more for what, v in (("power (dB)", more[name]), ("loudness (LU)", loud[name]))]
    print(table(["", "", "mean", "standard deviation", "lowest", "highest"], rows))
    print("\nshare of the power, mean over the presets: " + "; ".join(
        name + " " + ", ".join(f"{c} {100 * s:.0f} %" for c, s in zip(layout.SURROUND[name].channels, np.mean(v, axis=0))) for name, v in shares.items()))


def fold(name: str) -> np.ndarray:
    """The two rows of ``preview.stereo_filter``."""
    count = layout.SURROUND[name].count
    out = np.zeros((2, count))
    for row, terms in enumerate(preview.stereo_filter(count).split("|")[1:]):
        for term in terms.split("=")[1].split("+"):
            factor, _, channel = term.rpartition("*")
            out[row, int(channel[1:])] = float(factor or 1)
    return out


def folded() -> None:
    azimuth = np.array([0, 15, 30, 50, 70, 90, 110, 135, 160, 180.0])
    rows = []
    for a, own in zip(azimuth, gains(azimuth, "stereo")):
        row = [f"{a:.0f}", f"{20 * math.log10(max(own[0], 1e-9)):+.1f} / {20 * math.log10(own[1]):+.1f}" if own[0] > 1e-6 else "– / +0.0"]
        for name in layout.SURROUND:
            two = fold(name) @ surround.gains(towards(a), layout.SURROUND[name])
            row += [" / ".join(f"{20 * math.log10(v):+.1f}" if v > 1e-6 else "–" for v in two), f"{10 * math.log10((two ** 2).sum()):+.1f}"]
        rows.append(row)
    print("\n(6) one source, folded down to stereo as television does it: left / right (dB)\n")
    print(table(["source at (°)", "stereo mix", "5.1 folded down", "its power", "7.1 folded down", "its power"], rows))
    print("\nreverberation folded down: " + ", ".join(
        f"{name} {10 * math.log10(((fold(name) * surround.diffuse(at)) ** 2).sum()):+.1f} dB" for name, at in layout.SURROUND.items()))


def as_ffmpeg_reads_them() -> None:
    noise = 0.05 * np.random.default_rng(0).standard_normal(10 * RATE)
    folder = Path(SCRATCH.name)

    def ffmpeg(path: Path) -> float:
        said = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "ebur128=framelog=quiet", "-f", "null", "-"],
                              capture_output=True, text=True).stderr
        return next(float(line.split()[1]) for line in said.splitlines() if line.strip().startswith("I:"))

    def ours(x: np.ndarray, at: layout.Layout) -> float:
        return loudness.integrated(loudness.windows(loudness.weighted_power(x, RATE, at), RATE, loudness.BLOCK_S))

    print("\n(7) the same noise in one channel: loudness (LUFS), SoundStage / ffmpeg\n")
    for name, at in layout.SURROUND.items():
        cells = []
        for c in range(at.count):
            x = np.zeros((len(noise), at.count))
            x[:, c] = noise
            path = mix.write_wav(folder / "one.wav", x, RATE, layout=at)
            cells.append(f"{ours(x, at):.1f} / {ffmpeg(path):.1f}".replace("-inf", "–"))
        print(table([name, *at.channels], [["", *cells]]), "\n")
        for file in (path, mix.write_sound(folder / "one.flac", x, RATE, layout=at)):
            said = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=channel_layout", "-of", "csv=p=0", str(file)],
                                  capture_output=True, text=True).stdout.strip()
            print(f"{file.suffix[1:]}, read by ffprobe: {said}")
        print()


def cost() -> None:
    rng = np.random.default_rng(1)
    noise = sample("noise.wav", 0.02 * rng.standard_normal(2 * RATE))
    n, fps, seconds, rows = 800, 30, 8, []
    t = np.arange(seconds * fps + 1)[:, None, None] / fps
    at = rng.uniform(-200, 200, (n, 3)) + t * rng.uniform(-10, 10, (n, 3))
    for name, settings in (("stereo", {}), *((n, {"channels": n}) for n in layout.SURROUND), ("ambisonics, order 1", {"channels": "ambisonic"})):
        s = scene([{"sample": noise} for _ in range(n)], at, frame_end=seconds * fps, fps=fps,
                  settings={"pan_reference": "camera", "cull_db": None, "detail_voices": 24, "reverb": "forest", **settings})
        render.render(s, (1, 30))  # compiles
        took = []
        for _ in range(3):
            began = time.perf_counter()
            result = render.render(s)
            took.append(time.perf_counter() - began)
        rows.append([name, result.audio.shape[1], f"{60 * RATE * 4 * result.audio.shape[1] / 1e6:.0f}", f"{min(took):.1f}"])
    print(f"\n(8) {n} moving sources, 24 of them near, {seconds} s, with reverberation\n")
    print(table(["", "channels", "MB per minute", "render (s)"], rows))
    print(f"\nmost memory: {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6:.1f} GB")


if __name__ == "__main__":
    head = Ears()
    rendered()
    at_the_ears(head)
    echo_at_the_ears(head)
    ambisonics_on_loudspeakers()
    presets_against_stereo()
    folded()
    as_ffmpeg_reads_them()
    cost()
