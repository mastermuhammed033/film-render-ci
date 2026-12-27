"""Download the CC0 texture set from Poly Haven into data/tex (cached)."""
import json
import os
import sys
import urllib.request

ASSETS = {
    'asphalt_02': ['Diffuse', 'nor_gl', 'Rough'],
    'concrete_wall_008': ['Diffuse', 'nor_gl', 'Rough'],
    'white_stucco': ['Diffuse', 'nor_gl', 'Rough'],
    'grey_plaster': ['Diffuse', 'nor_gl', 'Rough'],
    'brick_4': ['Diffuse', 'nor_gl', 'Rough'],
    'wood_planks_dirt': ['Diffuse', 'nor_gl', 'Rough'],
    'grey_roof_tiles': ['Diffuse', 'nor_gl', 'Rough'],
}
UA = {'User-Agent': 'cart51-blender/1.0'}


def get_json(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as fh:
        return json.load(fh)


def main(dest):
    os.makedirs(dest, exist_ok=True)
    ok, fail = [], []
    for asset, maps in ASSETS.items():
        try:
            files = get_json('https://api.polyhaven.com/files/%s' % asset)
        except Exception as exc:
            fail.append((asset, 'api', str(exc)))
            continue
        for m in maps:
            node = files.get(m, {})
            url = None
            for res in ('2k', '1k'):
                for fmt in ('jpg', 'png'):
                    if res in node and fmt in node[res]:
                        url = node[res][fmt].get('url')
                        break
                if url:
                    break
            if not url:
                fail.append((asset, m, 'no 2k url'))
                continue
            out = os.path.join(dest, '%s_%s.jpg' % (asset, m))
            if os.path.exists(out) and os.path.getsize(out) > 1000:
                ok.append(out)
                continue
            try:
                req = urllib.request.Request(url, headers=UA)
                with urllib.request.urlopen(req, timeout=120) as fh, open(out, 'wb') as dst:
                    dst.write(fh.read())
                ok.append(out)
            except Exception as exc:
                fail.append((asset, m, str(exc)))
    print('ASSETS ok=%d fail=%d' % (len(ok), len(fail)))
    for f in fail:
        print('  FAILED %s/%s: %s' % f)
    return 0 if len(ok) >= 6 else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else 'data/tex'))
