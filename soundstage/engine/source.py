"""Per-source rendering: the processing chain of ADR 0009 for one source or voice.

``SpatialRenderer``: emission side (dry timeline at the emission rate, pre-emphasis for the
interpolator, air absorption and rear low-pass) feeding a delay line; reception side: for each signal that the
panner asks for (``panning.Feed``: one per ear, or one for all channels) the fractional-delay read, filters, and
the gain into its channels. The emission side depends on where the
sound is received (distance, rear factor), so each segment between jumps (cuts, teleports) has its
own emission stages and delay line: after a cut to a farther camera the read goes back in emission
time, to samples that must be filtered for the new camera, not the old one. At a jump a branch with
every parameter held at its value before the jump reads the old line and is crossfaded out over
10 ms. ``BedRenderer``: non-spatial sources, gain and fades only. Both render output samples
``[a, b)`` chunk by chunk, keep their state in between, and return their contribution to the output's channels and the
mono reverb send (None without a reverb or for beds without ``reverb_send_db``). A spatial renderer
asked to continue after a gap (a chunk skipped by culling) restarts its delay line and filters with
a warm-up; ``power`` estimates the output power per control point for culling. A one-shot renders
only its span: from the first read that reaches its sound to ``TAIL_S`` after the last, when its
filters have rung out; outside it the renderer returns silence without running the chain.

``make_renderers`` prepares what a source plays (its files at their pitches, the starts, animated volume
and pitch) and turns it into one renderer, or one per trigger for one-shots whose triggers need their own
reference delay (``sync_to_picture`` or a Doppler factor other than 1). A source faster than sound is heard at
several emission times at once: it gets these for each of its paths (``geometry.SceneGeometry.paths``), and
those heard backwards play the reversed sound, in emission time that runs backwards. With ``boom_length_m`` one
more renderer per Mach cone that passes plays its N-wave.

Spec: docs/spec/signal-model.md (processing chain, propagation, cuts).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from soundstage.engine import barrier, boom, directivity, emission, filters, ground, propagation, reverb, signals
from soundstage.engine.control import ControlGrid
from soundstage.engine.geometry import Path, SceneGeometry
from soundstage.engine.scene import Scene, Source
from soundstage.levels import motion_gains, motion_strength
from soundstage.takes import Take, takes

CROSSFADE_S = 0.010
PRODUCE_BLOCK_S = 0.5
WARMUP_S = 0.05
TAIL_S = 0.5
"""Time left for a one-shot's emission filters to ring out after its last sample, and for its ear
filters after the last read of that (a margin: in the tests the ringing is below 1e-14 of the peak
when the reads end)."""
FILTER_STEP = 16
"""Control points between evaluations of the filter responses in ``SpatialRenderer.power``."""
BOOM_HZ = 100.0
"""Stands for the spectrum of a sonic boom in that estimate."""


@dataclass
class RenderContext:
    """What every renderer of one render shares."""

    scene: Scene
    grid: ControlGrid
    geometry: SceneGeometry
    interp: propagation.Interpolator
    panner: object
    rate: int
    send: reverb.SendLaw | None = None  # the reverb send's distance law; None: no reverb in this render
    output_start: int | None = None  # first output sample; the grid may start earlier (reverb pre-roll)

    @property
    def emission_rate(self) -> int:
        return self.rate * self.interp.oversample


class BedRenderer:
    def __init__(self, ctx: RenderContext, source: Source, dry: signals.DryGenerator):
        p = source.params
        self.source, self.grid, self.dry, self.panner = source, ctx.grid, dry, ctx.panner
        self.gain = float(filters.db_to_gain(p["gain_db"]))
        self.send = None
        if ctx.send is not None and p["reverb_send_db"] is not None:
            send_db = p["reverb_send_db"] + ctx.scene.settings["reverb_send_db"]
            self.send = self.gain * float(filters.db_to_gain(send_db)) * ctx.send.level
        self.info: dict = {}

    def render(self, a: int, b: int) -> tuple[np.ndarray, np.ndarray | None]:
        dry = self.dry.window(a, b)
        return self.panner.bed(dry * self.gain), (dry.mean(axis=1) * self.send if self.send is not None else None)

    def power(self) -> np.ndarray:
        """Estimated output power per control point (all channels and the send), for culling."""
        g = self.grid
        a = g.samples - g.step // 2
        return (self.gain ** 2 + (self.send or 0.0) ** 2) * self.dry.energy(a, a + g.step) / g.step


class _Branch:
    """Held parameters of the segment before a jump, read until its crossfade has ended."""

    def __init__(self, start: int, index: int, r: SpatialRenderer):
        self.start, self.end = start, start + r.crossfade
        self.taus = [float(tau[index]) for tau in r.taus]
        self.gains = [r.gain[index] * feed.pan(slice(index, index + 1))[0] for feed in r.feeds]
        self.stages = [[st.held(index) for st in feed.stages] for feed in r.feeds]
        self.send_stages = [st.held(index) for st in r.send_stages]
        self.tau_c = float(r.delays.centre[index])
        self.send = float(r.send[index]) if r.send is not None else None
        self.later = float(r.ground.delay[index]) if r.ground is not None else 0.0
        self.banks = [st.held(index) for st in r.banks]
        self.line = r.line  # the delay line of the segment before the jump

    def render(self, r: SpatialRenderer, a: int, b: int) -> tuple[np.ndarray, np.ndarray | None]:
        t = np.arange(a, b) / r.rate
        ones = np.ones(b - a)
        out = np.empty((b - a, r.channels))
        for i, (feed, tau, gains, stages) in enumerate(zip(r.feeds, self.taus, self.gains, self.stages)):
            y = self.line.read(r.interp, (t - tau) * r.fe, ones)
            if self.banks:
                y += self.banks[i].process(self.line.read(r.interp, (t - tau - self.later) * r.fe, ones), a, b)
            for st in stages:
                y = st.process(y, a, b)
            out[:, feed.first: feed.first + len(gains)] = y[:, None] * gains
        send = None
        if self.send is not None:
            send = self.line.read(r.interp, (t - self.tau_c) * r.fe, ones)
            for st in self.send_stages:
                send = st.process(send, a, b)
            send = send * self.send
        return out, send


class SpatialRenderer:
    def __init__(self, ctx: RenderContext, source: Source, params: dict, path: Path,
                 dry: signals.DryGenerator | signals.Reversed,
                 spectra: list[tuple[np.ndarray, np.ndarray]], voice: str = "", shared: dict | None = None):
        """``spectra``: of what ``dry`` plays, for the culling estimate (``_spectra``). ``shared``: what the
        voices of one path have in common (the occlusion's gain and filter, the air absorption along the path, the
        ground reflection), computed by the first of them."""
        shared = {} if shared is None else shared
        scene, s, grid = ctx.scene, ctx.scene.settings, ctx.grid
        self.source, self.params, self.path, self.voice = source, params, path, voice
        self.grid, self.rate, self.interp = grid, ctx.rate, ctx.interp
        self.output_start = ctx.output_start
        self.fe = ctx.emission_rate
        self.crossfade = int(round(CROSSFADE_S * ctx.rate))
        p = params

        # read delays: at the centre of the head, and of every signal that the panner makes of the source
        k = s["doppler_factor"] * p["doppler"]
        sync = bool(p["sync_to_picture"]) and p["mode"] == "once"
        tau0 = self._reference_delay(ctx, sync)
        self.delays = propagation.read_delays(path.tau, grid.step / grid.rate, path.jumps, k=k, tau0=tau0, sync=sync,
                                              audible=path.audible, mirror=grid.times if path.backwards else None)
        self.feeds, self.channels = ctx.panner.feeds(path, ctx.rate), ctx.panner.layout.count
        self.taus = [self.delays.centre + feed.later for feed in self.feeds]

        # gains on the control grid
        g = float(filters.db_to_gain(p["gain_db"])) * filters.distance_gain(
            path.distance, p["distance_model"], p["ref_distance"], p["max_distance"], p["rolloff"])
        self.beam = None
        if directivity.directed(p) and scene.src_fwd is not None:
            self.beam = directivity.Directivity.of(p, path.cos_emit, ctx.send is not None and ctx.send.by_power, spectra[0],
                                                   ctx.geometry.c, grid, self.delays.rate, ctx.rate, path.jumps)
            g = g * self.beam.gain
        if ctx.panner.rear_cue:
            g = g * filters.rear_gain(path.rear, s["rear_gain_db"])
        moving, moving_send = motion_gains(path.mach[:, 0], path.mach[:, 1], motion_strength(s, p))
        self.motion = moving
        g = g * moving * path.audible
        if "occlusion" not in shared:
            shared["occlusion"] = None if not p["occlusion"] or path.visibility is None else barrier.Occlusion.of(
                path.passed, path.visibility, scene.visibility_bands, s, grid, ctx.rate, path.jumps)
        hidden = shared["occlusion"]
        if hidden is not None:
            g = g * hidden.gain
        self.hidden = hidden
        self.visibility = path.visibility
        self.gain = g  # of all channels; the panner's feeds share it out

        # reverb send: the distance law with the environment's room rolloff (EFX) times the send law's
        # gain (reverb.SendLaw), no pan or ear cues
        self.send = None
        if ctx.send is not None:
            send_db = (p["reverb_send_db"] or 0.0) + s["reverb_send_db"]
            self.send = (float(filters.db_to_gain(p["gain_db"] + send_db)) * path.audible
                         * filters.distance_gain(path.distance, p["distance_model"], p["ref_distance"],
                                                 p["max_distance"], ctx.send.room_rolloff)
                         * ctx.send.gain(path.distance, ctx.send.reference(p)) * moving_send)
            if self.beam is not None:
                self.send = self.send * self.beam.send_gain
            if hidden is not None and p["occlusion_mode"] == "occlusion":
                self.send = self.send * hidden.gain

        # emission side: parameters on emission time, one set of stages per segment between jumps
        air = filters.AirAbsorption(s["air_temperature_c"], s["air_humidity_pct"], self.fe,
                                    scale=s["air_absorption"] * p["air_absorption"])
        # at the received frequency: the corners follow the Doppler shift (playback rate)
        if "air" not in shared:
            shared["air"] = air.params(path.distance)
        self.air_params = air.received(shared["air"], self.delays.rate)
        self.air_bypass = air.bypass(path.distance)
        self.rear_cutoff_hz = s["rear_cutoff_hz"] if ctx.panner.rear_cue else None
        self.segments = np.concatenate([[0], np.asarray(path.jumps, dtype=np.int64), [grid.count]])
        # all control points at once, for the culling estimate (``power``)
        self.emission_stages = self._emission_stages(0, grid.count)
        self.send_stages = []
        if hidden is not None and hidden.stage is not None:
            for feed in self.feeds:
                feed.stages.insert(0, hidden.stage())
            if p["occlusion_mode"] == "occlusion" and self.send is not None:
                self.send_stages = [hidden.stage()]
        if self.beam is not None and self.beam.stage is not None:
            for feed in self.feeds:
                feed.stages.insert(0, self.beam.stage())
            if self.send is not None:
                self.send_stages = [self.beam.send_stage()] + self.send_stages

        # the ground reflection: a second read per signal, later by its extra delay, through a filter bank
        if "ground" not in shared:
            shared["ground"] = None if path.bounce is None else ground.Reflection(
                grid, path.bounce, path.jumps, ctx.geometry.c, signals.seed_for(source.id))
        self.ground = shared["ground"]
        self.banks = [] if self.ground is None else [self.ground.stage() for _ in self.feeds]

        # the first and last delay with which this source reads
        self.latest, self.earliest = np.maximum.reduce(self.taus), np.minimum.reduce(self.taus)
        if self.ground is not None:
            self.latest = self.latest + np.maximum(self.ground.delay, 0.0)
            self.earliest = self.earliest + np.minimum(self.ground.delay, 0.0)  # turbulence, where it is 0 almost
        self.dry, self.spectra = dry, spectra
        self.span = self._span() if p["mode"] == "once" else None

        # delay line of a segment: keep every emission sample a later read in the segment may need
        need = (grid.times - self.latest) * self.fe
        self.keep = need.copy()
        for j0, j1 in zip(self.segments[:-1], self.segments[1:]):
            self.keep[j0:j1] = np.minimum.accumulate(need[j0:j1][::-1])[::-1]
        self.jump_starts = {int(grid.samples[j - 1]): int(j - 1) for j in path.jumps if j >= 1}
        self._open(0)
        self.branches: list[_Branch] = []
        self.next: int | None = None  # output sample where the state continues (None: fresh)
        self.info = self._info(scene)

    def _reference_delay(self, ctx: RenderContext, sync: bool) -> float:
        """tau0: the delay with which the trigger or loop start is heard; with ``sync`` the delay heard
        at the trigger's own frame, which then falls on it; without either the delay at the shot start."""
        p, geo, track = self.params, ctx.geometry, self.source.track
        f = p["frame"][0] if isinstance(p["frame"], list) else p["frame"]
        if f is None:
            return geo.delay_at(track, 0.0)
        t = float(ctx.scene.seconds(f))
        return geo.delay_at(track, t) if sync else geo.travel_time(track, t)

    def _span(self) -> tuple[int, int]:
        """Output samples [first, last) outside which a one-shot is silent: before the first control
        step whose reads can reach its first emission sample, and from ``TAIL_S`` after the last one
        whose reads can reach its filtered tail (reads go back in emission time after a cut)."""
        g, d = self.grid, self.delays
        e0, e1 = self.dry.extent()
        e1 += TAIL_S * self.fe
        # between control points a read moves at most RATE_MAX emission samples per emission sample
        reach = self.interp.halfwidth + 1 + propagation.RATE_MAX * g.step * self.interp.oversample
        hi = (g.times - np.minimum(self.earliest, d.centre)) * self.fe + reach
        lo = (g.times - np.maximum(self.latest, d.centre)) * self.fe - reach
        end = int(g.samples[-1]) + g.step
        reached = np.flatnonzero(hi >= e0)
        if not len(reached):
            return end, end
        first = int(g.samples[max(reached[0] - 1, 0)])
        back = np.flatnonzero(lo <= e1)
        if not len(back):
            return first, first
        return first, min(int(g.samples[min(back[-1] + 1, g.count - 1)]) + int(TAIL_S * self.rate), end)

    def _emission_stages(self, j0: int, j1: int) -> list:
        """Emission stages (fresh state) for control points [j0, j1)."""
        te = np.maximum.accumulate(self.grid.times[j0:j1] - self.delays.centre[j0:j1])
        stages = [filters.AirStage(te, self.air_params[j0:j1], self.fe, self.air_bypass)]
        if self.rear_cutoff_hz is not None:
            stages.append(filters.RearStage(te, self.path.rear[j0:j1], self.rear_cutoff_hz, self.fe))
        return stages

    def _open(self, index: int) -> None:
        """A new delay line, with its own emission stages warmed up over ``WARMUP_S``, for the segment
        of control point ``index``, from the emission sample the read at that point needs."""
        k = int(np.searchsorted(self.segments, index, side="right")) - 1
        self.segment_first = int(self.segments[k])
        stages = self._emission_stages(self.segment_first, int(self.segments[k + 1]))
        step = int(math.ceil(self.grid.step / self.rate * self.fe))  # reads up to one step before the point
        first = int(math.floor(self.keep[index])) - step - self.interp.halfwidth - int(WARMUP_S * self.fe)

        def produce(a: int, b: int) -> np.ndarray:
            x = self.dry.window(a, b)
            for st in stages:
                x = st.process(x, a, b)
            return x

        self.line = propagation.DelayLine(produce, first, int(PRODUCE_BLOCK_S * self.fe))

    def _main(self, a: int, b: int) -> np.ndarray:
        g, d, jumps = self.grid, self.delays, self.path.jumps
        t = np.arange(a, b) / self.rate
        rate = g.linear(d.rate, a, b, jumps)
        reflected = self.ground is not None and self.ground.heard(a, b)
        later = g.cubic(self.ground.delay, a, b, self.ground.breaks) if reflected else None
        part = g.between(a, b)
        out = np.empty((b - a, self.channels))
        for i, (feed, tau) in enumerate(zip(self.feeds, self.taus)):
            te = t - g.cubic(tau, a, b, jumps)
            y = self.line.read(self.interp, te * self.fe, rate)
            if reflected:
                y += self.banks[i].process(self.line.read(self.interp, (te - later) * self.fe, rate), a, b)
            elif self.banks:
                self.banks[i].state[:] = 0.0
            for st in feed.stages:
                y = st.process(y, a, b)
            g.spread(y, self.gain[part, None] * feed.pan(part), part.start, a, out, feed.first, jumps)
        send = None
        if self.send is not None:
            yc = self.line.read(self.interp, (t - g.cubic(d.centre, a, b, jumps)) * self.fe, rate)
            for st in self.send_stages:
                yc = st.process(yc, a, b)
            send = yc * g.linear(self.send, a, b, jumps)
        return out, send

    def power(self) -> np.ndarray:
        """Estimated output power per control point (the channels and the reverb send), for culling:
        the gains times the share of the sample's power each path's filters pass (its band
        spectrum, shifted by the pitch, weighted by their responses every ``FILTER_STEP`` control
        points; of several spectra the one that passes most) times the dry signal's mean square
        around the emission time. ``cull.plan`` widens it by one control point where it decides what
        to skip."""
        te = (self.grid.times - self.delays.centre) * self.fe
        width = np.maximum(np.abs(np.gradient(te)), 1.0) if len(te) > 1 else np.ones(len(te))
        a = np.floor(te - width / 2).astype(np.int64)
        b = a + np.maximum(np.ceil(width).astype(np.int64), 1)
        n = len(te)
        idx = np.unique(np.append(np.arange(0, n, FILTER_STEP), n - 1))
        f = np.concatenate([f for f, _ in self.spectra])
        bounds = np.cumsum([len(f) for f, _ in self.spectra])[:-1]
        common = np.ones((len(idx), len(f)))
        for st in self.emission_stages:
            common *= st.power_response(f, idx)

        def passed(stages, r: np.ndarray) -> np.ndarray:
            r = r.copy()
            for st in stages:
                r *= st.power_response(f, idx)
            shares = [part @ w for part, (_, w) in zip(np.split(r, bounds, axis=1), self.spectra)]
            return np.interp(np.arange(n), idx, np.max(shares, axis=0))

        direct = common if self.ground is None else common * self.ground.power_response(f, idx)
        g2 = self.gain ** 2 * sum(feed.power * passed(feed.stages, direct) for feed in self.feeds)
        if self.send is not None:
            g2 = g2 + self.send ** 2 * passed(self.send_stages, common)
        return g2 * self.dry.energy(a, b) / (b - a)

    def _restart(self, a: int) -> None:
        """Continue at output sample ``a`` after a gap (culling): a new delay line and cleared filter
        states, warmed up over ``WARMUP_S`` of output before ``a``."""
        s = max(a - int(WARMUP_S * self.rate), self.grid.start)
        self._open(self.grid.index_of(s))
        for st in (*(st for feed in self.feeds for st in feed.stages), *self.send_stages, *self.banks):
            st.state[:] = 0.0
        self.branches = []
        self.next = s
        if s < a:
            self._run(s, a)

    def render(self, a: int, b: int) -> tuple[np.ndarray, np.ndarray | None]:
        if self.span is not None and (b <= self.span[0] or a >= self.span[1]):
            return np.zeros((b - a, self.channels)), (np.zeros(b - a) if self.send is not None else None)
        if a != self.next and (self.next is not None or a - self.grid.start > int(WARMUP_S * self.rate)):
            self._restart(a)
        elif self.next is None:  # the grid starts a few steps early: a jump there is already past
            past = [j for n, j in self.jump_starts.items() if n < a]
            if past:
                self._open(max(past) + 1)
        return self._run(a, b)

    def _run(self, a: int, b: int) -> tuple[np.ndarray, np.ndarray | None]:
        """Samples [a, b) through the chain, going on from its state. Also the warm-up of a restart, in
        silence before a one-shot's span too: a jump in it changes the segment that is read."""
        out = np.empty((b - a, self.channels))
        send_out = np.empty(b - a) if self.send is not None else None
        cuts = sorted(n for n in self.jump_starts if a < n < b)
        edges = [a, *cuts, b]
        for u, v in zip(edges[:-1], edges[1:]):
            if u in self.jump_starts:
                self.branches.append(_Branch(u, self.jump_starts[u], self))
                self._open(self.jump_starts[u] + 1)
            y, ys = self._main(u, v)
            for br in self.branches:
                o0, o1 = max(u, br.start), min(v, br.end)
                if o0 >= o1:
                    continue
                w = (np.arange(o0, o1) - br.start + 0.5) / self.crossfade * (np.pi / 2)
                held, held_send = br.render(self, o0, o1)
                y[o0 - u:o1 - u] = y[o0 - u:o1 - u] * np.sin(w)[:, None] + held * np.cos(w)[:, None]
                if ys is not None:
                    ys[o0 - u:o1 - u] = ys[o0 - u:o1 - u] * np.sin(w) + held_send * np.cos(w)
            out[u - a:v - a] = y
            if send_out is not None:
                send_out[u - a:v - a] = ys
        self.branches = [br for br in self.branches if br.end > b]
        keep = self.keep[max(min(self.grid.index_of(b), len(self.keep) - 1), self.segment_first)]
        self.line.trim(int(math.floor(keep)) - self.interp.halfwidth - 2)
        self.next = b
        return out, send_out

    def _info(self, scene: Scene) -> dict:
        g, path, d = self.grid, self.path, self.delays
        first = g.start + 3 * g.step if self.output_start is None else self.output_start
        inside = (g.samples >= first) & (g.samples <= g.samples[-1] - 3 * g.step)
        settle = np.ones(len(d.rate), dtype=bool)
        for j in path.jumps:
            settle[max(j - 2, 0):j + 2] = False
        sel = inside & settle & path.audible
        # per-frame tracks for the debug plot (control points nearest to each frame start)
        frames = np.arange(scene.frame_start, scene.frame_end + 1)
        idx = np.clip(((frames - scene.frame_start) / scene.fps * g.rate - g.start) // g.step, 0, g.count - 1).astype(int)
        level = np.abs(self.gain) * np.sqrt(sum(feed.power for feed in self.feeds))
        if self.beam is not None and self.beam.stage is not None:
            level = level * self.beam.level
        if self.dry.automation is not None:
            level = level * self.dry.automation.gain_at(g.times - d.centre)
        delay, rate = d.centre, d.rate
        if path.backwards:
            delay, rate = 2.0 * g.times - delay, -rate
        track = {
            "frame": frames.astype(float),
            "distance_m": path.distance[idx],
            "level_db": 20 * np.log10(np.maximum(level[idx], 1e-6)),
            "pan": path.lateral[idx],
            "delay_ms": delay[idx] * 1e3,
            "rate": rate[idx],
        }
        if self.visibility is not None and self.params["occlusion"]:
            track["visibility"] = self.visibility[idx].mean(axis=1)
            track["occlusion_db"] = filters.gain_to_db(self.hidden.level[idx])
        if path.share:  # nothing to tell of the times at which another path is heard, or none
            inside, silent = inside & path.audible, ~path.audible[idx]
            for key in track.keys() - {"frame"}:
                track[key] = np.where(silent, np.nan, track[key])
        starts = self.params["frame"]  # before its start a source emits nothing that would need a position
        begins = -np.inf if starts is None else min(starts) if isinstance(starts, list) else starts
        early = path.before_bake if path.before_bake is not None and begins < scene.frames[0] else np.zeros(g.count)
        return {
            "distance": path.distance[inside],
            "rate": rate[sel] if sel.any() else rate[inside],
            "delay": delay[inside],
            "motion": self.motion[sel] if sel.any() else self.motion[inside],
            "clamped": 0 if path.share else d.clamped,  # always, for a moment, where a cone passes
            "ahead": 0.0 if path.share else d.ahead,
            "before_bake": float(early[g.samples >= first].max(initial=0.0)),
            "jumps": len(path.jumps),
            "track": track,
        }


def _dry(ctx: RenderContext, source: Source, played: list[Take],
         auto: emission.Automation | None) -> signals.DryGenerator:
    """What ``source`` plays, at the emission rate, or for a bed at the output rate. Every file is
    resampled once per pitch."""
    p, scene, spatial = source.params, ctx.scene, source.spatial
    rate = ctx.emission_rate if spatial else ctx.rate
    prefilter = ctx.interp.prefilter() if spatial and ctx.interp.prefilter else None
    warped = auto is not None and auto.pitch is not None
    band = ctx.rate if spatial and not warped else None  # where the pitch is animated, reading the clip limits it

    def index(frame: float) -> int:
        return int(round(scene.seconds(frame) * rate)) if spatial else scene.sample_of(frame)

    clips = {}
    for take in played:
        if (take.sample, take.pitch) not in clips:
            x = signals.load_sample(take.sample, rate, pitch=take.pitch, stereo=not spatial, cyclic=signals.seamless(p),
                                    band=band)
            clips[take.sample, take.pitch] = signals.clip(x, p, rate, None if warped else prefilter)
    return signals.DryGenerator(
        [clips[take.sample, take.pitch] for take in played], p, rate,
        starts=None if played[0].frame is None else [index(take.frame) for take in played],
        end=None if p["end_frame"] is None else index(p["end_frame"]), source_id=source.id,
        gains=[take.gain for take in played], automation=auto, prefilter=prefilter,
        oversample=ctx.interp.oversample if spatial else 1)


def _spectra(played: list[Take], auto: emission.Automation | None) -> list[tuple[np.ndarray, np.ndarray]]:
    """Band spectra (Hz, share of the power) of what is played: every file at its lowest and highest pitch."""
    lowest, highest = (1.0, 1.0) if auto is None or auto.pitch is None else (auto.pitch.min(), auto.pitch.max())
    out = []
    for file in dict.fromkeys(take.sample for take in played):
        f, w = signals.sample_bands(file)
        pitches = [take.pitch for take in played if take.sample == file]
        out += [(f * pitch, w) for pitch in sorted({min(pitches) * lowest, max(pitches) * highest})]
    return out


def make_renderers(ctx: RenderContext, source: Source) -> list:
    """Renderers for one source (several voices for one-shots that need per-trigger references)."""
    p, played, auto = source.params, takes(source.params), emission.automation(ctx.scene, source)
    dry = _dry(ctx, source, played, auto)
    if not source.spatial:
        return [BedRenderer(ctx, source, dry)]
    k = ctx.scene.settings["doppler_factor"] * p["doppler"]
    if p["mode"] != "once" or len(played) == 1 or not (p["sync_to_picture"] or k != 1.0):
        voices = [(p, dry, _spectra(played, auto), "")]
    else:
        voices = [({**p, "frame": take.frame}, dry.only(i), _spectra([take], auto), f"#{i}")
                  for i, take in enumerate(played)]
    out = []
    for path in ctx.geometry.paths(source.track, k):
        shared: dict = {}
        out += [SpatialRenderer(ctx, source, params, path, signals.Reversed(dry) if path.backwards else dry, spectra,
                                voice, shared) for params, dry, spectra, voice in voices]
    return out + _booms(ctx, source)


def _booms(ctx: RenderContext, source: Source) -> list[SpatialRenderer]:
    """The booms of a source with ``boom_length_m``: one-shots without Doppler, air absorption (their rise time
    contains it) and direction, whose level follows its own law of the distance (``boom.Boom.gain``)."""
    p, grid, rate, out = source.params, ctx.grid, ctx.emission_rate, []
    if p["boom_length_m"] is None:
        return out
    alone = {**p, "mode": "once", "doppler": 0.0, "sync_to_picture": True, "air_absorption": 0.0, "fade_in": 0.0,
             "cone_inner_deg": 360.0, "cone_outer_deg": 360.0}
    for i, cone in enumerate(ctx.geometry.cones(source.track)):
        wave = boom.Boom.of(cone, p["boom_length_m"], ctx.geometry.c, p["boom_gap_s"])
        if not grid.times[0] - wave.after_s < cone.received_s < grid.times[-1] + wave.duration_s:
            continue
        at = int(math.floor(cone.received_s * rate))
        x, middle = wave.samples(rate, ctx.rate, late=cone.received_s * rate - at, seed=signals.seed_for(f"{source.id}~{i}"))
        usual = filters.distance_gain(cone.distance_m, p["distance_model"], p["ref_distance"], p["max_distance"], p["rolloff"])
        level = wave.gain(p["ref_distance"]) * float(filters.db_to_gain(p["boom_db"]) / np.maximum(usual, 1e-6))
        params = {**alone, "frame": ctx.scene.frame_start + cone.received_s * ctx.scene.fps}
        clip = signals.clip(x, params, rate, ctx.interp.prefilter() if ctx.interp.prefilter else None)
        dry = signals.DryGenerator([clip], params, rate, starts=[at - middle], end=None, source_id=source.id, gains=[level])
        path = ctx.geometry.from_cone(source.track, cone, cone.received_s + wave.after_s)
        r = SpatialRenderer(ctx, source, params, path, dry, [(np.array([BOOM_HZ]), np.ones(1))], f"~{i}")
        r.info = {**dict.fromkeys(("distance", "rate", "delay", "motion"), np.zeros(0)), "clamped": 0, "ahead": 0.0,
                  "before_bake": 0.0, "jumps": 0, "track": None}  # the report has its own entry for a cone
        out.append(r)
    return out
