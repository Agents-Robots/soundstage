# E32: ambisonic output for 360° videos

**Question.** In a 360° video the viewer turns the head, so the file has to hold where every sound comes from. SoundStage writes it in
ambisonics (AmbiX). Are sounds where the picture has them? How exactly does each order tell directions, and what does it
cost? Is the mix as loud as in stereo, and its reverberation as strong? The answers are behind the choices in [ambisonics](../models/ambisonics.md).

## Setup

`e32_ambisonics.py`. Part 2 needs Blender.

1. The harmonics of 2000 random directions against those of scipy (`sph_harm_y`), brought to the real form and the
   normalization of AmbiX (SN3D). Then a tone rendered from 100 random directions, 10 m away, at order 1. Its direction is read from the file, as
   the mean of W times X, Y and Z, and its level from W, against the stereo render with the `amplitude` panner.
2. Twelve glowing balls all around a panoramic camera that is turned about three axes by 70°, 25° and 130°. Blender renders the
   panorama (equirectangular, Cycles), bakes the scene, and each ball's sound is rendered alone. Where a ball is seen is
   the centre of its light in the picture; where it is heard is read from the file as in part 1.
3. For each order: the level at which loudspeakers all around play a single source, over their angle from it, with the decoder weights
   that bundle the energy most (max r_E). *Beam*: the full width at −3 dB. *Spread*: `acos |r_E|`, the angle by which the energy is
   spread around the source. Then the time and the memory for a render of 8 s with 800 moving sources, 24 of them near, and the reverb
   `forest`: the faster of two runs, on 24 cores.
4. The impulse responses of all presets, as synthesized for stereo and for order 2. Their energy from 500 Hz to 2 kHz against the
   one that the preset's gains and decay times give, their whole energy against each other, the share of every channel, and how alike the channels
   are (correlation).
5. Noise without a place (`spatial=False`), with left and right related in five ways. Decoded to stereo as RFC 8486 says
   (`(W + Y) / 2`, `(W − Y) / 2`), and the loudness of W against that of the stereo mix.

## Results

Output of `e32_ambisonics.py`.

**1. Directions and levels**

The harmonics up to order 7 differ from scipy's by at most 7 · 10⁻¹⁵. The rendered sources are off by at most 1.5 · 10⁻¹⁴ degrees, and W has the
level of the stereo mix to 0.0000 dB.

**2. Seen and heard**, in a panorama of 1024 × 512 pixels (0.35° each)

| lamp | seen at: azimuth (°) | elevation (°) | heard at: azimuth (°) | elevation (°) | apart (°) |
|---|---|---|---|---|---|
| 1 | +130.8 | +35.0 | +130.8 | +35.0 | 0.000 |
| 2 | −131.6 | +68.2 | −131.6 | +68.2 | 0.000 |
| 3 | +67.4 | +23.1 | +67.4 | +23.1 | 0.001 |
| 4 | −179.9 | +7.4 | −179.9 | +7.4 | 0.003 |
| 5 | −27.4 | +43.8 | −27.4 | +43.8 | 0.002 |
| 6 | +100.8 | −24.1 | +100.8 | −24.1 | 0.001 |
| 7 | −120.3 | +8.3 | −120.3 | +8.3 | 0.000 |
| 8 | +13.4 | −3.1 | +13.4 | −3.1 | 0.003 |
| 9 | +170.5 | −50.4 | +170.5 | −50.4 | 0.001 |
| 10 | −64.4 | −4.7 | −64.4 | −4.7 | 0.003 |
| 11 | +28.4 | −56.5 | +28.4 | −56.5 | 0.002 |
| 12 | −96.2 | −54.1 | −96.2 | −54.1 | 0.001 |

![Lamps in a panorama rendered by Blender, and crosses where the sound file points to](../figures/e32_panorama.png)

**3. Orders**

| order | channels | beam, −3 dB (°) | spread (°) | MB per minute | render (s) | memory (GB) |
|---|---|---|---|---|---|---|
| stereo | 2 | – | – | 23 | 3.9 | 2.1 |
| 1 | 4 | 115 | 55 | 46 | 3.8 | 2.2 |
| 2 | 9 | 74 | 39 | 104 | 4.6 | 2.4 |
| 3 | 16 | 56 | 31 | 184 | 5.3 | 3.1 |
| 5 | 36 | 37 | 21 | 415 | 9.6 | 4.0 |
| 7 | 64 | 28 | 16 | 737 | 16.3 | 5.8 |

![Level of one source over the angle from it, for orders 1, 3 and 7](../figures/e32_orders.png)

**4. Reverberation, 113 presets**

|  | mean (dB) | standard deviation | lowest | highest |
|---|---|---|---|---|
| stereo: 500 Hz to 2 kHz against the preset's gains and decay times | +0.08 | 0.39 | −0.86 | +2.45 |
| W: the same | +0.03 | 0.48 | −1.67 | +2.75 |
| W against stereo, all frequencies | +0.00 | 0.08 | −0.42 | +0.36 |

| degree | a sound from all sides has (dB re W) | mean over presets and channels | standard deviation |
|---|---|---|---|
| 1 | −4.77 | −4.78 | 0.41 |
| 2 | −6.99 | −7.01 | 0.51 |

The largest correlation between two channels of a preset is 0.12 in the median and 0.71 at most. After the early reflections it is 0.03, and above 0.1
in 4 presets.

**5. A stereo sound without a place**

| left and right | played back in stereo: largest difference | loudness of W against stereo (LU) |
|---|---|---|
| the same left and right | 0 | +3.01 |
| independent | 0 | −0.01 |
| left only | 0 | 0.00 |
| half of each (correlation 0.5) | 0 | +1.76 |
| opposite | 0 | silent |

## Conclusion

- Sounds are where Blender's panorama shows them, to a hundredth of a pixel, with the camera turned in any way. The file and the picture
  use the same axes; nothing has to be turned in the player.
- Order 1, all that YouTube takes, plays a source over a third of the way around the listener: left, right, front and back are told
  apart, a door from the window beside it is not. Order 3 halves that for four times the data and 1.4 times the time;
  order 7 halves it again for 16 times the data and four times the time.
- Order 1 costs no more time than stereo: each source is read once from its delay line instead of once per ear, and has no head-shadow filters.
- The reverberation has the energy that it has in stereo, comes evenly from all directions, and the critical distance measured on W is right.
  The early reflections of a preset are few (16 to 48), so its channels are not independent there; they shouldn't be, since each reflection has a
  direction.
- Music laid under a scene comes back unchanged from a player that makes stereo of the file. Its loudness, measured on W, is up to 3 LU higher
  than in stereo, the more alike left and right are: W is what meets at the listener from both sides, which adds up for equal signals. A
  difference signal alone vanishes from W and is not measured at all.

What this does not show: how it sounds. The decoder of the player, its head-related filters and the headphones decide that, and
no player was tested here.

## Reproduce

```bash
.venv/bin/python research/experiments/scripts/e32_ambisonics.py     # part 2 with Blender on PATH
```
