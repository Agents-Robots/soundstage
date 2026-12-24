"""The films behind the trailer: where their frames and bakes are, and what a bake says about a frame:
every source's place in the picture, its distance and level, and for the race when each sound that
arrives was made and how much its pitch is shifted."""

from __future__ import annotations

import json
import sys
import tomllib
from functools import lru_cache
from pathlib import Path

import cut
import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[1] / "out" / "trailer"
C = cut.SPEED_OF_SOUND


@lru_cache
def projects() -> dict[str, Path]:
    local = HERE / "sources.local.toml"
    if not local.exists():
        sys.exit(f"{local} is missing: name the films' project folders there ([projects] race = ..., metropolis = ...)")
    return {k: Path(v) for k, v in tomllib.loads(local.read_text())["projects"].items()}


def folder(shot: cut.Shot) -> Path:
    """The shot's own scene file if ``sound.py`` made one, else the film's bake."""
    own = OUT / "bakes" / shot.key
    return own if (own / "scene.json").exists() else projects()[shot.film] / shot.bake


def picture(shot: cut.Shot, frame: int) -> Image.Image:
    name = cut.FILMS[shot.film].frame.format(take=shot.key, frame=frame)
    im = Image.open(projects()[shot.film] / name).convert("RGB")
    return im if im.size == cut.SIZE else im.resize(cut.SIZE, Image.LANCZOS)


class Bake:
    """A shot's scene file, read for drawing."""

    def __init__(self, path: Path):
        man = json.loads((path / "scene.json").read_text())
        z = np.load(path / "scene.npz")
        self.fps = man["time"]["fps"] / man["time"]["fps_base"]
        self.frames, self.matrix, self.window, self.pos = (z[k] for k in ("frames", "listener_matrix", "listener_frame", "src_pos"))
        self.vis = (z["vis_frames"], z["src_visibility"]) if "src_visibility" in z else None
        src = [s for s in man["sources"] if s["track"] is not None]
        self.ids = [s["id"] for s in src]
        self.track, self.gain, self.ref, self.rolloff = (np.array([s[k] for s in src]) for k in ("track", "gain_db", "ref_distance", "rolloff"))
        self.group = np.array([s["group"] for s in src])

    def index(self, frame: float) -> int:
        return int(np.argmin(np.abs(self.frames - frame)))

    def project(self, points: np.ndarray, frame: float) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """u, v (0..1 in the picture, v down), distance and whether in front of the camera, for world points."""
        i = self.index(frame)
        inv = np.linalg.inv(self.matrix[i])
        q = points @ inv[:3, :3].T + inv[:3, 3]
        left, right = self.window[i]
        front = -q[..., 2] > 0.5
        depth = np.where(front, -q[..., 2], 1.0)
        u = (q[..., 0] / depth - left) / (right - left)
        v = 0.5 - q[..., 1] / depth / (right - left) * cut.SIZE[0] / cut.SIZE[1]
        return u, v, np.linalg.norm(q, axis=-1), front

    def sources(self, frame: float) -> dict[str, np.ndarray]:
        """Every source at a frame: u, v, distance, front, visibility and level (gain, distance, occlusion; dB)."""
        u, v, d, front = self.project(self.pos[self.index(frame)][self.track], frame)
        vis = np.ones(len(d))
        if self.vis is not None:
            t, x = self.vis
            j = min(max(np.searchsorted(t, frame), 1), len(t) - 1)
            w = min(max((frame - t[j - 1]) / (t[j] - t[j - 1]), 0.0), 1.0)
            vis = ((1 - w) * x[j - 1] + w * x[j])[self.track].mean(axis=1)
        level = self.gain - 20 * self.rolloff * np.log10(np.maximum(d, self.ref) / self.ref) + 20 * np.log10(0.08 + 0.92 * vis)
        return {"u": u, "v": v, "d": d, "front": front, "vis": vis, "level": level}


class Racers:
    """The six racers of a race shot: path, and per frame the sound that arrives."""

    def __init__(self, bake: Bake):
        self.bake = bake
        self.path = {i[-1]: bake.pos[:, bake.track[n]] for n, i in enumerate(bake.ids) if i.startswith("jet:roar:")}
        self.t = bake.frames / bake.fps
        self.ear = bake.matrix[:, :3, 3]

    def emitted(self, ship: str, frame: float) -> float:
        """The frame at which the sound heard at ``frame`` was made."""
        i = self.bake.index(frame)
        gap = np.linalg.norm(self.path[ship][:i + 1] - self.ear[i], axis=1) - C * (self.t[i] - self.t[:i + 1])
        a = np.flatnonzero(gap <= 0)[-1]
        if a == i:
            return float(self.bake.frames[i])
        w = -gap[a] / (gap[a + 1] - gap[a])
        return float((1 - w) * self.bake.frames[a] + w * self.bake.frames[a + 1])

    def rate(self, ship: str, frame: float, half: float = 0.5) -> float:
        """Playback rate heard: how fast the emission time runs (2 is an octave up)."""
        return (self.emitted(ship, frame + half) - self.emitted(ship, frame - half)) / (2 * half)
