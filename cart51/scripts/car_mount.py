"""Import a car GLB, lay its length along X, centre it, save a staging .blend."""
import math, sys
import bpy
from mathutils import Matrix, Vector
_a = sys.argv[sys.argv.index('--')+1:]
print('ARGS', _a)
src, out = _a[0], _a[1]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
objs = [o for o in bpy.context.scene.objects if o.type == 'MESH']
bpy.ops.object.select_all(action='DESELECT')
for o in objs:
    o.data.transform(o.matrix_world); o.matrix_world = Matrix.Identity(4)
    o.select_set(True)
bpy.context.view_layer.objects.active = objs[0]
bpy.ops.object.join()
o = bpy.context.view_layer.objects.active
o.name = 'car'
pts = [v.co for v in o.data.vertices]
mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
d = mx - mn
if d.y > d.x:                      # length along Y -> turn it onto X
    o.data.transform(Matrix.Rotation(-math.pi/2, 4, 'Z'))
pts = [v.co for v in o.data.vertices]
mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
o.data.transform(Matrix.Translation((-(mn.x+mx.x)/2, -(mn.y+mx.y)/2, -(mn.z+mx.z)/2)))
o.data.update()
print('CAR dim', tuple(round(v,3) for v in (mx-mn)), 'verts', len(o.data.vertices))
bpy.ops.wm.save_as_mainfile(filepath=out)
print('SAVED', out)
