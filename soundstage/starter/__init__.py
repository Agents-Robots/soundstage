"""Sounds to start with: a small collection that the package synthesizes itself, free to use for anything (CC0).

``SOUNDS`` lists them, ``write`` makes the files of one, ``tag`` also says how to use them, as the arguments of
``add_sound``::

    from soundstage import starter
    add_sound(foot, **starter.tag("footsteps_hard", "starter_sounds"))

No sound is a recording: struck.py, grains.py, flows.py and machines.py work them out from the physics of
their sources, the same samples every time. Numpy and stdlib only: imported in Blender and by the engine side.
Model: research/models/starter-sounds.md.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from soundstage import presets
from soundstage.starter import basics, flows, grains, machines, struck

FOLDER = "starter_sounds"
"""Where the files go if nothing else is said: a folder of their own, apart from sounds of the same name."""
PEAK_DBFS = -3.0
LOOP_LUFS = -20.0
AMBIENCE_LUFS = -30.0
VARIED = {"gain_jitter_db": 1.5, "pitch_jitter": 0.04}
"""How much the starts of a sound with several takes differ besides the take."""


@dataclass(frozen=True)
class Sound:
    title: str
    kind: str
    make: Callable[[int, np.random.Generator], np.ndarray]
    takes: int
    plays: str  # the mode: loop, once, contact
    distance: float | None  # ref_distance in metres; None: an ambience without a place


SOUNDS: dict[str, Sound] = {
    "footsteps_hard": Sound("Footsteps on a Hard Floor", "Steps and Impacts", struck.footsteps_hard, 5, "contact", 1.0),
    "footsteps_gravel": Sound("Footsteps on Gravel", "Steps and Impacts", grains.footsteps_gravel, 5, "contact", 1.0),
    "ball": Sound("Bouncing Ball", "Steps and Impacts", struck.ball, 4, "contact", 1.0),
    "wood": Sound("Wooden Crate", "Steps and Impacts", struck.wood, 4, "contact", 1.0),
    "metal": Sound("Sheet of Metal", "Steps and Impacts", struck.metal, 4, "contact", 1.0),
    "glass": Sound("Drinking Glass", "Steps and Impacts", struck.glass, 4, "contact", 1.0),
    "thud": Sound("Heavy and Soft Thud", "Steps and Impacts", struck.thud, 4, "contact", 1.0),
    "glass_break": Sound("Breaking Glass", "Events", struck.glass_break, 2, "once", 3.0),
    "splash": Sound("Splash", "Events", grains.splash, 3, "once", 1.0),
    "whoosh": Sound("Whoosh", "Events", flows.whoosh, 3, "once", 1.0),
    "explosion": Sound("Explosion", "Events", flows.explosion, 2, "once", 30.0),
    "bell": Sound("Bell", "Events", struck.bell, 1, "once", 8.0),
    "engine": Sound("Car Engine", "Machines", machines.engine, 1, "loop", 3.0),
    "drone": Sound("Drone", "Machines", machines.drone, 1, "loop", 1.0),
    "jet": Sound("Jet Exhaust", "Machines", flows.jet, 1, "loop", 30.0),
    "hum": Sound("Electric Hum", "Machines", machines.hum, 1, "loop", 1.0),
    "siren": Sound("Two-Tone Siren", "Machines", machines.siren, 1, "loop", 8.0),
    "fire": Sound("Camp Fire", "Nature", grains.fire, 1, "loop", 1.0),
    "stream": Sound("Stream", "Nature", grains.stream, 1, "loop", 1.0),
    "wind": Sound("Wind", "Everywhere", flows.wind, 1, "loop", None),
    "rain": Sound("Rain", "Everywhere", grains.rain, 1, "loop", None),
}


def find(name: str) -> Sound:
    """ValueError for a name that is not in ``SOUNDS``."""
    if name not in SOUNDS:
        raise ValueError(f"unknown starter sound {name!r}{presets.did_you_mean(name, SOUNDS)} ('soundstage sounds' "
                         "lists them)")
    return SOUNDS[name]


def takes(name: str) -> list[np.ndarray]:
    """The samples of a sound at ``basics.RATE``, one array for every take, at the level they are used at: a loop
    by its loudness, the takes of a one-shot equally loud and the highest peak of them at ``PEAK_DBFS``."""
    sound = find(name)
    made = [sound.make(k, basics.rng_for(name, k)) for k in range(1, sound.takes + 1)]
    made = [x - x.mean(axis=0) if sound.plays == "loop" else basics.faded(x) for x in made]
    made = [x * 10 ** (((AMBIENCE_LUFS if sound.distance is None else LOOP_LUFS) - basics.loudness(x)) / 20) for x in made]
    peak, ceiling = max(np.abs(x).max() for x in made), 10 ** (PEAK_DBFS / 20)
    return [x * ceiling / peak for x in made] if sound.plays != "loop" or peak > ceiling else made


def paths(name: str, folder: str | Path) -> list[Path]:
    """The files of a sound in ``folder``, whether they are there or not."""
    sound = find(name)
    return [Path(folder) / f"{name}{f'_{k}' if sound.takes > 1 else ''}.wav" for k in range(1, sound.takes + 1)]


def write(name: str, folder: str | Path) -> list[Path]:
    """Make the files of a sound in ``folder``. Files that are there are kept: they may have been edited."""
    files = paths(name, folder)
    if not all(f.exists() for f in files):
        Path(folder).mkdir(parents=True, exist_ok=True)
        for file, x in zip(files, takes(name)):
            if not file.exists():
                part = file.with_name(f"{file.name}.{os.getpid()}.part")
                basics.write_wav(part, x, find(name).title)
                part.replace(file)
    return files


def tag(name: str, folder: str | Path) -> dict:
    """The sound as arguments of ``add_sound`` (``sample``, ``mode`` and more), its files written to ``folder`` if
    they are not there yet. One that plays once needs a ``frame`` besides."""
    sound, files = find(name), [str(f) for f in write(name, Path(folder).absolute())]
    out: dict = {"sample": files[0], "mode": sound.plays}
    if len(files) > 1:
        out.update(variants=files[1:], **VARIED)
    if sound.plays == "loop":
        out["loop_crossfade"] = 0.0  # they have no seam
    return out | ({"spatial": False, "group": "ambience"} if sound.distance is None else {"ref_distance": sound.distance})
