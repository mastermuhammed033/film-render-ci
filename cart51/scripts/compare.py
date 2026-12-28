"""Compare a tilt-0 render against the reference: boundary table + overlay sheet."""
import sys
import numpy as np
from PIL import Image, ImageDraw

RENDER = sys.argv[1]
SHEET = sys.argv[2] if len(sys.argv) > 2 else '/downloads/cart51/ruger_ruler_cmp.png'

rl = np.array(Image.open('/downloads/ruger_ref/ref_mk1.jpg').convert('L')).astype(int)
rm = rl < 110
yy, xx = np.mgrid[0:369, 0:595]
rm[(yy > 235) & (xx < 380)] = False
rm[yy < 16] = False
ys, xs = np.where(rm)
RBOX = (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max()))

rgba = np.array(Image.open(RENDER).convert('RGBA'))
al = rgba[..., 3] > 128
ys, xs = np.where(al)
MBOX = (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max()))
W, H = RBOX[2]-RBOX[0]+1, RBOX[3]-RBOX[1]+1

# rigid alignment: scale by length only, then pin the muzzle and the barrel's
# top edge. No vertical stretch, so a tall sight cannot skew the whole overlay.
sc = W / float(MBOX[2]-MBOX[0]+1)
def topedge(m, x0, x1):
    t = [np.where(m[:, x])[0] for x in range(x0, x1)]
    return float(np.median([c.min() for c in t if len(c)]))
mb = np.zeros_like(al)
for x in range(100, 260):
    c = np.where(al[:, x])[0]
    if len(c): mb[c.min(), x] = True
btop = topedge(mb, 120, 240) * sc
ref_bar_top = float(np.median([np.where(rm[:, x])[0].min() for x in range(120, 240)]))
ox = int(round(RBOX[0] - MBOX[0]*sc))
oy = int(round(ref_bar_top - btop))
plate = Image.new('RGB', rgba.shape[:2], (128, 128, 128))
plate.paste(Image.fromarray(rgba[..., :3]), (0, 0), Image.fromarray(rgba[..., 3]))
gimg = plate.crop((MBOX[0], MBOX[1], MBOX[2]+1, MBOX[3]+1))
gw = int(round(gimg.width*sc)); gh = int(round(gimg.height*sc))
gimg = gimg.resize((gw, gh), Image.LANCZOS)
gmsk = Image.fromarray((al*255).astype(np.uint8)).crop(
    (MBOX[0], MBOX[1], MBOX[2]+1, MBOX[3]+1)).resize((gw, gh), Image.LANCZOS)
px = int(round(RBOX[0])); py = int(round(oy + MBOX[1]*sc))
canvas = Image.new('RGB', (595, 369), (128, 128, 128))
import numpy as _np
_g = _np.array(gimg).astype(float)
_g = _np.clip(255*(_g/255.0)**0.55*1.25, 0, 255).astype(_np.uint8)
gimg = Image.fromarray(_g)
canvas.paste(gimg, (px, py), gmsk)
bm = np.zeros((369, 595), bool)
tmp = np.zeros((369, 595), bool)
x0, y0 = max(0, px), max(0, py)
x1, y1 = min(595, px+gw), min(369, py+gh)
tmp[y0:y1, x0:x1] = np.array(gmsk)[y0-py:y1-py, x0-px:x1-px] > 128
bm = tmp
print('paste at', px, py, 'size', gw, gh)
print('align scale %.4f  offset (%d,%d)  barrel-top ref %.1f build %.1f' % (sc, ox, oy, ref_bar_top, btop))

inter = (rm & bm).sum(); uni = (rm | bm).sum()
print('RBOX', RBOX, 'MBOX', MBOX,
      'aspect ref %.3f build %.3f' % (W/H, (MBOX[2]-MBOX[0]+1)/(MBOX[3]-MBOX[1]+1)))
print('IoU %.4f  ref-only %.2f%%  build-only %.2f%%'
      % (inter/uni, 100*(rm & ~bm).sum()/uni, 100*(bm & ~rm).sum()/uni))

def prof(m, xs_):
    out = {}
    for x in xs_:
        c = np.where(m[:, x])[0]
        out[x] = (int(c.min()), int(c.max())) if len(c) else None
    return out
pr, pb = prof(rm, range(8, 588)), prof(bm, range(8, 588))
print('\n  x | ref top bot | build top bot | dtop dbot')
worst = []
for x in range(10, 588, 20):
    a, c = pr.get(x), pb.get(x)
    if a and c:
        print('%3d | %4d %4d | %4d %4d | %+4d %+4d' % (x, a[0], a[1], c[0], c[1], c[0]-a[0], c[1]-a[1]))
        worst.append((abs(c[0]-a[0])+abs(c[1]-a[1]), x))
    else:
        print('%3d | %s | %s' % (x, a, c))
print('worst columns', sorted(worst)[-6:])

ov = np.zeros((369, 595, 3), np.uint8)
ov[..., 0] = np.where(rm, 235, 0); ov[..., 1] = np.where(bm, 205, 0); ov[..., 2] = np.where(bm, 235, 0)
def grid(img, title):
    d = ImageDraw.Draw(img)
    for x in range(0, 595, 50):
        d.line([(x, 0), (x, 368)], fill=(255, 220, 0) if x % 100 == 0 else (160, 140, 0))
        d.text((x+2, 2), str(x), fill=(255, 235, 80))
    for y in range(0, 369, 50):
        d.line([(0, y), (594, y)], fill=(255, 220, 0) if y % 100 == 0 else (160, 140, 0))
        d.text((2, y+1), str(y), fill=(255, 235, 80))
    d.text((500, 352), title, fill=(255, 255, 255))
    return img
A = grid(Image.open('/downloads/ruger_ref/ref_mk1.jpg').convert('RGB'), 'REF')
B = grid(canvas, 'BUILD')
C = grid(Image.fromarray(ov), 'OVERLAY')
sheet = Image.new('RGB', (595*3+24, 369+34), (12, 12, 14))
for i, im in enumerate((A, B, C)):
    sheet.paste(im, (i*(595+12), 34))
d = ImageDraw.Draw(sheet)
d.text((6, 6), 'IoU %.4f    red = reference only    green = build only    yellow = both' % (inter/uni), fill=(255, 255, 255))
d.text((6, 19), 'grid = reference pixels (50 px).  build bbox scaled onto the reference bbox', fill=(150, 150, 150))
sheet.save(SHEET)
print('sheet ->', SHEET)
