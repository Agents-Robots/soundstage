"""The tab "SoundStage" in the sidebar of the 3D view: the sound of the selected object, all sounds of the scene,
the environment, and the render.

Which setting stands where is data (``SOUND``, ``ENVIRONMENT``, ``RENDER``), so that a test can check that every
setting of the engine is there exactly once. Behaviour: docs/spec/extension.md.
"""

import os
from dataclasses import dataclass, field

import blf
import bpy

from soundstage import presets, starter
from soundstage.blender import animated, emitters, labels, schema, tag

from . import access, job, operators, place

Need = tuple
"""A setting and the value it must have for another one to matter. In place of the value, a callable takes it and
says so; it can take the values of several settings, which then all stand before it."""


@dataclass(frozen=True)
class Section:
    """A sub-panel, closed at first."""

    title: str
    keys: tuple[str, ...]
    needs: dict[str, Need] = field(default_factory=dict)  # greyed out unless ...
    all_need: Need | None = None  # the same for all of them


def _directed(value: object) -> bool:
    return value < 360


def _given(value: object) -> bool:
    return value is not None


_PLACED = ("spatial", True)
SOUND_MAIN = ("sample", "mode", "frame", "bone", "contact_with", "gain_db", "spatial", "ref_distance")
"""In the panel itself, drawn by ``SOUNDSTAGE_PT_sound``."""
SOUND = {
    "contacts": Section("Contacts", ("contact_level", "contact_speed", "contact_min_speed", "contact_reach")),
    "timing": Section("Timing and Pitch", (
        "pitch", "loop_phase", "loop_crossfade", "end_frame", "fade_in", "fade_out", "sync_to_picture"),
        {"loop_crossfade": ("mode", "loop"), "sync_to_picture": _PLACED}),
    "variation": Section("Variation", ("variants", "gain_jitter_db", "pitch_jitter", "frame_gain_db"),
                         {"frame_gain_db": ("mode", "once")}),
    "changes": Section("Changes over Time", ("gain_prop", "pitch_prop")),
    "distance": Section("Distance and Direction", (
        "distance_model", "rolloff", "max_distance", "offset", "cone_inner_deg", "cone_outer_deg", "cone_outer_gain_db",
        "cone_size_m", "forward_axis"),
        {"rolloff": ("distance_model", lambda v: v != "none"), "max_distance": ("distance_model", lambda v: v != "none"),
         "cone_outer_gain_db": ("cone_inner_deg", _directed), "cone_size_m": ("cone_inner_deg", _directed),
         "forward_axis": ("cone_inner_deg", _directed)}),
    "surroundings": Section("Motion, Obstacles, Echo", (
        "doppler", "boom_length_m", "boom_gap_s", "boom_db", "air_absorption", "occlusion", "occlusion_mode", "occlusion_radius",
        "ground_reflection", "reverb_send_db"),
        {"doppler": _PLACED, "boom_length_m": _PLACED, "boom_gap_s": ("boom_length_m", _given),
         "boom_db": ("boom_length_m", _given), "air_absorption": _PLACED, "occlusion": _PLACED, "occlusion_mode": ("occlusion", True),
         "occlusion_radius": ("occlusion", True), "ground_reflection": _PLACED}),
    "names": Section("Group and Name", ("group", "id", "muted")),
}
ONLY = {"distance": _PLACED, "contacts": ("mode", "contact")}
"""Sections that are only there for some sounds."""

ENVIRONMENT_MAIN = ("reverb", "reverb_send_db", "ground")
_HEAD = ("panner", "hybrid")
_ANY_HEAD = ("panner", lambda ears: ears != "amplitude")
_NOT_MEASURED = ("panner", lambda ears: ears != "binaural")
_LOUDSPEAKERS = ("channels", "panner", lambda channels, ears: channels != "ambisonic" and (channels, ears) != ("stereo", "binaural"))
ENVIRONMENT = {
    "echo": Section("Echo", ("reverb_send_law", "reverb_critical_m", "reverb_radius_m", "reverb_room_rolloff"),
                    {"reverb_critical_m": ("reverb_send_law", "power"),
                     "reverb_radius_m": ("reverb_send_law", lambda law: law != "efx")}),
    "air": Section("Air and Motion", (
        "doppler_factor", "doppler_level", "speed_of_sound", "air_absorption", "air_temperature_c", "air_humidity_pct",
        "teleport_speed")),
    "obstacles": Section("Obstacles and Ground", (
        "occlusion_gain_db", "occlusion_cutoff_hz", "occluder_min_size", "occlusion_rate")),
    "listener": Section("Listener and Format", (
        "listener", "channels", "ambisonic_order", "panner", "hrtf", "pan_reference", "screen_edge_deg"),
        {"ambisonic_order": ("channels", "ambisonic"), "panner": ("channels", "stereo"),
         "hrtf": ("channels", "panner", lambda channels, ears: (channels, ears) == ("stereo", "binaural")),
         "pan_reference": _LOUDSPEAKERS, "screen_edge_deg": _LOUDSPEAKERS}),
    "stereo": Section("Stereo", (
        "itd_scale", "ild_limit_db", "near_ild", "head_shadow", "head_radius", "pan_law", "rear_gain_db", "rear_cutoff_hz"),
        {"itd_scale": _HEAD, "ild_limit_db": _HEAD, "near_ild": _ANY_HEAD, "head_shadow": _HEAD, "head_radius": _ANY_HEAD,
         "pan_law": _NOT_MEASURED, "rear_gain_db": _NOT_MEASURED, "rear_cutoff_hz": _NOT_MEASURED},
        all_need=("channels", "stereo")),
}
RENDER = {
    "engine": Section("Sources and Precision", (
        "master_gain_db", "read_speakers", "samples_root", "sample_rate", "quality", "substeps", "pad_seconds",
        "instance_limit", "detail_voices", "cull_db")),
}


def lines(text: str, width: float) -> list[str]:
    """A text in lines that are at most ``width`` pixels long in the current font. Only a word that is longer
    than a line, such as a path, is broken."""
    out = [""]
    for word in text.split():
        longer = f"{out[-1]} {word}".lstrip()
        if blf.dimensions(0, longer)[0] <= width:
            out[-1] = longer
            continue
        if out[-1]:
            out.append("")
        for letter in word:
            if out[-1] and blf.dimensions(0, out[-1] + letter)[0] > width:
                out.append("")
            out[-1] += letter
    return out


def wrapped(context, layout, text: str, icon: str = "NONE", boxed: bool = False) -> None:
    """A text over as many lines as the width of the sidebar asks for."""
    scale = context.preferences.system.ui_scale
    blf.size(0, context.preferences.ui_styles[0].widget.points * scale)
    column = layout.column(align=True)
    column.scale_y = 0.8
    margins = 56 + (24 if icon != "NONE" else 0) + (14 if boxed else 0)
    for i, line in enumerate(lines(text, max(context.region.width - margins * scale, 60 * scale))):
        column.label(text=line, icon=icon if i == 0 else "BLANK1" if icon != "NONE" else "NONE")


def draw_key(layout, group, key: str, field_: schema.Field) -> None:
    """One setting as a row. A number that can be off has its switch in front."""
    if field_.kind == "phase":
        layout.prop(group, f"{key}_random", text="Begins at Random")
        row = layout.row()
        row.active = not getattr(group, f"{key}_random")
        row.prop(group, key)
    elif field_.nullable and field_.kind in ("float", "int"):
        on = getattr(group, f"{key}_on")
        row = layout.row(align=True, heading=group.bl_rna.properties[key].name)
        row.prop(group, f"{key}_on", text="")
        sub = row.row(align=True)
        sub.active = on
        sub.prop(group, key, text="")
    elif field_.kind == "ground":
        draw_ground(layout, group, key)
    elif field_.kind == "str_list":
        row = layout.row(align=True)
        row.prop(group, key)
        row.operator("soundstage.add_variants", text="", icon="ADD")
    elif key in animated.PROPS:
        row, name = layout.row(align=True), getattr(group, key)
        row.prop(group, key)
        if not name:
            row.operator("soundstage.animate", text="", icon="ADD").key = key
        elif (found := access.changing(group.id_data, name)) is not None:
            draw_changing(layout, *found)
    else:
        layout.prop(group, key)


def draw_ground(layout, group, key: str) -> None:
    """A kind of ground, with its number if it has no name."""
    layout.prop(group, key)
    if getattr(group, key) == "NUMBER":
        layout.prop(group, f"{key}_number")


def draw_changing(layout, holder, path: str) -> None:
    """The number at a data path, with the dot that sets keyframes. A single axis (``location[2]``) has no field
    of its own."""
    cut = path.rfind('["') if path.endswith('"]') else path.rfind(".") + 1
    owner = holder.path_resolve(path[:cut].rstrip(".")) if cut else holder
    if isinstance(owner, bpy.types.bpy_struct) and (path.endswith('"]') or not path.endswith("]")):
        row = layout.row()
        row.use_property_decorate = True
        row.prop(owner, path[cut:], text="Now")


def draw_animated_field(layout, sound: access.Sound, name: str) -> bool:
    """Blender's own field in place of the panel's, if a speaker's ``volume`` or ``pitch`` is animated there."""
    if not sound.is_speaker or name not in emitters.speaker_animated(sound.obj, emitters.speaker_properties(sound.obj)[0]):
        return False
    row = layout.row()
    row.use_property_decorate = True
    row.prop(sound.obj.data, name)
    return True


def draw_section(layout, group, section: Section, fields: dict, value, sound: access.Sound | None = None) -> None:
    """The rows of a section. ``value(key)`` reads a setting."""

    def met(need: Need | None) -> bool:
        if need is None:
            return True
        *keys, wanted = need
        return wanted(*map(value, keys)) if callable(wanted) else value(keys[0]) == wanted

    layout.active = met(section.all_need)
    layout.use_property_split = True
    layout.use_property_decorate = False
    for key in section.keys:
        if key == "pitch" and sound is not None and draw_animated_field(layout, sound, key):
            continue
        row = layout.column()
        row.active = met(section.needs.get(key))
        draw_key(row, group, key, fields[key])


class Sidebar:
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "SoundStage"


def adding(layout) -> None:
    row = layout.row(align=True)
    row.operator("soundstage.add_sound", text="Add Sound", icon="ADD")
    row.operator("soundstage.add_ambience", text="Ambience", icon="WORLD")
    layout.menu("SOUNDSTAGE_MT_starter", icon="PRESET")


class SOUNDSTAGE_MT_starter(bpy.types.Menu):
    bl_label = "Starter Sounds"

    def draw(self, _context):
        kind = None
        for name, sound in starter.SOUNDS.items():
            if sound.kind != kind:
                if kind is not None:
                    self.layout.separator()
                kind = sound.kind
                self.layout.label(text=kind)
            self.layout.operator("soundstage.add_starter", text=sound.title).name = name


class SOUNDSTAGE_PT_sound(Sidebar, bpy.types.Panel):
    bl_label = "Sound of the Object"

    def draw(self, context):
        layout, obj = self.layout, operators.selected(context)
        if obj is None:
            wrapped(context, layout, "Select the object that makes a sound, or add one at the 3D cursor.")
            adding(layout)
            return
        found = access.sounds(obj)
        if not access.editable(obj):
            wrapped(context, layout, f"{obj.name} comes from another file. A new sound is put on an empty that travels with "
                    "it.", "LINKED")
        if not found:
            layout.label(text=obj.name, icon="OBJECT_DATA")
            adding(layout)
            return
        self.draw_list(layout, obj, found)
        if access.editable(obj):
            self.draw_sound(context, layout, obj, access.active(obj))

    def draw_list(self, layout, obj, found) -> None:
        active = access.active(obj)
        row = layout.row()
        names = row.box().column(align=True)
        for i, sound in enumerate(found):
            line = names.row(align=True)
            sample = access.read(sound, "sample")
            line.operator("soundstage.select_sound", text=bpy.path.basename(sample) or "No sound yet", emboss=sound == active,
                          depress=sound == active, icon="MUTE_IPO_ON" if access.read(sound, "muted") else "SPEAKER"
                          ).index = i
        buttons = row.column(align=True)
        buttons.operator("soundstage.add_sound", text="", icon="ADD")
        buttons.menu("SOUNDSTAGE_MT_starter", text="", icon="PRESET")
        buttons.operator("soundstage.remove_sound", text="", icon="REMOVE")
        if len(bpy.context.selected_objects) > 1:
            buttons.operator("soundstage.copy_sound", text="", icon="DUPLICATE")

    def draw_sound(self, context, layout, obj, sound) -> None:
        group = obj.soundstage.sound

        def read(key):
            return access.read(sound, key)

        row = layout.row(align=True)
        row.operator("soundstage.replace_file", text="Change File" if read("sample") else "Choose File", icon="FILE_SOUND")
        row.operator("soundstage.listen", text="", icon="PAUSE" if operators.listening() else "PLAY",
                     depress=operators.listening())
        row.prop(group, "muted", text="", icon="MUTE_IPO_ON" if read("muted") else "MUTE_IPO_OFF")
        for problem in access.problems(sound):
            row = layout.row()
            row.alert = True
            wrapped(context, row, labels.in_words(problem), "ERROR")
        layout.use_property_split = True
        layout.use_property_decorate = False
        layout.column(align=True).prop(group, "mode", expand=True)
        if read("mode") == "once":
            row = layout.row(align=True)
            row.prop(group, "frames")
            row.operator("soundstage.add_frame", text="", icon="KEY_HLT")
            if sound.is_speaker and "frame" in emitters.speaker_properties(obj)[0]:
                row.operator("soundstage.frames_from_strips", text="", icon="NLA")
        elif read("mode") == "contact":
            layout.prop(group, "contact_with")
            if found := operators.contacts_line(context.scene, sound):
                quiet(layout, found, "CHECKMARK")
        else:
            row = layout.row(align=True, heading="Starts Later")
            row.prop(group, "frame_on", text="")
            sub = row.row(align=True)
            sub.active = group.frame_on
            sub.prop(group, "frame", text="")
        if read("bone") or emitters.rig_of(obj):
            layout.prop(group, "bone")
        if not draw_animated_field(layout, sound, "volume"):
            layout.prop(group, "gain_db")
        layout.prop(group, "spatial")
        if not read("spatial"):
            return
        row = layout.row(align=True)
        row.prop(group, "ref_distance")
        row.menu("SOUNDSTAGE_MT_distance", text="", icon="DOWNARROW_HLT")
        if level := access.level_at_camera(sound, context.scene):
            quiet(layout, operators.heard_line(level, access.speed_of_sound(context.scene)), "CAMERA_DATA")


def quiet(layout, text: str, icon: str) -> None:
    """A line that says something about the setting above it."""
    row = layout.row()
    row.active = False
    row.label(text=text, icon=icon)


class SOUNDSTAGE_MT_distance(bpy.types.Menu):
    bl_label = "Full Volume To"

    def draw(self, _context):
        for name, distance in labels.DISTANCES:
            self.layout.operator("soundstage.set_distance", text=f"{name}: {distance:g} m").distance = distance


def sound_section(name: str, section: Section) -> type:
    """The sub-panel for a part of the settings of a sound."""

    def poll(cls, context):
        obj = operators.selected(context)
        sound = access.active(obj) if obj is not None and access.editable(obj) else None
        if sound is None or name not in ONLY:
            return sound is not None
        key, wanted = ONLY[name]
        return access.read(sound, key) == wanted

    def draw(self, context):
        sound = access.active(context.object)
        draw_section(self.layout, context.object.soundstage.sound, section, schema.SOURCE_KEYS,
                     lambda key: access.read(sound, key), sound)

    return type(f"SOUNDSTAGE_PT_sound_{name}", (Sidebar, bpy.types.Panel), {
        "bl_label": section.title, "bl_parent_id": "SOUNDSTAGE_PT_sound", "bl_options": {"DEFAULT_CLOSED"},
        "poll": classmethod(poll), "draw": draw})


def scene_section(name: str, section: Section, parent: str, extra=None) -> type:
    """The sub-panel for a part of the settings of the scene."""

    def draw(self, context):
        scene = context.scene
        draw_section(self.layout, scene.soundstage.settings, section, schema.SCENE_SETTINGS,
                     lambda key: access.read_scene(scene, key))
        if extra:
            extra(self.layout, context)

    return type(f"{parent}_{name}", (Sidebar, bpy.types.Panel), {
        "bl_label": section.title, "bl_parent_id": parent, "bl_options": {"DEFAULT_CLOSED"}, "draw": draw})


class SOUNDSTAGE_UL_objects(bpy.types.UIList):
    """The objects of the scene that make a sound."""

    def draw_item(self, _context, layout, _data, obj, _icon, _active_data, _active_property, _index=0, _flags=0):
        found = access.sounds(obj)
        row = layout.row(align=True)
        row.label(text=obj.name, icon="OUTLINER_OB_SPEAKER" if obj.type == "SPEAKER" else "OBJECT_DATA")
        what = bpy.path.basename(access.read(found[0], "sample")) or "no sound yet"
        name = row.row()
        name.active = False
        name.label(text=what if len(found) == 1 else f"{len(found)} sounds")
        muted = all(access.read(s, "muted") for s in found)
        row.operator("soundstage.mute_object", text="", emboss=False,
                     icon="MUTE_IPO_ON" if muted else "MUTE_IPO_OFF").name = obj.name

    def filter_items(self, _context, data, prop):
        text = self.filter_name.lower()
        shown = self.bitflag_filter_item
        flags = [shown if (tag.PROP in o or o.type == "SPEAKER") and text in o.name.lower() else 0
                 for o in getattr(data, prop)]
        return flags, []


class SOUNDSTAGE_PT_objects(Sidebar, bpy.types.Panel):
    bl_label = "Sounds in the Scene"

    def draw_header_preset(self, context):
        self.layout.label(text=str(sum(tag.PROP in o or o.type == "SPEAKER" for o in context.scene.objects)))

    def draw(self, context):
        scene = context.scene
        self.layout.template_list("SOUNDSTAGE_UL_objects", "", scene, "objects", scene.soundstage, "row", rows=3)


class SOUNDSTAGE_MT_environment(bpy.types.Menu):
    bl_label = "Environment"

    def draw(self, _context):
        layout = self.layout
        layout.operator_context = "INVOKE_DEFAULT"
        layout.operator("soundstage.search_environment", text="Search...", icon="VIEWZOOM")
        layout.operator("soundstage.impulse_response", text="Impulse Response...", icon="FILE_SOUND")
        layout.separator()
        layout.operator("soundstage.set_environment", text="None").name = ""
        for i, group in enumerate(labels.ENVIRONMENTS):
            layout.menu(f"SOUNDSTAGE_MT_environment_{i}", text=group)


def environment_menu(i: int, group: str) -> type:
    """The sub-menu for a group of environments."""

    def draw(self, _context):
        for name in labels.ENVIRONMENTS[group]:
            self.layout.operator("soundstage.set_environment", text=labels.environment(name)).name = name

    return type(f"SOUNDSTAGE_MT_environment_{i}", (bpy.types.Menu,), {"bl_label": group, "draw": draw})


class SOUNDSTAGE_PT_environment(Sidebar, bpy.types.Panel):
    bl_label = "Environment"

    def draw(self, context):
        layout, scene = self.layout, context.scene
        reverb = access.read_scene(scene, "reverb")
        known = bool(reverb) and reverb.lower() in presets.presets()
        row = layout.row(align=True)
        row.menu("SOUNDSTAGE_MT_environment", icon="WORLD", text="None (No Echo)" if not reverb else
                 operators.title(reverb) if known else bpy.path.basename(reverb))
        row.operator_context = "INVOKE_DEFAULT"
        row.operator("soundstage.search_environment", text="", icon="VIEWZOOM")
        for problem in schema.validate_settings(tag.get_scene_settings(scene)):
            alert = layout.row()
            alert.alert = True
            wrapped(context, alert, labels.in_words(problem), "ERROR")
        if known:
            about = layout.row()
            about.active = False
            wrapped(context, about, labels.environment(reverb.lower()))
        elif reverb:
            layout.prop(scene.soundstage.settings, "reverb", text="")
        layout.use_property_split = True
        layout.use_property_decorate = False
        if reverb:
            layout.prop(scene.soundstage.settings, "reverb_send_db")
        draw_ground(layout, scene.soundstage.settings, "ground")


def draw_blocks(layout, context) -> None:
    """How the selected object treats sound."""
    if (obj := operators.selected(context)) is not None and obj.type not in ("CAMERA", "LIGHT", "SPEAKER"):
        box = layout.box()
        box.label(text=obj.name, icon="OBJECT_DATA")
        box.enabled = access.editable(obj)
        box.prop(obj.soundstage, "blocks")
        draw_ground(box, obj.soundstage, "ground")


class SOUNDSTAGE_PT_render(Sidebar, bpy.types.Panel):
    bl_label = "Render Sound"

    def draw(self, context):
        layout, scene = self.layout, context.scene
        running = job.current is not None and job.current.running
        big = layout.column()
        big.scale_y = 1.5
        if running:
            row = big.row(align=True)
            step = job.STEPS[job.current.step]
            row.progress(factor=job.current.share, text=f"{step}, {100 * job.current.share:.0f} %")
            row.operator("soundstage.cancel", text="", icon="X")
            if job.current.first_time:
                wrapped(context, layout, "The first render also prepares the engine for this computer. "
                        "Later ones are quicker.", "INFO")
            elif job.current.detail:
                layout.label(text=job.current.detail)
        else:
            big.operator("soundstage.render", icon="PLAY")
            if operators.last_motion(scene):
                layout.operator("soundstage.render", text="Render with Last Motion").keep_motion = True
            if (why := operators.obstacle(scene)) is not None:
                wrapped(context, layout, why, "INFO")
        settings = layout.column()
        settings.enabled = not running
        settings.use_property_split = True
        settings.use_property_decorate = False
        settings.prop(scene.soundstage, "output", placeholder=operators.output_file(scene).name if bpy.data.filepath else "")
        settings.prop(scene.soundstage, "loudness")
        settings.prop(scene.soundstage, "place")
        settings.prop(scene.soundstage, "stems")
        if scene.use_preview_range:
            settings.prop(scene.soundstage, "preview_range")
        if job.current is not None and not running and job.current.scene() == scene:
            draw_result(context, layout, job.current)
        draw_playback(context, layout, scene)


def draw_result(context, layout, done: job.Job) -> None:
    """What came out of the last render."""
    if done.cancelled:
        layout.label(text="Cancelled", icon="CANCEL")
        return
    box = layout.box()

    def say(message: str, icon: str) -> None:
        text = labels.in_words(message).replace(os.path.dirname(bpy.data.filepath) + os.sep, "")
        column = box.column()
        column.alert = icon == "ERROR"
        wrapped(context, column, text, icon, boxed=True)

    if done.report is None:
        for message in done.errors:
            say(message, "ERROR")
    else:
        master, frames = done.report["master"], done.report["frames"]
        loud = master["lufs_integrated"]
        say(f"{done.output.name}: frames {frames[0]} to {frames[1]}, "
            + (f"{loud} LUFS" if loud is not None else "too short or too quiet for a loudness")
            + f", made in {done.seconds:.0f} s", "CHECKMARK")
        for message in done.warnings:
            say(message, "ERROR")
        for message in done.hints:
            say(message, "INFO")
        if done.place and not done.stereo:
            made_for = "players of 360° videos" if done.report["channels"] == "ambisonic" else "loudspeakers around the listener"
            say(f"The file is for {made_for}, not for Blender's sequencer. To hear the scene here, render it in Stereo", "INFO")
    if done.log:
        box.operator("soundstage.copy_log", icon="COPYDOWN")


def draw_playback(context, layout, scene) -> None:
    """What keeps the mix in the sequencer from being heard, and how to take it out."""
    strip = place.strip_of(scene)
    if strip is None:
        return
    column = layout.column(align=True)
    if scene.sync_mode == "NONE" or not scene.use_audio:
        column.operator("soundstage.play_in_time", icon="PLAY")
    image = scene.render.image_settings
    if image.media_type == "VIDEO" and scene.render.ffmpeg.audio_codec == "NONE":
        column.operator("soundstage.sound_in_video", icon="FILE_MOVIE")
    column.operator("soundstage.remove_mix", icon="TRASH")


CLASSES = (
    SOUNDSTAGE_MT_starter, SOUNDSTAGE_PT_sound, SOUNDSTAGE_MT_distance,
    *(sound_section(name, section) for name, section in SOUND.items()),
    SOUNDSTAGE_UL_objects, SOUNDSTAGE_PT_objects,
    SOUNDSTAGE_MT_environment, *(environment_menu(i, group) for i, group in enumerate(labels.ENVIRONMENTS)),
    SOUNDSTAGE_PT_environment,
    *(scene_section(name, section, "SOUNDSTAGE_PT_environment", draw_blocks if name == "obstacles" else None)
      for name, section in ENVIRONMENT.items()),
    SOUNDSTAGE_PT_render, *(scene_section(name, section, "SOUNDSTAGE_PT_render") for name, section in RENDER.items()))


def register() -> None:
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister() -> None:
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
