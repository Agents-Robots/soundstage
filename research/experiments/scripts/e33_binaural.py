"""E33: sound for headphones through a measured head (``panner=binaural``). (1) From the measured directions to every
direction: which harmonics, which filters, how long. (2) What that leaves of four sets of measurements. (3) How many
directions a set needs. (4) The far field and the reverberation: ambisonics decoded to two ears, by order. (5) How alike
both ears' signals are in reverberation. (6) Rendered sounds from six sides, against the ``hybrid`` panner. (7) Cost.

The measurements are three sets of the SADIE II database (University of York, Apache License 2.0). They are downloaded
to out/e33/ (90 MB) on the first run; ``--sets DIR`` takes a folder that has the zips or the unpacked files. Needs h5py.
"""

from __future__ import annotations

import argparse
import math
import time
import urllib.request
import zipfile
from pathlib import Path

import matplotlib
import numpy as np

from soundstage.engine import ambisonics, hrtf, reverb

from common import RATE, REPO, render, sample, save, scene, table

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

URL = "https://zenodo.org/records/12092466/files/{}_HRIR_SOFA.zip?download=1"
SETS = {"D1": "Neumann KU 100", "D2": "KEMAR", "H3": "a person (H3)"}
N = 1024
F = np.fft.rfftfreq(N, 1 / RATE)
GROUPS = ((0, 1500), (1500, 8000), (8000, 16000))
ORDERS = (5, 8, 10, 12, 15, 20)
INK, MUTED, GRID = "#0b0b0b", "#6b6a65", "#e4e3de"
COLOURS = {"ahead": "#2a78d6", "above": "#1baf7a", "behind": "#eb6834"}


def erb(f):
    return 21.4 * np.log10(1 + 0.00437 * f)


CENTRES = np.arange(erb(100.0), erb(16000.0))
BANDS = np.clip(1 - np.abs(erb(F)[None] - CENTRES[:, None]), 0, None)
BANDS /= BANDS.sum(axis=1, keepdims=True)
CENTRES_HZ = (10 ** (CENTRES / 21.4) - 1) / 0.00437


def in_bands(h: np.ndarray) -> np.ndarray:
    """dB in bands as wide as those of the ear (ERB)."""
    return 10 * np.log10(np.abs(h) ** 2 @ BANDS.T + 1e-12)


class Truth:
    """A set as measured, with the mean over all directions made flat as ``hrtf.fit`` does."""

    def __init__(self, measured: hrtf.Measured):
        q, at = np.unique(np.round(measured.q / np.linalg.norm(measured.q, axis=1, keepdims=True), 6), axis=0, return_index=True)
        self.q = q / np.linalg.norm(q, axis=1, keepdims=True)
        self.share = hrtf._shares(self.q)
        self.set = hrtf.Measured(measured.name, measured.rate, measured.distance, self.q, measured.ir[at], measured.delay[at])
        h = np.stack([hrtf._spectrum(self.set.ir[:, ear], measured.rate, F) for ear in range(2)])
        self.h = h / np.sqrt(0.5 * np.einsum("d,edf->f", self.share, np.abs(h) ** 2))
        self.towards = np.stack([-self.q[:, 0], self.q[:, 0]])  # each ear

    def errors(self, h: np.ndarray, at=slice(None)) -> list[str]:
        """Rms error (dB) of the spectra ``h`` (ears, directions ``at``, f), below 1.5 kHz, to 8 kHz, above; for the
        directions on the ear's own side and for those on the other."""
        off = np.stack([in_bands(h[ear]) - in_bands(self.h[ear][at]) for ear in range(len(h))])
        out = []
        for own in (True, False):
            side = (self.towards[:len(h), at] > 0) == own
            share = np.broadcast_to(self.share[at], side.shape)[side]
            got = [math.sqrt(share @ (off[side][:, (CENTRES_HZ >= a) & (CENTRES_HZ < b)] ** 2).mean(axis=1) / share.sum()) for a, b in GROUPS]
            out.append(" / ".join(f"{g:.2f}" for g in got))
        return out

    def later(self, h: np.ndarray, late: np.ndarray, at=slice(None)) -> float:
        """Rms error (microseconds) of the time between the ears, 200 Hz to 1.5 kHz."""
        band = (F > 200) & (F < 1500)
        turn = np.exp(-2j * np.pi * F * (late[:, 0] - late[:, 1])[:, None])
        off = (self.h[0][at] * self.h[1][at].conj()) * (h[0] * h[1].conj() * turn).conj()
        error = np.angle(off[:, band]) / (2 * np.pi * F[band])
        share = self.share[at] / self.share[at].sum()
        return 1e6 * math.sqrt(share @ (error ** 2).mean(axis=1))


def spectra(x: np.ndarray, rate: int = RATE) -> np.ndarray:
    return hrtf._spectrum(x, rate, F)


def sets(folder: Path) -> dict[str, Truth]:
    out = {}
    for key in SETS:
        found = sorted(folder.glob(f"**/{key}_48K*.sofa"))
        if not found:
            archive = folder / f"{key}_HRIR_SOFA.zip"
            if not archive.is_file():
                folder.mkdir(parents=True, exist_ok=True)
                urllib.request.urlretrieve(URL.format(key), archive)
            with zipfile.ZipFile(archive) as z:
                name = next(n for n in z.namelist() if Path(n).name.startswith(f"{key}_48K") and n.endswith(".sofa"))
                target = folder / Path(name).name
                target.write_bytes(z.read(name))
            found = [target]
        out[key] = Truth(hrtf.read_sofa(found[0]))
    return out


def every_direction(t: Truth) -> None:
    """(1) A quarter of the directions is left out, and guessed from the others."""
    left_out = np.random.default_rng(1).random(len(t.q)) < 0.25
    q, share = t.q[~left_out], hrtf._shares(t.q[~left_out])
    at = np.flatnonzero(left_out)
    magnitude = np.abs(t.h)
    delays = np.stack([hrtf._delays(t.h[ear], F) for ear in range(2)])
    print(f"\n(1) {len(at)} of {len(t.q)} directions guessed from the others; rms error in dB, below 1.5 kHz / to 8 kHz / to 16 kHz\n")
    rows, taps = [], np.stack([hrtf._filters(m, RATE) for m in magnitude])
    few = np.unique(np.argmax(hrtf.sphere(500) @ t.q.T, axis=1))
    rest = np.setdiff1d(np.arange(len(t.q)), few)

    def errors(known, asked, order, smoothing):
        y, share = ambisonics.encode(t.q[asked], order), hrtf._shares(t.q[known])
        return t.errors(np.stack([spectra(y @ hrtf._harmonics_of(t.q[known], share, taps[ear][known], order, smoothing)) for ear in range(2)]), asked)

    for order in ORDERS:
        rows.append([order, (order + 1) ** 2, *errors(~left_out, at, order, hrtf.SMOOTHING), *errors(few, rest, order, hrtf.SMOOTHING)])
    print(table(["order", "harmonics", "own side", "other side", f"from {len(few)} directions: own side", "other side"], rows))
    print()
    rows = [[f"{s:.0e}", *errors(~left_out, at, hrtf.ORDER, s), *errors(few, rest, hrtf.ORDER, s)] for s in (1e-8, 1e-7, 1e-6, 1e-5, 1e-4)]
    print(table([f"smoothing (order {hrtf.ORDER})", "own side", "other side", f"from {len(few)} directions: own side", "other side"], rows))

    order, rows = hrtf.ORDER, []
    y = ambisonics.encode(t.q[at], order)

    def guessed(values, smoothing=hrtf.SMOOTHING):
        return y @ hrtf._harmonics_of(q, share, values[~left_out], order, smoothing)

    whole = np.stack([np.fft.irfft(t.h[ear], N) for ear in range(2)])
    turn = np.exp(2j * np.pi * F * delays[..., None])
    aligned = np.stack([np.fft.irfft(t.h[ear] * turn[ear], N) for ear in range(2)])
    log = np.log(np.maximum(magnitude, 1e-5))
    print()
    for what, h in (("filters of minimum phase, and a delay", [spectra(guessed(taps[ear])) for ear in range(2)]),
                    ("logarithm of the magnitudes, and a delay", [np.exp(guessed(log[ear])) for ear in range(2)]),
                    ("the responses with their delay taken out", [spectra(guessed(aligned[ear])) for ear in range(2)]),
                    ("the responses as measured", [spectra(guessed(whole[ear])) for ear in range(2)])):
        rows.append([what, *t.errors(np.stack(h), at)])
    near = np.argmax(t.q[at] @ q.T, axis=1)
    rows.append(["the nearest direction's response", *t.errors(t.h[:, ~left_out][:, near], at)])
    print(table([f"what has the harmonics (order {order})", "own side", "other side"], rows))

    print()
    rows = []
    for length in (32, 64, 96, 128, 256):
        fade = length // 4
        h = np.fft.irfft(np.stack([hrtf._minimum_phase(m) for m in magnitude]), axis=-1)[..., :length]
        h[..., length - fade:] *= 0.5 + 0.5 * np.cos(np.pi * (np.arange(fade) + 0.5) / fade)
        rows.append([length, f"{1000 * length / RATE:.1f}", *t.errors(np.stack([spectra(x) for x in h]))])
    print(table(["taps", "ms", "own side", "other side"], rows))


def heads(all_sets: dict[str, Truth]) -> None:
    print("\n(2) what is left of the measured directions; the time between the ears\n")
    rows = []
    for key, t in all_sets.items():
        for symmetric in ((True, False) if key == "D1" else (False,)):
            began = time.perf_counter()
            head = hrtf.head(None, RATE) if symmetric else hrtf.fit(t.set, RATE)
            took = time.perf_counter() - began
            h, late = np.stack([spectra(head.filters(t.q, ear)) for ear in range(2)]), head.delay(t.q)
            name = SETS[key] + (", as it comes with SoundStage: two equal ears" if symmetric else "")
            rows.append([name, len(t.q), *t.errors(h), f"{t.later(h, late):.0f}", f"{1e6 * np.abs(late[:, 0] - late[:, 1]).max():.0f}",
                         "–" if symmetric else f"{took:.1f}"])
    print(table(["set", "directions", "own side (dB)", "other side (dB)", "time between the ears: error (µs)", "largest (µs)", "to fit (s)"], rows))
    t = all_sets["D1"]
    other = np.array([np.argmax(t.q @ (q * [-1, 1, 1])) for q in t.q])
    print("\nleft ear against the right one with the directions mirrored: " + "; ".join(t.errors(t.h[1:, other])))


def how_many(t: Truth) -> None:
    print("\n(3) sets of fewer directions, evenly chosen; errors at those left out\n")
    rows = []
    for n in (4000, 2000, 1000, 500, 250, 100):
        chosen = np.unique(np.argmax(hrtf.sphere(n) @ t.q.T, axis=1))
        at = np.setdiff1d(np.arange(len(t.q)), chosen)
        few = hrtf.Measured("few", t.set.rate, t.set.distance, t.q[chosen], t.set.ir[chosen], t.set.delay[chosen])
        head = hrtf.fit(few, RATE)
        h = np.stack([spectra(head.filters(t.q[at], ear)) for ear in range(2)])
        near = chosen[np.argmax(t.q[at] @ t.q[chosen].T, axis=1)]
        rows.append([len(chosen), f"{math.degrees(math.sqrt(4 * math.pi / len(chosen))):.0f}", *t.errors(h, at),
                     f"{t.later(h, head.delay(t.q[at]), at):.0f}", *t.errors(t.h[:, near], at)])
    print(table(["directions", "apart (°)", "own side", "other side", "time between the ears (µs)", "nearest direction: own side", "other side"], rows))


def coherence(a: np.ndarray, b: np.ndarray, weight: np.ndarray) -> np.ndarray:
    """Of the spectra (directions, f), over the frequencies ``weight``."""
    cross = ((a * b.conj()).real * weight).sum(axis=1)
    return cross / np.sqrt((np.abs(a) ** 2 * weight).sum(axis=1) * (np.abs(b) ** 2 * weight).sum(axis=1))


def orders(head: hrtf.Head) -> None:
    q = hrtf.sphere(hrtf.POINTS)
    late = head.delay(q)
    true = np.stack([spectra(head.filters(q, ear)) * np.exp(-2j * np.pi * F * late[:, ear, None]) for ear in range(2)])
    own = Truth.__new__(Truth)
    own.q, own.h, own.share, own.towards = q, true, np.full(len(q), 1 / len(q)), np.stack([-q[:, 0], q[:, 0]])
    pink, white = (F < 18000) / np.maximum(F, 50.0), (F < 18000) * 1.0
    print("\n(4) ambisonics decoded for the two ears, against the filters of (2); order 3 is what the engine takes\n")
    rows = []
    for order, cutoff in ((1, None), (2, None), (3, None), (4, None), (5, None), (7, None), (3, 1000.0), (3, 3000.0), (3, 30000.0)):
        d = hrtf.decoder(head, order, cutoff)
        y = ambisonics.encode(q, order)
        h = np.stack([y @ spectra(d.taps[:, :, ear]) for ear in range(2)]) / hrtf.SHARE * np.exp(2j * np.pi * F * d.lead / RATE)
        meant = order * hrtf.SPEED_OF_SOUND / (2 * math.pi * hrtf.HEAD_RADIUS) if cutoff is None else cutoff
        alike = [np.mean([coherence(h[ear], true[ear], w).mean() for ear in range(2)]) for w in (pink, white)]
        rows.append([order, (order + 1) ** 2, "none" if meant > 20000 else f"{meant:.0f}", *own.errors(h), f"{own.later(h, np.zeros((len(q), 2))):.0f}",
                     *(f"{a:.2f}" for a in alike)])
    print(table(["order", "channels", "phases kept up to (Hz)", "own side (dB)", "other side (dB)", "time between the ears: error (µs)",
                 "correlation with a source's own filters: pink noise", "white"], rows))


def third(x: np.ndarray, f: float) -> np.ndarray:
    at = np.fft.rfftfreq(len(x), 1 / RATE)
    return np.fft.rfft(x, axis=0)[(at > f / 2 ** 0.5) & (at < f * 2 ** 0.5)]


def ears_in_an_echo(head: hrtf.Head) -> None:
    q, d = hrtf.sphere(hrtf.POINTS), hrtf.decoder(head)
    f = np.array([63.0, 125, 250, 500, 1000, 2000, 4000, 8000])
    late = head.delay(q)
    a, b = (hrtf._spectrum(head.filters(q, ear), RATE, f) * np.exp(-2j * np.pi * f * late[:, ear, None]) for ear in range(2))
    c, e = (hrtf._spectrum(d.taps[:, :, ear], RATE, f) * ambisonics.diffuse(d.order)[:, None] for ear in range(2))

    def alike(a, b):
        return np.abs((a * b.conj()).sum(axis=0)) / np.sqrt((np.abs(a) ** 2).sum(axis=0) * (np.abs(b) ** 2).sum(axis=0))

    print("\n(5) how alike both ears' signals are in a sound from all sides (coherence, 0 to 1)\n")
    rows = [["the head's filters", *(f"{v:.2f}" for v in alike(a, b))], ["decoded from order 3", *(f"{v:.2f}" for v in alike(c, e))]]
    for name in ("hangar", "city", "forest"):
        for what, decoder in (("binaural", d), ("stereo", None)):
            ir = reverb.environment(name, RATE, decoder=decoder).ir[int(0.3 * RATE):int(2.5 * RATE)]
            rows.append([f"reverb {name}, {what}", *(f"{alike(x[:, :1], x[:, 1:])[0]:.2f}" for x in (third(ir, v) for v in f))])
    print(table(["octave round (Hz)", *(f"{v:.0f}" for v in f)], rows))


def rendered() -> None:
    """(6) White noise from six sides, 5 m away."""
    noise = 0.1 * np.random.default_rng(1).standard_normal(RATE)
    path = sample("noise.wav", noise)
    sides = {"ahead": (0, 5, 0), "right": (5, 0, 0), "behind": (0, -5, 0), "left": (-5, 0, 0), "above": (0, 0, 5), "below": (0, 0, -5)}
    rows, tones = [], {}
    f = np.fft.rfftfreq(RATE, 1 / RATE)
    source = {"sample": path, "ref_distance": 5.0, "loop_crossfade": 0.0}
    for panner in ("hybrid", "binaural"):
        for side, place in sides.items():
            x = render.render(scene([source], [place], frame_end=60, settings={"panner": panner, "pan_reference": "camera"})).audio
            x = x[RATE // 2: 3 * RATE // 2]
            level = 10 * np.log10((x ** 2).mean(axis=0) / 0.01)
            left, right = np.fft.rfft(x, axis=0).T
            c = np.fft.irfft(right * left.conj() * ((f > 200) & (f < 1500)), 8 * RATE)
            shift = int(np.concatenate([c[-480:], c[:481]]).argmax()) - 480
            rows.append([panner, side, *(f"{v:+.1f}" for v in level), f"{10 * math.log10((10 ** (level / 10)).sum()):+.1f}", f"{-shift / 8 / RATE * 1000:+.2f}"])
            power = np.abs(np.fft.rfft(x[:, 0])) ** 2 / np.abs(np.fft.rfft(noise)) ** 2
            tones[panner, side] = np.array([10 * np.log10(power[(f > c / 2 ** (1 / 12)) & (f < c * 2 ** (1 / 12))].mean()) for c in AXIS])
    print("\n(6) white noise at 5 m, rendered: level at each ear re the sample (dB), and how much later the left ear hears it\n")
    print(table(["panner", "from", "left", "right", "both", "later (ms)"], rows))
    ahead, behind, above = (tones["binaural", side] for side in ("ahead", "behind", "above"))
    print(f"\nlargest difference of the tone at an ear, 200 Hz to 16 kHz: behind against ahead {np.abs(behind - ahead).max():.1f} dB, "
          f"above against ahead {np.abs(above - ahead).max():.1f} dB; hybrid: "
          f"{np.abs(tones['hybrid', 'behind'] - tones['hybrid', 'ahead']).max():.1f} and {np.abs(tones['hybrid', 'above'] - tones['hybrid', 'ahead']).max():.1f}")
    figure(tones)

    pink = np.fft.irfft(np.fft.rfft(np.random.default_rng(2).standard_normal(2 * RATE)) / np.sqrt(np.maximum(np.fft.rfftfreq(2 * RATE, 1 / RATE), 20)))
    path = sample("pink.wav", 0.1 * pink / pink.std())
    import pyloudnorm
    meter, loud = pyloudnorm.Meter(RATE), {}
    for panner in ("amplitude", "hybrid", "binaural"):
        got = []
        for q in hrtf.sphere(60):
            x = render.render(scene([{"sample": path, "ref_distance": 5.0}], [5 * q], frame_end=60,
                                    settings={"panner": panner, "pan_reference": "camera", "rear_gain_db": 0.0, "rear_cutoff_hz": None})).audio
            got.append(meter.integrated_loudness(x))
        loud[panner] = np.array(got)
    print("\nloudness of pink noise from 60 directions all around, without the rear cue (LU against `amplitude`): " + "; ".join(
        f"{p}: mean power {10 * math.log10((10 ** (v / 10)).mean() / (10 ** (loud['amplitude'] / 10)).mean()):+.1f}, {(v - loud['amplitude']).min():+.1f} to "
        f"{(v - loud['amplitude']).max():+.1f}" for p, v in loud.items() if p != "amplitude"))


AXIS = np.geomspace(200, 16000, 160)


def figure(tones: dict) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(8.6, 3.6), layout="constrained", sharey=True)
    for ax, panner in zip(axes, ("hybrid", "binaural")):
        for side, colour in COLOURS.items():
            ax.semilogx(AXIS, tones[panner, side], color=colour, lw=2, label=side,
                        ls="--" if panner == "hybrid" and side == "above" else "-")
        ax.set_title(f"panner {panner}", loc="left", fontsize=11, color=INK)
        ax.set_xlabel("frequency (Hz)", color=MUTED)
        ax.set_xticks([250, 1000, 4000, 16000], ["250", "1k", "4k", "16k"])
        ax.set_xticks([], minor=True)
        ax.set(xlim=(200, 16000), ylim=(-30, 12))
        ax.grid(color=GRID, lw=0.6)
        ax.set_axisbelow(True)
        ax.tick_params(colors=MUTED)
        ax.spines[:].set_visible(False)
    axes[0].set_ylabel("level at one ear (dB)", color=MUTED)
    axes[1].legend(frameon=False, loc="lower left")
    fig.suptitle("A sound on the line between both ears: ahead, above, behind", x=0.01, ha="left", fontsize=12, color=INK)
    save(fig, "e33_directions.png")


def cost() -> None:
    rng = np.random.default_rng(1)
    noise = sample("noise.wav", 0.02 * rng.standard_normal(2 * RATE))
    fps, seconds, rows = 30, 20, []
    for n, near in ((16, True), (200, False)):
        t = np.arange(seconds * fps + 1)[:, None, None] / fps
        places = rng.uniform(-40, 40, (n, 3)) + t * rng.uniform(-10, 10, (n, 3))
        for panner in ("amplitude", "hybrid", "binaural"):
            s = scene([{"sample": noise} for _ in range(n)], places, frame_end=seconds * fps, fps=fps,
                      settings={"panner": panner, "pan_reference": "camera", "cull_db": None, "detail_voices": None if near else 1})
            render.render(s, (1, 30))  # compiles
            took = []
            for _ in range(3):
                wall, cpu = time.perf_counter(), time.process_time()
                render.render(s)
                took.append((time.perf_counter() - wall, time.process_time() - cpu))
            wall, cpu = min(took)
            rows.append([f"{n} sources {'near' if near else 'in the far field'}", panner, f"{wall:.2f}", f"{1000 * cpu / n / seconds:.0f}"])
    print(f"\n(7) render of {seconds} s\n")
    print(table(["", "panner", "render (s)", "processor time per source and second (ms)"], rows))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sets", type=Path, default=REPO / "out" / "e33")
    all_sets = sets(parser.parse_args().sets)
    every_direction(all_sets["D1"])
    heads(all_sets)
    how_many(all_sets["D1"])
    head = hrtf.head(None, RATE)
    orders(head)
    ears_in_an_echo(head)
    rendered()
    cost()


if __name__ == "__main__":
    main()
