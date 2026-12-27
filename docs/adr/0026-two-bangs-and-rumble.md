# 0026. The sonic boom of an aircraft is two bangs with a rumble behind them, also near by

- Status: Accepted
- Date: 2026-12-27
- Ticket: #61

## Context

[ADR 0022](0022-sources-faster-than-sound.md) gave sources faster than sound a boom on request, an N-wave whose strength and duration follow
from length, speed and distance. Its shocks were as steep as calm air leaves them. By ear that was "too crisp": real booms are more like
thunder, and one hears two distinct bangs. [E35](../../research/experiments/E35-two-bangs-and-rumble.md) found three causes: near the ground
shocks are less steep and followed by noise, because the air is turbulent; the engine's own sound at the cone was as loud as the boom; and
the two shocks of a fighter 150 m away are 32 ms apart, which the ear takes for one bang. The first two are errors of the model. The third
is not: a jet that is seen close by makes one crack, and the double bang is that of a jet high up.

## Decision

1. **Two bangs by default for aircraft.** The shocks of things of 5 m and longer are at least 0.12 s apart. The wave is stretched, its pressure stays.
2. **`boom_gap_s` decides otherwise**: 0 keeps to the time that length, speed and distance give, a number sets it.
3. **The report says so**: it has both times, and a hint names the source whose bangs were set apart.
4. **The shocks rise as measured near the ground**, 2.5 ms at 55 Pa and with the pressure to the power of −0.35.
5. **Noise follows each shock**, as strong as Crow's law says for an afternoon with some turbulence, and duller as it fades. It has no setting.
6. **At the cone a source gains at most 12 dB**, if it is itself faster than sound (Mach 1.25; at Mach 1 the limit is 24 dB, as for slower ones).

## Alternatives considered

- **The physical time, with a hint**: correct, and the first result still sounds wrong to most people. SoundStage keeps to physics where a
  difference cannot be explained to the listener; here all know the double bang, and nobody the single one. The listener chose two bangs in
  a comparison.
- **A longer time for everything**, or in proportion to the length: a bullet's crack would become two, and is known as one.
- **The time of a flight at a usual height**, 10 km, instead of a least time: 91 ms for a fighter, still at the edge of one bang.
- **The rise of a steady shock in calm air**: what was there. **A fit of the flights alone**: steeper still, and for strong booms it rests
  on a single set of flights.
- **More rumble**: three times as much was judged too dark.
- **A setting for the rumble**: `boom_db` and `reverb` are there; one more number that nobody can look up.
- **A recording of a boom**: fits one aircraft at one distance, and brings its place with it.
- **+24 dB at the cone for all**: measured jets gain 7 to 14 dB there.

## Consequences

- A jet near the camera has bangs that are up to four times as far apart as in reality. Whoever needs the real wave sets `boom_gap_s` to 0.
- A boom takes about 0.4 s to render instead of 0.01 s, and sounds for 20 times its duration.
- Scenes with `boom_length_m` and scenes with sources faster than sound sound different from before; all others stay the same.
- Scene files keep their version: `boom_gap_s` is missing in older ones, which means the default.
