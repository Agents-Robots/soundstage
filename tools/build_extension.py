"""Build the Blender extension: one zip per system, with SoundStage and the packages it needs as wheels.

    python tools/build_extension.py                    # out/extension/soundstage-<version>-<system>.zip
    python tools/build_extension.py --platform linux-x64
    python tools/build_extension.py --lock             # write extension/wheels.txt anew from the versions in it

The sources are ``extension/``; the package ``soundstage`` goes in as a wheel of its own, built from this
repository. The other wheels are named with their hashes in ``extension/wheels.txt`` and fetched from PyPI once
(into ``out/extension/wheels``). numpy is not among them: Blender has it. Blender's own program validates and
packs the extension.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "extension"
WHEELS = SOURCE / "wheels.txt"
PYTHON = "313"
"""Python of Blender 5.1 and newer."""
TAGS = {
    "linux-x64": ("manylinux_2_28_x86_64", "manylinux_2_27_x86_64", "manylinux2014_x86_64"),
    "windows-x64": ("win_amd64",),
    "macos-arm64": ("macosx_12_0_arm64", "macosx_11_0_arm64"),
}
"""Systems of the extension and the wheels that run there."""
HEAD = """# The packages of the Blender extension, for pip (--require-hashes). Written by tools/build_extension.py --lock:
# change a version here, run it, and test the extension.
"""


def versions() -> dict[str, str]:
    """The packages and versions named in ``wheels.txt``."""
    return dict(re.findall(r"^([\w-]+)==([\w.]+)", WHEELS.read_text(encoding="utf-8"), re.MULTILINE))


def fits(name: str) -> bool:
    """Whether a file of PyPI is a wheel for one of the systems and Blender's Python."""
    if not name.endswith(".whl"):
        return False
    python, abi, platforms = name.removesuffix(".whl").split("-")[-3:]
    speaks = abi == f"cp{PYTHON}" or (abi == "abi3" and int(python.removeprefix("cp3")) <= int(PYTHON[1:])) or \
        (abi == "none" and "py3" in python.split("."))
    return speaks and any(p == "any" or p in tags for p in platforms.split(".") for tags in TAGS.values())


def lock() -> None:
    """Write the hashes of all wheels that fit."""
    lines = []
    for package, version in versions().items():
        with urllib.request.urlopen(f"https://pypi.org/pypi/{package}/{version}/json") as r:
            hashes = sorted(f["digests"]["sha256"] for f in json.load(r)["urls"] if fits(f["filename"]))
        lines.append(" \\\n    ".join([f"{package}=={version}", *(f"--hash=sha256:{h}" for h in hashes)]))
    WHEELS.write_text(HEAD + "\n".join(lines) + "\n", encoding="utf-8")


def run(*command: str | Path) -> None:
    subprocess.run([str(c) for c in command], check=True)


def fetch(platform: str, folder: Path) -> list[Path]:
    """The wheels for one system, from PyPI if they are not there yet."""
    folder.mkdir(parents=True, exist_ok=True)
    if len(there := wheels_in(folder, platform)) == len(versions()):
        return there
    run(sys.executable, "-m", "pip", "download", "--quiet", "--disable-pip-version-check", "--require-hashes", "--no-deps",
        "--only-binary", ":all:", "--implementation", "cp", "--python-version", PYTHON, "--abi", f"cp{PYTHON}", "--abi", "abi3",
        "--abi", "none", *(x for t in TAGS[platform] for x in ("--platform", t)), "-r", WHEELS, "-d", folder)
    return wheels_in(folder, platform)


def wheels_in(folder: Path, platform: str) -> list[Path]:
    """The wheels of ``wheels.txt`` for one system that are in ``folder``."""
    wanted = {(re.sub(r"[-_.]+", "_", name).lower(), version) for name, version in versions().items()}
    return [p for p in sorted(folder.glob("*.whl")) if fits(p.name) and tuple(p.name.split("-")[:2]) in wanted
            and any(t in ("any", *TAGS[platform]) for t in p.stem.split("-")[-1].split("."))]


def build(platforms: list[str], to: Path, blender: str) -> None:
    """Write the zips into ``to``."""
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    wheels = {p for platform in platforms for p in fetch(platform, to / "wheels" / platform)}
    with tempfile.TemporaryDirectory(dir=to, prefix="build-") as temporary:
        source = Path(temporary) / "soundstage"
        shutil.copytree(SOURCE, source, ignore=shutil.ignore_patterns("__pycache__", WHEELS.name))
        shutil.copy(ROOT / "LICENSE", source)
        packages = source / "wheels"
        packages.mkdir()
        run(sys.executable, "-m", "pip", "wheel", "--quiet", "--disable-pip-version-check", "--no-deps", "-w", packages, ROOT)
        for wheel in wheels:
            if not (packages / wheel.name).exists():
                os.link(wheel, packages / wheel.name)
        manifest = source / "blender_manifest.toml"
        text = manifest.read_text(encoding="utf-8").split("\n", 1)[1]  # without the note on the template
        named = "".join(f'  "./wheels/{p.name}",\n' for p in sorted(packages.iterdir()))
        text = text.replace("@VERSION@", version).replace("wheels = []", f"wheels = [\n{named}]")
        text = re.sub(r"^platforms = .*$", f"platforms = {json.dumps(platforms)}", text, flags=re.MULTILINE)
        manifest.write_text(text, encoding="utf-8")
        run(blender, "--command", "extension", "validate", source)
        run(blender, "--command", "extension", "build", "--split-platforms", "--source-dir", source, "--output-dir", to)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    p.add_argument("--to", type=Path, default=ROOT / "out" / "extension", metavar="DIR", help="folder for the zips")
    p.add_argument("--platform", action="append", choices=TAGS, help="only this system; may be given several times")
    p.add_argument("--blender", default="blender", help="the Blender (5.1 or newer) that packs the extension")
    p.add_argument("--lock", action="store_true", help="only write extension/wheels.txt anew")
    a = p.parse_args()
    if a.lock:
        lock()
        return
    a.to.mkdir(parents=True, exist_ok=True)
    build(a.platform or list(TAGS), a.to.resolve(), a.blender)


if __name__ == "__main__":
    main()
