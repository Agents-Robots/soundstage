# 0025. 5.1 and 7.1 are channels of the output, played by the two loudspeakers beside a source

- Status: Accepted
- Date: 2026-12-27
- Ticket: #62

## Context

Films are mixed for loudspeakers around the listener: 5.1 at home and on YouTube, 7.1 in cinemas and on discs. [ADR 0007](0007-stereo-ear-model.md) made stereo the target, and
[ADR 0023](0023-ambisonics-for-360-degree-videos.md) gave other channels a place, `channels`. For loudspeakers it has to be decided which ones there are and in which
order the file has them, how a source between two of them is shared, what the picture does to directions, and what the centre and the subwoofer get.

## Decision

1. **`channels = "5.1"` and `"7.1"`**, beside `stereo` and `ambisonic`. The `panner` has no effect then.
2. **The loudspeakers stand where ITU-R BS.2051 has them**: 0°, ±30° and ±110° (system B), or 0°, ±30°, ±90° and ±135° (system I).
3. **The file has the order and the channel mask of WAVE files**: L R C LFE, then the surrounds; in 7.1 the backs before the sides. FLAC has the same order.
4. **A source sounds from the two loudspeakers beside its direction**, by the tangent law at constant power (vector base amplitude panning). There is no loudspeaker above or below: the steeper the
   direction, beyond 45°, the more comes from all around.
5. **The picture keeps its place on the screen**: `pan_reference = "screen"` turns the direction before it is shared, with the same `screen_edge_deg` as in stereo.
6. **No time difference, head shadow or rear cue.** The listener's own ears hear loudspeakers that stand to the side and behind.
7. **Reverberation comes from all loudspeakers but the centre**, with the power that it has in stereo. Every early reflection has a direction of its own.
8. **The LFE channel stays empty.** Sounds without a place are left and right, as in the stereo mix.
9. **Impulse responses recorded in ambisonics are decoded all-round**: the field is sampled in many directions, and each is panned as a source.
10. **SoundStage measures loudness itself**, after BS.1770-4, with the weights that it gives each direction. pyloudnorm's filters stay.

## Alternatives considered

- **A panner `surround`**: a panner places a source on given channels. Reverb, loudness, files and the sequencer have to know the channels as well.
- **Loudspeaker positions as settings**: a mix is made for a standard. Whoever has the loudspeakers elsewhere has a receiver that is told so.
- **The order of the cinema (SMPTE), sides before backs in 7.1**: the usual one in mixing programs, but a WAV file says by its mask which channel is which, and the mask's order is fixed. A file in
  another order would be played wrongly by everything that reads the mask.
- **The tangent law for powers**: a source in the picture then arrives with 34 instead of 2 µs of error between the ears ([E34](../../research/experiments/E34-surround.md)).
- **All sources through ambisonics and the decoder**: one more step that blurs. Even in order 3 a source is spread over 26° (7.1) or 36° (5.1), and is heard up to 11° or 24° beside its place.
- **A spread for each source**, so that it does not jump from loudspeaker to loudspeaker behind the listener: Ls and Rs of 5.1 stand 140° apart, and more loudspeakers do not close the gap.
- **Bass to LFE**: BS.775 keeps the channel for additional effects, not for the bass of the mix, and it is often left out where a mix is folded down. It is also played 10 dB louder than the others.
- **Centre in the reverberation**: at the ears it changes little (E34), and the centre is where a film has its dialogue.
- **Ambience spread to the surrounds** (upmix): changes the recording, with a result that nobody asked for.
- **pyloudnorm for all**: takes five channels at most, in an order without LFE.
- **Dolby Atmos or ADM objects**: a mix of objects is made in a mixing program, for which SoundStage has stems.

## Consequences

- A 5.1 or 7.1 mix takes 10 to 20 % longer than a stereo one, and three or four times the space (E34).
- Beside and behind the listener a 5.1 mix is as vague as the format: a source at 90° is heard at about 60°, and from 133° on as straight behind. 7.1 closes most of that.
- Folded down by a player, a mix gets louder between centre and front loudspeakers and softer behind. A stereo mix should be rendered from the same scene, not folded down.
- In mixing programs that number the channels instead of reading the mask, sides and backs of a 7.1 file have to be exchanged ([usage](../usage.md#surround-51-71)).
- Other layouts, with loudspeakers above for example, need an entry in `engine/layout.py` and gains in three dimensions.
- Scene files keep their version: `channels` has two new values.
