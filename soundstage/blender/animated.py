"""Volume and pitch that change over the shot (FR-10): where they come from, and their value at each baked sample.

- ``gain_prop`` and ``pitch_prop`` name a number that is keyframed or driven: a custom property (or any
  data path, ``pose.bones["throttle"]["rpm"]``) of the object, its data or its parents. A sound inside an
  instance looks at the instancing object first, so that every instance can have its own value.
- A Speaker's own volume and pitch, where they are keyframed or driven.

``Animated`` samples them in the bake's pass through the shot; the engine applies them at the time the
source emits (docs/spec/signal-model.md#animated-volume-and-pitch).
"""

from __future__ import annotations

from dataclasses import dataclass

import bpy
import numpy as np

from soundstage import presets
from soundstage.blender import emitters
from soundstage.blender.tracks import Shot

PROPS = {"gain_prop": "gain", "pitch_prop": "pitch"}
LOWEST_PITCH = 0.01
"""Playback speed that a value of 0 or less stands for: too slow to be heard."""


@dataclass(frozen=True)
class Curve:
    """A number that changes the ``gain`` or the ``pitch`` of a source."""

    what: str
    holder: object  # the data-block that has it
    path: str  # its data path from there
    in_db: bool = False

    def value(self, depsgraph) -> float:
        """As a factor, at the frame at which ``depsgraph`` stands."""
        value = float(self.holder.evaluated_get(depsgraph).path_resolve(self.path))
        return 10.0 ** (value / 20.0) if self.in_db else value


def places(obj, instancer=None) -> list:
    """The data-blocks in which a property is looked for, in this order."""
    out = [] if instancer is None else [instancer]
    while obj is not None:
        out += [obj] if obj.data is None else [obj, obj.data]
        obj = obj.parent
    return out


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float))


def find(name: str, obj, instancer=None) -> tuple[object, str]:
    """The data-block that has the number called ``name`` and its path there. ``ValueError`` if none has."""
    where = places(obj, instancer)
    for holder in where:
        for path in (f'["{bpy.utils.escape_identifier(name)}"]', name):
            try:
                value = holder.path_resolve(path)
            except ValueError:
                continue
            if _is_number(value):
                return holder, path
    known = {key for holder in where for key in holder.keys() if _is_number(holder[key]) and not key.startswith("sfx_")}
    raise ValueError(f"no number {name!r} on {obj.name}, its data or its parents{presets.did_you_mean(name, known)}")


def curves(em: emitters.Emitter, source: dict) -> tuple[list[Curve], list[str]]:
    """What changes the volume and pitch of a source over time, and what is wrong with it."""
    out = [Curve({"volume": "gain", "pitch": "pitch"}[name], em.obj.data, name) for name in em.animated]
    problems = []
    for key, what in PROPS.items():
        if source[key]:
            try:
                out.append(Curve(what, *find(source[key], em.obj, em.instancer), in_db=what == "gain"))
            except ValueError as e:
                problems.append(f"{key}: {e}")
    return out, problems


def paths(em: emitters.Emitter, source: dict) -> list[str]:
    """The data paths of what changes the volume and pitch of a source."""
    return [curve.path for curve in curves(em, source)[0]]


class Animated:
    """The volume and pitch of the ``sources`` for which they change, at the samples of ``shot``. Each of these
    sources gets the keys ``automation``, its column in the arrays of the scene file, and ``animated``."""

    def __init__(self, shot: Shot, sources: list[dict], owners: list[emitters.Emitter]):
        found = [(source, em, several) for source, em in zip(sources, owners) if (several := curves(em, source)[0])]
        for column, (source, em, _) in enumerate(found):
            source.update(automation=column, animated=paths(em, source))
        self.sources = [source["id"] for source, _, _ in found]
        self.owners, self.curves = [em for _, em, _ in found], [several for _, _, several in found]
        self.frames, self.times = shot.frames, shot.frames / shot.fps
        shape = (len(shot.frames), len(found))
        self.values = {"gain": np.ones(shape, dtype=np.float32), "pitch": np.ones(shape, dtype=np.float32)}
        self.position = np.zeros(shape)  # seconds that the material has moved on, at the pitch, since sample 0
        self.noted = 0
        self.negative: set[int] = set()

    def sample(self, k: int, depsgraph) -> None:
        """Note sample ``k``, at which ``depsgraph`` stands."""
        for column, several in enumerate(self.curves):
            for curve in several:
                value = curve.value(depsgraph)
                if not np.isfinite(value):
                    raise SystemExit(f"{self.sources[column]}: {curve.path} of {curve.holder.name} is {value} at frame "
                                     f"{self.frames[k]:g}")
                if value < 0:
                    self.negative.add(column)
                self.values[curve.what][k, column] *= max(value, 0.0)
        pitch = self.values["pitch"]
        pitch[k] = np.maximum(pitch[k], LOWEST_PITCH)
        if k:
            self.position[k] = self.position[k - 1] + 0.5 * (pitch[k] + pitch[k - 1]) * (self.times[k] - self.times[k - 1])
        self.noted = k + 1

    def gain_at(self, column: int, t: float) -> float:
        """The factor on the volume at time ``t``, as far as the samples go."""
        n = self.noted
        return float(np.interp(t, self.times[:n], self.values["gain"][:n, column]))

    def played(self, column: int, start: float, t: float) -> float:
        """Seconds of material that go by from ``start`` to ``t``, relative to the source's own pitch."""
        n, times = self.noted, self.times
        pitch, position = self.values["pitch"][:n, column], self.position[:n, column]
        a, b = (float(np.interp(x, times[:n], position)) + min(x - times[0], 0.0) * float(pitch[0])
                + max(x - times[n - 1], 0.0) * float(pitch[-1]) for x in (start, t))
        return b - a

    def doubts(self) -> list[str]:
        """Warnings about values that a sound cannot follow."""
        return [f"{self.sources[column]}: its animated pitch goes below 0, which counts as 0: nothing plays backwards"
                for column in sorted(self.negative)]

    def arrays(self) -> dict[str, np.ndarray]:
        return {f"src_{what}": values for what, values in self.values.items()} if self.curves else {}
