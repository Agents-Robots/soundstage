"""Sound files as Blender reads them: levels for the culling, and WAV copies of formats that the engine
does not read.

The engine decodes with libsndfile (``READABLE``). Blender's audio library ``aud`` decodes with FFmpeg
and so also reads AAC, WMA and the sound of video files: ``readable`` writes those as 32-bit float WAV
into the bake's ``sounds`` folder, with the same timing as ``ffmpeg -i`` gives.

Runs inside Blender (Blender's numpy only).
"""

from __future__ import annotations

import hashlib
import os
import struct
from pathlib import Path

import numpy as np

READABLE = {".wav", ".wave", ".flac", ".ogg", ".oga", ".opus", ".mp3", ".aif", ".aiff", ".aifc", ".au", ".snd",
            ".caf", ".w64", ".rf64"}
"""File suffixes the engine reads (soundfile)."""
STATS_BLOCK_S = 0.010

_levels: dict[str, tuple[float, float, float]] = {}


def decode(path: str) -> tuple[np.ndarray, int]:
    """Samples (n, channels) and rate of a sound file."""
    import aud

    sound = aud.Sound(path)
    x = np.asarray(sound.data())
    return x.reshape(len(x), -1), int(sound.specs[0])


def level(path: str) -> tuple[float, float, float]:
    """Mean square, highest 10 ms mean square and length in seconds of a sample's mono downmix."""
    if path not in _levels:
        x, rate = decode(path)
        x = x.astype(np.float64).mean(axis=1)
        sq = x * x
        if len(sq):
            block = max(1, int(round(STATS_BLOCK_S * rate)))
            peak = float((np.add.reduceat(sq, np.arange(0, len(sq), block)) / block).max())
            _levels[path] = (float(sq.mean()), peak, len(sq) / rate)
        else:
            _levels[path] = (0.0, 0.0, 0.0)
    return _levels[path]


def write_wav(path: Path, data: np.ndarray, rate: int) -> None:
    """A 32-bit float WAV of (n, channels) samples: ``aud`` ends its own writer with an error for the
    sources this is for, and Blender has no other."""
    raw = data.astype("<f4").tobytes()
    frame = 4 * data.shape[1]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"RIFF" + struct.pack("<I", 36 + len(raw)) + b"WAVEfmt "
                     + struct.pack("<IHHIIHH", 16, 3, data.shape[1], rate, rate * frame, frame, 32)
                     + b"data" + struct.pack("<I", len(raw)) + raw)


def readable(path: str, folder: Path) -> str:
    """``path`` itself if the engine reads its format, otherwise a WAV of it in ``folder``. Raises
    ``ValueError`` for a file that Blender cannot read either."""
    p = Path(path)
    if p.suffix.lower() in READABLE:
        return path
    name = f"{p.name}-{hashlib.sha256(path.encode()).hexdigest()[:8]}.wav"  # same names in other folders
    out, date = folder / name, os.stat(path).st_mtime_ns if p.exists() else 0
    if not out.exists() or out.stat().st_mtime_ns != date:  # another file may be older than the converted one
        try:
            data, rate = decode(path)
        except Exception as e:  # aud.error
            raise ValueError(f"Blender cannot read {path} ({e}); convert it, for example: "
                             f"ffmpeg -i {p.name} {p.stem}.wav") from None
        write_wav(out, data, rate)
        os.utime(out, ns=(date, date))
    return str(out)
