"""When a body hits a surface, and how fast: from the gap between them, sample by sample.

An animation does not say when something lands. What it holds is a gap that closes and then stops
closing, in one of these ways:

- it reaches zero at speed and stays there, or opens again: a falling box, a bouncing ball. The body may not
  be on the surface at any sample: simulations are straight lines between frames, and the bounce lies
  between two of them. The time is where the approach, continued with the acceleration it had, meets the
  surface; the speed is the one it has there.
- it comes to rest gently, as keyframes do it by default: a foot, a hand on a table. The time is when
  nearly all of the way is done; the speed is the highest just before.

What stops short of the surface has not landed. ``of_body`` does this for a body with several parts, some of
which may rest on the surface while another comes down: a tree that falls, a box that tumbles. Numpy only,
so that the tests need no Blender.
Model and choices: research/models/contacts.md.
"""

from __future__ import annotations

import numpy as np

SETTLED = 0.2
"""An approach is over when its speed has fallen to this share of its highest."""
IMPACT_S = 0.1
"""The speed of a landing is the highest within this time before it: an animated foot brakes before it lands."""
FULL = 0.9
"""Up to where an approach goes on at this share of its speed, it is continued to the surface from there."""
STEADY = 1.5
"""An acceleration goes on up to the surface if it changed by no more than this factor from frame to frame."""
LIFTED = 0.1
"""Between two landings the gap has to open by at least this share of the second one's way."""
JUMP = 3.0
"""A step between two samples this many times faster than those around it is a jump, not a motion."""
LIFT = 0.03
"""A body leaves the surface when it rises by this share of its size: a wheel with corners does not hop."""
TOPPLE = 0.4
"""What comes down while the rest of the body stands is a landing of its own from this share of the body's height."""
TOGETHER_S = 0.05
"""Parts that land within this time land together."""


def landings(times: np.ndarray, gaps: np.ndarray, closing: np.ndarray, reach: float, least_speed: float,
             frame_s: float, lift: float = 0.0) -> tuple[np.ndarray, np.ndarray]:
    """Times (s) and speeds (m/s) of the landings.

    ``gaps`` (m) at ``times``, ``inf`` where there is no surface, ``closing[k]`` (m/s) the speed at which the
    gap closed between samples ``k - 1`` and ``k``. A gap of up to ``reach`` counts as touching; it has to open
    by ``lift`` before the next landing."""
    hits, speeds, n, k = [], [], len(times), 1
    closing = _without_jumps(times, closing, frame_s)
    # the widest gap since the last landing, and the gap that one left; what starts on the surface has landed
    opened, landed = -np.inf, float(gaps[0]) if gaps[0] <= reach else -np.inf
    known = np.where(np.isfinite(gaps), gaps, -np.inf)
    while k < n:
        opened = max(opened, known[k - 1])
        if closing[k] < least_speed:
            k += 1
            continue
        first, top = k, 0.0
        while k < n and closing[k] > SETTLED * (top := max(top, closing[k])):
            k += 1
        if k == n:
            break  # the shot ends before it does
        if gaps[first - 1] > 0.0 >= gaps[first:k].min():
            # it goes on into the surface, or over its edge and down to the next one: that is looked at from here on
            k = first + int(np.argmax(gaps[first:k] <= 0.0)) + 1
        end = k - 1  # the last sample of the approach
        opened = max(opened, float(known[first:k].max()))  # off an edge
        way = float(np.sum(closing[first:k] * np.diff(times[first - 1:k])))
        if opened - landed < max(LIFTED * way, lift):
            continue  # still settling from the landing before
        hit = _touch(times, gaps, closing, first, end, reach, frame_s)
        if hit is not None and hit[1] >= least_speed:
            hits.append(hit[0])
            speeds.append(hit[1])
        if hit is not None:
            opened, landed = -np.inf, float(gaps[end])
    return np.array(hits), np.array(speeds)


def of_body(times: np.ndarray, gaps: np.ndarray, closing: np.ndarray, tipped: np.ndarray, size: float, reach: float,
            least_speed: float, frame_s: float) -> tuple[np.ndarray, np.ndarray]:
    """Times and speeds of the landings of a body of ``size`` (m) with ``gaps`` and ``closing`` as (samples,
    parts), a gap being ``inf`` where a part has nothing under it. ``tipped`` says of the lowest point of each
    part how high it was, as a share of the body's height, since the body stands as it does (``Tipping``)."""
    rows, lowest = np.arange(len(times)), np.argmin(gaps, axis=1)
    gap = gaps[rows, lowest]
    found = list(zip(*landings(times, gap, closing[rows, lowest], reach, least_speed, frame_s, LIFT * size)))
    for part in np.nonzero(tipped.max(axis=0) >= TOPPLE)[0]:
        for at, speed in zip(*landings(times, gaps[:, part], closing[:, part], reach, least_speed, frame_s, LIFT * size)):
            k = max(int(np.searchsorted(times, at)), 1)
            if gap[k - 1] <= reach and tipped[k - 1:k + 1, part].max() >= TOPPLE:
                found.append((at, speed))
    hits: list[list[float]] = []
    for at, speed in sorted(found):
        if hits and at - hits[-1][0] <= TOGETHER_S:
            hits[-1][1] = max(hits[-1][1], speed)
        else:
            hits.append([at, speed])
    out = np.array(hits, dtype=np.float64).reshape(-1, 2)
    return out[:, 0], out[:, 1]


class Tipping:
    """How high the points of a body were since it stands on the point it stands on: next to nothing for those
    of a wheel that come down next, all of its height for the top of a tree that falls."""

    LEFT = 0.01  # a point has left the surface when it is higher than this share of the height

    def __init__(self):
        self.pivot, self.high = 0, np.zeros(0)

    def step(self, points: np.ndarray, normal: np.ndarray) -> np.ndarray:
        """For points (n, 3), the same ones at every step, over a surface with ``normal``: the shares (n)."""
        heights = points @ normal
        heights = heights - heights.min()
        share = heights / max(heights.max(), 0.1 * float(np.linalg.norm(np.ptp(points, axis=0))), 1e-9)
        if len(self.high) != len(points) or share[self.pivot] > self.LEFT:
            self.pivot, self.high = int(np.argmin(heights)), share
        high = np.maximum(self.high, share)
        self.high = np.where(share > self.LEFT, high, 0.0)  # what has come down starts anew
        return high


def _without_jumps(times: np.ndarray, closing: np.ndarray, frame_s: float) -> np.ndarray:
    """``closing`` with 0 where an object is put elsewhere from one sample to the next (keyframes without
    interpolation). Only steps between frames tell that from a motion, which lasts a frame at least."""
    if len(times) < 4 or np.median(np.diff(times)) > 0.6 * frame_s:
        return closing
    around = np.maximum(np.append(closing[1:], 0.0), np.concatenate([[0.0], closing[:-1]]))
    return np.where(closing > JUMP * np.maximum(around, 0.0), 0.0, closing)


def _touch(times: np.ndarray, gaps: np.ndarray, closing: np.ndarray, first: int, end: int, reach: float,
           frame_s: float) -> tuple[float, float] | None:
    """When and how fast the approach from sample ``first`` to ``end`` meets the surface; None if it stops
    short of it."""
    recent = min(first + int(np.searchsorted(times[first:end + 1], times[end] - IMPACT_S, side="right")), end)
    speed = float(closing[recent:end + 1].max())
    if gaps[end] > reach:
        # a bounce between two frames, unless it is too far for that or stays where it is
        later = gaps[end:np.searchsorted(times, times[end] + 2.01 * frame_s)]
        if gaps[end] > speed * frame_s or np.ptp(later) < 0.1 * gaps[end]:
            return None
    for k in dict.fromkeys((end - 1, end - _samples_per_frame(times, frame_s))):
        # it may have met the surface since then, and be on its way back already
        middle, faster = _acceleration(times, closing, k, frame_s)
        if faster > 0.0:
            speed_there = float(closing[k] + faster * (times[k] - middle))
            after = _fall(gaps[k], speed_there, faster)
            if 0.0 < after <= times[end] - times[k]:
                return float(times[k] + after), speed_there + faster * after
    full = recent + int(np.nonzero(closing[recent:end + 1] >= FULL * speed)[0][-1])
    middle, faster = _acceleration(times, closing, full, frame_s)
    if faster > 0.0:
        speed = float(closing[full] + faster * (times[full] - middle))
    if gaps[end] <= 0.0 < gaps[first - 1]:
        at = min(times[end], times[end - 1] + gaps[end - 1] / speed)
    elif gaps[full] <= speed * frame_s:
        at = times[full] + _fall(gaps[full], speed, faster)
    else:
        at = times[end]
    return float(at), float(speed + faster * max(at - times[full], times[full - 1] - times[full]))


def _samples_per_frame(times: np.ndarray, frame_s: float) -> int:
    return max(1, round(frame_s / float(np.median(np.diff(times)))))


def _fall(gap: float, speed: float, faster: float) -> float:
    """How long it takes over ``gap`` from ``speed`` on with the acceleration ``faster``."""
    gap = max(float(gap), 0.0)
    return 2.0 * gap / (speed + float(np.sqrt(speed * speed + 2.0 * faster * gap)))


def _acceleration(times: np.ndarray, closing: np.ndarray, k: int, frame_s: float) -> tuple[float, float]:
    """The time at which the approach had the speed ``closing[k]``, and its acceleration (m/s2) if that is steady
    over the last frames, as in a fall, or else 0. Within a frame of a simulation all speeds are the same:
    the mean of the frame, which is the speed in its middle."""
    step = _samples_per_frame(times, frame_s)
    if k - 2 * step < 1:
        return float(times[k]), 0.0
    last, before = closing[k] - closing[k - step], closing[k - step] - closing[k - 2 * step]
    if min(last, before) <= 0.0 or max(last, before) > STEADY * min(last, before):
        return float(times[k]), 0.0
    start = stop = k  # of the samples with this speed
    while start > k - step + 1 and abs(closing[start - 1] - closing[k]) < 0.1 * last / step:
        start -= 1
    while stop < min(k + step, len(times)) - 1 and abs(closing[stop + 1] - closing[k]) < 0.1 * last / step:
        stop += 1
    middle = times[start - 1] + frame_s / 2 if stop > start else (times[k] + times[k - 1]) / 2
    return float(middle), float(last / frame_s)
