# E34: 5.1 and 7.1

**Question.** With `channels = "5.1"` or `"7.1"` a mix is for loudspeakers around the listener. Five of them stand up to 140° apart, and none above. How well
do they place a source for the ears in the middle, by which rule should two neighbours share it, which of them should play the
reverberation, how does a recorded ambisonic room get onto them, and what happens when a player folds the file down to stereo? The answers
are behind the choices in [surround](../models/surround.md).

## Setup

`e34_surround.py`. The loudspeakers stand where ITU-R BS.2051 has them: 0°, ±30° and ±110° (5.1), or 0°, ±30°, ±90° and ±135° (7.1). *Stereo* is the pair at
±30° alone.

1. A 1 kHz tone 10 m away in 100 random directions, half of them level with the listener, rendered with `pan_reference = "camera"`. The sum of the loudspeakers'
   directions, each times its level, is the direction in which the sound pressure moves in the middle at low frequencies. The power is compared with the
   `amplitude` panner's in stereo.
2. What a listener in the middle hears, by calculation: each loudspeaker's signal arrives at the ears of the KU 100 head ([E33](E33-binaural.md)) as from a source in its direction. The time
   between the ears is the shift at which both signals fit best from 200 Hz to 1.5 kHz, the level the mean of the differences from 1.5 to 16 kHz. Both are
   compared with a single source there, at 0 to 180°. *Tangent law for powers*: the squares of the gains follow the law instead of the gains.
3. The same head in a sound from all sides, and between loudspeakers that play independent noise of equal power: how alike both ears' signals are (coherence, 0 to 1).
4. Ambisonics of orders 1 to 3 on the loudspeakers. *Sampled*: every loudspeaker plays what a microphone of the order hears that points to where it stands. *All-round*: the
   sound field in 5000 directions, each panned as a source. The energy's direction is the sum of the loudspeakers' directions, each times its power; its length is
   the cosine of the spread.
5. The impulse responses of all presets, against those in stereo.
6. Gains of one source, folded down after ITU-R BS.775: C, sides and backs 3 dB lower in the front loudspeaker of their side, without LFE.
7. Noise in one channel of a file, measured by SoundStage and by ffmpeg's `ebur128`, and the names that `ffprobe` gives the channels.
8. A render of 8 s with 800 moving sources, 24 of them near, and reverberation: the fastest of three runs, on 24 cores.

## Results

Output of `e34_surround.py`.

**1. Direction and level**

|  | azimuth of the loudspeakers' sum: largest error (°), up to 45° of elevation | power against stereo: largest difference (dB) | level in LFE |
|---|---|---|---|
| 5.1 | 4.6e-12 | 6.4e-13 | 0 |
| 7.1 | 1.7e-12 | 6.7e-13 | 0 |

**2. At the ears of a listener in the middle**

Difference from a real source (rms), time between the ears (µs) / level between them (dB):

| loudspeakers | tangent law for | 0 to 30° | 31 to 90° | 91 to 180° |
|---|---|---|---|---|
| stereo | amplitudes | 14 / 1.0 | 355 / 7.8 | 269 / 5.1 |
| 5.1 | amplitudes | 2 / 2.7 | 150 / 4.7 | 221 / 3.1 |
| 5.1 | powers | 34 / 2.2 | 136 / 4.5 | 324 / 5.6 |
| 7.1 | amplitudes | 2 / 2.7 | 40 / 4.9 | 45 / 1.3 |
| 7.1 | powers | 34 / 2.2 | 41 / 5.5 | 102 / 2.0 |

By how much the left ear hears it later (µs):

| source at (°) | a real source | stereo | 5.1 | 7.1 |
|---|---|---|---|---|
| 0 | 0 | 0 | 0 | 0 |
| 10 | 107 | 114 | 104 | 104 |
| 20 | 222 | 245 | 221 | 221 |
| 30 | 338 | 338 | 338 | 338 |
| 45 | 544 | 338 | 413 | 468 |
| 60 | 713 | 338 | 513 | 688 |
| 75 | 792 | 338 | 627 | 760 |
| 90 | 798 | 338 | 700 | 798 |
| 110 | 757 | 338 | 757 | 721 |
| 125 | 624 | 338 | 760 | 592 |
| 135 | 481 | 338 | 1 | 481 |
| 150 | 314 | 338 | 1 | 385 |
| 165 | 158 | 181 | 0 | 77 |
| 180 | 0 | 0 | 0 | 0 |

![Time between the ears over the azimuth of the source: a real one, stereo, 5.1 and 7.1](../figures/e34_ears.png)

A source at the side (90°) has the time of a real one ahead at 30° in stereo, 58° in 5.1 and 80° in 7.1.

Away from the middle the nearer loudspeaker is ahead: with loudspeakers at 2 m, R comes 0.58 ms after L for a listener 0.2 m to the left, and
1.42 ms for one 0.5 m to the left.

![Gains of the loudspeakers over the azimuth of the source, 5.1 and 7.1](../figures/e34_gains.png)

**3. Reverberation at the ears**

| octave round (Hz) | 63 | 125 | 250 | 500 | 1000 | 2000 | 4000 | 8000 | level at an ear against all directions: largest difference (dB) |
|---|---|---|---|---|---|---|---|---|---|
| all directions | 0.96 | 0.88 | 0.58 | 0.00 | 0.01 | 0.01 | 0.00 | 0.00 | – |
| stereo | 0.97 | 0.91 | 0.67 | 0.08 | 0.36 | 0.27 | 0.12 | 0.11 | 3.4 |
| 5.1, without C | 0.94 | 0.81 | 0.35 | 0.36 | 0.08 | 0.17 | 0.09 | 0.03 | 2.0 |
| 5.1, with C | 0.95 | 0.84 | 0.45 | 0.19 | 0.09 | 0.05 | 0.24 | 0.07 | 1.8 |
| 7.1, without C | 0.94 | 0.81 | 0.34 | 0.37 | 0.08 | 0.04 | 0.05 | 0.03 | 1.3 |
| 7.1, with C | 0.94 | 0.83 | 0.42 | 0.25 | 0.03 | 0.09 | 0.18 | 0.04 | 1.2 |

**4. Ambisonics on the loudspeakers**

|  | order | decoder | power by direction (dB) | direction of the energy, level sounds: rms error (°) | largest (°) | spread (°) |
|---|---|---|---|---|---|---|
| 5.1 | 1 | sampled at the loudspeakers | −7.6 to +3.2 | 57 | 180 | 52 |
| 5.1 | 1 | all-round | −1.6 to +1.7 | 11 | 21 | 52 |
| 5.1 | 2 | sampled at the loudspeakers | −19.6 to +5.9 | 62 | 180 | 39 |
| 5.1 | 2 | all-round | −1.9 to +1.4 | 12 | 27 | 41 |
| 5.1 | 3 | sampled at the loudspeakers | −16.5 to +7.2 | 69 | 180 | 34 |
| 5.1 | 3 | all-round | −2.0 to +1.0 | 11 | 24 | 36 |
| 7.1 | 1 | sampled at the loudspeakers | −6.3 to +2.2 | 17 | 35 | 56 |
| 7.1 | 1 | all-round | −1.4 to +1.3 | 4 | 6 | 49 |
| 7.1 | 2 | sampled at the loudspeakers | −8.4 to +4.5 | 13 | 32 | 43 |
| 7.1 | 2 | all-round | −1.3 to +1.5 | 3 | 6 | 33 |
| 7.1 | 3 | sampled at the loudspeakers | −11.7 to +5.8 | 25 | 180 | 34 |
| 7.1 | 3 | all-round | −1.4 to +1.4 | 4 | 11 | 26 |

**5. Reverberation of 113 presets against stereo**

|  |  | mean | standard deviation | lowest | highest |
|---|---|---|---|---|---|
| 5.1 | power (dB) | +0.00 | 0.06 | −0.27 | +0.35 |
| 5.1 | loudness (LU) | +0.86 | 0.08 | +0.57 | +1.21 |
| 7.1 | power (dB) | +0.00 | 0.09 | −0.53 | +0.64 |
| 7.1 | loudness (LU) | +0.54 | 0.11 | +0.05 | +1.26 |

Share of the power, mean over the presets: in 5.1 L 22 %, R 23 %, C 2 %, LFE 0, Ls 27 %, Rs 26 %; in 7.1 L 15 %, R 16 %, C 2 %, LFE 0, Lrs 18 %, Rrs 17 %, Lss 16 %,
Rss 16 %.

**6. Folded down to stereo**: one source, left / right (dB)

| source at (°) | stereo mix | 5.1 folded down | its power | 7.1 folded down | its power |
|---|---|---|---|---|---|
| 0 | −3.0 / −3.0 | −3.0 / −3.0 | 0.0 | −3.0 / −3.0 | 0.0 |
| 15 | −9.3 / −0.5 | −6.0 / +1.6 | +2.3 | −6.0 / +1.6 | +2.3 |
| 30 | – / 0.0 | – / 0.0 | 0.0 | – / 0.0 | 0.0 |
| 50 | – / 0.0 | – / +1.5 | +1.5 | – / +1.7 | +1.7 |
| 70 | – / 0.0 | – / +1.6 | +1.6 | – / +0.8 | +0.8 |
| 90 | – / 0.0 | – / +0.2 | +0.2 | – / −3.0 | −3.0 |
| 110 | – / 0.0 | – / −3.0 | −3.0 | – / 0.0 | 0.0 |
| 135 | – / 0.0 | −10.5 / −3.9 | −3.0 | – / −3.0 | −3.0 |
| 160 | −13.1 / −0.2 | −7.3 / −5.0 | −3.0 | −10.5 / −3.9 | −3.0 |
| 180 | −3.0 / −3.0 | −6.0 / −6.0 | −3.0 | −6.0 / −6.0 | −3.0 |

Reverberation folded down: 5.1 −1.2 dB, 7.1 −1.8 dB.

**7. The same noise in one channel**: loudness (LUFS), SoundStage / ffmpeg

| 5.1 | L | R | C | LFE | Ls | Rs |
|---|---|---|---|---|---|---|
|  | −22.9 / −22.9 | −22.9 / −22.9 | −22.9 / −22.9 | – / −70.0 | −21.4 / −21.4 | −21.4 / −21.4 |

| 7.1 | L | R | C | LFE | Lrs | Rrs | Lss | Rss |
|---|---|---|---|---|---|---|---|---|
|  | −22.9 / −22.9 | −22.9 / −22.9 | −22.9 / −22.9 | – / −70.0 | −22.9 / −21.4 | −22.9 / −21.4 | −21.4 / −21.4 | −21.4 / −21.4 |

`ffprobe` calls the channels of the files `5.1` (WAV), `5.1(side)` (FLAC) and `7.1` (both).

**8. Cost of 8 s with 800 sources**

|  | channels | MB per minute | render (s) |
|---|---|---|---|
| stereo | 2 | 23 | 3.7 |
| 5.1 | 6 | 69 | 4.1 |
| 7.1 | 8 | 92 | 4.4 |
| ambisonics, order 1 | 4 | 46 | 3.7 |

The most memory in use was 2.7 GB.

## Conclusion

- **In the picture the ears get the time of a real source**, with an error of 2 µs up to 30° (all errors rms): C halves the gap between L and R.
- **At the side 5.1 has a hole.** Between 30° and 110° the time falls short: a source at 90° has that of one at 58°. Between 110° and 250° there are only the
  two surrounds: up to 132° a source stays at the side, from about 133° on the ears' signals fit best without any shift, as those of a source straight behind.
  That is the format, not the panner. No sharing between two loudspeakers gives the time of a source between them when they stand 140° apart.
- **7.1 comes close all around**: 40 µs of error at the side and 45 µs behind, where a real source changes by about 11 µs per degree.
- **The tangent law is for amplitudes.** Applied to powers, the time is off by 34 instead of 2 µs in the picture (3°), and in 7.1 behind the listener by 102 instead of 45 µs. Only at
  the sides of 5.1 is it slightly closer, 136 against 150 µs.
- **The level between the ears is off by up to 5 dB**, whatever the law: two loudspeakers at two places give the treble at each ear dips and peaks that one
  source does not have.
- **Reverberation from the ring is close to one from all sides**: nearly independent at the ears from 1 kHz on, at 250 Hz too little alike (by 0.2) and at 500 Hz too much (by 0.4). The octaves
  are within 2.0 dB (5.1) and 1.3 dB (7.1) of it, in stereo within 3.4 dB. With C the ears are a little better off below 1 kHz and worse at 4 kHz. So C does
  not decide it for the ears, and it is left out to keep the place of dialogue clear.
- **Ambisonics needs a decoder that knows where the loudspeakers stand.** Sampled at uneven loudspeakers, a sound changes by 8.5 to 25.5 dB
  with its direction, and in 5.1 some directions come out as the opposite one. All-round decoding holds the power within ±2 dB.
- The presets have **the power that they have in stereo**; by BS.1770, which weights loudspeakers at the sides by +1.5 dB, they are 0.9 LU (5.1) and 0.5 LU (7.1) louder.
- **Folding down changes the mix**: a source half way between C and R gets 2.3 dB louder, one behind 3 dB softer, and the reverberation 1.2 to 1.8 dB softer. A stereo
  mix is better rendered from the same scene.
- **ffmpeg reads 7.1 too loud** when sound comes from behind, by up to 1.5 LU: it weights the backs as the sides, while BS.1770-4 gives loudspeakers beyond 120° no extra weight.
- A mix in 5.1 or 7.1 takes 10 to 20 % longer to render than a stereo one.

What this does not show: how it sounds. The numbers hold for one head in the exact middle, without a room. Half a metre beside the middle the nearer
loudspeaker leads by more than a millisecond, and the ear follows the first sound: everything between two loudspeakers moves towards the nearer one. For the
picture C is what holds it.

## Reproduce

```bash
.venv/bin/python research/experiments/scripts/e34_surround.py     # needs ffmpeg
```
