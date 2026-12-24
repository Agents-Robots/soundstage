"""Make the video clips of the project page in site/video/, and their stills in site/img/ (run in the repo
venv).

- From the trailer (``examples/trailer``, whose README names what it needs): the silent loop behind the page's
  title (``hero``, and ``hero-tall`` for phones), a pass with its pitch gauge (``flyby``) and the spectrogram
  of exactly that sound (``flyby-sound.webp``), Blender's window with the Speaker object (``speaker``) and
  with the script and the two commands (``script``), and the trailer itself, encoded for the page.
- One clip per card of the page's "What you hear" section: the pass of the card's showcase section in which
  its effect is on (``out/showcase/<section>``, built by ``examples/showcase``), cut the way the showcase
  assembly cuts a clip, without the title lines at the bottom of its picture. Off passes, which the sections keep only
  as references for their checks, are never used.
- Stills: the films' pictures on the page, and ``og.jpg`` for link previews.

A clip's sound gets one fixed gain to -18 LUFS integrated, less where its true peak would rise above
-1.5 dBTP, so that the page's clips are about equally loud; nothing is limited, so its level changes are the
engine's. The encoded clip's loudness and true peak are measured and printed.

The clips are not in git; RELEASE.md says how they reach the website.

Usage::

    .venv/bin/python tools/make_site_clips.py [--only hero,flyby,doppler] [--jobs 16]
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
from collections.abc import Callable, Iterable
from multiprocessing import Pool
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")

import numpy as np
import pyloudnorm
import soundfile as sf
from PIL import Image
from scipy.signal import spectrogram

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO), str(REPO / "examples" / "showcase"), str(REPO / "examples" / "trailer")]

import assemble  # noqa: E402
import cut  # noqa: E402
import films  # noqa: E402
import picture  # noqa: E402
from cuts import Clip  # noqa: E402

from soundstage.engine import mix  # noqa: E402

VIDEO, IMG = REPO / "site" / "video", REPO / "site" / "img"
CARDS = {  # page clip: the pass of the showcase section shown on its card
    "distance": Clip("distance", "air"),
    "screen": Clip("screen", "screen"),
    "doppler": Clip("doppler", "siren"),
    "delay": Clip("delay", "physical"),
    "occlusion": Clip("occlusion", "bike"),
    "reverb": Clip("reverb", "church"),
    "directivity": Clip("directivity", "cones"),
    "around": Clip("around", "lap"),
    "cuts": Clip("cuts", "per_camera"),
    "city": Clip("city", "night"),
}
CARD_SIZE = (960, 456)
"""The showcase's 960 × 540 without the bottom, where a pass's title and setting stand."""
WIDE = (1920, 804)
SHOTS = {s.key: s for s in cut.SHOTS}

LIGHTS_OUT, TO_STATUE = 13, (152, 175)
"""``hero``, frames of the city: dark before the first; it changes to the second shot between the two others."""
TALL = (540, 960)
STATUE_X = ((1190, 0.46), (1260, 0.55), (1320, 0.61), (1399, 0.66))
"""Where the statue stands across the picture; ``hero-tall`` follows it."""
PASS = ("SWAMP-03", 3719, 3846, 36)
"""``flyby``: the shot, its first and last frame, and how long the last is held while the sound rings out."""
STILLS = {  # picture: film, take, frame, how much brighter than the film
    "race": ("race", "CITY-07", 966, 1.25),
    "race-end": ("race", "FINISH-18", 1492, 1.1),
    "city-film": ("metropolis", "", 1519, 1.1),
}
README_FRAME, LINK_FRAME = 120, 1290
"""``sources.webp``, the README's title picture: a frame of the trailer's second shot, with its labels.
``og.jpg``: a frame of the city."""
TARGET_LUFS, CEILING_DBTP = -18.0, -1.5


def small(im: Image.Image, size: tuple[int, int], box=None) -> bytes:
    return im.convert("RGB").resize(size, Image.LANCZOS, box=box).tobytes()


def mixed(a: Image.Image, b: Image.Image, x: float) -> Image.Image:
    return Image.blend(a.convert("RGB"), b.convert("RGB"), x)


def statue(f: int) -> Image.Image:
    shot = SHOTS["statue"]
    return picture.lit(picture.dimmed(films.picture(shot, f), 1.0), shot.key, f, 1.0)[0]


def city(f: int) -> Image.Image:
    return picture.arriving(SHOTS["wave"], f - 1)[0]


def hero_frames() -> list[tuple[int, int, float]]:
    """The loop: frame of the opening (or 0), frame of the statue's shot (or 0), share of the latter. The lights
    come on over the city, the picture changes to the statue, and that sinks into the dark city again."""
    a, b = TO_STATUE
    first, last = SHOTS["statue"].first, SHOTS["statue"].last
    out = [(f, 0, 0.0) for f in range(LIGHTS_OUT + 1, a)]
    out += [(f, first + f - a, picture.ease((f - a + 1) / (b - a + 2))) for f in range(a, b + 1)]
    out += [(0, f, 1.0) for f in range(first + b - a + 1, last - LIGHTS_OUT + 1)]
    return out + [(n, last - LIGHTS_OUT + n, 1 - picture.ease(n / (LIGHTS_OUT + 1))) for n in range(1, LIGHTS_OUT + 1)]


def draw_hero(job: tuple[int, int, float]) -> tuple[bytes, bytes]:
    f, g, share = job
    w, h = cut.SIZE
    part = h * TALL[0] / TALL[1]
    left = lambda x: (min(max(x * w - part / 2, 0), w - part), 0, min(max(x * w + part / 2, part), w), h)  # noqa: E731
    parts = []
    if f:
        parts.append((city(f), 0.525))
    if g:
        parts.append((statue(g), float(np.interp(g, *zip(*STATUE_X)))))
    wide = parts[0][0] if len(parts) == 1 else mixed(parts[0][0], parts[1][0], share)
    tall = [Image.frombytes("RGB", TALL, small(im, TALL, left(x))) for im, x in parts]
    return small(wide, WIDE), (tall[0] if len(tall) == 1 else mixed(*tall, share)).tobytes()


def draw_pass(f: int) -> bytes:
    key, first, last, _ = PASS
    return small(picture.flyby(SHOTS[key], min(f, last) - first), WIDE)


def draw_shot(job: tuple[str, int]) -> bytes:
    key, i = job
    return small(picture.LOOK[SHOTS[key].look](SHOTS[key], i), WIDE)


def draw_card(job: tuple[str, int]) -> bytes:
    path, _ = job
    return Image.open(path).convert("RGB").crop((0, 0, *CARD_SIZE)).tobytes()


def sound_of(key: str, frames: int, fade_s: float) -> np.ndarray:
    """A trailer shot's sound from its first frame on, with the trailer's own balance."""
    shot, path = SHOTS[key], films.OUT / "sound" / f"{key}.npy"
    x = np.load(path)[round(shot.lead_s * cut.RATE):][:frames * cut.RATE // cut.FPS].copy()
    a, b = round(0.02 * cut.RATE), round(fade_s * cut.RATE)
    x[:a] *= np.sin(np.linspace(0, np.pi / 2, a))[:, None] ** 2
    x[-b:] *= np.cos(np.linspace(0, np.pi / 2, b))[:, None] ** 2
    return x


def db(x: float) -> float:
    return 20 * np.log10(max(x, 1e-12))


def encode(name: str, size: tuple[int, int], frames: Iterable[bytes], sound: np.ndarray | None, crf: float, fps: int = cut.FPS) -> None:
    """Write site/video/<name>.mp4 and print what it measures."""
    out = VIDEO / f"{name}.mp4"
    VIDEO.mkdir(parents=True, exist_ok=True)
    said = ""
    with tempfile.TemporaryDirectory() as tmp:
        audio = []
        if sound is not None:
            meter = pyloudnorm.Meter(cut.RATE)
            lufs, peak = meter.integrated_loudness(sound), db(mix.true_peak(sound).max())
            gain_db = min(TARGET_LUFS - lufs, CEILING_DBTP - peak)
            wav = Path(tmp) / "clip.wav"
            sf.write(wav, sound * 10 ** (gain_db / 20), cut.RATE, subtype="FLOAT")
            audio = ["-i", str(wav), "-c:a", "aac", "-b:a", "192k"]
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{size[0]}x{size[1]}", "-r", str(fps), "-i", "-", *audio,
               "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-c:v", "libx264", "-preset", "slower", "-crf", str(crf), "-x264-params", "aq-mode=3",
               "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
               "-movflags", "+faststart", "-map_metadata", "-1", "-fflags", "+bitexact", str(out)]
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        n = 0
        for frame in frames:
            p.stdin.write(frame)
            n += 1
        p.stdin.close()
        if p.wait():
            sys.exit(f"{name}: ffmpeg failed")
        if sound is not None:
            decoded = Path(tmp) / "decoded.wav"
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(out), "-vn", "-c:a", "pcm_f32le", str(decoded)], check=True)
            y, _ = sf.read(decoded, always_2d=True)
            said = f"  {lufs:6.1f} LUFS {gain_db:+5.1f} dB -> {meter.integrated_loudness(y):6.1f} LUFS {db(mix.true_peak(y).max()):5.1f} dBTP"
    print(f"{name:12s} {size[0]}x{size[1]} {n / fps:5.1f} s {out.stat().st_size / 2 ** 20:5.1f} MB{said}", flush=True)


def still(name: str, frame: bytes, size: tuple[int, int], quality: int = 80) -> None:
    Image.frombytes("RGB", size, frame).save(IMG / f"{name}.webp", quality=quality, method=6)


def strip(x: np.ndarray, size: tuple[int, int], band_hz=(120, 6000)) -> Image.Image:
    """The spectrogram of a sound as a picture without margins: its left and right edges are the sound's start and
    end; frequency on a log scale; the colours of the page."""
    n = 6144
    f, _, p = spectrogram(np.pad(x.mean(axis=1), n // 2), cut.RATE, nperseg=n, noverlap=n - 256, nfft=8192)
    level = 10 * np.log10(p + 1e-14)
    level -= 0.55 * np.percentile(level, 55, axis=1, keepdims=True)  # a steady hum steps back
    rows = np.geomspace(*band_hz, size[1])
    level = np.array([np.interp(rows, f, c) for c in level.T]).T[::-1]
    low, high = np.percentile(level, 48), np.percentile(level, 99.7)
    v = np.clip((level - low) / (high - low), 0, 1) ** 1.25
    v = np.asarray(Image.fromarray((v * 255).astype(np.uint8)).resize(size, Image.BICUBIC)) / 255
    ramp = np.array([(0, 13, 17, 24), (0.25, 38, 34, 44), (0.5, 122, 66, 28), (0.75, 245, 165, 36), (1, 255, 244, 220)], float)
    return Image.fromarray(np.stack([np.interp(v, ramp[:, 0], ramp[:, c]) for c in (1, 2, 3)], -1).astype(np.uint8))


def hero(pool: Pool) -> None:
    drawn = pool.map(draw_hero, hero_frames(), chunksize=4)
    encode("hero", WIDE, (w for w, _ in drawn), None, 25)
    encode("hero-tall", TALL, (t for _, t in drawn), None, 25)
    still("hero", drawn[112][0], WIDE)
    still("hero-tall", drawn[112][1], TALL)


def flyby(pool: Pool) -> None:
    key, first, last, hold = PASS
    n = last - first + 1 + hold
    x = sound_of(key, n, 1.0)
    drawn = pool.map(draw_pass, range(first, last + 1), chunksize=4)
    encode("flyby", WIDE, drawn + drawn[-1:] * hold, x, 21)
    still("flyby", drawn[70], WIDE)
    strip(x, (1920, 330)).save(IMG / "flyby-sound.webp", quality=82, method=6)


def window(name: str, key: str, poster: int, pool: Pool) -> None:
    shot = SHOTS[key]
    drawn = pool.map(draw_shot, [(key, i) for i in range(shot.frames)], chunksize=4)
    encode(name, WIDE, drawn, sound_of(key, shot.frames, 0.4), 21)
    still(name, drawn[poster], WIDE, 86)


def stills() -> None:
    for name, (film, take, frame, lift) in STILLS.items():
        im = Image.open(films.projects()[film] / cut.FILMS[film].frame.format(take=take, frame=frame)).convert("RGB")
        still(name, small(im.point(lambda v, k=lift: min(round(v * k), 255)), WIDE), WIDE, 82)
    shot = SHOTS["statue"]
    still("sources", small(picture.sources(shot, README_FRAME), WIDE), WIDE, 84)
    im = statue(LINK_FRAME).convert("RGBA")
    w, h = cut.SIZE
    wide = round(h * 1200 / 630)
    x = (w - wide) // 2 + 120
    fade = np.linspace(0, 1, h)[:, None].clip(0.45, 1) - 0.45
    im = Image.fromarray((np.asarray(im.convert("RGB"), np.float32) * (1 - 1.5 * fade)[..., None]).clip(0, 255).astype(np.uint8)).convert("RGBA")
    picture.text(im, (x / picture.K + 60, h / picture.K - 124), "SoundStage", 76, weight=650)
    picture.text(im, (x / picture.K + 62, h / picture.K - 62), "The scene already knows how it sounds.", 40)
    im.convert("RGB").crop((x, 0, x + wide, h)).resize((1200, 630), Image.LANCZOS).save(IMG / "og.jpg", quality=88, optimize=True)


def trailer() -> None:
    out = VIDEO / "trailer.mp4"
    VIDEO.mkdir(parents=True, exist_ok=True)
    common = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(films.OUT / "trailer.mp4"), "-vf", "scale=1920:804:flags=lanczos", "-c:v", "libx264", "-preset", "slower",
              "-b:v", "3400k", "-maxrate", "7M", "-bufsize", "14M", "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]
    with tempfile.TemporaryDirectory() as tmp:
        log = f"stats={tmp}/two:aq-mode=3"
        subprocess.run([*common, "-x264-params", f"pass=1:{log}", "-an", "-f", "null", "-"], check=True)
        subprocess.run([*common, "-x264-params", f"pass=2:{log}", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-map_metadata", "-1", "-fflags", "+bitexact", str(out)], check=True)
    print(f"trailer      1920x804 {out.stat().st_size / 2 ** 20:5.1f} MB", flush=True)


def card(name: str, pool: Pool) -> None:
    part = assemble.Part(CARDS[name], None)
    problems = part.problems()
    if problems:
        sys.exit(f"{name}: " + "; ".join(problems))
    body, _ = part.sound(cut.RATE)
    files = part.numbered()
    encode(name, CARD_SIZE, pool.imap(draw_card, [(files[n], n) for n in range(part.first, part.last + 1)], chunksize=8), body, 25)


def main() -> None:
    own: dict[str, Callable] = {
        "hero": hero, "flyby": flyby, "trailer": lambda pool: trailer(), "stills": lambda pool: stills(),
        "speaker": lambda pool: window("speaker", "speaker", 120, pool),
        "script": lambda pool: window("script", "SWAMP-06", 160, pool),
    }
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--only", default="", help=f"comma-separated clips (default: all): {', '.join([*own, *CARDS])}")
    p.add_argument("--jobs", type=int, default=16)
    a = p.parse_args()
    with Pool(a.jobs) as pool:
        for name in a.only.split(",") if a.only else [*own, *CARDS]:
            own[name](pool) if name in own else card(name, pool)


if __name__ == "__main__":
    main()
