"""The trailer's sound: every shot rendered by ``soundstage render`` from its film's bake, then cut
together. No score and no added sounds.

The shot ``speaker`` has a bake of its own (``speaker_shot.py``). Two kinds of shots get a scene file of
their own (a copy; the film's bake stays as it is):

- the opening: all of the city's loops start at one frame (``cut.WAVE_FRAME``), so each is heard after
  its sound has travelled to the camera. In the film the city sounds from the start;
- the race's shots: the camera goes on along its line before and after the shot instead of cutting to
  the film's next one, so that the sound can fade in and ring out over the trailer's cuts. The
  balance of the racers' layers is the trailer's (``cut.RACE_LAYERS_DB``).
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import cut
import films
import numpy as np
import soundfile as sf
import soxr

from soundstage.engine import mix

SOUNDSTAGE = Path(sys.executable).parent / "soundstage"
CEILING_DBTP = -1.0
BED_FADE_S = 5.0
"""The city's bed and wind, which come from nowhere in particular, fade in over the opening."""
END_FADE_S = 2.2


def write_scene(shot: cut.Shot, man: dict, arrays: dict | None) -> Path:
    """The shot's own scene file; without ``arrays`` the film's own are linked."""
    d = films.OUT / "bakes" / shot.key
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    (d / "scene.json").write_text(json.dumps(man))
    if arrays is None:
        (d / "scene.npz").symlink_to(films.projects()[shot.film] / shot.bake / "scene.npz")
    else:
        np.savez(d / "scene.npz", **arrays)
    return d


def wave_scene(shot: cut.Shot) -> Path:
    man = json.loads((films.projects()[shot.film] / shot.bake / "scene.json").read_text())
    for s in man["sources"]:
        if s["frame"] is None or not s["spatial"]:
            s["frame"] = float(cut.WAVE_FRAME)
            s["fade_in"] = 0.08 if s["spatial"] else BED_FADE_S
    return write_scene(shot, man, None)


def held_scene(shot: cut.Shot, last: int) -> Path:
    """The film's bake heard from this shot's camera alone: beyond the shot it keeps its last direction and
    speed. The shot's ``carrier`` leads the racers."""
    src = films.projects()[shot.film] / shot.bake
    z = dict(np.load(src / "scene.npz"))
    fr, m, window = z["frames"], z["listener_matrix"].copy(), z["listener_frame"].copy()
    cuts = z["cuts"]
    a = float(max(cuts[cuts <= max(shot.first, last - 5)]))
    b = float(min(cuts[cuts > last], default=fr[-1] + 1))
    i, j = np.searchsorted(fr, a), np.searchsorted(fr, b) - 1
    k = 8
    for rows, at, step in ((np.arange(i), i, k), (np.arange(j + 1, len(fr)), j, -k)):
        speed = (m[at + step, :3, 3] - m[at, :3, 3]) / (fr[at + step] - fr[at])
        m[rows, :3, :3] = m[at, :3, :3]
        m[rows, :3, 3] = m[at, :3, 3] + (fr[rows] - fr[at])[:, None] * speed
        window[rows] = window[at]
    z.update(listener_matrix=m, listener_frame=window, cuts=np.zeros(0, cuts.dtype))
    z["listener_index"] = np.zeros_like(z["listener_index"])
    man = json.loads((src / "scene.json").read_text())
    man["listener"]["objects"] = man["listener"]["objects"][:1]
    for s in man["sources"]:
        s["gain_db"] += sum(db for start, db in cut.RACE_LAYERS_DB.items() if s["id"].startswith(start))
        if shot.carrier and s["spatial"] and not s["id"].endswith(f":{shot.carrier}"):
            s["gain_db"] += cut.OTHERS_DB
    return write_scene(shot, man, z)


def render(shot: cut.Shot, last: int) -> np.ndarray:
    """The shot's sound at the trailer's 30 fps, from ``lead_s`` before it to ``tail_s`` after ``last``."""
    wav = films.OUT / "sound" / f"{shot.key}.wav"
    wav.parent.mkdir(parents=True, exist_ok=True)
    fps = cut.FILMS[shot.film].fps
    pad = 2
    a, b = shot.first - int(shot.lead_s * fps) - pad, last + int(shot.tail_s * fps) + pad
    a = max(a, 1) if shot.film == "metropolis" else a
    scene = films.folder(shot) / "scene.json"
    send = json.loads(scene.read_text())["settings"]["reverb_send_db"] + cut.REVERB_DB[shot.film]
    cmd = [str(SOUNDSTAGE), "render", str(scene), "-o", str(wav), "--frames", f"{a}-{b}", "--set", f"reverb_send_db={send:g}",
           "--set", "reverb_send_law=revised", "--report"]  # the law the films' sends were set under
    print("$ " + " ".join(["soundstage", *cmd[1:]]), flush=True)
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)
    x, rate = sf.read(wav, always_2d=True, dtype="float64")
    if fps != cut.FPS:  # shown at 30 fps
        x = soxr.resample(x, rate * cut.FPS / fps, rate, quality="VHQ")
    skip = round((shot.first - a) / cut.FPS * rate) - round(shot.lead_s * rate)
    n = round((last - shot.first + 1) / cut.FPS * rate) + round((shot.lead_s + shot.tail_s) * rate)
    return x[max(skip, 0):max(skip, 0) + n]


def faded(x: np.ndarray, lead_s: float, tail_s: float) -> np.ndarray:
    """Equal-power fades over the lead (twice its length, centred on the cut) and the tail."""
    x = x.copy()
    a, b = 2 * round(lead_s * cut.RATE), round(tail_s * cut.RATE)
    if a:
        x[:a] *= np.sin(np.linspace(0, np.pi / 2, a))[:, None]
    if b:
        x[-b:] *= np.cos(np.linspace(0, np.pi / 2, b))[:, None]
    return x


def make(keys: list[str] | None = None) -> None:
    """Renders the shots (or only ``keys``) and writes ``trailer.wav`` and ``sound.json``."""
    spf, at = cut.RATE // cut.FPS, cut.starts()
    out = np.zeros((cut.total() * spf, 2))
    rows = []
    for shot in cut.SHOTS:
        if shot.look == "end":
            continue
        last = cut.SHOTS[-1].last if shot is cut.SHOTS[-2] else shot.last
        part = films.OUT / "sound" / f"{shot.key}.npy"
        if keys is None or shot.key in keys or not part.exists():
            if shot.look == "wave":
                wave_scene(shot)
            elif shot.film == "race" and shot.look != "speaker":
                held_scene(shot, shot.last)
            x = render(shot, last)
            np.save(part, x)
        x = faded(np.load(part), shot.lead_s, shot.tail_s) * 10 ** (shot.gain_db / 20)
        i = at[shot.key] * spf - round(shot.lead_s * cut.RATE)
        i, x = max(i, 0), x[max(-i, 0):]
        x = x[:len(out) - i]
        out[i:i + len(x)] += x
        rows.append({"shot": shot.key, "start_s": at[shot.key] / cut.FPS, "gain_db": shot.gain_db,
                     "lufs": round(mix_loudness(x), 1), "peak_db": round(20 * np.log10(np.abs(x).max()), 1)})
        print(rows[-1], flush=True)
    n = round(END_FADE_S * cut.RATE)
    out[-n:] *= (np.cos(np.linspace(0, np.pi / 2, n)) ** 2)[:, None]
    info = mix.finish(out, {}, cut.RATE, limit=CEILING_DBTP)
    mix.write_wav(films.OUT / "trailer.wav", out, cut.RATE, pcm24=True)
    info |= {"lufs": round(mix_loudness(out), 1), "true_peak_dbtp": round(float(20 * np.log10(mix.true_peak(out).max())), 2), "shots": rows}
    (films.OUT / "sound.json").write_text(json.dumps(info, indent=1))
    print({k: v for k, v in info.items() if k != "shots"})


def mix_loudness(x: np.ndarray) -> float:
    import pyloudnorm

    return float(pyloudnorm.Meter(cut.RATE).integrated_loudness(x))
