# 0024. A mix for headphones goes through a measured head, kept as harmonics of the direction

- Status: Accepted
- Date: 2026-12-27
- Ticket: #62

## Context

[ADR 0007](0007-stereo-ear-model.md) chose a stereo mix that works on loudspeakers and headphones, and left binaural output for later (FR-52). On
headphones that mix has no above and no below, and behind is a level and a low-pass. What tells these apart is the filtering by head and outer ears. It is
measured for some hundred to some thousand directions, on dummy heads and on people, and published in SOFA files.

Three things have to be decided: how a set of measurements becomes a filter for a source that moves through all directions, how hundreds of distant sources and
the reverberation get the same ears at a bearable cost, and whose head is used by someone who has no measurement of their own.

## Decision

1. **`panner = "binaural"`, with `hrtf` for a set of one's own** (a SOFA file). It places sources on the two channels that a stereo mix has, so it is a panner and not a
   value of `channels`.
2. **A head is a function of the direction**: each response is split into a delay and a filter of minimum phase, and both become spherical harmonics,
   of order 8 and 15. The engine never looks for the nearest measurement.
3. **The mean over all directions is made flat** (diffuse-field equalization), which suits headphones made for the diffuse field and takes the tone of the
   measuring loudspeaker and microphones away.
4. **SoundStage comes with a Neumann KU 100**, from the SADIE II database, both ears equal: 123 KB of coefficients in the package, under the Apache
   License.
5. **The far field and the reverberation are ambisonics of order 3**, decoded once per group with filters fitted to the same head (magnitude least
   squares).
6. **What the measurements contain is not added again**: no pan law, time difference, head shadow, rear cue or screen mapping. Only the growth of the level difference
   close to the head ([ADR 0020](0020-level-difference-close-to-the-head.md)) is added, since a set is measured at one distance.
7. **Sounds without a place stay as they are**, left on the left and right on the right.
8. **`hybrid` stays the default.** A binaural mix is for headphones; on loudspeakers the filters of the ears are heard twice, as coloration.

## Alternatives considered

- **The nearest measured response, or a mean of the nearest three**: the first jumps while a source moves, the second mixes shifted waves unless the delay is
  apart, and both need the whole set in memory and a search at every control point. In a dense set the nearest response is more accurate than the harmonics, by up to 0.8 dB
  ([E33](../../research/experiments/E33-binaural.md)).
- **Virtual loudspeakers for all sources**, or everything through ambisonics: cheap and simple, but above 1.9 kHz (order 3) only the mean of the magnitudes is
  right. The loudest 64 sources of each group get their own filters instead.
- **Principal components of the magnitudes**: fewer products per direction, for one more step that has to be explained. The products are a small part of what a source
  costs.
- **The head's own model** (sphere, pinna notches from formulas): nothing to license, and nothing that is known to sound like a real ear.
- **KEMAR or a person as the default head**: in the listening test of the SADIE II sets the KU 100 was preferred overall, closely before KEMAR, and 81 % of the listeners
  liked it better than their own ears.
- **No default head, only SOFA files**: the first try would begin with a search for a file in a format that few know.
- **The left and right ear as measured**: they differ by up to 3.7 dB in the treble. A mix would then change with left and right
  exchanged. A user's own set keeps its two ears.
- **Mapping the directions to the screen**, as `hybrid` does: on headphones there is no screen at a known angle, and a filter for another direction than the one of the delay
  would tell the ear two places.

## Consequences

- A source costs twice what it costs with `hybrid`, near or far ([E33](../../research/experiments/E33-binaural.md)).
- Behind, above and below are heard as such by those whose ears resemble the head's; others need a set of their own, or hear sounds in front as behind.
- The package has a data file that is not rebuilt from a script without a download. `tools/make_hrtf.py` makes it from the measurement, and its licence lies beside it.
- Reading SOFA files needs `h5py`: the optional dependency `soundstage[hrtf]`, and one more wheel in the Blender extension.
- Panners have a bus of their own (`Panner.bus`) and a decoder to the output, which other formats with loudspeakers can use.
- Scene files keep their version: `hrtf` has a default, and `binaural` is a new value of `panner`.
