# E29: a source that faces away

**Question.** Somebody who turns their back is not only quieter, they are duller, and a room full of reverberation
still hears them. A cone lowered every frequency alike, and the reverb fell with the direct sound, to nothing behind a
loudspeaker. How much of a sound goes around what it comes from, by frequency, how close does one more number per
source come to that, and what does the room get? The figures are behind the [model](../models/directivity.md).

## Setup

`e29_directivity.py`.

- *Talkers*: normal speech of 15 people, by octave, every 15° from the front to the back at 60 cm from the mouth
  (Monson, Hunter and Story 2012, Table I).
- *Sphere*: a source on the surface of a rigid sphere of the head's radius (8.75 cm), heard from far away. By reciprocity this
  is the pressure on a sphere from a far source ([E28](E28-near-the-head.md)). Up to 4 kHz.
- *Cone*: the engine's, with full angles inside and outside and a level outside. *With a size*, long waves go around
  it: a first-order shelf with its corner at `c / (π · size)`.

1. The closest cone to both, by a search over angles, outside levels and sizes: rms of the difference re front over 15°
   to 180° and the octaves.
2. The power in all directions, assuming the level is the same all around the axis.
3. Rendered: noise 3 m in front of the listener, turning away; octave levels against the talkers.
4. Direct sound over reverberation, with the send by the listener's direction (as before) and by power.
5. Time per source.

What limits it: the talkers are the only measurement here, taken in the horizontal plane, and their microphone was near.
Loudspeakers, horns and engines are not covered.

## Results: what goes around

Talkers at 0.6 m, re front (dB):

| from the front | 125 Hz | 250 Hz | 500 Hz | 1000 Hz | 2000 Hz | 4000 Hz | 8000 Hz | 16000 Hz |
|---|---|---|---|---|---|---|---|---|
| 45° | −0.4 | −0.5 | 0.0 | −1.4 | −0.8 | −1.6 | −3.1 | −2.3 |
| 90° | −1.6 | −2.3 | −1.6 | −1.6 | −7.0 | −6.3 | −8.7 | −7.2 |
| 135° | −3.1 | −4.5 | −5.5 | −7.0 | −9.3 | −14.5 | −17.8 | −17.8 |
| 180° | −3.6 | −5.1 | −5.9 | −6.3 | −13.1 | −18.9 | −26.3 | −26.7 |
| all directions | −1.5 | −2.1 | −1.8 | −2.5 | −4.5 | −5.5 | −6.9 | −5.7 |

A sphere with a source on its surface, far away, re front (dB):

| from the front | 125 Hz | 250 Hz | 500 Hz | 1000 Hz | 2000 Hz | 4000 Hz |
|---|---|---|---|---|---|---|
| 45° | −0.1 | −0.3 | −0.8 | −0.7 | −0.7 | −0.5 |
| 90° | −0.1 | −0.7 | −2.6 | −3.0 | −3.4 | −3.5 |
| 135° | −0.1 | −0.6 | −2.7 | −6.1 | −8.1 | −9.4 |
| 180° | 0.0 | −0.3 | −1.9 | −3.0 | −3.8 | −4.7 |
| all directions | −0.1 | −0.5 | −2.0 | −2.7 | −3.1 | −3.2 |

What the microphones' distance adds to a sphere's level re front (dB), used to take the talkers to a distance:

| from the front | 125 Hz | 250 Hz | 500 Hz | 1000 Hz | 2000 Hz | 4000 Hz |
|---|---|---|---|---|---|---|
| 45° | −0.1 | 0.0 | 0.1 | 0.1 | 0.0 | 0.0 |
| 90° | −0.5 | −0.4 | 0.1 | 0.2 | 0.1 | 0.2 |
| 135° | −1.0 | −1.0 | −0.8 | −0.7 | 0.2 | −0.5 |
| 180° | −1.3 | −1.2 | −0.9 | −0.7 | −0.8 | −1.0 |

- In the lows a head is hardly there: 4 to 6 dB behind it up to 1 kHz, of which about 1 dB is the microphone's nearness, against
  26 dB at 8 kHz.
- The sphere has the same course and much less of it. Its waves meet again at the back, and its source has no lips, chest
  or shoulders.

## Results: one more number

The closest cone, rms over the angles and octaves (dB), with its full angles and outside level:

|  | same for all frequencies | size of the head | best size |
|---|---|---|---|
| talkers at 0.6 m | 4.9 (40°/300°, −12 dB) | 2.1 (20°/280°, −28 dB, 0.17 m) | 1.8 (20°/300°, −25 dB, 0.28 m) |
| talkers, taken to a distance | 5.1 (40°/300°, −12 dB) | 1.6 (20°/280°, −28 dB, 0.17 m) | 1.5 (0°/300°, −28 dB, 0.22 m) |
| sphere, far away | 2.5 (60°/220°, −3 dB) | 1.0 (60°/260°, −9 dB, 0.17 m) | 1.0 (60°/260°, −9 dB, 0.20 m) |

- The best cone for all frequencies is off by 5 dB: too little treble is lost and too much bass.
- With the size of the head, not fitted, 2.1 dB remain, 1.6 dB with the measurement taken to a distance. A fitted size gains
  0.1 to 0.3 dB. So the size is a length that can be measured on the object, not a parameter to tune.

![level by direction](../figures/e29_directivity.png)

The cone for a talker (20° / 280°, −28 dB, 0.175 m), re front (dB):

| from the front | 125 Hz | 250 Hz | 500 Hz | 1000 Hz | 2000 Hz | 4000 Hz | 8000 Hz | 16000 Hz |
|---|---|---|---|---|---|---|---|---|
| 45° | −0.1 | −0.3 | −0.8 | −1.7 | −2.3 | −2.5 | −2.6 | −2.6 |
| 90° | −0.1 | −0.5 | −1.7 | −4.0 | −6.2 | −7.3 | −7.6 | −7.7 |
| 135° | −0.2 | −0.6 | −2.1 | −5.5 | −10.3 | −15.3 | −19.2 | −21.3 |
| 180° | −0.2 | −0.6 | −2.1 | −5.5 | −10.4 | −16.0 | −21.2 | −25.1 |
| all directions | −0.2 | −0.5 | −1.5 | −3.4 | −5.0 | −5.8 | −6.0 | −6.1 |

Rendered noise that turns away, re front (dB), cone for all frequencies / with the size / talkers:

| from the front | 125 Hz | 250 Hz | 500 Hz | 1000 Hz | 2000 Hz | 4000 Hz | 8000 Hz | 16000 Hz |
|---|---|---|---|---|---|---|---|---|
| 45° | −1.4 / −0.1 / −0.4 | −1.4 / −0.3 / −0.5 | −1.4 / −0.9 / 0.0 | −1.4 / −1.7 / −1.4 | −1.4 / −2.3 / −0.8 | −1.4 / −2.5 / −1.6 | −1.4 / −2.6 / −3.1 | −1.4 / −2.6 / −2.3 |
| 90° | −4.5 / −0.2 / −1.6 | −4.5 / −0.6 / −2.3 | −4.5 / −1.8 / −1.6 | −4.5 / −4.0 / −1.6 | −4.5 / −6.2 / −7.0 | −4.5 / −7.3 / −6.3 | −4.5 / −7.7 / −8.7 | −4.5 / −7.7 / −7.2 |
| 135° | −9.4 / −0.2 / −3.1 | −9.4 / −0.7 / −4.5 | −9.4 / −2.3 / −5.5 | −9.4 / −5.6 / −7.0 | −9.4 / −10.3 / −9.3 | −9.4 / −15.4 / −14.5 | −9.4 / −19.6 / −17.8 | −9.4 / −21.8 / −17.8 |
| 180° | −12.0 / −0.2 / −3.6 | −12.0 / −0.8 / −5.1 | −12.0 / −2.3 / −5.9 | −12.0 / −5.6 / −6.3 | −12.0 / −10.5 / −13.1 | −12.0 / −16.1 / −18.9 | −12.0 / −21.8 / −26.3 | −12.0 / −26.5 / −26.7 |

- Behind the talker at 125 to 500 Hz the shelf leaves 3 to 4 dB too much. A steeper low end would need a second filter.

## Results: the room

Direct sound over reverberation against a source that radiates alike in all directions (dB):

| source | send | facing the listener | from the side | from behind |
|---|---|---|---|---|
| talker, below the corner | by the listener's direction | 0.0 (reverb 0.0) | 0.0 (reverb 0.0) | 0.0 (reverb 0.0) |
| talker, below the corner | by power | 0.0 (reverb 0.0) | 0.0 (reverb 0.0) | 0.0 (reverb 0.0) |
| talker, treble | by the listener's direction | 0.0 (reverb 0.0) | 0.0 (reverb −7.8) | 0.0 (reverb −28.0) |
| talker, treble | by power | 6.0 (reverb −6.0) | −1.7 (reverb −6.0) | −22.0 (reverb −6.0) |
| racer's exhaust (110°/230°, −10 dB) | by the listener's direction | 0.0 (reverb 0.0) | 0.0 (reverb −4.4) | 0.0 (reverb −10.0) |
| racer's exhaust (110°/230°, −10 dB) | by power | 3.3 (reverb −3.3) | −1.2 (reverb −3.3) | −6.7 (reverb −3.3) |

- A room gets what a source radiates in all directions, whichever way it faces. With the send by the listener's direction,
  a source that turned away took its reverberation along: the balance never changed, and the
  sound got quieter instead of turning away.
- By power, a talker's treble is 6 dB drier facing the listener and 22 dB wetter from behind than that of a source without a
  direction. The exhaust of a racer is 3 dB drier behind the racer and 7 dB wetter ahead of it.

## Cost

About 160 ms per source for 60 s, with and without a cone; the filter of a size adds up to 25 ms.

## Consequences

- `cone_size_m` (default `null`: all frequencies alike) and the send by radiated power
  ([ADR 0021](../../docs/adr/0021-directivity-by-size-and-power.md)).
- Values for a talker in [tagging](../../docs/spec/tagging.md#directed-sounds).
- The far field took a source's direction from the baked sample before, up to one sample late (8 ms); it is linear between
  the samples now, as in the full chain.
