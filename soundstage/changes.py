"""Changes of settings and sounds given on the command line, and the patterns that name sounds.

``--set KEY=VALUE`` changes a scene setting, ``--set SOUNDS.KEY=VALUE`` a parameter of the sounds that
the pattern names, ``--gain SOUNDS=DB`` their level on top of what they have. The bake writes them into
the scene file, a render uses them for itself alone; what only a bake can change, a render refuses
(``schema.BAKED_KEYS``).

Stdlib only: imported in Blender and by the engine. Spec: docs/spec/cli.md, "Changing sounds".
"""

from __future__ import annotations

import fnmatch
import math
import os
from collections.abc import Iterable
from dataclasses import dataclass

from soundstage import presets
from soundstage.blender import schema

FILES = ("sample", "variants")
WILDCARDS = frozenset("*?[")


@dataclass(frozen=True)
class Change:
    """A new value for one parameter of the sounds that ``sounds`` names; ``added``: decibels on top of theirs."""

    sounds: str
    key: str
    value: object
    added: bool = False

    def __str__(self) -> str:
        return f"--gain {self.sounds}" if self.added else f"--set {self.sounds}.{self.key}"


def matches(pattern: str, sound_id: str, group: str, obj: str | None = None) -> bool:
    """Whether a pattern names a sound: ``group:NAME`` its group, anything else its id or the object it
    sits on. Both may hold ``*``, ``?`` and ``[...]``; a name that has brackets itself is matched as it is, too."""
    names, pattern = ((group,), pattern[6:]) if pattern.startswith("group:") else ((sound_id, obj), pattern)
    return any(name is not None and (name == pattern or fnmatch.fnmatchcase(name, pattern)) for name in names)


def matching(patterns: Iterable[str], names: Iterable[tuple[str, str, str | None]]) -> list[bool]:
    """For each of the sounds ``names`` (id, group, object) whether one of the patterns names it. Patterns without
    wildcards are looked up: a script may name every one of many thousand sounds."""
    patterns = list(patterns)
    groups = {p[6:] for p in patterns if p.startswith("group:")}
    plain = {p for p in patterns if not p.startswith("group:")}
    wild = [p for p in patterns if WILDCARDS.intersection(p)]
    return [name[0] in plain or name[1] in groups or name[2] in plain or any(matches(p, *name) for p in wild)
            for name in names]


def unknown(given: Iterable[tuple[str, str]], names: Iterable[tuple[str, str, str | None]]) -> list[str]:
    """What to say about the patterns that name none of the sounds ``names`` (id, group, object); ``given``: what the
    user wrote, and the pattern in it."""
    names = list(names)
    exact = {n for name in names for n in (name[0], f"group:{name[1]}", name[2])}
    out = []
    for option, pattern in given:
        if pattern in exact or any(matches(pattern, *name) for name in names):
            continue
        group = pattern.startswith("group:")
        known = {f"group:{name[1]}" if group else name[2] or name[0] for name in names}
        out.append(f"{option}: no {'group' if group else 'sound'} has that name"
                   f"{presets.did_you_mean(pattern, sorted(known))}")
    return out


def parse_set(pairs: Iterable[str]) -> tuple[dict, list[Change]]:
    """The values of ``--set`` as scene settings and changes of sounds, typed but not validated. ValueError
    for what is neither."""
    settings, sounds = {}, []
    for pair in pairs:
        name, sep, text = (part.strip() for part in pair.partition("="))
        if not sep:
            raise ValueError(f"--set expects KEY=VALUE or SOUNDS.KEY=VALUE, got {pair!r}")
        pattern, dot, key = name.rpartition(".")
        if dot and not pattern:
            raise ValueError(f"--set expects SOUNDS.KEY=VALUE, with * for all sounds, got {pair!r}")
        if not dot:
            if name in schema.SOURCE_KEYS and name not in schema.SCENE_SETTINGS:
                raise ValueError(f"--set {name}: belongs to single sounds: 'SOUNDS.{name}={text}', with * for all of them")
            settings[name] = schema.parse_value(name, text)
            continue
        value = schema.parse_value(key, text, schema.SOURCE_KEYS)
        sounds.append(Change(pattern, key, _from_here(value) if key in FILES else value))
    return settings, sounds


def parse_gains(pairs: Iterable[str]) -> list[Change]:
    """The values of ``--gain`` (``SOUNDS=DB``)."""
    out = []
    for pair in pairs:
        pattern, _, text = (part.strip() for part in pair.rpartition("="))
        try:
            level = float(text)
        except ValueError:
            level = math.nan
        if not math.isfinite(level) or not pattern:
            raise ValueError(f"--gain expects SOUNDS=DB, for example group:engines=-6, got {pair!r}")
        out.append(Change(pattern, "gain_db", level, added=True))
    return out


def apply(entry: dict, changes: Iterable[Change], sound_id: str, group: str, obj: str | None = None) -> dict:
    """A sound's entry with the changes that name it, in their order (not validated)."""
    out = dict(entry)
    for change in changes:
        if matches(change.sounds, sound_id, group, obj):
            own = out.get(change.key, schema.SOURCE_KEYS[change.key].default) if change.added else 0.0
            out[change.key] = own + change.value if change.added else change.value
    return out


def _from_here(files: object) -> object:
    """Sound files that exist as seen from the current folder as absolute paths."""
    if isinstance(files, list):
        return [_from_here(f) for f in files]
    return os.path.abspath(files) if isinstance(files, str) and os.path.isfile(files) else files
