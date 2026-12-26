"""The reverb environments by name and by description."""

import pytest

from soundstage import presets
from soundstage.cli import main


def test_every_preset_has_a_description():
    assert presets.descriptions().keys() == presets.presets().keys()


def test_search_looks_into_the_descriptions():
    assert "stoneroom" in presets.search("cellar")
    assert presets.search("spacestation hall") == ["spacestation_hall"]
    assert len(presets.search()) == len(presets.presets())
    assert presets.search("xyzzy") == []


@pytest.mark.parametrize("wrong, right", [("hanger", "hangar"), ("spacestation", "spacestation_hall"), ("forrest", "forest")])
def test_a_wrong_name_names_the_closest(wrong, right):
    with pytest.raises(ValueError, match=right if wrong != "spacestation" else "spacestation_"):
        presets.preset(wrong)


def test_a_folder_with_the_name_of_a_preset_is_no_impulse_response(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "forest").mkdir()
    assert not presets.is_file("forest")
    (tmp_path / "forest").rmdir()
    (tmp_path / "forest").write_bytes(b"")
    assert not presets.is_file("forest")  # the preset wins over a file without a suffix
    assert presets.is_file("forest.wav")


def test_presets_command(capsys):
    assert main(["presets", "cave"]) == 0
    out = capsys.readouterr().out
    assert "sounds like" in out and "balance m" in out and "\ncave " in out
    assert main(["presets", "forrest"]) == 1
    assert "did you mean forest" in capsys.readouterr().err
