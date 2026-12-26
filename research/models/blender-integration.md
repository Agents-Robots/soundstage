# Blender integration: where sources come from

Two kinds of people put sound into a Blender scene: someone working by hand in the UI, and a
script or agent that builds or extends a scene. Both should end up with the same sources, and
neither should have to learn the other's way.

## What Blender users already do

- **Speaker objects** are Blender's own way to place sound (Add → Speaker; Blender manual, "Speaker
  Objects"). A speaker has a sound, volume, pitch, distance reference and maximum, attenuation, and
  a cone (inner/outer angle in degrees, outer volume); the scene's Audio panel sets the distance
  model, the speed of sound and the Doppler factor. **Timing lives in the NLA editor**: adding a
  sound creates a sound strip at the current frame, more strips make the speaker play again, and
  each strip plays the whole file regardless of its length. Spatial playback needs mono sounds
  (multichannel files are taken as already spatialized). The viewport plays speakers relative to the
  active camera, and `bpy.ops.sound.mixdown` renders them (E01 compared this baseline with the
  engine).
- **Community add-ons** build on Speakers rather than replacing them: *Speaker Overhaul* (automated
  sound design on top of speakers), *bmusic* (speaker tutorials and helpers), Verge3D's positional
  audio (speakers exported to the web). There is no established add-on for offline physical
  rendering; path-traced or binaural audio inside Blender is a recurring wish on Blender Artists.
- **Assets are instanced.** Vehicles, props and crowds come from asset collections placed as
  collection instances or scattered by geometry nodes; the instanced objects are not in the view
  layer themselves.
- **Game-audio vocabulary** is what sound designers bring: obstruction (direct path blocked, the
  room still reverberates the sound) versus occlusion (both blocked) from Wwise and FMOD;
  raycast and volumetric occlusion with frequency-dependent transmission from Steam Audio; reverb
  zones with named EFX/I3DL2 presets from OpenAL, FMOD and Unreal.

## Decisions

```mermaid
flowchart LR
    subgraph hand["by hand, in the UI"]
        PA["panel of the extension"]
        SP["Speaker objects<br/>sound, volume, cone, NLA strips"]
        OV["sfx_loop, sfx_group … (optional)<br/>one custom property per setting"]
    end
    subgraph script["scripts and agents"]
        TG["obj['sfx'] tags<br/>tag.add_sound(...)"]
        TI["tags inside instanced assets"]
    end
    PA -- "writes" --> TG
    PA -- "writes" --> SP
    SP --> M["one resolved source entry each<br/>(same schema, same defaults)"]
    OV --> M
    TG --> M
    TI --> M
    M --> SC["scene.json + scene.npz"]
    OC["sfx_occluder on objects<br/>or collections"] --> V["visibility in the bake"] --> SC
```

| Question | Choice | Alternatives and why not |
|---|---|---|
| Manual workflow | Read Speaker objects as sources ([ADR 0012](../../docs/adr/0012-speakers-and-instanced-tags-as-sources.md)) | Only a panel of our own: Speakers already have UI, viewport preview and tutorials, and a scene that has them should work as it is. Typing tag dictionaries into custom properties: error-prone. |
| Panel | An extension that writes the same tags, speaker fields and scene settings, and runs `soundstage make` ([ADR 0016](../../docs/adr/0016-extension-runs-the-command-line.md)) | None, as in the first versions: it kept Blender free of another thing to install, but a loop needed a custom property typed by name, and most of what the engine can do was out of reach without a script. A data model of its own: scenes made by hand and by script would drift apart. |
| Speaker timing | Each unmuted NLA sound strip is a trigger (`mode = once`) | Strip length as play length: Blender itself plays the whole file. Loops: Speakers cannot express them; the custom property `sfx_loop` does. |
| Speaker parameters | Mapped one to one (volume → dB, distances, attenuation, cone, scene distance model) | Own defaults: a scene that already sounds right in Blender's preview should keep its levels and distances. |
| What Speakers cannot say | One custom property per tag key, `sfx_<key>`, and `sfx_loop` | A dict of tag keys in one property (`sfx_speaker`, the first form, still read): by hand it is JSON typed into a text field, and Blender creates a new property as a number. Separate tag on another object: the speaker's position and the tag would drift apart. |
| Instanced assets | One source per instance, at most 32 per tagged object, nearest to the camera | All instances: a 500-car traffic system renders 500 engines. Only the asset: no sound from instances at all. |
| Occluders | Everything rendered and large, opt out with `sfx_occluder = False`, opt in to real geometry with `"mesh"` | Opt in per object: scenes would be silent behind buildings until someone marks them all. Real geometry by default: billions of instanced triangles ([E11](../experiments/E11-blender-raycast.md)). |
| Vocabulary | Obstruction/occlusion modes, EFX preset names, OpenAL distance models and cones | Own terms: neither users nor agents would know them. |

## For agents

Agents work from scripts and numbers: `soundstage scan` (what moves, what is near the camera),
tags through `tag.add_sound` in a tagging script applied with `bake --run` (the .blend stays
untouched), `render --report --plot` to check levels, distances, visibility and playback rates
without listening. Speakers are read as well, so an agent extending a hand-made scene keeps the
user's speakers and adds tags beside them. [docs/agent-guide.md](../../docs/agent-guide.md) has the
procedure, [docs/scene-builder-guide.md](../../docs/scene-builder-guide.md) the conventions for
scripts that build scenes.

## Blender API notes (5.2)

Found while building the bake; they matter for anything that walks a large scene headless.

- **`view_layer.objects` is synced lazily.** Objects that a `--run` script has just created and linked
  into a collection are missing from it until the depsgraph is evaluated (`view_layer.update()`).
  The bake decides view-layer membership by walking the layer collections (skipping excluded ones),
  which are up to date immediately.
- **`DepsgraphObjectInstance.object` leaks** about 125 bytes per read (measured: 25 MB per 20 walks
  over 10 000 instances; `parent`, `persistent_id`, `matrix_world`, `random_id`, `instance_object`
  do not leak). A bake that walks 52 000 instances at every visibility sample grew by 7 GB over a
  two-minute shot. Per-sample walks identify instances by instancer name and `persistent_id` only;
  `inst.object` is read once, when the sources and occluders are set up.
- **`frame_set` costs time per object in the view layer, moving or not**: 0.7 ms with 1 000 objects,
  35 ms with 16 000 ([E15](../experiments/E15-option-costs.md)), so a 60 s bake of a city spent
  minutes evaluating static buildings. Objects with `hide_viewport` are left out of the depsgraph
  that `frame_set` evaluates (38.8 → 0.9 ms with 16 000 objects). While it samples, the bake hides
  every object that nothing it reads depends on: it keeps the sources, instancers, cameras, the
  listener, the moving occluders and what they reference (`bpy.data.user_map`), and the objects that
  take part in physics (cloth, collision, force fields and rigid bodies act without a reference); it
  shows the others again afterwards (#28). References are not followed through the scene, which
  references every object: in the test city 2561 vehicles have drivers that read
  `scene.render.fps`. Blender still evaluates a hidden object that a visible one depends on (parent,
  constraint target, driver target, an object read by geometry nodes): in the tests, hiding those
  too changed nothing; following the references keeps the bake from relying on that.
- **Instance structs are only valid during the iteration**: copy matrices and names out while
  iterating; touching an instance afterwards raises `ReferenceError`.
- **Geometry-nodes instances come and go with the frame** (a point deleted, a count animated): the
  bake finds instances at the scene's current frame and looks them up by persistent id at every
  sample; one that is missing at a sample keeps its last position there.
- **An object whose geometry nodes output several geometry types** (for example mesh plus curves) is
  listed once as itself and again as an instance of itself (`inst.parent.original == inst.object.original`);
  the bake skips such self-instances, or a tagged object would give two sources.
- **`scene.ray_cast`** builds each object's BVH on the first call (0.55 s on a 24 000-object city),
  then costs 44 ms per ray there; it does see geometry-nodes instances. A `mathutils.bvhtree.BVHTree`
  over boxes costs about 5 µs per ray ([E11](../experiments/E11-blender-raycast.md)).
- **Materials tell what is solid**: a volume-only material (fog, haze) or a surface made only of
  Emission/Transparent shaders (light beams, holograms) is not something sound bounces off; the
  occluder snapshot reads the material output's linked inputs.
- **New keys are Bezier in a script**: `keyframe_insert` ignores the preference for new keys
  (`preferences.edit.keyframe_new_interpolation_type`) in background mode (5.3), so two keys ease
  in and out and a source meant to pass at 34.3 m/s peaks at about 1.5 times that, with the Doppler
  shift to match. Set the interpolation on the inserted key itself, through
  `bpy_extras.anim_utils.action_get_channelbag_for_slot(...).fcurves`, as `examples/flyby.py` and
  `examples/showcase/build.py` do, and check the speed from `matrix_world` per frame.

## Notes from the extension (5.1 to 5.3)

Found while building the panel and the render from within Blender.

- **Wheels are unpacked for all extensions together**, into `extensions/.local/lib/python3.13/site-packages`
  of the user folder. Installing the same version again keeps the old wheel: for a test, remove the extension
  first. `permissions` texts in the manifest hold at most 64 characters.
- **`BLENDER_USER_RESOURCES` must name a folder that exists.** Otherwise Blender silently takes the user's own
  folder, with their add-ons and preferences.
- **numpy is Blender's own** and must not be among the wheels; the others must accept its version.
- **Heavy libraries stay out of Blender's process.** The render runs Blender's Python as a program of its own
  with the extension's `site-packages` on its path: an error or a full memory there does not take the
  user's scene along, it can be cancelled, and the window stays responsive.
- **A sound strip plays its file at the file's level** (volume 1): the mixdown of a scene with only the
  mix in it equals the mix, sample for sample. Speakers in the scene are mixed in, so they are muted.
- **A sound file that is being played is open.** On Windows it cannot be replaced then. The strip's sound is held
  in memory (`use_memory_cache`), and `sound.reload()` takes the new content.
- **Each workspace has its own `sequencer_scene`**, empty in a new file, and no strip is seen or heard in the
  sequencer until it is set.
- **Custom properties written from a timer do not redraw the panel**; `region.tag_redraw()` does.
- **New custom properties on a library override are lost when the file is saved**, without a message.
- **The texts of a dynamic enum must stay referenced in Python**, or the menu shows garbage: the list
  that the `items` callback returns is kept in a module variable.
- **A file dropped on the 3D view** goes to an operator through `bpy.types.FileHandler`; which object lies
  under the pointer is found with a ray cast from the pointer's position.
- **A window can be tested without a display**: `xvfb-run`, `--gpu-backend opengl` and a timer that calls the
  operators; software OpenGL draws the interface (`tools/make_tutorial_images.py`).

## Verification

- `tests/test_extension.py`: the zip installed into an empty user folder; a scene made with the panel's
  operators gives the same mix as the command line; values written and read back for every key of the schema;
  strip, speakers and result after a render, a second one and a removal.
- `tests/test_blender_sources.py`: a Speaker (volume 0.5, reference distance 2 m, one strip at frame
  10) renders the same level (within 0.01 dB) as a tagged empty with the equivalent tag; a tagged
  object inside three collection instances and two geometry-nodes instances gives five sources at
  the right positions (instance offset included); `instance_limit = 2` keeps the two nearest; an
  object whose geometry nodes add a curve is not counted again as an instance of itself; an instance
  that geometry nodes stop generating halfway through the shot keeps its last position, with a
  warning.
- `tests/test_blender_occlusion.py`: occluder rules (own box, small objects, moving objects and
  instances, ground and barriers).

## References

- Blender Manual, "Speaker Objects" (render/output/audio/speaker.html), versions 4.4 to 5.0.
- neXyon (audaspace author), GSoC 2011 "3D Audio: Speaker Objects" (Blender wiki).
- Speaker Overhaul (Superhive market); Verge3D 4.8 release notes (positional speakers); Blender
  Artists thread "Path traced and binaural audio for Blender".
- Audiokinetic Wwise: obstruction and occlusion; Valve Steam Audio: occlusion modes and transmission.
