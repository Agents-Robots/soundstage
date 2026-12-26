# Tutorial: sound for a shot, on the command line

From an animation without sound to a file for the video editor. You need the animation (a .blend in
which something moves) and a sound file for the thing that moves; if you have none, SoundStage makes
one. No scripts: everything in Blender
is done with its own Speaker objects. With Blender 5.1 or newer there is also a
[panel in Blender](tutorial-extension.md), which needs no terminal.

The idea in one sentence: you put sounds where they belong in the scene, and SoundStage works out
what a microphone at the camera would record. Volume curves, pan curves and pitch bends are not
drawn by hand; they follow from the motion.

## 1. Install

You need Blender 4.5 LTS or newer and Python 3.11 or newer. On Linux and macOS, in a terminal:

```bash
python3 -m venv soundstage-env
soundstage-env/bin/pip install soundstage
source soundstage-env/bin/activate      # in each new terminal
soundstage --version
```

On Windows, in the Command Prompt:

```bat
py -m venv soundstage-env
soundstage-env\Scripts\pip install soundstage
soundstage-env\Scripts\activate
soundstage --version
```

No sound file at hand? `soundstage sounds` lists some to begin with, engines, footsteps, impacts, water and wind,
and makes the ones you name in the folder `starter_sounds`. They are computed, not recorded, and yours to use for
anything:

```bash
soundstage sounds engine
```

Nothing is installed in Blender. If SoundStage does not find your Blender later on, tell it where it is:
`--blender /path/to/blender`.

## 2. Put a sound on an object

Open the animation and go to its first frame. In Object Mode:

1. Select the object that makes the sound. **Shift+S → Cursor to Selected**.
2. **Shift+A → Speaker**. It appears at the cursor.
3. Shift-click the object, so that both are selected and the object is the active one. **Ctrl+P →
   Object**. The speaker now travels with it.
4. Select the speaker alone. In the Properties editor, tab **Object Data** (the loudspeaker symbol),
   open a sound file. Mono files are best for things in space; stereo files are mixed down.

Play the animation: the speaker should stay on its object.

## 3. Say how it plays

A speaker plays its sound **once**, from the frame you were on when you added it. That is right for
a bang or a door.

- **For an engine, a hum, a waterfall**, which sound all the time: tab **Object Properties** (the
  orange square) → Custom Properties → New. Click the gear symbol of the new property, change its
  name to `sfx_loop`, and confirm.
- **For a bang at a certain frame**: open the Nonlinear Animation editor and drag the speaker's
  sound strip to that frame. Duplicate the strip (Shift+D) for a sound that comes several times.

## 4. Say how loud it is

In the speaker's Object Data tab, panel **Distance**, set **Distance Reference**. It is the distance
in metres up to which the sound has its full volume; from there on, every doubling of the distance
takes 6 dB off. This is the setting that matters most:

| Sound | Distance Reference |
|---|---|
| watch, keyboard, footsteps | 0.5–2 m |
| voice, door, small engine | 1–5 m |
| car, large machine | 5–10 m |
| plane, ship, waterfall, explosion | 20–50 m |

Blender's own value is 1 m, too small for most things that are filmed from far away. **Volume** in
the panel **Sound** then sets the balance between the sounds.

## 5. Make the sound

Save the file. In a terminal, in its folder:

```bash
soundstage make shot.blend
```

```
following 1 sound source and the camera over frames 1 to 120 (5.0 s at 24 fps)
  Speaker:speaker: engine_hum.wav, loops all the time
wrote shot.wav: 5.00 s, frames 1-120, peak -1.37 dBFS, -16.0 LUFS (+4.6 dB to reach the loudness)
source           group  peak dBFS  audible frames  dist m
---------------  -----  ---------  --------------  -----------
Speaker:speaker  sfx    -1.37      120             14.02-42.39
report: shot.wav.soundstage/report.json
```

The first run takes some seconds longer than later ones: the engine is compiled for your processor.
`shot.wav` is as long as the shot and set to a loudness that suits online video. The table shows,
for every sound, its peak, how many frames it can be heard in, and its smallest and largest distance
to the camera. Read the lines that start with `warning:` or `hint:`, if there are any: they say what
is missing, which settings have no effect, and which sound will hardly be heard.

Your .blend is only read. For another file name or format: `-o sound/shot.mp3` (.wav, .flac, .mp3,
.ogg).

## 6. Hear it with the picture

Put `shot.wav` into your video editor, **starting at the first frame of the shot**. In Blender
itself: Video Editing workspace → Add → Sound, then set the strip's start to the scene's first
frame.

If the frames are rendered, SoundStage makes a video of both (it needs [ffmpeg](https://ffmpeg.org)):

```bash
soundstage preview shot.wav --frames renders/shot/
```

## 7. Give it a place

Outdoors in a field and in a hangar, the same engine sounds different. Choose an environment:

```bash
soundstage presets city                              # the environments with "city" in name or description
soundstage make shot.blend --set reverb=city_streets
```

Walls, houses and vehicles need no setup: a source that disappears behind a large object becomes
quieter and duller.

## 8. When it does not sound right

| What you hear | What to change |
|---|---|
| A sound is too quiet against the others | Distance Reference larger, or Volume higher. To try it first: `--gain Speaker=6` makes the speaker of that name 6 dB louder |
| It fades too fast as it moves away | Distance Reference larger, and Volume lower to match |
| The bang comes after the flash | That is the way of the sound: 343 m take one second. For a bang on the frame: custom property `sfx_sync_to_picture` on the speaker |
| The pitch bends too much as it passes | `--set doppler_factor=0.5` (0 = not at all) |
| Too much echo | `--set reverb_send_db=-6` |
| A sound is muffled although it is in view | An invisible or open object stands in the way (a helper mesh, a fence): custom property `sfx_occluder` with value 0 on that object |
| A car on a road sounds thin | Outdoors the road adds weight: custom property `sfx_ground` with the text `asphalt` on the road (`grass`, `gravel`, `snow` … for other ground) |
| It should come from everywhere (music, wind) | custom property `sfx_spatial` with value 0 on the speaker: no place, no distance |
| A click where the loop starts again | custom property `sfx_loop_crossfade` with value 0.5 (seconds) on the speaker |

What a change does can be measured as well as heard: `soundstage make shot.blend --plot` draws
distance, level, side, delay and pitch of every sound over the frames, into
`shot.wav.soundstage/plot.png`.

## Where to go next

- [Usage](usage.md): samples, occlusion and reverb in detail, separate files per group of sounds for
  mixing, scenes with thousands of sources
- [All settings of a sound](spec/tagging.md#object-tag-objsfx); each is available on a speaker as a
  custom property `sfx_<name>`
- [Sounds by script](usage.md#3-or-tag-objects-by-script), for scenes with many objects or scenes
  that are built by scripts
- [How a race film got its sound](race-film.md): one shot of a real film, with its numbers
- [What is computed, and how it was checked](../research/README.md)
