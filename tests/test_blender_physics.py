"""Simulations that are not baked in the file, sampled between frames and in shots that begin late (marker
``blender``)."""

import numpy as np
import pytest
from test_blender_animated import bake  # noqa: F401

pytestmark = pytest.mark.blender

G = 9.81

FALLING = """
s.gravity = (0, 0, -9.81)
bpy.ops.mesh.primitive_cube_add(size=0.5, location=(0, 5, 20))
box = bpy.context.object
box.name = "Box"
box["sfx"] = json.dumps([{"sample": SOUND, "occlusion": False}])
bpy.ops.rigidbody.object_add()
box.rigid_body.linear_damping = 0.0
"""

SIMULATED = """
# a point that simulation nodes move by 0.1 m at every frame, the first included, with a tagged object on it
bpy.ops.mesh.primitive_cube_add(size=0.1, location=(0, 0, 0))
part = bpy.context.object
part.name = "Part"
part["sfx"] = json.dumps([{"sample": SOUND, "occlusion": False}])
tree = bpy.data.node_groups.new("Sim", "GeometryNodeTree")
tree.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
tree.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
def node(kind):
    return tree.nodes.new(kind)
start, stop, points = node("GeometryNodeSimulationInput"), node("GeometryNodeSimulationOutput"), node("GeometryNodePoints")
start.pair_with_output(stop)
move, put, info, out = (node("GeometryNodeSetPosition"), node("GeometryNodeInstanceOnPoints"),
                        node("GeometryNodeObjectInfo"), node("NodeGroupOutput"))
move.inputs["Offset"].default_value = (0, 0, 0.1)
info.inputs["As Instance"].default_value = True
info.inputs["Object"].default_value = part
for a, b in ((points.outputs[0], start.inputs["Geometry"]), (start.outputs["Geometry"], move.inputs["Geometry"]),
             (move.outputs[0], stop.inputs["Geometry"]), (stop.outputs["Geometry"], put.inputs["Points"]),
             (info.outputs["Geometry"], put.inputs["Instance"]), (put.outputs[0], out.inputs[0])):
    tree.links.new(a, b)
maker = link(bpy.data.objects.new("Maker", bpy.data.meshes.new("Maker")))
maker.modifiers.new("Sim", "NODES").node_group = tree
"""


def height(scene, arrays, name):
    source = next(s for s in scene["sources"] if name in s["id"])
    return arrays["frames"], arrays["src_pos"][:, source["track"], 2]


def test_a_rigid_body_falls_smoothly_between_frames(bake, sine, capsys):  # noqa: F811
    scene, arrays, _ = bake(FALLING, sine, "--frames", "1-20", "--substeps", "4")
    assert "running the simulations of the scene, which are not baked, over frames 1 to 20" in capsys.readouterr().out
    frames, z = height(scene, arrays, "Box")
    steps = -np.diff(z)[8:]  # after the first frames, in which a box hardly moves
    assert steps.min() > 0
    assert steps.reshape(-1, 4) == pytest.approx(np.repeat(steps.reshape(-1, 4).mean(axis=1), 4).reshape(-1, 4), rel=0.02)


def test_a_shot_that_begins_in_the_middle_of_a_simulation(bake, sine):  # noqa: F811
    whole = height(*bake(FALLING + SIMULATED, sine, "--frames", "1-20")[:2], "Box")
    scene, arrays, _ = bake(FALLING + SIMULATED, sine, "--frames", "12-20", "--substeps", "2", name="late")
    frames, z = height(scene, arrays, "Box")
    assert z[::2] == pytest.approx(whole[1][11:], abs=1e-3) and z[0] < 20 - 0.5 * G * (9 / 24) ** 2
    frames, z = height(scene, arrays, "Maker/Part")
    assert z == pytest.approx(0.1 * frames, abs=1e-3)


def test_nothing_runs_without_a_simulation(bake, sine, capsys):  # noqa: F811
    bake("empty('Hum')", sine, "--frames", "1-5")
    assert "running the simulations" not in capsys.readouterr().out
