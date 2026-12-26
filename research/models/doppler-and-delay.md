# Doppler and delay

Propagation delay and Doppler shift come from one mechanism: reading the source's dry signal
through a time-varying delay ([retarded time](retarded-time.md) gives the delay, the
[fractional-delay read](fractional-delay.md) realizes it).

## Model

For `y(t) = x(t − D(t))` the output frequency is `ω (1 − dD/dt)`: the **playback rate**
`r = 1 − dD/dt` is the Doppler factor (Smith). With `D = τ` from the retarded geometry this is
exact for a moving source, a moving camera and both, including acceleration:

| Case | Rate | 34.3 m/s, 1 kHz |
|---|---|---|
| Source approaching / receding | `c / (c ∓ v)` | 1111 / 909 Hz |
| Camera approaching / receding | `(c ± v) / c` | 1100 / 900 Hz |

### Read delay

```
k      = doppler_factor · source.doppler
τ_read = τ₀ + k (τ − τ₀)            default
τ_read =      k (τ − τ₀)            sync_to_picture (one-shots)
τ_L,R  = τ_read ± ITD / 2           hybrid panner (ITD)
```

`τ₀` is the delay at the source's reference time: the delay with which the trigger of a one-shot or the
start frame of a loop is heard, otherwise the delay at the first frame. The place of that emission is
known, so `τ₀ = |s(t_trigger) − p(t_trigger + τ₀)| / c`: only the listener's motion during the travel
needs iterations, which contract by its Mach number however fast the source is.
`k = 1` is physical, `k = 0` a constant lag without pitch change, `k > 1` exaggerated Doppler.
`sync_to_picture` removes the lag so the onset lands on its frame: `τ₀` is then the delay heard at the
trigger's frame itself, `τ_c(t_trigger)`, which makes `τ_read` zero there. Doppler during the sound stays.

A one-shot with several trigger frames needs one `τ₀` per trigger when `sync_to_picture` is set or
`k ≠ 1`; it is then rendered as one voice per trigger. With `k = 1` and no sync, one read serves
all triggers.

### Speed of sound

In an ideal gas the speed depends on the temperature alone, `c = sqrt(γ R T / M)`, so that

```
c(T) = 343.0 · sqrt((273.15 + T) / 293.15) m/s        T = air_temperature_c
```

| `air_temperature_c` | −20 | 0 | 20 | 40 |
|---|---|---|---|---|
| c in m/s | 318.7 | 331.1 | 343.0 | 354.5 |
| Delay per 100 m in ms | 314 | 302 | 292 | 282 |

`speed_of_sound` set to a number takes its place: 1480 for water, or a slow one for more Doppler. Delay, Doppler, the
level of moving sources, interaural delay, visibility and ground all read the same value.

### Rate clamp

`r` is clamped to [0.25, 4] (two octaves): the delay may fall by at most 3 s per second and rise by at
most 0.75. The delay read is the largest one that keeps these slopes and is nowhere above the wanted
delay `D`:

```
E(t) = min( min_{s ≥ t} D(s) + 3 (s − t),  min_{s ≤ t} D(s) + 0.75 (t − s) )
```

Where `D` keeps the slopes, `E = D` bit for bit. Where it falls faster (an approach above Mach 0.75),
`E` starts to fall earlier and arrives together with it: the approach is heard early, by at most as much
as the report's warning says, while the pass and everything after it are on time. `D ≥ 0` gives
`E ≥ 0`, so nothing is heard before it was emitted. The envelope is taken **separately in every run
between jumps**, so a cut's delay step is never smeared into a sweep. Inaudible control points (no
retarded solution) are clamped for a stable read but not counted, so a teleport gap does not produce a
warning.

An approach faster than sound falls out of this: two sounds arrive at a time, one of them backwards, each with a delay of its
own to which the same limits apply ([faster than sound](supersonic.md)).

## Choices

| Question | Choice | Alternatives and why not |
|---|---|---|
| Doppler mechanism | Time-varying delay from geometry | Pitch shift from radial velocity (games, Blender): no propagation delay, only approximate when both move or accelerate, needs a separate resampler. Blender's speakers produced no Doppler at all in rendered audio ([E01](../experiments/E01-blender-speaker-baseline.md)). |
| Strength control | Scale the delay's variation around `τ₀` | Scaling the velocity: breaks the delay's consistency with the picture. |
| Sync | Per-source `sync_to_picture` for one-shots | Global no-delay mode: loses "heard after seen" for everything. |
| Speed of sound | From the air temperature, one value per scene | Always 343 m/s: air at −20 °C was dull (absorption) but not slow. Humidity as well: 50 % at 20 °C make sound 0.19 % faster than in dry air, as 1.1 °C more would, 90 % at 35 °C 0.81 %, as 5 °C more ([E08](../experiments/E08-known-answers.md)); whoever sets a temperature for a film does not know it that well. |
| Clamp | [0.25, 4], largest delay below the wanted one, per run | Unclamped: near Mach 1 the rate explodes. Re-integrating the clamped rate (until 0.1.3): the difference that builds up during the approach never goes away; one second after a pass at Mach 0.9 sounds were 2.9 s late ([E21](../experiments/E21-fast-motion.md)). A delay above the wanted one instead: also exact after the pass, but the loudest moment comes late against the picture. |

The change of level that goes with the change of pitch is a model of its own:
[level of moving sources](source-motion.md).

## Verification

[E08](../experiments/E08-known-answers.md) and `tests/test_propagation.py`:

| Quantity | Expected | Measured |
|---|---|---|
| Click at 343 m | 1.000000 s late | 1.000000 s |
| Source at 34.3 m/s | 1111.1 / 909.1 Hz | 1111.1 / 909.1 Hz |
| Camera at 34.3 m/s | 1100.0 / 900.0 Hz | 1100.0 / 900.0 Hz |
| `k = 0` / `k = 2` | 1000 / 1000, 1222.2 / 818.2 Hz | same |
| Click at 343 m, −20 °C / 0 °C / 40 °C | 1.076108 / 1.035963 / 0.967540 s late | 1.076104 / 1.035958 / 0.967542 s |
| `sync_to_picture`, two triggers at 343 m | on their frames | on their frames |

Approach near the speed of sound (330 m/s → rate 26): clamped to 4, warning, finite output. Clicks after a pass at
Mach 0.8, 0.9 and 0.95, one-shots with `doppler` 0.5 and with `sync_to_picture` on sources up to Mach 0.7:
on time within 0.01 ms, near and far ([E21](../experiments/E21-fast-motion.md)).

## Limits

- Above Mach 0.75 the clamp lowers the pitch of the approach and lets it be heard early (at Mach 0.9 by up
  to 0.14 s one second before the pass); the report warns with the largest value. Above Mach 1.25 the limits only hold
  for a moment at the cone.
- Doppler of the `standard` interpolator above 1.09× folds content above 22 kHz below 24 kHz
  ([fractional delay](fractional-delay.md)); use `quality = "high"` for extreme Doppler.

- Wind and layers of air of different temperature, which bend the way of the sound, are left out: it travels straight
  at one speed.

## References

- J. O. Smith, *Physical Audio Signal Processing*, "Time-Varying Delay Line Reads" and "Doppler
  Simulation" (CCRMA, online).
- J. O. Smith, S. Serafin, J. Abel, D. Berners, "Doppler Simulation and the Leslie", DAFx-02
  (`smith2002doppler`).
- ADR [0006](../../docs/adr/0006-propagation-retarded-time-delay-line.md),
  [0008](../../docs/adr/0008-cinematic-air-physics.md).
