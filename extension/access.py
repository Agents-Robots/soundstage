"""The settings of sounds and scenes where the engine reads them: tags on objects (``obj["sfx"]``), the fields and
``sfx_`` properties of Speaker objects, ``scene["sfx_settings"]``.

The panels keep nothing of their own, so the command line makes the same mix of the same file. A value that
was never set reads as the engine's default. Formats: docs/spec/tagging.md.
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass

import bpy
from mathutils import Vector

from soundstage.blender import animated, contacts, emitters, schema, tag
from soundstage.levels import distance_gain

SPEAKER = -1
"""Index of the sound that a Speaker object plays itself; the entries of a tag count from 0."""
UNLIMITED = 3.402823466e38
"""A speaker's maximum distance when it has none (the largest 32-bit number)."""


@dataclass(frozen=True)
class Sound:
    """One sound of an object: an entry of its tag, or the speaker's own (``index`` is ``SPEAKER``)."""

    obj: object
    index: int

    @property
    def is_speaker(self) -> bool:
        return self.index == SPEAKER


def sounds(obj) -> list[Sound]:
    """All sounds of an object, a speaker's own first."""
    own = [Sound(obj, SPEAKER)] if obj.type == "SPEAKER" else []
    return own + [Sound(obj, i) for i in range(len(tag.get_sounds(obj)))]


def active(obj) -> Sound | None:
    """The sound whose settings the panel shows."""
    found = sounds(obj)
    return found[min(obj.soundstage.active, len(found) - 1)] if found else None


def editable(obj) -> bool:
    """Whether a change to the object's sounds stays in the file. An object linked from another file cannot
    be changed, and an overridden one loses new custom properties when the file is saved."""
    return obj.is_editable and obj.override_library is None


def values(sound: Sound) -> dict:
    """The keys that are set; for a speaker with those that its own fields stand for."""
    if not sound.is_speaker:
        entries = tag.get_sounds(sound.obj)
        return entries[sound.index] if sound.index < len(entries) else {}
    scene, given = bpy.context.scene, emitters.speaker_properties(sound.obj)[0]
    spk = sound.obj.data
    own = {"sample": spk.sound.filepath if spk.sound else "", "muted": spk.muted,
           **emitters.speaker_plays(sound.obj, scene, given), **emitters.speaker_data(sound.obj, scene)}
    return {**own, **given}


def default(key: str) -> object:
    value = schema.SOURCE_KEYS[key].default
    return "" if value is schema.REQUIRED else value


def read(sound: Sound, key: str) -> object:
    return values(sound).get(key, default(key))


def name(sound: Sound) -> str:
    """How reports call a sound."""
    return read(sound, "id") or f"{sound.obj.name}:{'speaker' if sound.is_speaker else sound.index}"


def frames(sound: Sound) -> list[float]:
    """The frames at which a sound starts; none for one that repeats or finds them out."""
    given = values(sound)
    at = given.get("frame")
    if at is None or given.get("mode", default("mode")) != "once":
        return []
    return at if isinstance(at, list) else [at]


def write(sound: Sound, key: str, value: object) -> None:
    """Set one key; None takes it back to the default."""
    before = frames(sound)
    put(sound, key, value)
    if key in ("mode", "frame", "frame_gain_db"):
        keep_levels(sound, before)


def keep_levels(sound: Sound, before: list[float]) -> None:
    """After a change of the frames, which were ``before``: every frame keeps its level, a new one has 0 dB."""
    levels = values(sound).get("frame_gain_db")
    if isinstance(levels, list):
        level = dict(zip(before, levels))
        put(sound, "frame_gain_db", [level.get(f, 0.0) for f in frames(sound)] or None)


def put(sound: Sound, key: str, value: object) -> None:
    if sound.is_speaker:
        write_speaker(sound.obj, key, value)
        return
    entries = tag.get_sounds(sound.obj)
    if sound.index >= len(entries):
        return
    entry = entries[sound.index]
    if value is None:
        entry.pop(key, None)
    else:
        entry[key] = value
    complete(entry, key)
    sound.obj[tag.PROP] = entries


def complete(entry: dict, changed: str) -> None:
    """Make an entry valid again after a change of one key: what another key now needs or forbids."""
    if changed == "mode":
        if entry["mode"] == "once" and entry.get("frame") is None:
            entry["frame"] = [float(bpy.context.scene.frame_current)]
        elif entry["mode"] != "once":
            entry.pop("frame", None)
        entry.pop("end_frame", None)
    if entry.get("distance_model") == "linear_clamped" and entry.get("max_distance") is None:
        entry["max_distance"] = 100.0
    if entry.get("max_distance") is not None:
        near = entry.get("ref_distance", default("ref_distance"))
        if entry["max_distance"] < near:
            entry["max_distance" if changed == "ref_distance" else "ref_distance"] = \
                near if changed == "ref_distance" else entry["max_distance"]


def _decibels_to_volume(gain_db: float) -> float | None:
    """A gain as a speaker's volume, which goes up to 1."""
    return 10.0 ** (gain_db / 20.0) if gain_db <= 0 else None


def _within(low: float, high: float):
    return lambda value: value if low <= value <= high else None


FIELDS = {
    "muted": ("muted", lambda v: v),
    "gain_db": ("volume", _decibels_to_volume),
    "pitch": ("pitch", _within(0.1, 10.0)),
    "ref_distance": ("distance_reference", lambda v: v),
    "max_distance": ("distance_max", lambda v: UNLIMITED if v is None else v),
    "rolloff": ("attenuation", lambda v: v),
    "cone_inner_deg": ("cone_angle_inner", lambda v: v),
    "cone_outer_deg": ("cone_angle_outer", lambda v: v),
    "cone_outer_gain_db": ("cone_volume_outer", _decibels_to_volume),
}
"""Keys that a speaker has a field for: its name, and the value to put there (None: it cannot hold it)."""


def write_speaker(obj, key: str, value: object) -> None:
    """Set one key of a speaker: in Blender's own field if it has one that can hold the value and no
    ``sfx_`` property overrides it, else as such a property."""
    spk, prop = obj.data, f"sfx_{key}"
    if key == "sample":
        spk.sound = sound = bpy.data.sounds.load(bpy.path.abspath(value), check_existing=True) if value else None
        if sound is not None and sound.is_editable:
            sound.filepath = relative(sound.filepath)
        return
    if key == "mode":
        for name in ("sfx_mode", "sfx_frame", "sfx_end_frame"):
            forget(obj, name)
        if value == "contact":
            forget(obj, emitters.LOOP_PROP)
            obj["sfx_mode"] = value
        else:
            obj[emitters.LOOP_PROP] = value == "loop"
        if value == "once" and not emitters.strip_frames(obj)[0]:
            obj["sfx_frame"] = [float(bpy.context.scene.frame_current)]
        return
    if key in FIELDS and key not in emitters.speaker_properties(obj)[0]:
        name, convert = FIELDS[key]
        held = convert(value)
        if held is not None and spk.is_editable:
            setattr(spk, name, held)
            if key == "ref_distance" and spk.distance_max < held:
                spk.distance_max = held
            return
    if value is None and key != "frame":
        forget(obj, prop)
        if key == "max_distance" and spk.is_editable:
            spk.distance_max = UNLIMITED
    else:
        obj[prop] = value  # "frame" None: since before the shot, whatever its strip says
    if key == "distance_model" and value == "linear_clamped" and read(Sound(obj, SPEAKER), "max_distance") is None:
        write_speaker(obj, "max_distance", 100.0)


def forget(obj, prop: str) -> None:
    """Remove an ``sfx_`` property wherever a speaker can have it."""
    for holder in (obj, obj.data):
        if prop in holder and holder.is_editable:
            del holder[prop]
    together = tag._plain(obj.get("sfx_speaker"))
    if isinstance(together, dict) and together.pop(prop.removeprefix("sfx_"), None) is not None:
        obj["sfx_speaker"] = together


def add(obj, sample: str, **keys) -> Sound:
    """Append a sound to an object's tag and make it the active one."""
    entries = [*tag.get_sounds(obj), {"sample": sample, **keys}]
    obj[tag.PROP] = entries
    found = sounds(obj)
    obj.soundstage.active = len(found) - 1
    return found[-1]


def remove(sound: Sound) -> None:
    """Take a sound off its object. A speaker keeps its place and settings and loses its file."""
    if sound.is_speaker:
        sound.obj.data.sound = None
        return
    entries = tag.get_sounds(sound.obj)
    del entries[sound.index]
    if entries:
        sound.obj[tag.PROP] = entries
    else:
        tag.clear_sounds(sound.obj)
    sound.obj.soundstage.active = max(sound.obj.soundstage.active - 1, 0)


def problems(sound: Sound) -> list[str]:
    """What the bake would refuse."""
    given = values(sound)
    if not sound.is_speaker:
        return schema.validate_source(given) + _missing(sound, given)
    wrong = emitters.speaker_properties(sound.obj)[1]
    if not given["sample"] or given["muted"]:
        return wrong
    return (wrong + schema.validate_source({k: v for k, v in given.items() if v is not None or k != "frame"})
            + _missing(sound, given))


def _missing(sound: Sound, given: dict) -> list[str]:
    """What a sound names and that is not there. What is only shown as part of an instanced collection may
    have the animated properties on the object that shows it."""
    names = {key: given.get(key, default(key)) for key in ("mode", "bone", "contact_with")}
    wrong = [] if any(not isinstance(n, str | None) for n in names.values()) else contacts.problems(sound.obj, names)
    if sound.obj.name not in bpy.context.scene.objects:
        return wrong
    return wrong + [f"{key}: {name!r} is no number on this object, its data or its parents" for key in animated.PROPS
                    if isinstance(name := given.get(key), str) and name and changing(sound.obj, name) is None]


def changing(obj, name: str | None) -> tuple[object, str] | None:
    """The data-block and path of the number that changes the volume or pitch of a sound of ``obj``."""
    try:
        return animated.find(name, obj) if name else None
    except ValueError:
        return None


def has(obj, key: str, value: object) -> bool:
    """Whether a sound on ``obj`` can have a setting that another object's has: what it names may be missing."""
    if key == "bone":
        return emitters.bone_problem(obj, value) is None
    return key not in animated.PROPS or changing(obj, value) is not None


def animate(sound: Sound, key: str) -> str:
    """Give the object a custom property that changes the volume or pitch of the sound from now on: its name."""
    obj, what = sound.obj, animated.PROPS[key]
    first, low, high, about = {"gain": (0.0, -40.0, 12.0, "Change of the volume in dB; 0: none"),
                               "pitch": (1.0, 0.25, 4.0, "Speed and pitch of the sound; 1: as it is, 2: an octave higher")}[what]
    word = {"gain": "sound_volume", "pitch": "sound_pitch"}[what]
    name = next(n for n in (word, *(f"{word}_{i}" for i in range(2, 1000))) if n not in obj)
    obj[name] = first
    obj.id_properties_ui(name).update(default=first, soft_min=low, soft_max=high, description=about,
                                      **({"min": 0.0} if what == "pitch" else {}))
    write(sound, key, name)
    return name


def read_scene(scene, key: str) -> object:
    return tag.get_scene_settings(scene).get(key, schema.SCENE_SETTINGS[key].default)


def speed_of_sound(scene) -> float:
    return schema.speed_of_sound({key: read_scene(scene, key) for key in ("speed_of_sound", "air_temperature_c")})


def write_scene(scene, key: str, value: object) -> None:
    """Set one scene setting; None is a value of its own here ("off") where the default is another."""
    settings = tag.get_scene_settings(scene)
    if value is None and schema.SCENE_SETTINGS[key].default is None:
        settings.pop(key, None)
    else:
        settings[key] = value
    if settings:
        scene[tag.SETTINGS_PROP] = settings
    elif tag.SETTINGS_PROP in scene:
        del scene[tag.SETTINGS_PROP]


def relative(path: str) -> str:
    """A path as it is stored: from the .blend's folder (``//``) where that is possible, so that a project can
    be moved as a whole, also to another system: with ``/`` between folders on Windows too."""
    if not path or path.startswith("//") or not bpy.data.filepath or not os.path.isabs(path):
        return path
    try:
        return bpy.path.relpath(path).replace(os.sep, "/")
    except ValueError:  # another drive on Windows
        return path


def level_at_camera(sound: Sound, scene) -> tuple[float, float] | None:
    """Distance from the camera in metres and the gain there in dB, at the current frame."""
    if scene.camera is None or not read(sound, "spatial"):
        return None
    given = {key: read(sound, key) for key in ("offset", "distance_model", "ref_distance", "max_distance", "rolloff")}
    here, bone = sound.obj.matrix_world, read(sound, "bone")
    if bone and emitters.bone_problem(sound.obj, bone) is None:
        rig = emitters.rig_of(sound.obj)
        here = rig.matrix_world @ rig.pose.bones[bone].matrix
    place = here @ Vector(given.pop("offset"))
    distance = (place - scene.camera.matrix_world.translation).length * scene.unit_settings.scale_length
    gain = float(distance_gain(distance, *given.values()))
    return distance, 20.0 * math.log10(gain) if gain > 0 else -math.inf
