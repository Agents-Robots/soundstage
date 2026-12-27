"""Make the head that comes with SoundStage (``soundstage/engine/data/head_ku100.npz``) from its measurements.

The Neumann KU 100 dummy head of the SADIE II database (C. Armstrong, L. Thresh, D. Murphy, G. Kearney, "A Perceptual
Evaluation of Individual and Non-Individual HRTFs", Applied Sciences 8(11), 2018; University of York, Apache License
2.0): 8802 directions at 1.2 m. Download the file for 48 kHz (``D1_48K_24bit_256tap_FIR_SOFA.sofa`` in
``D1_HRIR_SOFA.zip``) from https://zenodo.org/records/12092466, then

    .venv/bin/python tools/make_hrtf.py D1_48K_24bit_256tap_FIR_SOFA.sofa

``engine/hrtf.py`` says what becomes of it. Needs h5py (``pip install -e '.[hrtf]'``).
"""

from __future__ import annotations

import argparse
from pathlib import Path

from soundstage.engine import hrtf


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("sofa", type=Path)
    parser.add_argument("-o", "--out", type=Path, default=hrtf.SHIPPED)
    parser.add_argument("--name", default="Neumann KU 100 (SADIE II)")
    args = parser.parse_args()
    measured = hrtf.read_sofa(args.sofa)
    head = hrtf.fit(measured, int(measured.rate), symmetric=True)
    hrtf.save(hrtf.Head(args.name, head.rate, head.distance, head.taps, head.delays), args.out)
    print(f"{args.out}: {len(measured.q)} directions at {head.distance:g} m, {args.out.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
