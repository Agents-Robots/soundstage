"""What an earlier bake of the same shot has worked out, for a bake that is to keep it (``--keep-motion``).

Positions, visibility, contacts and animated values take a pass through the shot. When only the sounds
have changed, their files, levels and surroundings, the last scene file still holds them. ``motion`` compares
all that they depend on and that can be read without the pass, and hands them to the new sources. Whether
something moves in another way than before it cannot know: that is for the one who asks for it.
"""

from __future__ import annotations

import json
from pathlib import Path

from soundstage.blender import animated, contacts, emitters, schema

SHOT = {"scene": "it was of another scene", "blend_file": "it was of another file",
        "time": "the frames, the frame rate or the sampling have changed", "units": "the unit scale has changed"}
"""Entries of the scene file that have to be the same, and what to say if they are not."""
SETTINGS = ("listener", "occlusion_rate", "occluder_min_size", "ground", "cull_db", "detail_voices")
"""Scene settings that positions, visibility and the ground depend on, besides those of the speed of sound."""
LEVELS = ("contact_level", "contact_speed")
"""Baked source keys that need no new pass: the scene file has the speeds of the contacts."""


def motion(folder: Path, manifest: dict, sources: list[dict], owners: list[emitters.Emitter]) -> tuple[dict | None, str]:
    """What the scene file in ``folder`` says about its motion (``listener``, ``occlusion``, ``ground``,
    ``motion``), if it fits the start ``manifest`` of a new one and the new ``sources``; otherwise None and
    why not. The sources get their tracks and contacts from it; those without contacts leave ``sources`` and
    ``owners``."""
    try:
        old = json.loads((folder / "scene.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None, "there is no earlier bake"
    if why := _another_shot(old, manifest, folder):
        return None, why
    before = {s["id"]: s for s in old["sources"] + old["motion"]["sources"]}
    for source, em in zip(sources, owners):
        if source["id"] not in before:
            return None, f"{source['id']} was not in it"
        if key := _differs(source, em, before[source["id"]]):
            return None, f"{key} of {source['id']} has changed"
    for i in reversed(range(len(sources))):
        if not _take(sources[i], before[sources[i]["id"]]):
            del sources[i], owners[i]
    return {"listener": old["listener"], "occlusion": old["occlusion"], "ground": old["ground"],
            "motion": {**old["motion"], "sources": list(before.values())}}, ""


def _another_shot(old: dict, manifest: dict, folder: Path) -> str | None:
    known = "continued" in old.get("motion", {}) and "ground" in old and \
        all(schema.SOURCE_KEYS.keys() <= s.keys() for s in old["sources"])
    if not known or any(old[key] != manifest[key] for key in ("format", "version", "generator")) \
            or not (folder / old["arrays"]).is_file():
        return "the earlier bake was made by another version"
    for key, why in SHOT.items():
        if old[key] != manifest[key]:
            return why
    if schema.speed_of_sound(old["settings"]) != schema.speed_of_sound(manifest["settings"]):
        return "the speed of sound has changed"
    return next((f"the setting {key} has changed" for key in SETTINGS
                 if old["settings"].get(key) != manifest["settings"][key]), None)


def _differs(source: dict, em: emitters.Emitter, old: dict) -> str | None:
    """The first key of a source whose effect is baked and is not that of ``old``."""
    if source["object"] != old["object"]:
        return "object"
    for key in schema.BAKED_KEYS:
        if key not in LEVELS and json.loads(json.dumps(source[key])) != old[key]:
            return key
    if source["mode"] == "contact" and "contacts" not in old:
        return "mode"
    if source["spatial"] and old["track"] is None:
        return "spatial"
    if source["occlusion"] and not old["occlusion"]:
        return "occlusion"
    return "volume or pitch" if animated.paths(em, source) != old.get("animated", []) else None


def _take(source: dict, old: dict) -> bool:
    """Give a source what was measured for it. False if it has nothing to play at."""
    source["track"] = old["track"] if source["spatial"] else None
    source.update({key: old[key] for key in ("automation", "animated") if key in old})
    if source["mode"] == "contact" and old["frame"]:
        contacts.write(source, old["frame"], old["contacts"])
    return source["mode"] != "contact"
