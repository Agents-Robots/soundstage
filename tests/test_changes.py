"""Changes of single sounds on the command line: patterns, values, and what a render lets through."""

import json

import numpy as np
import pytest

from soundstage import changes
from soundstage.changes import Change, matches, parse_gains, parse_set, unknown
from soundstage.cli import main
from soundstage.engine import render
from soundstage.engine.scene import SceneError, load_scene

from conftest import rms_db

AS_BAKED = {"pan_reference": "camera"}  # no frame edges here, which a render warns about
NAMES = [("Fan:0", "machines", "Fan"), ("Fan.001:0", "machines", "Fan.001"), ("steps", "default", "Walker/foot.L")]


@pytest.mark.parametrize("pattern, named", [
    ("Fan:0", {"Fan:0"}),
    ("Fan", {"Fan:0"}),  # the object
    ("Fan*", {"Fan:0", "Fan.001:0"}),
    ("group:machines", {"Fan:0", "Fan.001:0"}),
    ("group:m*", {"Fan:0", "Fan.001:0"}),
    ("Walker/*", {"steps"}),
    ("*", {"Fan:0", "Fan.001:0", "steps"}),
    ("fan*", set()),
    ("machines", set()),
])
def test_patterns(pattern, named):
    assert {name[0] for name in NAMES if matches(pattern, *name)} == named


def test_many_patterns_name_what_each_names_alone():
    given = ["Fan.001", "group:machines", "Walker/*", "Fan [left]", "steps", "xyz"]
    names = NAMES + [("a", "g", "Fan [left]"), ("group:machines", "g", None)]
    for n in range(len(given) + 1):
        assert changes.matching(given[:n], names) == [any(matches(p, *name) for p in given[:n]) for name in names]


def test_a_name_with_brackets_names_itself():
    assert matches("Fan [left]", "x", "g", "Fan [left]") and matches("group:a[1]", "x", "a[1]")


def test_a_pattern_that_names_nothing_is_answered_with_what_is_close():
    assert unknown([("--solo Fan", "Fan"), ("--mute *", "*")], NAMES) == []
    assert unknown([("--solo fan", "fan")], NAMES) == ["--solo fan: no sound has that name; did you mean Fan, Fan.001?"]
    assert unknown([("--mute", "group:machine")], NAMES) == ["--mute: no group has that name; did you mean group:machines?"]
    assert unknown([("--mute", "xyz")], NAMES) == ["--mute: no sound has that name"]


def test_settings_and_sounds_are_told_apart_by_the_dot(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "hum.wav").touch()
    assert parse_set(["reverb=city", "Fan.001.gain_db=-3", "group:a.b.loop_phase=random", "Fan.sample=hum.wav",
                      "Fan.variants=hum.wav; far.wav"]) == (
        {"reverb": "city"},
        [Change("Fan.001", "gain_db", -3.0), Change("group:a.b", "loop_phase", "random"),
         Change("Fan", "sample", str(tmp_path / "hum.wav")),
         Change("Fan", "variants", [str(tmp_path / "hum.wav"), "far.wav"])])


@pytest.mark.parametrize("text, said", [
    ("Fan.gain=3", "unknown setting 'gain'; did you mean"),
    ("Fan.001=3", "unknown setting '001'"),
    ("Fan.gain_db=loud", "gain_db: expected a number"),
    ("gain_db=3", "belongs to single sounds"),
    (".gain_db=3", "SOUNDS.KEY=VALUE"),
    ("reverb", "expects KEY=VALUE"),
])
def test_set_says_what_is_wrong(text, said):
    with pytest.raises(ValueError, match=said):
        parse_set([text])


def test_gains():
    assert parse_gains(["Fan*=-6", "group:a=b=+3"]) == [Change("Fan*", "gain_db", -6.0, added=True),
                                                       Change("group:a=b", "gain_db", 3.0, added=True)]
    for wrong in ("Fan", "Fan=", "=3", "Fan=loud", "Fan=nan"):
        with pytest.raises(ValueError, match="--gain expects SOUNDS=DB"):
            parse_gains([wrong])


def test_changes_apply_in_their_order_and_gains_add_up():
    entry = {"gain_db": -3.0}
    given = [Change("Fan", "gain_db", 2.0), Change("F*", "gain_db", -6.0, added=True), Change("*", "gain_db", 1.0, True)]
    assert changes.apply(entry, given, "Fan:0", "g", "Fan")["gain_db"] == -3.0
    assert changes.apply({}, given[1:], "Fan:0", "g", "Fan")["gain_db"] == -5.0
    assert changes.apply(entry, given, "Bell:0", "g", "Bell")["gain_db"] == -2.0
    assert entry == {"gain_db": -3.0}


def test_a_render_changes_the_sounds_that_are_named(make_scene, sine):
    scene = make_scene([{"sample": sine, "id": "a", "gain_db": -3.0}, {"sample": sine, "id": "b"}], [[0, 10, 0]] * 2,
                       settings=AS_BAKED)
    changed = load_scene(scene.path, sounds=[Change("a", "gain_db", -6.0, added=True)])
    assert [s.params["gain_db"] for s in changed.sources] == [-9.0, 0.0]
    level = {}
    for name, sc in (("before", scene), ("after", changed)):
        out = render.render(sc, solo=["a"])
        assert not any("has that name" in w for w in out.warnings)
        level[name] = rms_db(out.audio[24000:72000])
    assert level["after"] - level["before"] == pytest.approx(-6.0, abs=0.001)


def test_the_name_of_the_object_does_as_well(make_scene, sine):
    scene = make_scene([{"sample": sine, "id": "low", "object": "Fan"}, {"sample": sine, "id": "high"}], [[0, 10, 0]] * 2)
    assert [s.object for s in scene.sources] == ["Fan", None]
    assert [s["id"] for s in render.render(scene, solo=["Fan"]).sources] == ["low"]
    assert [s["id"] for s in render.render(scene, mute=["Fan"]).sources] == ["high"]


@pytest.mark.parametrize("change, said", [
    (Change("a", "bone", "foot"), "bone cannot change after the bake"),
    (Change("a", "contact_level", 2.0), "contact_level cannot change"),
    (Change("a", "mode", "contact"), "mode cannot change"),
    (Change("a", "occlusion", True), "occlusion cannot change"),
    (Change("bed", "spatial", True), "spatial cannot change"),
    (Change("a", "gain_db", 90.0), "source a: gain_db"),
    (Change("a", "mode", "twice"), "source a: mode"),
])
def test_what_only_a_bake_can_do_is_refused(make_scene, sine, change, said):
    scene = make_scene([{"sample": sine, "id": "a", "occlusion": False}, {"sample": sine, "id": "bed", "spatial": False}],
                       [[0, 10, 0]])
    with pytest.raises(SceneError, match=said):
        load_scene(scene.path, sounds=[change])


def test_other_parameters_can_change_after_the_bake(make_scene, sine, wav):
    low = wav("low.wav", 0.5 * np.sin(2 * np.pi * 300 * np.arange(96000) / 48000))
    scene = make_scene([{"sample": sine, "id": "a"}], [[0, 10, 0]])
    given, sounds = parse_set([f"a.sample={low}", "a.mode=once", "a.frame=[10, 30]", "a.spatial=false", "a.group=bed",
                               "a.occlusion=true", "a.bone=null"])  # the last two as they are
    params = load_scene(scene.path, given, sounds).sources[0].params
    assert (params["sample"], params["mode"], params["frame"], params["spatial"], params["group"]) == (
        low, "once", [10, 30], False, "bed")


def test_the_command_line(make_scene, sine, tmp_path, capsys):
    scene = make_scene([{"sample": sine, "id": "a", "group": "x", "mode": "once", "frame": 5},
                        {"sample": sine, "id": "b", "spatial": False}], [[0, 10, 0]], settings=AS_BAKED)
    out = tmp_path / "m.wav"
    call = ["render", str(scene.path), "-o", str(out), "--report", "--strict"]
    assert main([*call, "--gain", "group:x=-6", "--gain", "a=-1", "--set", "b.pitch=0.5", "--set", "a.gain_db=3"]) == 0
    rep = json.loads(out.with_suffix(".report.json").read_text())
    assert [s["gain_db"] for s in rep["sources"]] == [-4.0, 0.0]
    assert rep["overrides"] == {} and rep["changes"] == [
        {"sounds": "b", "key": "pitch", "value": 0.5, "added": False},
        {"sounds": "a", "key": "gain_db", "value": 3.0, "added": False},
        {"sounds": "group:x", "key": "gain_db", "value": -6.0, "added": True},
        {"sounds": "a", "key": "gain_db", "value": -1.0, "added": True}]
    capsys.readouterr()
    assert main([*call, "--gain", "A=-6"]) == 1
    assert "--gain A: no sound has that name; did you mean a?" in capsys.readouterr().err
    assert main([*call, "--mute", "group:y"]) == 1
    assert "--mute group:y: no group has that name" in capsys.readouterr().err
    assert main([*call, "--gain", "a"]) == 1
    assert "--gain expects SOUNDS=DB" in capsys.readouterr().err
