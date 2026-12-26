"""Running SoundStage's Blender half from the outside: find Blender, run a script in it headless and
pass on what it says.

- The scripts print lines with a prefix (``blender.util.log``, ``detail``, ``progress``); everything
  else is Blender's own output, shown only when a run fails without saying why.
- Lines that start with ``WARNING``, ``HINT`` or ``ERROR`` become the command line's own warnings,
  hints and errors.
- ``bake``: run the bake and make sure that it wrote the scene file.
- ``checkout``, ``blender_path``: where the package lies, and the folder that scripts run in Blender put
  on ``sys.path``.

Standard library only.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from soundstage.console import Progress, show

PREFIX = "[soundstage] "
DETAIL_PREFIX = "[soundstage.detail] "
PROGRESS_PREFIX = "[soundstage.progress] "
BLENDER_DIR = Path(__file__).resolve().parent / "blender"


@dataclass
class Said:
    """What a script said on its way (already printed)."""

    warnings: list[str] = field(default_factory=list)
    hints: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def installed_blenders() -> list[Path]:
    """Blender programs in the usual places of macOS and Windows, the newest version first."""
    if sys.platform == "darwin":
        found = [app / "Contents" / "MacOS" / "Blender" for root in (Path("/Applications"), Path.home() / "Applications")
                 for app in sorted(root.glob("Blender*.app"), reverse=True)]
    elif sys.platform == "win32":
        roots = {os.environ.get(v) for v in ("ProgramFiles", "ProgramW6432")} - {None}
        found = [d / "blender.exe" for root in roots for d in (Path(root) / "Blender Foundation").glob("Blender*")]
        found.sort(key=lambda p: [int(n) for n in re.findall(r"\d+", p.parent.name)], reverse=True)
    else:
        found = [Path("/snap/bin/blender")]
    return [p for p in found if p.is_file()]


def find_blender(explicit: str | None) -> str:
    blender = explicit or os.environ.get("SOUNDSTAGE_BLENDER")
    if blender:
        if not shutil.which(blender):
            sys.exit(f"error: {blender} is not a program that can be run "
                     f"({'--blender' if explicit else 'SOUNDSTAGE_BLENDER'})")
        return blender
    blender = shutil.which("blender") or next(iter(installed_blenders()), None)
    if not blender:
        sys.exit("error: Blender not found. Name its program with --blender PATH or in the environment variable "
                 "SOUNDSTAGE_BLENDER, or put it on PATH")
    return str(blender)


def check_blend(blend: str | Path) -> bool:
    """Whether ``blend`` is a file; if not, say so."""
    if Path(blend).is_file():
        return True
    show("error", f"{blend} is a folder; name the .blend file" if Path(blend).is_dir() else f"{blend} not found")
    return False


def bake(blend: str | Path, folder: Path, args: list[str], blender: str | None, *, scripts: bool = True,
         verbose: bool = False, said: Said | None = None) -> int:
    """Bake a .blend into ``folder``. Returns 0, or 1 after saying why: also when Blender ends well without
    a new scene file, because a script quit it."""
    scene = folder.resolve() / "scene.json"

    def written() -> int | None:
        return scene.stat().st_mtime_ns if scene.is_file() else None

    before = written()
    if run_blender("bake.py", blend, ["--out", str(folder.resolve()), *args], blender, scripts=scripts, verbose=verbose,
                   said=said):
        return 1
    if written() == before:
        show("error", "Blender ended before the bake was done"
             + (": does a script given with --run quit Blender?" if "--run" in args else ""))
        return 1
    return 0


def run_blender(script: str, blend: str | Path, script_args: list[str], blender: str | None, *,
                scripts: bool = True, verbose: bool = False, said: Said | None = None) -> int:
    """Run a SoundStage script on a .blend in headless Blender. ``scripts``: whether scripts and Python
    drivers in the .blend may run. Returns 0, or 1 after saying why."""
    if not check_blend(blend):
        return 1
    said = said or Said()
    cmd = [find_blender(blender), "-b", str(blend), "--factory-startup", "-y" if scripts else "-Y",
           "--python-exit-code", "1", "--python", str(BLENDER_DIR / script), "--", *script_args]
    other: list[str] = []
    progress = Progress()
    env = {**os.environ, "PYTHONUNBUFFERED": "1"}  # keep the scripts' prints in order with tracebacks
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                          errors="replace", env=env) as proc:
        for line in proc.stdout:
            line = line.rstrip("\n")
            if line.startswith(PROGRESS_PREFIX):
                progress.update(line[len(PROGRESS_PREFIX):])
                continue
            progress.clear()
            if line.startswith(PREFIX):
                text = line[len(PREFIX):]
                kind, _, rest = text.partition(" ")
                heard = {"WARNING": said.warnings, "HINT": said.hints, "ERROR": said.errors}.get(kind)
                if heard is None:
                    print(text, flush=True)
                else:
                    heard.append(rest)
                    show(kind.lower(), rest)
            elif line.startswith(DETAIL_PREFIX):
                if verbose:
                    print(line[len(DETAIL_PREFIX):], flush=True)
            else:
                other.append(line)
        progress.clear()
    if proc.returncode == 0:
        return 0
    if not said.errors or verbose:
        tb = max((i for i, line in enumerate(other) if line.startswith("Traceback")), default=None)
        tail = other[-30:] if tb is None or tb >= len(other) - 30 else other[tb:tb + 40] + ["..."] + other[-5:]
        show("error", f"Blender stopped with code {proc.returncode}; its last output:")
        print("\n".join(tail), file=sys.stderr)
    return 1


def checkout(package: Path = BLENDER_DIR.parent) -> dict | None:
    """The ``[project]`` table of the checkout that ``package`` lies in, None for an installed package.
    Some other packages leave a ``pyproject.toml`` of their own in site-packages."""
    path = package.parent / "pyproject.toml"
    if not path.is_file():
        return None
    try:
        project = tomllib.loads(path.read_text(encoding="utf-8")).get("project", {})
    except ValueError:
        return None
    return project if project.get("name") == "soundstage" else None


def cache_folder() -> Path:
    """The user's folder for files that can be made again."""
    if sys.platform == "win32":
        root = os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local"
    else:
        default = Path.home() / ("Library/Caches" if sys.platform == "darwin" else ".cache")
        root = os.environ.get("XDG_CACHE_HOME") or default
    return Path(root) / "soundstage"


def link_folder(link: Path, target: Path) -> None:
    """Make ``link`` lead to the folder ``target``. On Windows a junction: symbolic links need special
    rights there."""
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(target), str(link))
    else:
        link.symlink_to(target, target_is_directory=True)


def blender_path(package: Path = BLENDER_DIR.parent, cache: Path | None = None) -> Path:
    """The folder to put on Blender's ``sys.path`` so that ``import soundstage`` finds ``package`` and
    nothing else. In a checkout that is the checkout. An installed package sits in site-packages
    beside the venv's numpy, which Blender's Python cannot load (#49); then it is a folder in the user
    cache holding only a link to the package, one per installation."""
    package = package.resolve()
    if checkout(package):
        return package.parent
    folder = (cache or cache_folder() / "blender-path") / hashlib.sha1(str(package).encode()).hexdigest()[:12]
    link = folder / "soundstage"
    if link.resolve() != package:
        folder.mkdir(parents=True, exist_ok=True)
        if os.path.lexists(link):  # it leads elsewhere, or nowhere
            link.unlink()
        link_folder(link, package)
    return folder
