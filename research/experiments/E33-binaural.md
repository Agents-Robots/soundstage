# E33: headphones, through a measured head

**Question.** On headphones a stereo mix has no above, below or behind: these are heard by what head and outer ears do to a sound from there.
`panner = "binaural"` puts every source through the ears of a measured head. A set of measurements has some hundred to some thousand
directions, a source moves through all of them, and many sources and the reverberation have to share a few channels. What is left of the
measurements, and what does it cost? The answers are behind the choices in [binaural](../models/binaural.md).

## Setup

`e33_binaural.py`, with three sets of the SADIE II database (University of York): the dummy heads Neumann KU 100 and KEMAR, 8802
directions each, and one of the 18 people, 2818 directions. All at 1.2 m and 48 kHz.

Errors are rms differences of the level at one ear, in bands as wide as those of hearing (ERB), over all directions by the share
of the sphere that they stand for. Three numbers `a / b / c`: below 1.5 kHz, 1.5 to 8 kHz, 8 to 16 kHz. *Own side*: directions on the side of that ear; *other side*:
those behind the head, seen from the ear, which arrive 10 to 20 dB softer. The reference is the measurement itself, equalized to a flat mean over all
directions as the head is.

1. A quarter of the KU 100's directions is left out and guessed from the others; then all but 499. First by the order of the spherical
   harmonics that carry the filters, by how much their roughness is held down, and by what the harmonics carry. Last, how long the filters
   have to be, at the measured directions.
2. The heads as the engine makes them (order 15, 128 taps), at all measured directions. The time between the ears is
   compared by the phases from 200 Hz to 1.5 kHz.
3. The same with fewer of the KU 100's directions, at those left out.
4. Ambisonics of an order, decoded to the ears of the KU 100 by magnitude least squares, against its filters at 2400 directions. *Phases kept up to*: above
   it only the magnitudes are fitted. The correlation is that between the two versions of one source.
5. How alike both ears' signals are (coherence, 0 to 1): by calculation for a sound from all sides, and measured on the responses of three reverb presets
   between 0.3 and 2.5 s.
6. White noise from six sides, 5 m away, rendered with `hybrid` and `binaural`; the tone at the left ear in 1/6-octave bands. Then the
   loudness of pink noise from 60 directions all around, with the rear cue of `hybrid` off, against `amplitude`.
7. A render of 20 s with 16 moving sources, all near, and with 200 in the far field: the fastest of three runs, on 24 cores.

## Results

Output of `e33_binaural.py`.

**1. From the measured directions to every direction**

2167 of 8802 directions, guessed from the others (dB):

| order | harmonics | own side | other side | from 499 directions: own side | other side |
|---|---|---|---|---|---|
| 5 | 36 | 0.51 / 0.68 / 1.70 | 0.57 / 2.03 / 3.76 | 0.52 / 0.68 / 1.70 | 0.58 / 2.04 / 3.82 |
| 8 | 81 | 0.43 / 0.49 / 0.89 | 0.45 / 1.47 / 2.49 | 0.44 / 0.49 / 0.88 | 0.46 / 1.51 / 2.54 |
| 10 | 121 | 0.40 / 0.41 / 0.66 | 0.42 / 1.30 / 2.06 | 0.41 / 0.42 / 0.66 | 0.43 / 1.35 / 2.15 |
| 12 | 169 | 0.36 / 0.33 / 0.53 | 0.39 / 1.10 / 1.85 | 0.37 / 0.34 / 0.53 | 0.40 / 1.17 / 1.95 |
| 15 | 256 | 0.31 / 0.27 / 0.40 | 0.34 / 0.86 / 1.55 | 0.33 / 0.29 / 0.42 | 0.36 / 0.97 / 1.77 |
| 20 | 441 | 0.19 / 0.15 / 0.23 | 0.22 / 0.55 / 1.30 | 0.25 / 0.20 / 0.31 | 0.27 / 0.76 / 1.70 |

| smoothing (order 15) | own side | other side | from 499 directions: own side | other side |
|---|---|---|---|---|
| 1e-08 | 0.31 / 0.27 / 0.40 | 0.34 / 0.86 / 1.56 | 0.33 / 0.29 / 0.42 | 0.37 / 0.98 / 1.79 |
| 1e-07 | 0.31 / 0.27 / 0.40 | 0.34 / 0.86 / 1.56 | 0.33 / 0.29 / 0.42 | 0.37 / 0.98 / 1.79 |
| 1e-06 | 0.31 / 0.27 / 0.40 | 0.34 / 0.86 / 1.55 | 0.33 / 0.29 / 0.42 | 0.36 / 0.97 / 1.77 |
| 1e-05 | 0.32 / 0.29 / 0.44 | 0.35 / 0.90 / 1.56 | 0.34 / 0.30 / 0.45 | 0.37 / 0.99 / 1.73 |
| 1e-04 | 0.38 / 0.40 / 0.70 | 0.41 / 1.22 / 1.81 | 0.39 / 0.40 / 0.70 | 0.41 / 1.26 / 1.89 |

| what has the harmonics (order 15) | own side | other side |
|---|---|---|
| filters of minimum phase, and a delay | 0.31 / 0.27 / 0.40 | 0.34 / 0.86 / 1.55 |
| logarithm of the magnitudes, and a delay | 0.30 / 0.31 / 0.47 | 0.32 / 0.95 / 1.53 |
| the responses with their delay taken out | 0.30 / 0.27 / 0.47 | 0.33 / 1.01 / 2.25 |
| the responses as measured | 0.30 / 0.49 / 7.32 | 0.32 / 1.44 / 6.71 |
| the nearest direction's response | 0.08 / 0.11 / 0.19 | 0.11 / 0.41 / 0.74 |

| taps | ms | own side | other side |
|---|---|---|---|
| 32 | 0.7 | 0.58 / 0.26 / 0.08 | 0.82 / 0.50 / 0.18 |
| 64 | 1.3 | 0.39 / 0.14 / 0.00 | 0.37 / 0.17 / 0.02 |
| 96 | 2.0 | 0.23 / 0.07 / 0.00 | 0.23 / 0.09 / 0.01 |
| 128 | 2.7 | 0.10 / 0.02 / 0.00 | 0.10 / 0.03 / 0.00 |
| 256 | 5.3 | 0.00 / 0.00 / 0.00 | 0.00 / 0.00 / 0.00 |

**2. What is left of four heads**

| set | directions | own side (dB) | other side (dB) | time between the ears: error (µs) | largest (µs) | to fit (s) |
|---|---|---|---|---|---|---|
| Neumann KU 100, as it comes with SoundStage: two equal ears | 8802 | 0.32 / 0.45 / 1.55 | 0.38 / 1.03 / 2.36 | 16 | 689 | – |
| Neumann KU 100 | 8802 | 0.31 / 0.27 / 0.39 | 0.34 / 0.92 / 1.59 | 13 | 690 | 1.6 |
| KEMAR | 8802 | 0.32 / 0.51 / 0.80 | 0.38 / 1.03 / 1.52 | 17 | 637 | 1.6 |
| a person (H3) | 2818 | 0.42 / 0.76 / 1.00 | 0.55 / 1.60 / 2.59 | 44 | 712 | 0.5 |

The KU 100's left ear against its right one with the directions mirrored: 0.26 / 0.73 / 2.89 on the own side, 0.40 / 1.13 / 3.72 on the other.

**3. Sets of fewer directions**, evenly chosen; errors at those left out (dB)

| directions | apart (°) | own side | other side | time between the ears (µs) | nearest direction: own side | other side |
|---|---|---|---|---|---|---|
| 3785 | 3 | 0.34 / 0.29 / 0.43 | 0.37 / 0.85 / 1.57 | 13 | 0.07 / 0.10 / 0.18 | 0.09 / 0.33 / 0.67 |
| 1988 | 5 | 0.32 / 0.28 / 0.41 | 0.36 / 0.88 / 1.60 | 13 | 0.12 / 0.17 / 0.27 | 0.14 / 0.49 / 0.98 |
| 996 | 6 | 0.32 / 0.28 / 0.40 | 0.35 / 0.91 / 1.65 | 13 | 0.25 / 0.32 / 0.50 | 0.28 / 0.79 / 1.48 |
| 499 | 9 | 0.33 / 0.29 / 0.42 | 0.36 / 0.98 / 1.78 | 13 | 0.40 / 0.53 / 0.79 | 0.45 / 1.18 / 2.01 |
| 250 | 13 | 0.51 / 0.47 / 0.64 | 0.62 / 1.53 / 2.45 | 17 | 0.53 / 0.75 / 1.18 | 0.63 / 1.81 / 2.60 |
| 100 | 20 | 0.51 / 0.56 / 1.01 | 0.55 / 1.75 / 2.53 | 15 | 0.73 / 1.18 / 1.91 | 0.91 / 2.45 / 3.48 |

**4. Ambisonics decoded for the two ears**; the engine takes order 3 with the phases kept up to 1872 Hz

| order | channels | phases kept up to (Hz) | own side (dB) | other side (dB) | time between the ears: error (µs) | correlation with a source's own filters: pink noise | white |
|---|---|---|---|---|---|---|---|
| 1 | 4 | 624 | 0.82 / 1.90 / 3.41 | 1.33 / 3.56 / 6.71 | 184 | 0.72 | 0.14 |
| 2 | 9 | 1248 | 0.80 / 1.33 / 2.37 | 1.11 / 2.72 / 5.24 | 58 | 0.77 | 0.20 |
| 3 | 16 | 1872 | 0.60 / 0.96 / 1.85 | 0.75 / 2.49 / 4.25 | 15 | 0.81 | 0.27 |
| 4 | 25 | 2496 | 0.48 / 0.94 / 1.26 | 0.51 / 2.24 / 3.68 | 10 | 0.83 | 0.32 |
| 5 | 36 | 3119 | 0.45 / 0.90 / 0.85 | 0.48 / 2.30 / 2.65 | 8 | 0.85 | 0.36 |
| 7 | 64 | 4367 | 0.42 / 1.03 / 0.74 | 0.43 / 2.39 / 2.06 | 8 | 0.89 | 0.46 |
| 3 | 16 | 1000 | 0.57 / 0.79 / 1.88 | 0.63 / 2.06 / 4.09 | 31 | 0.79 | 0.25 |
| 3 | 16 | 3000 | 0.60 / 1.58 / 1.88 | 0.76 / 3.39 / 4.08 | 15 | 0.82 | 0.27 |
| 3 | 16 | none | 0.60 / 4.62 / 6.76 | 0.76 / 6.11 / 9.58 | 15 | 0.86 | 0.32 |

(*none*: the phases are kept at all frequencies.)

**5. How alike both ears' signals are in a sound from all sides**

| octave round (Hz) | 63 | 125 | 250 | 500 | 1000 | 2000 | 4000 | 8000 |
|---|---|---|---|---|---|---|---|---|
| the head's filters | 0.96 | 0.90 | 0.64 | 0.00 | 0.02 | 0.00 | 0.00 | 0.00 |
| decoded from order 3 | 0.96 | 0.90 | 0.64 | 0.00 | 0.01 | 0.10 | 0.09 | 0.16 |
| reverb hangar, binaural | 0.94 | 0.87 | 0.58 | 0.00 | 0.01 | 0.07 | 0.07 | 0.11 |
| reverb hangar, stereo | 0.17 | 0.15 | 0.01 | 0.01 | 0.05 | 0.02 | 0.02 | 0.05 |
| reverb city, binaural | 0.95 | 0.90 | 0.62 | 0.03 | 0.06 | 0.04 | 0.08 | 0.10 |
| reverb city, stereo | 0.29 | 0.28 | 0.08 | 0.22 | 0.06 | 0.12 | 0.05 | 0.03 |
| reverb forest, binaural | 0.97 | 0.85 | 0.64 | 0.05 | 0.12 | 0.09 | 0.04 | 0.05 |
| reverb forest, stereo | 0.07 | 0.15 | 0.17 | 0.11 | 0.09 | 0.01 | 0.05 | 0.06 |

**6. White noise from six sides**: level at each ear against the sample (dB), and by how much the left ear hears it later

| panner | from | left | right | both | later (ms) |
|---|---|---|---|---|---|
| hybrid | ahead | −5.4 | −5.4 | −2.4 | 0.00 |
| hybrid | right | −16.9 | +1.6 | +1.7 | +0.39 |
| hybrid | behind | −11.3 | −11.3 | −8.3 | 0.00 |
| hybrid | left | +1.6 | −16.9 | +1.7 | −0.39 |
| hybrid | above | −5.4 | −5.4 | −2.4 | 0.00 |
| hybrid | below | −5.4 | −5.4 | −2.4 | 0.00 |
| binaural | ahead | −3.9 | −3.9 | −0.9 | 0.00 |
| binaural | right | −14.7 | 0.0 | +0.2 | +0.79 |
| binaural | behind | −8.9 | −8.9 | −5.9 | 0.00 |
| binaural | left | 0.0 | −14.7 | +0.2 | −0.79 |
| binaural | above | −5.9 | −5.9 | −2.9 | 0.00 |
| binaural | below | −10.8 | −10.8 | −7.8 | 0.00 |

![Level at one ear over frequency for a sound ahead, above and behind, with the hybrid and the binaural panner](../figures/e33_directions.png)

The largest difference of this tone, 200 Hz to 16 kHz: behind against ahead 21.2 dB, above against ahead 14.6 dB; with `hybrid` 11.7 and
0.0 dB.

Loudness of pink noise from 60 directions against `amplitude` (LU): `hybrid` +0.8 in the mean power, −0.7 to +2.3; `binaural` −0.1, −2.6
to +1.7.

**7. Cost of 20 s**

| | panner | render (s) | processor time per source and second (ms) |
|---|---|---|---|
| 16 sources near | amplitude | 0.75 | 22 |
| 16 sources near | hybrid | 0.98 | 31 |
| 16 sources near | binaural | 2.53 | 57 |
| 200 sources in the far field | amplitude | 1.68 | 3 |
| 200 sources in the far field | hybrid | 1.84 | 3 |
| 200 sources in the far field | binaural | 3.73 | 6 |

## Conclusion

- **The delay has to be taken out before anything is interpolated.** Harmonics of the measured responses fail above 8 kHz (7 dB),
  where a step to the next direction shifts the wave by a good part of a period. With the delay apart, filters of minimum phase and the
  logarithm of the magnitudes do equally well; the filters can be used as they come out.
- **Order 15 is within 0.4 dB on the ear's own side, and within 1.6 dB on the other.** Order 20 is still better, for 1.7 times as many products at
  every control point and 1.7 times the data. The next differences are larger than what it gains: those between the two ears of the same
  dummy head are 0.3 to 3.7 dB.
- **A set of 500 directions is enough**: 9° apart, it does as well as 8802. With 250 the errors grow to 0.6 dB (own side) and 2.5 dB (other side), and with 100 to
  1.0 and 2.5 dB.
- In a dense set the nearest direction's response is closer to the measurement than the harmonics are, by up to 0.2 dB on the own side and
  0.8 dB on the other. But it changes in steps while a source moves, and from 1000 directions down it loses on the own side, from 500 on both.
  The harmonics change smoothly, whatever the set.
- **Two equal ears**, the mean of left and mirrored right, differ from the measured pair above 8 kHz by 1.6 dB on the own side. A mix is then
  the same with left and right exchanged, and a source straight ahead is exactly in the middle.
- **Order 3 for the far field**: the first one whose time between the ears is right (15 µs), with errors of 0.6 to 1.9 dB on the
  own side. Order 5 halves the error above 8 kHz for 2.3 times the channels. Fitting the phases at all frequencies, as a plain decoder does, leaves errors of
  5 to 10 dB above 1.5 kHz.
- The reverberation reaches the two ears as a sound from all sides does: nearly the same below 200 Hz, independent from 500 Hz on. The
  responses for loudspeakers are independent at all frequencies, which no room does to two ears 17 cm apart.
- Ahead, above and behind differ by up to 15 and 21 dB at an ear, with notches between 7 and 9 kHz that move with the direction. In
  `hybrid`, above is the same as ahead, and behind is a level and a low-pass.
- At the side the far ear hears the sound 0.79 ms later (0.69 ms by the delay, the rest by the filters' own phase), twice as late as in
  `hybrid` with its `itd_scale` of 0.5.
- **A source costs twice as much as with `hybrid`**, near or far: 57 ms of processor time per second of a near one.

What this does not show: how it sounds. A head that is not the listener's own puts sounds in slightly wrong places, for some
listeners inside the head or behind instead of ahead, and only listening tells.

## Reproduce

```bash
.venv/bin/pip install -e '.[hrtf]'
.venv/bin/python research/experiments/scripts/e33_binaural.py     # downloads 90 MB of measurements to out/e33/
```
