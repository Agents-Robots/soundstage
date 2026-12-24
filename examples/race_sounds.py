"""Tags for six racers passing a standing camera at half the speed of sound: four sounds on each.

The shot and the reasons for every number are in docs/race-film.md. Applied at bake time
(``soundstage bake race.blend --run race_sounds.py``); samples from ``//audio/samples/``.
"""

import bpy

from soundstage.blender import tag

START = 3796    # 200 frames before the shot: the sound has to be on its way when the picture begins

tag.set_scene_settings(occlusion_rate=0)    # open country, nothing between the racers and the cameras

for s in "abcdef":
    ship = bpy.data.objects["ship_" + s]    # its nose points along +X
    common = dict(mode="loop", frame=START, ref_distance=4)
    tag.add_sound(ship, f"pod_roar_{s}.wav", id=f"roar:{s}", group="engines", gain_db=6, **common,
                  forward_axis="-X", cone_inner_deg=110, cone_outer_deg=230, cone_outer_gain_db=-10)
    tag.add_sound(ship, f"pod_rec_{s}.wav", id=f"intake:{s}", group="engines", gain_db=-3, **common,
                  forward_axis="X", cone_inner_deg=110, cone_outer_deg=230, cone_outer_gain_db=-9)
    tag.add_sound(ship, f"pod_whine_{s}.wav", id=f"whine:{s}", group="whine", gain_db=-7, **common,
                  forward_axis="X", cone_inner_deg=140, cone_outer_deg=300, cone_outer_gain_db=-2)
    tag.add_sound(ship, f"pod_sub_{s}.wav", id=f"sub:{s}", group="bass", gain_db=-4, mode="loop",
                  frame=START, ref_distance=12, reverb_send_db=-18)
