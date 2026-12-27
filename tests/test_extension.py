"""The Blender extension: built, installed into a user folder of its own and used in Blender (marker ``blender``).

Needs Blender 5.1 or newer and the packages that ``python tools/build_extension.py`` has fetched once.
"""

import json
import os
import platform
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf
from test_blender_sources import CAMERA

from soundstage.cli import main

from conftest import RATE

REPO = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.blender

HEAD = CAMERA + """
from types import SimpleNamespace
from bl_ext.user_default.soundstage import access, job, operators, panels, place, props
ops = bpy.ops.soundstage
def select(*objects):
    for o in bpy.context.selected_objects:
        o.select_set(False)
    for o in objects:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objects[-1] if objects else None
def empty(name, x=0.0):
    o = bpy.data.objects.new(name, None)
    s.collection.objects.link(o)
    o.location = (x, 5, 0)
    bpy.context.view_layer.update()
    select(o)
    return o
def file(path):
    folder, name = os.path.split(path)
    return {"directory": folder, "files": [{"name": name}]}
def refused(call, **options):
    try:
        return call(**options) == {"CANCELLED"}
    except RuntimeError as e:
        return str(e)
def save():
    bpy.ops.wm.save_as_mainfile(filepath=BLEND)
"""


@pytest.fixture(scope="session")
def profile(tmp_path_factory):
    """A user folder of Blender in which the extension is installed."""
    said = subprocess.run(["blender", "--version"], capture_output=True, text=True).stdout
    if tuple(int(x) for x in re.search(r"Blender (\d+)\.(\d+)", said).groups()) < (5, 1):
        pytest.skip("the extension needs Blender 5.1")
    system = {"linux": "linux-x64", "win32": "windows-x64", "darwin": "macos-arm64"}[sys.platform]
    if system == "macos-arm64" and platform.machine() != "arm64":
        pytest.skip("no extension for this system")
    to = REPO / "out" / "extension"
    if not any((to / "wheels" / system).glob("*.whl")):
        pytest.skip("run tools/build_extension.py once: it fetches the packages of the extension")
    subprocess.run([sys.executable, str(REPO / "tools" / "build_extension.py"), "--platform", system], check=True,
                   capture_output=True)
    newest = max(to.glob(f"soundstage-*-{system.replace('-', '_')}.zip"), key=os.path.getmtime)
    folder = tmp_path_factory.mktemp("blender-user")
    subprocess.run(["blender", "--command", "extension", "install-file", "-r", "user_default", "-e", str(newest)],
                   check=True, capture_output=True, env={**os.environ, "BLENDER_USER_RESOURCES": str(folder)})
    return folder


@pytest.fixture
def run(profile, tmp_path):
    """Run lines in Blender with the extension, in a scene with a camera. Returns what they print."""

    def run(lines, blend="shot.blend"):
        script = tmp_path / "script.py"
        script.write_text(f"import os\nBLEND = {str(tmp_path / blend)!r}\n{HEAD}\n{lines}", encoding="utf-8")
        done = subprocess.run(["blender", "-b", "--python-exit-code", "1", "--python", str(script)], capture_output=True,
                              text=True, encoding="utf-8", errors="replace",
                              env={**os.environ, "BLENDER_USER_RESOURCES": str(profile)})
        assert done.returncode == 0, done.stdout + done.stderr
        return done.stdout

    return run


@pytest.fixture
def hum(wav):
    """Half a second of noise."""
    return wav("hum.wav", 0.2 * np.random.default_rng(3).standard_normal(RATE // 2))


def test_every_setting_stands_in_the_panels_once(run):
    run("""
from soundstage.blender import schema
def implemented(fields):
    return sorted(key for key, field in fields.items() if schema.implemented(key, field))
def shown(main, *parts):
    return sorted([*main, *(key for part in parts for section in part.values() for key in section.keys)])
assert shown(panels.SOUND_MAIN, panels.SOUND) == implemented(schema.SOURCE_KEYS)
assert shown(panels.ENVIRONMENT_MAIN, panels.ENVIRONMENT, panels.RENDER) == implemented(schema.SCENE_SETTINGS)
for part, fields in ((panels.SOUND, schema.SOURCE_KEYS), (panels.ENVIRONMENT, schema.SCENE_SETTINGS)):
    for section in part.values():
        needs = [*section.needs.values(), *([section.all_need] if section.all_need else [])]
        assert set(section.needs) <= set(section.keys) and {key for need in needs for key in need[:-1]} <= set(fields)
""")


SOUND = {
    "gain_db": -4.5, "pitch": 1.25, "loop_phase": 0.25, "loop_crossfade": 0.1, "end_frame": 50.0, "fade_in": 0.2,
    "fade_out": 0.3, "sync_to_picture": True, "distance_model": "linear_clamped", "rolloff": 0.5, "ref_distance": 2.5,
    "max_distance": 80.0, "offset": [0.0, 0.5, 1.0], "cone_inner_deg": 90.0, "cone_outer_deg": 180.0,
    "cone_outer_gain_db": -20.0, "cone_size_m": 0.4, "forward_axis": "Y", "doppler": 0.5, "boom_length_m": 20.0, "boom_gap_s": 0.15,
    "boom_db": -3.0, "air_absorption": 2.0, "occlusion": False,
    "occlusion_mode": "occlusion", "occlusion_radius": 1.5, "ground_reflection": False, "reverb_send_db": -7.0, "group": "engines", "frame": 10.0,
    "gain_jitter_db": 2.5, "pitch_jitter": 0.05, "contact_level": 0.5, "contact_speed": 1.5, "contact_min_speed": 0.25,
    "contact_reach": 0.05}
SCENE = {
    "speed_of_sound": 400.0, "doppler_factor": 0.5, "doppler_level": 0.5, "air_absorption": 2.0, "air_temperature_c": 5.0,
    "air_humidity_pct": 30.0, "teleport_speed": 700.0, "channels": "ambisonic", "ambisonic_order": 3,
    "panner": "amplitude", "hrtf": None, "pan_law": "power", "pan_reference": "camera",
    "screen_edge_deg": 20.0, "itd_scale": 0.3, "ild_limit_db": None, "near_ild": 0.4, "head_shadow": 0.2, "head_radius": 0.1,
    "rear_cutoff_hz": 5000.0, "rear_gain_db": -3.0, "master_gain_db": -1.0, "substeps": 2, "pad_seconds": 1.5,
    "quality": "high", "occlusion_gain_db": -20.0, "occlusion_cutoff_hz": 900.0, "reverb_send_db": -3.0,
    "reverb_room_rolloff": 0.5, "reverb_send_law": "efx", "reverb_critical_m": 12.0, "reverb_radius_m": 40.0, "occlusion_rate": 5.0,
    "occluder_min_size": 3.0, "ground": "gravel", "instance_limit": 8, "cull_db": None, "detail_voices": 16}


def test_values_of_the_panels_are_those_of_the_engine(run, hum, tmp_path):
    """The same values set in the panel on an object and on a speaker, as the bake finds them."""
    run(f"""
def set_all(group, values):
    for key, value in values.items():
        if f"{{key}}_on" in group.bl_rna.properties:
            setattr(group, f"{{key}}_on", value is not None)
        if value is not None:
            setattr(group, key, value)
thing = empty("Thing")
ops.add_sound(**file({hum!r}), plays="loop")
bpy.ops.object.speaker_add(location=(0, 5, 0))
bpy.context.object.name = "Speaker"
ops.add_sound(**file({hum!r}), plays="loop")
for name in ("Thing", "Speaker"):
    set_all(bpy.data.objects[name].soundstage.sound, {SOUND!r})
    sound = access.active(bpy.data.objects[name])
    assert not access.problems(sound), access.problems(sound)
    for key, value in {SOUND!r}.items():
        assert access.read(sound, key) == value, (name, key, access.read(sound, key))
set_all(s.soundstage.settings, {SCENE!r})
assert ops.set_environment(name="city_streets") == {{"FINISHED"}}
assert bpy.data.objects["Speaker"].data.sound.filepath == "//hum.wav" or not bpy.data.filepath
save()
""")
    assert main(["bake", str(tmp_path / "shot.blend"), "--out", str(tmp_path / "bake")]) == 0
    baked = json.loads((tmp_path / "bake" / "scene.json").read_text())
    assert {s["id"] for s in baked["sources"]} == {"Thing:0", "Speaker:speaker"}
    for source in baked["sources"]:
        for key, value in SOUND.items():
            assert source[key] == value, (source["id"], key)
    assert {key: baked["settings"][key] for key in SCENE} == SCENE
    assert baked["settings"]["reverb"] == "city_streets"


def test_the_kind_of_ground(run):
    run("""
floor, settings = empty("Floor"), s.soundstage.settings
for holder, group, start, read in (
        (floor, floor.soundstage, "AUTO", lambda: floor.get("sfx_ground")),
        (s, settings, "OFF", lambda: s["sfx_settings"].to_dict().get("ground") if "sfx_settings" in s else None)):
    assert group.ground == start and read() is None
    group.ground = "asphalt"
    assert group.ground == read() == "asphalt"
    group.ground = "NUMBER"
    assert group.ground == "NUMBER" and read() == group.ground_number == 200
    group.ground_number = 350
    assert read() == 350 and group.ground == "NUMBER"
    group.ground = start
    assert group.ground == start and read() is None
floor["sfx_ground"] = " Water "
assert floor.soundstage.ground == "water"
floor["sfx_ground"] = 0
assert floor.soundstage.ground == "OFF"
floor.soundstage.ground = "OFF"
assert floor["sfx_ground"] == "off"
""")


def test_a_setting_that_is_switched_off_is_gone(run, hum):
    run(f"""
thing = empty("Thing")
ops.add_sound(**file({hum!r}), plays="once", distance="8")
sound = thing.soundstage.sound
assert thing["sfx"][0].to_dict() == {{"sample": {hum!r}, "mode": "once", "frame": [1.0], "ref_distance": 8.0}}
sound.fade_in_on = True
assert thing["sfx"][0]["fade_in"] == 0.5
sound.fade_in_on = False
assert "fade_in" not in thing["sfx"][0]
s.frame_set(12)
ops.add_frame()
assert sound.frames == "1, 12"
sound.frames = "nothing"
assert sound.frames == "1, 12"
sound.frames = "30 20.5"
assert list(thing["sfx"][0]["frame"]) == [20.5, 30.0]
sound.max_distance_on, sound.max_distance = True, 40
sound.ref_distance = 50  # beyond the maximum, which moves along
assert sound.max_distance == 50 and not access.problems(access.active(thing))
ops.remove_sound()
assert "sfx" not in thing
settings = s.soundstage.settings
settings.cull_db_on = False
assert s["sfx_settings"].to_dict() == {{"cull_db": None}}
settings.cull_db_on = True
assert settings.cull_db == -40
""")


def test_every_frame_keeps_its_level(run, hum, wav, tmp_path):
    """Levels of single frames and variants, on an object and on a speaker."""
    tick, tock = (wav(name, 0.3 * np.random.default_rng(4).standard_normal(4800)) for name in ("tick.wav", "tock.wav"))
    run(f"""
save()
empty("Thing")
bpy.ops.object.speaker_add(location=(0, 5, 0))
bpy.context.object.name = "Speaker"
for name in ("Thing", "Speaker"):
    s.frame_set(12)
    select(bpy.data.objects[name])
    ops.add_sound(**file({hum!r}), plays="once")
    group, sound = bpy.data.objects[name].soundstage.sound, access.active(bpy.data.objects[name])
    group.frames = "30, 10, 20"
    group.frame_gain_db = "0, -3 -6.5"
    assert group.frame_gain_db == "0, -3, -6.5" and access.frames(sound) == [10, 20, 30]
    s.frame_set(15)
    ops.add_frame()
    assert group.frame_gain_db == "0, 0, -3, -6.5"
    group.frames = "20, 30, 40"
    assert group.frame_gain_db == "-3, -6.5, 0"
    group.frame_gain_db = "-1"  # too few: the others are not changed
    assert group.frame_gain_db == "-1, 0, 0"
    group.mode = "loop"
    assert group.frame_gain_db == "" and not access.problems(sound)
    group.mode = "once"
    group.frames = "10, 30"
    group.frame_gain_db = "-2, 1"
    ops.add_variants(directory={str(tmp_path)!r}, files=[{{"name": "tick.wav"}}, {{"name": "hum.wav"}}])
    ops.add_variants(directory={str(tmp_path)!r}, files=[{{"name": "tock.wav"}}, {{"name": "tick.wav"}}])
    assert group.variants == "//tick.wav; //tock.wav", group.variants
    assert not access.problems(sound), access.problems(sound)
save()
""")
    assert main(["bake", str(tmp_path / "shot.blend"), "--out", str(tmp_path / "bake")]) == 0
    for source in json.loads((tmp_path / "bake" / "scene.json").read_text())["sources"]:
        assert (source["frame"], source["frame_gain_db"], source["variants"]) == ([10, 30], [-2, 1], [str(tick), str(tock)])


def test_the_button_and_the_command_line_make_the_same_sound(run, hum, tmp_path):
    """Sounds by a relative path, on a moving object, on a speaker and on an object of a linked file."""
    run(f"""
thing = empty("Thing")
save()
ops.add_sound(**file({hum!r}), plays="loop", distance="3")
bpy.data.libraries.write({str(tmp_path / "props.blend")!r}, {{thing}}, path_remap="ABSOLUTE")
bpy.data.objects.remove(thing)
""", "props_builder.blend")
    said = run(f"""
save()
car = empty("Car", -10)
car.keyframe_insert("location", frame=1)
car.location.x = 10
car.keyframe_insert("location", frame=60)
ops.add_sound(**file({hum!r}), plays="loop", distance="8")
assert car["sfx"][0]["sample"] == "//hum.wav"
s.frame_set(20)
bpy.ops.object.speaker_add(location=(3, 5, 0))
horn = bpy.context.object
ops.add_sound(**file({hum!r}), plays="once", distance="3")
assert horn.data.sound.filepath == "//hum.wav"
with bpy.data.libraries.load({str(tmp_path / "props.blend")!r}, link=True) as (there, here):
    here.objects = ["Thing"]
s.collection.objects.link(here.objects[0])
ops.set_environment(name="city_streets")
save()
car["sfx"] = [{{**car["sfx"][0].to_dict(), "gain_db": -3.0}}]  # not saved: the render takes the scene as it stands
assert ops.render() == {{"FINISHED"}}, job.current.errors
assert not job.current.warnings, job.current.warnings
assert {{x["id"] for x in job.current.report["sources"]}} == {{"Car:0", "Speaker:speaker", "Thing:0"}}
assert not job.current.folder.exists()
print("report", job.current.report["master"]["lufs_integrated"])
save()
car["sfx"] = [{{**car["sfx"][0].to_dict(), "gain_db": -9.0}}]
assert ops.render(keep_motion=True) == {{"FINISHED"}} and any("keeping the motion" in x for x in job.current.log)
s.frame_end = 50
assert ops.render(keep_motion=True) == {{"FINISHED"}} and "the frames" in job.current.hints[0], job.current.hints
s.frame_end = 60
car["sfx"] = [{{**car["sfx"][0].to_dict(), "gain_db": -3.0}}]
assert ops.render() == {{"FINISHED"}} and not job.current.hints
""")
    assert "report -16.0" in said
    button, rate = sf.read(tmp_path / "shot.wav")
    assert rate == RATE and len(button) == round(60 / 24 * RATE)
    assert main(["make", str(tmp_path / "shot.blend"), "-o", str(tmp_path / "again.wav")]) == 0
    np.testing.assert_allclose(button, sf.read(tmp_path / "again.wav")[0], atol=2e-5)


def test_the_mix_in_the_sequencer(run, hum, tmp_path):
    run(f"""
save()
bpy.ops.object.speaker_add(location=(0, 5, 0))
radio = bpy.context.object
ops.add_sound(**file({hum!r}), plays="loop")
other = s.sequence_editor_create().strips.new_sound("Voice", {hum!r}, 1, 1)
film = bpy.data.scenes.new("Film")
bpy.data.workspaces["Rendering"].sequencer_scene = film
assert ops.render() == {{"FINISHED"}}
assert {{w.name for w in bpy.data.workspaces if w.sequencer_scene != s}} == {{"Rendering"}}  # chosen by the user
strip = place.strip_of(s)
assert (strip.name, strip.channel, strip.content_start, strip.content_duration) == ("SoundStage Mix", 2, 1, 60)
assert strip.sound.filepath == "//shot_Scene.wav"  # the file has two scenes
assert radio.data.muted and not access.read(access.active(radio), "muted")  # quiet in Blender, there in the mix
s.sequence_editor.strips.remove(other)
bpy.ops.sound.mixdown(filepath={str(tmp_path / "playback.wav")!r}, container="WAV", codec="PCM", format="F32")

strip.volume, strip.name = 0.5, "My Mix"  # what is changed on the strip stays
assert ops.render() == {{"FINISHED"}}
assert place.strip_of(s) == strip and strip.volume == 0.5 and radio.data.muted
s.frame_end = 48
assert ops.render() == {{"FINISHED"}}
strip = place.strip_of(s)
assert (strip.name, strip.volume, strip.channel, strip.content_duration) == ("My Mix", 0.5, 2, 48)
assert len(s.sequence_editor.strips) == 1 and len(bpy.data.sounds) == 2

ops.remove_mix()
assert place.strip_of(s) is None and not radio.data.muted and len(bpy.data.sounds) == 1
s.soundstage.place = False
s.soundstage.output = "//elsewhere/mix.flac"
s.soundstage.stems = True
assert ops.render() == {{"FINISHED"}}
assert place.strip_of(s) is None and not radio.data.muted
""")
    playback = sf.read(tmp_path / "playback.wav")[0]
    assert np.abs(playback).max() > 0.05
    assert (tmp_path / "elsewhere" / "mix.flac").exists() and (tmp_path / "elsewhere" / "mix_stem_sfx.flac").exists()


@pytest.mark.parametrize("channels, count", [("5.1", 6), ("ambisonic", 4)])
def test_other_formats_stay_out_of_the_sequencer(run, hum, tmp_path, channels, count):
    """Blender's sequencer would fold loudspeakers down to stereo, and take the channels of a 360° mix for loudspeakers."""
    run(f"""
save()
bpy.ops.object.speaker_add(location=(0, 5, 0))
radio = bpy.context.object
ops.add_sound(**file({hum!r}), plays="loop")
assert ops.render() == {{"FINISHED"}} and place.strip_of(s) and radio.data.muted
s.soundstage.settings.channels = {channels!r}
assert ops.render() == {{"FINISHED"}}
assert place.strip_of(s) is None and not radio.data.muted  # the strip of the stereo mix played the same file
""")
    assert sf.info(tmp_path / "shot.wav").channels == count


def test_ears_from_a_file(run, hum, tmp_path):
    """A head of the user's own, read by the package that comes with the extension: here one whose right ear hears a tenth."""
    h5py = pytest.importorskip("h5py")
    a, z = (x.ravel() for x in np.meshgrid(np.arange(0, 360, 15), np.arange(-75, 90, 15)))
    ir = np.zeros((len(a), 2, 256))
    ir[:, 0, 40], ir[:, 1, 40] = 1, 0.1
    with h5py.File(tmp_path / "own.sofa", "w") as sofa:
        sofa.attrs["SOFAConventions"] = np.bytes_("SimpleFreeFieldHRIR")
        sofa["Data.IR"], sofa["Data.SamplingRate"], sofa["Data.Delay"] = ir, [float(RATE)], np.zeros((1, 2))
        sofa["SourcePosition"] = np.stack([a, z, np.full(len(a), 1.5)], axis=1)
        sofa["SourcePosition"].attrs["Type"] = "spherical"
    run(f"""
save()
empty("Thing")
ops.add_sound(**file({hum!r}), plays="loop")
s.soundstage.settings.panner = "binaural"
s.soundstage.settings.hrtf_on = True
s.soundstage.settings.hrtf = "//own.sofa"
assert ops.render() == {{"FINISHED"}}, job.current.errors
""")
    left, right = np.sqrt(np.mean(sf.read(tmp_path / "shot.wav")[0] ** 2, axis=0))
    assert 20 * np.log10(left / right) == pytest.approx(20, abs=0.2)


def test_what_keeps_a_render_from_starting(run, hum, tmp_path):
    (tmp_path / "voice.wav").write_bytes(Path(hum).read_bytes())
    run("""
assert "Save the file first" in operators.obstacle(s)
save()
assert operators.obstacle(s) is None
assert refused(ops.render) and "no sound" in job.current.errors[0].lower(), job.current.errors
s.soundstage.output = "//voice.wav"
assert "choose another output" in operators.obstacle(s)
s.soundstage.output = "//mix.aiff"
assert "the output ends with" in operators.obstacle(s)
s.soundstage.output = "//mix"
assert operators.output_file(s).name == "mix.wav" and operators.obstacle(s) is None
s.camera = None
assert "camera" in operators.obstacle(s)
s.camera = cam
thing = empty("Thing")
thing["sfx"] = [{"sample": "//gone.wav"}]
assert refused(ops.render) and "gone.wav" in job.current.errors[0]
assert place.strip_of(s) is None
""")


def test_a_render_that_is_stopped_leaves_nothing(run, hum):
    run(f"""
import time
from pathlib import Path
s.frame_end = 2400  # long enough to be caught at each step
save()
empty("Thing")
ops.add_sound(**file({hum!r}), plays="loop")
for reached in (lambda r: True, lambda r: r.share > 0, lambda r: r.step == 1):
    render = job.start(s, Path(BLEND).with_suffix(".wav"), [], True, print)
    while not reached(render):
        assert not render.listen(), render.log
        time.sleep(0.01)
    assert render.running and render.folder.exists()
    job.stop()
    assert render.cancelled and not render.running and render.process.poll() is not None
    assert not render.folder.exists() and job.current is None
assert not Path(BLEND).with_suffix(".wav").exists()
""")


def test_an_object_of_another_file_gets_its_sound_on_an_empty(run, hum, tmp_path):
    run(f"""
thing = empty("Thing")
bpy.data.libraries.write({str(tmp_path / "props.blend")!r}, {{thing}})
bpy.data.objects.remove(thing)
save()
with bpy.data.libraries.load({str(tmp_path / "props.blend")!r}, link=True) as (there, here):
    here.objects = ["Thing"]
thing = here.objects[0]
s.collection.objects.link(thing)
select(thing)
assert not access.editable(thing)
ops.add_sound(**file({hum!r}))
holder = bpy.context.object
assert holder.parent == thing and len(access.sounds(holder)) == 1 and "sfx" not in thing
""")


def test_a_volume_that_changes(run, hum, tmp_path):
    """By a property that the panel makes, on an object and on a speaker, which has a volume of its own as well."""
    run(f"""
bpy.ops.object.speaker_add(location=(0, 5, 0))
for o in (empty("Thing"), bpy.data.objects["Speaker"]):
    select(o)
    ops.add_sound(**file({hum!r}))
    sound = access.active(o)
    o.soundstage.sound.gain_prop = "nothing"
    assert "gain_prop: 'nothing' is no number" in access.problems(sound)[0]
    o.soundstage.sound.gain_prop = ""
    assert access.read(sound, "gain_prop") is None and not access.problems(sound)
    ops.animate(key="gain_prop")
    ops.animate(key="pitch_prop")
    assert (o["sound_volume"], o["sound_pitch"]) == (0.0, 1.0) and not access.problems(sound)
    for frame, level in ((1, 0.0), (60, -20.0)):
        o["sound_volume"] = level
        o.keyframe_insert('["sound_volume"]', frame=frame)
bpy.data.speakers[0].volume = 0.5
bpy.data.speakers[0].keyframe_insert("volume", frame=1)
other = empty("Other")  # has no such property: gets the sound without
select(other, bpy.data.objects["Thing"])
ops.copy_sound()
assert "gain_prop" not in other["sfx"][0]
save()
""")
    assert main(["bake", str(tmp_path / "shot.blend"), "--out", str(tmp_path / "bake"), "--set", "pad_seconds=0",
                 "--substeps", "1"]) == 0
    sources = {s["id"]: s for s in json.loads((tmp_path / "bake" / "scene.json").read_text())["sources"]}
    with np.load(tmp_path / "bake" / "scene.npz") as arrays:
        gain = arrays["src_gain"]
    ends = {sid: gain[[0, -1], s["automation"]] for sid, s in sources.items() if "automation" in s}
    assert ends == {"Thing:0": pytest.approx([1, 0.1]), "Speaker:speaker": pytest.approx([0.5, 0.05])}


def test_sounds_at_contacts(run, hum, tmp_path):
    """A box that falls on a table and the floor, a speaker on it and a bone, set up in the panel."""
    run(f"""
def mesh(name, size, z):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 5, z))
    o = bpy.context.object
    o.name, o.scale = name, size
    return o
mesh("Floor", (9, 9, 1), -0.5)
mesh("Table", (1, 1, 0.1), 0.95)
box = mesh("Box", (0.2, 0.2, 0.2), 2.0)
for frame, z in ((1, 2.0), (11, 1.1), (21, 1.1), (31, 0.1)):
    box.location = (0 if frame < 20 else 2, 5, z) if frame != 21 else (2, 5, 1.1)
    box.keyframe_insert("location", frame=frame)
for layer in box.animation_data.action.layers:
    for curve in layer.strips[0].channelbags[0].fcurves:
        for point in curve.keyframe_points:
            point.interpolation = "LINEAR"
select(box)
ops.add_sound(**file({hum!r}), plays="contact")
group, sound = box.soundstage.sound, access.active(box)
assert box["sfx"][0]["mode"] == "contact" and "frame" not in box["sfx"][0] and access.frames(sound) == []
assert "Floor" in [name for name, _ in props._touchable(group, bpy.context, "")]
group.contact_with = "Tabel"
assert "did you mean Table?" in access.problems(sound)[0], access.problems(sound)
group.contact_with = ""
group.mode = "once"
assert group.frames == "1" and not access.problems(sound)
group.frames, group.frame_gain_db = "4, 5", "-1, -2"
group.mode = "contact"
assert box["sfx"][0].to_dict() == {{"sample": {hum!r}, "mode": "contact", "ref_distance": 3.0}}
bpy.ops.object.speaker_add(location=(0, 5, 2))
speaker = bpy.context.object
speaker.name, speaker.parent, speaker.matrix_parent_inverse = "Speaker", box, box.matrix_world.inverted()
ops.add_sound(**file({hum!r}), plays="loop")
sound, group = access.active(speaker), speaker.soundstage.sound
for mode in ("contact", "once", "contact"):
    group.mode = mode
    assert access.read(sound, "mode") == mode and not access.problems(sound), (mode, access.problems(sound))
assert "sfx_loop" not in speaker and "sfx_frame" not in speaker
group.contact_with = "Table"
bpy.ops.object.armature_add(location=(3, 5, 0))
rig = bpy.context.object
ops.add_sound(**file({hum!r}))
rig.soundstage.sound.bone = "Bonee"
assert "did you mean Bone?" in access.problems(access.active(rig))[0]
rig.soundstage.sound.bone = "Bone"
assert not access.problems(access.active(rig)) and list(props._bones(rig.soundstage.sound, None, "")) == ["Bone"]
select(empty("Other"), rig)
ops.copy_sound()
assert "bone" not in bpy.data.objects["Other"]["sfx"][0]
save()
assert ops.render() == {{"FINISHED"}}, job.current.errors
found = [operators.contacts_line(s, access.active(o)) for o in (box, speaker, rig)]
assert found == ["2 contacts with Table and Floor, the first at frame 11", "1 contact with Table, the first at frame 11", None], found
""")
    assert main(["bake", str(tmp_path / "shot.blend"), "--out", str(tmp_path / "bake")]) == 0
    sources = {s["id"]: s for s in json.loads((tmp_path / "bake" / "scene.json").read_text())["sources"]}
    assert sources["Box:0"]["contacts"]["with"] == ["Table", "Floor"]
    assert sources["Box:0"]["frame"] == pytest.approx([11, 31], abs=0.1)
    assert sources["Speaker:speaker"]["contacts"]["with"] == ["Table"]
    assert sources["Speaker:speaker"]["frame"] == pytest.approx([11], abs=0.1)


def test_starter_sounds(run, tmp_path):
    out = run("""
import json
said = refused(ops.add_starter, name="ball")
assert "Save the .blend first" in said and not list(s.objects)[1:], said
save()
folder = os.path.join(os.path.dirname(BLEND), "starter_sounds")
a = empty("A")
ops.add_starter(name="ball")
(ball,) = tag_of(a)
assert (ball["sample"], ball["mode"], ball["ref_distance"]) == ("//starter_sounds/ball_1.wav", "contact", 1.0), ball
assert list(ball["variants"]) == [f"//starter_sounds/ball_{k}.wav" for k in (2, 3, 4)], ball
s.frame_set(12)
ops.add_starter(name="bell")
assert list(tag_of(a)[1]["frame"]) == [12.0] and access.read(access.active(a), "ref_distance") == 8.0
ops.add_starter(name="wind")
wind = bpy.context.object
assert wind.name == "Wind" and wind.type == "EMPTY" and len(tag_of(a)) == 2
assert (tag_of(wind)[0]["spatial"], tag_of(wind)[0]["group"], tag_of(wind)[0]["mode"]) == (False, "ambience", "loop")
bpy.ops.object.speaker_add(location=(0, 5, 0))
radio = bpy.context.object
ops.add_starter(name="hum")
assert bpy.path.basename(radio.data.sound.filepath) == "hum.wav" and radio.data.distance_reference == 1.0
assert not radio.get("sfx") or "sample" not in tag_of(radio)[0]
before = os.stat(os.path.join(folder, "hum.wav")).st_mtime_ns
select(a)
ops.add_starter(name="hum")
assert os.stat(os.path.join(folder, "hum.wav")).st_mtime_ns == before
print("FILES", json.dumps(sorted(os.listdir(folder))))
""".replace("tag_of(", "access.tag.get_sounds("))
    files = json.loads(re.search(r"FILES (.*)", out).group(1))
    assert files == ["ball_1.wav", "ball_2.wav", "ball_3.wav", "ball_4.wav", "bell.wav", "hum.wav", "wind.wav"]
    assert sf.info(tmp_path / "starter_sounds" / "ball_1.wav").samplerate == RATE


def test_copying_and_muting(run, hum):
    run(f"""
a, b, c = empty("A"), empty("B"), empty("C")
select(a)
ops.add_sound(**file({hum!r}), distance="8")
a.soundstage.sound.id = "first"
select(b, c, a)
ops.copy_sound()
assert [access.values(access.active(o)).get("ref_distance") for o in (b, c)] == [8, 8] and "id" not in b["sfx"][0]
ops.mute_object(name="B")
assert b["sfx"][0]["muted"] and not a["sfx"][0].get("muted")
ops.mute_object(name="B")
assert not access.read(access.active(b), "muted")
select()
ops.add_sound(**file({hum!r}))
here = bpy.context.object
assert here.name == "hum" and here.type == "EMPTY" and here.location == s.cursor.location
ops.add_ambience(**file({hum!r}))
assert not access.read(access.active(bpy.context.object), "spatial")
""")


def test_the_panels_can_be_drawn(run, hum):
    """With a layout that checks the names it is given: Blender draws panels only in a window."""
    run(f"""
class Layout:
    bl_rna = bpy.types.UILayout.bl_rna
    def __init__(self, seen):
        self.seen = seen
    def __getattr__(self, name):
        def call(*args, **options):
            assert name in Layout.bl_rna.functions, name
            if name == "prop" and args[1].startswith("["):
                args[0].path_resolve(args[1])
            elif name in ("prop", "prop_enum"):
                assert args[1] in args[0].bl_rna.properties, args
                getattr(args[0], args[1])
            if name in ("operator", "menu"):
                kind = args[0] if name == "menu" else args[0].replace(".", "_OT_").replace("soundstage", "SOUNDSTAGE")
                assert hasattr(bpy.types, kind), args
            self.seen.append((name, *args, *options.values()))
            return SimpleNamespace() if name == "operator" else Layout(self.seen)
        return call
def draw_all():
    seen = []
    context = SimpleNamespace(scene=s, object=bpy.context.object, preferences=bpy.context.preferences,
                              region=SimpleNamespace(width=250), selected_objects=bpy.context.selected_objects)
    for cls in panels.CLASSES:
        if hasattr(cls, "poll") and "bl_parent_id" in cls.__dict__ and not cls.poll(context):
            continue
        layout = Layout(seen)
        if cls is panels.SOUNDSTAGE_UL_objects:
            for o in s.objects:
                if access.sounds(o):
                    cls.draw_item(SimpleNamespace(), context, layout, s, o, 0, None, "")
            continue
        self = SimpleNamespace(layout=layout, draw_list=lambda *a: cls.draw_list(self, *a),
                               draw_sound=lambda *a: cls.draw_sound(self, *a))
        cls.draw(self, context)
    return " ".join(str(x) for line in seen for x in line)
assert "Save the file first" in draw_all()
save()
a = empty("A")
assert "add_ambience" in draw_all() and "SOUNDSTAGE_MT_starter" in draw_all()
ops.add_sound(**file({hum!r}), distance="3")
assert "5.0 m away: -4 dB, 15 ms later" in draw_all()
ops.animate(key="gain_prop")
a.soundstage.sound.pitch_prop = "rotation_euler.x"
assert '["sound_volume"]' in draw_all()
assert " contact_reach" not in draw_all() and " bone" not in draw_all()
a.soundstage.sound.mode = "contact"
assert " contact_reach" in draw_all() and " contact_with" in draw_all() and " frame_on" not in draw_all()
a.parent = bpy.data.objects.new("Rig", bpy.data.armatures.new("Rig"))
assert " bone" in draw_all()
a.parent = None
a["sfx"] = [{{"sample": "//hum.wav", "ref_distnace": 2.0}}]
assert "did you mean" in draw_all().replace("- ", "")
a["sfx"] = [{{"sample": "//gone.wav"}}]
ops.set_environment(name="city_streets")
s["sfx_settings"]["reverb_send_db"] = "loud"
draw_all()
s["sfx_settings"]["reverb_send_db"] = 0.0
bpy.ops.object.speaker_add(location=(0, 5, 0))
assert "Choose File" in draw_all() and " volume" not in draw_all() and "Last Motion" not in draw_all()
bpy.context.object.data.keyframe_insert("volume", frame=1)
assert " volume" in draw_all()
ops.add_sound(**file({hum!r}))
refused(ops.render)
assert "gone.wav" in draw_all()
a["sfx"] = [{{"sample": "//hum.wav"}}]
ops.render()
assert "LUFS, made in" in draw_all().replace(" label ", " ").replace(" BLANK1", "") and "remove_mix" in draw_all()
assert "Render with Last Motion" in draw_all()
""")
