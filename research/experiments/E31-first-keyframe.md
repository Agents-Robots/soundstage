# E31: a motion that starts at full speed with the first keyframe

**Question.** Most shots are keyed from their first frame on: a car crosses the picture between two keys, and before the first one Blender
has it standing still. Sound takes time, so what is heard at the start of the shot was emitted before it, by a car that
stood. How wrong is that, and what does it take to do better? The answers are behind the choices in
[trajectories](../models/trajectories.md). On the way another error turned up: vehicles that were hidden by their own bodies
([occlusion](../models/occlusion.md)).

## Setup

`e31_first_keyframe.py`. No Blender: the script uses the bake's rules (`blender/runup.py`, `blender/heard.py`) and the engine.

1. A source plays a tone of 1 kHz, one position per frame at 30 fps, 3 s of padding before the shot. Rendered three times: on its way all the
   time (the reference); standing still until the first frame; and with the same positions after `runup.continued` has
   followed them straight back. Pitch and level of the tone until the sound of the first frame arrives, without 30 ms at either end. For
   sounds that take less than 90 ms there is nothing to measure in between, so for them only the place counts.
2. Which motions the rule takes for "in full motion", by the way in the first two frames.
3. A car whose sound comes from the middle of its body passes 15 m beside the camera. The bake looks whether anything stands
   between the camera and the place where the sound was emitted. Up to 0.2.0 it put a moving body where it was at `t − r / c`, with its
   distance `r` at the time `t` of the sample; now at the time that satisfies the equation, as for the sound. How far ahead of its own
   sound is the body, and for how long does it cover it?

## Results

Output of `e31_first_keyframe.py`.

**1. Until the first sound of the moving source arrives: the largest error against a source on its way before**

| Motion | arrives (s) | standing still: pitch (cents) | level (dB) | place (m) | followed back: pitch (cents) | level (dB) | place (m) |
|---|---|---|---|---|---|---|---|
| car, 24 m/s, 124 m away | 0.361 | −122.2 | −1.17 | 13.60 | 0.0 | 0.00 | 0.00 |
| car braking at 5 m/s² | 0.361 | −131.6 | −1.18 | 14.40 | −9.9 | −0.08 | 0.85 |
| racer, 170 m/s, 300 m away | 0.879 | −1182.7 | −11.53 | 226.67 | 0.0 | 0.00 | 0.00 |
| car in a curve of 50 m, 20 m/s, 150 m away | 0.461 | −98.1 | −0.97 | 13.95 | +7.4 | +0.02 | 2.05 |
| drone in a circle of 3 m, 9 m/s, 6 m away | 0.020 | – | – | 0.30 | – | – | 0.03 |
| walker, 1.4 m/s, 5 m away | 0.015 | – | – | 0.05 | – | – | 0.00 |

![Pitch of a car and of a racer that start with the first keyframe](../figures/e31_first_keyframe.png)

**2. Which motions are followed back**

| Motion | first frame (m) | second (m) | followed back |
|---|---|---|---|
| keys with straight lines between them, 24 m/s | 0.800 | 0.800 | yes |
| Blender's own keys, which ease in: 72 m in 3 s | 0.026 | 0.079 | no |
| a car pulling away at 5 m/s² | 0.003 | 0.008 | no |
| a fall | 0.005 | 0.016 | no |
| a throw straight up at 10 m/s | 0.328 | 0.317 | yes |
| a car braking at 10 m/s² from 10 m/s | 0.328 | 0.317 | yes |
| a step from key to key | 5.000 | 0.000 | no |

**3. A car of 4.5 × 1.8 m that comes by 15 m beside the camera, from 300 m away**

| Speed (m/s) | up to 0.2.0: body ahead of its sound, 100 m away (m) | in its way (s) | until the car is heard from (m) | now: ahead (m) | in its way (s) |
|---|---|---|---|---|---|
| 15 | 0.2 | 0.0 | – | 0.000 | 0.0 |
| 30 | 0.8 | 0.3 | 296 | 0.000 | 0.0 |
| 40 | 1.4 | 6.4 | 168 | 0.000 | 0.0 |
| 60 | 3.1 | 7.2 | 78 | 0.000 | 0.0 |
| 100 | 8.4 | 1.3 | 33 | 0.000 | 0.0 |
| 170 | 21.9 | 0.0 | – | 0.000 | 0.0 |

## Conclusion

- Taken literally, the shot starts with a car that is heard standing, and after 0.36 s its pitch steps up by 1.2 semitones and its level by
  1.2 dB. A racer steps up by an octave after 0.88 s. The picture shows nothing at that moment.
- Followed straight back, a straight motion is exact. A braking car and a curve come within 10 cents: the step that is left when the shot's own
  motion takes over is below what is heard as one.
- What starts from rest stays at rest: Blender's own keys, which ease in, a car that pulls away, a fall. Their first two frames cover ways
  in the ratio 1 : 3. A throw is followed back too, for the few milliseconds that its sound takes; it went off at full speed as well.
- The body of a vehicle of length `l` was ahead of its sound by `d · M²` at a distance `d`, and so between it and the camera from about
  `l / (2 M²)` on: a car at 40 m/s beyond 168 m, at 60 m/s beyond 78 m. It was muffled as if behind a wall, and came into the open in the middle of its
  approach. Faster ones that pass to the side were spared for most of the way because the body was too far ahead to be in the line; those that come straight
  at the camera were not.

What this does not show: how an animator meant the time before the first key. A shot of something that is supposed to be started off at the
first frame, at full speed and without an ease, now has it coming in. A loop with `frame` = first frame, which has no sound before, or keys that ease
in say otherwise.

## Reproduce

```bash
.venv/bin/python research/experiments/scripts/e31_first_keyframe.py
```
