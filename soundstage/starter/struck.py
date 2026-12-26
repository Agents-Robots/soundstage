"""Things that are struck: plates and bars of wood, metal and glass, a drinking glass, a ball, a bell.

A struck solid rings in its modes. Their frequencies and shapes follow from its size and material (a free
plate, by the method of Rayleigh and Ritz), their decay from the material's internal friction and from
what they radiate, their levels from the point and the hardness of the strike. The takes of a sound are
strikes at other points of the same thing. Model: research/models/starter-sounds.md.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from soundstage.starter import basics
from soundstage.starter.basics import AIR_C, AIR_RHO

HIGHEST_HZ = 18000.0


@dataclass(frozen=True)
class Material:
    density: float  # kg/m3
    along: float  # Young's modulus in Pa, with the grain of wood
    across: float
    shear: float
    poisson: float  # stretch along, squeeze across
    friction: float  # loss factor, tan(phi)


STEEL = Material(7800, 200e9, 200e9, 77e9, 0.3, 0.7e-3)
GLASS = Material(2500, 70e9, 70e9, 28.5e9, 0.23, 2.0e-3)
WOOD = Material(450, 11e9, 0.7e9, 0.7e9, 0.4, 20e-3)


@dataclass(frozen=True)
class Plate:
    size: tuple[float, float, float]  # length, width, thickness in metres
    material: Material
    hz: np.ndarray
    shapes: np.ndarray  # (modes, order, order): Legendre coefficients along and across

    def at(self, x: float, y: float) -> np.ndarray:
        """The deflection of every mode at a point, both coordinates from -1 to 1."""
        n = self.shapes.shape[1]
        return np.einsum("mij,i,j->m", self.shapes, _legendre(n, np.array([x]))[0][:, 0],
                         _legendre(n, np.array([y]))[0][:, 0])


def _legendre(order: int, x: np.ndarray) -> list[np.ndarray]:
    """The Legendre polynomials with a mean square of 1 on -1..1 and their first two derivatives, at ``x``."""
    poly = np.polynomial.legendre
    scale = np.sqrt(2 * np.arange(order) + 1)
    series = np.diag(scale)
    return [poly.legval(x, poly.legder(series, d)) if d else poly.legval(x, series) for d in range(3)]


@lru_cache(maxsize=16)
def plate(size: tuple[float, float, float], material: Material, order: int = 22) -> Plate:
    """The bending modes of a free thin plate below ``HIGHEST_HZ``: the energies of bending and of motion, for
    deflections made of ``order`` x ``order`` Legendre polynomials, give a symmetric eigenvalue problem."""
    a, b, h = size
    m = material
    nodes, weights = np.polynomial.legendre.leggauss(order + 2)
    p = _legendre(order, nodes)
    over = [[(p[i] * weights / 2) @ p[j].T for j in range(3)] for i in range(3)]  # mean of d^i d^j over the length
    squeeze = m.poisson * m.across / m.along
    bend = h**3 / 12 / (1 - m.poisson * squeeze)
    along, across, cross = bend * m.along, bend * m.across, bend * m.poisson * m.across
    twist = m.shear * h**3 / 12
    sx, sy = 2 / a, 2 / b
    stiff = (along * sx**4 * np.kron(over[2][2], over[0][0]) + across * sy**4 * np.kron(over[0][0], over[2][2])
             + cross * (sx * sy) ** 2 * (np.kron(over[2][0], over[0][2]) + np.kron(over[0][2], over[2][0]))
             + 4 * twist * (sx * sy) ** 2 * np.kron(over[1][1], over[1][1]))
    square, vectors = np.linalg.eigh(stiff / (m.density * h))
    hz = np.sqrt(np.maximum(square, 0)) / (2 * np.pi)
    keep = (hz > 1.0) & (hz < HIGHEST_HZ)
    keep[:3] = False  # moving and turning as a whole
    shapes = vectors.T[keep]
    largest = np.take_along_axis(shapes, np.abs(shapes).argmax(axis=1)[:, None], axis=1)
    return Plate(size, material, hz[keep], (shapes * np.sign(largest)).reshape(-1, order, order))  # one sign everywhere


def radiation(thing: Plate) -> np.ndarray:
    """How well every mode radiates, up to 1: well from the frequency on where bending waves are as fast as
    sound in air, less and less below it, where neighbouring parts of the surface cancel each other."""
    m, (a, b, h) = thing.material, thing.size
    speed = np.sqrt(np.sqrt(m.along * m.across) / (m.density * (1 - m.poisson**2 * m.across / m.along)))
    coincidence = AIR_C**2 / (1.8 * speed * h)
    small = AIR_C / (np.pi * np.sqrt(a * b))  # below it, front and back cancel, too
    return 1 / (1 + (coincidence / thing.hz) ** 1.5) / (1 + (small / thing.hz) ** 2)


def ring(thing: Plate, strike: tuple[float, float], rng: np.random.Generator, n: int, held: float = 0.0) -> np.ndarray:
    """The sound of a plate after a blow of no duration. ``held``: friction that hands, the floor or a joint add."""
    heard = radiation(thing)
    friction = (thing.material.friction + held
                + AIR_RHO * AIR_C * heard / (2 * np.pi * thing.hz * thing.material.density * thing.size[2]))
    level = thing.at(*strike) * np.sqrt(heard) * rng.choice([-1, 1], len(thing.hz))  # towards the listener
    return basics.partials(n, thing.hz, np.pi * friction * thing.hz, level)


def blows(n: int, contact_s: float, rng: np.random.Generator, again: int = 0, within_s: float = 0.015) -> np.ndarray:
    """The force of a blow, with ``again`` weaker ones right after it: rigid things touch more than once."""
    force = np.zeros(n)
    basics.place(force, basics.push(contact_s), 0)
    for _ in range(again):
        basics.place(force, rng.uniform(0.1, 0.5) * basics.push(contact_s * rng.uniform(0.7, 1.2)),
                     basics.samples(within_s * rng.uniform(0.15, 1.0)))
    return force


def _after(x: np.ndarray, force: np.ndarray) -> np.ndarray:
    return basics.convolve(x, force)


def wood(take: int, rng: np.random.Generator) -> np.ndarray:
    """A knock on a wooden crate: the lid, the side it is nailed to, and the air inside."""
    n = basics.samples(0.6)
    lid, side = plate((0.60, 0.40, 0.018), WOOD), plate((0.40, 0.30, 0.018), WOOD)
    x = ring(lid, tuple(rng.uniform(-0.7, 0.7, 2)), rng, n, held=0.02)
    x += 0.4 * ring(side, (0.95, rng.uniform(-0.6, 0.6)), rng, n, held=0.02)
    x /= np.abs(x).max()
    air = AIR_C / 2 * np.array([1 / 0.60, 1 / 0.40, np.hypot(1 / 0.60, 1 / 0.40), 1 / 0.30])
    x += basics.partials(n, air, 45.0, 0.25 * rng.uniform(0.5, 1.0, 4))
    return _after(x, blows(n, 0.0006 * rng.uniform(0.8, 1.2), rng, again=1))


def metal(take: int, rng: np.random.Generator) -> np.ndarray:
    """A piece of sheet steel that is hit, or that falls on a hard floor."""
    n = basics.samples(1.8)
    sheet = plate((0.42, 0.27, 0.003), STEEL)
    x = ring(sheet, tuple(rng.uniform(-0.9, 0.9, 2)), rng, n, held=0.0015)
    return _after(x, blows(n, 0.0003, rng, again=3))


def glass(take: int, rng: np.random.Generator) -> np.ndarray:
    """A clink of a drinking glass. Its wall bends in waves around the rim, two of every shape: the glass is
    never quite round, so their pitches differ a little and beat."""
    n = basics.samples(1.2)
    around, up = (g.ravel() for g in np.meshgrid(np.arange(2, 13), (1.875, 4.694, 7.855)))
    hz = np.sqrt(((around**2 - 1) ** 2 + (0.4 * up) ** 4) / (1 + 1 / around**2))
    hz *= 1650.0 / hz.min()
    hz, around, up = hz[hz < HIGHEST_HZ], around[hz < HIGHEST_HZ], up[hz < HIGHEST_HZ]
    where, height = rng.uniform(0, 2 * np.pi), rng.uniform(0.75, 1.0)
    split = 1 + 0.004 * np.sin(around * 1.7 + up)
    level = np.sin(np.pi / 2 * height * up / 1.875) / np.sqrt(up) / np.sqrt(1 + (6000 / hz) ** 1.5)  # as radiation()
    x = (basics.partials(n, hz, np.pi * GLASS.friction * hz, level * np.cos(around * where))
         + basics.partials(n, hz * split, np.pi * GLASS.friction * hz, level * np.sin(around * where)))
    return _after(x, blows(n, 0.00015, rng, again=1, within_s=0.004))


def glass_break(take: int, rng: np.random.Generator) -> np.ndarray:
    """A pane that breaks: the crack, and the shards that fall and bounce, each a small plate of its own."""
    n = basics.samples(2.2)
    pane = plate((0.55, 0.40, 0.003), GLASS)
    crack = ring(pane, tuple(rng.uniform(-0.5, 0.5, 2)), rng, n, held=0.02)
    out = _after(crack / np.abs(crack).max(), blows(n, 0.0002, rng, again=12, within_s=0.03))
    out += 0.5 * basics.noise(n, rng, basics.band(2500, 14000)) * np.exp(-basics.times(n) / 0.012)
    pieces = [plate((length, length * rng.uniform(0.35, 0.9), 0.003), GLASS, order=9)
              for length in np.exp(rng.uniform(np.log(0.03), np.log(0.10), 14))]
    for _ in range(70):
        shard = pieces[rng.integers(len(pieces))]
        at, speed = 0.08 + rng.gamma(2.0, 0.16), rng.uniform(0.5, 1.0) * shard.size[0] / 0.05
        while at < 1.9 and speed > 0.03:
            m = basics.samples(0.25)
            clink = ring(shard, tuple(rng.uniform(-0.95, 0.95, 2)), rng, m, held=0.004)
            basics.place(out, 0.16 * speed * _after(clink / np.sqrt(len(shard.hz)), blows(m, 0.00012, rng)),
                         basics.samples(at))
            speed *= rng.uniform(0.25, 0.55)
            at += 0.55 * speed * rng.uniform(0.4, 1.0)
    return out


def thud(take: int, rng: np.random.Generator) -> np.ndarray:
    """Something heavy and soft, such as a sack or a body, that falls on a floor: a long push, the floor that
    gives way below it, and what its surface rubs."""
    n = basics.samples(0.55)
    push = blows(n, 0.022 * rng.uniform(0.85, 1.15), rng, again=1, within_s=0.09)
    floor = np.array([58.0, 96.0, 141.0, 190.0]) * rng.uniform(0.96, 1.04, 4)
    x = _after(basics.partials(n, floor, np.array([16, 26, 38, 50.0]), np.array([1.0, 0.8, 0.5, 0.3])), push)
    x /= np.abs(x).max()
    rub = basics.noise(n, rng, basics.slope(basics.band(180, 900, 1), -6, 900))
    pressed = basics.convolve(push, basics.push(0.012))
    x += 0.30 * rub * np.sqrt(np.maximum(pressed / pressed.max(), 0))
    return x + 0.03 * rub * np.exp(-basics.times(n) / 0.12)


def ball(take: int, rng: np.random.Generator) -> np.ndarray:
    """A basketball on a hard floor (Katz 2008): the ball stops and starts again, which is half a turn of a
    256 per second oscillation and moves air like a piston; the slap of the skin rings the air inside. What the
    skin and the floor add below that is set after recordings."""
    n = basics.samples(0.35)
    t, turn = basics.times(n), 256.0 * rng.uniform(0.94, 1.06)
    thump = np.where(t < np.pi / turn, np.cos(2 * turn * t), 0.0)
    thump = basics.convolve(thump, basics.push(0.003))
    thump += basics.partials(n, np.array([118.0, 235.0, 430.0]), np.array([28.0, 45, 60]), np.array([0.85, 0.32, 0.17]))
    cavity = np.array([970.0, 1580.0, 2140.0, 2680.0, 3230.0]) * rng.uniform(0.99, 1.01)
    air = basics.partials(n, cavity, np.array([75.0, 80, 75, 65, 80]), np.array([0.16, 0.08, 0.1, 0.09, 0.07])
                          * rng.uniform(0.6, 1.2, 5))
    slap = basics.noise(n, rng, basics.slope(basics.band(500, 3500, 1), -3, 2500))
    slap *= np.exp(-t / 0.004) + 0.12 * np.exp(-t / 0.03)
    lift = np.zeros(n)
    basics.place(lift, slap, basics.samples(np.pi / turn))
    return 0.5 * thump + 1.2 * _after(air, basics.push(0.0005)) + 0.23 * slap + 0.03 * lift


def footsteps_hard(take: int, rng: np.random.Generator) -> np.ndarray:
    """A leather or hard rubber shoe on a stone or wooden floor: the heel, and the sole about a tenth of a
    second later. Shoe and floor ring in many modes that die away at once."""
    n = basics.samples(0.45)
    levels = basics.through([(60, -50), (125, -28), (250, -18), (500, -10), (900, -1), (1600, -7), (2500, -10),
                             (4500, -9), (8000, -24), (16000, -46)])  # as in recordings of such steps
    t, out = basics.times(n), np.zeros(n)
    for at, level, contact, high in ((0.0, 1.0, 0.0005, 1.0), (rng.uniform(0.075, 0.115), 0.45, 0.0007, 0.7)):
        hz = 80 * (9000 / 80) ** ((np.arange(60) + rng.uniform(0, 1, 60)) / 60)
        part = basics.partials(n, hz, 45 + 0.055 * np.pi * hz, levels(hz * (2 - high)) * rng.normal(0, 1, 60))
        part = _after(part, blows(n, contact, rng, again=2, within_s=0.012))
        grit = basics.noise(n, rng, levels) * (0.16 * np.exp(-t / 0.007) + 0.025 * np.exp(-t / 0.035))
        basics.place(out, level * (part / np.abs(part).max() + grit), basics.samples(at))
    out /= np.abs(out).max()
    sole = np.interp(t, [0, 0.012, 0.09, 0.15, 0.3, 0.45], [0, 0.5, 0.35, 1.0, 0.25, 0.0])
    return out + 0.012 * sole * basics.noise(n, rng, basics.band(500, 3500, 2))


BELL = ((0.5, 0.8, 4.5), (1.0, 1.0, 4.0), (1.2, 0.7, 3.5), (1.5, 0.35, 2.8), (2.0, 0.9, 2.4), (2.51, 0.35, 1.6),
        (2.66, 0.3, 1.4), (3.01, 0.25, 1.1), (4.07, 0.15, 0.7), (5.2, 0.08, 0.45))
"""Partials of a church bell: pitch and level relative to its prime, seconds until 60 dB down."""


def bell(take: int, rng: np.random.Generator) -> np.ndarray:
    """One stroke of a small church bell, tuned with the minor third that bells have; every partial is a pair
    that beats slowly, as the bell is not quite round."""
    n = basics.samples(5.0)
    ratio, level, t60 = np.array(BELL).T
    hz, decay = 440.0 * ratio, 6.9078 / t60
    x = basics.partials(n, hz, decay, level) + 0.5 * basics.partials(n, hz + rng.uniform(0.3, 1.2, len(hz)), decay, level)
    clapper = basics.noise(n, rng, basics.band(1500, 7000)) * np.exp(-basics.times(n) / 0.006)
    return _after(x, basics.push(0.0006)) + 0.25 * clapper
