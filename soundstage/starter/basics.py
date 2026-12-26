"""Building blocks of the starter sounds: time, noise, filters, decaying partials, forces, levels, WAV files.

Everything that repeats (noise, filters, level curves) is periodic over the length of the sound, built in
the frequency domain, so a loop has no seam. Numpy and stdlib only: used in Blender and by the engine side.
"""

from __future__ import annotations

import struct
import zlib
from collections.abc import Callable, Sequence
from pathlib import Path

import numpy as np

RATE = 48000
AIR_C = 343.0  # m/s
AIR_RHO = 1.2  # kg/m3
LICENCE = "CC0 1.0 Universal (public domain)"

Spectrum = Callable[[np.ndarray], np.ndarray]
"""Amplitude over frequency in Hz."""


def rng_for(name: str, take: int = 0) -> np.random.Generator:
    """The random numbers of one take of one sound: the same ones every time."""
    return np.random.default_rng(zlib.crc32(f"starter/{name}/{take}".encode()))


def samples(seconds: float) -> int:
    return round(seconds * RATE)


def times(n: int) -> np.ndarray:
    return np.arange(n) / RATE


def noise(n: int, rng: np.random.Generator, shape: Spectrum) -> np.ndarray:
    """Gaussian noise that repeats after ``n`` samples, with the spectrum ``shape`` and an rms of 1."""
    f = np.fft.rfftfreq(n, 1 / RATE)
    spectrum = (rng.standard_normal(len(f)) + 1j * rng.standard_normal(len(f))) * shape(f)
    spectrum[0] = 0
    x = np.fft.irfft(spectrum, n)
    return x / np.sqrt(np.mean(x**2))


def shaped(x: np.ndarray, shape: Spectrum) -> np.ndarray:
    """``x`` with its spectrum multiplied by ``shape``, without a phase shift; wraps around at the ends."""
    return np.fft.irfft(np.fft.rfft(x) * shape(np.fft.rfftfreq(len(x), 1 / RATE)), len(x))


def minimum_phase(shape: Spectrum, n: int = 8192) -> np.ndarray:
    """The impulse response with the spectrum ``shape`` that comes as early as it can: for one-shots, where a
    filter without a phase shift would sound before its cause."""
    level = np.maximum(shape(np.fft.rfftfreq(n, 1 / RATE)), 1e-6)
    cepstrum = np.fft.irfft(np.log(level), n)
    cepstrum[1:n // 2] *= 2
    cepstrum[n // 2 + 1:] = 0
    return np.fft.irfft(np.exp(np.fft.rfft(cepstrum)), n)[:n // 2]


def convolve(x: np.ndarray, response: np.ndarray, n: int | None = None) -> np.ndarray:
    """The first ``n`` samples (default: as many as ``x`` has) of ``x`` through ``response``."""
    size = len(x) + len(response) - 1
    return np.fft.irfft(np.fft.rfft(x, size) * np.fft.rfft(response, size), size)[:n or len(x)]


def band(low: float, high: float, order: float = 2) -> Spectrum:
    """Flat between ``low`` and ``high`` Hz (-3 dB there), falling with 6 dB per octave and order beside it."""
    def shape(f: np.ndarray) -> np.ndarray:
        with np.errstate(divide="ignore"):
            return 1 / np.sqrt((1 + (low / np.maximum(f, 1e-9)) ** (2 * order)) * (1 + (f / high) ** (2 * order)))
    return shape


def slope(shape: Spectrum, db_per_octave: float, start: float) -> Spectrum:
    """``shape``, bent by ``db_per_octave`` above ``start`` Hz."""
    return lambda f: shape(f) * np.maximum(f / start, 1.0) ** (db_per_octave / 6.0206)


def through(points: Sequence[tuple[float, float]]) -> Spectrum:
    """Straight lines in dB over the logarithm of the frequency through ``points`` (Hz, dB)."""
    hz, db = np.array(points, dtype=float).T
    return lambda f: 10 ** (np.interp(np.log(np.maximum(f, 1.0)), np.log(hz), db) / 20)


def wander(n: int, rng: np.random.Generator, hz: float) -> np.ndarray:
    """A slow random curve with an rms of 1 and changes up to ``hz``, periodic over ``n`` samples."""
    return noise(n, rng, lambda f: (f <= max(hz, 1.01 * RATE / n)).astype(float))


def flowing(n: int, rng: np.random.Generator, shape: Callable[[np.ndarray, float], np.ndarray], wrap: bool = True,
            step: int = 512) -> np.ndarray:
    """Noise whose spectrum changes: ``shape(f, t)`` is its amplitude at the frequencies ``f`` and the time ``t``
    (1.0 everywhere: an rms of 1). Steady noise is cut into overlapping pieces, each with the spectrum of its
    time. ``wrap``: periodic, so ``shape`` has to be as well."""
    size = 4 * step
    pieces = -(-n // step)
    if wrap and n % step:
        raise ValueError(f"a loop of flowing noise needs a multiple of {step} samples, not {n}")
    white = rng.standard_normal(pieces * step)
    window = np.sin(np.pi * (np.arange(size) + 0.5) / size)  # its square, four times over, adds up to 2
    f = np.fft.rfftfreq(size, 1 / RATE)
    out = np.zeros(pieces * step)
    for k in range(pieces):
        at = (np.arange(size) + k * step - size // 2) % len(out)
        piece = np.fft.irfft(np.fft.rfft(white[at] * window) * shape(f, k * step / RATE), size)
        out[at] += piece * window / 2
    return out[:n]


def partials(n: int, hz: np.ndarray, decay: np.ndarray, level: np.ndarray, phase: np.ndarray | float = 0.0) -> np.ndarray:
    """Sum of sines that die away as ``exp(-decay * t)``."""
    out, t = np.zeros(n), times(n)
    for f, d, a, p in np.broadcast(hz, decay, level, phase):
        m = min(n, 1 + int(14 * RATE / max(d, 1e-9)))  # 120 dB down
        out[:m] += a * np.exp(-d * t[:m]) * np.sin(2 * np.pi * f * t[:m] + p)
    return out


def push(seconds: float) -> np.ndarray:
    """The force of one contact over time, ``1 - cos``, with a sum of 1 (van den Doel et al. 2001)."""
    n = max(round(seconds * RATE), 1)
    force = 1 - np.cos(2 * np.pi * (np.arange(n) + 0.5) / n)
    return force / force.sum()


def place(out: np.ndarray, x: np.ndarray, at: int, wrap: bool = False) -> None:
    """Add ``x`` to ``out`` from sample ``at`` on; what is too long is cut, or goes on at the start (``wrap``)."""
    if wrap:
        np.add.at(out, (at + np.arange(len(x))) % len(out), x)
    elif at < len(out):
        out[at:at + len(x)] += x[:len(out) - at]


def faded(x: np.ndarray, start_s: float = 0.0005, end_s: float = 0.05) -> np.ndarray:
    """``x`` with a short fade at both ends, so that a one-shot neither starts nor ends with a click."""
    out, a, b = x.copy(), samples(start_s), samples(end_s)
    out[:a] = (out[:a].T * np.sin(np.pi / 2 * np.arange(a) / a) ** 2).T
    out[-b:] = (out[-b:].T * np.cos(np.pi / 2 * (np.arange(b) + 1) / b) ** 2).T
    return out


def loudness(x: np.ndarray) -> float:
    """LUFS after ITU-R BS.1770 without its gate, of a sound that repeats: for steady loops."""
    f = np.fft.rfftfreq(len(x), 1 / RATE)
    z = np.exp(-2j * np.pi * f / RATE)
    head = (1.53512485958697 - 2.69169618940638 * z + 1.19839281085285 * z**2) / (
        1 - 1.69065929318241 * z + 0.73248077421585 * z**2)
    low_cut = (1 - z) ** 2 / (1 - 1.99004745483398 * z + 0.99007225036621 * z**2)
    heard = np.fft.irfft(np.fft.rfft(x, axis=0).T * head * low_cut, len(x))
    return float(-0.691 + 10 * np.log10(np.sum(np.mean(np.atleast_2d(heard) ** 2, axis=-1))))


def write_wav(path: Path, x: np.ndarray, title: str) -> None:
    """24-bit WAV with its title and licence in it. ``x``: (n,) or (n, channels), up to 1."""
    channels = 1 if x.ndim == 1 else x.shape[1]
    whole = np.round(np.clip(x, -1, 1) * (2**23 - 1)).astype("<i4")
    data = whole.reshape(-1, 1).view(np.uint8)[:, :3].tobytes()
    info = b"INFO" + b"".join(_chunk(key, text.encode("ascii") + b"\0") for key, text in
                              ((b"INAM", title), (b"ICOP", LICENCE), (b"ISFT", "SoundStage")))
    form = struct.pack("<HHIIHH", 1, channels, RATE, RATE * channels * 3, channels * 3, 24)
    body = b"WAVE" + _chunk(b"fmt ", form) + _chunk(b"data", data) + _chunk(b"LIST", info)
    Path(path).write_bytes(_chunk(b"RIFF", body))


def _chunk(key: bytes, content: bytes) -> bytes:
    return key + struct.pack("<I", len(content)) + content + b"\0" * (len(content) % 2)
