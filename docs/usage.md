# Usage

How to give a Blender animation its sound: all steps and what they offer. New here? The
[tutorial](tutorial.md) goes from an animation to a finished file without a script. Coding agents
follow the [agent guide](agent-guide.md).

## Setup (once)

Python 3.11 or newer and Blender 4.5 LTS or newer, on Linux, macOS or Windows (where the programs of
the environment are in `.venv\Scripts\` instead of `.venv/bin/`). The tool alone, from PyPI:

```bash
python3 -m venv .venv && .venv/bin/pip install soundstage    # 'soundstage[plot]' for --plot
```

With the examples, the test sounds and the tests, from the repository:

```bash
cd /path/to/soundstage
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'              # numpy, scipy, soundfile, soxr, numba, pyloudnorm, pytest
.venv/bin/python tools/make_test_samples.py    # test sounds into samples/
.venv/bin/pytest                               # unit tests
```

Blender needs nothing installed, and is found on `PATH` or in the usual places (else
`--blender PATH` or the environment variable `SOUNDSTAGE_BLENDER`): the bake script runs with
`--python`, and scripts it runs with `--run` import the tag helper directly. Scripts run in Blender
on their own import it by path: `soundstage blender-path` prints the folder (the checkout, or for a
PyPI install a folder that holds only the package).

## The short way: `soundstage make`

```bash
soundstage make shot.blend                                          # shot.wav next to it, at -16 LUFS
soundstage make shot.blend --run sounds.py -o sound/shot.mp3 --set reverb=forest --plot
```

`make` does steps 5 and 6 below in one go, for a file that is heard as it is: it bakes, renders,
sets the loudness (`--loudness -23` for broadcast, `off` for the level as it comes from the scene)
and limits the true peak to −1 dBTP. What lies in between is kept in `shot.wav.soundstage/`: the scene
file, the report, the plot. To try another environment without Blender:

```bash
soundstage render shot.wav.soundstage -o try.wav --set reverb=hangar --normalize -16 --limit -1
```

The balance of the sounds can be tried the same way, by the names of their objects:

```bash
soundstage render shot.wav.soundstage -o try.wav --gain 'Fan*=-6' --gain Bell=3 --normalize -16 --limit -1
```

`make` takes `--gain` as well, and `--set 'Fan*.ref_distance=5'` changes any other parameter of a sound
([all of it](spec/cli.md#changing-sounds)). What sounds right goes into the speaker or the tag in the end, so
that the next `make` has it. While nothing else in the scene changes, `make shot.blend --keep-motion` spares it
the way through the shot and takes positions, obstacles and contacts from the last time
([what it checks](spec/cli.md#keeping-the-motion)).

The separate steps leave levels as they are and put every file where you say. They are the way for a
mix that goes on in Fairlight or another audio editor, with stems, and for scenes that take long to
bake.

## Project layout for audio

In a scene project (`<project>/`):

```
<project>/
├── scripts/                 generator scripts (tags are added here)
├── audio/
│   ├── samples/             input sounds (not in git, note their source and licence in README)
│   ├── bake/<shot>/         scene.json + scene.npz (rebuilt by bake)
│   └── out/                 <shot>_mix.wav, stems, report, plot, preview (rebuilt by render)
└── renders/<shot>/          rendered frames
```

## 1. Choose and prepare samples

No samples yet? `soundstage sounds` lists 21 to begin with, and makes them
([all of it](spec/cli.md#soundstage-sounds)):

```bash
soundstage sounds engine 'footsteps_*' wind -o audio/samples
```

In a script, `starter.tag` makes the files, unless they are there, and says how to use them:

```python
import bpy
from soundstage import starter
from soundstage.blender import tag

tag.add_sound(car, **starter.tag("engine", bpy.path.abspath("//audio/samples")))
tag.add_sound(armature, bone="foot.L", **starter.tag("footsteps_hard", bpy.path.abspath("//audio/samples")))
```

They hold the place until a recording of the thing in the shot is found. What to look for in one:


- **Loops** (engines, hums, machinery, ambience): seamless if possible; otherwise the engine
  crossfades the seam (`loop_crossfade`). A few seconds long at least, so the repetition is not
  obvious.
- **One-shots** (impacts, doors, flybys, beeps): trimmed to the onset (no leading silence), or
  the visual sync is off by that silence.
- **Mono** for anything placed in space (stereo files are downmixed). Stereo for beds
  (ambience, music) with `spatial=False`.
- Any sample rate and bit depth; everything is resampled to the output rate (48 kHz). Any format
  Blender reads: WAV, FLAC, OGG, MP3 and AIFF as they are, others (M4A, WMA, the sound of a video
  file) converted by the bake.
- Level: normalize samples to a similar peak (e.g. −1 dBFS) and set the balance with `gain_db`
  in the tags, so the mix is controlled in one place.

## 2. Place Speaker objects

Blender's own Speaker objects are sources, step by step in the [tutorial](tutorial.md). The bake
reads every unmuted speaker in the view layer:

- **Place**: Add → Speaker, parented to the object that makes the sound. Its −Z axis is its front.
- **Sound**: Object Data → Sound (mono for spatial sound).
- **When**: Blender adds a sound strip in the NLA editor at the frame where the speaker was added;
  the speaker plays the whole file once at each strip's start. Move or duplicate strips for other
  moments.
- **How loud**: Volume, Distance (reference, maximum, attenuation) and Cone (inner and outer angle,
  outer volume) carry over, and so does Pitch; the distance model comes from Scene → Audio. Mute a
  speaker to leave it out. Keyframes and drivers on Volume and Pitch are followed.
- **Everything else** is a custom property on the speaker (Object Properties → Custom Properties),
  one per setting:

| Custom property | Example | Effect |
|---|---|---|
| `sfx_loop` | 1 | repeats the sound: from the first strip on, or, if that is at the scene's first frame, since before the shot |
| `sfx_mode` | `contact` | plays whenever what the speaker is parented to touches the ground ([below](#sounds-that-follow-the-animation)); the strips no longer count |
| `sfx_group` | `engines` | the stem it goes to |
| `sfx_reverb_send_db` | −6 | less of it in the reverb |
| `sfx_spatial` | 0 | no place: music, ambience |
| `sfx_sync_to_picture` | 1 | the bang on its frame, without the time the sound travels |
| `sfx_doppler` | 0 | keeps its pitch, for a recording of a real pass-by |

And so on for [every key of a sound](spec/tagging.md#object-tag-objsfx). A property with an
  unknown name fails the bake. Several at once, for scripts: `sfx_speaker` with a dict or JSON text.

[How a race film got its sound](race-film.md) does this for a racer that passes a camera, and
continues with the script for all six.

Speakers and tags can be mixed in one scene; `--set read_speakers=false` makes the bake ignore the
speakers. The mapping in detail: [spec/tagging.md](spec/tagging.md#speaker-objects).

## 3. Or tag objects by script

Tags are added by a script that runs inside Blender. Two ways to use it:

- **Existing animation**: a separate tagging script next to the project, applied at bake time with
  `soundstage bake <blend> --run <project>/audio/sounds.py`. The .blend stays untouched. Start
  from [examples/sounds_template.py](../examples/sounds_template.py); find object names with
  `soundstage scan <blend>`.
- **Scene built by generator scripts**: call the tag helper in the generator script itself, so the
  tags are saved with the scene.

Either way the calls are the same:

```python
import sys
sys.path.insert(0, "/path/to/soundstage")      # `soundstage blender-path`; not needed with bake --run
from soundstage.blender import tag

tag.set_scene_settings(samples_root="//audio/samples/", doppler_factor=1.0)

# A ship with an engine hum at its rear nozzle, audible from far away
tag.add_sound(ship, "engine_hum.wav", gain_db=-6, ref_distance=20, rolloff=1.0,
              offset=(0, -12, 0), group="engines")

# A flyby whoosh that should hit exactly when the ship passes the camera
tag.add_sound(ship, "whoosh.wav", mode="once", frame=212, ref_distance=30, sync_to_picture=True)

# A blinking beacon every 2 s (60 frames at 30 fps)
tag.add_sound(beacon, "beep.wav", mode="once", frame=list(range(1, 601, 60)), ref_distance=5)

# A door that opens and closes, heard only from the front
tag.add_sound(door, "door_motor.wav", mode="loop", frame=300, end_frame=360, fade_out=0.2,
              forward_axis="-Y", cone_inner_deg=120, cone_outer_deg=240, cone_outer_gain_db=-15)

# Somebody who talks: quieter and duller from behind (17.5 cm is the width of a head)
tag.add_sound(head, "voice.wav", ref_distance=1, forward_axis="-Y",
              cone_inner_deg=20, cone_outer_deg=280, cone_outer_gain_db=-28, cone_size_m=0.175)

# Station ambience, not placed in space
tag.add_sound(bpy.context.scene.objects["World_Root"], "station_room_tone.wav",
              spatial=False, gain_db=-24, group="ambience")
```

### Sounds that follow the animation

```python
# Every bounce of a ball, louder the faster it hits: no frames to look up
tag.add_sound(ball, "bounce.wav", mode="contact", ref_distance=1)

# Footsteps of a character: one sound per foot, five recordings in turn
for foot in ("foot.L", "foot.R"):
    tag.add_sound(armature, "step_1.wav", mode="contact", bone=foot, ref_distance=1,
                  variants=["step_2.wav", "step_3.wav", "step_4.wav", "step_5.wav"],
                  gain_jitter_db=1.5, pitch_jitter=0.04)

# An engine that revs up: a custom property with keyframes, 1 = the recording as it is
car["rpm"] = 1.0
car.keyframe_insert('["rpm"]', frame=100)
car["rpm"] = 1.8
car.keyframe_insert('["rpm"]', frame=160)
tag.add_sound(car, "engine.wav", pitch_prop="rpm", ref_distance=5)
```

- **Contacts** are found in the bake, from keyframes as well as from simulations, and listed there with what was
  touched and how fast. The fastest contact has the full level, one at half the speed 6 dB less. Sounds that
  belong together (four feet, ten falling boxes) get the same `contact_speed`, the speed that has the full level,
  or each counts from its own fastest one. `contact_with="Table"` names what is to be touched instead of
  whatever lies below. [All about contacts](spec/tagging.md#sounds-at-contacts).
- **Variation** keeps repeated sounds from sounding like a machine: `variants` are further recordings of the same
  thing, never twice the same in a row; `gain_jitter_db` and `pitch_jitter` change level and pitch at random
  within ± the value. A render still comes out the same every time.
- **Volume and pitch** follow a number with keyframes or a driver, `gain_prop` in dB and `pitch_prop` as a factor.
  [Where they are looked for](spec/tagging.md#volume-and-pitch-that-change).

Rules of thumb for parameters:

| Situation | Setting |
|---|---|
| Large, loud source (ship engine, waterfall) | `ref_distance` 10–50 m, rolloff 1 |
| Small source (beep, console, footsteps) | `ref_distance` 0.5–2 m, rolloff 1 |
| Should stay present across the whole shot | lower `rolloff` (0.5) or set `max_distance` |
| Should vanish completely beyond some range | `distance_model="linear_clamped"`, `max_distance` |
| One-shot must hit on the frame regardless of distance | `sync_to_picture=True` |
| Doppler too subtle / too strong for the story | scene `doppler_factor` 1.5–3 / 0.3–0.5 |
| Footsteps or hits sound mechanical | `variants`, `gain_jitter_db` 1–2, `pitch_jitter` 0.03–0.06 |
| Many objects share one loop (fans, cars) | `pitch_jitter` 0.03: each gets its own pitch |
| Soft contacts too quiet or too loud against hard ones | `contact_level` 0.5 / 1.5 (0 = all the same) |
| Fast source swells too much before it passes, or one that moves in steps (animated on twos) flutters in level | scene `doppler_level` 0.5 (0 = level by distance alone, as before 0.2.0) |
| Jet, rocket or bullet faster than sound | `boom_length_m`: its length, for the [sonic boom](spec/tagging.md#faster-than-sound); `boom_gap_s`: time between its two bangs |
| The sample is a recording of a real pass-by | `doppler=0` for that source: the recording holds it already |
| Space scene that should feel "quieter" | scene `air_absorption` 2–4, lower `reverb_send_db` |

Tags can also be added or edited by hand in the UI (Object Properties → Custom Properties). A tag
on an object inside an asset collection gives one source per instance of that collection
(collection instances and geometry-nodes scatters), at most `instance_limit` (32) per tagged object,
the ones that come closest to the camera.

## 4. Environment: occluders, ground and reverb

**Occlusion** works without setup: every rendered mesh larger than 2 m blocks sound with its
bounding box (a merged mesh with the boxes of its parts); a source behind it gets quieter and
duller, smoothly, with the low frequencies bending around edges. Fog and light volumes, light beams
and holograms (light-only materials), text objects and the vehicle the camera rides on are left out
automatically; glass blocks, as it does in reality. Adjust with a custom property `sfx_occluder` on
an object or on the collection that is instanced:

| Object | `sfx_occluder` |
|---|---|
| foliage, fences, nets, grilles, scaffolding, helper meshes that render | `False` |
| arches, gates, L-shaped or hollow buildings (one part with an opening) | `"mesh"` (its real triangles) |

Per source: `occlusion=False` to switch it off, `occlusion_mode="occlusion"` for a source in another
room (behind a closed door: its reverb is muffled too). How deep the shadow of an obstacle is follows from
its size and where the source and the camera are: a parked car takes a few decibels off, the middle of a
house 15 to 20. The report has it per source (`occlusion_db`). Scene: `occlusion_gain_db`, `occlusion_cutoff_hz` set how much passes *through* walls
(render-time, no new bake); −12 instead of −30 dB keeps everything hidden within earshot.

**Ground**: outdoors, sound also comes off the ground, and that is part of what makes a car on a road or a
plane over a field sound as if it were there: more weight over asphalt, a hollow middle over grass that moves as the
source does. Say what the ground is made of, for the whole scene or for single objects:

```python
tag.set_scene_settings(ground="grass")                       # every wide, flat mesh: snow, moss, soil, grass, gravel,
bpy.data.objects["Road"]["sfx_ground"] = "asphalt"           # dirt, asphalt, concrete, water
bpy.data.objects["Glass Roof"]["sfx_ground"] = False         # this one reflects nothing
```

The bake finds the ground below every sound ([rules](spec/tagging.md#ground)), so a change needs a new bake.
A sound comes from the origin of its object, and its height matters here: for a car whose origin lies on the road, give the
height of the engine with `offset=(0, 0, 0.5)`. `ground_reflection=False` takes it from a single sound, such as a
recording of a pass outdoors, which has the ground in it.

**Reverb**: one environment per shot, by name, at render time or in the scene settings:

```bash
.venv/bin/soundstage presets                    # 113 EFX environments: decay times and what they sound like
.venv/bin/soundstage presets stone hall         # those with both words in name or description
.venv/bin/soundstage render …/scene.json -o out/shot.wav --set reverb=hangar
.venv/bin/soundstage render …/scene.json -o out/shot.wav --set reverb=/path/to/hall_ir.wav
```

| Shot | Preset ideas |
|---|---|
| City street, canyon of buildings | `city`, `alley`, `city_streets`, `city_subway` |
| Open landscape | `plain`, `mountains`, `forest`, `outdoors_valley` |
| Hangar, factory, warehouse | `hangar`, `factory_hall`, `factory_largeroom` |
| Space station, ship interior | `spacestation_hall`, `spacestation_largeroom`, `spacestation_cupboard` |
| Tunnel, pipe, sewer | `sewerpipe`, `pipe_large`, `pipe_longthin` |
| Underwater | `underwater` |

All spatial sources feed it by their sound power: a louder source has a louder reverb, and how much
a sound stands out of its reverb depends on its distance alone, as in a real place. Each environment
has a distance at which both are equally loud (column "balance m" of `soundstage presets`: 1.7 m in a
bathroom, 12 m in a living room, 53 m in `city_streets`). Nearer, the sound itself prevails; farther
away, the reverb. Films take less reverb than real places have, and so do these distances: 10 dB, chosen
by ear ([E25](../research/experiments/E25-reverb-balance.md)). `reverb_send_db=10` gives the place as it is. A mix for
[headphones alone](#headphones) has it so without that.

| To change | Set |
|---|---|
| the amount for everything | `reverb_critical_m`: a smaller distance is more reverb. Or `reverb_send_db`: −6 dB halves it |
| the amount for one sound | its `reverb_send_db` (a speaker's `sfx_reverb_send_db`) |
| how far the space around the camera reaches | `reverb_radius_m` |

The reverberant level falls more slowly with distance than the direct sound, which is what makes far
sources sound far: within the listener's space by 60 dB per `c·T60` of distance (city streets: −3 dB
at 30 m, −10 dB at 100 m), beyond its radius (`c·T60 / ln 1000`, 89 m for city streets) 6 dB per
doubling like the direct sound, so thousands of distant cars do not fill the reverb. Any other
radius than the default gives distant sources less reverb.

`reverb_send_law=revised` is the law of earlier versions, in which a larger `ref_distance` made a
sound drier; scene files baked with one keep it. `reverb_send_law=efx` keeps the reverberant level
constant at any distance (the classical room, as in game engines' EFX presets).

## 5. Bake

```bash
.venv/bin/soundstage bake <project>/shot.blend --out <project>/audio/bake/shot1
# or rebuild from scripts first (NFR-1):
.venv/bin/soundstage bake <project>/shot.blend --run <project>/scripts/build.py --out <project>/audio/bake/shot1
```

Bake again whenever the animation, the camera or the tags change. Then check it (`inspect` and
`render` take the folder or the `scene.json` in it):

```bash
.venv/bin/soundstage inspect <project>/audio/bake/shot1
```

Look for sources that never get close enough to be heard, implausible speeds (a source teleporting
reads as a huge speed), missing cuts, and visibility below 1 for sources that are always in the
open (an occluder to mark `sfx_occluder = False`).

## 6. Render

```bash
.venv/bin/soundstage render <project>/audio/bake/shot1/scene.json \
    -o <project>/audio/out/shot1_mix.wav --stems --report --plot --set reverb=city
```

`--stems` writes one WAV per group (`shot1_mix_stem_engines.wav`, …) and
`shot1_mix_stem_reverb.wav`; they sum to the master. `--plot` draws distance, level, pan, delay,
playback rate and visibility per source over the frames. For a standalone file (not mixed further in
Resolve): `--normalize -23 --limit -1` (EBU R128) or `--normalize -14 --limit -1` (streaming). The
ending of the name chooses the format: `.wav`, `.flac`, `.mp3` or `.ogg`; all of them keep the exact
length.

Iterate quickly on one part:

```bash
# only frames 200-260, only the engines, with stronger Doppler
.venv/bin/soundstage render …/scene.json -o out/test.wav --frames 200-260 \
    --solo group:engines --set doppler_factor=2
# the balance between sounds, and another file for one of them
.venv/bin/soundstage render …/scene.json -o out/test.wav --gain group:engines=-3 --gain Beacon=6 \
    --set Crate.sample=other_impact.wav
```

`--solo`, `--mute`, `--gain` and `--set SOUNDS.KEY=VALUE` name sounds by object, id or group
([spec/cli.md](spec/cli.md#changing-sounds)). Only what the bake works out (positions, visibility, contacts,
animated values) needs a new bake.

**Many sources.** Culling (`cull_db`, −40 dB by default) skips, per group, the sources that add
less than that to the group where they do not matter: a car 800 m away while a ship passes the
camera, a one-shot between its triggers. At the default this saves 4–9 % of the render and 3–6 %
of the bake, and about half the render when many voices are silent (`doppler_factor` ≠ 1). Distant
sources that fill the area around the camera still add up, so few of them can be skipped
([E16](../research/experiments/E16-culling.md)). The render
prints how much it skipped; the report has `culled_s` per source. `--set cull_db=-20` renders faster
for a preview (an error 20 dB below the mix); `--set cull_db=null` renders everything, for a
reference or to check that culling is not the cause of something you hear. The bake reads the same
setting from the scene settings to skip visibility rays of sources far below the budget.

**Thousands of sources.** Per group and 4 s chunk, the `detail_voices` loudest sources (64 by
default) run the full chain; the others run the far field, which keeps each source's level, pitch,
Doppler, delay and side but shares air absorption and occlusion filtering per distance band, and
leaves out the interaural delay, head shadow and rear low-pass. For a 60 s shot, a far source costs
about 15 ms of render and almost no memory; a near voice 0.17–0.21 s and 23–34 MB at its peak. 10 000
flying cars over 60 s render in 3.3 minutes with 12 GB
([E18](../research/experiments/E18-traffic.md)). The render prints the far share and the most near
voices alive at once. `--set detail_voices=16` is faster; `--set detail_voices=null` renders every
source in full (0.22 s and 25 MB per source). The bake reads `detail_voices` from the scene
settings too and gives the sources ranked beyond twice that the direct path only for their
visibility, which makes the bake of thousands of sources 2–4 times faster; render with the same
setting you baked with (the render warns otherwise).

**Panning and the lens.** What is in the frame is panned to its place on the screen, through the
camera lens, as a film mix would: a source at the frame edge is heard at the screen edge whatever
the focal length, and zooms move sounds with the picture. `screen_edge_deg` (16.5° by default, a TV
at three picture heights; about 25 for a large TV) sets how wide the screen is heard. This needs a
scene baked with scene format 2, which records the camera's frame edges; older bakes pan by the
direction from the camera, with a warning. `--set pan_reference=camera` does that on purpose, as
games do: the lens then plays no part, so with a 50 mm lens a source at the frame edge is heard
about half way to where the viewer sees it, and with a long lens nearly in the centre
([E17](../research/experiments/E17-lens-and-pan.md)). Distance, delay, Doppler and occlusion are the
same in both modes.

## 7. Check sync, then go to Resolve

A quick preview without Resolve (needs ffmpeg; first frame and fps come from the mix's
report, which `make` and `render --report` write):

```bash
.venv/bin/soundstage preview <project>/audio/out/shot1_mix.wav --frames <project>/renders/shot1/
# -> <project>/audio/out/shot1_mix_preview.mp4
```

The frame numbers in the file names place each image; missing frames hold the previous one, so a
partly rendered shot can be checked already. See [spec/cli.md](spec/cli.md#soundstage-preview).

In DaVinci Resolve:

1. Import the image sequence and `shot1_mix.wav` (and stems if wanted) into the media pool.
2. Put the WAV on an audio track starting **at the same timeline position as the first frame** of
   the shot. The WAV is exactly as long as the shot.
3. The timeline frame rate must equal the Blender frame rate (`fps / fps_base`), and the project
   audio rate should be 48 kHz.
4. Stems go on separate tracks for balancing in Fairlight; their sum equals the master, so use
   either the master or the stems, not both.
5. 32-bit float files can exceed 0 dBFS without clipping; set final levels and limiting in
   Fairlight, or render with `--normalize -23 --limit -1` (the same gains go to the stems).

## Headphones

The mix that SoundStage makes by default suits loudspeakers and headphones: left and right, with some delay and shadow between the ears. A sound
above, below or behind the camera is only a little softer and duller there. For headphones alone there is more: what a head and its outer ears
do to a sound from every direction has been measured, and `panner=binaural` renders each sound as it arrives in both ears.

```bash
.venv/bin/soundstage make shot.blend -o shot_headphones.wav --set panner=binaural
# both versions from one bake
.venv/bin/soundstage make shot.blend
.venv/bin/soundstage render shot.wav.soundstage -o shot_headphones.wav --set panner=binaural --normalize -16 --limit -1
```

In the panel: *Environment*, *Listener and Format*, *Ears* `Headphones Only`.

- **Not for loudspeakers.** There the sound passes a second pair of ears, the listener's own, and the filters are heard as coloration.
  Name the file so that nobody mixes the two up, and keep the default for everything whose listeners you do not know.
- **Directions are those of the scene.** The default mix places what is in the picture where it is seen on the screen, through the lens; this one
  places it where it is around the camera. With a telephoto lens a car can leave the picture and still be heard nearly ahead.
- **The head** is a dummy head, a Neumann KU 100. Ears differ, and with those of another head some listeners hear sounds in front of them as behind, or as above.
  That cannot be told from the numbers of a render, only by listening. If you have a measurement of your own ears, or want to try other ones, for example from the
  [SADIE II database](https://www.york.ac.uk/sadie-project/database.html), give the SOFA file: `--set hrtf=my_ears.sofa` (needs
  `pip install 'soundstage[hrtf]'`; the panel's field is *Own Head*).
- **Give it a room.** A sound ahead, above or behind is the same at both ears, and without reverb it seems to be inside the head. What
  brings it out are echoes, which differ from ear to ear. So set a `reverb`; this mix has it as loud as in the place, 10 dB more than the
  default mix (`reverb_send_db=-10` makes them equal). Rooms with hard walls such as `room`, `wooden_smallroom` or `stoneroom` do more than the damped
  `livingroom`, and the open air does least ([measured](../research/experiments/E36-outside-the-head.md)).
- **Music and ambience** without a place (`spatial=False`) stay as they are, and so does the reverb of a stereo impulse response. The reverb
  presets come from all around.
- Switch off what players and headphones add of their own under names such as *virtual surround*: it filters the sound once more.
- A source takes about twice the time to render ([measured](../research/experiments/E33-binaural.md)).

## Surround (5.1, 7.1)

For a home theater or a cinema, SoundStage gives every loudspeaker around the listener a channel of its own. A sound behind the camera then
comes from behind, and one that flies over the camera passes the listener.

```bash
.venv/bin/soundstage make shot.blend -o shot_51.wav --set channels=5.1
# both versions from one bake
.venv/bin/soundstage make shot.blend
.venv/bin/soundstage render shot.wav.soundstage -o shot_51.wav --set channels=5.1 --normalize -16 --limit -1
```

In the panel: *Environment*, *Listener and Format*, *Format* `5.1 Surround` or `7.1 Surround`.

- **Render the stereo version as well**, and do not leave it to a player to fold the surround mix down. Folded down, a sound gets up to 2.3 dB louder
  in the picture and 3 dB softer behind the camera, with less reverb.
- **5.1 or 7.1.** Both place what is in the picture equally well. 5.1 has nothing between the front loudspeakers and those behind the
  listener's ears: a sound at the side is heard further ahead, and one behind is left, right or in the middle. 7.1 has loudspeakers there
  ([measured](../research/experiments/E34-surround.md)).
- **What is where.** The centre has what is seen in the middle of the picture. The subwoofer's channel (LFE) stays empty, because the
  standard keeps it for additional effects; the bass is in the other channels, and receivers send it to the subwoofer. Music and ambience
  without a place (`spatial=False`) come from left and right in front. The reverb presets surround the listener; an impulse response from a
  file does so only if it was recorded in ambisonics.
- **YouTube** takes 5.1 [beside a stereo track](https://support.google.com/youtube/answer/1722171), in AAC or Opus, and no 7.1:

  ```bash
  ffmpeg -framerate 30 -start_number 1 -i renders/%04d.png -i shot.wav -i shot_51.wav -map 0:v -map 1:a -map 2:a \
      -c:v libx264 -crf 16 -pix_fmt yuv420p -c:a aac -b:a:0 384k -b:a:1 512k shot.mp4
  ```

- **In a mixing program**, check a 7.1 file by its channels. The file has the order of WAV files (L R C LFE, backs, sides) and says so in
  its header. Programs that go by the number of the channel instead expect the sides first; exchange channels 5 and 6 with 7 and 8 there.
  5.1 has only one order. No import into DaVinci Resolve was tried yet.
- **Format of the file**: `.wav` or `.flac`; MP3 and OGG hold stereo here. `--stems` gives every group in the same channels.
- `preview` plays the mix folded down to stereo, which is enough to check sync.
- Nobody has listened to these mixes on loudspeakers yet; what is known about them is
  [calculated](../research/models/surround.md#what-the-format-can-do) for a listener in the middle.

## 360° videos

Whoever watches a 360° video turns the head, and the sounds have to stay where the picture shows them. The mix for one
is therefore not stereo: it holds the sound from all around (ambisonics, in the format AmbiX), and the player makes
of it what the two ears hear in the direction of view.

1. The scene's camera is panoramic (camera properties, *Lens*, type *Panoramic*, *Equirectangular*) and renders pictures twice as
   wide as high. The middle of the picture is straight ahead for the sound as well.
2. Render the mix with `channels=ambisonic`; in the panel: *Environment*, *Listener and Format*, *Format* `360°`.

   ```bash
   .venv/bin/soundstage make shot.blend -o shot_360.wav --set channels=ambisonic
   ```

3. Join picture and sound. `-framerate` is the scene's frame rate, `-start_number` its first frame:

   ```bash
   ffmpeg -framerate 30 -start_number 1 -i renders/%04d.png -i shot_360.wav -map 0:v -map 1:a \
       -c:v libx264 -crf 16 -pix_fmt yuv420p -c:a pcm_s24le shot_360.mov
   ```

4. Players know a 360° video by a mark in the file. Google's
   [Spatial Media Metadata Injector](https://github.com/google/spatial-media/tree/master/spatialmedia) writes it, for
   the picture and with `--spatial-audio` for the sound. In a copy of its repository:

   ```bash
   python3 spatialmedia -i --spatial-audio shot_360.mov shot_360_youtube.mov
   ```

   (Its README asks for Python 2.7; the command works with Python 3 as well.) The result is what
   [YouTube takes](https://support.google.com/youtube/answer/6395969).

- **Orders.** `ambisonic_order` says how exactly the file tells directions. 1, the default, has 4 channels and is what YouTube
  takes. 3 has 16 and is twice as sharp: for VR players and for Resolve. The size of the file grows with the channels, the time of the render
  from order 2 on ([measured](../research/experiments/E32-ambisonics.md)).
- **Reverb**: a preset surrounds the listener. An impulse response from a file does so only if it was recorded in ambisonics
  (AmbiX, 4 channels or more); one in stereo or mono comes from the left and the right.
- **Music and ambience** without a place (`spatial=False`) come from the left and the right of the picture's middle and turn with it.
  Music that stays with the viewer's head instead goes into two more channels, which YouTube takes too. Render it apart in stereo, both with the
  gain that `make` printed (here 10.6 dB; add the scene's own `master_gain_db`), and join the two:

  ```bash
  .venv/bin/soundstage render shot_360.wav.soundstage -o world.wav --mute Music --set master_gain_db=10.6
  .venv/bin/soundstage render shot_360.wav.soundstage -o music.wav --solo Music --set master_gain_db=10.6 --set channels=stereo
  ffmpeg -framerate 30 -start_number 1 -i renders/%04d.png -i world.wav -i music.wav \
      -filter_complex "[1:a][2:a]amerge=inputs=2[a]" -map 0:v -map "[a]" \
      -c:v libx264 -crf 16 -pix_fmt yuv420p -c:a pcm_s24le shot_360.mov
  ```

  The tool in step 4 marks a file with six channels accordingly.
- **In DaVinci Resolve** (Studio), switch on *Ambisonics* in the preferences under *Video and Audio I/O*, *Immersive Audio*, before the import.
- `preview` plays such a mix in stereo, which is enough to check sync. How it sounds with the head turning, only a player shows.

## For agents

Agents drive the same commands; the step-by-step procedure is the [agent guide](agent-guide.md).
Things that differ from a person's workflow:

- **You cannot listen.** Verify with the report, measurements and the plot (see
  [AGENTS.md](../AGENTS.md#you-cannot-listen-verify-with-numbers-and-pictures)). After each
  render, read `<mix>.report.json` and check: exit code 0; no unexpected warnings; every source
  that the shot is meant to feature has `audible_frames > 0`; `distance_m` and `rate` ranges are
  plausible for the motion; `visibility` and `occluded_frames` match what the picture shows
  (a source behind a building should be occluded there, a source in the open should not); peaks are
  sane. Open `<mix>.plot.png` as an image to check that pan moves to the expected side, Doppler
  peaks where a source passes the camera, and visibility drops where the source is hidden.
- **Tag in generator scripts, never only in a live session.** A tag set in a live Blender session
  but not in `scripts/` is lost when the scene is rebuilt (NFR-1).
- **Bake reads the file on disk**: `soundstage bake` and `make` run
  `blender -b … --factory-startup -y`. If another Blender session holds the same .blend with unsaved
  changes, save it first.
- **Sync check without ears**: for a one-shot with a visible event, the onset in the WAV should be
  at `t(frame) + d / c` (or `t(frame)` with `sync_to_picture`); measure the onset (first sample
  above −40 dB relative to the event peak) and compare.
- **Ask the user to listen** at the end of each phase or when a sound design choice is subjective
  (which sample, how strong the Doppler, how much reverb). Report what was measured and what
  needs their ears.
- **Record lessons**: tuning results go into [spec/signal-model.md](spec/signal-model.md) (replace
  *(tune)* values with the tuned ones and why).

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Event sound late compared to picture | Propagation delay (by design) or leading silence in the sample | `sync_to_picture=True`; trim the sample |
| Audio drifts against picture over the shot | Resolve timeline fps differs from Blender fps | Match timeline fps to `fps/fps_base` |
| "never audible" warning, or "will hardly be heard" | Mostly the distance: `ref_distance` is too small for the scene's scale, or `scale_length` is wrong. The warning names the reason | Raise `ref_distance` (a speaker's Distance Reference) |
| "the reverb is … louder than the direct sound" | Sources much farther away than the distance at which both are equally loud (`soundstage presets`, "balance m") | Lower `reverb_send_db`, or set a larger `reverb_critical_m`; or a nearer camera |
| A speaker plays once and stops | That is what Blender's speakers do | Custom property `sfx_loop` |
| "Blender was not found" | It is neither on `PATH` nor in the usual places | `--blender PATH`, or set `SOUNDSTAGE_BLENDER` |
| "the mix is quiet" | Real distances make real levels; nothing raises them unasked | `make` instead of `render`, or `--normalize -16 --limit -1`; in Fairlight, raise the track |
| Sudden pitch jump or warble | Bad keyframes, a jump slower than `teleport_speed` (not recognized as a teleport), or sub-frames too coarse for very fast motion | `inspect` for speed spikes; lower `teleport_speed`; raise `--substeps` |
| The pitch jumps at the start of the shot | Something stands still before the first frame and gathers speed in one or two frames, or its motion starts later than the shot. What moves at one speed from the first frame on is [followed straight back](spec/signal-model.md#before-the-first-frame) | Let it move from some seconds before the shot, or give its loop a `frame` |
| An engine is heard at speed before its car starts | A start at full speed with the first frame counts as a motion that was there before | Keys that ease in; or a loop with `frame` at the start |
| Nothing is heard of a jet or a bullet until it has passed | It is faster than sound, and so overtakes its sound (`mach_max` in the report) | That is how it is in air; `boom_length_m` adds the [sonic boom](spec/tagging.md#faster-than-sound). To hear it coming, `speed_of_sound` above its speed |
| "playback rate clamped" warning | Source towards the camera near the speed of sound (above Mach 0.75, 257 m/s), or a jump not recognized as a teleport | Accept it (the approach is heard early by at most the time in the warning, the pass on time), or lower `doppler` for that source |
| "cannot change after the bake" | `render --set` on a parameter of a sound that the bake has worked out (`offset`, `bone`, contacts, …) | Give it to `bake` or `make` |
| "a bake setting, it has no effect on a render" warning | `--set` on a setting the bake uses (`substeps`, `pad_seconds`, `occlusion_rate`, `listener`, …) | Give it to the bake (`bake --set`), or set it in the scene settings or a `--run` script, and bake again |
| A quiet source is missing (`culled_s` in the report) | Culling skipped it: it adds less than `cull_db` to its group at that time | Put it in its own group (each group has its own budget), or lower `cull_db` (−60) or set it to null |
| Clicks at a camera cut | Cut not detected: the camera jumps without a camera switch, slower than sound | The engine treats a jump of the listener as a cut when it is a single step faster than sound, or faster than `teleport_speed`: lower `teleport_speed`, or switch cameras with markers |
| Source muffled though it is in view | An open or invisible object blocks it (foliage, a fence, a helper mesh that renders), or a connected part whose box covers open space | `soundstage inspect` lists the objects that block each source; mark them `sfx_occluder=False` (or `"mesh"`) |
| Muffled through an arch or open structure | Its bounding box closes the opening | `sfx_occluder="mesh"` on that object |
| Too many or too few engines in instanced traffic | `instance_limit` keeps the 32 closest per tagged object | Raise or lower `instance_limit` in the scene settings |
| "no ground was found below any sound", or "no sound has ground below it" | The scene setting `ground` finds only wide, flat meshes; or the sounds belong to the object that is the ground | `sfx_ground` with the kind of ground on the object ([rules](spec/tagging.md#ground)) |
| A pass sounds hollow or like a flanger | The reflection of a hard ground, with the source and the camera high above it: that is what it does outdoors | A softer `ground`, a source closer to the road, or `ground_reflection=False` |
| Bake slow with occlusion | Many occluding sources or moving occluders | `tag.set_scene_settings(occlusion_rate=5)`; `occlusion=False` on distant sources that are never hidden |
