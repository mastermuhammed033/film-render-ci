"""Print the tonal statistics of a render so each iteration is measured, not guessed."""
import json
import sys

try:
    from PIL import Image
except ImportError:                                          # pragma: no cover
    Image = None


def stats(path):
    img = Image.open(path).convert('RGB')
    w, h = img.size
    px = list(img.getdata())
    lum = sorted(0.2126 * r + 0.7152 * g + 0.0722 * b for r, g, b in px)
    n = len(lum)
    def pct(p):
        return lum[min(n - 1, max(0, int(round(p / 100.0 * (n - 1)))))]
    mean = sum(lum) / n
    # mean colour of the brightest 1% of pixels: tells us the lamp hue
    cut = lum[int(n * 0.99)]
    hot = [(r, g, b) for r, g, b in px if 0.2126 * r + 0.7152 * g + 0.0722 * b >= cut]
    hot_rgb = [sum(c[i] for c in hot) / len(hot) for i in range(3)] if hot else [0, 0, 0]
    mean_rgb = [sum(c[i] for c in px) / n for i in range(3)]
    return {'file': path.split('/')[-1], 'size': [w, h],
            'mean': round(mean, 1), 'p5': round(pct(5), 1),
            'p50': round(pct(50), 1), 'p95': round(pct(95), 1),
            'p99': round(pct(99), 1),
            'top1pct_rgb': [round(v, 1) for v in hot_rgb],
            'mean_rgb': [round(v, 1) for v in mean_rgb]}


if __name__ == '__main__':
    for path in sys.argv[1:]:
        print('IMAGE_STATS ' + json.dumps(stats(path)))
