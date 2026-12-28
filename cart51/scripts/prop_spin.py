"""Render a prop on a transparent background with a single key light.

Profile, orthographic, one sun. Every number is a CLI flag so the card can be
re-staged without editing the script.
"""
import json
import math
import os
import sys

import bpy
from mathutils import Matrix, Vector


def arg(name, default=None):
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    if name in argv:
        i = argv.index(name)
        if i + 1 < len(argv):
            return argv[i + 1]
    return default


def clear():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def import_model(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in ('.glb', '.gltf'):
        bpy.ops.import_scene.gltf(filepath=path)
    elif ext == '.fbx':
        bpy.ops.import_scene.fbx(filepath=path)
    elif ext == '.obj':
        bpy.ops.wm.obj_import(filepath=path)
    elif ext == '.blend':
        bpy.ops.wm.open_mainfile(filepath=path)
    else:
        raise SystemExit('unsupported model: %s' % ext)
    return [o for o in bpy.context.scene.objects if o.type == 'MESH']


def world_bbox(objs):
    lo = Vector((1e9, 1e9, 1e9))
    hi = Vector((-1e9, -1e9, -1e9))
    for o in objs:
        for c in o.bound_box:
            w = o.matrix_world @ Vector(c)
            lo = Vector((min(lo[i], w[i]) for i in range(3)))
            hi = Vector((max(hi[i], w[i]) for i in range(3)))
    return lo, hi


def main():
    model = arg('--model')
    out = arg('--out', '/tmp/prop.png')
    res_x = int(arg('--res-x', 1440))
    res_y = int(arg('--res-y', 810))
    samples = int(arg('--samples', 256))
    rot = [float(v) for v in arg('--rot', '0,0,0').split(',')]
    target_w = float(arg('--target-w', 0.344))   # silhouette width / frame width
    center = [float(v) for v in arg('--center', '0.286,0.545').split(',')]
    tilt = float(arg('--tilt', 31.2))            # degrees, muzzle up-left
    light_dir = [float(v) for v in arg('--light-dir', '-0.55,0.72,0.42').split(',')]
    light_col = arg('--light-color', 'FFE3C2')
    light_power = float(arg('--light-power', 1.6))
    exposure = float(arg('--exposure', 0.0))
    view = arg('--view-transform', 'AgX')

    clear()
    objs = import_model(model)
    scn = bpy.context.scene
    for o in objs:
        o.rotation_euler = [math.radians(v) for v in rot]
    bpy.context.view_layer.update()
    lo, hi = world_bbox(objs)
    size = hi - lo
    mid = (lo + hi) * 0.5
    # bake the centring into the mesh so the tilt rotates about the bbox centre
    for o in objs:
        o.data.transform(Matrix.Translation(-mid))
        o.location = (0.0, 0.0, 0.0)
    bpy.context.view_layer.update()
    lo, hi = world_bbox(objs)
    size = hi - lo

    # orthographic camera looking down -Y; the model's X axis is the long axis
    cam_data = bpy.data.cameras.new('cam')
    cam_data.type = 'ORTHO'
    frame_w = max(size.x, 1e-4) / max(target_w, 1e-4)
    cam_data.ortho_scale = frame_w
    cam = bpy.data.objects.new('cam', cam_data)
    bpy.context.collection.objects.link(cam)
    # place the prop at the requested spot in frame
    cam.location = (0.0, -max(size.length * 3, 1.0), 0.0)
    cam.rotation_euler = (math.radians(90), 0.0, 0.0)
    scn.camera = cam
    # shift so the silhouette centroid lands where the card wants it
    cam_data.shift_x = -(center[0] - 0.5)
    cam_data.shift_y = (center[1] - 0.5)

    # tilt in screen space
    for o in objs:
        o.rotation_euler = (o.rotation_euler[0],
                            o.rotation_euler[1] + math.radians(tilt),
                            o.rotation_euler[2])
    bpy.context.view_layer.update()

    sun_data = bpy.data.lights.new('key', type='SUN')
    sun_data.energy = light_power
    srgb = [int(light_col[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    lin = [(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4) for c in srgb]
    sun_data.color = lin
    sun_data.angle = math.radians(6.0)
    sun = bpy.data.objects.new('key', sun_data)
    bpy.context.collection.objects.link(sun)
    d = Vector(light_dir).normalized()
    sun.rotation_euler = (-d).to_track_quat('-Z', 'Y').to_euler()

    def add_sun(name, direction, colour, power, angle_deg):
        sd = bpy.data.lights.new(name, type='SUN')
        sd.energy = power
        c = [int(colour[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
        sd.color = [(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4) for v in c]
        sd.angle = math.radians(angle_deg)
        o = bpy.data.objects.new(name, sd)
        bpy.context.collection.objects.link(o)
        v = Vector(direction).normalized()
        o.rotation_euler = (-v).to_track_quat('-Z', 'Y').to_euler()
        return o

    fill_dir = arg('--fill-dir')
    if fill_dir:
        add_sun('fill', [float(v) for v in fill_dir.split(',')],
                arg('--fill-color', '5A6B7A'), float(arg('--fill-power', '0.6')), 20.0)
    rim_dir = arg('--rim-dir')
    if rim_dir:
        add_sun('rim', [float(v) for v in rim_dir.split(',')],
                arg('--rim-color', '8FA8BD'), float(arg('--rim-power', '1.5')), 12.0)

    scn.world = bpy.data.worlds.new('w')
    scn.world.use_nodes = True
    bg = scn.world.node_tree.nodes['Background']
    bg.inputs['Color'].default_value = (0, 0, 0, 1)
    bg.inputs['Strength'].default_value = 0.0

    eng = arg('--engine', 'CYCLES')
    scn.render.engine = eng
    if eng == 'CYCLES':
        scn.cycles.device = 'CPU'
    if eng == 'CYCLES':
        scn.cycles.samples = samples
        scn.cycles.use_denoising = bool(int(arg('--denoise', '1')))
    else:
        scn.eevee.taa_render_samples = max(samples, 16)
    bg_hex = arg('--bg')
    ambient = float(arg('--ambient', 0.0))
    bg = scn.world.node_tree.nodes['Background']
    bg.inputs['Color'].default_value = (1.0, 1.0, 1.0, 1.0)
    bg.inputs['Strength'].default_value = ambient          # the only fill allowed
    if bg_hex:
        # the backdrop is seen by camera rays only: it must NOT light the prop,
        # otherwise a flat world colour acts as a huge dome light and kills the
        # key's gradient and every specular edge.
        scn.render.film_transparent = False
        nt = scn.world.node_tree
        wout = nt.nodes['World Output']
        lp = nt.nodes.new('ShaderNodeLightPath')
        mix = nt.nodes.new('ShaderNodeMixShader')
        cam_bg = nt.nodes.new('ShaderNodeBackground')
        cam_bg.inputs['Color'].default_value = (
            int(bg_hex[0:2], 16) / 255.0, int(bg_hex[2:4], 16) / 255.0,
            int(bg_hex[4:6], 16) / 255.0, 1.0)
        cam_bg.inputs['Strength'].default_value = 1.0
        nt.links.new(lp.outputs['Is Camera Ray'], mix.inputs['Fac'])
        nt.links.new(bg.outputs['Background'], mix.inputs[1])
        nt.links.new(cam_bg.outputs['Background'], mix.inputs[2])
        nt.links.new(mix.outputs['Shader'], wout.inputs['Surface'])
    else:
        scn.render.film_transparent = True
    scn.render.resolution_x = res_x
    scn.render.resolution_y = res_y
    scn.render.resolution_percentage = 100
    scn.render.image_settings.file_format = 'PNG'
    scn.render.image_settings.compression = int(arg('--compression', '15'))
    scn.render.image_settings.color_mode = 'RGBA'
    scn.view_settings.view_transform = view
    scn.view_settings.exposure = exposure
    start = int(arg('--start', 0))
    end = int(arg('--end', 1))
    total = int(arg('--total', 396))
    spin = float(arg('--spin', 360.0))
    outdir = arg('--outdir', '/tmp/frames')
    os.makedirs(outdir, exist_ok=True)
    import time as _t
    t0 = _t.time()

    def bbox_centre():
        deps = bpy.context.evaluated_depsgraph_get()
        lo = Vector((1e9, 1e9, 1e9)); hi = Vector((-1e9, -1e9, -1e9))
        for o in objs:
            ev = o.evaluated_get(deps)
            me = ev.to_mesh()
            for v in me.vertices:
                w = ev.matrix_world @ v.co
                lo = Vector((min(lo[k], w[k]) for k in range(3)))
                hi = Vector((max(hi[k], w[k]) for k in range(3)))
            ev.to_mesh_clear()
        return (lo + hi) * 0.5

    # hold the body in one place: every frame puts its bbox centre on the same
    # screen point it occupies in the approved still (frame 0)
    for o in objs:
        o.rotation_euler = (o.rotation_euler[0], o.rotation_euler[1], 0.0)
    bpy.context.view_layer.update()
    base = bbox_centre()
    print('BASE_CENTRE', tuple(round(v, 4) for v in base))
    for o in objs:
        o.location = (0.0, 0.0, 0.0)
    swing = float(arg('--swing', '0'))
    for i in range(start, end):
        # a swing is a full sine cycle: 0 -> +A -> 0 -> -A -> 0, so the loop closes
        ang = (swing * math.sin(2 * math.pi * i / total)) if swing else (spin * i / total)
        a = math.radians(ang)
        for o in objs:
            o.rotation_euler = (o.rotation_euler[0],
                                o.rotation_euler[1],
                                a)
            o.location = (0.0, 0.0, 0.0)
        bpy.context.view_layer.update()
        c = bbox_centre()
        for o in objs:
            o.location = base - c
        bpy.context.view_layer.update()
        scn.render.filepath = os.path.join(outdir, 'f%04d.png' % i)
        bpy.ops.render.render(write_still=True)
        if i == start:
            print('FRAME_TIME %.2f s' % (_t.time() - t0))
    print('RENDERED %d..%d in %.1f s' % (start, end, _t.time() - t0))

    tris = 0
    for o in objs:
        o.data.calc_loop_triangles()
        tris += len(o.data.loop_triangles)
    print('PROP_REPORT ' + json.dumps({
        'model': os.path.basename(model), 'objects': len(objs), 'triangles': tris,
        'bbox_m': [round(v, 4) for v in size], 'frame_w_m': round(frame_w, 4),
        'ortho_scale': round(cam_data.ortho_scale, 4), 'samples': samples,
        'light_dir': light_dir, 'light_color': light_col, 'light_power': light_power,
        'tilt_deg': tilt, 'ambient': ambient, 'out': out}))


main()
