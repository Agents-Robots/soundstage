"""Names and help texts of the settings, for the Blender extension."""

import re

import pytest

from soundstage import presets
from soundstage.blender import labels, schema


@pytest.mark.parametrize("fields, words", [(schema.SOURCE_KEYS, labels.SOURCE), (schema.SCENE_SETTINGS, labels.SCENE)])
def test_every_key_is_explained(fields, words):
    assert list(words) == list(fields)
    assert len({label.name for label in words.values()}) == len(words)
    for key, field in fields.items():
        label = words[key]
        shown = len(label.name) + (len(label.unit) + 3 if label.unit not in ("", "m", "m/s", "s") else 0)
        assert shown <= 15, key  # what a sidebar shows that was not widened
        assert len(label.help) > 20 and not label.help.endswith("."), key
        assert "  " not in label.help and not re.search(r"\b\w+_\w+\b", label.help), key  # plain words only
        assert set(label.choices) == set(field.choices or ()), key
        if field.kind in ("float", "int", "phase"):
            low, high = label.usual or (field.min, field.max)
            assert key == "end_frame" or low < high, key
            if field.kind != "phase":
                assert (field.min is None or low >= min(field.min, 0)) and (field.max is None or high <= field.max), key
        nullable_number = field.nullable and field.kind in ("float", "int") and key != "end_frame"
        assert (label.start is not None) == (nullable_number or field.kind == "phase"), key
        if nullable_number:
            assert schema._check(key, field, label.start) is None


def test_every_environment_has_its_place():
    named = [name for group in labels.ENVIRONMENTS.values() for name in group]
    assert sorted(named) == sorted(presets.presets())
    assert labels.environment("spacestation_smallroom") == "Small room, cockpit"
    assert labels.environment("mood_heaven").startswith("Heaven")


@pytest.mark.parametrize("message, words", [
    ("the reverb is 12 dB louder than the direct sound, which makes sounds hard to place: --set reverb_send_db=-12 brings both "
     "level, and a larger ref_distance (a speaker's Distance Reference) raises the direct sound alone",
     'the reverb is 12 dB louder than the direct sound, which makes sounds hard to place: "Echo" at -12 brings both '
     'level, and a larger "Full Volume To" raises the direct sound alone'),
    ("If it matters, raise gain_db (a speaker's Volume) or ref_distance (its Distance Reference)",
     'If it matters, raise "Volume" or "Full Volume To"'),
    ("it stays beyond its max_distance of 40 m", 'it stays beyond its "Falls Off Until" of 40 m'),
    ("engine_hum.wav not found", "engine_hum.wav not found"),
])
def test_messages_in_the_words_of_the_panels(message, words):
    assert labels.in_words(message) == words
