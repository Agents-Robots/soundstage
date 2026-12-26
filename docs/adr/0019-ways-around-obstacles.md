# 0019. Behind an obstacle, the length of the ways around it counts

- Status: Accepted
- Date: 2026-12-26
- Ticket: #61

## Context

[ADR 0010](0010-occlusion-fresnel-visibility-box-occluders.md) measures how much of the first Fresnel zone is open. That
describes the edge of a shadow well. Inside the shadow the share is zero, and every hidden source got the same
transmission, −12 dB and a low-pass at 1.5 kHz, whether a van stood in the way or a tower block. Diffraction does not work
like that: the farther around the sound has to go, the less arrives. At 1 kHz that is 5 dB at the very edge of a shadow
and more than 20 dB in the middle behind a house, and the fixed value was up to 13 dB (rms) away from the theory of a
rising wall ([E27](../../research/experiments/E27-behind-obstacles.md)).

ADR 0010 turned barrier formulas down because they need the edges, which arbitrary scenes do not hand out. They need less than
that: one length per way around the obstacle, and rays find it.

## Decision

This refines ADR 0010. Visibility, occluders and their boxes stay as they are.

1. **The bake measures the ways around.** For every source whose direct path is closed, rays look for the shortest free
   way over the obstacle and to its left and right (and under it, where the line of sight is steep), and the scene file
   gets how much longer than the straight line each one is (`src_detour`, metres).
2. **The engine takes the formula of ISO 9613-2** for each way, `1 / (3 + 20 N)` in power with the Fresnel number
   `N = 2 δ f / c`, and adds the ways up.
3. **The shadow ends at −25 dB** below the open sound, the standard's limit for more than one edge: something is
   always scattered into it.
4. **What passes through the obstacle is a part of its own**, now with the level that walls have: −30 dB instead of
   −12 dB (`occlusion_gain_db`), low-passed as before.
5. **A first-order shelf filter** carries the result, exact at 62.5 Hz, 500 Hz and 4 kHz.
6. **It is the default, and a new array decides.** Scene files without `src_detour` render as before, bit for bit; the format's
   version stays the same.

## Alternatives considered

- **A lower fixed level** (−20 dB for all): right behind houses, wrong behind everything small, and still a plateau with an edge.
- **Level by the size of the obstacle's box**: the size is not what counts but where source and listener are; right behind a long
  wall's end the way around is short.
- **Fresnel integrals or UTD per edge**: 1 to 3.5 dB deeper than the formulas that follow measured barriers, need the angles
  at every edge, and need them for two edges in a row at every house.
- **The visibility graph of the scene's edges**: exact ways, also back and forth between houses; the number of edges in a city
  and moving occluders make it a different program. The rays find the tight band around four random houses within 1 dB
  in 95 % of all places.
- **Delay and direction of the way around** (the sound comes from the corner): is heard in theory; a delay per way
  means a read of the delay line per way, and jumps where the shortest way changes sides. Left for later.
- **A steeper or a second filter section**: the shelf is within 1.5 dB up to 4 kHz.

## Consequences

- Films baked anew have deeper shadows: 6 to 8 dB at 500 Hz to 1 kHz behind a house. `occlusion_gain_db = -12` brings
  about the old floor back, without a new bake.
- The bake takes 1 ms more per hidden source and visibility sample. Sources that rank in the far field
  ([ADR 0013](0013-two-render-tiers.md)) are searched every 0.8 s only.
- `occlusion_gain_db` and `occlusion_cutoff_hz` now stand for what they were named after, the transmission. A scene with thin
  walls (a tent, an open window) can raise them; around the obstacle nothing changes.
- An indoor source behind a closed door has no way around, and its direct sound falls to −30 dB. It is then heard by its
  reverb, unless `occlusion_mode = "occlusion"` closes that too.
- Boxes matter more than before: a box that closes an opening now costs up to 25 dB instead of 12 (`sfx_occluder = "mesh"`).
