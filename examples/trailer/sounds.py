import bpy
from soundstage.blender import tag

for s in "abcdef":
    ship = bpy.data.objects["ship_" + s]
    tag.add_sound(ship, f"pod_roar_{s}.wav", gain_db=10)
    tag.add_sound(ship, f"pod_whine_{s}.wav", gain_db=-7)
