# Tutorial: sound for a shot, in Blender

From an animation without sound to a mix that plays with it, in a panel in Blender. You need the
animation (a .blend in which something moves) and a sound file for the thing that moves; if you have none,
the extension brings some to start with.

The idea in one sentence: you put sounds where they belong in the scene, and SoundStage works out
what a microphone at the camera would record. Volume curves, pan curves and pitch bends are not
drawn by hand; they follow from the motion.

Blender must be 5.1 or newer. For older versions, and for work without a window, there is the
[command line](tutorial.md); both read the same scenes and make the same mix.

## 1. Install

1. From the [releases page](https://github.com/Agents-Robots/soundstage/releases), get the zip for your
   system: `linux_x64`, `windows_x64` or `macos_arm64`. Do not unpack it.
2. Drag the zip into Blender's window and confirm. Or: Edit → Preferences → Get Extensions → the
   arrow at the top right → Install from Disk.

Nothing else is needed; the extension brings its engine along and does not use the network.

## 2. Open the panel

Open the animation. It must have been saved once and have a camera. With the mouse over the 3D view,
press **N** and choose the tab **SoundStage**.

![The tab SoundStage in the sidebar of the 3D view](../site/img/panel-start.webp)

## 3. Put a sound on an object

Select the object that makes the sound and press **Add Sound**. In the file browser choose the file, and
on its right say two things:

- **Plays**: *Loop* for an engine, a hum, a waterfall, which sound all the time; *At This Frame* for
  a bang or a door, which start at the current frame; *At Contacts* for a ball or a foot, which sound
  whenever they meet the ground.
- **As Loud As**: what the source compares to. This is the setting that matters most. It sets the
  distance to the camera up to which the sound has its full volume; from there on, every doubling of
  the distance takes 6 dB off.

| As Loud As | Full volume to |
|---|---|
| Watch, Keyboard, Footsteps | 1 m |
| Voice, Door, Small Engine | 3 m |
| Car, Large Machine | 8 m |
| Plane, Ship, Waterfall, Explosion | 30 m |

A sound file can also be dropped on the object from a file manager. Mono files without echo are best for things in
space; stereo files are mixed down.

**No sound file at hand?** *Starter Sounds*, below *Add Sound*, has some to begin with: engines, footsteps, impacts,
water, fire, wind. Choose one and it is on the object, with how it plays and how loud it is already set. The files
are put into the folder `starter_sounds` beside your .blend. They are computed, not recorded, and yours to use for
anything; a good recording of the thing in your shot will still sound better.

![The settings of a sound that repeats](../site/img/panel-loop.webp)

The line under the distance says what the camera hears at the current frame: how far away the object
is, how much quieter that makes it, and how long the sound takes to arrive. Move through the timeline
and it follows.

## 4. Put a sound on a frame

For a horn, a door, an impact: go to the frame where it happens, select the object, **Add Sound**, *At This
Frame*. Further frames are separated by commas; the button beside the field adds the current one.

![The settings of a sound at a frame](../site/img/panel-once.webp)

Here the sound is made at frame 97 and is heard half a second later, as it would be from a lighthouse
171 m away. Should it be heard on the frame itself, open *Timing and Pitch* and switch on **Sync to Picture**.

Things that fall, bounce or walk need no frames. With *At Contacts* SoundStage finds the moments when the object
lands, and a hard landing sounds louder than a soft one. For the steps of a character, select its armature and choose
the foot under **Bone**, one sound for each foot. After a render the panel says how many contacts it found, and with
what.

## 5. Add what is everywhere

Wind, waves, rain or music do not come from one point. **Ambience** adds such a sound; it plays as it is,
at the volume you give it. *Wind* and *Rain* in the menu *Starter Sounds* are of this kind.

## 6. Choose the place

Outdoors in a field and in a hangar, the same engine sounds different. Under **Environment** choose where
the camera stands, or press the magnifying glass and search for a word such as `street` or `cave`.
**Echo (dB)** makes the echo weaker or stronger.

Walls, houses and vehicles need no setup: a source that disappears behind a large object becomes
quieter and duller.

## 7. Render the sound

Press **Render Sound**. You can go on working while it runs. The first time takes a little longer, because
the engine is prepared for your computer.

![The finished mix: the result in the panel, the strip in the sequencer](../site/img/panel-done.webp)

The panel then says what came out, with warnings and hints if something needs a look: a sound that
will hardly be heard, a file that is missing, a setting without effect. The mix is

- a file beside the .blend, with its name (`harbour.blend` → `harbour.wav`), as long as the shot, for your
  video editor: it starts at the first frame of the shot;
- a strip in Blender's video sequencer. Press the **space bar** and the animation plays with its sound. If
  the picture falls behind, press **Play in Time with the Sound**: Blender then skips frames instead.

If Blender renders the shot as a video file without sound, the panel offers **Write Sound into the Video**.

After a change press Render Sound again; the strip gets the new mix. If you have only changed sounds, their
volume, file or environment, **Render with Last Motion** is quicker: it does not follow the movements again.

## 8. When it does not sound right

| What you hear | What to change |
|---|---|
| A sound is too quiet against the others | **Full Volume To** larger, or **Volume** higher |
| It fades too fast as it moves away | **Full Volume To** larger, and **Volume** lower to match |
| The bang comes after the flash | That is the way of the sound: 343 m take one second. *Timing and Pitch* → **Sync to Picture** |
| The pitch bends too much as it passes | *Environment* → *Air and Motion* → **Doppler** 0.5, or 0 for none |
| Too much echo | *Environment* → **Echo** −6 dB |
| A sound is muffled although it is in view | An invisible or open object stands in the way (a helper mesh, a fence). Select it; *Environment* → *Obstacles and Ground* → **Blocks Sound** → *Never* |
| A car on a road sounds thin | Outdoors the road adds weight: *Environment* → **Ground** → *Asphalt*, or what your ground is made of |
| It should come from everywhere | Switch off **Has a Place** |
| A click where the loop starts again | *Timing and Pitch* → **Crossfade** 0.5 s |
| Everything is too loud or too quiet for its purpose | *Render Sound* → **Loudness** |

Every setting explains itself when the mouse rests on it.

## Where to go next

- [What the extension does with your file](spec/extension.md), and where it keeps its settings
- [Every setting of a sound and of a scene](spec/tagging.md); the tooltip in the panel names the key used there
- [Usage](usage.md): samples, occlusion and reverb in detail, separate files per group of sounds for
  mixing, scenes with thousands of sources
- [How a race film got its sound](race-film.md): one shot of a real film, with its numbers
- [What is computed, and how it was checked](../research/README.md)
