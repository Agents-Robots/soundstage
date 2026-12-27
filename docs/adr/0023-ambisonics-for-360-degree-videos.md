# 0023. A 360° video gets ambisonics (AmbiX) with the camera's axes

- Status: Accepted
- Date: 2026-12-27
- Ticket: #62

## Context

SoundStage mixes for a picture with a frame: two channels, sources panned to where the screen shows them
([ADR 0005](0005-output-48k-float-wav-frame-aligned.md), [ADR 0007](0007-stereo-ear-model.md)). A panoramic camera has no frame, and whoever watches its
video turns the head: the file has to hold the directions of all sounds, and the player makes two channels of them. YouTube and VR
players take ambisonics for that, Resolve imports it, and FR-53 asks for it.

## Decision

1. **The scene setting `channels` says what the channels of the file are**: `stereo` (default) or `ambisonic`. It is separate from `panner`, which
   says how two channels place a source.
2. **The format is AmbiX**: channels by their number (ACN), SN3D. `ambisonic_order` from 1, the default and all that YouTube
   plays, to 7.
3. **The axes are the camera's**, with its pitch and roll: the middle of Blender's equirectangular picture is straight ahead.
4. **Nothing that belongs to ears, screen or lens is in the file**: no time difference, head shadow, rear cue, screen mapping. The player adds the
   ears.
5. **Sounds without a place come from the left and the right** (±90°), so that a player that makes stereo of the file as RFC 8486 says
   gives them back unchanged. The file has no extra channels that stay with the head.
6. **Loudness is that of the first channel, W**: the sound at the listener from all directions. The limiter turns all channels down
   together.

## Alternatives considered

- **`panner=ambisonic`**: a panner places a source on given channels. 5.1 and ambisonics change the channels, and reverb, loudness and file
  formats with them.
- **FuMa or N3D**: no player for 360° videos asks for them; both can be made from AmbiX by reordering and scaling.
- **Order 3 by default**: twice as sharp, but YouTube takes order 1 only, and the file is four times as large.
- **A level horizon**, the camera's pitch and roll taken out: Blender's panorama turns with the camera, and so must the sound.
- **Four channels and two more for sounds that stay with the head** (RFC 8486's non-diegetic pair, "head-locked stereo" at YouTube), filled with
  the sounds without a place: right for music and a narrator, wrong for wind and a crowd, and unknown to Resolve and to players of higher
  orders. Two renders and one ffmpeg command make such a file where it is wanted ([usage](../usage.md#360-videos)).
- **Music at the front (±30°)**: made stereo of, it would come back narrower, with half the difference between left and right.
- **Ambisonics as the master of every render**, decoded to stereo at the end: at order 7 a source is as wide as 28°; the
  stereo panner places it exactly where the screen has it.

## Consequences

- Buses, reverb, loudness and files take their channels from a layout (`engine/layout.py`) instead of assuming two. Further layouts
  (5.1, 7.1) have a place to go.
- A render costs as much as in stereo at order 1 and eight times that at order 7
  ([E32](../../research/experiments/E32-ambisonics.md)); its files grow with `(order + 1)²`.
- A stereo sound without a place is up to 3 LU louder on W than in the stereo mix, so `make` turns such a mix down further.
- SoundStage writes the sound; joining it to the picture and marking the video as 360° stays with ffmpeg and YouTube's metadata tool
  ([usage](../usage.md#360-videos)).
- Scene files keep their version: both settings have defaults that render the stereo mix.
