"""Composite the typography over a rendered still (post-render, no resampling)."""
import sys

from PIL import Image


def main(base_path, overlay_path, out_path):
    base = Image.open(base_path).convert('RGBA')
    ov = Image.open(overlay_path).convert('RGBA')
    if ov.size != base.size:
        ov = ov.resize(base.size, Image.LANCZOS)
    out = Image.alpha_composite(base, ov)
    out.convert('RGB').save(out_path)
    print('CARD %s (%dx%d)' % (out_path, out.size[0], out.size[1]))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1], sys.argv[2], sys.argv[3]))
