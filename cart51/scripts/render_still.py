"""Render the card still + a 3x crop of the intersection, with timing."""
import json
import math
import os
import sys
import time

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def arg(name, default=None):
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    if name in argv:
        i = argv.index(name)
        if i + 1 < len(argv):
            return argv[i + 1]
    return default


def peak_mem_mb():
    try:
        with open('/proc/self/status') as fh:
            for line in fh:
                if line.startswith('VmHWM:'):
                    return int(line.split()[1]) / 1024.0
    except OSError:
        pass
    return -1.0


def add_overlay(scn, overlay_path):
    """Alpha-over the typography on top of the graded image, in the compositor."""
    nt = scn.node_tree
    comp = next(n for n in nt.nodes if n.type == 'COMPOSITE')
    mix = next(n for n in nt.nodes if n.type == 'MIX_RGB')
    img = bpy.data.images.load(overlay_path, check_existing=False)
    img.colorspace_settings.name = 'sRGB'
    node = nt.nodes.new('CompositorNodeImage')
    node.image = img
    node.location = (160, -320)
    over = nt.nodes.new('CompositorNodeAlphaOver')
    over.location = (320, 0)
    over.inputs[0].default_value = 1.0
    nt.links.new(mix.outputs[0], over.inputs[1])
    nt.links.new(node.outputs['Image'], over.inputs[2])
    nt.links.new(over.outputs['Image'], comp.inputs['Image'])
    return over


def scale_pixels(scn, cam):
    """Pixels covered by 100 m on the ground at the ring."""
    from bpy_extras.object_utils import world_to_camera_view
    import cart_osm as O
    ring = Vector((O.RING_XY[0], O.RING_XY[1], 0.0))
    a = world_to_camera_view(scn, cam, ring)
    b = world_to_camera_view(scn, cam, ring + Vector((100.0, 0, 0)))
    return abs(b.x - a.x) * scn.render.resolution_x


def main():
    scn = bpy.context.scene
    out_dir = arg('--out', 'renders')
    tag = arg('--tag', 'v1')
    samples = int(arg('--samples', scn.cycles.samples))
    res_x = int(arg('--res-x', 1440))
    res_y = int(arg('--res-y', 810))
    os.makedirs(out_dir, exist_ok=True)
    scn.cycles.samples = samples
    scn.render.resolution_x = res_x
    scn.render.resolution_y = res_y
    scn.render.resolution_percentage = 100
    scn.render.use_border = False
    scn.render.use_crop_to_border = False

    objs = list(bpy.data.objects)
    tri = 0
    for o in objs:
        if o.type == 'MESH':
            o.data.calc_loop_triangles()
            tri += len(o.data.loop_triangles)
    counts = {
        'objects': len(objs),
        'meshes': sum(1 for o in objs if o.type == 'MESH'),
        'lights': sum(1 for o in objs if o.type == 'LIGHT'),
        'triangles': tri,
        'buildings': len(bpy.data.collections['city'].objects) if 'city' in bpy.data.collections else None,
    }
    city = bpy.data.objects.get('city')
    if city is not None:
        counts['city_triangles'] = len(city.data.loop_triangles)

    over_node = None
    overlay_path = arg('--overlay', '')
    print('OVERLAY scale_px=%.1f' % scale_pixels(scn, scn.camera))
    print('OVERLAY_POST_RENDER', overlay_path)

    t0 = time.time()
    scn.render.filepath = os.path.join(out_dir, 'still_%s_%dx%d.png' % (tag, res_x, res_y))
    bpy.ops.render.render(write_still=True)
    main_seconds = time.time() - t0
    if over_node is not None:
        nt = scn.node_tree
        comp = next(n for n in nt.nodes if n.type == 'COMPOSITE')
        mix = next(n for n in nt.nodes if n.type == 'MIX_RGB')
        for link in list(comp.inputs['Image'].links):
            nt.links.remove(link)
        defocus = next((n for n in nt.nodes if n.type == 'DEFOCUS'), None)
        if defocus is not None:
            nt.links.new(mix.outputs[0], defocus.inputs['Image'])
            nt.links.new(defocus.outputs['Image'], comp.inputs['Image'])
        else:
            nt.links.new(mix.outputs[0], comp.inputs['Image'])
    mem = peak_mem_mb()

    # 3x crop of the intersection: same camera, 3x resolution, border window
    rx, ry = 750.0, 412.0
    win_w, win_h = res_x / 3.0, res_y / 3.0
    x0 = max(0.0, rx - win_w / 2.0) / res_x
    x1 = min(float(res_x), rx + win_w / 2.0) / res_x
    y0 = 1.0 - min(float(res_y), ry + win_h / 2.0) / res_y
    y1 = 1.0 - max(0.0, ry - win_h / 2.0) / res_y
    scn.render.resolution_x = res_x * 3
    scn.render.resolution_y = res_y * 3
    scn.render.use_border = True
    scn.render.use_crop_to_border = True
    scn.render.border_min_x, scn.render.border_max_x = x0, x1
    scn.render.border_min_y, scn.render.border_max_y = y0, y1
    t1 = time.time()
    scn.render.filepath = os.path.join(out_dir, 'crop3x_%s.png' % tag)
    bpy.ops.render.render(write_still=True)
    crop_seconds = time.time() - t1

    report = {'render_seconds': round(main_seconds, 1),
              'crop_seconds': round(crop_seconds, 1),
              'samples': samples,
              'denoiser': scn.cycles.denoiser,
              'denoising_input_passes': scn.cycles.denoising_input_passes,
              'resolution': [res_x, res_y],
              'peak_memory_mb': round(mem, 1),
              'counts': counts}
    print('RENDER_REPORT ' + json.dumps(report))
    with open(os.path.join(out_dir, 'render_report_%s.json' % tag), 'w') as fh:
        json.dump(report, fh, indent=2)


if __name__ == '__main__':
    main()
