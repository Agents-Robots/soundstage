# Reverb

The space around the camera: a hangar, a city street, a forest, a space station hall. One
environment per render, fed by a send from every source (FR-48).

## Model

**Environment.** Either an **EFX preset** by name (`reverb = "hangar"`), or an impulse-response
file. The 113 EFX presets are the I3DL2/EAX environment presets known from OpenAL, DirectSound,
FMOD and game engines, including film-relevant ones (`hangar`, `city`, `alley`, `forest`,
`mountains`, `underwater`, `sewerpipe`, nine `spacestation_*`, `castle_*`, `factory_*` …). Each is a
parameter set: decay time and its low/high ratios at reference frequencies, reflection and late
gains and delays, density, diffusion, overall gain and HF/LF gain.

**Synthetic impulse response** from those parameters (stereo, seeded by the preset name; [ambisonics](ambisonics.md) get one channel per harmonic,
[5.1 and 7.1](surround.md) one per loudspeaker around the listener, and in both each reflection has a direction of its own):

```mermaid
flowchart LR
    P["EFX preset"] --> E["early reflections:<br/>8–24 sparse taps per channel<br/>between reflections_delay and the late start"]
    P --> N["excitation per channel:<br/>Gaussian noise (diffusion ≈ 1)<br/>or velvet noise (low diffusion)"]
    N --> D["31 complementary 1/3-octave bands (one FFT)<br/>each × exp(−3 ln10 · t / T60(f_c))<br/>T60(f) blends low / mid / high decay times"]
    D --> L["late tail, starts at reflections_delay + late_reverb_delay"]
    E --> G["energies = (gain · reflections_gain)², (gain · late_reverb_gain)²"]
    L --> G
    G --> SH["HF / LF shelves (gain_hf, gain_lf)"]
    SH --> IR["stereo IR (decorrelated)"]
```

Moorer showed that exponentially decaying noise is a natural-sounding late reverberation; real
rooms decay faster at high frequencies, so the decay time depends on frequency. `T60(f)` blends the
preset's three decay *rates* with 4th-order transitions at `lf_reference` and `hf_reference`.
EFX's `decay_hf_limit` caps the high-frequency decay by the preset's air absorption.

The noise is split into 1/3-octave bands from 20 Hz: raised-cosine crossfades between neighbouring
band centres on a log-frequency axis, which sum to exactly 1, applied in one FFT over the whole
signal. Each band is multiplied, sample by sample, by the exponential decay of `T60` at its centre.
Neighbouring bands have nearly the same decay time, so what leaks between them does not change the
decay; the envelopes are exact for short decays; and the frequency resolution is fine enough for
transitions at 100 Hz ([E12](../experiments/E12-reverb.md)).

**Send.** Every spatial source sends a mono signal, read from its delay line with the centre delay
(air absorption and the rear low-pass, applied before the delay line, are in it; pan, ITD, head
shadow and the rear gain are not), with the gain

```
send = gain · reverb_send_db(source) · reverb_send_db(scene) · g_dist(d; distance model, ref, max, room_rolloff) · p(d) · b(d) · Γ
```

`Γ` is the mean of the source's [cone](directivity.md) over all directions, a shelf for a source with a size; the older laws take the
cone's gain towards the listener.

**Power of the source** (`p`, ADR 0017). In a room, the level of the reverberation follows from the
sound power of the source, and that of the direct sound from the same power and the distance. Both
are equal at the *critical distance* `d_c`, a property of the room:

```
direct energy / reverberant energy = (d_c / d)²
```

(for the diffuse field, before `b`). A source with reference distance `ref` has the direct gain
`ref / d`: its pressure 1 m away is `ref`, which is the square root of its power in the engine's
units. Nearer than `ref` the engine holds the direct gain at 1; there the source is taken for one
whose direct sound falls to that level naturally, with the pressure `d` at 1 m. So

```
p(d) = L · min(d, ref)        L = 1 / (d_c · sqrt(E_mid))
```

with `E_mid` the energy of the impulse response between 500 Hz and 2 kHz, both channels together,
against a unit impulse. The ratio is then `(d_c / d)²` whatever `ref` is.

*A mix is not the place.* With the `d_c` of the place the render has the balance of a microphone there.
Chosen by ear, mixes have less reverberation, for the main sounds 9.5 to 16 dB in rooms as in the open
air (E25, one listener). For a preset the engine therefore puts the distance of equal loudness at `d_c · 10^(10/20)`, 10 dB drier. The 10 dB are a choice (`MIX_DB`),
separate from what is measured; `reverb_send_db = 10` gives the place back. On headphones with `panner = "binaural"` the
distance stays `d_c`: there the room has to bring the sounds out of the head ([binaural](binaural.md#inside-or-outside-the-head)).

*Critical distance of a preset.* The gains of an EFX preset are energies of its early and late
section, against a source at a reference distance of 1 m. White noise that decays with `T60(f)` has
an energy per hertz proportional to `T60(f)`, so the energy between 500 Hz and 2 kHz follows
in closed form, with the shelves `S(f)` of `gain_hf` and `gain_lf`:

```
E_preset = 2 · gain² · mean over 500 Hz to 2 kHz of (reflections_gain² + late_reverb_gain² · T60(f) / mean(T60)) · S²(f)
d_c      = 1 / sqrt(E_preset)          (· 2.5 for the 23 open-air presets)
```

`mean(T60)` runs up to 24 kHz whatever the output rate is: the synthesis spreads the section's energy
over all frequencies up to half the output rate, and the reverberation would otherwise become quieter in
the mid band as the rate rises. The factor 2.5 comes from measured places
([E25](../experiments/E25-reverb-balance.md)): against 270 recordings the presets of rooms are 4.5 dB
too wet in the median (95 %: −0.2 to 9.7), those of open-air places 13.5 dB (7.6 to 16.7), and the
difference between the two groups does not depend on the survey's directional loudspeaker.

*Corrected.* The first engine left `p` out (`reverb_send_law` `revised` and `efx`): the send was
normalized at the reference distance, as in EFX, and this page said that the preset's gains set the
direct-to-reverberant ratio there. That made a source with a larger reference distance drier, by 26 dB
between 1 and 30 m at the same place (E25). EFX is calibrated for a reference distance of 1 m, where the
two agree.

**Over distance.** `g_dist` with the environment's *room rolloff* (the preset's
`room_rolloff_factor`, 0 for nearly all presets) is the EFX convention. With room rolloff 0 the
reverberant level stays constant while the direct sound falls 6 dB per doubling: the
direct-to-reverberant ratio, a main distance cue (Bronkhorst & Houtgast; Zahorik), falls with
distance as in a diffuse field. That is the classical theory of a closed room, and the reverberant
energy of many sources grows with the area they cover: over a plane of traffic around the camera,
+40 dB from 100 m to 10 km ([E19](../experiments/E19-reverb-send.md)).

`b(d)` (ADR 0014) corrects this in two steps, with the environment's mid-frequency decay time `T`:

```
b(d) = exp(−ln(1000) · d / (c T))       d ≤ R       inside the listener's space
b(d) = b(R) · R / d                       d > R       from outside it
R    = c T / ln(1000)                                 (scene reverb_radius_m)
```

- **Inside** (Barron and Lee's *revised theory*): the reverberation a source excites decays from
  its emission on, and starts reaching a listener at `d` only with the direct sound, after `d / c`.
  The reflected energy the listener receives is then lower by `exp(−13.8 d / (c T))`, 60 dB per
  `c T` of distance: −0.04 `d / T` in nepers of energy, as measured in 17 concert halls (the
  classical, constant level is the limit for small rooms, where Barron's correction is a few tenths
  of a dB).
- **Outside**: a source beyond the listener's space feeds that space with the sound that reaches it,
  which falls like the direct sound; its reverberation then falls 6 dB per doubling of distance,
  and the direct-to-reverberant ratio stays constant, at `(d_c / R)²` plus 8.7 dB. In city streets the
  reverberation of the farthest sources is 5.8 dB louder than their direct sound, and no more.
- `R` defaults to where both laws fall equally fast per log distance, so `b` is smooth (its slope in
  log-log is −1 on both sides); there `b` = −8.7 dB. It is also the radius that gives the largest
  send at every distance beyond it (`R e^(−kR)` is largest at `R = 1/k`): a smaller radius (a street
  in an open city) or a larger one (one hall around all sources) only makes distant sources drier. City streets (`T` 1.79 s): `R` = 89 m, −2.9 dB
  at 30 m, −9.7 dB at 100 m, −29.7 dB at 1 km. A hangar (`T` 10 s): `R` = 499 m, −1.7 dB at 100 m.

The reverberant energy of sources spread evenly over a plane then grows by the log of the area's
radius, as the direct sound's does (+6.8 dB from 100 m to 10 km in the city preset, against +4.0 dB
direct). `reverb_send_law = "efx"` drops `b` as well as `p`, `"revised"` only `p`; both take the cone towards the listener for `Γ`. Beds send only with an explicit `reverb_send_db`.
Occlusion affects the send only in `occlusion` mode ([occlusion](occlusion.md)).

**Bus.** All sends are summed and convolved once per chunk with the stereo IR (FFT overlap-add);
the convolution tail carries over between chunks. The return is added to the master and written as
the stem `reverb`. Before the first output sample, the sends of one IR length (at most the baked
padding) are rendered and fed to the bus with the output discarded: otherwise the reverberation of
sound already playing at the start rises from silence over the decay time (6.2 dB low in the first
0.2 s with the concert hall; with the pre-roll 0.06 dB, `test_reverb_is_already_built_up_at_the_first_sample`).
Every shot cut together in Resolve would otherwise start dry.

## Choices

| Question | Choice | Alternatives and why not |
|---|---|---|
| Parametrization | EFX/I3DL2 presets | Own parameters: nobody knows them; EFX names are known to game-audio people and agents, documented, and cover film environments (including space stations). |
| Rendering | Convolution with a synthetic IR | Algorithmic reverb (FDN: Jot & Chaigne; Freeverb): cheaper per sample, but offline there is no real-time constraint, and convolution makes RT60 and level exactly controllable and testable. Velvet-noise FIR reverbs (Välimäki et al. 2017) are the efficient real-time form of the same idea. |
| Late tail | Decaying noise in complementary 1/3-octave bands | Three bands with causal 24 dB/octave filters: the slow mid band leaks into the high band (hangar high band 4.94 s instead of 2.31 s). Decay per frame of a 1024-point STFT: as accurate elsewhere, but its 47 Hz bins smear low-frequency transitions (+31 % in the 63 Hz band of `icepalace_mediumroom`, bank +18 %). Feedback delay networks: see Rendering. |
| Section gains | Energies | EFX gains interpreted as amplitudes of a unit impulse: depends on decay time. With energies, presets of different lengths are comparably loud and `E` gives the critical distance. |
| What a source sends | Its sound power (ADR 0017) | Normalized at its reference distance, as EFX does (the first engine, still `revised` and `efx`): making a source louder makes it drier. A fixed reference of 1 m: the same beyond the reference distance; nearer than it, the reverb covers a direct sound that no longer grows. |
| Level of an environment | Critical distance from the preset's gains, × 2.5 in the open air; 10 dB less in the mix, by ear, except on headphones through a measured head (ADR 0027) | As EFX has it everywhere: open-air places 9 dB too wet against the rooms (E25). Every preset fitted to measured places: 17 of 113 have a counterpart, most with a handful of recordings. All presets 4.5 dB drier: the interval includes 0, and the directional loudspeaker of the survey makes real rooms look drier than they are. No difference between place and mix: the wettest version of the comparison in E25, chosen in neither scene. |
| Send distance law | EFX room rolloff × the revised theory inside `R`, spherical spreading beyond (ADR 0014) | EFX room rolloff alone (the first engine, still `reverb_send_law = "efx"`): constant reverberant level, which thousands of distant sources turn into a wash (a 2200-source city shot at −10 LUFS, limiter always on). Room rolloff 1 (the send follows the direct sound, as many game engines' send curves): right for distant sources, 10–20 dB too dry for close ones in large spaces. The revised theory alone: falls without bound (−98 dB at 1 km in the city preset), ignoring sound that reaches the listener's space from outside. Half the direct rolloff (original spec, uncalibrated −18 dB default). Critical-distance model from room volume and RT60 (Sabine): needs volumes the scene does not provide. |
| File IRs | Used as recorded, unless `reverb_critical_m` is set | Normalizing them changes the intended level; IRs with a direct-sound spike at the start add a delayed dry copy, which users trim. |
| Spatial reverb | One stereo environment per render | Per-region environments and portals: Phase 4 if needed. |
| Start of a render | Pre-roll the bus by one IR length | Start empty: every shot starts dry and the reverb swells in. Pre-rolling longer than the baked padding: positions before the bake are held, which is fine for reverb, but the bake's padding already bounds what is known. |

Not modelled from the EFX set: reflection/late panning vectors, echo, modulation.

## Verification

[E12](../experiments/E12-reverb.md) and `tests/test_phase3.py`:

- the decay curve has the preset's low, mid and high decay times (within 2 %) two octaves away from
  the reference frequencies;
- measured T30 per octave band (63 Hz–16 kHz) against the T30 the curve predicts for that band
  filter (`reverb.expected_rt60`): median 0.8 %, 95th percentile 8.3 % over all 113 presets; the
  outliers are short decays in narrow bands, where one noise realization scatters by about 13 %;
- the critical distance in closed form against the synthesized responses of all presets: mean −0.08 dB,
  standard deviation 0.39 dB, largest −2.4 dB (`paddedcell`, a short response);
- law `power`: direct sound against reverberation the same within 0.01 dB for reference distances from
  1 to 50 m, nearer and farther than the source, and in the far field as in the full chain (error below
  −60 dB, `tests/test_farfield.py::test_far_reverb_send_equals_the_full_chain`);
- deterministic, left/right correlation below 0.05;
- direct-to-reverberant ratio falls 6.02 dB per doubling of distance (concert hall, room rolloff 0,
  law `efx`);
- with the revised law the reverb return falls between 10, 20, 50 and 100 m by `b(d)` within 0.3 dB
  (living room, `T` 0.5 s, `R` 25 m: inside and beyond `R`), and `b` has the same slope on both
  sides of `R` (`tests/test_phase3.py::test_reverb_send_follows_the_revised_theory_then_spreading`);
- the bus processed in two chunks equals one convolution (1e-12);
- a click through the hangar bus: the reverb return decays in 9.94 s at 1 kHz (expected 9.97 s).

## References

- J. A. Moorer, "About This Reverberation Business", Computer Music Journal 3(2), 1979 (no open
  copy; summarized in J. O. Smith, *Physical Audio Signal Processing*, "Desired Qualities of Late
  Reverberation").
- V. Välimäki, B. Holm-Rasmussen, B. Alary, H.-M. Lehtonen, "Late Reverberation Synthesis Using
  Filtered Velvet Noise", Applied Sciences 7(5):483, 2017 (`valimaki2017velvet`).
- V. Välimäki, J. Parker, L. Savioja, J. O. Smith, J. Abel, "Fifty Years of Artificial
  Reverberation", IEEE TASLP 20(5), 2012 (no open copy).
- M. Barron, L.-J. Lee, "Energy relations in concert auditoriums. I", J. Acoust. Soc. Am. 84(2),
  618–628, 1988 (the revised theory; no open copy).
- A. W. Bronkhorst, T. Houtgast, "Auditory distance perception in rooms", Nature 397, 1999; P.
  Zahorik, direct-to-reverberant ratio studies; R. Albrecht, T. Lokki, "Adjusting the perceived
  distance of virtual speech sources by modifying binaural room impulse responses", 2013
  (`albrecht2013distance`).
- J. Traer, J. H. McDermott, "Statistics of natural reverberation enable perceptual separation of sound
  and space", PNAS 113(48), 2016 (`traer2016`), and the impulse responses it is based on.
- EFX reverb presets: OpenAL Soft `include/AL/efx-presets.h`; I3DL2 parameters as in the
  DirectSound/BASS documentation.
