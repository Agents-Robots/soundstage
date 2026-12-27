# E30: a source faster than sound

**Question.** A source that approaches faster than sound overtakes its own sound. Nothing is heard until its Mach cone passes; after
that, two sounds arrive together: the flight away, and the approach played backwards. The engine looked for one
emission per moment, as for every slower source. Does it now play what physics says, and does the sonic boom that comes with
the cone have the strength and shape of a real one? The answers are behind the [model](../models/supersonic.md).

## Setup

`e30_faster_than_sound.py`. A source emits 40 tones between 100 and 5000 Hz and flies past a listener, 6 s, one baked
position per frame at 60 fps, without air absorption, ground and reverb.

- *Reference*: the sound field the other way round. Every sample is emitted at a known place and time, so when it
  arrives follows from the distance; nothing has to be solved, and nothing has to be known about cones and branches. Each is added to the output
  there, through a low-pass kernel, with the level of its distance and motion
  ([source motion](../models/source-motion.md)). 192000 emissions per second.
- *One solution*: the engine with one emission per moment, found as for slower sources.

The numbers are of 2026-12-27, after [E35](E35-two-bangs-and-rumble.md) had changed three things: a source that is itself faster than sound
gets at most +12 dB from its motion instead of +24 (the reference has the same limit), the shocks rise more slowly, and a rumble follows
them. Before, the residual at Mach 1.5 was −72 dB, the approach there 10 dB louder than the flight away, the jet's rise 22 µs at 100 m, and
a boom cost 10 ms of render time.

1. Both against the reference, before and after the cone: level, difference in level, and the residual (output minus reference) relative
   to the reference. Left out: 50 ms around the start and end of a sound, where the engine fades for 10 ms, and the time during which a
   sound would have to be played at more than 4 times its speed, where the engine holds the rate and starts early instead
   ([propagation](../models/doppler-and-delay.md)).
2. The cone of straight flights against its closed form.
3. A tone of 1 kHz flying past, each of the two sounds alone: frequency, and level without the distance.
4. The boom's law against the two worked examples for aircraft in NASA TP-1122 (Carlson 1978, appendix B), with that report's factors for
   the ground (2.0) and the layers of the atmosphere; against the strongest boom of an aircraft that was ever measured, 144 lb/ft² from
   less than 100 feet above the ground (NASA Facts FS-2003-11-016; a fighter, just above Mach 1); and against Whitham's law for
   bullets, as in Flamme and Murphy (2019).
5. The boom's samples against its definition, two shocks spread to a tanh, averaged numerically; and the boom
   in a rendered mix, where its shocks are found and its middle is compared with the time of the cone. The wave alone, without the
   rumble, and with the time between the shocks as computed (`boom_gap_s` 0).
6. Render time.

## Results

Output of `e30_faster_than_sound.py`.

**1. Before the cone: level (dBFS). After it: level (dBFS), and difference and residual (dB) of the engine and of one
solution**

| Flight | cone heard (s) | rate held (s) | before: reference | engine | one solution | after: reference | engine | residual | one solution | residual |
|---|---|---|---|---|---|---|---|---|---|---|
| at rest, 112 m | – | 0.000 | – | – | – | −57.0 | 0.000 | −97 | 0.000 | −97 |
| Mach 0.6, 100 m beside | – | 0.000 | – | – | – | −55.9 | 0.000 | −94 | 0.000 | −94 |
| Mach 1.5, 100 m beside | 3.217 | 0.016 | silent | silent | silent | −62.0 | 0.000 | −78 | −8.246 | −1 |
| Mach 2, 5 m beside | 3.013 | 0.000 | silent | silent | silent | −64.7 | 0.000 | −83 | silent | 0 |
| Mach 2.9, 60 m beside | 3.164 | 0.000 | silent | silent | silent | −76.2 | +0.001 | −72 | silent | 0 |
| through Mach 1, 100 m beside | 4.772 | 0.341 | −74.4 | −74.4 | −74.5 | −58.0 | +0.001 | −78 | −12.450 | 0 |
| Mach 1.5, listener at 80 m/s | 3.810 | 0.011 | silent | silent | silent | −60.0 | 0.000 | −78 | −7.606 | −1 |

![When what is heard at a time was emitted, and the level, for a flight at Mach 1.5](../figures/e30_faster_than_sound.png)

**2. The cone of a straight flight that passes the listener at 2 s**

| Mach | beside (m) | heard (s) | error (µs) | travels (ms) | emitted, error (µs) | from (m) | error (m) |
|---|---|---|---|---|---|---|---|
| 1.05 | 100 | 2.0889 | +0.004 | 956 | +270.6 | 328.0 | −0.0928 |
| 1.2 | 300 | 2.4835 | 0.000 | 1582 | 0.0 | 542.7 | 0.0000 |
| 1.5 | 100 | 2.2173 | 0.000 | 391 | 0.0 | 134.2 | 0.0000 |
| 2 | 5 | 2.0126 | 0.000 | 17 | 0.0 | 5.8 | 0.0000 |
| 2.9 | 60 | 2.1642 | 0.000 | 186 | 0.0 | 63.9 | 0.0000 |

**3. A tone of 1 kHz that flies past 1 m beside the listener, 2 s later: theory and engine**

| Mach | approach, backwards (Hz) | engine | level (dB) | engine | flight away (Hz) | engine | level (dB) | engine |
|---|---|---|---|---|---|---|---|---|
| 1.1 | 10000 | 4000.0 | +40.0 | +18.2 | 476 | 476.2 | −12.9 | −12.9 |
| 1.2 | 5000 | 4000.0 | +28.0 | +13.9 | 455 | 454.5 | −13.7 | −13.7 |
| 1.5 | 2000 | 2000.0 | +12.0 | +12.1 | 400 | 400.0 | −15.9 | −15.9 |
| 2 | 1000 | 1000.0 | 0.0 | 0.0 | 333 | 333.3 | −19.1 | −19.1 |
| 2.5 | 667 | 666.7 | −7.0 | −7.0 | 286 | 285.7 | −21.8 | −21.8 |
| 2.9 | 526 | 526.3 | −11.2 | −11.1 | 256 | 256.4 | −23.6 | −23.6 |

**4. The boom's law: the examples of TP-1122 with its factors for ground and atmosphere**

| Aircraft | stated (Pa) | ours × factors (Pa) | stated (s) | ours × factor (s) | ours, even air (Pa) |
|---|---|---|---|---|---|
| supersonic airliner, 14.5 km below it | 74 | 74.3 | 0.17 | 0.170 | 104.6 |
| bomber, 35.1 km to the side | 36.1 | 35.7 | 0.19 | 0.192 | 50.6 |

A fighter 19 m long, 30.5 m above hard ground, against the strongest boom measured, 6895 Pa:

| Mach | ours × 2 (Pa) | difference (dB) |
|---|---|---|
| 1.05 | 9299 | +2.6 |
| 1.1 | 10171 | +3.4 |
| 1.2 | 11157 | +4.2 |

Bullets: Whitham's law against ours, and the `boom_length_m` with which ours gives the same:

| Bullet | Mach | beside (m) | Whitham (Pa) | ours (Pa) | difference (dB) | duration (µs) | times its length |
|---|---|---|---|---|---|---|---|
| rifle, 7.8 mm, 30 mm long | 2.4 | 2 | 727 | 459 | −4.0 | 99 | 1.8 |
| rifle, 7.8 mm, 30 mm long | 2.4 | 20 | 129 | 82 | −4.0 | 177 | 1.8 |
| rifle, 5.7 mm, 23 mm long | 2.6 | 2 | 582 | 385 | −3.6 | 82 | 1.7 |
| rifle, 5.7 mm, 23 mm long | 2.6 | 20 | 103 | 69 | −3.6 | 146 | 1.7 |
| blunt .50 bullet, 12.7 mm, 19 mm long | 1.55 | 2 | 1139 | 280 | −12.2 | 72 | 6.5 |
| blunt .50 bullet, 12.7 mm, 19 mm long | 1.55 | 20 | 203 | 50 | −12.2 | 128 | 6.5 |

**5. The boom: its samples against the wave (error in shares of the shock), and in the mix at `ref_distance` 20 m**

| What | Pa | T (µs) | error | middle − cone (ms) | duration (ms) | in the mix | gain | highest | lowest |
|---|---|---|---|---|---|---|---|---|---|
| jet, 15 m long, 100 m beside | 2185 | 314 | 0.0000 | −0.003 | 28.84 | 27.44 | 0.308 | 0.289 | 0.289 |
| jet, 300 m beside | 841 | 438 | 0.0000 | −0.004 | 44.92 | 42.90 | 0.118 | 0.112 | 0.112 |
| rocket, 1 m long, 50 m beside | 577 | 155 | 0.0000 | +0.001 | 3.10 | 2.63 | 0.619 | 0.495 | 0.495 |
| rifle bullet, 5 m beside | 364 | 10 | 0.0657 | −0.002 | 0.20 | 0.17 | 1.215 | 0.943 | 0.975 |

**6. Render of one source, 6 s, one thread (ms)**

| Flight | median of 5 |
|---|---|
| Mach 0.6 | 54 |
| Mach 1.5 | 128 |
| Mach 1.5 with boom | 518 |

## Conclusion

- The engine plays the sound field of a source faster than sound: silence before the cone, and after it the reference to within
  0.001 dB, with a residual of −72 dB or less. That holds for straight flights, for a source that breaks the sound barrier on its
  way (up to three sounds at once) and for a listener that moves.
- One solution loses most of it. At Mach 1.5 it has the flight away and not the approach, which is 8 dB louder; at Mach 2 and above the
  solver finds nothing.
- The approach at Mach 2 is heard backwards at its normal speed and as loud as at rest. Slower ones are higher and louder,
  faster ones lower and quieter. Up to Mach 1.25, and for a moment at every cone, the rate stops at 4 times,
  and the level at a limit that falls from +24 dB at Mach 1 to +12 dB at Mach 1.25.
- The boom has the overpressure and duration that TP-1122 states for its examples, to about 1 %. Those are far away. At less than
  two lengths of the aircraft it is about 3 dB stronger than the strongest one measured: the law is meant to be on the safe side there.
- For bullets the same law gives 4 dB less than Whitham's, which has the thickness as well as the length, and 12 dB less for a
  short, blunt one. Measured peaks lie above Whitham's law again, by 2 dB for rifle bullets and 4 to 6 dB for larger ones (Flamme and
  Murphy, and the measurements they cite). A `boom_length_m` of 2.5 times the length of a rifle bullet makes up for both.
- The shocks of an aircraft's boom come out as defined; the rise takes 5 to 6 % off their peaks. A bullet's, 10 µs, are shorter than a
  sample at 48 kHz; there the peak depends on where the samples fall.
- A second sound costs as much as a second source. A boom costs 0.4 s, nearly all of it for the 2.5 s of rumble that an aircraft's leaves.

What this does not show: the reference shares the engine's law for the level of a moving source, which is derived for a small source
in straight flight. Recordings of booms are compared in [E35](E35-two-bangs-and-rumble.md).

## Reproduce

```bash
.venv/bin/python research/experiments/scripts/e30_faster_than_sound.py
```
