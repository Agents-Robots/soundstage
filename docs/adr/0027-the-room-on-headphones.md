# 0027. On headphones the room keeps its own level

- Status: Accepted
- Date: 2026-12-27
- Ticket: #62

## Context

[ADR 0017](0017-reverb-send-by-sound-power.md) gives every reverb preset the distance at which direct sound and reverberation are equally
loud in the place, and then takes 10 dB of reverberation away, because mixes sounded better that way. These comparisons were made with the
default panner.

The mix for headphones ([ADR 0024](0024-binaural-through-a-measured-head.md)) was judged as good, but not very three-dimensional.
[E36](../../research/experiments/E36-outside-the-head.md) shows why: ahead, above and behind a sound is the same at both ears, and what
brings it out of the head is reverberation that differs between them. With 10 dB less than in the place there is too little of it.

## Decision

1. **With `panner = "binaural"` a preset is as loud as in its place.** The 10 dB of ADR 0017 (decision 4) do not apply.
2. **All other outputs keep them**: stereo with the other panners, 5.1, 7.1 and ambisonics.
3. **There is no new setting.** `reverb_send_db` and `reverb_critical_m` work as before, the latter is taken literally with every panner.

## Alternatives considered

- **5 dB less than the place**: compared by ear with 0 and 10 dB less, and not preferred.
- **The same level for all outputs**, and a hint in the documentation: the first mix for headphones would sound flat, and few would find out why.
- **The level of the place for all outputs**: heard as too wet in E25. Loudspeakers stand in a room that adds its own.
- **Early reflections from the walls of the scene**: would add the direction of each wall. Needs a model of the room, which a Blender scene
  seldom gives (walls missing behind the camera, no materials for sound).
- **Making the two ears of the reverberation more different than they are**: a sound outside the head at the cost of a room that does not exist.
- **Following the head of the listener**: needs a sensor and a player for it. In the test of Hoppe et al. 2024 it made no difference to what
  is heard inside the head.

## Consequences

- A mix for headphones is wetter than the stereo mix from the same scene file. `reverb_send_db = -10` brings them together.
- A scene without a `reverb` gains nothing, one in the open air little: there is no room to hear.
- The column "balance m" of `soundstage presets` holds for the other panners; with `binaural` the distance is a third of it.
- The choice rests on one listener and one scene, as the 10 dB rest on one listener and few scenes. Both are in one line of `reverb.py`.
