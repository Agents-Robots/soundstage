# E24: the starter sounds against their models and against recordings

**Question.** The [starter sounds](../models/starter-sounds.md) are computed, not recorded. Do the finished
files hold what their models say (modes, rates, spectra), do the loops repeat without a click, and how far are
they from recordings of the same things?

## Setup

All 21 sounds as `soundstage sounds` writes them. Part 1 compares the modes of a free square and rectangular
plate with the proven lower and upper bounds that Leissa (1969, table 4.75) prints for the modes that are odd in
both directions, Poisson's ratio 0.3. Part 2 reads frequencies from the spectra of the finished sounds. Part 3
compares the bend of the waveform (second difference) at the seam of a loop with the bends everywhere else. Part 5
takes CC0 recordings of the showcase; octave levels are relative to the whole sound.

Part 5 is no independent test of the steps, the ball and the engine: what their models leave open was set
after these recordings (see the [model page](../models/starter-sounds.md#choices)). It shows how close the result came.
The jet was not adjusted.

## Results

Output of `e24_starter_sounds.py`.

**1. Modes of a free plate**, odd in both directions, as the frequency parameter `ω a² √(ρh/D)` (`a` the length)

| length/width |  | 1 | 2 | 3 | 4 | 5 | 6 | within |
|---|---|---|---|---|---|---|---|---|
| 1 | published bounds | 13.09 to 13.47 | 66.51 to 69.58 | 75.15 to 77.41 | 145.6 to 153.1 | 196.5 to 205.2 | 207.9 to 214.8 |  |
|  | ours | 13.47 | 69.27 | 77.17 | 152.8 | 204.1 | 213.9 | **6 of 6** |
| 1.5 | published bounds | 8.667 to 8.935 | 36.65 to 38.29 | 64.84 to 66.97 | 94.15 to 98.65 | 103.3 to 108.2 | 166.8 to 176.6 |  |
|  | ours | 8.931 | 38.16 | 66.72 | 98.17 | 108 | 176.2 | **6 of 6** |
| 2 | published bounds | 6.456 to 6.646 | 24.42 to 25.45 | 56.15 to 59.05 | 63.73 to 65.39 | 85.65 to 89.26 | 107.7 to 113.8 |  |
|  | ours | 6.644 | 25.38 | 58.74 | 65.18 | 89.1 | 113.2 | **6 of 6** |
| 4 | published bounds | 3.146 to 3.26 | 10.28 to 10.73 | 19.81 to 20.82 | 32.95 to 34.78 | 49.92 to 53.19 | 60.83 to 62.39 |  |
|  | ours | 3.26 | 10.71 | 20.75 | 34.61 | 52.88 | 62.22 | **6 of 6** |

**2. Known answers**, measured in the finished sounds

| what | expected | measured |
|---|---|---|
| bubble of 1 mm | 3287 Hz | 3287 Hz |
| bubble of 3 mm | 1096 Hz | 1096 Hz |
| bubble of 10 mm | 329 Hz | 329 Hz |
| engine: firing lines (90 Hz and multiples) over the other multiples of 22.5 Hz, up to 360 Hz | stronger | +13.5 dB |
| drone: blade rates of its four rotors | 172, 177.5, 184, 189 Hz | 172.0, 177.5, 184.0, 189.0 Hz |
| transformer: twice the mains | 100 Hz | 100.00 Hz |
| siren: its two notes | 435, 580 Hz | 435.0, 580.0 Hz |
| bell: hum, prime, tierce, quint, nominal | 220, 440, 528, 660, 880 Hz | 219.9, 440.0, 528.0, 659.9, 879.9 Hz |
| jet: third octaves from 19 Hz to 7.6 kHz against the similarity spectrum | 0 dB | 0.34 dB rms, 1.0 dB at most |
| ball: first two resonances of the air inside | 970, 1580 Hz | 971, 1585 Hz |

**3. Loops**: share of all places where the curve bends less than at the seam (a click would be at 100 %), and how much the level moves over 0.4 s (±dB)

| sound | s | bends less than at the seam | level, ±dB |
|---|---|---|---|
| engine | 4.0 | 31.7 % | 0.2 |
| drone | 8.0 | 91.1 % | 0.5 |
| jet | 8.0 | 31.4 % | 2.4 |
| hum | 6.0 | 90.0 % | 1.0 |
| siren | 3.0 | 92.6 % | 0.3 |
| fire | 8.2 | 69.7 % | 3.9 |
| stream | 8.0 | 67.4 % | 4.1 |
| wind | 11.9 | 81.8 % | 7.2 |
| rain | 10.0 | 85.9 % | 2.4 |

The seam is a place like any other. The levels of the fire, the brook and the wind move because gusts, flames and
gurgles do.

**4. The collection**: 50 files, 19.3 MB, made in 12 s

| sound | takes | s | peak (dBFS) | loudness (LUFS) | crest (dB) | centroid (Hz) | 20 dB down after (ms) | 40 dB down after (ms) | to make (s) |
|---|---|---|---|---|---|---|---|---|---|
| footsteps_hard | 5 | 0.5 | −5.3 to −3.0 |  | 25 to 28 | 830 to 1271 | 112 to 120 | 297 to 322 | 0.3 |
| footsteps_gravel | 5 | 0.6 | −6.8 to −3.0 |  | 22 to 26 | 2906 to 3194 | 171 to 388 | 247 to 425 | 0.4 |
| ball | 4 | 0.3 | −4.2 to −3.0 |  | 20 to 21 | 226 to 278 | 52 to 55 | 132 to 136 | 0.1 |
| wood | 4 | 0.6 | −5.0 to −3.0 |  | 25 to 27 | 425 to 529 | 43 to 52 | 103 to 105 | 0.5 |
| metal | 4 | 1.8 | −5.5 to −3.0 |  | 24 to 27 | 1890 to 2108 | 185 to 268 | 1069 to 1466 | 1.3 |
| glass | 4 | 1.2 | −6.8 to −3.0 |  | 19 to 24 | 2472 to 4107 | 120 to 244 | 314 to 450 | 0.4 |
| thud | 4 | 0.6 | −6.9 to −3.0 |  | 18 to 21 | 115 to 153 | 72 to 172 | 224 to 314 | 0.1 |
| glass_break | 2 | 2.2 | −3.3 to −3.0 |  | 32 | 7744 to 8300 | 555 to 666 | 1005 to 1887 | 2.6 |
| splash | 3 | 1.4 | −3.9 to −3.0 |  | 21 to 22 | 1335 to 1383 | 409 to 607 | 862 to 1110 | 0.1 |
| whoosh | 3 | 0.5 | −4.3 to −3.0 |  | 16 to 17 | 446 to 571 | 97 to 108 | 119 to 133 | 0.1 |
| explosion | 2 | 3.5 | −3.3 to −3.0 |  | 26 to 27 | 278 to 300 | 472 to 611 | 1642 to 1696 | 2.0 |
| bell | 1 | 5.0 | −3.0 |  | 23 | 478 | 864 | 2555 | 0.2 |
| engine | 1 | 4.0 | −8.9 | −20.0 | 10 | 235 |  |  | 0.1 |
| drone | 1 | 8.0 | −6.9 | −20.0 | 13 | 871 |  |  | 1.1 |
| jet | 1 | 8.0 | −3.0 | −21.1 | 16 | 214 |  |  | 0.1 |
| hum | 1 | 6.0 | −9.9 | −20.0 | 9 | 187 |  |  | 0.1 |
| siren | 1 | 3.0 | −11.3 | −20.0 | 9 | 1045 |  |  | 0.1 |
| fire | 1 | 8.2 | −3.0 | −26.8 | 22 | 348 |  |  | 0.2 |
| stream | 1 | 8.0 | −3.0 | −21.7 | 19 | 1119 |  |  | 0.9 |
| wind | 1 | 11.9 | −14.7 | −30.0 | 16 | 264 |  |  | 1.0 |
| rain | 1 | 10.0 | −14.3 | −30.0 | 21 | 3894 |  |  | 0.5 |

**5. Against recordings.** Last column: rms difference of the octave levels, over the octaves within 20 dB of the whole, of our mean from theirs, and of the recordings from their own mean

| sound |  | files | crest (dB) | centroid (Hz) | 20 dB down after (ms) | 40 dB down after (ms) | octaves differ by (dB) |
|---|---|---|---|---|---|---|---|
| footsteps_hard | ours | 5 | 25 to 28 | 830 to 1271 | 112 to 120 | 297 to 322 | 1.1 |
|  | recorded | 4 | 24 to 25 | 600 to 1553 | 60 to 310 | 300 to 346 | 2.9 |
| ball | ours | 4 | 20 to 21 | 226 to 278 | 52 to 55 | 132 to 136 | 2.8 |
|  | recorded | 3 | 19 to 21 | 251 to 274 | 29 to 44 | 83 to 137 | 2.0 |
| engine | ours | 1 | 10 | 235 |  |  | 0.8 |
|  | recorded | 3 | 10 to 12 | 203 to 252 |  |  | 3.3 |
| jet | ours | 1 | 16 | 214 |  |  | 3.0 |
|  | recorded | 1 | 7 | 151 |  |  |  |

![Octave levels of four synthesized sounds in blue over those of recordings in grey: the steps, the ball and the engine follow the recordings in the octaves that carry the sound, the jet lies up to 9 dB above its recording from 500 Hz on](../figures/e24_starter_sounds.png)

Where most of the sound is, the steps, the ball and the engine lie within 1 dB of the range of the recordings, but for
two octaves of the ball (250 Hz: 3 dB below them, 63 Hz: 3 dB above). At the ends of the spectrum, more than 20 dB
down, they are louder: the steps below 125 Hz, the engine from 4 kHz on (5 dB, at 8 kHz 11 dB). The jet is up to 9 dB
brighter than its one recording at 1 kHz. That recording has a crest of 7 dB; steady noise of this spectrum has 12
to 13 dB, so it was limited or clipped at some point and is no measure for peaks.

## Conclusion

- The plates ring where the theory says: 24 of 24 modes lie within the published bounds. Rates, bubbles and the
  spectrum of the jet are in the files as intended.
- No loop has a seam that can be told from the rest of its waveform, so they play with `loop_crossfade` 0.
- By octave levels, crest and decay, the steps, the ball and the engine are about as close to the recordings as those
  are to each other. This does not say that they sound real: that is for ears to judge, and a good
  recording of the thing in the shot is better than any of them.
- All 21 sounds take 10 to 15 s to make and 19 MB on the disk, so the package holds the code, not the files.

## Reproduce

```bash
.venv/bin/python examples/showcase/sounds/fetch.py            # the recordings, for part 5
.venv/bin/python research/experiments/scripts/e24_starter_sounds.py
```
