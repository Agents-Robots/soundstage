"""What a render says to the person who made it, beyond its numbers.

- ``why_unheard``: the reason a source is never audible, for the render's warning.
- ``overshoot``: the warning for a mix above full scale in a file format that cuts it off.
- ``hints``: advice that is no fault of the scene: sources far below the others, sources faster than sound,
  reverb that covers the others, a quiet mix, hard limiting. Hints are printed and stand in the report; ``--strict`` acts on warnings only.

Every number comes from the render's own statistics. Texts and limits: docs/spec/cli.md, "Warnings and
hints".
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from soundstage.engine import mix, signals
from soundstage.engine.filters import gain_to_db
from soundstage.engine.scene import Scene, Source
from soundstage.levels import distance_gain
from soundstage.takes import takes

FAINT_DB = 40.0
"""A source whose peak stays this far below the loudest source's is named as hardly heard."""
NAMED = 5
"""Sources a hint names one by one."""
QUIET_LUFS = -35.0
QUIET_PEAK_DBFS = -50.0
"""Stands in for the loudness of a mix that has none (under 0.4 s, or all of it below -70 LUFS)."""
HARD_LIMITING_DB = 6.0
SHORT_LU = 0.5
"""A mix that misses the loudness asked for by more than this, because the limiter holds it back, is named
(the tolerance of EBU R 128)."""
COVERED_DB = 10.0
"""Reverb this much louder than the direct sound is named: where a sound comes from, and that it moves,
is heard in the direct sound."""
HIDDEN = 0.05
"""A source that is never more visible than this counts as hidden all the time."""
SILENT_FILE_DBFS = -70.0
SLOW_MACH = 0.6
"""The speed of sound that the hint about sources faster than sound names slows them down to this Mach number."""
LARGER_REFERENCE = "a larger ref_distance (a speaker's Distance Reference) makes it carry further"


def why_unheard(src: Source, stats: dict, settings: dict) -> str:
    """The main reason why ``src`` stays below audibility, from its entry in the render's statistics."""
    p = src.params
    if stats["active_frames"] is None:
        return "it plays outside the rendered frames"
    loudest = max(take.gain ** 2 * signals.sample_stats(take.sample)[1] for take in takes(p))
    level = 10.0 * np.log10(max(loudest, 1e-20))
    if level < SILENT_FILE_DBFS:
        return "its file is silent"
    if "mach_max" in stats and "distance_m" not in stats:
        return "it is faster than sound, and nothing it emits reaches the camera within the rendered frames"
    reasons = [(-level, f"its file is quiet, {level:.0f} dBFS where it is loudest"),
               (-p["gain_db"], f"its gain is {p['gain_db']:.0f} dB")]
    if "distance_m" in stats:
        near = stats["distance_m"][0]
        gain = float(distance_gain(near, p["distance_model"], p["ref_distance"], p["max_distance"], p["rolloff"]))
        if gain <= 0.0:
            return f"it stays beyond its max_distance of {p['max_distance']:g} m (closest {near:g} m)"
        loss = -float(gain_to_db(gain))
        reasons.append((loss, f"{loss:.0f} dB are lost over the distance (closest {near:g} m, ref_distance "
                              f"{p['ref_distance']:g} m); {LARGER_REFERENCE}"))
    if stats.get("visibility", (0.0, 1.0))[1] < HIDDEN:
        reasons.append((-stats["occlusion_db"][1], "it is hidden behind other objects all the time"))
    return max(reasons)[1]


def overshoot(audio: np.ndarray, output: Path, pcm24: bool = False) -> str | None:
    """A warning if ``audio`` goes above full scale and the output's format cuts that off."""
    if mix.holds_overshoots(output, pcm24) or not audio.size:
        return None
    over = int(np.sum(np.abs(audio).max(axis=1) > 1.0))
    if not over:
        return None
    return (f"{over} samples above full scale (peak {float(gain_to_db(np.abs(audio).max())):+.1f} dBFS) are cut off in "
            f"{output.name}: --limit -1 keeps the mix below, or --set master_gain_db=... lowers it")


def hints(scene: Scene, result, master: dict, processing: dict, output: Path, groups: dict | None = None,
          louder: str = "--normalize -16 --limit -1") -> list[str]:
    """Advice on a finished render (``result``: RenderResult; ``master`` and ``groups``: metrics of the mix
    and of its stems; ``louder``: the options that raise the mix)."""
    out = []
    heard = [s for s in result.sources if s["active_frames"] is not None and (s["audible_frames"] or s.get("culled_s"))]
    loudest = max((s["peak_dbfs"] for s in heard), default=0.0)
    faint = [s["id"] for s in heard if s["peak_dbfs"] < loudest - FAINT_DB]
    if faint:
        names = ", ".join(faint[:NAMED]) + (f" and {len(faint) - NAMED} more" if len(faint) > NAMED else "")
        one = len(faint) == 1
        out.append(f"{len(faint)} of {len(result.sources)} sources stay{'s' if one else ''} more than {FAINT_DB:.0f} dB "
                   f"below the loudest and will hardly be heard: {names}. If {'it matters' if one else 'they matter'}, "
                   "raise gain_db (a speaker's Volume) or ref_distance (its Distance Reference)")
    out += _booming(scene, result)
    loudness = {g: m["lufs_integrated"] for g, m in (groups or {}).items() if m["lufs_integrated"] is not None}
    wet = loudness.pop("reverb", None) if result.reverb else None
    if wet is not None and loudness:
        over = wet - 10.0 * np.log10(sum(10.0 ** (x / 10.0) for x in loudness.values()))
        if over > COVERED_DB:
            nearer = "" if scene.settings["reverb_send_law"] == "power" else (
                ", and a larger ref_distance (a speaker's Distance Reference) raises the direct sound alone")
            out.append(f"the reverb is {over:.0f} dB louder than the direct sound, which makes sounds hard to place: "
                       f"--set reverb_send_db={scene.settings['reverb_send_db'] - over:.0f} brings both level{nearer}")
    lufs, peak = master["lufs_integrated"], master["peak_dbfs"]
    if peak is not None and "normalize_lufs" not in processing:
        if (lufs < QUIET_LUFS) if lufs is not None else (peak < QUIET_PEAK_DBFS):
            level = f"{lufs:.0f} LUFS" if lufs is not None else f"peak {peak:.0f} dBFS"
            out.append(f"the mix is quiet ({level}; online video is near -14, broadcast at -23): {louder} "
                       "raises all of it. Where one source is quiet beside the others, " + LARGER_REFERENCE)
    if peak is not None and peak > 0 and mix.holds_overshoots(output):
        out.append(f"the mix peaks at {peak:+.1f} dBFS: a 32-bit float WAV keeps that, a player and other formats cut it "
                   "off (--limit -1 keeps it below)")
    asked = processing.get("normalize_lufs")
    if asked is not None and peak is not None and "normalize_gain_db" not in processing:
        out.append(f"the loudness of the mix cannot be measured (it is shorter than 0.4 s or next to silent), so it is not set to "
                   f"{asked:g} LUFS")
    if asked is not None and lufs is not None and lufs < asked - SHORT_LU:
        out.append(f"the mix is at {lufs:.1f} LUFS, not at {asked:g}: its loudest moments stand high above the rest, and the "
                   f"limiter holds them below {processing.get('limiter_dbtp', 0.0):g} dBTP")
    if processing.get("limiter_max_reduction_db", 0.0) > HARD_LIMITING_DB:
        out.append(f"the limiter takes up to {processing['limiter_max_reduction_db']:.0f} dB off the loudest moments; "
                   "a lower loudness keeps more of them")
    return out


def _booming(scene: Scene, result) -> list[str]:
    """What to know about sources faster than sound: those without a sonic boom, and those whose two bangs are set apart."""
    params = {src.id: src.params for src in scene.sources}
    flying = [s for s in result.sources if "mach_max" in s and s["active_frames"] is not None]
    booms = [(cone["boom_physical_ms"], cone["boom_ms"], s["id"]) for s in flying if params[s["id"]]["boom_gap_s"] is None
             for cone in s["cones"] if "boom_ms" in cone]
    near = sorted(b for b in booms if b[0] < b[1])
    out = [f"{near[0][2]}: the two bangs of its sonic boom are {near[0][1]:.0f} ms apart, as those of a jet high up; so near by "
           f"they would be {near[0][0]:.0f} ms apart and heard as one, which boom_gap_s=0 keeps to"] if near else []
    fast = [s for s in flying if params[s["id"]]["boom_length_m"] is None]
    if not fast:
        return out

    def named(s: dict) -> str:
        when = [f"frame {cone['frame']:.0f}" for cone in s["cones"]]
        when = when or ["before these frames" if "distance_m" in s else "not within these frames"]
        return f"{s['id']} (Mach {s['mach_max']:.2g}, {', '.join(when[:NAMED])})"

    names = ", ".join(named(s) for s in fast[:NAMED]) + (f" and {len(fast) - NAMED} more" if len(fast) > NAMED else "")
    slower = max(s["mach_max"] for s in fast) * scene.settings["speed_of_sound"] / SLOW_MACH
    one = len(fast) == 1
    return [*out, f"{len(fast)} source{' is' if one else 's are'} faster than sound, and nothing is heard of {'it' if one else 'them'} "
            f"before the Mach cone passes the camera: {names}. boom_length_m, the length in metres of what flies, adds the "
            f"sonic boom there; --set speed_of_sound={float(np.ceil(slower / 100.0)) * 100.0:.0f} makes "
            f"{'it' if one else 'them'} slower than sound (and all delays shorter)"]
