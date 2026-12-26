# E22: level of a moving source

**Question.** Until 0.1.3 a pass changed the pitch, but its level followed the distance alone. How far is that
from the sound field of a moving source, does the new level change ([model](../models/source-motion.md)) reach it, and
does the change bring artefacts of its own?

## Setup

The reference is exact: a point source (a monopole with a prescribed volume flow) on a straight line at constant
speed, whose emission time has a closed form. Its pressure is the time derivative of the potential at the
listener, taken numerically and with the near field. At rest the same source gives the sample at 1 m.

The engine renders the same pass from a scene file, with `ref_distance` 1 m, no air absorption, the amplitude panner
and no culling. A sine and a cosine rendered separately give the envelope without filtering. The pass is 6 s
after the first frame, so that everything heard was emitted in the baked range.

## Results

Output of `e22_source_motion.py`.

**1. Level of the engine minus the exact field**, from 1.2 s before to 2.2 s after the pass (dB)

| Pass | Mach | Hz | no level change | 1 / (1 − M) | 1 / (1 − M)², the engine's |
|---|---|---|---|---|---|
| car, 30 m/s, 4 m beside | 0.09 | 200 | −1.58 to +1.45 | −0.79 to +0.73 | 0.00 |
| the same | 0.09 | 1000 | −1.58 to +1.45 | −0.79 to +0.73 | 0.00 |
| train, 80 m/s, 10 m | 0.23 | 200 | −4.60 to +3.63 | −2.30 to +1.82 | 0.00 |
| racer, 170 m/s, 8 m | 0.50 | 200 | **−11.89 to +6.99** | −5.94 to +3.50 | −0.01 to +0.01 |
| the same | 0.50 | 1000 | −11.89 to +6.99 | −5.94 to +3.49 | −0.02 to +0.01 |
| jet, 250 m/s, 100 m | 0.73 | 200 | **−22.49 to +9.16** | −11.24 to +4.58 | 0.00 |

![A racer at 170 m/s: the engine lies on the exact field; without the level change the approach is too quiet and the departure too loud](../figures/e22_source_motion.png)

**2. The level change** (dB). "Radiated energy" is integrated over all directions, per second of the source; the
reverb send should follow it.

| Source | Mach | ahead | behind | contrast | reverb send | radiated energy |
|---|---|---|---|---|---|---|
| walking, 1.5 m/s | 0.004 | +0.1 | −0.1 | 0.2 | +0.00 | +0.00 |
| cycling, 8 m/s | 0.023 | +0.4 | −0.4 | 0.8 | +0.00 | +0.00 |
| car in town, 14 m/s | 0.041 | +0.7 | −0.7 | 1.4 | +0.01 | +0.01 |
| car, 30 m/s | 0.087 | +1.6 | −1.5 | 3.0 | +0.07 | +0.07 |
| train, 80 m/s | 0.233 | +4.6 | −3.6 | 8.3 | +0.49 | +0.49 |
| racer, 170 m/s | 0.496 | +11.9 | −7.0 | 18.9 | +2.45 | +2.45 |
| jet, 250 m/s | 0.729 | +22.7 | −9.5 | 32.2 | +6.58 | +6.58 |

**3. Shape of a pass.** Loudest moment against the arrival of the sound emitted beside the listener, and the
time before and after it within 10 dB

| Pass | without: loudest | rise | fall | with: loudest | rise | fall |
|---|---|---|---|---|---|---|
| car, 30 m/s, 4 m beside | 0 ms | 0.374 s | 0.425 s | −23 ms | 0.422 s | 0.371 s |
| racer, 170 m/s, 8 m | 0 ms | 0.090 s | 0.191 s | **−39 ms** | 0.153 s | 0.073 s |
| jet, 250 m/s, 100 m | 0 ms | 0.569 s | 1.830 s | **−427 ms** | 1.083 s | 0.385 s |

Without the level change a fast pass jumps out and fades slowly, the wrong way round. With it the pass
swells and is cut off.

**4. A source that stops dead** 10 m away: highest output above 800 Hz against its tone of 100 Hz (dB)

| Speed | no level change | level change stepped | averaged over 10 ms, the engine's |
|---|---|---|---|
| 15 m/s | −75.6 | −48.4 | −70.2 |
| 50 m/s | −64.0 | −36.4 | −58.6 |
| 170 m/s | −46.5 | −18.7 | −37.8 |

A stop within one frame is an animator's shortcut, and the step of the gain would be heard as a click. Averaging
the Mach number over 11 control points takes 19 to 22 dB off it.

**5. Side finding: the seam of seamless loops.** The first run of table 1 showed single samples up to 0.36 dB
off, once per second: the seam of the test loops. A loop with `loop_crossfade` 0 was resampled as a sound of its
own, with silence around it, and the resampler's filter rang into both ends. Highest deviation from a pure tone (dB)

| Tone | resampled as a sound of its own (until 0.1.3) | resampled as a cycle, the engine's |
|---|---|---|
| 200 Hz | −62 | −148 |
| 1 kHz | −48 | −147 |
| 5 kHz | **−34** | −147 |

## Conclusion

- The level change is exact for the source it models, to 0.02 dB, up to Mach 0.73 (above Mach 1: [E30](E30-faster-than-sound.md)). The largest physical error of
  a pass was its absence: 3 dB from before to after the pass for a car, 19 dB for the podracers.
- Exponent 1 would halve the error; the exponent is a statement about the source, not about the wave equation
  ([choices](../models/source-motion.md#choices)).
- The gain of the reverb send, `1 / (1 − M²)`, is the radiated energy.
- Seamless loops are resampled as cycles ([loops](../models/loops-and-one-shots.md)).

## Reproduce

```bash
.venv/bin/python research/experiments/scripts/e22_source_motion.py
```
