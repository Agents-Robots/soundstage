# Papers and standards

The sources behind the acoustic models. Openly accessible PDFs are downloaded by
[`fetch.py`](fetch.py) into `research/papers/pdf/<key>.pdf`; that folder is gitignored, because
several copies are author or publisher copies that may be read but not redistributed, and the
repository may become public.

```bash
python3 research/papers/fetch.py        # stdlib only; skips files already present
```

| Key | Reference | Used for | Open copy |
|---|---|---|---|
| `smith2002doppler` | J. O. Smith, S. Serafin, J. Abel, D. Berners, "Doppler Simulation and the Leslie", Proc. DAFx-02, Hamburg, 2002 | Doppler as a time-varying delay driven by geometry ([doppler and delay](../models/doppler-and-delay.md)) | CCRMA |
| `smith2002resample` | J. O. Smith, "Digital Audio Resampling" (online book; method of Smith & Gossett, ICASSP 1984) | Bandlimited interpolation, cutoff scaling when reading faster ([fractional delay](../models/fractional-delay.md)) | CCRMA |
| `niemitalo2001` | O. Niemitalo, "Polynomial Interpolators for High-Quality Resampling of Oversampled Audio", 2001 | Optimal-2× 6-point polynomial and its coefficients ([fractional delay](../models/fractional-delay.md)) | author's site |
| `zavalishin2008tpt` | V. Zavalishin, "Preserving the LTI system topology in s- to z-plane transforms", Native Instruments, 2008 | TPT one-pole filters under modulation ([time-varying filters](../models/time-varying-filters.md)) | Internet Archive copy of the NI file |
| `zavalishin2020vafilter` | V. Zavalishin, "The Art of VA Filter Design", rev. 2.1.2, 2020 | TPT/zero-delay-feedback filter structures ([time-varying filters](../models/time-varying-filters.md)) | mirror; the book allows unmodified copies |
| `brown1998` | C. P. Brown, R. O. Duda, "A Structural Model for Binaural Sound Synthesis", IEEE Trans. Speech and Audio Processing 6(5):476–488, 1998 | Head-shadow filter, ITD ([head shadow](../models/head-shadow.md), [ITD](../models/itd.md)) | UC eScholarship |
| `pulkki1997` | V. Pulkki, "Virtual Sound Source Positioning Using Vector Base Amplitude Panning", J. Audio Eng. Soc. 45(6):456–466, 1997 | Sine/tangent laws, constant-power panning ([panning](../models/panning.md)) | AudioLabs Erlangen course copy |
| `openal11` | OpenAL 1.1 Specification and Reference, Creative Labs, 2005 | Distance models, cone law ([distance](../models/distance-attenuation.md), [directivity](../models/directivity.md)) | openal.org |
| `fink2016` | M. Fink, M. Holters, U. Zölzer, "Signal-Matched Power-Complementary Cross-Fading and Dry-Wet Mixing", Proc. DAFx-16, Brno, 2016 | Correlation-adaptive loop crossfade ([loops and one-shots](../models/loops-and-one-shots.md)) | HSU Hamburg |
| `itu1770` | ITU-R BS.1770-4, "Algorithms to measure audio programme loudness and true-peak audio level", 2015 | LUFS and true peak in the report | ITU (free) |
| `dynamicsound2026` | DynamicSound, arXiv:2601.15433, 2026 | Confirms the delay-line method for moving sources ([survey](../survey.md)) | arXiv |
| `kapralos2007` | B. Kapralos, M. Jenkin, E. Milios, "Diffraction Modeling for Interactive Virtual Acoustical Environments", Proc. GRAPP 2007, pp. 241–248, doi:10.5220/0002075802410248 (Huygens–Fresnel visibility, with a review of diffraction methods) | How Tsingos and Gascuel compute occlusion from the first Fresnel zone ([occlusion](../models/occlusion.md)) | SciTePress |
| `valimaki2017velvet` | V. Välimäki, B. Holm-Rasmussen, B. Alary, H.-M. Lehtonen, "Late Reverberation Synthesis Using Filtered Velvet Noise", Applied Sciences 7(5):483, 2017 | Velvet-noise late tail for low-diffusion presets ([reverb](../models/reverb.md)) | Aalto (open access) |
| `albrecht2013distance` | R. Albrecht, T. Lokki, "Adjusting the perceived distance of virtual speech sources by modifying binaural room impulse responses", ICAD 2013 | Direct-to-reverberant ratio as a distance cue ([reverb](../models/reverb.md)) | Aalto |
| `ebu_r128` | EBU R 128, "Loudness normalisation and permitted maximum level of audio signals" | Loudness targets, −1 dBTP ([mixing and loudness](../models/mixing-and-loudness.md)) | EBU (free) |
| `ebu_tech3341` | EBU Tech 3341, "Loudness Metering: 'EBU Mode' metering to supplement EBU R 128 loudness normalization" | Test signals for the loudness meter ([E14](../experiments/E14-loudness-and-limiter.md)); the 400 ms momentary window as culling's decision block ([culling](../models/culling.md)) | EBU (free) |
| `ebu_tech3342` | EBU Tech 3342, "Loudness Range: A measure to supplement EBU R 128 loudness normalization" | Loudness-range algorithm and test signals ([mixing and loudness](../models/mixing-and-loudness.md)) | EBU (free) |
| `forssen2023` | J. Forssén, "A technical note on modelling the effect of source motion on amplitude and Doppler shift using resampling", Chalmers University of Technology, 2023 | Amplitude of a moving simple source ([level of moving sources](../models/source-motion.md)) | Chalmers |
| `varnier2025` | J. Varnier, "Doppler effect considered as a distortion of time, application to an engineering case", Comptes Rendus. Mécanique 353:863–877, 2025, doi:10.5802/crmeca.312 | Review of the level laws in use for moving sources ([level of moving sources](../models/source-motion.md)) | Centre Mersenne (CC BY 4.0) |
| `stone1976` | J. R. Stone, "Flight effects on exhaust noise for turbojet and turbofan engines – comparison of experimental data with prediction", NASA TM X-73552, 1976 | Exponent of the level change ([level of moving sources](../models/source-motion.md)) | NASA NTRS |
| `sarradj2001` | E. Sarradj, "Walking noise and its characterization", ICA 2001, Rome | Radiated energy of a body that stops, footsteps ([contacts](../models/contacts.md)) | BTU Cottbus |
| `vandendoel2001` | K. van den Doel, P. G. Kry, D. K. Pai, "FoleyAutomatic: Physically-based Sound Effects for Interactive Simulation and Animation", SIGGRAPH 2001 | Impacts as linear modes excited by a short force; rolling and sliding ([contacts](../models/contacts.md)) | McGill |
| `itu1359` | ITU-R BT.1359-1, "Relative timing of sound and vision for broadcasting", 1998 | How late or early a sound may be against the picture ([contacts](../models/contacts.md)) | ITU (free) |
| `leissa1969` | A. W. Leissa, *Vibration of Plates*, NASA SP-160, 1969 | Bounds for the modes of free plates, which ours are tested against ([starter sounds](../models/starter-sounds.md)); [E24](../experiments/E24-starter-sounds.md) | NASA NTRS |
| `giordano2006` | B. L. Giordano, S. McAdams, "Material identification of real impact sounds: Effects of size variation in steel, glass, wood, and plexiglass plates", J. Acoust. Soc. Am. 119(2), 2006 | Loss factors of steel, glass and wood ([starter sounds](../models/starter-sounds.md)) | Author's page |
| `klatzky2000` | R. L. Klatzky, D. K. Pai, E. P. Krotkov, "Perception of Material from Contact Sounds", Presence, 2000 | Decay proportional to frequency as the mark of a material ([starter sounds](../models/starter-sounds.md)) | UBC |
| `katz2008` | J. I. Katz, "Thump, ring: the sound of a bouncing ball", arXiv:0808.3278, 2008 | The basketball ([starter sounds](../models/starter-sounds.md)) | arXiv |
| `russell2010` | D. A. Russell, "Basketballs as spherical acoustic cavities", Am. J. Phys., 2010, doi:10.1119/1.3290176 | Resonances of the air in a basketball ([starter sounds](../models/starter-sounds.md)) | Author's page |
| `cook2002` | P. R. Cook, "Modeling Bill's Gait: Analysis and Parametric Synthesis of Walking Sounds", AES 22nd International Conference, 2002 | Steps on gravel as many random knocks ([starter sounds](../models/starter-sounds.md)) | Princeton |
| `moss2010` | W. Moss, H. Yeh, J.-M. Hong, M. C. Lin, D. Manocha, "Sounding Liquids: Automatic Sound Synthesis from Fluid Simulation", ACM Trans. Graphics, 2010 | Bubbles: pitch, damping, rise, distribution of sizes ([starter sounds](../models/starter-sounds.md)) | UNC |
| `langlois2016` | T. R. Langlois, C. Zheng, D. L. James, "Toward Animating Water with Complex Acoustic Bubbles", ACM Trans. Graphics (SIGGRAPH), 2016 | Damping of bubbles by radiation and heat ([starter sounds](../models/starter-sounds.md)) | Cornell |
| `chadwick2011` | J. N. Chadwick, D. L. James, "Animating Fire with Sound", ACM Trans. Graphics (SIGGRAPH), 2011 | Spectrum of a flame's roar ([starter sounds](../models/starter-sounds.md)) | Cornell |
| `selfridge2017` | R. Selfridge, D. Moffat, J. D. Reiss, "Sound Synthesis of Objects Swinging through Air Using Physical Models", Applied Sciences 7(11):1177, 2017 | Pitch and level of air that passes thin things: whoosh, wind ([starter sounds](../models/starter-sounds.md)) | MDPI (open access) |
| `tam1996` | C. K. W. Tam, M. Golebiowski, J. M. Seiner, "On the Two Components of Turbulent Mixing Noise from Supersonic Jets", AIAA 96-1716, 1996 | Similarity spectra of jets ([starter sounds](../models/starter-sounds.md)) | NASA NTRS |
| `neilsen2013` | T. B. Neilsen, K. L. Gee, A. T. Wall, M. M. James, "Similarity spectra analysis of high-performance jet aircraft noise", J. Acoust. Soc. Am., 2013 | Prints the equations of the similarity spectra ([starter sounds](../models/starter-sounds.md)) | BYU |
| `cabell2016` | R. Cabell, R. McSwain, F. Grosveld, "Measured Noise from Small Unmanned Aerial Vehicles", NOISE-CON 2016 | Tones of the rotors and motors of a drone ([starter sounds](../models/starter-sounds.md)) | NASA NTRS |
| `traer2016` | J. Traer, J. H. McDermott, "Statistics of natural reverberation enable perceptual separation of sound and space", PNAS 113(48), 2016, doi:10.1073/pnas.1612524113 | Impulse responses of 270 places of everyday life, against which the reverb presets are calibrated ([reverb](../models/reverb.md)); [E25](../experiments/E25-reverb-balance.md) | authors' site, with the [recordings](https://mcdermottlab.mit.edu/Reverb/IR_Survey.html) |
| `deman2017` | B. De Man, K. McNally, J. D. Reiss, "Perceptual Evaluation and Analysis of Reverberation in Multitrack Music Production", J. Audio Eng. Soc. 65(1/2), 2017, doi:10.17743/jaes.2016.0062 | How much reverberation a mix takes: limits, no single amount ([E25](../experiments/E25-reverb-balance.md)) | [UVic](https://dspace.library.uvic.ca/items/274cc3b0-af9d-4da7-81a6-8204cf48e65f), in a browser |

Without an open copy (cited by reference only):

| Reference | Used for |
|---|---|
| ISO 9613-1:1993, "Acoustics – Attenuation of sound during propagation outdoors – Part 1: Calculation of the absorption of sound by the atmosphere" | Air absorption coefficient ([air absorption](../models/air-absorption.md)); the formula as reproduced by [sengpielaudio](https://sengpielaudio.com/AirdampingFormula.htm) and [pyfar](https://pyfar.readthedocs.io/en/latest/_modules/pyfar/constants/constants.html), checked against ISO 9613-2 Table 2 ([E05](../experiments/E05-air-absorption.md)) |
| ISO 9613-2:1996, Table 2 | Reference values for the test of the ISO 9613-1 implementation |
| T. I. Laakso, V. Välimäki, M. Karjalainen, U. K. Laine, "Splitting the Unit Delay – Tools for Fractional Delay Filter Design", IEEE Signal Processing Magazine 13(1):30–60, 1996, doi:10.1109/79.482137 | Background on fractional-delay filters ([fractional delay](../models/fractional-delay.md)) |
| H. Lee, F. Rumsey, "Level and Time Panning of Phantom Images for Musical Sources", J. Audio Eng. Soc. 61(12), 2013 ([abstract](https://eprints.hud.ac.uk/19670)) | Why level panning stays primary on loudspeakers ([ITD](../models/itd.md)) |
| P. M. Morse, K. U. Ingard, *Theoretical Acoustics*, McGraw-Hill, 1968 | Moving sources ([level of moving sources](../models/source-motion.md)) |
| R. S. Woodworth, *Experimental Psychology*, Holt, 1938 | ITD formula ([ITD](../models/itd.md)) |
| G. F. Kuhn, "Model for the interaural time differences in the azimuthal plane", J. Acoust. Soc. Am. 62(1):157–167, 1977 | Low-frequency ITD, why Woodworth is a high-frequency formula ([ITD](../models/itd.md)) |
| N. Tsingos, J.-D. Gascuel, "Soundtracks for Computer Animation: Sound Rendering in Dynamic Environments with Occlusions", Graphics Interface 1997 (`tsingos1997` in `fetch.py`; the proceedings server answers 403 to scripted downloads) | Fresnel-ellipsoid visibility for occlusion ([occlusion](../models/occlusion.md)) |
| N. Tsingos, J.-D. Gascuel, "Fast Rendering of Sound Occlusion and Diffraction Effects for Virtual Acoustic Environments", AES 104th Convention, 1998 | The same method with graphics hardware ([occlusion](../models/occlusion.md)) |
| D. Giannoulis, M. Massberg, J. D. Reiss, "Digital Dynamic Range Compressor Design — A Tutorial and Analysis", JAES 60(6):399–408, 2012 (`giannoulis2012` in `fetch.py`; the author's server failed the TLS handshake) | Real-time limiter designs, the alternative to the offline limiter ([mixing and loudness](../models/mixing-and-loudness.md)) |
| J. A. Moorer, "About This Reverberation Business", Computer Music Journal 3(2):13–28, 1979 | Exponentially decaying noise as late reverberation ([reverb](../models/reverb.md)) |
| V. Välimäki, J. Parker, L. Savioja, J. O. Smith, J. Abel, "Fifty Years of Artificial Reverberation", IEEE TASLP 20(5):1421–1448, 2012 | Survey of reverberation algorithms ([reverb](../models/reverb.md)) |
| A. W. Bronkhorst, T. Houtgast, "Auditory distance perception in rooms", Nature 397:517–520, 1999 | Direct-to-reverberant ratio and distance ([reverb](../models/reverb.md)) |
| N. Tsingos, E. Gallo, G. Drettakis, "Perceptual Audio Rendering of Complex Virtual Environments", ACM Trans. Graphics 23(3):249–258, 2004 (SIGGRAPH) | Culling and clustering of many sources by masking, the alternative to the energy budget ([culling](../models/culling.md)) |
| H. Moeck, N. Bonneel, N. Tsingos, G. Drettakis, I. Viaud-Delmon, D. Alloza, "Progressive Perceptual Audio Rendering of Complex Scenes", Proc. ACM I3D 2007 | Hierarchical clustering and progressive pre-mixing for thousands of sources; more clusters for visible sources ([survey](../survey.md#many-sources)) |
| M. Wand, W. Straßer, "Multi-Resolution Sound Rendering", Proc. Eurographics Symposium on Point-Based Graphics 2004 | Importance sampling of sources (stadium crowd) ([survey](../survey.md#many-sources)) |
| J. Breebaart, G. Cengarle, L. Lu, T. Mateos, H. Purnhagen, N. Tsingos, "Spatial Coding of Complex Object-Based Program Material", JAES 67(7/8):486–497, 2019 | Dolby Atmos object clustering for delivery ([survey](../survey.md#many-sources)) |
| R. Schultz-Amling et al. (Fraunhofer IIS), "Acoustical Zooming Based on a Parametric Sound Field Representation", AES 128th Convention, London, 2010, paper 8120 | Spatial audio following the visual zoom ([survey](../survey.md#camera-lens-and-sound-direction)) |
| ISO/IEC 23008-3, MPEG-H 3D Audio | Screen-related remapping of objects to the playback screen ([survey](../survey.md#camera-lens-and-sound-direction)) |
| L. Cremer, M. Heckl, *Körperschall*, Springer | How plates radiate ([starter sounds](../models/starter-sounds.md)) |
| A. P. French, "In Vino Veritas: A study of wineglass acoustics", Am. J. Phys. 51:688–694, 1983 (not read) | Modes of a drinking glass ([starter sounds](../models/starter-sounds.md)) |
| B. M. Cetegen, T. A. Ahmed, "Experiments on the periodic instability of buoyant plumes and pool fires", Combustion and Flame 93:157–184, 1993 (its result as quoted by later papers) | How often a fire swells ([starter sounds](../models/starter-sounds.md)) |
| K. L. Johnson, *Contact Mechanics*, Cambridge University Press, 1985 | Hertz contact: how force and duration of an impact grow with the speed ([contacts](../models/contacts.md)) |
| A. Akay, "A review of impact noise", J. Acoust. Soc. Am. 64(4):977–987, 1978 | Mechanisms of impact noise ([contacts](../models/contacts.md)) |
| Z. Maekawa, "Noise reduction by screens", Applied Acoustics 1(3):157–173, 1968 | Barrier attenuation from the Fresnel number, an alternative for occlusion ([occlusion](../models/occlusion.md)) |
| M. Barron, L.-J. Lee, "Energy relations in concert auditoriums. I", J. Acoust. Soc. Am. 84(2):618–628, 1988 | The revised theory: reflected sound level falls with source distance ([reverb](../models/reverb.md), ADR 0014) |
| OpenAL Soft, `include/AL/efx-presets.h` (LGPL) | The 113 EFX reverb presets, converted by `tools/efx_presets.py` into `soundstage/engine/data/efx_presets.json` ([reverb](../models/reverb.md)) |

Equations in the PDFs are often images: render the page with `pdftoppm -f N -l N -r 110 -png
<pdf> <prefix>` (poppler-utils) and read the PNG; `pdftotext -layout` finds the page.
