"""OSM + terrain ingestion for the Washington & Cherry 1969 card.

Plain Python + numpy; Blender's own image loader decodes the terrarium DEM
tiles so the CI job needs no extra packages.
"""
import json
import math
import os

ORIGIN_LAT = 37.78650086917873
ORIGIN_LON = -122.45621732472587
DATA_LAT = 37.788793
DATA_LON = -122.456972
RADIUS = 900.0

# Intersection of Washington & Cherry in local metres (x east, y north).
RING_XY = (-24.69, -11.29)

WIDTHS = {
    'motorway': 16.0, 'trunk': 15.5, 'primary': 15.0, 'secondary': 14.0,
    'tertiary': 13.0, 'residential': 11.5, 'unclassified': 10.5,
    'living_street': 10.0, 'service': 8.5, 'road': 10.0, 'track': 6.0,
    'motorway_link': 8.0, 'trunk_link': 8.0, 'primary_link': 8.0,
    'secondary_link': 7.5, 'tertiary_link': 7.0,
}
SIDEWALK_W = 1.7
ROAD_CLASSES = set(WIDTHS)
SIDEWALK_CLASSES = {'primary', 'secondary', 'tertiary', 'residential',
                    'unclassified', 'living_street', 'service'}

M_PER_DEG_LAT = 110540.0
M_PER_DEG_LON = 111320.0


def latlon_to_xy(lat, lon, lat0=ORIGIN_LAT, lon0=ORIGIN_LON):
    x = (lon - lon0) * M_PER_DEG_LON * math.cos(math.radians(lat0))
    y = (lat - lat0) * M_PER_DEG_LAT
    return x, y


def xy_to_latlon(x, y, lat0=ORIGIN_LAT, lon0=ORIGIN_LON):
    lat = lat0 + y / M_PER_DEG_LAT
    lon = lon0 + x / (M_PER_DEG_LON * math.cos(math.radians(lat0)))
    return lat, lon


def _tile_xy(lat, lon, z):
    n = 2 ** z
    x = (lon + 180.0) / 360.0 * n
    lat_r = math.radians(lat)
    y = (1.0 - math.log(math.tan(lat_r) + 1.0 / math.cos(lat_r)) / math.pi) / 2.0 * n
    return x, y


def dem_tile_range(lat0, lon0, radius, z=15):
    dlat = radius / M_PER_DEG_LAT
    dlon = radius / (M_PER_DEG_LON * math.cos(math.radians(lat0)))
    x0, y0 = _tile_xy(lat0 + dlat, lon0 - dlon, z)
    x1, y1 = _tile_xy(lat0 - dlat, lon0 + dlon, z)
    return int(x0), int(x1), int(y0), int(y1)


def fetch_dem_tiles(dem_dir, lat0=DATA_LAT, lon0=DATA_LON, radius=RADIUS, z=15):
    import urllib.request
    os.makedirs(dem_dir, exist_ok=True)
    x0, x1, y0, y1 = dem_tile_range(lat0, lon0, radius, z)
    got, missing = [], []
    for x in range(x0, x1 + 1):
        for y in range(y0, y1 + 1):
            path = os.path.join(dem_dir, '%d_%d_%d.png' % (z, x, y))
            if os.path.exists(path) and os.path.getsize(path) > 1000:
                got.append(path)
                continue
            url = 'https://s3.amazonaws.com/elevation-tiles-prod/terrarium/%d/%d/%d.png' % (z, x, y)
            try:
                urllib.request.urlretrieve(url, path)
                got.append(path)
            except Exception as exc:
                missing.append((x, y, str(exc)))
    return got, missing


class DEM:
    """Bilinear sampler over terrarium tiles, in local metres."""

    def __init__(self, dem_dir, z=15, lat0=ORIGIN_LAT, lon0=ORIGIN_LON):
        import numpy as np
        self.z = z
        self.lat0, self.lon0 = lat0, lon0
        self.tiles = {}
        for name in sorted(os.listdir(dem_dir)):
            if not name.endswith('.png'):
                continue
            zz, xs, ys = name[:-4].split('_')
            if int(zz) != z:
                continue
            arr = _decode_terrarium(os.path.join(dem_dir, name))
            if arr is not None:
                self.tiles[(int(xs), int(ys))] = arr
        if not self.tiles:
            raise RuntimeError('no DEM tiles decoded from %s' % dem_dir)
        self.np = np
        hs = list(self.tiles.values())
        self.min_h = float(min(a.min() for a in hs))
        self.max_h = float(max(a.max() for a in hs))

    def sample(self, x, y):
        lat, lon = xy_to_latlon(x, y, self.lat0, self.lon0)
        fx, fy = _tile_xy(lat, lon, self.z)
        tx, ty = int(math.floor(fx)), int(math.floor(fy))
        arr = self.tiles.get((tx, ty))
        if arr is None:
            best = None
            for (kx, ky), a in self.tiles.items():
                d = abs(kx + 0.5 - fx) + abs(ky + 0.5 - fy)
                if best is None or d < best[0]:
                    best = (d, a)
            return float(best[1].mean())
        return _bilinear(arr, (fx - tx) * 256.0 - 0.5, (fy - ty) * 256.0 - 0.5)


def _bilinear(arr, px, py):
    x0 = int(math.floor(px)); y0 = int(math.floor(py))
    x1, y1 = x0 + 1, y0 + 1
    fx, fy = px - x0, py - y0
    x0 = min(max(x0, 0), 255); x1 = min(max(x1, 0), 255)
    y0 = min(max(y0, 0), 255); y1 = min(max(y1, 0), 255)
    a = arr[y0, x0] * (1 - fx) + arr[y0, x1] * fx
    b = arr[y1, x0] * (1 - fx) + arr[y1, x1] * fx
    return float(a * (1 - fy) + b * fy)


def _decode_terrarium(path):
    import bpy
    import numpy as np
    try:
        img = bpy.data.images.load(path, check_existing=False)
    except Exception:
        return None
    img.colorspace_settings.name = 'Non-Color'
    w, h = img.size
    buf = np.empty(w * h * 4, dtype='float32')
    img.pixels.foreach_get(buf)
    buf = buf.reshape(h, w, 4)[::-1]
    r, g, b = buf[:, :, 0], buf[:, :, 1], buf[:, :, 2]
    height = (r * 255.0 * 256.0 + g * 255.0 + b * 255.0 / 256.0) - 32768.0
    bpy.data.images.remove(img)
    return height.astype('float32')


def _way_points(way):
    pts = []
    for nd in way.get('geometry') or []:
        if nd is None or nd.get('lat') is None:
            continue
        pts.append(latlon_to_xy(nd['lat'], nd['lon']))
    return pts


def _poly_area(pts):
    s = 0.0
    for i in range(len(pts) - 1):
        s += pts[i][0] * pts[i + 1][1] - pts[i + 1][0] * pts[i][1]
    return abs(s) * 0.5


def _closed(pts, eps=0.4):
    if len(pts) < 3:
        return False
    return math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < eps


def load_osm(path):
    with open(path) as fh:
        raw = json.load(fh)
    buildings, roads, trees, woods, grass, water, lamps = [], [], [], [], [], [], []
    for el in raw['elements']:
        tags = el.get('tags') or {}
        if el['type'] == 'node':
            if tags.get('natural') == 'tree':
                trees.append(latlon_to_xy(el['lat'], el['lon']))
            elif tags.get('highway') == 'street_lamp':
                lamps.append(latlon_to_xy(el['lat'], el['lon']))
            continue
        if el['type'] != 'way':
            continue
        pts = _way_points(el)
        if len(pts) < 2:
            continue
        if 'building' in tags:
            ring = pts[:-1] if _closed(pts) else pts
            if len(ring) < 3:
                continue
            area = _poly_area(ring + [ring[0]])
            if area < 8.0:
                continue
            height = _num(tags.get('height'))
            if height is None:
                levels = _num(tags.get('building:levels'))
                height = (levels * 3.2 + 0.9) if levels else None
            if height is None:
                height = 7.5 if area < 220 else 9.5
            buildings.append({
                'pts': ring, 'area': area, 'height': max(3.0, height),
                'roof_shape': (tags.get('roof:shape') or '').lower(),
                'roof_h': _num(tags.get('roof:height')),
                'roof_dir': _num(tags.get('roof:direction')),
                'tags': tags, 'name': tags.get('name', ''),
            })
        elif 'highway' in tags:
            cls = tags['highway']
            if cls not in ROAD_CLASSES:
                continue
            roads.append({'cls': cls, 'pts': pts, 'tags': tags, 'width': WIDTHS[cls]})
        elif tags.get('natural') == 'wood' or tags.get('landuse') == 'forest':
            if _closed(pts):
                woods.append(pts[:-1])
        elif tags.get('leisure') in ('park', 'garden', 'pitch') or \
                tags.get('landuse') in ('grass', 'meadow', 'recreation_ground'):
            if _closed(pts):
                grass.append(pts[:-1])
        elif tags.get('natural') in ('water', 'wetland') or tags.get('waterway'):
            if _closed(pts):
                water.append(pts[:-1])
    return {'buildings': buildings, 'roads': roads, 'trees': trees, 'woods': woods,
            'grass': grass, 'water': water, 'lamps': lamps}


def _num(val):
    if val is None:
        return None
    try:
        return float(str(val).split()[0].replace('m', ''))
    except (TypeError, ValueError):
        return None


def densify(pts, step=6.0):
    out = [pts[0]]
    for a, b in zip(pts, pts[1:]):
        d = math.hypot(b[0] - a[0], b[1] - a[1])
        n = max(1, int(d / step))
        for i in range(1, n + 1):
            t = i / n
            out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    return out


def ribbon(pts, width, offset=0.0):
    left, right = [], []
    for i, p in enumerate(pts):
        if i == 0:
            dx, dy = pts[1][0] - p[0], pts[1][1] - p[1]
        elif i == len(pts) - 1:
            dx, dy = p[0] - pts[i - 1][0], p[1] - pts[i - 1][1]
        else:
            dx = pts[i + 1][0] - pts[i - 1][0]
            dy = pts[i + 1][1] - pts[i - 1][1]
        L = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / L, dx / L
        o = width * 0.5 + offset
        left.append((p[0] + nx * o, p[1] + ny * o))
        right.append((p[0] - nx * o, p[1] - ny * o))
    return left, right


def point_seg_dist(p, a, b):
    ax, ay = a
    bx, by = b
    px, py = p
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    if L2 <= 1e-9:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def polygon_centroid(pts):
    a = cx = cy = 0.0
    for i in range(len(pts)):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % len(pts)]
        cross = x0 * y1 - x1 * y0
        a += cross
        cx += (x0 + x1) * cross
        cy += (y0 + y1) * cross
    if abs(a) < 1e-9:
        return pts[0]
    a *= 0.5
    return (cx / (6 * a), cy / (6 * a))


def _offset_pts(pts, d):
    out = []
    for i, p in enumerate(pts):
        if i == 0:
            dx, dy = pts[1][0] - p[0], pts[1][1] - p[1]
        elif i == len(pts) - 1:
            dx, dy = p[0] - pts[i - 1][0], p[1] - pts[i - 1][1]
        else:
            dx = pts[i + 1][0] - pts[i - 1][0]
            dy = pts[i + 1][1] - pts[i - 1][1]
        L = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / L, dx / L
        out.append((p[0] + nx * d, p[1] + ny * d))
    return out


def band(pts, offset, width):
    """Two polylines bounding a strip centred `offset` metres from the centreline."""
    return (_offset_pts(pts, offset - width * 0.5),
            _offset_pts(pts, offset + width * 0.5))
