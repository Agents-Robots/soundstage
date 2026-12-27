# Spec: signal model

How the engine turns a scene file into audio: frames of reference, time base, the processing
chain per source, the formulas and their defaults. Starting values marked *(tune)* are first
guesses to be adjusted by ear in the phase that introduces them; record the tuned value and the
reason here.

Decisions behind this model: ADR [0006](../adr/0006-propagation-retarded-time-delay-line.md)
(propagation), [0007](../adr/0007-stereo-ear-model.md) (ears and panning),
[0008](../adr/0008-cinematic-air-physics.md) (physics defaults),
[0009](../adr/0009-processing-chain.md) (processing chain and replaceable models),
[0010](../adr/0010-occlusion-fresnel-visibility-box-occluders.md) (occlusion),
[0011](../adr/0011-reverb-efx-presets-synthetic-ir.md) (reverb),
[0023](../adr/0023-ambisonics-for-360-degree-videos.md) (360° videos),
[0024](../adr/0024-binaural-through-a-measured-head.md) and [0027](../adr/0027-the-room-on-headphones.md) (headphones),
[0025](../adr/0025-loudspeakers-around-the-listener.md) (5.1 and 7.1). Research behind the choices:
[research/](../../research/README.md), one page per model.

## Coordinate frames

- **World**: Blender world coordinates, scaled to metres by `units.scale_length`.
- **Listener**: the camera's world matrix `M(t)` with scale removed: rotation `R(t)`, position
  `p(t)`. Blender camera axes: **+X right, +Y up, −Z forward** (view direction).
- **Camera-space source vector** of a world point `s`: `q = Rᵀ (s − p)`, components
  `(x, y, z)`: `x > 0` right, `y > 0` up, `z < 0` in front, `z > 0` behind.
- Derived quantities, with `r = |q|` and the distance `r_e` that directions are taken with: `r_e = r` from two head
  radii on (`2a`, 17.5 cm), and within them `r_e = 16a / (15 − 10 u² + 3 u⁴)`, `u = r / 2a`. That fades the direction
  out towards the middle of the head without a bend, so that pan and filters stay smooth when a source passes through
  the camera ([E28](../../research/experiments/E28-near-the-head.md)):
  - lateral sine `λ = x / r_e` ∈ (−1, 1), lateral angle `θ_l = asin(λ)`
  - rear factor `ρ = max(0, z / r_e)` ∈ [0, 1) (0 at the side or in front, → 1 straight behind)

## Time base and alignment

- Frame rate `F = fps / fps_base` (exact for 23.976 = 24/1.001, 29.97 = 30/1.001).
- Time of frame `f` relative to the shot: `t(f) = (f − frame_start) / F`. Sub-frames are
  fractional `f`.
- Output sample `n` ↔ `t = n / fs`, `fs = sample_rate` (48000 Hz). **Sample 0 = first frame.**
- Output length: `round((frame_end − frame_start + 1) · fs / F)` samples, so the audio ends with
  the last frame's duration.
- Sound emitted before the first frame arrives correctly: reads reach back into emission times
  before `t = 0`, where the dry signal exists too and positions are baked down to
  `t_min = t(frame_start − pad_frames_before)` (held before that, with a warning). The output covers
  `[0, length)` only.

### Before the first frame

A motion often starts with the first keyframe, at full speed: an object crosses the shot between two keys with straight lines, and
stands still before the first one. The bake does not take that literally. A source

- that rests from the start of the padding until the first frame of the shot (or of the whole scene, if the padding reaches back
  further than that),
- and then moves by more than 1 mm in the first frame, and in the second by the same way within 25 % (as a vector),

is followed straight back with the velocity of its first frame:
`p(f) = p(f₀) − (f₀ − f) · (p(f₀ + 1) − p(f₀))`. Without this it would be heard standing for the first `distance / c`
seconds, and then jump to its pitch: by 122 cents after 0.36 s for a car with 24 m/s, 124 m away
([E31](../../research/experiments/E31-first-keyframe.md)). What eases in, falls, jumps, or starts later in the scene stays where it
stands. The same goes for what can [hide](#occlusion) a source: its own body comes with it, and so does the truck beside it. Direction, volume
and the camera are those of the .blend. A loop with `frame` = first frame has no sound before it, wherever it comes from.

## Speed of sound

```
c = 343.0 · sqrt((273.15 + air_temperature_c) / 293.15)  m/s        or speed_of_sound, if set
```

One value for the whole scene, resolved from the settings when a scene is baked and again when it is rendered: the
bake uses it for what the sound meets on its way (visibility, ground), the render for everything else. The scene
file keeps the settings as given. Model: [Doppler and delay](../../research/models/doppler-and-delay.md#speed-of-sound).

## Processing chain (per source)

```
geometry (control rate 1 kHz, once per source):
  listener p,R(t) and source s(t) splines per segment ─▶ retarded delay τ_c(t) ─▶ path:
  d = c·τ_c, q_ret = Rᵀ(s(t−τ_c) − p), lateral λ, rear ρ, emitter angle β, jumps (cuts, teleports)

emission side (mono, emission rate f_e = f_s · oversample):
  takes (file, level, pitch) ─▶ decode, downmix, resample to f_e, pitch ─▶ dry timeline x(t_e)
        ─▶ animated pitch and volume ─▶ air absorption ─▶ rear low-pass ─▶ delay line (emission samples)

reception side (per ear, f_s; for surround and ambisonics one read without ITD for all channels):
  τ_read,L/R(t) (Doppler factor, sync, ITD, rate clamp) ─▶ fractional-delay read
        [ + second read at τ_read + τ_g ─▶ ground filter ] ─▶ directivity shelf
        ─▶ occlusion low-pass ─▶ head shadow, or the ear's filters (per ear)
        ─▶ × gain · g_dist · g_motion · g_cone · g_rear · G_occ ─▶ × gain of each channel ─▶ group bus
  centre read (no ITD) ─▶ directivity shelf ─▶ × send gain ─▶ reverb bus
  at jumps: a second read with the parameters before the jump held, 10 ms equal-power crossfade
```

Emission-side parameters are functions of the path; they are placed on emission time
`t_e = t − τ_read`. They depend on where the sound is received (distance, rear factor), so each
segment between jumps has its own emission stages and delay line, started from the dry timeline
with a 50 ms warm-up before the first sample its reads need: after a cut to a farther camera the
read goes back in emission time, and those samples are filtered for the new camera. Within a
segment `t_e` is made monotonic. The reverb send is taken from
the centre read before panning; occlusion is applied per ear after the read.

All spatial parameters use the **retarded** source position `s(t − τ_c)`: the sound is heard from
where it was emitted, with the loudness of the distance it actually travelled and of the motion it
was emitted in.

Bed sources (`spatial: false`) skip everything between the dry timeline (animated volume and pitch included)
and the group bus except gain and fades.

## Channels

The scene setting `channels` says what the channels of the output are (`engine/layout.py`):

| `channels` | Channels, in the order of the file | A source is placed by | Loudness of |
|---|---|---|---|
| `stereo` (default) | L, R | the `panner`: [panning](#panning) with [rear cue](#rear-cue), or for headphones the filters of two [ears](#binaural) | L and R |
| `5.1` | L, R, C, LFE, Ls, Rs | the two loudspeakers beside its direction: [surround](#surround) | all but LFE, Ls and Rs with 1.41 times their power |
| `7.1` | L, R, C, LFE, Lrs, Rrs, Lss, Rss | the same | all but LFE, Lss and Rss with 1.41 times their power |
| `ambisonic` | `(ambisonic_order + 1)²`: W, Y, Z, X, … | the harmonics of its direction: [ambisonics](#ambisonics) | W |

Everything after the placing (group buses, reverb return, stems, limiter, files) has these channels. What follows is
written for stereo; where surround and ambisonics differ it says so.

## Dry timeline

- Decode with libsndfile (WAV, FLAC, OGG), convert to float64. Spatial sources: multichannel
  samples are downmixed to the mean of their channels (`(L + R) / 2` for stereo). Beds keep the
  first two channels; mono beds go to both channels at −3.01 dB.
- Resample with soxr (VHQ) to the emission rate `f_e` for spatial sources (`2 fs` with the standard
  interpolator, `fs` with the sinc), to `fs` for beds; `pitch` is part of the same ratio
  (`f_e / pitch`). A loop with `loop_crossfade` 0 is one period of a periodic signal: it is resampled
  with its ends wrapped around, to a whole number of samples.
- What the output cannot hold is taken out first. The oversampled signal of a spatial source has room up to `fs`,
  and the read at `fs` would fold what lies there back into the audible range: the ultrasound of a file at 96 kHz,
  or what a `pitch` above 1 lifts beyond `fs / 2`. A file that reaches beyond the band of the output by more than
  10 % is limited to it before it is resampled; below that, what folds back lies above 21 kHz.
- **One-shot**: the sample starts at emission time `t_trig = t(frame)`, once per frame of a list; zero elsewhere.
  Triggers that overlap add up. `fade_in` as a raised-cosine ramp if set.
- **Loop**: tiled from the loop start (`t(frame)`; if `frame` is null, at every emission time) to
  the loop end (`t(end_frame) + fade_out`, or without end). The seam uses a crossfade of
  `loop_crossfade` seconds (the tail overlaps the head) whose law adapts to the correlation `ρ` of
  head and tail: gains `a, b` with `a² + b² + 2ρab = 1` (equal power for uncorrelated material,
  equal gain for identical material), so the level stays constant across the seam. Start offset
  `loop_phase` seconds into the loop cycle at `t(frame)`, or at `t = 0` (the first frame) when
  `frame` is null; `"random"` = uniform over the cycle, seeded from the source id. Fades are
  raised-cosine.
- The dry timeline is produced on demand for whatever emission times the reads need (before the
  first frame, too).

### Takes

Every trigger of a one-shot is a *take* with its own file, level and pitch; a loop has one
([model](../../research/models/loops-and-one-shots.md), `soundstage/takes.py`). For trigger `i` three numbers in
[0, 1) are drawn from a generator seeded with the source id, `u_f, u_g, u_p`:

```
file_i   = one of the n files `sample`, `variants…`:   j₀ = ⌊n u_f⌋,   j_i = (j_{i−1} + 1 + ⌊(n−1) u_f⌋) mod n
gain_i   = 10^((gain_db + frame_gain_db[i] + gain_jitter_db · (2u_g − 1)) / 20)
pitch_i  = pitch · (1 + pitch_jitter)^s                s = 2u_p − 1, rounded to steps of 1/32
```

The same file never plays twice in a row, and all others are equally likely. Level and pitch are uniform in dB
and in semitones. The steps of the pitch limit the resampled copies of a file to 65; for a `pitch_jitter` of 0.05
one step is 2.6 cents. The draws depend on the source id and `i` only: a render is the same every time (NFR-2), a trigger
added at the end changes none of the others, and neither does a second kind of variation.

### Animated volume and pitch

`src_gain` `G(t)` and `src_pitch` `P(t)` of the scene file are functions of the emission time, linear between the
baked samples and constant outside them. The volume is a factor on the dry signal. The pitch bends the time of the
material: with `X(t) = ∫ P dt` (exact for the piecewise linear `P`),

```
y(t) = G(t) · Σ_i x_i( X(t) − X(t_i) )        one-shots (and loops, repeated over the period of the loop)
```

A one-shot sounds until its material has been played, so it gets shorter or longer. `x` is read with a windowed
sinc whose cutoff moves with `P`, so that what a higher pitch lifts above the band of the output is filtered out.
The interpolator's pre-emphasis comes after this read. `pitch` and the takes are still part of the resampling.

With the travel of the sound the two become audible at the listener after the delay, and the Doppler shift
multiplies the pitch. The far field reads its shared buffers at `X(t)` instead of `t` and is otherwise the same;
culling and the report count a source as sounding for as long as its material lasts, at the level it then has.

## Trajectories and control rate

- Baked positions (`substeps` per frame) are interpolated with cubic splines (scipy `CubicSpline`,
  not-a-knot, exact for constant velocity and acceleration) in time, **separately per segment**
  between cuts and per piece between source teleports, and **separately on each side of a kink**: a
  sample where the velocity jumps (keyframed motion that starts, stops or turns instantly). There
  the acceleration between the samples, `a_i`, stands out from those two samples before and after:
  `|a_i − (a_{i−2} + a_{i+2}) / 2|` above 200 m/s² (about 20 g) and above `|a_{i+2} − a_{i−2}|`.
  Smooth motion has no kinks, however fast it is. A spline through such a kink rings (the playback
  rate of the flyby's ship overshot by 1.8 % where it starts moving); split there, the rate steps
  cleanly. Position stays continuous at a kink, so it is not a jump and gets no crossfade. The
  listener rotation uses scipy's `RotationSpline` per segment (continuous angular rate and
  acceleration; piecewise slerp would step the rate of change of pan and ITD at every baked sample).
- **Jumps.** Listener segments are split at the scene's `cuts` (camera switches) and wherever the
  listener moves faster than `teleport_speed` between two baked samples; source pieces likewise at
  `src_cuts` and at such teleports (default `teleport_speed`: 3 × `speed_of_sound`). A single step at `c`
  or more is a jump too when the steps before and after it have less than half its speed: no flight
  does that. A spline is evaluated only inside its own segment or piece (held at its ends).
- Geometry is evaluated at the **control rate**, every 48 output samples (1000 Hz at 48 kHz). Delays
  are upsampled from control rate to audio rate with cubic (Catmull-Rom) interpolation (they are
  smooth); gains and filter coefficients are interpolated linearly per sample; nothing is
  interpolated across a jump.

## Propagation: delay, Doppler, ITD

**Retarded time.** For reception time `t` and listener position `p(t)`, the propagation delay
`τ_c(t)` solves `τ = |s(t − τ) − p(t)| / c`. At control rate, two fixed-point steps, then Newton
steps until every point has converged to 1 ns (at most 8):

```
τ⁽⁰⁾ = |s(t) − p(t)| / c
τ ← |s(t − τ) − p(t)| / c                                  (2 fixed-point steps)
f = τ − |s(t − τ) − p(t)| / c,   f' = 1 + u · s'(t − τ) / c,   τ ← τ − f / f'      (Newton)
```

`u` is the unit vector from the listener to the retarded source, `s'` the spline velocity, so
`f' = 1 − v_r / c > 0` for any subsonic motion; the source's piece is chosen by emission time in
every step. Error below 2 ns up to Mach 0.95 ([E07](../../research/experiments/E07-retarded-time.md)).
Where no consistent solution exists (residual above 1 µs: the gap after a source teleports away),
the source is silent (`audible` false, entered and left with the jump crossfade). Listener motion
needs no iteration (`p` is taken at reception time). A source that approaches faster than sound has two
solutions or none: [below](#sources-faster-than-sound).

**Doppler factor and picture sync.** With `k = doppler_factor · source.doppler` and `τ₀` the delay
with which the source's reference is heard (one-shot: its trigger; loop: its start frame; from the
place of that emission, `τ₀ = |s(t_ref) − p(t_ref + τ₀)| / c`), or the delay at the first frame of
the shot when it has none; with `sync_to_picture` the delay heard at the trigger's own frame,
`τ₀ = τ_c(t_trigger)`:

```
τ_read(t) = τ₀ + k · (τ_c(t) − τ₀)         default
τ_read(t) =      k · (τ_c(t) − τ₀)         sync_to_picture (one-shots only)
```

`k = 1` is physical; `k = 0` freezes the delay (no Doppler, constant lag); `k > 1` exaggerates
Doppler. With `sync_to_picture` the onset lands exactly on `frame`, and the delay variation during
playback (Doppler) remains.

**ITD** (hybrid panner; `binaural` has the [delays of the measured head](#binaural)). Woodworth spherical-head formula
on the lateral angle of the retarded direction:

```
ITD = itd_scale · (a / c) · (θ_l + sin θ_l)        a = head_radius
τ_read,L = τ_read + ITD / 2,   τ_read,R = τ_read − ITD / 2
```

At `θ_l = 90°`, `a = 0.0875 m`, `itd_scale = 1`: ITD = 0.656 ms.

**Playback rate.** `rate(t) = 1 − dτ_read/dt` (> 1 approaching, < 1 receding). It is clamped to
`[0.25, 4.0]` (two octaves): between two jumps the delay read is the largest one that is nowhere above
`τ_read` and keeps these rates. An approach above Mach 0.75 is therefore heard somewhat early, the pass
and what follows on time, and nothing before its emission. The report warns (FR-51) with the time this
lasts and the largest lead.

**Voices.** A one-shot with several trigger frames is rendered as one voice per trigger when
`sync_to_picture` is set or `k ≠ 1`, so each trigger has its own `τ₀`; otherwise as one voice.
The voices of a source share its occlusion filter, air absorption along the path and prepared
sample. A one-shot (each voice) runs its chain only over its span: from the first control step whose
reads can reach its first sample to 0.5 s after the last one whose reads can reach its last sample
plus 0.5 s of filter ringing; outside it, it contributes silence. A renderer that starts late rebuilds
its delay line with a warm-up (as after culling), which changes the output only in the rounding of
the read positions (1e-17 of the peak in the tests).

**Delays at audio rate.** `τ_read,e` is interpolated from the control rate with a cubic
(Catmull-Rom) curve; the read position in the delay line is `(t − τ_read,e(t)) · f_e`.

**Fractional-delay read.** `y_e(t) = x(t − τ_read,e(t))`, read at fractional sample positions
(interpolator registry, chosen by `quality`):

- `quality = "standard"` (`optimal2x`): the dry signal is built at `f_e = 2 f_s` (samples resampled
  once by soxr), pre-emphasized by a 63-tap symmetric FIR that flattens the interpolator's passband,
  and read with Niemitalo's 6-point, 5th-order polynomial optimized for 2× oversampled input. Read
  error below −90 dB up to 18 kHz. Reading faster than about 1.09× real time folds content above 22
  kHz back below 24 kHz.
- `quality = "high"` (`sinc`): `f_e = f_s`; Kaiser-windowed sinc (β = 9, 16 zero crossings per
  side, table with linear interpolation) with the cutoff `0.92 · f_s/2 · min(1, 1/rate)` and the
  kernel widened accordingly, which band-limits when reading faster than real time.
- `hermite4` (4-point cubic Hermite at `f_e = f_s`) is kept as a reference in tests only.

## Distance gain

`d = c · τ_c` (propagation distance), clamped `d' = clamp(d, ref, max)` (no upper clamp if `max`
is null). As in OpenAL and Blender:

| Model | Gain |
|---|---|
| `inverse_clamped` (default) | `g = ref / (ref + rolloff · (d' − ref))` |
| `linear_clamped` | `g = max(0, 1 − rolloff · (d' − ref) / (max − ref))` |
| `exponential_clamped` | `g = (d' / ref) ^ (−rolloff)` |
| `none` | `g = 1` |

Inverse with rolloff 1: −6.02 dB per doubling of distance (free-field point source).

## Level of moving sources

`M_r` is the source's speed towards the listener and `M` its speed in any direction, both at the
time of emission (`s'(t − τ_c)`, the spline velocity) over `c`, averaged over 11 control points
(Hann weights, not across jumps). With `D = doppler_level · min(doppler_factor · doppler, 1)`:

```
g_motion      = max(|1 − M_r|, m)^(−2 D)               direct sound,  m = M − 0.75 within 0.25 and 0.5
g_motion_send = (1 − min(M, 0.75)²)^(−D)               reverb send
```

`D = 1` is the field of a small moving source ([model](../../research/models/source-motion.md), ADR
0015): louder ahead of it, quieter behind, +1.6 / −1.5 dB at 30 m/s and +11.9 / −7.0 dB at 170 m/s, at most +24 dB, and
from Mach 1.25 of the source on at most +12 dB ([E35](../../research/experiments/E35-two-bangs-and-rumble.md));
the send gets the power radiated in all directions. The listener's motion does not enter. A teleport
is no motion. The report gives the range of `g_motion` per source (`motion_db`).

## Sources faster than sound

What the source emits at `e` is received at `R(e) = e + |s(e) − p(R)| / c`
([model](../../research/models/supersonic.md), ADR 0022, FR-73). Where the source approaches faster than sound, `R` falls, and
the last sounds are heard first. The minimum of `R` is the Mach cone passing the listener: silence before
it, two sounds at once after it.

- **Which sources**: those that reach Mach 0.8 and for which `R` falls somewhere. All others take the path above.
- **Branches**: `R` at emission times 1 ms apart (Newton, residual below 0.1 ns), separately for every piece of the source's and every
  segment of the listener's track. The turning points, where `R' = 0`, are bisected. Between two of them `R` only rises (a sound
  that plays forwards) or only falls (backwards). Before the baked range, a source that comes in at `c` or more is followed
  straight back for at most 60 s.
- **Emission times** of a branch at the control points: Newton steps, held within the interval of the 1 ms grid that brackets the
  solution.
- **Lanes**: branches that do not overlap share a signal path. Each lane has its own distance, direction, delay, level and
  filters, and runs through the full chain. Entering and leaving a branch is a jump (10 ms crossfade).
- **Backwards**: the lane reads the time-reversed dry signal `x_r(t) = x(−t)` with the delay `τ_r = 2 t − τ`, so that
  `t − τ_r = −(t − τ)`. Its playback rate is held within the same limits. The sign of its pressure (inverted in
  the exact solution) is left out.
- **Level**: `g_motion` above, `1/(M_r − 1)²`: 0 dB for an approach at Mach 2, −12 dB at Mach 3.
- **Doppler factor**: with `k < 1` no sound overtakes another: one path, with what was emitted last. With `k > 1` both, each with
  its delay scaled around `τ₀`.
- **Obstacles**: the visibility of the sound emitted last holds for all. No [reflection from the ground](#ground-reflection).
- **Limits**: a listener faster than Mach 0.9 gets the single solution of the solver above for that segment. Never in the
  [far field](#far-field), never skipped before setup.

The report gives `mach_max` and `cones` per source ([cli.md](cli.md#report-mixreportjson)).

## Sonic boom

With `boom_length_m = l` (length of what flies, metres; null = no boom), every cone that passes the listener brings an N-wave
([model](../../research/models/supersonic.md)). `M` is the speed at the place `s(e)` where the cone comes from, at least 1.05, `r` the
distance from there and `b = r √(M² − 1) / M` the distance at which the source passes, at least `l`:

```
Δp = 101325 Pa · 0.087 · (M² − 1)^(1/8) · (l / b)^(3/4)                          pressure of either shock
Δt = 3.42 / c · 0.087 · M · (M² − 1)^(−3/8) · b^(1/4) · l^(3/4)                  from one shock to the other
T  = min(2.5 ms · (55 Pa / Δp)^0.35 / (2 artanh 0.8), 0.05 Δt)                   shock ½ (1 + tanh(t / T))
```

(Carlson, NASA TP-1122, without the reflection from the ground; rise time after measurements near the ground,
[E35](../../research/experiments/E35-two-bangs-and-rumble.md).) The pressure only sets the rise time and is reported (`boom_pa`).

`boom_gap_s` replaces `Δt`: 0 keeps the computed one, a number is taken as it is, and null gives things with `l ≥ 5 m` at least 0.12 s, so
that two bangs are heard ([ADR 0026](../adr/0026-two-bangs-and-rumble.md)). The report has the time in use (`boom_ms`) and the computed one
(`boom_physical_ms`).

Behind both shocks follows the same noise, the rumble that turbulence leaves. With `s` the time after the shock over `Δt` its rms, relative
to the shock, is

```
a(s) = x / (1 + x)^(19/12)       x = s / 0.012                  (0.012 / s)^(7/12) from a tenth of Δt on
S(f, s) ∝ f^(−2) / (1 + (f / f_c)^4)       f_c = 10 / Δt · (10 / s)^(3/4)
```

in octaves from `2 / Δt` on, each with its own level over time. It lasts for `20 Δt`, the last quarter fading out. Its random spectra come
from the source's id and the number of the cone, so it is the same at every sample rate.

The peak in the mix, relative to full scale, without the noise, is

```
g_boom = 10^((gain_db + boom_db) / 20) · (M² − 1)^(1/8) · min(ref_distance / b, 1)^(3/4)
```

in place of the source's distance law. Only where that law gives 0 (beyond the `max_distance` of the linear one) there is no
boom either. The wave comes from its Fourier transform, complete up to 5/6 of the output's band and falling to 0 at its end. It plays as a one-shot
without Doppler from the place `s(e)`, its middle at the moment the cone passes, through pan, ITD, head shadow, rear cue, occlusion and reverb send.
Air absorption, cone and fades of the source do not apply. It counts towards the source's `peak_dbfs`.

## Directivity

Angle `β` between the emitter's forward vector (at emission time) and the direction from emitter to
listener. With full angles `inner`, `outer` (degrees) and `g_out = 10^(cone_outer_gain_db / 20)`:

```
β ≤ inner/2            → g_cone = 1
β ≥ outer/2            → g_cone = g_out
otherwise              → linear interpolation of g in between
```

The reverb send gets the mean over all directions in power, whichever way the source faces
([model](../../research/models/directivity.md), ADR 0021); with the send laws "revised" and "efx" it gets `g_cone`:

```
Γ² = ½ ∫₀^π g_cone(β)² sin β dβ        (closed form)
```

With `cone_size_m` = `D`, neither is a gain for all frequencies but the end of a first-order shelf, `g` being
`g_cone` for the direct sound and `Γ` for the send:

```
H(f) = g + (1 − g) / (1 + j f/f_c),        f_c = c / (π D) · playback rate
```

The filter is `y = x − (1 − g) · HP(x)` with the one-pole high-pass of the [occlusion](#occlusion), `g` and `f_c` from the
control grid.

## Air absorption

Pure-tone attenuation coefficient `α(f)` in dB/m from ISO 9613-1 (oxygen and nitrogen
relaxation), at `air_temperature_c` (20 °C), `air_humidity_pct` (50 %) and standard pressure,
scaled by `A = air_absorption · source.air_absorption`. The loss over the propagation distance `d`
is `A · α(f) · d` dB. At 20 °C, 50 % RH: about 0.005 dB/m at 1 kHz, 0.03 at 4 kHz, 0.1 at 8 kHz.

Realization: two second-order sections on the emission side, each a low-pass with a pair of zeros
on the frequency axis,

```
H_k(s) = (1 + c_k s + m_k s²) / (1 + 2 R_k s + s²)        s in units of the section's corner
```

in state-variable form (TPT, zero-delay feedback: `g = tan(π f_k / f_e)`, per sample
`hp = (x − (2R + g) s₁ − s₂) / (1 + g (2R + g))`, `bp = g·hp + s₁`, `lp = g·bp + s₂`,
`s₁ = bp + g·hp`, `s₂ = lp + g·bp`, `y = lp + c·bp + m·hp`). A fitted section has `c = 0` and the
zeros at `z_k = 1/√m_k` times its corner (`R` in [0.3, 2], `z` in [1.02, 60]). The parameters are
fitted once per render on a log-spaced grid of effective distances `A·d` from 5 cm to 20 km, by
least squares on the loss in dB: from 50 Hz to 20 kHz the loss follows ISO 9613-1 where ISO is
below 60 dB; elsewhere, up to 0.45 `f_e`, it must reach at least 60 dB (or ISO, if less). Each
distance starts from the previous one's fit and is held near it (weight 0.3 dB per unit of log
parameter), so the parameters change smoothly; at control rate they are interpolated in log
distance (corner, zeros) and linearly (damping), and per sample linearly (`g`, `2R + g`, `c`, `m`;
the implicit-solve factor `1 / (1 + g (2R + g))` is recomputed from them at every sample, so the
section stays consistent however fast the corner moves). Each control point's
corners are divided by its playback rate `r` (`g' = tan(min(atan(g) / r, 0.49 π))`): the stage runs on
the emitted signal, and the air absorbs at the received, Doppler-shifted frequency. Measured error at
`f_e` = 96 kHz: within 0.94 dB of ISO where the loss is below 20 dB and within 2.4 dB from 20 to 60 dB
(50 Hz – 16 kHz), at least 58 dB beyond ([E05](../../research/experiments/E05-air-absorption.md)).
Where the loss at 20 kHz is below 0.05 dB the stage passes the signal unchanged; closer than the
first fitted distance the sections are the identity (`c = 2R`, `m = 1`).

## Panning

**`amplitude`**: constant-power pan from the lateral sine only, by the pan law `pan_law`:

```
sine  (default):  φ = (λ + 1) · π / 4,   g_L = cos φ,   g_R = sin φ
power:            g_L = sqrt((1 − λ) / 2),   g_R = sqrt((1 + λ) / 2)      (Blender's speakers, Phase 0)
```

Both keep `g_L² + g_R² = 1` (centre −3.01 dB each). `power` is softer at the sides (−18 dB for
the far channel at 76°, against −32 dB for `sine`).

**`hybrid`** (default): the amplitude pan above with its level difference limited to `ild_limit_db`
(default 12 dB, tuned), plus ITD scaled by `itd_scale` (default 0.5, tuned: full ITD across
speakers causes comb filtering in mono downmixes), plus a head-shadow filter per ear scaled by
`head_shadow` (default 0.5, tuned).

Level-difference limit: the pan law sends a source at ±90° entirely into one channel; on
headphones the far ear is then 40–55 dB down, which is uncomfortable as the source passes the side
(a real head gives a few dB at low frequencies, about 20 dB at high ones). The pan gains of
`hybrid` are taken at a remapped lateral sine `λ_p`, with `λ_S = law⁻¹(tan S / tan 30°)` the
screen edge (below) and `λ_M = law⁻¹((1 − f)/(1 + f))`, `f = 10^(−ild_limit_db/20)`:

```
|λ| ≤ λ_S:   λ_p = λ                                              sources in the frame keep their pan
|λ| > λ_S:   λ_p = sign λ · (λ_S + (λ_M − λ_S) · (|λ| − λ_S) / (1 − λ_S))
λ_M < λ_S:   λ_p = λ_M · λ                                         (a limit below the screen edge's)
```

With the defaults (`sine`, `S` = 16.5°): `λ_S` = 0.604 (9.8 dB at the frame edge), `λ_M` = 0.687
(12 dB at ±90°). ITD and head shadow keep the unlimited `λ`; the head shadow adds up to about 7 dB
of treble difference at the side. The far field pans with the same gains. `ild_limit_db = null`
turns the limit off, and with it the growth close to the head. Tuned by ear on headphones: the showcase section `around` with the far ear at
−48 dB at the side against −12 dB (#46). On loudspeakers a source at the side is now heard at about
19° instead of at the loudspeaker (tangent law), just outside the 16.5° of the frame edge.

Close to the head the near ear is much nearer to the source than the far one, and the difference grows
([ADR 0020](../adr/0020-level-difference-close-to-the-head.md)). With the level difference of a rigid sphere at 0 Hz, which a
distant source does not have,

```
D(r) = 20 log₁₀ [ (2/(1 − x) + ln(1 − x)/x) / (2/(1 + x) − ln(1 + x)/x) ],   x = a / max(r, 1.25 a)
e    = near_ild · ( sqrt(L² + D²) − L ) · sign λ · max(0, |λ| − λ_S) / (1 − λ_S),       L = ild_limit_db
```

the right gain is raised and the left one lowered by `e / 2` dB each, and both are scaled back to `g_L² + g_R² = 1`. At
±90° the pan's difference is 12.0 dB for a distant source, 12.1 dB at 1 m, 12.4 dB at 0.5 m, 13.6 dB at 0.25 m and 18.9 dB
at 0.12 m with the default of 0.5, which was chosen by ear, and 25.8 dB there with 1; sources in the frame keep their pan. Beyond `50 a` (4.4 m) it is left out. The level of a close
source follows the distance law alone.

Head shadow (Brown & Duda 1998 spherical-head model), per ear, with `θ_e` the angle between that
ear's axis (+X for right, −X for left) and the source direction (`cos θ_R = λ`, `cos θ_L = −λ`):

```
α(θ) = (1 + α_min/2) + (1 − α_min/2) · cos(θ · 180° / θ_min),   α_min = 0.1, θ_min = 150°
α_eff = 1 + head_shadow · (α(θ) − 1)
H(ω) = (1 + j · α_eff · ω / (2ω₀)) / (1 + j · ω / (2ω₀)),   ω₀ = c / a
```

a first-order shelf (up to +6 dB treble at the near ear, down to −20 dB at the far ear at full
strength), discretized with the bilinear transform prewarped at the pole `2ω₀` (1.25 kHz for
`a = 8.75 cm`). The pole does not depend on `α`, so only the numerator coefficients change; they
are interpolated per sample between control points, which is exact and always stable.

**`binaural`**: for headphones, the filters of a measured head in place of pan, ITD and head shadow: [below](#binaural).

**Screen-relative panning** (`pan_reference = "screen"`, the default; `camera` skips it, and `binaural` has none). The lateral
sine that pan law, ITD and head shadow use is remapped so that a source in the frame is heard where
the viewer sees it ([E17](../../research/experiments/E17-lens-and-pan.md)). With the azimuth
`θ = atan2(x, −z)`, the baked frame edges `t_L, t_R` (`listener_frame`, interpolated to control
rate), `S = screen_edge_deg` and the loudspeaker angle 30°:

```
in the frame (θ_L ≤ θ ≤ θ_R, θ_L,R = atan t_L,R):
    u = (tan θ − (t_R + t_L)/2) / ((t_R − t_L)/2)                   image coordinate −1 … 1
    λ_h = law⁻¹(u · tan S / tan 30°)                                tangent law: heard at atan(u tan S)
right of the frame (θ_R < θ ≤ 90°):  λ_h = λ_S + (1 − λ_S) · (θ − θ_R) / (90° − θ_R)
left of the frame (−90° ≤ θ < θ_L):  mirrored
behind (|θ| > 90°) or no frame:      λ_h = sin θ                     (as in camera mode)
λ = λ_h · sqrt(x² + z²) / r_e
```

`law⁻¹` inverts the pan law's ratio `(g_R − g_L)/(g_R + g_L)` (tabulated), `λ_S = law⁻¹(tan S /
tan 30°)`. The last line keeps elevation and the fade within the head of camera mode. Continuous at
the frame edges and at ±90°, monotonic across the front. Distance, delay, Doppler, occlusion and
the rear cue keep the physical geometry: a zoom changes the picture, not where the camera is.
The mapping is calibrated for amplitude panning on loudspeakers at ±30° (the `hybrid` panner's ITD
and head shadow use the same remapped direction). [Surround](#surround) turns the direction itself to the same place.

## Binaural

With `panner = "binaural"` left and right are the two ears of a measured head ([ADR 0024](../adr/0024-binaural-through-a-measured-head.md),
[model](../../research/models/binaural.md)), and the mix is for headphones. The head comes from a set of head-related impulse responses:
the Neumann KU 100 dummy head that SoundStage brings (SADIE II, University of York; both ears equal), or with `hrtf` a SOFA file of the
user's (convention SimpleFreeFieldHRIR, 64 directions or more; of several distances the largest).

**The head as a function of the direction.** Each measured response is split into a filter of minimum phase `g`, after the mean power over all
directions and both ears has been divided out, and a delay `τ` (from the phases between 200 Hz and 1.5 kHz, relative to the mean of both ears
over the plane of symmetry). Both are fitted with the harmonics `Y_lm` of [ambisonics](#ambisonics), each direction weighted by its share of the sphere:

```
g_e[k](n) = Σ_{l ≤ 15} Y_lm(n) · G_e,lm[k]        k = 0 … 127 at 48 kHz (2.7 ms)
τ_e(n)    = Σ_{l ≤ 8}  Y_lm(n) · T_e,lm           e = L, R
```

**One source.** With the direction `n = (−z, −x, y) / r_e`, which shortens within two head radii:

```
y_e = √½ · N_e · ( g_e(n) ∗ x(t − τ_read − τ_e(n)) )
N_e = 10^(−near_ild · max(0, D(r) − D(r_0)) · max(0, s_e · x / r_e) / 20)        s_L = +1, s_R = −1
```

- The filter belongs to every control point and changes linearly between two of them. It takes the place of the head shadow in the
  [chain](#processing-chain-per-source), after occlusion and cone.
- `N_e` is what nearness adds to the difference between the ears, with `D` as in [`hybrid`](#panning) and `r_0` the distance at which the set was measured
  (1.2 m), taken from the far ear.
- `√½`: a sound from all sides has the power at both ears together that it has in stereo.
- `pan_law`, `pan_reference`, `screen_edge_deg`, `itd_scale`, `ild_limit_db`, `head_shadow`, `rear_cutoff_hz` and `rear_gain_db` have no effect.
- The [ground's reflection](#ground-reflection) comes from the direction of the direct sound.
- A **bed** stays as it is: left on the left ear, right on the right one.

**Far field and reverberation** are ambisonics of order 3 (16 channels) until they are decoded, once per group and once for the impulse response of the reverb:

```
ear_e(f) = Σ_c D_e,c(f) · B_c(f)
```

`D` (192 taps, 4 ms, of which 1.3 ms lie before the sound's arrival; the far field reads that much earlier) is fitted at 2400 directions to the filters
and delays above, times `√½`: up to `3 c / (2π a)` = 1.9 kHz their spectra, above that only the magnitudes, each frequency starting with the phase of the one below
(magnitude least squares, with an octave of transition). Then each frequency gets the power that the filters have over all directions.

## Ambisonics

With `channels = "ambisonic"` the output is AmbiX ([ADR 0023](../adr/0023-ambisonics-for-360-degree-videos.md),
[model](../../research/models/ambisonics.md)): a source with the signal `s` adds `s · Y_lm` to channel `l (l + 1) + m`,
for the degrees `l = 0 … ambisonic_order` and `m = −l … l`. With the direction `(X, Y, Z) = (−z, −x, y) / r_e` of the [camera-space
vector](#coordinate-frames), so X ahead, Y to the left and Z up in the camera's own axes, and `ρ² = X² + Y² + Z²`:

```
Y_lm = sqrt((2 − δ_m0) (l − |m|)! / (l + |m|)!) · Π_l|m|(Z, ρ) · { Re (X + iY)^m       m ≥ 0       (SN3D, no Condon-Shortley sign)
                                                                 { Im (X + iY)^|m|     m < 0
Π_mm = (2m − 1)!!,    (l − m) Π_lm = (2l − 1) Z Π_(l−1)m − (l + m − 1) ρ² Π_(l−2)m

order 1:   W = s,   Y = s · Y,   Z = s · Z,   X = s · X
```

- No channel is louder than W, which is the source at the listener: gain, distance, motion, cone, air, occlusion.
- `r_e` makes the direction shorter than 1 within two head radii, and the harmonics of degree `l` fall with its `l`-th power: what
  passes through the camera turns into sound from all sides, W alone.
- There is no ITD, head shadow, level-difference limit, [rear cue](#rear-cue) or screen mapping: `panner`, `pan_law`, `pan_reference` and the
  settings of ears and rear have no effect. The curvature of the waves of close sources is not encoded either.
- The [ground's reflection](#ground-reflection) comes from the direction of the direct sound.
- A **bed** comes from two loudspeakers at ±90°: `W = L + R`, `Y = L − R`, the higher channels as the harmonics of these directions. A player
  that makes stereo of the file after RFC 8486, `(W + Y) / 2` and `(W − Y) / 2`, gives L and R back.

## Surround

With `channels = "5.1"` or `"7.1"` the output is for loudspeakers around the listener ([ADR
0025](../adr/0025-loudspeakers-around-the-listener.md), [model](../../research/models/surround.md)), at these azimuths (right positive;
ITU-R BS.2051, systems B and I). The order is the one of the channel mask in a WAV file:

| | L | R | C | LFE | then | mask |
|---|---|---|---|---|---|---|
| `5.1` | −30° | 30° | 0° | – | Ls −110°, Rs 110° | 0x3F |
| `7.1` | −30° | 30° | 0° | – | Lrs −135°, Rrs 135°, Lss −90°, Rss 90° | 0x63F |

**Screen.** With `pan_reference = "screen"` the retarded position is turned about the camera's vertical axis first, to the azimuth `θ_s`, so
that a source in the frame is heard where the viewer sees it. With `θ`, `u`, `θ_L`, `θ_R` and `S` as in [panning](#panning):

```
in the frame:                          θ_s = atan(u · tan S)
right of the frame (θ_R < θ ≤ 90°):    θ_s = S + (90° − S) · (θ − θ_R) / (90° − θ_R)
left of the frame (−90° ≤ θ < θ_L):    mirrored
behind (|θ| > 90°) or no frame:        θ_s = θ
```

**Gains.** With `x`, `z` the components of the turned position over `r_e`, and the loudspeakers `1` and `2` to the left and right of `θ_s`
at `θ_1` and `θ_2`:

```
a = sin²(θ_2 − θ_s),   b = sin²(θ_s − θ_1)                            tangent law at constant power
o = max(1 − 2 (x² + z²), 0)²                                          0 up to 45° of elevation, 1 overhead
g_1² = (1 − o) · a / (a + b) + o · D²,   g_2² = (1 − o) · b / (a + b) + o · D²,   every other g² = o · D²
```

`D²` is 1 / (number of loudspeakers but C) for these, and 0 for C and LFE. The squares add up to 1. `r_e` makes the direction shorter than 1
within two head radii, so what passes through the camera comes from all around for a moment.

- There is no ITD, head shadow, level-difference limit or [rear cue](#rear-cue): `panner`, `pan_law` and the settings of ears and rear have no effect.
- The [ground's reflection](#ground-reflection) comes from the direction of the direct sound.
- A **bed** is L and R as they are. **LFE** stays silent.

## Rear cue

Stereo cannot place a source behind the camera, so behind is marked spectrally and by level
(hybrid panner), with the rear factor `ρ`:

```
y = x + ρ · (LP(x) − x)          LP: one-pole low-pass at rear_cutoff_hz (emission side)
g_rear = 10 ^ (rear_gain_db · ρ / 20)
```

The low-pass mixed with the dry signal is a first-order high-frequency shelf whose depth grows with
`ρ`: transparent in front and at the side, the plain low-pass straight behind. (A low-pass whose
cutoff moves to 20 kHz at the side would still take 1–2 dB off 15 kHz for every source.)
`rear_cutoff_hz = null` leaves the low-pass out (even at 20 kHz it takes about 1 dB off 12 kHz
straight behind); with `rear_gain_db = 0` as well, the rear cue is off and `hybrid` keeps only
its time difference and head shadow.

## Occlusion

The bake samples each source's visibility `v_b ∈ [0, 1]` in three bands (250 Hz, 1 kHz, 4 kHz) at
`occlusion_rate` (10 Hz): the open share of five paths through the first Fresnel zone of the path
heard at that time (retarded source, listener at the frame;
[model](../../research/models/occlusion.md)). Where the direct path is closed, it also finds how much longer than the straight
line the shortest ways over the obstacle, to its left, to its right and under it are, `δ_i` (`src_detour`). Per visibility sample, at
f = 62.5 Hz, 500 Hz and 4 kHz:

```
T(f) = 10^(occlusion_gain_db / 20) / sqrt(1 + (f / occlusion_cutoff_hz)²)     through the obstacle
D(f) = Σ_i 1 / (3 + 20 N_i) + 10^(−25/10)       N_i = 2 δ_i f / c             around it, and scattered (power)
g(f) = v + (1 − v) · T                          direct path open; v between the bands linear in log f
g(f) = max(v, min(1, sqrt(D + T²)))             direct path closed
g(f) = max(v, T)                                direct path closed and no way around (all δ_i infinite)
```

The three gains are interpolated linearly to the control grid and smoothed with an asymmetric one-pole follower (time
constant 60 ms while they fall, 150 ms while they rise). A first-order shelf carries them:

```
|H(f)|² = (A + B f²) / (1 + X f²)               A, B, X from the three gains (linear equations)
G = √A,   f_p = 1/√X,   ρ = 1 − √(B/(A·X))
y = G · (x + ρ · (LP(x) − x))                   LP: TPT one-pole at f_p, 62.5 Hz to 16 kHz
```

Where no such filter exists (the gains fall by more than 6 dB per octave, or the middle one lies outside the two others) it keeps the outer two;
where it would amplify, it rises to 1. `G` multiplies the source gain; the shelf runs per ear,
after the read and before head shadow. Both apply to the direct sound; the reverb send gets them only with
`occlusion_mode = "occlusion"`. ([ADR 0019](../adr/0019-ways-around-obstacles.md), [E27](../../research/experiments/E27-behind-obstacles.md))

**Without `src_detour`** (files baked before the ways were) the engine smooths `v_b` itself, and per band:

```
g_b   = v_b + (1 − v_b) · T(f_b)
G     = g_250                                                                  broadband gain
f_occ = argmin over f_c of Σ_{b = 1k, 4k} (20 log₁₀(g_b / G) + 10 log₁₀(1 + (f_b / f_c)²))²
```

`f_occ` is the one-pole cutoff whose attenuation best matches the upper bands in dB (least squares,
by bisection on `1/f_c²`; ∞ where nothing is attenuated). Fully occluded, `G = T(250)` and
`f_occ` = 1528 Hz reproduce `T(f)` within 0.12 dB up to 4 kHz. `G` multiplies the source gain;
`f_occ` drives a TPT one-pole in the place of the shelf.

The occlusion and rear low-passes are one-poles in TPT (zero-delay feedback) form:
`g = tan(π f_c / f_e)`, `G = g / (1 + g)`, per sample `v = G (x − s)`, `y = v + s`, `s = y + v`.
`G` is computed at control rate and interpolated linearly per sample; it stays in (0, 1), so every
intermediate filter is stable and modulation does not zipper. The air absorption's sections are
TPT state-variable filters ([air absorption](#air-absorption)), equally free of zipper noise when
their parameters move.

## Ground reflection

Where the scene file has a ground for a source (`src_ground`,
[scene-format.md](scene-format.md); found by the bake for objects with `sfx_ground` and with the scene setting
`ground`), each ear hears it a second time, by way of the ground ([model](../../research/models/ground-reflection.md),
measured in [E26](../../research/experiments/E26-ground-reflection.md)):

```
y(t) = x(t − τ_read) + h_g ∗ x(t − τ_read − τ_g)
```

**Geometry.** The ground at a sample is a plane `n · x = h` with a flow resistivity `σ` (kPa·s/m²). `r₁` is the length
of the direct way, `r₂` the retarded distance to the listener mirrored in the plane, `p' = p − 2 (n·p − h) n`, solved
like that to the listener itself; `h_s` and `h_l` are the heights of source (at emission) and listener above it:

```
τ_g   = (r₂ − r₁) / c + σ_τ · N(t)          cos θ = (h_s + h_l) / r₂
```

A source counts as at least 0.05 m above the ground; more than 0.5 m below it the reflection fades and is gone at 1 m.
It also fades where the listener is less than 0.05 m above the plane. Both ears share `τ_g` and the filter, those of the
middle of the head. Between baked samples `n`, `h` and `log σ` are linear, unless the reflection's delay would change by
2 % of the time between them or more: then the ground is another one, and the reflection fades out towards the middle
and in again with the plane of the nearer sample. Samples without a ground (NaN) count as weight 0. A `ground_reflection`
of `false` takes the reflection from a source.

**Filter.** `h_g` stands for `Q · r₁ / r₂` times the weight, with the reflection coefficient of a spherical wave over
a locally reacting plane (time dependence `e^{+jωt}`, `w` the Faddeeva function):

```
β  = 1 / (1 + 0.070 X − j 0.107 X),     X = (f / 1000 σ)^−0.632                       (Miki)
R  = (cos θ − β) / (cos θ + β)
Q  = R + (1 − R) · (1 − j √π d w(−d)),   d = sqrt(−j π f r₂ / c) · (cos θ + β)          (Weyl, van der Pol)
```

It is a bank `g₀ x + Σ_k g_k LP_k(x)` of ten one-pole low-passes `y ← y + a_k (x − y)`,
`a_k = 1 − e^{−2π f_k / f_s}`, with `f_k` from 30 Hz to 12 kHz in equal ratios. Its real gains are fitted to the
response at 48 frequencies from 31.5 Hz to 18 kHz by least squares (Tikhonov term 10⁻⁶) every 8 control points and at
every jump, and are linear per sample in between.

**Turbulence** changes the travel times of the two ways separately. `N(t)` has unit variance: 16 sines of random direction and
phase, seeded from the source id, in air that moves with 2 m/s (eddies of about 1 m), taken halfway between source and
listener. The standard deviation is that of Kolmogorov turbulence between ways that part and meet:

```
σ_τ² = 0.273 · (C_T² / 288² + 22/3 · C_v² / c²) · r₂ · min(2 h_s h_l / (h_s + h_l), 10 m)^{5/3} / c²
C_v² = 0.12 m^{4/3} s⁻²,   C_T² = 0.008 K² m^{−2/3}
```

**What both ways share**: everything on the emission side (air absorption, rear cue), directivity, level of motion,
occlusion, head shadow and pan, all taken from the direct way. The reverb send does not get the reflection. The far
field and the culling estimate use the power of both together instead of the filter, in the sample's 1/3-octave
bands of width `Δf`:

```
P(f) / P_direct(f) = 1 + |H|² + 2 Re(H e^{−j2πf τ_g}) · sinc(Δf τ_g) · e^{−(2πf σ_τ)² / 2},     H = Q r₁ / r₂
```

## Reverb send

Each spatial source feeds a mono send, read from its delay line with the centre delay (no ITD), so
air absorption and the rear low-pass (emission side) are in it, but not pan, head shadow or the rear
gain ([model](../../research/models/reverb.md)):

```
send = 10^((gain_db + reverb_send_db_source + reverb_send_db_scene) / 20)
       · g_dist(d; distance_model, ref_distance, max_distance, rolloff = room_rolloff)
       · p(d) · b(d) · g_motion_send · g_cone_send · y_c
       (· G_occ and the occlusion low-pass, in occlusion mode)

p(d) = L · min(d, ref_distance) / (1 m)                       (reverb_send_law "power", default)
L    = 1 / (d_c · sqrt(E_mid))
p(d) = 1                                                      (reverb_send_law "revised" and "efx")

b(d) = exp(−ln(1000) · d / (c T))           d ≤ R            ("power" and "revised")
b(d) = b(R) · R / d                          d > R
R    = reverb_radius_m, or c T / ln(1000)
b(d) = 1                                                      ("efx")
```

`g_cone_send` is the share of a [directed](#directivity) source, `Γ` with "power", `g_cone` with the other laws.
`p(d)` is the sound power of the source: `ref_distance` is the level its direct sound has 1 m away,
and nearer than `ref_distance`, where the direct sound does not grow any more, it is the power of a
point source whose direct sound is as loud as that. Direct sound and reverberation then differ by
the distance alone, whatever the source's `gain_db` and `ref_distance`
([ADR 0017](../adr/0017-reverb-send-by-sound-power.md)). A source whose direct sound does not fall
(`distance_model` `none`, or `rolloff` 0) has the power 1: `L` alone.

`L` brings the impulse response to the distance `d_c` at which reverberation (without `b`) and direct
sound are equally loud. `E_mid` is the energy of the response between 500 Hz and 2 kHz, both channels
together (all channels of surround; of ambisonics W alone), relative to a unit impulse. `d_c` is `reverb_critical_m`. Without it, it follows from the
preset: the critical distance of the place, `1 / sqrt(E_preset)` with `E_preset` the mid-band energy
that its gains and decay times give (closed form, at 48 kHz), times 2.5 for the 23 presets of open-air
places; and for the mix 10 dB less reverberation than there, `· 10^(10/20)`, a value chosen by ear
([E25](../../research/experiments/E25-reverb-balance.md)). With `panner = "binaural"` this last factor is 1: on headphones the
reverberation is what brings a sound out of the head ([ADR 0027](../adr/0027-the-room-on-headphones.md)). An impulse-response file without
`reverb_critical_m` is used as recorded, `L` = 1.

`reverb_send_db_source` is 0 when null; `room_rolloff` is `reverb_room_rolloff`, or the preset's
room rolloff factor (0 for nearly all presets). `T` is the environment's mid-frequency decay time:
the preset's `decay_time`, or the T30 of an impulse-response file between 500 Hz and 2 kHz (`b` = 1
when it cannot be measured). Within `R`, the reverberation a source excites has decayed by
`60 · (d/c) / T` dB when its direct sound arrives (Barron and Lee's revised theory); beyond `R`, the
listener's space receives the source's sound as the listener does, and its reverberation falls 6 dB
per doubling of distance; the default `R` is where both fall equally fast per log distance, at
−8.7 dB ([model](../../research/models/reverb.md), ADR 0014). With `efx` and room rolloff 0 the
reverberant level does not fall with distance (the classical diffuse field; the direct-to-reverberant
ratio falls 6 dB per doubling). Beds send only with an explicit `reverb_send_db`, taken from their
stereo mix.

The sum of all sends is convolved once per chunk (FFT overlap-add, tail carried to the next chunk)
with an impulse response that has the channels of the output:

- **EFX preset** (`reverb` = a name from `soundstage presets`): synthesized, seeded by the name. Early reflections: `8 + 16 · density`
  sparse ±1 taps per channel between `reflections_delay` and `reflections_delay + late_reverb_delay`, decaying by e⁻³ across that span. Late
  tail from `reflections_delay + late_reverb_delay`: noise (Gaussian, or velvet noise with `300 + 3700 · diffusion²` pulses/s when
  `diffusion` < 0.99), split into complementary 1/3-octave bands from 20 Hz (raised-cosine crossfades on a log-frequency axis, summing to
  1), each band times `exp(−3 ln 10 · t / T60(f_c))`, with
  `1/T60(f) = 1/T_m + (1/T_l − 1/T_m) / (1 + (f/f_l)⁴) + (1/T_h − 1/T_m) · (f/f_h)⁴ / (1 + (f/f_h)⁴)`, `T_m = decay_time`,
  `T_l = T_m · decay_lf_ratio`, `T_h = T_m · decay_hf_ratio` (limited to `60 / (−20 log₁₀(air_absorption_gain_hf) · 343)` when
  `decay_hf_limit`), `f_l = lf_reference`, `f_h = hf_reference`; 5 ms fade-in. Section energies per channel: `(gain · reflections_gain)²`
  and `(gain · late_reverb_gain)²`. Then first-order shelves: `gain_hf` above `hf_reference`, `gain_lf` below `lf_reference`. Length
  `late start + 1.1 · max(T)`, at most 15 s. For ambisonics the early taps of both stereo channels go into one response, each as a
  reflection from its own random direction, evenly spread over the sphere; the tail is independent noise per channel with `√2 / √(2l + 1)`
  of the level, a diffuse field. W then has the energy of both stereo channels. For surround each loudspeaker but C and LFE gets a tail of
  independent noise with the level `√2 · D`, and each early tap comes from a direction, drawn as for ambisonics, by the gains of
  [surround](#surround). The power of all channels is that of both stereo channels.
- **File** (`reverb` = a path): WAV, FLAC, OGG or AIFF, resampled to `fs`, mono duplicated to
  stereo (first two channels of multichannel files), used as recorded (no normalization); room
  rolloff 0 unless `reverb_room_rolloff` is set; `T` measured on the file. For ambisonics a file with `(n + 1)²` channels,
  4 and up, is AmbiX (missing higher channels stay silent, extra ones are left out); any other one comes from the left and the right as a bed does, a
  mono one with `√½` on each side. For reverberation from all around, use a preset or an AmbiX response.
- **Surround**: a file with as many channels as the output is used as recorded, in the order of the output. One with 4, 9, 16, … channels is
  AmbiX and decoded: its field in 5000 directions that are evenly spread over the sphere, each through the gains of [surround](#surround);
  degree `l` tapered by `P_l(r)`, `r` the largest root of `P_(n+1)`; scaled so that a diffuse field keeps the power of W. Any other file
  plays on L and R.
- **Binaural**: a preset and an AmbiX file are made for ambisonics of order 3 and decoded to the two [ears](#binaural); any other file is used as
  recorded, left and right.

The reverb return is added to the master and is its own stem `reverb`. **Pre-roll**: the sends of
the impulse response's length before the first output sample (at most the baked padding) are
rendered and fed to the bus, and only its output is discarded, so sound already playing at the
start of the render (or of a `--frames` sub-range) has its reverberation from the first sample.

## Cuts

- **Listener cuts** (camera switches from the bake, listener jumps detected by speed) split
  reception time into segments. Each segment uses its own listener trajectory (splines never cross
  a cut). The output around a cut is an equal-power crossfade of 10 ms between a second read with
  every parameter held at its value before the cut (delays, gains, pan, filters) and the new read.
  There is no Doppler sweep across the cut.
- **Source teleports** (`src_cuts` and jumps detected by speed): the source trajectory is
  piecewise; `s(t_e)` is evaluated in the piece that contains the emission time, so sound emitted
  before the jump still comes from the old place. Where the piece changes in reception time, the
  same 10 ms crossfade applies.

## Mixing and output

- Each source contributes `(g · y_L, g · y_R)` to its group bus, with `g = gain · g_dist · g_motion · g_cone · g_rear · G_occ` and pan gains
  applied per channel; for [surround](#surround) `g · y` times the gain of each loudspeaker, for ambisonics `g · y · Y_lm`; for headphones
  what the [ears'](#binaural) filters make of `g · y`.
- Master = Σ groups + reverb return, times `master_gain_db`. Stems are the group buses and the
  reverb return, kept as float32; they sum to the master (to about 1e-7).
- Off by default (final mixing happens in Resolve), in this order when requested
  ([model](../../research/models/mixing-and-loudness.md)):
  1. `--normalize LUFS`: one gain that brings the integrated loudness (BS.1770-4) to the
     target within 0.005 LU. It is measured again with the gain applied and corrected until it
     holds, since the meter's gate at −70 LUFS lets in more of a mix that is raised. A mix that lies
     below the gate as a whole is raised to a peak of −20 dBFS for the first measurement. Of ambisonics W is measured, as a mono file.
     The [table](#channels) has the weights of the other channels.
  2. `--limit DBTP`: offline true-peak limiter. Needed gain per sample `min(1, ceiling / tp)` from the
     8× oversampled true peak; sliding minimum over ±5 ms (look-ahead), then a moving average over
     5 ms, then release `level += (g − level)(1 − e^(−1/(0.08 s · fs)))` where the gain rises
     (instant fall); up to four passes until the 8× true peak is at the ceiling. The true peak is the highest of all
     channels, and all get the same gain.
  The same gains are applied to the stems.
- Output via libsndfile, for surround with the channel mask in the header (`WAVE_FORMAT_EXTENSIBLE`): WAV as `FLOAT` (32-bit float, default)
  or `PCM_24` with TPDF dither, FLAC, MP3 or OGG ([cli.md](cli.md#sound-files)).

## Culling

Shots with many sources skip what does not matter, within an error budget `cull_db` (−40 dB; null
turns culling off and the render is the full one, bit for bit). The rule
([model](../../research/models/culling.md), measured in
[E16](../../research/experiments/E16-culling.md)), per group and per decision block:

```
E_i            estimated energy of entry i in the block
skip the quietest entries while   Σ_skipped E_i  ≤  10^(cull_db / 10) · Σ_group E_i
```

The budget bounds the summed error of everything skipped, however many quiet sources add up (a
per-source threshold does not). Each group has its own budget, so a stem played alone keeps its
accuracy; beds count towards their group's total and are never skipped. Ties go by source order, so
renders stay deterministic (NFR-2).

**Render.** Decision blocks are 0.4 s (the momentary-loudness window); the render works in 4 s
chunks, and a voice skips a chunk when every block of it allows that.

1. Before setup, an upper bound per source and block from the baked positions: the straight-line
   distance at every baked sample, mapped to its reception time `t + d/c`;
   `E ≤ 10^(gain_db/10) · g_dist(d)² · g_motion² · max(1, g_rear²) · ms_peak · T`, times 9 (the
   most that a [ground](#ground-reflection) adds, `|Q| = 2`) where the source has one, plus the reverb
   send with its distance law, where `ms_peak` is the sample's highest 10 ms mean square and `T` the
   block length (one-shots only while they sound). Cone, occlusion, pan and filters only lower it.
   Sources that reach Mach 0.8 are always set up: their sound may come at other times than `t + d/c`.
   Group totals use the sample's mean square instead, times what obstacles leave of the source at
   500 Hz (`g²`, [occlusion](#occlusion)) in scene files with `src_detour`: a loud source behind a house
   does not make the others negligible. Sources skipped in every block 20 dB below the budget
   (`BOUND_MARGIN_DB`) are not set up at all.
2. After setup, per voice (one-shots with one renderer per trigger count per trigger): the gains on
   the control grid, the share of the sample's power each path's filters pass, and the dry signal's
   mean square around the emission time, per control point. The energy compared with the budget is
   that estimate widened by one control point (the largest of each point and its neighbours); the
   group totals are summed from the estimate itself:

   ```
   P = (g_L² F_L + g_R² F_R + g_send² F_send) · ms_dry(t − τ)          (ambisonics: W for L and R; surround: all channels)
   F_x = Σ_b w_b · Π_stages |H(p · f_b)|²
   ```

   `w_b` and `f_b` are the power shares and power-weighted centre frequencies of the sample's
   1/3-octave bands (mono downmix, at its own rate), `p` the pitch; the product runs over the
   path's filters (air absorption and rear cue on the emission side, then the ground's reflection,
   occlusion and head shadow per ear; the send's occlusion) with their parameters at that control
   point, evaluated every 16 control points and interpolated in between. `ms_dry` comes from 1 ms
   block sums of the sample or loop cycle before the interpolator's prefilter.
3. A skipped chunk is not rendered. Leaving a rendered chunk, the voice renders the first 10 ms of
   the skipped one with a raised-cosine fade-out; before a rendered chunk, the last 10 ms with a
   fade-in. A voice that resumes rebuilds its delay line and clears its filter states 50 ms before
   that (warm-up), so the rendered chunks match the full render (to 1e-9 in the tests).

**Bake.** At every visibility sample, the same estimate from the distance of the sound heard then
(retarded positions), the gain, distance law and the sample's level (read with Blender's `aud`),
one-shots while they sound (±0.5 s); the rule skips the rays of the quietest occluding
sources 20 dB below `cull_db`. The estimate knows no occlusion, which is what the rays are to find. Skipped samples get the visibility interpolated from the source's
computed samples (open where none was computed) and the ways around of the nearest one; the manifest records the skipped share
(`occlusion.culled_share`).

## Far field

With many sources, only the `detail_voices` loudest of each group (scene setting, default 64;
`null` = every source) get the full processing chain; the others are rendered by the far field
(FR-56, [model](../../research/models/level-of-detail.md), ADR 0013). Beds are always near.

**Tiers.** Per group and 4 s chunk, sources are ranked by the culling estimate from the baked
positions (distance law, gain, sample level, what obstacles leave, while they sound). A source is near in a chunk when it
ranks within `detail_voices`, or within 1.5 × `detail_voices` when it was near in the chunk before;
a silent one is far. Sources [faster than sound](#sources-faster-than-sound) are near in all chunks. When every source is near in every chunk the render is the one without the
far field, sample for sample. A near source's renderer is built for its run of near chunks only
(on a part of the control grid, with the 50 ms warm-up before it), so memory follows the near
voices alive at a time. At a change of tier both tiers render the first 100 ms of the chunk and
crossfade with gains `a, b` that keep the level for the expected correlation ρ of the two renders
(`a² + b² + 2ρab = 1`): ρ = 1 at pitch 1 with the `amplitude` panner, for surround and for ambisonics (the same dry signal and loop
phase), 0.7 with `binaural` (the decoded far field against a source's own filters), 0.5 with `hybrid` (ITD and head shadow
decorrelate the highs), 0 at any other pitch.

**Signal.** Per far voice and output sample:

```
e(t)  = (t − τ_read(t)) · 2 f_s                      emission index (τ_read as in the full chain)
u     = (e − origin) · pitch + phase                 position in the shared dry buffer (loops: mod period)
x     = optimal-2x read of the shared buffer at u     (prefiltered at 2 f_s, one buffer per sample file)
y_L,R += x · g(t) · g_L,R(λ) · w_bus(t)               into the group's buses
```

`g` is gain × distance law × level of motion × cone × rear level × fades. The cone of a source with a size has the level
`√(B + g_cone² (1 − B))`, with `B = Σ_b w_b / (1 + (f_b/f_c)²)` over the 1/3-octave bands of the sample. For the direct sound, `g` is also ×
the level that a [ground](#ground-reflection) gives the sample's spectrum, at the baked positions; `g_L,R` the pan law on the same lateral
sine as the full chain (screen mode included), for surround the [gains](#surround) of the loudspeakers, or for ambisonics and `binaural` the
harmonics `Y_lm` of the same direction. Geometry is evaluated every 4 control points from the baked positions, linear between baked samples,
with Newton steps for the retarded delay, and interpolated (the delay with Catmull-Rom). The buses are a distance band (none, then 25 m to
12.8 km, √2 apart: 20 bands) × open / occluded: a voice's weight goes to the two bands around its distance (linear in log distance) times a
share for each of open and occluded. Each bus is filtered by the air absorption of its band distance; the occluded buses also by a low-pass,
common to all. With `src_detour` that is a one-pole at 500 Hz, and a voice has the shares `√(B/X)` (open) and `√A − √(B/X)` (occluded) of
the shelf with this pole that has its [gains](#occlusion) at 62.5 Hz and 4 kHz; without it, the transmission's at `occlusion_cutoff_hz`, and
the shares are its visibility v and `(1 − v) · 10^(occlusion_gain_db/20)`. With `binaural` the sum of a group's buses is then
[decoded](#binaural) for the two ears. The reverb send gets `g` with the send's distance law and goes to one mono bus per distance band (the
same two bands and weights, open and occluded together), filtered by the band's air absorption.

With culling on, the skip before setup applies as usual; far voices are gated per decision block
by the rule on the estimates (10-control-point ramps), and near voices, the loudest of their group,
are not culled.

Left out compared with the full chain: ITD, head shadow (`binaural`: the ears' own filters, replaced by the decoder's), the rear low-pass (the rear cue stays as
its level), the per-band occlusion low-pass (also the send's, in occlusion mode; its gain stays),
the tone of a source with a size and the comb and tone of the ground's reflection (their levels stay), the playback-rate clamp. At a jump (cut, teleport) the
voice fades out and in over 8 control points instead of crossfading a held branch.

**Visibility in the bake.** With `detail_voices` set, the bake ranks the sources of each group at
every visibility sample by the same estimate (mean square of the sample, gain, distance law at the
retarded distance, while it sounds). Those within 2 × `detail_voices` get every path (the direct
path and the Fresnel rings, [occlusion](#occlusion)); the others only the direct path, 0 or 1 in
every band: the far field uses one broadband visibility. The ways around what hides these are looked for when a source
goes into hiding, after a cut and every 0.8 s, spread over the samples; those between have the ways of the nearest search
within the same time in hiding. The factor 2 covers the render's
hysteresis (1.5) and its ranking per 4 s chunk instead of per sample. `occlusion.direct_share` in
the scene file is the share of source samples baked this way; rendering with a larger
`detail_voices` (or `null`) than the bake warns, since some near sources then have the direct-path
visibility.

## Report metrics

- Master and each group (stem): sample peak (dBFS), true peak (dBTP, ITU-R BS.1770-4: 4×
  oversampled through a Kaiser low-pass with 32 taps per phase, β 8), integrated loudness (LUFS, ITU-R BS.1770-4 with pyloudnorm's K-weighting;
  a last window that is not full does not count), loudness range (LU, EBU Tech 3342: 3 s windows every 0.1 s, K-weighted, gated at
  −70 LUFS and 20 LU below the mean, 95th minus 10th percentile). Peaks are the highest of all channels; loudness is that of
  the channels that the [table](#channels) names.
- `channels`, `channel_names`: what the channels are, in the order of the file.
- Per source: id, group, sample, active frame range, distance min/max (m), delay min/max (ms),
  playback rate min/max, level of motion min/max (dB), peak contribution (dBFS, with the master and
  normalization gains), frames with peak above −60 dBFS, and with visibility: its range (mean over
  bands, per frame) and the frames below 0.5; with culling, the seconds during which the source was
  skipped (`culled_s`).
- `culling`: the budget, sources, sources skipped before setup and skipped entirely, and the share
  of voice time rendered.
- `reverb`: the environment's name; `processing`: what normalization and limiter did.
- `warnings` and `hints`: [cli.md](cli.md#warnings-and-hints).

## Tuning (Phase 2, #15)

The Phase 2 starting values were judged by ear on the flyby and a 115-source real shot, on
headphones and loudspeakers, against the `power` pan law and a render without Doppler or ear model.
Both pan laws sounded right; `sine` stays the default because it is the standard constant-power
sin/cos law of mixing consoles, DAWs and OpenAL Soft. ITD 0.5, head shadow 0.5 and the rear cue
(6 kHz, −2 dB) were kept. Values marked *(tune)* below belong to Phase 3 and are still to be judged
by ear.

## Defaults

| Constant | Default | Where set |
|---|---|---|
| Sample rate `fs` | 48000 Hz | scene `sample_rate` |
| Speed of sound `c` | 343.0 m/s at 20 °C, with the root of the absolute temperature | scene `air_temperature_c`, `speed_of_sound` |
| Control rate `f_ctl` | every 48 output samples (1000 Hz at 48 kHz) | engine constant `CONTROL_STEP` |
| Level of moving sources | `doppler_level` 1 (physical), at most +24 dB (Mach 0.75 to 1.25), of a source from Mach 1.25 on +12 dB, averaged over 11 control points | scene `doppler_level`; engine constants `levels.MOTION_MACH_MAX`, `levels.SUPERSONIC_MARGIN`, `geometry.MACH_POINTS` |
| Direction fades out within | 2 head radii (17.5 cm) | engine constant `panning.PASSING` |
| Retarded-time solver | 2 fixed-point steps, then Newton to 1 ns (at most 8 steps) | engine constants |
| Playback-rate clamp | [0.25, 4.0] | engine constant |
| Kink in a trajectory | spike in the acceleration above 200 m/s² | engine constant |
| Teleport speed | 3 × speed of sound; a single step at the speed of sound with less than half of it before and after | scene `teleport_speed`; `geometry.teleports` |
| Faster than sound | looked for from Mach 0.8; emission grid 1 ms; followed back 60 s | engine constants `levels.NEAR_SONIC`, `branches.*` |
| Sonic boom | none; shape factor 0.087; at least 0.12 s between the shocks from 5 m of length on; rise 2.5 ms at 55 Pa, `T` at most 5 % of the duration; rumble with `t_c` 0.012 durations; formulas from Mach 1.05 | source `boom_length_m`, `boom_gap_s`, `boom_db`; engine constants in `boom.py` |
| Interpolator | `optimal2x` (standard), `sinc` (high) | scene `quality` |
| Channels | `stereo`; loudspeakers of `5.1` and `7.1` at the azimuths of [surround](#surround); ambisonics of order 1 (4 channels), at most 7 | scene `channels`, `ambisonic_order` |
| Pan law | `sine` (tuned) | scene `pan_law` |
| Pan reference | `screen`, with the screen edge at 16.5° (16:9 at 3 picture heights) | scene `pan_reference`, `screen_edge_deg` |
| Air temperature / humidity | 20 °C / 50 % | scene `air_temperature_c`, `air_humidity_pct` |
| Head radius `a` | 0.0875 m | scene `head_radius` |
| ITD scale (hybrid) | 0.5 (tuned) | scene `itd_scale` |
| Level-difference limit (hybrid) | 12 dB at ±90° (tuned) | scene `ild_limit_db` |
| Growth of the level difference close to the head (hybrid, binaural) | 0.5 (half of a rigid sphere's), no more than at 1.25 head radii | scene `near_ild`; engine constant `panning.NEAREST` |
| Head shadow (hybrid) | 0.5 (tuned) | scene `head_shadow` |
| Head (binaural) | Neumann KU 100, two equal ears | scene `hrtf`; `engine/data/head_ku100.npz` |
| Ears' filters (binaural) | order 15, 2.7 ms; delays of order 8; decoder of order 3, 4 ms | engine constants in `hrtf.py` |
| Air absorption scale | 1 (ISO 9613-1) | scene/source `air_absorption` |
| Air absorption filter | 2 sections with zeros; fit to ISO below 60 dB, at least 60 dB beyond | engine constants `filters.AIR_*` |
| Rear cutoff / gain | 6000 Hz / −2 dB (tuned) | scene `rear_cutoff_hz`, `rear_gain_db` |
| Occlusion transmission | −30 dB, low-pass 1500 Hz *(tune)* | scene `occlusion_gain_db`, `occlusion_cutoff_hz` |
| Scattered into the shadow of an obstacle | −25 dB | engine constant `SCATTERED_DB` |
| Occlusion smoothing | 60 ms falling / 150 ms rising *(tune)* | engine constants `OCCLUSION_ATTACK_S`, `OCCLUSION_RELEASE_S` |
| Visibility | 10 Hz, bands 250 / 1000 / 4000 Hz, 4 points each + direct path | scene `occlusion_rate`; bake constants |
| Occluders | bounding boxes ≥ 2 m diagonal | scene `occluder_min_size`; object `sfx_occluder` |
| Source size for visibility | 0.25 m | source `occlusion_radius` |
| Ground | none; objects with `sfx_ground` always count | scene `ground`; object `sfx_ground`; source `ground_reflection` |
| Search for the ground | 10 Hz; 5 rays, of which 3 agree; unmarked meshes at least 3.5 m wide, height at most 0.45 of the width | bake constants in `blender/ground.py` |
| Ground filter | 10 one-poles, 30 Hz to 12 kHz, gains every 8 ms | engine constants in `ground.py` |
| Turbulence | C_v² 0.12 m^(4/3)/s², C_T² 0.008 K²/m^(2/3), ways at most 10 m apart, wind 2 m/s | engine constants in `ground.py` |
| Reverb | none; send 0 dB, room rolloff from the preset, send law `power` with the preset's critical distance, 10 dB drier (not with `binaural`), and R = c T / ln(1000) | scene `reverb`, `reverb_send_db`, `reverb_room_rolloff`, `reverb_send_law`, `reverb_critical_m`, `reverb_radius_m`; source `reverb_send_db` |
| Limiter | look-ahead 5 ms, release 80 ms, 8× true peak | `mix.true_peak_limiter` |
| Instances per tagged object | 32 closest | scene `instance_limit` |
| Cut crossfade | 10 ms | engine constant |
| Loop seam crossfade | 50 ms, correlation-adaptive | source `loop_crossfade` |
| Variation of takes | none; a varied pitch in 64 steps over its range | source `variants`, `gain_jitter_db`, `pitch_jitter`; `takes.PITCH_STEPS` |
| Animated pitch | not below 0.01 | bake constant `animated.LOWEST_PITCH` |
| Band limit of a file | beyond 1.1 × the band of the output | engine constant `signals.BAND_MARGIN` |
| Level of contacts | 6 dB per doubling of the speed, 0 dB for the fastest; from 0.1 m/s; gaps up to 10 % of the size, at most 0.1 m ([model](../../research/models/contacts.md)) | source `contact_level`, `contact_speed`, `contact_min_speed`, `contact_reach` |
| Far field | `detail_voices` 64 per group; hysteresis 1.5; tier crossfade 100 ms; geometry every 4 control points; 20 distance bands (√2 apart) | scene `detail_voices`; engine constants in `farfield.py` |
| Culling | budget −40 dB per group; 0.4 s decision blocks, 4 s chunks; upper bounds 20 dB below; fades 10 ms, warm-up 50 ms | scene `cull_db`; engine constants `cull.BLOCK_S`, `output.CHUNK_BLOCKS`, `levels.BOUND_MARGIN_DB`, `schedule.CULL_FADE_S`, `source.WARMUP_S` |

## References

- J. O. Smith, *Physical Audio Signal Processing*, "Doppler Simulation" and "Time-Varying Delay
  Line Reads" (CCRMA).
- J. O. Smith, S. Serafin, J. Abel, D. Berners, "Doppler Simulation and the Leslie", DAFx-02.
- C. P. Brown, R. O. Duda, "A Structural Model for Binaural Sound Synthesis", IEEE Trans. Speech
  and Audio Processing 6(5), 1998 (spherical-head shadow and ITD).
- R. S. Woodworth, *Experimental Psychology*, 1938 (ITD formula).
- C. Armstrong, L. Thresh, D. Murphy, G. Kearney, "A Perceptual Evaluation of Individual and Non-Individual HRTFs: A Case Study of the
  SADIE II Database", Applied Sciences 8(11), 2018 (the KU 100's measurements); O. Berebi et al., "Ambisonics Binaural Rendering via Masked Magnitude
  Least Squares", arXiv:2501.18224, 2025 (decoder).
- C. Nachbar, F. Zotter, E. Deleflie, A. Sontacchi, "ambiX – A Suggested Ambisonics Format", Ambisonics Symposium 2011; RFC 8486,
  *Ambisonics in an Ogg Opus Container*, 2018 (order and normalization of the channels, stereo from them).
- V. Pulkki, "Virtual Sound Source Positioning Using Vector Base Amplitude Panning", J. Audio Eng. Soc. 45(6), 1997; F. Zotter,
  M. Frank, "All-round ambisonic panning and decoding", J. Audio Eng. Soc. 60(10), 2012 (surround).
- ITU-R BS.775-4 (5.1, LFE, folding down to stereo) and BS.2051-3 (azimuths of 5.1 and 7.1), 2022.
- H. W. Carlson, *Simplified Sonic-Boom Prediction*, NASA TP-1122, 1978; J. B. Lonzaga et al., *PCBoom 7 Technical
  Reference*, 2nd ed., NASA/TM-20250003228, 2025 (shape of a shock).
- K. A. Bradley et al., *Sonic Booms in Atmospheric Turbulence (SonicBAT)*, NASA/CR-2020-220509, 2020, and J. W. Reed, NASA CR-132388, 1974 (rise
  times); S. C. Crow, "Distortion of sonic bangs by atmospheric turbulence", J. Fluid Mech. 37(3), 1969 (rumble).
- ISO 9613-1:1993, attenuation of sound during propagation outdoors, part 1: absorption by the
  atmosphere.
- V. Zavalishin, *The Art of VA Filter Design*, rev. 2.1.2, 2020 (TPT one-pole and state-variable
  filters).
- M. Barron, L.-J. Lee, "Energy relations in concert auditoriums. I", J. Acoust. Soc. Am. 84(2),
  618–628, 1988 (the revised theory of reflected sound level over distance).
- O. Niemitalo, *Polynomial Interpolators for High-Quality Resampling of Oversampled Audio*, 2001.
- V. Zavalishin, *Preserving the LTI system topology in s- to z-plane transforms*, 2008.
- OpenAL 1.1 specification, distance models and cones.
- ITU-R BS.1770-4, loudness and true-peak measurement; EBU R128; EBU Tech 3341 (loudness meter
  test signals), EBU Tech 3342 (loudness range).
- N. Tsingos, J.-D. Gascuel, "Soundtracks for Computer Animation: Sound Rendering in Dynamic
  Environments with Occlusions", Graphics Interface 1997 (Fresnel-zone visibility).
- Y. Miki, "Acoustical properties of porous materials – Modifications of Delany-Bazley models", J. Acoust. Soc. Jpn. (E) 11(1), 1990 (impedance of the ground).
- D. Lincke, T. Schumacher, R. Pieren, J. Acoust. Soc. Am. 153(1), 2023 (coherence between two ways through turbulent
  air).
- EFX reverb presets (OpenAL Soft `efx-presets.h`); J. A. Moorer, "About This Reverberation
  Business", 1979 (decaying noise); V. Välimäki et al., "Late Reverberation Synthesis Using
  Filtered Velvet Noise", 2017.
