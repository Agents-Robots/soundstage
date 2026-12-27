# Panning

Left/right placement on two loudspeakers by level difference. Panning is the primary direction cue;
[ITD](itd.md) and the [head shadow](head-shadow.md) add to it in the `hybrid` panner. For 360° videos the
direction goes into the file instead: [ambisonics](ambisonics.md). Loudspeakers around the listener have a page of their own: [surround](surround.md). For headphones a measured head can take the place of all three:
[binaural](binaural.md).

## Model

From the camera-space direction of the retarded source, the lateral sine
`λ = x / r_e` (−1 left … +1 right; `r_e` is the distance, except [within the head](#close-to-the-head)). Two constant-power laws (`g_L² + g_R² = 1`, centre −3.01 dB each),
selected by `pan_law`:

```
sine  (default):  φ = (λ + 1) π / 4,   g_L = cos φ,   g_R = sin φ
power:            g_L = sqrt((1 − λ) / 2),   g_R = sqrt((1 + λ) / 2)
```

`power` splits the power linearly with the lateral sine; it is what Blender's speakers do
(measured in Phase 0). It is softer at the sides:

| Angle (right of centre) | `sine` R/L | `power` R/L |
|---|---|---|
| 30° | 7.7 dB | 4.8 dB |
| 60° | 19.5 dB | 11.4 dB |
| 76° | 32.6 dB | 18.2 dB |
| 90° | ∞ | ∞ |

![pan laws](../figures/e06_ear_model.png)

### Level-difference limit (`hybrid`)

Both laws reach an infinite channel ratio at ±90°. On headphones that puts a source at the side in
one ear only, with the other ear 40–55 dB down; a real head gives a few dB at low frequencies and
about 20 dB at high ones at 90°. Heard in the showcase section `around` (a scooter circling the
camera, `hybrid`): an uncomfortable moment each time it passes the side (#46). The `hybrid` panner
therefore takes its pan gains at a remapped lateral sine: unchanged up to the screen edge
(`λ_S`, the lateral at which screen-relative panning puts the frame edge), then linear in the
lateral sine up to `λ_M`, the lateral at which the law gives `ild_limit_db` (default 12 dB):

| Lateral sine (`sine` law, edge 16.5°) | Unlimited | `hybrid`, 12 dB limit |
|---|---|---|
| 0.30 | 4.3 dB | 4.3 dB |
| 0.604 (frame edge) | 9.8 dB | 9.8 dB |
| 0.80 | 16.0 dB | 10.9 dB |
| 1 (90°) | ∞ | 12.0 dB |

ITD and head shadow keep the unlimited direction, so the near ear is still the brighter and earlier
one; the head shadow adds up to about 7 dB of treble difference at the side.

### Close to the head

A source 25 cm from the middle of the head is 16 cm from one ear and a good deal farther from the other. The level difference that
comes of it is there at low frequencies too, where the head shades nothing and distant sources have none (Spagnol et al. 2012,
who build a filter per ear on it; Shinn-Cunningham et al. 2001).
For a rigid sphere at 0 Hz the pressure at the ear on the source's side, relative to the free field in the middle of the head, has
the closed form `G(x) = 2/(1 − x) + ln(1 − x)/x` with `x = a/r`, and `G(−x)` at the other ear. Their ratio `D(r)` is what
nearness adds; from the sphere's exact solution it is 0 to 2.7 dB less in the octaves up to 4 kHz
([E28](../experiments/E28-near-the-head.md)).

The limit above is a value for the ear's comfort and larger than a sphere's difference for distant sources. `hybrid` therefore joins
the two as the root of the sum of squares, `sqrt(L² + D²)` with `L = ild_limit_db`: 12 dB for everything beyond arm's reach,
the sphere's for what is at the ear. The growth is spread over the lateral sine from the screen edge to the side, so that sources in
the frame stay on the picture, and leaves the power of the two channels as it was. `near_ild` says how much of it is taken: half.
All of it was too much by ear, on headphones, and with the head shadow on top it exceeds the sphere's treble by 3 to 5 dB at 0.12 m.

| Distance at the side | Sphere, 0 Hz | Sphere, 4 kHz | `hybrid`'s pan | with `near_ild = 1` |
|---|---|---|---|---|
| 0.12 m | 22.8 dB | 25.9 dB | 18.9 dB | 25.8 dB |
| 0.25 m | 9.4 dB | 13.2 dB | 13.6 dB | 15.3 dB |
| 0.5 m | 4.6 dB | 8.8 dB | 12.4 dB | 12.8 dB |
| 1 m | 2.3 dB | 6.7 dB | 12.1 dB | 12.2 dB |
| 10 m | 0.2 dB | 4.9 dB | 12.0 dB | 12.0 dB |

![level difference by distance](../figures/e28_near_the_head.png)

A source may also pass through the camera. Its direction has no meaning in the middle of the head and would jump there, which
clicks. Within two head radii it fades out as `λ = x / 2a · (15 − 10 u² + 3 u⁴) / 8`, `u = r / 2a`: a curve that meets the
exact direction without a bend up to its second derivative.

## Background

The classic stereophonic laws relate the gains to the perceived image angle φ between loudspeakers
at ±φ₀: the sine law `sin φ / sin φ₀ = (g_L − g_R)/(g_L + g_R)` and the tangent law with `tan`
(Pulkki 1997 derives the tangent law as the 2D case of VBAP). They place a phantom image *between*
the loudspeakers. A 3D scene also has sources beyond the loudspeaker base (to the side, behind);
both laws used here map the full lateral range −90°…+90° onto the full pan range, so a source at
the side is fully in one channel. The `sine` law reaches far-channel levels of −30 dB already at
75°, which makes distant side sources sound hard-panned; `power` keeps more of the far channel.

## Choices

| Question | Choice | Alternatives and why not |
|---|---|---|
| Input | Lateral sine of the retarded direction | Azimuth only: wraps at the back and does not distinguish front from back anyway (stereo cannot); the lateral sine is smooth everywhere. |
| Law | Both `sine` and `power` selectable; default `sine` (standard; confirmed by listening) | Tangent law with a loudspeaker angle: defined only inside the base; extending it to ±90° needs a choice of mapping that is again a listening question. |
| Constant power | Yes | Constant amplitude (−6 dB centre): a source crossing the centre dips in loudness. |
| Lens | Selectable by `pan_reference`. `screen` (default): through the lens to the position on a screen whose edges are seen at `screen_edge_deg` (16.5°, a 16:9 screen at 3 picture heights), as in film mixing and MPEG-H screen-related remapping. `camera`: the direction relative to the camera's orientation, as in games and Blender's speakers | In camera mode, with the default 50 mm lens a source at the frame edge is heard at 9° on ±30° loudspeakers, where an HD viewer sees the edge at 16.5°; with 200 mm at 2.3°. In screen mode at 16.5° for every lens ([E17](../experiments/E17-lens-and-pan.md), [survey](../survey.md#camera-lens-and-sound-direction)). `screen` is the default because the picture is the reference for this tool's output; `camera` stays for comparison and for scenes without frame edges |
| Far ear at the side (`hybrid`) | Pan level difference limited to 12 dB at ±90°, off-screen only, `ild_limit_db` | Unlimited: −40 to −55 dB at the side, uncomfortable on headphones (#46). A uniform crossfeed (the channel ratio scaled everywhere): moves sources in the frame inwards too, by 40 % of the ratio at 12 dB, so that screen-relative panning no longer places them. The same limit in `amplitude`: not applied, it stays the plain pan-only reference. 12 dB was judged comfortable by ear on headphones against the unlimited render (A/B in `around`). On loudspeakers the side is now heard at about 19° (tangent law at ±30°) instead of at the loudspeaker. |
| Close to the head (`hybrid`) | Level difference `sqrt(L² + D²)`, one gain for all frequencies, `near_ild` ([ADR 0020](../../docs/adr/0020-level-difference-close-to-the-head.md)) | The same difference at every distance (up to ADR 0020): a mosquito at the ear sat where a car across the street does. `L + D`: 21 dB at 0.25 m, where a sphere has 9 to 13. A shelf filter per ear (Spagnol et al. 2012): follows the 1 to 3 dB over frequency, for one more filter per ear. |
| Within the head | Direction fades out within two head radii | `sqrt(r² + 0.25²)` for the distance (up to ADR 0020): panned a source 0.5 m beside the ear to 63°. Exact down to the ear: a bend that spills 18 dB more beside a tone passing at 10 m/s. |

**Left out:** the two ears together also get more power from a close source than the distance law gives (2.8 dB at 0.25 m, 12 dB at
0.12 m, at 125 Hz). Its level is the business of `ref_distance`. The delay between the ears is almost independent of the distance
(Spagnol et al. 2012) and stays as it is.

**Decided (#15):** both laws sounded right by ear, on headphones and loudspeakers, on the flyby and a
115-source real shot. `sine` stays the default as the widely used constant-power sin/cos law
(consoles, DAWs, OpenAL Soft); `power` remains available as `pan_law = "power"`.

## Verification

- `tests/test_gain_pan.py`: both laws constant power, `power` at 76° gives −18.0 ± 0.5 dB; the
  `hybrid` limit leaves the frame unchanged, reaches `ild_limit_db` at ±90° and is monotonic; the growth close to the
  head against the sphere's series, and a tone carried through the head without a click.
- [E28](../experiments/E28-near-the-head.md): level difference by distance, frequency and direction against a rigid sphere.
- [E01](../experiments/E01-blender-speaker-baseline.md): Blender's measured gains follow
  `g² = (1 ∓ sin θ)/2` within 0.03 (linear gain); balance at 76°: Blender 18.1 dB, SoundStage `sine`
  31.2 dB.

## References

- V. Pulkki, "Virtual Sound Source Positioning Using Vector Base Amplitude Panning", JAES 1997
  (`pulkki1997`).
- S. Spagnol, M. Geronazzo, F. Avanzini, "Hearing Distance: a Low-Cost Model for Near-Field Binaural Effects", EUSIPCO 2012
  (`spagnol2012`); the sphere's series is that of R. O. Duda and W. L. Martens, "Range dependence of the response of a
  spherical head model", JASA 1998.
- B. G. Shinn-Cunningham, J. Schickler, N. Kopčo, R. Litovsky, "Spatial unmasking of nearby speech sources in a simulated anechoic
  environment", JASA 110(2), 2001 (`shinncunningham2001`): the same sphere, 1 m and 15 cm from the head.
- OpenAL Soft's stereo output uses a sine/cosine response
  ([issue 194](https://github.com/kcat/openal-soft/issues/194)).
