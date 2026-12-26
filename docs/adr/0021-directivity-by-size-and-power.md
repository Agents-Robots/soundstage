# 0021. What a source keeps in front of it depends on its size, what the room gets on its power

- Status: Accepted
- Date: 2026-12-26
- Ticket: #61

## Context

A cone (`cone_inner_deg`, `cone_outer_deg`, `cone_outer_gain_db`) lowered all frequencies alike, and the reverb send with them. Somebody
who turned their back got quieter, bass and room included. What people know is something else: the voice gets dull, and in a room it is
heard from everywhere. Around talkers the bass falls by 4 dB behind the head and the treble by 26 dB; the closest cone for all
frequencies is off by 5 dB (rms) ([E29](../../research/experiments/E29-directivity.md)). [ADR 0017](0017-reverb-send-by-sound-power.md)
has the reverberation follow from the power of a source, but left out that a source with a direction radiates less of it.

## Decision

1. **A cone can have a size**: `cone_size_m`, the width of what the sound comes out of. Waves longer than the circumference,
   below `c / (π · size)`, go around it: a first-order shelf from 1 to the cone's gain.
2. **Without a size, the default, a cone holds for all frequencies**, as before and as in Blender and OpenAL.
3. **The reverb send gets the power radiated in all directions**, the cone's mean over the sphere, whichever way the source faces. This
   belongs to the send law `power` (refines ADR 0017); `revised` and `efx` keep the gain towards the listener.
4. The key is optional in the scene file, which keeps its version: files without it are read as before.

## Alternatives considered

- **An outside gain for the treble, or a low-pass by angle** (EFX, XAudio2): a number to tune instead of a length to
  measure, and the bass stays as low as the cone has it.
- **Cones per frequency band**: closer to measurements, which nobody has for the objects of a film.
- **A size by default**: it cannot be told from a cone's angles, a jet has none, and films that have been balanced would change.
- **The send by the power for all laws**: existing scene files carry the older laws so that they sound as before.

## Consequences

- With the law `power`, the balance of direct sound and reverberation changes with the direction: a source is drier facing the listener than
  one without a cone, and wetter from behind. In a shot baked with it, a racer's exhaust (110°/230°, −10 dB) sends 3.3 dB less when it
  points at the camera and 6.7 dB more when it points away.
- A source with a size needs one more filter per ear and one for the send, up to a sixth of its render time.
- The far field has the levels and not the tone.
