# E25: the balance of direct sound and reverberation

**Question.** In a room, how much louder the direct sound is than the reverberation depends on the
distance and on the room, not on how loud the source is. Does the engine's send keep to that? Are the
EFX presets as reverberant as the places they are named after? And should a mix be? All three are behind
[ADR 0017](../../docs/adr/0017-reverb-send-by-sound-power.md) ([model](../models/reverb.md)).

## Setup

`e25_reverb_balance.py`:

1. Band-limited noise (500 Hz to 2 kHz) 20 m from the listener in `concerthall`, with reference
   distances from 1 to 30 m, no air absorption: the level of the direct sound against that of the
   reverb return, under the send laws `revised` and `power`.
2. The critical distance of every preset (where reverberation and direct sound are equally loud) in
   closed form, from its gains and decay times, against the energy of its synthesized response.
3. Measured places: the survey of Traer and McDermott (`traer2016`), 270 impulse responses recorded
   where people spend their days. For each one the energy between 500 Hz and 2 kHz that comes later
   than 10 ms, against that of the direct sound (3 ms before to 4 ms after the peak), and the distance
   at which both would be equal, from the 1.5 m between loudspeaker and recorder.
4. The same for the presets, by kind of place. The interval of the medians comes from drawing kinds
   and recordings again, 4000 times.
5. The critical distances that mixes come down to which were made and accepted by ear under the old law.
6. A listening comparison of two film scenes, each with the film's old mix (A), with the balance of the
   place (B) and with less reverb (C), equally loud, switched every 10 s (city) and 6.4 s (race). One
   listener.

What limits the comparison: the survey's loudspeaker is directional, so its direct sound is stronger
and the places look drier than they are. That holds indoors and outdoors alike and cancels in the
difference between the two. Reflections within the first 10 ms, the ground above all, are counted
neither way. Most kinds of place have few recordings.

## Results: the send law

Direct sound and reverb return at 20 m in `concerthall` (dBFS), and their difference (dB):

| ref_distance (m) | revised: direct | reverb | difference | power: direct | reverb | difference |
|---|---|---|---|---|---|---|
| 1 | -62.1 | -42.4 | -19.7 | -62.1 | -52.3 | -9.8 |
| 3 | -52.5 | -42.4 | -10.1 | -52.5 | -42.7 | -9.8 |
| 8 | -44.0 | -42.4 | -1.6 | -44.0 | -34.2 | -9.8 |
| 30 | -36.0 | -42.4 | +6.3 | -36.0 | -26.2 | -9.8 |

The old law gives four sources at the same place four different rooms, 26 dB apart. With `power` the
balance is the same for all, also where the source is nearer than its reference distance (30 m). It is
10 dB drier than the hall itself, for the reason given below (results: mixes).

## Results: closed form

113 presets: mean −0.08 dB, standard deviation 0.39 dB, largest difference `paddedcell` −2.4 dB. The
scatter is that of one realization of the noise: the shorter the response, the larger.

## Results: presets and places

![Critical distances of measured places and of the presets](../figures/e25_reverb_balance.png)

| | place | n | measured, median (m) | 10 to 90 % | presets, by their gains (m) | preset wetter by (dB) |
|---|---|---|---|---|---|---|
| indoors | living room | 8 | 3.9 | 2.6 to 5.6 | 3.7 | +0.4 |
| indoors | bedroom | 11 | 2.5 | 1.5 to 11.0 | 2.0 | +2.0 |
| indoors | bathroom | 10 | 1.4 | 0.7 to 3.3 | 0.6 | +7.8 |
| indoors | classroom | 36 | 4.3 | 2.2 to 9.6 | 1.0 | +12.7 |
| indoors | hallway | 17 | 3.1 | 1.8 to 8.6 | 1.1 | +9.0 |
| indoors | gym | 1 | 2.2 | 2.2 to 2.2 | 3.3 | -3.8 |
| indoors | swimming pool | 1 | 4.0 | 4.0 to 4.0 | 2.4 | +4.6 |
| indoors | auditorium | 1 | 3.9 | 3.9 to 3.9 | 2.4 | +4.4 |
| indoors | library | 1 | 7.6 | 7.6 to 7.6 | 2.4 | +9.8 |
| indoors | gallery | 2 | 2.8 | 2.5 to 3.1 | 3.0 | -0.8 |
| indoors | underground station | 2 | 1.0 | 0.8 to 1.2 | 1.7 | -4.4 |
| indoors | car | 2 | 7.9 | 6.4 to 9.7 | 1.2, 1.9, 1.1 | +15.3 |
| open air | street | 29 | 17.2 | 11.0 to 33.9 | 12.7, 6.7, 4.4 | +7.6 |
| open air | campus, courtyard | 8 | 19.1 | 11.7 to 29.0 | 2.7, 3.6, 5.1, 4.0 | +14.1 |
| open air | yard, driveway | 9 | 14.1 | 5.8 to 64.0 | 2.1 | +16.7 |
| open air | field | 4 | 22.8 | 15.1 to 29.9 | 15.2, 3.0 | +10.6 |
| open air | forest | 8 | 11.4 | 7.9 to 14.1 | 2.4 | +13.5 |

- Indoors the presets are wetter than the places by 4.5 dB in the median of 12 kinds (95 %: −0.2 to
  9.7). Living room, bedroom, gym and gallery fit within 4 dB; classroom, library and car do not.
- In the open air they are wetter by 13.5 dB in the median of 5 kinds (95 %: 7.6 to 16.7).
- The open air stands apart from the rooms by 9.0 dB (95 %: 0.9 to 13.8), a factor of 2.8 in distance.
  The engine takes 2.5 (8 dB). The interval is wide, and the factor is one for the whole group: the
  presets of single places are not fitted.

All open-air recordings and presets, whatever they are called (critical distance, m):

| | n | 10 % | median | 90 % |
|---|---|---|---|---|
| measured | 68 | 7.9 | 14.6 | 41.5 |
| presets, by their gains | 23 | 2.2 | 4.4 | 7.4 |
| presets, in the engine | 23 | 5.4 | 11.0 | 18.5 |

The presets in the last row are at the level of the place, without the 10 dB of the mix.

## Results: mixes

Critical distances (m) that the balance of mixes made under the old law comes down to, against those of
their places by the presets:

| sounds | reverb | ref_distance (m) | send (dB) | of the mix | of the place | drier by (dB) |
|---|---|---|---|---|---|---|
| race, engines | outdoors_deepcanyon | 4 | -7 | 30 | 8.5 | +11.1 |
| race, bass | outdoors_deepcanyon | 12 | -25 | 725 | 8.5 | +38.6 |
| city, cars | city_streets | 8 | 0 | 54 | 16.8 | +10.1 |
| city, lights | city_streets | 3 | 0 | 20 | 16.8 | +1.6 |
| showcase, a ball in a living room | livingroom | 3 | 0 | 11 | 3.7 | +9.5 |
| showcase, in a gym | sport_gymnasium | 3 | 0 | 10 | 3.3 | +9.5 |
| showcase, in a church | chapel | 3 | 0 | 7 | 2.2 | +9.5 |

The listening comparison, critical distances (m) of the versions:

| scene | reverb | B, the place | C, chosen | drier by (dB) |
|---|---|---|---|---|
| city | city_streets | 16.8 | 53 | +10.0 |
| race, swamp | outdoors_valley | 9.2 | 60 | +16.3 |

The version with the balance of the place was not chosen in either scene, and nothing that was accepted
by ear is as wet as its place. The main sounds are 9.5 to 16 dB drier, in rooms as in the open air; the
engine takes 10 dB. Why less reverberation than in reality is right for a mix was not tested. The number
rests on one listener, two films, three showcase clips and no version between B and C. By a listening
test with 80 music mixes (`deman2017`, [papers](../papers/README.md), only its abstract read) an amount
that everybody prefers is unlikely to exist, limits on both sides do. So the control matters more than
its starting value (`reverb_critical_m`, `reverb_send_db`).

## What to take from it

- Reference distance and reverberation belong apart: one says how loud a thing is, the other where
  it is.
- The gains of the EFX presets describe rooms about right and open-air places too reverberant.
- A mix takes less reverberation than the place has, 10 dB here. That is taste, so it stays apart from
  the measured factors.
- Where a mix should be drier or wetter than the place, the critical distance is the number to set: it
  can be read off the picture.

## Reproduce

The first run downloads the survey (11.7 MB) to `out/e25/`; `--survey FILE` takes a zip that is already
there. Without it only parts 1, 2 and 5 can be computed.

```bash
.venv/bin/python research/experiments/scripts/e25_reverb_balance.py
```
