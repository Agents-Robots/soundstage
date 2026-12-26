"""Tag and settings schema."""

import pytest

from soundstage.blender import schema


def test_minimal_entry_is_valid_and_resolves_every_key():
    entry = {"sample": "a.wav"}
    assert schema.validate_source(entry) == []
    r = schema.resolve_source(entry, default_id="Obj:0")
    assert set(r) == set(schema.SOURCE_KEYS)
    assert r["id"] == "Obj:0"
    assert r["mode"] == "loop" and r["distance_model"] == "inverse_clamped"
    assert schema.validate_source({k: v for k, v in r.items()}) == []


@pytest.mark.parametrize("entry, fragment", [
    ({}, "sample: required"),
    ({"sample": "a.wav", "gian_db": 3}, "unknown key 'gian_db'"),
    ({"sample": "a.wav", "gain_db": "loud"}, "gain_db: expected a number"),
    ({"sample": "a.wav", "spatial": 1}, "spatial: expected true/false"),
    ({"sample": "a.wav", "mode": "twice"}, "mode: 'twice' is not one of"),
    ({"sample": "a.wav", "ref_distance": 0}, "ref_distance: 0 is below the minimum"),
    ({"sample": "a.wav", "mode": "once"}, "frame: required for mode 'once'"),
    ({"sample": "a.wav", "distance_model": "linear_clamped"}, "max_distance: required"),
    ({"sample": "a.wav", "frame": [1, 2]}, "only allowed for mode 'once'"),
    ({"sample": "a.wav", "offset": [1, 2]}, "offset: expected three numbers"),
    ({"sample": "a.wav", "frame": 10, "end_frame": 5}, "end_frame: must not be before frame"),
    ({"sample": "a.wav", "mode": "once", "frame": [20, 10], "end_frame": 5}, "end_frame: must not be before frame"),
    ({"sample": "a.wav", "mode": "once", "frame": [1, 2], "frame_gain_db": [0]}, "one level per frame (2), got 1"),
    ({"sample": "a.wav", "mode": "once", "frame": 1, "frame_gain_db": 3}, "frame_gain_db: expected a list"),
    ({"sample": "a.wav", "frame": 1, "frame_gain_db": [0]}, "frame_gain_db: only for mode 'once'"),
])
def test_invalid_entries_name_the_problem(entry, fragment):
    errors = schema.validate_source(entry)
    assert any(fragment in e for e in errors), errors


def test_fade_in_default_depends_on_mode_and_frame():
    assert schema.resolve_source({"sample": "a", "mode": "once", "frame": 3})["fade_in"] == 0.0
    assert schema.resolve_source({"sample": "a"})["fade_in"] == 0.0
    assert schema.resolve_source({"sample": "a", "frame": 3})["fade_in"] == 0.05


def test_frame_list_is_sorted_floats():
    r = schema.resolve_source({"sample": "a", "mode": "once", "frame": [30, 10, 20]})
    assert r["frame"] == [10.0, 20.0, 30.0]


def test_the_level_of_a_frame_stays_with_it():
    entry = {"sample": "a", "mode": "once", "frame": [30, 10, 20], "frame_gain_db": (-3, -1, -2), "end_frame": 12}
    assert schema.validate_source(entry) == []
    r = schema.resolve_source(entry)
    assert r["frame"] == [10.0, 20.0, 30.0] and r["frame_gain_db"] == [-1.0, -2.0, -3.0]
    assert schema.resolve_source({"sample": "a", "mode": "once", "frame": 5, "frame_gain_db": [-1]})["frame"] == 5


def test_lists_given_as_text():
    def parse(key, text):
        return schema.parse_value(key, text, schema.SOURCE_KEYS)
    assert parse("variants", "step 1.wav; step 2.wav;") == ["step 1.wav", "step 2.wav"]
    assert parse("variants", '["a;b.wav"]') == ["a;b.wav"]
    assert parse("frame_gain_db", "[0, -3.5]") == [0, -3.5] and parse("frame_gain_db", "none") is None


def test_settings_defaults_and_parse_value():
    s = schema.resolve_settings({})
    assert s["sample_rate"] == 48000 and s["speed_of_sound"] is None and schema.speed_of_sound(s) == 343.0
    assert schema.validate_settings({"sample_rate": 44100.5}) != []
    assert schema.parse_value("doppler_factor", "2") == 2.0
    assert schema.parse_value("listener", "none") is None
    with pytest.raises(ValueError):
        schema.parse_value("no_such_key", "1")


def test_the_speed_of_sound_follows_the_temperature_unless_it_is_given():
    def speed(**settings):
        return schema.speed_of_sound(schema.resolve_settings(settings))
    assert speed(air_temperature_c=0.0) == pytest.approx(331.1, abs=0.05)
    assert speed(air_temperature_c=40.0) == pytest.approx(354.5, abs=0.05)
    assert speed(air_temperature_c=0.0, speed_of_sound=1480) == 1480.0


@pytest.mark.parametrize("ground, flow", [
    ("grass", 200.0), (" Water ", 200000.0), (350, 350.0), ("350", 350.0), ("off", None), ("no", None), ("", None), (0, None),
    (False, None), (None, None),
])
def test_ground_by_its_name_or_number(ground, flow):
    assert schema.resistivity(ground) == flow
    assert schema.validate_settings({"ground": ground}) == []


@pytest.mark.parametrize("ground, fragment", [
    ("gras", "neither a kind of ground"), ("gras", "did you mean grass"), (True, "expected a kind of ground"), (0.2, "from 1 to 1e+06"),
    (float("nan"), "got nan"), ([200], "got [200]"),
])
def test_what_is_no_ground(ground, fragment):
    assert fragment in schema.validate_settings({"ground": ground})[0]


def test_unimplemented_reports_only_non_default_later_phase_keys(monkeypatch):
    monkeypatch.setattr(schema, "IMPLEMENTED_LATER", schema.IMPLEMENTED_LATER - {"gain_prop", "pitch_prop"})
    entry = schema.resolve_source({"sample": "a", "pitch_prop": "rpm", "occlusion": False, "gain_db": -3})
    assert schema.unimplemented(entry, schema.SOURCE_KEYS) == ["pitch_prop"]


def test_an_empty_reverb_is_none():
    assert schema.validate_settings({"reverb": ""}) == []
    assert "reverb" in schema.validate_settings({"reverb": "no such place"})[0]
