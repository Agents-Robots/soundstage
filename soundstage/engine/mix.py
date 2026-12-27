"""Master processing and file output.

- ``normalize_gain``: gain that brings the master to a loudness target (``engine/loudness.py``).
- ``true_peak``: per-sample true peak (ITU-R BS.1770-4 Annex 2): 4x oversampled through a
  Kaiser low-pass flat to 20 kHz at 48 kHz (32 taps per phase).
- ``true_peak_limiter``: offline look-ahead limiter on the true peak, checked 8x oversampled, so
  that 4x meters (the report, ffmpeg, Resolve) read at most the ceiling: the gain needed per sample
  is spread backwards over the look-ahead (sliding minimum, then a box average of half its width,
  so the gain is already down when the peak arrives) and recovers with an exponential release; a
  check pass tightens the gain if the result still overshoots. It returns a gain curve, applied to
  the master and to every stem, so stems keep summing to the master.
- ``write_sound``: the file format by the file name (``FORMATS``). WAV holds 32-bit float by default, or
  24-bit PCM; FLAC 24 bits; both 24-bit forms have TPDF dither (seeded, deterministic). MP3 at 320 kb/s
  and Ogg Vorbis for handing around, in stereo. A WAV file in surround names its loudspeakers. Sample 0 = the
  first frame of the rendered range.

Off by default (final mixing happens in Resolve, FR-64). Model and choices:
research/models/mixing-and-loudness.md; spec: docs/spec/signal-model.md#mixing-and-output.
"""

from __future__ import annotations

import functools
import re
import struct
from pathlib import Path

import numba
import numpy as np
import soundfile as sf
from scipy.ndimage import minimum_filter1d, uniform_filter1d
from scipy.signal import firwin, resample_poly

from soundstage.engine import loudness
from soundstage.engine.layout import STEREO, Layout

OVERSAMPLE = 4  # true-peak meter (BS.1770-4)
LIMITER_OVERSAMPLE = 8  # the limiter's own check: 4x meters may read up to 0.5 dB low near 20 kHz
NORMALIZE_TOLERANCE_LU = 0.005
NORMALIZE_PASSES = 10
SILENT_PEAK = 1e-6
"""A mix that never gets above this (-120 dBFS) is left as it is."""
FIRST_PEAK = 0.1
SFC_SET_ADD_PEAK_CHUNK = 0x1050  # libsndfile command (sndfile.h)
FORMATS = {".wav": "WAV", ".flac": "FLAC", ".mp3": "MP3", ".ogg": "Ogg Vorbis"}
"""Output formats by file suffix."""
COMPRESSED = {  # soundfile: compression_level 0 is the best quality; MP3: 320 kb/s
    ".mp3": {"subtype": "MPEG_LAYER_III", "compression_level": 0.0, "bitrate_mode": "CONSTANT"},
    ".ogg": {"subtype": "VORBIS", "compression_level": 0.1},
}
FLAC_CHANNELS = 8
WAV_BYTES = 2 ** 32 - 2 ** 16
"""More does not fit into a WAV file, whose sizes have 32 bits. RF64 is the same file with 64 (EBU Tech 3306)."""
MP3_RATES = (8_000, 11_025, 12_000, 16_000, 22_050, 24_000, 32_000, 44_100, 48_000)


def normalize_gain(audio: np.ndarray, rate: int, target_lufs: float, layout: Layout = STEREO) -> float | None:
    """Linear gain that brings the integrated loudness to ``target_lufs``; None where there is no loudness
    to measure (silence, or less than one block of the meter).

    The meter's absolute gate (-70 LUFS) does not move with the gain: raising a quiet mix brings blocks
    into the measurement that were left out before, and the result reads lower than the difference
    promised. So the loudness is measured again with the gain applied until it holds; every correction
    has the sign of the first one, two to four passes are usual. A mix that lies below the gate as a
    whole is raised to ``FIRST_PEAK`` first."""
    peak = float(np.abs(layout.heard(audio)).max()) if audio.size else 0.0
    if peak < SILENT_PEAK:
        return None
    blocks = loudness.windows(loudness.weighted_power(audio, rate, layout), rate, loudness.BLOCK_S)
    if not len(blocks):
        return None
    gain = 1.0 if np.isfinite(loudness.integrated(blocks)) else FIRST_PEAK / peak
    for _ in range(NORMALIZE_PASSES):
        lufs = loudness.integrated(blocks * gain ** 2)
        if not np.isfinite(lufs):
            return None
        if abs(target_lufs - lufs) < NORMALIZE_TOLERANCE_LU:
            break
        gain *= float(10.0 ** ((target_lufs - lufs) / 20.0))
    return gain


@functools.cache
def _interpolator(factor: int) -> np.ndarray:
    """Oversampling low-pass at the original Nyquist: 32 taps per phase, Kaiser beta 8 (flat within
    0.01 dB to 20 kHz at 48 kHz, images above 28 kHz down 69 dB)."""
    return firwin(32 * factor + 1, 1.0 / factor, window=("kaiser", 8.0))


def true_peak(audio: np.ndarray, oversample: int = OVERSAMPLE) -> np.ndarray:
    """Per-sample true peak (max over channels and the oversampled values within each sample)."""
    x = audio if audio.ndim == 2 else audio[:, None]
    up = np.abs(resample_poly(x, oversample, 1, axis=0, window=_interpolator(oversample)))
    n = len(x)
    return up[: n * oversample].reshape(n, oversample, -1).max(axis=(1, 2))


@numba.njit(cache=True, nogil=True)
def _release(g, alpha):
    out = np.empty_like(g)
    level = 1.0
    for i in range(g.shape[0]):
        level = g[i] if g[i] < level else level + (g[i] - level) * (1.0 - alpha)
        out[i] = level
    return out


def true_peak_limiter(audio: np.ndarray, rate: int, ceiling_dbtp: float, lookahead_ms: float = 5.0,
                      release_ms: float = 80.0) -> np.ndarray:
    """Gain curve (n,) that keeps the true peak of ``audio * gain`` at or below the ceiling."""
    ceiling = 10.0 ** (ceiling_dbtp / 20.0)
    look = max(1, int(lookahead_ms * 1e-3 * rate))
    alpha = float(np.exp(-1.0 / (release_ms * 1e-3 * rate)))
    gain = np.ones(len(audio))
    for _ in range(4):
        tp = true_peak(audio * gain[:, None], LIMITER_OVERSAMPLE)
        if tp.max() <= ceiling * 1.0001:
            break
        need = np.minimum(1.0, ceiling / np.maximum(tp, 1e-12))
        g = minimum_filter1d(need, size=2 * look + 1, mode="nearest")
        g = uniform_filter1d(g, size=look + 1, mode="nearest")
        gain = gain * _release(np.minimum(g, need), alpha)
    return gain


def finish(audio: np.ndarray, stems: dict[str, np.ndarray], rate: int, *, normalize: float | None = None,
           limit: float | None = None, layout: Layout = STEREO) -> dict:
    """Normalize and limit the master in place, applying the same gains to the stems."""
    info: dict = {}
    if normalize is not None:
        info["normalize_lufs"] = normalize
        g = normalize_gain(audio, rate, normalize, layout)
        if g is not None:
            audio *= g
            for s in stems.values():
                s *= g
            info["normalize_gain_db"] = round(20 * np.log10(g), 2)
    if limit is not None:
        curve = true_peak_limiter(audio, rate, limit)
        audio *= curve[:, None]
        for s in stems.values():
            s *= curve[:, None].astype(s.dtype)
        info["limiter_dbtp"] = limit
        info["limiter_max_reduction_db"] = round(abs(float(20 * np.log10(curve.min()))), 2)
        info["limiter_active_s"] = round(float(np.sum(curve < 0.999) / rate), 3)
    return info


def stem_path(output: Path, group: str) -> Path:
    """``<mix>_stem_<group>`` next to the mix, in its format; characters other than letters, digits, ``-``, ``_``
    and ``.`` in the group name become ``_``."""
    name = re.sub(r"[^\w.-]", "_", group)
    return output.with_name(f"{output.stem}_stem_{name}{output.suffix}")


def check_output(path: str | Path, rate: int, layout: Layout = STEREO) -> None:
    """Raises ``ValueError`` if a mix at ``rate`` cannot be written to a file of this name."""
    suffix = Path(path).suffix.lower()
    if suffix not in FORMATS:
        raise ValueError(f"{path}: the file name decides the format, and must end in {', '.join(FORMATS)}")
    if suffix == ".mp3" and rate not in MP3_RATES:
        raise ValueError(f"{path}: MP3 cannot hold the scene's sample rate of {rate} Hz; use .flac or .wav, or "
                         f"--set sample_rate={MP3_RATES[-1]}")
    if suffix in COMPRESSED and layout != STEREO:
        use = ".wav" if layout.count > FLAC_CHANNELS else ".wav or .flac"
        raise ValueError(f"{path}: {FORMATS[suffix]} holds stereo here; for the {layout.count} channels of "
                         f"channels={layout.name} use {use}")
    if suffix == ".flac" and layout.count > FLAC_CHANNELS:
        raise ValueError(f"{path}: FLAC holds {FLAC_CHANNELS} channels, the mix has {layout.count}; use .wav")


def holds_overshoots(path: str | Path, pcm24: bool = False) -> bool:
    """Whether the file format keeps samples above full scale; the others cut them off."""
    return Path(path).suffix.lower() == ".wav" and not pcm24


def write_sound(path: str | Path, audio: np.ndarray, rate: int, *, pcm24: bool = False, layout: Layout = STEREO) -> Path:
    """Write a mix in the format its file name says. ``pcm24`` and ``layout`` concern WAV only."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".wav":
        return write_wav(path, audio, rate, pcm24=pcm24, layout=layout)
    path.parent.mkdir(parents=True, exist_ok=True)
    if suffix == ".flac":
        sf.write(path, _dithered24(audio), rate, subtype="PCM_24")
        return path
    x = np.clip(audio, -1.0, 1.0)
    with sf.SoundFile(path, "w", rate, x.shape[1] if x.ndim == 2 else 1, **COMPRESSED[suffix]) as f:
        for i in range(0, len(x), rate // 2):  # libsndfile's Vorbis encoder crashes on long writes
            f.write(x[i: i + rate // 2])
    return path


def _dithered24(audio: np.ndarray) -> np.ndarray:
    lsb = 2.0 ** -23
    rng = np.random.default_rng(0)
    dither = (rng.random(audio.shape) - rng.random(audio.shape)) * lsb
    return np.clip(audio + dither, -1.0, 1.0 - lsb)


def write_wav(path: str | Path, audio: np.ndarray, rate: int, *, pcm24: bool = False, layout: Layout = STEREO) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    container = "WAVEX" if layout.azimuths else "WAV"  # the extensible form, which says where the channels belong
    if audio.size * (3 if pcm24 else 4) > WAV_BYTES:
        container = "RF64"
    if pcm24:
        sf.write(path, _dithered24(audio), rate, subtype="PCM_24", format=container)
    else:
        with sf.SoundFile(path, "w", rate, audio.shape[1] if audio.ndim == 2 else 1, subtype="FLOAT", format=container) as f:
            # no PEAK chunk: libsndfile stamps it with the time of writing, so files would differ (NFR-2)
            try:
                sf._snd.sf_command(f._file, SFC_SET_ADD_PEAK_CHUNK, sf._ffi.NULL, 0)
            except AttributeError:  # another soundfile build: the file is still correct, only its bytes vary
                pass
            f.write(audio.astype(np.float32))
    if container != "WAV":
        _name_channels(path, layout.mask)
    return path


def _name_channels(path: Path, mask: int) -> None:
    """Write which loudspeakers the channels of an extensible WAV file are for. libsndfile puts in what it guesses from
    their number: for four a square, for eight the old 7.1 with five in front."""
    with open(path, "r+b") as f:
        f.seek(12)
        while (name := f.read(4)) != b"fmt ":
            if len(name) < 4:
                raise RuntimeError(f"{path}: no format chunk")
            f.seek(struct.unpack("<I", f.read(4))[0], 1)
        f.seek(4 + 20, 1)  # its size, then the fields before the mask
        f.write(struct.pack("<I", mask))
