"""The reverb environments by name: the EFX presets with a description in plain words, search over
both, and the closest names to a misspelt one.

Used by the command line, by the bake (a wrong name is reported before the long work) and by the
engine, which synthesizes the impulse responses (``engine/reverb.py``). Standard library only.
"""

from __future__ import annotations

import difflib
import functools
import json
from collections.abc import Iterable
from pathlib import Path

DATA = Path(__file__).resolve().parent / "engine" / "data"
FILE_SUFFIXES = (".wav", ".flac", ".ogg", ".aif", ".aiff")
"""A reverb setting that ends like this names an impulse-response file."""
OPEN_AIR = frozenset(
    "alley castle_courtyard city city_abandoned city_streets driving_commentator driving_emptygrandstand "
    "driving_fullgrandstand factory_courtyard forest icepalace_courtyard mountains outdoors_backyard outdoors_creek "
    "outdoors_deepcanyon outdoors_rollingplains outdoors_valley plain quarry sport_emptystadium sport_fullstadium "
    "sport_stadiumtannoy wooden_courtyard".split())
"""The environments without a roof."""


@functools.lru_cache(maxsize=1)
def presets() -> dict[str, dict]:
    """EFX parameters by preset name."""
    return json.loads((DATA / "efx_presets.json").read_text(encoding="utf-8"))["presets"]


@functools.lru_cache(maxsize=1)
def descriptions() -> dict[str, str]:
    return json.loads((DATA / "preset_descriptions.json").read_text(encoding="utf-8"))


def closest(name: str, names: Iterable[str], n: int = 3) -> list[str]:
    """The names most like ``name``: those that contain it or are contained in it, then those spelt alike."""
    key, spelt = name.lower(), {}
    for x in names:
        spelt.setdefault(x.lower(), []).append(x)
    alike = difflib.get_close_matches(key, spelt, n=n)
    parts = [x for x in spelt if x == key or len(key) > 3 and (key in x or (len(x) > 3 and x in key))]
    return [x for low in dict.fromkeys(parts + alike) for x in spelt[low]][:n]


def did_you_mean(name: str, names: Iterable[str], n: int = 3) -> str:
    """``"; did you mean a, b?"``, or nothing where no name is close."""
    close = closest(name, names, n)
    return f"; did you mean {', '.join(close)}?" if close else ""


def preset(name: str) -> dict:
    table = presets()
    key = name.lower()
    if key not in table:
        raise ValueError(f"unknown reverb preset {name!r}{did_you_mean(key, table)} ('soundstage presets' lists "
                         "them all; an impulse response is named by its file)")
    return table[key]


def is_file(spec: str) -> bool:
    """Whether a reverb setting names an impulse-response file rather than a preset."""
    path = Path(spec).expanduser()
    return path.suffix.lower() in FILE_SUFFIXES or (spec.lower() not in presets() and path.is_file())


def search(text: str = "") -> list[str]:
    """Preset names, sorted; with a text those whose name or description contains every word of it."""
    words = text.lower().replace("_", " ").split()
    return [name for name in sorted(presets())
            if all(w in f"{name} {name.replace('_', ' ')} {descriptions()[name].lower()}" for w in words)]
