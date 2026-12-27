"""The finished mix as a strip in the scene's video sequencer.

There is one such strip, marked with a custom property. A new mix of the same length only changes its sound, so that
cuts, volume and fades made to the strip stay. The mix holds the scene's speakers, so Blender's own playback of
them is muted. Behaviour: docs/spec/extension.md, "The mix in the sequencer".
"""

import os

import bpy

from soundstage.blender import emitters
from soundstage.blender.collect import MIX_PROP

from . import access

NAME = "SoundStage Mix"
MUTED = "sfx_muted"


def strip_of(scene):
    """The strip with the scene's mix, if there is one."""
    editor = scene.sequence_editor
    return None if editor is None else next((s for s in editor.strips_all if s.type == "SOUND" and s.get(MIX_PROP)), None)


def plays(scene, path: str) -> bool:
    """Whether the mix in the sequencer is this file."""
    strip = strip_of(scene)
    return strip is not None and strip.sound is not None and _same_file(strip.sound.filepath, path)


def free_channel(editor, first: int, last: int) -> int:
    """The lowest channel without a strip in these frames."""
    taken = {s.channel for s in editor.strips if s.left_handle <= last and s.right_handle >= first}
    return next(c for c in range(1, 129) if c not in taken)


def let_go(scene) -> None:
    """Have Blender play the earlier mix from memory while its file is written anew: Windows does not
    let a file be replaced that is being played."""
    strip = strip_of(scene)
    if strip is not None and strip.sound is not None and strip.sound.is_editable:
        strip.sound.use_memory_cache = True


def take_again(scene) -> None:
    """Read the file of the mix afresh."""
    strip = strip_of(scene)
    if strip is not None and strip.sound is not None and strip.sound.is_editable:
        strip.sound.use_memory_cache = False
        strip.sound.filepath = strip.sound.filepath


def place(scene, path: str, first: int, last: int):
    """Put the mix of the frames ``first`` to ``last`` into the sequencer. Returns its strip."""
    editor = scene.sequence_editor or scene.sequence_editor_create()
    show(scene)
    old = strip_of(scene)
    if old is not None and old.content_start == first and old.content_duration == last - first + 1 and old.sound:
        if not _same_file(old.sound.filepath, path):
            old.sound.filepath = access.relative(path)
        take_again(scene)
        return old
    kept = {name: getattr(old, name) for name in ("name", "channel", "volume", "mute", "show_waveform")} if old else \
        {"name": NAME, "channel": free_channel(editor, first, last), "show_waveform": True}
    if old is not None:
        sound = old.sound
        editor.strips.remove(old)
        if sound is not None and not sound.users:
            bpy.data.sounds.remove(sound)
    strip = editor.strips.new_sound(kept["name"], path, kept["channel"], first)
    for name, value in kept.items():
        setattr(strip, name, value)
    strip.sound.filepath = access.relative(path)
    strip[MIX_PROP] = True
    return strip


def show(scene) -> None:
    """Have the sequencer of every workspace that shows no scene show this one: each has a scene of its own,
    and none at first."""
    for workspace in bpy.data.workspaces:
        if workspace.sequencer_scene is None:
            workspace.sequencer_scene = scene


def _same_file(a: str, b: str) -> bool:
    return os.path.normpath(bpy.path.abspath(a)) == os.path.normpath(bpy.path.abspath(b))


def mute_speakers(scene) -> int:
    """Silence the speakers of the scene in Blender, and only there: ``sfx_muted`` keeps them in the mix.
    Returns how many."""
    count = 0
    for obj in scene.objects:
        if obj.type == "SPEAKER" and obj.data.sound and not obj.data.muted and obj.data.is_editable:
            if MUTED not in emitters.speaker_properties(obj)[0]:
                obj.data[MUTED] = False
            obj.data.muted = True
            count += 1
    return count


def remove(scene) -> None:
    """Take the mix out of the sequencer and let Blender play the speakers again."""
    strip = strip_of(scene)
    if strip is not None:
        sound = strip.sound
        scene.sequence_editor.strips.remove(strip)
        if sound is not None and not sound.users:
            bpy.data.sounds.remove(sound)
    for obj in scene.objects:
        if obj.type == "SPEAKER" and MUTED in obj.data and obj.data.is_editable:
            muted = emitters.speaker_muted(obj)
            access.forget(obj, MUTED)
            obj.data.muted = muted
