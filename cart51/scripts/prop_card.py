"""Put the transparent prop plate on the card background with its silhouette shadow."""
import sys

from PIL import Image, ImageChops, ImageFilter

BG = (0x05, 0x07, 0x0A)
BLUR = 24
OPACITY = 0.35



def grade(img, sat=0.8, lift=4.0, warm=4.0, vignette=0.1):
    """The same post grade the old cards use: sat 0.8, lift +4, warm +4, vignette 0.1."""
    import numpy as np
    a = np.asarray(img).astype(np.float32)
    g = a.mean(axis=2, keepdims=True)
    a = g + (a - g) * sat
    a = a * (1.0 - lift / 255.0) + lift
    a[..., 0] += warm
    h, w = a.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w]
    d = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2) / 1.414
    a *= (1.0 - vignette * d ** 2)[..., None]
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))

def main(src, out_jpg, out_png=None, offset=(0, 0)):
    plate = Image.open(src).convert('RGBA')
    w, h = plate.size
    alpha = plate.getchannel('A')
    shadow = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    sh = alpha.point(lambda v: int(v * OPACITY))
    sh = sh.filter(ImageFilter.GaussianBlur(BLUR))
    shadow.putalpha(sh)
    if offset != (0, 0):
        shadow = ImageChops.offset(shadow, offset[0], offset[1])
    card = Image.new('RGBA', (w, h), BG + (255,))
    card.alpha_composite(shadow)
    card.alpha_composite(plate)
    out = grade(card.convert('RGB'))
    out.save(out_jpg, quality=94)
    if out_png:
        out.save(out_png)
    print('CARD %s %s' % (out_jpg, out_png))


if __name__ == '__main__':
    args = sys.argv[1:]
    main(args[0], args[1], args[2] if len(args) > 2 else None)
