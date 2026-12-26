"""Running Blender from the command line, without Blender: ``run_blender`` calls ``<blender> -b <file> ...``,
which Python itself accepts as a program, with a script in place of the .blend."""

import os
import sys

import pytest

from soundstage import launch
from soundstage.cli import main

SAYS = """
print("Blender 9.9.9")
print("[soundstage] following 1 sound source")
print("[soundstage.detail] baking 9 samples")
print("[soundstage.progress]   50 %")
print("[soundstage] WARNING speaker A has no sound")
print("[soundstage] HINT speaker B plays once")
"""


@pytest.fixture
def run(tmp_path):
    def run(script, **options):
        blend = tmp_path / "fake.blend"
        blend.write_text(script)
        return launch.run_blender("bake.py", str(blend), [], sys.executable, **options)

    return run


def test_what_the_scripts_say_is_sorted_by_kind(run, capsys):
    said = launch.Said()
    assert run(SAYS, said=said) == 0
    assert said.warnings == ["speaker A has no sound"] and said.hints == ["speaker B plays once"] and not said.errors
    out, err = capsys.readouterr()
    assert out == "following 1 sound source\n"  # Blender's own lines, details and progress stay out
    assert err == "warning: speaker A has no sound\nhint: speaker B plays once\n"


def test_verbose_adds_the_details(run, capsys):
    assert run(SAYS, verbose=True) == 0
    assert "baking 9 samples" in capsys.readouterr().out


def test_an_error_with_a_reason_hides_blenders_output(run, capsys):
    assert run('print("noise")\nprint("[soundstage] ERROR no camera")\nraise SystemExit(1)') == 1
    err = capsys.readouterr().err
    assert err == "error: no camera\n"


def test_an_error_without_a_reason_shows_the_traceback(run, capsys):
    assert run('print("noise " * 3)\nraise KeyError("broken")') == 1
    err = capsys.readouterr().err
    assert "Blender stopped with code 1" in err and "KeyError: 'broken'" in err


def test_scripts_in_the_blend_run_unless_forbidden(tmp_path, monkeypatch):
    started = []

    class Popen:
        returncode, stdout = 0, ()

        def __init__(self, cmd, **options):
            started.append(cmd)

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    monkeypatch.setattr(launch.subprocess, "Popen", Popen)
    blend = tmp_path / "shot.blend"
    blend.touch()
    for scripts in (True, False):
        launch.run_blender("bake.py", blend, [], sys.executable, scripts=scripts)
    assert ["-y" in cmd for cmd in started] == [True, False] and ["-Y" in cmd for cmd in started] == [False, True]


def test_a_missing_file_and_a_folder_are_named(tmp_path, capsys):
    assert launch.run_blender("bake.py", str(tmp_path / "no.blend"), [], sys.executable) == 1
    assert "no.blend not found" in capsys.readouterr().err
    assert launch.run_blender("bake.py", str(tmp_path), [], sys.executable) == 1
    assert "is a folder" in capsys.readouterr().err


def test_blender_is_searched_in_order(tmp_path, monkeypatch):
    monkeypatch.setenv("SOUNDSTAGE_BLENDER", sys.executable)
    assert launch.find_blender(None) == sys.executable
    with pytest.raises(SystemExit, match="--blender"):
        launch.find_blender(str(tmp_path / "nothing"))
    monkeypatch.setenv("SOUNDSTAGE_BLENDER", str(tmp_path / "nothing"))
    with pytest.raises(SystemExit, match="SOUNDSTAGE_BLENDER"):
        launch.find_blender(None)
    monkeypatch.delenv("SOUNDSTAGE_BLENDER")
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setattr(launch, "installed_blenders", list)
    with pytest.raises(SystemExit, match="Blender not found"):
        launch.find_blender(None)
    monkeypatch.setattr(launch, "installed_blenders", lambda: [tmp_path / "Blender 5.3"])
    assert launch.find_blender(None) == os.fspath(tmp_path / "Blender 5.3")


def test_no_command_prints_the_help(capsys):
    assert main([]) == 2
    out = capsys.readouterr().out
    assert "soundstage make shot.blend" in out


def test_version(capsys):
    with pytest.raises(SystemExit) as e:
        main(["--version"])
    assert e.value.code == 0
    assert capsys.readouterr().out.startswith("soundstage ")


def test_a_bake_that_writes_nothing_is_an_error(tmp_path, capsys):
    """A script can quit Blender; a scene file of an earlier bake must not pass for a new one."""
    blend, folder = tmp_path / "fake.blend", tmp_path / "bake"
    folder.mkdir()
    (folder / "scene.json").write_text("{}")
    blend.write_text("")
    assert launch.bake(blend, folder, ["--run", "quits.py"], sys.executable) == 1
    assert "ended before the bake was done: does a script given with --run quit Blender?" in capsys.readouterr().err
    blend.write_text("import sys, pathlib\npathlib.Path(sys.argv[sys.argv.index('--out') + 1], 'scene.json').write_text('new')")
    assert launch.bake(blend, folder, [], sys.executable) == 0


def test_a_strange_pyproject_beside_an_installed_package_is_not_ours(tmp_path):
    package = tmp_path / "site-packages" / "soundstage"
    package.mkdir(parents=True)
    pyproject = package.parent / "pyproject.toml"
    for text in ("[tool.poetry]\nname = 'other'\n", "[project]\nname = 'other'\nversion = '1'\n", "not toml"):
        pyproject.write_text(text)
        assert launch.checkout(package) is None
        assert launch.blender_path(package, cache=tmp_path / "cache") != package.parent
    pyproject.write_text("[project]\nname = 'soundstage'\nversion = '1'\n")
    assert launch.checkout(package)["version"] == "1"
