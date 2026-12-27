# Architecture

How SoundStage is built and why. Exact formats and formulas are in [spec/](spec/); the
decisions behind the structure are in [adr/](adr/README.md).

## Pipeline

```
┌──────────────────────────── Blender (bpy, headless) ────────────────────────────────┐
│ generator scripts ──▶ tag.add_sound(obj, …) ──▶ obj["sfx"], scene["sfx_settings"]   │
│ hand-made scenes  ──▶ Speaker objects (+ sfx_* properties), tags in instanced assets│
│                                                    │                                │
│ bake.py: sources and settings (collect.py, emitters.py), step frames + sub-frames:  │
│          listener, sources and cuts (tracks.py), volume and pitch (animated.py),    │
│          contacts (contacts.py), visibility per band (visibility.py), the ways      │
│          around obstacles (detours.py), the ground (ground.py)                      │
│          ──▶ scene.json + scene.npz                                                 │
└──────────────────────────────────────────────────────┬──────────────────────────────┘
                                                       │ files (versioned contract)
┌──────────────────────────── engine (venv: numpy, scipy, numba) ─────────────────────┐
│ scene.py      load + validate + resolve settings and changes (--set, --gain)        │
│ signals.py    samples → dry timelines (resample, pitch, loops, one-shots, fades)    │
│ emission.py   what plays when: takes (takes.py), animated volume and pitch          │
│ geometry.py   splines per segment, retarded time, control-rate paths (control.py)   │
│ branches.py   sources faster than sound: every sound heard at a time; boom.py       │
│ propagation.py Doppler/sync/ITD read delays, interpolators, delay line              │
│ filters.py    distance gain, cone, air absorption, rear cue, head shadow            │
│ directivity.py  cone and size of a source, what the room gets of it                 │
│ barrier.py    occlusion: what comes around and through an obstacle                  │
│ panning.py    amplitude / hybrid / binaural (hrtf.py) / ambisonic (ambisonics.py) / │
│               5.1 and 7.1 (surround.py)                                             │
│ source.py     the processing chain of one source (emission → delay line → ears)     │
│ kernels.py    the loops over samples, in numba                                      │
│ farfield.py   sources beyond detail_voices: shared buffers, distance-band buses      │
│ reverb.py     EFX presets → synthetic IR, or IR file; send bus convolution          │
│ render.py     orchestrates: schedule.py per source and chunk, output.py, stats.py   │
│ mix.py        normalize, true-peak limiter, stems, sound file writing               │
│ report.py     metrics per master/group/source; advice.py hints; plot.py debug plot  │
└──────────────────────────────────────────────────────┬──────────────────────────────┘
                                                       ▼
                         mix.wav, stems, report.json, plot.png ──▶ Resolve / agent checks
```

`soundstage make` runs the whole pipeline; `bake` and `render` are its halves. The Blender extension
is a third way in: its panels edit the tags, speakers and settings at the top of the diagram, its
button runs `soundstage make` as a program of its own, and the mix comes back as a strip in the
sequencer (ADR [0016](adr/0016-extension-runs-the-command-line.md)).

## Why two halves

- **Blender knows where things are; it is a poor place to do DSP.** Positions, camera switches,
  parenting, constraints, drivers and geometry for ray casts all live in Blender, and the
  depsgraph evaluates them exactly as the render does. DSP needs numpy/scipy/numba, fast
  iteration, and tests that run without Blender. So Blender exports, and a normal Python program
  renders. (ADR [0001](adr/0001-standalone-engine-with-blender-bake.md))
- **The scene file is the seam.** Re-rendering with other settings (Doppler strength, panner,
  solo a source) does not touch Blender. Tests write scene files directly. Bake and engine can
  evolve separately as long as the format version is respected.
  (ADR [0004](adr/0004-scene-interchange-json-npz.md))
- **Blender-side code has no extra dependencies**, so it runs in any Blender with
  `--factory-startup` and nothing to install. The extension is a convenience on top: neither the bake
  nor a scene made with it needs it.

## Modules

### `soundstage/blender/`

| Module | Responsibility |
|---|---|
| `tag.py` | Public helper for generator scripts: add, clear, list sound tags; scene settings; validation of keys and types against the schema. `bpy` and stdlib only. |
| `bake.py` | Script run with `blender -b … --python bake.py -- <args>`. The order of a bake: settings, simulations, sources, stepping through frames and sub-frames, writing the scene file. |
| `collect.py` | What is to be heard and what is wrong or doubtful about it: checks the settings and the tags, fills in defaults, finds the sound files, lists every error at once; hints, and what to do about a scene without sounds. |
| `tracks.py` | `Shot`: the time axis (frames, padding, sub-frames). `Tracks`: per sample, from the evaluated depsgraph, the listener's matrix, its frame edges (`view_frame`: lens, sensor fit, aspect, shift), the cuts, and each source's position and direction with its tag's offset; the warning about too little padding. |
| `runup.py` | Which sources are in full motion from the first frame on, and where they came from. numpy only. |
| `animated.py` | `Animated`: volume and pitch that are keyframed or driven, from custom properties, other data paths and Speaker objects, per sample. |
| `contacts.py` | `Contacts`: sounds with the mode `contact`. Per sample, the gap between a sound's body and what it can touch, and how fast it closes; after the shot, frames and levels in place of the mode ([model](../research/models/contacts.md)). |
| `landings.py` | When a body lands and how fast, from its gaps over time. numpy only. |
| `bodies.py` | The geometry that belongs to a sound (mesh, children, the part of a character that a bone carries) and the points of its surface that can touch something. |
| `physics.py` | Runs the simulations that are not baked in the file once, from their start, before anything is sampled ([Blender notes](../research/models/blender-integration.md)). |
| `earlier.py` | What the last bake of the same shot has worked out, for one that is to keep it (`--keep-motion`): whether it still fits, and the tracks and contacts of the sources from it. |
| `viewport.py` | Lets the bake follow sounds and cameras that are disabled in viewports. |
| `visibility.py` | `Visibility`: ties the rays (`occlusion.py`) and their culling (`cull.py`) to the samples at `occlusion_rate`, and counts which objects block a source. |
| `emitters.py` | Where sources come from: tags on view-layer objects, Speaker objects (mapped to tag entries, packed sounds written out), tags inside collection and geometry-nodes instances (one source per instance, the closest `instance_limit`); each source's world matrix per sample. |
| `occlusion.py` | Occluders (oriented bounding boxes of the connected parts of rendered meshes in a BVH, light-only materials and the listener's vehicle left out, moving ones per sample at their retarded positions (instances rigid with their instancer by its matrix), `sfx_occluder` overrides), Fresnel-zone points per band, visibility per source with the containment and reflector rules ([model](../research/models/occlusion.md)). |
| `detours.py` | Where the direct path is closed: how much longer the ways over the obstacle and around its sides are, found by fans of rays (ADR [0019](adr/0019-ways-around-obstacles.md)). numpy only; the rays are cast by `occlusion.py`. |
| `heard.py` | Where the sources were when they emitted what the listener hears at a sample, also for sources faster than sound; that is where the rays go. numpy only. |
| `ground.py` | `Ground`: the plane that reflects a source's sound to the listener, per ground sample: which objects are ground (`sfx_ground`, scene setting `ground`), rays around the point of reflection, the plane most of them agree on ([model](../research/models/ground-reflection.md)). |
| `samples.py` | Which sound files the engine can read; converts the others with Blender's own decoder into the bake's folder. |
| `scan.py` | Script run like `bake.py`: samples the shot at evenly spaced frames and writes a JSON list of cameras, moving objects and static objects near the camera, so an agent can choose sound sources. |
| `util.py` | Shared helpers for `bake.py` and `scan.py`: argument handling, running `--run` scripts, frame stepping, output prefix for the CLI; hiding the objects the bake's sampling loop does not read, so that `frame_set` does not evaluate them ([Blender notes](../research/models/blender-integration.md#blender-api-notes-52)). |
| `schema.py` | The tag and settings schema (keys, types, defaults, ranges) as plain data, shared by `tag.py`, `bake.py` and the engine, so defaults exist in one place (NFR-8). Stdlib only. |
| `cull.py` | Culling and level of detail in the bake: per visibility sample, which occluding sources may be heard (level estimate from distance, gain and the sample's level read with `aud`, without occlusion) and which rank beyond 2 × `detail_voices` in their group (direct path only); fills the skipped visibility samples by interpolation. |

### Shared by both halves

| Module | Responsibility |
|---|---|
| `levels.py` | The distance models, the level of moving sources, and the culling rule `skip_mask` (per group, skip the quietest entries while their summed energy stays within the budget). numpy only. |
| `takes.py` | What each trigger of a source plays: file, level and pitch, with the seeded variation. numpy only. |
| `changes.py` | `--set` and `--gain`: scene settings and changes of single sounds, and the patterns that name sounds (also for `--solo` and `--mute`). Stdlib only. |
| `starter/` | The starter sounds, computed: the list with what each is for, the files, and the arguments of `add_sound` (`__init__.py`); tools (`basics.py`); struck and broken things (`struck.py`), sounds made of many small events, water, gravel and fire (`grains.py`), noise of moving air (`flows.py`), engines, rotors, sirens (`machines.py`) ([model](../research/models/starter-sounds.md)). numpy only. |
| `presets.py` | The reverb presets by name and description, the search among them, and the closest known name for one that does not exist. Stdlib only. |
| `blender/labels.py` | Name, explanation and usual range of every key in the schema, the reverb presets in groups, and the engine's messages in these words, for the extension. Stdlib only. |

### `soundstage/engine/`

| Module | Responsibility |
|---|---|
| `scene.py` | Load `scene.json` + `scene.npz`, check format/version, apply the overrides of settings (a dict) and the changes of single sounds, build the `Scene` and `Source` dataclasses; `build_manifest` and `write_scene` for tests and hand-made scenes. |
| `emission.py` | `Automation`: animated volume and pitch over emission time, and the position in the material that follows from the pitch. `sounding`: from when to when each take is heard at its source, and how loud. |
| `signals.py` | Decode and cache samples (soundfile), downmix, limit to the band of the output, resample (soxr) to the emission rate, pitch; `DryGenerator` builds each source's dry timeline window by window over emission time: loop tiling with seam crossfade and seeded phase, one-shot placement per take, animated pitch and volume, fades; `Reversed`, the same signal backwards; sample levels, band spectra and the dry signal's energy over intervals, for culling. |
| `control.py` | The control grid (1 kHz) and interpolation of control-rate tracks to audio samples (linear for gains and filter parameters, Catmull-Rom for delays), never across a jump. |
| `geometry.py` | Tracks: positions as cubic splines per piece (split at cuts and detected teleports), listener rotation as `RotationSpline` per segment; retarded-time solver (fixed point + Newton, audibility mask); the per-source `Path` on the control grid, with its Mach number at emission; `Bounce`, the way by the ground (retarded time to the mirrored listener, heights, changes from one ground to another); a `Path` for each sound of a source faster than sound; camera-space vectors and derived angles (with `pan_reference = "screen"` the lateral sine through the lens, from the baked frame edges). |
| `branches.py` | Sources faster than sound (ADR [0022](adr/0022-sources-faster-than-sound.md)): the stretches of the flight whose sound arrives in order or backwards, the Mach cones that pass the listener, emission times on the control grid, and which of them share a signal path. |
| `boom.py` | The sonic boom that a cone brings: strength, duration and rise time from length, speed and distance, its gain in the mix, its samples with the rumble behind each shock. |
| `propagation.py` | Read delays per ear (Doppler factor, picture sync, ITD, playback-rate clamp per run between jumps); interpolator registry (`optimal2x`, `sinc`, `hermite4`); the `DelayLine` of emission samples. |
| `filters.py` | Gain laws (distance models, cone, rear), ISO 9613-1 air absorption and its fitted state-variable sections, Brown–Duda head-shadow coefficients, occlusion gain and fitted cutoff from the visibility alone (scene files without the ways around); stages `AirStage`, `RearStage` (emission side), `GridOnePoleStage` (that occlusion) and `ShelfStage` (per ear), each with its power response at control points for the culling estimate. |
| `directivity.py` | How loud and bright a source sounds towards the listener, and what the environment gets of it (ADR [0021](adr/0021-directivity-by-size-and-power.md)): the cone, its shelf for a source with a size, the radiated power; the same as one gain per sample for the far field. |
| `barrier.py` | Occlusion from the visibility and the ways around an obstacle (ADR [0019](adr/0019-ways-around-obstacles.md)): gain per frequency after ISO 9613-2, with the part that goes through; the shelf filter that carries it (`BarrierStage`), its level per band for culling, far field and report. |
| `ground.py` | The reflection by the ground (ADR [0018](adr/0018-ground-reflection.md)): coefficient for a spherical wave over an impedance, its fit as a filter bank, turbulence; `Reflection`, the second read of the delay line; its level per band for culling and far field. |
| `layout.py` | The channels of an output: names in the order of the file, how much each counts in the loudness, and for loudspeakers around the listener their azimuths and the mask of WAV files. Everything after the panner takes them from there. |
| `ambisonics.py` | Ambisonics in AmbiX (ADR [0023](adr/0023-ambisonics-for-360-degree-videos.md)): gains of a direction, of a stereo bed and of sound from all sides. |
| `surround.py` | 5.1 and 7.1 (ADR [0025](adr/0025-loudspeakers-around-the-listener.md)): the same gains for loudspeakers around the listener, and the decoder that brings recorded ambisonics to them. |
| `panning.py` | Pan-law registry (`sine`, `power`), panner registry (`amplitude`, `hybrid`, `binaural`), `AmbisonicPanner` and `SurroundPanner`, chosen by `panner_for` with the scene's `channels`; each states its layout, and the channels in which its far field and reverberation are summed up (`bus`, with the decoder that brings them to the output). For the ears: per-ear delays (ITD), per-ear stages and pan gains from the path, with a larger level difference close to the head (ADR [0020](adr/0020-level-difference-close-to-the-head.md)). The screen-relative mapping: of the lateral sine (`screen_lateral`), and of a direction for loudspeakers around the listener (`through_screen`). |
| `hrtf.py` | The ears of a measured head (ADR [0024](adr/0024-binaural-through-a-measured-head.md)): a set of measurements (`data/head_ku100.npz`, or a SOFA file with `h5py`) as filters and delays over the sphere; `EarStage`, one source on its way to one ear; the decoder from ambisonics to two ears and `Ears`, which applies it chunk by chunk. |
| `kernels.py` | All per-sample loops as numba kernels (interpolators, the far-field mix, state-variable and one-pole cascades, first-order section, control-rate interpolation, the visibility follower) with reference implementations; the optimal-2× pre-emphasis design. |
| `source.py` | The processing chain of one source or voice (ADR [0009](adr/0009-processing-chain.md)): emission chain → delay line → per-ear read and stages → gains and pan; held branches crossfaded at jumps; beds. |
| `reverb.py` | EFX presets (`data/efx_presets.json`, from OpenAL Soft) synthesized into impulse responses with a channel for each of the output's (seeded, cached), or IR files; `critical_distance` of a preset, `mix_distance` in a mix, except in one for headphones alone (ADR [0027](adr/0027-the-room-on-headphones.md)); `SendLaw`: what a source sends, its sound power against the environment's level (ADR [0017](adr/0017-reverb-send-by-sound-power.md)), and how it falls with distance (EFX room rolloff, revised theory, spreading); `ReverbBus`: overlap-add convolution of the summed send per chunk; decay-time measurement for tests. |
| `loudness.py` | Loudness after BS.1770-4 for the channels of any layout: K-weighted power, integrated loudness with its gates, loudness range. |
| `mix.py` | Loudness normalization, true peak (BS.1770 interpolator), offline true-peak limiter returning a gain curve, stem file names, sound file writing (WAV as float or PCM24 with dither, with a channel mask for 5.1 and 7.1, RF64 when large, FLAC, MP3, OGG). |
| `report.py` | Peak, true peak, loudness and loudness range for the master and each group, per-source statistics (including visibility), warnings and hints. |
| `advice.py` | What the numbers of a render mean for the person who made it: why a source is never audible, samples cut off by the output's format, and hints ([cli.md](spec/cli.md#warnings-and-hints)). |
| `plot.py` | Debug plot: distance, level, pan, delay, playback rate and visibility per source over frames (matplotlib, optional). |
| `cull.py` | Culling in the render: the level estimate (with what obstacles leave) and upper bound per source and decision block from the baked positions (the estimate also ranks sources for the far field), the skip before setup, the per-voice energy per decision block after setup, and the plan of which voice renders in which chunk. |
| `farfield.py` | The far field (FR-56, ADR 0013): tiers per source and chunk (the `detail_voices` loudest of each group near), dry buffers shared per sample file and band, per-chunk geometry from the baked positions for many voices at once, per-group buses by distance band and occlusion with their filters, the reverb send per distance band, the crossfade law between tiers. |
| `render.py` | Orchestrates a render: selects the sources, warns about settings the scene file cannot serve, sets up what the sources share (control grid, scene geometry, reverb environment), culls before the setup, and hands over to the schedule, the output and the statistics. |
| `schedule.py` | Which renderer runs when, chunk by chunk in a thread pool: every source near for the whole window (with the culling plan), or tiers (renderers per run of near chunks, on a part of the grid, and the far field for the rest). Contributions are added in source and group order (deterministic). |
| `output.py` | The output window (chunks, decision blocks, reverb pre-roll) and what is collected for it: master, group buses, reverb bus per chunk, each source's peak per frame; at the end the master gain and the check for non-finite samples and overload. |
| `stats.py` | Per-source statistics after a render (active frames, distance, delay and rate ranges, visibility, culled time) with their warnings, and the culling summary. |

### The command line

| Module | Responsibility |
|---|---|
| `cli.py` | Arguments of the commands ([spec/cli.md](spec/cli.md)). Imports the engine only when a command needs it. |
| `launch.py` | Finds Blender and runs the scripts of `soundstage/blender/` in it; sorts their lines into output, details, progress, warnings and hints, and shows Blender's own output when a run fails without a reason. |
| `produce.py` | From a scene file to finished files: checks the arguments against the scene, renders, normalizes and limits, writes master, stems, report and plot, prints the summary. `make`: bake, then the same with loudness and limiter on. |
| `console.py` | Tables, counts, progress line, `warning:` and `hint:` lines. |
| `preview.py` | Muxes a mix with the shot's frame sequence or a video into an MP4 through ffmpeg, aligned by frame number (gap-free sequence of links to the images, whole-sample audio offset). No DSP. |

### The Blender extension

`extension/` is not part of the Python package; `tools/build_extension.py` packs it with the package and
its dependencies as wheels. In Blender's own process it uses the modules of `soundstage` that need
numpy at most. Its modules and its behaviour: [spec/extension.md](spec/extension.md).

## Data flow inside a render

1. **Load**: manifest and arrays, resolved settings; samples decoded and resampled to the emission
   rate (2× the output rate for the standard interpolator).
2. **Culling, before setup** (`cull_db`): an upper bound per source and 0.4 s block from the
   baked positions; sources far below the budget everywhere are left out from here on.
3. **Geometry pass** (per source, control rate 1 kHz, whole render range): retarded delay,
   distance, direction, emitter angle, jumps (`Path`); from it the read delays per ear, gains, pan
   gains and filter parameters as control-rate arrays. This also yields report statistics
   (distance, delay and rate ranges). Culling then estimates each voice's energy per block from
   the gains and the dry signal's level and plans which voice renders in which chunk.
4. **Audio pass**, in chunks of 4 s of output: per source, the delay line is extended by the
   emission chain (dry timeline → pre-emphasis → air absorption → rear cue) as far as the reads need,
   then read per ear at fractional positions, with the ground's reflection added, filtered per ear (occlusion, head
   shadow), multiplied
   by gains and pan gains; at jumps a held branch is crossfaded out. A centre read gives the mono
   reverb send. Sources run in parallel threads; their chunks are summed in source order into the
   group buses and the master, their sends into one signal that the reverb bus convolves (tail
   carried to the next chunk). With a reverb, chunks of one impulse-response length before the
   first output sample run first and feed only the reverb bus (pre-roll). All filter states carry
   across chunks; a voice culled for a chunk fades out and in inside the skipped chunk and restarts
   its delay line and filters with a 50 ms warm-up.
5. **Mix**: master gain, trim to the shot; optional normalization and true-peak limiting with the
   same gains on master and stems; write the sound files.
6. **Report**: metrics for master and groups, per-source statistics, culling summary, warnings, hints;
   optional plot.

Chunking keeps memory bounded (a 5-minute stereo float64 bus is ~230 MB; 50 sources at once would
not fit comfortably) and makes partial renders (`--frames`) cheap. Each segment between jumps has
its own delay line and emission-side filters (a cut to a farther camera reads further back, and
those samples need the new camera's air absorption and rear cue); a line keeps every emission
sample a later read in its segment may still need.

## Performance model

Per source and output sample: the emission chain at the 2× rate (63-tap pre-emphasis, two
state-variable sections for air absorption, the rear shelf), one 6-point read per ear, one
first-order section per ear, gains; with a ground a second read per ear and ten one-poles, half as much
again. Geometry at 1 kHz is negligible. Sources render in parallel
(numba kernels release the GIL); only the resampling of samples takes turns, because the libsoxr in
its wheels is not safe with threads on ARM processors. Measured with `tools/benchmark.py`:
50 sources × 5 minutes in 42 s on a 16-core desktop CPU, 63 s with occlusion on every source, a
reverb and stems; a single thread 1.6× real time for 50 sources ([E10](../research/experiments/E10-performance.md)).

Bake cost: a sample costs one depsgraph evaluation for the frame plus, every `occlusion_rate`-th
of a second, 25 ray casts per occluding source against the box BVH and a rebuild of the moving
boxes ([E11](../research/experiments/E11-blender-raycast.md)). A source whose direct path is closed costs about 120 rays
more for the ways around, 1 ms per sample ([E27](../research/experiments/E27-behind-obstacles.md)); in the far field
one ray per sample and the ways every 0.8 s. Sounds at contacts add nine rays per body and
sample against the surfaces near it ([E23](../research/experiments/E23-contacts.md)), the search for the ground 0.7 ms
per source and ground sample on a rough terrain ([E26](../research/experiments/E26-ground-reflection.md)); simulations that are not
baked in the file are run once beforehand.

Cost per option and against the number of sources: [E15](../research/experiments/E15-option-costs.md).
With culling, render and bake time follow the number of sources that matter at a time rather than
the total ([E16](../research/experiments/E16-culling.md)).

## Testing strategy

- **Reference implementations**: each numba kernel has a slow, obvious numpy version; tests check
  the kernel against it on random input.
- **Known-answer tests** on synthetic scenes built with `write_scene` (no Blender): level per
  distance, constant-power pan, arrival time, Doppler frequency for a given speed, ITD at 90°, loop
  seam continuity, no clicks at cuts or when a source passes through the camera.
- **End-to-end** (`-m blender`): build a small scene from a script, bake headless, render, check
  the onset of a one-shot against its frame and distance, and the pan direction over a flyby.
- **Extension** (`tests/test_extension.py`, `-m blender`): install the built zip into a user folder of its
  own; compare what the panel shows with what the bake reads, the button's mix with the command
  line's, and a mixdown of the sequencer with the mix; draw every panel.
- **Golden files** are avoided (float noise across library versions); tests assert measured
  quantities with tolerances.

## Integration with a scripted Blender pipeline

- Generator scripts in scene projects import `soundstage.blender.tag` by path (scripts plus data
  rebuild everything, the `.blend` is disposable).
- Bake uses a local headless Blender; no GPU or render farm.
- Scene projects keep audio under `<project>/audio/`: `samples/` (inputs), `bake/<shot>/`,
  `out/` (WAV, report, plot, preview), all binaries outside git.
- Rendered frames come from wherever the pipeline renders them; `soundstage preview` muxes them
  with the mix for a sync check.
