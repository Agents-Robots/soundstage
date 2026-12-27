"""The buttons of the panels: adding, choosing and arranging sounds, environments, and the render."""

import math
import os
from pathlib import Path

import aud
import bpy
from bpy.props import BoolProperty, CollectionProperty, EnumProperty, FloatProperty, IntProperty, StringProperty
from bpy_extras import view3d_utils

from soundstage import presets, starter
from soundstage.blender import animated, contacts, emitters, labels, schema
from soundstage.blender.collect import resolve_sample_path
from soundstage.console import count
from soundstage.produce import work_folder

from . import access, job, place

SOUND_FILES = ("wav", "flac", "ogg", "oga", "opus", "mp3", "m4a", "aac", "aif", "aiff", "wma", "ac3", "mp2", "caf")
OUTPUTS = (".wav", ".flac", ".mp3", ".ogg")
PLAYS = (
    ("loop", "Loop", "Repeats without a gap: engines, hums, water, wind"),
    ("once", "At This Frame", "Plays once, from the current frame: doors, shots, calls"),
    ("contact", "At Contacts", "Plays whenever the object meets the ground: steps, impacts, things that fall"))
UNDO = {"REGISTER", "UNDO"}


def distance_items() -> tuple:
    return tuple((f"{d:g}", name, f"Full volume within {d:g} m", i) for i, (name, d) in enumerate(labels.DISTANCES))


def new_empty(context, name: str, location, parent=None):
    """An empty that holds sounds, in the active collection."""
    empty = bpy.data.objects.new(name, None)
    empty.empty_display_type, empty.empty_display_size = "SPHERE", 0.25
    collection = context.collection
    (collection if collection.is_editable else context.scene.collection).objects.link(empty)
    if parent is None:
        empty.location = location
    else:
        empty.parent = parent
    return empty


def make_active(context, obj) -> None:
    for other in context.selected_objects:
        other.select_set(False)
    if obj.name in context.view_layer.objects:
        obj.select_set(True)
        context.view_layer.objects.active = obj


def holder_for(context, obj, name: str):
    """The object that a new sound for ``obj`` is put on: itself or, where it cannot keep one, an empty
    that travels with it; without an object an empty at the 3D cursor."""
    if obj is not None and access.editable(obj):
        return obj
    empty = new_empty(context, name, context.scene.cursor.location, obj)
    make_active(context, empty)
    return empty


def put_on(context, obj, name: str, path: str, keys: dict) -> None:
    """Give an object a sound: a speaker without a file plays it itself."""
    holder = holder_for(context, obj, name)
    if holder.type == "SPEAKER" and holder.data.sound is None:
        sound = access.Sound(holder, access.SPEAKER)
        access.write(sound, "sample", path)
        for key, value in keys.items():
            access.write(sound, key, value)
        holder.soundstage.active = 0
    else:
        access.add(holder, access.relative(path), **keys)


def add_everywhere(context, name: str, path: str, keys: dict) -> None:
    """Add a sound without a place, on an empty of its own."""
    empty = new_empty(context, name, context.scene.cursor.location)
    access.add(empty, access.relative(path), **{"mode": "loop", "spatial": False, "group": "ambience", **keys})
    make_active(context, empty)


def selected(context):
    """The active object, if it is selected as well."""
    obj = context.object
    return obj if obj is not None and obj.select_get() else None


class AddingSound:
    """Options of the operators that add sounds."""

    plays: EnumProperty(name="Plays", items=PLAYS, default="loop")
    distance: EnumProperty(name="As Loud As", items=distance_items(), default="3",
                           description="Sets the distance within which the sound has its full volume")

    def options(self) -> None:
        self.layout.use_property_split = True
        self.layout.prop(self, "plays", expand=True)
        self.layout.prop(self, "distance", expand=True)

    def keys(self, context) -> dict:
        frame = {"frame": [float(context.scene.frame_current)]} if self.plays == "once" else {}
        return {"mode": self.plays, **frame, "ref_distance": float(self.distance)}

    def add_all(self, context, obj, paths: list[str]) -> set:
        for path in paths:
            put_on(context, obj, Path(path).stem, path, self.keys(context))
        return {"FINISHED"}


class FilesOfSound:
    """The file browser for one or several sound files."""

    files: CollectionProperty(type=bpy.types.OperatorFileListElement, options={"HIDDEN", "SKIP_SAVE"})
    directory: StringProperty(subtype="DIR_PATH", options={"HIDDEN", "SKIP_SAVE"})
    filter_folder: BoolProperty(default=True, options={"HIDDEN", "SKIP_SAVE"})
    filter_sound: BoolProperty(default=True, options={"HIDDEN", "SKIP_SAVE"})

    def invoke(self, context, _event):
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def paths(self) -> list[str]:
        """The chosen files."""
        found = [os.path.join(self.directory, f.name) for f in self.files if f.name]
        return [p for p in found if os.path.isfile(p)]

    def nothing(self) -> set:
        self.report({"ERROR"}, "Choose a sound file")
        return {"CANCELLED"}


class SOUNDSTAGE_OT_add_sound(FilesOfSound, AddingSound, bpy.types.Operator):
    """Add a sound to the selected object, or at the 3D cursor if nothing is selected"""

    bl_idname = "soundstage.add_sound"
    bl_label = "Add Sound"
    bl_options = UNDO

    def draw(self, _context):
        self.options()

    def execute(self, context):
        paths = self.paths()
        return self.add_all(context, selected(context), paths) if paths else self.nothing()


class SOUNDSTAGE_OT_add_ambience(FilesOfSound, bpy.types.Operator):
    """Add a sound that has no place and is heard everywhere at the same level: wind, a crowd, music"""

    bl_idname = "soundstage.add_ambience"
    bl_label = "Add Ambience"
    bl_options = UNDO

    def execute(self, context):
        paths = self.paths()
        for path in paths:
            add_everywhere(context, Path(path).stem, path, {})
        return {"FINISHED"} if paths else self.nothing()


class SOUNDSTAGE_OT_add_starter(bpy.types.Operator):
    """Add one of the sounds that SoundStage makes itself. Its files are put beside the .blend and are free to use"""

    bl_idname = "soundstage.add_starter"
    bl_label = "Add Starter Sound"
    bl_options = UNDO

    name: EnumProperty(name="Sound", items=[(name, sound.title, "") for name, sound in starter.SOUNDS.items()])

    def execute(self, context):
        if not bpy.data.filepath:
            self.report({"ERROR"}, "Save the .blend first: the sound files are put beside it")
            return {"CANCELLED"}
        sound = starter.SOUNDS[self.name]
        try:
            keys = starter.tag(self.name, Path(bpy.data.filepath).parent / starter.FOLDER)
        except OSError as e:
            self.report({"ERROR"}, f"Cannot write the sound files: {e}")
            return {"CANCELLED"}
        path = keys.pop("sample")
        if "variants" in keys:
            keys["variants"] = [access.relative(p) for p in keys["variants"]]
        if sound.plays == "once":
            keys["frame"] = [float(context.scene.frame_current)]
        if sound.distance is None:
            add_everywhere(context, sound.title, path, keys)
        else:
            put_on(context, selected(context), sound.title, path, keys)
        return {"FINISHED"}


class SOUNDSTAGE_OT_drop_sound(AddingSound, bpy.types.Operator):
    """Add a sound file to the object that it is dropped on"""

    bl_idname = "soundstage.drop_sound"
    bl_label = "Add Sound to Object"
    bl_options = UNDO | {"INTERNAL"}

    files: CollectionProperty(type=bpy.types.OperatorFileListElement, options={"HIDDEN", "SKIP_SAVE"})
    directory: StringProperty(subtype="DIR_PATH", options={"HIDDEN", "SKIP_SAVE"})
    target: StringProperty(options={"HIDDEN", "SKIP_SAVE"})

    def invoke(self, context, event):
        obj = under_mouse(context, (event.mouse_region_x, event.mouse_region_y))
        self.target = obj.name if obj else ""
        return context.window_manager.invoke_props_dialog(self, title=f"Add Sound to {self.target or '3D Cursor'}")

    def draw(self, _context):
        self.options()

    def execute(self, context):
        obj = context.scene.objects.get(self.target)
        if obj is not None:
            make_active(context, obj)
        return self.add_all(context, obj, [os.path.join(self.directory, f.name) for f in self.files])


def under_mouse(context, at: tuple):
    """The object of the scene that is seen at a point of the 3D view."""
    region, view = context.region, context.region_data
    origin = view3d_utils.region_2d_to_origin_3d(region, view, at)
    direction = view3d_utils.region_2d_to_vector_3d(region, view, at)
    hit, *_, obj, _ = context.scene.ray_cast(context.evaluated_depsgraph_get(), origin, direction)
    return context.scene.objects.get(obj.name) if hit else None


class SOUNDSTAGE_FH_sound(bpy.types.FileHandler):
    bl_idname = "SOUNDSTAGE_FH_sound"
    bl_label = "Sound of an object"
    bl_import_operator = "soundstage.drop_sound"
    bl_file_extensions = ";".join(f".{x}" for x in SOUND_FILES)

    @classmethod
    def poll_drop(cls, context):
        return context.area is not None and context.area.type == "VIEW_3D" and context.region.type == "WINDOW"


class OfSound:
    """An operator on the active sound of the active object."""

    bl_options = UNDO

    @classmethod
    def poll(cls, context):
        return context.object is not None and access.editable(context.object) and access.active(context.object)


class SOUNDSTAGE_OT_replace_file(OfSound, FilesOfSound, bpy.types.Operator):
    """Choose another file for this sound"""

    bl_idname = "soundstage.replace_file"
    bl_label = "Choose Sound File"

    def execute(self, context):
        paths = self.paths()
        if not paths:
            return self.nothing()
        access.write(access.active(context.object), "sample", access.relative(paths[0]))
        return {"FINISHED"}


class SOUNDSTAGE_OT_add_variants(OfSound, FilesOfSound, bpy.types.Operator):
    """Add further files, of which one is drawn at random each time that the sound starts"""

    bl_idname = "soundstage.add_variants"
    bl_label = "Add Variants"

    def execute(self, context):
        sound, paths = access.active(context.object), [access.relative(p) for p in self.paths()]
        if not paths:
            return self.nothing()
        given = [access.read(sound, "sample"), *access.read(sound, "variants")]
        access.write(sound, "variants", given[1:] + [p for p in paths if p not in given] or None)
        return {"FINISHED"}


class SOUNDSTAGE_OT_animate(OfSound, bpy.types.Operator):
    """Give the object a number of its own that changes this sound over time. Set keyframes on it, or a driver"""

    bl_idname = "soundstage.animate"
    bl_label = "Animate"

    key: EnumProperty(items=[(key, labels.SOURCE[key].name, "") for key in animated.PROPS], options={"HIDDEN"})

    def execute(self, context):
        access.animate(access.active(context.object), self.key)
        return {"FINISHED"}


class SOUNDSTAGE_OT_select_sound(bpy.types.Operator):
    """Show the settings of this sound"""

    bl_idname = "soundstage.select_sound"
    bl_label = "Show Sound"
    bl_options = {"INTERNAL"}

    index: IntProperty()

    def execute(self, context):
        context.object.soundstage.active = self.index
        return {"FINISHED"}


class SOUNDSTAGE_OT_remove_sound(OfSound, bpy.types.Operator):
    """Take this sound off the object"""

    bl_idname = "soundstage.remove_sound"
    bl_label = "Remove Sound"

    def execute(self, context):
        access.remove(access.active(context.object))
        return {"FINISHED"}


class SOUNDSTAGE_OT_copy_sound(OfSound, bpy.types.Operator):
    """Give this sound with all its settings to the other selected objects"""

    bl_idname = "soundstage.copy_sound"
    bl_label = "Copy Sound to Selected"

    def execute(self, context):
        sound = access.active(context.object)
        given = {k: v for k, v in access.values(sound).items()
                 if k not in ("id", "muted") and (v is not None or schema.SOURCE_KEYS[k].default is not None)}
        if not given.get("sample") or (sound.is_speaker and sound.obj.data.sound.packed_file):
            self.report({"ERROR"}, "The sound is packed into the .blend: unpack it first (File > External Data)"
                        if given.get("sample") else "This sound has no file yet")
            return {"CANCELLED"}
        others = [o for o in context.selected_objects if o != context.object]
        for obj in others:
            holder = holder_for(context, obj, obj.name)
            access.add(holder, **{k: v for k, v in given.items() if access.has(holder, k, v)})
        self.report({"INFO"} if others else {"WARNING"}, f"Sound given to {len(others)} objects" if others else
                    "Select further objects first, and this one last")
        return {"FINISHED"} if others else {"CANCELLED"}


class SOUNDSTAGE_OT_mute_object(bpy.types.Operator):
    """Leave the sounds of this object out of the mix, or take them in again"""

    bl_idname = "soundstage.mute_object"
    bl_label = "Mute Sounds of Object"
    bl_options = UNDO

    name: StringProperty(options={"HIDDEN"})

    def execute(self, context):
        obj = context.scene.objects.get(self.name)
        if obj is None or not access.editable(obj):
            return {"CANCELLED"}
        found = access.sounds(obj)
        mute = not all(access.read(s, "muted") for s in found)
        for sound in found:
            access.write(sound, "muted", mute)
        return {"FINISHED"}


class SOUNDSTAGE_OT_set_distance(OfSound, bpy.types.Operator):
    """Set the distance within which the sound has its full volume"""

    bl_idname = "soundstage.set_distance"
    bl_label = "Set Distance"

    distance: FloatProperty(min=0.01, default=3.0)

    def execute(self, context):
        access.write(access.active(context.object), "ref_distance", round(self.distance, 3))
        return {"FINISHED"}


class SOUNDSTAGE_OT_add_frame(OfSound, bpy.types.Operator):
    """Let the sound start at the current frame as well"""

    bl_idname = "soundstage.add_frame"
    bl_label = "Add Current Frame"

    def execute(self, context):
        sound, now = access.active(context.object), float(context.scene.frame_current)
        access.write(sound, "frame", sorted({*access.frames(sound), now}))
        return {"FINISHED"}


class SOUNDSTAGE_OT_frames_from_strips(bpy.types.Operator):
    """Take the frames from the speaker's strips in the Nonlinear Animation editor again"""

    bl_idname = "soundstage.frames_from_strips"
    bl_label = "Frames from the NLA Editor"
    bl_options = UNDO

    @classmethod
    def poll(cls, context):
        obj = context.object
        return obj is not None and obj.type == "SPEAKER" and access.editable(obj) and bool(emitters.strip_frames(obj)[0])

    def execute(self, context):
        sound = access.Sound(context.object, access.SPEAKER)
        before = access.frames(sound)
        access.forget(context.object, "sfx_frame")
        access.keep_levels(sound, before)
        return {"FINISHED"}


_playing = None


class SOUNDSTAGE_OT_listen(OfSound, bpy.types.Operator):
    """Play the file itself, as it is before distance, motion and place; click again to stop"""

    bl_idname = "soundstage.listen"
    bl_label = "Listen to File"
    bl_options = set()

    def execute(self, context):
        global _playing
        if listening():
            _playing.stop()
            _playing = None
            return {"FINISHED"}
        sound = access.active(context.object)
        path = file_of(sound, context.scene)
        try:
            _playing = aud.Device().play(aud.Sound(path))
        except aud.error as e:
            self.report({"ERROR"}, f"Cannot play {os.path.basename(path)}: {e}")
            return {"CANCELLED"}
        _playing.pitch = min(max(access.read(sound, "pitch"), 0.1), 10.0)
        _playing.volume = min(10.0 ** (access.read(sound, "gain_db") / 20.0), 1.0)
        return {"FINISHED"}


def listening() -> bool:
    return _playing is not None and _playing.status == aud.STATUS_PLAYING


def file_of(sound: access.Sound, scene) -> str:
    """The absolute path of a sound's file, found as the bake finds it."""
    return resolve_sample_path(access.read(sound, "sample"), access.read_scene(scene, "samples_root"))


class SOUNDSTAGE_OT_set_environment(bpy.types.Operator):
    """Choose the place around the camera, whose echo is added to the sounds"""

    bl_idname = "soundstage.set_environment"
    bl_label = "Set Environment"
    bl_options = UNDO | {"INTERNAL"}

    name: StringProperty(options={"SKIP_SAVE"})

    @classmethod
    def description(cls, _context, properties):
        return f"In scripts: reverb = {properties.name!r}" if properties.name else "The sounds alone, without echo"

    def execute(self, context):
        access.write_scene(context.scene, "reverb", self.name or None)
        return {"FINISHED"}


_found = []  # Blender needs the texts of a dynamic list to stay alive


def _all_environments(_self, _context):
    if not _found:
        _found.extend((name, f"{title(name)}: {labels.environment(name)}", "") for group in labels.ENVIRONMENTS.values()
                      for name in group)
    return _found


def title(name: str) -> str:
    """A preset's name as a title: "City Streets"."""
    return name.replace("_", " ").title()


class SOUNDSTAGE_OT_search_environment(bpy.types.Operator):
    """Find an environment by a word: street, wood, long, bright"""

    bl_idname = "soundstage.search_environment"
    bl_label = "Search Environment"
    bl_options = UNDO | {"INTERNAL"}
    bl_property = "name"

    name: EnumProperty(name="Environment", items=_all_environments)

    def invoke(self, context, _event):
        context.window_manager.invoke_search_popup(self)
        return {"FINISHED"}

    def execute(self, context):
        access.write_scene(context.scene, "reverb", self.name)
        return {"FINISHED"}


class SOUNDSTAGE_OT_impulse_response(FilesOfSound, bpy.types.Operator):
    """Use the recorded echo of a real place: an impulse response as a sound file"""

    bl_idname = "soundstage.impulse_response"
    bl_label = "Choose Impulse Response"
    bl_options = UNDO

    def execute(self, context):
        paths = self.paths()
        if not paths:
            return self.nothing()
        if not presets.is_file(paths[0]):
            self.report({"ERROR"}, f"An impulse response is one of {', '.join(presets.FILE_SUFFIXES)}")
            return {"CANCELLED"}
        access.write_scene(context.scene, "reverb", access.relative(paths[0]))
        return {"FINISHED"}


def output_file(scene) -> Path:
    """The file that a render writes."""
    given = bpy.path.abspath(scene.soundstage.output)
    if given:
        path = Path(given)
        return path if path.suffix else path.with_suffix(".wav")
    blend = Path(bpy.data.filepath)
    several = len(bpy.data.scenes) > 1
    return blend.with_name(f"{blend.stem}_{bpy.path.clean_name(scene.name)}.wav" if several else f"{blend.stem}.wav")


def obstacle(scene) -> str | None:
    """Why the sound of a scene cannot be rendered now."""
    if job.current is not None and job.current.running:
        return "A render is under way"
    if not bpy.data.filepath:
        return "Save the file first: the mix is written beside it"
    if not (scene.camera or access.read_scene(scene, "listener") or any(m.camera for m in scene.timeline_markers)):
        return "The scene has no camera, and the sound is heard from there"
    out = output_file(scene)
    if out.suffix.lower() not in OUTPUTS:
        return f"{out.name}: the output ends with {', '.join(OUTPUTS[:-1])} or {OUTPUTS[-1]}"
    if out.exists() and not (work_folder(out) / "report.json").exists():
        return f"{out.name} exists and is not a mix of SoundStage: choose another output"
    return None


def last_motion(scene) -> bool:
    """Whether the last render has left a scene file, whose motion the next one can take over."""
    return bool(bpy.data.filepath) and (work_folder(output_file(scene)) / "scene.json").is_file()


def options(scene) -> list[str]:
    """The settings of the panel for the command line."""
    render = scene.soundstage
    out = ["--loudness", render.loudness]
    if render.stems:
        out.append("--stems")
    if render.preview_range and scene.use_preview_range:
        first, last = max(scene.frame_preview_start, scene.frame_start), min(scene.frame_preview_end, scene.frame_end)
        if first <= last:
            out += ["--frames", f"{first}-{last}"]
    if bpy.app.autoexec_fail:  # Blender was told not to run the scripts of this file
        out.append("--no-scripts")
    return out


class SOUNDSTAGE_OT_render(bpy.types.Operator):
    """Work out what is heard at the camera and write it as a sound file. Blender stays usable meanwhile"""

    bl_idname = "soundstage.render"
    bl_label = "Render Sound"

    keep_motion: BoolProperty(options={"HIDDEN", "SKIP_SAVE"})

    @classmethod
    def description(cls, _context, properties):
        return ("For when only the sounds have changed: movements, obstacles and contacts are those of the last render, "
                "and need not be followed again. What moves in another way since then is not noticed"
                if properties.keep_motion else cls.__doc__)

    @classmethod
    def poll(cls, context):
        if why := obstacle(context.scene):
            cls.poll_message_set(why)
            return False
        return True

    def execute(self, context):
        scene = context.scene
        out = output_file(scene)
        if job.python() is None:
            self.report({"ERROR"}, "This Blender has no Python program of its own, which the engine needs. Blender from "
                        "blender.org has one")
            return {"CANCELLED"}
        try:
            out.parent.mkdir(parents=True, exist_ok=True)
            job.start(scene, out, options(scene) + ["--keep-motion"] * self.keep_motion, scene.soundstage.place, finished)
        except (OSError, RuntimeError) as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        place.let_go(scene)
        if bpy.app.background:
            job.wait()
            for message in job.current.errors:
                self.report({"ERROR"}, message)
            return {"FINISHED"} if job.current.done else {"CANCELLED"}
        return {"FINISHED"}


def finished(done: job.Job) -> None:
    """The render has ended: put its mix into the sequencer."""
    scene = done.scene()
    if scene is None or not scene.is_editable:
        return
    if not done.done or not done.place or not done.stereo:
        if done.done and not done.stereo and place.plays(scene, str(done.output)):
            place.remove(scene)
        place.take_again(scene)
        return
    place.place(scene, str(done.output), *done.report["frames"])
    done.muted = place.mute_speakers(scene)
    if not bpy.app.background:
        bpy.ops.ed.undo_push(message="Render Sound")


class SOUNDSTAGE_OT_cancel(bpy.types.Operator):
    """Stop the render"""

    bl_idname = "soundstage.cancel"
    bl_label = "Cancel"

    @classmethod
    def poll(cls, _context):
        return job.current is not None and job.current.running

    def execute(self, _context):
        job.current.cancel()
        return {"FINISHED"}


class SOUNDSTAGE_OT_remove_mix(bpy.types.Operator):
    """Take the mix out of the sequencer and let Blender play the speakers itself again. The file stays"""

    bl_idname = "soundstage.remove_mix"
    bl_label = "Remove Mix from the Sequencer"
    bl_options = UNDO

    @classmethod
    def poll(cls, context):
        return place.strip_of(context.scene) is not None

    def execute(self, context):
        place.remove(context.scene)
        return {"FINISHED"}


class SOUNDSTAGE_OT_play_in_time(bpy.types.Operator):
    """Let the animation keep pace with its sound: frames that take too long to draw are skipped"""

    bl_idname = "soundstage.play_in_time"
    bl_label = "Play in Time with the Sound"
    bl_options = UNDO

    def execute(self, context):
        context.scene.sync_mode, context.scene.use_audio = "AUDIO_SYNC", True
        return {"FINISHED"}


class SOUNDSTAGE_OT_sound_in_video(bpy.types.Operator):
    """Write the sound into rendered videos (audio codec AAC)"""

    bl_idname = "soundstage.sound_in_video"
    bl_label = "Write Sound into the Video"
    bl_options = UNDO

    def execute(self, context):
        context.scene.render.ffmpeg.audio_codec = "AAC"
        context.scene.render.ffmpeg.audio_bitrate = 256
        return {"FINISHED"}


class SOUNDSTAGE_OT_copy_log(bpy.types.Operator):
    """Copy all messages of the render to the clipboard"""

    bl_idname = "soundstage.copy_log"
    bl_label = "Copy Messages"

    def execute(self, context):
        context.window_manager.clipboard = "\n".join(job.current.log) if job.current else ""
        self.report({"INFO"}, "Messages copied")
        return {"FINISHED"}


def contacts_line(scene, sound: access.Sound) -> str | None:
    """What the last render found for a sound at contacts: "3 contacts with Floor, the first at frame 11"."""
    done = job.current
    if done is None or not done.done or done.scene() != scene:
        return None
    found = next((x["contacts"] for x in done.report["sources"] if x["id"] == access.name(sound) and "contacts" in x), None)
    if found is None:
        return None
    return f"{count(len(found['frame']), 'contact')} with {contacts.touched(found)}, the first at frame {found['frame'][0]:.0f}"


def heard_line(level: tuple[float, float], speed: float) -> str:
    """Where the camera is and what that does to a sound: "14 m away: -13 dB, 41 ms later"."""
    distance, gain = level
    far = f"{distance:.1f}" if distance < 10 else f"{distance:.0f}"
    late = 1000 * distance / speed
    when = f"{late:.0f} ms" if late < 1000 else f"{late / 1000:.1f} s"
    loud = "silent" if math.isinf(gain) else "full volume" if round(gain) == 0 else f"{round(gain)} dB"
    return f"{far} m away: {loud}, {when} later"


CLASSES = (
    SOUNDSTAGE_OT_add_sound, SOUNDSTAGE_OT_add_ambience, SOUNDSTAGE_OT_add_starter, SOUNDSTAGE_OT_drop_sound,
    SOUNDSTAGE_FH_sound,
    SOUNDSTAGE_OT_replace_file, SOUNDSTAGE_OT_add_variants, SOUNDSTAGE_OT_animate, SOUNDSTAGE_OT_select_sound,
    SOUNDSTAGE_OT_remove_sound, SOUNDSTAGE_OT_copy_sound, SOUNDSTAGE_OT_mute_object, SOUNDSTAGE_OT_set_distance,
    SOUNDSTAGE_OT_add_frame, SOUNDSTAGE_OT_frames_from_strips, SOUNDSTAGE_OT_listen, SOUNDSTAGE_OT_set_environment,
    SOUNDSTAGE_OT_search_environment, SOUNDSTAGE_OT_impulse_response, SOUNDSTAGE_OT_render, SOUNDSTAGE_OT_cancel,
    SOUNDSTAGE_OT_remove_mix, SOUNDSTAGE_OT_play_in_time, SOUNDSTAGE_OT_sound_in_video, SOUNDSTAGE_OT_copy_log)


def register() -> None:
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister() -> None:
    if listening():
        _playing.stop()
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
