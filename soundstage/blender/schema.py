"""Schema of sound tags (``obj["sfx"]`` entries) and scene settings (``scene["sfx_settings"]``).

The single source of defaults (NFR-8): every key with its kind, default, allowed values or range,
and the phase that implements it. Used by ``tag.add_sound`` for validation, by ``bake`` to resolve
defaults into the scene file, and by the engine for ``--set`` overrides and for scene files written
without Blender.

Stdlib only (no bpy, no numpy), so both Blender and the venv can import it.
Meaning of each key: docs/spec/tagging.md and docs/spec/signal-model.md.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass

from soundstage import presets

REQUIRED = object()
"""Default marker for keys that must be given."""


@dataclass(frozen=True)
class Field:
    kind: str  # "str", "float", "bool", "int", "vec3", "phase", "str_list", "choice", "frames", "db_list", "ground"
    default: object
    choices: tuple[str, ...] | None = None
    min: float | None = None
    max: float | None = None
    nullable: bool = False
    phase: int = 1


AXES = ("X", "-X", "Y", "-Y", "Z", "-Z")
# Model names; the engine's registries must offer the same names (tests/test_models.py).
DISTANCE_MODELS = ("inverse_clamped", "linear_clamped", "exponential_clamped", "none")
CHANNELS = ("stereo", "5.1", "7.1", "ambisonic")
PANNERS = ("amplitude", "hybrid", "binaural")
PAN_LAWS = ("sine", "power")
QUALITIES = ("standard", "high")
OCCLUSION_MODES = ("obstruction", "occlusion")
PAN_REFERENCES = ("camera", "screen")
REVERB_SEND_LAWS = ("power", "revised", "efx")
GROUNDS = {"snow": 12.5, "moss": 31.5, "soil": 80.0, "grass": 200.0, "gravel": 500.0, "dirt": 2000.0, "asphalt": 20000.0,
           "concrete": 20000.0, "water": 200000.0}
"""Kinds of ground and their effective flow resistivity in kPa s/m2, after the classes A to H of Nordtest ACOU 104
(research/models/ground-reflection.md)."""
RESISTIVITIES = (1.0, 1e6)
"""Limits of a flow resistivity given as a number, kPa s/m2."""
SPEED_AT_20_C, ZERO_C = 343.0, 273.15
"""Speed of sound in dry air at 20 °C in m/s; 0 °C in kelvin."""

SOURCE_KEYS: dict[str, Field] = {
    "sample": Field("str", REQUIRED),
    "id": Field("str", None, nullable=True),
    "muted": Field("bool", False),
    "mode": Field("choice", "loop", choices=("loop", "once", "contact")),
    "frame": Field("frames", None, nullable=True),  # one-shots: a frame or a list of frames
    "frame_gain_db": Field("db_list", None, nullable=True, phase=4),  # one-shots: level of each frame, on top of gain_db
    "end_frame": Field("float", None, nullable=True),
    "contact_with": Field("str", None, nullable=True, phase=4),  # object or collection; None: the ground below
    "contact_level": Field("float", 1.0, min=0.0, max=3.0, phase=4),  # 1: in proportion to the speed; 0: all alike
    "contact_speed": Field("float", None, min=0.001, nullable=True, phase=4),  # m/s at gain_db; None: the fastest
    "contact_min_speed": Field("float", 0.1, min=0.0, phase=4),  # m/s: slower ones are not heard
    "contact_reach": Field("float", None, min=0.0, nullable=True, phase=4),  # m that count as touching; None: by size
    "fade_in": Field("float", None, min=0.0, nullable=True),  # None: 0 (once), 0.05 (loop with frame)
    "fade_out": Field("float", 0.05, min=0.0),
    "loop_phase": Field("phase", "random"),
    "loop_crossfade": Field("float", 0.05, min=0.0),
    "gain_db": Field("float", 0.0, max=60.0),
    "pitch": Field("float", 1.0, min=0.01, max=100.0),
    "group": Field("str", "sfx"),
    "spatial": Field("bool", True),
    "distance_model": Field("choice", "inverse_clamped", choices=DISTANCE_MODELS),
    "ref_distance": Field("float", 1.0, min=1e-6),
    "max_distance": Field("float", None, min=1e-6, nullable=True),
    "rolloff": Field("float", 1.0, min=0.0),
    "bone": Field("str", None, nullable=True, phase=4),  # of the object's armature: the sound follows it
    "offset": Field("vec3", (0.0, 0.0, 0.0)),
    "forward_axis": Field("choice", "-Z", choices=AXES, phase=2),
    "cone_inner_deg": Field("float", 360.0, min=0.0, max=360.0, phase=2),
    "cone_outer_deg": Field("float", 360.0, min=0.0, max=360.0, phase=2),
    "cone_outer_gain_db": Field("float", -12.0, phase=2),
    "cone_size_m": Field("float", None, min=0.001, nullable=True, phase=4),  # width of the source; None: all frequencies
    "doppler": Field("float", 1.0, min=0.0, phase=2),
    "boom_length_m": Field("float", None, min=0.001, nullable=True, phase=4),  # of what flies; None: no sonic boom
    "boom_gap_s": Field("float", None, min=0.0, max=1.0, nullable=True, phase=4),  # between its bangs; 0: computed; None: 0.12 at least
    "boom_db": Field("float", 0.0, max=60.0, phase=4),  # its level, relative to gain_db
    "air_absorption": Field("float", 1.0, min=0.0, phase=2),
    "sync_to_picture": Field("bool", False, phase=2),
    "occlusion": Field("bool", True, phase=3),
    "occlusion_radius": Field("float", 0.25, min=0.0, phase=3),  # source size: least Fresnel radius
    "occlusion_mode": Field("choice", "obstruction", choices=OCCLUSION_MODES, phase=3),
    "ground_reflection": Field("bool", True, phase=4),
    "reverb_send_db": Field("float", None, nullable=True, phase=3),  # None: 0 dB spatial, no send for beds
    "variants": Field("str_list", (), phase=4),
    "gain_jitter_db": Field("float", 0.0, min=0.0, phase=4),
    "pitch_jitter": Field("float", 0.0, min=0.0, phase=4),
    "gain_prop": Field("str", None, nullable=True, phase=4),  # an animated number: dB, added to gain_db
    "pitch_prop": Field("str", None, nullable=True, phase=4),
}

SCENE_SETTINGS: dict[str, Field] = {
    "samples_root": Field("str", "//audio/samples/"),
    "sample_rate": Field("int", 48000, min=8000, max=384000),
    "speed_of_sound": Field("float", None, min=1.0, nullable=True, phase=2),  # None: by air_temperature_c
    "doppler_factor": Field("float", 1.0, min=0.0, phase=2),
    "doppler_level": Field("float", 1.0, min=0.0, max=2.0, phase=4),  # level change of moving sources; 0: none
    "air_absorption": Field("float", 1.0, min=0.0, phase=2),
    "air_temperature_c": Field("float", 20.0, min=-50.0, max=60.0, phase=2),
    "air_humidity_pct": Field("float", 50.0, min=0.0, max=100.0, phase=2),
    "teleport_speed": Field("float", None, min=1.0, nullable=True, phase=2),  # None: 3 x speed_of_sound
    "channels": Field("choice", "stereo", choices=CHANNELS, phase=4),
    "ambisonic_order": Field("int", 1, min=1, max=7, phase=4),  # the file has (order + 1)^2 channels
    "panner": Field("choice", "hybrid", choices=PANNERS),
    "hrtf": Field("str", None, nullable=True, phase=4),  # binaural: a SOFA file; None: the head that comes along
    "pan_law": Field("choice", "sine", choices=PAN_LAWS, phase=2),
    "pan_reference": Field("choice", "screen", choices=PAN_REFERENCES, phase=4),  # camera: ignore the lens
    "screen_edge_deg": Field("float", 16.5, min=1.0, max=29.0, phase=4),  # viewer's angle to the screen edge
    "itd_scale": Field("float", 0.5, min=0.0, max=1.0, phase=2),
    "ild_limit_db": Field("float", 12.0, min=0.0, nullable=True, phase=2),  # hybrid; None: no limit
    "near_ild": Field("float", 0.5, min=0.0, max=1.0, phase=4),  # not amplitude: how much of a head's level difference close by
    "head_shadow": Field("float", 0.5, min=0.0, max=1.0, phase=2),
    "head_radius": Field("float", 0.0875, min=0.01, max=1.0, phase=2),
    "rear_cutoff_hz": Field("float", 6000.0, min=20.0, max=20000.0, nullable=True, phase=2),  # None: no low-pass
    "rear_gain_db": Field("float", -2.0, phase=2),
    "master_gain_db": Field("float", 0.0),
    "substeps": Field("int", 4, min=1, max=64),
    "pad_seconds": Field("float", 3.0, min=0.0),
    "listener": Field("str", None, nullable=True),
    "quality": Field("choice", "standard", choices=QUALITIES, phase=2),
    "occlusion_gain_db": Field("float", -30.0, phase=3),  # through what hides the source
    "occlusion_cutoff_hz": Field("float", 1500.0, min=20.0, max=20000.0, phase=3),
    "reverb": Field("str", None, nullable=True, phase=3),  # EFX preset name or impulse-response file
    "reverb_send_db": Field("float", 0.0, phase=3),
    "reverb_room_rolloff": Field("float", None, min=0.0, nullable=True, phase=3),  # None: the preset's
    "reverb_send_law": Field("choice", "power", choices=REVERB_SEND_LAWS, phase=3),  # efx: room rolloff alone
    "reverb_critical_m": Field("float", None, min=0.1, nullable=True, phase=3),  # None: the environment's own
    "reverb_radius_m": Field("float", None, min=0.0, nullable=True, phase=3),  # None: c T60 / ln(1000)
    "read_speakers": Field("bool", True, phase=3),
    "occlusion_rate": Field("float", 10.0, min=0.0, phase=3),  # visibility samples per second; 0: none
    "occluder_min_size": Field("float", 2.0, min=0.0, phase=3),  # m: smaller objects do not occlude
    "ground": Field("ground", None, choices=tuple(GROUNDS), nullable=True, phase=4),  # what wide, flat meshes are
    "instance_limit": Field("int", 32, min=0, phase=3),
    "cull_db": Field("float", -40.0, max=-1.0, nullable=True, phase=4),  # culling budget per group; None: off
    "detail_voices": Field("int", 64, min=1, nullable=True, phase=4),  # full chain per group; others far field
}

IMPLEMENTED_PHASE = 3
"""Keys with a higher phase are validated and stored, but the engine ignores them (with a warning)."""

IMPLEMENTED_LATER = frozenset({"cull_db", "pan_reference", "screen_edge_deg", "detail_voices", "doppler_level",
                               "variants", "gain_jitter_db", "pitch_jitter", "frame_gain_db", "gain_prop", "pitch_prop",
                               "bone", "contact_with", "contact_level", "contact_speed", "contact_min_speed",
                               "contact_reach", "ground", "ground_reflection", "near_ild", "cone_size_m",
                               "boom_length_m", "boom_gap_s", "boom_db", "channels", "ambisonic_order", "hrtf"})
"""Phase 4 keys that are implemented (Phase 4 items are picked by need, in any order)."""

BAKE_SETTINGS = ("samples_root", "substeps", "pad_seconds", "listener", "read_speakers", "occlusion_rate",
                 "occluder_min_size", "ground", "instance_limit")
"""Scene settings used only by the bake; overriding them at render time changes nothing."""

BAKED_KEYS = ("id", "contact_with", "contact_level", "contact_speed", "contact_min_speed", "contact_reach", "bone",
              "offset", "forward_axis", "occlusion_radius", "gain_prop", "pitch_prop")
"""Source keys whose effect is in the scene file's arrays and frames: a render cannot change them."""


def _is_number(v: object) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def resistivity(ground: object) -> float | None:
    """Flow resistivity in kPa s/m2 of a kind of ground, or of one given by that number; None for what is no
    ground (null, false, 0, "off", ""). ValueError for anything else."""
    if isinstance(ground, str):
        name = ground.strip().lower()
        if name in GROUNDS:
            return GROUNDS[name]
        if name in ("", "off", "none", "null") or switch(name) is False:
            return None
        try:
            ground = float(name)
        except ValueError:
            raise ValueError(f"{ground!r} is neither a kind of ground ({', '.join(GROUNDS)}) nor a flow resistivity in "
                             f"kPa s/m2{presets.did_you_mean(name, GROUNDS)}") from None
    if ground is None or (isinstance(ground, (bool, int, float)) and not ground):
        return None
    low, high = RESISTIVITIES
    if not _is_number(ground) or not low <= ground <= high:
        raise ValueError(f"expected a kind of ground ({', '.join(GROUNDS)}) or a flow resistivity from {low:g} to {high:g} "
                         f"kPa s/m2, got {ground!r}")
    return float(ground)


def _check(key: str, field: Field, value: object) -> str | None:
    """Return an error message for one value, or None if valid."""
    if value is None:
        return None if field.nullable else f"{key}: must not be null"
    kind = field.kind
    if kind == "str" and not isinstance(value, str):
        return f"{key}: expected a string, got {value!r}"
    if kind == "bool" and not isinstance(value, bool):
        return f"{key}: expected true/false, got {value!r}"
    if kind == "choice" and str(value) not in field.choices:  # channels=5.1 in a script is a number
        return f"{key}: {value!r} is not one of {', '.join(field.choices)}"
    if kind == "ground":
        try:
            resistivity(value)
        except ValueError as e:
            return f"{key}: {e}"
    if kind in ("float", "int"):
        if not _is_number(value):
            return f"{key}: expected a number, got {value!r}"
        if kind == "int" and int(value) != value:
            return f"{key}: expected an integer, got {value!r}"
        if field.min is not None and value < field.min:
            return f"{key}: {value} is below the minimum {field.min}"
        if field.max is not None and value > field.max:
            return f"{key}: {value} is above the maximum {field.max}"
    if kind == "vec3":
        if not (isinstance(value, (list, tuple)) and len(value) == 3 and all(_is_number(c) for c in value)):
            return f"{key}: expected three numbers [x, y, z], got {value!r}"
    if kind == "phase":
        if not (value == "random" or (_is_number(value) and value >= 0)):
            return f"{key}: expected \"random\" or seconds >= 0, got {value!r}"
    if kind == "frames":
        if not (_is_number(value) or (isinstance(value, (list, tuple)) and value and all(_is_number(c) for c in value))):
            return f"{key}: expected a frame number or a non-empty list of frame numbers, got {value!r}"
    if kind == "db_list":
        if not (isinstance(value, (list, tuple)) and value and all(_is_number(c) for c in value)):
            return f"{key}: expected a list of levels in dB, got {value!r}"
    if kind == "str_list":
        if not (isinstance(value, (list, tuple)) and all(isinstance(s, str) for s in value)):
            return f"{key}: expected a list of strings, got {value!r}"
    return None


def _validate(entry: dict, fields: dict[str, Field]) -> list[str]:
    errors = [f"unknown key {k!r}{presets.did_you_mean(k, fields)}" for k in entry if k not in fields]
    for key, field in fields.items():
        if key in entry:
            msg = _check(key, field, entry[key])
            if msg:
                errors.append(msg)
        elif field.default is REQUIRED:
            errors.append(f"{key}: required")
    return errors


def validate_source(entry: dict) -> list[str]:
    """Error messages for one tag entry, empty if valid."""
    errors = _validate(entry, SOURCE_KEYS)
    if errors:
        return errors
    if entry.get("mode", "loop") == "once" and entry.get("frame") is None:
        errors.append("frame: required for mode 'once'")
    if entry.get("distance_model") == "linear_clamped" and entry.get("max_distance") is None:
        errors.append("max_distance: required for distance_model 'linear_clamped'")
    if entry.get("max_distance") is not None and entry["max_distance"] < entry.get("ref_distance", 1.0):
        errors.append("max_distance: must not be smaller than ref_distance")
    frame = entry.get("frame")
    if entry.get("mode") == "contact":
        errors += [f"{key}: not for mode 'contact', which finds it out" for key in ("frame", "frame_gain_db")
                   if entry.get(key) is not None]
        return errors
    if isinstance(frame, (list, tuple)) and entry.get("mode", "loop") == "loop":
        errors.append("frame: a list of frames is only allowed for mode 'once'")
    elif entry.get("end_frame") is not None and frame is not None and entry["end_frame"] < (
            min(frame) if isinstance(frame, (list, tuple)) else frame):
        errors.append("end_frame: must not be before frame")
    levels = entry.get("frame_gain_db")
    if levels is not None:
        frames = len(frame) if isinstance(frame, (list, tuple)) else 1
        if entry.get("mode", "loop") != "once":
            errors.append("frame_gain_db: only for mode 'once'")
        elif len(levels) != frames:
            errors.append(f"frame_gain_db: needs one level per frame ({frames}), got {len(levels)}")
    return errors


def resolve_source(entry: dict, default_id: str | None = None) -> dict:
    """Entry with every key filled in. The entry must be valid."""
    out = {}
    for key, field in SOURCE_KEYS.items():
        value = entry.get(key, field.default)
        if isinstance(value, tuple):
            value = list(value)
        out[key] = value
    out["offset"] = [float(c) for c in out["offset"]]
    if isinstance(out["frame"], (list, tuple)):
        order = sorted(range(len(out["frame"])), key=lambda i: out["frame"][i])
        out["frame"] = [float(out["frame"][i]) for i in order]
        if out["frame_gain_db"] is not None:
            out["frame_gain_db"] = [float(out["frame_gain_db"][i]) for i in order]
    if out["id"] is None:
        out["id"] = default_id
    if out["fade_in"] is None:
        out["fade_in"] = 0.05 if (out["mode"] == "loop" and out["frame"] is not None) else 0.0
    return out


def validate_settings(settings: dict) -> list[str]:
    """Error messages for scene settings, empty if valid."""
    errors = _validate(settings, SCENE_SETTINGS)
    reverb = settings.get("reverb")
    if isinstance(reverb, str) and reverb and not presets.is_file(reverb):  # "": none, as null
        try:
            presets.preset(reverb)
        except ValueError as e:
            errors.append(f"reverb: {e}")
    return errors


def resolve_settings(settings: dict) -> dict:
    """Scene settings with every key filled in, and choices as text. The settings must be valid."""
    out = {key: settings.get(key, field.default) for key, field in SCENE_SETTINGS.items()}
    return out | {key: str(out[key]) for key, field in SCENE_SETTINGS.items() if field.kind == "choice"}


def speed_of_sound(settings: dict) -> float:
    """In m/s: what the setting says, otherwise that of air at ``air_temperature_c``."""
    given = settings["speed_of_sound"]
    if given is not None:
        return float(given)
    return SPEED_AT_20_C * math.sqrt((ZERO_C + settings["air_temperature_c"]) / (ZERO_C + 20.0))


def implemented(key: str, field: Field) -> bool:
    """Whether the engine does something with a key."""
    return field.phase <= IMPLEMENTED_PHASE or key in IMPLEMENTED_LATER


def unimplemented(entry: dict, fields: dict[str, Field]) -> list[str]:
    """Keys set to a non-default value that the engine does not implement yet."""
    return [
        key
        for key, field in fields.items()
        if not implemented(key, field) and key in entry and entry[key] != field.default
        and not (isinstance(field.default, tuple) and list(field.default) == entry[key])
    ]


def switch(text: str) -> bool | None:
    """True or false given as text; None if it is neither."""
    return {"true": True, "1": True, "yes": True, "false": False, "0": False, "no": False}.get(text.lower())


def parse_value(key: str, text: str, fields: dict[str, Field] = SCENE_SETTINGS) -> object:
    """Parse a value given as text (``--set key=value``, a String property) into the key's kind."""
    if key not in fields:
        raise ValueError(f"unknown setting {key!r}{presets.did_you_mean(key, fields)}")
    field = fields[key]
    if text.lower() in ("null", "none") and field.nullable:
        return None
    if field.kind in ("float", "int"):
        try:
            return float(text) if field.kind == "float" else int(text)
        except ValueError:
            what = "a number" if field.kind == "float" else "a whole number"
            raise ValueError(f"{key}: expected {what}, got {text!r}") from None
    if field.kind == "bool":
        if switch(text) is None:
            raise ValueError(f"{key}: expected true/false, got {text!r}")
        return switch(text)
    if field.kind in ("frames", "db_list", "vec3", "str_list", "phase", "ground"):
        try:
            return json.loads(text)
        except ValueError:
            if field.kind == "str_list":  # as the panel shows it: "step 1.wav; step 2.wav"
                return [part.strip() for part in text.split(";") if part.strip()]
            return text  # "random", "grass"; anything else fails the validation
    return text
