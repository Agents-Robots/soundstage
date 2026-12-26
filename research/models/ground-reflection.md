# Ground reflection

Outdoors, a sound near the ground is heard twice: directly, and from the ground a moment later. Both
together are louder in the bass, and somewhere in the middle of the spectrum they cancel; as a car comes
closer the cancelled band slides up through its noise. The bake finds the ground below every source and
the engine adds its reflection (FR-72). It is switched on by the scene setting `ground` or the custom
property `sfx_ground` on the objects that are the ground.

## Model

**Two ways.** With `r1` the length of the direct way and `r2` that of the way by the ground, which is as
long as the straight line to the listener's mirror image, the listener gets

```
p(f) = p_direct(f) · (1 + Q(f) · r1/r2 · e^(−jk(r2 − r1))),     k = 2πf / c
```

Both ways have their own retarded delay, so their Doppler shifts differ as they do in the open.

**What the ground does to it.** `Q` is the reflection coefficient for a spherical wave (Weyl and van der
Pol) over a plane that reacts locally, with normalized admittance `β`:

```
R = (cos θ − β) / (cos θ + β)                           coefficient for a plane wave
Q = R + (1 − R) · (1 − j√π · d · w(−d)),     d = sqrt(−jk r2 / 2) · (cos θ + β)
```

`θ` is the angle from the normal and `w` the Faddeeva function, the scaled complex error function
(`ground.reflection_coefficient`). The second term matters where the sound grazes: there
`R` goes to −1 for every ground that is not perfectly hard, and a plane wave would cancel altogether.
Against the solution of the wave equation the formula is within −33 dB on snow and −49 dB or better on
grass ([E26](../experiments/E26-ground-reflection.md)).

**One number for the ground.** The admittance follows from the flow resistivity `σ`, how hard it is to
press air through the ground (Miki's regression, `σ` in Pa·s/m²):

```
1/β = 1 + 0.070 · (f/σ)^−0.632 − j · 0.107 · (f/σ)^−0.632
```

The kinds of ground are the classes that outdoor noise prediction uses:

| `ground` | kPa·s/m² | Nord2000 class |
|---|---|---|
| `snow` | 12.5 | A: snow, moss-like |
| `moss` | 31.5 | B: short, dense heather, thick moss |
| `soil` | 80 | C: loose ground, forest floor |
| `grass` | 200 | D: normal ground, pasture |
| `gravel` | 500 | E: compacted field, gravel |
| `dirt` | 2000 | F: gravel road, parking lot |
| `asphalt`, `concrete` | 20 000 | G |
| `water` | 200 000 | H |

![Level that the ground adds](../figures/e26_ground_reflection.png)

Asphalt gives the comb of two equal copies. Over grass and snow `Q` turns the phase as the sound comes
in flatter, and the comb becomes one wide dip in the middle frequencies, the *ground effect*: the reason
why distant traffic over a field sounds like bass and hiss. Its place does not follow from the ways'
lengths: 600 Hz instead of 2000 Hz at 20 m.

**Moving air.** A sharp comb is not what one hears outdoors, because turbulence changes the travel time
of the two ways separately. For Kolmogorov turbulence the difference has the variance

```
σ_τ² = 0.273 · C_e² · r2 · ρ^(5/3) / c²,     C_e² = C_T²/T₀² + 22/3 · C_v²/c²,     ρ = 2 h_s h_l / (h_s + h_l)
```

with `ρ` the largest distance between the ways (at most 10 m), `h` the heights above the ground, and
`C_v² = 0.12 m^(4/3)/s²`, `C_T² = 0.008 K²/m^(2/3)`, the moderate turbulence that Nord2000 assumes. The
engine lets the delay of the reflection wander by that much, through a field of eddies that the wind
carries past. In the mean this leaves the coherence `exp(−(2πf σ_τ)²/2)`: of a source 1 m high and
50 m away 0.99 at 500 Hz, 0.66 at 4 kHz and 0.20 at 8 kHz.

```mermaid
flowchart LR
    subgraph bake["bake (blender/ground.py)"]
        R["rays down around<br/>the point of reflection"] --> P["plane: normal, height,<br/>flow resistivity, 10 Hz"]
    end
    subgraph render["render"]
        G["mirrored listener<br/>(geometry.Bounce)"] --> D["extra delay,<br/>+ turbulence"]
        G --> Q["Q · r1/r2 → gains of<br/>10 one-pole low-passes"]
        L["delay line, after air absorption<br/>and directivity"] -->|"read at τ, per ear"| S(("+"))
        L -->|"read at τ + extra"| B["filter bank"] --> S
        D -.-> L
        Q -.-> B
        S --> E["occlusion, head shadow, pan"]
    end
    P --> G
```

**As a filter.** `Q · r1/r2` is fitted by least squares with a direct term and ten one-pole low-passes at
fixed corners from 30 Hz to 12 kHz, every 8 ms, with the gains linear in between. Fixed corners make the
fit one matrix product and the change of gains safe: nothing can become unstable, and there is no
transient from moving poles. The reflection is a second read of the source's delay line, so everything on
the emission side counts for both.

## Finding the ground

The engine needs a plane; a landscape is not one. Noise prediction meets the same question and replaces the
real ground by a mean ground plane and the heights above it (CNOSSOS-EU). The bake does so around the
point where the sound is reflected:

1. Rays go down from the line of sight, at that point and a quarter of the distance before and behind it
   (0.5 to 25 m), and to both sides.
2. The highest plane that at least three of the five find is the ground. Where they hit one even surface it is
   that surface exactly, whatever lies beside it: the edge of a road, a kerb, a roof below. Otherwise
   it is the least-squares plane through the hits.
3. With the heights above it the point moves; repeat until it stays.

It starts from where the source was when it emitted what is heard at the sample, as visibility does.
Samples are 0.1 s apart. Between them the plane glides as long as the reflection's delay changes by less
than 2 % of the time in between; a larger step is another ground (a bridge, a roof edge), and the
reflection fades out, changes and fades in.

**What is ground.** Marked objects always (`sfx_ground = "grass"`, on an object or on the collection that an
empty shows a copy of), marked `"off"` never. With the scene setting `ground` every other solid mesh that is at least 3.5 m wide and
flatter than 0.45 of its width counts too, with that kind: roads, fields, decks and flat roofs, but not cars, people,
trees and houses. A source's own body is not its ground. Ground may move.

## Choices

| Question | Choice | Alternatives and why not |
|---|---|---|
| Coefficient | Spherical wave over an impedance plane | A gain and a low-pass (game engines' early reflections): no turn of the phase, so over grass the dip comes 1.8 to 3.2 octaves too high. Plane-wave coefficient: cancels at grazing incidence, which is where most outdoor sources are. Energy methods (ISO 9613-2, CNOSSOS-EU): level per octave without interference, no use for a signal. |
| Impedance | Miki's one-parameter model | Delany and Bazley: the same form, but its regression leaves the physical range at low `f/σ`, where hard ground is. Two and more parameters (slit pore, variable porosity, layers): fit measured meadows better; nobody has the numbers for a scene in Blender. |
| Turbulence | A wandering delay | Mixing in a decorrelated copy: gives the same mean, needs a second signal that sounds like the first. None: a comb up to the highest frequencies at every distance, the sound of a phaser. |
| Filter | Ten fixed one-poles, gains fitted | FIR per block: 4 to 10 ms of taps for the low corners, crossfaded for every source all the time. Fitted biquads: better per pole, but the fit is not linear and moving poles ring. 6 or 8 poles: 1.7 dB and 1.0 dB of level error at 50 m instead of 0.7 ([E26](../experiments/E26-ground-reflection.md)). |
| Ears | One extra delay and one set of gains for both | Each ear its own: 9 cm of height or distance change neither by anything audible. |
| Plane | Rays around the point of reflection | The face below the point: on a terrain mesh every triangle would tilt the mirror another way. A plane for the whole shot: wrong for everything that drives over a hill or a bridge. |
| Which objects | Marked ones; with a setting, all wide and flat ones | Everything the ray hits: car roofs, tables and tree crowns become ground. Only marked ones: every road piece of a city by hand. |
| Default | Off | On, with a guess of the ground: the same scene file would sound different, and no default is right for a street and for a meadow. In a listening comparison of two film shots with and without it (December 2026) no difference was heard. |

## Limits

- One number stands for a ground. Locally reacting models with one parameter fit hard and dense ground;
  for soft ground at short range (forest floor, fresh snow, grass above a hard layer) measurements
  deviate, and the dip may lie elsewhere. Wetness and frost are not known to a scene.
- The air is at rest apart from turbulence: wind and temperature gradients, which bend the ways over
  some hundred metres, are left out.
- The ground reflects as an endless plane of one kind. The mix of road and verge below one way counts as what
  lies at the point of reflection; a road's edge fades within 0.1 s.
- Only the ground is mirrored: no walls, no ceilings, no second reflections. The reverb preset stands for those
  and its send is not changed by the ground.
- The way by the ground is not checked for obstacles of its own; occlusion of the direct way counts for both. A
  source behind a parapet still has its reflection from the roof.
- Air absorption, directivity, panning, interaural delay and the level of moving sources are those of the
  direct way. The two differ where a source passes close by and high above the ground; there the reflection
  is weak and late.
- Sources are points. A lorry radiates from its whole length, which blurs the comb of a close pass.
- A source whose origin lies on hard ground gets the full +6 dB: put origins where the sound is made. The
  engine counts them as at least 5 cm above the ground. More than 0.5 m below it the reflection fades and is gone at 1 m.
- Of ground that changes its shape (water simulations, cloth) the first shape counts.
- Without ground at the point of reflection there is none, even if there is some under the source.

## Verification

- `tests/test_ground.py`: the coefficient against the solution of the wave equation; noise rendered over asphalt
  and grass against the formula, and its level; the two delays of a moving source; the change to another ground,
  cuts, sources without ground, on it and below it; turbulence; the numba kernel against numpy; chunks and parts
  of a shot against the whole; the far field and the culling bound against the rendered level.
- `tests/test_blender_ground.py`: height, slope and kind of the ground in scenes built for it (a floor with things on
  it, a slab, a roof above a street, a rough hillside, a moving deck in a collection copy, a road made of a curve),
  what counts as ground and what does not, cuts, messages.
- [E26](../experiments/E26-ground-reflection.md): the coefficient, the filter, turbulence, levels and cost.

## References

- Coefficient: as given in `groundclasses2025`, equation 4; H. Weyl 1919 and B. van der Pol 1935 found it for
  radio waves.
- Impedance: Y. Miki, "Acoustical properties of porous materials – Modifications of Delany-Bazley models",
  J. Acoust. Soc. Jpn. (E) 11(1), 1990 (`miki1990`).
- Classes of ground: the table of Nord2000 and NT ACOU 104 as given in `groundclasses2025`.
- Turbulence: D. Lincke, T. Schumacher, R. Pieren, J. Acoust. Soc. Am. 153(1), 2023 (`lincke2023`) for the
  coherence between two ways; strengths of the Nord2000 validation (`nord2000validation`).
- Mean ground plane: Directive (EU) 2015/996 (CNOSSOS-EU), as explained in the
  guidance of the Irish EPA (`epa2025cnossos`), 7.1.
