"""Load an external pistol mesh, normalise it to the staging frame, save it.

Staging frame: bore along X, muzzle at x=0, body toward +X, up +Z,
overall length 0.2296 m, bbox centred on the origin in Y/Z.
"""
import math, sys
import bpy
from mathutils import Matrix, Vector

args = sys.argv[sys.argv.index('--')+1:]
src, out = args[0], args[1]
subdiv = int(args[2]) if len(args) > 2 else 1

bpy.ops.wm.open_mainfile(filepath=src)
meshes = [o for o in bpy.data.objects if o.type == 'MESH']
print('OBJECTS', [(o.name, len(o.data.vertices), tuple(round(d, 3) for d in o.dimensions)) for o in meshes])
for m in bpy.data.materials:
    print('MAT', m.name)

DROP = ('magazine', 'feeder', 'empty', 'bullet')
for o in list(meshes):
    nm = o.name.lower().strip()
    if nm in ('.22', '22') or any(k in nm for k in DROP):
        print('DROP', o.name)
        bpy.data.objects.remove(o, do_unlink=True)
meshes = [o for o in bpy.data.objects if o.type == 'MESH']
bpy.ops.object.select_all(action='DESELECT')
for o in meshes:
    o.select_set(True)
bpy.context.view_layer.objects.active = meshes[0]
if len(meshes) > 1:
    bpy.ops.object.join()
obj = bpy.context.view_layer.objects.active
obj.name = 'ruger'
obj.data.transform(obj.matrix_world)
obj.matrix_world = Matrix.Identity(4)
print('JOINED verts', len(obj.data.vertices), 'faces', len(obj.data.polygons))

# ---- world bbox in local space
bpy.context.view_layer.update()
mat = obj.matrix_world
pts = [mat @ v.co for v in obj.data.vertices]
mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
dim = mx - mn
print('BBOX dim', tuple(round(d, 4) for d in dim))
# the mesh is axis-aligned: rotate the long axis onto X with an explicit turn
obj.data.transform(Matrix.Rotation(-math.pi/2, 4, 'Z'))
obj.data.update()
pts = [v.co for v in obj.data.vertices]
mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
dim = mx - mn
print('AFTER ROT dim', tuple(round(d, 4) for d in dim))
if dim.y > dim.x:      # still wrong axis: turn the other way
    obj.data.transform(Matrix.Rotation(math.pi, 4, 'Z'))
    pts = [v.co for v in obj.data.vertices]
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    dim = mx - mn
    print('AFTER ROT2 dim', tuple(round(d, 4) for d in dim))
# ---- orientation: grip must sit at +X and hang below the bore
def halves():
    xs = [v.co.x for v in obj.data.vertices]
    mid = (min(xs) + max(xs)) / 2.0
    lo = [v.co for v in obj.data.vertices if v.co.x < mid]
    hi = [v.co for v in obj.data.vertices if v.co.x >= mid]
    span = lambda L: (max(p.z for p in L) - min(p.z for p in L)) if L else 0
    return lo, hi, span(lo), span(hi)
lo, hi, slo, shi = halves()
print('x-half z spans %.4f %.4f' % (slo, shi))
if slo > shi:                      # the tall end is the grip: send it to +X
    obj.data.transform(Matrix.Diagonal((-1, 1, 1, 1)))
    print('flipped X')
lo, hi, slo, shi = halves()
grip = lo if slo > shi else hi
barrel = hi if slo > shi else lo
gz = sum(p.z for p in grip) / max(1, len(grip))
bz = sum(p.z for p in barrel) / max(1, len(barrel))
print('grip mean z %.4f barrel mean z %.4f' % (gz, bz))
if gz > bz:                        # grip is on top: turn it over
    obj.data.transform(Matrix.Diagonal((1, 1, -1, 1)))
    print('flipped Z')

obj.data.update()
bpy.context.view_layer.update()
pts = [v.co for v in obj.data.vertices]
mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
L = 0.2296
s = L / (mx.x - mn.x)
obj.data.transform(Matrix.Diagonal((s, s, s, 1)))
pts = [v.co for v in obj.data.vertices]
mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
obj.data.transform(Matrix.Translation((-mn.x, -(mn.y+mx.y)/2, -(mn.z+mx.z)/2)))
obj.data.transform(Matrix.Diagonal((1.0, 1.0, 1.11, 1.0)))   # match the reference's height/length
obj.data.update()
print('FINAL dim', tuple(round(d, 4) for d in (mx-mn)))

# ---- remap the mesh's own materials onto the approved card materials
src = open('/workspace/frc/cart51/scripts/build_ruger.py').read()
ns = {}
exec(src[:src.index('def main()')], ns)
steel, wood, sight = ns['mat_blued'](), ns['mat_wood'](), ns['mat_sight']()
obj.data.materials.clear()
obj.data.materials.append(steel)
obj.data.materials.append(wood)
obj.data.materials.append(sight)
Lx = 0.2296
for p in obj.data.polygons:
    c = p.center
    # grip panel: the side of the grip below the frame, behind the trigger
    woodf = (c.x > 0.615 * Lx) and (c.z < -0.004)
    p.material_index = 1 if woodf else 0
for p in obj.data.polygons:
    p.use_smooth = True
if subdiv > 0:
    m = obj.modifiers.new('sub', 'SUBSURF')
    m.levels = subdiv
    m.render_levels = subdiv
bpy.ops.wm.save_as_mainfile(filepath=out)
print('MOUNTED', out, 'verts', len(obj.data.vertices), 'faces', len(obj.data.polygons))
