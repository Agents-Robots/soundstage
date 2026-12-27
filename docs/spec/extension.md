# The Blender extension

A tab **SoundStage** in the sidebar of the 3D view (key N). It puts sounds on objects, sets the
environment, renders the mix in the background and lays it into the video sequencer. First steps:
[tutorial](../tutorial-extension.md). Why it is built this way:
[ADR 0016](../adr/0016-extension-runs-the-command-line.md).

It is an editor for the same data that scripts write, and its render is
[`soundstage make`](cli.md#soundstage-make): a file made in the panel gives the same mix on the command line,
and the other way round.

## What it runs on

| | |
|---|---|
| Blender | 5.1 and newer. (numpy in Blender 4.5 and 5.0 corrupts memory when its linear algebra runs on several threads; for these versions there is the command line.) Blender needs its own Python program, which the builds from blender.org have. |
| Systems | Linux x64, Windows x64, macOS on Apple processors; one zip for each |
| Contents | `soundstage` itself and the packages of the engine, as wheels. numpy is Blender's own. |
| Network | none: nothing is fetched and nothing is sent |
| Files | reads the sounds of the scene; writes the mix, the folder `<mix>.soundstage` beside it (scene file and report, as `make` does), [starter sounds](cli.md#soundstage-sounds) that are chosen into the folder `starter_sounds` beside the .blend, a temporary copy of the .blend, and the engine's compiled code in the extension's own folder |

## Where the settings are

The panel holds no values of its own. Reading and writing goes to where the engine reads:

| In the panel | Stored in |
|---|---|
| a sound of an object | an entry of the tag `obj["sfx"]` ([tagging](tagging.md#object-tag-objsfx)) |
| the sound of a Speaker object | the speaker's own field, if it has one that can hold the value; else the custom property `sfx_<key>` ([speakers](tagging.md#speaker-objects)). A gain above 0 dB, for example, exceeds a speaker's volume and becomes `sfx_gain_db`. |
| Environment, Sources and Precision | `scene["sfx_settings"]` ([scene settings](tagging.md#scene-settings-scenesfx_settings)) |
| Blocks Sound | the custom property `sfx_occluder` of the object |
| Ground of the selected object | the custom property `sfx_ground` of the object |
| Output, Loudness, Into the Sequencer, One File per Group, Preview Range Only | the extension's own properties of the scene; on the command line they are options |

- A setting that was never touched is not stored and shows the engine's default. A setting that can
  be off has a switch in front of it.
- Every setting of the engine has a place in the panels; its tooltip names its key. Names, tooltips
  and usual ranges come from `soundstage/blender/labels.py`.
- A change of one setting adapts another that would no longer fit: a full-volume distance beyond the
  maximum distance moves the maximum along; a sound that is switched to *At Frames* starts at the
  current frame, and one that is switched to *At Contacts* loses its frames, which the bake then finds.
- A volume or pitch that changes needs a number in the scene that can be keyframed. *Changes over Time* has a
  button that makes one, a custom property on the object, and shows its field; for the volume and pitch of a
  Speaker object, Blender's own fields take the keyframes.
- Paths of sounds are stored relative to the .blend (`//`) when the file has been saved and the
  sound is on the same drive.
- An object that is linked from another file cannot be changed, and one with a library override
  loses new custom properties when the file is saved. A sound for such an object is put on an empty
  that is its child.

What an invalid value is, is decided by the engine; the panel shows the engine's message in the
panel's words.

## The panels

**Sound of the Object**: the sounds of the selected object. *Add Sound* takes one or several files
and asks how they play and how loud the source is, as a distance; without a selection it makes an
empty at the 3D cursor. A sound plays as a loop, at frames, or at contacts; only for contacts are there the field
*Touches*, below it what the last render found, and the sub-panel *Contacts*, and only where there is an armature the
field *Bone*. *Ambience* adds a
sound without a place. *Starter Sounds* is a menu of sounds that the extension makes itself
([the list](cli.md#soundstage-sounds)), for a scene without sound files. A choice from it sets how the sound plays, its
distance and its variation as well; wind and rain become ambiences; the file must have been saved once, because the
sounds are put beside it. A sound file dropped on an object in the 3D view does the same as *Add Sound*. Under the distance stands what the camera hears at the current
frame: distance, change of level, delay. It is worked out from the distance alone; cones, obstacles
and motion are not in it.

**Sounds in the Scene**: all objects with sounds, to select and to mute.

**Environment**: the reverb environments by plain names in groups, a search over names and descriptions, or an impulse response. Settings of
air, obstacles, listener and format are in its sub-panels: *Format* makes the mix for a film in stereo, for a film on loudspeakers [around
the listener](../usage.md#surround-51-71) (5.1, 7.1) or for a [360° video](../usage.md#360-videos), and the settings that have no effect
with it are greyed out; *Ears* `Headphones Only` makes one for [headphones](../usage.md#headphones), and shows the field for a head of one's
own.

**Render Sound**: the button, its progress, and the result with warnings (red) and hints. After a render there is a
second button, *Render with Last Motion*, for when only the sounds have changed
([`--keep-motion`](cli.md#keeping-the-motion)).

## The render

1. The file must have been saved once, because the mix is written beside it; unsaved changes are
   part of the render. *Render Sound* saves a copy of the scene as it stands into Blender's temporary
   folder and starts `soundstage make` on it as a program of its own, with Blender's Python. Relative
   paths count from the original file.
2. Blender stays usable. The bake runs in a second Blender in the background; both can be cancelled.
   Opening another file or quitting Blender stops them.
3. The output is `<name of the .blend>.wav`, with the scene's name added if the file has several
   scenes, or the file named under *Output* (.wav, .flac, .mp3, .ogg). A file that is not an earlier
   mix is never overwritten.
4. The scripts and drivers of the file run in the bake if they were allowed to run in Blender.

In a Blender without a window (`blender -b`), `bpy.ops.soundstage.render()` returns when the mix is
finished.

The engine compiles its inner loops for the processor once, on the first render after an
installation; this is why the first one takes longer.

## The mix in the sequencer

With *Into the Sequencer* on, the finished mix is a sound strip in the video sequencer of the scene.
Blender then plays it with the animation in every editor, and writes it into rendered videos if an
audio codec is set (*Write Sound into the Video* does that). The strip plays the file at its own
level: without other strips, a mixdown of the scene is the mix, sample for sample.

- The strip starts at the first frame of the mix, on the lowest channel that is free there, and
  carries the custom property `soundstage_mix`. There is one per scene; a further render replaces its
  content.
- Each workspace of Blender chooses the scene that its sequencer shows, and has none at first. Where none is
  chosen, it becomes the scene of the mix.
- What was changed on the strip stays: name, channel, volume and mute always; cuts, fades and
  modifiers as long as the mix has the same length and start.
- The scene's speakers would be heard twice, in the mix and by themselves. They are therefore muted in
  Blender, and `sfx_muted = False` on the speaker's data says that they are still in the mix. A
  speaker that was muted before stays out of both. *Remove Mix from the Sequencer* takes the strip out
  and gives the speakers back as they were.
- The strip has no part in the bake and does not change rendered pictures.
- A mix in 5.1 or 7.1 or for a 360° video stays a file and is not put in the sequencer, which would play it in stereo or take the
  channels of a 360° mix for loudspeakers. If the strip was playing that same file
  before, as stereo, it is taken out and the speakers are given back.

## Building it

```bash
python tools/build_extension.py                       # out/extension/soundstage-<version>-<system>.zip, all systems
python tools/build_extension.py --platform linux-x64  # one of them
python tools/build_extension.py --lock                # write the hashes anew after a change of versions
```

`extension/` holds the sources: the modules, a template of the manifest, and `wheels.txt` with the
versions and hashes of the packages. The script builds the wheel of `soundstage` from the repository,
fetches the others from PyPI once, and has Blender validate and pack each zip. The version is that of
`soundstage`.

| Module | Responsibility |
|---|---|
| `access.py` | Reads and writes the settings of sounds and scenes where the engine reads them |
| `props.py` | One Blender property per key, made from the schema and its labels; the settings of a render |
| `panels.py` | The tab: which setting stands where, as data; what a render says |
| `operators.py` | The buttons: adding, copying, muting, environments, render |
| `job.py` | A render in the background: its program, progress and end |
| `place.py` | The mix as a strip in the sequencer |

`tests/test_extension.py` installs the zip into a user folder of its own and compares the panel with
the command line.
