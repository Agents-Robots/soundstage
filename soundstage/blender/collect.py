"""What is to be heard in a scene: its settings, its sources, and what is wrong or doubtful about them.

``read_settings`` and ``collect_sources`` check what the tags, speakers and scene settings say, fill in
the defaults and find the sound files; they exit with every error at once. ``hints`` says what may not be
meant, ``nothing_to_hear`` what to do about a scene without sounds. Texts: docs/spec/cli.md, "Warnings and
hints".
"""

from __future__ import annotations

import os
from pathlib import Path

import bpy

from soundstage import changes, presets
from soundstage.blender import animated, contacts, emitters, samples, schema, tag, util
from soundstage.blender.tracks import Shot
from soundstage.blender.util import log
from soundstage.console import count

MIX_PROP = "soundstage_mix"
"""Custom property of the sequencer strip that holds the scene's own mix (the Blender extension sets it)."""
ENDS_EARLY_S = 1.0
"""Silence after a speaker's only sound that is worth a hint."""


def give_up(errors: list[str]) -> None:
    """Exit with a list of errors, if there are any."""
    for e in errors:
        log(f"ERROR {e}")
    if errors:
        raise SystemExit(1)


def read_settings(scene, given: list[str]) -> tuple[dict, list[changes.Change]]:
    """The scene's settings with those of ``--set`` and the defaults, and the changes of sounds among them."""
    try:
        overrides, sounds = changes.parse_set(given)
    except ValueError as e:
        raise SystemExit(str(e)) from None
    settings = {**tag.get_scene_settings(scene), **overrides}
    give_up([f"scene settings: {e}" for e in schema.validate_settings(settings)])
    return schema.resolve_settings(settings), sounds


def resolve_sample_path(sample: str, samples_root: str, base: str | None = None) -> str:
    """The absolute path of a tag's sound file; ``base`` is the folder that ``//`` stands for (default: the
    .blend's)."""
    if sample.startswith("//"):
        return os.path.normpath(bpy.path.abspath(sample, start=base))
    if os.path.isabs(sample):
        return os.path.normpath(sample)
    return os.path.normpath(os.path.join(bpy.path.abspath(samples_root, start=base), sample))


def resolve_file(key: str, value: str | None, samples_root: str, base: str | None = None) -> str | None:
    """A setting that names a file (``reverb``: an impulse response or a preset, ``hrtf``) with its absolute path: it is
    relative to the .blend (``//``), to the current folder or to ``samples_root``. Exits if there is no such file."""
    if not value or key == "reverb" and not presets.is_file(value):
        return value
    path = os.path.expanduser(value)
    here = not path.startswith("//") and os.path.isfile(path)
    path = os.path.abspath(path) if here else resolve_sample_path(path, samples_root, base)
    if not os.path.isfile(path):
        raise SystemExit(f"scene settings: {key}: file not found: {path}")
    return path


def check_listener(scene, name: str | None) -> None:
    """Exits if nothing in the scene can listen; a camera may also come from a timeline marker."""
    if util.listener_object(scene, name) is None and not any(m.camera for m in scene.timeline_markers):
        raise SystemExit(f"scene {scene.name!r} has no camera, and the sound is heard from there: add one, or select one "
                         "and choose View > Cameras > Set Active Object as Camera")


def find_sample(path: str, sound_dir: Path) -> tuple[str | None, str | None]:
    """A sound file as the engine reads it (converted into ``sound_dir`` if need be), or None and what is
    wrong with it."""
    if not os.path.isfile(path):
        return None, f"sample not found: {path}"
    try:
        return samples.readable(path, sound_dir), None
    except ValueError as e:
        return None, str(e)


def find_sounds(source: dict, settings: dict, base: str | None, sound_dir: Path, converted: set[str]) -> list[str]:
    """Put the files that the engine reads in the place of a source's sample and variants; what is wrong
    with them. ``converted`` takes note of the files that were converted, so that each is named once."""
    files, problems = [], []
    for sample in (source["sample"], *source["variants"]):
        given = resolve_sample_path(sample, settings["samples_root"], base)
        file, problem = find_sample(given, sound_dir)
        if problem is not None:
            problems.append(problem)
        elif file != given and given not in converted:
            converted.add(given)
            log(f"converted {os.path.basename(given)} to WAV")
        files.append(file)
    source["sample"], *source["variants"] = files
    return problems


def resolved(entry: dict, default_id: str, sounds: list[changes.Change], label: str) -> tuple[dict, list[str]]:
    """An entry with the changes that name it and the defaults, or what is wrong with it."""
    if problems := schema.validate_source(entry):
        return entry, problems
    source = schema.resolve_source(entry, default_id=default_id)
    entry = changes.apply(entry, sounds, source["id"], source["group"], label)
    if problems := schema.validate_source(entry):
        return entry, problems
    return schema.resolve_source(entry, default_id=default_id), []


def collect_sources(scene, settings: dict, sounds: list[changes.Change], skip_invalid: bool, out: Path,
                    frame_range: tuple[int, int], scale: float,
                    base: str | None = None) -> tuple[list[dict], list[emitters.Emitter], list[str]]:
    """Validated, resolved sources with their emitters, and warnings; muted ones are left out. Exits listing
    all fatal errors, which with ``skip_invalid`` are warnings and cost only their source. ``sounds``: changes
    to make to them; ``base``: see ``resolve_sample_path``."""
    found, warnings = emitters.tagged_objects(scene), []
    if settings["read_speakers"]:
        speakers, w = emitters.speakers(scene, out / "sounds", sounds)
        found += speakers
        warnings += w
    inside, w = emitters.instances(scene, int(settings["instance_limit"]), emitters.sample_frames(*frame_range), scale)
    found += inside
    warnings += w
    sources, owners, errors, seen, converted, names = [], [], [], set(), set(), []
    faults = warnings if skip_invalid else errors
    for em in found:
        is_speaker = em.instancer is None and em.obj.type == "SPEAKER" and tag.PROP not in em.obj
        faults.extend(f"speaker {em.label}: {m}" for m in em.problems)
        for index, entry in em.entries:
            where = f"speaker {em.label}" if is_speaker else f"{em.label}[{index}]"
            source, problems = resolved(entry, f"{em.label}:{index}", sounds, em.label)
            if problems:
                faults.extend(f"{where}: {m}" for m in problems)
                continue
            names.append((source["id"], source["group"], em.label))
            if source["muted"]:
                continue
            problems = find_sounds(source, settings, base, out / "sounds", converted) + animated.curves(em, source)[1] \
                + contacts.problems(em.obj, source)
            if source["id"] in seen:
                problems.append(f"duplicate id {source['id']!r}")
            if problems:
                faults.extend(f"{where}: {m}" for m in problems)
                continue
            seen.add(source["id"])
            sources.append({"object": em.label, "index": index, **source})
            owners.append(em)
    give_up(errors)
    warnings += filter(None, (changes.unknown(str(c), c.sounds, names) for c in sounds))
    return sources, owners, warnings


def sequencer_sounds(scene) -> int:
    """Sound strips in the video sequencer that are heard there, other than an earlier mix of the scene."""
    editor = scene.sequence_editor
    strips = () if editor is None else getattr(editor, "strips_all", None) or getattr(editor, "sequences_all", ())
    return sum(s.type == "SOUND" and not s.mute and not s.get(MIX_PROP) for s in strips)


def has_sounds(scene) -> bool:
    return any(any(not e.get("muted") for e in tag.get_sounds(o))
               or (o.type == "SPEAKER" and o.data.sound and not emitters.speaker_muted(o)) for o in scene.objects)


def nothing_to_hear(scene, read_speakers: bool) -> str:
    """What to do about a scene without sounds."""
    others = [s.name for s in bpy.data.scenes if s != scene and has_sounds(s)]
    if others:
        return f"no sounds in scene {scene.name!r}, but in {', '.join(others)}: choose it with --scene"
    if not read_speakers and any(o.type == "SPEAKER" for o in scene.objects):
        return "no sounds: the scene setting read_speakers is off, and no object has a sound tag"
    view = emitters.view_layer_objects(scene)
    silent = [o for o in scene.objects if o.type == "SPEAKER" and o.data.sound]
    if silent:
        why = "are muted (Object Data properties)" if all(emitters.speaker_muted(o) for o in silent) else \
            "are muted, have no strip in the NLA editor or lie in collections excluded from the view layer"
        return f"no sounds in this scene: its speakers {why}"
    if any(tag.get_sounds(o) for o in view):
        return "no sounds in this scene: all of its sounds are muted"
    if any(tag.get_sounds(o) for o in scene.objects):
        return "no sounds in this scene: the objects with sounds lie in collections excluded from the view layer"
    strips = ("; the sound strips in the video sequencer have no place in the scene and are not read"
              if sequencer_sounds(scene) else "")
    return ("no sounds in this scene: add a speaker where a sound comes from (Add > Speaker) and choose its sound "
            f"in the Object Data properties, or tag objects in a script (--run){strips}")


def ends_early(em: emitters.Emitter, source: dict, shot: Shot) -> str | None:
    """A hint for a speaker that sounds from the start of the shot and falls silent long before its end:
    a loop was probably meant."""
    if em.obj.type != "SPEAKER" or source["mode"] != "once" or "contacts" in source or "pitch" in em.animated \
            or source["pitch_prop"]:
        return None
    triggers = source["frame"] if isinstance(source["frame"], list) else [source["frame"]]
    if len(triggers) != 1 or triggers[0] > shot.start:
        return None
    try:
        length = samples.level(source["sample"])[2] / source["pitch"]
    except Exception:  # aud reads less than the engine; the render reports what neither reads
        return None
    end = (triggers[0] - shot.start) / shot.fps + length
    whole = (shot.end + 1 - shot.start) / shot.fps
    if end > whole - ENDS_EARLY_S:
        return None
    return (f"speaker {em.label} plays its sound once, {length:.1f} s, and is silent for the rest of the shot "
            f"({whole:.1f} s). To repeat it, give the speaker the custom property {emitters.LOOP_PROP} (value: true)")


def hints(scene, shot: Shot, sources: list[dict], owners: list[emitters.Emitter]) -> list[str]:
    """What may not be meant, though nothing is wrong with it."""
    out = [hint for em, s in zip(owners, sources) if (hint := ends_early(em, s, shot))]
    out += [f"speaker {em.label} is hidden in renders and is heard all the same; mute it to leave it out"
            for em in owners if em.obj.type == "SPEAKER" and em.obj.hide_render]
    if strips := sequencer_sounds(scene):
        out.append(f"{strips} sound strip(s) in the video sequencer are not in this mix, which holds the speakers and "
                   "tagged objects")
    return out


def describe(source: dict) -> str:
    """One source for people: what plays, and when."""
    f = source["frame"]
    if source["mode"] == "loop":
        when = "loops all the time" if f is None else f"loops from frame {f:g}"
    else:
        f = f if isinstance(f, list) else [f]
        when = f"once at frame {f[0]:g}" if len(f) == 1 else \
            f"at frames {', '.join(f'{x:g}' for x in f[:4])}" + (f" and {len(f) - 4} more" if len(f) > 4 else "")
    if "contacts" in source:
        when += f", {contacts.describe(source['contacts'])}"
    variants = len(source["variants"])
    return (f"{source['id']}: {os.path.basename(source['sample'])}"
            + (f" or one of {count(variants, 'variant')}" if variants else "")
            + f", {when}" + (", volume or pitch animated" if "automation" in source else "") + ("" if source["spatial"] else ", without a place (bed)"))
