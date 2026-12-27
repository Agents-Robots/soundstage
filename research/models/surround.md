# Surround: 5.1 and 7.1

Loudspeakers around the listener, as in cinemas and home theaters. With `channels = "5.1"` or `"7.1"` the mix has a channel for each of
them. It is made for a listener in the middle who looks at the screen; what ears do to a sound from the side or from behind is left to that listener's own.

## Model

The loudspeakers stand at the height of the ears, at the azimuths of ITU-R BS.2051:

| | L, R | C | Lss, Rss | Ls, Rs | Lrs, Rrs |
|---|---|---|---|---|---|
| 5.1 | ∓30° | 0° | | ∓110° | |
| 7.1 | ∓30° | 0° | ∓90° | | ∓135° |

**A source** sounds from the two loudspeakers beside its direction. When both play the same signal, the sound pressure in the middle moves at low frequencies as if it came
from the sum of the two directions, each times its gain. The gains that make this sum point to the source are those of the tangent law. For a source at `θ`
between loudspeakers at `θ_1` and `θ_2`:

```
g_1 ∝ sin(θ_2 − θ),     g_2 ∝ sin(θ − θ_1),     g_1² + g_2² = 1
```

This is vector base amplitude panning (Pulkki 1997) in the plane. The power is constant, so a source is as loud as in the stereo mix wherever it is.

**Above and below** there is no loudspeaker. Up to 45° of elevation a source keeps its azimuth. From there on a growing share of its power, all of it overhead, comes from
all loudspeakers but the centre alike. A source that passes through the camera spreads in the same way, since its direction gets shorter than 1 within two head radii.

**The picture** covers about 33° of what the listener sees, whatever the lens showed. As in stereo, a source in the frame is heard where the screen shows it, and
from the edge of the frame to the side (90°) the directions are stretched evenly ([screen-relative panning](panning.md)). C is what fixes the middle of the picture
for those who do not sit in the middle: a source seen there comes from it alone.

**Reverberation** comes from all loudspeakers but C with equal power. The tail is noise of its own in each of them. Each early reflection has a direction, drawn at
random, and is shared like a source. The whole has the power that the preset has in stereo, so the balance with the direct sound is the same.

**A room recorded in ambisonics** as an impulse response is decoded all-round (Zotter and Frank 2012): 5000 directions are spread evenly over the sphere, the sound of
each is what a microphone of the order hears in that direction, and each is panned as a source. Loudspeakers that stand close together
then get less each than those that stand apart.

**Sounds without a place** stay in L and R, as they were mixed.

**LFE** stays empty. BS.775 has it for effects in addition to the main channels, which "must contain all the essential programme elements"; it is played 10 dB louder than they are, and is often left out
of a mix folded down to stereo. It is not the channel of the subwoofer: at home the receiver's bass management takes the bass of all channels there.

### Loudness

BS.1770 adds the powers of all channels but LFE, those of loudspeakers between 60° and 120° to the side with 1.41 times the weight (+1.5 dB). That is Ls and Rs in 5.1, and Lss
and Rss in 7.1; the backs of 7.1 have the weight 1. pyloudnorm takes five channels at most, so `engine/loudness.py` measures all formats, with pyloudnorm's two filters.

ffmpeg's meter gives the backs of 7.1 the 1.41 of the sides. A sound from behind reads 1.5 LU more there
([E34](../experiments/E34-surround.md)).

## What the format can do

Below about 1.5 kHz a sound is placed to the left or right mostly by the time between the ears. By how much the left ear hears a source on the right later, calculated for a listener in the middle with the ears of a KU 100
([E34](../experiments/E34-surround.md)):

![Time between the ears over the azimuth of the source: a real one, stereo, 5.1 and 7.1](../figures/e34_ears.png)

- **In the picture** both formats are right within 2 µs. The stereo pair, without C, is off by 14.
- **At the side** 5.1 has nothing between 30° and 110°: a source at 90° has the time of one at 58°. In 7.1 it is that of one at 80°.
- **Behind** Ls and Rs of 5.1 stand 140° apart. From about 133° on a source has no time difference left, as if it stood straight behind. 7.1 follows the source, with 45 µs of
  error on average, about 4° there.

Between the ears the level in the treble is off by up to 5 dB in both, since two loudspeakers reach each ear by two ways.

## Files

| | Order of the channels | Source |
|---|---|---|
| WAV (with channel mask), FLAC | 5.1: L R C LFE Ls Rs. 7.1: L R C LFE, **backs, sides** | [Microsoft](https://learn.microsoft.com/windows-hardware/drivers/audio/channel-mask) |
| Mixing programs (SMPTE) | 5.1: the same. 7.1: L R C LFE, **sides, backs** | reports of users, for [Nuendo](https://forums.steinberg.net/t/7-1-weird-channel-order-in-all-nuendo-version/997965) |
| YouTube | 5.1 in AAC or Opus, beside a stereo track; no 7.1 | [YouTube Help](https://support.google.com/youtube/answer/1722171) |

SoundStage writes the order that belongs to the mask, and the mask, so programs that read it get each channel right. libsndfile writes a wrong mask for eight channels
(0xFF, the loudspeakers of a cinema with five in front), so SoundStage corrects it in the finished file. No import into a mixing program was tried.

## Choices

| Question | Choice | Alternatives and why not |
|---|---|---|
| Rule for two loudspeakers | Tangent law for amplitudes, constant power ([ADR 0025](../../docs/adr/0025-loudspeakers-around-the-listener.md)) | For powers: 34 instead of 2 µs of error in the picture, 102 instead of 45 behind in 7.1; slightly better at the sides of 5.1 only. Amplitudes that add up to 1: 3 dB softer half way in a real room. |
| Number of loudspeakers per source | One or two | Always three or more, for an even spread: wider everywhere to hide that a source on a loudspeaker is narrow. |
| Above, below | Azimuth up to 45°, then from all around | Azimuth all the way: a source that passes overhead jumps from front to back. |
| Screen | Azimuths turned as in stereo, 16.5° for the edge | True azimuths (`pan_reference = "camera"`): with a wide lens what is seen at the edge comes from beside the screen, with a telephoto from its middle. |
| Time difference, head shadow, rear cue | None | They stand in for what stereo lacks. With loudspeakers at the side and behind the listener's own head does it. |
| C in the reverberation | Left out | With it the ears are slightly better off below 1 kHz and worse at 4 kHz, and the place of dialogue is less clear. |
| Level of the reverberation | The power it has in stereo | The loudness it has in stereo: the weight of BS.1770 for loudspeakers at the side would make the room 0.9 dB softer in 5.1 (0.5 in 7.1). |
| LFE | Empty | A low-pass of everything: heard twice, 10 dB louder, and gone in the fold-down. |
| Stereo reverb files | On L and R | Spread to the surrounds: a different room than the recorded one. |
| Loudness meter | Our own, checked against pyloudnorm | pyloudnorm where it can, another one for 7.1: two meters that have to agree. |

## Implementation

`engine/layout.py`: names, order, azimuths, weights and mask. `engine/surround.py`: `gains`, `diffuse`, `bed`, `decoder`. `panning.through_screen` turns places to the screen,
`panning.SurroundPanner` reads the delay line once and applies a gain per channel; the far field places its sources the same way. `reverb.synthesize` makes tail and reflections per
loudspeaker. `mix.py` writes the files and their mask, `engine/loudness.py` measures. `preview.py` folds down to stereo after BS.775 to play the mix.

## Verification

- `tests/test_surround.py`: gains against the tangent law and the sum of directions; rendered sources all around, with the level of every loudspeaker within 0.1 % and the power of the stereo mix; sources in the frame at the
  azimuth of their place on the screen; far field as near; the reverb's power, share by loudspeaker and independence; recorded rooms in ambisonics; loudness against pyloudnorm in 5.1; order and mask
  of the files; the preview's fold-down.
- [E34](../experiments/E34-surround.md): what the ears get, decoders for ambisonics, the reverb of all presets, folding down, ffmpeg's loudness by channel, cost.

## Limits

- **Nobody has listened to it.** What is known is computed for one head in the middle of a room without walls.
- **Away from the middle** the nearer loudspeaker is ahead, by more than a millisecond after half a metre, and pulls everything to itself that lies between two of them.
- **Sources behind in 5.1** are left, right or straight behind, nothing between.
- **Folding down** is not neutral: +2.3 dB for a source half way between C and R, −3 dB for one behind, 1.2 to 1.8 dB less reverberation. Render the stereo mix from the scene
  instead: `channels = "stereo"`.
- The **ground's reflection** comes from the direction of the direct sound.
- **No Atmos, no loudspeakers above.** A row of loudspeakers at the ceiling needs gains for three loudspeakers and a format that carries them.

## References

- V. Pulkki, "Virtual Sound Source Positioning Using Vector Base Amplitude Panning", J. Audio Eng. Soc. 45(6), 1997 (`pulkki1997`).
- F. Zotter, M. Frank, "All-round ambisonic panning and decoding", J. Audio Eng. Soc. 60(10), 2012 (not read).
- Recommendation ITU-R BS.775-4, *Multichannel stereophonic sound system with and without accompanying picture*, 2022 (`itu775`): azimuths of 5.1, LFE, folding down.
- Recommendation ITU-R BS.2051-3, *Advanced sound system for programme production*, 2022 (`itu2051`): azimuths of 5.1 (system B) and 7.1 (system I).
- Recommendation ITU-R BS.1770-4, 2015 (`itu1770`): weights by direction (annex 3).
- K. Hiyama, S. Komiyama, K. Hamasaki, "The minimum number of loudspeakers and its arrangement for reproducing the spatial impression of diffuse sound field", AES 113th Convention, 2002 (not read): on
  how many loudspeakers a diffuse field needs.
