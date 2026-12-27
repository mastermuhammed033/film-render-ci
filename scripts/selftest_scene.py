"""Configure the built-in startup scene (default cube) for a deterministic headless test render."""
import os
import bpy

scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = int(os.environ.get("SAMPLES", "16"))
scene.cycles.use_denoising = False

w, h = (int(v) for v in os.environ.get("RESOLUTION", "640x360").lower().split("x"))
scene.render.resolution_x = w
scene.render.resolution_y = h
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
print(f"selftest scene ready: {scene.render.engine} {w}x{h} samples={scene.cycles.samples}")
