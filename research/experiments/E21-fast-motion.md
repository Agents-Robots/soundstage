# E21: fast motion: rate clamp, reference delay, kinks

**Question.** Three steps between the baked positions and the read delay were written with flybys of tens
of metres per second in mind. What do they do to sources at half the speed of sound and above?

1. The clamp of the playback rate. Until 0.1.3 the delay was re-integrated from the clamped rate.
2. The reference delay `τ₀` of the Doppler factor and of `sync_to_picture`. Until 0.1.3 it was found by six
   fixed-point steps `t ← t_emit + τ(t)`.
3. The kinks at which a trajectory's spline is split. Until 0.1.3 every acceleration above 200 m/s² was one.

## Setup

A click is emitted by a source that flies past the listener at constant speed, 5 m beside it and 800 m
before it at the start. Its physical arrival is the emission time plus the distance at that moment over
343 m/s. Table 3 compares the velocity of the interpolated track with the analytic one, between the baked
samples; "random" is a sum of 12 sines in three dimensions.

## Results

Output of `e21_fast_motion.py`.

**1. Clamp.** Click 1 s before and 1 s after the pass: heard late by (ms)

| Mach | before: re-integrated | before: envelope | after: re-integrated | after: envelope |
|---|---|---|---|---|
| 0.7 | +0.0 | +0.0 | +0.0 | +0.0 |
| 0.8 | +95.5 | −45.0 | **+1011.6** | 0.0 |
| 0.9 | +1088.9 | −142.0 | **+2888.7** | 0.0 |
| 0.95 | +1854.9 | −191.1 | **+3754.9** | 0.0 |

Above Mach 0.75 the wanted rate is above 4 during the whole approach. The re-integrated delay falls more
slowly than the wanted one, and the difference stays for the rest of the run: everything after the pass was
seconds late, although its own rate is far from the limits. The envelope lets the approach be heard early
instead and is exact from the pass on.

**2. Reference delay.** Click 1 s after the start, long before the pass: heard late by (ms)

| Mach | Option | until 0.1.3 | now | now, far field |
|---|---|---|---|---|
| 0.3 | `doppler` 0.5 | +0.8 | 0.00 | 0.00 |
| 0.3 | `sync_to_picture` | **+298.1** | 0.00 | 0.00 |
| 0.6 | `doppler` 0.5 | **+171.4** | +0.01 | +0.01 |
| 0.6 | `sync_to_picture` | 0.0 | 0.00 | 0.00 |
| 0.7 | `doppler` 0.5 | **+161.6** | −0.01 | −0.01 |
| 0.7 | `sync_to_picture` | 0.0 | 0.00 | 0.00 |

The steps contract by `M / (1 − M)`, so they diverge for an approach above Mach 0.5. With `sync_to_picture`
the converged answer is the wrong one: the read delay must be zero at the trigger's own frame, not at the
physical arrival (298 ms late at Mach 0.3). At Mach 0.6 and 0.7 the diverging steps swing between the start
and a held end and happened to stop at the start, which is why those rows were right.

**3. Kinks.** Largest velocity error between the samples (m/s)

| Motion | Samples per s | absolute: kinks | error | relative: kinks | error |
|---|---|---|---|---|---|
| curve of 36 m at 56 m/s (9 g) | 120 | 0 | 0.000 | 0 | 0.000 |
| curve of 40 m at 170 m/s (74 g) | 120 | 358 | **3.010** | 0 | 0.000 |
| random, up to 6 Hz, about 2000 m/s² | 120 | 358 | **22.852** | 7 | 0.239 |
| starts instantly at 30 m/s | 120 | 1 | 0.000 | 1 | 0.000 |
| the 74 g curve, climbs at 20 m/s from 1 s on | 120 | 358 | **3.010** | 1 | 0.001 |
| curve of 36 m at 56 m/s (9 g) | 30 | 0 | 0.000 | 0 | 0.000 |
| curve of 40 m at 170 m/s (74 g) | 30 | 88 | **12.035** | 4 | 0.004 |
| random, up to 6 Hz, about 2000 m/s² | 30 | 88 | 88.490 | 22 | 51.552 |
| starts instantly at 30 m/s | 30 | 1 | 0.000 | 1 | 0.000 |
| the 74 g curve, climbs at 20 m/s from 1 s on | 30 | 88 | **12.035** | 5 | 0.086 |

With every sample a kink, the track is a polygon and its velocity steps at the bake's sample rate, up to
3 m/s (about 1 % of pitch, 15 cents) on the tight curve. Compared with the neighbouring samples only real
corners stand out, also on top of the curve. A false split of smooth motion costs little, because the spline
on both sides is still exact; at 30 samples per second a 6 Hz shake of 2000 m/s² is beyond both rules.

## Conclusion

- The clamp is the largest delay that is nowhere above the wanted one and keeps the rate's limits
  (`propagation.within_rates`, [Doppler and delay](../models/doppler-and-delay.md#rate-clamp)).
- `τ₀` follows from the place of the emission, which is known; with `sync_to_picture` it is the delay at the
  trigger's frame.
- A kink is a spike of the acceleration against the samples two before and two after
  ([trajectories](../models/trajectories.md)).

## Reproduce

```bash
.venv/bin/python research/experiments/scripts/e21_fast_motion.py
```
