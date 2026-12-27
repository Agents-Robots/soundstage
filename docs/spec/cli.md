# Spec: command-line interface and outputs

One entry point, `soundstage`, with subcommands; `python -m soundstage` is the same. Exit code 0 on
success, 1 on errors (bad input, missing files), 2 on usage errors and without a command. Warnings
and hints go to stderr and into the report ([below](#warnings-and-hints)); they never change the
exit code, except that warnings do with `--strict`. `--version` prints the version,
`<command> --help` a command's options.

`soundstage make` is the whole way from a .blend to a sound file. `scan`, `bake`, `inspect` and
`render` are its steps, for control over each and for rendering again without Blender.

`make`, `scan` and `bake` run Blender 4.5 LTS or newer, found as `--blender PATH`, else
`$SOUNDSTAGE_BLENDER`, else `blender` on `PATH`, else in the usual places of the system (macOS:
`Applications`; Windows: `Program Files\Blender Foundation`, the newest version; Linux: the snap).
They start
`blender -b <file.blend> --factory-startup -y --python-exit-code 1 --python soundstage/blender/<script>.py -- ...`
and print what the script says about the scene; `--verbose` adds counts and timings of its steps.
Blender's own output is shown when a run fails without a reason of the script's. The scripts also
work when run that way directly: they mark their lines with `[soundstage]`, `[soundstage.detail]`
and `[soundstage.progress]`.

`-y` lets the scripts and Python drivers inside the .blend run, which many rigs need. For a file from a
stranger, `--no-scripts` starts Blender with `-Y` instead: they do not run.

The progress is one line that is written over, and only on a terminal. For a program that runs
SoundStage and shows the progress itself, the environment variable `SOUNDSTAGE_PROGRESS=1` prints each
step as a line of its own, `progress: <text>`.

`--run SCRIPT.py` (repeatable) runs a script inside Blender before scanning or baking, in the same
session; nothing is saved to the .blend. This is how tags are applied to an existing animation
without modifying it, and how scenes built from scripts are rebuilt (NFR-1). A script may end in
`sys.exit()` or `sys.exit(0)`; any other exit stops the command with an error.

## `soundstage make`

```
soundstage make <file.blend>
    [-o <output>]            .wav, .flac, .mp3 or .ogg (default: the .blend's name with .wav, next to it)
    [--loudness LUFS|off]    loudness of the result (default -16); off: the level as it comes from the scene
    [--set KEY=VALUE ...]    scene settings, for example reverb=forest, or
                             parameters of single sounds: 'Fan*.ref_distance=5'  (see Changing sounds)
    [--gain SOUNDS=DB ...]   single sounds louder or quieter by so much: 'Fan*=-6'
    [--keep-motion]          only the sounds have changed: movements from the last time  (see Keeping the motion)
    [--frames A-B] [--scene NAME] [--run SCRIPT.py ...] [--skip-invalid] [--copy-of FILE]                as for bake
    [--blender PATH] [--no-scripts] [--verbose]
    [--stems] [--pcm24] [--strict]                                                                       as for render
    [--plot]                 also draw distance, level, side, delay and pitch over the shot
```

Bakes, renders and masters: `bake`, then `render --normalize -16 --limit -1 --report`. −16 LUFS lies
between online video (about −14) and broadcast (−23). With `--loudness off` the mix keeps the
scene's own level and only the limiter (−1 dBTP) works on it.

The files in between stay in `<output>.soundstage/` beside the output (`shot.wav` →
`shot.wav.soundstage/`): `scene.json`, `scene.npz`, `sounds/` (converted and packed sounds),
`report.json` and, with `--plot`, `plot.png`. `soundstage render shot.wav.soundstage -o …` renders the
shot again with other settings, without Blender; `preview` finds first frame and frame rate there.

A scene without sounds is an error here, and the message says what to do. An output or stem that one
of the scene's sounds is read from is refused, and so is the default output name if a file of that name
exists that no earlier `make` wrote.

## Changing sounds

`make`, `bake` and `render` can change single sounds without touching the .blend:

```
--set SOUNDS.KEY=VALUE       give a parameter another value       (make, bake, render)
--gain SOUNDS=DB             add decibels to the level they have  (make, render)
```

`KEY` is any [key of an object tag](tagging.md#object-tag-objsfx), for Speaker objects too, and `SOUNDS`
says which sounds are meant, as it does for `--solo` and `--mute` of a render:

| `SOUNDS` | Which |
|---|---|
| `Fan` | those of the object `Fan`; inside an instance `Instancer/Fan` |
| `Ship:0` | the one with this id, as reports and `inspect` list it |
| `group:engines` | the group |
| `Fan*`, `group:eng*`, `*` | `*` stands for any characters, `?` for one, `[12]` for one of these; in quotes, or the shell takes them for file names |

```
soundstage make shot.blend --gain 'Fan*=-6' --gain Bell=3
soundstage make shot.blend --set Bell.muted=false --set '*.doppler=0.5'
soundstage render shot.wav.soundstage -o try.wav --set 'group:engines.sample=other_engine.wav' --normalize -16 --limit -1
```

- `--set` replaces a value, and of several for the same sound the last one counts. `--gain` adds to the level
  that this leaves, and several add up. The value is written as in a tag: `null`, `false`,
  `[1, 31, 61]`, text without quotes. A sound file that exists as seen from the current folder is that one;
  other names are looked up as in the scene.
- A `--set` of `bake` or `make` goes into the scene file, as if the scene said so, and later renders keep it.
  One of `render`, and a `--gain`, hold for this output alone.
- A render refuses what is already worked out in the scene file: `id`, `bone`, `offset`, `forward_axis`,
  `occlusion_radius`, `gain_prop`, `pitch_prop`, the keys of contacts, `mode=contact`, `spatial=true` for a
  sound baked without a place, `occlusion=true` for one baked without it. Give these to `make` or `bake`.
- A pattern that names no sound is a warning. The report lists what was changed (`changes`) and the level that
  every sound has after it (`gain_db`).
- The bake leaves out visibility rays of sounds that lie far below the rest of their group
  ([culling](signal-model.md#culling)) and fills the gaps by interpolation. A sound that a render raises by
  20 dB or more, or that it solos, may have been one of them and then goes behind objects less exactly;
  with the change given to `make` or `bake`, or baked with `cull_db=null`, it does not.

## Keeping the motion

Following the motion of a shot is most of a bake. When only the sounds of a scene have changed since then,
`--keep-motion` takes the result of that from the scene file that the last `make` (or `bake`) left in the same
place, and reads just the sounds and settings from the .blend:

```
soundstage make shot.blend --keep-motion
```

| Kept | Read again |
|---|---|
| positions and directions, the camera, obstacles, the ground, keyframed volume and pitch, contacts with their speeds, the results of physics | which sounds there are and all their parameters, `contact_level` and `contact_speed` among them; the scene settings |

- What the kept part depends on is compared, as far as it can be read without following the motion: frames, frame
  rate, `substeps` and `pad_seconds`, unit scale, Blender's version, the speed of sound, the settings `listener`,
  `occlusion_rate`, `occluder_min_size`, `ground`, `cull_db` and `detail_voices`; per sound its object, `bone`, `offset`,
  `forward_axis`, `occlusion_radius`, where its volume and pitch come from, and what it touches and how. If one of them
  has changed, or a sound is new, the motion is followed again and a hint says why.
- **Something that moves in another way than before is not noticed**, nor a moved wall, another `sfx_ground`, another lens or
  different values of keyframes on the volume. This is what the option says: only the sounds have changed.
- A sound that was muted meanwhile keeps its place in the scene file and can come back.
- The levels that decide which visibility rays are left out ([above](#changing-sounds)) are those of the
  bake that followed the motion.

## Warnings and hints

A **warning** says that something is wrong or was ignored: a speaker without a sound, a setting that
has no effect, a source that is never heard. A **hint** is advice on a result that is correct as it
stands: sources far below the others, a quiet mix. Both are printed (`warning: …`, `hint: …`) and
stand in the report. `--strict` makes warnings an error (exit 1), not hints.

Warnings:

- of the bake (kept in `scene.json`): speakers without a sound or a strip, and what of a speaker is
  not read (a strip's repeat and scale, volume limits); invalid sounds
  dropped by `--skip-invalid`; more instances of a tagged object than `instance_limit`; sounds
  [at contacts](tagging.md#sounds-at-contacts) that touch nothing in the shot, or only more slowly than
  `contact_min_speed`, with how close they came (left out); an animated pitch below 0; padding
  shorter than the way of the sound at the start of the shot;
- of the options: bake settings given to `render --set`; names in `--set`, `--gain`, `--solo` and `--mute`
  that [no sound has](#changing-sounds);
- of the render: an empty `--solo`/`--mute` selection; a group named `reverb`, which shares the
  reverb's stem; sound emitted before the baked range; playback rate clamped (an approach near the speed of
  sound); settings that have no effect together (`hrtf` without `panner=binaural`, `reverb_critical_m` with another
  `reverb_send_law`); a camera without a picture frame, such as a panoramic one, in a stereo mix whose directions follow the
  screen; samples that are not finite numbers (replaced by silence) and a master peak above +20
  dBFS, which point to a damaged file or a render that diverged;
- `<source>: never audible (peak below -60 dBFS in every frame): <reason>`, after normalization. The
  reason is what takes the most: the distance (with the closest one and `ref_distance`), a
  `max_distance` that is never reached, the gain, a quiet or silent file, hidden all the time, or
  outside the rendered frames. Not for sources that culling skipped entirely (they count in
  `culling`), nor for sources of another part of the shot with `--frames`;
- samples above full scale that the output's format cuts off (all but 32-bit float WAV).

Hints:

| Hint | When |
|---|---|
| a speaker plays its sound once and is silent for the rest of the shot | its only sound starts with the shot and ends more than 1 s before it |
| a speaker is hidden in renders and heard all the same | – |
| sound strips in the video sequencer are not in this mix | the scene has unmuted ones, other than its own mix (custom property `soundstage_mix` on the strip) |
| *n* of *m* sources will hardly be heard | their peak is more than 40 dB below the loudest source's |
| *n* sources are faster than sound | for those without `boom_length_m`: their speed, the frames at which their Mach cones pass the camera, how to add the [sonic boom](signal-model.md#sonic-boom), and the `speed_of_sound` that makes them slower than sound |
| the two bangs of its sonic boom are *n* ms apart | they were set apart to be heard as two (`boom_gap_s` null), and would be closer at that distance |
| the reverb is louder than the direct sound | by more than 10 dB (`--report`, `make`); names the `reverb_send_db` that makes them equal |
| the mix is quiet | below −35 LUFS, or a peak below −50 dBFS where there is no loudness; not after normalization |
| the mix peaks above 0 dBFS | in a 32-bit float WAV, which keeps it |
| the loudness cannot be measured | `--normalize` on a mix under 0.4 s or next to silent (peak below −120 dBFS), which stays as it is |
| the mix is not at the loudness asked for | the limiter holds it more than 0.5 LU below |
| the limiter takes *n* dB off | more than 6 dB |

## Sound files

**Output.** The name decides the format:

| Name | Format |
|---|---|
| `.wav` | 32-bit float; with `--pcm24` 24-bit with TPDF dither. Any number of channels; above 4 GB as RF64, the same file with 64-bit sizes |
| `.flac` | 24-bit with TPDF dither; up to 8 channels |
| `.mp3` | stereo only, 320 kb/s (at 32 kHz and above); the scene's `sample_rate` must be one that MP3 has (48000 at most) |
| `.ogg` | stereo only, Vorbis, about 370 kb/s for noise |

With `channels=5.1` or `7.1` the file has 6 or 8 [channels](signal-model.md#surround), for loudspeakers [around the
listener](../usage.md#surround-51-71); a WAV file says in its channel mask which is which. With `channels=ambisonic` it has
`(ambisonic_order + 1)²` [channels](signal-model.md#ambisonics), for a [360° video](../usage.md#360-videos). Every format holds exactly as
many samples as the shot is long, and starts with the first frame. Only the float WAV keeps samples above full scale. WAV, FLAC and MP3
files are byte-identical from run to run on the same machine; an OGG file has a random stream number (its sound is the same).

**Input.** The engine reads WAV, FLAC, OGG, Opus, MP3, AIFF, AU, CAF, W64 and RF64. Anything else that Blender can read (M4A
and other AAC, WMA, the sound of video files) is converted by the bake: a 32-bit float WAV in
`<dir>/sounds/`, with the timing that `ffmpeg -i` gives.

## `soundstage scan`

Lists what in a shot could make sound.

```
soundstage scan <file.blend>
    [--out scan.json]        keep the full JSON (otherwise only the tables are printed)
    [--frames A-B]           default: scene frame range
    [--samples N]            frames sampled evenly over the shot (default 60)
    [--max-static N]         static objects in the JSON (default 30)
    [--limit N]              rows per printed table (default 25)
    [--run SCRIPT.py ...]
    [--scene NAME]           default: the file's active scene
    [--blender PATH] [--verbose]
```

JSON content: `blend_file`, `scene`, `fps`, `frame_start`, `frame_end`, `duration_s`,
`scale_length`, `cameras` (name, first/last sampled frame active), `camera_path` (start, end,
length, max speed), `counts`, `moving` (per object: `name`, `type`, `parent`, `collections`,
`dimensions_m`, `hide_render`, `distance_m` [min, max] to the camera, `closest_frame`,
`side_at_closest` (front/behind, left/right), `path_length_m`, `max_speed_m_s`, `moving_frames`,
`moves_with_camera`, `keyframes`), `static_near` (same fields without motion, nearest first),
`scene_settings`, `tagged` (existing tags), `speakers` (Speaker objects: `name`, `sound`, `packed`,
`strip_frames`, `muted`, `volume`, `overrides` from their `sfx_` properties), `instanced_tags`
(tagged objects reached through instances, with the number of instances). Distances in metres;
speeds are estimates from the sampled frames.

## `soundstage bake`

Runs Blender headless on a .blend and writes the scene file.

```
soundstage bake <file.blend> --out <dir>
    [--frames A-B]           default: scene frame range
    [--substeps N]           default: scene setting (4)
    [--pad SECONDS]          default: scene setting (3.0)
    [--run SCRIPT.py ...]    tagging or generator scripts to run first
    [--set KEY=VALUE ...]    scene settings for this bake; they win over the scene's own.
                             SOUNDS.KEY=VALUE for single sounds  (see Changing sounds)
    [--skip-invalid]         drop invalid tags with a warning instead of failing
    [--copy-of FILE]         the .blend that this one is a copy of
    [--keep-motion]          take the movements from the scene file in <dir>  (see Keeping the motion)
    [--blender PATH] [--verbose]
    [--scene NAME]           default: the file's active scene
```

Writes `<dir>/scene.json`, `<dir>/scene.npz` (and `<dir>/sounds/` for packed and converted sounds).
Prints one line per source: what plays, and when, for [contacts](tagging.md#sounds-at-contacts) with what was touched and
how fast (the first 20; all with `--verbose`). What is in full motion from the first frame on is
[followed straight back](signal-model.md#before-the-first-frame) before it; `--verbose` says for how many sounds. Physics simulations that are not baked in the .blend run
once from their start before the shot is sampled, which can take as long as in Blender. Invalid tags
fail the bake with object, entry index and reason, and so does a scene without a camera. A scene
without sounds gives an empty scene file and a warning. The bake-time scene settings
(`samples_root`, `substeps`, `pad_seconds`, `listener`, `read_speakers`, `occlusion_rate`,
`occluder_min_size`, `ground`, `instance_limit`) come from `scene["sfx_settings"]`, which a `--run` script can
set; `--set`, `--substeps` and `--pad` override them. All other settings given with `--set` go into
the scene file, as the defaults of its renders.

`--copy-of` is for a copy that was saved elsewhere, for example to bake a session with unsaved changes:
`//` in sounds and scene settings stands for the original's folder, and the scene file names the
original as its `blend_file`. (Blender adapts its own paths, such as a speaker's sound, when it saves the
copy.)

`--scene` (bake and scan) makes the named scene the context scene before the `--run` scripts run,
so scripts that use `bpy.context.scene` see it too; the manifest records it as `scene`.

## `soundstage inspect`

```
soundstage inspect <scene.json|dir> [--json]
```

Table of sources: id, group, sample, mode, frames, distance min/max over the shot, maximum radial
speed, the playback-rate range it implies (estimated from the baked samples, not across recorded
cuts; the render report has the exact values; a teleport shows as a huge speed), and the baked
visibility range (mean of the bands; 1 = in the open). Below the table, for each occluded source,
the objects that block it most (share of its paths over the shot): the objects to look at when a
source is muffled although it should not be. Lists cuts and warnings. Reads only the scene file;
renders nothing. `--json` for machine use.

## `soundstage render`

```
soundstage render <scene.json|dir>
    [-o <output>]            .wav, .flac, .mp3 or .ogg (default: mix.wav next to scene.json)
    [--frames A-B]           sub-range within the scene's frames (output sample 0 = frame A)
    [--solo SOUNDS ...]      render only these: 'Ship:0', Ship, group:engines  (see Changing sounds)
    [--mute SOUNDS ...]      all but these
    [--set KEY=VALUE ...]    override scene settings, e.g. --set master_gain_db=-6 (bake settings: warning);
                             SOUNDS.KEY=VALUE for single sounds
    [--gain SOUNDS=DB ...]   single sounds louder or quieter by so much
    [--pcm24]                24-bit PCM with TPDF dither instead of 32-bit float in a WAV
    [--report]               write <mix>.report.json
    [--strict]               warnings become errors (exit 1)
    [--stems]                also write <mix>_stem_<group> per group, and <mix>_stem_reverb, in the mix's format
    [--quality standard|high] fractional-delay interpolation (same as --set quality=...)
    [--normalize LUFS]       normalize the master to a target loudness (e.g. -23, -14)
    [--limit DBTP]           true-peak limiter on the master (e.g. -1)
    [--plot]                 write <mix>.plot.png (needs matplotlib: pip install 'soundstage[plot]')
```

Stems sum to the master; `--normalize` and `--limit` apply the same gains to the master and every
stem, in that order (normalize, then limit). In stem file names, characters other than letters,
digits, `-`, `_` and `.` become `_` (group `engines/left` → `<mix>_stem_engines_left.wav`); a group
named `reverb` shares its stem with the reverb return (warning). Typical calls:

```
soundstage render shot/scene.json -o out/shot.wav --report --plot                  # check
soundstage render shot/scene.json -o out/shot.wav --stems --set reverb=city        # for Fairlight
soundstage render shot/scene.json -o out/shot.wav --normalize -23 --limit -1       # standalone mix
soundstage render shot/scene.json -o out/preview.wav --set cull_db=-20             # faster, less exact
soundstage render shot/scene.json -o out/shot.wav --gain group:engines=-3          # the engines 3 dB quieter
soundstage render shot/scene.json -o out/shot_360.wav --set channels=ambisonic     # for a 360° video
soundstage render shot/scene.json -o out/shot_51.wav --set channels=5.1            # for a home theater
soundstage render shot/scene.json -o out/shot_hp.wav --set panner=binaural         # for headphones
```

Where culling left something out, the render prints a line (flyby example:
`culling (-40 dB): 0 of 5 sources skipped entirely (0 before setup), 90 % of voice time rendered`);
`--set cull_db=null` renders every source everywhere (reference).

The plot (`<mix>.plot.png`) shows, for up to the 12 loudest spatial sources on a frame axis over
the rendered range: distance, level (gain × distance × cone × rear × occlusion with the pan law's
power, dB), pan, delay, playback rate and, with occlusion, visibility. Read it as an image to check
a render without listening. Without spatial sources no plot is written.

## `soundstage presets`

```
soundstage presets [WORD ...]    list the reverb presets with all these words in name or description (default: all 113)
```

Table of the EFX environments: name, decay time at mid frequencies, low and high decay times (s),
the balance ("balance m": how far away a sound is when its reverb is as loud as itself; a third of that with `panner=binaural`)
and what it sounds like, in a few words. Use a name as
`--set reverb=<name>` or scene setting `reverb`. A name that does not exist is answered with the
closest ones.

## `soundstage sounds`

```
soundstage sounds                                   list the starter sounds
soundstage sounds NAME [NAME ...] [-o FOLDER]       make the files of some (default folder: starter_sounds)
soundstage sounds --all [-o FOLDER]                 make all of them (50 files, about 20 MB)
```

Sounds to begin with, for a scene that has none yet: footsteps, impacts, machines, water, fire, wind. The package
does not contain them as files, it computes them, the same samples every time
([how](../../research/models/starter-sounds.md)). They are free to use for anything (CC0). A good recording of the
thing in the shot is still better.

- The list says for each sound how many files it has, how it is meant to play (all the time, at a frame, at
  contacts), the distance up to which a source of that kind has its full volume (`ref_distance`), and what it is.
- `NAME` may hold `*`, in quotes: `'footsteps_*'`. A name that does not exist is answered with the closest ones.
- Files are WAV, 48 kHz, 24 bit; mono, `wind` and `rain` stereo. A sound with several takes has them numbered,
  `footsteps_hard_1.wav` and so on: the first is the `sample`, the others are its
  [`variants`](tagging.md#repeated-sounds).
- A file that is there already is kept, so an edited one is not lost.

For scripts, `soundstage.starter` writes the files and gives the arguments of `add_sound` with them
([example](../usage.md#1-choose-and-prepare-samples)). In the panel they are in the menu *Starter Sounds*
([extension](extension.md#the-panels)).

## `soundstage preview`

```
soundstage preview <mix.wav>
    (--frames DIR|PREFIX | --video FILE)
    [-o <preview.mp4>]       default: <mix>_preview.mp4 next to the WAV
    [--fps F]                default: from the mix's report
    [--start-frame N]        frame of the mix's first sample; default: from the mix's report
    [--video-start-frame N]  frame of the video's first frame; default: --start-frame
    [--width W]              output width, 0 keeps the size (default 1280)
    [--ffmpeg PATH]          default: $SOUNDSTAGE_FFMPEG, else ffmpeg on PATH
```

Muxes the mix with the shot's picture into an H.264 + AAC MP4, for checking sync without Resolve;
the deliverables are the WAVs.

- `--frames DIR` takes the largest set of numbered images in the directory that share a prefix and
  extension (`000001.png`, `frame_0001.exr`); `--frames DIR/frame_` takes only `frame_<n>.<ext>`.
  The number in the file name is the Blender frame. Gaps (a partly rendered shot) hold the previous
  image, so the timing stays right. Images are linked into a gap-free sequence in a temporary
  directory and read at the exact rational frame rate (29.97 → 30000/1001).
- `--video FILE` must run at the mix's frame rate: a file whose rate differs by a rounding error
  (a 29.97 fps file reported as 555974/18551) is accepted as long as the two rates drift apart by
  less than half a frame over its length; with `--width 0` its video stream is copied.
- Picture and sound are aligned by frame number: the MP4 starts at the first picture frame, the
  mix is trimmed (or delayed with silence) by a whole number of samples so that the sound of frame
  N plays with picture frame N, and padded with silence if the picture runs longer. The MP4 is as
  long as the picture (AAC rounds the audio up to a whole 1024-sample frame).
- The report is `<mix>.report.json` (`render --report`) or `report.json` in the folder that `make`
  keeps beside the mix. Without one, `--start-frame` and `--fps` are required.
- A mix in 5.1 or 7.1 is folded down to stereo as ITU-R BS.775 has it: to L and R the centre and the surrounds of their side, each
  3 dB softer, without LFE. The sum can exceed full scale, where a player clips it.
- A mix for a 360° video is played in stereo, half the sum and half the difference of its first two channels: what
  two microphones hear that point to the left and to the right of the camera. The picture stays the panorama that it is.
- EXR frames are shown as ffmpeg decodes them (linear, not view-transformed); render PNG or JPG
  previews for a faithful picture.

## `soundstage blender-path`

```
soundstage blender-path      print the folder to put on Blender's sys.path to import soundstage
```

For scripts that run in Blender on their own (generator scripts, the Blender UI) and import
`soundstage.blender.tag`; scripts given to `scan` or `bake` with `--run` need no path, since the
package is already imported. In a checkout the folder is the checkout. For an installed package it
is a folder in the user cache (`$XDG_CACHE_HOME`, default `~/.cache`, under
`soundstage/blender-path/`) that holds only a link to the package, one per installation: the
package's own folder, site-packages, also holds the venv's numpy, which Blender's Python cannot
load. Use it as `sys.path.insert(0, "<printed folder>")`.

## Report (`<mix>.report.json`)

`make` writes it as `<output>.soundstage/report.json`. Example from the flyby example rendered with
`--report --set reverb=city` (three of its sources, two of its groups):

```json
{
  "scene": "/…/audio/bake/flyby/scene.json",
  "output": "/…/audio/out/flyby.wav",
  "sample_rate": 48000,
  "channels": "stereo",
  "channel_names": "L R",
  "frames": [
    1,
    240
  ],
  "fps": 30.0,
  "length_samples": 384000,
  "settings": {
    "…": "effective settings after --set"
  },
  "overrides": {
    "reverb": "city"
  },
  "changes": [],
  "master": {
    "peak_dbfs": -6.31,
    "true_peak_dbtp": -6.31,
    "lufs_integrated": -22.88,
    "loudness_range_lu": 3.24
  },
  "processing": {},
  "reverb": "city",
  "reverb_critical_m": 100.36,
  "groups": {
    "engines": {
      "peak_dbfs": -8.34,
      "true_peak_dbtp": -8.3,
      "lufs_integrated": -25.35,
      "loudness_range_lu": 5.76
    },
    "reverb": {
      "peak_dbfs": -24.08,
      "true_peak_dbtp": -24.07,
      "lufs_integrated": -38.54,
      "loudness_range_lu": 3.81
    },
    "…": "one entry per group"
  },
  "sources": [
    {
      "id": "Ambience:0",
      "group": "ambience",
      "sample": "ambience_stereo.wav",
      "mode": "loop",
      "gain_db": -6,
      "spatial": false,
      "active_frames": [
        1,
        240
      ],
      "peak_dbfs": -18.0,
      "audible_frames": 240,
      "culled_s": 0.0
    },
    {
      "id": "Crate:0",
      "group": "sfx",
      "sample": "impact.wav",
      "mode": "once",
      "gain_db": 0.0,
      "spatial": true,
      "active_frames": [
        180.0,
        225.0
      ],
      "peak_dbfs": -7.89,
      "audible_frames": 41,
      "culled_s": 4.0,
      "distance_m": [
        9.02,
        16.69
      ],
      "delay_ms": [
        26.3,
        48.7
      ],
      "rate": [
        0.9995,
        1.0113
      ],
      "motion_db": [
        -0.05,
        0.15
      ],
      "visibility": [
        1.0,
        1.0
      ],
      "occlusion_db": [
        0.0,
        0.0
      ],
      "occluded_frames": 0
    },
    {
      "id": "Ship:0",
      "group": "engines",
      "sample": "engine_hum.wav",
      "mode": "loop",
      "gain_db": -3,
      "spatial": true,
      "active_frames": [
        1,
        240
      ],
      "peak_dbfs": -11.7,
      "audible_frames": 240,
      "culled_s": 0.0,
      "distance_m": [
        24.99,
        135.27
      ],
      "delay_ms": [
        72.9,
        394.4
      ],
      "rate": [
        0.9204,
        1.0947
      ],
      "motion_db": [
        -1.44,
        1.56
      ],
      "visibility": [
        1.0,
        1.0
      ],
      "occlusion_db": [
        0.0,
        0.0
      ],
      "occluded_frames": 0
    }
  ],
  "cuts": [],
  "warnings": [],
  "hints": [],
  "culling": {
    "cull_db": -40.0,
    "sources": 5,
    "skipped_before_setup": 0,
    "skipped_entirely": 0,
    "rendered_share": 0.9
  },
  "far_field": null,
  "timing_s": {
    "load": 0.917,
    "dsp": 0.181,
    "workers": 5,
    "cull": 0.039
  }
}
```

Fields:

- `channels`: the scene setting; `channel_names`: the channels in the order of the file, `L R`, for 5.1 `L R C LFE Ls Rs`, for 7.1
  `L R C LFE Lrs Rrs Lss Rss`, or, for ambisonics, `W Y Z X`, followed by degree and index of the higher ones (`2-2 2-1 2+0 …`).
- `overrides`: the scene settings given to the render; `changes`: the [changes of single
  sounds](#changing-sounds) (`sounds`, `key`, `value`, and `added` for `--gain`). What `make` hands to its bake
  is in the scene file instead.
- `master` and each entry of `groups` (one per group, and `reverb` for the reverb return): sample
  peak (dBFS), true peak (dBTP, 4× oversampled, BS.1770-4), integrated loudness (LUFS, BS.1770;
  null for silence or clips shorter than 0.4 s), loudness range (LU, EBU Tech 3342; null for clips
  shorter than 3 s). The peaks are those of the loudest channel. In 5.1 and 7.1 the loudness is that of
  all channels but LFE ([weights](signal-model.md#surround)), in ambisonics that of the first ([why](../../research/models/ambisonics.md#loudness)).
- `reverb`: the environment (preset name or file), null without reverb; `reverb_critical_m`: the distance (m)
  at which it is as loud as the direct sound, null without reverb, for a file used as recorded and
  under the send laws `revised` and `efx`.
- `processing`: what `--normalize` and `--limit` (or `make`) did: `normalize_lufs` (the loudness
  asked for) and `normalize_gain_db` (missing if the loudness could not be measured); `limiter_dbtp`
  (the ceiling), `limiter_max_reduction_db` and `limiter_active_s`. Empty without them.
- `culling` (null with `cull_db` null): the budget, the selected sources, those skipped before
  setup and those skipped for the whole render, and the share of voice time rendered (voices ×
  4 s chunks). In the example, the crate's one-shot is silent in the first chunk and skipped there.
- `far_field` (null when no group has more than `detail_voices` voices): the limit, the sources and
  voices that were rendered in the far field, their share of the source time and the most voices
  rendered in full at a time.
- Per source: `gain_db`, its own level with `--set` and `--gain`; `active_frames` [first, last] within the
  rendered range, `peak_dbfs` of its contribution (with the master gain and the gain of the normalization,
  before the limiter),
  `audible_frames` (frames whose peak is above −60 dBFS); spatial sources also `distance_m` [min,
  max] (propagation distance), `delay_ms` [min, max] (propagation delay as read, after the Doppler
  factor), `rate` [min, max] (playback rate: above 1 approaching, below 1 receding; also positive where a sound
  is heard backwards), `motion_db`
  [min, max] ([level change](signal-model.md#level-of-moving-sources) from the source's own motion);
  with baked visibility `visibility` [min, max] (per frame, mean of the bands), `occluded_frames`
  (frames with visibility below 0.5) and `occlusion_db` [min, max] (what obstacles do to its level at 500 Hz); with culling `culled_s`, the seconds of the rendered range in
  which the source was skipped. Sources skipped before setup have no distance, delay, rate or
  visibility fields. Sounds [at contacts](tagging.md#sounds-at-contacts) have `contacts`: `frame`, `speed` (m/s) and
  the touched object (`with`) of each contact in the shot. Sources [faster than
  sound](signal-model.md#sources-faster-than-sound) have `mach_max` and `cones`, the Mach cones that pass the listener
  within the rendered range: `frame`, `mach` of the source and `distance_m` where the cone comes from, `beside_m` (the
  distance at which it passes), and with a sonic boom its pressure `boom_pa` (Pa), the time between its bangs `boom_ms`, and that
  time as length, speed and distance give it, `boom_physical_ms`.
- `warnings` and `hints`: see [Warnings and hints](#warnings-and-hints). The hints of a bake are in
  the report of `make` only.

## Exit criteria for agents

An agent's render step succeeds when the exit code is 0 and the report shows no unexpected
warnings, `true_peak_dbtp` below 0 for PCM output, and every source the shot is meant to feature
having `audible_frames > 0`.
