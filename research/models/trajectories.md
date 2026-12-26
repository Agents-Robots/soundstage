# Trajectories

Turning the baked positions (one sample per sub-frame, 120 Hz at 30 fps with 4 sub-frames) into
continuous functions of time that can be evaluated at any emission or reception time.

## Model

- **Positions** (sources and camera): cubic splines in time (scipy `CubicSpline`, not-a-knot),
  per **piece** and, within a piece, per **segment between kinks**.
  - A *piece* ends at a cut (camera switch) or a teleport (a jump faster than `teleport_speed`,
    default 3 × the speed of sound, or a single step faster than sound with less than half its speed
    before and after). Pieces are separate trajectories; crossing from one to
    the next is a *jump* with a crossfade ([cuts and teleports](cuts-and-teleports.md)).
  - A *kink* is a sample where the velocity jumps: keyframed motion that starts, stops or turns
    instantly. There the acceleration `a_i` between the samples is a spike. With the accelerations two
    samples before and after, `a_{i−2}` and `a_{i+2}`, sample `i` is a kink if
    `|a_i − (a_{i−2} + a_{i+2}) / 2|` exceeds both 200 m/s² (about 20 g) and `|a_{i+2} − a_{i−2}|`.
    Segments meet at a kink with continuous position, so a kink is not a jump.
- **Camera rotation**: scipy `RotationSpline` per segment (rotation vectors cubic in time;
  continuous angular rate and acceleration).
- Outside its sample range a piece is held at its end value (velocity zero there).

```mermaid
flowchart LR
    S["baked samples"] --> C{"speed between samples<br/>> teleport_speed, or<br/>one step faster than sound?"}
    C -- yes --> PIECE["new piece<br/>(jump: crossfade)"]
    C -- no --> K{"spike in the<br/>acceleration?"}
    K -- yes --> SEG["new spline segment<br/>(position continuous)"]
    K -- no --> SAME["same spline"]
```

## Choices

| Question | Choice | Alternatives and why not |
|---|---|---|
| Position interpolation | Cubic spline, not-a-knot | Linear: velocity steps at every sample (120 Hz), the playback rate would step accordingly. Modified Akima ("makima"): no ringing but not exact for constant acceleration (errors ~1e-7 m), and at an instant velocity jump it still overshoots inside the adjacent interval (measured 1.129 against a steady rate of 1.095), because any C¹ curve through a velocity step must. |
| Kinks | Split the spline at kinks | Without splitting, the spline rings around a kink: the flyby's ship, standing still until frame 1 and then moving at 30 m/s, got a playback-rate peak of 1.112 against the physical 1.094 (+1.8 %, about 30 cents) for a few frames. With splitting the rate steps from 1.000 to 1.094. |
| What a kink is | A spike of the acceleration against its neighbours, above 200 m/s² | Any acceleration above 200 m/s² (until 0.1.3): a racer at 170 m/s in a curve of 40 m has 720 m/s² at every sample, so its track became a polygon with velocity steps of 3 m/s at the bake's sample rate ([E21](../experiments/E21-fast-motion.md)). Two samples away, not one: a kink between two samples spreads over both. An instant start of even slow motion exceeds the 200 m/s² at 120 Hz sampling (1.7 m/s); below, the overshoot of a small velocity change is inaudible. |
| Rotation interpolation | `RotationSpline` | Piecewise slerp: angular rate jumps at every baked sample, so pan and ITD would change rate in steps. Quaternion components with a spline: not normalized, not uniform in angle. |
| Teleport detection | In the engine from the baked positions | In the bake: the threshold could only change with a re-bake. The scene format's `src_cuts` stays honoured for tools that know their teleports. |

Rotation interpolation has no kink handling: a camera that starts panning instantly gets a small
angular-rate overshoot, which only affects pan and ITD slightly (not pitch).

Motion that was itself stored as straight lines between frames (point caches, some imported simulations) has
a real corner at every frame, and the playback rate steps there. Shaking above about 3 Hz at
thousands of m/s² needs more than one sample per frame (the default is 4) to be told from corners.
Simulations that are not baked in the .blend would not even be lines but steps; the bake runs them once
beforehand ([Blender notes](blender-integration.md)).

## Verification

- `tests/test_gain_pan.py`: pieces are not interpolated across a teleport; constant velocity and
  constant acceleration are reproduced exactly between samples; a start/stop and a corner on a 74 g
  circle are found as kinks, circles of 9 g and 74 g are not; the velocity on the 74 g circle is exact
  between the samples.
- `tests/test_cuts.py::test_no_pitch_overshoot_where_motion_starts`: playback rate never exceeds
  the steady value by more than 0.2 % where motion starts.
- [E09](../experiments/E09-flyby-doppler.md): the flyby's ship has a rate range of 0.920 to 1.094.

## References

- scipy [`CubicSpline`](https://docs.scipy.org/doc/scipy/reference/generated/scipy.interpolate.CubicSpline.html),
  [`RotationSpline`](https://docs.scipy.org/doc/scipy/reference/generated/scipy.spatial.transform.RotationSpline.html),
  [`Akima1DInterpolator`](https://docs.scipy.org/doc/scipy/reference/generated/scipy.interpolate.Akima1DInterpolator.html).
