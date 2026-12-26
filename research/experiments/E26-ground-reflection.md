# E26: the reflection from the ground

**Question.** Outdoors a sound arrives twice, directly and from the ground. The engine takes the
textbook coefficient for the ground, turns it into ten one-pole low-passes and lets turbulence blur the
result. How far is each of these steps from what it stands for? How much does the ground change the
level, and what does it cost? The figures are behind the
[model](../models/ground-reflection.md) (FR-72).

## Setup

`e26_ground_reflection.py`, with the ears 1.7 m above the ground unless a table says otherwise:

1. The coefficient Q of `engine/ground.py` (Weyl and van der Pol) against the solution of the wave
   equation over the same impedance plane, an image source with a line of sources at complex depths
   below it, integrated numerically. And the largest |Q| over 8 grounds and many places.
2. The filter bank against Q: 9 pairs of heights (0.3 to 3 m, 1 to 5 m) on 8 grounds.
3. Noise rendered with and without the ground in still air, their transfer function against the formula
   `1 + Q r1/r2 e^(-jk(r2 - r1))`.
4. Turbulence: the constant of the coherence and the influence of the largest eddies by numerical
   integration, and the depth of the interference in one minute of rendered noise.
5. The level that the far field and the culling assume for a grounded source, against that of the
   rendered sound.
6. The A-weighted level of pink noise with the ground against without, by the formula.
7. Render time of 32 moving sources on one core, and time of the search for the ground in the bake over
   rough terrain.

What limits it: nothing here is compared with outdoor measurements. The coefficient is exact for the
impedance it is given; whether one number describes a real meadow is a question for the literature
([limits](../models/ground-reflection.md#limits)).

## Results: the coefficient

Largest difference from the exact solution at 63, 250, 1000 and 4000 Hz (dB re 1), by height of the
source and distance:

| ground, kPa s/m² | 0.3 m high, 10 m away | 1 m, 10 m | 1 m, 50 m | 3 m, 3 m |
|---|---|---|---|---|
| snow, 12.5 | -33 | -34 | -39 | -39 |
| moss, 31.5 | -38 | -40 | -41 | -46 |
| soil, 80 | -43 | -45 | -48 | -51 |
| grass, 200 | -49 | -50 | -51 | -56 |
| gravel, 500 | -54 | -55 | -57 | -60 |
| dirt, 2000 | -62 | -63 | -66 | -67 |
| asphalt, 20000 | -75 | -75 | -80 | -78 |
| water, 200000 | -88 | -88 | -92 | -90 |

The approximation is meant for hard ground and long distances, and it gets better with both; at its
worst, 10 m over snow, it is 2 % off.

| places | largest \|Q\| | ground, heights of source and ears, distance, frequency |
|---|---|---|
| source from 0.3 m, ears from 1 m, up to 300 m | 1.94 | soil, 0.3 m, 1 m, 300 m, 62 Hz |
| source and ears from 0.05 m, up to 1000 m | 2.23 | dirt, 0.05 m, 0.3 m, 1000 m, 226 Hz |

The ground can send back more than a mirror would: the surface wave that runs along soft ground. Where
the bound for the culling needs the most that the ground can add, it takes |Q| = 2, so 9.5 dB.

## Results: the filter bank

Rms error (dB re the direct sound) / level error of both sounds together, 95 % (dB), 31.5 Hz to 18 kHz:

| poles | 5 m | 10 m | 50 m | 300 m | largest gain |
|---|---|---|---|---|---|
| 6 | -33.7 / 0.26 | -31.3 / 0.41 | -24.7 / 1.68 | -18.7 / 9.92 | 6 |
| 8 | -34.6 / 0.24 | -33.0 / 0.31 | -29.1 / 1.04 | -23.0 / 7.61 | 11 |
| **10** | -35.4 / 0.22 | -33.8 / 0.27 | -31.6 / 0.66 | -27.3 / 4.85 | 21 |
| 12 | -36.1 / 0.20 | -34.6 / 0.25 | -32.9 / 0.47 | -31.6 / 3.01 | 47 |

The level errors at 300 m sit where direct sound and reflection cancel over a wide band and little of
either is left, so a small error is a large share of the rest. Two more poles halve the error there at
twice the gains, which have to cancel each other.

## Results: rendered noise

![Level that the ground adds, rendered and by the formula](../figures/e26_ground_reflection.png)

Still air: rms error (dB re the direct sound) / level error, 95 % (dB), and the first dip (Hz):

| ground, source | 40 Hz to 8 kHz | the level outside the dips | 40 Hz to 18 kHz | gain at 40 Hz (dB) | first dip, rendered | by the formula | by the ways' lengths alone |
|---|---|---|---|---|---|---|---|
| asphalt, 1 m high, 10 m away | -28.0 / 1.04 | 0.34 | -21.7 / 1.37 | +5.8 | 504 | 503 | 514 |
| dirt, 1 m high, 5.8 m away | -29.2 / 0.54 | 0.34 | -23.0 / 1.04 | +5.3 | 293 | 298 | 310 |
| grass, 0.5 m high, 20 m away | -42.6 / 0.10 | 0.07 | -36.4 / 0.28 | +5.8 | 598 | 601 | 2026 |
| grass, 0.5 m high, 50 m away | -38.6 / 0.38 | 0.06 | -40.1 / 0.30 | +5.9 | 504 | 564 | 5047 |

(*Outside the dips*: where both sounds together are no quieter than the direct one, up to 8 kHz.)

- Over asphalt the ways' lengths alone say where the dips are. Over grass they do not: at grazing
  incidence the ground turns the phase, and the first dip comes 3 to 9 times lower, as one wide dip
  around 600 Hz. That is the ground effect of outdoor acoustics, and a delayed copy with a gain cannot
  produce it.
- The larger errors above 8 kHz over hard ground are the filter bank's: its corners end at 12 kHz.
- At 50 m over grass the dip is so wide and flat that its lowest point (504 against 564 Hz) says little;
  the level is right within 0.4 dB.

## Results: turbulence

The constant of the variance comes out as 2 × 0.1366 = 0.273, as published for Kolmogorov turbulence
between paths that part and meet again.

Variance with the largest eddies of a given size (von Kármán's spectrum), against the engine's, which
ends the growth at 10 m of separation instead (dB):

| ways apart (m) | 3 m | 10 m | 30 m |
|---|---|---|---|
| 0.3 | -1.9 | -1.2 | -0.8 |
| 1 | -3.3 | -1.9 | -1.3 |
| 3 | -5.7 | -3.2 | -1.9 |
| 10 | -11.0 | -5.7 | -3.3 |

So the engine takes the air for up to twice as turbulent, in variance, as the same strength with eddies
of 10 m would make it for ways 3 m apart. The strength itself varies more than that with the weather.

Standard deviation of the difference in travel time, and the coherence that is left, with the source
1 m high:

| distance (m) | spread (µs) | 500 Hz | 1000 Hz | 2000 Hz | 4000 Hz | 8000 Hz |
|---|---|---|---|---|---|---|
| 10 | 16.4 | 1.00 | 0.99 | 0.98 | 0.92 | 0.71 |
| 50 | 36.0 | 0.99 | 0.97 | 0.90 | 0.66 | 0.20 |
| 200 | 71.9 | 0.97 | 0.90 | 0.67 | 0.20 | 0.00 |

Depth of the interference over asphalt, source 1 m high (95 % less 5 % of the levels in a band, dB), in
one minute of noise:

| distance (m) | air | 250 to 1000 Hz: rendered | formula | 1 to 4 kHz: rendered | formula | 4 to 12 kHz: rendered | formula |
|---|---|---|---|---|---|---|---|
| 20 | still | 23.5 | 23.5 | 16.8 | 16.7 | 12.9 | 12.8 |
| 20 | moving | 20.0 | 19.9 | 13.0 | 12.5 | 6.3 | 5.9 |
| 100 | still | 2.7 | 2.7 | 10.9 | 11.0 | 12.6 | 12.9 |
| 100 | moving | 2.5 | 2.7 | 5.3 | 5.3 | 1.0 | 0.6 |

A wandering delay thus averages to the published coherence, and it does so with one read of the delay
line, not with a second, decorrelated signal.

## Results: level without the filter

Level that a distant source gets as a number, against that of the filtered sound; grass, gravel and
asphalt at 15 to 250 m (dB):

| sound | mean | rms | largest |
|---|---|---|---|
| noise | +0.13 | 0.32 | +0.64 |
| pink noise | +0.03 | 0.23 | +0.44 |
| engine-like tone, 90 Hz | -0.01 | 0.12 | +0.39 |

## Results: what it does to levels

A-weighted level of pink noise (100 Hz to 10 kHz) with the ground against without (dB):

| ground | source at 0.5 m: 3 m away | 10 m | 30 m | 100 m | 300 m | source at 2 m: 3 m away | 10 m | 30 m | 100 m | 300 m |
|---|---|---|---|---|---|---|---|---|---|---|
| snow | +0.1 | +1.4 | +2.1 | -0.7 | -1.1 | +0.1 | +0.6 | +2.0 | +2.5 | +1.2 |
| grass | +0.7 | +0.7 | +1.4 | -1.0 | -1.1 | +0.5 | +0.6 | +1.3 | +2.0 | +1.1 |
| gravel | +1.1 | +0.6 | +1.1 | -1.0 | -1.1 | +0.8 | +0.9 | +1.0 | +1.7 | +1.0 |
| dirt | +1.7 | +1.1 | +0.9 | -0.6 | -0.6 | +1.1 | +1.6 | +1.0 | +1.2 | +1.1 |
| asphalt | +2.2 | +2.1 | +1.8 | +1.8 | +1.9 | +1.4 | +2.4 | +1.9 | +1.4 | +2.0 |

Third octaves from 31 Hz to 8 kHz that it raises and lowers most (dB), source 0.5 m high:

| ground | 10 m away | 50 m | 100 m | 300 m |
|---|---|---|---|---|
| snow | +5.0 at 31 Hz, -6.5 at 198 Hz | +5.0 at 5040 Hz, -18.9 at 198 Hz | +3.5 at 8000 Hz, -23.6 at 157 Hz | +2.9 at 8000 Hz, -26.7 at 99 Hz |
| grass | +5.9 at 31 Hz, -5.8 at 630 Hz | +6.0 at 31 Hz, -13.4 at 500 Hz | +6.1 at 31 Hz, -16.9 at 500 Hz | +6.3 at 31 Hz, -18.2 at 250 Hz |
| gravel | +5.9 at 31 Hz, -6.6 at 630 Hz | +6.1 at 31 Hz, -11.6 at 794 Hz | +6.1 at 31 Hz, -14.4 at 630 Hz | +6.3 at 39 Hz, -15.4 at 397 Hz |
| asphalt | +5.9 at 31 Hz, -13.0 at 1000 Hz | +6.0 at 31 Hz, -5.5 at 3175 Hz | +6.0 at 62 Hz, -4.0 at 3175 Hz | +6.1 at 125 Hz, -2.4 at 2000 Hz |

The ground changes the tone more than the level: −1 to +2.5 dB in all, while single bands go up by 6 dB and
down by up to 27. A mix does not have to be balanced again.

## Results: cost

Render: 32 moving sources for 20 s on one core take 6.1 s without and 9.2 s with the ground, 4.8 ms per
source and second.

Bake: 10 s of sources that move over rough ground of 489,000 faces, 179 samples per source (10 per second in
the shot and its padding):

| sources | search for the planes (s) | per source and sample (ms) |
|---|---|---|
| 10 | 1.4 | 0.78 |
| 100 | 12.0 | 0.67 |

## What to take from it

- The coefficient is as good as exact. What a real ground does differs from it by its one number and by
  the weather, not by the formula.
- Ten one-poles are enough: up to 8 kHz the render follows the formula to 0.4 dB outside the dips and to 1 dB
  with them.
- Over soft ground the phase of Q matters more than its size. A delayed copy with a low-pass, the usual
  shortcut, puts the dip in the wrong place by up to three octaves.
- Turbulence belongs to it: without it a source 100 m away has a comb up to the highest frequencies,
  which outdoors is never there.

## Reproduce

Needs Blender on `PATH` for the time of the bake.

```bash
.venv/bin/python research/experiments/scripts/e26_ground_reflection.py
```
