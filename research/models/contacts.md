# Contacts

When a body lands on something, and how loud that is: footsteps, a ball that bounces, a box that falls down the
stairs, a hammer. An animation holds the motion but no event, so the bake looks for the moments itself
(`mode = "contact"`, [spec](../../docs/spec/tagging.md#sounds-at-contacts)). The engine sees one-shots with a list
of frames and a level for each.

## Model

**The gap.** For the body of a sound (a mesh; what a bone moves; what a Speaker is parented to) the bake notes at
every sample

- `d`, the gap to the surface below, along that surface's normal: rays go down from the lowest points in 3×3
  cells over the body's extent; or, with `contact_with`, the shortest distance to the named surface;
- `v`, how fast the gap closes. The motion of the ground counts: a hand that a table comes up to lands on it.
  Sliding along the ground does not, on a slope either.

**The landing.** An approach (`v` above `contact_min_speed`) ends when `v` has dropped to a fifth of its highest
value. It is a landing if the gap was then within `contact_reach`, in one of two ways:

1. *It arrives at speed*, as what falls does. With the approach's own acceleration `a`, if that was steady over
   the last frames, the surface is reached after the last sample of free approach (gap `d`, speed `v₀`) by

   ```
   t = 2d / (v₀ + √(v₀² + 2 a d))          v = v₀ + a t
   ```

   This is where the arc before the bounce ends, whether or not a sample lies there. Simulations have none:
   Blender computes them at whole frames, and between them objects move on straight lines, which cuts the bounce off.
2. *It comes to rest gently*, as eased keyframes make it. There is no moment of impact in such a motion. The
   landing is where the speed has dropped, about half a frame before the foot is at rest, and its speed is the
   highest within the last 0.1 s: that of the foot before the animator's easing.

A body that lands again must have left the surface in between, by 3 % of its size and by a tenth of its way down.
A step 3 times faster than those before and after it is a jump (stepped keyframes, a teleport) and no approach.
What touches a surface and goes on, as a crate that tips over the edge of a shelf, is followed from there to the
next surface: the touch of the shelf and the landing below it are two contacts.

**Parts of a body.** A box on its edge touches the ground and still falls. A part of a rigid body lands on its
own when it comes down from at least 40 % of the body's height, counted since the body stands on the point it
stands on. This is what tells a box that tumbles (each side falls from its full height) from a wheel (the next
corner is always low already). Parts that land within 0.05 s make one sound. A foot has no such parts: heel and
toe are one step.

**The level.** The sound pressure of an impact is proportional to its speed `v`, as two arguments say:

- The air displaced by a body that stops suddenly: for a hard sphere of volume `V` the radiated energy is
  `E = ¼ ρ₀ V v²` (Cremer and Heckl, cited by Sarradj 2001).
- What rings afterwards is a set of linear modes, excited by the momentum that is transferred, `m v (1 + e)`.

So the level of contact `i` is

```
L_i = contact_level · 20 log₁₀( v_i / v_full ) dB          v_full = contact_speed, or the fastest contact of the sound
```

6 dB per doubling of the speed, 3 dB per doubling of the height of a fall, 0 dB for the fastest contact: the
recording is taken for that one. `contact_speed` gives several sounds the same scale (a left and a right foot).

## Choices

| Question | Choice | Alternatives and why not |
|---|---|---|
| Where contacts come from | The gap between surfaces, over the shot | Contacts of the physics engine: Blender does not export them, and most contacts are keyframed. Peaks of the acceleration: an eased foot has none, and a hand that waves has many. Zero height of a bone: misses stairs, ramps and moving ground. |
| How the surface below is found | Nine rays from the body's lowest points | One ray from the origin: misses the edge of a step under half a foot. Distance to every object in the scene: much more work, and a box beside a wall would touch it all the time. Thin things (a rail, a rope) may lie between the rays: name them with `contact_with`. |
| Time and speed | The approach continued to the surface | First sample within reach: up to 47 ms early at 24 fps, 16 dB too quiet for a simulated fall, or a whole bounce too late ([E23](../experiments/E23-contacts.md)). More samples per frame: 4 times as many cost 4 times the bake and do not help simulations, which have none between frames. |
| Gentle landings | Highest speed in the last 0.1 s | Speed at the touch: zero for an eased foot, so all steps would be silent or equally loud. Over a longer time: a foot that swings down fast and then hovers would sound like a stamp. |
| Level law | Pressure ∝ speed | Force ∝ `v^1.2` (Hertz): +7.2 dB per doubling of the highest force, but the contact also gets shorter, and what rings below half the inverse contact time gets 6.0 to 6.4 dB. Energy ∝ `v²` with a part that depends on the materials: the exponent is `contact_level`, for those who know better. |
| Brightness | Not changed with the speed | A low-pass per contact from the Hertz contact time (∝ `v^−0.2`): the recording holds an unknown contact already, and over a factor of 4 in speed the corner moves by a third. |
| Rolling, sliding | No sound of their own | Van den Doel et al. (2001) synthesize them from surface profiles. Here a loop with `gain_prop` does it, driven by the speed. |
| Reach | 10 % of the body's size, at most 0.1 m | Zero: animated feet hover over or sink into the floor by centimetres. |
| Sound without a surface (an empty, a bone of a rig without a mesh) | Lands at the lowest gap it reaches | None: the origin of a foot bone is at the ankle and never touches anything. |
| When the event is heard | At the listener after the travel time, as every sound | At the picture: `sync_to_picture`. A contact 20 m away is heard 58 ms late, half of what viewers begin to notice (ITU-R BT.1359: 125 ms late, 45 ms early). |

## Implementation

- `soundstage/blender/bodies.py`: `Body`, which geometry belongs to a sound and where its points are.
- `soundstage/blender/contacts.py`: `Below` and `Against` measure the gap, `Contacts` runs over the samples of
  the bake and writes `frame` and `frame_gain_db` into the source.
- `soundstage/blender/landings.py`: from gaps and speeds to landings; numpy only.
- The engine has no part in it: `takes.py` gives each trigger its level ([signal
  model](../../docs/spec/signal-model.md#takes)).

What Blender's ray casts hit and cost is on the page on
[Blender integration](blender-integration.md#ray-casts-against-the-scene).

## Verification

- `tests/test_landings.py`: falls, bounces, eased feet, stairs, a hammer, jumps, tumbling boxes, wheels and what
  wobbles, on known motions.
- `tests/test_blender_contacts.py`: in Blender, rigid bodies, a character with bones and skin that walks and
  climbs stairs, a hammer on a nail (`contact_with`), a table that comes up under a cup, a slope, a floor of
  instances, fog and hidden helpers in the way, what rolls and what topples, and the messages for sounds that
  touch nothing.
- [E23](../experiments/E23-contacts.md): simulated falls at 24 fps within 10 ms and 4 dB (95 %; median 0), keyframed
  steps of the same kind within 0.5 dB of each other; rigid bodies in Blender land within 2 ms and 0.01 dB of the
  theory, and their flights agree with the speeds after each bounce.

## Limits

- **One mesh is one body.** A walking character that is tagged as a whole touches the ground all the time:
  give each foot a sound with its `bone`.
- **The sound comes from the origin** of the object or the head of the bone, not from the place that touches.
- **Slow feet** (9 frames or more for the way down) read 1 to 2.5 dB low, because their highest speed is more than
  0.1 s before the end.
- **Copies of the same asset** do not count as ground for each other, and ground made of instances counts as
  standing still, as does ground whose shape changes.
- **Ground made by geometry nodes as mesh instances** can be missed by a body that rests on it with its lowest
  face in exactly the same place; the ray that has passed the body starts a millimetre further down.
- **Friction, materials, brightness and rolling** are not modelled; how a contact sounds is the recording's part.

## References

- E. Sarradj, "Walking noise and its characterization", ICA 2001 (`sarradj2001`): radiated energy of a body that
  stops, after L. Cremer, M. Heckl, *Körperschall*; "nonlinear processes are of importance during the impact".
- K. van den Doel, P. G. Kry, D. K. Pai, "FoleyAutomatic: Physically-based Sound Effects for Interactive
  Simulation and Animation", SIGGRAPH 2001 (`vandendoel2001`): energy and hardness as the two characteristics of an
  impact; linear modes; rolling and sliding.
- K. L. Johnson, *Contact Mechanics*, Cambridge University Press, 1985: Hertz contact, highest force ∝ `v^(6/5)`,
  contact time ∝ `v^(−1/5)`.
- A. Akay, "A review of impact noise", J. Acoust. Soc. Am. 64(4):977–987, 1978.
- ITU-R BT.1359-1, "Relative timing of sound and vision for broadcasting", 1998 (`itu1359`).
