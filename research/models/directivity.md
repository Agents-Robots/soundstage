# Directivity

Sources that radiate mainly in one direction: a voice, a horn, a jet nozzle, a loudspeaker on a stage. How loud and how
bright they are depends on which way they face; what a room gets of them does not.

## Model

**The cone.** The bake records each emitter's forward vector (`forward_axis` of the object, default −Z like
Blender's speakers) in world space per sub-frame (`src_fwd`). At emission time, the angle `β`
between the forward vector and the direction from the emitter to the listener gives the gain, as
in OpenAL, with full cone angles `inner` and `outer`:

```
β ≤ inner / 2              → g = 1
β ≥ outer / 2              → g = 10^(cone_outer_gain_db / 20)
otherwise                  → linear in β between the two
```

Defaults (360°, 360°) make a source omnidirectional; everything on this page is then skipped.

**The size.** A body keeps sound from going around it when the wavelength is short against it; long waves go around as if
it were not there. `cone_size_m` is the width of what the sound comes out of: a head, the baffle of a loudspeaker, the
mouth of a horn. With it, the cone's gain holds for high frequencies only:

```
H(f) = g + (1 − g) / (1 + j f/f_c)        |H|² = (1 + g² (f/f_c)²) / (1 + (f/f_c)²)        f_c = c / (π · size)
```

`f_c` is where the wavelength equals the circumference (`k a = 1`): 624 Hz for a head of 17.5 cm, 220 Hz for a
box half a metre wide. The filter is the shelf of the [occlusion](occlusion.md), and its corner is shifted by the Doppler
factor like everything the source does. Facing the listener, `g` = 1, nothing is filtered. Without a size the gain holds for all frequencies alike.

**The room.** What reverberates is the power that a source radiates in all directions. The reverb send therefore gets the
cone's mean over the sphere, whichever way the source faces ([ADR 0021](../../docs/adr/0021-directivity-by-size-and-power.md)):

```
Γ² = ½ ∫₀^π g(β)² sin β dβ
```

in closed form (`directivity.radiated_gain`), and with a size the same shelf with `Γ` in place of `g`. This goes with the send law
`power` ([reverb](reverb.md)); `revised` and `efx` keep the gain towards the listener, as EFX has it.

## Choices

| Question | Choice | Alternatives and why not |
|---|---|---|
| Law | OpenAL cone | Steam Audio's dipole-weighted directivity: smoother, but a different parametrization from Blender's speakers and OpenAL, which users and agents know. Measured balloons (CLF, SOFA): data that nobody has for a racer or a dragon; possible later behind the same interface. |
| Frequency | One length, which can be measured on the object | A second outside gain for the highs, as EFX (`CONE_OUTER_GAINHF`) and XAudio2 (low-pass by angle): one more number per source without a physical handle, and the lows are attenuated as before. Cones per band: three numbers times the bands. A fitted size instead of the real one: 0.1 to 0.3 dB closer to talkers ([E29](../experiments/E29-directivity.md)). |
| Filter | First-order shelf | A second filter for the lows: could win the 3 to 4 dB that are left behind a talker below 500 Hz, for a parameter more. |
| Default | No size: all frequencies alike | A size for every cone: it cannot be known from the cone's angles, and it changes films that have been balanced. |
| What the reverb gets | Radiated power | The gain towards the listener (EFX, the engine before): a source that turns away takes its reverberation along and gets quieter instead of turning away. |
| Angle | Emitter forward at emission time, listener at reception time | Current orientation: a turning source would change its sound before the turn could be heard. |
| Interpolation of forward vectors | Linear per piece, normalized | Splines: forward vectors at 120 Hz are smooth enough linearly. |

## Implementation

`engine/directivity.py` (`Directivity.of` on the control grid; `share_below` and `broadband` turn it into one gain for the
spectrum of a sample), `filters.cone_gain`, `barrier.BarrierStage` for the filter. The [far field](culling.md) has the levels
of direct sound and send, not the tone. Speakers bring their cone from Blender, which has no size for it; the
extension adds the field *Front Width*.

## Verification

- [E29](../experiments/E29-directivity.md): with the size of the head, a cone comes within 2.1 dB (rms, 125 Hz to 16 kHz,
  15° to 180°) of 15 talkers, without it within 4.9 dB; rendered noise follows the model.
- `tests/test_filters.py::test_cone_law`: gains at 0°, 45° (inner/2), 67.5° (midway), 90°
  (outer/2), 150° for a 90°/180°/−12 dB cone; `test_emitter_facing_away_is_quieter`: 12.0 ± 0.1 dB.
- `tests/test_directivity.py`: the radiated power against a numerical integral; the rendered spectrum of a source that faces
  away; the corner under Doppler; the send by power and by the older laws; a turn while a camera cut is
  crossfaded; the far field against the full chain.
- `tests/test_end_to_end.py`: the bake writes unit forward vectors.

## Limits

- One corner and a level that falls steadily with angle and frequency. Real directivity has lobes, and beside
  a talker it does not even grow steadily with frequency (−1.6 dB at 1 kHz, −7.0 dB at 2 kHz, −6.3 dB at 4 kHz). At 125 to 500 Hz the model leaves 3 to 4 dB too much
  behind a talker.
- Talkers are the only sources compared with a measurement. For loudspeakers the size is that of the baffle by the same
  argument, not by a comparison.
- A jet is directional for another reason: its noise is made in the plume, downstream of the nozzle, and the large
  eddies, which make the lows, are the most directional ([tam1996](../papers/README.md)). Leave `cone_size_m` empty for jets and rockets, and give intake
  and exhaust a sound each.
- The cone is the same all around its axis: no difference between beside and above.
- Reflections by the [ground](ground-reflection.md) leave with the gain of the direct way.

## References

- OpenAL 1.1 Specification and Reference (`openal11`), source cones.
- Monson, Hunter and Story 2012 (`monson2012`): levels around talkers and singers.
- *Effects Extension Guide* (`efxguide`): `AL_CONE_OUTER_GAINHF`, and the send that follows the cone.
