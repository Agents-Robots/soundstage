# Ambisonics

Sound from all around, for 360° videos: the viewer turns the head, and the player makes of the file what the two ears hear in the
direction of view. With `channels = "ambisonic"` the mix holds the sound at the camera as harmonics of its direction, in the format
AmbiX.

## Model

A sound from one direction `n` is a pattern on the sphere around the listener. Spherical harmonics describe it as sines and
cosines describe a period of a wave: degree 0 is the same in all directions, degree 1 has one positive and one negative side, and
every further degree adds finer patterns. An order `N` keeps the degrees up to `N`, `(N + 1)²` channels. A source with the signal `s`
adds

```
B_lm = s · Y_lm(n),      l = 0 … N,  m = −l … l,      channel l (l + 1) + m
```

In order 1 these are four signals: `W = s`, and `Y`, `Z`, `X` = `s` times the components of `n` to the left, up and ahead. The formulas for all degrees
are in the [spec](../../docs/spec/signal-model.md#ambisonics).

The format says three things, on which files differ and by which a wrong reading turns the sound around:

- the **order of the channels**: ACN, `l (l + 1) + m`, so W, Y, Z, X;
- the **normalization**: SN3D. No channel is louder than W, whatever the direction, and in a sound from all sides alike the channels of
  degree `l` have `1 / (2l + 1)` of the power of W;
- the **axes**: X ahead, Y to the left, Z up; azimuth grows to the left.

What reaches the camera is the same as in stereo: distance, delay, Doppler, air, cones, occlusion, ground, the source's motion. Only the last
step differs. A stereo panner turns the direction into two gains, a delay and a shelf; here it turns into `(N + 1)²` gains, and
the delay line is read once instead of once per ear.

A **player** turns the harmonics with the head (each degree mixes only with itself), plays them on virtual loudspeakers around the listener
and filters each with the head-related response of its direction. Few channels make a wide source: with the weights that bundle the energy most
(max r_E: degree `l` times `P_l(cos(137.9° / (N + 1.51)))`, Zotter and Frank 2012, as given in Zotter 2024), a source of order 1 is played within 115° at −3 dB, of order 3 within
56°, of order 7 within 28° ([E32](../experiments/E32-ambisonics.md)).

![Level of one source over the angle from it, for orders 1, 3 and 7](../figures/e32_orders.png)

**Reverberation** comes from everywhere. The late tail of a preset is noise of its own in every channel, with the powers `1 / (2l + 1)` of a
diffuse field, so it stays diffuse however the head turns. Each early reflection has a direction, drawn at random. W has
the energy that the preset has in stereo, so the balance with the direct sound is the same.

**Sounds without a place** come from two loudspeakers at ±90°: `W = L + R`, `Y = L − R`. The stereo that RFC 8486 suggests to a
player without head tracking, `(W + Y) / 2` and `(W − Y) / 2`, is then the file as it was.

### Loudness

BS.1770 is defined for loudspeakers, and harmonics are none. The loudness is measured on W: it is the sound pressure where the listener is, does
not change when the head turns, and is what a mono player plays (RFC 8486). For a source with a place it equals the loudness of the stereo mix, since the
pan laws keep the power. For a sound without a place it depends on how alike left and
right are, because they add up in W as pressures: 3 LU more than in stereo for equal ones, the same for independent ones, silence for
opposite ones. Music with a strong middle therefore counts up to 3 LU too much, and `make` turns such a mix down by as much too far.

The limiter turns all channels down by the same gain, for the peak of the loudest one. A gain that differed between
channels would move the sources.

## Who reads it

| | Order | File | Source |
|---|---|---|---|
| YouTube | 1, also with two more channels that stay with the head | PCM in MOV, AAC or Opus in MP4, 48 kHz, plus a mark that Google's metadata tool writes | [YouTube Help](https://support.google.com/youtube/answer/6395969) |
| DaVinci Resolve Studio | up to 5 since version 19, 6 and 7 since 21.2.1 | WAV in AmbiX; ambisonics has to be switched on in the preferences | [New Features Guide 19](https://documents.blackmagicdesign.com/SupportNotes/DaVinci_Resolve_19_New_Features_Guide.pdf), p. 69–70; [CineD on 21.2.1](https://www.cined.com/davinci-resolve-21-2-1-released-ambisonic-microphone-support-2048-audio-buses-panasonic-v-log-rw2/) |
| Opus | up to 14 | channel mapping families 2 and 3 | [RFC 8486](https://www.rfc-editor.org/rfc/rfc8486.html) |

The file for YouTube was made and marked as [described](../../docs/usage.md#360-videos), and ffmpeg reads it as a spherical video with first-order ambisonics. It
was not uploaded, and no import into Resolve was tried.

## Choices

| Question | Choice | Alternatives and why not |
|---|---|---|
| Format | AmbiX (ACN, SN3D) ([ADR 0023](../../docs/adr/0023-ambisonics-for-360-degree-videos.md)) | FuMa (W 3 dB lower, W X Y Z): older microphones and plugins, ends at order 3. N3D: louder channels at higher degrees, which clip first. Both follow from AmbiX by fixed factors. |
| Order | 1 by default, up to 7 | 3 by default: YouTube takes order 1 only. Beyond 7: a minute at order 7 already has 737 MB. |
| Axes | The camera's, with pitch and roll | The camera's heading on a level horizon: Blender's panorama turns with the camera, so picture and sound would come apart by the pitch. |
| Direction | The one at which the sound arrives, as in stereo (the source where it was when it sent) | Where the picture shows the source: they differ by the angle that it moves while the sound is on its way. A jet is seen ahead of its sound, in 360° as in life. |
| Close to the camera | Within two head radii the harmonics fade with `r^l`, as solid harmonics | The exact near field, a boost of the higher degrees towards low frequencies: it grows without bound, and the player would have to know the radius of its loudspeakers. Direction kept to the end: jumps when something passes through the camera. |
| Ears | Nothing of them in the file | Time differences and head shadow baked in: the player adds its own, and they would be wrong as soon as the head turns. |
| Sounds without a place | Loudspeakers at ±90° | At ±30°: half the width is lost in a stereo player. W only: mono. |
| Reverb | Synthesized in harmonics | The stereo response from two sides: the room would have a left and a right, and turn with the head's axis. An own bus for each direction: many convolutions for the same diffuse field. |
| Culling | By W | By the loudest channel: the same, since W is the loudest. |

## Implementation

`engine/ambisonics.py`: `encode` (harmonics by recursion, from the vector itself without angles, so there is no pole where azimuth jumps), `diffuse`,
`bed`. `engine/layout.py`: names and order of the channels, which of them are measured. `panning.AmbisonicPanner`: one read without delay, `(N + 1)²` gains;
the far field places its sources the same way. `reverb.synthesize`: noise and reflections per channel. `mix.py` writes WAV (as RF64 above 4 GB) and FLAC up to
8 channels; MP3 and Ogg are refused.

## Verification

- `tests/test_ambisonics.py`: the harmonics up to degree 7 against scipy's, order and signs of the first four channels, SN3D's bound; rendered sources
  in six directions, exact within 0.01° and at the level of the stereo mix; a source through the camera without a jump; far field as near; beds back
  in stereo; the reverb diffuse and as loud as in stereo; loudness on W; the files.
- `tests/test_blender_ambisonic.py`: three glowing balls in a panorama that Blender renders, the camera turned about three axes, are seen where the file has their sounds, within
  0.1°.
- [E32](../experiments/E32-ambisonics.md): twelve such balls, within 0.003°; what each order costs, the reverb of all presets, loudness of beds.

## Limits

- **How it sounds** depends on the player: its decoder, its head-related responses, the headphones. None was tested, and nobody has listened to it.
- **Order 1 is blurred.** Sources close to each other are told apart by the picture, not by ear. `ambisonic_order` helps where the player takes it.
- **Close sources** have no level difference between the ears beyond that of their direction, unlike in the
  [`hybrid` panner](panning.md#close-to-the-head).
- The **ground's reflection** comes from the direction of the direct sound instead of from below. At a camera 1.7 m high, for a source
  at the same height 10 m away, that is 19° off.
- A **panoramic camera in stereo** has no frame edges: the mix then pans by the direction relative to the camera and the render says so.
- Stereoscopic panoramas have two eyes and one sound; the camera's own position is used.

## References

- F. Zotter, "Ultraspherical/Gegenbauer polynomials to unify 2D/3D Ambisonic directivity designs", arXiv:2401.00813, 2024 (`zotter2024`): max r_E weights,
  eq. (46) and (137).
- F. Zotter, M. Frank, "All-round ambisonic panning and decoding", J. Audio Eng. Soc. 60(10), 2012: where these weights come from (not read).
- J. Skoglund, M. Graczyk, "Ambisonics in an Ogg Opus Container", RFC 8486, 2018: channel numbers, normalization, stereo and mono from ambisonics.
- C. Nachbar, F. Zotter, E. Deleflie, A. Sontacchi, "ambiX – A Suggested Ambisonics Format", Ambisonics Symposium 2011 (not read; the format as given in
  RFC 8486 and by [libambix](https://iem-projects.github.io/ambix/apiref/format.html)).
- F. Zotter, M. Frank, *Ambisonics*, Springer 2019, [open access](https://doi.org/10.1007/978-3-030-17207-7) (not read): the textbook.
