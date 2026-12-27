# Level of moving sources

A source that comes closer is louder than the same source at rest at the same distance, and one that leaves
is quieter. This is part of the Doppler effect, next to the change of pitch, and makes much of what a fast pass
sounds like: the swell before it and the sudden drop after it.

## Model

`M_r` is the source's speed towards the listener at the time of emission, over the speed of sound (negative
when it moves away). The pressure of the direct sound is that of a source at rest at the same place, times

```
g = 1 / (1 − M_r)²            −40 log10(1 − M_r) dB
```

Where it comes from: a small source displaces air at the rate `q` (m³/s). At rest it is heard as
`p = ρ q'(τ) / (4π r)`, with `r` the distance and `τ = t − r/c` the time of emission; this is what a
microphone beside it records. In motion the sound emitted during `dτ` arrives during `dt = (1 − M_r) dτ`, and
the potential of a moving source is larger by the same factor (Liénard–Wiechert):

```
p(t) = ρ d/dt [ q(τ) / (4π r (1 − M_r)) ]  =  ρ q'(τ) / (4π r (1 − M_r)²)  +  near field (∝ 1/r²)
```

One factor comes from the potential, one from the derivative in the listener's time. A compact fluctuating
force (Lighthill's moving dipole) gets the same two factors.

| Speed | Mach | Ahead | Behind | Contrast |
|---|---|---|---|---|
| 14 m/s, car in town | 0.04 | +0.7 dB | −0.7 dB | 1.4 dB |
| 30 m/s, car | 0.09 | +1.6 dB | −1.5 dB | 3.0 dB |
| 80 m/s, train | 0.23 | +4.6 dB | −3.6 dB | 8.3 dB |
| 170 m/s, racer | 0.50 | +11.9 dB | −7.0 dB | 18.9 dB |
| 250 m/s, jet | 0.73 | +22.7 dB | −9.5 dB | 32.2 dB |

A pass is loudest before the source is beside the listener (39 ms before for a racer at 170 m/s and 8 m), and
rises slowly and falls fast instead of the other way round ([E22](../experiments/E22-source-motion.md)).

**Reverb.** The room receives what the source radiates in all directions. Its energy per second of emission is
the mean over the sphere of `g² · (1 − M_r)` (squared pressure times the received duration), which is
`1 / (1 − M²)²` with `M` the source's Mach number in any direction. The send's gain is therefore `1 / (1 − M²)`:
+0.1 dB for the car, +2.5 dB for the racer.

**The camera's motion** changes the pitch but not this level: nothing about the field changes when a listener
moves through it, and a microphone reads the pressure where it is.

## Choices

| Question | Choice | Alternatives and why not |
|---|---|---|
| Whether to have it | On by default (`doppler_level` 1) | Distance only, as in Blender, OpenAL, Unity, FMOD and until 0.1.3 here: a racer at 170 m/s is then up to 19 dB off before against after the pass, more than any other simplification of the engine. |
| Exponent | 2 (pressure) | 1, the solution of the wave equation with a prescribed right-hand side (the "simple source" of Forssén 2023): "simplistic in that it does not model any physics based source type", and mass and force sources get further factors. The literature does not agree: Varnier (2025) finds exponents of 4, 1.5 and 1 on the intensity in use and calls it "a great disparity", and Lighthill suggested 1 on the pressure for monopoles. 2 is the moving monopole of Morse and Ingard and Lighthill's moving dipole, and what NASA's prediction of flyover noise uses, in agreement with flight data (Stone 1976). `doppler_level` 0.5 gives exponent 1. |
| Where it is taken | Velocity at the time of emission, from the baked track's spline | Current velocity: wrong by the propagation delay, 0.3 s at 100 m. Rate of the read delay: contains the camera's motion and the user's Doppler factor. |
| Reduced Doppler | The effect in dB is scaled by `min(doppler_factor · doppler, 1)` | Independent of it: a source whose Doppler is switched off for the story would still swell and drop as if it flew. Above 1 the exaggeration applies to pitch only; at factor 2 a racer would gain 24 dB. |
| Fast approach | At most +24 dB, from Mach 0.75 to 1.25; for a source that is itself faster than Mach 1.25 at most +12 dB, between Mach 1 and there in between | Without limit: infinite at Mach 1. 0.75 and 1.25 are where the playback rate reaches its limit of 4. Above, it gets quieter again: 0 dB at Mach 2. The lower limit is for the moment at which a Mach cone passes, when all sources come in at Mach 1 ([faster than sound](supersonic.md), [E35](../experiments/E35-two-bangs-and-rumble.md)). |
| Sudden starts and stops | Mach number averaged over 11 control points (10 ms), not across cuts and teleports | None: the gain steps when a source stops within a frame, and the click is 19 to 22 dB stronger ([E22](../experiments/E22-source-motion.md)). |
| Teleports | Count as no motion | The speed between two baked samples of a jump would be read as Mach 10. |

## Implementation

- `soundstage/levels.py`: `motion_gains` (the two gains), `motion_strength` (from the settings); shared by the engine
  and the bake.
- `soundstage/engine/geometry.py`: `Path.mach` (towards the listener, and speed) at the time of emission, `averaged`.
- `soundstage/engine/source.py` and `farfield.py`: applied with the distance gain, in the full chain and in the far
  field; `cull.py` and `soundstage/blender/cull.py` count it in the estimates.
- The report gives each source's range as `motion_db`.

## Verification

- [E22](../experiments/E22-source-motion.md): the engine's level of passes from 30 to 250 m/s against the exact field
  of a moving monopole, differentiated numerically: within 0.02 dB. Without the effect up to 22 dB off, with
  exponent 1 half of that.
- `tests/test_source_motion.py`: levels ahead, behind and at the side, near and far; the send against the
  power integrated over all directions; camera motion; reduced and exaggerated Doppler; teleports; a sudden stop;
  culling; the report.

## Limits

- **Recordings of real passes contain the change already.** For a sample of a car driving by, set `doppler` 0;
  better is a recording made on board or beside the running engine, which is what the model expects.
- **A camera that flies along** hears a constant level, as it should, but not the same one: a racer 10 m behind a
  camera that moves with it at Mach 0.5 is about 6 dB louder than at rest (+12 dB from its motion, −6 dB because the
  sound travels 20 m to reach the camera) and one ahead 3.5 dB quieter (−7 dB and +3.5 dB).
- The near-field term is left out. It matters within a wavelength of the source and grows with its speed; in E22's
  passes at 4 m and more it is below 0.02 dB.
- Real sources differ from a point. Jet noise is made by the exhaust, which stays behind, and has its own directivity: on an F-15 in flight
  its power goes with the Doppler factor to the power of 1 (mixing) and 2.6 (shocks in the exhaust) instead of 4 (Norum et al. 2004,
  `norum2004`), so at Mach 0.6 a jet is up to 12 dB less loud ahead than here; wheels, horns and engine openings radiate through bodies that
  shade them. A cone ([directivity](directivity.md)) multiplies with this effect.
- Before the first baked sample a source counts as at rest. Sound heard during the shot but emitted before
  the bake's start has no level change; padding covers it, and the report warns.

## References

- J. Forssén, "A technical note on modelling the effect of source motion on amplitude and Doppler shift using
  resampling", Chalmers University of Technology, 2023 (`forssen2023`): the simple source, exponent 1.
- J. Varnier, "Doppler effect considered as a distortion of time, application to an engineering case", Comptes Rendus.
  Mécanique 353:863–877, 2025 (`varnier2025`): review of the exponents in use.
- J. R. Stone, "Flight effects on exhaust noise for turbojet and turbofan engines", NASA TM X-73552, 1976
  (`stone1976`), eq. 8: `−40 log(1 − M₀ cos θ)`, with Morse and Ingard's moving monopole and Lighthill's moving
  dipole as its basis.
- P. M. Morse, K. U. Ingard, *Theoretical Acoustics*, McGraw-Hill, 1968, chapter 11 (moving sources).
- ADR [0015](../../docs/adr/0015-level-of-moving-sources.md).
