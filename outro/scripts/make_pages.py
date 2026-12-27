"""Build the book's paper textures: the printed pages and the blood title mask.

Everything here is drawn once and committed as PNG, so the Blender build stays
deterministic and the CI job only has to run Blender.

  page_left_color.png / page_left_bump.png    left page (case notes)
  page_right_color.png / page_right_bump.png  right page (composite drawing)
  title_color.png / title_alpha.png           the blood title, for the cover
"""
import argparse
import os
import random

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageChops
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FONTS = os.path.join(ROOT, 'fonts')
DATA = os.path.join(ROOT, 'data')

PW, PH = 2048, 3072


def font(name, size):
    p = os.path.join(FONTS, name)
    if not os.path.exists(p):
        p = '/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf'
    return ImageFont.truetype(p, size)


def fbm(w, h, octaves=6, seed=1, base=4):
    """Smooth fractal noise in 0..1, built by stacking upscaled white noise."""
    rng = np.random.default_rng(seed)
    acc = np.zeros((h, w), dtype=np.float32)
    amp = 1.0
    total = 0.0
    for o in range(octaves):
        s = base * (2 ** o)
        small = rng.random((max(2, s * h // w), s)).astype(np.float32)
        layer = np.array(Image.fromarray((small * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC),
                         dtype=np.float32) / 255.0
        acc += layer * amp
        total += amp
        amp *= 0.55
    acc /= total
    return acc


def paper(w, h, seed=7, tone=(224, 212, 185)):
    """Aged ivory paper: mottling, fibres, foxing and darkened edges."""
    mottle = fbm(w, h, octaves=6, seed=seed, base=3)
    fibre = fbm(w, h, octaves=3, seed=seed + 1, base=90)
    grain = np.random.default_rng(seed + 2).normal(0, 0.016, (h, w)).astype(np.float32)

    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (xx / w - 0.5) * 2
    ny = (yy / h - 0.5) * 2
    edge = np.clip((np.abs(nx) ** 3 + np.abs(ny) ** 3) * 0.5, 0, 1)

    base = np.array(tone, dtype=np.float32) / 255.0
    shade = 0.93 + 0.10 * mottle + 0.05 * fibre + grain
    shade *= (1.0 - 0.16 * edge)
    img = np.clip(base[None, None, :] * shade[:, :, None], 0, 1)

    # foxing: a few dozen rusty spots, soft-edged
    fox = np.zeros((h, w), dtype=np.float32)
    rng = random.Random(seed)
    for _ in range(70):
        cx, cy = rng.uniform(0, w), rng.uniform(0, h)
        r = rng.uniform(6, 34)
        x0, x1 = int(max(0, cx - 3 * r)), int(min(w, cx + 3 * r))
        y0, y1 = int(max(0, cy - 3 * r)), int(min(h, cy + 3 * r))
        if x0 >= x1 or y0 >= y1:
            continue
        sy, sx = np.mgrid[y0:y1, x0:x1]
        d = np.sqrt((sx - cx) ** 2 + (sy - cy) ** 2) / r
        fox[y0:y1, x0:x1] += np.exp(-d * d * 1.8) * rng.uniform(0.25, 0.8)
    fox = np.clip(fox, 0, 1)[:, :, None]
    tint = np.array([0.62, 0.44, 0.24], dtype=np.float32)[None, None, :]
    img = img * (1 - 0.22 * fox) + tint * (0.22 * fox)
    return np.clip(img, 0, 1)


def gutter_shade(img, side, width=0.055, floor=0.62):
    """Darken the page towards the fold, the way a real gutter sits in shadow."""
    arr = np.array(img, dtype=np.float32) / 255.0
    h, w = arr.shape[:2]
    x = np.linspace(0, 1, w, dtype=np.float32)
    if side == 'left':          # the fold is on the left edge of the texture
        t = np.clip(1.0 - x / width, 0, 1)
    else:
        t = np.clip(1.0 - (1.0 - x) / width, 0, 1)
    f = (floor + (1 - floor) * (1 - t) ** 1.6)[None, :, None]
    return to_img(np.clip(arr * f, 0, 1))


def to_img(arr):
    return Image.fromarray((np.clip(arr, 0, 1) * 255).astype(np.uint8))


def ink_text(draw, xy, text, fnt, fill=(38, 32, 26), spacing=0):
    draw.text(xy, text, font=fnt, fill=fill, spacing=spacing)


def typewriter_block(draw, x, y, width, lines, fnt, fill=(34, 29, 23), lh=None, seed=3):
    """Typewritten lines with per-line jitter and slightly uneven baselines."""
    rng = random.Random(seed)
    lh = lh or int(fnt.size * 1.55)
    for i, line in enumerate(lines):
        dy = y + i * lh + rng.randint(-2, 2)
        dx = x + rng.randint(-1, 1)
        draw.text((dx, dy), line, font=fnt, fill=fill)


def build_left_page():
    paper_arr = paper(PW, PH, seed=11, tone=(222, 210, 184))
    img = to_img(paper_arr).convert('RGB')
    d = ImageDraw.Draw(img)
    mono = font('DejaVuSansMono.ttf', 44)
    mono_s = font('DejaVuSansMono.ttf', 36)
    serif = font('Amiri-Regular.ttf', 54)

    m = 190
    typewriter_block(d, m, 210, PW - 2 * m, [
        'SAN FRANCISCO POLICE DEPARTMENT',
        'INVESTIGATION BUREAU',
    ], font('DejaVuSansMono.ttf', 46), fill=(52, 44, 36))
    d.line([m, 340, PW - m, 340], fill=(70, 60, 50), width=3)

    typewriter_block(d, m, 400, PW - 2 * m, [
        'EXHIBIT  COMPOSITE DRAWING',
        'WITNESS DESCRIPTION, PREPARED BY',
        'THE DEPARTMENT ARTIST',
    ], mono, fill=(30, 25, 20))

    body = [
        'The subject is described as a white male,',
        'approximately thirty five years of age, with',
        'a heavy build and short dark hair. He wore',
        'horn rimmed glasses and spoke in a low,',
        'level voice. No distinguishing marks were',
        'observed by any of the witnesses.',
        '',
        'Statements were taken separately and the',
        'drawing was revised until each witness',
        'accepted it as a likeness.',
        '',
        'Copies circulated to the field offices.',
    ]
    typewriter_block(d, m, 700, PW - 2 * m, body, mono_s, fill=(32, 27, 21), lh=58)

    # a soft pencil note along the lower margin
    d.text((m + 40, 2500), 'file copy - do not remove', font=serif, fill=(70, 58, 46))

    # printed rule + page folio
    d.line([m, 2740, PW - m, 2740], fill=(120, 104, 84), width=2)
    folio = font('Amiri-Regular.ttf', 42)
    d.text((PW // 2 - 20, 2780), '14', font=folio, fill=(78, 66, 52))
    return img


def build_right_page():
    paper_arr = paper(PW, PH, seed=23, tone=(225, 213, 186))
    img = to_img(paper_arr).convert('RGB')

    # the composite drawing, printed as a halftone on the paper
    sketch = Image.open(os.path.join(DATA, 'zodiac', 'sketch.jpg')).convert('L')
    target_w = 1180
    target_h = int(sketch.height * target_w / sketch.width)
    sketch = sketch.resize((target_w, target_h), Image.LANCZOS)
    sketch = sketch.filter(ImageFilter.GaussianBlur(0.6))

    # multiply the drawing into the paper so the grain shows through
    px0 = (PW - target_w) // 2
    py0 = 300
    patch = np.array(sketch, dtype=np.float32) / 255.0
    paper_patch = np.array(img.crop((px0, py0, px0 + target_w, py0 + target_h)),
                           dtype=np.float32) / 255.0
    # the ink is strongest where the drawing is dark, and it feathers out at the
    # edge of the print so no rectangle shows on the page
    yy, xx = np.mgrid[0:target_h, 0:target_w].astype(np.float32)
    fx = np.minimum(xx, target_w - 1 - xx) / (0.03 * target_w)
    fy = np.minimum(yy, target_h - 1 - yy) / (0.03 * target_h)
    feather = np.clip(np.minimum(fx, fy), 0, 1)[:, :, None]
    ink = 1.0 - 0.95 * (1.0 - patch) * feather[:, :, 0]
    blend = paper_patch * ink[:, :, None]
    img.paste(to_img(blend), (px0, py0))

    d = ImageDraw.Draw(img)
    cap = font('DejaVuSansMono.ttf', 38)
    cap_txt = 'COMPOSITE DRAWING - SUBJECT'
    tw = d.textbbox((0, 0), cap_txt, font=cap)[2]
    d.text(((PW - tw) // 2, py0 + target_h + 46), cap_txt, font=cap, fill=(48, 41, 34))

    d.line([300, py0 + target_h + 120, PW - 300, py0 + target_h + 120], fill=(110, 96, 78), width=2)
    note = font('Amiri-Regular.ttf', 46)
    d.text((300, py0 + target_h + 160), 'reproduced for the case file', font=note, fill=(66, 55, 44))
    return img


def bump_from(img):
    """Paper relief: grain plus the raised ink of the print."""
    g = np.array(img.convert('L'), dtype=np.float32) / 255.0
    grain = fbm(PW, PH, octaves=5, seed=5, base=180)
    relief = 0.55 * grain + 0.45 * (1.0 - g)
    return to_img(np.clip(relief, 0, 1))


def build_title():
    """The channel name set in Amiri, as blood: colour, alpha and thickness."""
    W, H = 2048, 640
    txt = 'ملفات مغلقة'
    fnt = ImageFont.truetype(os.path.join(FONTS, 'Amiri-Bold.ttf'), 330)
    mask = Image.new('L', (W, H), 0)
    d = ImageDraw.Draw(mask)
    bb = d.textbbox((0, 0), txt, font=fnt, direction='rtl', language='ar')
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    d.text(((W - tw) / 2 - bb[0], (H - th) / 2 - bb[1]), txt, font=fnt,
           fill=255, direction='rtl', language='ar')
    mask = mask.filter(ImageFilter.GaussianBlur(2.2))

    a = np.array(mask, dtype=np.float32) / 255.0
    # thickness: the middle of each stroke is deeper and darker than its edge
    core = np.array(mask.filter(ImageFilter.GaussianBlur(9)), dtype=np.float32) / 255.0
    core = np.clip(core * 1.9, 0, 1)

    heart = np.array([1.000, 0.115, 0.110])   # 7A1015
    thick = np.array([0.520, 0.030, 0.032])   # 3D0608
    col = heart[None, None, :] * (1 - core[:, :, None]) + thick[None, None, :] * core[:, :, None]
    rgb = np.clip(col * (0.55 + 0.45 * a[:, :, None]), 0, 1)

    # a broad, edge-free darkening where the name sits: no visible patch
    sw, sh = 1024, 512
    yy, xx = np.mgrid[0:sh, 0:sw].astype(np.float32)
    dx = (xx / sw - 0.5) / 0.46
    dy = (yy / sh - 0.5) / 0.62
    r = np.sqrt(dx * dx + dy * dy)
    sa = np.clip(np.exp(-2.4 * r * r) * 1.05 - 0.03, 0, 1)
    Image.fromarray((sa * 255).astype(np.uint8)).save(
        os.path.join(DATA, 'title_stain.png'))
    to_img(rgb).save(os.path.join(DATA, 'title_color.png'))
    Image.fromarray((a * 255).astype(np.uint8)).save(os.path.join(DATA, 'title_alpha.png'))
    Image.fromarray((core * 255).astype(np.uint8)).save(os.path.join(DATA, 'title_core.png'))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=DATA)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    # the fold sits on the right of the left page and the left of the right page
    left = gutter_shade(build_left_page(), 'right')
    right = gutter_shade(build_right_page(), 'left')
    left.save(os.path.join(a.out, 'page_left_color.png'))
    right.save(os.path.join(a.out, 'page_right_color.png'))
    bump_from(left).save(os.path.join(a.out, 'page_left_bump.png'))
    bump_from(right).save(os.path.join(a.out, 'page_right_bump.png'))
    build_title()
    print('PAGES_OK')


if __name__ == '__main__':
    main()
