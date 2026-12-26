# E28: a source close to the head

**Question.** A mosquito at the ear, a whisper, a razor: beside the head such a sound is in one ear, not because
of the head's shadow but because one ear is much nearer to it than the other. The `hybrid` panner gave every source at
the side the same level difference, at 10 m as at 10 cm, and moved sources within half a metre towards the middle.
How large is the difference, does it depend on frequency and direction, how does it join the limit that was chosen
by ear, and how much of it is right? The figures are behind the [model](../models/panning.md#close-to-the-head).

## Setup

`e28_near_the_head.py`. *Sphere*: the exact pressure on a rigid sphere of the head's radius (8.75 cm) from a point
source, as a series (Duda and Martens 1998, as given by Spagnol et al. 2012); the ears are opposite each other. Distances are from
the middle of the head.

1. The level difference between the ears with the source straight to the side, by distance and frequency: that of a
   distant source (100 m), and what nearness adds; the closed form for 0 Hz that the engine uses. The power at both ears
   beyond what the distance law gives.
2. The level difference by direction, against the pan gains.
3. Rendered: noise at rest straight to the side, `pan_reference = "camera"`, everything else at its default, in octaves.
   *Before*: `near_ild = 0`; *half*: 0.5, the default; *all*: 1.
4. The direction a source close to the listener is panned to, with three ways to keep it finite in the middle of the head.
5. A 1 kHz tone carried through the head from left to right: the steepest change of one ear's level, and the power more
   than 200 Hz beside the tone, which is what a click would leave there.
6. Time of the pan gains.
7. By ear, on headphones: a mosquito that flies around the head, 13 cm from each ear for one to two seconds, before and
   after, equally loud.

Where nothing else is said, the pan is that of the default, half of the difference.

What limits it: a sphere has no ears, neck or shoulders, and its ears are opposite each other.

## Results: the sphere

Distant source, near ear over far ear (dB):

| 125 Hz | 500 Hz | 1000 Hz | 2000 Hz | 4000 Hz |
|---|---|---|---|---|
| 0.0 | 1.8 | 2.9 | 3.9 | 4.7 |

What nearness adds to that, and the pan's level difference that comes of half and of all of it (dB):

| distance (m) | 125 Hz | 500 Hz | 1000 Hz | 2000 Hz | 4000 Hz | 0 Hz (engine) | pan with half of it | with all of it |
|---|---|---|---|---|---|---|---|---|
| 0.12 | 22.7 | 21.1 | 20.3 | 20.1 | 21.2 | 22.8 | 18.9 | 25.8 |
| 0.15 | 16.8 | 15.3 | 14.7 | 14.6 | 15.5 | 16.8 | 16.3 | 20.7 |
| 0.2 | 12.0 | 10.8 | 10.4 | 10.3 | 10.9 | 12.0 | 14.5 | 17.0 |
| 0.25 | 9.4 | 8.4 | 8.1 | 8.0 | 8.5 | 9.4 | 13.6 | 15.3 |
| 0.35 | 6.6 | 5.8 | 5.6 | 5.6 | 5.9 | 6.6 | 12.9 | 13.7 |
| 0.5 | 4.6 | 4.0 | 3.9 | 3.9 | 4.1 | 4.6 | 12.4 | 12.8 |
| 1.0 | 2.3 | 2.0 | 1.9 | 1.9 | 2.0 | 2.3 | 12.1 | 12.2 |
| 2.0 | 1.1 | 1.0 | 0.9 | 0.9 | 1.0 | 1.1 | 12.0 | 12.1 |
| 5.0 | 0.4 | 0.4 | 0.4 | 0.4 | 0.4 | 0.5 | 12.0 | 12.0 |
| 10.0 | 0.2 | 0.2 | 0.2 | 0.2 | 0.2 | 0.2 | 12.0 | 12.0 |

- What nearness adds hardly depends on the frequency: at 0.25 m between 8.0 and 9.4 dB from 125 Hz to 4 kHz, where the shadow of a
  distant source grows from 0 to 4.7 dB. A gain for the whole band is enough, and the closed form for 0 Hz is within
  2.7 dB of every octave at 0.12 m and within 1.4 dB from 0.25 m on.
- At 1 m it is 2 dB, at 5 m less than half a decibel: this is about sources within arm's reach.

The two ears together also get more than the distance law says:

|  | 0.12 m | 0.15 m | 0.2 m | 0.25 m | 0.5 m | 1 m |
|---|---|---|---|---|---|---|
| 125 Hz | 11.9 | 7.4 | 4.3 | 2.8 | 0.7 | 0.2 |
| 500 Hz | 11.0 | 6.7 | 3.8 | 2.5 | 0.7 | 0.2 |
| 2000 Hz | 9.8 | 6.0 | 3.5 | 2.4 | 0.8 | 0.3 |

The engine leaves this out: the level is the business of `ref_distance`, and below it the distance gain stays at 1.

## Results: with the limit

The panner's level difference at the side was set by ear to 12 dB, more than a sphere has for a distant source at any of these
frequencies. Added to it, the sphere's difference would come to 21 dB at 0.25 m, where the sphere has 9 to 13. The engine takes
the root of the sum of squares: a distant source keeps the 12 dB, a close one gets the sphere's. Of the growth over 12 dB that
results it takes half (see below).

Level difference by direction (dB), sphere at 500 Hz / pan:

| from the front | 0.12 m | 0.15 m | 0.2 m | 0.25 m | 0.5 m | 100 m |
|---|---|---|---|---|---|---|
| 10° | 2.7 / 2.4 | 2.5 / 2.4 | 2.2 / 2.4 | 1.9 / 2.4 | 1.3 / 2.4 | 0.6 / 2.4 |
| 20° | 5.3 / 4.9 | 4.9 / 4.9 | 4.2 / 4.9 | 3.7 / 4.9 | 2.5 / 4.9 | 1.2 / 4.9 |
| 30° | 7.8 / 7.7 | 7.2 / 7.7 | 6.1 / 7.7 | 5.3 / 7.7 | 3.5 / 7.7 | 1.5 / 7.7 |
| 45° | 11.6 / 12.2 | 10.4 / 11.5 | 8.6 / 11.0 | 7.4 / 10.8 | 4.6 / 10.5 | 1.8 / 10.4 |
| 60° | 15.7 / 15.8 | 13.4 / 14.1 | 10.6 / 12.9 | 8.9 / 12.3 | 5.3 / 11.5 | 1.9 / 11.2 |
| 75° | 20.1 / 18.1 | 16.0 / 15.8 | 12.1 / 14.1 | 9.9 / 13.3 | 5.7 / 12.2 | 1.8 / 11.8 |
| 90° | 22.9 / 18.9 | 17.1 / 16.3 | 12.6 / 14.5 | 10.2 / 13.6 | 5.8 / 12.4 | 1.8 / 12.0 |

- From the front to 30° nothing changes with the distance: up to the screen edge (37° here) sources stay where the picture has them.
- At the side the pan is 4.0 dB below the sphere at 0.12 m and 3.4 dB above it at 0.25 m; far away it is the 12 dB chosen by ear.

![level difference by distance](../figures/e28_near_the_head.png)

Rendered, right ear over left (dB), before / half / all / sphere:

| distance (m) | 125 Hz | 500 Hz | 1000 Hz | 2000 Hz | 4000 Hz |
|---|---|---|---|---|---|
| 0.12 | 11.7 / 17.6 / 23.4 / 22.8 | 12.9 / 18.7 / 24.5 / 22.9 | 14.8 / 20.7 / 26.5 / 23.2 | 17.3 / 23.1 / 28.9 / 24.0 | 19.0 / 24.8 / 30.7 / 25.9 |
| 0.15 | 12.1 / 16.3 / 20.6 / 16.8 | 13.2 / 17.5 / 21.7 / 17.1 | 15.1 / 19.4 / 23.7 / 17.6 | 17.4 / 21.7 / 26.0 / 18.5 | 19.0 / 23.3 / 27.5 / 20.2 |
| 0.2 | 12.1 / 14.6 / 17.1 / 12.0 | 13.2 / 15.7 / 18.2 / 12.6 | 15.1 / 17.6 / 20.1 / 13.2 | 17.3 / 19.8 / 22.2 / 14.2 | 18.7 / 21.2 / 23.7 / 15.7 |
| 0.25 | 12.1 / 13.7 / 15.4 / 9.4 | 13.2 / 14.8 / 16.5 / 10.2 | 15.1 / 16.7 / 18.3 / 10.9 | 17.3 / 18.9 / 20.5 / 11.9 | 18.7 / 20.3 / 21.9 / 13.2 |
| 0.35 | 12.1 / 13.0 / 13.8 / 6.6 | 13.2 / 14.1 / 14.9 / 7.7 | 15.1 / 15.9 / 16.8 / 8.5 | 17.3 / 18.1 / 19.0 / 9.5 | 18.7 / 19.5 / 20.4 / 10.7 |
| 0.5 | 12.1 / 12.5 / 12.9 / 4.6 | 13.2 / 13.6 / 14.1 / 5.8 | 15.1 / 15.5 / 15.9 / 6.8 | 17.3 / 17.7 / 18.1 / 7.8 | 18.7 / 19.1 / 19.5 / 8.8 |
| 1.0 | 12.1 / 12.2 / 12.3 / 2.3 | 13.2 / 13.3 / 13.4 / 3.8 | 15.1 / 15.2 / 15.3 / 4.8 | 17.3 / 17.4 / 17.5 / 5.8 | 18.7 / 18.8 / 18.9 / 6.7 |
| 2.0 | 12.1 / 12.1 / 12.2 / 1.2 | 13.2 / 13.2 / 13.3 / 2.8 | 15.1 / 15.1 / 15.1 / 3.8 | 17.3 / 17.3 / 17.3 / 4.9 | 18.7 / 18.7 / 18.7 / 5.7 |
| 5.0 | 12.1 / 12.1 / 12.1 / 0.5 | 13.2 / 13.2 / 13.2 / 2.2 | 15.1 / 15.1 / 15.1 / 3.2 | 17.3 / 17.3 / 17.3 / 4.3 | 18.7 / 18.7 / 18.7 / 5.1 |
| 10.0 | 12.1 / 12.1 / 12.1 / 0.2 | 13.2 / 13.2 / 13.2 / 2.0 | 15.1 / 15.1 / 15.1 / 3.0 | 17.3 / 17.3 / 17.3 / 4.1 | 18.7 / 18.7 / 18.7 / 4.9 |

- With all of it, the difference exceeds the sphere's at every distance: at 0.12 m by 0.6 dB at 125 Hz and by 4.8 dB at 4 kHz. The
  panner's head shadow makes 6.6 dB between these two octaves for a distant source, the sphere 4.7 dB.
- With half of it, it is 1 to 3 dB below the sphere's at 0.12 m from 1 kHz up, 5 dB below it at 125 Hz, and above it from 0.2 m on.

## Results: by ear

All of it was too much: "quite extreme on headphones". Half of it was judged good and is the default; the rendered difference at the ear goes from 12 to
18 dB at 125 Hz and from 19 to 25 dB at 4 kHz.

## Results: through the head

A source straight to the side is panned to (degrees):

|  | 0.1 m | 0.15 m | 0.175 m | 0.25 m | 0.5 m | 1 m | 2 m |
|---|---|---|---|---|---|---|---|
| softened over 0.25 m (before) | 22 | 31 | 35 | 45 | 63 | 76 | 83 |
| exact down to one head radius | 90 | 90 | 90 | 90 | 90 | 90 | 90 |
| faded within two head radii (now) | 59 | 83 | 90 | 90 | 90 | 90 | 90 |

- The old softening reached far: a sound at 0.5 m beside the ear was panned to 63°, one at 0.25 m to 45°.

Steepest change of level (dB per ms) / power beside the tone (dB):

|  | 2 m/s | 10 m/s | 30 m/s |
|---|---|---|---|
| softened over 0.25 m (before) | 0.11 / -62.2 | 0.47 / -60.8 | 1.48 / -56.2 |
| exact down to one head radius | 0.61 / -51.7 | 3.10 / -42.7 | 7.01 / -36.8 |
| faded within two head radii (now) | 0.41 / -61.7 | 1.97 / -59.2 | 5.29 / -44.3 |

- Exact down to the ear, the direction has a bend there, and a tone passing at 10 m/s spills 18 dB more than it did.
  Fading the direction out within two head radii costs 2 dB there and 12 dB at 30 m/s, and is exact from 17.5 cm on.
- At 30 m/s the ear's level changes by 5 dB in a millisecond. That is what happens when something passes through a head
  in 6 ms, not a fault of the panner.

## Cost

31 ns per source and control point for the pan gains, as much with this for sources that are farther than 4.4 m, 82 ns for
those that are nearer. A source that stays near for 60 s costs 3 ms more.

## Consequences

- `near_ild` (default 0.5): the panner's level difference grows close to the head
  ([ADR 0020](../../docs/adr/0020-level-difference-close-to-the-head.md)).
- `direction_distance` replaces the softened distance in all directions (pan, delay between the ears, head shadow, rear cue).
