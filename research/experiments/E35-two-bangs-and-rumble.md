# E35: how a sonic boom sounds near the ground

**Question.** The boom of [E30](E30-faster-than-sound.md) has the pressure and the duration of a real one, and still was judged by ear as
"a bit too crisp": real booms sound more like thunder, and are heard as two bangs. What is missing: how steep
are the shocks that arrive near the ground, what comes behind them, how far apart are they, and how much of what is heard at the cone is the
engine? The answers are behind the [model](../models/supersonic.md) and [ADR 0026](../../docs/adr/0026-two-bangs-and-rumble.md).

## Setup

`e35_two_bangs_and_rumble.py`.

1. **Rise times** from 10 to 90 % of the shock, read from two published figures: aircraft (figure 22 of the SonicBAT report, which collects
   flights of the 1960s; areas from the shortest to the longest time) and rocket sleds on the ground (figure 23 of Reed 1974). A line
   through the geometric means on logarithmic axes, against the engine's law and against a steady shock in calm air (PCBoom: 1 ms at 1
   lb/ft²), which the engine had before.
2. **The rumble** behind a shock: its rms over 100 seeds against Crow's law, `(t_c / t)^(7/12)`, its octaves, and whether it is the same at
   two sample rates.
3. **The time between the shocks** as it follows from length, speed and distance (Carlson 1978), and what the engine makes of it by default.
4. **The engine's own sound at the cone.** The noise of a small moving source goes with the 4th power of the Doppler factor `1/|1 − M_r|`,
   that of a real jet with less: on an F-15 in flight, up to Mach 0.77 and down to 35° off its nose, 1 for the mixing noise and 2.6 for the
   shock noise (Norum et al. 2004). The energy that arrives per millisecond after the cone, for each power, from a source 15 m long. The
   measured ones are held at the smallest factor of the measurement, 0.37; beyond that nobody knows.
5. **The mix**: a fighter 15 m long passes at Mach 1.5, 150 m beside the listener, with the starter sound `jet`, `boom_db` 6 (hard ground
   doubles the pressure), no reverb. As before (steep shocks, no rumble, level of a source up to +24 dB), now with the computed gap, and now
   by default.
6. **Two recordings**, only measured, nothing of them is kept: the two booms of an F-18 from high up, in a film by NASA about its flights
   CarpetDIEM 3, and the landing of the Space Shuttle, STS-116. Microphones and their gain are unknown, so only what happens over time and
   roughly the octaves can be compared.

## Results

Output of `e35_two_bangs_and_rumble.py`.

**1. Rise time (ms), 10 to 90 %: lines through the readings**

|  | power of the pressure | 20 Pa | 55 Pa | 575 Pa | 1600 Pa |
|---|---|---|---|---|---|
| aircraft | −1.32 | 11.05 | 2.92 | 0.13 | 0.03 |
| sleds | −0.37 | 14.20 | 9.81 | 4.15 | 2.86 |
| both | −0.35 | 7.05 | 4.95 | 2.18 | 1.53 |
| **engine** | −0.35 | 3.56 | 2.50 | 1.10 | 0.77 |
| steady shock | −1.00 | 5.26 | 1.91 | 0.18 | 0.07 |

|  | pressure (Pa) | measured (ms) | engine | steady shock |
|---|---|---|---|---|
| aircraft | 575 | 0.05 to 0.35 | 1.10 | 0.18 |
| aircraft | 68 | 0.5 to 3.5 | 2.32 | 1.55 |
| aircraft | 68 | 2 to 6 | 2.32 | 1.55 |
| aircraft | 35 | 3 to 13 | 2.93 | 3.01 |
| aircraft | 20 | 5 to 20 | 3.56 | 5.26 |
| sled | 35 | 10 | 2.93 | 3.01 |
| sled | 100 | 4 to 20 | 2.03 | 1.05 |
| sled | 300 | 6 | 1.38 | 0.35 |
| sled | 700 | 4 | 1.03 | 0.15 |
| sled | 1000 | 1.5 to 6 | 0.91 | 0.11 |
| sled | 4000 | 2 | 0.56 | 0.03 |

![Rise times, the rumble's level over time, and the boom in the mix before and now](../figures/e35_two_bangs_and_rumble.png)

**2. The rumble behind a shock, for a wave of 120 ms: rms relative to the shock**

| durations after the shock | ms | engine (dB) | Crow's law (dB) |
|---|---|---|---|
| 0.05 | 6 | −9.6 | −7.2 |
| 0.1 | 12 | −11.9 | −10.7 |
| 0.3 | 36 | −16.9 | −16.3 |
| 1 | 120 | −23.1 | −22.4 |
| 3 | 360 | −27.9 | −28.0 |
| 10 | 1200 | −33.9 | −34.1 |
| 14 | 1680 | −36.1 | −35.8 |

Its octaves, relative to the strongest (dB):

| after the shock | 44 Hz | 88 Hz | 177 Hz | 354 Hz | 707 Hz | 1414 Hz | 2828 Hz | 5657 Hz | 11314 Hz |
|---|---|---|---|---|---|---|---|---|---|
| 0.02 to 0.1 s | 0 | −4 | −6 | −10 | −15 | −24 | −36 | −51 | −66 |
| 0.1 to 0.3 s | 0 | −3 | −6 | −13 | −23 | −37 | −52 | −67 | −82 |
| 0.5 to 1 s | 0 | −4 | −13 | −25 | −39 | −54 | −69 | −85 | −100 |
| 1.2 to 2 s | 0 | −8 | −19 | −33 | −48 | −63 | −78 | −93 | −108 |

At 48 and at 96 kHz it is the same, to 3 · 10⁻¹⁶ of the shock.

**3. Time between the shocks**

| What | Mach | Pa | computed (ms) | default (ms) | rise, 10 to 90 % (ms) | heard for (s) |
|---|---|---|---|---|---|---|
| fighter, 15 m, 150 m beside | 1.5 | 1612 | 31.9 | 120 | 0.77 | 2.5 |
| the same, 1 km | 1.5 | 389 | 51.3 | 120 | 1.3 | 2.5 |
| the same, 10 km | 1.5 | 69 | 91.2 | 120 | 2.3 | 2.5 |
| airliner, 62 m, 16 km | 2 | 157 | 286 | 286 | 1.7 | 5.9 |
| spaceship, 37 m, 200 m | 1.5 | 2557 | 67.5 | 120 | 0.65 | 2.5 |
| rocket, 2 m, 50 m | 2 | 905 | 5.14 | 5.14 | 0.56 | 0.11 |
| rifle bullet, 0.07 m, 5 m | 2.4 | 436 | 0.236 | 0.236 | 0.026 | 0.0048 |

**4. The engine's sound after the cone (dB), against a source at rest where the cone comes from**

|  | power of the Doppler factor | 0 to 10 ms | 20 | 40 | 80 | 160 | 300 ms |
|---|---|---|---|---|---|---|---|
| mixing noise, F-15 | 1 | 0 | +7 | +7 | +5 | +3 | +1 |
| Tam's theory of shock noise | 2 | +4 | +11 | +11 | +8 | +4 | 0 |
| shock noise, F-15 | 2.6 | +7 | +14 | +13 | +9 | +5 | +1 |
| small source, at most +24 dB: before | 4 | +20 | +25 | +22 | +15 | +9 | +5 |
| small source, at most +12 dB: **engine** | 4 | +8 | +15 | +15 | +10 | +6 | +3 |

**5. The mix: peak (dBFS), and level (dBFS) in steps of 20 ms from the first shock on**

|  | peak | 0 | 20 | 40 | 60 | 80 | 100 | 120 | 140 | 160 | 180 | 200 | 220 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| before, engine alone | −16.0 | −47 | −27 | −30 | −35 | −38 | −39 | −43 | −43 | −41 | −45 | −46 | −48 |
| before | −12.3 | −26 | −24 | −30 | −35 | −38 | −39 | −43 | −43 | −41 | −45 | −46 | −48 |
| engine alone | −24.7 | −59 | −37 | −36 | −38 | −40 | −43 | −46 | −46 | −43 | −48 | −48 | −50 |
| gap as computed | −14.8 | −26 | −26 | −35 | −37 | −40 | −40 | −43 | −44 | −42 | −45 | −46 | −46 |
| **default** | −14.5 | −22 | −27 | −32 | −32 | −26 | −22 | −30 | −39 | −37 | −39 | −41 | −40 |

Octaves of the first 0.3 s, relative to the strongest (dB):

|  | 44 Hz | 88 Hz | 177 Hz | 354 Hz | 707 Hz | 1414 Hz | 2828 Hz | 5657 Hz | 11314 Hz |
|---|---|---|---|---|---|---|---|---|---|
| before, engine alone | −9 | −3 | 0 | −2 | −2 | −5 | −10 | −24 | −50 |
| before | −2 | −1 | 0 | −2 | −3 | −6 | −10 | −22 | −40 |
| engine alone | −3 | −2 | 0 | 0 | −1 | −6 | −11 | −25 | −51 |
| gap as computed | 0 | −1 | −3 | −2 | −6 | −10 | −16 | −23 | −33 |
| **default** | 0 | −1 | −2 | −6 | −8 | −13 | −18 | −29 | −40 |

In the default mix (30 to 400 Hz, rms over 10 ms) there are two bangs 119 ms apart, and the level between them falls by 22 dB.

**6. Booms from high up, above 60 Hz: level (dB, relative to the peak) in steps of 50 ms from the first shock on**

|  | 0 | 50 | 100 | 150 | 200 | 250 | 300 | 350 | 400 | 450 | 500 | 550 | 600 | 650 | 700 | 750 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| F-18 (NASA) | −11 | −11 | −22 | −12 | −12 | −22 | −26 | −30 | −32 | −34 | −34 | −33 | −33 | −41 | −38 | −38 |
| Space Shuttle | −10 | −14 | −13 | −14 | −15 | −14 | −19 | −14 | −17 | −17 | −20 | −20 | −18 | −18 | −17 | −21 |
| engine, shocks 0.15 s apart | −14 | −25 | −28 | −14 | −24 | −28 | −29 | −30 | −31 | −32 | −33 | −34 | −33 | −34 | −35 | −37 |
| engine, 0.5 s | −12 | −23 | −27 | −28 | −27 | −30 | −32 | −31 | −30 | −32 | −12 | −22 | −25 | −27 | −26 | −29 |

Octaves of their first 0.3 s, relative to the strongest (dB):

|  | 44 Hz | 88 Hz | 177 Hz | 354 Hz | 707 Hz | 1414 Hz | 2828 Hz | 5657 Hz | 11314 Hz |
|---|---|---|---|---|---|---|---|---|---|
| F-18 (NASA) | −11 | 0 | −1 | −6 | −8 | −21 | −38 | −42 | −44 |
| Space Shuttle | −2 | 0 | −3 | −12 | −18 | −23 | −30 | −35 | −37 |
| engine, shocks 0.15 s apart | −2 | 0 | −4 | −9 | −14 | −19 | −24 | −32 | −39 |
| engine, 0.5 s | −3 | 0 | −5 | −11 | −18 | −25 | −32 | −40 | −50 |

**By ear.** A film of a fighter over a lake (Mach 1.5, 150 m beside, `boom_db` 6, reverb `mountains`) with four versions at the same
loudness, one listener with headphones: A as before, B with the computed gap of 32 ms, C with 120 ms, D as C with `t_c` = 0.04 instead of
0.012 durations. Verdict: "clear double bang in C, and C sounds best, D is too dark."

## Conclusion

- **Half of the crack was the engine, not the boom.** Before, the jet's own noise brought as much energy as the wave in the 20 ms after the
  cone (−27 of −24 dBFS), with its strongest octaves between 88 and 1000 Hz. A real jet gains at most 7 to 14 dB there, not 25. With at most
  +12 dB for a source that is itself faster than sound the engine gives 15, at the upper end of what the measurements suggest, and lies 11
  dB below the boom.
- **Shocks near the ground are not as steep as calm air leaves them.** Rise times scatter by a factor of 10 at the same pressure. For booms
  below 100 Pa the engine's law lies within the measured ranges of aircraft or up to a third below them. For strong ones the two sets
  contradict each other: at 575 Pa aircraft had 0.05 to 0.35 ms, sleds at 700 Pa 4 ms. The engine takes the slope of both together through
  2.5 ms at 55 Pa, the middle of the 2 to 3 ms that Pierce and Sparrow give as the average, which makes 1.1 ms at 575 Pa. That is a
  compromise, duller than those aircraft and crisper than the sleds.
- **Behind each shock comes noise** that follows Crow's law to 1.2 dB from a tenth of the duration on, and gets duller as it fades. In the
  first milliseconds it is weaker than the law, which has no limit there.
- **Below about 0.1 s two shocks are one bang** (Maglieri and Plotkin 1991). A fighter's are 32 ms apart at 150 m and 91 ms at 10 km. At 120
  ms the mix has two bangs with 22 dB between them, and that is what the listener chose. For things from 5 m on this is the least time by
  default. Close by it is not what physics gives, and the report states both.
- **Against recordings** the bangs fall faster: by 11 dB in 50 ms, the F-18's by 11 dB in 100 ms, and the Shuttle's boom rumbles on, 14 dB
  below its peak after 350 ms. Those were heard in a place, which the engine leaves to the reverb; there was none here. The octaves from 88
  to 700 Hz agree within 6 dB with the F-18 and within 2 dB with the Shuttle.

What this does not show: how steep the shocks of a fighter 150 m away are on a particular day; the scatter is the weather. And one listener
is one listener.

## Reproduce

```bash
.venv/bin/python research/experiments/scripts/e35_two_bangs_and_rumble.py
# part 6 as well, with the two recordings:
.venv/bin/python research/experiments/scripts/e35_two_bangs_and_rumble.py --nasa <film> --shuttle <wav>    # needs ffmpeg
```

The film is AFRC-2024-14068-3 in the [NASA image and video library](https://images.nasa.gov/), the other one `sts116_sonic_boom.wav` from
[a private page on the landings](https://randomuseless.info/shuttleentry/sts116/index.html).
