# 0017. A source feeds the reverb by its sound power

- Status: Accepted
- Date: 2026-12-26
- Ticket: #61

## Context

The reverb send of [ADR 0011](0011-reverb-efx-presets-synthetic-ir.md) and
[ADR 0014](0014-reverb-send-falls-with-distance.md) takes over a convention of EFX: every source sends
at its own level, normalized at its `ref_distance`. The direct sound grows with `ref_distance`, the
send does not. A larger `ref_distance` therefore makes a source louder and drier at once: at 20 m in a
concert hall the direct sound is 20 dB below the reverb with a reference distance of 1 m and 6 dB
above it with 30 m ([E25](../../research/experiments/E25-reverb-balance.md)). In a room, the
difference of the two depends on the distance and on the room, not on how loud the source is.

This has consequences in use. `ref_distance` is the main control for how loud a thing is, so every
correction of a level changed the room as well. Two sources at the same place, tagged with different
reference distances, sat in different rooms. In EFX itself the difference hardly shows: reverberation
there is calibrated for a reference distance of 1 m.

The level of the environments was open as well. The preset gains, taken as energies, give a distance
at which reverberation and direct sound are equally loud (the critical distance). Compared with the
impulse responses of 270 real places, those of rooms are 4.5 dB too wet in the median (95 %: −0.2 to
9.7), those of open-air places 13.5 dB (7.6 to 16.7).

## Decision

1. **The send is the source's sound power.** It is multiplied by the reference distance, or by the
   distance where the source is nearer than that and its direct sound does not grow any more. Direct
   sound and reverberation then differ by the distance alone.
2. **The environment's level is given by its critical distance**, the distance at which reverberation
   and direct sound are equally loud between 500 Hz and 2 kHz. Every preset has one, computed from
   its gains and decay times. The scene setting `reverb_critical_m` replaces it.
3. **Open-air presets have 2.5 times the critical distance that their gains give.** The rooms stay as
   EFX defines them.
4. **A mix has 10 dB less reverberation than the place.** Decisions 1 to 3 give the balance that a
   microphone in the place would record. Compared by ear in two film scenes, it was the wettest version
   and the one with 10 and with 16 dB less was preferred; mixes chosen by ear before, indoors and
   outdoors, are drier than their places by 10 dB in the median. The factor is separate from the
   measured ones (`MIX_DB` in `reverb.py`), so that the two are not confused:
   `reverb_send_db = 10` gives the place as measured. A `reverb_critical_m` is taken literally.
5. **An impulse-response file is used as recorded** unless `reverb_critical_m` is set: whether its
   level was calibrated cannot be seen from the file.
6. The law is `reverb_send_law = "power"` and the default. `revised` keeps the law of ADR 0014, `efx`
   that of ADR 0011. How the send falls with distance (ADR 0014) stays the same in `power`.

## Alternatives considered

- **Leave the law, document it**: the manual then has to explain that a sound is made louder with one
  key and has to be made wetter again with another one, by a number to be computed.
- **Send at a fixed reference distance of 1 m** (what EFX was calibrated for): the same as the
  decision for sources beyond their reference distance. Nearer than that the direct sound is held at
  its level, and the reverberation would cover it the more the larger the reference distance is.
- **Presets as they are in the open air too**: the balance would be the one of EFX, 9 dB wetter against
  real places than the rooms are. With the old law a large `ref_distance` hid this; every film mixed so
  far had also turned the send down.
- **Fit every preset to the measured places**: 17 of 113 presets have a counterpart in the survey, most
  of them with a handful of recordings that scatter by a factor of 2 to 4 in distance. One factor for
  one group is what the data carry.
- **All presets 4.5 dB drier** (the median of the rooms): the interval includes 0, and the survey's
  loudspeaker, which is directional, makes real places look drier than they are.
- **The place as measured, and a mix turned down by its maker**: every mix so far would have needed it, and
  the first render is what a new user judges the engine by.
- **A default of −10 dB for `reverb_send_db`**: it would also apply to the laws that existing films keep,
  and to impulse-response files whose level somebody set.
- **Critical distance from volume and absorption** (Sabine): needs a volume that scenes do not provide
  (as in ADR 0014).

## Consequences

- Scene files carry the law they were baked with, so existing ones sound as before. Baked again, a
  shot changes by `20 · log10(ref_distance)` dB of reverb, less 10 dB, and less another 8 dB in the open
  air: with a reference distance of 3 m indoors, or 8 m outdoors, next to nothing; with 4 m outdoors −6 dB.
- The amount rests on one listener and few scenes. It is one constant, and a scene file of a bake keeps
  no trace of it: changing it later changes the renders of existing files that have no
  `reverb_critical_m`.
- Films with a tuned balance either keep `reverb_send_law = "revised"` or replace their
  `reverb_send_db` by one `reverb_critical_m`.
- `ref_distance` is a pure level control for everything that is farther away than itself.
- The send of a source with `rolloff` other than 1, or another distance model, follows its
  `ref_distance` as well. Its direct sound departs from the natural fall, so the balance does too.

## Notes

- 2026-12-27: a mix for headphones alone (`panner = "binaural"`) has the reverberation of the place itself, without the 10 dB of
  decision 4 ([ADR 0027](0027-the-room-on-headphones.md)).
