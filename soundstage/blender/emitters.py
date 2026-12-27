"""Where sources come from in a Blender scene, and where they are at each baked sample.

- Tags on objects in the view layer (``obj["sfx"]``, docs/spec/tagging.md).
- Native Speaker objects (FR-8): sound file, volume and pitch (both may be animated: animated.py),
  reference/maximum distance, attenuation, cone, mute; each unmuted NLA sound strip is a trigger frame.
  The scene's audio distance model picks the distance law. Custom properties named after the tag keys
  override the mapping (``sfx_group``, ``sfx_reverb_send_db``; ``sfx_loop`` for a loop), as does
  ``sfx_speaker``, a dict of tag keys.
- Tags inside instances (FR-9): collection instances and geometry-nodes instances found through the
  depsgraph at the scene's current frame, one source per instance; at most ``instance_limit`` per
  tagged object, keeping those that come closest to the camera. A geometry-nodes instance that is
  not generated at some later sample keeps its last position there (the bake warns).

Runs inside Blender (bpy, Blender's numpy). Model and choices: research/models/blender-integration.md.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix

from soundstage import changes, presets
from soundstage.blender import schema, tag, util

NO_ID = 2 ** 31 - 1  # unused persistent-id component

DISTANCE_MODELS = {
    "INVERSE": "inverse_clamped", "INVERSE_CLAMPED": "inverse_clamped",
    "LINEAR": "linear_clamped", "LINEAR_CLAMPED": "linear_clamped",
    "EXPONENT": "exponential_clamped", "EXPONENT_CLAMPED": "exponential_clamped",
    "NONE": "none",
}
LOOP_PROP = "sfx_loop"
SPEAKER_PROPS = [LOOP_PROP, *(f"sfx_{key}" for key in schema.SOURCE_KEYS)]
ANIMATED_FIELDS = {"volume": "gain_db", "pitch": "pitch"}
OTHER_PROPS = {"sfx_speaker", "sfx_occluder", "sfx_ground", "sfx_settings"}


@dataclass
class Emitter:
    """One place sound comes from: an object, or an object inside an instance."""

    label: str  # object name, or "instancer/object" (and "#id" for geometry-nodes instances)
    obj: object  # original object carrying the tag or the speaker data
    instancer: object | None = None  # instancing object (collection-instance empty or geometry-nodes object)
    pid: tuple | None = None  # persistent id (geometry-nodes instances)
    fast: bool = True  # collection-instance empty: matrix by formula; otherwise from the depsgraph lookup
    entries: list = field(default_factory=list)  # (index, entry) of its tags
    problems: list[str] = field(default_factory=list)  # found while reading it (a misspelt property)
    animated: list[str] = field(default_factory=list)  # fields of a speaker's data that change over the shot
    last: Matrix | None = None  # latest matrix from the lookup, held where the instance is missing
    missing: int = 0  # lookups that did not find the instance (it is not generated at that frame)

    def matrix(self, depsgraph, lookup: dict | None) -> Matrix:
        if self.instancer is None:
            return self.obj.evaluated_get(depsgraph).matrix_world
        if self.fast:
            coll = self.instancer.instance_collection
            inner = Matrix.Translation(-coll.instance_offset) @ self.obj.matrix_world
            return self.instancer.evaluated_get(depsgraph).matrix_world @ inner
        found = lookup.get((self.instancer.name, self.pid))
        if found is None:  # geometry nodes no longer generate this instance (e.g. fewer points now)
            self.missing += 1
            return self.last
        self.last = found
        return found


def rig_of(obj) -> object | None:
    """The armature whose bone a sound on ``obj`` can name: the object itself, the one that deforms it or
    the nearest among its parents."""
    if obj.type == "ARMATURE":
        return obj
    rig = obj.find_armature() if obj.type == "MESH" else None
    while rig is None and (obj := obj.parent) is not None:
        rig = obj if obj.type == "ARMATURE" else None
    return rig


def bone_problem(obj, bone: str | None) -> str | None:
    """What is wrong with the bone that a sound on ``obj`` names."""
    if bone is None:
        return None
    rig = rig_of(obj)
    if rig is None:
        return f"bone: {obj.name} is no armature, and none deforms it or is among its parents"
    if bone not in rig.pose.bones:
        return f"bone: {rig.name} has no bone {bone!r}{presets.did_you_mean(bone, rig.pose.bones.keys())}"
    return None


class Places:
    """Where the emitters are at the sample at which ``depsgraph`` stands, each found once."""

    def __init__(self, owners: list[Emitter]):
        self.generated = {(e.instancer.name, e.pid) for e in owners if e.instancer is not None and not e.fast}
        self.depsgraph = self.lookup = None
        self.known: dict[tuple, Matrix] = {}

    def step(self, depsgraph) -> None:
        self.depsgraph, self.known = depsgraph, {}
        self.lookup = instance_lookup(depsgraph, self.generated) if self.generated else None

    def of(self, em: Emitter, bone: str | None = None) -> Matrix:
        """The world matrix of an emitter, or of a bone of its armature: from the head, with Y along it."""
        found = self.known.get((id(em), bone))
        if found is None:
            if bone is None:
                found = em.matrix(self.depsgraph, self.lookup)
            else:
                rig = rig_of(em.obj).evaluated_get(self.depsgraph)
                found = self.copy(em) @ rig.matrix_world @ rig.pose.bones[bone].matrix
            self.known[id(em), bone] = found
        return found

    def copy(self, em: Emitter) -> Matrix:
        """From where the object of an emitter is to where its copy in an instance is."""
        if em.instancer is None:
            return Matrix()
        return self.of(em) @ em.obj.evaluated_get(self.depsgraph).matrix_world.inverted_safe()


def view_layer_objects(scene) -> list:
    """Objects in collections that are not excluded from the view layer. Walks the layer collections
    rather than ``view_layer.objects``, which misses objects that a ``--run`` script has just created
    until the depsgraph is evaluated."""
    layer = bpy.context.view_layer if bpy.context.view_layer and bpy.context.scene == scene else scene.view_layers[0]
    names: set[str] = set()

    def walk(lc) -> None:
        if lc.exclude:
            return
        names.update(o.name for o in lc.collection.objects)
        for child in lc.children:
            walk(child)

    walk(layer.layer_collection)
    return [o for o in sorted(scene.objects, key=lambda o: o.name) if o.name in names]


def tagged_objects(scene) -> list[Emitter]:
    out = []
    for obj in view_layer_objects(scene):
        entries = list(enumerate(tag.get_sounds(obj)))
        if entries:
            out.append(Emitter(obj.name, obj, entries=entries))
    return out


def speaker_properties(obj) -> tuple[dict, list[str]]:
    """Tag keys from the custom properties ``sfx_<key>`` of a Speaker object or its data (the object's
    count more), and what is wrong with them. Values may be text, as Blender's dialog offers it."""
    entry, problems = {}, []
    for holder in (obj.data, obj):
        for prop in holder.keys():
            if not prop.startswith("sfx_") or prop in OTHER_PROPS:
                continue
            value = tag._plain(holder[prop])
            if prop not in SPEAKER_PROPS:
                problems.append(f"unknown property {prop!r}{presets.did_you_mean(prop, SPEAKER_PROPS)}")
                continue
            key = "mode" if prop == LOOP_PROP else prop[len("sfx_"):]
            kind = "bool" if prop == LOOP_PROP else schema.SOURCE_KEYS[key].kind
            if kind == "bool" and value in (0, 1):  # an Integer property used as a switch
                value = bool(value)
            if prop == LOOP_PROP:
                value = schema.switch(value) if isinstance(value, str) else value
                if not isinstance(value, bool):
                    problems.append(f"{prop}: expected true/false, got {holder[prop]!r}")
                value = "loop" if value else "once"
            elif isinstance(value, str):
                try:
                    value = schema.parse_value(key, value, schema.SOURCE_KEYS)
                except ValueError as e:
                    problems.append(f"sfx_{e}")
                    continue
            entry[key] = value
    overrides = tag._plain(obj.get("sfx_speaker"))
    if isinstance(overrides, str):  # a JSON string, as accepted for obj["sfx"]
        try:
            overrides = json.loads(overrides)
        except ValueError:
            pass
    if isinstance(overrides, dict):
        entry = {**overrides, **entry}
    elif overrides is not None:
        problems.append("sfx_speaker: expected a dict of tag keys, for example {\"mode\": \"loop\"}")
    return entry, problems


def speaker_muted(obj) -> bool:
    """Whether a speaker is left out of the mix: Blender's own mute, unless ``sfx_muted`` says otherwise."""
    return bool(speaker_properties(obj)[0].get("muted", obj.data.muted))


def strip_frames(obj) -> tuple[list[float], bool]:
    """Start frames of a speaker's unmuted NLA sound strips, and whether a strip repeats or is stretched."""
    strips = [s for track in (obj.animation_data.nla_tracks if obj.animation_data else ()) if not track.mute
              for s in track.strips if s.type == "SOUND" and not s.mute]
    return sorted(float(s.frame_start) for s in strips), any(s.repeat != 1.0 or abs(s.scale - 1.0) > 1e-3 for s in strips)


def speaker_plays(obj, scene, overrides: dict) -> dict:
    """The tag keys that say when a speaker plays, from its strips: once at each of them or, with ``mode``
    "loop" in ``overrides`` (its custom properties), all the time or from the first strip on. With "contact"
    its strips say nothing."""
    frames, _ = strip_frames(obj)
    if overrides.get("mode") == "contact":
        return {"mode": "contact"}
    if overrides.get("mode") != "loop":
        return {"mode": "once", "frame": frames or None}
    # Blender puts the strip of a new speaker at the current frame: at the start, it means "always"
    if not frames or frames[0] <= scene.frame_start:
        return {"mode": "loop", "frame": None}
    return {"mode": "loop", "frame": frames[0], "loop_phase": 0.0}


def speaker_data(obj, scene) -> dict:
    """The tag keys that Blender's own fields of a Speaker object stand for, without its sound and times."""
    spk = obj.data
    unlimited = spk.distance_max >= 1e30
    model = DISTANCE_MODELS.get(scene.audio_distance_model, "inverse_clamped")
    if model == "linear_clamped" and unlimited:
        model = "inverse_clamped"
    ref = max(float(spk.distance_reference), 1e-3)
    return {
        "gain_db": round(20 * math.log10(max(spk.volume, 1e-6)), 3),
        "pitch": float(spk.pitch),
        "ref_distance": ref,
        "rolloff": float(spk.attenuation),
        "distance_model": model,
        "cone_inner_deg": float(spk.cone_angle_inner),
        "cone_outer_deg": float(spk.cone_angle_outer),
        "cone_outer_gain_db": round(20 * math.log10(max(spk.cone_volume_outer, 1e-6)), 3),
        "forward_axis": "-Z",
        **({} if unlimited else {"max_distance": max(float(spk.distance_max), ref)}),
    }


def speaker_animated(obj, overrides: dict) -> list[str]:
    """Which of a speaker's own fields ``volume`` and ``pitch`` are animated, apart from those whose place
    ``overrides`` (its custom properties) takes."""
    return [name for name, key in ANIMATED_FIELDS.items() if key not in overrides and util.animation_of(obj.data, name)]


def speaker_entry(obj, scene, sound_dir: Path,
                  sounds: list[changes.Change]) -> tuple[dict | None, list[str], list[str]]:
    """Tag entry for a Speaker object (None if it plays nothing), the problems of its custom properties,
    and warnings. Of a muted one that ``sounds`` does not turn on, only its names."""
    spk, warnings = obj.data, []
    overrides, problems = speaker_properties(obj)
    names = {"id": f"{obj.name}:speaker", "group": schema.SOURCE_KEYS["group"].default,
             **{k: v for k, v in overrides.items() if k in ("id", "group")}}
    muted = {"muted": overrides.pop("muted", spk.muted)}
    if changes.apply(muted, sounds, names["id"], names["group"], obj.name)["muted"]:
        return {**names, "sample": "-", "muted": True}, [], warnings
    if spk.sound is None:
        return None, [], [f"speaker {obj.name} has no sound (choose one in its Object Data properties), skipped"]
    frames, stretched = strip_frames(obj)
    looped, touches = (overrides.get("mode") == mode for mode in ("loop", "contact"))
    if not frames and not looped and not touches and "frame" not in overrides:
        return None, problems, [f"speaker {obj.name}: no unmuted sound strip in the NLA editor says when it plays, "
                                "skipped (custom property sfx_loop: plays all the time)"]
    sound = spk.sound
    if sound.packed_file is not None:
        sound_dir.mkdir(parents=True, exist_ok=True)
        path = sound_dir / f"{bpy.path.clean_name(sound.name)}{Path(bpy.path.basename(sound.filepath)).suffix or '.wav'}"
        path.write_bytes(sound.packed_file.data)
    else:
        path = Path(util.absolute(sound.filepath))
    entry = {"sample": str(path), **speaker_plays(obj, scene, overrides), **speaker_data(obj, scene)}
    if "max_distance" not in entry and scene.audio_distance_model.startswith("LINEAR"):
        warnings.append(f"speaker {obj.name}: linear distance model without a maximum distance; inverse used")
    if looped and isinstance(overrides.get("frame"), list) and overrides["frame"]:
        overrides["frame"] = overrides["frame"][0]  # one-shot frames: it starts at the first
    if spk.volume_min > 0 or spk.volume_max < 1:
        warnings.append(f"speaker {obj.name}: volume_min/volume_max are not used")
    if stretched and not touches:
        warnings.append(f"speaker {obj.name}: repeat and scale of its NLA strip are not used; the sound "
                        + ("loops at its own speed" if looped else "plays once per strip, at its own speed "
                           "(custom property sfx_loop: repeats it)"))
    animated = speaker_animated(obj, overrides)
    for name, key in ANIMATED_FIELDS.items():
        if name in animated:
            entry[key] = schema.SOURCE_KEYS[key].default  # animated.py has the rest
        elif util.animation_of(spk, name):
            warnings.append(f"speaker {obj.name}: its {name} is animated, but its custom property sfx_{key} takes the place "
                            "of the animation")
    return {**names, **entry, **overrides}, problems, warnings


def speakers(scene, sound_dir: Path, sounds: list[changes.Change] = ()) -> tuple[list[Emitter], list[str]]:
    """The Speaker objects, with their packed sounds written to ``sound_dir``. ``sounds``: changes that may
    turn on muted ones."""
    out, warnings = [], []
    for obj in view_layer_objects(scene):
        if obj.type != "SPEAKER":
            continue
        entry, problems, w = speaker_entry(obj, scene, sound_dir, sounds)
        warnings += w
        if entry is not None or problems:
            entries = [] if entry is None else [(0, entry)]
            out.append(Emitter(obj.name, obj, entries=entries, problems=problems,
                               animated=speaker_animated(obj, speaker_properties(obj)[0])))
    return out, warnings


def instance_key(inst) -> tuple:
    """Instancer and persistent id: identifies an instance without reading ``inst.object``, which
    leaks about 125 bytes per read in Blender 5.2 (per-sample walks over large scenes add up to GB)."""
    return (inst.parent.original.name, tuple(inst.persistent_id))


def instances(scene, limit: int, sample_frames: list[float], scale: float) -> tuple[list[Emitter], list[str]]:
    """Tagged objects inside instances, at most ``limit`` per tagged object (closest to the camera)."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    found: dict[str, list[Emitter]] = {}
    for inst in depsgraph.object_instances:
        if not inst.is_instance or inst.parent is None:
            continue
        orig = inst.object.original
        parent = inst.parent.original
        if parent == orig:
            continue  # another geometry type of the object itself (e.g. mesh plus curves), not a copy
        entries = list(enumerate(tag.get_sounds(orig)))
        if not entries:
            continue
        pid = tuple(inst.persistent_id)
        top_level = len(pid) > 1 and pid[1] == NO_ID  # not nested inside another instance
        fast = top_level and parent.instance_type == "COLLECTION" and parent.instance_collection is not None and \
            orig.name in parent.instance_collection.all_objects
        label = f"{parent.name}/{orig.name}" + ("" if fast else "#" + ".".join(str(i) for i in pid if i != NO_ID))
        found.setdefault(orig.name, []).append(Emitter(label, orig, parent, pid, fast, entries,
                                                       last=None if fast else inst.matrix_world.copy()))
    warnings = []
    chosen = []
    for name, ems in sorted(found.items()):
        if limit and len(ems) > limit:
            dist = closest_approach(scene, ems, sample_frames, scale)
            keep = sorted(np.argsort(dist)[:limit])
            warnings.append(f"{len(ems)} instances of tagged object {name}; kept the {limit} closest to the camera "
                            "(scene setting instance_limit)")
            ems = [ems[i] for i in keep]
        chosen += sorted(ems, key=lambda e: e.label)
    for e in chosen:
        e.missing = 0  # count only the bake's own lookups
    return chosen, warnings


def instance_lookup(depsgraph, keys: set) -> dict:
    """World matrices of the requested geometry-nodes instances at the current frame."""
    out, parents = {}, {k[0] for k in keys}
    for inst in depsgraph.object_instances:
        if inst.is_instance and inst.parent is not None and inst.parent.original.name in parents:
            key = instance_key(inst)
            if key in keys:
                out[key] = inst.matrix_world.copy()
    return out


def closest_approach(scene, ems: list[Emitter], sample_frames: list[float], scale: float) -> np.ndarray:
    keys = {(e.instancer.name, e.pid) for e in ems if not e.fast}
    best = np.full(len(ems), np.inf)
    for f in sample_frames:
        util.set_frame(scene, f)
        dg = bpy.context.evaluated_depsgraph_get()
        cam = scene.camera.evaluated_get(dg).matrix_world.translation if scene.camera else None
        if cam is None:
            continue
        lookup = instance_lookup(dg, keys) if keys else None
        for i, e in enumerate(ems):
            d = (e.matrix(dg, lookup).translation - cam).length * scale
            best[i] = min(best[i], d)
    return best


def sample_frames(frame_start: int, frame_end: int, count: int = 30) -> list[float]:
    return [float(f) for f in np.unique(np.round(np.linspace(frame_start, frame_end, count)))]
