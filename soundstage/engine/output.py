"""The output window of a render, and what is collected for it: master, stems and the peaks of every source.

``Window`` holds the samples of the rendered frames, divided into chunks (rendered one after the other) and
decision blocks (culling and tiers decide per block, ``engine/cull.py``). ``Output`` adds up what the
sources contribute, in the order of the calls; ``engine/schedule.py`` calls in source and group order, so
the sums are bit-identical between runs (NFR-2).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from soundstage.engine import cull, filters, reverb
from soundstage.engine.control import CONTROL_STEP
from soundstage.engine.scene import Scene

CHUNK_BLOCKS = 4_000
"""Control blocks per chunk (4 s at 48 kHz)."""
OVERLOAD_GAIN = 10.0
"""A master peak above this (+20 dBFS) is reported: no mix wants it, a diverging render shows here."""


@dataclass(frozen=True)
class Window:
    """Samples count from the scene's first frame."""

    frames: tuple[int, int]
    rate: int
    start: int
    end: int
    preroll_start: int
    """The reverb sends are rendered from here, for up to one impulse-response length before ``start``
    (within the baked padding), so sound already playing at the start has its reverberation."""
    chunks: list[tuple[int, int]]
    spans: list[tuple[int, int, int]]
    """Decision blocks: start, end and chunk."""

    @classmethod
    def of(cls, scene: Scene, frames: tuple[int, int], env: reverb.Environment | None) -> Window:
        start = scene.sample_of(frames[0])
        end = start + scene.length_samples(*frames)
        step = CHUNK_BLOCKS * CONTROL_STEP
        chunks = [(c0, min(c0 + step, end)) for c0 in range(start, end, step)]
        spans = cull.blocks(chunks, int(round(cull.BLOCK_S * scene.sample_rate)))
        pre = 0 if env is None else max(0, min(len(env.ir), start - scene.sample_of(float(scene.frames[0]))))
        return cls(frames, scene.sample_rate, start, end, start - pre, chunks, spans)

    def preroll(self) -> list[tuple[int, int]]:
        step = CHUNK_BLOCKS * CONTROL_STEP
        return [(c0, min(c0 + step, self.start)) for c0 in range(self.preroll_start, self.start, step)]


class Output:
    def __init__(self, scene: Scene, window: Window, channels: int, groups: list[str], n_sources: int,
                 env: reverb.Environment | None, stems: bool, progress: Callable[[float], None] | None = None):
        self.window, self.progress = window, progress
        n = window.end - window.start
        self.master = np.zeros((n, channels))
        self.buses = {g: np.zeros((n, channels), np.float32) for g in groups} if stems else {}
        self.reverb = reverb.ReverbBus(env) if env else None
        if self.reverb is not None and stems:
            self.buses["reverb"] = np.zeros((n, channels), np.float32)
        # per source, the peak of each frame of the output (from 1 ms block peaks)
        self.n_blocks = -(-n // CONTROL_STEP)
        fa, fb = window.frames
        self.frame_blocks = [(scene.sample_of(f) - window.start) // CONTROL_STEP for f in range(fa, fb + 2)]
        first = np.clip(np.array(self.frame_blocks[:-1]), 0, max(self.n_blocks - 1, 0))
        self.block_frame = np.searchsorted(first, np.arange(self.n_blocks), side="right") - 1
        self.frame_peak = np.zeros((n_sources, len(first)))

    def add(self, group: str, x: np.ndarray, c0: int, c1: int) -> None:
        """Add a group's sound over [c0, c1) to the master and its stem."""
        a, b = c0 - self.window.start, c1 - self.window.start
        self.master[a:b] += x
        if self.buses:
            self.buses[group][a:b] += x

    def end_chunk(self, send: np.ndarray, c0: int, c1: int) -> None:
        """Add the reverb of a chunk's summed send."""
        if self.reverb is not None:
            self.add("reverb", self.reverb.process(send), c0, c1)
        if self.progress is not None:
            self.progress((c1 - self.window.start) / (self.window.end - self.window.start))

    def note_peaks(self, i: int, x: np.ndarray, c0: int, c1: int) -> None:
        """Note the peaks of source ``i``'s sound over [c0, c1). Sources may do so in parallel."""
        starts = np.arange(0, c1 - c0, CONTROL_STEP)
        first = (c0 - self.window.start) // CONTROL_STEP
        self.note_block_peaks(i, np.arange(first, first + len(starts)), np.maximum.reduceat(np.abs(x).max(axis=1), starts))

    def note_block_peaks(self, i: int, blocks: np.ndarray, peaks: np.ndarray) -> None:
        with np.errstate(invalid="ignore"):  # a NaN contribution leaves NaN in the peaks, reported by the statistics
            np.maximum.at(self.frame_peak[i], self.block_frame[blocks], peaks)

    def frame_peaks(self, i: int) -> np.ndarray:
        """Source ``i``'s peak in every frame that has samples (before ``finish``: without the master gain)."""
        has_samples = np.array(self.frame_blocks[1:]) > np.array(self.frame_blocks[:-1])
        return self.frame_peak[i][has_samples] if self.n_blocks else np.zeros(0)

    def finish(self, gain: float) -> list[str]:
        """Apply the master gain and replace non-finite samples by silence. Returns warnings."""
        warnings = []
        for x in (self.master, self.frame_peak, *self.buses.values()):
            x *= gain
        bad = ~np.isfinite(self.master).all(axis=1)
        if bad.any():  # a sample with non-finite values, or a diverging filter: keep the file usable
            where = (np.nonzero(bad)[0] + self.window.start) / self.window.rate
            warnings.append(f"{len(where)} non-finite output samples ({where[0]:.2f}-{where[-1]:.2f} s after the first "
                            "frame) replaced by silence: a sample file with non-finite values, or a render that "
                            "diverged (please report it with the scene)")
            self.master[bad] = 0.0
            for x in self.buses.values():
                x[~np.isfinite(x).all(axis=1)] = 0.0
        peak = float(np.abs(self.master).max()) if self.master.size else 0.0
        if peak > OVERLOAD_GAIN:
            warnings.append(f"master peak {filters.gain_to_db(peak):+.1f} dBFS, far above full scale: check the gains, "
                            "or a render that diverged (please report it with the scene)")
        return warnings
