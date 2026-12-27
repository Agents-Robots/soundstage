# `boom`: Faster than sound

A jet faster than sound arrives before its sound does. It passes in silence; then its Mach cone sweeps over the camera, and
everything is heard at once: the two bangs of the sonic boom, the flight away, and the approach played backwards. All of it follows from the
motion in the scene and the length of the jet.

| | |
|---|---|
| Length | 13 s (390 frames) |
| Set | a dry lake between hills; day |
| Features | sources faster than sound, sonic boom (`boom_length_m`, `boom_db`), propagation delay |
| Reverb | `mountains` |

## Title page

| Element | Text |
|---|---|
| Title | Faster than sound |
| Claim | A jet at Mach 1.5 overtakes its own sound. Nothing is heard until its Mach cone has passed; then come the sonic boom and the engine, from where it came and from where it went at once. |
| Code chip | `boom_length_m = 15` |
| Listen for | the silence while the jet passes, and the double bang after it. |

## Scene

The jet, 15 m long, flies along a straight line at Mach 1.5 (514.5 m/s), 25 m above the lake. Its nozzle, where the sound comes from, passes
the camera at a distance of 150 m, 3 s into the pass. The camera stands on the lake (1.7 m high, 52 mm) and turns after the
jet, a little late, as a person does. Old fence posts 17 m away show how fast it turns.

| Moment | Seconds after the closest point | Why |
|---|---|---|
| First bang | 0.266 | half the time between the bangs before the cone |
| The Mach cone passes the camera | 0.326 | `b √(M² − 1) / (M c)`; the nozzle is 168 m past the closest point by then |
| Second bang | 0.386 | at least 0.12 s between the bangs of things of 5 m and more (`boom_gap_s`); by length and distance it would be 0.032 s |

The jet flies through the title page as well, with its engine on from the first frame: what it sent out there is heard as the backwards
approach late in the pass.

## Pass

| Pass | Frames | Label | Setting | What is heard |
|---|---|---|---|---|
| `jet` | 91–390 (10 s) | Jet at Mach 1.5, 150 m away | `boom_length_m=15  boom_db=6` | wind; the double bang and its echo from the hills; the engine, falling away |

## Sounds

| Source | Sample | Tag |
|---|---|---|
| `boom.jet.engine` | starter sound `jet` | loop on the nozzle, `ref_distance=30`, `boom_length_m=15`, `boom_db=6` |
| `boom.jet.wind` | starter sound `wind` | bed, `gain_db=-26` |

Both are written to `samples_root` by `soundstage.starter`. The limiter's ceiling is −1.5 dBTP: only the boom reaches it. Loudness
is reported, not set, because the pass is one bang between quiet stretches (S1).

## Picture aids

A plan at the upper right (`overlay.cone_map`) in the plane of the flight and the camera: the line of flight, a dot at the jet's nose, and the Mach
cone behind it, filled where the jet's sound has arrived. The camera's dot changes from white to amber when the cone of the nose has passed it, a frame after
the first bang.

## Requirements

- **R1** Constant speed on a straight line, through the title page too.
- **R2** The engine starts at the first frame and fades out early enough that its last sound has arrived 1.6 s before the end of the pass (C5: the
  echo has died away).
- **R3** No occluders: the hills send the echo through the preset, not through their geometry.
- **R4** The overlays are shown for the whole time the shutter is open (motion blur is on, unlike in the other sections).

## Known answers

Probes on the nozzle: a 1 kHz sine without a boom, and the boom alone, 60 dB over its tone.

| What | Expected |
|---|---|
| The jet's stem before the first bang | nothing |
| Middle of the two bangs after the closest point | 0.326 s ± 5 ms |
| Between the bangs | 0.120 s ± 5 ms |
| Sine 0.5, 1.0 and 1.5 s after the cone, flight away | 506.0, 438.0 and 419.6 Hz ± 5 Hz (towards 400 Hz) |
| The same, approach heard backwards | 2106.0, 2038.0 and 2019.6 Hz ± 5 Hz (towards 2000 Hz) |
| Report | Mach 1.5 |

## Limits

The boom has no reflection from the ground of its own. The time between the bangs is that of a jet high up, not of one 150 m away.

## Needs ears

The level of the boom against the engine, on loudspeakers and headphones.
