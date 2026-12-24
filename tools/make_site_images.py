"""Make the still pictures of the project page's feature cards and its plot in site/img/ (run in the repo venv).

- Feature stills: one frame of a showcase section each (``out/showcase/<key>/<key>.blend``, built
  by ``examples/showcase``), rendered at 1920×1080 with Cycles on the CPU (about 20 s each) and
  scaled to 1280×720. The page shows them until the card's clip plays.
- ``plot.webp``: the debug plot of the flyby example (README, "Try it"), ``out/flyby/mix.plot.png``.
- ``race-plot.webp``: the debug plot of the race shot in docs/race-film.md, ``out/race/mix.plot.png``:
  its scene baked with ``examples/race_sounds.py``, rendered with ``--plot --solo 'roar:*'``.

The videos and the pictures from films come from ``tools/make_site_clips.py``, the charts of the
science page from ``tools/make_site_figures.py``.

Usage::

    .venv/bin/python tools/make_site_images.py [--only doppler,plot] [--stills DIR]

``--stills DIR`` keeps the rendered PNGs in DIR and reuses the ones found there.
"""

from __future__ import annotations

import argparse
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

REPO = Path(__file__).resolve().parents[1]
IMG = REPO / "site" / "img"
SHOWCASE = REPO / "out" / "showcase"
FRAMES_SCRIPT = REPO / "examples" / "showcase" / "kit" / "blender" / "frames.py"

STILLS = {  # picture: (showcase section, frame of the section)
    "distance": ("distance", 766),
    "screen": ("screen", 689),
    "doppler": ("doppler", 223),
    "delay": ("delay", 211),
    "occlusion": ("occlusion", 492),
    "reverb": ("reverb", 832),
    "directivity": ("directivity", 549),
    "around": ("around", 190),
    "cuts": ("cuts", 624),
    "city": ("city", 842),
}
PLOTS = {"plot": REPO / "out" / "flyby" / "mix.plot.png", "race-plot": REPO / "out" / "race" / "mix.plot.png"}
QUALITY = 82


def render_still(key: str, frame: int, out_dir: Path) -> Path:
    """Render one frame of a section's .blend unless ``out_dir`` already has it."""
    png = out_dir / key / f"{frame:05d}.png"
    if not png.exists():
        blend = SHOWCASE / key / f"{key}.blend"
        if not blend.exists():
            raise SystemExit(f"{blend} is missing: build the showcase section first (examples/showcase/README.md)")
        subprocess.run(
            ["blender", "-b", str(blend), "--factory-startup", "-y", "--python", str(FRAMES_SCRIPT), "--",
             "--out", str(png.parent), "--frames", str(frame), "--percent", "100", "--samples", "48"],
            check=True, stdout=subprocess.DEVNULL)
    return png


def save_webp(src: Path, name: str, width: int, lossless: bool = False) -> None:
    """Write ``site/img/<name>.webp`` at most ``width`` wide."""
    im = Image.open(src).convert("RGB")
    if im.width > width:
        im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
    out = IMG / f"{name}.webp"
    im.save(out, "WEBP", quality=QUALITY, method=6, lossless=lossless)
    print(f"{out.relative_to(REPO)}  {im.width}×{im.height}  {out.stat().st_size / 1024:.0f} kB")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--only", default="", help="comma-separated pictures (default: all)")
    p.add_argument("--stills", type=Path, help="folder for the rendered PNGs (default: a temporary one)")
    a = p.parse_args()
    only = set(a.only.split(",")) if a.only else {*STILLS, *PLOTS}
    if unknown := only - {*STILLS, *PLOTS}:
        p.error(f"unknown picture: {', '.join(sorted(unknown))}")

    with tempfile.TemporaryDirectory() as tmp:
        stills = a.stills or Path(tmp)
        for name, (key, frame) in STILLS.items():
            if name in only:
                save_webp(render_still(key, frame, stills), name, 1280)
    for name, png in PLOTS.items():
        if name in only:
            if not png.exists():
                raise SystemExit(f"{png} is missing: bake and render its scene first (see above)")
            save_webp(png, name, 960, lossless=True)


if __name__ == "__main__":
    main()
