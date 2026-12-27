# 0020. Close to the head, the level difference grows to that of a sphere

- Status: Accepted
- Date: 2026-12-26
- Ticket: #61

## Context

[ADR 0007](0007-stereo-ear-model.md) limits the level difference of the `hybrid` panner to 12 dB at the side, because a sound in
one ear alone is uncomfortable on headphones. For a car across the street that is right. For a mosquito at the ear, a
whisper or a razor it is not: such a sound *is* in one ear, since the other one is several times farther away. A sphere
of the head's size has 9 dB more between its ears at 25 cm than for a distant source, and 23 dB more at 12 cm, at nearly all frequencies
alike ([E28](../../research/experiments/E28-near-the-head.md)). On top of that, directions were softened over 25 cm so that a source
passing through the camera does not click, which moved a sound half a metre beside the ear from 90° to 63°.

## Decision

This refines ADR 0007.

1. **The level difference is `sqrt(L² + D²)`**: `L` the limit chosen by ear (`ild_limit_db`), `D` what nearness adds to a rigid
   sphere at 0 Hz, in closed form. Beyond arm's reach the limit decides, at the ear the sphere. `near_ild` says how much of the growth over `L` is taken.
2. **One gain for all frequencies**, spread over the lateral sine from the screen edge to the side, with the power of the two channels
   unchanged.
3. **Directions are exact from two head radii on** (17.5 cm) and fade out within them, for pan, delay between the ears, head shadow and
   rear cue alike.
4. **Half of the growth is the default** (`near_ild = 0.5`): 19 dB at 12 cm. All of it (26 dB) was too much by ear, on headphones. The
   head shadow comes on top of the pan, and with all of it the treble exceeds the sphere's by 3 to 5 dB.
5. It also holds for scene files baked earlier: nothing in them has to be measured for it.

## Alternatives considered

- **`L + D`**: 21 dB at 25 cm, where the sphere has 9 to 13. The limit already holds more than a sphere's difference
  for distant sources.
- **The larger of the two**: a bend where they cross, and nothing gained between 20 cm and 1 m.
- **A shelf filter per ear by distance** (Spagnol et al. 2012): follows the 1 to 3 dB that the difference varies over
  frequency, for one more filter per ear with moving coefficients.
- **The distance law for each ear on its own**: leaves out the pressure that builds up in front of the head, and changes the
  loudness of close sources, which `ref_distance` settles.
- **Only for the `binaural` panner**: it has this from the same formula ([ADR 0024](0024-binaural-through-a-measured-head.md)); the default
  panner is what most films are heard with.

## Consequences

- Sounds within about 1 m beside the camera are wider than before, hardly any farther away. `near_ild = 0` brings the old
  difference back.
- Sources close to the camera sit where they are seen instead of nearer to the middle, also in the frame. One that passes
  through the camera at 30 m/s changes sides within 6 ms, and spills 12 dB more beside a tone than with the old softening.
- On loudspeakers a source at the ear is heard at the loudspeaker at most: stereo has no way to put it closer.
- With `ild_limit_db = null` nothing changes close to the head, since the pan law is one-sided at any distance.
