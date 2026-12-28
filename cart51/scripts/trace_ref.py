"""Trace the reference photo's silhouette into clean polygons (photo px)."""
import json, sys
from collections import deque
import numpy as np
from PIL import Image

REF = '/downloads/ruger_ref/ref_mk1.jpg'
OUT = '/workspace/frc/cart51/ref_outline.json'

a = np.array(Image.open(REF).convert('L')).astype(int)
H, W = a.shape
m = a < 110
yy, xx = np.mgrid[0:H, 0:W]
m[(yy > 235) & (xx < 380)] = False
m[yy < 16] = False

def comps(mask, conn=8):
    lab = np.zeros(mask.shape, np.int32); n = 0; out = []
    nb = [(-1,-1),(-1,0),(-1,1),(0,-1),(0,1),(1,-1),(1,0),(1,1)]
    for y0, x0 in zip(*np.where(mask)):
        if lab[y0, x0]: continue
        n += 1; q = deque([(y0, x0)]); lab[y0, x0] = n; pts = []
        while q:
            y, x = q.popleft(); pts.append((y, x))
            for dy, dx in nb:
                ny, nx = y+dy, x+dx
                if 0 <= ny < H and 0 <= nx < W and mask[ny, nx] and not lab[ny, nx]:
                    lab[ny, nx] = n; q.append((ny, nx))
        out.append((len(pts), pts))
    return out, lab

fg, _ = comps(m)
fg.sort(key=lambda t: -t[0])
body = np.zeros((H, W), bool)
for y, x in fg[0][1]: body[y, x] = True
print('body px', body.sum(), 'components', len(fg), 'sizes', [s for s, _ in fg[:4]])

# interior holes = background comps not touching the border
bgc, _ = comps(~body)
holes = []
for s, pts in bgc:
    ys = [p[0] for p in pts]; xs = [p[1] for p in pts]
    if min(ys) == 0 or min(xs) == 0 or max(ys) == H-1 or max(xs) == W-1: continue
    holes.append((s, pts, (min(xs), min(ys), max(xs), max(ys))))
holes.sort(key=lambda t: -t[0])
print('holes', [(s, bb) for s, _, bb in holes[:6]])
# a bright specular highlight is a 'hole' too: keep only the trigger opening
cut = [h for h in holes if h[0] > 250 and 335 <= h[2][0] and h[2][2] <= 405
       and 95 <= h[2][1] and h[2][3] <= 170]
for s_, pts, bb in holes:
    if any(bb == c[2] for c in cut): continue
    for y, x in pts: body[y, x] = True   # fill highlights back into the body

def moore(mask, start):
    nb = [(-1,0),(-1,1),(0,1),(1,1),(1,0),(1,-1),(0,-1),(-1,-1)]
    def on(y, x): return 0 <= y < mask.shape[0] and 0 <= x < mask.shape[1] and mask[y, x]
    sy, sx = start
    contour = [(sy, sx)]
    # first neighbour clockwise from west
    prev = 6
    cur = (sy, sx)
    for _ in range(200000):
        found = False
        for k in range(8):
            d = (prev + 1 + k) % 8
            ny, nx = cur[0]+nb[d][0], cur[1]+nb[d][1]
            if on(ny, nx):
                prev = (d + 4 + 1) % 8
                cur = (ny, nx); contour.append(cur); found = True; break
        if not found: break
        if cur == (sy, sx) and len(contour) > 4: break
    return contour

def dp(pts, eps):
    if len(pts) <= 2: return list(pts)
    p0 = np.array(pts[0], float); p1 = np.array(pts[-1], float)
    d = p1 - p0; L = float(np.hypot(d[0], d[1]))
    dist = []
    for p in pts:
        q = np.array(p, float) - p0
        dist.append(float(np.hypot(q[0], q[1])) if L == 0
                    else abs(d[0]*q[1] - d[1]*q[0])/L)
    i = int(np.argmax(dist))
    if dist[i] > eps:
        return dp(pts[:i+1], eps)[:-1] + dp(pts[i:], eps)
    return [pts[0], pts[-1]]

def simplify(closed, eps):
    # rotate to the extreme-left point, then split for DP
    k = int(np.argmin([p[1] for p in closed]))
    r = closed[k:] + closed[:k]
    half = len(r)//2
    a1 = dp(r[:half+1], eps); a2 = dp(r[half:]+[r[0]], eps)
    return a1[:-1] + a2[:-1]

ys, xs = np.where(body)
start = (int(ys[np.argmin(xs)]), int(xs.min()))
outer = moore(body, start)
simp = simplify(outer, 1.6)
print('outer raw', len(outer), 'simplified', len(simp))

polys = [[[int(p[1]), int(p[0])] for p in simp]]
for s, pts, bb in cut:
    hm = np.zeros((H, W), bool)
    for y, x in pts: hm[y, x] = True
    ys2, xs2 = np.where(hm)
    st = (int(ys2[np.argmin(xs2)]), int(xs2.min()))
    c = moore(hm, st); sp = simplify(c, 1.6)
    print('hole raw', len(c), 'simp', len(sp), 'bbox', bb)
    polys.append([[int(p[1]), int(p[0])] for p in sp])

json.dump({'ref': REF, 'outer': polys[0], 'holes': polys[1:]}, open(OUT, 'w'))
print('wrote', OUT, [len(p) for p in polys])
