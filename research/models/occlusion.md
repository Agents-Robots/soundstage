# Occlusion

A source behind a building, a wall or a passing truck is quieter and duller. The bake measures how
much of each source's sound path is open and, behind an obstacle, how long the ways around it are (FR-25);
the engine turns both into a gain and a filter (FR-47).

## Model

**Visibility = open share of the first Fresnel zone, per band.** By Huygens–Fresnel, sound reaching
the listener is the sum of secondary sources on a surface between source and listener; the
contribution of the first Fresnel zone dominates. Its radius at the midpoint of a path of length
`d` is

```
r_F(f) = ½ · sqrt(λ d),      λ = c / f
```

(at 100 m: 8.3 m at 125 Hz, 2.1 m at 2 kHz, 1.0 m at 8 kHz). An obstacle that blocks part of the
zone attenuates; one smaller than the zone lets the sound bend around it, more so at low
frequencies. Tsingos and Gascuel used exactly this for computer-animation soundtracks: the
fraction of the first Fresnel ellipsoid blocked by occluders, rendered from the receiver with
graphics hardware.

```mermaid
flowchart LR
    L["listener"] --> M["midpoint plane"]
    M --> S["source"]
    subgraph zone["first Fresnel zone at the midpoint (per band)"]
        P0["direct path"]
        P1["4 points on the equal-area<br/>median ring, radius r_F/√2"]
    end
    M --- zone
    zone --> V["visibility v_b = open share<br/>(listener → point → source unobstructed)"]
```

For each band (250 Hz, 1 kHz, 4 kHz) the bake casts the direct path and four broken paths
listener → point → source through points on the ring of radius `r_F/√2` (which halves the zone's
area), at least `occlusion_radius` (the source's own size). Visibility of a band is the open share
of its five paths. 13 points, 25 ray casts per source and sample, at `occlusion_rate` (10 Hz). The
rings are turned by 22.5°, 37.5° and 52.5°, so that no two points of a band cross a horizontal or
vertical edge at the same time ([E13](../experiments/E13-occlusion.md)).

**Which path.** The sound heard at time `t` left the source at `t − τ`. The bake casts from where the
source was then (solving `t_e = t − |x(t_e) − x_L(t)| / c` over the positions sampled so far) to the
listener at `t`: the same retarded path the engine uses for distance and direction. A car 100 m
away that drives out from behind a building opens up 0.29 s after the picture shows it, when its
sound arrives. Same-instant visibility would open the sound before the sound from the open position
could have arrived.

Moving occluders are placed where they were when the sound passed them: each at its own retarded time, which solves the same
equation for the centre of its box, over the samples so far. A truck next to the camera is where the picture shows it; a source's own
body is where it was at emission, around the emission point. Taking every occluder at `t` instead put a fast car's
own body between the camera and its retarded emission point while it approached (the flyby's ship was "fully occluded" for 81
frames). So did, for faster or more distant cars, the estimate `t − r/c` with the distance `r` at the time `t`, which was used up to
0.2.0: a body at the distance `d` was then `d · M²` ahead of its sound, and a car of length `l` covered itself beyond
`l / (2 M²)`, at 40 m/s from 168 m on ([E31](../experiments/E31-first-keyframe.md)).

What is in full motion from the first frame of the shot on is followed straight back before it, bodies and obstacles like the
sources ([trajectories](trajectories.md)). Else a car would come in from the distance while its body waits at the first keyframe, in
its way. One visibility sample always lies on the first frame.

Moving parts of instances (a keyed collection-instance car) are moved by their instancer's matrix
when their matrix relative to it is the same at every snapshot that has them (taken from the first
one that has them). A snapshot may lack the part where its instancer scales it below the minimum
size: traffic is usually hidden at scale 0 while it jumps back to the start of its lane, and a car
may be at scale 0 at the start of the shot. Occluders come from every snapshot, so such a car still
occludes once it appears; a plain object missing from a snapshot is skipped at the samples where it
is hidden from rendering. Only the other parts are looked up per sample in the
depsgraph's instances, and that lookup walks every instance of the scene, so it costs by the size
of the scene, not by the number of moving parts: with a million instanced balconies, 1109 ms per
visibility sample against 6 ms by the instancers' matrices, for 500 cars
([E18](../experiments/E18-traffic.md#results-moving-occluders)).

**Reflectors.** A Fresnel point under the ground is not blocked: the ground reflects, and the image
source fills that part of the zone. An occluder therefore does not block when it lies beyond both
endpoints: listener and source outside the same face of its box, with none of its face planes
between them (the ground under both, a wall behind both, a truck parked beside both). The ray goes
on past it. A low wall or roof edge between them has a face plane with the listener on one side and
the source on the other, and still blocks, so a barrier that the line of sight just clears still
cuts the wide low-frequency zones (barrier insertion loss at grazing incidence). Without this rule
every source near the ground lost up to 3 dB.

**The ways around.** The share of the zone tells how the shadow begins. Deep inside it is zero everywhere,
while the level goes on falling: sound comes around the obstacle, and the longer the way, the less of
it. Where the direct path is closed, the bake looks for the shortest free way over the obstacle, to its left and to its
right, and, for lines of sight steeper than 60°, under it (there up and down both lead sideways: seen from a drone,
the way "under" a roof is the one past its other side). Each is looked for in one half-plane that starts at the line of
sight. The bake spreads a fan of up to 24 rays from the listener and one from the source, takes the two that meet on
the shortest way before either hits something, and narrows each down to the edge beside it by halving the angle to the last
closed ray five times. The way is the band drawn tight over the edges where the two closed rays hit:
one edge for a wall, two for a house. The scene file keeps how much longer it is than the
straight line, δ (`src_detour`). Nothing about the scene but its rays is needed.

A way that is δ longer has the Fresnel number `N = 2 δ / λ`, and what arrives by it is, in power,

```
D_i = 1 / (3 + 20 N_i)
```

the formula of ISO 9613-2, which follows measured barriers (−4.8 dB at the edge, −13.6 dB at N = 1). The
ways add up in power, as their phases have nothing to do with each other over a band, and on top of them comes
what turbulence, trees and roofs scatter into every shadow: −25 dB, the standard's limit for more than one edge.

**Through the obstacle.** What is blocked still passes partly *through* it, duller:

```
T(f) = 10^(occlusion_gain_db/20) / sqrt(1 + (f / occlusion_cutoff_hz)²)
```

(−30 dB and 1.5 kHz by default). Houses measured with an open, a tilted and a closed window let the outdoor noise in by 10, 16 and
28 dB(A) (medians, Locher et al. 2018); a wall without a window lets less through than that.

**Engine.** At 62.5 Hz, 500 Hz and 4 kHz the gain is

```
direct path open:    g = v + (1 − v) · T                          v: open share of the zone, between the bands over log f
direct path closed:  g = max(v, sqrt(Σ D_i + 10^(−2.5) + T²))     (without any way: g = max(v, T))
```

The gains are interpolated to the control rate and smoothed (60 ms when a source becomes hidden, 150 ms when it reappears).
At the edge of the shadow the two lines meet: just before the direct path closes, it and two of the four paths around it are open,
v = 0.6 or −4.4 dB; just after, the way around is hardly longer than the line, −4.7 dB. Behind the obstacle the
open share still counts where it is larger, for sources wider than what hides them (`occlusion_radius`).

A first-order shelf filter has these three gains exactly: its power response `(A + B f²) / (1 + X f²)` is linear in its
unknowns. Diffraction falls by 3 dB per octave where one pole falls by 6, so between its anchors the shelf lies within 1.5 dB
of the curve in 95 % of all cases ([E27](../experiments/E27-behind-obstacles.md)). It goes on the direct sound only, per
ear after the read, on the reception-time control grid: the visibility already describes the path
of the sound heard at that time (see below).

**Scene files without ways** (baked before [ADR 0019](../../docs/adr/0019-ways-around-obstacles.md)) sound as they did: `g = v + (1 − v) T` with
the transmission stored in them (−12 dB then) in all three bands, whether hidden or not. The lowest band's gain is applied as a broadband gain; the higher
bands' ratios to it set the cutoff of a one-pole low-pass, fitted to their attenuations in dB by
least squares. Fully hidden, this reproduces the transmission curve within 0.12 dB up to 4 kHz
(it is itself a one-pole; the broadband gain is taken at 250 Hz, not at DC); partly hidden, within
0.8 dB at the band centres ([E13](../experiments/E13-occlusion.md)).

**Obstruction and occlusion.** Game audio distinguishes *obstruction* (the direct path is blocked,
the room still reverberates the sound: a pillar, a car in the street) from *occlusion* (the sound
is in another space: behind a closed door). `occlusion_mode = "obstruction"` (default) leaves the
reverb send unchanged; `"occlusion"` applies the same gain and low-pass to the send.

## Occluder geometry

```mermaid
flowchart TD
    I["depsgraph instances<br/>(mesh objects, collection and geometry-nodes instances)"] --> P["its box, or one box per connected part<br/>if the largest part fills under half of it"]
    P --> F{"rendered, sfx_occluder not False,<br/>a solid material, box ≥ occluder_min_size?"}
    F -- no --> X["ignored"]
    F -- yes --> C{"same matrix at first,<br/>middle, last frame?"}
    C -- yes --> B["static: oriented box (12 triangles)<br/>in one BVH tree"]
    C -- no --> T{"keeps its place relative<br/>to the listener?"}
    T -- yes --> X2["travels with the listener:<br/>ignored"]
    T -- no --> D["moving: oriented box in a small BVH,<br/>rebuilt per sample at its retarded place"]
```

- **Merged meshes by their parts**: the box of a merged mesh is mostly air (the brackets around a
  tower, a railing, the lamps of a terrace, the buildings of a district in one object); on the test
  city such boxes made most sources "occluded" for the whole shot. When a mesh's largest connected
  part fills less than half of its box, each part gets its own box (parts found once per mesh by
  union-find over the edges, 0.1 s for 2 million edges, shared by its instances); parts below
  `occluder_min_size` drop out. Splitting every mesh instead turned the test city's 11 000 boxes into
  2.6 million (buildings have many large separate parts: floors, balconies, frames), 27 GB of memory
  and 5 minutes of setup, for parts that lie inside their building's box anyway.
- **Solid materials**: meshes whose materials only emit or pass light (volume-only materials such as
  fog and haze; surfaces made only of Emission, Transparent, Holdout, Add and Mix shaders: light
  beams, holograms) do not occlude. On a test city, haze banks 200–500 m across had made every
  source behind them "occluded". Glass occludes: glass panes block sound. Text objects do not
  occlude either: a box over lettering closes the gaps between the letters (a hologram sign on the
  test city blocked its own sound source).
- **The listener's vehicle**: an object whose position relative to the listener stays within its own
  size (at least 2 m) at the first, middle and last frame while it travels further is part of the listener (the car
  the camera rides on, a cockpit); on the test city the camera car's roof had blocked the city below.
- **Per path**: a box that contains the listener or the source does not occlude that source: an engine
  inside its car body, a camera inside a cockpit, and a box too coarse to say anything (the camera
  inside the box of a merged mesh of many buildings). A flat ground counts as 10 cm thick for this: a wheel that has sunk
  into the road by a few centimetres is not under it. A ray that hits such a box, or a reflecting box
  (see above), continues past it. For the ways around, what lies beyond both ends is an obstacle, too: no way leads
  through the ground.

`sfx_occluder = "mesh"` on an object uses its real triangles instead of its box (static only);
`sfx_occluder = False` (on an object or the instanced collection) removes it. The bake records, per
source, the objects that block most of its paths (scene file, `soundstage inspect`), so the objects
to mark are found without guessing.

## Choices

| Question | Choice | Alternatives and why not |
|---|---|---|
| Model | Fresnel-zone visibility per band (Tsingos & Gascuel) | Single ray (game engines' raycast mode): binary, switches abruptly, no frequency dependence. Volumetric rays to a sphere around the source (Steam Audio): smooth, but frequency-independent and the sphere size is arbitrary. |
| Behind the obstacle | The ways around, found by rays, with the formula of ISO 9613-2 | One fixed level for everything hidden (up to ADR 0019; this page said that barrier formulas need the path over an edge, which arbitrary scenes do not have: rays find it): 7 to 13 dB (rms) away from the theory of a rising wall, against 5 to 9 dB now ([E27](../experiments/E27-behind-obstacles.md)). Kurze–Anderson: within 0.7 dB of the same, a `tanh` more. Fresnel integrals per edge, UTD, BTM: need the angles at the edges, and 1 to 3.5 dB more shadow than measured barriers give. |
| Which ways | Over, left, right (under, for steep lines), one or two edges each | Only the way over (CNOSSOS-EU, except for industrial sources): the way past the end of a long house can be the shortest by far. The shortest way in any direction: many more fans; past boxes that stand upright, the shortest ways are these. Every edge along the band: more rays for what rarely rises above it. |
| Several ways | Powers add | The strongest alone: up to 5 dB less where three ways are equally long. Interference between them: hangs on centimetres that boxes do not have. |
| Depth of the shadow | −25 dB, plus the transmission | None: the formula goes on to −33 dB at N = 100, where the standard itself no longer trusts it. 20 dB for one edge and 25 dB for two (ISO 9613-2): a step where a wall turns into a house. |
| Bands | 250 Hz, 1 kHz, 4 kHz | More bands: more rays for differences the gain + one-pole filter cannot reproduce anyway. |
| Filter | First-order shelf through three gains | Broadband gain and one-pole low-pass (up to ADR 0019, and still for older scene files): right for transmission, 6 dB per octave where diffraction has 3. A second section: twice the cost for 1.5 dB. |
| Filter without ways | Broadband gain from the lowest band, one-pole cutoff fitted to the upper bands (least squares in dB) | Lowest of the per-band cutoffs (first version): over-attenuated 4 kHz by 3 dB while the low band was still partly open, so the sound brightened again as the source went further behind. Two cascaded one-poles: could pass through all three bands, but not for every combination, at twice the filter cost. |
| Ray casting | `mathutils.bvhtree.BVHTree` over boxes | `scene.ray_cast`: on a 24 000-object city 0.55 s for the first ray (it builds every object's BVH), then 44 ms per ray: 2 minutes per visibility sample of a 111-source shot ([E11](../experiments/E11-blender-raycast.md)). A BVH over the real meshes: the same city has 4.0 billion triangles through instancing, at about 250 bytes each in a Python-built BVH. Boxes: about 5 µs per ray. |
| Small objects | Ignored below 2 m | Boxes around people and trees over-occlude; physically, obstacles small against the wavelength diffract sound around them. |
| Moving occluders | Detected at three frames; a small BVH of the moving boxes rebuilt per sample | Snapshot and rebuild of all occluders per sample: about 2 s per sample on the city (one walk over all instances and 19 000 boxes). Ignoring them: a passing truck would not occlude. |
| Rate | 10 Hz, smoothed in the engine | Per sub-frame: 12× the rays for changes smoothed over 60–150 ms anyway. |
| Ways of the far field | Every 0.8 s, the nearest search in between | At every sample: 0.9 ms for each of a thousand sources, 90 % of the time that visibility takes, for 0.4 dB (rms) in the sum of the hidden ones ([E27](../experiments/E27-behind-obstacles.md#results-cost)). The level of the shadow's middle for all of them: no difference between a street corner and a tower block. |
| Timing | Retarded source; moving occluders where they were when the sound passed them, solved for each | Source and listener at the same instant: wrong by the propagation delay for moving sources (1.1 s at 380 m). Occluders at the sample, or one step of the solution (`t − r/c` with today's `r`): a fast source's own body blocks its retarded emission point. |
| Ground and walls behind both | Reflect: a box beyond both endpoints does not block | Every box blocks: sources near the ground lose up to 3 dB at low frequencies. What the ground reflects is a model of its own: [ground reflection](ground-reflection.md). (This page said that the interference depends on exact heights, more than a model can resolve. It does, and turbulence outdoors evens out what cannot be resolved.) |
| Transmission | Fixed gain and low-pass per scene, −30 dB and 1.5 kHz | Per-material transmission (Steam Audio): needs acoustic material data the scenes do not have. −12 dB (up to ADR 0019): stood for the way around as well; a wall that lets that much through is an open window. |

## Limits

- Boxes are coarse: an arch or a gap between two parts of one object is closed. Mark such objects
  `sfx_occluder = "mesh"`. A single connected part that wraps around open space (a courtyard
  building, brackets joined by a band) still blocks with its whole box.
- **Ways that bend back and forth** between several houses, or over one and around the next, are not looked for. Where they
  are the shortest, the shadow is too deep; the −25 dB floor bounds it.
- **Gaps under about 2 m** between two obstacles can slip between two rays of a fan: with four houses in the way,
  1.5 % of the ways are more than 2 dB off ([E27](../experiments/E27-behind-obstacles.md)).
- **What stands between the two edges** of a way and rises above it (a tower on a roof) is not seen, and the way counts as shorter than it is.
- **The sound still comes from where the source is**, at the straight line's delay. In reality it comes from the edge, and a
  few milliseconds later; behind the middle of a house from both sides at once.
- **The formula is one for noise forecasts**: right on average over a band; behind a thin screen it shades 1 to 3.5 dB less
  than the theory of its edge.
- **The far field** runs the hidden sources through one common low-pass at 500 Hz: right at 62.5 Hz and at 4 kHz, up to 5 dB off
  in between.
- Five paths per band give visibility in steps of 0.2; the engine's smoothing (60/150 ms) and the
  interpolation between samples hide the steps, but a transition faster than the 0.1 s sample
  spacing is seen as one step.
- Above 4 kHz the shelf stays above the formula, in most cases by up to 2 dB at 8 kHz and 5 dB at 16 kHz. (Without ways the one-pole keeps falling 6 dB per
  octave there; partly hidden behind an edge, the true level is somewhere between that and the 4 kHz value.)
- Static/moving is decided from three frames; an object that moves only between them counts as
  static. Likewise a part of an instance that moves relative to its instancer only between them is
  moved with its instancer. An instance absent from all three snapshots (scaled to zero or hidden
  at each of them) does not occlude.
- The retarded positions and the Fresnel radii use the bake's `speed_of_sound`; a render with
  another `--set speed_of_sound` keeps the baked visibility.
- One reverb environment per render: `occlusion` mode reduces the send but does not switch to the
  other room's reverb.
- The reflector rule uses boxes: under a sloped roof or a large tilted object, the box decides
  whether both endpoints are on the same side.
- A source whose emitter lies outside its own object's box (an engine at the tail of a long hull)
  is shadowed by that object from the other side, as physics says; use cones for intended
  directivity, `sfx_occluder = False` on the object to switch the shadow off.

## Verification

- `tests/test_blender_occlusion.py`: a source moving behind a wall goes from fully visible to fully
  occluded, with the 250 Hz band at least as open as the 4 kHz band during the transition; an
  emitter inside its car body seen from inside a cockpit stays fully visible; a 1 m box does not
  occlude; a sliding door is detected as moving and occludes at the end; a source 343 m away
  passing behind a wall edge at 100 m/s is occluded from 3.3–3.5 s (retarded, expected 3.33 s), not
  at 2.2 s; the ways over and around a wall are as long as geometry says within 2 % of the detour, and baked and
  rendered, a 1 kHz tone behind it is as much quieter as they, the scattered and the transmitted sound add up to, within 1.5 dB;
  a source in a closed room has no way around; a source 3 cm under a flat ground is visible, one 2 m under it is not; a source above a
  ground plane is fully visible, while a barrier the line of sight clears by 1.05 m cuts the 250 Hz
  zone but not the 4 kHz zone; a box moving past the camera at 60, 150 or 500 m/s is not occluded by itself; a
  moving collection instance occludes, moved by its instancer's matrix with the same visibility as
  from the depsgraph's instances, also when it is scaled to zero at a snapshot, the first one
  included (`test_instance_scaled_to_zero_at_the_first_snapshot_occludes_later`), and a part animated
  inside its instance is looked up there; a fog volume and an emissive light beam do not occlude, a
  glass wall does; the car carrying the camera does not occlude what is below it; a 100 m box around
  the camera does not occlude a source outside it; two buildings merged into one mesh leave the street
  between them open, and a ring of 1 m brackets in one mesh does not occlude.
- `tests/test_detours.py`: ways over one edge, over and around a house, between two houses, below something overhead, all
  against lengths computed by hand; no way out of a room; a tower beyond the source does not count.
- `tests/test_barrier.py`: one edge as in the standard; ways add in power down to the scattered sound; no step at the edge of the
  shadow; the shelf meets its anchors, stays within 1.5 dB between them and never amplifies; rendered noise behind a house in
  octaves; the far field agrees with the full chain at both ends of the spectrum.
- `tests/test_phase3.py` (without ways): fully occluded noise is −12.0 ± 0.3 dB at 200 Hz and a further −3 dB at
  the transmission cutoff; level changes by less than 0.5 dB per ms during the transition; partial
  visibility low-passes in band order; the cutoff fit equals a brute-force search; occlusion mode
  reduces the reverb send, obstruction does not.
- [E13](../experiments/E13-occlusion.md): attenuation per frequency against the model for full and
  partial visibility, attack and release times (136 ms and 330 ms, 10–90 %), and a baked source
  passing a wall edge (the 250 Hz zone closes over 1.5 s, the 4 kHz zone within 0.3 s).
- [E27](../experiments/E27-behind-obstacles.md): the level behind one edge against Fresnel's integrals, the ways that the rays find
  against exact ones for 4500 random places, a rising wall and a house baked and rendered, and the cost.

## References

- N. Tsingos, J.-D. Gascuel, "Soundtracks for Computer Animation: Sound Rendering in Dynamic
  Environments with Occlusions", Graphics Interface 1997 (`tsingos1997`); "Fast Rendering of Sound
  Occlusion and Diffraction Effects for Virtual Acoustic Environments", AES 104th Convention, 1998
  (no open copy). Method as summarized by B. Kapralos, M. Jenkin, E. Milios, "Diffraction Modeling for
  Interactive Virtual Acoustical Environments", GRAPP 2007 (`kapralos2007`), who use the same
  Fresnel-zone visibility.
- ISO 9613-2:1996, "Attenuation of sound during propagation outdoors, Part 2", screening (7.4): formula and limits as given in
  the documentation of [CadnaA](https://doku.datakustik.com/CadnaA/en/Industrie_ISO.html) and
  [Strutt](https://strutt.arup.com/help/Environmental_Noise/EnviroBarrierAtten.htm); its simple form for one edge beside those of Maekawa and of
  Kurze and Anderson in [Urban Science 4(4), 77, 2020](https://www.mdpi.com/2413-8851/4/4/77).
- Environmental Protection Agency (Ireland), "Guidance Note for Strategic Noise Mapping, Part 2: Calculation Methodology" (CNOSSOS-EU), 2025, 7.5.4
  ([PDF](https://www.epa.ie/publications/monitoring--assessment/noise/Part-2-Calculation-Methodology-(May-2025).pdf)): the tight
  band over and around the obstacles.
- B. Locher et al., "Differences between Outdoor and Indoor Sound Levels for Open, Tilted, and Closed Windows", Int. J.
  Environ. Res. Public Health 15(1), 149, 2018 ([open access](https://pmc.ncbi.nlm.nih.gov/articles/PMC5800248)).
- Game-audio conventions: Wwise obstruction/occlusion curves; Steam Audio raycast and volumetric
  occlusion with transmission.
