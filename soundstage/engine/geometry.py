"""Trajectories and listener-relative geometry at control rate.

- Tracks: baked positions as cubic splines (scipy ``CubicSpline``, not-a-knot: exact for constant
  velocity and acceleration) per piece, and separately on each side of a kink (``kinks``: a spike in
  the acceleration, e.g. where keyframed motion starts or stops), so the velocity steps there instead
  of ringing; pieces are split at cuts and at teleports (``teleports``: between two baked samples faster than
  ``teleport_speed``, or for that one step faster than sound). The listener rotation uses ``RotationSpline`` per segment. A spline is only
  evaluated inside its own piece and held at the piece's ends.
- Retarded delay: ``tau = |s(t - tau) - p(t)| / c``, two fixed-point steps then Newton steps
  (``f'(tau) = 1 + u.v / c``), with the source piece chosen by emission time. Points that do not
  converge (the gap after a source teleports away) are marked inaudible.
- Faster than sound (``SceneGeometry.paths``): a source that overtakes its own sound is heard at several
  emission times at once or at none; ``engine/branches.py`` finds them, and each becomes a path of its own.
- Ground (``Bounce``): the reflected path is the direct path to the listener mirrored in the ground,
  with its own retarded delay. The planes baked per source are interpolated between samples; where
  two neighbours are not the same ground any more (a roof edge, a bridge), the reflection fades out,
  changes the plane and fades in again.
- ``Path``: everything the models need for one source on the control grid (ADR 0009). With
  ``pan_reference = "screen"`` its direction follows the frame through the lens
  (``panning.on_screen``, from the baked frame edges).

Blender camera axes: +X right, +Y up, -Z forward.
Spec: docs/spec/signal-model.md#coordinate-frames, #trajectories-and-control-rate,
#propagation-delay-doppler-itd, #ground-reflection, #sources-faster-than-sound.
"""

from __future__ import annotations

import functools
from dataclasses import dataclass, field

import numpy as np
from scipy.interpolate import CubicSpline
from scipy.spatial.transform import Rotation, RotationSpline

from soundstage.engine import barrier, branches, panning
from soundstage.engine.control import CONTROL_STEP, ControlGrid  # noqa: F401  (CONTROL_STEP re-exported)
from soundstage.levels import NEAR_SONIC

FIXED_POINT_STEPS = 2
NEWTON_STEPS = 8
RETARDED_TOLERANCE_S = 1e-9
TRAVEL_STEPS = 60
"""Steps for the reception time of an emission; each shrinks the error by the listener's Mach number."""
MACH_POINTS = 11
"""Control points (about 10 ms) the Mach number is averaged over, so that a sudden stop does not click."""
TELEPORT_FACTOR = 3.0
"""Default teleport speed as a multiple of the speed of sound."""

GROUND_GLIDE = 0.02
"""Change of the reflection's playback rate (2 %) up to which it follows a change of the ground between two
baked samples; beyond it, it is faded over to the other ground."""
GROUND_LEAST_M = 0.05
"""Least height of a source above the ground: the origin of an object standing on it is often a little below."""
GROUND_BELOW_M = (0.5, 1.0)
"""Depths below the ground between which a source loses its reflection."""

KINK_ACCELERATION = 200.0
"""m/s^2 (about 20 g): a smaller spike in the acceleration is left to the spline (its ringing is inaudible)."""


def kinks(times: np.ndarray, positions: np.ndarray) -> np.ndarray:
    """Sample indices where the velocity jumps (keyframed motion starting, stopping, turning sharply).

    There the acceleration between the samples stands out from the accelerations two samples before and
    after: from their mean, by more than the two differ. However fast it is, smooth motion does not do
    that at neighbouring samples; a kink between two samples spreads over both, hence two samples away.
    """
    if len(times) < 3:
        return np.zeros(0, dtype=np.int64)
    v = np.diff(positions, axis=0) / np.diff(times)[:, None]
    accel = np.diff(v, axis=0) / (0.5 * (times[2:] - times[:-2]))[:, None]
    n = len(accel)
    i = np.arange(n)
    before, after = np.where(i >= 2, i - 2, i + 2), np.where(i + 2 < n, i + 2, i - 2)  # at the ends: twice the same
    known = np.vstack([accel, np.zeros((3, accel.shape[1]))])  # zero where there is neither (indices n, n + 1, -2, -1)
    before, after = known[before], known[after]
    spike = np.linalg.norm(accel - 0.5 * (before + after), axis=1)
    return np.nonzero((spike > KINK_ACCELERATION) & (spike > np.linalg.norm(after - before, axis=1)))[0] + 1


def averaged(x: np.ndarray, jumps: np.ndarray) -> np.ndarray:
    """Columns of x (n, k) averaged over ``MACH_POINTS`` neighbours (Hann weights), not across jumps."""
    w, h = np.hanning(MACH_POINTS + 2)[1:-1], MACH_POINTS // 2
    out = np.empty_like(x)
    edges = [0, *(int(j) for j in jumps), len(x)]
    for a, b in zip(edges[:-1], edges[1:]):
        n = np.convolve(np.ones(b - a), w)[h:h + b - a]
        for c in range(x.shape[1]):
            out[a:b, c] = np.convolve(x[a:b, c], w)[h:h + b - a] / n
    return out


def camera_space(listener_matrix: np.ndarray, src_pos: np.ndarray) -> np.ndarray:
    """Camera-space vectors (N, S, 3) of source positions (N, S, 3) for listener matrices (N, 4, 4)."""
    rot = listener_matrix[:, :3, :3]
    rel = src_pos - listener_matrix[:, None, :3, 3]
    return np.einsum("nji,nsj->nsi", rot, rel)


def derived(q: np.ndarray, head_radius: float) -> dict[str, np.ndarray]:
    """Distance and direction quantities from camera-space vectors (..., 3)."""
    r = np.linalg.norm(q, axis=-1)
    r_e = panning.direction_distance(r, head_radius)
    return {
        "distance": r,
        "lateral": q[..., 0] / r_e,  # lateral sine, -1 left .. +1 right
        "rear": np.maximum(0.0, q[..., 2] / r_e),  # 0 front/side .. 1 behind
    }


def speeds(times: np.ndarray, positions: np.ndarray) -> np.ndarray:
    """Speed between neighbouring samples of positions (N, ..., 3): (N - 1, ...)."""
    size = np.linalg.norm(np.diff(positions, axis=0), axis=-1)
    return size / np.diff(times).reshape((-1,) + (1,) * (size.ndim - 1))


def teleports(speed: np.ndarray, max_speed: float, speed_of_sound: float) -> np.ndarray:
    """Which steps between samples are no motion, from the ``speeds``: those above ``max_speed``, and those above
    the speed of sound with less than half of it in the steps before and after, which no flight does."""
    out = speed > max_speed
    if len(speed) > 1:
        before, after = np.concatenate([speed[1:2], speed[:-1]]), np.concatenate([speed[1:], speed[-2:-1]])
        out |= (speed >= speed_of_sound) & (np.maximum(before, after) < 0.5 * speed)
    return out


def piece_starts(times: np.ndarray, positions: np.ndarray, max_speed: float, speed_of_sound: float,
                 cut_times=()) -> np.ndarray:
    """Indices where a new piece starts (always including 0): cuts and teleports.

    A teleport between samples k-1 and k starts a piece at k; a cut at time c starts a piece at the first
    sample at or after c.
    """
    starts = {0}
    if len(times) > 1:
        starts.update((np.nonzero(teleports(speeds(times, positions), max_speed, speed_of_sound))[0] + 1).tolist())
    for c in cut_times:
        k = int(np.searchsorted(times, c - 1e-9))
        if 0 < k < len(times):
            starts.add(k)
    return np.array(sorted(starts), dtype=np.int64)


class Track:
    """Piecewise interpolation of (N, D) values over baked times; held at each piece's ends. With a ``lead``,
    a velocity, the values before the first time come in with it instead."""

    def __init__(self, times: np.ndarray, values: np.ndarray, starts: np.ndarray, kind: str = "cubic"):
        self.times = times
        self.lead: np.ndarray | None = None
        self.starts = starts
        self.bounds = np.append(times[starts], np.inf)  # piece j covers [bounds[j], bounds[j+1])
        self.bounds[0] = -np.inf
        self.pieces = []
        ends = np.append(starts[1:], len(times))
        breaks = set(kinks(times, values).tolist()) if kind == "cubic" else set()
        for a, b in zip(starts, ends):
            edges = [a, *sorted(k for k in breaks if a < k < b - 1), b - 1]
            segments = []
            for s0, s1 in zip(edges[:-1], edges[1:]):  # segments share their end samples
                t, v = times[s0:s1 + 1], values[s0:s1 + 1]
                if len(t) >= 3 and kind == "cubic":
                    segments.append(CubicSpline(t, v, axis=0))
                else:
                    segments.append(_Linear(t, v))
            if b - a == 1:
                fn = _Constant(values[a])
            elif len(segments) == 1:
                fn = segments[0]
            else:
                fn = _Segments(times[edges[:-1]], segments)
            self.pieces.append((times[a], times[b - 1], fn))

    def piece_of(self, t: np.ndarray) -> np.ndarray:
        return np.searchsorted(self.bounds, t, side="right") - 1

    def __call__(self, t: np.ndarray, piece: np.ndarray | None = None, nu: int = 0) -> np.ndarray:
        """Values (``nu = 0``) or time derivatives (``nu = 1``; zero where a piece is held)."""
        piece = self.piece_of(t) if piece is None else piece
        out = None
        for j in np.unique(piece):
            m = piece == j
            t0, t1, fn = self.pieces[j]
            tc = np.clip(t[m], t0, t1)
            v = fn(tc, nu)
            if nu:
                v = np.where(((t[m] >= t0) & (t[m] <= t1))[:, None], v, 0.0)
            if j == 0 and self.lead is not None:
                early = np.minimum(t[m] - t0, 0.0)[:, None]
                v = np.where(early < 0.0, self.lead if nu else v + self.lead * early, v)
            if out is None:
                out = np.empty((len(t),) + v.shape[1:])
            out[m] = v
        return out if out is not None else np.empty((0,))


class _Linear:
    def __init__(self, t, v):
        self.t, self.v = t, v

    def __call__(self, t, nu=0):
        if nu:
            k = np.clip(np.searchsorted(self.t, t, side="right") - 1, 0, len(self.t) - 2)
            return (self.v[k + 1] - self.v[k]) / (self.t[k + 1] - self.t[k])[:, None]
        return np.stack([np.interp(t, self.t, self.v[:, i]) for i in range(self.v.shape[1])], axis=1)


class _Segments:
    """Interpolants joined at kinks (continuous position, velocity may step)."""

    def __init__(self, starts, parts):
        self.starts, self.parts = starts, parts

    def __call__(self, t, nu=0):
        idx = np.clip(np.searchsorted(self.starts, t, side="right") - 1, 0, len(self.parts) - 1)
        out = None
        for j in np.unique(idx):
            m = idx == j
            v = self.parts[j](t[m], nu)
            if out is None:
                out = np.empty((len(t),) + v.shape[1:])
            out[m] = v
        return out


class _Constant:
    def __init__(self, v):
        self.v = v

    def __call__(self, t, nu=0):
        return np.broadcast_to(self.v * (0.0 if nu else 1.0), (len(t),) + self.v.shape).copy()


class ListenerTrack:
    """Listener position (cubic per segment) and rotation (RotationSpline per segment)."""

    def __init__(self, times: np.ndarray, matrices: np.ndarray, starts: np.ndarray):
        self.position = Track(times, matrices[:, :3, 3], starts)
        self.rotations = []
        ends = np.append(starts[1:], len(times))
        for a, b in zip(starts, ends):
            rot = Rotation.from_matrix(matrices[a:b, :3, :3])
            spline = RotationSpline(times[a:b], rot) if b - a >= 2 else None
            self.rotations.append((times[a], times[b - 1], spline, rot[0]))

    def pose(self, t: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Position (n, 3), rotation matrices (n, 3, 3) and segment index (n,) at times t."""
        segment = self.position.piece_of(t)
        p = self.position(t, segment)
        rot = np.empty((len(t), 3, 3))
        for j in np.unique(segment):
            m = segment == j
            t0, t1, spline, first = self.rotations[j]
            rot[m] = spline(np.clip(t[m], t0, t1)).as_matrix() if spline is not None else first.as_matrix()
        return p, rot, segment


@dataclass
class Bounce:
    """The way of one source's sound by way of the ground, at the control points."""

    delay: np.ndarray  # how much longer it takes than the direct way (s)
    distance: np.ndarray  # its length (m)
    ratio: np.ndarray  # length of the direct way relative to it
    cos_incidence: np.ndarray  # cosine of the angle between the way and the ground's normal
    source_height: np.ndarray  # above the ground (m), at emission
    listener_height: np.ndarray
    place: np.ndarray  # halfway between source and listener (n, 3)
    resistivity: np.ndarray  # flow resistivity of the ground (kPa s/m^2)
    weight: np.ndarray  # 0 (no ground) .. 1
    switches: np.ndarray  # control indices from which another ground counts (the weight is 0 on both sides)

    @classmethod
    def over(cls, plane: np.ndarray, source: np.ndarray, listener: np.ndarray, speed_of_sound: float) -> Bounce:
        """The way over the baked planes (n, 5) between sources and listeners (n, 3) as if at rest."""
        there = np.isfinite(plane).all(axis=1)
        normal, height = np.where(there[:, None], plane[:, :3], (0.0, 0.0, 1.0)), np.where(there, plane[:, 3], 0.0)
        up = np.einsum("ni,ni->n", normal, source) - height
        above = np.maximum(np.einsum("ni,ni->n", normal, listener) - height, 0.0)
        direct = np.linalg.norm(source - listener, axis=1)
        return cls._of(direct, np.sqrt(np.maximum(direct ** 2 + 4.0 * up * above, 0.0)), up, above, there.astype(float),
                       0.5 * (source + listener), np.where(there, plane[:, 4], 1.0), speed_of_sound)

    @classmethod
    def _of(cls, direct: np.ndarray, reflected: np.ndarray, up: np.ndarray, above: np.ndarray, weight: np.ndarray,
            place: np.ndarray, resistivity: np.ndarray, speed_of_sound: float, switches: np.ndarray = ()) -> Bounce:
        """From the lengths of the direct and the reflected way and the heights of source and listener: a
        source at the ground counts as ``GROUND_LEAST_M`` above it, one below it loses its reflection."""
        lifted = np.maximum(up, GROUND_LEAST_M)
        distance = np.maximum(np.sqrt(reflected ** 2 + 4.0 * (lifted - up) * above), 1e-6)
        near, far = GROUND_BELOW_M
        weight = weight * np.clip((far + up) / (far - near), 0.0, 1.0) * np.clip(above / GROUND_LEAST_M, 0.0, 1.0)
        return cls(delay=(distance - direct) / speed_of_sound, distance=distance, ratio=np.minimum(direct / distance, 1.0),
                   cos_incidence=np.minimum((lifted + above) / distance, 1.0), source_height=lifted, listener_height=above,
                   place=place, resistivity=resistivity, weight=weight, switches=np.asarray(switches, dtype=np.int64))


@dataclass
class Path:
    """Control-rate geometry of one spatial source (reception times on ``grid``)."""

    grid: ControlGrid
    tau: np.ndarray  # propagation delay (s)
    distance: np.ndarray  # propagation distance c * tau (m)
    q: np.ndarray  # camera-space vector of the retarded source position (n, 3)
    lateral: np.ndarray
    rear: np.ndarray
    cos_emit: np.ndarray  # cosine of the angle between emitter forward and the direction to the listener
    mach: np.ndarray  # (n, 2) Mach number of the source's motion at emission: towards the listener, and its speed
    segment: np.ndarray  # listener segment
    piece: np.ndarray  # source piece (by emission time)
    audible: np.ndarray  # False where the retarded time has no solution (after a teleport away)
    visibility: np.ndarray | None = None  # (n, bands) open share per band from the bake (None: not baked)
    passed: np.ndarray | None = None  # (n, 3) gain past obstacles at barrier.ANCHORS_HZ (None: no ways around baked)
    jumps: np.ndarray = field(default_factory=lambda: np.zeros(0, np.int64))  # control indices starting a jump
    before_bake: np.ndarray | None = None  # per control point: seconds from emission to the baked range (0: inside it)
    bounce: Bounce | None = None  # None: no ground was baked for this source
    share: bool = False  # one of the paths of a source faster than sound, silent (not ``audible``) in between
    backwards: bool = False  # what was emitted last is heard first: ``tau`` rises faster than the time


def teleport_speed(settings: dict) -> float:
    """Speed (m/s) above which a step between two baked samples is no motion."""
    return float(settings["teleport_speed"] or TELEPORT_FACTOR * settings["speed_of_sound"])


def motion(scene) -> tuple[np.ndarray, np.ndarray]:
    """Which steps between baked samples are teleports, for every source track (samples - 1, tracks), and the
    highest Mach number of each track (tracks,), not counting those. A few tracks at a time, which is fastest."""
    times, pos, c = scene.seconds(scene.frames), scene.src_pos, float(scene.settings["speed_of_sound"])
    limit, some = teleport_speed(scene.settings), 16
    jumps, mach = np.zeros((len(times) - 1, pos.shape[1]), dtype=bool), np.zeros(pos.shape[1])
    for a in range(0, len(mach) if len(jumps) else 0, some):
        tracks = slice(a, a + some)
        speed = speeds(times, pos[:, tracks])
        jumps[:, tracks] = teleports(speed, limit, c)
        mach[tracks] = np.where(jumps[:, tracks], 0.0, speed).max(axis=0) / c
    return jumps, mach


class SceneGeometry:
    """Listener and source tracks of a scene, and per-source paths on a control grid."""

    def __init__(self, scene, grid: ControlGrid):
        self.scene = scene
        self.grid = grid
        s = scene.settings
        self.c = float(s["speed_of_sound"])
        self.max_speed = teleport_speed(s)
        self.times = scene.seconds(scene.frames)
        cut_times = scene.seconds(np.asarray(scene.cuts, dtype=np.float64))
        lpos = scene.listener_matrix[:, :3, 3]
        self.listener = ListenerTrack(self.times, scene.listener_matrix,
                                      piece_starts(self.times, lpos, self.max_speed, self.c, cut_times))
        self.t = grid.times
        self.p, self.rot, self.segment = self.listener.pose(self.t)
        self.frame = None  # (tan left, tan right) of the frame edges per control point, for screen panning
        if panning.through_lens(s) and scene.listener_frame is not None:
            self.frame = tuple(np.interp(self.t, self.times, scene.listener_frame[:, i]) for i in (0, 1))
        self.teleport, self.mach = motion(scene)  # of all tracks
        self._tracks: dict[int, tuple[Track, Track | None]] = {}
        self.window = (min(self.t[0], self.times[0]), max(self.t[-1], self.times[-1]) + grid.step / grid.rate)
        self._arrivals: dict[int, branches.Arrivals | None] = {}

    def sub(self, j0: int, count: int) -> SceneGeometry:
        """The same geometry on control points j0 .. j0 + count - 1 of this grid (a sub-grid aligned
        with it), sharing the listener tracks; source tracks are built anew and dropped with it."""
        g = object.__new__(SceneGeometry)
        g.__dict__.update(self.__dict__)
        g.grid = ControlGrid(start=self.grid.start + j0 * self.grid.step, count=count, rate=self.grid.rate,
                             step=self.grid.step)
        sl = slice(j0, j0 + count)
        g.t, g.p, g.rot, g.segment = self.t[sl], self.p[sl], self.rot[sl], self.segment[sl]
        g.frame = None if self.frame is None else tuple(f[sl] for f in self.frame)
        g._tracks = {}
        return g

    def tracks(self, track: int) -> tuple[Track, Track | None]:
        if track not in self._tracks:
            pos = self.scene.src_pos[:, track]
            extra = [self.scene.seconds(f) for k, f in self.scene.src_cuts if int(k) == track]
            starts = piece_starts(self.times, pos, self.max_speed, self.c, extra)
            fwd = None
            if self.scene.src_fwd is not None:
                fwd = Track(self.times, self.scene.src_fwd[:, track], starts, kind="linear")
            line = Track(self.times, pos, starts)
            v = line(self.times[:1], nu=1)[0]
            if np.linalg.norm(v) >= self.c:
                line.lead = v
            self._tracks[track] = (line, fwd)
        return self._tracks[track]

    def arrivals(self, track: int) -> branches.Arrivals | None:
        """What reaches the listener of a source that is faster than sound at some time, whatever the part of
        the shot that is rendered; None for a source that never overtakes its own sound."""
        if track not in self._arrivals:
            found = None
            if self.mach[track] >= NEAR_SONIC:
                pos, _ = self.tracks(track)
                found = branches.arrivals(pos, self.listener.position, self.c, *self.window)
                if pos.lead is None and not any(b.backwards for b in found.branches):
                    found = None
            self._arrivals[track] = found
        return self._arrivals[track]

    def cones(self, track: int) -> list[branches.Cone]:
        """The Mach cones of a source that pass the listener, in the whole shot."""
        found = self.arrivals(track)
        return [] if found is None else found.cones

    def retarded(self, track: int, t: np.ndarray, p: np.ndarray):
        """Retarded delay (n,), source piece (n,), retarded source position (n, 3), converged (n,)."""
        pos, _ = self.tracks(track)
        tau = np.linalg.norm(pos(t) - p, axis=1) / self.c
        for _ in range(FIXED_POINT_STEPS):
            tau = np.linalg.norm(pos(t - tau) - p, axis=1) / self.c
        for _ in range(NEWTON_STEPS):
            piece = pos.piece_of(t - tau)
            rel = pos(t - tau, piece) - p
            dist = np.maximum(np.linalg.norm(rel, axis=1), 1e-12)
            f = tau - dist / self.c
            if np.all(np.abs(f) < RETARDED_TOLERANCE_S):
                break
            slope = 1.0 + np.einsum("ni,ni->n", rel / dist[:, None], pos(t - tau, piece, nu=1)) / self.c
            tau = np.maximum(tau - f / np.maximum(slope, 0.05), 0.0)
        piece = pos.piece_of(t - tau)
        s = pos(t - tau, piece)
        ok = np.abs(tau - np.linalg.norm(s - p, axis=1) / self.c) < 1e-6
        return tau, piece, s, ok

    def paths(self, track: int, doppler: float = 1.0) -> list[Path]:
        """One path, or for a source that overtakes its own sound one for every sound that is heard at the
        same time as others. Played with less than the ``doppler`` there is (below 1), no sound overtakes another:
        one path then, with what was emitted last."""
        if self.arrivals(track) is None:
            return [self.path(track)]
        heard = self._runs(track, self.t, self.p, self.segment)
        lanes = [branches.latest(heard, self.t)] if doppler < 1.0 else branches.packed(heard, self.t)
        return [self._share(track, lane) for lane in lanes]

    def path(self, track: int) -> Path:
        tau, piece, s, ok = self.retarded(track, self.t, self.p)
        changed = (np.diff(self.segment) != 0) | (np.diff(piece) != 0) | (np.diff(ok.astype(np.int8)) != 0)
        return self._path(track, tau, self.t - tau, piece, s, ok, np.nonzero(changed)[0] + 1, distance=self.c * tau,
                          before_bake=self.before_bake(track, tau), bounce=self.bounce(track, tau, piece, s))

    def _runs(self, track: int, t: np.ndarray, p: np.ndarray, segment: np.ndarray) -> list[branches.Run]:
        """What a listener at ``p`` at times ``t`` hears of a source with ``arrivals``. Where the listener itself
        is about as fast as sound, the one solution of ``retarded``."""
        found, (pos, _) = self.arrivals(track), self.tracks(track)
        runs = branches.runs(found.branches, t, p, segment, pos, self.c)
        alone = np.nonzero(np.isin(segment, found.skipped))[0]
        if len(alone):
            tau, piece, _, ok = self.retarded(track, t[alone], p[alone])
            runs += branches.split(alone[ok], (t[alone] - tau)[ok], piece[ok], segment[alone][ok])
        return runs

    def _share(self, track: int, lane: branches.Lane) -> Path:
        s = self.tracks(track)[0](lane.emitted, lane.piece)
        tau = self.t[lane.held] - lane.emitted  # in a silence: read on at the normal speed
        if lane.backwards:
            tau = tau + 2.0 * (self.t - self.t[lane.held])
        return self._path(track, tau, lane.emitted, lane.piece, s, lane.heard, lane.jumps, share=True,
                          distance=np.linalg.norm(s - self.p, axis=1), backwards=lane.backwards,
                          before_bake=np.zeros(len(tau)))

    def from_cone(self, track: int, cone: branches.Cone, until: float) -> Path:
        """The path of what is heard from the moment a Mach cone passes to the time ``until``: from where the
        source was then, without a delay. After a cut only by cameras that the cone has passed before."""
        n = len(self.t)
        heard, starts = self.segment == cone.segment, self.listener.position.bounds
        for k in range(cone.segment + 1, int(np.searchsorted(starts, until))):
            t, own = starts[k:k + 1], any(other.segment == k for other in self.cones(track))
            if own or not self._runs(track, t, self.listener.position(t), np.array([k])):
                break
            heard = heard | (self.segment == k)
        s = np.broadcast_to(cone.place, (n, 3))
        jumps = (np.diff(heard) != 0) | (heard[1:] & (np.diff(self.segment) != 0))
        return self._path(track, np.zeros(n), np.full(n, cone.emitted_s), np.full(n, cone.piece), s, heard,
                          np.nonzero(jumps)[0] + 1, distance=np.linalg.norm(s - self.p, axis=1))

    def _path(self, track: int, tau: np.ndarray, emitted: np.ndarray, piece: np.ndarray, s: np.ndarray,
              ok: np.ndarray, jumps: np.ndarray, **more) -> Path:
        """What follows from the delays ``tau`` and from where the source was (``s``) when it ``emitted``."""
        rel = s - self.p
        q = np.einsum("nji,nj->ni", self.rot, rel)
        settings = self.scene.settings
        d = derived(q, settings["head_radius"])
        if self.frame is not None:
            q, d["lateral"] = panning.on_screen(q, self.frame, settings)
        pos, fwd = self.tracks(track)
        to_listener = -rel / np.maximum(np.linalg.norm(rel, axis=1, keepdims=True), 1e-12)
        v = pos(emitted, piece, nu=1) / self.c
        if fwd is not None:
            f = fwd(emitted, piece)
            f = f / np.maximum(np.linalg.norm(f, axis=1, keepdims=True), 1e-12)
            cos_emit = np.einsum("ni,ni->n", f, to_listener)
        else:
            cos_emit = np.ones(len(tau))
        return Path(
            grid=self.grid,
            tau=tau,
            q=q,
            lateral=d["lateral"],
            rear=d["rear"],
            cos_emit=cos_emit,
            mach=averaged(np.stack([np.einsum("ni,ni->n", v, to_listener), np.linalg.norm(v, axis=1)], axis=1), jumps),
            segment=self.segment,
            piece=piece,
            audible=ok,
            visibility=self._sampled(self.scene.src_visibility, track),
            passed=self._sampled(self.passed, track),
            jumps=jumps,
            **more,
        )

    def before_bake(self, track: int, tau: np.ndarray) -> np.ndarray:
        """How long before the baked range the sound heard was emitted (s, 0 where it was not), for a
        source that came with the velocity of the first baked sample: ``tau`` holds it there, and an
        approaching source was farther away. Nearly sonic approaches count as three quarters of the
        speed of sound (playback rate 4, where the rate is clamped)."""
        early = self.times[0] - (self.t - tau)
        out = np.zeros(len(early))
        i = np.nonzero(early > 1e-9)[0] if self.tracks(track)[0].lead is None else ()
        if len(i):
            pos, _ = self.tracks(track)
            t0 = np.full(len(i), self.times[0])
            rel = pos(t0) - self.p[i]
            radial = np.einsum("ni,ni->n", rel, pos(t0, nu=1)) / np.maximum(np.linalg.norm(rel, axis=1), 1e-12)
            out[i] = early[i] / np.maximum(1.0 + radial / self.c, 0.25)
        return out

    def bounce(self, track: int, tau: np.ndarray, piece: np.ndarray, s: np.ndarray) -> Bounce | None:
        """The way by the ground, given the direct way's delay, source piece and emitting position."""
        ground = self.ground(track, piece)
        if ground is None:
            return None
        normal, height, resistivity, weight, switches = ground
        if not weight.any():
            return None
        above = np.maximum(np.einsum("ni,ni->n", normal, self.p) - height, 0.0)
        mirrored = self.p - 2.0 * above[:, None] * normal
        tau2, piece2, s2, ok = self.retarded(track, self.t, mirrored)
        up = np.einsum("ni,ni->n", normal, s2) - height
        return Bounce._of(self.c * tau, self.c * tau2, up, above, weight * (ok & (piece2 == piece)), 0.5 * (s + self.p),
                          resistivity, self.c, switches)

    def ground(self, track: int, piece: np.ndarray) -> tuple[np.ndarray, ...] | None:
        """The ground between a source and the listener at the control points: unit normal (n, 3), height
        n . x (n,), flow resistivity (n,), weight (n,) and the control indices where it changes to another
        one; None where the bake found none. ``piece``: the source's at emission."""
        sc = self.scene
        if sc.src_ground is None or not np.isfinite(sc.src_ground[:, track]).any():
            return None
        at, planes = sc.seconds(sc.ground_frames), sc.src_ground[:, track].astype(np.float64)
        ears, _, segment = self.listener.pose(at)
        _, piece_at, emitted, _ = self.retarded(track, at, ears)
        same = np.zeros(len(at), dtype=bool)  # whether the next sample shows the same ground
        same[:-1] = self._follows(at, planes, ears, emitted)
        planes[:, 4] = np.log(planes[:, 4])
        out, weight, held = np.zeros((len(self.t), 5)), np.zeros(len(self.t)), np.zeros(len(self.t), dtype=np.int64)
        shot = np.stack([self.segment, piece], axis=1)
        edges = [0, *(np.nonzero((np.diff(shot, axis=0) != 0).any(axis=1))[0] + 1), len(self.t)]
        for a, b in zip(edges[:-1], edges[1:]):  # samples across a cut or a teleport say nothing about this side
            k = np.nonzero((segment == shot[a, 0]) & (piece_at == shot[a, 1]))[0]
            if not len(k):
                k = np.array([np.argmin(np.abs(at - 0.5 * (self.t[a] + self.t[b - 1])))])
            i = np.clip(np.searchsorted(at[k], self.t[a:b], side="right") - 1, 0, max(len(k) - 2, 0))
            j = np.minimum(i + 1, len(k) - 1)
            u = np.clip((self.t[a:b] - at[k[i]]) / np.maximum(at[k[j]] - at[k[i]], 1e-9), 0.0, 1.0)
            near = np.where(u < 0.5, k[i], k[j])
            glides = same[k[i]] & (k[j] == k[i] + 1)
            mixed = planes[k[i]] * (1.0 - u)[:, None] + planes[k[j]] * u[:, None]
            out[a:b] = np.where(glides[:, None], mixed, planes[near])
            weight[a:b] = np.where(glides | (i == j), 1.0, np.abs(2.0 * u - 1.0))
            held[a:b] = np.where(glides, -1, near)
        none = np.isnan(out[:, 0])
        out[none], weight[none] = (0.0, 0.0, 1.0, 0.0, 0.0), 0.0
        out[none, 3] = self.p[none, 2]  # level with the listener: no extra delay
        # from one held plane to the next, except at the path's own jumps
        switches = np.nonzero((held[1:] != held[:-1]) & (held[1:] >= 0) & (held[:-1] >= 0))[0] + 1
        switches = np.setdiff1d(switches, edges)
        weight[switches], weight[switches - 1] = 0.0, 0.0
        size = np.linalg.norm(out[:, :3], axis=1)
        return out[:, :3] / size[:, None], out[:, 3] / size, np.exp(out[:, 4]), weight, switches

    def _follows(self, at: np.ndarray, planes: np.ndarray, ears: np.ndarray, emitted: np.ndarray) -> np.ndarray:
        """Whether the ground of each baked sample goes on in the next one (len(at) - 1,): the reflection's
        extra delay with either plane, at both samples' places, differs by less than ``GROUND_GLIDE`` of the
        time between them."""
        def extra(k: slice, plane: slice) -> np.ndarray:
            n, h = planes[plane, :3], planes[plane, 3]
            heights = [np.maximum(np.einsum("ni,ni->n", n, x[k]) - h, 0.0) for x in (emitted, ears)]
            r = np.linalg.norm(emitted[k] - ears[k], axis=1)
            return (np.sqrt(r * r + 4.0 * heights[0] * heights[1]) - r) / self.c

        first, second = slice(None, -1), slice(1, None)
        change = np.maximum(*(np.abs(extra(k, first) - extra(k, second)) for k in (first, second)))
        return change < GROUND_GLIDE * np.diff(at)  # False for NaN: no ground at one of them

    @functools.cached_property
    def passed(self) -> np.ndarray | None:
        """What arrives past the obstacles at the baked visibility samples: gains (M, tracks, 3) at
        ``barrier.ANCHORS_HZ``; None for a scene file without the ways around them."""
        sc = self.scene
        if sc.src_visibility is None or sc.src_detour is None:
            return None
        return barrier.gains(sc.src_visibility, sc.src_detour, sc.visibility_bands, sc.settings["occlusion_gain_db"],
                             sc.settings["occlusion_cutoff_hz"], self.c)

    def _sampled(self, values: np.ndarray | None, track: int) -> np.ndarray | None:
        """A source's values (M, tracks, B) at the visibility samples, linear between them at the control points."""
        sc = self.scene
        if values is None or sc.vis_frames is None or len(sc.vis_frames) == 0:
            return None
        times = sc.seconds(sc.vis_frames)
        return np.stack([np.interp(self.t, times, values[:, track, b]) for b in range(values.shape[2])], axis=1)

    def delay_at(self, track: int, t: float) -> float:
        """Retarded delay at one reception time (for reference delays outside the grid): of the latest sound
        that is not heard backwards, or of a sound emitted then where there is none yet."""
        p, _, segment = self.listener.pose(np.array([t]))
        if self.arrivals(track) is not None:
            heard = [run.emitted[0] for run in self._runs(track, np.array([t]), p, segment) if not run.backwards]
            return t - float(max(heard)) if heard else self.travel_time(track, t)
        tau, _, _, _ = self.retarded(track, np.array([t]), p)
        return float(tau[0])

    def travel_time(self, track: int, t_emit: float) -> float:
        """Delay with which a sound emitted at ``t_emit`` is heard. Where it was emitted is known, so only
        the listener's motion during the travel needs iterations, however fast the source moves."""
        s = self.tracks(track)[0](np.array([t_emit]))
        tau = 0.0
        for _ in range(TRAVEL_STEPS):
            before, tau = tau, float(np.linalg.norm(s - self.listener.position(np.array([t_emit + tau])))) / self.c
            if abs(tau - before) < RETARDED_TOLERANCE_S:
                break
        return tau
