# Sources faster than sound

A source that comes in faster than sound arrives before its sound does. Nothing is heard until its Mach cone passes; then
everything at once: the boom, the flight away, and the approach played backwards.

## Model

**Two emissions at one time.** What the source `s` emits at `e` is received by the listener `p` at

```
R(e) = e + |s(e) − p(R)| / c                 R' has the sign of 1 − M_r
```

`M_r` is the source's speed towards the listener over the speed of sound. Below Mach 1 `R` always rises and every moment has one emission
([retarded time](retarded-time.md)). A source that approaches faster overtakes its own sound: `R` falls, and what was emitted last is
heard first. Once it no longer comes closer at the speed of sound, `R` rises again. `R` has its minimum there: before it
nothing is received, after it two emissions at every moment. The minimum is the Mach cone passing the listener. In a straight flight at
Mach `M` that passes at a distance `b` at the time 0 it is heard at

```
t = b √(M² − 1) / (M c)              emitted at  −b / (c √(M² − 1)),  from a distance  b M / √(M² − 1)
```

A source that breaks the sound barrier on its way has a third stretch: its start, still slower than sound, is heard before the
cone and goes on beside the other two until it has been played.

**Each one is a sound of its own**, with its own place, Doppler, level and filters. For a tone of frequency `f`

```
heard at   f / (1 − M_r)              negative: backwards
level      1 / (1 − M_r)²             as for every moving source
```

An approach head on at Mach 1.5 is heard backwards an octave higher and 12 dB louder than at rest, at Mach 2 backwards at its normal pitch and
level, at Mach 3 an octave lower and 12 dB quieter. The flight away sounds as from any fast source: 400 Hz for a tone of 1 kHz at Mach 1.5.
The pressure of the backwards sound has the opposite sign, which nobody hears.

**The boom** is another thing: not the sound of the engines, but the air that the body pushes aside, piled up on the cone. Far away
it is an N-wave: a shock, a steady fall through zero, a second shock. Its strength and length depend on the length `l` of the body, its
speed and the distance `b` at which it passes (Carlson 1978, equations 1 and 2, for even air and without the ground):

```
Δp = p₀ · K_S · (M² − 1)^(1/8) · (l / b)^(3/4)                       p₀ = 101325 Pa,  K_S = 0.087
Δt = (3.42 / c) · K_S · M / (M² − 1)^(3/8) · b^(1/4) · l^(3/4)
```

A fighter 15 m long that passes at 100 m with Mach 1.5 makes 2.2 kPa, 161 dB, for 29 ms: two bangs so close that they are nearly one,
and a thud around 25 Hz. An airliner's, 170 ms, is a double bang. A bullet makes 0.2 ms: one crack. The shocks are not
infinitely steep, or the crack would have no upper limit. Air spreads a steady shock to `½ (1 + tanh(t / T))` with

```
T = 47.88 Pa · 1 ms / Δp             at most 5 % of Δt, so that a short wave keeps its two shocks
```

(PCBoom: 1 ms at 1 lb/ft²). For the fighter that is 22 µs; the crack then reaches beyond 10 kHz. An airliner's at 74 Pa has 0.6 ms and is duller.

**The boom in a mix.** Sounds have no absolute level here: `ref_distance` says where a file is heard at its own level. The boom gets the same
anchor. Beside the source at `ref_distance` its shocks reach full scale at Mach √2, times `gain_db` and `boom_db`, and from there
its own law holds:

```
gain = (M² − 1)^(1/8) · min(ref_distance / b, 1)^(3/4)
```

It gets quieter with distance than other sounds do: 4.5 dB instead of 6 dB per doubling. It is therefore not played through the
source's distance law, and what the air swallows is already in its rise time.

## Choices

| Question | Choice | Alternatives and why not |
|---|---|---|
| What is heard after the cone | Both sounds, each through the full chain | The flight away alone, as "the" sound of the source: at Mach 1.5 the backwards approach is 10 dB louder ([E30](../experiments/E30-faster-than-sound.md)). Silence where no single solution is found, as until 0.2.0: at Mach 2 nothing is heard of the pass at all. |
| How the emissions are found | `R` on a grid of 1 ms, its turning points by bisection, and in each stretch between them Newton steps held in the grid's interval | Several starting values for the solver of slower sources: does not say how many solutions there are, and finds the wrong one near the cone. Scattering each emission to its time of reception: exact, and the reference in E30, but the delay lines, filters and culling of the engine all work in the listener's time. |
| At the cone | Rate at most 4, level at most +24 dB, as for all sources, faded in over 10 ms | Without limits: both are infinite there for a point. The size of a real source limits them. |
| The boom | Asked for, by the length of what flies | Always: a scene unit too large or a time-lapse would bang unasked, and a dragon or a spaceship in vacuum may not want one. From the object's bounding box: the emitter is often an empty or a speaker, not the ship. |
| Shape of the boom | N-wave of the far field | Whitham's F-function of the actual body: needs its cross section along the axis, for the near field of a few lengths only. A recording: any file can be triggered at the frame that the report names. |
| Its level | Full scale at `ref_distance` | Its pascals against those of the source's own sound: files have none. `boom_db` sets the balance. |
| Its lowest Mach number | 1.05 in the formulas | `(M² − 1)^(−3/8)` grows without limit towards Mach 1. |
| Ground, obstacles | The boom and the sounds of a source faster than sound have no reflection from the ground. Obstacles count as for the sound emitted last | A plane and a filter for each stretch: four more signals for a source that is far above the ground in most shots. `boom_db` = 6 is what hard ground adds. |
| Not wanted | `--set speed_of_sound=…` above the source's speed | A switch for "no physics": the delay would still need a value, which this gives. |

## Implementation

`engine/branches.py`: `arrivals` (the stretches and the cones), `runs` and `emissions` (on the control grid), `packed`: sounds that
follow each other share a signal path, a *lane*. `geometry.SceneGeometry.paths` returns one `Path` per lane, `source.make_renderers`
one renderer for each. Sounds that are heard backwards read the reversed sample (`signals.Reversed`) at `2 t − τ`, so that the
delay line, its interpolators and its limits work as for all others. A listener that is itself about as fast as sound (above Mach 0.9)
gets the single solution for that part of the shot. With `doppler` below 1 no sound overtakes another: one path, with what was emitted last.

`engine/boom.py`: the wave comes from its Fourier transform, so its shocks fold nothing back below half the sample rate and it lies exactly in time.
It plays as a one-shot from where the cone comes from.

`blender/heard.py` finds the places from which such a source is heard in the bake, for the rays of [occlusion](occlusion.md).

Sources from Mach 0.8 on are never left out before setup ([culling](culling.md)); those faster than sound are never in the far field.

## Verification

- [E30](../experiments/E30-faster-than-sound.md): against a reference that scatters every emission to its time of reception, within
  0.002 dB with a residual below −72 dB; the cone to 0.004 µs; the two examples of TP-1122 to 1 %.
- `tests/test_supersonic.py`: the cone of straight flights; frequency and level of both sounds; the order of clicks; a camera that moves;
  the sound barrier; the boom's time, level and length in the mix; what the report says.
- `tests/test_blender_occlusion.py::test_visibility_of_a_source_faster_than_sound`: the bake looks where the sound comes from.

## Limits

- The N-wave is that of the far field, many lengths away. Close by, the wave still has the shape of the body, and Carlson's law is
  meant to be on the safe side: at less than two lengths it is 3 dB above the strongest boom measured.
- The strength is for aircraft with their volume and lift. For rifle bullets it is 4 dB below Whitham's
  law, which knows the thickness too, and measured peaks lie another 2 dB higher: give them 2.5 times their length
  ([E30](../experiments/E30-faster-than-sound.md)).
- Even air, straight cones. Real booms bend with the temperature, get distorted by turbulence, and are focused by an accelerating or turning
  aircraft into a boom several times as strong, a U-wave. Here every cone brings an N-wave.
- No secondary booms from high in the atmosphere, no reflection from the ground.
- A step of more than 3 times the speed of sound between two baked samples is a teleport (`teleport_speed`), and a single step faster than
  sound between slow ones is a jump. A bullet at Mach 2.9 flies; one at Mach 3.5 needs a higher `teleport_speed`.
- A camera that flies along beside a supersonic source, outside its cone, hears nothing. That is so, and is rarely what a film wants.
- Before the first baked frame, a source that comes in faster than sound is followed straight back for up to 60 s.
- Obstacles: one visibility for all sounds of a source, that of the sound emitted last.

## References

- H. W. Carlson 1978 (`carlson1978`): strength and duration of the boom, with worked examples.
- PCBoom 7 technical reference (`pcboom2025`): shape and rise time of the shocks, focused booms.
- G. A. Flamme, W. J. Murphy 2019 (`flamme2019`): N-waves of bullets, Whitham's law and measurements.
- Moving sources and their level: [level of moving sources](source-motion.md).
