"""Samples and dry timelines.

- Decode samples with soundfile (WAV, FLAC, OGG, MP3, AIFF), cache per path; downmix spatial sources to mono,
  keep beds stereo.
- Resample to the output rate with soxr; apply ``pitch`` as an extra ratio.
- Build each source's dry signal over an output sample window: loops tiled with a correlation-adaptive
  seam crossfade and a seeded start phase, one-shots placed at their trigger sample with the file and
  level of each take, raised-cosine fades, animated volume and pitch.
- Levels for culling: a sample's mean and peak mean square (``sample_stats``), a dry signal's
  energy over sample intervals (``DryGenerator.energy``).

Spatial sources are built at the emission rate (2x the output rate for the ``optimal2x``
interpolator) over emission time; beds at the output rate over reception time.
Spec: docs/spec/signal-model.md#dry-timeline.
"""

from __future__ import annotations

import copy
import os
import threading
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
import soundfile as sf
import soxr

from soundstage.engine import kernels
from soundstage.takes import seed_for

ENERGY_BLOCK_S = 0.001
"""Block length of the dry-signal energy table used for culling."""
RESAMPLE_WRAP = 4096
"""Samples of a seamless loop wrapped around its ends for the resampler (its filter is shorter)."""
STATS_BLOCK_S = 0.010
"""Block length of the peak mean square in ``sample_stats``."""
BAND_MARGIN = 1.1
"""A sound is limited to the band of the output only if it reaches further beyond it than this factor:
up to there, what folds back lies above 21 kHz, as with the Doppler shift of a source at 30 m/s."""
BANDS_PER_OCTAVE = 3
"""Resolution of ``sample_bands``, the spectrum the culling estimate weights filter responses with."""
_soxr_lock = threading.Lock()


def resample(x: np.ndarray, src_rate: float, target: float) -> np.ndarray:
    """``x`` at another rate. One thread at a time: libsoxr keeps the tables of its general FFT (the one
    in use on ARM processors) for the whole process, and its wheels are built without the locks for
    them, so that a second thread can read tables that the first is still making."""
    with _soxr_lock:
        return soxr.resample(x, src_rate, target, quality="VHQ")


@lru_cache(maxsize=64)
def _decode(path: str, mtime: float) -> tuple[np.ndarray, int]:
    try:
        return sf.read(path, dtype="float64", always_2d=True)
    except sf.SoundFileError as e:
        raise RuntimeError(f"cannot read the sound file {path}: {getattr(e, 'error_string', e)} Convert it to WAV, for "
                           "example with ffmpeg. A bake converts what Blender reads and the engine does not, going by "
                           "the file's suffix: is it the right one?") from None


def seamless(params: dict) -> bool:
    """Whether a source repeats its file as it is: a loop without a seam crossfade."""
    return params["mode"] == "loop" and params["loop_crossfade"] == 0.0


def _resample_cycle(x: np.ndarray, src_rate: float, target: float) -> np.ndarray:
    """One period of the endlessly repeated ``x``, resampled to a whole number of samples (at most half
    a sample per period off: 5 ppm for a loop of 1 s at 96 kHz)."""
    n = len(x)
    m = max(1, round(n * target / src_rate))
    step = n // np.gcd(n, m)  # so that the wrapped part is a whole number of output samples
    pad = int(step * -(-RESAMPLE_WRAP // step))
    y = resample(np.take(x, np.arange(-pad, n + pad), axis=0, mode="wrap"), n, m)
    start = pad * m // n
    return y[start: start + m]


def load_sample(path: str, rate: int, *, pitch: float = 1.0, stereo: bool = False, cyclic: bool = False,
                band: float | None = None) -> np.ndarray:
    """Decoded sample at ``rate`` (pitch applied): shape (n,) mono, or (n, 2) if ``stereo``.

    Mono output averages all channels. Stereo output keeps the first two channels; a mono file is
    copied to both channels at -3.01 dB. ``cyclic``: the file is one period of a seamless loop, not a
    sound with silence around it, which the resampler would let ring into its ends. ``band``: the result
    has only what a file of this rate can hold, for signals that are read at the output rate later,
    without a filter that keeps ultrasound (of a file at 96 kHz, or lifted by the pitch) from folding back.
    """
    data, src_rate = _decode(path, os.path.getmtime(path))
    if stereo:
        if data.shape[1] == 1:
            data = np.repeat(data, 2, axis=1) / np.sqrt(2.0)
        else:
            data = data[:, :2]
    else:
        data = data.mean(axis=1)
    convert = _resample_cycle if cyclic and len(data) else resample
    target = rate / pitch
    if band is not None and band / pitch * BAND_MARGIN < min(src_rate, target):
        data, src_rate = convert(data, src_rate, band / pitch), band / pitch
    if abs(target - src_rate) > 1e-9:
        data = convert(data, src_rate, target)
    return np.ascontiguousarray(data, dtype=np.float64)


@lru_cache(maxsize=256)
def _stats(path: str, mtime: float) -> tuple[float, float, float]:
    data, rate = _decode(path, mtime)
    x = data.mean(axis=1)
    sq = x * x
    if not len(sq):
        return 0.0, 0.0, 0.0
    block = max(1, int(round(STATS_BLOCK_S * rate)))
    blocks = np.add.reduceat(sq, np.arange(0, len(sq), block)) / block
    return float(sq.mean()), float(blocks.max()), len(sq) / rate


def sample_stats(path: str) -> tuple[float, float, float]:
    """Mean square, highest mean square in ``STATS_BLOCK_S`` blocks, and length in seconds of a
    sample's mono downmix at its own rate (pitch not applied). For culling before setup."""
    return _stats(path, os.path.getmtime(path))


@lru_cache(maxsize=256)
def _bands(path: str, mtime: float) -> tuple[np.ndarray, np.ndarray]:
    data, rate = _decode(path, mtime)
    x = data.mean(axis=1)
    if not np.any(x):
        return np.array([1000.0]), np.array([1.0])
    p = np.abs(np.fft.rfft(x)) ** 2
    f = np.fft.rfftfreq(len(x), 1.0 / rate)
    edges = 20.0 * 2.0 ** (np.arange(1, int(np.log2(rate / 40.0) * BANDS_PER_OCTAVE) + 1) / BANDS_PER_OCTAVE)
    band = np.searchsorted(edges, f)  # below 20 * 2^(1/3) Hz: the lowest band; above the last edge: the top one
    e = np.bincount(band, p, len(edges) + 1)
    ef = np.bincount(band, p * f, len(edges) + 1)
    ok = e > 0
    return ef[ok] / e[ok], e[ok] / e.sum()


def sample_bands(path: str) -> tuple[np.ndarray, np.ndarray]:
    """Power-weighted centre frequencies (Hz) and power shares of a sample's mono downmix in
    1/``BANDS_PER_OCTAVE``-octave bands at its own rate (pitch not applied)."""
    return _bands(path, os.path.getmtime(path))


def raised_cosine(n: int) -> np.ndarray:
    """Ramp from 0 to 1 over n samples (first sample 0, last sample 1)."""
    if n <= 1:
        return np.ones(max(n, 0))
    return 0.5 - 0.5 * np.cos(np.pi * np.arange(n) / (n - 1))


def raised_cosine_at(u: np.ndarray) -> np.ndarray:
    """The raised-cosine ramp at positions u in [0, 1] (0 -> 0, 1 -> 1)."""
    return 0.5 - 0.5 * np.cos(np.pi * np.asarray(u, dtype=np.float64))


def loop_cycle(x: np.ndarray, crossfade: int) -> np.ndarray:
    """One period of a seamless loop: the tail is crossfaded into the head.

    The crossfade law adapts to the correlation rho of the overlapping head and tail: gains
    a, b with a^2 + b^2 + 2 rho a b = 1, i.e. equal power for uncorrelated material (rho = 0) and
    equal gain for identical material (rho = 1), so the level stays constant across the seam.
    """
    n = len(x)
    c = min(crossfade, n // 2)
    if c <= 0:
        return x.copy()
    cycle = x[: n - c].copy()
    head, tail = x[:c], x[n - c:]
    energy = np.sqrt(np.sum(head * head) * np.sum(tail * tail))
    rho = float(np.clip(np.sum(head * tail) / energy, 0.0, 1.0)) if energy > 0 else 0.0
    u = (np.arange(c) + 0.5) / c
    fade_in, fade_out = np.sin(0.5 * np.pi * u), np.cos(0.5 * np.pi * u)
    norm = 1.0 / np.sqrt(fade_in ** 2 + fade_out ** 2 + 2.0 * rho * fade_in * fade_out)
    fade_in, fade_out = fade_in * norm, fade_out * norm
    if x.ndim == 2:
        fade_in, fade_out = fade_in[:, None], fade_out[:, None]
    cycle[:c] = x[:c] * fade_in + x[n - c:] * fade_out
    return cycle


def _envelope(n0: int, n1: int, start: int | None, fade_in: int, end: int | None, fade_out: int) -> np.ndarray:
    """Gain envelope over [n0, n1): 0 before start, ramp up, 1, ramp down from end, 0 after."""
    idx = np.arange(n0, n1)
    env = np.ones(n1 - n0)
    if start is not None:
        env[idx < start] = 0.0
        if fade_in > 0:
            k = (idx >= start) & (idx < start + fade_in)
            env[k] = raised_cosine(fade_in + 1)[1:][idx[k] - start]
    if end is not None:
        env[idx >= end + fade_out] = 0.0
        if fade_out > 0:
            k = (idx >= end) & (idx < end + fade_out)
            env[k] *= raised_cosine(fade_out + 1)[::-1][:-1][idx[k] - end]
    return env


@dataclass(frozen=True)
class Clip:
    """A file made ready to play: one period of a loop, or a one-shot. Its energy is that before the
    prefilter (which the interpolator undoes), as prefix sums per block: all that culling needs of it."""

    data: np.ndarray  # (n,) or (n, 2), float32: rounding 150 dB down, half the memory
    lead: int  # samples that a one-shot starts early because of the prefilter
    length: int  # before the prefilter
    block: int
    energy: np.ndarray  # of the samples before each block

    def energy_to(self, x: np.ndarray) -> np.ndarray:
        """Energy of the samples [0, x), x in [0, length], linear within a block."""
        if not self.length:
            return np.zeros(np.shape(x))
        k = np.minimum(x // self.block, len(self.energy) - 2).astype(np.int64)
        frac = (x - k * self.block) / np.minimum(self.block, self.length - k * self.block)
        return self.energy[k] + frac * (self.energy[k + 1] - self.energy[k])


def clip(sample: np.ndarray, params: dict, rate: int, prefilter: np.ndarray | None = None) -> Clip:
    """``sample`` as a source with ``params`` plays it at ``rate``. ``prefilter``: a symmetric FIR applied
    to a one-shot, which then starts ``len // 2`` samples early, or circularly to the period of a loop."""
    lead = 0
    if params["mode"] == "once":
        plain = data = sample
        if prefilter is not None:
            data = np.convolve(sample, prefilter)  # full: starts len // 2 before the trigger
            lead = len(prefilter) // 2
    else:
        plain = data = loop_cycle(sample, int(round(params["loop_crossfade"] * rate)))
        if prefilter is not None:
            m = len(prefilter) // 2
            data = np.convolve(np.concatenate([data[-m:], data, data[:m]]) if m else data, prefilter, mode="valid")
    sq = plain * plain if plain.ndim == 1 else (plain * plain).sum(axis=1)
    block = max(1, int(round(ENERGY_BLOCK_S * rate)))
    per_block = np.add.reduceat(sq, np.arange(0, len(sq), block)) if len(sq) else np.zeros(0)
    return Clip(data.astype(np.float32), lead, len(sq), block, np.concatenate([[0.0], np.cumsum(per_block)]))


class DryGenerator:
    """Dry signal of one source, produced window by window from its prepared clips.

    Sample indices are at ``rate`` (the emission rate for spatial sources, the output rate for beds)
    with index 0 at the first frame. A one-shot has a start, a clip and a gain per trigger; a loop one
    clip, one gain, and a start or None; ``end`` is where the fade of a loop with ``end_frame`` begins.

    ``automation``: volume and pitch over time (``emission.Automation``). Where the pitch is animated the
    clips are not prefiltered: they are read at varying speed first, and ``prefilter`` is applied to what
    that gives. ``oversample`` is ``rate`` over the output rate: what a higher pitch lifts above the band of
    the output is filtered out.
    """

    def __init__(self, clips: list[Clip], params: dict, rate: int, starts: list[int] | None, end: int | None,
                 source_id: str, gains: list[float] | None = None, automation=None,
                 prefilter: np.ndarray | None = None, oversample: int = 1):
        self.clips, self.rate, self.starts, self.end = clips, rate, starts, end
        self.gains = gains or [1.0] * len(clips)
        self.automation, self.oversample = automation, oversample
        self.warped = automation is not None and automation.pitch is not None
        self.prefilter = prefilter if self.warped else None
        self.fade_in = int(round(params["fade_in"] * rate))
        self.fade_out = int(round(params["fade_out"] * rate))
        self.once = params["mode"] == "once"
        if not self.once:
            period = clips[0].length
            if params["loop_phase"] == "random":
                self.phase = int(np.random.default_rng(seed_for(source_id)).integers(0, period))
            else:
                self.phase = int(round(params["loop_phase"] * rate)) % period

    def only(self, i: int) -> DryGenerator:
        """The same source with its trigger ``i`` alone, sharing the clips."""
        other = copy.copy(self)
        other.starts, other.clips, other.gains = [self.starts[i]], [self.clips[i]], [self.gains[i]]
        return other

    def window(self, n0: int, n1: int) -> np.ndarray:
        """Samples [n0, n1)."""
        if self.warped:
            m = 0 if self.prefilter is None else len(self.prefilter) // 2
            out = self._read_warped(n0 - m, n1 + m)
            if m:
                out = np.convolve(out, self.prefilter, mode="valid")
        elif self.once:
            out = np.zeros((n1 - n0,) + self.clips[0].data.shape[1:])
            for start, item, gain in zip(self.starts, self.clips, self.gains):
                trigger = start - item.lead
                a, b = max(trigger, n0), min(trigger + len(item.data), n1)
                if a < b:
                    seg = item.data[a - trigger: b - trigger]
                    if gain != 1.0:
                        seg = seg * np.float64(gain)
                    if self.fade_in > 0:
                        seg = _shaped(seg, _envelope(a, b, start, self.fade_in, None, 0))
                    out[a - n0: b - n0] += seg
        else:
            origin = self.starts[0] if self.starts else 0
            cycle = self.clips[0].data
            out = cycle[(np.arange(n0, n1) - origin + self.phase) % len(cycle)]
            out = _shaped(out, self._loop_envelope(n0, n1))
        if self.automation is not None and self.automation.gain is not None:
            out = _shaped(out, self.automation.gain_at(np.arange(n0, n1) / self.rate))
        return out

    def _loop_envelope(self, n0: int, n1: int) -> np.ndarray:
        env = _envelope(n0, n1, self.starts[0] if self.starts else None, self.fade_in, self.end, self.fade_out)
        return env if self.gains[0] == 1.0 else env * self.gains[0]

    def _played(self, n):
        """Samples of material played from the start of the bake to sample ``n``, with an animated pitch."""
        return self.automation.position(np.asarray(n) / self.rate) * self.rate

    def _read_warped(self, n0: int, n1: int) -> np.ndarray:
        """Samples [n0, n1) of a source whose pitch is animated, before the prefilter and the volume."""
        at = self._played(np.arange(n0, n1))
        speed = self.automation.pitch_at(np.arange(n0, n1) / self.rate)
        reach = self._warp_reach(speed.max())
        out = np.zeros((n1 - n0,) + self.clips[0].data.shape[1:])
        if not self.once:
            data, pos = self.clips[0].data, at - (self._played(self.starts[0]) if self.starts else 0.0) + self.phase
            first = int(np.floor(pos[0])) - reach
            turns = data[np.arange(first, int(np.ceil(pos[-1])) + reach + 1) % len(data)]
            return _shaped(self._read(turns, pos - first, speed), self._loop_envelope(n0, n1))
        for start, item, gain in zip(self.starts, self.clips, self.gains):
            pos = at - self._played(start)
            a, b = np.searchsorted(pos, [-reach, item.length + reach])
            if a < b:
                first, last = max(int(pos[a]) - reach, 0), max(int(pos[b - 1]) + reach + 1, 0)
                seg = self._read(item.data[first:last], pos[a:b] - first, speed[a:b]) * gain
                if self.fade_in > 0:
                    seg = _shaped(seg, _envelope(n0 + a, n0 + b, start, self.fade_in, None, 0))
                out[a:b] += seg
        return out

    def _warp_reach(self, speed: float) -> int:
        """Samples of material on each side that a read at ``speed`` needs."""
        return int(np.ceil(kernels.SINC_ZERO_CROSSINGS / kernels.SINC_CUTOFF * max(1.0, self._sinc_rate(speed)))) + 1

    def _sinc_rate(self, speed):
        """The rate for which ``kernels.read_sinc`` cuts off at the band of the output."""
        return speed if self.oversample == 1 else speed * self.oversample * kernels.SINC_CUTOFF

    def _read(self, data: np.ndarray, pos: np.ndarray, speed: np.ndarray) -> np.ndarray:
        columns = data.astype(np.float64).reshape(len(data), -1).T
        read = [kernels.windowed_sinc(np.ascontiguousarray(x), pos, self._sinc_rate(speed)) for x in columns]
        return np.stack(read, axis=1).reshape((len(pos),) + data.shape[1:])

    def extent(self) -> tuple[int, int]:
        """The samples [first, last) outside which a one-shot is silent."""
        if not self.warped:
            return (min(start - item.lead for start, item in zip(self.starts, self.clips)),
                    max(start - item.lead + len(item.data) for start, item in zip(self.starts, self.clips)))
        reach = self._warp_reach(self.automation.pitch.max())
        around = 1 if self.prefilter is None else len(self.prefilter) // 2 + 1

        def reached(position: float) -> float:
            return self.automation.time_of(position / self.rate) * self.rate

        begins = [float(self._played(start)) for start in self.starts]
        return (int(np.floor(reached(min(begins) - reach))) - around,
                int(np.ceil(reached(max(p + item.length for p, item in zip(begins, self.clips)) + reach))) + around)

    def energy(self, a: np.ndarray, b: np.ndarray) -> np.ndarray:
        """Energy (sum of squares over the channels) in the sample intervals [a, b), for culling.

        Resolved to ``ENERGY_BLOCK_S`` blocks (linear within a block); fades are not applied, so
        it is an upper bound where they act. Measured before the interpolator's prefilter.
        """
        a, b = np.asarray(a, dtype=np.int64), np.asarray(b, dtype=np.int64)
        lo, hi = (self._played(a), self._played(b)) if self.warped else (a, b)
        out = self._energy(lo, hi, self._played if self.warped else lambda n: n)
        if self.warped:  # in the time it plays, not in that of the material
            out = out * (b - a) / np.maximum(hi - lo, 1e-9)
        if self.automation is not None and self.automation.gain is not None:
            out = out * self.automation.gain_at(0.5 * (a + b) / self.rate) ** 2
        return out

    def _energy(self, lo: np.ndarray, hi: np.ndarray, at) -> np.ndarray:
        """Energy of the material between ``lo`` and ``hi``; ``at`` gives the place in it of a sample index."""
        if self.once:
            out = np.zeros(lo.shape)
            for start, item, gain in zip(self.starts, self.clips, self.gains):
                start, n = at(start), item.length
                out += (item.energy_to(np.clip(hi - start, 0, n)) - item.energy_to(np.clip(lo - start, 0, n))) * gain ** 2
            return out
        item, origin = self.clips[0], at(self.starts[0]) if self.starts else 0
        if self.starts:
            lo, hi = np.maximum(lo, origin), np.maximum(hi, origin)
        if self.end is not None:
            stop = at(self.end + self.fade_out)
            lo, hi = np.minimum(lo, stop), np.minimum(hi, stop)

        def periodic(x):
            x = x + self.phase - origin
            return (x // item.length) * item.energy[-1] + item.energy_to(x % item.length)

        return (periodic(hi) - periodic(lo)) * self.gains[0] ** 2


class Reversed:
    """A ``DryGenerator`` as it is heard while its source approaches faster than sound: backwards, with its
    sample ``-n`` as sample ``n``, and upside down (the pressure follows the change of a flow, and that turns
    around with the time)."""

    def __init__(self, dry: DryGenerator):
        self.dry = dry
        self.automation = None if dry.automation is None else self

    def window(self, n0: int, n1: int) -> np.ndarray:
        return -self.dry.window(-n1 + 1, -n0 + 1)[::-1]

    def extent(self) -> tuple[int, int]:
        first, last = self.dry.extent()
        return -last + 1, -first + 1

    def energy(self, a: np.ndarray, b: np.ndarray) -> np.ndarray:
        return self.dry.energy(-np.asarray(b) + 1, -np.asarray(a) + 1)

    def gain_at(self, t: np.ndarray) -> np.ndarray:
        return self.dry.automation.gain_at(-np.asarray(t))


def _shaped(x: np.ndarray, gain: np.ndarray) -> np.ndarray:
    return x * (gain[:, None] if x.ndim == 2 else gain)


def dry_timeline(sample: np.ndarray, params: dict, rate: int, start: int | list[int] | None, end: int | None,
                 n0: int, n1: int, source_id: str) -> np.ndarray:
    """Dry signal over samples [n0, n1) of one source that plays ``sample`` at every start (see ``DryGenerator``)."""
    starts = [start] if isinstance(start, int) else start
    item = clip(sample, params, rate)
    return DryGenerator([item] * len(starts or [None]), params, rate, starts, end, source_id).window(n0, n1)
