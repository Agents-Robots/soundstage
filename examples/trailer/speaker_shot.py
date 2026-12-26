"""The shot in which a racer gets a Speaker object by hand: one moment of the race held still, looked at by a
view that drifts around the racer. ``speaker.py`` films it in Blender's window. Run in Blender by
``soundstage bake --run`` it sets the same up as a scene: the racer with that speaker, heard from the view."""

import math
import sys
from pathlib import Path

import bpy
from mathutils import Euler, Matrix, Vector

sys.path.insert(0, str(Path(__file__).parent))
from cut import MOMENT, PICK, SPEAKER_FRAMES  # noqa: E402

SHIP = "ship_b"
SAMPLES = "//audio/samples"
SOUND = "pod_roar_b.wav"
PLACE = Vector((-1.95, -1.3, 0.0))
"""Where the speaker is added, in the racer's axes (metres): behind one of its two engines."""
LENS = 50.0


def hold() -> Matrix:
    """The racer standing where it is at ``MOMENT``; returns its matrix."""
    bpy.context.scene.frame_set(MOMENT)
    ship = bpy.data.objects[SHIP]
    m = ship.matrix_world.copy()
    ship.animation_data_clear()
    ship.matrix_world = m
    return m


def view(ship: Matrix, i: float) -> tuple[Vector, Matrix, float]:
    """The point looked at, the view's rotation and its distance at frame ``i`` of the shot."""
    t = i / SPEAKER_FRAMES
    around, up, distance = math.radians(329 - 15 * t), math.radians(-4), 6.9 - 0.7 * t
    way = Euler((0, 0, ship.to_euler().z)).to_matrix() @ Vector((math.cos(around) * math.cos(up), math.sin(around) * math.cos(up), math.sin(up)))
    turn = way.to_track_quat("Z", "Y").to_matrix()
    at = ship.translation - turn.col[0] * 0.45 - turn.col[1] * 0.45  # the racer stands right of the middle, above the caption
    return at, turn, distance


if __name__ == "__main__":
    from soundstage.blender import tag

    tag.set_scene_settings(reverb="outdoors_deepcanyon", reverb_send_db=-7.0, reverb_send_law="revised")  # the race's
    scene = bpy.context.scene
    ship = hold()
    for marker in list(scene.timeline_markers):
        scene.timeline_markers.remove(marker)
    camera = bpy.data.objects.new("View", bpy.data.cameras.new("View"))
    scene.collection.objects.link(camera)
    scene.camera, camera.data.lens = camera, LENS
    for i in range(-30, SPEAKER_FRAMES + 60, 3):
        at, turn, distance = view(ship, i)
        camera.matrix_world = Matrix.Translation(at + turn.col[2] * distance) @ turn.to_4x4()
        camera.keyframe_insert("location", frame=MOMENT + i)
        camera.keyframe_insert("rotation_euler", frame=MOMENT + i)
    scene.frame_start, scene.frame_end = MOMENT - 10, MOMENT + SPEAKER_FRAMES + 40  # it rings on into the next shot
    scene.frame_set(MOMENT + PICK)  # Blender starts a new speaker's sound at the current frame
    bpy.ops.object.speaker_add(location=ship @ PLACE)
    speaker = bpy.context.object
    speaker.data.sound = bpy.data.sounds.load(str(Path(bpy.path.abspath(SAMPLES)) / SOUND))
    speaker.parent, speaker.matrix_parent_inverse = bpy.data.objects[SHIP], ship.inverted()
