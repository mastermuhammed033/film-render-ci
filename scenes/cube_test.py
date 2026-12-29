"""Builds a tiny test scene: a spinning cube on a floor, 48 frames at 24 fps.

Run headless:
    blender -b -P scenes/cube_test.py
Writes scenes/cube_test.blend next to this script.
"""
import math
import os

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
BLEND = os.environ.get("SCENE_OUT") or os.path.join(HERE, "cube_test.blend")

FRAMES = 48
FPS = 24
RES_X, RES_Y = 1440, 810
SAMPLES = 32

print("== building the cube test scene ==")

bpy.ops.wm.read_factory_settings(use_empty=True)

# cube
bpy.ops.mesh.primitive_cube_add(size=2.0, location=(0.0, 0.0, 1.0))
cube = bpy.context.active_object
cube.name = "TestCube"

mat = bpy.data.materials.new("CubeMat")
mat.use_nodes = True
bsdf = mat.node_tree.nodes.get("Principled BSDF")
bsdf.inputs["Base Color"].default_value = (0.85, 0.32, 0.10, 1.0)
bsdf.inputs["Roughness"].default_value = 0.35
cube.data.materials.append(mat)

# floor
bpy.ops.mesh.primitive_plane_add(size=30.0, location=(0.0, 0.0, 0.0))
floor = bpy.context.active_object
fmat = bpy.data.materials.new("FloorMat")
fmat.use_nodes = True
fb = fmat.node_tree.nodes.get("Principled BSDF")
fb.inputs["Base Color"].default_value = (0.18, 0.18, 0.20, 1.0)
fb.inputs["Roughness"].default_value = 0.6
floor.data.materials.append(fmat)

# light
bpy.ops.object.light_add(type="SUN", location=(5.0, -5.0, 9.0))
sun = bpy.context.active_object
sun.data.energy = 4.0
sun.rotation_euler = (math.radians(50), 0.0, math.radians(35))

# world
world = bpy.data.worlds.new("World")
bpy.context.scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.05, 0.06, 0.09, 1.0)
world.node_tree.nodes["Background"].inputs[1].default_value = 1.0

# camera
bpy.ops.object.camera_add(location=(9.5, -9.5, 5.2),
                          rotation=(math.radians(72), 0.0, math.radians(45)))
cam = bpy.context.active_object
cam.data.lens = 35.0
bpy.context.scene.camera = cam

# render settings: CPU Cycles so it works on a headless runner with no GPU
scn = bpy.context.scene
scn.render.engine = "CYCLES"
scn.cycles.device = "CPU"
scn.cycles.samples = SAMPLES
scn.cycles.use_denoising = True
scn.render.resolution_x = RES_X
scn.render.resolution_y = RES_Y
scn.render.resolution_percentage = 100
scn.render.fps = FPS
scn.render.image_settings.file_format = "PNG"
scn.render.image_settings.color_mode = "RGB"
scn.frame_start = 1
scn.frame_end = FRAMES

# one full turn over the shot
cube.rotation_mode = "XYZ"
cube.rotation_euler = (0.0, 0.0, 0.0)
cube.keyframe_insert("rotation_euler", frame=1)
cube.rotation_euler = (0.0, 0.0, 2.0 * math.pi)
cube.keyframe_insert("rotation_euler", frame=FRAMES)
for fc in cube.animation_data.action.fcurves:
    for kp in fc.keyframe_points:
        kp.interpolation = "LINEAR"

bpy.ops.wm.save_as_mainfile(filepath=BLEND)
print("== saved", BLEND, "| frames", scn.frame_start, "-", scn.frame_end,
      "|", RES_X, "x", RES_Y, "| samples", SAMPLES, "==")
