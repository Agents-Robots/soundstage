# Starter sounds

SoundStage places sounds; it does not come with a library of them. Somebody who tries it needs one at once, for
the foot, the ball or the car that is already in the scene. `soundstage sounds` and the panel in Blender make 21 of
them, computed from the physics of their sources. Nothing is recorded, so nobody holds rights in them: they are CC0.

They are to start with. Where a sound carries a shot, record it or take a good recording.

## Model

**Things that ring** (`struck.py`). A blow is a short force, `1 − cos` over the contact time (van den Doel et al.
2001), on a body that rings in its modes: `Σ aₖ · e^(−dₖ t) · sin(2π fₖ t)`.

- *Frequencies and shapes* of the crate's boards, the sheet of steel, the pane and its shards: a free, thin,
  orthotropic plate after Rayleigh and Ritz. The energies of bending and motion for a deflection made of Legendre
  polynomials give a symmetric eigenvalue problem, solved for all modes below 18 kHz.
- *Decay*: `d = π f (tan φ + held + radiated)`. The first is the material's internal friction (steel 0.7, glass 2,
  wood 20 thousandths, within what Giordano and McAdams measured), the second what a hand, the floor or a
  nail takes away, the third what the plate radiates.
- *Radiation*: good above the frequency where bending waves are as fast as sound in air, `c² / (1.8 c_L h)`; below it
  neighbouring parts of the surface cancel each other, and below `c / (π √(ab))` front and back do.
- *Level* of a mode: its deflection at the point that is struck, times the square root of its radiation. The takes of
  one sound are strikes at other points of the same thing.

The drinking glass bends around its rim in waves `n = 2, 3, …` and along its height like a beam held at one end
(`y` = 1.875, 4.694, 7.855). The energies of both against that of the motion give
`f ∝ √(((n² − 1)² + (0.4 y)⁴) / (1 + 1/n²))`, the way Rayleigh treated rings and French (1983) wine glasses. Every wave
comes twice, and the two beat because no glass is quite round. The bell has the partials that bell founders tune: hum,
prime, minor third, fifth, octave.

**The ball** (Katz 2008). A basketball on a stiff floor is half a turn of an oscillation with `ω ≈ 256 s⁻¹`. It pushes air
like a piston, with a pressure `∝ cos 2ωt` for the 12 ms of contact, and the air inside rings at 970 and 1580 Hz
(Russell 2010).

**Many small sounds** (`grains.py`).

- *Bubbles* make the sound of water. A bubble of radius `r` oscillates at `f = √(3γp/ρ) / 2πr` (Minnaert), 3.3 kHz for
  1 mm, and dies away by the sound it radiates and the heat it loses, `π f (0.0139 + 4.7·10⁻⁴ √f)`. Its pitch rises as it
  nears the surface. The number of bubbles falls with a power of their radius. The brook and the splash are
  some thousand and some four hundred of them, a quarter of the near raindrops is one each.
- *Stones* under a foot knock at random times whose density follows the pressure of heel and sole (Cook 2002).
- *Fire* is a roar whose power falls with `f^(−5/2)` above its peak (Clavin and Siggia 1991, in Chadwick and James
  2011), swells `1.5 / √D` times a second for a fire of the width `D` (Cetegen and Ahmed 1993), and crackles.

**Moving air** (`flows.py`).

- Air at the speed `u` that passes something of the width `d` sheds eddies at `0.2 u/d`; their power grows with `u⁶`
  (Selfridge et al. 2017). The whoosh is a stick in eight parts, each at its own speed. The wind blows with 6.5 m/s
  and gusts past nine things of 2 to 20 mm.
- The jet has the similarity spectrum of fine-scale turbulence (Tam et al. 1996), with its peak at 150 Hz.
- The explosion is Friedlander's wave `(1 − t/T) e^(−bt/T)`, its reflection from the ground, single echoes, and a
  rumble that loses its high frequencies first.

**Machines** (`machines.py`). The engine fires four cylinders in two turns at 2700 rpm, a little unevenly, into a
pipe that throws the pulses back from its open end. The drone's four rotors turn at slightly different speeds, with
their harmonics up to 6 kHz and the tones of the motors (after NASA's measurements, Cabell et al. 2016). The
transformer hums at twice the mains frequency of 50 Hz and its multiples. The siren blows 435 and 580 Hz.

**Loops** are built in the frequency domain over their own length, or from a whole number of turns: the end goes on
in the beginning, and there is nothing to crossfade.

**Levels.** Loops have −20 LUFS, the two ambiences −30, peaks stay below −3 dBFS. The takes of one sound are equally
loud. Which of two sounds is louder in the scene is for `gain_db` and `ref_distance`: files hold no absolute level.

## Choices

| Question | Choice | Alternatives and why not |
|---|---|---|
| Where the sounds come from | Computed | CC0 recordings from the web: better for engines and steps, but each needs a source, a check of its licence, cleaning and a place to be downloaded from, and two dozen of them make the package 20 MB larger. Sounds that a generative model makes: nobody can say what they are made of. |
| What is delivered | Code; the files are written where they are used | Files in the package: 19 MB for everybody, also for those who never use them. A download: needs a network, a server and a version of its own. |
| Where the files go | A folder beside the .blend (`starter_sounds`) | The extension's folder: removed with it, and the .blend would refer to nothing. |
| Same sound every time | Seeded by name and take | New random numbers each time: a rendered shot could not be repeated (NFR-2). |
| How steps, impacts and splashes vary | Several takes, plus ±1.5 dB and ±4 % in pitch per start | One take: the same step twice in a row is heard at once. |
| Plate modes | Rayleigh–Ritz, free edges | Sines (simply supported edges): one line of code, but nothing in a scene is held like that, and every blow near an edge would be silent. Finite elements: the same modes with a mesh. |
| Loss per material | Constant loss factor, plus radiation | The same decay for all modes: sounds like a synthesizer. Measured decay per mode: no such data for things nobody has built. |
| What the models leave open: spectrum of the steps, the ball below 1 kHz, tone of the engine's silencer | Set after CC0 recordings ([E24](../experiments/E24-starter-sounds.md)) | By ear: not possible for whoever wrote this. |
| Ambiences | Two channels with noise of their own, played without a place | A source in the scene: wind and rain are everywhere. |

## Implementation

- `soundstage/starter/__init__.py`: `SOUNDS`, `takes` (samples and levels), `write` (files), `tag` (the arguments of
  `add_sound`).
- `basics.py`: periodic noise, noise with a moving spectrum, minimum-phase filters, partials, forces, BS.1770 loudness,
  24-bit WAV files with title and licence in them.
- `struck.py`, `grains.py`, `flows.py`, `machines.py`: the sounds.
- `soundstage sounds` ([spec](../../docs/spec/cli.md#soundstage-sounds)) and the button *Starter Sound* in the panel
  ([spec](../../docs/spec/extension.md)). Numpy and the standard library only, because Blender runs it, too.

## Verification

- [E24](../experiments/E24-starter-sounds.md): plate modes within published bounds, known frequencies in the finished
  files, seams, levels, octaves against recordings.
- `tests/test_starter.py`: the same for the modes, bubbles, engine, bell and spectra; every sound is finite, silent at
  its ends or seamless, at its level and identical when made again; the files play in a render without a warning.

## Limits

- **They sound simple.** Real things have many parts that rattle, rub and answer each other. The engine is a steady
  one without load, the footsteps are one shoe on one floor.
- **No speed in the sound**: a harder blow is louder, not brighter; an engine does not rev up. `pitch_prop` changes the
  pitch of the whole sound, its pipe and its silencer included.
- **Thin plates**: near 18 kHz the crate's boards of 18 mm are no longer thin, and their real modes lie lower.
- **Far things**: the explosion is one heard some way off, with its echoes, and the wind and the rain are in stereo.
  Everything else is dry and close.

## References

- L. Cremer, M. Heckl, *Körperschall*, Springer: radiation of plates, coincidence. The smooth curve through the two
  limits is our simplification.
- A. W. Leissa, *Vibration of Plates*, NASA SP-160, 1969 (`leissa1969`): bounds for the modes of free plates.
- B. L. Giordano, S. McAdams, "Material identification of real impact sounds: Effects of size variation in steel,
  glass, wood, and plexiglass plates", J. Acoust. Soc. Am. 119(2), 2006 (`giordano2006`): loss factors.
- R. L. Klatzky, D. K. Pai, E. P. Krotkov, "Perception of Material from Contact Sounds", Presence, 2000
  (`klatzky2000`): decay `π f tan φ` tells materials apart.
- K. van den Doel, P. G. Kry, D. K. Pai, "FoleyAutomatic", SIGGRAPH 2001 (`vandendoel2001`): forces and modes.
- A. P. French, "In Vino Veritas: A study of wineglass acoustics", Am. J. Phys. 51:688–694, 1983 (not read: no open
  copy; the balance of energies above is our own).
- J. I. Katz, "Thump, ring: the sound of a bouncing ball", arXiv:0808.3278, 2008 (`katz2008`).
- D. A. Russell, "Basketballs as spherical acoustic cavities", Am. J. Phys., 2010, doi:10.1119/1.3290176
  (`russell2010`).
- P. R. Cook, "Modeling Bill's Gait: Analysis and Parametric Synthesis of Walking Sounds", AES 22nd International
  Conference, 2002 (`cook2002`).
- W. Moss, H. Yeh, J.-M. Hong, M. C. Lin, D. Manocha, "Sounding Liquids: Automatic Sound Synthesis from Fluid
  Simulation", ACM Trans. Graphics, 2010 (`moss2010`): bubbles, their damping, rise and sizes.
- T. R. Langlois, C. Zheng, D. L. James, "Toward Animating Water with Complex Acoustic Bubbles", SIGGRAPH 2016
  (`langlois2016`): damping of bubbles by radiation
  and heat.
- J. N. Chadwick, D. L. James, "Animating Fire with Sound", SIGGRAPH 2011 (`chadwick2011`).
- R. Selfridge, D. Moffat, J. D. Reiss, "Sound Synthesis of Objects Swinging through Air Using Physical Models",
  Applied Sciences 7(11):1177, 2017 (`selfridge2017`).
- C. K. W. Tam, M. Golebiowski, J. M. Seiner, "On the Two Components of Turbulent Mixing Noise from Supersonic Jets",
  AIAA 96-1716, 1996 (`tam1996`); equations as printed by T. B. Neilsen, K. L. Gee, A. T. Wall, M. M. James,
  "Similarity spectra analysis of high-performance jet aircraft noise", J. Acoust. Soc. Am., 2013 (`neilsen2013`).
- R. Cabell, R. McSwain, F. Grosveld, "Measured Noise from Small Unmanned Aerial Vehicles", NOISE-CON 2016
  (`cabell2016`).
- B. M. Cetegen, T. A. Ahmed, "Experiments on the periodic instability of buoyant plumes and pool fires", Combustion and
  Flame 93:157–184, 1993: how often a fire swells.
