"""Composite rendered spin frames onto the card: shadow + #05070A + grade."""
import os, sys
from PIL import Image, ImageChops, ImageFilter, ImageDraw
import numpy as np

PLATE = '--plate' in sys.argv
RAW = '/workspace/frc/cart51/anim/raw'
OUT = '/workspace/frc/cart51/anim/card'
BG = (5, 7, 10)
_a = [v for v in sys.argv[1:] if not v.startswith('--')]
start, end = int(_a[0]), int(_a[1])
os.makedirs(OUT, exist_ok=True)

def vignette(size, strength=0.1):
    w, h = size
    v = Image.new('L', (w, h), 0)
    d = ImageDraw.Draw(v)
    cx, cy = w / 2, h / 2
    maxr = (cx**2 + cy**2) ** 0.5
    steps = 64
    for i in range(steps, 0, -1):
        r = maxr * i / steps
        val = int(255 * strength * (i / steps) ** 2)
        d.ellipse([cx-r, cy-r, cx+r, cy+r], fill=255-val)
    return v

VIG = None
for i in range(start, end):
    p = os.path.join(RAW, 'f%04d.png' % i)
    if not os.path.exists(p):
        print('MISSING', p); continue
    im = Image.open(p).convert('RGBA')
    if VIG is None:
        VIG = vignette(im.size)
    a = im.split()[3]
    sh = a.filter(ImageFilter.GaussianBlur(24))
    card = Image.new('RGB', im.size, BG)
    dark = Image.new('RGB', im.size, (0, 0, 0))
    card = Image.composite(dark, card, sh.point(lambda v: int(v * 0.35)))
    card.paste(im.convert('RGB'), (0, 0), a)
    if PLATE:
        out = card                      # flat #05070a, no grade, no vignette
    else:
        arr = np.array(card).astype(np.float32)
        g = arr.mean(axis=2, keepdims=True)
        arr = g + (arr - g) * 0.8
        arr = arr * (1 - 4/255.0) + 4
        arr[..., 0] += 4
        arr = np.clip(arr, 0, 255)
        out = Image.fromarray(arr.astype(np.uint8))
        out = Image.composite(out, Image.new('RGB', im.size, (0, 0, 0)), VIG)
    out.save(os.path.join(OUT, 'f%04d.png' % i), compress_level=1)
print('CARD %d..%d' % (start, end))
