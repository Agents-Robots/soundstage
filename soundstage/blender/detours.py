"""The ways around an obstacle: how much longer than the straight line they are (FR-47).

Where the direct path from the listener to a source is closed, sound still comes over the obstacle and
around its sides. ``detours`` finds these ways by rays in the half-planes through the line of sight, one up,
one to each side and, where the line is so steep that up and down are both sideways, one down. In each it
spreads a fan of rays from the listener and one from the source, takes the flattest two that meet before
they hit anything, and narrows both down to the edges beside them: the rubber band around the obstacle, for
one edge or two. The engine turns the detour into an attenuation (engine/barrier.py).

What it does not see: edges that stick out of the band between the two it has found, and gaps narrower than
the step between two rays. Ways that bend back and forth or in two planes are not looked for.

Numpy only; the rays are those of ``occlusion.Occluders``.
"""

from __future__ import annotations

import numpy as np

WAYS = ("over", "left", "right", "under")
"""The columns of the scene file's ``src_detour``."""
SLOPES = 0.05 * 1.35 ** np.arange(24)
"""Tangents of the angles between the line of sight and the rays that look for a free way."""
HALVINGS = 5
"""Steps that narrow the edge down between the last closed and the first free ray (to 1 % of its slope, or 0.002)."""
REACH = 5.0
"""Rays go sideways as far as this times the distance (at least ``REACH_M``): longer ways bring nothing."""
REACH_M = 20.0
STEEP = 0.87
"""Vertical part of the line of sight (sine of 60 degrees) from which on the way under is looked for."""
LEAST_M = 1e-4
"""Every way around a closed path counts as at least this much longer (0 stands for an open one)."""


def detours(occluders, listener: np.ndarray, sources: np.ndarray, scale: float) -> np.ndarray:
    """Metres (S, 4) by which the ways around the obstacles between ``listener`` (3,) and ``sources`` (S, 3)
    (scene units) are longer than the straight line, infinite where there is none. For sources whose direct
    path is closed."""
    out = np.full((len(sources), len(WAYS)), np.inf)
    line = sources - listener
    dist = np.linalg.norm(line, axis=1)
    line /= np.maximum(dist, 1e-9)[:, None]
    up = np.where(np.abs(line[:, 2:]) > 0.999, [[0.0, 1.0, 0.0]], [[0.0, 0.0, 1.0]])
    right = np.cross(line, up)
    right /= np.linalg.norm(right, axis=1, keepdims=True)
    over = np.cross(right, line)
    wanted = np.repeat([[True, True, True, False]], len(sources), axis=0)
    wanted[:, 3] = np.abs(line[:, 2]) > STEEP
    row, way = np.nonzero(wanted & (dist > 1e-6)[:, None])
    if not len(row):
        return out
    out_of_line = np.stack([over, -right, right, -over], axis=1)[row, way]
    ends = np.stack([np.repeat(listener[None], len(row), axis=0), sources[row]])
    reach, known = np.maximum(REACH * dist, REACH_M / scale)[row], {}

    def cast(end: int | np.ndarray, rows: np.ndarray, slope: np.ndarray) -> np.ndarray:
        return _hits(occluders, ends[end, rows], ends[1 - end, rows], out_of_line[rows], slope, reach[rows],
                     listener, sources[row[rows]], known)

    fans = _fan(lambda rows, slope: cast(*np.divmod(rows, len(row)), slope), 2 * len(row)).reshape(2, len(row), -1)
    rows, closed, free, at = _shortest(*fans, dist[row], reach)
    for _ in range(HALVINGS if len(rows) else 0):
        for end in (0, 1):
            middle = (closed[end] + free[end]) / 2
            hit = cast(end, rows, middle)
            blocked = hit < _meeting(dist[row[rows]], middle, free[1 - end])
            closed[end] = np.where(blocked, middle, closed[end])
            at[end] = np.where(blocked, hit, at[end])
            free[end] = np.where(blocked, free[end], middle)
    slope, back = (closed + free) / 2
    longer = _band(dist[row[rows]], slope, at[0], back, at[1]) - dist[row[rows]]
    out[row[rows], way[rows]] = np.maximum(longer * scale, LEAST_M)
    return out


def fill_nearest(ways: np.ndarray, hiding: np.ndarray | None = None) -> np.ndarray:
    """Detours (M, S, ways) with skipped samples (NaN) taken from each source's nearest computed sample, as
    infinite ones cannot be interpolated; a source never computed is in sight (0). With ``hiding`` (M, S), which
    numbers the times a source is in hiding, only samples of such a time (not 0) are filled, from the same one."""
    out, idx = ways.copy(), np.arange(len(ways))
    for j in np.nonzero(np.isnan(ways[..., 0]).any(axis=0))[0]:
        at, place = idx, idx
        if hiding is not None:
            at = np.nonzero(hiding[:, j])[0]
            place = at + hiding[at, j] * len(ways)  # another time is farther away than any sample of the same one
        done = ~np.isnan(ways[at, j, 0])
        if done.any():
            out[at, j] = ways[at[done][np.abs(place[:, None] - place[done]).argmin(axis=1)], j]
        elif hiding is None:
            out[:, j] = 0.0
    return out


def _hits(occluders, a: np.ndarray, b: np.ndarray, out_of_line: np.ndarray, slope: np.ndarray, reach: np.ndarray,
          listener: np.ndarray, sources: np.ndarray, known: dict) -> np.ndarray:
    """How far along the line from ``a`` to ``b`` the rays that leave it with ``slope`` hit an obstacle;
    infinite for those that are free."""
    line = b - a
    ray = line + out_of_line * (slope * np.linalg.norm(line, axis=1))[:, None]
    aside = slope * np.linalg.norm(line, axis=1)
    ray *= np.minimum(1.0, reach / np.maximum(aside, 1e-9))[:, None]
    hit = occluders.hits(a, a + ray, listener, sources, around=True, known=known)
    return hit / np.sqrt(1.0 + slope ** 2)


def _fan(cast, n: int) -> np.ndarray:
    """How far along the line the rays of a fan hit an obstacle, per row and slope (0 and ``SLOPES``): infinite for
    the first free one and all beyond it. ``cast(rows, slopes)`` returns the distances."""
    out = np.full((n, 1 + len(SLOPES)), np.inf)
    rows = np.arange(n)
    for k, slope in enumerate((0.0, *SLOPES)):
        out[rows, k] = cast(rows, np.full(len(rows), slope))
        rows = rows[np.isfinite(out[rows, k])]
        if not len(rows):
            break
    return out


def _shortest(there: np.ndarray, back: np.ndarray, dist: np.ndarray, reach: np.ndarray):
    """The rays from the two ends (``there`` and ``back`` from ``_fan``) that meet before either hits an obstacle, on
    the shortest way: the rows that have such a pair, and for both ends (2, rows) the slopes of the last closed and of
    the free ray, and where along the line the closed one hits."""
    slopes = np.array([0.0, *SLOPES])
    a, b, d = slopes[1:, None], slopes[None, 1:], dist[:, None, None]
    x = d * b / (a + b)
    meet = (x <= there[:, 1:, None]) & (d - x <= back[:, None, 1:]) & (x * a <= reach[:, None, None])
    length = np.where(meet, x * np.hypot(1.0, a) + (d - x) * np.hypot(1.0, b), np.inf).reshape(len(dist), -1)
    best = length.argmin(axis=1)
    rows = np.nonzero(np.isfinite(length[np.arange(len(dist)), best]))[0]
    pair = np.stack(np.divmod(best[rows], len(SLOPES)))
    return rows, slopes[pair], slopes[pair + 1], np.stack([there[rows, pair[0]], back[rows, pair[1]]])


def _meeting(dist: np.ndarray, slope: np.ndarray, other: np.ndarray) -> np.ndarray:
    """How far along the line a ray with ``slope`` meets the one that comes from the other end with ``other``."""
    return dist * other / (slope + other)


def _band(dist: np.ndarray, slope: np.ndarray, at: np.ndarray, back: np.ndarray, back_at: np.ndarray) -> np.ndarray:
    """Length of the way from the listener over the edge ``at`` along the line and the one ``back_at`` from the
    source, on the rays with ``slope`` and ``back``. It cuts the corner where the rays meet, or goes through it
    where the two are the same edge."""
    x = _meeting(dist, slope, back)
    one = x * np.hypot(1.0, slope) + (dist - x) * np.hypot(1.0, back)
    two = (at * np.hypot(1.0, slope) + np.hypot(dist - at - back_at, back_at * back - at * slope)
           + back_at * np.hypot(1.0, back))
    return np.where(at + back_at < dist, np.minimum(one, two), one)
