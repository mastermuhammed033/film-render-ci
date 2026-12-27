"""Draw the card typography as an RGBA overlay for the compositor.

Arabic is shaped by Pillow's Raqm layout engine, so the text is real typography,
not geometry in the scene. Latin digits are used for the clock time.
"""
import argparse
import os

from PIL import Image, ImageDraw, ImageFont

WHITE = (255, 255, 255, 255)
DIM = (255, 255, 255, 190)
RED = (232, 62, 42, 255)

FONT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'fonts')


def font(name, size):
    path = os.path.join(FONT_DIR, name)
    if not os.path.exists(path):
        path = '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
    return ImageFont.truetype(path, size)


def draw_overlay(w, h, scale_px, out, crime='الجريمة الرابعة'):
    img = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    m = int(w * 0.039)

    title = font('Cairo.ttf', int(h * 0.057))
    sub = font('Cairo.ttf', int(h * 0.030))
    small = font('Cairo.ttf', int(h * 0.026))
    clock = font('Cairo.ttf', int(h * 0.050))

    x_right = w - m
    y = int(h * 0.075)

    def right_text(text, f, color, ypos, gap):
        box = d.textbbox((0, 0), text, font=f)
        tw = box[2] - box[0]
        d.text((x_right - tw, ypos), text, font=f, fill=color)
        return ypos + (box[3] - box[1]) + gap

    y = right_text('تقاطع واشنطن وتشيري', title, WHITE, y, int(h * 0.012))
    rule_w = int(w * 0.20)
    d.rectangle([x_right - rule_w, y, x_right, y + max(1, int(h * 0.0025))],
                fill=(255, 255, 255, 120))
    y += int(h * 0.022)
    # the date is laid out run by run: Raqm overlaps a Latin digit run with the
    # following Arabic word, so the three runs get explicit gaps
    date_parts = ['11', 'أكتوبر', '1969']
    gap = int(h * 0.013)
    wds = []
    for part in date_parts:
        b = d.textbbox((0, 0), part, font=sub)
        wds.append(b[2] - b[0])
    total = sum(wds) + gap * (len(date_parts) - 1)
    dx = x_right - total
    for part, wd in zip(date_parts, wds):
        d.text((dx, y), part, font=sub, fill=DIM)
        dx += wd + gap
    y += int(h * 0.030) + int(h * 0.010)
    y = right_text('بريزيديو هايتس، سان فرانسيسكو', small, DIM, y, int(h * 0.020))
    y = right_text(crime, sub, RED, y, int(h * 0.006))
    right_text('9:55 مساءً', clock, RED, y, 0)

    bar_y = int(h * 0.905)
    x0 = m
    x1 = m + scale_px
    d.rectangle([x0, bar_y, x1, bar_y + max(2, int(h * 0.004))], fill=WHITE)
    for x in (x0, x1):
        d.rectangle([x, bar_y - int(h * 0.012), x + max(2, int(w * 0.0015)),
                     bar_y + int(h * 0.016)], fill=WHITE)
    lbl = font('Cairo.ttf', int(h * 0.026))
    box = d.textbbox((0, 0), '100 متر', font=lbl)
    d.text(((x0 + x1) / 2 - (box[2] - box[0]) / 2, bar_y - int(h * 0.062)),
           '100 متر', font=lbl, fill=WHITE)

    credit = font('Cairo.ttf', int(h * 0.021))
    d.text((m, bar_y + int(h * 0.030)),
           '© OpenStreetMap contributors · ODbL · USGS 3DEP', font=credit, fill=(255, 255, 255, 150))

    tag = 'محاكاة رقمية'
    box = d.textbbox((0, 0), tag, font=credit)
    d.text((w - m - (box[2] - box[0]), bar_y + int(h * 0.030)), tag, font=credit,
           fill=(255, 255, 255, 150))
    img.save(out)
    return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--width', type=int, default=1440)
    ap.add_argument('--height', type=int, default=810)
    ap.add_argument('--scale-px', type=int, default=326)
    ap.add_argument('--m-per-px', type=float, default=0.0)
    ap.add_argument('--out', default='overlay.png')
    ap.add_argument('--crime', default='الجريمة الرابعة')
    a = ap.parse_args()
    if a.m_per_px > 0:
        a.scale_px = int(round(100.0 / a.m_per_px))
    print('overlay written:', draw_overlay(a.width, a.height, a.scale_px, a.out, a.crime))
