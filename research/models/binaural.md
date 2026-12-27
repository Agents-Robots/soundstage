# Binaural: a mix for headphones

Two ears, one sound, and still we hear whether it comes from above, from behind or from ahead: head and outer ears filter it, for every
direction differently. With `panner = "binaural"` each source goes through these filters, measured on a real head, and headphones bring to each
ear what it would have heard there.

## Model

What a sound from the direction `n` meets on its way to one ear is a **head-related impulse response**, or its spectrum, the head-related transfer function
(HRTF). It holds everything that tells directions apart:

- the **time** by which one ear hears it before the other, up to 0.7 ms;
- the **level difference**, small at low frequencies and larger at high ones: 14.7 dB for white noise at the side
  ([E33](../experiments/E33-binaural.md));
- **notches and peaks**, from what the outer ear does to the wave. They move with the height of the source and differ between ahead
  and behind, by up to 21 dB in a band. They are the only cue where time and level are the same for both ears: on the circle from ahead over
  the top to behind.

`hybrid` has the first two in formulas (a [sphere](head-shadow.md), a [delay](itd.md)) and at half their strength, since they disturb on loudspeakers. The
third exists only as a measurement, and it differs from person to person.

### From measurements to all directions

A set has some hundred to some thousand directions; a source moves between them. A response and that of the next direction differ first of all in
time: a mean of both would be a comb filter. So each response `h(n, t)` is taken apart:

```
h(n, t)  ≈  g(n, t − τ(n))          g: the filter of minimum phase with the magnitudes of h,    τ: the delay that is left
```

`τ` comes from the phases between 200 Hz and 1.5 kHz, where the ears compare phases. That these two describe a head-related response well is an
old finding (Cheng and Wakefield 1999), and the usual form for moving sources.

Both parts are smooth over the sphere, and are written as spherical harmonics, the same that [ambisonics](ambisonics.md) use: `τ` up to order
8, every tap of `g` up to order 15. A direction's filter is then a sum of 256 products per tap, for any direction, without a search and without
steps. The coefficients are a least-squares fit in which every measured direction counts by the share of the sphere that is closest to it, and
rough patterns cost a little, so that nothing swings in the gap that many sets have below the listener.

**The mean is made flat.** All responses are divided by the magnitude of their mean power over all directions and both ears. What they have in
common leaves the tone with it: the loudspeaker and the microphones of the measurement, and what the ear adds to a sound from anywhere, which headphones
made for the diffuse field add themselves. A mean over all directions depends little on what a single one of them has (Møller 1992).

![Level at one ear over frequency for a sound ahead, above and behind, with the hybrid and the binaural panner](../figures/e33_directions.png)

### The head that comes along

SoundStage brings a Neumann KU 100, a dummy head for recordings, measured from 8802 directions at 1.2 m by the University of York
(SADIE II, Armstrong et al. 2018, Apache License 2.0). In their listening test with sixteen of the people whose ears are in the database, it was
the one that was liked best, with the KEMAR close behind; 81 % preferred it to their own ears. Its two ears are made equal, so that a mix does
not change when left and right change places.

`hrtf` takes another head: any SOFA file with impulse responses in the free field, for example from the SADIE II, HUTUBS or ARI databases, or a
measurement of the listener.

### Many sources, and the room

The loudest sources of a group (`detail_voices`) have filters of their own. The [far field](level-of-detail.md) and the
[reverberation](reverb.md) are first put together as ambisonics of order 3, 16 channels, and these are decoded for the two ears once:

```
ear(f) = Σ_c D_c(f) · B_c(f)
```

`D` is fitted at 2400 directions to the head above. Order 3 can describe the sound at the ears up to `N c / (2π a)` = 1.9 kHz. Up to there the
spectra are fitted. Above, a fit of the spectra misses the levels by 5 to 10 dB, for the sake of phases that the ear does not compare there; so only the
magnitudes are fitted, and each frequency starts from the phase of the one below (magnitude least squares: Berebi et al. 2025, after Schörkhuber, Zaunschirm
and Höldrich 2018). At last every frequency gets the power that the head has over all directions.

A room heard this way reaches both ears nearly alike below 200 Hz and independently above 500 Hz, as a sound from all sides does at
the measured head. The responses that `hybrid` uses are independent at all frequencies ([E33](../experiments/E33-binaural.md)).

### Inside or outside the head

A sound ahead, above or behind reaches both ears alike. Without reverberation that is all there is, and on headphones it is often heard
inside the head: in a test with sounds from the front, 54 % of the time, against 3 % with the reverberation of a room. Whether it came
through a dummy head, a sphere or as one signal for both ears, and whether it followed the turning of the listener's head, made no
significant difference (Hoppe et al. 2024).

What the room adds is a difference between the ears that changes all the time. Reverberation that is the same at both ears does not help;
above 1 kHz the impression goes with how much the level difference moves (Catic et al. 2013 and 2015, Leclère et al. 2019, in the review by
Best et al. 2020). It is measured as Li et al. (2018, there) do: standard deviation over windows of 20 ms, mean over the bands of the ear.

For noise ahead, 2.5 m away ([E36](../experiments/E36-outside-the-head.md)):

| | level difference moves by | alike at both ears (coherence) |
|---|---|---|
| no reverberation | 0 dB | 1.00 |
| `room`, 10 dB below the place as in other mixes | 1.1 dB | 0.90 |
| `room`, as in the place | 2.1 dB | 0.52 |
| two rooms, computed wall by wall | 2.0 and 2.1 dB | 0.57 and 0.48 |

So with this panner a preset is as loud as in its place ([ADR 0027](../../docs/adr/0027-the-room-on-headphones.md)). A mix for loudspeakers
can do with less because they stand in a room themselves.

### Close to the head

The set was measured at one distance, 1.2 m for the KU 100. Closer, the difference between the ears grows as in the [`hybrid`
panner](panning.md#close-to-the-head): by what a rigid sphere has more at that distance than at 1.2 m, times `near_ild` (0.5) and the sine of the
angle to the side. It is taken from the far ear: the level of a close source follows the distance law alone. Within two head radii the direction
fades: every harmonic goes back to its mean over the sphere, the delay to that of the middle.

## Choices

| Question | Choice | Alternatives and why not |
|---|---|---|
| Where it belongs | A `panner`, for the channels left and right ([ADR 0024](../../docs/adr/0024-binaural-through-a-measured-head.md)) | A value of `channels`: files, loudness and stems are the same as in stereo. |
| Between the measured directions | Harmonics of filters and delays | The nearest response: closer to the measurement where a set is dense (up to 0.8 dB), but in steps, and with 100 directions off by up to 1.9 dB on the ear's own side and 3.5 dB on the other. Mean of three neighbours: needs the delay apart as well, and has a kink at every measured direction. |
| What the harmonics carry | Taps of filters of minimum phase, and a delay | The responses themselves: 7 dB of error above 8 kHz at order 15. Logarithms of the magnitudes: as good, but every direction would need its minimum phase computed anew. |
| Order | 15 (delay: 8) | 20: errors about 0.1 to 0.3 dB smaller, for 1.7 times as many products and a file 1.7 times as large. 10: 0.7 dB on the near side above 8 kHz instead of 0.4. |
| Length | 128 taps, 2.7 ms | 64: 0.4 dB of error below 1.5 kHz instead of 0.1. 256: that 0.1 dB, for twice the filtering. |
| Equalization | Flat mean over all directions | Flat straight ahead: one direction's notches would then be missing from all others as peaks. None: the tone of the measuring equipment. |
| Head | Neumann KU 100 of SADIE II, two equal ears | KEMAR: second in the set's own test. A person: none was liked as well. Other measurements of the KU 100: their share-alike licence asks for more than the Apache License of these. |
| Far field and reverb | Ambisonics of order 3, magnitude least squares | Own filters for all: 57 ms of processor time per source and second, i.e. a minute per second of a film with 1000 cars. Order 5: errors above 8 kHz halved for 2.3 times the channels. Phases fitted everywhere: 5 to 10 dB off above 1.5 kHz. |
| Reverb from a stereo recording | Used as recorded | Placed at ±90° and filtered: the recording's own microphones have made two signals of the room already. |
| Level of the reverberation | That of the place | 10 dB less, as in the other mixes: chosen for loudspeakers and `hybrid`; of 0, 5 and 10 dB more, the listener chose 10 on headphones. Early reflections from the walls of the scene: a room model, which SoundStage has not. |
| Sounds without a place | Left ear, right ear, unchanged | From virtual loudspeakers at ±30°: colours the music, which is heard on headphones without that everywhere else. |
| Screen mapping, rear cue, `itd_scale`, `head_shadow` | Not used | The filters have them. A mapped direction with the delay of another one would tell the ear two places. |
| Level | Each ear times √½ | Without: 3 dB louder than the same mix in stereo. |

## Implementation

`engine/hrtf.py`: `read_sofa` (with `h5py`), `fit` (measurements to a `Head`), `EarStage` (one source, one ear), `decoder` and `Ears` (ambisonics to
two ears). `panning.BinauralPanner` gives each source two feeds with their delays and gains. The filters are computed at every control point (1 ms) and
run from one to the next linearly. The delay goes into the reading of the source's signal, together with the way through the air, so that a source
that moves around the head has the right pitch at each ear.

`tools/make_hrtf.py` makes `engine/data/head_ku100.npz` (123 KB) from the SOFA file. It holds one ear at 48 kHz; for other sample rates the
filters are fitted again at 2400 directions when the head is loaded.

## Verification

- `tests/test_binaural.py`: a made-up set whose filters and delays are known comes back; the head that comes along has a flat mean, equal ears and
  the right delays, at 44.1, 48 and 96 kHz; spherical and cartesian SOFA files; each ear hears exactly filter and delay of the direction; mirrored
  scenes give mirrored mixes; as loud as in stereo; above, behind and ahead differ; no jump through the head; the far field and the reverberation
  with the same ears; the filters' kernels against numpy.
- [E33](../experiments/E33-binaural.md): what is left of the measurements, how many directions a set needs, the decoder by order, coherence of the
  reverberation, rendered sounds from six sides, cost.
- [E36](../experiments/E36-outside-the-head.md): what the reverberation does to the two ears, against computed rooms.

## Limits

- **Other people's ears.** With recordings from the ears of others, eight listeners mistook directions on the circle ahead – above – behind in 34 % of the
  cases, with those from their own ears or no headphones at all in 16 %; sounds from a metre away in front were heard behind in 30 instead of 7 %
  (Møller et al. 1996). Errors to the sides stayed rare. A film has a picture that says what is ahead, which that test had not. A set of one's
  own ears goes into `hrtf`.
- **The head does not turn with the listener's.** What turns with the listener is a 360° video's [ambisonics](ambisonics.md).
- **In the open air** there is little that comes back, and with a preset such as `city_streets` a source 2.5 m ahead stays the same at both
  ears (coherence 0.98). Such sounds may be heard in or close to the head.
- **Reflections do not come from the walls of the scene.** They are those of the preset, the same for every place of the source.
- **For headphones only.** On loudspeakers the filters of the ears are heard twice.
- **The headphones** are taken to be flat in the diffuse field; they are not equalized.
- **The shoulders** are missing where the set has none, like the KU 100, and with them their reflections.
- **The far field** has 16 channels for all directions: levels off by 0.6 to 1.9 dB on the ear's own side and by up to 4.3 dB on the other. Where a
  source changes between near and far field, both versions overlap for 100 ms.
- **Reflection from the ground** comes from the direction of the direct sound, as in the other panners.
- **Close sources** have no shift of the notches with the distance, only the level difference.

## References

- C. Armstrong, L. Thresh, D. Murphy, G. Kearney, "A Perceptual Evaluation of Individual and Non-Individual HRTFs: A Case Study of the SADIE II Database", Applied
  Sciences 8(11):2029, 2018 (`armstrong2018`): the measurements and the listening test. Data: [SADIE II](https://www.york.ac.uk/sadie-project/database.html),
  [doi:10.5281/zenodo.12092466](https://doi.org/10.5281/zenodo.12092466).
- O. Berebi, F. Brinkmann, S. Weinzierl, B. Rafaely, "Ambisonics Binaural Rendering via Masked Magnitude Least Squares", arXiv:2501.18224, 2025
  (`berebi2025`): magnitude least squares as used here (cutoff, phase from the frequency below), and what is still missing at low orders.
- C. Schörkhuber, M. Zaunschirm, R. Höldrich, "Binaural Rendering of Ambisonic Signals via Magnitude Least Squares", DAGA 2018 (not read): where the
  idea comes from.
- I. Engel, D. F. M. Goodman, L. Picinali, "Assessing HRTF preprocessing methods for Ambisonics rendering through perceptual models", Acta Acustica 6:4, 2022,
  [doi:10.1051/aacus/2021055](https://doi.org/10.1051/aacus/2021055) (abstract): magnitude least squares among the best at low orders.
- H. Møller, "Fundamentals of Binaural Technology", Applied Acoustics 36, 1992 (`moller1992`): equalization to the mean over all directions.
- H. Møller, M. F. Sørensen, C. B. Jensen, D. Hammershøi, "Binaural Technique: Do We Need Individual Recordings?", J. Audio Eng. Soc. 44(6),
  451–469, 1996 (`moller1996`): how well people locate with their own ears and with those of others.
- C. I. Cheng, G. H. Wakefield, "Introduction to Head-Related Transfer Functions (HRTFs): Representations of HRTFs in Time, Frequency, and Space",
  invited tutorial, 1999 (`cheng1999`): minimum phase and delay, interpolation.
- V. Best, R. Baumgartner, M. Lavandier, P. Majdak, N. Kopčo, "Sound Externalization: A Review of Recent Research", Trends in Hearing 24,
  2020, [doi:10.1177/2331216520948390](https://doi.org/10.1177/2331216520948390) (`best2020`): what brings a sound out of the head, with the
  works of Catic, Leclère and Li cited above.
- H. M. Hoppe, S. van de Par, V. Flanagin, S. D. Ewert, "Combined assessment of auditory distance perception and externalization",
  arXiv:2408.14198, 2024 (`hoppe2024`): shares of sounds inside the head with and without a room; the two rooms of E36.
- AES69, *AES standard for file exchange – Spatial acoustic data file format* (SOFA); convention
  [SimpleFreeFieldHRIR](https://www.sofaconventions.org/mediawiki/index.php/SimpleFreeFieldHRIR).
