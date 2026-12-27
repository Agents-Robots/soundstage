"""The settings as Blender properties, one for each key that the engine reads, made from the schema and its labels.

They hold no values: reading and writing goes to the tags, speakers and scene settings (access.py). A key
that can be off (null) has a switch ``<key>_on`` beside its value. What only concerns a render started
from the panel (file, loudness, ...) is kept in ``scene.soundstage``.
"""

import math
import re
from collections.abc import Callable

import bpy
from bpy.props import (
    BoolProperty,
    EnumProperty,
    FloatProperty,
    FloatVectorProperty,
    IntProperty,
    PointerProperty,
    StringProperty,
)

from soundstage.blender import emitters, labels, schema

from . import access


def exact(value: float) -> float:
    """A 32-bit number from Blender as it was typed: 0.3, not 0.30000001192."""
    return float(f"{value:.7g}")


def parse_frames(text: str) -> list[float]:
    """Frames from a text field: "100, 160 220.5"."""
    return sorted({float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", text)})


def parse_levels(text: str) -> list[float]:
    """Levels from a text field, in the order of the frames: "0, -3 -1.5"."""
    return [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", text)]


def numbers_text(numbers: object) -> str:
    if numbers is None:
        return ""
    return ", ".join(f"{x:g}" for x in (numbers if isinstance(numbers, list) else [numbers]))


def parse_files(text: str) -> list[str]:
    """Files from a text field, separated by semicolons."""
    return [access.relative(path.strip()) for path in text.split(";") if path.strip()]


UNITS = {"m": "LENGTH", "m/s": "VELOCITY", "s": "TIME_ABSOLUTE"}
"""Units that Blender shows itself, in the scene's system."""


def _metre() -> float:
    """One metre in Blender's units, in which it wants its lengths."""
    return 1.0 / bpy.context.scene.unit_settings.scale_length


def _start(key: str, label: labels.Label) -> object:
    """The value that a setting gets when it is switched on."""
    return float(bpy.context.scene.frame_end) if key == "end_frame" else label.start


def _tooltip(key: str, label: labels.Label) -> str:
    return f"{label.help}.\nIn scripts: {key}"


def _touchable(_self, context, _text) -> list[tuple[str, str]]:
    return ([(o.name, "Object") for o in context.scene.objects if o.type == "MESH"]
            + [(c.name, "Collection") for c in context.scene.collection.children_recursive if c.all_objects])


def _bones(self, _context, _text) -> list[str]:
    rig = emitters.rig_of(self.id_data)
    return rig.pose.bones.keys() if rig else []


NAMES = {"contact_with": _touchable, "bone": _bones}
"""Keys that name something in the file: what the field offers."""


def _properties(key: str, field: schema.Field, label: labels.Label, read: Callable, write: Callable) -> dict:
    """The properties for one key. ``read(owner, key)`` and ``write(owner, key, value)`` get at its value."""
    name = f"{label.name} ({label.unit})" if label.unit and label.unit not in UNITS else label.name
    words = {"name": name, "description": _tooltip(key, label)}

    def get(self):
        value = read(self.id_data, key)
        return _start(key, label) if value is None else value

    def set_(self, value):
        write(self.id_data, key, value)

    if field.kind in ("float", "int"):
        limits = {name: value for name, value in (("min", field.min), ("max", field.max)) if value is not None}
        if label.usual:
            limits |= {"soft_min": label.usual[0], "soft_max": label.usual[1]}
        if field.kind == "int":
            limits = {name: int(value) for name, value in limits.items()}
            value = IntProperty(**words, **limits, get=lambda self: int(get(self)), set=set_)
        else:
            fine = label.usual is not None and label.usual[1] <= 5
            shown = _metre if label.unit in ("m", "m/s") else lambda: 1.0
            low = -math.inf if field.min is None else field.min
            value = FloatProperty(**words, **limits, precision=2 if fine else 1, step=5 if fine else 50,
                                  unit=UNITS.get(label.unit, "NONE"), get=lambda self: get(self) * shown(),
                                  set=lambda self, value: set_(self, max(exact(value / shown()), low)))
        if not field.nullable:
            return {key: value}
        return {key: value, f"{key}_on": BoolProperty(
            **words, get=lambda self: read(self.id_data, key) is not None,
            set=lambda self, on: write(self.id_data, key, _start(key, label) if on else None))}
    if field.kind == "bool":
        return {key: BoolProperty(**words, get=lambda self: bool(get(self)), set=set_)}
    if field.kind == "choice":
        items = [(c, *label.choices[c], i) for i, c in enumerate(field.choices)]
        return {key: EnumProperty(
            **words, items=items, set=lambda self, i: set_(self, field.choices[i]),
            get=lambda self: field.choices.index(v) if (v := str(read(self.id_data, key))) in field.choices else 0)}
    if field.kind == "ground":
        return _grounds(key, words, [("OFF", "None", "Sound comes to the camera on the straight way alone")],
                        lambda owner: read(owner, key),
                        lambda owner, value: write(owner, key, None if value == "off" else value))
    if field.kind == "vec3":
        return {key: FloatVectorProperty(**words, size=3, precision=2, get=get,
                                         set=lambda self, value: set_(self, [exact(v) for v in value]))}
    if field.kind == "phase":
        def at(self):
            value = read(self.id_data, key)
            return label.start if isinstance(value, str) else value

        return {key: FloatProperty(**words, min=0.0, precision=2, unit="TIME_ABSOLUTE", get=at,
                                   set=lambda self, value: set_(self, exact(value))),
                f"{key}_random": BoolProperty(
                    name="Random", description=words["description"], get=lambda self: isinstance(get(self), str),
                    set=lambda self, on: set_(self, "random" if on else label.start))}
    if field.kind == "frames":
        def first(self):
            value = read(self.id_data, key)
            value = value[0] if isinstance(value, list) else value
            return float(bpy.context.scene.frame_start) if value is None else value

        def set_frames(self, text):
            if frames := parse_frames(text):  # without a number, the field keeps what it had
                set_(self, frames)

        return {
            "frames": StringProperty(**words, get=lambda self: numbers_text(read(self.id_data, key)), set=set_frames),
            key: FloatProperty(name="From Frame", description="Frame at which the repeating sound begins; off: it runs "
                               f"since before the shot.\nIn scripts: {key}", precision=1, step=100, get=first,
                               set=lambda self, value: set_(self, exact(value))),
            f"{key}_on": BoolProperty(
                name="Starts Later", description="The repeating sound begins within the shot, not before it",
                get=lambda self: read(self.id_data, key) is not None,
                set=lambda self, on: set_(self, float(bpy.context.scene.frame_current) if on else None))}
    if field.kind == "db_list":
        return {key: StringProperty(**words, get=lambda self: numbers_text(read(self.id_data, key)),
                                    set=lambda self, text: set_(self, parse_levels(text) or None))}
    if field.kind == "str_list":
        return {key: StringProperty(**words, get=lambda self: "; ".join(read(self.id_data, key)),
                                    set=lambda self, text: set_(self, parse_files(text) or None))}
    if field.kind == "str":
        path = {"subtype": "FILE_PATH", "options": {"PATH_SUPPORTS_BLEND_RELATIVE"}} if key in ("sample", "hrtf") else \
            {"subtype": "DIR_PATH", "options": {"PATH_SUPPORTS_BLEND_RELATIVE"}} if key == "samples_root" else {}
        offered = {"search": NAMES[key], "search_options": {"SORT", "SUGGESTION"}} if key in NAMES else {}
        return {key: StringProperty(**words, **path, **offered, get=lambda self: read(self.id_data, key) or "",
                                    set=lambda self, text: set_(self, (access.relative(text) if path else text) or None))}
    raise NotImplementedError(f"{key}: no property for the kind {field.kind!r}")


OWN_VALUE = 200.0
"""What a ground starts with that is given by its number: that of grass."""


def _grounds(key: str, words: dict, first: list[tuple[str, str, str]], read: Callable, write: Callable) -> dict:
    """The properties for a kind of ground: the choice, and the number behind it for one that has no name.
    ``first`` are the choices before the kinds: what stands for no value (None), and for no ground."""
    kinds = labels.SCENE["ground"].choices
    items = [*first, *((name, *kinds[name]) for name in schema.GROUNDS),
             ("NUMBER", "By Its Number", "A ground given by its flow resistivity, as measured or from a table")]
    names = [name for name, *_ in items]

    def get(self):
        value = read(self.id_data)
        try:
            flow = schema.resistivity(value)
        except ValueError:
            return 0
        kind = value.strip().lower() if isinstance(value, str) else ""
        return names.index("AUTO" if value is None and "AUTO" in names else "OFF" if flow is None else
                           kind if kind in schema.GROUNDS else "NUMBER")

    def set_(self, i):
        write(self.id_data, {"AUTO": None, "OFF": "off", "NUMBER": OWN_VALUE}.get(names[i], names[i]))

    low, high = schema.RESISTIVITIES
    return {key: EnumProperty(**words, items=[(*item, i) for i, item in enumerate(items)], get=get, set=set_),
            f"{key}_number": FloatProperty(
                name="kPa s/m²", description="Flow resistivity of the ground: the higher, the harder. Grass about 200, "
                "asphalt 20000", min=low, max=high, precision=0, step=1000,
                get=lambda self: schema.resistivity(read(self.id_data)) or OWN_VALUE,
                set=lambda self, value: write(self.id_data, exact(value)))}


def settings_group(name: str, fields: dict, words: dict, read: Callable, write: Callable) -> type:
    """A property group with the settings that the engine implements."""
    found = {}
    for key, field in fields.items():
        if schema.implemented(key, field):
            found |= _properties(key, field, words[key], read, write)
    return type(name, (bpy.types.PropertyGroup,), {"__annotations__": found, "__doc__": "Settings as properties."})


def _read_sound(obj, key: str) -> object:
    sound = access.active(obj)
    return access.default(key) if sound is None else access.read(sound, key)


def _write_sound(obj, key: str, value: object) -> None:
    if (sound := access.active(obj)) and access.editable(obj):
        access.write(sound, key, value)


SoundSettings = settings_group("SOUNDSTAGE_PG_sound", schema.SOURCE_KEYS, labels.SOURCE, _read_sound, _write_sound)
SceneSettings = settings_group("SOUNDSTAGE_PG_scene", schema.SCENE_SETTINGS, labels.SCENE, access.read_scene,
                               access.write_scene)

OCCLUDER, GROUND = "sfx_occluder", "sfx_ground"
_BLOCKS = (
    ("AUTO", "By Its Size", "Its bounding box, or the boxes of its parts, stand in the way of sound if it is large enough", 0),
    ("OFF", "Never", "Sound passes: foliage, fences, nets, scaffolding, helper objects", 1),
    ("MESH", "By Its Shape", "Its exact faces stand in the way: arches, gates, hollow buildings. For objects that do not "
     "move", 2),
)


def _blocks(self) -> int:
    value = self.id_data.get(OCCLUDER)
    return 0 if value is None else 2 if value == "mesh" else 1


def _set_blocks(self, i: int) -> None:
    if i:
        self.id_data[OCCLUDER] = "mesh" if i == 2 else "off"
    elif OCCLUDER in self.id_data:
        del self.id_data[OCCLUDER]


def _write_ground(obj, value: object) -> None:
    if value is not None:
        obj[GROUND] = value
    elif GROUND in obj:
        del obj[GROUND]


class ObjectSettings(bpy.types.PropertyGroup):
    """``object.soundstage``"""

    active: IntProperty(name="Active Sound", min=0)
    sound: PointerProperty(type=SoundSettings)
    blocks: EnumProperty(name="Blocks Sound", description="Whether this object muffles the sounds behind it.\n"
                         f"In scripts: {OCCLUDER}", items=_BLOCKS, get=_blocks, set=_set_blocks)


ObjectSettings.__annotations__.update(_grounds("ground", {
    "name": "Ground", "description": "Whether this object mirrors sound as the ground does, and what it is made of.\n"
    f"In scripts: {GROUND}"}, [
        ("AUTO", "As the Scene", "If it is wide and flat, it is what the ground of the scene is made of"),
        ("OFF", "Never", "It mirrors no sound")], lambda obj: obj.get(GROUND), _write_ground))


def _row(self) -> int:
    obj = bpy.context.view_layer.objects.active
    return -1 if obj is None else self.id_data.objects.find(obj.name)


def _set_row(self, i: int) -> None:
    layer, obj = bpy.context.view_layer, self.id_data.objects[i]
    if obj.name not in layer.objects:
        return
    for other in bpy.context.selected_objects:
        other.select_set(False)
    obj.select_set(True)
    layer.objects.active = obj


class RenderSettings(bpy.types.PropertyGroup):
    """``scene.soundstage``"""

    settings: PointerProperty(type=SceneSettings)
    row: IntProperty(name="Object with Sound", get=_row, set=_set_row)
    output: StringProperty(
        name="Output", subtype="FILE_PATH", options={"PATH_SUPPORTS_BLEND_RELATIVE"},
        description="Sound file to write: .wav, .flac, .mp3 or .ogg. Empty: the name of the .blend, beside it")
    loudness: EnumProperty(
        name="Loudness", description="Loudness of the finished mix. Peaks stay below -1 dB in any case", default="-16",
        items=(("-14", "Online Video (-14 LUFS)", "As YouTube and others play it"),
               ("-16", "General (-16 LUFS)", "Between online video and broadcast"),
               ("-23", "Broadcast (-23 LUFS)", "European broadcast, EBU R 128"),
               ("off", "As in the Scene", "The level that the volumes and distances give")))
    stems: BoolProperty(
        name="One File per Group", description="Also write each group and the echo as files of their own, for mixing in "
        "another program")
    preview_range: BoolProperty(
        name="Preview Range Only", description="Render only the preview range of the timeline (P in the timeline), to try "
        "something out")
    place: BoolProperty(
        name="Into the Sequencer", default=True, description="Put the finished mix into the video sequencer of this scene, "
        "where Blender plays it with the animation and writes it into rendered videos")


CLASSES = (SoundSettings, SceneSettings, ObjectSettings, RenderSettings)


def register() -> None:
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Object.soundstage = PointerProperty(type=ObjectSettings)
    bpy.types.Scene.soundstage = PointerProperty(type=RenderSettings)


def unregister() -> None:
    del bpy.types.Object.soundstage, bpy.types.Scene.soundstage
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
