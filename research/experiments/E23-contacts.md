# E23: when a body lands, and how fast

**Question.** An animation does not say when something lands. How far off are the time and the level of a
contact that is found in the samples of a bake ([model](../models/contacts.md)), for falls, for feet with eased
keyframes, for rolling bodies and for Blender's rigid bodies, and what does finding them cost?

## Setup

Parts 1 to 3 give known motions to `soundstage/blender/landings.py`, at the four samples per frame of a bake.
"First sample in reach" is the simple way: the contact is the first sample at which the gap counts as touching
(0.04 m, a tenth of the body's size), its speed that of the step to this sample. "Lines between frames" is how a simulation moves:
only its whole frames are computed, and samples between two frames lie on a straight line, so that a bounce
between two frames is cut off and no sample shows the body on the floor. Part 4 solves the Hertz contact of a
ball with a hard surface numerically. Parts 5 and 6 bake scenes in Blender.

## Results

Output of `e23_contacts.py`.

**1. A fall from 0.05 to 5 m**: median error and the range of 95 % of 1000 falls that start anywhere between
two frames

| fps | motion | time, first sample in reach (ms) | time, the engine's (ms) | level, speed of the last step (dB) | level, the engine's (dB) |
|---|---|---|---|---|---|
| 24 | exact | −8.5 (−46.1 to +3.9) | **0.0 (0.0 to 0.0)** | −0.7 (−7.2 to −0.1) | **0.0 (0.0 to 0.0)** |
| 24 | lines between frames | −3.4 (−47.2 to +1060.1) | **0.0 (0.0 to +9.3)** | −3.4 (−15.9 to −0.3) | **0.0 (−3.9 to 0.0)** |
| 30 | exact | −8.9 (−44.7 to +2.3) | 0.0 (0.0 to 0.0) | −0.5 (−5.9 to −0.1) | 0.0 (0.0 to 0.0) |
| 30 | lines between frames | −6.9 (−47.0 to +1015.9) | 0.0 (0.0 to 0.0) | −2.6 (−13.7 to −0.3) | 0.0 (0.0 to 0.0) |
| 60 | exact | −9.8 (−47.1 to −1.3) | 0.0 (0.0 to 0.0) | −0.3 (−5.3 to 0.0) | 0.0 (0.0 to 0.0) |
| 60 | lines between frames | −11.4 (−47.9 to +6.2) | 0.0 (0.0 to 0.0) | −1.2 (−12.0 to −0.1) | 0.0 (0.0 to 0.0) |

No fall was missed. An error of a second in the simple way is a ball whose first bounce no sample shows: the
contact found is that of its second one. The engine's remaining errors at 24 fps are falls of less than 0.1 m, over in three
frames or fewer: too few to show their acceleration.

![Left: a simulated ball falls and bounces between two frames, no sample shows it on the floor, and the landing found lies where the two arcs meet. Right: error in time and level of 1000 simulated falls, the engine's at zero, those of the first sample in reach spread over 50 ms and 16 dB](../figures/e23_contacts.png)

**2. Feet put down from 0.15 m with eased keyframes**, at 300 places between the frames (24 fps). "Equal steps
differ by" is how much the levels of the same step vary with its place between the frames

| way down takes | highest speed (m/s) | found before it is at rest (ms) | equal steps differ by, first sample in reach (dB) | the engine's (dB) | mean against the highest speed, first sample in reach (dB) | the engine's (dB) |
|---|---|---|---|---|---|---|
| 3 frames | 1.80 | 20 | 1.0 | 0.1 | −1.0 | 0.0 |
| 4 frames | 1.35 | 27 | 0.8 | 0.0 | −1.0 | 0.0 |
| 6 frames | 0.90 | 16 | 0.5 | 0.1 | −1.0 | −0.1 |
| 9 frames | 0.60 | 20 | 0.3 | 0.4 | −1.0 | −1.3 |
| 12 frames | 0.45 | 26 | 0.3 | 0.5 | −1.0 | −2.5 |

An eased foot has no moment of impact: its speed goes to zero. The engine puts the sound 16 to 27 ms, about half
a frame, before it is at rest. A foot that takes 9 frames or more reads 1 to 2.5 dB low, because only the speed
in the last 0.1 s counts.

**3. Landings heard of a body that rolls for 4 s**, of the times one of its sides came down flat

| cross-section | 0.25 turns/s | 0.5 turns/s | 1 turn/s | 2 turns/s |
|---|---|---|---|---|
| 3 corners | 3 of 3 | 6 of 6 | 12 of 12 | 24 of 24 |
| 4 corners | 4 of 4 | 8 of 8 | 16 of 16 | 32 of 32 |
| 5 corners | 5 of 5 | 10 of 10 | 20 of 20 | 40 of 40 |
| 6 corners | 5 of 6 | 11 of 12 | 23 of 24 | 47 of 48 |
| 8, 12, 24, 48 corners | none | none | none | none |

A box that tumbles knocks with every side, a wheel does not, whatever its number of corners. A pencil (6) is the
last that knocks; its first side comes down from half the usual height, because the body starts on a corner, and is
not heard.

**4. A blow twice as fast** between a ball and a hard surface (Hertz): the contact is 0.871 times as long and the
highest force 7.2 dB higher. Spectrum of the force at the frequency `f`, with `T` the contact time of the slow
blow:

| f · T | level (dB) |
|---|---|
| 0 | +6.0 |
| 0.25 | +6.1 |
| 0.5 | +6.4 |
| 1 | +7.9 |

What rings at frequencies below half of 1/T, a millisecond or less for hard things, gets 6 dB more. Above that the
blow also gets brighter, which a recording whose level alone is changed does not.

**5. Rigid bodies in Blender** (24 fps, Blender's own 10 simulation steps per frame, bounciness 0.6), against
`√(2h/g)` and `√(2gh)`

| dropped from | landings | first: time (ms) | first: level (dB) | speeds, each to the one before | time between two, to the flight that the speed gives |
|---|---|---|---|---|---|
| 0.5 m | 2 | −2 | 0.00 | 0.48 | 0.99 |
| 1 m | 3 | −2 | 0.00 | 0.63 / 0.44 | 1.00 / 0.99 |
| 2 m | 2 | −2 | 0.00 | 0.65 | 1.00 |
| 5 m | 4 | −2 | 0.00 | 0.64 / 0.41 | 1.00 / 0.99 |

The speeds after a bounce are the simulation's own, less than the bounciness says for a small ball: the times
between the landings confirm them.

**6. Bake of 120 frames** with 10 bodies that land every 20 frames, among so many objects (s, Blender's start
included)

| objects | sounds at given frames | sounds at contacts | contacts found per body |
|---|---|---|---|
| 100 | 0.9 | 6.5 | 5 |
| 1000 | 1.0 | 8.5 | 5 |
| 3000 | 1.7 | 12.9 | 5 |

## Conclusion

- Time and speed of a landing come from continuing the approach to the surface, not from the sample at which
  the body is there: at 24 fps that brings simulated landings from errors of −47 to +1060 ms and 16 dB to below
  10 ms and 4 dB, at 30 fps and above to nothing measurable.
- Level ∝ speed follows the force below half of 1/T; the brightness that a harder blow adds is not modelled and
  is what several samples per sound (`variants`) can add by hand.
- Finding contacts costs about half a millisecond per body and sample. A bake with ten walking characters takes
  seconds more, not minutes.

## Reproduce

```bash
.venv/bin/python research/experiments/scripts/e23_contacts.py
```

Needs Blender on `PATH` for parts 5 and 6.
