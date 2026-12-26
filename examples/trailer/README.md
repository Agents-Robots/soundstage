# Trailer

A minute that shows what SoundStage does by drawing the sound into finished film frames. The
pictures come from two animations that use the library: a city flown over by a drone, and
[The Podrace](https://www.youtube.com/watch?v=iHtTZ12hGik) by Christian Gloor, a race along a coast,
through a swamp and into a city. What is drawn over them is read from the scene files that their sound
was rendered from. There is no score and no added sound: everything heard is a `soundstage render` of a
baked scene.

The films' projects live outside this repository. Name their folders in `sources.local.toml` next to
this file (gitignored):

```toml
[projects]
race = "/path/to/the/race"
metropolis = "/path/to/the/city"
```

## Storyboard

Times are for the cut in [`cut.py`](cut.py), which holds every shot's frames and gain; the captions
and what is drawn are in [`picture.py`](picture.py).

| Time | Shots | Picture | Caption |
|---|---|---|---|
| 0:00 | `wave` | The city, dark. Every source lights up at the moment its sound reaches the camera | Every light that comes on is a sound. / They arrive at the speed of sound. |
| 0:06 | `statue`, `party` | All sources at their places, sized by their level at the camera; two of them named, with distance and delay. The drone passes the party whose music has been heard since the start, and the lights fade | 2,200 sources. Each one placed where it is. / The music is an object in the scene. |
| 0:20 | `COAST2-03`, `GORGE-04`, `SWAMP-03` | Racers passing a standing camera. Faint shells show the sound of one of them on its way; a gauge shows the pitch that arrives from each | Racers at 170 m/s. Half the speed of sound. / Each ring is sound on its way to you. / An octave up as they come. A fifth down as they go. |
| 0:30 | `speaker` | Blender's window: Shift+A, Speaker, a sound chosen from the list, and the engine is heard | Put a speaker on it. |
| 0:36 | `SWAMP-06` | The same for all six by script: it is typed, the two commands run, the grey viewport becomes the film and fills the picture as the racers arrive | Or tag objects with a script. / Bake. Render. / Your scene, heard from its camera. |
| 0:45 | `BAY-08` to `CITY2-17` | Six more passes, nothing drawn over them | Every cut is heard from the new camera. |
| 0:55 | `end` | End card: name, one line, `pip install soundstage` | |

Two rules for the cut:

- **The race is seen from standing cameras.** What the engine adds is heard when a source moves against the
  listener: the approach, the pitch falling, the side changing. A camera that flies along with the racers hears none of it.
- **The city is left on a beat of its music**, after the drone has passed the party (`party` ends at 2652, a
  kick). The beats are not evenly spaced: the drone's speed stretches them.

The speaker comes before the script: it is the way that needs no code, and the script reads as the shortcut for many
objects.

## Making it

```bash
.venv/bin/python examples/trailer/trailer.py speaker    # Blender's window with the speaker, filmed, and its bake: about 20 min
.venv/bin/python examples/trailer/trailer.py window     # Blender's window, filmed: about 30 min
.venv/bin/python examples/trailer/trailer.py session    # the commands in the window, run: about 5 min
.venv/bin/python examples/trailer/trailer.py sound      # out/trailer/trailer.wav, sound.json
.venv/bin/python examples/trailer/trailer.py frames     # out/trailer/frames/
.venv/bin/python examples/trailer/trailer.py join       # out/trailer/trailer.mp4 and trailer_1080.mp4
```

`speaker` and `window` need `xvfb-run`, and draw with software OpenGL where there is no GPU. `sound SWAMP-03` renders one shot
again and joins all; `frames 760 900` draws single frames.

| File | What it does |
|---|---|
| `cut.py` | The cut: shots, frames, gains |
| `films.py` | The films' frames, and what a scene file says about a frame |
| `sound.py` | Renders every shot's sound and joins it |
| `picture.py` | Draws a trailer frame |
| `window.py` | Films Blender's window (runs in Blender) |
| `speaker.py` | Films the racer getting its Speaker object, with the real menus (runs in Blender) |
| `speaker_shot.py` | The racer held still, the view around it, and the same speaker for the bake |
| `sounds.py` | The script typed in the window; also the one `session` runs |
| `race_shot.py` | The camera and the frames of the filmed shot |
| `trailer.py` | The command line |

## What is measured and what is staged

The drawings are the engine's own data, not an illustration of it:

- a light in the opening comes on when `343 m/s × time` reaches its source's distance, and the scene
  file has every loop start at the same frame, so light and sound coincide;
- shells are spheres that grow at 343 m/s around the points where a racer was. They are kept faint and to one
  racer per shot (the one that leads its sound; in `GORGE-04` the last to come): the outlines of all six at
  once covered the picture;
- the pitch gauge is the rate at which emission time runs at the camera, which is what the engine's
  delay lines play back.

Staged, and to be kept in mind when a caption changes:

- **The opening differs from the film.** In the film the city sounds from the first frame; here a copy
  of its scene file starts all sources at once.
- **Shots are heard from their camera alone.** The race's film cuts from camera to camera; copies of its
  scene files hold each shot's camera beyond its ends, so the sound can ring out over the trailer's cuts.
- **The racers' layers have the trailer's balance** (`RACE_LAYERS_DB` in `cut.py`): the turbine whine, a tone
  at 1 kHz, is 10 dB lower and the exhaust 4 dB higher than in the race's bake, where the two are equally
  loud. The race's own mix does the same per shot; without its music the whine stood over everything else.
  The wind is 16 dB lower: it belongs to a camera that flies along.
- **The reverb is lower than in the films** (`REVERB_DB` in `cut.py`): 9 dB in the race, 6 dB in the city. The race's
  bake sounds like a deep canyon everywhere, over open water too, and its music covers that; alone, the reverb
  was as loud as the engines at a standing camera and hid how fast a racer is gone.
- **One racer leads most passes** (`carrier` in `cut.py`): the five others are 12 dB lower, as in the race's own
  mix. At full level the six passes run into one another and the falling pitch cannot be followed. All six are
  equal in `GORGE-04`, `SWAMP-06`, `CITY-18` and `CITY2-17`. The gauge shows all six.
- **`speaker` is a moment of the race held still.** The racer stands, so that it stays in the viewport while it gets its
  speaker, and what is heard is a bake of just that: the racer, a Speaker object with the sound chosen in the
  picture and every other setting as Blender adds it, heard from the viewport's eye. The menus are Blender's own,
  worked by simulated mouse and key events; the pointer is drawn in afterwards. The parenting to the racer, which
  the caption names, happens off the picture (Ctrl+P). On the moving racer the same speaker bakes to playback
  rates of 0.67 to 2.0 at `SWAMP-06`'s camera.
- **`SWAMP-06` is heard with all of the film's sources**: four layers per racer and two background beds, 26 sources
  where the seven lines in the window make 12. Those lines do run as shown: `session` bakes and renders the shot with
  them, and the answers in the window are its output, shortened to the first rows and without the wait
  of about four minutes. The scene's real file name is replaced by `race.blend`.
- **Levels are set per shot** by ear-independent means: every shot's measured loudness is brought near
  the others', then the join is limited to -1 dBTP (`sound.json`).
- **Night shots are brightened** (`LIFT` in `picture.py`): `COAST2-03` and `SWAMP-03` by 1.35, `SWAMP-06`, which takes
  the place of Blender's grey viewport, by 1.6. All pictures under shells are darkened by 0.86.

No picture may show a file path, a user name or a host name. The window is filmed without title bar
and outliner for that reason, and the sound is chosen from the list of the file's sounds, not in the file dialog, which
shows folders; check frames at full size after a change.
