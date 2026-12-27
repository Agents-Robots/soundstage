"""The samples of a bake, and where the listener and the sources are at each of them.

``Shot`` is the time axis: the frames of the shot, padding on both sides, and the steps between frames.
``Tracks`` holds what the scene file stores per sample: the listener's matrix, which camera it is, its
frame edges and the cuts, and every spatial source's position and direction. Lengths in metres
(scene units times the scene's unit scale).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import bpy
import numpy as np
from mathutils import Matrix, Vector

from soundstage.blender import emitters, runup, util

AXIS_VECTORS = {
    "X": Vector((1, 0, 0)), "-X": Vector((-1, 0, 0)),
    "Y": Vector((0, 1, 0)), "-Y": Vector((0, -1, 0)),
    "Z": Vector((0, 0, 1)), "-Z": Vector((0, 0, -1)),
}


@dataclass
class Shot:
    """The time axis of a bake."""

    start: int  # frames of the shot itself, both included
    end: int
    fps: float
    substeps: int
    pad: int  # frames before and after
    scale: float  # metres per scene unit
    opening: int  # first frame of the whole scene, or of the shot if that comes first
    frames: np.ndarray = field(init=False)  # of every sample, padding included

    def __post_init__(self) -> None:
        self.frames = self.first + np.arange((self.last - self.first) * self.substeps + 1) / self.substeps

    @property
    def first(self) -> int:
        return self.start - self.pad

    @property
    def last(self) -> int:
        return self.end + self.pad

    def sample_of(self, frame: int) -> int:
        """The number of the sample at a whole frame; negative before the first one."""
        return (frame - self.first) * self.substeps


def shot_of(scene, frames: str | None, settings: dict) -> Shot:
    """The shot of ``scene``, or its part ``frames`` (``A-B``)."""
    start, end = util.parse_frames(frames, scene)
    fps = util.fps(scene)
    return Shot(start, end, fps, int(settings["substeps"]), math.ceil(settings["pad_seconds"] * fps),
                scene.unit_settings.scale_length or 1.0, min(scene.frame_start, start))


def frame_edges(listener, scene) -> tuple[float, float]:
    """x / -z of the left and right frame edges of an evaluated perspective camera (lens, sensor fit,
    render aspect and shift included); NaN for other listeners."""
    data = getattr(listener, "data", None)
    if listener.type != "CAMERA" or data.type != "PERSP":
        return math.nan, math.nan
    corners = data.view_frame(scene=scene)
    xs, z = [c.x for c in corners], corners[0].z
    return min(xs) / -z, max(xs) / -z


class Tracks:
    """Listener and spatial sources over the samples of ``shot``. ``sources`` and ``owners`` belong
    together: what a source plays, and the emitter it sits on."""

    def __init__(self, shot: Shot, sources: list[dict], owners: list[emitters.Emitter]):
        n = len(shot.frames)
        self.shot, self.owners = shot, owners
        self.offsets = [Vector(s["offset"]) for s in sources]
        self.axes = [AXIS_VECTORS[s["forward_axis"]] for s in sources]
        self.bones = [s["bone"] for s in sources]
        self.listener_matrix = np.zeros((n, 4, 4))
        self.listener_index = np.zeros(n, dtype=np.int16)
        self.listener_frame = np.full((n, 2), np.nan)  # x / -z of the frame's left and right edges
        self.src_pos = np.zeros((n, len(sources), 3))
        self.src_fwd = np.zeros((n, len(sources), 3), dtype=np.float32)
        self.listeners: list[str] = []
        self.cuts: list[float] = []
        self.ahead = np.zeros((2, len(sources), 3))  # positions one and two frames after the first of the shot
        self.continued = np.zeros(len(sources), dtype=bool)  # sources in full motion from the first frame on

    def sample(self, k: int, places: emitters.Places, listener) -> np.ndarray:
        """Note sample ``k``, at which ``places`` stand. Returns where the listener is, in scene units."""
        ear = self._listener(k, listener, listener.evaluated_get(places.depsgraph))
        at, ahead = [], []
        for mw, off, axis in zip(self._matrices(places), self.offsets, self.axes):
            at.append((mw @ off).to_tuple())
            fwd = mw.to_3x3() @ axis
            ahead.append((fwd.normalized() if fwd.length > 1e-12 else axis).to_tuple())
        self.src_pos[k] = np.reshape(at, (-1, 3)) * self.shot.scale
        self.src_fwd[k] = np.reshape(ahead, (-1, 3))
        if k == self.shot.sample_of(self.shot.start):
            self.src_pos[:k + 1], self.continued = runup.continued(
                self.src_pos[:k + 1], self.ahead, self.shot.substeps, self.shot.sample_of(self.shot.opening))
        return ear

    def look_ahead(self, i: int, places: emitters.Places) -> None:
        """Note where the sources are ``i`` (1, 2) frames after the first one of the shot, which says whether they
        were in motion before it. Comes before the first sample."""
        self.ahead[i - 1] = [np.array(mw @ off) * self.shot.scale for mw, off in zip(self._matrices(places), self.offsets)]
        for em in self.owners:
            em.missing = 0  # count only the samples

    def _matrices(self, places: emitters.Places) -> list[Matrix]:
        return [places.of(em, bone) for em, bone in zip(self.owners, self.bones)]

    def _listener(self, k: int, listener, evaluated) -> np.ndarray:
        if listener.name not in self.listeners:
            self.listeners.append(listener.name)
        self.listener_index[k] = self.listeners.index(listener.name)
        if k > 0 and self.listener_index[k] != self.listener_index[k - 1]:
            self.cuts.append(float(self.shot.frames[k]))
        loc, rot, _ = evaluated.matrix_world.decompose()
        self.listener_matrix[k] = np.array(Matrix.LocRotScale(loc * self.shot.scale, rot, None))
        self.listener_frame[k] = frame_edges(evaluated, bpy.context.scene)
        return np.array(loc)

    def missing(self) -> str | None:
        """A warning about instances that geometry nodes did not generate at every sample."""
        gone = [em for em in {id(em): em for em in self.owners}.values() if em.missing]
        if not gone:
            return None
        worst = max(gone, key=lambda em: em.missing)
        return (f"{len(gone)} instance source(s) not generated at some baked samples (up to {worst.missing} of "
                f"{len(self.shot.frames)}, {worst.label}); their positions are held there")

    def arrays(self) -> dict[str, np.ndarray]:
        return {"frames": self.shot.frames, "listener_matrix": self.listener_matrix,
                "listener_index": self.listener_index, "listener_frame": self.listener_frame,
                "cuts": np.array(self.cuts, dtype=np.float64), "src_pos": self.src_pos, "src_fwd": self.src_fwd,
                "src_cuts": np.zeros((0, 2))}


def padding_warning(shot: Shot, spatial: list[dict], tracks: Tracks, speed_of_sound: float) -> str | None:
    """A warning if sound heard in the shot was emitted earlier than the padding covers.

    Sound heard before the first baked sample's sound has arrived was emitted before the baked range:
    how long before follows from the source's velocity at that sample (a source approaching at half
    the speed of sound was twice as far away as the held position says; faster than three quarters of it
    counts as that, where the playback rate is clamped). Sources that approach faster than sound are left out:
    what they emitted before is heard after they have passed. The padding has to reach back to the earliest
    such emission that falls while the source is active (from its ``frame``, the first
    trigger of a one-shot, to its ``end_frame``); a source that starts with the shot or later, or that
    never touched anything, needs none. Distances to the cameras of other shots do not count.
    """
    frames, src_pos, fps = shot.frames, tracks.src_pos, shot.fps
    if not spatial or len(frames) < 2:
        return None
    heard = frames >= shot.start
    rel = src_pos[0] - tracks.listener_matrix[heard][:, None, :3, 3]
    dist = np.maximum(np.linalg.norm(rel, axis=2), 1e-9)
    velocity = (src_pos[1] - src_pos[0]) * fps / (frames[1] - frames[0])
    radial = np.einsum("hsi,si->hs", rel, velocity) / dist
    late = (frames[0] - frames[heard][:, None]) / fps + dist / speed_of_sound  # arrival of the first sample's sound
    emitted = frames[0] - late * fps / np.maximum(1.0 + radial / speed_of_sound, 0.25)
    starts, ends = [], []
    for s in spatial:
        f = s.get("frame")
        starts.append(np.inf if s["mode"] == "contact" else -np.inf if f is None
                      else min(f) if isinstance(f, list) else float(f))
        ends.append(np.inf if s.get("end_frame") is None or s["mode"] != "loop" else float(s["end_frame"]))
    early = (late > 0) & (radial > -speed_of_sound) & (emitted >= np.array(starts)) & (emitted <= np.array(ends))
    need = np.where(early, (shot.start - emitted) / fps, 0.0).max(axis=0)
    over = np.nonzero(need > shot.pad / fps)[0]
    if not len(over):
        return None
    worst = int(over[np.argmax(need[over])])
    return (f"padding {shot.pad / fps:.2f} s is shorter than the travel time of {len(over)} source(s) heard from before "
            f"the first frame (up to {need[worst]:.2f} s, {spatial[worst]['id']}); bake with "
            f"--set pad_seconds={math.ceil(need[worst] * 10) / 10:g} for exact delays and Doppler at the start of the shot")
