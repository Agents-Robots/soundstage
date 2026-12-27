# SoundStage

Spatial sound for Blender animations, computed from the scene and rendered offline.

**Website: [agents-robots.github.io/soundstage](https://agents-robots.github.io/soundstage/)**

![A city of towers at night seen from a drone; hundreds of light dots mark the flying cars, amber dots the other sounds, two of them labelled: a party 358 m away, heard 1.0 s later, and a holo sign 965 m away, heard 2.8 s later](site/img/sources.webp)

*One frame of a drone shot with 2200 sound sources, drawn in at the places the engine hears them
from: the light dots are flying cars, the amber ones music, crowds and signs.*

You put sounds on objects in a Blender scene: an engine hum on a ship, a door slam at frame 240,
a beacon beeping every two seconds. SoundStage follows the camera through the animation and
renders one audio file, stereo unless you ask for more, in which every sound sits where the picture shows it. Close sounds
are louder, sounds on the left come from the left, passing objects shift in pitch (Doppler),
distant ones arrive late, as they would in air, and a source behind a building is muffled. The
file starts exactly on the first frame, so it drops straight onto the video editor's timeline
(made for DaVinci Resolve) next to the rendered frames.

- **Computed from physics.** Built on published acoustic models, with tuned values where the picture or
  the loudspeakers need them. The implementation is checked by measurement in the rendered sound
  ([The science](#the-science)).
- **Scales to thousands of sound sources.** A street of 10 000 cars with 20 000 sources renders
  in about three minutes ([How long it takes](#how-long-it-takes)).

## Why

In a video editor, spatial sound is drawn by hand: a volume curve and a pan curve per object, a
pitch bend per pass-by, and all of it again after each camera cut. The Blender scene already
holds what those curves describe: where every object and the camera are on every frame, the
lens, and what stands in between. SoundStage reads it from there, so when the camera path or the
cut changes, one more run makes the sound fit the picture again. The same scene and the same
samples give the same sound, sample for sample, on the same installation.

```
Blender scene (sounds on objects) ──▶ bake (camera + object paths) ──▶ render ──▶ sound file ──▶ video editor
```

There are two ways to run it. Both read the same scenes and make the same sound:

- **In Blender** (5.1 and newer): an extension with a panel in the sidebar. Get the zip for your system from the
  [releases page](https://github.com/Agents-Robots/soundstage/releases) and drag it into Blender's window.
- **On the command line** (Blender 4.5 LTS and newer), for scripts, render farms and coding agents.
  Headless Blender bakes the scene, the engine renders it; nothing is installed in Blender, and the
  .blend file is only read:

```bash
pip install soundstage
soundstage make shot.blend        # shot.wav, as long as the shot, at -16 LUFS
```

## How to use it

New to it? The [tutorial for the panel](docs/tutorial-extension.md) goes from an animation to its finished
sound without leaving Blender; the [tutorial for the command line](docs/tutorial.md) does so with Blender's own
Speaker objects and one command.

No sound files yet? Some to begin with come along, computed and free to use for anything: engines, footsteps,
impacts, water, fire, wind (menu *Starter Sounds* in the panel, `soundstage sounds` on the command line).

There are four ways to say which object makes which sound. They can be mixed in one scene, and
all end in the same render. The scene's active camera is the microphone.

### 1. In the panel

![The tab SoundStage in Blender's sidebar, with three sounds of a harbour, the environment and the finished mix; below it the mix as a strip in the sequencer](site/img/panel-done.webp)

Select an object, press *Add Sound*, choose a file and what the source is as loud as: a voice, a car, a
plane. Choose the environment, press *Render Sound*. The mix plays with the animation in Blender and
lies beside the .blend as a file. Every setting of the engine is in the panel.
Details: [the extension](docs/spec/extension.md).

### 2. With Speaker objects

Blender's own Speaker objects are sources as well, with or without the extension.

1. Add → Speaker and parent it to the object that makes the sound.
2. Object Data → Sound: open a sound file (mono for spatial sound). The speaker plays the file
   once at each of its NLA sound strips.
3. Volume, Pitch, Distance and Cone of the speaker carry over. Set Distance Reference to the distance
   up to which the sound has its full volume. For a loop, such as an engine, add a custom property
   named `sfx_loop` to the speaker.
4. Animate as usual. If timeline markers switch between cameras, the sound cuts with the picture.
5. Make the sound, then put it on the editor's timeline at the first frame:

```bash
soundstage make shot.blend --set reverb=city_streets
```

For a mix that goes on in an audio editor, the two halves of `make` run on their own, leave the
levels as they are and write one file per group of sounds:

```bash
soundstage bake shot.blend --out audio/bake                 # camera, speakers, what hides them
soundstage render audio/bake -o audio/shot.wav --stems --report --plot --set reverb=city_streets
```

Details: [usage, speakers](docs/usage.md#2-place-speaker-objects); a worked example:
[how a race film got its sound](docs/race-film.md).

### 3. In the script that builds the scene

If Python scripts generate the scenes, the same scripts tag the sounds, one line per sound. The
tags are saved with the scene, so rebuilding the scene rebuilds its sound:

```python
from soundstage.blender import tag

tag.add_sound(ship, "engine_hum.wav", ref_distance=20, offset=(0, -12, 0), group="engines")
tag.add_sound(beacon, "beep.wav", mode="once", frame=list(range(1, 601, 60)))
tag.add_sound(crate, "impact.wav", mode="contact")                 # whenever it hits the ground
```

For an existing .blend, the same lines go into a separate file that the bake applies
(`soundstage make shot.blend --run sounds.py`); the .blend stays untouched.
Details: [scene-builder guide](docs/scene-builder-guide.md), [all tag keys](docs/spec/tagging.md).

### 4. With a coding agent

The [agent guide](docs/agent-guide.md) is a step-by-step procedure for coding agents:
scan the shot for its cameras and for what moves (`soundstage scan`), write the
tagging file, bake, render. An agent cannot listen, so every render comes with a report (loudness,
true peak, each source's distance, delay and pitch range) and a plot of every source over the
frames. The final check is by ear.

## What it does

- **Placement**: loudness by distance (OpenAL distance models) and by motion (louder ahead of a fast
  source than behind it), constant-power panning with a
  small interaural delay and head shadow, a larger difference between the ears for sounds close to the head
  ([E28](research/experiments/E28-near-the-head.md)), a cue for sources behind the camera, directivity: a voice
  that turns away gets dull and moves into the room ([E29](research/experiments/E29-directivity.md)).
  Panning follows the picture: a source at the frame edge is heard at the screen edge whatever
  the lens, and zooms move sounds with the picture ([E17](research/experiments/E17-lens-and-pan.md)).
- **Propagation**: sound travels at 343 m/s, so distant events are heard late; Doppler from the
  motion of sources and camera, from the time at which each sound left its source; air absorption after
  ISO 9613-1; clean camera cuts. Jets and bullets faster than sound are silent until their Mach cone has passed, with a
  sonic boom from length, speed and distance ([E30](research/experiments/E30-faster-than-sound.md)), with two bangs and the rumble of
  turbulent air ([E35](research/experiments/E35-two-bangs-and-rumble.md)).
- **Events**: a sound plays when its object, or a character's foot, touches something; the bake finds the frames
  in the animation or simulation, and the level follows the speed
  ([E23](research/experiments/E23-contacts.md)). Repeated sounds vary in recording, level and pitch. Volume
  and pitch follow keyframes, such as the throttle of an engine.
- **Environment**: occlusion behind buildings and vehicles: rays cast in Blender find how much of the direct
  path is open and, behind an obstacle, the ways around it; the longer the way, the quieter and duller the sound
  ([E27](research/experiments/E27-behind-obstacles.md)); reverb from 113 named environments
  (hangar, city street, forest, space station …) or an impulse response, as much of it as the distance of a sound
  asks for, calibrated against 270 measured places
  ([E25](research/experiments/E25-reverb-balance.md)); far traffic does not fill it. The reflection of the ground, from
  snow to asphalt, with the interference that depends on heights and distance
  ([E26](research/experiments/E26-ground-reflection.md)), is an option.
- **Scale**: thousands of sources. The loudest 64 of each group run the full chain, the rest a
  cheaper far field; culling skips what is inaudible within an error budget. 10 000 flying cars,
  each with its engine, render 60 s in 3.3 minutes and 12 GB
  ([E18](research/experiments/E18-traffic.md)).
- **Output**: WAV (48 kHz, 32-bit float), FLAC, MP3 or OGG, aligned to the first frame; stereo, or sound from all
  around for a [360° video](docs/usage.md#360-videos) (AmbiX ambisonics, orders 1 to 7,
  [E32](research/experiments/E32-ambisonics.md)), for [headphones](docs/usage.md#headphones) through the ears of a measured head
  ([E33](research/experiments/E33-binaural.md)), or for [loudspeakers around the listener](docs/usage.md#surround-51-71) (5.1, 7.1,
  [E34](research/experiments/E34-surround.md)); stems per group for Fairlight, a loudness report (LUFS, true peak), normalization and true-peak limiting, a
  debug plot, an MP4 preview for sync checks. Warnings and hints name what a scene lacks: a source
  that is never heard and why, reverb that covers the direct sound, a setting without effect.
- **Reproducible**: the bake is headless, tags can live in scripts, the same inputs on the same
  installation render to the same samples, every model is documented with its measurements
  ([research](research/README.md)).

## The science

The effects are models from the acoustics and audio literature, and each one is measured in the
rendered audio against an answer known from geometry, a standard or a preset. That shows that the
models are computed correctly. Where a model leaves a choice, or a loudspeaker needs a gentler value
than a listener in the field, the value is tuned, and the model's page says which and why.

![Spectrogram of a propeller plane passing: about fifteen harmonics bend downwards as it passes, with three dashed curves computed from its path lying on them](site/img/sci-spectrogram.webp)

*Frequency over time of a propeller plane passing at 216 km/h, in the rendered sound. The dashed
curves are computed from the plane's baked path and the speed of sound alone.*

| Effect | Model | Measured in the render, against the known answer |
|---|---|---|
| Doppler and delay | One time-varying delay per source, driven by the geometry (Smith, Serafin, Abel, Berners 2002) | A 1 kHz tone on four vehicles stays within 0.12 % of the geometry; a blow 171.5 m away arrives after 500.09 ms (500.00) |
| Distance and air | Inverse distance law (OpenAL 1.1); ISO 9613-1 | −24.15 dB over four doublings (−24.08); −48.6 dB around 8 kHz at 686 m (−48.8) |
| Motion and level | The field of a moving monopole (Morse and Ingard 1968) | Within 0.02 dB of the exact field, at passes of 30 to 250 m/s ([E22](research/experiments/E22-source-motion.md)) |
| Faster than sound | All emissions that arrive at a time; N-wave of Carlson (NASA TP-1122) | Within 0.002 dB of a field summed emission by emission, at Mach 1.5 to 2.9 ([E30](research/experiments/E30-faster-than-sound.md)) |
| Direction and the head | Constant-power panning (sine law); Woodworth's time difference, at half its size because loudspeakers add their own; head shadow of Brown and Duda (1998) | The near ear leads by 0.318 ms (0.321) |
| Occlusion | Open share of the first Fresnel zone per band (Tsingos and Gascuel 1997); the ways around an obstacle by ISO 9613-2 | −20.6 dB at 1 kHz behind a house (−19.8, from its measures) |
| Reverb | EFX presets as impulse responses of decaying noise (Moorer 1979; Välimäki et al. 2017) | A chapel decays in 4.64 s (4.62) |
| Loudness | ITU-R BS.1770-4, EBU R 128 | Integrated loudness within 0.06 LU of the EBU test values and of ffmpeg's meter ([E14](research/experiments/E14-loudness-and-limiter.md)) |

The numbers are checks of the feature video ([examples/showcase](examples/showcase/)); the
[website](https://agents-robots.github.io/soundstage/science.html) shows more charts. Every
model has a page with its formulas, alternatives and limits, the experiments reproduce the
measurements behind the defaults, and the sources are listed with open copies where they exist:
[research](research/README.md), [papers and standards](research/papers/README.md).

## Try it

Requires Linux, macOS or Windows, Python 3.11 or newer and Blender 4.5 LTS or newer on `PATH`; ffmpeg
for previews. On Windows the programs of the environment are in `.venv\Scripts\` instead of `.venv/bin/`.

```bash
git clone https://github.com/Agents-Robots/soundstage && cd soundstage
python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'
blender -b --factory-startup --python examples/yard.py -- --save out/yard/yard.blend
.venv/bin/soundstage make out/yard/yard.blend --plot
.venv/bin/soundstage preview out/yard/yard.wav --frames <rendered frames dir>   # optional: MP4 with sound (ffmpeg)
```

`out/yard/yard.wav` is 14 seconds in a yard: a ball comes off a roof and bounces across, somebody walks past,
crates and a sheet of metal slide off their shelves, a buggy idles, revs up and drives away.
[The script](examples/yard.py) says which object has which sound and nothing about when: the bake finds the
contacts and follows the engine's speed. `out/yard/yard.wav.soundstage/plot.png` shows each source's distance,
level, pan, delay, pitch and visibility over the frames. More [examples](examples/README.md): a ship that
passes the camera, a race, the showcase.

The tool alone, without the examples, is on PyPI: `pip install soundstage` (or
`'soundstage[plot]'` for the debug plot) gives the `soundstage` command (make, scan, bake, render,
preview and more, see `soundstage --help`).

For your own animation, continue with the tutorial ([in Blender's panel](docs/tutorial-extension.md) or
[on the command line](docs/tutorial.md)), then with [usage](docs/usage.md): samples, speakers and tags, baking,
rendering, importing into Resolve.

## How long it takes

Measured on a 16-core desktop CPU (AMD Ryzen 9 3950X), for a 60-second shot in a city of 200
buildings with default settings, culling off and every source through the full chain
([E15](research/experiments/E15-option-costs.md)). Both steps take a fixed time plus a time per
source:

| step | fixed | per source | 10 sources | 100 sources | 1000 sources |
|---|---|---|---|---|---|
| bake | 4 s | 0.30 s | 7 s | 33 s | 5.1 min |
| render | 2 s | 0.21 s | 4 s | 24 s | 3.5 min |

The per-source time is proportional to the shot length: a 120 s shot takes about twice as long.
Render memory is about 6 GB at 100 sources and 42 GB at 1000; with `detail_voices` at its default it stops
growing once every group has its share of near voices (below). With 10 sources, half of the time is the fixed
part, so the fixed costs in the tables below matter more there than the factors.
Culling at its default (`cull_db=-40`) takes 4–9 % off the render and 3–6 % off the bake
([E16](research/experiments/E16-culling.md)).

**Thousands of sources** ([E18](research/experiments/E18-traffic.md), flying cars in a canyon of
towers, 60 s). Per group, at most `detail_voices` (64) sources run the full chain at a time; the rest
run the far field. The render then costs a time per source plus a time per near voice, and its
memory follows the near voices, not the sources:

| | per source | per near voice (at most about 2 × `detail_voices` at once) | 10 000 cars, default |
|---|---|---|---|
| render | 15 ms | 0.17–0.21 s, 23–34 MB | 3.3 min, 12 GB |
| bake | 0.09–0.16 s | | 27 min |

The bake gives the sources ranked beyond 2 × `detail_voices` the direct path only for their
visibility; in E18 every path took 91 min for the same 10 000 cars, against 25 min.
`--set detail_voices=null` renders every source through the full chain (0.22 s and 25 MB per car here; 2000 cars took 7.4 min
and 52 GB).

**Render options**, most expensive first (effect relative to the defaults, at 100 sources):

| change | effect |
|---|---|
| `doppler_factor` ≠ 1 (scene or source) or `sync_to_picture` on a one-shot with several triggers | every trigger renders as a separate voice over the whole shot: 2.5× with culling off in a mix with 20 % one-shots of 10–20 triggers each; culling skips the silent parts of those voices, which leaves about 1.3× |
| `--stems` or `--report` (either or both) | about 1.5 s per group (+6 s with four groups), nearly independent of the number of sources |
| `--set reverb=<name>` | +10 %; long reverbs (hangar, 10 s) add 2 s more |
| `--set cull_db=null` (culling off) | +4 to +10 % |
| `--limit` | +1.2 s |
| `--plot` | +0.6 s |
| `panner=amplitude` instead of the default hybrid | −11 % |
| sources not occluded (no visibility baked) | −12 % |
| `head_shadow=0` | −8 % |
| `air_absorption=0`, `itd_scale=0`, pan law, `--normalize`, `--pcm24` | 0–4 % |
| `--quality high` | −18 % (−26 % at 1000 sources); slightly slower below 30 sources |
| `--set cull_db=-20` instead of −40 | −21 to −40 % (more with more sources), error 20 dB below each group |

**Bake settings**:

| change | effect |
|---|---|
| objects in the scene, animated or not | Blender's frame step costs 0.7 ms at 1000 objects, 9 ms at 4000 and 35 ms at 16 000, and the bake steps about 8000 times for a 60 s shot: 16 000 objects add 4.5 minutes, even with one source |
| `occlusion_rate` (default 10 Hz) | per-source time ≈ 0.1 s + 0.03 s per Hz: 0 Hz is 0.35×, 40 Hz is 2.9× |
| `substeps` (default 4) | 1 is 0.7×, 8 is 1.4×, 16 is 2.3× |
| sources behind obstacles | about 1 ms per hidden source and visibility sample for the ways around ([E27](research/experiments/E27-behind-obstacles.md)): 0.6 s for a source hidden for 60 s at 10 Hz; an eighth of that for sources behind the 2 × `detail_voices` loudest |
| `pad_seconds` (default 3) | proportional to the baked length: 10 s is 1.24× |
| sources instanced by geometry nodes | +7 s |
| `occluder_min_size`, sources in collection instances | no measurable effect |

To estimate a combination, add the fixed costs and multiply the per-source factors. In the tests
this was within 17 % of the measured time.

## Documentation

- Your first shot with sound: [in Blender's panel](docs/tutorial-extension.md), or
  [with Speaker objects and one command](docs/tutorial.md)
- [Usage](docs/usage.md): speakers and tags, baking, rendering, importing into Resolve
- [How a race film got its sound](docs/race-film.md): one shot from the first speaker to the mix,
  with the film's numbers
- [Scene-builder guide](docs/scene-builder-guide.md): sound in scripts that build scenes
- [Agent guide](docs/agent-guide.md): add sound to an existing animation, step by step
- [Requirements](docs/requirements.md) and [roadmap](docs/roadmap.md)
- [Architecture](docs/architecture.md) and the [specifications](docs/spec/):
  [tagging](docs/spec/tagging.md), [scene format](docs/spec/scene-format.md), [signal
  model](docs/spec/signal-model.md), [command line](docs/spec/cli.md)
- [Research](research/README.md): survey of existing tools, one page per acoustic model with its
  choices, reproducible experiments, papers; and the [decision records](docs/adr/README.md)
- [AGENTS.md](AGENTS.md) for coding agents working on this repo, [CONTRIBUTING.md](CONTRIBUTING.md)
  for people
- The [website](https://agents-robots.github.io/soundstage/) is the folder [site/](site/), deployed
  by a workflow on every push to `main`

## Status

Phases 0 to 3 of the [roadmap](docs/roadmap.md) are implemented (baseline, placement, physics,
environment and mixing), as is the Blender extension; further options are added as shots need them.
The unit tests run on every push; the end-to-end tests need Blender. Work is tracked in this repository's [issues](https://github.com/Agents-Robots/soundstage/issues).

## Licence

GPL-3.0-or-later ([LICENSE](LICENSE)). The Blender side runs inside Blender, which is GPL; the
engine is under the same licence. The reverb presets in `soundstage/engine/data/efx_presets.json` are
converted from OpenAL Soft's `efx-presets.h` (LGPL), whose terms allow their use under the GPL. The head for headphone
mixes, `soundstage/engine/data/head_ku100.npz`, is made from the measurement of a Neumann KU 100 in the
[SADIE II database](https://www.york.ac.uk/sadie-project/database.html) of the University of York (Apache License 2.0,
[text beside it](soundstage/engine/data/head_ku100.LICENSE.txt)). What you
render is yours, and the sounds that `soundstage sounds` writes are public domain (CC0).
