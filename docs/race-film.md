# How a race film got its sound

In [The Podrace](https://www.youtube.com/watch?v=iHtTZ12hGik), a film by Christian Gloor, six racers fly
along a coast, through a swamp and into a city at about 170 m/s, half the speed of sound. Their engines,
and the loudspeakers of the festival they fly past, are rendered by SoundStage for every camera of the
film. This page goes through one of its shots, from the first speaker to the mix, and then through what
the whole film needed on top. All numbers are measured on the film's scene.

![A racer with two glowing engines crosses a river between lit towers at night, under a ringed planet](../site/img/race.webp)

The shot: a camera stands in the swamp and turns with the racers (frames 3996–4283, 9.6 s). They
come from 1.1 km away, pass it at 14 to 40 m, all six within one second, and are gone.

- [One racer, by hand](#one-racer-by-hand)
- [Start early, and pad far enough](#start-early-and-pad-far-enough)
- [All six, by script](#all-six-by-script)
- [Check it without listening](#check-it-without-listening)
- [Reverb belongs to the place](#reverb-belongs-to-the-place)
- [From a shot to the film](#from-a-shot-to-the-film)
- [Music from loudspeakers in the scene](#music-from-loudspeakers-in-the-scene)
- [What the mix does on top](#what-the-mix-does-on-top)

## One racer, by hand

No script is needed to hear a racer pass. In Blender:

1. Go to a frame well before the shot (here 3796, 200 frames before it; the next section says why).
2. Add → Speaker, move it to the engine, select the speaker and then the racer, Ctrl+P → Object. It
   now flies along.
3. In the speaker's properties (Object Data), open the sound, a mono loop of the engine.
4. Set Distance Reference to 4. This is the distance in metres at which the sound has its full
   level; it falls by 6 dB for each doubling beyond. A speaker's Volume ends at 1, so a source that
   is too quiet gets a larger reference, not more volume.
5. A Speaker plays its sound once. An engine runs on: Object Properties → Custom Properties → New,
   name `sfx_loop`, value 1. A second one, type String, name `sfx_group`, value `engines`, gives the
   engines a stem of their own.

![Blender's window: a racer in the viewport with a Speaker object at its engine, and the speaker's properties with the sound pod_roar_b.wav](../site/img/speaker.webp)

Save, then:

```bash
soundstage bake race.blend --out race --pad 4.3
soundstage render race/scene.json -o race/mix.wav --normalize -20 --report --plot
```

The bake reads the racer's path, the camera and its lens from the .blend; the render makes the
sound. Nobody drew the pitch: the loop plays 2.0 times as fast as the racer comes and 0.67 times as
fast when it is gone, an octave up and a fifth down, because that is what a source at half the speed
of sound does.

## Start early, and pad far enough

At the first frame the racers are 1.1 km away. What the camera hears there left them 4.2 s earlier,
when they were still 1.4 km away. Two things follow for every fast or distant source:

- **The sound has to start before the shot.** A loop that starts with the picture is silent until
  its first sound has arrived. The film cuts to this camera at frame 4092; loops that start there
  leave the cut silent for its first 1.9 s. The film's loops start 200 frames early. A loop without
  a start frame (a tag without `frame`) has always been running and needs no thought; a Speaker
  starts at the frame where it was added.
- **The bake has to look back that far.** It records the scene for `--pad` seconds before the shot,
  3 by default. If that is too short, the first positions are held, and pitch and delay are wrong at
  the start. Bake and render both warn and name the padding that is enough: 4.3 s for this racer,
  4.4 s for all six.

## All six, by script

Six racers with four sounds each are 24 speakers, so the film tags them with a script. The .blend
stays as it is; the bake applies the script while it reads the scene:

```bash
soundstage bake race.blend --run race_sounds.py --out race --pad 4.4
soundstage render race/scene.json -o race/mix.wav --stems --report --plot \
    --set reverb=outdoors_valley --set reverb_critical_m=60
```

The complete script is [`examples/race_sounds.py`](../examples/race_sounds.py). Its core is one call
per sound:

```python
ship = bpy.data.objects["ship_" + s]    # its nose points along +X
common = dict(mode="loop", frame=START, ref_distance=4)
tag.add_sound(ship, f"pod_roar_{s}.wav", id=f"roar:{s}", group="engines", gain_db=6, **common,
              forward_axis="-X", cone_inner_deg=110, cone_outer_deg=230, cone_outer_gain_db=-10)
```

An engine is several sounds because it is heard from several sides. As the racer passes, its cones
turn past the camera, and the intake gives way to the exhaust without a fade in any editor:

| Sound | Points | Gain | Why |
|---|---|---|---|
| `roar`: exhaust | backwards, 110° full, −10 dB outside 230° | +6 dB | the pass and what follows it |
| `intake`: a recorded jet from the front | forwards, −9 dB outside | −3 dB | the approach |
| `whine`: turbine, a tone near 1 kHz | forwards, wide, −2 dB outside | −7 dB | the pitch can be followed on it. At the exhaust's level it stands over everything |
| `sub`: the low end | all around, `ref_distance` 12 m, `reverb_send_db` −28 | −4 dB | carries farther, stays out of the reverb |

Three decisions behind the script:

- **A sample per racer** (`pod_roar_a` to `pod_roar_f`). Six copies of one loop at slightly
  different pitches sound like one racer with an echo.
- **Groups are what you want to balance later.** `engines`, `whine` and `bass` come out as one stem
  each.
- **Occlusion is off** (`occlusion_rate=0`). Nothing stands between the racers and a camera in the
  swamp, and the scene has 650,000 boxes to look through. With occlusion the bake of a single racer
  took 4.4 minutes, without it all 24 sources take 50 seconds. It was wrong as well: the terrain is
  one of the objects, and the box around a hilly tile reaches over the flat ground beside it, which
  hid the racer in 136 of the shot's 288 frames. Where buildings do stand in the way, keep occlusion
  on and mark such objects `sfx_occluder = "mesh"`
  ([usage](usage.md#4-environment-occluders-and-reverb)).

## Check it without listening

`--plot` draws what the engine did. A mistake in the scene or in a tag shows here before it is worth
listening:

![Five charts over the frames of the shot, one line per racer: distance falls from 1.4 km to 14–40 m, level peaks as each one passes, the pan jumps from the middle to the right, the delay falls from 4.2 s to near zero, the playback rate climbs to 2.0 and drops to 0.67](../site/img/race-plot.webp)

*The exhausts of the six racers. As each one passes, its playback rate falls from about 2 to 0.67,
in 0.2 s at 14 m and in 0.7 s at 40 m: the wider the pass, the slower the fall.*

- **Level** peaks when the racer passes in the picture; if it does not, the camera or the frame
  range is wrong.
- **Pan** goes to the side on which the racer leaves the picture.
- **Playback rate** has no spikes. A spike is a jump in the animation.
- The report lists for every source how close it came and for how many frames it was audible. Look
  there for a sound that nobody will hear.

## Reverb belongs to the place

Reverb is a setting of the render, so trying another one takes seconds and no bake. Each place of
the film has its own. `reverb_critical_m` is the distance at which a racer is as loud as its reverb:

| Place | `reverb` | `reverb_critical_m` |
|---|---|---|
| coast, arrival | `outdoors_rollingplains` | 55 |
| gorge | `outdoors_deepcanyon` | 30 |
| city, finish | `city_streets` | 70 |
| bay | `outdoors_valley` | 45 |
| swamp | `outdoors_valley` | 60 |
| mountain saddle | `mountains` | 80 |

The amount decides whether a pass sounds fast. Reverb holds the level up after the racer is gone,
and fast means gone quickly. In this shot the reverb is 3 dB below the direct sound at 30 m, 9 dB
below at 60 m and 13 dB below at 90 m. Without the setting the valley has its natural balance at 9 m,
and the reverb is 7 dB louder than the racers, which pass at 14 to 40 m: a valley that answers, and
too much for a race. Under music the louder settings work; where the engines are alone, go higher.

## From a shot to the film

- **Cameras.** The film switches cameras with markers on Blender's timeline (Marker → Bind Camera to
  Markers). The bake follows them, and at each cut the sound cuts too: new level, new side, no glide
  in pitch. One bake then covers a whole sequence.
- **A bake per pass.** Some sequences show the same frames of the race twice from different cameras.
  A timeline holds one camera per frame, so those have two bakes, 13 for ten sequences.
- **Standing cameras.** The pitch falls only when a source moves against the camera. A camera that
  flies along with the racers hears a steady engine, which is right, and dull after a while. The
  passes are in the shots where it stands.
- **Settings that turned out not to matter.** The film was baked with 8 sub-frames per frame. On its
  closest pass, 2.4 m at 171 m/s, the default of 4 differs from that by −50 dB; 2 differ by −37 dB
  and 1 by −27 dB. Keep the default.

## Music from loudspeakers in the scene

The racers fly past a festival, and its music comes from the line arrays and delay towers in the
scene. Music does not survive the physics of a camera at 170 m/s: it would go out of tune and off
the beat. These sources therefore keep the distance, the direction and the reverb, and leave out the
rest:

```python
tag.add_sound(tower, "music_part_1.wav", mode="once", frame=695, group="pa", ref_distance=60,
              doppler=0,               # stays in tune
              sync_to_picture=True,    # stays on the beat: no delay for the distance
              occlusion=False)
```

They are baked on their own, with 2 sub-frames, and rendered to a file of their own. A cut then
changes how loud the music is and where it comes from, but never the beat.

## What the mix does on top

SoundStage gives every pass its physical level. Some of that is changed on purpose in the film's
mix, which is made from the stems outside SoundStage:

- **Distance counts for less.** Between a camera at 3 m and one at 300 m lie 40 dB; the mix keeps a
  few of them, set per shot by the kind of camera.
- **One racer leads a pass.** Six racers within a second cover each other's falling pitch. In most
  shots one is kept up and the others are lowered.
- **Sound leads or trails the picture** by a few frames at some cuts.
- **Music, voices, crowd and fireworks** are added, the engines make room for them, and the whole is
  brought to −16 LUFS with a true peak of −2 dBTP.

Render with `--stems` for this. The stems start at the first frame of the shot like the mix, and add
up to it.

## Next

- [Usage](usage.md): all steps with their options
- [Tagging](spec/tagging.md): every key, and how a Speaker's settings map to them
- [Agent guide](agent-guide.md): the same procedure for a coding agent
- [`examples/trailer`](../examples/trailer/README.md): the trailer cut from this film and another
  one, with the sound drawn in
