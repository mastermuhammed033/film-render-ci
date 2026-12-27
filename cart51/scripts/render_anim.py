"""Render a frame range of the card move (used by the sharded CI matrix)."""
import json
import os
import sys
import time

import bpy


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


def main():
    scn = bpy.context.scene
    out_dir = arg('--out', 'frames')
    start = int(arg('--start', 1))
    end = int(arg('--end', 6))
    samples = int(arg('--samples', scn.cycles.samples))
    scn.cycles.samples = samples
    scn.render.resolution_x = int(arg('--res-x', 1440))
    scn.render.resolution_y = int(arg('--res-y', 810))
    scn.render.use_border = False
    scn.render.use_crop_to_border = False
    scn.render.use_motion_blur = False
    os.makedirs(out_dir, exist_ok=True)
    t0 = time.time()
    times = []
    tris = 0
    for o in bpy.data.objects:
        if o.type == 'MESH':
            o.data.calc_loop_triangles()
            tris += len(o.data.loop_triangles)
    for f in range(start, end + 1):
        t = time.time()
        scn.frame_set(f)
        scn.render.filepath = os.path.join(out_dir, 'frame_%04d.png' % f)
        bpy.ops.render.render(write_still=True)
        times.append(round(time.time() - t, 1))
    report = {'frames': [start, end], 'seconds_total': round(time.time() - t0, 1),
              'seconds_per_frame': times, 'samples': samples,
              'peak_memory_mb': round(peak_mem_mb(), 1), 'triangles': tris}
    print('ANIM_REPORT ' + json.dumps(report))
    with open(os.path.join(out_dir, 'anim_report_%d_%d.json' % (start, end)), 'w') as fh:
        json.dump(report, fh, indent=2)


if __name__ == '__main__':
    main()
