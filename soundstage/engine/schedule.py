"""Which renderer runs when: the sources of a render, chunk by chunk, into an ``Output``.

- ``all_near``: every source gets the full chain (``engine/source.py``) for the whole window; culling skips
  a voice's chunks.
- ``Tiers``: more spatial sources in a group than ``detail_voices``. The loudest of each chunk are near, the
  others come from the far field (``engine/farfield.py``); a source has renderers only during its runs of
  near chunks, on their part of the control grid.

Within a chunk the renderers run in a thread pool (numba kernels release the GIL). What they return is added
in source order, then in group order, so the output is bit-identical between runs (NFR-2, ADR 0009).
"""

from __future__ import annotations

import math
import os
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

import numpy as np

from soundstage.engine import cull, farfield, signals
from soundstage.engine.control import CONTROL_STEP
from soundstage.engine.output import Output
from soundstage.engine.scene import Source
from soundstage.engine.source import WARMUP_S, RenderContext, make_renderers
from soundstage.levels import skip_mask

CULL_FADE_S = 0.010
"""Fade into and out of a chunk skipped by culling, rendered inside the skipped chunk."""


@dataclass
class Job:
    ctx: RenderContext
    sources: list[Source]  # those that culling has not dropped before their setup
    groups: list[str]  # of all selected sources, in their order
    out: Output
    cull_db: float | None
    estimate: np.ndarray | None  # level per source and decision block, from the baked positions
    workers: int | None

    def pool(self, tasks: int) -> ThreadPoolExecutor:
        return ThreadPoolExecutor(max_workers=self.pool_size(tasks))

    def pool_size(self, tasks: int) -> int:
        return max(1, min(self.workers or os.cpu_count() or 1, tasks))


@dataclass
class Rendered:
    """What the statistics need to know of a finished schedule, per source."""

    infos: list[list[dict]]  # each voice's distances, rates and delays
    length: list[float]  # of the sample at its pitch, in output samples
    keep: list[np.ndarray] | None = None  # the culling plan (voices, chunks); None: every chunk was rendered
    lod: dict | None = None
    loaded_at: float = 0.0  # time.perf_counter once the sources were set up
    cull_s: float = 0.0


def build(ctx: RenderContext, src: Source) -> tuple[list, float]:
    """A source's renderers, and the length of its sample in output samples."""
    sample_rate = ctx.emission_rate if src.spatial else ctx.rate
    sample = signals.load_sample(src.params["sample"], sample_rate, pitch=src.params["pitch"],
                                 stereo=not src.spatial, cyclic=signals.seamless(src.params))
    return make_renderers(ctx, src, sample), len(sample) * ctx.rate / sample_rate


def plus(total: np.ndarray | None, x: np.ndarray | None) -> np.ndarray | None:
    """Sum of two contributions, where None stands for nothing."""
    if total is None or x is None:
        return x if total is None else total
    return total + x


# ---------- every source near ----------


def all_near(job: Job) -> Rendered:
    out, window, indices = job.out, job.out.window, range(len(job.sources))
    with job.pool(len(job.sources)) as pool:
        built = list(pool.map(lambda src: build(job.ctx, src), job.sources))
    voices = [v for v, _ in built]
    done = Rendered([], [length for _, length in built])
    if job.cull_db is not None and job.sources and window.chunks:
        t0 = time.perf_counter()
        done.keep = cull_plan(job, voices)
        done.cull_s = time.perf_counter() - t0
    done.loaded_at = time.perf_counter()
    fade = int(round(CULL_FADE_S * window.rate))

    def chunk(i: int, ci: int | None, c0: int, c1: int) -> tuple[np.ndarray | None, np.ndarray | None]:
        """Source i over [c0, c1) (chunk ci; None: reverb pre-roll) and its send; None where nothing sounds."""
        contrib, send = None, None
        for k, r in enumerate(voices[i]):
            c, sd = culled_voice(r, None if done.keep is None else done.keep[i][k], ci, c0, c1, fade)
            contrib, send = plus(contrib, c), plus(send, sd)
        if contrib is not None and ci is not None:
            out.note_peaks(i, contrib, c0, c1)
        return contrib, send

    with job.pool(len(job.sources)) as pool:
        for c0, c1 in window.preroll():  # only the reverb bus keeps what it gets
            sends = [sd for _, sd in pool.map(lambda i: chunk(i, None, c0, c1), indices)]
            out.reverb.process(sum((sd for sd in sends if sd is not None), np.zeros(c1 - c0)))
        for ci, (c0, c1) in enumerate(window.chunks):
            total = np.zeros(c1 - c0)
            for i, (contrib, send) in enumerate(pool.map(lambda i: chunk(i, ci, c0, c1), indices)):
                if contrib is not None:
                    out.add(job.sources[i].group, contrib, c0, c1)
                if send is not None:
                    total += send
            out.end_chunk(total, c0, c1)
    done.infos = [[r.info for r in v] for v in voices]
    return done


def cull_plan(job: Job, voices: list[list]) -> list[np.ndarray]:
    """Per source, which of its voices renders in which chunk (voices, chunks)."""
    flat = [(src, r) for src, v in zip(job.sources, voices) for r in v]
    with job.pool(len(job.sources)) as pool:
        power = list(pool.map(lambda sr: sr[1].power(), flat))
    window = job.out.window
    mask = cull.plan(power, [src.group for src, _ in flat], [src.spatial for src, _ in flat], job.ctx.grid,
                     window.spans, len(window.chunks), job.cull_db)
    rows = np.cumsum([0] + [len(v) for v in voices])
    return [mask[a:b] for a, b in zip(rows[:-1], rows[1:])]


def culled_voice(r, plan: np.ndarray | None, ci: int | None, c0: int, c1: int,
                 fade: int) -> tuple[np.ndarray | None, np.ndarray | None]:
    """One voice over [c0, c1) under the culling plan: the whole chunk, or only the fades into and out of a
    skipped chunk, or nothing (None, None)."""
    if plan is None or plan[0 if ci is None else ci]:
        return r.render(c0, c1)
    if ci is None:
        return None, None
    before = ci > 0 and plan[ci - 1]
    after = ci + 1 < len(plan) and plan[ci + 1]
    f = min(fade, (c1 - c0) // 2)
    if not (before or after) or not f:
        return None, None
    up = signals.raised_cosine(f)
    out, send = np.zeros((c1 - c0, 2)), None
    for at, gain, wanted in ((c0, up[::-1], before), (c1 - f, up, after)):
        if not wanted:
            continue
        y, sd = r.render(at, at + f)  # fading in restarts the voice (warm-up) before at
        out[at - c0: at - c0 + f] += y * gain[:, None]
        if sd is not None:
            send = np.zeros(c1 - c0) if send is None else send
            send[at - c0: at - c0 + f] += sd * gain
    return out, send


# ---------- near sources and the far field ----------


def tiers(job: Job, detail_voices: int | None) -> np.ndarray | None:
    """Which source is near in which chunk (FR-56), or None if all of them always are."""
    window = job.out.window
    if detail_voices is None or not job.sources or not window.chunks:
        return None
    near = farfield.assign_tiers(job.estimate, [src.group for src in job.sources],
                                 np.array([src.spatial for src in job.sources]), window.spans, len(window.chunks),
                                 detail_voices)
    return None if near.all() else near


@dataclass
class Run:
    """Consecutive chunks in which a source is near. Its renderers live from the warm-up before the first to
    the crossfade at the start of the chunk after the last."""

    source: int
    first: int
    last: int
    renderers: list = field(default_factory=list)


def near_runs(near: np.ndarray) -> list[Run]:
    out = []
    for i, row in enumerate(near):
        edges = np.flatnonzero(np.diff(np.concatenate([[False], row, [False]]).astype(np.int8)))
        out += [Run(i, int(a), int(b) - 1) for a, b in zip(edges[::2], edges[1::2])]
    return out


class Tiers:
    def __init__(self, job: Job, near: np.ndarray, detail_voices: int):
        self.job, self.near, self.detail_voices = job, near, detail_voices
        self.out, self.window, self.sources = job.out, job.out.window, job.sources
        self.far_ids = [i for i, src in enumerate(job.sources) if src.spatial and not near[i].all()]
        self.far = farfield.FarField(job.ctx.scene, job.ctx, job.sources, self.far_ids)
        self.gate = None  # per source and decision block: False where culling skips its far field
        if job.cull_db is not None:
            self.gate = ~skip_mask(job.estimate, [src.group for src in job.sources], job.cull_db,
                                   cullable=np.array([src.spatial for src in job.sources]))
        self.fade = int(round(farfield.TIER_FADE_S * self.window.rate))
        self.runs = near_runs(near)
        self.alive: dict[int, Run] = {}  # source -> its present run
        self.max_alive = 0
        self.infos: list[list[dict]] = [[] for _ in job.sources]

    def render(self) -> Rendered:
        job, out, window = self.job, self.out, self.window
        rate = window.rate
        done = Rendered(self.infos, [signals.sample_stats(src.params["sample"])[2] * rate / src.params["pitch"]
                                     for src in self.sources], loaded_at=time.perf_counter())
        with job.pool(64) as pool:
            self.start_runs(0, pool)
            for c0, c1 in window.preroll():  # only the reverb bus keeps what it gets
                ids = sorted(self.alive)
                sends = [sd for _, sd in pool.map(lambda i: self.near_chunk(i, None, c0, c1), ids)]
                _, far_sends = self.far_chunk(None, c0, c1, pool)
                total = sum((sd for sd in sends if sd is not None), np.zeros(c1 - c0))
                out.reverb.process(sum((far_sends[g] for g in job.groups if g in far_sends), total))
            for ci, (c0, c1) in enumerate(window.chunks):
                if ci > 0:
                    self.start_runs(ci, pool)
                ids = sorted(self.alive)
                total = np.zeros(c1 - c0)
                for i, (contrib, send) in zip(ids, pool.map(lambda i: self.near_chunk(i, ci, c0, c1), ids)):
                    if contrib is not None:
                        out.add(self.sources[i].group, contrib, c0, c1)
                    if send is not None:
                        total += send
                mixed, far_sends = self.far_chunk(ci, c0, c1, pool)
                for g in job.groups:
                    if g in mixed:
                        out.add(g, mixed[g], c0, c1)
                    if g in far_sends:
                        total += far_sends[g]
                out.end_chunk(total, c0, c1)
                for i in [i for i, run in self.alive.items() if ci > run.last]:  # their crossfade out is done
                    self.end_run(i)
        for i in list(self.alive):
            self.end_run(i)
        self.add_far_infos()
        done.lod = self.summary()
        return done

    def start_runs(self, ci: int, pool: ThreadPoolExecutor) -> None:
        """Set up the renderers of the runs that begin with chunk ``ci``."""
        starting = [run for run in self.runs if run.first == ci]
        for run, renderers in zip(starting, list(pool.map(self.run_renderers, starting))):
            run.renderers = renderers
            self.alive[run.source] = run
        if starting:
            self.max_alive = max(self.max_alive, sum(len(run.renderers) for run in self.alive.values()))

    def run_renderers(self, run: Run) -> list:
        """A source's renderers on the part of the control grid that its run needs."""
        ctx, window, chunks = self.job.ctx, self.window, self.window.chunks
        src = self.sources[run.source]
        if not src.spatial:
            return build(ctx, src)[0]
        start = window.preroll_start if run.first == 0 else chunks[run.first][0]
        end = chunks[run.last][1] + (self.fade if run.last + 1 < len(chunks) else 0)
        warm = start - int(math.ceil(WARMUP_S * window.rate)) - 4 * CONTROL_STEP
        j0 = max(ctx.grid.index_of(warm) - 3, 0)
        j1 = min(ctx.grid.index_of(min(end, window.end)) + 4, ctx.grid.count - 1)
        part = ctx.geometry.sub(j0, j1 - j0 + 1)
        return build(RenderContext(scene=ctx.scene, grid=part.grid, geometry=part, interp=ctx.interp, panner=ctx.panner,
                                   rate=ctx.rate, send=ctx.send, output_start=max(window.start, start)), src)[0]

    def end_run(self, i: int) -> None:
        self.infos[i] += [_ranges(r.info) for r in self.alive.pop(i).renderers]

    def near_chunk(self, i: int, ci: int | None, c0: int, c1: int) -> tuple[np.ndarray | None, np.ndarray | None]:
        """Source i's near renderers over [c0, c1) (chunk ci; None: reverb pre-roll): the whole chunk while near
        (crossfading in at the start of a run), only the crossfade out in the chunk after a run; and its send."""
        run = self.alive[i]
        ending = ci is not None and ci > run.last
        starting = ci is not None and ci == run.first > 0
        b = min(c1, c0 + self.fade) if ending else c1
        contrib, send = None, None
        for r in run.renderers:
            y, sd = r.render(c0, b)
            if ending or starting:
                fade_in, fade_out = farfield.crossfade(
                    (np.arange(c0, b) - c0) / self.fade,
                    farfield.coherence(self.sources[i].params, self.job.ctx.scene.settings["panner"]))
                w = fade_out if ending else fade_in
                y = y * w[:, None]
                sd = sd * w if sd is not None else None
            contrib, send = plus(contrib, y), plus(send, sd)
        if contrib is not None and b < c1:
            contrib = np.concatenate([contrib, np.zeros((c1 - b, 2))])
            send = np.concatenate([send, np.zeros(c1 - b)]) if send is not None else None
        if contrib is not None and ci is not None:
            self.out.note_peaks(i, contrib, c0, c1)
        return contrib, send

    def far_parts(self, ci: int) -> list[farfield.Part]:
        """The far voices that sound in chunk ``ci``, also those that only fade out because they are near now."""
        parts = []
        blocks = [k for k, (_, _, chunk) in enumerate(self.window.spans) if chunk == ci]
        for i in self.far_ids:
            now, before = self.near[i, ci], ci > 0 and self.near[i, ci - 1]
            if now and (ci == 0 or before):
                continue
            gate = self.gate[i, blocks] if self.gate is not None and not now else None
            parts += [farfield.Part(v, fade_in=bool(before and not now), fade_out=bool(now), gate=gate)
                      for v in self.far.by_source[i]]
        return parts

    def far_chunk(self, ci: int | None, c0: int, c1: int, pool: ThreadPoolExecutor) -> tuple[dict, dict]:
        """The far field over [c0, c1), per group: stereo and send."""
        if ci is None:  # pre-roll: as in the first chunk, without its culling
            parts = [farfield.Part(p.voice) for p in self.far_parts(0)]
            return self.far.render(parts, c0, c1, None, pool)[:2]
        spans = [span for span in self.window.spans if span[2] == ci]
        mixed, sends, peaks = self.far.render(self.far_parts(ci), c0, c1, spans, pool)
        grid = self.job.ctx.grid
        first = int((grid.samples[grid.index_of(c0)] - self.window.start) // CONTROL_STEP)
        for v, peak in peaks.items():
            blocks = np.clip(first + np.arange(len(peak)), 0, max(self.out.n_blocks - 1, 0))
            self.out.note_block_peaks(self.far.voices[v].source, blocks, peak)
        return mixed, sends

    def add_far_infos(self) -> None:
        for v in self.far.voices:
            if v.stats:
                ranges = {key: np.array(v.stats[key]) for key in ("distance", "rate", "delay", "motion")}
                self.infos[v.source].append({**ranges, "clamped": 0, "ahead": 0.0, "before_bake": 0.0})

    def summary(self) -> dict:
        far_chunks = int(np.sum(~self.near[self.far_ids])) if self.far_ids else 0
        return {"detail_voices": self.detail_voices, "far_sources": len(self.far_ids),
                "far_voices": len(self.far.voices),
                "far_share": round(far_chunks / max(self.near.size, 1), 4), "near_runs": len(self.runs),
                "near_voices_max": self.max_alive}


def _ranges(info: dict) -> dict:
    """A near renderer's statistics with its per-control-point arrays reduced to their range (a bed's
    renderer has none)."""
    out = dict(info)
    for key in ("distance", "rate", "delay", "motion"):
        x = info.get(key)
        if x is not None:
            out[key] = np.array([x.min(), x.max()]) if len(x) else x
    return out
