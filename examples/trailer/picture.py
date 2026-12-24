"""The trailer's pictures: the films' frames with what their bakes know drawn over them.

- ``wave``: the opening. Every source lights up when its sound has travelled to the camera, the moment
  it is heard (``sound.wave_scene``);
- ``sources``: every source at its place, size and brightness by its level at the camera;
- ``flyby``: the sound on its way. Each faint shell is a sphere that one racer's sound has filled since it
  was made, seen from the camera; it leaves the picture as it arrives. The gauge shows the pitch that
  arrives, from the same paths;
- ``speaker``: Blender's window while a racer gets a Speaker object (``speaker.py``), with the mouse pointer;
- ``how``: Blender's window (``window.py``), the two commands, and the shot that comes out;
- ``plain`` and ``end``: the film as it is, and the end card.

Lengths are for a picture 1920 wide and scaled by ``K``.
"""

from __future__ import annotations

import json
import math
import os
import shutil
from functools import lru_cache
from pathlib import Path

import cut
import films
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = cut.SIZE
K = W / 1920
INK, MUTED, AMBER, NIGHT = (243, 240, 234), (200, 205, 214), (255, 205, 120), (11, 14, 19)
ACCENT = (255, 178, 60)
COOL, WARM = (150, 205, 255), (255, 178, 60)
"""Vehicles, and everything else in the city."""
SHELL = (205, 222, 255)
LEVEL_DB = (-46.0, -6.0)
"""Levels drawn as the smallest and the largest dot."""

CAPTIONS = (
    ("wave", 24, "wave", 96, "Every light that comes on is a sound.", None),
    ("wave", 104, "wave", 190, "They arrive at the speed of sound.", None),
    ("statue", 6, "statue", 170, "2,200 sources. Each one placed where it is.", "Level, delay, Doppler and direction come from the Blender scene."),
    ("party", 8, "party", 150, "The music is an object in the scene.", "It swells because the camera flies past it."),
    ("COAST2-03", 4, "COAST2-03", 126, "Racers at 170 m/s. Half the speed of sound.", None),
    ("GORGE-04", 3, "GORGE-04", 64, "Each ring is sound on its way to you.", None),
    ("SWAMP-03", 3, "SWAMP-03", 107, "An octave up as they come. A fifth down as they go.", "Doppler from the racers' real motion."),
    ("speaker", 6, "speaker", 162, "Put a speaker on it.", "Blender's own Speaker object, parented to the racer."),
    ("SWAMP-06", 4, "SWAMP-06", 84, "Or tag objects with a script.", None),
    ("SWAMP-06", 90, "SWAMP-06", 164, "Bake. Render.", None),
    ("SWAMP-06", 212, "SWAMP-06", 284, "Your scene, heard from its camera.", None),
    ("BAY-08", 4, "SADDLE-06", 64, "Every cut is heard from the new camera.", None),
)
"""First and last frame (shot, frame inside it), the line and a smaller one under it."""
LABELS = {
    "statue": (("music:st_guardian_party", "Party", 120, -120), ("holo:hs_bar2", "Holo sign", -70, -110)),
    "party": (("music:st_king_party", "Party", 90, -130),),
}
"""Sources named in the picture: id, name, where the name stands from the source."""

WIPE = (163, 185)
"""``how``: the grey viewport becomes the film between these frames of the shot, and fills the picture ..."""
ZOOM = (172, 206)
"""... between these."""
TERMINAL = 88
"""``how``: the two commands come up at this frame."""


def ease(x: float) -> float:
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


@lru_cache
def font(size: float, weight: int = 400, mono: bool = False) -> ImageFont.FreeTypeFont:
    """Blender's own interface fonts."""
    root = Path(os.path.realpath(shutil.which("blender"))).parent
    name = "DejaVuSansMono.woff2" if mono else "Inter.woff2"
    f = ImageFont.truetype(str(next(root.glob(f"*/datafiles/fonts/{name}"))), round(size * K))
    if not mono:
        f.set_variation_by_axes([32, weight])
    return f


def text(im: Image.Image, xy, s: str, size: float, a: float = 1.0, colour=INK, anchor="ls", weight=400, shadow=True, mono=False) -> None:
    """A line of text, on a soft shadow where it stands on a picture. ``im`` is RGBA; ``xy`` in lengths."""
    if a <= 0.004:
        return
    f = font(size, weight, mono)
    x, y = xy[0] * K, xy[1] * K
    box = f.getbbox(s, anchor=anchor)
    pad = round(size * K)
    x0, y0 = int(x + box[0]) - pad, int(y + box[1]) - pad
    layer = Image.new("RGBA", (int(box[2] - box[0]) + 2 * pad, int(box[3] - box[1]) + 2 * pad))
    at = (x - x0, y - y0)
    if shadow:
        ImageDraw.Draw(layer).text(at, s, font=f, fill=(0, 0, 0, int(225 * a)), anchor=anchor)
        layer = layer.filter(ImageFilter.GaussianBlur(size * K * 0.2))
    top = Image.new("RGBA", layer.size)
    ImageDraw.Draw(top).text(at, s, font=f, fill=(*colour, int(255 * a)), anchor=anchor)
    layer.alpha_composite(top)
    im.alpha_composite(layer, (max(x0, 0), max(y0, 0)), (max(-x0, 0), max(-y0, 0)))


class Light:
    """Light added to a picture: dots with a halo."""

    def __init__(self):
        self.dots = np.zeros((H, W, 3), np.float32)

    @staticmethod
    @lru_cache(256)
    def sprite(radius: float) -> np.ndarray:
        n = int(np.ceil(radius * 5))
        y, x = np.mgrid[-n:n + 1, -n:n + 1]
        q = np.hypot(x, y)
        return (0.9 * np.clip(radius - q + 0.5, 0, 1) + 0.55 * np.exp(-((q / (radius * 1.7)) ** 2)) + 0.1 * np.exp(-q / (radius * 1.6))).astype(np.float32)

    def dot(self, x: float, y: float, radius: float, colour, strength: float) -> None:
        s = self.sprite(max(1.0, round(radius * 2) / 2))
        n, xi, yi = s.shape[0] // 2, round(x), round(y)
        x0, x1, y0, y1 = max(0, xi - n), min(W, xi + n + 1), max(0, yi - n), min(H, yi + n + 1)
        if x0 < x1 and y0 < y1:
            self.dots[y0:y1, x0:x1] += s[y0 - yi + n:y1 - yi + n, x0 - xi + n:x1 - xi + n, None] * strength * np.asarray(colour, np.float32)

    def onto(self, base: np.ndarray) -> np.ndarray:
        return 255 * (1 - np.exp(-(base + self.dots * 1.25) / 255 * 1.15)) / (1 - math.exp(-1.15))


def rgba(a: np.ndarray) -> Image.Image:
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).convert("RGBA")


def dimmed(im: Image.Image, amount: float, to: float = 0.42) -> np.ndarray:
    """The picture darkened and cooled, so that the sources stand out."""
    a = np.asarray(im, np.float32)
    grey = a @ np.array([0.3, 0.59, 0.11], np.float32)
    return a * (1 - amount) + (a * 0.62 + np.stack([grey * 0.8, grey * 0.92, grey * 1.12], -1) * 0.38) * to * amount


@lru_cache(2)
def bake(key: str) -> films.Bake:
    return films.Bake(films.folder(next(s for s in cut.SHOTS if s.key == key)))


@lru_cache(2)
def racers(key: str) -> films.Racers:
    return films.Racers(bake(key))


def later(d: float) -> str:
    return f"{d / films.C * 1000:.0f} ms" if d < films.C else f"{d / films.C:.1f} s"


def shade(im: Image.Image, box, a: float) -> None:
    """Darkens the ground behind small text (``box`` in lengths) as far as it is bright."""
    pad = 48
    x0, y0, x1, y1 = (round(v * K) for v in (box[0] - pad, box[1] - pad, box[2] + pad, box[3] + pad))
    ground = np.asarray(im.crop((x0, y0, x1, y1)).convert("L"), np.float32)
    dark = min(max((np.percentile(ground, 75) - 55) / 60, 0.0), 1.0) * a
    if dark <= 0:
        return
    plate = Image.new("RGBA", (x1 - x0, y1 - y0))
    inner = 0.6 * pad * K
    ImageDraw.Draw(plate).rounded_rectangle([inner, inner, plate.width - inner, plate.height - inner], 14 * K, fill=(8, 10, 15, int(120 * dark)))
    im.alpha_composite(plate.filter(ImageFilter.GaussianBlur(15 * K)), (max(x0, 0), max(y0, 0)), (max(-x0, 0), max(-y0, 0)))


def label(im: Image.Image, u: float, v: float, name: str, sub: str, dx: float, dy: float, a: float) -> None:
    """A source's name on a bent line from its place (u, v in the picture)."""
    x, y, k = u * W, v * H, K
    ex, ey, side = x + dx * k, y + dy * k, 1 if dx > 0 else -1
    x0, y0 = int(min(x - 20 * k, ex - 30 * k)), int(min(y, ey) - 20 * k)
    layer = Image.new("RGBA", (int(abs(dx) * k + 80 * k) * 2, int(abs(dy) * k + 40 * k) * 2))
    d = ImageDraw.Draw(layer)
    q = lambda *p: [(2 * (px - x0), 2 * (py - y0)) for px, py in p]  # noqa: E731  (drawn at twice the size)
    fill = (*AMBER, int(235 * a))
    r = 15 * k
    s = r / math.hypot(ex - x, ey - y)
    d.line(q((x + (ex - x) * s, y + (ey - y) * s), (ex, ey), (ex + side * 26 * k, ey)), fill=fill, width=round(4 * k), joint="curve")
    d.ellipse([c for p in q((x - r, y - r), (x + r, y + r)) for c in p], outline=fill, width=round(4 * k))
    layer = layer.resize((layer.width // 2, layer.height // 2), Image.LANCZOS)
    im.alpha_composite(layer, (max(x0, 0), max(y0, 0)), (max(-x0, 0), max(-y0, 0)))
    tx, anchor = ex / k + side * 36, "ls" if side > 0 else "rs"
    wide = max(font(27, 600).getlength(name), font(22).getlength(sub)) / k
    shade(im, (tx - (0 if side > 0 else wide), ey / k - 32, tx + (wide if side > 0 else 0), ey / k + 36), a)
    text(im, (tx, ey / k - 3), name, 27, a, anchor=anchor, weight=600)
    text(im, (tx, ey / k + 27), sub, 22, a, AMBER, anchor=anchor)


def lit(base: np.ndarray, key: str, frame: float, amount: float, reach: np.ndarray | None = None) -> tuple[Image.Image, dict]:
    """The sources over the picture. ``reach``: how far (m) each source's sound has come past the camera;
    those it has not reached yet stay dark, those it just reached flash."""
    b = bake(key)
    s = b.sources(frame)
    on, flash = np.ones(len(s["d"])), np.zeros(len(s["d"]))
    if reach is not None:
        on, flash = np.clip(reach / 25, 0, 1), np.exp(-((reach - 25) / 45) ** 2)
    n = np.clip((s["level"] - LEVEL_DB[0]) / (LEVEL_DB[1] - LEVEL_DB[0]), 0, 1)
    seen = s["front"] & (s["u"] > -0.03) & (s["u"] < 1.03) & (s["v"] > -0.05) & (s["v"] < 1.05) & (on > 0)
    light = Light()
    for i in np.flatnonzero(seen):
        radius = (1.1 + 8.5 * n[i] ** 1.6) * K * (1 + 0.9 * flash[i])
        strength = (0.2 + 0.8 * n[i]) * (0.35 + 0.65 * s["vis"][i]) * on[i] * (1 + 1.2 * flash[i]) * amount
        light.dot(s["u"][i] * W, s["v"][i] * H, radius, COOL if b.group[i] == "cars" else WARM, strength)
    return rgba(light.onto(base)), s


def arriving(shot: cut.Shot, i: int) -> tuple[Image.Image, float, np.ndarray]:
    """The opening's picture without its counters, how far (m) the sound has come, and how far each
    source's has come past the camera."""
    f, b = shot.first + i, bake(shot.key)
    base = dimmed(films.picture(shot, f), 1.0) * ease((i + 1) / 14)
    t0 = cut.WAVE_FRAME
    start = b.pos[b.index(t0)][b.track]
    gone = films.C * max(f - t0, 0) / b.fps
    reach = gone - np.linalg.norm(start - b.matrix[b.index(f), :3, 3], axis=1)
    im, _ = lit(base, shot.key, f, 1.0, reach if f > t0 else np.full(len(start), -1.0))
    return im, gone, reach


def wave(shot: cut.Shot, i: int) -> Image.Image:
    im, gone, reach = arriving(shot, i)
    a = ease((i - 24) / 16)
    for x, s in ((70, "343 m/s"), (212, f"{gone:,.0f} m"), (352, f"{int((reach > 0).sum()):,} sources have reached you")):
        text(im, (x + 2, H / K - 50), s, 27, a, AMBER)
    return im


def sources(shot: cut.Shot, i: int) -> Image.Image:
    f = shot.first + i
    left = shot.frames - i
    amount = ease(left / 34 - 0.15) if shot.key == "statue" else 0.45 * ease((left - 8) / 40)
    im, s = lit(dimmed(films.picture(shot, f), amount), shot.key, f, max(amount, 1e-3))
    for sid, name, dx, dy in LABELS[shot.key]:
        n = bake(shot.key).ids.index(sid)
        a = ease((i - (22 if shot.key == "statue" else 6)) / 12) * ease((left - (18 if shot.key == "statue" else 2)) / 12)
        a *= ease(min(s["u"][n], 1 - s["u"][n], s["v"][n], 1 - s["v"][n]) / 0.06)
        if s["front"][n] and a > 0:
            label(im, s["u"][n], s["v"][n], name, f"{s['d'][n]:.0f} m, heard {later(s['d'][n])} later", dx, dy, a)
    return im


SHELL_EVERY = 6
"""Frames between two shells."""


def shells(r: films.Racers, frame: float, ship: str) -> np.ndarray:
    """A racer's sound on its way to the camera: spheres around the places where it was made, bright at the
    outline and fading inwards, fainter as they near the camera. Brightness from 0, (H, W)."""
    b, w, h = r.bake, W // 2, H // 2
    i = b.index(frame)
    ear, axes, (left, right) = b.matrix[i][:3, 3], b.matrix[i][:3, :3], b.window[i]
    x = left + (np.arange(w) + 0.5) / w * (right - left)
    y = ((0.5 - (np.arange(h) + 0.5) / h) * (right - left) * H / W)[:, None]
    k = 1 / np.sqrt(x * x + y * y + 1)
    out = np.zeros((h, w), np.float32)
    for te in np.arange(math.floor(frame / SHELL_EVERY) * SHELL_EVERY, frame - 90, -SHELL_EVERY):
        way = r.path[ship][b.index(te)] - ear
        d, radius = np.linalg.norm(way), films.C * (frame - te) / b.fps
        if radius >= d or radius < 3:  # it has arrived, or is still inside the racer
            continue
        n, q = axes.T @ (way / d), radius / d
        c = np.clip((x * n[0] + y * n[1] - n[2]) * k, -1, 1)
        inside = 1 - np.where(c > 0, np.sqrt(1 - c * c) / q, 9)  # 0 at the outline, 1 in the middle
        edge = np.where(inside > 0, np.exp(-np.maximum(inside, 0) / 0.1) * np.clip(inside * q * w / 3, 0, 1), 0)
        out += (min(1.0, 160 / d) * min(1.0, radius / 14) * (1 - q ** 1.5) ** 1.2 * edge).astype(np.float32)
    return np.asarray(Image.fromarray(out).resize((W, H), Image.BICUBIC))


def gauge(im: Image.Image, r: films.Racers, frame: int, lead: str, a: float) -> None:
    """The pitch that arrives from each racer, on an octave scale, with the last half second as a trail;
    ``lead`` stands out."""
    x0, x1, y0, y1 = (v * K for v in (1590, 1850, 170, 600))
    height = lambda q: y1 - (math.log2(q) + 0.75) / 1.85 * (y1 - y0)  # noqa: E731
    layer = Image.new("RGBA", im.size)
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle([x0 - 190 * K, y0 - 66 * K, x1 + 22 * K, y1 + 22 * K], 14 * K, fill=(8, 10, 15, int(130 * a)))
    for q in (2, 1, 2 / 3):
        d.line([(x0, height(q)), (x1, height(q))], fill=(*INK, int((130 if q == 1 else 80) * a)), width=round((2 if q == 1 else 1) * K))
    for n, ship in enumerate(r.path):
        colour, strength = (AMBER, 1.0) if ship == lead else (SHELL, 0.6)
        x = x0 + (28 + n * 41) * K
        rates = [(g, r.rate(ship, g)) for g in range(frame - 14, frame + 1)]
        for (g, p), (_, q) in zip(rates, rates[1:]):
            d.line([(x, height(p)), (x, height(q))], fill=(*colour, int(120 * a * strength * (1 - (frame - g) / 15))), width=round(9 * K))
        y, dot = height(rates[-1][1]), 10 * K
        d.ellipse([x - dot, y - dot, x + dot, y + dot], fill=(*colour, int(255 * a * strength)))
    im.alpha_composite(layer)
    text(im, (x0 / K - 170, y0 / K - 26), "Pitch of the six racers", 24, a, shadow=False, weight=600)
    for q, s in ((2, "octave up"), (1, "as recorded"), (2 / 3, "fifth down")):
        text(im, (x0 / K - 16, height(q) / K + 8), s, 22, a, MUTED, anchor="rs", shadow=False)


LIFT = {"COAST2-03": 1.35, "SWAMP-03": 1.35, "SWAMP-06": 1.6}
"""Brightness of the night shots."""


def flyby(shot: cut.Shot, i: int) -> Image.Image:
    f, r = shot.first + i, racers(shot.key)
    base = np.asarray(films.picture(shot, f), np.float32) * LIFT.get(shot.key, 1.0) * 0.86
    glow = shells(r, f, shot.carrier or list(r.path)[-1])[..., None]  # the last to come
    im = rgba(Light().onto(base * (1 + 0.25 * glow) + 12 * glow * np.array(SHELL, np.float32) / 255))
    s = {}
    for ship, path in r.path.items():
        u, v, d, front = (q[0] for q in r.bake.project(path[r.bake.index(f)][None], f))
        if front and 0.02 < u < (0.72 if shot.key == "SWAMP-03" else 0.98) and 0.05 < v < 0.9:
            s[ship] = (float(d), float(u), float(v))
    if shot.key == "SWAMP-03":
        gauge(im, r, f, shot.carrier, ease((i + 2) / 8))
    if s:
        ship = shot.carrier if shot.carrier in s else min(s, key=lambda q: s[q][0])
        d, u, v = s[ship]
        label(im, u, v, f"{d:.0f} m", f"pitch ×{r.rate(ship, f):.2f}", 80 if u < 0.5 else -80, -90 if v > 0.25 else 90, 1.0)
    return im


ARROW = ((0, 0), (0, 17.5), (4.1, 13.7), (6.9, 20.2), (9.9, 18.9), (7.1, 12.6), (12.6, 12.2))
"""A mouse pointer, its tip at 0."""


@lru_cache(1)
def speaker_info() -> dict[str, dict]:
    return json.loads((films.OUT / "speaker" / "info.json").read_text())


SPEAKER_NAMED = 50
"""``speaker``: the new object is there, and named in the picture, from this frame of the shot."""


def speaker(shot: cut.Shot, i: int) -> Image.Image:
    im = Image.open(films.OUT / "speaker" / f"{i:06d}.png").convert("RGBA")
    info = speaker_info()[str(i)]
    if i > SPEAKER_NAMED:
        a = ease((i - SPEAKER_NAMED) / 8)
        label(im, info["speaker"][0] / W, info["speaker"][1] / H, "Speaker", "pod_roar_b.wav" if i > cut.PICK else "no sound yet", -90, -60, a)
    x, y = info["pointer"]
    size, k = round(30 * K), 4 * 1.25 * K  # drawn at four times the size
    layer = Image.new("RGBA", (4 * size, 4 * size))
    points = [(k * px + 4 * K * 3, k * py + 4 * K * 3) for px, py in ARROW]
    ImageDraw.Draw(layer).polygon(points, fill=(16, 17, 20, 255), outline=(255, 255, 255, 255), width=round(4 * 1.6 * K))
    im.alpha_composite(layer.resize((size, size), Image.LANCZOS), (round(x - 3 * K), round(y - 3 * K)))
    return im


@lru_cache(1)
def window_info() -> dict[int, dict]:
    return {int(k): v for p in sorted((films.OUT / "window").glob("info_*.json")) for k, v in json.loads(p.read_text()).items()}


SESSION = (
    (0, 16, "$ soundstage bake race.blend --run sounds.py --out race"),
    (20, 0, "{bake}"),
    (32, 14, "$ soundstage render race/scene.json -o mix.wav --normalize -20"),
    (50, 0, "{render}"),
)
"""``how``: frames after ``TERMINAL``, frames the line takes to type (0: all at once), the line."""


@lru_cache(1)
def answers() -> dict[str, str]:
    """What the two commands answered when they were run on this shot with the script in the window
    (``window/session.json``, README.md)."""
    return json.loads((films.OUT / "window" / "session.json").read_text())


def terminal(im: Image.Image, i: int) -> None:
    """The two commands, in a pane over the empty half of the text editor."""
    a = ease((i - TERMINAL + 4) / 8)
    if a <= 0:
        return
    x0, y0, x1, y1 = 1079, 372 + 24 * (1 - a), 1914, 716
    layer = Image.new("RGBA", im.size)
    ImageDraw.Draw(layer).rounded_rectangle([v * K for v in (x0, y0, x1, y1)], 8 * K, fill=(12, 14, 19, int(250 * a)), outline=(70, 76, 88, int(255 * a)), width=round(K))
    im.alpha_composite(layer)
    y = y0 + 44
    for at, typing, line in SESSION:
        t = i - TERMINAL - at
        if t < 0:
            break
        command = line.startswith("$")
        for row in line.format(**answers()).split("\n"):
            shown = row[:2 + math.ceil((len(row) - 2) * min(1.0, (t + 1) / typing))] if typing else row
            text(im, (x0 + 24, y), shown, 20 if command else 18, a, INK if command else MUTED, shadow=False, mono=True)
            y += 38 if command else 29
        y += 0 if command else 14


def lifted(shot: cut.Shot, f: int) -> Image.Image:
    return films.picture(shot, f).convert("RGB").point(lambda v: min(v * LIFT[shot.key], 255)).convert("RGBA")


def how(shot: cut.Shot, i: int) -> Image.Image:
    f = shot.first + i
    zoom = ease((i - ZOOM[0]) / (ZOOM[1] - ZOOM[0]))
    if zoom >= 1:
        return lifted(shot, f)
    info = window_info()
    g = min(f, max(info))
    im = Image.open(films.OUT / "window" / f"{g:06d}.png").convert("RGBA")
    terminal(im, i)
    corners = np.array(info[g]["frame"])
    (x0, y0), (x1, y1) = corners.min(axis=0), corners.max(axis=0)
    wipe = ease((i - WIPE[0]) / (WIPE[1] - WIPE[0]))
    if wipe <= 0:
        return im
    # the part of the window that fills the picture: all of it at first, the camera's frame at the end
    size = (x1 - x0) / W
    width = W * size ** zoom
    part = (1 - width / W) / (1 - size)
    left, top = x0 * part, y0 * part
    scale = W / width
    out = im.resize((W, H), Image.LANCZOS, box=(left, top, left + width, top + width * H / W)) if zoom else im
    a, b = round((x0 - left) * scale), round((y0 - top) * scale)
    c, d = round((x1 - left) * scale), round((y1 - top) * scale)
    film = lifted(shot, f).resize((c - a, d - b), Image.LANCZOS)
    edge = round((c - a) * wipe)
    out.paste(film.crop((0, 0, edge, d - b)), (a, b))
    if wipe < 1:
        ImageDraw.Draw(out).rectangle([a + edge - round(1.5 * K), b, a + edge + round(1.5 * K), d], fill=(*ACCENT, 255))
    return out


def plain(shot: cut.Shot, i: int) -> Image.Image:
    return films.picture(shot, shot.first + i).convert("RGBA")


def end(shot: cut.Shot, i: int) -> Image.Image:
    last = cut.SHOTS[-2]
    im = Image.blend(plain(last, last.frames - 1), Image.new("RGBA", (W, H), (*NIGHT, 255)), 0.78 * ease(i / 24))
    a = ease((i - 14) / 16)
    text(im, (960, 380), "SoundStage", 156, a, anchor="ms", weight=650, shadow=False)
    text(im, (960, 452), "Spatial sound for Blender animations", 40, a, MUTED, anchor="ms", shadow=False)
    a = ease((i - 28) / 14)
    layer = Image.new("RGBA", im.size)
    ImageDraw.Draw(layer).rounded_rectangle([v * K for v in (690, 516, 1230, 588)], 12 * K, fill=(*ACCENT, int(255 * a)))
    im.alpha_composite(layer)
    text(im, (960, 564), "pip install soundstage", 36, a, (18, 22, 29), anchor="ms", shadow=False, mono=True)
    return im


LOOK = {"wave": wave, "sources": sources, "flyby": flyby, "speaker": speaker, "how": how, "plain": plain, "end": end}


def captions(im: Image.Image, n: int, look: str) -> None:
    at = cut.starts()
    for k0, f0, k1, f1, line, small in CAPTIONS:
        a, b = at[k0] + f0, at[k1] + f1
        cut_out = b in at.values() or b - at[k1] >= next(s.frames for s in cut.SHOTS if s.key == k1)
        if a <= n < b:
            alpha = ease((n - a) / 12) * (1.0 if cut_out else ease((b - n) / 10))
            x, y = 70, H / K - 96
            if look == "speaker" or look == "how" and n - at[k0] < ZOOM[1]:
                y = 684 if not small else 660  # under the camera's frame in Blender's window, above the timeline
            if look == "speaker":
                x = 400  # beside the Add menu
            text(im, (x, y), line, 54, alpha, weight=600)
            if small:
                text(im, (x + 2, y + 46), small, 27, alpha, AMBER)


def frame(n: int) -> Image.Image:
    """Trailer frame ``n`` (from 0)."""
    at = cut.starts()
    shot = [s for s in cut.SHOTS if at[s.key] <= n][-1]
    im = LOOK[shot.look](shot, n - at[shot.key])
    captions(im, n, shot.look)
    return im.convert("RGB")
