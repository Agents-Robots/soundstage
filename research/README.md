# Research

Scientific background, model decisions and measurements behind SoundStage. The specs in
[docs/spec/](../docs/spec/) say *what* the engine computes; this folder says *why*, what else was
considered, and what was measured.

```mermaid
flowchart LR
    S["survey<br/>existing tools, libraries, formats"] --> M["models/<br/>one page per acoustic model:<br/>formulas, choices, alternatives"]
    P["papers/<br/>sources (PDFs fetched locally)"] --> M
    M --> E["experiments/<br/>measurements behind the choices<br/>(scripts reproduce every number)"]
    E --> M
    M --> SPEC["docs/spec/signal-model.md<br/>(the contract the code follows)"]
```

## Models

| Model | What it decides |
|---|---|
| [Processing chain](models/processing-chain.md) | Order of the stages, emission vs reception side, chunks, threads, how to add a model |
| [Coordinates and time](models/coordinates-and-time.md) | Camera space, time base, control rate |
| [Trajectories](models/trajectories.md) | Splines, kinks, camera rotation, teleport detection |
| [Retarded time](models/retarded-time.md) | The propagation delay and its solver |
| [Doppler and delay](models/doppler-and-delay.md) | Read delays, Doppler factor, sync to picture, rate clamp |
| [Fractional delay](models/fractional-delay.md) | Interpolators, oversampling, pre-emphasis |
| [Distance attenuation](models/distance-attenuation.md) | Distance laws |
| [Air absorption](models/air-absorption.md) | ISO 9613-1 and its filter |
| [Panning](models/panning.md) | Pan laws |
| [Ambisonics](models/ambisonics.md) | Sound from all around for 360° videos: harmonics of the direction, AmbiX, loudness, reverberation |
| [Binaural](models/binaural.md) | Headphones: the filters of a measured head in every direction, the ears' decoder for far field and reverberation |
| [Surround](models/surround.md) | 5.1 and 7.1: which loudspeakers play a source, reverberation from all around, loudness, order of the channels |
| [ITD](models/itd.md) | Interaural time difference |
| [Head shadow](models/head-shadow.md) | Brown–Duda shelf |
| [Rear cue](models/rear-cue.md) | Marking sources behind the camera |
| [Level of moving sources](models/source-motion.md) | Louder ahead of a source, quieter behind it; what the room gets |
| [Directivity](models/directivity.md) | Cones, duller behind a source with a size, what the room gets |
| [Faster than sound](models/supersonic.md) | Silence before the Mach cone, two sounds at once after it, one of them backwards; the sonic boom: two bangs and a rumble |
| [Time-varying filters](models/time-varying-filters.md) | Filter structures under modulation |
| [Cuts and teleports](models/cuts-and-teleports.md) | Switching without glides |
| [Loops and one-shots](models/loops-and-one-shots.md) | Dry signal, loop seams, voices |
| [Contacts](models/contacts.md) | When a body lands, how fast, and how loud that is |
| [Starter sounds](models/starter-sounds.md) | The sounds that come with SoundStage, computed from the physics of their sources |
| [Occlusion](models/occlusion.md) | Fresnel-zone visibility, the ways around an obstacle and what they cost, occluders, transmission, obstruction vs occlusion |
| [Ground reflection](models/ground-reflection.md) | Interference with the sound off the ground, by what the ground is made of; how the bake finds it |
| [Reverb](models/reverb.md) | EFX presets, synthetic impulse responses, the send and its distance law |
| [Mixing and loudness](models/mixing-and-loudness.md) | Stems, loudness and true peak, normalization, limiter, report |
| [Blender integration](models/blender-integration.md) | Speaker objects, instanced assets, occluder marking: manual and scripted workflows |
| [Culling](models/culling.md) | Skipping sources that do not matter within an error budget, in render and bake |
| [Level of detail](models/level-of-detail.md) | The far field: the loudest sources per group in full, the rest cheaply, for thousands of sources |

## Experiments

| | Experiment | Result in one line |
|---|---|---|
| [E01](experiments/E01-blender-speaker-baseline.md) | Blender's speakers as a baseline (Phase 0) | Same distance law and timing; no Doppler, stepped parameters, softer pan law, 16-bit only via a video render |
| [E02](experiments/E02-loop-crossfade.md) | Loop seam crossfade law (Phase 1) | Equal power +2.9 dB on correlated loops, linear −2.9 dB on uncorrelated; correlation-adaptive flat on both |
| [E03](experiments/E03-interpolators.md) | Fractional-delay interpolators | 4-point Hermite −27 dB at 10 kHz; 2× + pre-emphasis + optimal polynomial −85 to −110 dB to 20 kHz |
| [E04](experiments/E04-preemphasis.md) | Pre-emphasis for the optimal-2× read | Droop −1.2 dB at 10 kHz, −4.9 dB at 20 kHz; 63 taps fix it |
| [E05](experiments/E05-air-absorption.md) | ISO 9613-1 and its filter | Matches ISO 9613-2 Table 2; two sections with zeros (order 4) within 0.9 dB of ISO below 20 dB of loss and 2.4 dB to 60 dB, against 2.3 and 29 dB for 4 one-poles; 26 % cheaper; far field and full chain within 0.73 dB; a close pass at `doppler_factor` 2 moves a corner 25 % per control point, which an interpolated `h` did not survive (#42) |
| [E06](experiments/E06-ear-model.md) | Ear-model responses | Reference curves of head shadow, rear cue, pan laws, ITD for tuning |
| [E07](experiments/E07-retarded-time.md) | Retarded-time solver | Fixed point: 1.8 % pitch error at Mach 0.5; Newton: exact to 1e-9 s up to Mach 0.95 |
| [E08](experiments/E08-known-answers.md) | Phase 2 known answers | 343 m → 1.000000 s (1.076 s at −20 °C); 1111/909 and 1100/900 Hz; ITD 0.656 ms; clean cut |
| [E09](experiments/E09-flyby-doppler.md) | Doppler in the flyby | Rates 0.920–1.094 as expected; found and fixed a spline overshoot at a motion kink |
| [E10](experiments/E10-performance.md) | Render performance | 50 sources × 5 min in 42 s, 63 s with occlusion, reverb and stems (target 300 s) |
| [E11](experiments/E11-blender-raycast.md) | Ray casting in Blender (Phase 3) | Box BVH 5 µs per ray against 0.3–6 ms for `scene.ray_cast` (44 ms on a 24 000-object city); triangle BVH out of memory |
| [E12](experiments/E12-reverb.md) | Synthetic EFX reverb | Decay per octave band within 0.8 % (median) of the curve over all 113 presets; DRR −6.02 dB per doubling |
| [E13](experiments/E13-occlusion.md) | Occlusion response (from the visibility alone) | Hidden: −12.1 dB and the transmission low-pass within 0.15 dB; attack/release 136/330 ms; low band bends around an edge |
| [E14](experiments/E14-loudness-and-limiter.md) | Loudness report and limiter | LUFS, LRA and true peak equal to ffmpeg's meter; limiter holds −1 dBTP (−0.89 ideal, on a click) |
| [E15](experiments/E15-option-costs.md) | Execution time per option and source count | Render ≈ 3.7 s + 190 ms per source, bake ≈ 7.3 s + 380 ms (60 s shot); `doppler_factor` ≠ 1 2.5×, `occlusion_rate` linear in the per-source bake cost, `frame_set` 35 ms at 16 000 objects |
| [E16](experiments/E16-culling.md) | Culling against budget and source count | Default −40 dB: render 4–9 % and bake 3–6 % faster, error of the shot 4–10 dB below the budget; −20 dB: 1.3–1.7×; `doppler_factor` 0.5: 1.9–2.0×. Distant sources that fill an area carry a similar power share per octave of distance, so few can be skipped; memory (27 MB per source) is not reduced |
| [E17](experiments/E17-lens-and-pan.md) | Where a source at the frame edge is heard, against the lens | Camera mode ignores the lens: frame edge heard at 9° with 50 mm (HD screen edge 16.5°), 2.3° with 200 mm; `pan_reference = screen`: 16.5° for every lens |
| [E18](experiments/E18-traffic.md) | Thousands of flying cars with the far field (`detail_voices`) | 10 000 cars over 60 s at the default 64: render 172 s and 11.5 GB (every car in the full chain: 0.22 s and 25 MB per car); band levels within what other loop phases change, 0.6–0.7 dB at pitch 1 (p95); distance bands √2 apart; far field 0.25–0.4 dB duller at 1.6–6.4 kHz (0.6–1.3 dB before the full chain absorbed at the received, Doppler-shifted frequency, #40); direct-path visibility for far cars makes the bake 2.3–3.6× faster at no measurable render difference |
| [E19](experiments/E19-reverb-send.md) | Reverb send over distance with thousands of sources | EFX law (constant send): reverb 13–14 LU louder than 2000–10 000 cars, 94 % of it from cars beyond 100 m; revised law (Barron and Lee, then spreading): 3–4 LU below the cars, 1 % from beyond 1 km; far-field send with band air absorption matches the full chain within 0.2 dB up to 8 kHz (8–25 dB too bright before) |
| [E20](experiments/E20-render-memory.md) | Memory a near voice holds | 11.9 → 4.6 MB per near renderer (only the float32 prefiltered loop cycle kept, not the sample and two cycles in float64); 30 s of 1000 cars at 128: peak RSS 14.8 → 7.4 GB |
| [E21](experiments/E21-fast-motion.md) | Fast motion: rate clamp, reference delay, kinks | Sounds after a pass above Mach 0.75 were up to 3.8 s late (delay re-integrated from the clamped rate), now on time; `sync_to_picture` of a moving source 298 ms late at Mach 0.3, now on its frame; kinks relative to the neighbouring samples: velocity error on a 74 g curve 3 m/s → 0 |
| [E22](experiments/E22-source-motion.md) | Level of moving sources against an exact solution | Passes at 30 to 250 m/s within 0.02 dB of the field of a moving monopole; without the level change up to 22 dB off; a pass at 170 m/s is loudest 39 ms before the source is beside the listener and falls twice as fast as it rises; found a tick at the seam of loops with `loop_crossfade` 0 |
| [E23](experiments/E23-contacts.md) | When a body lands, and how fast | Simulated falls at 24 fps within 10 ms and 4 dB (95 %), median 0, against −47 to +1060 ms and 16 dB for the first sample that touches; boxes knock on every side, wheels never; about 0.5 ms per body and sample |
| [E24](experiments/E24-starter-sounds.md) | The starter sounds against their models and recordings | Plate modes 24 of 24 within published bounds; loops without a seam; octave levels of steps, ball and engine 0.8 to 2.8 dB from the mean of CC0 recordings, which differ by 2.0 to 3.3 dB among themselves |
| [E25](experiments/E25-reverb-balance.md) | Direct sound against reverberation: the send, and the presets against measured places | The send of the first engine made the balance depend on `ref_distance` (26 dB between 1 and 30 m), now it depends on the distance alone; against 270 recorded places the presets are 4.5 dB too wet indoors and 13.5 dB in the open air, where the engine takes 2.5 times their critical distance; mixes chosen by ear have 10 dB less reverb than their places, and so has the engine's |
| [E26](experiments/E26-ground-reflection.md) | The ground's reflection: formula, filter, level and cost | Within 0.4 dB of the exact interference over real grounds up to 8 kHz; over grass the first dip lies at 600 Hz where a delayed copy would put it at 2 kHz; the A-weighted level changes by −1 to +2.5 dB, single bands by +6 to −27 dB; half as much render time again |
| [E27](experiments/E27-behind-obstacles.md) | What comes around an obstacle: the ways, their attenuation, what they cost | Behind a house −18 dB at 500 Hz and −23 dB at 4 kHz in the middle, −9.5 and −17 dB just behind its corner, where every hidden source had −12.6 and −21; 5 to 9 dB (rms) from Fresnel's integrals behind a rising wall, 7 to 13 before; the rays find the shortest way around up to four houses within 1 dB in 95 % of all places; 1 ms per hidden source and sample |
| [E28](experiments/E28-near-the-head.md) | A source close to the head: level difference, direction, passing through | Nearness adds 9 dB between the ears of a sphere at 0.25 m and 23 dB at 0.12 m, hardly depending on frequency; all of it on top of the limit was too much by ear, half of it takes the pan's difference at the side from 12 dB to 14 and 19 dB there; a source at 0.5 m beside the ear is no longer panned to 63°; a tone passing through the head at 10 m/s stays 59 dB clean |
| [E29](experiments/E29-directivity.md) | A source that faces away: what goes around it, what the room gets | Behind a talker 4 dB are missing at 125 Hz and 26 dB at 8 kHz; the closest cone for all frequencies is off by 4.9 dB (rms), one with the size of the head by 2.1 dB; with the send by radiated power, a talker's treble is 6 dB drier facing the listener and 22 dB wetter from behind |
| [E30](experiments/E30-faster-than-sound.md) | A source faster than sound, against a sound field summed emission by emission; the sonic boom against published ones | Silent before the cone, then within 0.001 dB with a residual of −72 dB or less; with one emission per moment 8 dB were missing at Mach 1.5 and everything at Mach 2; boom of an airliner 74.3 Pa and 0.170 s where NASA states 74 and 0.17; for rifle bullets 4 dB below Whitham's law |
| [E31](experiments/E31-first-keyframe.md) | A motion that starts at full speed with the first keyframe; vehicles behind their own bodies | A car at 24 m/s was heard standing for 0.36 s and then stepped up by 1.2 semitones, a racer by 12; followed straight back 0, in curves and when braking under 10 cents. The body of a car at 40 m/s hid its own sound beyond 168 m, now never |
| [E32](experiments/E32-ambisonics.md) | Ambisonic output for 360° videos | Sounds where Blender's panorama shows them, within 0.003°; order 1 plays a source over 115°, order 3 over 56°, order 7 over 28°; order 1 renders as fast as stereo, order 7 takes four times as long; the reverb of 113 presets as strong as in stereo |
| [E33](experiments/E33-binaural.md) | Headphones, through a measured head | Filters of a direction that was not measured within 0.4 dB on the ear's own side and 1.6 dB behind the head, up to 16 kHz; delays within 17 µs; the decoder of the far field within 2 and 4 dB; behind differs from ahead by up to 21 dB at an ear; a source costs twice what it does in stereo |
| [E34](experiments/E34-surround.md) | 5.1 and 7.1, as they arrive at the ears | In the picture the time between the ears is right within 2 µs (stereo 14); a source at the side is heard at 58° in 5.1 and at 80° in 7.1; behind, 5.1 knows left, right and middle; folded down to stereo a source is up to 2.3 dB louder or 3 dB softer; the same power as in stereo, 10 to 20 % more time |
| [E35](experiments/E35-two-bangs-and-rumble.md) | How a sonic boom sounds near the ground | Shocks rise in 0.05 to 20 ms there, not as steeply as calm air leaves them; the noise behind them within 1.2 dB of Crow's law; a jet's engine had been as loud as its boom at the cone, 25 dB above rest where real ones gain 7 to 14, now 15; two bangs 0.12 s apart preferred by ear over the 32 ms of physics |
| [E36](experiments/E36-outside-the-head.md) | What puts a sound outside the head on headphones | Without reverberation a sound ahead is the same at both ears; in a room the level difference between them moves by 2.0 to 2.1 dB from moment to moment, with a preset 10 dB below its place by 1.1, at the level of the place by 2.1; that level preferred by ear on headphones |

## Conventions

- **One page per model**: the model with its formulas, a table of choices with the alternatives and
  why they lost, the implementation (files and functions), verification (tests, experiments),
  limits and open questions, references. When a model changes, its page changes in the same
  commit, together with the spec and the tests.
- **Experiments are reproducible**: every number in an experiment page comes from a script in
  [experiments/scripts/](experiments/scripts/), run from the repository root in the venv
  (`.venv/bin/python research/experiments/scripts/eNN_*.py`); scripts print the tables and write
  figures to [figures/](figures/). E01, E09, E11, E13, E15, E16, E18, E23, E27 and one part each of E26 and E32 need Blender on `PATH` (E19 and E20 need E18's scenes), E14 and one part of E34 need ffmpeg,
  one part of E24 the recordings that `examples/showcase/sounds/fetch.py` gets, E25 downloads its impulse responses, and E33
  its measurements of heads (90 MB; needs `h5py`).
- **Corrections stay visible**: when a measurement turns out wrong, the page says what was wrong and
  shows the corrected result, instead of silently replacing it.
- **Papers**: [papers/](papers/README.md) lists every source with what it is used for;
  `python3 research/papers/fetch.py` downloads the openly accessible PDFs into the gitignored
  `research/papers/pdf/`.
- Survey of existing tools, libraries and formats: [survey.md](survey.md).
