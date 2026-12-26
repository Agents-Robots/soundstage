"""E25: the balance of direct sound and reverberation. (1) Sounds with different reference distances at the
same place, under the send laws. (2) Critical distances of real places, from the impulse responses of the
MIT survey (Traer & McDermott 2016). (3) The presets' critical distances: the closed form against the
synthesized responses, and the presets against the places they stand for, indoors and in the open air.
(4) Critical distances that mixes chosen by ear come down to, against those of the places.

The survey (11.7 MB) is downloaded to out/e25/ on the first run; ``--survey FILE`` takes a zip that is
already there.
"""

from __future__ import annotations

import argparse
import io
import re
import urllib.request
import zipfile
from pathlib import Path

import matplotlib
import numpy as np
import soundfile as sf
from scipy.signal import butter, sosfiltfilt

from soundstage.engine import reverb
from soundstage.presets import OPEN_AIR, presets

from common import RATE, REPO, render, rms_db, sample, save, scene, table

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

URL = "https://mcdermottlab.mit.edu/Reverb/IRMAudio/Audio.zip"
SURVEY_DISTANCE = 1.5  # m, loudspeaker to recorder
DIRECT_S, LATE_S = (0.003, 0.004), 0.010  # direct sound around the peak; what comes later than that is reverberation
KINDS = {  # kind of place: names in the survey, not these, presets that stand for it
    "living room": (r"livingroom", None, ["livingroom"]),
    "bedroom": (r"bedroom", None, ["room"]),
    "bathroom": (r"bathroom|shower", None, ["bathroom"]),
    "classroom": (r"clas+room", None, ["prefab_schoolroom"]),
    "hallway": (r"hallway", None, ["hallway"]),
    "gym": (r"_gym$", None, ["sport_gymnasium"]),
    "swimming pool": (r"swimmingpool", None, ["sport_smallswimmingpool"]),
    "auditorium": (r"auditorium", None, ["auditorium"]),
    "library": (r"librar", r"outside|entrance", ["city_library"]),
    "gallery": (r"gallery", None, ["city_museum"]),
    "underground station": (r"subwaystation", None, ["city_subway"]),
    "car": (r"_car$", None, ["driving_incar_racer", "driving_incar_sports", "driving_incar_luxury"]),
    "street": (r"streets", None, ["city", "city_streets", "city_abandoned"]),
    "campus, courtyard": (r"outside_mitcampus|ampitheater", None, ["castle_courtyard", "factory_courtyard",
                                                                  "icepalace_courtyard", "wooden_courtyard"]),
    "yard, driveway": (r"backyard|driveway|fronyyard|porch|doorstep", None, ["outdoors_backyard"]),
    "field": (r"field|soccer", None, ["plain", "outdoors_rollingplains"]),
    "forest": (r"forest", None, ["forest"]),
}
FILMS = [("race, engines", "outdoors_deepcanyon", 4.0, -7.0), ("race, bass", "outdoors_deepcanyon", 12.0, -25.0),
         ("city, cars", "city_streets", 8.0, 0.0), ("city, lights", "city_streets", 3.0, 0.0),
         ("showcase, a ball in a living room", "livingroom", 3.0, 0.0), ("showcase, in a gym", "sport_gymnasium", 3.0, 0.0),
         ("showcase, in a church", "chapel", 3.0, 0.0)]
COMPARED = [("city", "city_streets", (None, 0.0, -10.0)), ("race, swamp", "outdoors_valley", (None, 0.0, 60.0))]
"""The two scenes of the listening comparison and what its versions B and C are: the level of the place (0),
decibels below it, or a critical distance in metres. A is the mix under the old law."""
SOUND, PAPER, MUTED, GRID = "#2a78d6", "#1baf7a", "#6b6a65", "#e4e3de"


def balance() -> None:
    """Level of the direct sound against the reverb return, sounds 20 m away."""
    rng = np.random.default_rng(1)
    sos = butter(4, reverb.MID_BAND_HZ, "bandpass", fs=RATE, output="sos")
    noise = sample("noise.wav", 0.1 * sosfiltfilt(sos, rng.standard_normal(4 * RATE)))
    rows = []
    for ref in (1.0, 3.0, 8.0, 30.0):
        row = [f"{ref:g}"]
        for law in ("revised", "power"):
            res = render.render(scene([{"sample": noise, "ref_distance": ref}], [[0, 20, 0]], frame_end=240, settings={
                "reverb": "concerthall", "reverb_send_law": law, "air_absorption": 0.0, "pan_reference": "camera"}), stems=True)
            dry, wet = (rms_db(res.stems[k][4 * RATE:]) for k in ("sfx", "reverb"))
            row += [f"{dry:.1f}", f"{wet:.1f}", f"{dry - wet:+.1f}"]
        rows.append(row)
    print("\n## Direct sound and reverb return at 20 m, concerthall (dBFS, dB)\n")
    print(table(["ref_distance (m)", "revised: direct", "reverb", "difference", "power: direct", "reverb", "difference"], rows))


def survey(archive: Path) -> dict[str, float]:
    """Level of the reverberation against the direct sound 1 m from the source (dB), by recording."""
    out = {}
    with zipfile.ZipFile(archive) as z:
        for name in sorted(z.namelist()):
            if not re.fullmatch(r"Audio/h\d+_.*\.wav", name):
                continue
            x, rate = sf.read(io.BytesIO(z.read(name)), always_2d=True)
            x = np.pad(x.mean(axis=1), rate // 16)
            k = int(np.argmax(np.abs(x)))
            e = sosfiltfilt(butter(2, reverb.MID_BAND_HZ, "bandpass", fs=rate, output="sos"), x) ** 2
            direct = e[k - int(DIRECT_S[0] * rate): k + int(DIRECT_S[1] * rate)].sum()
            late = e[k + int(LATE_S * rate):].sum()
            title = re.sub(r"(_[0-9a-z]*tx[ts]s?)?\.wav$", "", name[6:]).lower()
            out[title] = 10 * np.log10(late / direct) - 20 * np.log10(SURVEY_DISTANCE)
    return out


def metres(level_db) -> np.ndarray:
    return 10.0 ** (-np.asarray(level_db) / 20.0)


def closed_form() -> None:
    off = []
    for name in presets():
        env = reverb.environment(name, RATE)
        own = reverb.critical_distance(name) / (reverb.OPEN_AIR_DISTANCE if name in OPEN_AIR else 1.0)
        off.append((-10 * np.log10(reverb.mid_band_energy(env.ir, RATE)) - 20 * np.log10(own), name))
    db = np.array([d for d, _ in off])
    print("\n## Critical distance in closed form against the synthesized responses\n")
    print(f"{len(db)} presets: mean {db.mean():+.2f} dB, standard deviation {db.std():.2f} dB, "
          f"largest {max(off, key=lambda x: abs(x[0]))[1]} {db[np.argmax(np.abs(db))]:+.1f} dB")


def places(measured: dict[str, float]) -> dict[str, tuple[np.ndarray, np.ndarray, bool]]:
    """Per kind of place: the measured levels, the presets' (by their gains), whether it is in the open air."""
    out = {}
    for kind, (words, but, names) in KINDS.items():
        found = [v for n, v in measured.items() if re.search(words, n) and not (but and re.search(but, n))]
        own = [-20 * np.log10(reverb.critical_distance(n) / (reverb.OPEN_AIR_DISTANCE if n in OPEN_AIR else 1)) for n in names]
        out[kind] = np.array(found), np.array(own), names[0] in OPEN_AIR
    return out


def against_presets(kinds) -> None:
    rows, excess = [], {False: [], True: []}
    for kind, (found, own, outside) in kinds.items():
        lo, mid, hi = metres(np.percentile(found, [90, 50, 10]))
        excess[outside].append(own.mean() - np.median(found))
        rows.append(["open air" if outside else "indoors", kind, len(found), f"{mid:.1f}", f"{lo:.1f} to {hi:.1f}",
                     ", ".join(f"{metres(x):.1f}" for x in own), f"{excess[outside][-1]:+.1f}"])
    print("\n## Critical distance (m): measured places and the presets' gains\n")
    print(table(["", "place", "n", "measured, median", "10 to 90 %", "presets", "preset wetter by (dB)"], rows))
    rng = np.random.default_rng(1)

    def spread(kinds_of):  # places and recordings drawn again, 95 %
        chosen = [k for k in kinds.values() if k[2] == kinds_of]
        draws = []
        for _ in range(4000):
            pick = [chosen[i] for i in rng.integers(0, len(chosen), len(chosen))]
            draws.append(np.median([own.mean() - np.median(rng.choice(found, len(found))) for found, own, _ in pick]))
        return np.array(draws)

    inside, outside = spread(False), spread(True)
    print()
    for name, values, draws in (("indoors", excess[False], inside), ("open air", excess[True], outside)):
        print(f"{name}: presets wetter by {np.median(values):.1f} dB (median of {len(values)} kinds; 95 %: "
              f"{np.percentile(draws, 2.5):.1f} to {np.percentile(draws, 97.5):.1f})")
    diff = outside - inside
    step = np.median(excess[True]) - np.median(excess[False])
    print(f"open air against indoors: {step:.1f} dB ({np.percentile(diff, 2.5):.1f} to {np.percentile(diff, 97.5):.1f}), "
          f"a factor of {10 ** (step / 20):.2f} in distance; engine: {reverb.OPEN_AIR_DISTANCE:g}")


def whole(measured: dict[str, float]) -> None:
    """All open-air recordings and presets, whatever they are called."""
    out = np.array([v for n, v in measured.items() if re.search(r"outside|outdoor|streetsof|backyard|porch", n)])
    own = np.array([-20 * np.log10(reverb.critical_distance(n)) for n in sorted(OPEN_AIR)])
    print("\n## Critical distance (m) in the open air, all of them\n")
    print(table(["", "n", "10 %", "median", "90 %"], [
        [what, len(v), *(f"{x:.1f}" for x in metres(np.percentile(v, [90, 50, 10])))] for what, v in (
            ("measured", out), ("presets, by their gains", own + 20 * np.log10(reverb.OPEN_AIR_DISTANCE)), ("presets, engine", own))]))


def films() -> None:
    rows = []
    for name, preset, ref, send in FILMS:
        place = reverb.critical_distance(preset)
        mixed = place / (reverb.OPEN_AIR_DISTANCE if preset in OPEN_AIR else 1.0) * ref * 10 ** (-send / 20)
        rows.append([name, preset, f"{ref:g}", f"{send:g}", f"{mixed:.0f}", f"{place:.1f}", f"{20 * np.log10(mixed / place):+.1f}"])
    print("\n## Mixes made under the revised law: the critical distance they come down to (m)\n")
    print(table(["sounds", "reverb", "ref_distance (m)", "send (dB)", "of the mix", "of the place", "drier by (dB)"], rows))
    rows = []
    for name, preset, (_, b, c) in COMPARED:
        place = reverb.critical_distance(preset)
        chosen = c if c > 0 else place * 10 ** (-c / 20)
        rows.append([name, preset, f"{place * 10 ** (-b / 20):.1f}", f"{chosen:.0f}", f"{20 * np.log10(chosen / place):+.1f}"])
    print("\n## The listening comparison: critical distances (m) of B and C\n")
    print(table(["scene", "reverb", "B, the place", "C, chosen", "drier by (dB)"], rows))


def figure(kinds) -> None:
    fig, ax = plt.subplots(figsize=(8.6, 6.2))
    order = sorted(kinds, key=lambda k: (kinds[k][2], np.median(kinds[k][0])), reverse=True)
    for y, kind in enumerate(order):
        found, own, outside = kinds[kind]
        ax.plot(metres(np.percentile(found, [10, 90])), [y, y], color=SOUND, lw=2, solid_capstyle="round", alpha=0.45)
        ax.plot(metres(np.median(found)), y, "o", color=SOUND, ms=8, label="measured, median and 10 to 90 %" if y == 0 else None)
        ax.plot(metres(own), [y - 0.28] * len(own), "D", color=PAPER, ms=6, mfc="none" if outside else PAPER,
                label=("preset by its gains, open air" if outside else "preset") if kind in (order[0], order[-1]) else None)
        if outside:
            ax.plot(metres(own) * reverb.OPEN_AIR_DISTANCE, [y - 0.28] * len(own), "D", color=PAPER, ms=6)
    ax.set_xscale("log")
    ax.set_xticks([0.5, 1, 2, 5, 10, 20, 50], ["0.5", "1", "2", "5", "10", "20", "50"])
    ax.minorticks_off()
    ax.set_yticks(range(len(order)), [f"{k} ({len(kinds[k][0])})" for k in order])
    ax.set_xlabel("critical distance (m): reverberation as loud as the direct sound, 500 Hz to 2 kHz")
    ax.set_title("Reverberation of real places and of the presets", loc="left", fontsize=11)
    ax.grid(axis="x", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(colors=MUTED, length=0)
    ax.spines[:].set_visible(False)
    ax.legend(frameon=False, fontsize=9, loc="upper center", bbox_to_anchor=(0.42, -0.11), ncols=3)
    save(fig, "e25_reverb_balance.png")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--survey", type=Path, default=REPO / "out" / "e25" / "Audio.zip")
    archive = ap.parse_args().survey
    if not archive.is_file():
        archive.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(URL, archive)
    balance()
    closed_form()
    measured = survey(archive)
    print(f"\n{len(measured)} recordings")
    kinds = places(measured)
    against_presets(kinds)
    whole(measured)
    films()
    figure(kinds)


if __name__ == "__main__":
    main()
