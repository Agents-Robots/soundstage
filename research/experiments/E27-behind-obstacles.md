# E27: what comes around an obstacle

**Question.** Until now every hidden source lost the same 12 dB, and somewhat more in the treble, behind a
parked van as behind a tower block. How far is that from what diffraction does, and how much nearer does a model
come that measures the ways around the obstacle? Does the bake find these ways, and what do they cost? The figures are
behind the [model](../models/occlusion.md) (FR-47).

## Setup

`e27_behind_obstacles.py`. *N* is the Fresnel number `2 δ f / c` of a way that is δ longer than the straight line.

1. One edge: the engine's formula (that of ISO 9613-2, plus what is scattered into the shadow) against Fresnel's
   integrals for the edge of a thin half plane and against the formula of Kurze and Anderson.
2. Ways: 1500 random places each with 1, 2 and 4 houses between the camera (1.7 m high) and a source 20 to 200 m
   away, 0.5 to 15 m high; houses 6 to 40 m wide and 3 to 40 m high. The way that the rays find, against the shortest
   one from edge to edge that bends one way only (a tight band), as a difference of the level at 500 Hz.
3. The shelf filter against the gains it stands for, for 20 000 random sets of ways, and for 20 000 edges beside the line of
   sight.
4. Baked in Blender and rendered as noise, against the same render without occlusion, in octaves, 0.25 s at a time: a wide thin
   wall that rises through the line of sight halfway to a source 40 m away, and a source that passes 12 m behind a
   house 20 m wide, 8 m deep and 9 m high. *Before*: the same bake without the ways and with −12 dB, which is the engine up
   to [ADR 0019](../../docs/adr/0019-ways-around-obstacles.md).
5. Time of the bake with 10, 100 and 1000 sources that drive in the streets between 900 houses, 10 s long, sampled every
   0.1 s. With 1000 sources once with `detail_voices = 64`: sources that rank behind the 128 loudest are then searched every
   0.8 s only. What that does to their levels, each and together, against a search at every sample.

What limits it: the comparison is with the theory of a thin edge and with a standard for noise forecasts, not with
measurements behind real houses.

## Results: one edge

Level behind the edge against the open way (dB):

| N | Fresnel integrals | Kurze and Anderson | ISO 9613-2, 3 + 20 N | engine |
|---|---|---|---|---|
| 0 | -6.0 | -5.0 | -4.8 | -4.7 |
| 0.05 | -8.7 | -5.8 | -6.0 | -6.0 |
| 0.2 | -11.3 | -7.8 | -8.5 | -8.4 |
| 0.5 | -13.9 | -10.5 | -11.1 | -11.0 |
| 1 | -16.3 | -13.1 | -13.6 | -13.3 |
| 2 | -19.1 | -16.0 | -16.3 | -15.8 |
| 5 | -23.0 | -20.0 | -20.1 | -18.9 |
| 10 | -26.0 | -23.0 | -23.1 | -20.9 |
| 30 | -30.7 | -27.8 | -27.8 | -23.2 |
| 100 | -36.0 | -33.0 | -33.0 | -24.4 |

Before, for every hidden source: −12.0 dB at 125 Hz, −12.5 dB at 500 Hz, −13.6 dB at 1 kHz, −21.1 dB at 4 kHz.

- The two formulas that follow measured barriers agree within 0.7 dB. The thin edge of the theory shades 1 to 3.5 dB more.
- The scattered sound ends the shadow at −25 dB.

## Results: finding the ways

| houses between | median | 95 % | 99 % | largest | beyond 2 dB (%) | of these through a gap under 2 m (%) | found by one alone (%) |
|---|---|---|---|---|---|---|---|
| 1 | 0.01 | 0.03 | 0.06 | 0.2 | 0.0 | 0 | 0.1 |
| 2 | 0.02 | 0.20 | 0.83 | 23.7 | 0.7 | 97 | 0.3 |
| 4 | 0.03 | 0.75 | 2.62 | 23.3 | 1.5 | 85 | 0.6 |

(dB at 500 Hz; *found by one alone*: ways that only the rays or only the exact search has.)

- Around one house the ways are exact, whatever its depth: two edges are enough.
- With more houses the rays miss narrow gaps. A gap of under 2 m between two houses brings the sound through in the exact
  search, while the rays, which spread, pass on both sides of it.

## Results: the filter

Difference between the first-order shelf and the gains it stands for, median / 95 % (dB):

| source | 62.5 Hz | 125 Hz | 250 Hz | 500 Hz | 1000 Hz | 2000 Hz | 4000 Hz | 8000 Hz | 16000 Hz |
|---|---|---|---|---|---|---|---|---|---|
| hidden | 0.0 / 0.0 | 0.8 / 1.4 | 0.9 / 1.4 | 0.0 / 0.0 | 1.2 / 1.4 | 1.2 / 1.5 | 0.0 / 0.0 | 1.8 / 2.2 | 3.5 / 4.7 |
| partly hidden by an edge, line of sight open | 0.0 / 0.0 | 0.1 / 0.1 | 0.4 / 0.4 | 0.0 / 0.5 | 0.3 / 1.4 | 0.1 / 0.5 | 0.0 / 0.5 | 0.0 / 0.1 | 0.0 / 0.0 |

Diffraction falls with 3 dB per octave, half as fast as one pole. The shelf is exact at 62.5, 500 and 4000 Hz and
crosses the curve there; between them it is up to 1.5 dB off. Above that a hidden source keeps a little more than the formula says,
2 dB at 8 kHz, where air and distance leave little anyway.

## Results: baked and rendered

![Level behind a rising wall and behind a house](../figures/e27_behind_obstacles.png)

The rising wall, Fresnel integrals / now / before (dB):

| edge above the line of sight (m) | 125 Hz | 500 Hz | 1000 Hz | 4000 Hz |
|---|---|---|---|---|
| -2.1 | -1.4 / -1.7 / -1.4 | 1.3 / -0.8 / -1.4 | 0.1 / -0.3 / -1.4 | 0.3 / -0.0 / -1.4 |
| -0.1 | -5.8 / -4.3 / -3.1 | -5.6 / -4.3 / -3.1 | -5.4 / -4.3 / -3.2 | -4.8 / -4.3 / -3.9 |
| 0.5 | -7.2 / -4.8 / -5.2 | -8.4 / -5.4 / -5.3 | -9.3 / -6.4 / -5.7 | -12.3 / -8.1 / -9.1 |
| 0.9 | -8.1 / -5.2 / -5.3 | -10.2 / -6.9 / -6.8 | -11.7 / -9.2 / -9.8 | -16.2 / -12.2 / -19.9 |
| 1.9 | -10.4 / -6.7 / -8.1 | -14.1 / -10.8 / -9.5 | -16.6 / -14.3 / -12.1 | -22.3 / -18.0 / -22.3 |
| 3.9 | -14.2 / -10.0 / -12.2 | -19.5 / -15.9 / -12.6 | -22.4 / -19.3 / -13.8 | -28.4 / -22.1 / -21.3 |
| 7.9 | -19.5 / -14.7 / -12.2 | -25.4 / -20.2 / -12.6 | -28.4 / -22.6 / -13.8 | -34.4 / -24.0 / -21.3 |
| 11.5 | -22.5 / -17.1 / -12.2 | -28.5 / -21.7 / -12.6 | -31.5 / -23.4 / -13.7 | -37.5 / -24.4 / -21.3 |

With the edge more than 1 m above the line, rms difference to the integrals: 125 Hz 4.7 dB now, 6.5 before;
500 Hz 4.9 and 11.2; 1 kHz 5.3 and 12.8; 4 kHz 9.4 and 11.4.

The house, by the source's position across the view (the house stands from −10 to 10 m), now / before (dB):

| x (m) | way over, longer by (m) | left | right | 125 Hz | 500 Hz | 1000 Hz | 4000 Hz |
|---|---|---|---|---|---|---|---|
| -30 | - | - | - | -0.0 / -0.0 | 0.0 / 0.0 | 0.0 / 0.0 | 0.0 / 0.0 |
| -20 | - | - | - | -4.1 / -3.0 | -3.7 / -3.0 | -2.9 / -3.0 | -1.0 / -3.0 |
| -15 | 2.85 | 0.20 | 15.63 | -5.4 / -5.4 | -9.5 / -7.9 | -13.2 / -11.8 | -16.6 / -22.8 |
| -10 | 3.26 | 1.00 | 12.83 | -8.9 / -12.2 | -15.4 / -12.6 | -18.9 / -13.8 | -21.7 / -21.4 |
| -5 | 3.30 | 2.78 | 9.57 | -10.9 / -12.1 | -17.5 / -12.6 | -20.8 / -13.8 | -23.0 / -21.2 |
| 0 | 3.33 | 5.66 | 6.30 | -11.9 / -12.2 | -18.2 / -12.6 | -21.3 / -13.7 | -23.3 / -21.2 |

- The shadow now has a shape: it deepens over the whole width of the house, where it used to be flat from one end to the
  other. In the middle it is 6 to 8 dB deeper at 500 Hz to 1 kHz, where most of what is heard of an engine lies.
- Just behind a corner the treble is louder than before (−17 against −23 dB at 4 kHz, at x = −15 m). The fixed low-pass had
  taken it away too early.
- The bass at 125 Hz changes little behind this house, and by 5 dB behind the high wall.

## Results: cost

| sources | detailed voices | visibility samples | hidden | searched per sample | visibility (ms per sample) | ways around (ms per sample) | per search (ms) |
|---|---|---|---|---|---|---|---|
| 10 | all | 160 | 8 | 8 | 3 | 11 | 1.3 |
| 100 | all | 160 | 85 | 85 | 34 | 74 | 0.9 |
| 1000 | all | 160 | 868 | 868 | 332 | 777 | 0.9 |
| 1000 | 64 | 160 | 868 | 174 | 90 | 145 | 0.8 |

Finding the ways takes two to three times as long as finding out that a source is hidden: about 120 rays instead of 25. It is
spent on hidden sources alone, and those that the culling skips have none.

Sources of the far field get one ray each for the visibility, so there the search would take nearly all of the time. They are searched when
they go into hiding, after a cut and every 0.8 s, not all at the same sample; the samples between take the ways of the nearest
searched one. For the 798 hidden ones among them that means, against a search every 0.1 s:

| octave | one source, rms (dB) | mean (dB) | all together, rms (dB) | largest (dB) |
|---|---|---|---|---|
| 125 Hz | 0.4 | +0.00 | 0.14 | 0.55 |
| 500 Hz | 0.4 | +0.00 | 0.31 | 1.46 |
| 1000 Hz | 0.5 | +0.00 | 0.38 | 1.86 |
| 4000 Hz | 0.5 | +0.01 | 0.42 | 2.12 |

The ways are neither longer nor shorter on average, and the sum hardly changes. It is the sum of what is hidden; the
sources in sight, which are louder, change nothing. Holding each way until the next search would be simpler, but lags behind by half
the time.

## Corrections

- The search took 3 ms per hidden source at first, five times as long as the visibility. Two thirds of that was numpy, asked
  for every single ray whether three numbers lie within a box; in plain Python it takes a tenth, and the visibility is a third faster too.
- What counts as exact changed twice: at first a band around all houses, those beside the line of sight included, then the
  shortest way of all, which may bend back and forth between houses. The rays look for a tight band that bends one way,
  as ISO 9613-2 and CNOSSOS-EU do, and that is what they are compared with now.
- The first search asked for a ray that is free all the way from one end to the other. It lost the ways between
  two houses where each ray is stopped behind the place at which the two meet.

## Reproduce

```bash
.venv/bin/python research/experiments/scripts/e27_behind_obstacles.py    # about 9 min, needs Blender
```
