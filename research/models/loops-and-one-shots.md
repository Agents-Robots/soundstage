# Loops and one-shots

The dry signal of a source: what it emits, in emission time, before any propagation.

## Model

- **One-shot**: the sample starts at the emission time of its trigger frame (a list of frames
  gives several triggers), with an optional raised-cosine fade-in.
- **Takes** (`takes.py`): every trigger has its own file, level and pitch; a loop has one take. Three uniform
  random numbers per trigger choose the file (never the same twice in a row, all others equally likely), a level
  within ± `gain_jitter_db`, uniform in dB, and a pitch within a factor of 1 + `pitch_jitter` up or down,
  uniform in semitones and rounded to 64 steps over the range. A level per trigger (`frame_gain_db`, from
  [contacts](contacts.md) for example) adds to it. The formulas:
  [signal model](../../docs/spec/signal-model.md#takes).
- **Animated volume and pitch** (`engine/emission.py`): curves over the emission time, linear between the baked
  samples. The volume multiplies the dry signal. The pitch `P(t)` moves the read position in the material,
  `X(t) = ∫ P dt`; the read is a windowed sinc with its cutoff at the lower of both Nyquist frequencies, so that a
  higher pitch folds nothing back. A one-shot lasts until its material is played.
- **Band limit**: a file that reaches beyond the band of the output by more than 10 % (a recording at 96 kHz, or a
  `pitch` above 1.1) is resampled to that band first. The oversampled dry signal could hold what lies above,
  and the read at the output rate would fold it back.
- **Loop**: one *cycle* is built from the sample with its tail crossfaded into its head, then
  tiled from the loop start (its frame, or before the shot) to its end frame plus fade-out. The
  start phase is `loop_phase` seconds into the cycle, or random, seeded from the source id
  (renders are bit-identical, NFR-2).
- **Seam crossfade** (`loop_crossfade`, 50 ms): gains `a` (fade-in) and `b` (fade-out) satisfy
  `a² + b² + 2ρab = 1`, where `ρ` is the correlation of the overlapping head and tail. The power of
  `a·x₁ + b·x₂` is `(a² + b² + 2ρab)·P`, so the level stays constant: equal power for uncorrelated
  material (`ρ = 0`), equal gain for identical material (`ρ = 1`).
- Spatial sources are built at the emission rate (2× output for the standard interpolator) and the
  interpolator's pre-emphasis is applied once: to the one-shot sample (which then starts 31 samples
  early, the FIR's half length) or circularly to the loop cycle (exactly periodic). With an animated pitch it is
  applied to the signal after the read, window by window.
- **Voices**: a one-shot with several triggers is rendered as one voice per trigger when each needs
  its own reference delay (`sync_to_picture`, or a Doppler factor ≠ 1); see
  [Doppler and delay](doppler-and-delay.md). Each voice runs its chain only over its own span,
  from its trigger to the end of its sample plus the delays and 0.5 s of filter ringing, and shares
  the source's occlusion filter, air absorption and prepared sample with the other voices (#26);
  [culling](culling.md) also skips chunks in which a voice is too quiet to matter.

## Choices

| Question | Choice | Alternatives and why not |
|---|---|---|
| Seam law | Correlation-adaptive (Fink, Holters, Zölzer) | Equal power: +2.9 dB bump at the seam of correlated material (tonal loops, engine hums). Linear: −2.9 dB dip on uncorrelated material (noise, ambience). [E02](../experiments/E02-loop-crossfade.md). |
| Resampling a seamless loop (`loop_crossfade` 0) | Circular, to a whole number of samples per period | As a sound with silence around it (until 0.1.3): the resampler's filter rings into the ends, and every seam ticks, 34 dB below a 5 kHz tone and 62 dB below one at 200 Hz. Found by [E22](../experiments/E22-source-motion.md), whose loops are whole periods of a tone. With a crossfade the ends are faded out and it does not matter. |
| Correlation | One `ρ` per loop from the whole overlap, clipped to [0, 1] | Time-varying correlation: more accurate for loops whose head and tail drift apart, rarely needed. Negative correlation is clipped: it would demand gains above 1. |
| Random phase | Seeded from the source id | Unseeded: renders not reproducible. Phase 0 for all: many copies of the same loop start in step and comb. |
| Storage | Only what the dry timeline reads: the prefiltered cycle (loops) or sample (one-shots), in float32, and 1 ms block energies for the culling estimate | The sample, the cycle and its prefiltered copy in float64: 4× the memory per voice, 9 MB for an 11 s loop at the 2× emission rate ([E20](../experiments/E20-render-memory.md)); float32 rounds about 150 dB down. |
| Variation: which numbers | One generator per source, three numbers per trigger whether they are used or not | One stream per kind: the same. Numbers drawn as needed: adding a variant would change every level, and a render would no longer be comparable with the one before. |
| Variation: no repeats | Uniform among the other files | Uniform among all: with four recordings every fourth trigger repeats the one before. A shuffled round: the order within a round becomes predictable, with two files it is the same. |
| Variation: pitch in steps | 64 over the range (2.6 cents for ± 5 %) | Continuous: every trigger needs its own resampled copy of the file, thousands for rain or hail; the steps limit them to 65 per file. |
| Animated pitch: order | Read the material at a moving position, then pre-emphasis, volume, propagation | Folding the pitch into the propagation's read delay: one read less, but the voices of overlapping one-shots would each need a delay line, and the far field, which shares buffers, could not do it. |
| Animated pitch: read | Windowed sinc with a moving cutoff, always | The standard interpolator: has no moving cutoff, so what a higher pitch lifts over the band folds back. |
| Pre-emphasis | Once per source on sample or cycle | Per chunk on the dry timeline: same result, the largest cost of a render ([E10](../experiments/E10-performance.md)). The small difference at fade edges (fade applied after instead of before the 0.3 ms FIR) is far below audibility. |

## Verification

- [E02](../experiments/E02-loop-crossfade.md): seam level, min/max of 400-sample windows: tone
  −0.07/+0.04 dB, noise −0.74/+0.54 dB (the noise's own window variance), constant 0.00 dB.
- `tests/test_signals.py`: seam without steps; level within 1 dB across the seam for tone, noise and
  constant; exact repetition without crossfade; a seamless loop at other rates and pitches has no
  component besides its tone above −100 dB; seeded phase; fades; one-shot placement.
- `tests/test_takes.py`: ranges, frequencies and independence of the variation; the same files after a trigger is
  added or another variation is switched on; frequency and level of every take in the rendered audio, for beds,
  near sources, sources with reduced Doppler and in the far field; the onset stays on its frame at any pitch.
- `tests/test_automation.py`: frequency (0.3 %) and level (0.1 dB) follow the curves, in the same four cases; a
  constant curve equals the static setting (difference below −45 dB); noise between 24 and 48 kHz leaves less than
  −90 dBFS at a pitch of 1.6; a one-shot ends when its material is played; a curve of ones gives the same samples as
  no curve.

## Limits

- The pitch changes the length as on a tape: there is no time stretching. An engine loop at twice its pitch is a
  recording played faster, with its resonances moved. Recordings at several speeds, crossfaded with `gain_prop`,
  avoid this.
- Curves are read at the baked samples (4 per frame): changes within less than a quarter of a frame are lost.

## References

- M. Fink, M. Holters, U. Zölzer, "Signal-Matched Power-Complementary Cross-Fading and Dry-Wet
  Mixing", DAFx-16 (`fink2016`).
