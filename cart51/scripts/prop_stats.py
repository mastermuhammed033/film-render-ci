"""Measure a prop plate against the card spec."""
import json
import sys

import numpy as np
from PIL import Image


def stats(path):
    im = Image.open(path)
    rgba = im.convert('RGBA')
    a = np.asarray(rgba).astype(np.float32)
    H, W = a.shape[:2]
    alpha = a[..., 3] / 255.0
    mask = alpha > 0.5
    if mask.all():                      # opaque render: mask off the flat background
        flat = np.asarray(rgba.convert('RGB'))[0, 0].astype(np.int16)
        diff = np.abs(np.asarray(rgba.convert('RGB')).astype(np.int16) - flat).max(axis=2)
        mask = diff > 20
    n = int(mask.sum())
    lum = (0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2])
    body = lum[mask]
    out = {
        'file': path, 'size': [W, H],
        'coverage_pct': round(100.0 * n / (W * H), 2),
        'mean_lum': round(float(body.mean()), 1) if n else 0.0,
        'clipped_pct': round(100.0 * float(((a[..., 0] >= 250) | (a[..., 1] >= 250) | (a[..., 2] >= 250))[mask].mean()), 2) if n else 0.0,
        'crushed_pct': round(100.0 * float((body < 8.0).mean()), 2) if n else 0.0,
    }
    if n:
        ys, xs = np.where(mask)
        # trim stray speckle so the bbox/axis describe the body, not noise
        lo_x, hi_x = np.percentile(xs, [0.05, 99.95])
        lo_y, hi_y = np.percentile(ys, [0.05, 99.95])
        keep = (xs >= lo_x) & (xs <= hi_x) & (ys >= lo_y) & (ys <= hi_y)
        ys, xs = ys[keep], xs[keep]
        out['bbox'] = [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]
        out['centroid_frac'] = [round(float(xs.mean()) / W, 3), round(float(ys.mean()) / H, 3)]
        x = xs - xs.mean()
        y = ys - ys.mean()
        w, v = np.linalg.eigh(np.cov(np.vstack([x, y])))
        major = v[:, int(np.argmax(w))]
        import math
        out['axis_deg'] = round(math.degrees(math.atan2(major[1], major[0])), 1)
    # dominant colours over the body
    if n:
        px = np.asarray(rgba.convert('RGB'))[mask]
        q = (px // 16) * 16
        uniq, counts = np.unique(q.reshape(-1, 3), axis=0, return_counts=True)
        order = np.argsort(-counts)
        keep = []
        for i in order:
            keep.append((int(counts[i]), [int(c) for c in uniq[i]]))
            if len(keep) >= 5:
                break
        out['top5_colors'] = keep
        out['top5_share_pct'] = round(100.0 * sum(k[0] for k in keep) / n, 1)
    return out


if __name__ == '__main__':
    for p in sys.argv[1:]:
        print('PROP_STATS ' + json.dumps(stats(p)))
