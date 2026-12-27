"""Composite the credit block and the closing question onto the rendered frames.

Only what the licences require, in their own wording, plus the question the
video ends on. No panels, no boxes: the text sits straight on the image with a
soft shadow.
"""
import argparse
import os
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FONTS = os.path.join(ROOT, 'fonts')

LINES = [
    'Maxwikdahl · Moonlightlll · MooseMannequin — CC BY 4.0',
    'creativecommons.org/licenses/by/4.0',
    '«Cryptic Sorrow» — Kevin MacLeod (incompetech.com) — CC BY 4.0',
]
CTA = 'تحبوا الفيديو الجاي عن إيه؟'

# frame each line starts to come up, and how long the fade takes
LINE_IN = [104, 113, 122]
CTA_IN = 131
FADE = 8


def font(size, arabic=False):
    name = 'Amiri-Regular.ttf' if arabic else 'Amiri-Bold.ttf'
    return ImageFont.truetype(os.path.join(FONTS, name), size)


def eased(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def draw_text_layer(w, h, frame):
    """One RGBA layer for this frame: shadow plus text, nothing else."""
    layer = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)

    size = max(15, int(h * 0.0265))
    f = font(size)
    gap = int(size * 1.62)
    y0 = int(h * 0.745)

    for i, line in enumerate(LINES):
        a = eased((frame - LINE_IN[i]) / FADE)
        if a <= 0:
            continue
        box = d.textbbox((0, 0), line, font=f)
        tw = box[2] - box[0]
        x = (w - tw) // 2
        y = y0 + i * gap
        d.text((x + 1, y + 2), line, font=f, fill=(0, 0, 0, int(150 * a)))
        d.text((x, y), line, font=f, fill=(255, 248, 238, int(175 * a)))

    a = eased((frame - CTA_IN) / (FADE + 4))
    if a > 0:
        cf = font(int(h * 0.045), arabic=True)
        box = d.textbbox((0, 0), CTA, font=cf, direction='rtl', language='ar')
        tw = box[2] - box[0]
        x = (w - tw) // 2 - box[0]
        y = int(h * 0.905)
        d.text((x + 2, y + 3), CTA, font=cf, fill=(0, 0, 0, int(165 * a)),
               direction='rtl', language='ar')
        d.text((x, y), CTA, font=cf, fill=(255, 246, 234, int(225 * a)),
               direction='rtl', language='ar')

    return layer.filter(ImageFilter.GaussianBlur(0.4))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--frames', required=True, help='directory of rendered frames')
    ap.add_argument('--start', type=int, default=1)
    ap.add_argument('--end', type=int, default=149)
    ap.add_argument('--out', default=None, help='output directory (default: in place)')
    a = ap.parse_args()
    out_dir = a.out or a.frames
    os.makedirs(out_dir, exist_ok=True)
    done = 0
    for n in range(a.start, a.end + 1):
        p = os.path.join(a.frames, 'frame_%04d.png' % n)
        if not os.path.exists(p):
            continue
        base = Image.open(p).convert('RGBA')
        layer = draw_text_layer(base.width, base.height, n)
        Image.alpha_composite(base, layer).convert('RGB').save(
            os.path.join(out_dir, 'frame_%04d.png' % n))
        done += 1
    print('CREDITS_OK %d frames' % done)


if __name__ == '__main__':
    main()
