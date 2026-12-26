# 0015. The level of a moving source: the field of a moving monopole, on by default

- Status: Accepted
- Date: 2026-12-26
- Ticket: #54

## Context

The engine moved the pitch of a passing source (ADR 0006) but not its level, which followed the
distance alone. In the field of a moving source both change together. The difference is 3 dB between
approach and departure for a car at 30 m/s and 19 dB for a racer at 170 m/s; the loudest moment of a
pass comes before the source is beside the listener, and the level falls faster than it rises
([E22](../../research/experiments/E22-source-motion.md)). No other simplification of the direct
sound was as large. SoundStage claims published physics as its reason to exist, and fast passes are
what it is used for.

## Decision

The direct sound is multiplied by `(1 − M_r)^(−2D)`, with `M_r` the source's Mach number towards the
listener at the time of emission, and the reverb send by `(1 − M²)^(−D)`, with `M` its Mach number
in any direction. `D = doppler_level · min(doppler_factor · doppler, 1)`; the scene setting
`doppler_level` is 1 by default. `M_r` counts up to 0.75, where the playback rate reaches its limit,
and is averaged over 10 ms. The formulas are in
[signal-model.md](../spec/signal-model.md#level-of-moving-sources), their derivation in
[source-motion.md](../../research/models/source-motion.md).

Existing scene files get the default as well: a setting that a scene file does not hold is filled in
when it is loaded.

## Alternatives considered

- **Off by default**, to keep existing renders: the physical result would be the one nobody hears.
  The pitch has been physical by default from the start.
- **Exponent 1**: the solution for a "simple source", which stands for no physical one. Reachable with
  `doppler_level` 0.5.
- **A switch per source**: `doppler` of the source already says how much of the effect of motion it
  gets, and a second number would allow pairs that no source has.
- **Following `doppler_factor` above 1**: at factor 2 a racer would gain 24 dB on approach.
- **The same gain for the reverb send**: the room is reached by sound radiated in all directions; a
  send that swelled with the approach would make the room louder before the pass and quieter after
  it.

## Consequences

- Renders with moving sources change: louder approach, quieter departure, by 0.7 dB at 14 m/s, 1.6
  dB at 30 m/s, up to 12 dB at 170 m/s. Peaks rise, and a mix whose levels were set by hand may need
  less `gain_db` on fast sources. `doppler_level = 0` gives the previous renders back.
- Recordings of real passes contain the change already and need `doppler` 0.
- Culling and the choice of near sources estimate with the same gains, in the bake and in the
  render; a scene file baked before keeps its bake's choice of rays.

## Notes

- References: J. R. Stone, "Flight effects on exhaust noise for turbojet and turbofan engines", NASA
  TM X-73552, 1976, eq. 8; J. Forssén, "A technical note on modelling the effect of source motion on
  amplitude and Doppler shift using resampling", Chalmers University of Technology, 2023; J.
  Varnier, "Doppler effect considered as a distortion of time", Comptes Rendus. Mécanique 353,
  863–877, 2025.
