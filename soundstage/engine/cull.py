"""Culling (FR-68): which sources and voices a render skips, chunk by chunk, within ``cull_db``.

Two stages, both with the energy-budget rule of ``soundstage.levels.skip_mask`` per group:

Decisions are made on blocks of ``BLOCK_S`` (the momentary-loudness window), so the budget holds
there and not only on average over a 4 s chunk; a voice skips a chunk when every block allows it.

1. ``before_setup``: an upper bound per source and block from the baked positions alone: the
   straight-line distance at every baked sample, mapped to its reception time by the travel time,
   the distance law, the level change of a moving source, the most a ground can add, gain (animated or
   not), send and the sample's highest 10 ms mean square. Cone, occlusion, pan and filters can only
   lower it. Sources whose bounds stay ``BOUND_MARGIN_DB`` below the budget in every block are not set
   up at all, which saves their setup time and memory. The totals that the budget refers to count what
   obstacles leave of each source.
2. ``plan``: for the voices that were set up, the estimate from the renderers (gains on the control
   grid, the share of the sample's spectrum the filters pass, the dry signal's energy: ``power``),
   summed per block; True where a voice renders.

Spec: docs/spec/signal-model.md#culling; model and measurements: research/models/culling.md, E16.
"""

from __future__ import annotations

import numpy as np

from soundstage.engine import barrier, emission
from soundstage.engine.control import ControlGrid
from soundstage.engine.geometry import motion, speeds, teleport_speed, teleports
from soundstage.engine.panning import panner_for
from soundstage.engine.reverb import SendLaw
from soundstage.engine.scene import Scene, Source
from soundstage.levels import BOUND_MARGIN_DB, NEAR_SONIC, distance_gain, motion_gains, motion_strength, skip_mask

BLOCK_S = 0.4
"""Length of the blocks the culling rule is applied to (EBU R 128 momentary-loudness window)."""
GROUND_POWER = 9.0
"""Most that a reflection from the ground raises the power of the direct sound (a factor): (1 + 2)^2. Its
coefficient passes 1 for low sounds that graze soft ground, the surface wave, and reaches 1.94 (E26)."""


def _emitted(src: Source, scene: Scene, t: np.ndarray, slack: float) -> tuple[np.ndarray, np.ndarray]:
    """Mean square of what the source plays at emission times ``t`` (s), without its ``gain_db``: that of the
    files, and their highest in 10 ms, from ``slack`` seconds before each take to ``slack`` after it."""
    mean, peak = np.zeros(len(t)), np.zeros(len(t))
    for take in emission.sounding(scene, src):
        on = (t >= take.start - slack) & (t <= take.end + slack)
        mean += take.mean * on
        peak += take.peak * on
    auto = emission.automation(scene, src)
    if auto is not None:
        g2 = auto.gain_at(t) ** 2
        mean, peak = mean * g2, peak * g2
    return mean, peak


def _per_chunk(r: np.ndarray, value: np.ndarray, edges_s: np.ndarray, reduce: str) -> np.ndarray:
    """Max or mean of ``value`` over the samples whose reception time ``r`` falls in each block;
    blocks without samples take the nearest block's value."""
    n = len(edges_s) - 1
    idx = np.searchsorted(edges_s, r, side="right") - 1
    ok = (idx >= 0) & (idx < n)
    out = np.zeros(n)
    count = np.zeros(n)
    if reduce == "max":
        np.maximum.at(out, idx[ok], value[ok])
    else:
        np.add.at(out, idx[ok], value[ok])
    np.add.at(count, idx[ok], 1)
    if reduce == "mean":
        out = np.divide(out, count, out=np.zeros(n), where=count > 0)
    have = np.nonzero(count > 0)[0]
    if len(have) == 0:
        whole = (value.max() if reduce == "max" else value.mean()) if len(value) else 0.0
        return np.full(n, whole)
    if len(have) < n:
        k = np.arange(n)
        j = np.searchsorted(have, k)
        left, right = have[np.clip(j - 1, 0, len(have) - 1)], have[np.clip(j, 0, len(have) - 1)]
        out = np.where(count > 0, out, out[np.where(k - left <= right - k, left, right)])
    return out


def _mach(t: np.ndarray, pos: np.ndarray, rel: np.ndarray, d: np.ndarray, c: float,
          max_speed: float) -> tuple[np.ndarray, np.ndarray]:
    """Mach numbers of a source at its baked samples, towards the listener and in any direction: the
    larger of the two intervals beside each sample (teleports left out)."""
    if len(t) < 2:
        return np.zeros(len(t)), np.zeros(len(t))
    v = np.diff(pos, axis=0) / np.diff(t)[:, None]
    v[teleports(speeds(t, pos), max_speed, c)] = 0.0
    sides = np.stack([np.concatenate([v[:1], v]), np.concatenate([v, v[-1:]])]) / c
    toward = -np.einsum("sni,ni->sn", sides, rel) / np.maximum(d, 1e-12)
    return toward.max(axis=0), np.linalg.norm(sides, axis=2).max(axis=0)


def _past_obstacles(scene: Scene, src: Source, t: np.ndarray) -> np.ndarray | float:
    """What the obstacles leave of the source's power at reception times ``t`` (s), at 500 Hz. 1 for a scene
    file without the ways around them, whose occlusion takes 12 dB: less than ``BOUND_MARGIN_DB``."""
    if scene.src_detour is None or not len(scene.vis_frames):
        return 1.0
    s = scene.settings
    passed = barrier.gains(scene.src_visibility[:, src.track], scene.src_detour[:, src.track], scene.visibility_bands,
                           s["occlusion_gain_db"], s["occlusion_cutoff_hz"], float(s["speed_of_sound"]),
                           barrier.ANCHORS_HZ[1:2])
    return np.interp(t, scene.seconds(scene.vis_frames), passed[:, 0] ** 2)


def estimates(scene: Scene, sources: list[Source], spans: list[tuple[int, int, int]],
              send: SendLaw | None) -> tuple[np.ndarray, np.ndarray]:
    """Upper bound and estimate of each source's energy per decision block, (sources, blocks) each,
    from the baked positions alone (no setup): the straight-line distance mapped to its reception
    time, distance law, motion, gain, send (``send``: its distance law, None without a reverb), and the
    sample's highest 10 ms (bound) or mean (estimate) mean square, while the source sounds. Cone,
    occlusion, pan and filters can only lower them. Occlusion is in the estimate alone, as a shadow can be
    deeper than ``BOUND_MARGIN_DB``. The ground is in the bound alone: what it does to the mean depends on
    the sound, and soft ground takes power away."""
    s, rate = scene.settings, scene.sample_rate
    t = np.asarray(scene.seconds(scene.frames), dtype=np.float64)
    lpos = scene.listener_matrix[:, :3, 3]
    c = float(s["speed_of_sound"])
    max_speed = teleport_speed(s)
    slack = float(np.median(np.diff(t))) if len(t) > 1 else 0.0
    edges_s = np.array([a for a, _, _ in spans] + [spans[-1][1]], dtype=np.float64) / rate
    lengths = np.diff(edges_s)
    rear = max(1.0, 10.0 ** (s["rear_gain_db"] / 10.0)) if panner_for(s).rear_cue else 1.0
    bound = np.zeros((len(sources), len(spans)))
    estimate = np.zeros((len(sources), len(spans)))
    for i, src in enumerate(sources):
        p = src.params
        mean, peak = _emitted(src, scene, t, slack)
        g2 = 10.0 ** (p["gain_db"] / 10.0)
        if not src.spatial:  # reception time = emission time; counts towards its group's total
            estimate[i] = g2 * _per_chunk(t, mean, edges_s, "mean") * lengths
            continue
        rel = scene.src_pos[:, src.track] - lpos
        d = np.linalg.norm(rel, axis=1)
        moving, moving_send = motion_gains(*_mach(t, scene.src_pos[:, src.track], rel, d, c, max_speed),
                                           motion_strength(s, p))
        pw = g2 * rear * (moving * distance_gain(d, p["distance_model"], p["ref_distance"], p["max_distance"],
                                                 p["rolloff"])) ** 2
        grounded = scene.src_ground is not None and np.isfinite(scene.src_ground[:, src.track, 0]).any()
        most = pw * GROUND_POWER if grounded else pw
        r = t + d / c
        left = _past_obstacles(scene, src, r)
        pw = pw * left
        if send is not None:
            send_db = (p["reverb_send_db"] or 0.0) + s["reverb_send_db"]
            sent = 10.0 ** ((p["gain_db"] + send_db) / 10.0) * (moving_send * distance_gain(
                d, p["distance_model"], p["ref_distance"], p["max_distance"], send.room_rolloff)
                * send.gain(d, send.reference(p))) ** 2
            pw, most = pw + (sent * left if p["occlusion_mode"] == "occlusion" else sent), most + sent
        bound[i] = _per_chunk(r, most * peak, edges_s, "max") * lengths
        estimate[i] = _per_chunk(r, pw * mean, edges_s, "mean") * lengths
    return bound, estimate


def before_setup(scene: Scene, sources: list[Source], spans: list[tuple[int, int, int]], budget_db: float,
                 send: SendLaw | None, levels: tuple[np.ndarray, np.ndarray] | None = None) -> np.ndarray:
    """Sources (bool, one per source) whose upper bound stays ``BOUND_MARGIN_DB`` below the budget
    in every decision block: they are skipped before setup. Beds are never skipped, and neither are sources
    about as fast as sound, whose reception times the bound does not know. ``levels``: the result of
    ``estimates`` when already computed."""
    bound, estimate = levels if levels is not None else estimates(scene, sources, spans, send)
    mach = motion(scene)[1]
    known = np.array([src.spatial and mach[src.track] < NEAR_SONIC for src in sources], dtype=bool)
    skip = skip_mask(bound, [src.group for src in sources], budget_db - BOUND_MARGIN_DB, cullable=known,
                     totals=estimate)
    return skip.all(axis=1) & known


def blocks(chunks: list[tuple[int, int]], length: int) -> list[tuple[int, int, int]]:
    """Decision blocks (start, end, chunk index) of at most ``length`` samples within each chunk."""
    out = []
    for ci, (c0, c1) in enumerate(chunks):
        edges = list(range(c0, c1, max(1, length))) + [c1]
        out += [(a, b, ci) for a, b in zip(edges[:-1], edges[1:])]
    return out


def block_energy(power: list[np.ndarray], grid: ControlGrid, spans: list[tuple[int, int, int]]) -> np.ndarray:
    """Energy (voices, blocks) from per-control-point power on ``grid``."""
    samples = grid.samples
    lo = np.searchsorted(samples, [a for a, _, _ in spans])
    hi = np.searchsorted(samples, [b for _, b, _ in spans])
    out = np.zeros((len(power), len(spans)))
    for v, pw in enumerate(power):
        cum = np.concatenate([[0.0], np.cumsum(pw)])
        out[v] = (cum[hi] - cum[lo]) * grid.step
    return out


def per_chunk(skip: np.ndarray, spans: list[tuple[int, int, int]], n_chunks: int) -> np.ndarray:
    """(entries, chunks): skipped in a chunk only where skipped in every block of it."""
    chunk_of = np.array([ci for _, _, ci in spans])
    return np.stack([skip[:, chunk_of == ci].all(axis=1) for ci in range(n_chunks)], axis=1)


def widened(power: np.ndarray) -> np.ndarray:
    """The largest power of each control point and its neighbours (ITD, interpolator support)."""
    if len(power) <= 2:
        return power
    return np.maximum(power, np.maximum(np.concatenate([power[1:], power[-1:]]), np.concatenate([power[:1], power[:-1]])))


def plan(power: list[np.ndarray], groups: list[str], spatial: list[bool], grid: ControlGrid,
         spans: list[tuple[int, int, int]], n_chunks: int, budget_db: float) -> np.ndarray:
    """Which voices render in which chunk, (voices, chunks) bool: a voice is skipped in a chunk when
    the rule allows it in every decision block of the chunk. What may be skipped is compared with
    the power widened by one control point (an upper bound), the group totals are summed from the
    power itself: widening raises fast-changing levels (close sources) most, so widened totals would
    make the ratio about 1 dB too favourable where close sources dominate a group (#33, E16)."""
    energy = block_energy([widened(p) for p in power], grid, spans)
    skip = skip_mask(energy, groups, budget_db, cullable=np.asarray(spatial, dtype=bool),
                     totals=block_energy(power, grid, spans))
    return ~per_chunk(skip, spans, n_chunks)
