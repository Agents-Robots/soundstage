"""Sounds of moving air: wind, something swung, a jet, an explosion.

Air that flows past a thin thing sheds eddies at a rate that grows with its speed and falls with the
thing's width (Strouhal); a jet's spectrum follows from its width and speed (Tam et al. 1996); a blast is
one pressure wave (Friedlander 1946). Model: research/models/starter-sounds.md.
"""

from __future__ import annotations

import numpy as np

from soundstage.starter import basics

STROUHAL = 0.2


def eddies(f: np.ndarray, speed: float, width: float) -> np.ndarray:
    """The amplitude spectrum of air flowing past something ``width`` metres wide with ``speed`` m/s: a hump
    at the rate of the eddies, whose power grows with the sixth power of the speed, and the turbulence in
    their wake above it."""
    peak = max(STROUHAL * speed / width, 1.0)
    hump = np.exp(-0.5 * (np.log2(np.maximum(f, 1.0) / peak) / 0.35) ** 2)
    wake = 0.3 * (np.maximum(f, 1.0) / peak) ** 1.0 / (1 + (f / peak) ** 2)
    return speed**3 * (hump / np.sqrt(peak) + wake / np.sqrt(peak))


def wind(take: int, rng: np.random.Generator) -> np.ndarray:
    """Wind around grass, twigs and edges, in stereo, with gusts."""
    step, n = 1024, 1024 * 560  # 11.9 s
    t = np.arange(n // step) * step / basics.RATE
    blow = np.stack([6.5 * np.exp(0.2 * basics.wander(n, rng, 0.35) + 0.07 * basics.wander(n, rng, 2.0)) for _ in range(2)])
    both = np.exp(0.5 * (np.log(blow) + np.log(blow[::-1])))  # one gust for both sides, with details of their own
    blow = 0.7 * both + 0.3 * blow
    widths = np.exp(rng.uniform(np.log(0.0022), np.log(0.02), 9))
    amount = rng.uniform(0.5, 1.0, (2, 9))
    out = []
    for side in range(2):
        def shape(f: np.ndarray, at: float) -> np.ndarray:
            speed = np.interp(at, t, blow[side, ::step], period=n / basics.RATE)
            power = sum((a * eddies(f, speed, w)) ** 2 for a, w in zip(amount[side], widths))
            rumble = 0.10 * speed**2 * (np.maximum(f, 20) / 60) ** (-5 / 6) * (f > 25)
            return np.sqrt(power + rumble**2)
        out.append(basics.flowing(n, rng, shape, step=step))
    return np.stack(out, axis=1)


def whoosh(take: int, rng: np.random.Generator) -> np.ndarray:
    """A stick or a blade swung past: every part of it at its own speed, the tip fastest and loudest."""
    length = rng.uniform(0.30, 0.42)
    n = basics.samples(length + 0.12)
    top, width = rng.uniform(24, 32), 0.014
    along = np.linspace(0.35, 1.0, 8)

    def shape(f: np.ndarray, at: float) -> np.ndarray:
        phase = np.clip((at - 0.03) / length, 0, 1)
        speed = top * np.sin(np.pi * phase**1.25) ** 1.5
        return np.sqrt(sum(eddies(f, speed * r, width) ** 2 for r in along)) if speed > 0.5 else np.zeros_like(f)
    return basics.flowing(n, rng, shape, wrap=False, step=128)


def fine_scale(ratio: np.ndarray) -> np.ndarray:
    """Level in dB of the noise of a jet's fine turbulence over frequency / peak frequency: the similarity
    spectrum G of Tam, Golebiowski and Seiner (1996)."""
    x = np.log10(np.maximum(ratio, 1e-6))
    a, b = x + np.log10(20 / 3), x - 1
    return np.select(
        [ratio < 0.05, ratio < 0.15, ratio < 1, ratio < 10, ratio < 30],
        [9.9 + 14.91126 * x, -3.5 + 11.874876 * a + 2.1202444 * a**2 + 7.5211814 * a**3,
         -1.0550362 * x**2 + 4.9774046 * x**3, -8.1476823 * x**2 - 3.6523177 * x**3,
         -11.8 - 27.2523 * b - 0.8091863 * b**2 - 14.851964 * b**3], 29.77786 - 38.16739 * x)


def jet(take: int, rng: np.random.Generator) -> np.ndarray:
    """The exhaust of a jet or a rocket motor, steady, with the flutter of its large eddies."""
    n = basics.samples(8.0)
    peak = 150.0  # 0.19 x 400 m/s / 0.5 m
    x = basics.noise(n, rng, lambda f: 10 ** (fine_scale(np.maximum(f, 1) / peak) / 20) / np.sqrt(np.maximum(f, 1)) * (f > 15))
    flutter = 1.6 * basics.wander(n, rng, 14.0) + 0.8 * basics.wander(n, rng, 1.0)
    return x * 10 ** (flutter / 20)


def explosion(take: int, rng: np.random.Generator) -> np.ndarray:
    """A blast some way off: the wave, its reflection from the ground, and the rumble that follows as it
    comes back from everything around, high pitches first to go."""
    n = basics.samples(3.5)
    t = basics.times(n)
    push, bend = 0.008 * rng.uniform(0.85, 1.2), 1.4
    wave = np.where(t < 6 * push, (1 - t / push) * np.exp(-bend * t / push), 0.0)
    out = wave.copy()
    basics.place(out, 0.7 * wave, basics.samples(rng.uniform(0.004, 0.007)))
    for at in np.sort(rng.uniform(0.03, 0.5, 9)):  # single reflections
        dull = basics.minimum_phase(basics.band(5, 900 / (1 + 12 * at), 1), 4096)
        basics.place(out, 0.33 * np.exp(-at / 0.22) * rng.uniform(0.4, 1) * basics.convolve(wave, dull)[:basics.samples(0.2)],
                     basics.samples(at))

    def shape(f: np.ndarray, at: float) -> np.ndarray:
        fall = 0.75 / (1 + (f / 140) ** 0.75)  # seconds until e times weaker
        body = (np.maximum(f, 1) / 45) / (1 + (f / 45) ** 2) ** 0.85
        return body * np.exp(-at / fall) * min(at / 0.012, 1.0)
    rumble = basics.flowing(n, rng, shape, wrap=False, step=256)
    rumble *= 10 ** (2.5 * basics.wander(n, rng, 7.0) / 20)
    return basics.shaped(np.concatenate([out + 2.2 * rumble, np.zeros(n)]), basics.band(32, 16000, 2))[:n]
