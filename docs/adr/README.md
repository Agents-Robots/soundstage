# Architecture Decision Records

One file per decision: `NNNN-short-title.md`, numbered in order. Copy
[0000-template.md](0000-template.md).

Write an ADR when a choice is hard to reverse, affects how other parts are built, or rejected a
plausible alternative that someone might propose again. Don't edit an accepted ADR's decision.
Supersede it with a new one and set the old one's status to `Superseded by NNNN`. Later findings
that refine the implementation without changing the decision go in a `Notes` section at the end.

| ADR | Title | Status |
|---|---|---|
| [0001](0001-standalone-engine-with-blender-bake.md) | Standalone engine fed by a headless Blender bake | Accepted |
| [0002](0002-python-numpy-numba.md) | Python with numpy/scipy, numba for per-sample kernels | Accepted |
| [0003](0003-tags-as-custom-properties.md) | Sound sources as custom-property tags on objects | Accepted |
| [0004](0004-scene-interchange-json-npz.md) | Scene interchange as versioned JSON manifest plus NPZ arrays | Accepted |
| [0005](0005-output-48k-float-wav-frame-aligned.md) | Output 48 kHz 32-bit float WAV, sample 0 = first frame | Accepted |
| [0006](0006-propagation-retarded-time-delay-line.md) | Delay and Doppler from retarded time and a fractional-delay read | Accepted |
| [0007](0007-stereo-ear-model.md) | Stereo target with a hybrid ear model; binaural optional | Accepted |
| [0008](0008-cinematic-air-physics.md) | Cinematic air physics with overridable constants | Accepted |
| [0009](0009-processing-chain.md) | Per-source processing chain with replaceable models | Accepted |
| [0010](0010-occlusion-fresnel-visibility-box-occluders.md) | Occlusion from Fresnel-zone visibility against bounding boxes, baked in Blender | Accepted (level inside the shadow refined by 0019) |
| [0011](0011-reverb-efx-presets-synthetic-ir.md) | Reverb: EFX presets synthesized into impulse responses, one send bus | Accepted (send law superseded by 0014) |
| [0012](0012-speakers-and-instanced-tags-as-sources.md) | Speaker objects and tags inside instances are sources | Accepted |
| [0013](0013-two-render-tiers.md) | Two render tiers: the full chain for the loudest sources, a far field for the rest | Accepted |
| [0014](0014-reverb-send-falls-with-distance.md) | The reverb send falls with distance: the revised theory, then spreading | Accepted (what a source sends superseded by 0017) |
| [0015](0015-level-of-moving-sources.md) | The level of a moving source: the field of a moving monopole, on by default | Accepted |
| [0016](0016-extension-runs-the-command-line.md) | The Blender extension edits the tags and runs the command line | Accepted |
| [0017](0017-reverb-send-by-sound-power.md) | A source feeds the reverb by its sound power, environments are given by their critical distance | Accepted (level on headphones by 0027) |
| [0018](0018-ground-reflection.md) | The ground reflects: a plane per source found in the bake, a spherical-wave coefficient in the render | Accepted |
| [0019](0019-ways-around-obstacles.md) | Behind an obstacle, the length of the ways around it counts | Accepted |
| [0020](0020-level-difference-close-to-the-head.md) | Close to the head, the level difference grows to that of a sphere | Accepted |
| [0021](0021-directivity-by-size-and-power.md) | What a source keeps in front of it depends on its size, what the room gets on its power | Accepted |
| [0022](0022-sources-faster-than-sound.md) | A source faster than sound is heard twice at once, and its boom has to be asked for | Accepted |
| [0023](0023-ambisonics-for-360-degree-videos.md) | A 360° video gets ambisonics (AmbiX) with the camera's axes | Accepted |
| [0024](0024-binaural-through-a-measured-head.md) | A mix for headphones goes through a measured head, kept as harmonics of the direction | Accepted |
| [0025](0025-loudspeakers-around-the-listener.md) | 5.1 and 7.1 are channels of the output, played by the two loudspeakers beside a source | Accepted |
| [0026](0026-two-bangs-and-rumble.md) | The sonic boom of an aircraft is two bangs with a rumble behind them, also near by | Accepted |
| [0027](0027-the-room-on-headphones.md) | On headphones the room keeps its own level | Accepted |
