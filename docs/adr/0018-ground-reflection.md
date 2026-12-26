# 0018. The ground reflects: a plane per source found in the bake, a spherical-wave coefficient in the render

- Status: Accepted
- Date: 2026-12-26
- Ticket: #61

## Context

The requirements left all reflections to the reverb preset. For walls and ceilings that works: there
are many of them, and what one hears is their sum. The ground outdoors is a different case. It is one
reflection, nearly as loud as the direct sound and only a few milliseconds behind it, and the two interfere. The level
changes little (−1 to +2.5 dB A-weighted, [E26](../../research/experiments/E26-ground-reflection.md)), the
tone a lot: +6 dB in the bass, and a dip of 6 to 27 dB in some third octaves whose frequency moves as the source
does. It is a part of how a car or a plane that passes sounds, and the reason why the same car over
grass and over asphalt does not sound the same.

[Occlusion](../../research/models/occlusion.md) had turned image sources down because the interference depends on exact
heights. The heights are known: they are in the scene.

## Decision

1. **The bake finds the ground, the engine reflects at it.** The scene file holds one plane and one flow resistivity per
   source, ten times per second. The engine needs neither meshes nor Blender (ADR 0001).
2. **A mean plane around the point of reflection**, from rays to a few places there. Even ground is exact, rough
   ground is evened out.
3. **The coefficient is that of a spherical wave over an impedance plane** (Weyl and van der Pol, impedance after Miki),
   with one number for the ground, its flow resistivity. The kinds in the interface are the classes that outdoor noise
   prediction has measured.
4. **Turbulence belongs to the model.** Without it hard ground combs the spectrum up to the highest frequencies at every
   distance, which outdoors is not heard.
5. **The reflection is a second read of the source's delay line** through a bank of ten one-pole low-passes at fixed
   corners, whose gains follow the coefficient. Delay, Doppler and level then come from the geometry of the
   mirrored listener.
6. **It is opt-in**: `ground` on the scene names the kind of ground, `sfx_ground` on an object overrides it. What the
   ground is made of cannot be read from a scene, and a wrong guess changes the tone of every source.

## Alternatives considered

- **Leave it to the user** (an equalizer, a second source below the ground): the dip moves with the source; no
  static filter does that.
- **A delayed copy with a gain and a low-pass**, as real-time engines have it: right over asphalt; over grass the
  phase turns at grazing incidence and the dip lies up to three octaves lower than such a copy puts it.
- **Levels per octave band** (ISO 9613-2, CNOSSOS-EU): for noise maps, without the interference that is heard in a pass.
- **The engine gets the terrain** (height field or mesh in the scene file): the scene file grows with the scene,
  and the engine would need its own ray casts.
- **One horizontal plane for the whole shot**, a number in the settings: no search and no surprises, but wrong for bridges, hills,
  roofs and any second kind of ground.
- **All first-order reflections** (image sources at walls): each needs visibility tests of its own; the ground is the
  one that is always there outdoors. The search and the filter would serve walls as well, if they are wanted later.

## Consequences

- A bake with ground takes 0.7 to 0.8 ms per source and ground sample more, a render about half as much time again for the sources
  in the near tier.
- Heights matter. An object whose origin lies on the road gets the reflection of a source in the road, +6 dB at all
  frequencies where the road is hard: scenes need their sounds where they are made.
- Scene files without ground arrays sound as before, bit for bit. The format's version stays the same: the arrays are
  optional.
- Distant sources (far field) get the change of level alone, not the moving dip.
- The model's one number covers dense ground well and layered soft ground roughly
  ([limits](../../research/models/ground-reflection.md#limits)).
