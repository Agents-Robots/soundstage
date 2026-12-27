"""``soundstage make`` and what the bake says to someone with a speaker and a sound file, with Blender
(marker ``blender``)."""

import json
import os
import shutil
import subprocess

import numpy as np
import pytest
import soundfile as sf
from test_blender_sources import CAMERA, blender

from soundstage.cli import main

from conftest import RATE

pytestmark = pytest.mark.blender

SPEAKER = """
def speaker(name, sound, x=0.0, frame=1, **props):
    s.frame_set(frame)
    bpy.ops.object.speaker_add(location=(x, 5, 0))
    o = bpy.context.object
    o.name = name
    o.data.sound = bpy.data.sounds.load(sound)
    for key, value in props.items():
        o[key] = value
    return o
def save(name):
    bpy.ops.wm.save_as_mainfile(filepath=name)
"""


@pytest.fixture
def shot(tmp_path):
    """Build a .blend from a few lines."""

    def build(lines, name="shot"):
        return blender(CAMERA + SPEAKER + lines + f"\nsave({str(tmp_path / f'{name}.blend')!r})\n", tmp_path, name)

    return build


@pytest.fixture
def hum(wav):
    """Half a second of noise."""
    return wav("hum.wav", 0.2 * np.random.default_rng(3).standard_normal(RATE // 2))


def manifest(folder):
    return json.loads((folder / "scene.json").read_text())


def test_from_a_blend_to_a_file_ready_to_be_heard(shot, hum, tmp_path, capsys):
    blend = shot(f"speaker('Fan', {hum!r}, sfx_loop=True)")
    assert main(["make", str(blend)]) == 0
    said = capsys.readouterr()
    assert "Fan:speaker: hum.wav, loops all the time" in said.out and not said.err
    info = sf.info(tmp_path / "shot.wav")
    assert info.frames == round(60 / 24 * RATE)
    work = tmp_path / "shot.wav.soundstage"
    assert {p.name for p in work.iterdir()} == {"scene.json", "scene.npz", "report.json"}
    rep = json.loads((work / "report.json").read_text())
    assert rep["master"]["lufs_integrated"] == pytest.approx(-16.0, abs=0.3)
    assert rep["master"]["true_peak_dbtp"] <= -0.95 and rep["warnings"] == [] and rep["hints"] == []

    # again, over its own output, with settings, part of the shot and another format
    assert main(["make", str(blend), "--set", "reverb=forest", "--loudness", "off"]) == 0
    rep = json.loads((work / "report.json").read_text())
    assert rep["reverb"] == "forest" and "normalize_gain_db" not in rep["processing"]
    assert main(["make", str(blend), "-o", str(tmp_path / "part.mp3"), "--frames", "11-30"]) == 0
    assert sf.info(tmp_path / "part.mp3").frames == round(20 / 24 * RATE)


def test_changes_of_single_sounds(shot, hum, tmp_path, capsys):
    """What --set gives goes into the scene file, --gain only into the mix."""
    blend = shot(f"speaker('Fan', {hum!r}, sfx_loop=True, sfx_gain_db=-3.0)\nspeaker('Bell', {hum!r}, x=3, sfx_muted=True)")
    assert main(["make", str(blend), "--set", "Fan.ref_distance=5", "--set", "Bell.muted=false", "--set",
                 "Bell:speaker.id=ring", "--set", "reverb=forest", "--gain", "F*=-6", "--set", "Fam.pitch=2"]) == 0
    work = tmp_path / "shot.wav.soundstage"
    sources = {s["id"]: s for s in manifest(work)["sources"]}
    assert set(sources) == {"Fan:speaker", "ring"} and sources["Fan:speaker"]["ref_distance"] == 5.0
    assert sources["Fan:speaker"]["gain_db"] == -3.0 and sources["ring"]["ref_distance"] == 1.0
    assert not sources["ring"]["muted"]
    rep = json.loads((work / "report.json").read_text())
    assert {s["id"]: s["gain_db"] for s in rep["sources"]} == {"Fan:speaker": -9.0, "ring": 0.0}
    assert "--set Fam.pitch: no sound has that name; did you mean Fan?" in capsys.readouterr().err

    assert main(["make", str(blend), "--set", "Fan.gain_db=90"]) == 1
    assert "gain_db" in capsys.readouterr().err
    assert main(["make", str(blend), "--gain", "Fan"]) == 1
    assert "--gain expects" in capsys.readouterr().err


def test_make_keeps_what_it_did_not_write(shot, hum, tmp_path, capsys):
    blend = shot(f"speaker('Fan', {hum!r}, sfx_loop=True)")
    (tmp_path / "shot.wav").write_bytes(b"a recording")
    assert main(["make", str(blend)]) == 1
    assert "not from an earlier 'soundstage make'" in capsys.readouterr().err
    assert (tmp_path / "shot.wav").read_bytes() == b"a recording"
    assert main(["make", str(blend), "-o", str(tmp_path / "shot.flac")]) == 0  # as the message says
    assert main(["make", str(blend)]) == 1 and (tmp_path / "shot.wav").read_bytes() == b"a recording"
    before = open(hum, "rb").read()
    assert main(["make", str(blend), "-o", hum]) == 1
    assert "name another output" in capsys.readouterr().err and open(hum, "rb").read() == before
    assert main(["make", str(blend), "-o", str(tmp_path / "x.aac")]) == 1
    capsys.readouterr()
    assert main(["make", str(tmp_path)]) == 1 and "is a folder" in capsys.readouterr().err


def test_make_does_not_write_a_stem_over_a_sound(shot, wav, tmp_path, capsys):
    sound = wav("shot_stem_sfx.wav", 0.1 * np.ones(RATE // 4))
    before = open(sound, "rb").read()
    assert main(["make", str(shot(f"speaker('Fan', {sound!r}, sfx_loop=True)")), "--stems"]) == 1
    assert "shot_stem_sfx.wav is the sound of Fan:speaker" in capsys.readouterr().err
    assert open(sound, "rb").read() == before


def test_a_sound_with_variants(shot, wav, hum, tmp_path, capsys):
    steps = [wav(f"step{i}.wav", 0.2 * np.random.default_rng(i).standard_normal(RATE // 10)) for i in range(3)]
    sf.write(tmp_path / "step3.aiff", 0.2 * np.random.default_rng(3).standard_normal(RATE // 10), RATE)
    if shutil.which("ffmpeg"):
        subprocess.run(["ffmpeg", "-loglevel", "error", "-i", steps[0], str(tmp_path / "step4.m4a")], check=False)
    more = [*steps[1:], str(tmp_path / "step3.aiff")]
    if (tmp_path / "step4.m4a").exists():
        more.append(str(tmp_path / "step4.m4a"))
    lines = f"""
o = speaker('Shoe', {steps[0]!r}, sfx_mode='once', sfx_variants={'; '.join(more)!r}, sfx_pitch_jitter=0.05)
o['sfx_frame'], o['sfx_frame_gain_db'] = [30, 10, 20, 40], [-6.0, 0.0, -3.0, -9.0]
"""
    assert main(["make", str(shot(lines))]) == 0
    said = capsys.readouterr()
    assert f"step0.wav or one of {len(more)} variants, at frames 10, 20, 30, 40" in said.out and not said.err
    source = manifest(tmp_path / "shot.wav.soundstage")["sources"][0]
    assert source["frame"] == [10, 20, 30, 40] and source["frame_gain_db"] == [0, -3, -6, -9]
    assert len(source["variants"]) == len(more) and all(os.path.isabs(v) for v in source["variants"])

    # a variant that is not there, and one that the mix would be written over
    assert main(["make", str(shot(lines.replace("step2.wav", "step9.wav"), "missing"))]) == 1
    assert "step9.wav" in capsys.readouterr().err
    over = shot(f"speaker('Fan', {hum!r}, sfx_loop=True, sfx_variants='//over.wav')", "over")
    shutil.copy(hum, tmp_path / "over.wav")
    assert main(["make", str(over)]) == 1
    assert "over.wav" in capsys.readouterr().err


def test_paths_from_the_folder_of_the_blend(shot, hum, tmp_path):
    """``//`` with either separator behind it, as Blender stores it on Windows, and a packed sound's format."""
    (tmp_path / "sub").mkdir()
    shutil.copy(hum, tmp_path / "sub" / "hum.wav")
    sf.write(tmp_path / "sub" / "bell.flac", sf.read(hum)[0], RATE)
    blend = shot(f"""
fan, radio = speaker('Fan', {hum!r}, sfx_loop=True), speaker('Radio', {str(tmp_path / "sub" / "bell.flac")!r}, sfx_loop=True)
save({str(tmp_path / "shot.blend")!r})
radio.data.sound.pack()
fan.data.sound.filepath, radio.data.sound.filepath = "//sub\\\\hum.wav", "//bell.flac"
s.camera["sfx"] = [{{"sample": "//sub\\\\hum.wav", "mode": "loop"}}]
""")
    assert main(["make", str(blend)]) == 0
    files = {s["id"]: s["sample"] for s in manifest(tmp_path / "shot.wav.soundstage")["sources"]}
    assert len(files) == 3 and files.pop("Radio:speaker").endswith(".flac")
    assert all(os.path.samefile(f, tmp_path / "sub" / "hum.wav") for f in files.values())


def test_scripts_that_end_in_sys_exit(shot, hum, tmp_path, capsys):
    blend, script = shot(f"speaker('Fan', {hum!r}, sfx_loop=True)"), tmp_path / "tags.py"
    script.write_text("import sys, bpy\nbpy.data.speakers[0].volume = 0.5\nsys.exit(0)\n")
    args = ["bake", str(blend), "--out", str(tmp_path / "bake"), "--run", str(script)]
    assert main(args) == 0
    assert manifest(tmp_path / "bake")["sources"][0]["gain_db"] == pytest.approx(-6.02, abs=0.01)
    script.write_text("import sys\nsys.exit('no such object')\n")
    assert main(args) == 1
    assert "tags.py ended with: no such object" in capsys.readouterr().err


def test_speaker_properties_and_the_loop_rule(shot, hum, tmp_path):
    """A loop whose strip is at the start of the shot plays all the time; a later strip starts it."""
    blend = shot(f"""
speaker('Always', {hum!r}, sfx_loop=True, sfx_gain_db=-6, sfx_group='fans')
speaker('Later', {hum!r}, frame=20, sfx_loop=True, sfx_reverb_send_db='-12')
speaker('Once', {hum!r}, frame=20)
bare = speaker('Bare', {hum!r}, sfx_loop=True)
bare.animation_data_clear()
data = speaker('OnData', {hum!r})
data.data['sfx_loop'] = True
speaker('Text', {hum!r}, sfx_loop='yes')
speaker('Off', {hum!r}, sfx_loop='false')
speaker('Dict', {hum!r}, frame=20, sfx_speaker={{'mode': 'loop', 'frame': [3, 20]}})
""")
    assert main(["bake", str(blend), "--out", str(tmp_path / "bake"), "--set", "reverb=hangar"]) == 0
    m = manifest(tmp_path / "bake")
    assert m["settings"]["reverb"] == "hangar"
    s = {x["id"].split(":")[0]: x for x in m["sources"]}
    assert (s["Always"]["mode"], s["Always"]["frame"], s["Always"]["loop_phase"]) == ("loop", None, "random")
    assert s["Always"]["gain_db"] == -6 and s["Always"]["group"] == "fans"
    assert (s["Later"]["mode"], s["Later"]["frame"], s["Later"]["loop_phase"]) == ("loop", 20, 0.0)
    assert s["Later"]["reverb_send_db"] == -12.0
    assert (s["Once"]["mode"], s["Once"]["frame"]) == ("once", [20])
    assert (s["Bare"]["mode"], s["Bare"]["frame"]) == ("loop", None) and s["OnData"]["mode"] == "loop"
    assert s["Text"]["mode"] == "loop" and s["Off"]["mode"] == "once"
    assert (s["Dict"]["mode"], s["Dict"]["frame"]) == ("loop", 3)


def test_a_misspelt_property_stops_the_bake(shot, hum, tmp_path, capsys):
    blend = shot(f"speaker('Fan', {hum!r}, sfx_lop=True)")
    args = ["bake", str(blend), "--out", str(tmp_path / "bake")]
    assert main(args) == 1
    assert "speaker Fan: unknown property 'sfx_lop'; did you mean sfx_loop" in capsys.readouterr().err
    assert not (tmp_path / "bake" / "scene.json").exists()
    assert main([*args, "--skip-invalid"]) == 0
    assert any("sfx_lop" in w for w in manifest(tmp_path / "bake")["warnings"])


def test_what_a_speaker_cannot_do_is_said(shot, hum, tmp_path, capsys):
    blend = shot(f"""
o = speaker('Fade', {hum!r}, sfx_loop=True, sfx_gain_db=-6.0)
o.data.volume = 0.0
o.data.keyframe_insert('volume', frame=1)
o.data.volume = 1.0
o.data.keyframe_insert('volume', frame=30)
o = speaker('Repeat', {hum!r}, x=1)
o.animation_data.nla_tracks[0].strips[0].repeat = 3
o = speaker('NoStrip', {hum!r}, x=2)
o.animation_data_clear()
bpy.ops.object.speaker_add(location=(3, 5, 0))
bpy.context.object.name = 'NoSound'
s.sequence_editor_create()
s.sequence_editor.strips.new_sound('music', {hum!r}, 1, 1)
""")
    assert main(["bake", str(blend), "--out", str(tmp_path / "bake")]) == 0
    warnings = "\n".join(manifest(tmp_path / "bake")["warnings"])
    assert "speaker Fade: its volume is animated, but its custom property sfx_gain_db takes the place" in warnings
    assert "speaker Repeat: repeat and scale" in warnings
    assert "speaker NoStrip: no unmuted sound strip" in warnings
    assert "speaker NoSound has no sound" in warnings
    err = capsys.readouterr().err
    assert "hint: speaker Repeat plays its sound once" in err
    assert "hint: 1 sound strip(s) in the video sequencer" in err


@pytest.mark.parametrize("lines, message", [
    ("", "no sounds in this scene: add a speaker"),
    ("speaker('Fan', SOUND).data.muted = True", "its speakers are muted (Object Data"),
    ("e = bpy.data.objects.new('E', None)\ns.collection.objects.link(e)\n"
     "e['sfx'] = [{'sample': SOUND, 'muted': True}]", "all of its sounds are muted"),
    ("o = speaker('Fan', SOUND)\nc = bpy.data.collections.new('Off')\ns.collection.children.link(c)\n"
     "o.users_collection[0].objects.unlink(o)\nc.objects.link(o)\n"
     "bpy.context.view_layer.layer_collection.children['Off'].exclude = True",
     "in collections excluded from the view layer"),
    ("speaker('Fan', SOUND).animation_data_clear()", "have no strip in the NLA editor"),
    ("s.sequence_editor_create()\ns.sequence_editor.strips.new_sound('m', SOUND, 1, 1)", "video sequencer have no place"),
    ("speaker('Fan', SOUND)\ns.camera = None\nbpy.data.objects.remove(cam)", "has no camera"),
])
def test_a_scene_that_cannot_be_heard_says_what_to_do(shot, hum, tmp_path, capsys, lines, message):
    blend = shot(lines.replace("SOUND", repr(hum)))
    assert main(["make", str(blend)]) == 1
    assert message in capsys.readouterr().err
    assert not (tmp_path / "shot.wav").exists()


def test_what_is_muted_is_not_in_the_mix(shot, hum, tmp_path, capsys):
    """``sfx_muted`` counts more than Blender's own mute; the scene's own mix in the sequencer is no sound of it."""
    blend = shot(f"""
speaker('Heard', {hum!r}, sfx_loop=True, sfx_muted=False).data.muted = True
speaker('Left out', {hum!r}, sfx_loop=True, sfx_muted=True)
speaker('Off', {hum!r}, sfx_loop=True).data.muted = True
e = bpy.data.objects.new("Tagged", None)
s.collection.objects.link(e)
e["sfx"] = [{{"sample": {hum!r}, "muted": True}}, {{"sample": {hum!r}}}]
strip = s.sequence_editor_create().strips.new_sound("SoundStage", {hum!r}, 1, 1)
strip["soundstage_mix"] = True
""")
    assert main(["make", str(blend)]) == 0
    assert "sequencer" not in capsys.readouterr().err
    scene = tmp_path / "shot.wav.soundstage" / "scene.json"
    assert [s["id"] for s in json.loads(scene.read_text())["sources"]] == ["Tagged:1", "Heard:speaker"]
    # a scene file may hold muted sources too, for example one written by another program
    data = json.loads(scene.read_text())
    data["sources"][0]["muted"] = True
    scene.write_text(json.dumps(data))
    assert main(["render", str(scene), "-o", str(tmp_path / "again.wav"), "--report", "--normalize", "-16"]) == 0
    assert [s["id"] for s in json.loads((tmp_path / "again.report.json").read_text())["sources"]] == ["Heard:speaker"]


def test_a_copy_reads_the_paths_of_its_original(shot, hum, tmp_path, capsys):
    """What the extension does to bake a session: the copy lies elsewhere, ``//`` means the original's folder."""
    folder = tmp_path / "film"
    folder.mkdir()
    os.replace(hum, folder / "hum.wav")
    original = shot(f"""
e = bpy.data.objects.new("Tagged", None)
s.collection.objects.link(e)
e["sfx"] = [{{"sample": "//hum.wav"}}]
save({str(folder / 'shot.blend')!r})
bpy.ops.wm.save_as_mainfile(filepath={str(tmp_path / 'copy.blend')!r}, copy=True)
""", "other").parent / "film" / "shot.blend"
    args = ["make", str(tmp_path / "copy.blend"), "-o", str(tmp_path / "out.wav")]
    assert main(args) == 1
    assert "hum.wav" in capsys.readouterr().err
    assert main([*args, "--copy-of", str(original)]) == 0
    data = manifest(tmp_path / "out.wav.soundstage")
    assert data["sources"][0]["sample"] == str(folder / "hum.wav") and data["blend_file"] == str(original)


def test_scripts_inside_the_file(shot, hum, tmp_path, capsys):
    """Drivers and registered text blocks run, unless ``--no-scripts``."""
    blend = shot(f"""
o = speaker("Fan", {hum!r}, sfx_loop=True)
t = bpy.data.texts.new("start.py")
t.write("import bpy\\nbpy.data.objects['Fan'].name = 'Renamed'")
t.use_module = True
""")
    for option, name in (([], "Renamed"), (["--no-scripts"], "Fan")):
        assert main(["make", str(blend), *option]) == 0
        assert manifest(tmp_path / "shot.wav.soundstage")["sources"][0]["id"] == f"{name}:speaker"


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not on PATH")
def test_formats_the_engine_does_not_read_are_converted(shot, hum, tmp_path, capsys):
    m4a = tmp_path / "hum.m4a"
    subprocess.run(["ffmpeg", "-v", "error", "-i", hum, "-b:a", "256k", str(m4a)], check=True)
    blend = shot(f"speaker('Fan', {str(m4a)!r}, sfx_loop=True)")
    assert main(["make", str(blend)]) == 0
    assert "converted hum.m4a to WAV" in capsys.readouterr().out
    sample = manifest(tmp_path / "shot.wav.soundstage")["sources"][0]["sample"]
    assert sample.startswith(str(tmp_path / "shot.wav.soundstage" / "sounds" / "hum.m4a-")) and sample.endswith(".wav")
    given, converted = sf.read(hum)[0], sf.read(sample, always_2d=True)[0][:, 0]
    n = len(given) - 2048
    lag = np.argmax(np.correlate(converted[:n + 2048], given[1024:n], "valid")) - 1024
    assert abs(lag) <= 1  # in time with the original
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", hum, "-t", "0.25", "-b:a", "256k", str(m4a)], check=True)
    os.utime(m4a, (1e9, 1e9))  # another sound under the same name, with an older date
    assert main(["make", str(blend)]) == 0
    assert sf.info(sample).duration < 0.3
