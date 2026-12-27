# E36: inside or outside the head

**Question.** The first mixes with `panner = "binaural"` ([E33](E33-binaural.md)) sounded good on good headphones, "but not amazingly 3D-ish". The
filters were right, so what is missing? The answer is behind the [model](../models/binaural.md#inside-or-outside-the-head) and
[ADR 0027](../../docs/adr/0027-the-room-on-headphones.md).

## Setup

`e36_outside_the_head.py`.

What separates sounds inside from those outside the head in published tests is reverberation that differs between the ears, and above 1 kHz
the movement of their level difference goes with the answers (review by Best et al. 2020). It is measured here as in the model of Li et al.
2018 described there: the standard deviation of the level difference over windows of 20 ms, in bands of the ear's width, as a mean over the
bands above 1 kHz. The coherence of both ears over the same bands is the second number: 1 when both hear the same. The sound is pink noise.

1. **How dry is the mix?** The level of the direct sound above the reverberation 2.5 m away, for the presets as they are in the place, and
   10 dB drier as in all mixes so far ([E25](E25-reverb-balance.md)).
2. **What a room does.** Two rooms of the size and reverberation time that Hoppe et al. 2024 used, where listeners heard 3 % of the sounds
   inside the head. All reflections from their mirror images (Eyring's absorption, the same on all walls), each one through the
   filters of the KU 100 that `binaural` has. The listener is off the middle.
3. **What the engine does**, for `binaural` and `hybrid`, with sources 2.5 m ahead, to the side and behind, in `livingroom`: without reverberation, as
   in a mix, 5 dB more and 10 dB more.
4. **Other environments**, source ahead.

## Results

Output of `e36_outside_the_head.py`.

**1. Direct sound above the reverberation, 2.5 m away, 500 Hz to 2 kHz (dB)**

| environment | equally loud at (m) | in the place | in a mix |
|---|---|---|---|
| `livingroom` | 3.7 | +3.5 | +13.5 |
| `room` | 2.0 | −2.0 | +8.0 |
| `wooden_smallroom` | 1.4 | −5.1 | +4.9 |
| `bathroom` | 0.6 | −13.1 | −3.1 |
| `stoneroom` | 1.7 | −3.6 | +6.4 |
| `hangar` | 1.1 | −7.4 | +2.6 |
| `city_streets` | 16.8 | +16.5 | +26.5 |
| `forest` | 6.0 | +7.6 | +17.6 |

**2. Pink noise ahead in two rooms, through the head; above 1 kHz**

| room | size (m) | reverberation (s) | distance (m) | direct above reflections (dB) | level difference moves by (dB) | coherence |
|---|---|---|---|---|---|---|
| small | 5 × 8 × 2.5 | 0.4 | 1.0 | −1.6 | 1.79 | 0.67 |
| small | 5 × 8 × 2.5 | 0.4 | 2.5 | −9.3 | 2.13 | 0.48 |
| small | 5 × 8 × 2.5 | 0.4 | 5.0 | −14.3 | 2.22 | 0.41 |
| large | 10 × 16 × 4 | 1.2 | 1.0 | +0.3 | 1.56 | 0.76 |
| large | 10 × 16 × 4 | 1.2 | 2.5 | −7.3 | 2.00 | 0.57 |
| large | 10 × 16 × 4 | 1.2 | 5.0 | −13.1 | 2.04 | 0.54 |

**3. Renders, 2.5 m away, `livingroom`; above 1 kHz: direct above reverberation (dB) / level difference moves by (dB) / coherence**

| panner | source | none | as in a mix | +5 dB | +10 dB, as in the place |
|---|---|---|---|---|---|
| `binaural` | ahead | – / 0.00 / 1.00 | +21.2 / 0.47 / 0.98 | +16.2 / 0.80 / 0.95 | +11.2 / 1.22 / 0.87 |
| `binaural` | 30° right | – / 0.23 / 0.88 | +22.5 / 0.73 / 0.85 | +17.5 / 1.10 / 0.79 | +12.5 / 1.53 / 0.67 |
| `binaural` | right | – / 0.46 / 0.62 | +23.0 / 1.03 / 0.57 | +18.0 / 1.44 / 0.49 | +13.0 / 1.84 / 0.38 |
| `binaural` | behind | – / 0.00 / 1.00 | +18.4 / 0.53 / 0.98 | +13.4 / 0.88 / 0.94 | +8.4 / 1.35 / 0.84 |
| `hybrid` | ahead | – / 0.00 / 1.00 | +21.2 / 0.47 / 0.98 | +16.2 / 0.79 / 0.95 | +11.2 / 1.24 / 0.87 |
| `hybrid` | 30° right | – / 0.06 / 0.97 | +22.9 / 0.75 / 0.93 | +17.9 / 1.16 / 0.86 | +12.9 / 1.60 / 0.74 |
| `hybrid` | right | – / 0.14 / 0.85 | +25.0 / 1.06 / 0.76 | +20.0 / 1.49 / 0.66 | +15.0 / 1.86 / 0.52 |
| `hybrid` | behind | – / 0.00 / 1.00 | +19.2 / 0.58 / 0.98 | +14.2 / 0.96 / 0.93 | +9.2 / 1.43 / 0.82 |

![The movement of the level difference between the ears against the level of the direct sound above the
reverberation](../figures/e36_outside_the_head.png)

**4. `binaural`, ahead, 2.5 m away, other environments; as in (3)**

| environment | as in a mix | +5 dB | +10 dB, as in the place |
|---|---|---|---|
| `livingroom` | +21.2 / 0.47 / 0.98 | +16.2 / 0.80 / 0.95 | +11.2 / 1.22 / 0.87 |
| `room` | +10.5 / 1.09 / 0.90 | +5.5 / 1.63 / 0.75 | +0.5 / 2.07 / 0.52 |
| `wooden_smallroom` | +9.7 / 1.31 / 0.86 | +4.7 / 1.79 / 0.69 | −0.3 / 2.12 / 0.48 |
| `bathroom` | +0.6 / 2.02 / 0.53 | −4.4 / 2.24 / 0.33 | −9.4 / 2.34 / 0.22 |
| `stoneroom` | +8.0 / 1.34 / 0.85 | +3.0 / 1.88 / 0.67 | −2.0 / 2.25 / 0.43 |
| `hangar` | +7.5 / 1.53 / 0.80 | +2.5 / 1.98 / 0.60 | −2.5 / 2.23 / 0.38 |
| `city_streets` | +27.6 / 0.16 / 1.00 | +22.6 / 0.28 / 0.99 | +17.6 / 0.50 / 0.98 |
| `forest` | +22.1 / 0.38 / 0.99 | +17.1 / 0.65 / 0.97 | +12.1 / 1.07 / 0.91 |

**By ear**, on headphones (one listener): a drone that flies round the head 2.5 m away in `livingroom`, equally loud with the reverberation
as in a mix, 5 dB and 10 dB more. The last one was best.

## What to take from it

- **Without reverberation, ahead and behind are the same signal at both ears** (0.00 dB, coherence 1.00), with either panner. The head's
  filters give such a sound another colour, and nothing that puts it outside the head.
- **The mix was too dry for headphones.** In `room` with the 10 dB less of a mix the level difference moves by 1.1 dB, at the level of the place by
  2.1 dB, and in the two computed rooms at that distance by 2.0 and 2.1 dB. So the presets do what real rooms do, once they are as loud.
- **The 10 dB come from comparisons with the other panners**, in film scenes. They say nothing about this one. With `binaural` they are gone.
- **Presets differ.** `livingroom` is damped above a few kHz (`gain_hf` 0.001), so its direct sound stays 11 dB above the reverberation there and the
  difference moves by 1.2 dB. Rooms with hard walls reach 2.1 to 2.3 dB.
- **Outdoors little helps.** In `city_streets` the coherence is 0.98 at the level of the place. That is right, as so little comes back, and
  it means that a close source ahead may stay in the head there.
- `hybrid` gets the same from the room as `binaural`: what differs between them is the direct sound.
