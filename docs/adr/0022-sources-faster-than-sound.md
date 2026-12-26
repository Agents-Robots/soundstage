# 0022. A source faster than sound is heard twice at once, and its boom has to be asked for

- Status: Accepted
- Date: 2026-12-26
- Ticket: #61

## Context

[ADR 0006](0006-propagation-retarded-time-delay-line.md) reads the dry sound of a source at the time at which it was emitted, one such time for every moment at
the listener. A source that approaches faster than sound overtakes what it has emitted. Nothing of it arrives before its Mach cone; behind that,
two sounds arrive together, the flight away and the approach played backwards. The solver found one of the two at Mach 1.5, which left out
the louder one, and none at Mach 2: the pass of a jet or a bullet was silent
([E30](../../research/experiments/E30-faster-than-sound.md)). The sonic boom, for which such a shot is made, was missing altogether.

## Decision

1. **Every sound that arrives is played**, each on a signal path of its own with its own delay, Doppler, level, direction and filters. The backwards one
   reads the reversed file through the same delay line. This extends ADR 0006 and changes nothing for sources slower than sound.
2. **The sonic boom is an option of the source**, `boom_length_m`: the length of what flies. Its strength, duration and rise time follow
   from that, the speed and the distance (Carlson 1978, PCBoom), as an N-wave at the moment the cone passes.
3. **Its level is tied to `ref_distance`**, as that of every sound: full scale beside the source there, at Mach √2, and 4.5 dB less for each
   doubling of the distance. `boom_db` moves it.
4. **It is physics by default**: silence before the cone, and no switch to turn that off. Who wants the sound of a slower source
   raises `speed_of_sound`.
5. **A single step faster than sound is a jump**, if the steps before and after it have less than half its speed. The threshold of
   3 times the speed of sound (`teleport_speed`) stays for all others.

## Alternatives considered

- **Only the flight away**: a single path, as for all others. At Mach 1.5 the approach is 10 dB louder.
- **Clamping the speed below Mach 1**: something to hear, at the wrong time: a jet at Mach 2 would be heard seconds before it is there.
- **A boom for everything that is faster than sound**: films have scenes in the wrong scale, time-lapses and ships in
  space. The report says where a cone passes and which key adds the boom.
- **A boom from a recording**: possible as before, with a one-shot at the frame that the report names. Its length and strength would not follow
  the picture.
- **The boom's level in pascals**: exact, and no other sound of a mix has one.

## Consequences

- A flight faster than sound costs two sources instead of one, and is never in the far field nor left out before setup.
- Scenes with such a source sound different from version 0.2.0; all others are the same, sample for sample.
- The scene file keeps its version: both keys are optional.
- No reflection from the ground for these sources, no focused booms, no wave of the near field.
- What was a fast flight for one step only, such as an object that is moved out of the picture within a frame, is a jump now also between 1 and
  3 times the speed of sound: silent for a moment instead of a chirp.
