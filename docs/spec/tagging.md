# Spec: tagging sources in Blender

How a scene declares its sounds. Generator scripts call `soundstage.blender.tag`; the result is
plain data in custom properties, so it is saved in the .blend, visible in the UI (Object
Properties → Custom Properties) and editable by any script. Decision: ADR
[0003](../adr/0003-tags-as-custom-properties.md).

## Object tag: `obj["sfx"]`

A list of dicts, one per sound, stored as an ID property on the **object** (not the mesh data, so
linked duplicates can carry different sounds). Keys not listed below are an error at bake time
(catches typos). Missing keys take the default.

| Key | Type | Default | Meaning |
|---|---|---|---|
| `sample` | str | required | Path to the sample, in [any format that Blender reads](cli.md#sound-files). `//` prefix = relative to the .blend; a bare relative path resolves against the scene's `samples_root`. |
| `id` | str | `"<object name>:<index>"` | Stable source id: used in reports, solo/mute, and as random seed. Set it explicitly when object names are not stable. |
| `muted` | bool | false | true: the sound is not in the mix. |
| `mode` | `"loop"` \| `"once"` \| `"contact"` | `"loop"` | Loop the sample, play it once at each `frame`, or play it whenever the object touches something ([below](#sounds-at-contacts)). |
| `frame` | float \| [float] \| null | null | Once: trigger frame, or a list of trigger frames (required). Loop: start frame; null = running since before the shot. Fractional frames allowed. Not for contacts, which are found. |
| `frame_gain_db` | [float] \| null | null | Once: a level for each frame of the list, added to `gain_db`. |
| `end_frame` | float \| null | null | Loop only: the fade-out starts at this frame and ends `fade_out` later; null = runs to the end. |
| `fade_in` | float s | 0.0 (once), 0.05 (loop with `frame`) | Fade-in duration. |
| `fade_out` | float s | 0.05 | Fade-out duration at `end_frame` (loop). |
| `loop_phase` | float s \| `"random"` | `"random"` | Loop start offset into the sample at `frame` (or at the shot start); `"random"` is seeded from `id`. |
| `loop_crossfade` | float s | 0.05 | Crossfade at the loop seam (correlation-adaptive, constant level); 0 for samples that are already seamless. |
| `gain_db` | float | 0.0 | Source gain at the reference distance. |
| `variants` | [str] | [] | Further recordings of the same event. Each trigger plays one of them or `sample`, never the same twice in a row ([below](#repeated-sounds)). A loop picks one for the shot. |
| `gain_jitter_db` | float dB | 0.0 | Each trigger is up to this much louder or quieter. |
| `pitch_jitter` | float | 0.0 | Each trigger is up to this share faster or slower: 0.05 is ±5 %, a little less than a semitone. |
| `gain_prop` | str \| null | null | Name of an animated number, in dB, that is added to `gain_db` ([below](#volume-and-pitch-that-change)). |
| `pitch_prop` | str \| null | null | Name of an animated number that multiplies `pitch`. |
| `pitch` | float | 1.0 | Playback-rate ratio applied before spatial processing (2.0 = one octave up, shorter). |
| `group` | str | `"sfx"` | Stem name (`reverb` is the reverb return's stem; avoid it). |
| `spatial` | bool | true | false = bed: no distance, pan, delay, filters; only gain and fades. |
| `distance_model` | str | `"inverse_clamped"` | `inverse_clamped`, `linear_clamped`, `exponential_clamped`, `none` ([formulas](signal-model.md#distance-gain)). |
| `ref_distance` | float m | 1.0 | Distance at which the gain is `gain_db`. Closer does not get louder. |
| `max_distance` | float m \| null | null | Beyond this the gain stops falling (inverse/exponential) or reaches 0 (linear, required there). Not smaller than `ref_distance`. |
| `rolloff` | float | 1.0 | Steepness of the distance model. |
| `bone` | str \| null | null | A bone of the character: the sound comes from its head and moves with it. Of the armature itself, the one that deforms the object, or the nearest among its parents. |
| `offset` | [x, y, z] m | [0, 0, 0] | Emitter position in object-local coordinates; with `bone`, in those of the bone (Y points along it). |
| `forward_axis` | str | `"-Z"` | Object axis the cone points along: `X`, `-X`, `Y`, `-Y`, `Z`, `-Z`. Same default as Blender Speaker objects. |
| `cone_inner_deg` | float | 360 | Full angle of the cone with full gain. |
| `cone_outer_deg` | float | 360 | Full angle beyond which the gain is `cone_outer_gain_db`. |
| `cone_outer_gain_db` | float | −12.0 | Gain outside the outer cone. |
| `cone_size_m` | float m \| null | null | Width of what the sound comes out of (a head, a loudspeaker's box). Long waves go around it, so the cone lowers the highs only. Null: all frequencies alike ([below](#directed-sounds)). |
| `doppler` | float | 1.0 | Multiplies the scene's `doppler_factor` for this source. 0 for a recording of a real pass, whose pitch and level change already. |
| `boom_length_m` | float m \| null | null | Length of what flies: gives it a [sonic boom](#faster-than-sound) when it is faster than sound. Null: none. |
| `boom_gap_s` | float s \| null | null | Time between the two bangs of the boom, up to 1. Null: as length, speed and distance give it, and at least 0.12 s for things of 5 m and longer, so that both are heard. 0: always as they give it. |
| `boom_db` | float | 0.0 | Level of the boom alone, added to `gain_db`. |
| `air_absorption` | float | 1.0 | Multiplies the scene's `air_absorption`. |
| `sync_to_picture` | bool | false | One-shots: remove the propagation delay at the trigger, so the onset lands on `frame`. Doppler during playback stays. |
| `occlusion` | bool | true | Bake visibility for this source and the ways around what hides it, and apply occlusion ([model](../../research/models/occlusion.md)). |
| `occlusion_radius` | float m | 0.25 | Size of the source: the smallest radius of the visibility points around the path (soft edges for large sources). |
| `occlusion_mode` | `"obstruction"` \| `"occlusion"` | `"obstruction"` | `obstruction`: only the direct sound is occluded, the reverb send stays (a car behind a pillar, same space). `occlusion`: the send is occluded too (behind a closed door, another space). |
| `ground_reflection` | bool | true | The sound also arrives by way of the [ground](#ground), where there is one. false for a recording from the open that contains it. |
| `reverb_send_db` | float \| null | null | Send level to the scene reverb, added to the scene's `reverb_send_db`; null = 0 dB for spatial sources, no send for beds. |
| `contact_with` | str \| null | null | Contact: the object or collection that is touched; null = whatever is below. |
| `contact_level` | float | 1.0 | Contact: how much the speed changes the level. 1 = in proportion to the speed, 6 dB per doubling; 0 = all alike. |
| `contact_speed` | float m/s \| null | null | Contact: the speed that is heard at `gain_db`; null = that of the fastest contact in the shot. |
| `contact_min_speed` | float m/s | 0.1 | Contact: slower ones make no sound. |
| `contact_reach` | float m \| null | null | Contact: a gap up to this counts as touching; null = 10 % of the object's size, at most 0.1 m. |

## Repeated sounds

Footsteps or a beacon every 2 s are one entry with a list of frames; overlapping triggers add up:

```python
tag.add_sound(lamp, "beep.wav", mode="once", frame=[100, 160, 220])
tag.add_sound(guard, "step_1.wav", mode="once", frame=[12, 25, 37, 50, 62], frame_gain_db=[0, 0, -2, -4, -6],
              variants=["step_2.wav", "step_3.wav", "step_4.wav"], gain_jitter_db=1.5, pitch_jitter=0.04)
```

One recording that repeats exactly sounds like a machine. `variants`, `gain_jitter_db` and `pitch_jitter` draw a
file, a level and a speed for every trigger. The draws depend on the source's `id` and the number of the trigger
alone, so every render is the same, and a trigger added at the end leaves the others as they were. For a loop they
are drawn once: a hundred cars with one engine recording and `pitch_jitter = 0.05` do not sound like one car. How
the draws are made: [signal model](signal-model.md#takes).

## Sounds at contacts

With `mode = "contact"` the bake finds out when the object lands on something, and how fast:

```python
tag.add_sound(ball, "bounce.wav", mode="contact")
for foot in ("foot.L", "foot.R"):
    tag.add_sound(character, "step_1.wav", mode="contact", bone=foot, contact_speed=1.5,
                  variants=["step_2.wav", "step_3.wav"])
tag.add_sound(hammer, "clang.wav", mode="contact", contact_with="Anvil")
```

- **What touches.** The object with its present shape, or, with `bone`, the part of the character that the bone
  moves: the vertices that it and the bones below it carry, and the objects parented to them. For a Speaker it is
  the object or bone that the speaker is parented to; for an empty its children, or the collection it shows. Where there
  is no surface at all it is the origin, or the bone from head to tail, and it touches where it is lowest.
- **What is touched.** The surface below, wherever the object goes: floors, stairs, ramps, a table that comes up.
  Not counted are what belongs to the object itself (its children, all of its character), objects hidden from
  rendering, and materials that only glow or are a volume, as for [occluders](#occluders). `contact_with` names an object
  or a collection instead, which can be on any side: walls, the anvil under the hammer, the other billiard balls.
- **How loud.** In proportion to the speed at which the two come together: 6 dB per doubling. The fastest contact of
  the shot is at `gain_db`. Left and right foot, or several boxes, are separate sounds with a fastest contact each:
  give them the same `contact_speed` to compare them.
- **How often.** The object has to leave the surface before it can land again. A box that tumbles is heard on every
  side; a wheel that rolls makes no contacts.
- **Animated by hand or simulated**, both work. A foot that eases to the ground, as keyframes do by default, counts
  with its speed just before. Rigid bodies need not be baked.

The bake prints what it found (`touching Floor at 0.5 to 1 m/s`), and the scene file keeps it: the source is a
one-shot there, with `frame` and `frame_gain_db`. A sound that touches nothing in the shot is left out, with a
warning that says how close it came. Which contacts are found, how exactly, and what the limits are:
[model](../../research/models/contacts.md).

## Directed sounds

A voice, a horn, a loudspeaker: `forward_axis` says which way it faces, the cone how much is lost to the side and behind.
With `cone_size_m`, it gets duller instead of only quieter, because bass goes around things that are small against its
wavelength ([model](../../research/models/directivity.md)):

```python
tag.add_sound(head, "voice.wav", forward_axis="-Y",
              cone_inner_deg=20, cone_outer_deg=280, cone_outer_gain_db=-28, cone_size_m=0.175)
```

These are the values for somebody who talks, from a measurement of 15 people
([E29](../../research/experiments/E29-directivity.md)). For other things measure the object: the width of the loudspeaker's box,
of the horn's mouth. The outside level can then be low, −20 to −30 dB, since it holds for the highs only.

- Leave the size out for jets and rockets: their lows are the most directed part. Give intake and exhaust a sound each
  ([worked example](../race-film.md)).
- A room hears a sound that turns away: the [reverb](signal-model.md#reverb-send) gets what goes in all directions together, so the voice moves
  from the person into the room.

## Faster than sound

A jet, a rocket or a bullet that comes in faster than sound is not heard coming. Once its Mach cone has passed the camera, two sounds are there
at once: the flight away, and the approach backwards ([model](../../research/models/supersonic.md)). That follows from the
motion and needs no setting. The sonic boom does:

```python
tag.add_sound(jet, "jet.wav", ref_distance=30, boom_length_m=15)
```

- `boom_length_m` is the length of what flies: 15 for a fighter, 60 for an airliner. For a bullet use 2.5 times its length, 0.07 for
  one from a rifle ([E30](../../research/experiments/E30-faster-than-sound.md)). Length, speed and distance give the boom its strength and duration.
- A boom is two bangs with a rumble behind them. Those of a jet near the camera are really so close, 30 to 50 ms, that they are heard as
  one. People know the double bang of jets high up, so things of 5 m and longer get at least 0.12 s between them. `boom_gap_s` = 0 keeps to
  physics, a number sets the time. The report gives both (`boom_ms` and `boom_physical_ms`).
- `boom_db` sets its level against the engines. At `ref_distance` beside the source and `gain_db` 0 its shocks are about at full scale, and
  they fade by 4.5 dB per doubling of the distance, slower than other sounds.
- Every sound with a length makes a boom of its own: of several sounds on one jet, give it to one.
- Speeds above 3 times the speed of sound count as jumps until the scene's `teleport_speed` is raised.
- Where the picture needs to hear the approach, make sound faster than the source: `speed_of_sound` 1500. All delays get
  shorter with it, and Doppler weaker.

## Volume and pitch that change

`gain_prop` and `pitch_prop` name a number in the scene that changes over the shot, by keyframes or a driver:

```python
car["rpm"] = 1.0
car.keyframe_insert('["rpm"]', frame=1)
car["rpm"] = 1.8
car.keyframe_insert('["rpm"]', frame=60)
tag.add_sound(car, "engine.wav", pitch_prop="rpm", gain_prop="load")     # load: dB
```

- The name is that of a custom property or any data path (`pose.bones["throttle"]["rpm"]`,
  `modifiers["Wave"].height`). It is looked for on the object, its data, its parents and their data, in this
  order; for a sound [inside an instance](#tags-inside-instances) on the instancing object first, so that every copy can have
  its own.
- What every object has, such as `location[0]`, is found on the object itself; to use that of a parent, put a
  custom property with a driver on the parent.
- The volume adds to `gain_db`; −120 dB is silence for all purposes. The pitch multiplies `pitch`; values of 0 and
  below stand still, with a warning.
- The volume and pitch of a Speaker object can be keyframed or driven directly.
- For a sound that travels, both are those of the moment when it was made: an engine that revs up 340 m away is
  heard doing so a second later ([signal model](signal-model.md#animated-volume-and-pitch)).

## Scene settings: `scene["sfx_settings"]`

A dict on the scene. Missing keys take the default. Command-line `--set key=value` overrides it
(`--set sounds.key=value` a key of [single sounds](cli.md#changing-sounds)).

| Key | Default | Meaning |
|---|---|---|
| `samples_root` | `"//audio/samples/"` | Base for relative sample paths (bake). |
| `sample_rate` | 48000 | Output sample rate. |
| `speed_of_sound` | null | Propagation speed in m/s; null = that of air at `air_temperature_c` ([formula](signal-model.md#speed-of-sound)), 343 at 20 °C. |
| `doppler_factor` | 1.0 | 0 = no Doppler (constant delay), 1 = physical, >1 exaggerated. |
| `doppler_level` | 1.0 | Level change that goes with the Doppler shift: louder ahead of a moving source, quieter behind it ([formula](signal-model.md#level-of-moving-sources)). 1 = physical, 0 = off. A source whose Doppler is reduced gets less of it. |
| `air_absorption` | 1.0 | Scales the air absorption coefficient (ISO 9613-1); 0 = off. |
| `air_temperature_c` | 20.0 | Air temperature: for the absorption coefficient and the speed of sound. |
| `air_humidity_pct` | 50.0 | Relative humidity for the absorption coefficient. |
| `teleport_speed` | null | Speed (m/s) between two baked samples above which a source or the listener counts as teleported (no Doppler glide across the jump); null = 3 × `speed_of_sound`. A single step at the speed of sound or more, with less than half that speed before and after, is a jump too. |
| `channels` | `"stereo"` | What the file is for. `stereo`: a film, two channels. `5.1`, `7.1`: a film for loudspeakers around the listener ([signal-model.md](signal-model.md#surround), [how to use it](../usage.md#surround-51-71)). `ambisonic`: a 360° video or VR, the sound from all around in AmbiX ([signal-model.md](signal-model.md#ambisonics), [how to use it](../usage.md#360-videos)). The settings below from `panner` to `rear_gain_db`, for ears and screen, are for stereo; 5.1 and 7.1 follow `pan_reference` and `screen_edge_deg` too, and in all formats a source loses its direction within two `head_radius`. |
| `ambisonic_order` | 1 | With `channels = "ambisonic"`: how exactly directions are told, 1 to 7. The file has `(order + 1)²` channels: 4 with 1, all that YouTube plays; 16 with 3. |
| `panner` | `"hybrid"` | `amplitude`: level only. `hybrid`: level, arrival time and head shadow, for loudspeakers and headphones. `binaural`: the ears of a measured head, for [headphones](../usage.md#headphones) only; the settings below from `pan_law` to `head_shadow` (but `near_ild`) and the two of the rear have no effect then ([signal-model.md](signal-model.md#binaural)). |
| `hrtf` | null | With `panner = "binaural"`: a SOFA file (HRIR) with the ears to hear with, e.g. your own. null = the Neumann KU 100 dummy head that comes with SoundStage. Read by the render; needs `pip install 'soundstage[hrtf]'`, except in the Blender extension. |
| `pan_law` | `"sine"` | `sine` (φ = (λ+1)π/4) or `power` (g² = (1 ± λ)/2, softer at the sides, as Blender's speakers). |
| `pan_reference` | `"screen"` | `screen`: sources in the frame are panned to where a viewer sees them on the screen, through the lens (zooms move them); off-screen directions are stretched to the sides; distance, delay, Doppler and occlusion are unchanged ([signal-model.md](signal-model.md#panning)); needs a scene baked with format version 2, otherwise panning follows the camera with a warning. `camera`: direction relative to the camera, independent of the lens (as in games and Blender's speakers). |
| `screen_edge_deg` | 16.5 | With `pan_reference = "screen"`: the angle from the centre at which the viewer sees the left and right screen edges; the frame edge is panned to be heard there on loudspeakers at ±30°. 16.5° is a 16:9 screen at 3 picture heights (HD); about 25 for a large TV or close viewing, 29 at most. |
| `itd_scale` | 0.5 | Fraction of the physical interaural time difference used by `hybrid`. |
| `ild_limit_db` | 12.0 | Largest level difference between the channels from `hybrid`'s pan law for a source beyond arm's reach, reached at ±90°; sources in the frame keep their pan. Without it a source at the side is in one ear only, which is uncomfortable on headphones. null = no limit (as `amplitude`). |
| `near_ild` | 0.5 | How much the level difference of `hybrid` and `binaural` grows for sources beside the head within arm's reach (a whisper, an insect), from 0 (as for distant ones; 12 dB with `hybrid`) to 1 (that of a sphere: with `hybrid` 26 dB at 0.12 m; the default gives 19 dB there). `hybrid` needs `ild_limit_db` for it. |
| `head_shadow` | 0.5 | Strength of the head-shadow filter in `hybrid` (0 = off, 1 = full spherical-head model). |
| `head_radius` | 0.0875 m | Listener head radius. |
| `rear_cutoff_hz` | 6000 | Low-pass cutoff for a source directly behind the camera (`hybrid`). null = no low-pass; with `rear_gain_db = 0` as well, front and back sound the same. |
| `rear_gain_db` | −2.0 | Extra gain for a source directly behind the camera. |
| `master_gain_db` | 0.0 | Gain on the master sum. |
| `substeps` | 4 | Sub-frames per frame (bake). |
| `pad_seconds` | 3.0 | Padding before and after the shot (covers ~1 km of propagation; less for a source that approaches fast, because it was farther away when it made the sound; the bake warns and names the padding that is enough) (bake). What moves at full speed from the first frame on is [followed straight back](signal-model.md#before-the-first-frame) in it. |
| `listener` | null | Object name to use instead of the active camera (bake). |
| `quality` | `"standard"` | Fractional-delay interpolation: `standard` (2× oversampled, 6-point polynomial) or `high` (anti-aliased windowed sinc at the output rate: band-limits extreme Doppler; slightly slower below about 30 sources, 20–25 % faster above, [E15](../../research/experiments/E15-option-costs.md)). |
| `occlusion_gain_db` | −30.0 | Transmission: what passes *through* an obstacle at low frequencies. What comes around it adds to this ([model](../../research/models/occlusion.md)); −12 stands for thin walls and open windows. |
| `occlusion_cutoff_hz` | 1500 | Transmission low-pass: at this frequency a further 3 dB less passes through. |
| `occlusion_rate` | 10.0 | Visibility samples per second in the bake; 0 = no visibility (bake). |
| `occluder_min_size` | 2.0 m | Objects whose bounding-box diagonal is smaller do not occlude (bake). |
| `ground` | null | What the ground is made of: `snow`, `moss`, `soil`, `grass`, `gravel`, `dirt`, `asphalt`, `concrete`, `water`, or a flow resistivity in kPa·s/m². All wide, flat meshes then [reflect sound](#ground). null = only objects with `sfx_ground` do (bake). |
| `reverb` | null | Environment: an EFX preset name (`hangar`, `city`, `forest`, `spacestation_hall`, … 113 in all, `soundstage presets`) or an impulse-response file (WAV/FLAC, used as recorded). null = no reverb. |
| `reverb_send_db` | 0.0 | Send level of all sources (added to each source's `reverb_send_db`). |
| `reverb_room_rolloff` | null | Distance rolloff of the send (EFX); null = the preset's room rolloff (0 for nearly all presets). |
| `reverb_send_law` | `"power"` | `power`: a source feeds the reverb by its sound power, so that direct sound and reverb balance by the distance alone, and falls with distance by 60 dB per `c·T60` within the radius (Barron and Lee) and 6 dB per doubling beyond it, so thousands of distant sources do not fill the reverb. `revised`: the same fall, but every source is balanced with the reverb at its own `ref_distance` (a larger one makes it drier). `efx`: as `revised`, without the fall (constant reverberant level). |
| `reverb_critical_m` | null | For `power`: the distance at which the reverb is as loud as the direct sound; smaller = more reverb everywhere. null = the preset's (`soundstage presets`, column "balance m"; a third of it with `panner = "binaural"`); an impulse-response file is then used at the level it was recorded with. |
| `reverb_radius_m` | null | Radius of the listener's space for `power` and `revised`: within it the revised theory, beyond it spreading. null = `c·T60 / ln(1000)` (city streets 89 m, a hangar 499 m), where both fall equally fast; any other radius gives distant sources less reverb (smaller: a street in an open city; larger: one big hall around all sources). |
| `read_speakers` | true | Read Blender Speaker objects as sources (bake). |
| `instance_limit` | 32 | Per tagged object inside instances: keep at most this many instances, those that come closest to the camera; 0 = all (bake). |
| `detail_voices` | 64 | Far field: per group, at most this many sources (ranked by level per 4 s chunk) get the full processing chain; the others are rendered more cheaply in the far field (no ITD, head shadow or rear low-pass; air absorption by distance band). Lower (16) is faster, null renders every source in full ([signal-model.md](signal-model.md#far-field)). |
| `cull_db` | −40.0 | Culling budget: per group, sources whose summed energy stays this far below the group's are skipped where they do not matter (render: per 4 s chunk, judged on 0.4 s blocks; bake: their visibility rays, 20 dB further below). Lower (−60) is more exact, higher (−20) faster for previews; null = off. Read by the bake and the render ([signal-model.md](signal-model.md#culling)). |

Settings marked *(bake)* are used only by the bake; `render --set` on them changes nothing and
warns. Ranges and the full signal meaning: [signal-model.md](signal-model.md).

## Speaker objects

With `read_speakers` (default), every unmuted Speaker object in the view layer is a source, so a
scene can be set up by hand in Blender's UI without scripts ([tutorial](../tutorial.md)). Each
unmuted NLA sound strip is a trigger frame (Blender creates one, at the current frame, when a
speaker is added), so the speaker plays its sound once at each strip's start. The id is
`"<object name>:speaker"`.

| Speaker property | Tag key |
|---|---|
| sound (file; packed sounds are written to `<bake out>/sounds/`, and [formats the engine cannot read](cli.md#sound-files) are converted there) | `sample` |
| NLA sound strip starts | `frame` (`mode = "once"`) |
| volume | `gain_db` = 20 log₁₀(volume); keyframed or driven, it changes over the shot |
| pitch | `pitch`; likewise |
| distance reference / maximum (if set) | `ref_distance` / `max_distance` |
| attenuation | `rolloff` |
| scene → Audio → distance model | `distance_model` (inverse, linear, exponent, none; clamped or not alike) |
| cone inner / outer angle, outer cone volume | `cone_inner_deg` / `cone_outer_deg`, `cone_outer_gain_db` |
| mute | skipped, unless the custom property `sfx_muted` is false |

The speaker's −Z axis is its forward axis, as in Blender.

What a speaker has no field for is set with custom properties, on the speaker object or on its data
(the object's count more). They also override the mapping above:

| Custom property | Meaning |
|---|---|
| `sfx_loop` | true (or 1, the value of a new property in Blender): the sound repeats. With the first strip at or before the scene's first frame, or without a strip, it runs since before the shot; with a later strip it starts there, from the beginning of the file. |
| `sfx_<key>` | Any [key of an object tag](#object-tag-objsfx): `sfx_group`, `sfx_reverb_send_db`, `sfx_occlusion_mode`, `sfx_frame` … Values may be text, as in `--set` (`null`, `false`, `[1, 31, 61]`); switches also take 0 and 1. `sfx_mode` = `contact` makes it sound [at contacts](#sounds-at-contacts); its strips then count for nothing. |
| `sfx_speaker` | Several keys at once, for scripts: a dict, or the same as JSON text, e.g. `{"mode": "loop", "group": "engines"}`. A single `sfx_<key>` counts more. |

A property beginning with `sfx_` that is none of these fails the bake, with the closest name as a
suggestion.

Skipped with a warning: a speaker without a sound; one without a strip that is neither a loop nor
has `sfx_frame`. Not used, with a warning: `volume_min` and `volume_max`, repeat and scale of a
strip. A speaker that is hidden in renders is heard; muting leaves it out. Where Blender plays the finished
mix, its own rendition of the speakers must be silent: a speaker with `sfx_muted` = false is in the mix
although it is muted in Blender (the [extension](extension.md#the-mix-in-the-sequencer) sets that).

## Tags inside instances

Tagged objects inside collection instances and geometry-nodes instances become one source per
instance, with the instance's world transform. Ids: `"<instancer>/<object>:<index>"` for a
collection instance (an empty with `instance_type = COLLECTION`), `"<instancer>/<object>#<n>:<index>"`
for geometry-nodes and nested instances (`n` from the instance's persistent id). Per tagged object,
at most `instance_limit` instances are kept: those that come closest to the camera over the shot
(30 sampled frames); the bake warns when it drops some. A crowd of 500 instanced cars with an
engine tag thus gives the 32 nearest engines.

Instances are found at the scene's current frame (the frame the .blend was saved at, or the one a
`--run` script sets). An instance that geometry nodes generate only at other frames is not a
source; one that is not generated at some baked samples keeps its last position there, and the bake
warns.

## Occluders

Every rendered mesh object and mesh instance occludes by its oriented bounding box, or, when its
largest connected part (mesh island) fills less than half of that box (a merged mesh: a district of
buildings, brackets around a tower, a railing), by the boxes of its parts; boxes with a diagonal
below `occluder_min_size` drop out. Except:

- objects hidden from rendering (`hide_render`) or disabled in viewports. (Objects with sounds and cameras are
  followed even if they are disabled in viewports.)
- meshes whose materials only emit or pass light: volume-only materials (fog, haze) and surfaces
  built only from Emission, Transparent, Holdout, Add and Mix shaders (light beams, glows,
  holograms). Glass and every other surface occlude;
- text objects (a box over lettering closes the gaps between the letters);
- objects that travel with the listener (their position relative to the camera stays within their
  own size (at least 2 m) at the shot's first, middle and last frame while they move further than
  that): the camera's vehicle, a cockpit;
- for one source, any box that contains the listener or that source (the emitter's own body, the
  camera's cabin, a box of a merged mesh that is too coarse to tell), and any box that lies beyond
  both (the ground under both, a wall behind both: it reflects instead).

Objects that move between the shot's first, middle and last frame are tracked per sample. A custom
property `sfx_occluder` on the object, or on the collection that is instanced, overrides:

| `sfx_occluder` | Effect |
|---|---|
| missing | as above |
| `False` or `"off"` | never occludes: foliage, fences, nets, grilles, scaffolding and other open structures, helper meshes that render |
| `"mesh"` | uses the object's real triangles (arches, gates, L-shaped or hollow buildings: parts whose box closes an opening); static objects only |

## Ground

Sound also reaches the camera by way of the ground: with more weight over asphalt, duller over grass
([model](../../research/models/ground-reflection.md)). Nothing reflects until the scene says what is ground, in one of
two ways:

- the scene setting `ground` names the kind of ground for every rendered mesh object, mesh instance and surface of a
  curve that is at least 3.5 m wide, not higher than 0.45 of its width, and does not consist of materials that only emit
  or pass light: roads, fields, decks, flat roofs;
- the custom property `sfx_ground` on an object, or on the collection that is instanced, counts more, whatever the
  object's size and shape:

| `sfx_ground` | Effect |
|---|---|
| missing | as the scene setting says |
| a kind of ground, or its flow resistivity in kPa·s/m² | is ground of that kind |
| `False` or `"off"` | reflects nothing |

| Kind | kPa·s/m² | |
|---|---|---|
| `snow` | 12.5 | fresh snow |
| `moss` | 31.5 | moss, dense heather |
| `soil` | 80 | loose ground, a forest floor |
| `grass` | 200 | lawn, pasture |
| `gravel` | 500 | gravel, a trodden field |
| `dirt` | 2000 | a dirt road, a gravelled yard |
| `asphalt`, `concrete` | 20 000 | hard and dense |
| `water` | 200 000 | |

- Ten times per second the bake looks for the ground between each sound and the camera, where the sound would be
  reflected. On a landscape it takes the mean plane around that point.
- Objects hidden from rendering are no ground; objects disabled in viewports are. What makes the sound is not its own
  ground: the object, what is parented to it, and for a speaker the object that it is parented to. Ground may move, as
  the deck of a ship.
- The height above the ground decides what is heard. A sound comes from the origin of its object: on hard ground, one
  that lies in the ground is 6 dB louder than in the open. Put it where the sound is made (`offset`).
- Instances that geometry nodes scatter over the ground count if they do not move.

## Helper API (`soundstage/blender/tag.py`)

```python
add_sound(obj, sample, *, mode="loop", frame=None, **params) -> dict
    # Validate params against the table above, append the entry to obj["sfx"], return it.
get_sounds(obj) -> list[dict]
    # The object's entries as plain dicts.
clear_sounds(obj) -> None
set_scene_settings(scene=None, **settings) -> dict
    # Validate and merge into scene["sfx_settings"] (default: bpy.context.scene); return the result.
get_scene_settings(scene=None) -> dict
iter_tagged(scene=None) -> Iterator[tuple[Object, int, dict]]
    # All (object, index, entry) triples of the scene's objects, sorted by object name.
```

The helper imports only `bpy` and the standard library. Generator scripts add the folder printed by
`soundstage blender-path` (the checkout, or for a PyPI install a folder holding only the package) to
`sys.path` and import it; scripts run with `bake --run` import it directly:

```python
import sys
sys.path.insert(0, "/path/to/soundstage")
from soundstage.blender import tag

tag.set_scene_settings(doppler_factor=1.5, samples_root="//audio/samples/")
tag.add_sound(ship, "engine_hum.wav", gain_db=-6, ref_distance=20, group="engines",
              offset=(0, -12, 0))
tag.add_sound(ship, "flyby_whoosh.wav", mode="once", frame=212, ref_distance=30)
tag.add_sound(scene_root, "station_ambience.wav", spatial=False, gain_db=-20, group="ambience")
```

## Validation at bake time

- Unknown key, wrong type, value out of range → error naming object, entry index and key, and the
  closest known key.
- `mode="once"` without `frame` → error; a list of frames for a loop, or any for contacts → error.
- `frame_gain_db` with another number of levels than frames, or without `mode="once"` → error.
- `bone`, `contact_with`, `gain_prop` or `pitch_prop` naming something that is not there → error with the closest name.
- `distance_model="linear_clamped"` without `max_distance` → error; `max_distance` below
  `ref_distance` → error.
- `end_frame` before `frame` → error.
- Two sources with the same `id` → error.
- Sample file missing or unreadable → error; the files in `variants` as well.
- `--skip-invalid` turns errors into warnings and drops the entry.

Storage: lists of dicts are stored as ID property group arrays; checked in Blender 5.2 including
save and reload, `None` values and booleans. `obj["sfx"]` may also be the same list as JSON text, a
single dict without the list, or just the name of a sound file, as one types it into Blender's custom
properties: `"engine_hum.wav"` is a loop with all defaults.
