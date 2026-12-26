"""Machines that run: an engine, a drone, a transformer with its fan, a siren.

What turns repeats: these loops hold a whole number of turns, and everything in them is periodic, so they
have no seam. Model: research/models/starter-sounds.md.
"""

from __future__ import annotations

import numpy as np

from soundstage.starter import basics
from soundstage.starter.basics import AIR_C, RATE


def pipe(x: np.ndarray, length_m: float, back: float, dull_hz: float) -> np.ndarray:
    """``x``, periodic, through a pipe that is closed by the engine and open at its end: what the open end
    throws back, upside down, comes again after two lengths."""
    f = np.fft.rfftfreq(len(x), 1 / RATE)
    turn = -back * np.exp(-2j * np.pi * f * 2 * length_m / (1.2 * AIR_C)) / (1 + (f / dull_hz) ** 2)  # hot gas
    return np.fft.irfft(np.fft.rfft(x) / (1 - turn), len(x))


def engine(take: int, rng: np.random.Generator) -> np.ndarray:
    """A four-cylinder petrol engine at 2700 rpm with its exhaust: four pulses in two turns, none quite like
    another; the pipe, the silencer, the intake, and the valve gear."""
    turns, seconds = 90, 4.0  # cycles of two turns each
    n = basics.samples(seconds)
    cycle = n / turns
    late, strong = rng.normal(0, 0.006, 4), rng.normal(1, 0.10, 4)
    drift = 0.004 * basics.wander(n, rng, 2.0)
    exhaust, intake, ticks = np.zeros(n), np.zeros(n), np.zeros(n)
    t = basics.times(basics.samples(0.03))
    puff = (1 - np.exp(-t / 0.0009)) * np.exp(-t / 0.0042) - 0.45 * np.exp(-((t - 0.013) / 0.0035) ** 2)
    gulp = np.sin(np.pi * np.clip(t / 0.009, 0, 1)) ** 2
    m = np.arange(basics.samples(0.004))
    for k in range(turns):
        for c in range(4):
            at = (k + (c + late[c]) / 4 + rng.normal(0, 0.0012)) * cycle
            at += drift[int(at) % n] * cycle
            basics.place(exhaust, puff * strong[c] * rng.normal(1, 0.05), round(at) % n, True)
            basics.place(intake, -gulp * strong[c] * rng.normal(1, 0.05), round(at + 0.5 * cycle) % n, True)
            for shift in (0.07, 0.16):
                tick = rng.standard_normal(len(m)) * np.exp(-m / (0.0009 * RATE)) * rng.uniform(0.4, 1.0)
                basics.place(ticks, tick, round(at + shift * cycle) % n, True)
    rush = basics.noise(n, rng, basics.band(150, 1800, 1)) * np.maximum(basics.shaped(exhaust, basics.band(0.1, 400, 1)), 0)
    out = basics.shaped(pipe(exhaust + 0.25 * rush, 3.4, 0.45, 1500), basics.slope(basics.band(75, 420, 1.5), 3, 420))
    out /= np.sqrt(np.mean(out**2))
    breath = basics.shaped(pipe(intake, 0.45, 0.5, 1200), basics.band(60, 700, 1))
    out += 0.35 * breath / np.sqrt(np.mean(breath**2))
    clatter = basics.shaped(ticks, basics.band(900, 2800, 1.5))
    out += 0.11 * clatter / np.sqrt(np.mean(clatter**2))
    return out


def drone(take: int, rng: np.random.Generator) -> np.ndarray:
    """A small quadcopter that hovers: four rotors, each at a speed of its own (about 180 blades a second),
    their motors' whine, and the air they stir."""
    n = basics.samples(8.0)
    turn, out, stirred = 2 * np.pi * np.arange(n) / n, np.zeros(n), np.zeros(n)
    for whole in (1376, 1420, 1472, 1512):  # blades in the whole loop, even: two on every rotor
        angle = whole * turn + 1.1 * basics.wander(n, rng, 2.5)
        harmonics = np.arange(1, 36)
        level = harmonics**-0.75 * 10 ** (rng.normal(0, 3.5, len(harmonics)) / 20) * np.exp(-harmonics / 16)
        phase = rng.uniform(0, 2 * np.pi, len(harmonics))
        for h, a, p in zip(harmonics, level, phase):
            out += a * np.sin(h * angle + p)
        for h, a in ((0.5, 0.16), (1.5, 0.12), (2.5, 0.08),  # two blades that are not quite alike
                     (21, 0.12), (28, 0.06)):  # the motor's magnets passing its coils, 42 and 56 times a turn
            out += a * np.sin(h * angle + rng.uniform(0, 2 * np.pi))
        stirred += 1 + 0.6 * np.sin(angle + phase[0])
    air = basics.noise(n, rng, basics.slope(basics.band(500, 5000, 1), -3, 5000))
    out /= np.sqrt(np.mean(out**2))
    return out + 0.33 * air * stirred / 4


def hum(take: int, rng: np.random.Generator) -> np.ndarray:
    """A transformer in its cabinet with a small fan: twice the mains frequency and its multiples, and air."""
    n = basics.samples(6.0)
    t = basics.times(n)
    levels = {100: 0, 200: -6, 300: -9, 400: -15, 500: -17, 600: -16, 700: -24, 800: -25, 1000: -30, 1200: -33}
    out = sum(10 ** (db / 20) * np.sin(2 * np.pi * hz * t + rng.uniform(0, 6.28)) for hz, db in levels.items())
    out *= 10 ** (0.5 * basics.wander(n, rng, 0.8) / 20)
    fan = basics.noise(n, rng, basics.slope(basics.band(120, 900, 1), -3, 900))
    blades = 0.10 * np.sin(2 * np.pi * 238 * t + 0.5 * basics.wander(n, rng, 0.7))
    return out + 0.16 * fan + blades


def siren(take: int, rng: np.random.Generator) -> np.ndarray:
    """A two-tone horn as on European fire engines: a fourth, 435 and 580 Hz, two notes of 0.75 s."""
    n, note = basics.samples(3.0), basics.samples(0.75)
    out = np.zeros(n)
    t = basics.times(note + basics.samples(0.06))
    for k, hz in enumerate((435.0, 580.0, 435.0, 580.0)):
        blown = np.clip(t / 0.03, 0, 1) * np.clip((t[-1] - t) / 0.05, 0, 1)
        turns = hz * (t - 0.004 * np.exp(-t / 0.02))  # the note comes in from below
        x = sum(np.sin(2 * np.pi * h * turns + 0.4 * h) * h**-0.6 / (1 + (h * hz / 3200) ** 2) for h in range(1, 24))
        basics.place(out, blown * x, k * note, True)
    return out
