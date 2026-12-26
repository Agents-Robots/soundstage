"""Download a Blender release for this system into a folder, check its SHA-256 and unpack it.

    python tools/get_blender.py 4.5.18 --to tmp/blender

Prints the folder that holds the program, for the PATH. A version that is already there is not fetched
again. For the tests on CI, and for trying another version beside the installed one.
"""

from __future__ import annotations

import argparse
import hashlib
import platform
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

SITE = "https://download.blender.org/release"


def archive(version: str) -> str:
    """Name of the release file for this system."""
    machine = {"amd64": "x64", "x86_64": "x64", "aarch64": "arm64"}.get(platform.machine().lower(), platform.machine().lower())
    system, ext = {"linux": ("linux", "tar.xz"), "win32": ("windows", "zip"), "darwin": ("macos", "dmg")}[sys.platform]
    return f"blender-{version}-{system}-{machine}.{ext}"


def fetch(url: str, target: Path) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": "soundstage-tests"})
    with urllib.request.urlopen(request) as r, open(target, "wb") as f:
        shutil.copyfileobj(r, f, 1 << 20)


def digest(path: Path) -> str:
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def unpack(file: Path, folder: Path) -> None:
    if file.suffix != ".dmg":
        shutil.unpack_archive(file, folder)
        return
    volume = folder / "volume"
    subprocess.run(["hdiutil", "attach", "-nobrowse", "-readonly", "-mountpoint", str(volume), str(file)],
                   check=True, stdout=subprocess.DEVNULL)
    try:
        subprocess.run(["ditto", str(volume / "Blender.app"), str(folder / "Blender.app")], check=True)
    finally:
        subprocess.run(["hdiutil", "detach", str(volume)], check=True, stdout=subprocess.DEVNULL)


def program_folder(folder: Path) -> Path | None:
    """The folder of the unpacked program, or None."""
    names = ("*/blender", "*/blender.exe", "Blender.app/Contents/MacOS/Blender")
    return next((p.parent for name in names for p in folder.glob(name) if p.is_file()), None)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("version", help="for example 4.5.18")
    p.add_argument("--to", type=Path, default=Path("tmp/blender"), help="folder for all versions (default tmp/blender)")
    a = p.parse_args()
    folder = (a.to / a.version).resolve()
    if not program_folder(folder):
        folder.mkdir(parents=True, exist_ok=True)
        name, base = archive(a.version), f"{SITE}/Blender{a.version.rpartition('.')[0]}"
        file = folder / name
        fetch(f"{base}/{name}", file)
        fetch(f"{base}/blender-{a.version}.sha256", folder / "sha256")
        wanted = {n: h for h, n in (line.split() for line in (folder / "sha256").read_text().splitlines() if line.strip())}
        if digest(file) != wanted[name]:
            sys.exit(f"error: {file} does not have the published SHA-256")
        unpack(file, folder)
        file.unlink()
    print(program_folder(folder))


if __name__ == "__main__":
    main()
