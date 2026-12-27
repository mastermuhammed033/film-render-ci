"""Render a range (or a list) of frames of the outro book scene.

Used by the CI matrix, one shard per runner, and locally for look checks.
"""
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
    samples = int(arg('--samples', scn.cycles.samples))
    res_x = int(arg('--res-x', 1440))
    res_y = int(arg('--res-y', 810))
    frames = arg('--frames')
    if frames:
        todo = [int(x) for x in frames.split(',') if x.strip()]
    else:
        start = int(arg('--start', 1))
        end = int(arg('--end', 149))
        todo = list(range(start, end + 1))

    scn.cycles.samples = samples
    scn.render.resolution_x = res_x
    scn.render.resolution_y = res_y
    scn.render.use_border = False
    scn.render.use_crop_to_border = False
    scn.render.image_settings.file_format = 'PNG'
    scn.render.image_settings.color_depth = '16' if arg('--depth', '16') == '16' else '8'
    os.makedirs(out_dir, exist_ok=True)

    t0 = time.time()
    times = []
    for f in todo:
        t = time.time()
        scn.frame_set(f)
        scn.render.filepath = os.path.join(out_dir, 'frame_%04d.png' % f)
        bpy.ops.render.render(write_still=True)
        times.append(round(time.time() - t, 1))
    report = {'frames': todo, 'seconds_total': round(time.time() - t0, 1),
              'seconds_per_frame': times, 'samples': samples,
              'resolution': [res_x, res_y], 'peak_memory_mb': round(peak_mem_mb(), 1)}
    print('ANIM_REPORT ' + json.dumps(report))
    with open(os.path.join(out_dir, 'anim_report.json'), 'w') as fh:
        json.dump(report, fh, indent=2)


if __name__ == '__main__':
    main()
