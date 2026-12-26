"""Sources faster than sound: which of their sounds reach the listener at one time, and in which order.

What a source emits at ``e`` is received at ``R(e) = e + |s(e) - p(R)| / c``. While it approaches more slowly
than sound, ``R`` rises with ``e`` and every reception time has one emission. A source that approaches faster
overtakes its own sound: ``R`` falls, and its approach is heard backwards, last sounds first. ``R`` turns from
falling to rising where the Mach cone passes the listener: nothing is heard before that, and two emissions
together after it, the approach in reverse and the flight away.

- ``arrivals``: the stretches of emission time in which ``R`` only rises or only falls (``Branch``), from ``R``
  on a fine grid and its turning points, and those of these at which a Mach cone passes (``Cone``).
- ``runs``: the branches on the control grid; ``emissions`` inverts ``R`` in one of them.
- ``packed``: runs in as few signal paths (``Lane``) as their overlaps allow; ``latest``: in one path, with only
  the sound emitted last at any time.

Everything holds for one position track of the source and one of the listener (``geometry.Track``), whose own
speed stays below ``LISTENER_MACH_MAX``; for the parts of a shot with a faster camera there are no branches.

Spec: docs/spec/signal-model.md#sources-faster-than-sound; model: research/models/supersonic.md, E30, ADR 0022.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

EMISSION_STEP_S = 1e-3
"""Spacing of the emission times at which the reception time is computed; turning points are refined."""
LISTENER_MACH_MAX = 0.9
"""Up to this speed of the listener every emission has one reception time that can be computed."""
LEAD_S = 60.0
"""How far before the baked range a source that comes in faster than sound is followed back."""
SONIC = 1e-4
"""Slopes of the reception time this close to 0 belong to the branch before them: at exactly the speed of
sound the sign is rounding noise."""
SMOOTH = 0.05
"""Largest step of the slope at a turning point that still is a cone passing: more is a source that stops
or turns within one baked sample."""
RECEPTION_STEPS, SOLVE_STEPS, HALVINGS = 30, 60, 50
TOLERANCE_S = 1e-10


@dataclass(frozen=True)
class Branch:
    """Emission times of one piece of the source's track over which the reception time rises or falls."""

    backwards: bool  # it falls: what was emitted last is heard first
    piece: int  # of the source's track
    segment: int  # of the listener's track
    emitted: np.ndarray  # ascending
    received: np.ndarray  # monotonic


@dataclass(frozen=True)
class Cone:
    """The Mach cone of a source passing the listener."""

    received_s: float  # when it is heard
    emitted_s: float  # when the source was where the cone comes from
    mach: float  # of the source there
    distance_m: float  # from there to the listener
    place: np.ndarray  # (3,)
    piece: int  # of the source's track
    segment: int  # of the listener's track

    @property
    def beside_m(self) -> float:
        """Distance at which the source passes, if it flies straight on."""
        return self.distance_m * math.sqrt(max(self.mach ** 2 - 1.0, 0.0)) / self.mach


@dataclass(frozen=True)
class Arrivals:
    """What a listener receives of a source."""

    branches: list[Branch]
    cones: list[Cone]
    skipped: list[int]  # pieces of the listener's track in which it is too fast for branches


@dataclass(frozen=True)
class Run:
    """One branch at consecutive control points."""

    backwards: bool
    at: np.ndarray  # control indices
    emitted: np.ndarray  # emission time at each of them
    piece: int  # of the source's track


@dataclass(frozen=True)
class Lane:
    """Branches that follow each other on the control grid, as one signal path."""

    backwards: bool
    heard: np.ndarray  # control points at which one of the branches is received
    emitted: np.ndarray  # emission time; elsewhere that of the control point ``held``
    piece: np.ndarray
    held: np.ndarray  # control index whose values hold (its own where something is heard)
    jumps: np.ndarray  # control indices where a branch or a silence starts


def _towards(rel: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Lengths and unit vectors of (n, 3)."""
    size = np.maximum(np.linalg.norm(rel, axis=1), 1e-12)
    return size, rel / size[:, None]


def received(s: np.ndarray, e: np.ndarray, ears, segment: int, c: float) -> np.ndarray:
    """When the listener, on piece ``segment`` of the track ``ears``, receives what is emitted at ``e`` from
    ``s`` (n, 3): Newton steps on ``r - e - |s - p(r)| / c``, whose slope is between 1 -+ the Mach number."""
    piece = np.full(len(e), segment)
    r = e + _towards(s - ears(e, piece))[0] / c
    for _ in range(RECEPTION_STEPS):
        dist, u = _towards(s - ears(r, piece))
        slope = 1.0 + np.einsum("ni,ni->n", u, ears(r, piece, nu=1)) / c
        step = (r - e - dist / c) / np.maximum(slope, 1.0 - LISTENER_MACH_MAX)
        r = r - step
        if np.abs(step).max(initial=0.0) < TOLERANCE_S:
            break
    return r


def _slope(pos, piece: int, e: np.ndarray, ears, segment: int, c: float) -> tuple[np.ndarray, np.ndarray]:
    """Reception times of emissions at ``e``, and a number with the sign of their slope: 1 less the Mach
    number towards the listener."""
    pieces = np.full(len(e), piece)
    s = pos(e, pieces)
    r = received(s, e, ears, segment, c)
    _, u = _towards(s - ears(r, np.full(len(e), segment)))
    return r, 1.0 + np.einsum("ni,ni->n", u, pos(e, pieces, nu=1)) / c


def arrivals(pos, ears, c: float, first_s: float, last_s: float) -> Arrivals:
    """What the listener track ``ears`` receives of the source track ``pos`` between ``first_s`` and ``last_s``."""
    out, passing, skipped = [], [], []
    for segment in range(len(ears.pieces)):
        t0, t1 = max(ears.bounds[segment], first_s), min(ears.bounds[segment + 1], last_s)
        if t0 >= t1:
            continue
        if _too_fast(ears, segment, c):
            skipped.append(segment)
            continue
        for piece in range(len(pos.pieces)):
            e = _emission_times(pos, piece, ears, segment, c, t0, t1)
            if len(e) < 2:
                continue
            found, cones_here = _pair(pos, piece, e, ears, segment, c)
            out += [b for b in found if max(b.received[0], b.received[-1]) >= t0 and min(b.received[0], b.received[-1]) < t1]
            passing += [cone for cone in cones_here if t0 <= cone.received_s < t1]
    return Arrivals(out, passing, skipped)


def _too_fast(ears, segment: int, c: float) -> bool:
    """Whether the listener moves too fast in this piece of its track for ``received``."""
    a, b, _ = ears.pieces[segment]
    t = np.linspace(a, b, max(int((b - a) / 0.01), 2))
    return b > a and np.linalg.norm(ears(t, np.full(len(t), segment), nu=1), axis=1).max() > LISTENER_MACH_MAX * c


def _emission_times(pos, piece: int, ears, segment: int, c: float, t0: float, t1: float) -> np.ndarray:
    """Grid of emission times in a piece of the source's track that can be received between ``t0`` and ``t1``."""
    a, b, _ = pos.pieces[piece]
    first = a
    if piece == 0:  # held before the baked range, or followed back
        first = a - LEAD_S if pos.lead is not None else -np.inf
    last = pos.bounds[piece + 1]
    if np.isfinite(last) and np.linalg.norm(pos(np.array([b]), np.array([piece]), nu=1)) > c:
        last = b  # it teleports away in flight: no stop in the last step
    if pos.lead is None:
        near, far = ears.pieces[segment][:2]
        heard = ears(np.linspace(near, far, 200), np.full(200, segment))
        places = pos(np.linspace(a, b, max(int((b - a) / 0.01), 2)), np.full(max(int((b - a) / 0.01), 2), piece))
        centre = heard.mean(axis=0)
        farthest = np.linalg.norm(places - centre, axis=1).max() + np.linalg.norm(heard - centre, axis=1).max()
        first = max(first, t0 - 1.1 * farthest / c - 1.0)
    last = min(last, t1)
    if first >= last:
        return np.zeros(0)
    return np.append(np.arange(first, last - 0.5 * EMISSION_STEP_S, EMISSION_STEP_S), last)


def _pair(pos, piece: int, e: np.ndarray, ears, segment: int, c: float) -> tuple[list[Branch], list[Cone]]:
    """Branches and cones of one piece of the source's track for one of the listener's."""
    r, slope = _slope(pos, piece, e, ears, segment, c)
    sign = np.where(np.abs(slope) < SONIC, 0, np.sign(slope)).astype(np.int64)
    known = np.maximum.accumulate(np.where(sign != 0, np.arange(len(sign)), 0))  # where it is 0: as before
    falls = sign[known] < 0
    turns = np.nonzero(np.diff(falls))[0]  # between grid points i and i + 1
    lo, hi = e[turns], e[turns + 1]
    for _ in range(HALVINGS if len(turns) else 0):
        middle = 0.5 * (lo + hi)
        after = (_slope(pos, piece, middle, ears, segment, c)[1] < 0) == falls[turns + 1]
        lo, hi = np.where(after, lo, middle), np.where(after, middle, hi)
    at = 0.5 * (lo + hi)
    r_at = _slope(pos, piece, at, ears, segment, c)[0] if len(turns) else at
    edges = [0, *(turns + 1), len(e)]
    out = []
    for i, (a, b) in enumerate(zip(edges[:-1], edges[1:])):
        times, arrivals = e[a:b], r[a:b]
        if i > 0:
            times, arrivals = np.append(at[i - 1], times), np.append(r_at[i - 1], arrivals)
        if i < len(turns):
            times, arrivals = np.append(times, at[i]), np.append(arrivals, r_at[i])
        if len(times) < 2:
            continue
        backwards = bool(falls[a])
        arrivals = (np.minimum if backwards else np.maximum).accumulate(arrivals)
        out.append(Branch(backwards, piece, segment, times, arrivals))
    return out, _cones(pos, piece, ears, segment, c, lo, hi, falls[turns])


def _cones(pos, piece: int, ears, segment: int, c: float, lo: np.ndarray, hi: np.ndarray, falls: np.ndarray) -> list[Cone]:
    """The cones among the turning points between emission times ``lo`` and ``hi``, where ``R`` falls before."""
    out = []
    for a, b in zip(lo[falls], hi[falls]):
        e = np.array([a, b])
        r, slope = _slope(pos, piece, e, ears, segment, c)
        if abs(slope[1] - slope[0]) > SMOOTH:
            continue
        pieces = np.full(2, piece)
        place = pos(e, pieces)[1]
        out.append(Cone(received_s=float(r[1]), emitted_s=float(b),
                        mach=float(np.linalg.norm(pos(e, pieces, nu=1)[1])) / c,
                        distance_m=float(r[1] - b) * c, place=place, piece=piece, segment=segment))
    return out


def emissions(branch: Branch, t: np.ndarray, p: np.ndarray, pos, c: float) -> np.ndarray:
    """When the sounds of a branch that the listener receives at times ``t`` at ``p`` (n, 3) were emitted:
    Newton steps on ``e + |s(e) - p| / c - t``, halving the interval of the grid where one leaves it."""
    sign = -1.0 if branch.backwards else 1.0
    rising = sign * branch.received
    i = np.clip(np.searchsorted(rising, sign * t, side="right") - 1, 0, len(rising) - 2)
    lo, hi = branch.emitted[i], branch.emitted[i + 1]
    share = (sign * t - rising[i]) / np.maximum(rising[i + 1] - rising[i], 1e-15)
    e = lo + (hi - lo) * np.clip(share, 0.0, 1.0)
    piece = np.full(len(t), branch.piece)
    for _ in range(SOLVE_STEPS):
        dist, u = _towards(pos(e, piece) - p)
        late = e + dist / c - t
        if np.abs(late).max(initial=0.0) < TOLERANCE_S:
            break
        beyond = sign * late > 0
        lo, hi = np.where(beyond, lo, e), np.where(beyond, e, hi)
        slope = 1.0 + np.einsum("ni,ni->n", u, pos(e, piece, nu=1)) / c
        step = e - late / np.where(np.abs(slope) < 1e-12, 1e-12, slope)
        e = np.where((step > lo) & (step < hi), step, 0.5 * (lo + hi))
    return e


def runs(found: list[Branch], t: np.ndarray, p: np.ndarray, segment: np.ndarray, pos, c: float) -> list[Run]:
    """The branches at reception times ``t`` (ascending) of a listener at ``p`` (n, 3) in ``segment`` (n,) of
    its track."""
    out = []
    for b in found:
        low, high = min(b.received[0], b.received[-1]), max(b.received[0], b.received[-1])
        at = np.nonzero((segment == b.segment) & (t >= low) & (t < high))[0]
        if len(at):
            out.append(Run(b.backwards, at, emissions(b, t[at], p[at], pos, c), b.piece))
    return out


def split(at: np.ndarray, emitted: np.ndarray, piece: np.ndarray, segment: np.ndarray) -> list[Run]:
    """Forward runs from the emission times of single solutions at the control indices ``at``: a new one after a
    gap and where the piece of either track changes."""
    if not len(at):
        return []
    edges = np.nonzero((np.diff(at) != 1) | (np.diff(piece) != 0) | (np.diff(segment) != 0))[0] + 1
    return [Run(False, at[a:b], emitted[a:b], int(piece[a])) for a, b in zip([0, *edges], [*edges, len(at)])]


def packed(given: list[Run], t: np.ndarray) -> list[Lane]:
    """Runs at the control points of the reception times ``t`` in lanes: each goes into the first lane of its
    direction that is free by then. One lane at least, silent if nothing is received."""
    rows: list[list[Run]] = []
    for run in sorted(given, key=lambda run: (run.backwards, run.at[0], run.emitted[0])):
        free = next((row for row in rows if row[-1].backwards == run.backwards and row[-1].at[-1] < run.at[0]), None)
        if free is None:
            rows.append([run])
        else:
            free.append(run)
    return [_lane(row, t) for row in rows or [[]]]


def latest(given: list[Run], t: np.ndarray) -> Lane:
    """The one sound of several heard together that was emitted last, of those that are not heard backwards."""
    return _lane(sorted((run for run in given if not run.backwards), key=lambda run: run.emitted[0]), t)


def _lane(row: list[Run], t: np.ndarray) -> Lane:
    """Where runs overlap, the later one of the row counts."""
    n = len(t)
    if not row:
        return Lane(False, np.zeros(n, dtype=bool), t.copy(), np.zeros(n, dtype=np.int64), np.arange(n),
                    np.zeros(0, dtype=np.int64))
    label, emitted, piece = np.full(n, -1), np.zeros(n), np.zeros(n, dtype=np.int64)
    for k, run in enumerate(row):
        label[run.at], emitted[run.at], piece[run.at] = k, run.emitted, run.piece
    heard = label >= 0
    before = np.maximum.accumulate(np.where(heard, np.arange(n), -1))
    held = np.where(before >= 0, before, np.argmax(heard))  # silences hold what was before them, the first what comes
    return Lane(row[0].backwards, heard, emitted[held], piece[held], held, np.nonzero(np.diff(label))[0] + 1)
