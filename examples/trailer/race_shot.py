"""Sets the race's scene to the shot that ``window.py`` films: its camera, its frames. Run in Blender before
``sounds.py`` when the window's two commands are run for real (``trailer.py session``)."""

import bpy

CAMERA, FIRST, LAST = "cam_flyby_omega", 3996, 4283

if __name__ == "__main__":
    scene = bpy.context.scene
    for m in list(scene.timeline_markers):  # they would switch to the film's other cameras
        scene.timeline_markers.remove(m)
    scene.camera = bpy.data.objects[CAMERA]
    scene.frame_start, scene.frame_end = FIRST, LAST
