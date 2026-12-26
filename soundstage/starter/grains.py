"""Sounds that consist of many small ones: gravel underfoot, water, rain, fire.

Each grain is short and simple: a pebble that rings, a bubble that oscillates, a crackle. How many there
are, how large and when, makes the sound. Model: research/models/starter-sounds.md.
"""

from __future__ import annotations

import numpy as np

from soundstage.starter import basics
from soundstage.starter.basics import RATE

WATER_RHO = 998.0
WATER_C = 1497.0
PRESSURE = 101325.0
GAMMA = 1.4


def bubble_hz(radius_m: np.ndarray) -> np.ndarray:
    """The frequency of an air bubble in water (Minnaert 1933): about 3 m/s over its radius."""
    return np.sqrt(3 * GAMMA * PRESSURE / WATER_RHO) / (2 * np.pi * radius_m)


def bubble_decay(hz: np.ndarray) -> np.ndarray:
    """How fast a bubble dies away (1/s), by the sound it radiates and the heat it loses."""
    radiated = np.sqrt(3 * GAMMA * PRESSURE / (WATER_RHO * WATER_C**2))
    conducted = 4.7e-4 * np.sqrt(hz)
    return np.pi * hz * (radiated + conducted)


def bubbles(out: np.ndarray, at: np.ndarray, radius_m: np.ndarray, level: np.ndarray, rise: np.ndarray, wrap: bool) -> None:
    """Add bubbles that start at the samples ``at``. ``rise``: how fast the pitch goes up, relative to the
    decay, as a bubble nears the surface."""
    for k, hz, a, r in zip(at, bubble_hz(radius_m), level, rise):
        decay = bubble_decay(hz)
        t = basics.times(min(1 + int(9 * RATE / decay), len(out)))
        x = a * np.sin(2 * np.pi * hz * (t + r * decay * t**2 / 2)) * np.exp(-decay * t)
        x[hz * (1 + r * decay * t) > 0.45 * RATE] = 0
        basics.place(out, x, int(k), wrap)


def radii(rng: np.random.Generator, n: int, low_m: float, high_m: float, power: float) -> np.ndarray:
    """Radii whose number falls with ``radius ** -power``."""
    p = 1 - power
    return (low_m**p + rng.uniform(size=n) * (high_m**p - low_m**p)) ** (1 / p)


def footsteps_gravel(take: int, rng: np.random.Generator) -> np.ndarray:
    """A step on gravel: stones that knock and rub under the heel, less while the foot rolls, then under the
    ball of the foot (Cook 1997, 2002)."""
    n = basics.samples(0.55)
    t, sole = basics.times(n), rng.uniform(0.17, 0.22)
    pressed = (np.clip(t / 0.008, 0, 1) * np.exp(-t / 0.045)
               + 0.75 * np.exp(-((t - sole) / 0.045) ** 2) + 0.18 * np.exp(-((t - 0.36) / 0.05) ** 2))
    out = np.zeros(n)
    stones = ((420, 1900.0, 700.0, 500.0, 1.0), (900, 4300.0, 1300.0, 900.0, 0.6), (1300, 8500.0, 2500.0, 2000.0, 0.28))
    chance = pressed / pressed.sum()
    for number, hz, spread, width, level in stones:
        at = rng.choice(n, rng.poisson(number), p=chance)
        strength = level * rng.pareto(2.2, len(at)).clip(0, 12) * np.sqrt(pressed[at])
        for k, f, a in zip(at, np.clip(rng.normal(hz, spread, len(at)), 500, 16000), strength):
            basics.place(out, basics.partials(basics.samples(0.006), f, np.pi * width, a, rng.uniform(0, 6.28)), int(k))
    out /= np.abs(out).max()
    ground = basics.partials(n, np.array([85.0, 140.0]), np.array([45.0, 60.0]), np.array([1.0, 0.6]))
    return out + 0.2 * basics.convolve(ground, basics.push(0.012))


def splash(take: int, rng: np.random.Generator) -> np.ndarray:
    """Something the size of a stone falls into water: the slap, the hole that closes over it, and the drops
    and bubbles that follow."""
    n = basics.samples(1.4)
    t, out = basics.times(n), np.zeros(n)
    slap = basics.noise(n, rng, basics.slope(basics.band(250, 2200, 1), -3, 2200)) * np.exp(-t / 0.014)
    closing = rng.uniform(0.09, 0.14)
    bubbles(out, basics.samples(1) * np.array([closing, closing + 0.045, closing + 0.11]),
            np.array([0.017, 0.011, 0.0075]) * rng.uniform(0.9, 1.1, 3), np.array([0.42, 0.32, 0.28]), np.full(3, 0.12), False)
    many = rng.poisson(420)
    at = basics.samples(1) * (closing * rng.uniform(0.1, 1.2, many) + rng.exponential(0.22, many))
    size = radii(rng, many, 0.0006, 0.007, 1.9)
    bubbles(out, at, size, 0.10 * (size / 0.003) ** 0.8 * rng.pareto(2.5, many).clip(0, 6) * np.exp(-at / RATE / 0.5),
            rng.uniform(0, 0.25, many), False)
    spray = basics.noise(n, rng, basics.band(1500, 9000, 1)) * np.interp(t, [0, 0.03, 0.12, 0.5, 1.2], [0, 0.5, 1, 0.25, 0])
    return out + 0.42 * slap + 0.055 * spray


def stream(take: int, rng: np.random.Generator) -> np.ndarray:
    """A brook: bubbles of all sizes that the water draws in where it falls over stones."""
    n = basics.samples(8.0)
    out = np.zeros(n)
    for _ in range(7):  # spots along the brook, each with its own sizes and its own rhythm
        number = rng.poisson(8.0 * rng.uniform(90, 220))
        busy = np.exp(0.7 * basics.wander(n, rng, 3.0))
        at = rng.choice(n, number, p=busy / busy.sum())
        size = radii(rng, number, 0.0007, rng.uniform(0.004, 0.011), rng.uniform(1.6, 2.6))
        level = (size / 0.003) ** 0.7 * rng.pareto(3.0, number).clip(0, 5) * rng.uniform(0.5, 1.0)
        bubbles(out, at, size, level, rng.choice([0.0, 0.08, 0.2], number), True)
    out /= np.sqrt(np.mean(out**2))
    return out + 0.22 * basics.noise(n, rng, basics.slope(basics.band(200, 1200, 1), -3, 1200))


def rain(take: int, rng: np.random.Generator) -> np.ndarray:
    """Steady rain on leaves, stone and puddles, in stereo: near drops one by one over those far away, which
    are too many to tell apart."""
    n = basics.samples(10.0)
    far = basics.slope(basics.band(350, 3500, 1), -3, 6000)
    out = np.stack([basics.noise(n, rng, far), basics.noise(n, rng, far)], axis=1)
    out *= 10 ** (1.0 * np.stack([basics.wander(n, rng, 0.8), basics.wander(n, rng, 0.8)], axis=1) / 20)
    drops = rng.poisson(10 * 260)
    level = 0.9 * rng.pareto(2.0, drops).clip(0, 9)
    side = rng.uniform(0, np.pi / 2, drops)
    for k, a, s, hz, wet in zip(rng.integers(n, size=drops), level, side, np.exp(rng.normal(np.log(2600), 0.55, drops)),
                                rng.uniform(size=drops) < 0.25):
        drop = np.zeros(basics.samples(0.02))
        if wet:  # into a puddle: a bubble
            bubbles(drop, np.array([0]), np.array([3.26 / np.clip(hz, 1200, 9000)]), np.array([0.8]), np.array([0.1]), False)
        else:
            m = np.arange(len(drop)) / RATE
            drop = basics.partials(len(drop), hz * np.array([1, 1.7, 2.9]), hz * 0.35, np.array([1, 0.7, 0.4]), rng.uniform(0, 6, 3))
            drop *= 1 - np.exp(-m / 0.0001)
        place = (k + np.arange(len(drop))) % n
        out[place] += a * drop[:, None] * np.array([np.cos(s), np.sin(s)])
    return out


def fire(take: int, rng: np.random.Generator) -> np.ndarray:
    """A camp fire: the flames roar low, swelling once or twice a second, the wood crackles, sap hisses."""
    n = basics.samples(8.192)
    # pressure spectrum of turbulent flames: power falls with f^-2.5 above its peak (Clavin & Siggia 1991)
    roar = basics.noise(n, rng, lambda f: (np.maximum(f, 1) / 70) ** 1.0 / (1 + (f / 70) ** 2) ** (2.25 / 2))
    t = basics.times(n)
    whole = 14 / (n / RATE)  # about 1.7 per second: 1.5 / sqrt(D) for a fire of 0.8 m
    puff = 3.0 * np.sin(2 * np.pi * whole * t + 0.8 * basics.wander(n, rng, 0.6)) + 2.0 * basics.wander(n, rng, 2.0)
    out = roar * 10 ** (puff / 20)
    hiss = basics.noise(n, rng, basics.band(2500, 9000, 1)) * 10 ** ((3.5 * basics.wander(n, rng, 4.0) - 22) / 20)
    out += hiss
    busy = np.exp(1.1 * basics.wander(n, rng, 2.0))
    number = rng.poisson(8.192 * 22)
    at = rng.choice(n, number, p=busy / busy.sum())
    for k, a, hz in zip(at, 1.1 * rng.pareto(1.35, number).clip(0, 7), np.exp(rng.normal(np.log(1900), 0.5, number))):
        m = basics.samples(0.03)
        snap = basics.partials(m, hz * np.array([0.45, 1.0, 1.9, 3.1]), hz * np.array([0.25, 0.35, 0.6, 1.0]),
                               rng.normal(0, 1, 4) * np.array([0.7, 1, 0.8, 0.6]))
        basics.place(out, a * basics.convolve(snap, basics.push(0.00025)), int(k), True)
    return out
