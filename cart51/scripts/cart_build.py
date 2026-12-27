"""Build the Washington & Cherry 1969 night scene in Blender 4.2 / Cycles.

    blender -b --python scripts/cart_build.py -- --osm data/osm_900m.json \
        --dem data/dem --tex data/tex --out /tmp/cart51.blend [--radius 900]
"""
import math
import os
import random
import sys

import bmesh
import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cart_osm as O                                        # noqa: E402


# Eight wall finishes: (texture asset, sRGB tint, texture repeat scale)
WALL_PALETTE = [
    ('wood_planks_dirt', (0.92, 0.88, 0.80), 0.34),
    ('wood_planks_dirt', (0.72, 0.86, 0.78), 0.34),
    ('wood_planks_dirt', (0.86, 0.58, 0.46), 0.34),
    ('white_stucco', (0.90, 0.88, 0.84), 0.26),
    ('grey_plaster', (0.80, 0.80, 0.78), 0.26),
    ('grey_plaster', (0.74, 0.82, 0.88), 0.26),
    ('brick_4', (0.94, 0.86, 0.78), 0.30),
    ('brick_4', (0.84, 0.78, 0.62), 0.30),
]

MATS = ['asphalt', 'sidewalk', 'terrain'] + ['wall_%d' % i for i in range(8)] + ['roof_tar', 'roof_tile', 'glass_dark', 'lit_1', 'lit_2',
        'lit_3', 'lit_4', 'pole', 'glow', 'car_body', 'car_glass', 'chrome', 'ground_aerial', 'roof_aerial',
        'taillight', 'leaf', 'bark', 'grass', 'gold', 'ring_red',
        'lit_5', 'lit_6', 'lit_fluor', 'lit_curtain', 'ring_glow']
MI = {name: i for i, name in enumerate(MATS)}

WORLD_HEX = (0x10 / 255.0, 0x1A / 255.0, 0x33 / 255.0)
WORLD_STRENGTH = 0.25
SUN_STRENGTH = 0.38
SUN_ANGLE_DEG = 7.0
SUN_ELEV_DEG = 18.0
SUN_AZIM_DEG = 312.0
LAMP_K = 2800
LAMP_W = 11000.0
LAMP_RADIUS = 0.45
LIT_FRACTION = 0.36   # max per-building lit share; mean lands ~0.14
LIT_PICK = ['lit_1', 'lit_2', 'lit_3', 'lit_4', 'lit_5', 'lit_6', 'lit_fluor', 'lit_curtain']
LIT_W = [30, 24, 14, 10, 5, 3, 4, 10]
WIN_K_RANGE = (2700, 3500)
WIN_STRENGTH_RANGE = (3.2, 6.0)
EXPOSURE = 0.88
GLARE_THRESHOLD = 6.5
GLARE_MIX = -0.62
GLARE_SIZE = 6
DISPERSION = 0.005
VIGNETTE = 0.20
VOLUME_DENSITY = 0.00015
INDIRECT_CLAMP = 7.0
SAMPLES = 24
RES_X, RES_Y = 1440, 810
RING_PIXEL = (750.0, 412.0)
FOV_V_DEG = 32.0
CAM_HORIZ = 305.8
CAM_HEIGHT = 308.0
ANIM_FRAMES = 120
ANIM_PULLBACK = 1.45
AERIAL_BBOX = (-122.4672, 37.7807, -122.4468, 37.7969)  # lon_min, lat_min, lon_max, lat_max
TERRAIN_STEP = 8.0
TERRAIN_HALF = 950.0


def srgb_to_linear(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def blackbody_rgb(temp):
    t = temp / 100.0
    if t <= 66:
        r = 255.0
        g = 99.4708025861 * math.log(t) - 161.1195681661
    else:
        r = 329.698727446 * ((t - 60) ** -0.1332047592)
        g = 288.1221695283 * ((t - 60) ** -0.0755148492)
    if t >= 66:
        b = 255.0
    elif t <= 19:
        b = 0.0
    else:
        b = 138.5177312231 * math.log(t - 10) - 305.0447927307
    rgb = [max(0.0, min(255.0, v)) / 255.0 for v in (r, g, b)]
    lin = [srgb_to_linear(v) for v in rgb]
    peak = max(lin) or 1.0
    return tuple(v / peak for v in lin)


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scn = bpy.context.scene
    scn.unit_settings.system = 'METRIC'
    scn.render.fps = 24
    scn.render.resolution_x = RES_X
    scn.render.resolution_y = RES_Y
    scn.render.resolution_percentage = 100


# ---------------------------------------------------------------- materials
def _img(tex_dir, name):
    for ext in ('.jpg', '.png'):
        path = os.path.join(tex_dir, name + ext)
        if os.path.exists(path):
            return bpy.data.images.load(path, check_existing=True)
    return None


def _node_tree(mat):
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    out.location = (600, 0)
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.location = (300, 0)
    nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    return nt, bsdf


def _textured(mat, tex_dir, asset, scale, tint=(1, 1, 1), normal_strength=1.0):
    nt, bsdf = _node_tree(mat)
    diff = _img(tex_dir, asset + '_Diffuse')
    if diff is None:
        bsdf.inputs['Base Color'].default_value = (0.25, 0.24, 0.23, 1)
        bsdf.inputs['Roughness'].default_value = 0.7
        return mat
    coord = nt.nodes.new('ShaderNodeTexCoord')
    coord.location = (-900, 0)
    mapping = nt.nodes.new('ShaderNodeMapping')
    mapping.location = (-720, 0)
    mapping.inputs['Scale'].default_value = (scale, scale, scale)
    nt.links.new(coord.outputs['Object'], mapping.inputs['Vector'])

    def image_node(name, colorspace, y):
        node = nt.nodes.new('ShaderNodeTexImage')
        node.location = (-520, y)
        img = _img(tex_dir, name)
        if img is None:
            return None
        img.colorspace_settings.name = colorspace
        node.image = img
        node.projection = 'BOX'
        node.projection_blend = 0.25
        nt.links.new(mapping.outputs['Vector'], node.inputs['Vector'])
        return node

    tex = image_node(asset + '_Diffuse', 'sRGB', 200)
    if tint != (1, 1, 1):
        mix = nt.nodes.new('ShaderNodeMixRGB')
        mix.blend_type = 'MULTIPLY'
        mix.inputs['Fac'].default_value = 1.0
        mix.inputs['Color2'].default_value = (*tint, 1)
        nt.links.new(tex.outputs['Color'], mix.inputs['Color1'])
        nt.links.new(mix.outputs['Color'], bsdf.inputs['Base Color'])
    else:
        nt.links.new(tex.outputs['Color'], bsdf.inputs['Base Color'])
    rough = image_node(asset + '_Rough', 'Non-Color', -100)
    if rough is not None:
        nt.links.new(rough.outputs['Color'], bsdf.inputs['Roughness'])
    nor = image_node(asset + '_nor_gl', 'Non-Color', -400)
    if nor is not None:
        nmap = nt.nodes.new('ShaderNodeNormalMap')
        nmap.location = (-200, -400)
        nmap.inputs['Strength'].default_value = normal_strength
        nt.links.new(nor.outputs['Color'], nmap.inputs['Color'])
        nt.links.new(nmap.outputs['Normal'], bsdf.inputs['Normal'])
    return mat


def _emission(name, color, strength):
    m = bpy.data.materials.new(name)
    nt, _ = _node_tree(m)
    nt.nodes.remove(nt.nodes['Principled BSDF'])
    emis = nt.nodes.new('ShaderNodeEmission')
    emis.location = (300, 0)
    emis.inputs['Color'].default_value = (*color, 1)
    emis.inputs['Strength'].default_value = strength
    nt.links.new(emis.outputs['Emission'],
                 nt.nodes['Material Output'].inputs['Surface'])
    return m


def build_materials(tex_dir):
    mats = {}

    m = bpy.data.materials.new('asphalt')
    _textured(m, tex_dir, 'asphalt_02', 0.16, tint=(1.55, 1.55, 1.60))
    nt = m.node_tree
    bsdf = nt.nodes['Principled BSDF']
    bsdf.inputs['Roughness'].default_value = 0.42
    noise = nt.nodes.new('ShaderNodeTexNoise')
    noise.location = (-520, -150)
    noise.inputs['Scale'].default_value = 0.045
    noise.inputs['Detail'].default_value = 4.0
    ramp = nt.nodes.new('ShaderNodeMapRange')
    ramp.location = (-300, -150)
    ramp.inputs['From Min'].default_value = 0.35
    ramp.inputs['From Max'].default_value = 0.65
    ramp.inputs['To Min'].default_value = 0.16
    ramp.inputs['To Max'].default_value = 0.40
    nt.links.new(noise.outputs['Fac'], ramp.inputs['Value'])
    nt.links.new(ramp.outputs['Result'], bsdf.inputs['Roughness'])
    mats['asphalt'] = m

    m = bpy.data.materials.new('sidewalk')
    _textured(m, tex_dir, 'concrete_wall_008', 0.35, tint=(1.05, 1.02, 0.98))
    mats['sidewalk'] = m

    m = bpy.data.materials.new('terrain')
    nt, bsdf = _node_tree(m)
    bsdf.inputs['Base Color'].default_value = (0.050, 0.048, 0.045, 1)
    bsdf.inputs['Roughness'].default_value = 0.92
    mats['terrain'] = m

    for i, (asset, tint, scale) in enumerate(WALL_PALETTE):
        m = bpy.data.materials.new('wall_%d' % i)
        _textured(m, tex_dir, asset, scale, tint=tint, normal_strength=1.6)
        nt = m.node_tree
        bsdf = [n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'][0]
        bsdf.inputs['Specular IOR Level'].default_value = 0.25
        mats['wall_%d' % i] = m

    m = bpy.data.materials.new('roof_tar')
    _textured(m, tex_dir, 'asphalt_02', 0.55, tint=(1.05, 1.05, 1.10),
              normal_strength=0.6)
    nt = m.node_tree
    bsdf = [n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'][0]
    bsdf.inputs['Specular IOR Level'].default_value = 0.06
    bsdf.inputs['Roughness'].default_value = 0.92
    for link in list(bsdf.inputs['Roughness'].links):
        nt.links.remove(link)
    mats['roof_tar'] = m

    m = bpy.data.materials.new('roof_tile')
    _textured(m, tex_dir, 'grey_roof_tiles', 0.45, tint=(0.75, 0.72, 0.70))
    nt = m.node_tree
    bsdf = [n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'][0]
    bsdf.inputs['Specular IOR Level'].default_value = 0.10
    bsdf.inputs['Roughness'].default_value = 0.88
    for link in list(bsdf.inputs['Roughness'].links):
        nt.links.remove(link)
    mats['roof_tile'] = m

    m = bpy.data.materials.new('glass_dark')
    nt, bsdf = _node_tree(m)
    bsdf.inputs['Base Color'].default_value = (0.012, 0.014, 0.018, 1)
    bsdf.inputs['Roughness'].default_value = 0.16
    bsdf.inputs['Specular IOR Level'].default_value = 0.6
    mats['glass_dark'] = m

    # 1969 window light: mostly dim tungsten, a few bright rooms, a little
    # fluorescent, and some curtained panes that barely glow.
    for name, temp, strength, tint in (
            ('lit_1', 2700, 0.38, None),
            ('lit_2', 2850, 0.55, None),
            ('lit_3', 2750, 0.80, None),
            ('lit_4', 3050, 1.40, None),
            ('lit_5', 3250, 2.40, None),
            ('lit_6', 3400, 3.60, None),
            ('lit_fluor', 4400, 1.10, (0.86, 1.0, 0.93)),
            ('lit_curtain', 2900, 0.16, (1.0, 0.86, 0.70))):
        col = tint if tint else blackbody_rgb(temp)
        m = _emission(name, col, strength)
        m['kelvin'] = round(temp, 1)
        m['strength'] = round(strength, 3)
        mats[name] = m
    mats['ring_glow'] = _emission('ring_glow', (0.85, 0.06, 0.05), 0.55)

    m = bpy.data.materials.new('pole')
    nt, bsdf = _node_tree(m)
    bsdf.inputs['Base Color'].default_value = (0.035, 0.035, 0.037, 1)
    bsdf.inputs['Roughness'].default_value = 0.55
    bsdf.inputs['Metallic'].default_value = 0.7
    mats['pole'] = m

    mats['glow'] = _emission('glow', blackbody_rgb(LAMP_K), 6.0)

    m = bpy.data.materials.new('car_body')
    nt, bsdf = _node_tree(m)
    bsdf.inputs['Base Color'].default_value = (0.018, 0.020, 0.026, 1)
    bsdf.inputs['Roughness'].default_value = 0.28
    bsdf.inputs['Metallic'].default_value = 0.65
    mats['car_body'] = m

    m = bpy.data.materials.new('car_glass')
    nt, bsdf = _node_tree(m)
    bsdf.inputs['Base Color'].default_value = (0.01, 0.012, 0.014, 1)
    bsdf.inputs['Roughness'].default_value = 0.08
    mats['car_glass'] = m

    m = bpy.data.materials.new('chrome')
    nt, bsdf = _node_tree(m)
    bsdf.inputs['Base Color'].default_value = (0.62, 0.62, 0.64, 1)
    bsdf.inputs['Roughness'].default_value = 0.18
    bsdf.inputs['Metallic'].default_value = 1.0
    mats['chrome'] = m

    mats['taillight'] = _emission('taillight', (0.55, 0.02, 0.01), 1.6)

    m = bpy.data.materials.new('leaf')
    nt, bsdf = _node_tree(m)
    bsdf.inputs['Base Color'].default_value = (0.008, 0.013, 0.007, 1)
    bsdf.inputs['Roughness'].default_value = 0.85
    mats['leaf'] = m

    m = bpy.data.materials.new('bark')
    nt, bsdf = _node_tree(m)
    bsdf.inputs['Base Color'].default_value = (0.020, 0.016, 0.013, 1)
    bsdf.inputs['Roughness'].default_value = 0.9
    mats['bark'] = m

    m = bpy.data.materials.new('grass')
    nt, bsdf = _node_tree(m)
    bsdf.inputs['Base Color'].default_value = (0.032, 0.044, 0.026, 1)
    bsdf.inputs['Roughness'].default_value = 0.95
    mats['grass'] = m

    gm = aerial_material('ground_aerial', tex_dir, (0.58, 0.60, 0.68),
                         {'sat': 0.75, 'value': 0.72, 'rough': 0.78, 'spec': 0.10,
                          'mottle': 0.55})
    if gm is not None:
        mats['ground_aerial'] = gm
    rm = aerial_material('roof_aerial', tex_dir, (0.26, 0.26, 0.30),
                         {'sat': 0.50, 'value': 0.45, 'rough': 0.96, 'spec': 0.00,
                          'mottle': 0.40})
    if rm is not None:
        mats['roof_aerial'] = rm
    mats['gold'] = _emission('gold', (1.0, 0.72, 0.28), 0.16)
    mats['ring_red'] = _emission('ring_red', (0.85, 0.05, 0.04), 2.6)
    return mats


def aerial_material(name, tex_dir, tint, night):
    """Planar world-XY projection of the NAIP aerial, graded down for night."""
    path = os.path.join(tex_dir, 'aerial.jpg')
    if not os.path.exists(path):
        return None
    lon0, lat0, lon1, lat1 = AERIAL_BBOX
    x0, y0 = O.latlon_to_xy(lat0, lon0)
    x1, y1 = O.latlon_to_xy(lat1, lon1)
    img = bpy.data.images.load(path, check_existing=True)
    img.colorspace_settings.name = 'sRGB'
    m = bpy.data.materials.new(name)
    nt, bsdf = _node_tree(m)
    coord = nt.nodes.new('ShaderNodeTexCoord')
    coord.location = (-1100, 0)
    mapping = nt.nodes.new('ShaderNodeMapping')
    mapping.location = (-900, 0)
    dx, dy = (x1 - x0), (y1 - y0)
    mapping.inputs['Location'].default_value = (-x0 / dx, -y0 / dy, 0.0)
    mapping.inputs['Scale'].default_value = (1.0 / dx, 1.0 / dy, 1.0)
    nt.links.new(coord.outputs['Object'], mapping.inputs['Vector'])
    tex = nt.nodes.new('ShaderNodeTexImage')
    tex.location = (-680, 0)
    tex.image = img
    tex.extension = 'CLIP'
    nt.links.new(mapping.outputs['Vector'], tex.inputs['Vector'])
    mix = nt.nodes.new('ShaderNodeMixRGB')
    mix.location = (-380, 0)
    mix.blend_type = 'MULTIPLY'
    mix.inputs['Fac'].default_value = 1.0
    mix.inputs['Color2'].default_value = (*tint, 1)
    nt.links.new(tex.outputs['Color'], mix.inputs['Color1'])
    hsv = nt.nodes.new('ShaderNodeHueSaturation')
    hsv.location = (-160, 0)
    hsv.inputs['Saturation'].default_value = night.get('sat', 0.45)
    hsv.inputs['Value'].default_value = night.get('value', 0.55)
    hsv.inputs['Hue'].default_value = 0.56
    nt.links.new(mix.outputs['Color'], hsv.inputs['Color'])
    mottle = night.get('mottle', 0.0)
    if mottle > 0.0:
        noise = nt.nodes.new('ShaderNodeTexNoise')
        noise.location = (-160, -320)
        noise.inputs['Scale'].default_value = 0.021
        noise.inputs['Detail'].default_value = 9.0
        noise.inputs['Roughness'].default_value = 0.62
        nt.links.new(coord.outputs['Object'], noise.inputs['Vector'])
        ramp = nt.nodes.new('ShaderNodeValToRGB')
        ramp.location = (-380, -320)
        ramp.color_ramp.elements[0].position = 0.34
        ramp.color_ramp.elements[0].color = (0.42, 0.42, 0.44, 1)
        ramp.color_ramp.elements[1].position = 0.70
        ramp.color_ramp.elements[1].color = (1.05, 1.04, 1.02, 1)
        nt.links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
        mot = nt.nodes.new('ShaderNodeMixRGB')
        mot.location = (-40, -240)
        mot.blend_type = 'MULTIPLY'
        mot.inputs['Fac'].default_value = mottle
        nt.links.new(hsv.outputs['Color'], mot.inputs['Color1'])
        nt.links.new(ramp.outputs['Color'], mot.inputs['Color2'])
        nt.links.new(mot.outputs['Color'], bsdf.inputs['Base Color'])
    else:
        nt.links.new(hsv.outputs['Color'], bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = night.get('rough', 0.8)
    bsdf.inputs['Specular IOR Level'].default_value = night.get('spec', 0.2)
    return m


def apply_mats(obj, mats):
    fallback = mats['terrain']
    for name in MATS:
        obj.data.materials.append(mats.get(name) or fallback)
    return obj


# ---------------------------------------------------------------- spatial index
class SegIndex:
    """Coarse grid over road segments, for corridor tests."""

    def __init__(self, cell=25.0):
        self.cell = cell
        self.grid = {}

    def add(self, a, b, width):
        x0, x1 = sorted((a[0], b[0]))
        y0, y1 = sorted((a[1], b[1]))
        for cx in range(int(x0 // self.cell), int(x1 // self.cell) + 1):
            for cy in range(int(y0 // self.cell), int(y1 // self.cell) + 1):
                self.grid.setdefault((cx, cy), []).append((a, b, width))

    def near(self, p, pad=0.0):
        cx, cy = int(p[0] // self.cell), int(p[1] // self.cell)
        out = []
        r = int(math.ceil(pad / self.cell)) + 1
        for i in range(-r, r + 1):
            for j in range(-r, r + 1):
                out.extend(self.grid.get((cx + i, cy + j), ()))
        return out

    def clearance(self, p):
        """Distance to the nearest carriageway edge (negative = on the road)."""
        best = 1e9
        for a, b, w in self.near(p):
            d = O.point_seg_dist(p, a, b) - w * 0.5
            if d < best:
                best = d
        return best


# ---------------------------------------------------------------- terrain
def build_terrain(dem, mats):
    n = int(round(2 * TERRAIN_HALF / TERRAIN_STEP)) + 1
    xs = [-TERRAIN_HALF + i * TERRAIN_STEP for i in range(n)]
    ys = [-TERRAIN_HALF + j * TERRAIN_STEP for j in range(n)]
    verts = []
    for y in ys:
        for x in xs:
            verts.append((x, y, dem.sample(x, y)))
    faces = []
    for j in range(n - 1):
        for i in range(n - 1):
            a = j * n + i
            faces.append((a, a + 1, a + n + 1, a + n))
    me = bpy.data.meshes.new('terrain')
    me.from_pydata(verts, [], faces)
    me.update()
    obj = bpy.data.objects.new('terrain', me)
    bpy.context.collection.objects.link(obj)
    apply_mats(obj, mats)
    ground_idx = MI['ground_aerial'] if 'ground_aerial' in mats else MI['terrain']
    for poly in me.polygons:
        poly.material_index = ground_idx
        poly.use_smooth = True
    return obj


# ---------------------------------------------------------------- roads
def ribbon_verts(pts, width, dem, lift, offset=0.0):
    left, right = O.ribbon(pts, width, offset)
    return left, right


def build_roads(roads, dem, mats, index):
    bm = bmesh.new()
    count = 0
    for road in roads:
        pts = O.densify(road['pts'], 6.0)
        if len(pts) < 2:
            continue
        w = road['width']
        left, right = ribbon_verts(pts, w, dem, 0.06)
        vleft = [bm.verts.new((p[0], p[1], dem.sample(p[0], p[1]) + 0.06))
                 for p in left]
        vright = [bm.verts.new((p[0], p[1], dem.sample(p[0], p[1]) + 0.06))
                  for p in right]
        for i in range(len(pts) - 1):
            try:
                f = bm.faces.new((vleft[i], vright[i], vright[i + 1], vleft[i + 1]))
                f.normal_update()
                if f.normal.z < 0:
                    f.normal_flip()
                count += 1
            except ValueError:
                pass
        for a, b in zip(pts, pts[1:]):
            index.add(a, b, w)
    me = bpy.data.meshes.new('roads')
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new('roads', me)
    bpy.context.collection.objects.link(obj)
    apply_mats(obj, mats)
    ground_idx = MI['ground_aerial'] if 'ground_aerial' in mats else MI['asphalt']
    for poly in me.polygons:
        poly.material_index = ground_idx
    return obj, count


def build_sidewalks(roads, dem, mats, index):
    bm = bmesh.new()
    quads = 0
    for road in roads:
        if road['cls'] not in O.SIDEWALK_CLASSES:
            continue
        pts = O.densify(road['pts'], 6.0)
        if len(pts) < 2:
            continue
        for side in (-1.0, 1.0):
            off = (road['width'] * 0.5 + O.SIDEWALK_W * 0.5) * side
            left, right = O.band(pts, off, O.SIDEWALK_W)
            for i in range(len(pts) - 1):
                mid = ((left[i][0] + right[i][0]) * 0.5, (left[i][1] + right[i][1]) * 0.5)
                if index.clearance(mid) < 0.4:
                    continue
                quad = [(left[i], 0), (right[i], 0), (right[i + 1], 0), (left[i + 1], 0)]
                vs = [bm.verts.new((p[0], p[1], dem.sample(p[0], p[1]) + 0.17))
                      for p, _ in quad]
                try:
                    f = bm.faces.new(vs)
                    f.normal_update()
                    if f.normal.z < 0:
                        f.normal_flip()
                    quads += 1
                except ValueError:
                    pass
    me = bpy.data.meshes.new('sidewalks')
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new('sidewalks', me)
    bpy.context.collection.objects.link(obj)
    apply_mats(obj, mats)
    ground_idx = MI['ground_aerial'] if 'ground_aerial' in mats else MI['sidewalk']
    for poly in me.polygons:
        poly.material_index = ground_idx
    return obj, quads


# ---------------------------------------------------------------- helpers
def _add_face(bm, coords, mat_idx, want_dir):
    verts = [bm.verts.new(c) for c in coords]
    try:
        face = bm.faces.new(verts)
    except ValueError:
        return None
    face.material_index = mat_idx
    face.normal_update()
    if face.normal.dot(Vector(want_dir)) < 0:
        face.normal_flip()
    return face


def _ccw(pts):
    s = 0.0
    for i in range(len(pts)):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % len(pts)]
        s += x0 * y1 - x1 * y0
    return pts if s > 0 else list(reversed(pts))


def _obb(pts):
    best = None
    for step in range(0, 180, 2):
        t = math.radians(step)
        ca, sa = math.cos(t), math.sin(t)
        us = [x * ca + y * sa for x, y in pts]
        vs = [-x * sa + y * ca for x, y in pts]
        au, av = max(us) - min(us), max(vs) - min(vs)
        area = au * av
        if best is None or area < best[0]:
            best = (area, ca, sa, min(us), max(us), min(vs), max(vs))
    area, ca, sa, u0, u1, v0, v1 = best
    uc, vc = (u0 + u1) * 0.5, (v0 + v1) * 0.5
    return {'centre': (uc * ca - vc * sa, uc * sa + vc * ca),
            'u': (ca, sa), 'v': (-sa, ca),
            'hu': (u1 - u0) * 0.5, 'hv': (v1 - v0) * 0.5, 'area': area}


def _clip_to_roads(pts, index, push=0.35):
    out = []
    for p in pts:
        best = None
        for a, b, w in index.near(p, 30.0):
            d = O.point_seg_dist(p, a, b)
            if best is None or d < best[0]:
                best = (d, a, b, w)
        if best is not None:
            d, a, b, w = best
            limit = w * 0.5 + push
            if d < limit:
                dx, dy = p[0] - a[0], p[1] - a[1]
                L = math.hypot(dx, dy)
                if L < 1e-6:
                    dx, dy = b[0] - a[0], b[1] - a[1]
                    L = math.hypot(dx, dy) or 1.0
                    dx, dy = -dy, dx
                out.append((a[0] + dx / L * limit, a[1] + dy / L * limit))
                continue
        out.append(p)
    return out


# ---------------------------------------------------------------- buildings
def build_buildings(buildings, dem, mats, index, radius, rng_seed=1969):
    bm = bmesh.new()
    rng = random.Random(rng_seed)
    kept = dropped = lit = dark = 0
    heights = []
    for b in buildings:
        pts = b['pts']
        cx, cy = O.polygon_centroid(pts)
        if math.hypot(cx - O.RING_XY[0], cy - O.RING_XY[1]) > radius:
            continue
        if index.clearance((cx, cy)) < 0.8:
            dropped += 1
            continue
        pts = _clip_to_roads(pts, index)
        if len(pts) < 3:
            dropped += 1
            continue
        pts = _ccw(pts)
        base = min(dem.sample(x, y) for x, y in pts) - 1.2
        height = b['height']
        roof_h = b['roof_h'] if b['roof_h'] else min(2.4, max(1.2, height * 0.28))
        if b['roof_shape'] == 'flat':
            roof_h = 0.0
        eave = base + 1.2 + (height - roof_h)
        # uneven occupancy: some houses fully lit, most almost dark
        lit_share = (rng.random() ** 1.6) * LIT_FRACTION
        if math.hypot(cx - O.RING_XY[0], cy - O.RING_XY[1]) < 95.0:
            lit_share = max(lit_share, 0.21)
        wall_idx = rng.randrange(len(WALL_PALETTE))
        wall_mat = MI['wall_%d' % wall_idx]
        roof_mat = MI['roof_aerial'] if 'roof_aerial' in mats else (MI['roof_tile'] if rng.random() < 0.18 else MI['roof_tar'])
        n = len(pts)
        for i in range(n):
            p0, p1 = pts[i], pts[(i + 1) % n]
            ex, ey = p1[0] - p0[0], p1[1] - p0[1]
            L = math.hypot(ex, ey)
            if L < 0.8:
                continue
            nx, ny = ey / L, -ex / L
            _add_face(bm, [(p0[0], p0[1], base), (p1[0], p1[1], base),
                           (p1[0], p1[1], eave), (p0[0], p0[1], eave)],
                      wall_mat, (nx, ny, 0))
            if height > 5.0:
                _add_face(bm, [(p0[0] + nx * 0.22, p0[1] + ny * 0.22, eave - 0.34),
                               (p1[0] + nx * 0.22, p1[1] + ny * 0.22, eave - 0.34),
                               (p1[0] + nx * 0.22, p1[1] + ny * 0.22, eave),
                               (p0[0] + nx * 0.22, p0[1] + ny * 0.22, eave)],
                          wall_mat, (nx, ny, 0.15))
            if L < 3.4 or (eave - base) < 3.2:
                continue
            floors = max(1, int(round((height - roof_h) / 3.1)))
            bays = max(1, int(L / 2.9))
            win_w = min(1.35, (L / bays) * 0.55)
            win_h = 1.45
            ux, uy = ex / L, ey / L
            for f in range(floors):
                zc = base + 1.2 + (f + 0.52) * ((height - roof_h) / floors)
                if zc + win_h * 0.5 > eave - 0.25:
                    continue
                for k in range(bays):
                    t = (k + 0.5) / bays
                    wcx = p0[0] + ex * t
                    wcy = p0[1] + ey * t
                    half = win_w * 0.5
                    off = 0.055
                    z0, z1 = zc - win_h * 0.5, zc + win_h * 0.5
                    c0 = (wcx - ux * half + nx * off, wcy - uy * half + ny * off)
                    c1 = (wcx + ux * half + nx * off, wcy + uy * half + ny * off)
                    if rng.random() < lit_share:
                        mat = MI[LIT_PICK[rng.choices(range(len(LIT_PICK)), LIT_W)[0]]]
                        lit += 1
                    else:
                        mat = MI['glass_dark']
                        dark += 1
                    _add_face(bm, [(c0[0], c0[1], z0), (c1[0], c1[1], z0),
                                   (c1[0], c1[1], z1), (c0[0], c0[1], z1)],
                              mat, (nx, ny, 0))
                    fr = off + 0.05
                    t = 0.07
                    fx0 = (wcx - ux * (half + t) + nx * fr, wcy - uy * (half + t) + ny * fr)
                    fx1 = (wcx + ux * (half + t) + nx * fr, wcy + uy * (half + t) + ny * fr)
                    fz0, fz1 = z0 - t, z1 + t
                    for quad, want in (
                            ([(c0[0], c0[1], z1), (c1[0], c1[1], z1),
                              (fx1[0], fx1[1], fz1), (fx0[0], fx0[1], fz1)], (0, 0, -1)),
                            ([(c0[0], c0[1], z0), (fx0[0], fx0[1], fz0),
                              (fx1[0], fx1[1], fz0), (c1[0], c1[1], z0)], (0, 0, 1)),
                            ([(c0[0], c0[1], z0), (c0[0], c0[1], z1),
                              (fx0[0], fx0[1], fz1), (fx0[0], fx0[1], fz0)], (ux, uy, 0)),
                            ([(c1[0], c1[1], z0), (fx1[0], fx1[1], fz0),
                              (fx1[0], fx1[1], fz1), (c1[0], c1[1], z1)], (-ux, -uy, 0))):
                        _add_face(bm, quad, wall_mat, want)
                    sx0 = (wcx - ux * (half + 0.10) + nx * (off + 0.08),
                           wcy - uy * (half + 0.10) + ny * (off + 0.08))
                    sx1 = (wcx + ux * (half + 0.10) + nx * (off + 0.08),
                           wcy + uy * (half + 0.10) + ny * (off + 0.08))
                    _add_face(bm, [(fx0[0], fx0[1], fz0), (fx1[0], fx1[1], fz0),
                                   (sx1[0], sx1[1], z0 - 0.11), (sx0[0], sx0[1], z0 - 0.11)],
                              wall_mat, (0, 0, 1))
        box = _obb(pts)
        ux, uy = box['u']
        vx, vy = box['v']
        cx2, cy2 = box['centre']
        hu, hv = box['hu'] + 0.35, box['hv'] + 0.35
        shape = b['roof_shape'] if b['roof_shape'] in ('gabled', 'hipped') else 'gabled'
        if box['area'] > 420.0:
            shape = 'flat'
        if shape == 'flat':
            _add_face(bm, [(x, y, eave) for x, y in pts], roof_mat, (0, 0, 1))
        else:
            def P(u, v, z):
                return (cx2 + ux * u + vx * v, cy2 + uy * u + vy * v, z)
            if hu >= hv:
                a, bb = hu, hv
                e = [P(-a, -bb, eave), P(a, -bb, eave), P(a, bb, eave), P(-a, bb, eave)]
                r0, r1 = (-a, a) if shape == 'gabled' else (-a + bb, a - bb)
                ridge = [P(r0, 0, eave + roof_h), P(r1, 0, eave + roof_h)]
            else:
                a, bb = hv, hu
                e = [P(-bb, -a, eave), P(bb, -a, eave), P(bb, a, eave), P(-bb, a, eave)]
                r0, r1 = (-a, a) if shape == 'gabled' else (-a + bb, a - bb)
                ridge = [P(0, r0, eave + roof_h), P(0, r1, eave + roof_h)]
            _add_face(bm, [e[0], e[1], ridge[1], ridge[0]], roof_mat, (0, 0, 1))
            _add_face(bm, [e[2], e[3], ridge[0], ridge[1]], roof_mat, (0, 0, 1))
            if shape == 'gabled':
                _add_face(bm, [e[1], e[2], ridge[1]], roof_mat, (0, 0, 0.5))
                _add_face(bm, [e[3], e[0], ridge[0]], roof_mat, (0, 0, 0.5))
            else:
                _add_face(bm, [e[1], e[2], ridge[1]], roof_mat, (0, 0, 1))
                _add_face(bm, [e[3], e[0], ridge[0]], roof_mat, (0, 0, 1))
        kept += 1
        heights.append(height)
    bm.normal_update()
    me = bpy.data.meshes.new('city')
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new('city', me)
    bpy.context.collection.objects.link(obj)
    apply_mats(obj, mats)
    return obj, {'buildings': kept, 'dropped': dropped, 'windows_lit': lit,
                 'windows_dark': dark,
                 'height_median': sorted(heights)[len(heights) // 2] if heights else 0}


# ---------------------------------------------------------------- vegetation
def _cone(bm, cx, cy, z, r, h, mat, sides=7):
    apex = bm.verts.new((cx, cy, z + h))
    ring = [bm.verts.new((cx + r * math.cos(2 * math.pi * i / sides),
                          cy + r * math.sin(2 * math.pi * i / sides), z))
            for i in range(sides)]
    for i in range(sides):
        f = bm.faces.new((ring[i], ring[(i + 1) % sides], apex))
        f.material_index = mat
    f = bm.faces.new(list(reversed(ring)))
    f.material_index = mat


def _cyl(bm, cx, cy, z, r, h, mat, sides=6):
    lo = [bm.verts.new((cx + r * math.cos(2 * math.pi * i / sides),
                        cy + r * math.sin(2 * math.pi * i / sides), z)) for i in range(sides)]
    hi = [bm.verts.new((cx + r * math.cos(2 * math.pi * i / sides),
                        cy + r * math.sin(2 * math.pi * i / sides), z + h)) for i in range(sides)]
    for i in range(sides):
        f = bm.faces.new((lo[i], lo[(i + 1) % sides], hi[(i + 1) % sides], hi[i]))
        f.material_index = mat
    f = bm.faces.new(list(reversed(hi)))
    f.material_index = mat


def _frange(a, b, step):
    v = a
    while v < b:
        yield v
        v += step


def _point_in_poly(p, poly):
    x, y = p
    inside = False
    n = len(poly)
    for i in range(n):
        x0, y0 = poly[i]
        x1, y1 = poly[(i + 1) % n]
        if (y0 > y) != (y1 > y):
            xin = (x1 - x0) * (y - y0) / (y1 - y0 + 1e-12) + x0
            if x < xin:
                inside = not inside
    return inside


def _aerial_sampler(tex_dir):
    """Return f(x, y) -> (r, g, b) in sRGB 0..1 sampled from the NAIP aerial."""
    path = os.path.join(tex_dir, 'aerial.jpg')
    if not os.path.exists(path):
        return None
    try:
        import numpy as np
    except Exception:
        return None
    img = bpy.data.images.load(path, check_existing=True)
    w, h = img.size
    buf = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(buf)
    arr = buf.reshape(h, w, 4)[::-1, :, :3]      # row 0 = north edge
    lon0, lat0, lon1, lat1 = AERIAL_BBOX
    x0, y0 = O.latlon_to_xy(lat0, lon0)
    x1, y1 = O.latlon_to_xy(lat1, lon1)
    dx, dy = (x1 - x0), (y1 - y0)

    def sample(x, y):
        u = (x - x0) / dx
        v = (y - y0) / dy
        if not (0.0 <= u < 1.0 and 0.0 <= v < 1.0):
            return None
        px = min(w - 1, int(u * w))
        py = min(h - 1, int((1.0 - v) * h))
        r, g, b = arr[py, px]
        return (float(r), float(g), float(b))   # byte image: already sRGB 0..1
    return sample


def _paved(rgb):
    """Pale, desaturated pixels: asphalt, concrete, flat roofs."""
    if rgb is None:
        return True
    r, g, b = rgb
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    mx = max(r, g, b)
    mn = min(r, g, b)
    sat = 0.0 if mx <= 0.0 else (mx - mn) / mx
    return lum > 0.50 and sat < 0.26


def _ball(bm, cx, cy, cz, r, rz, mat, seg=7, rings=4):
    rows = []
    for j in range(1, rings):
        phi = math.pi * j / rings
        sr = math.sin(phi)
        zz = cz + rz * math.cos(phi)
        rows.append([bm.verts.new((cx + r * sr * math.cos(2 * math.pi * i / seg),
                                   cy + r * sr * math.sin(2 * math.pi * i / seg), zz))
                     for i in range(seg)])
    top = bm.verts.new((cx, cy, cz + rz))
    bot = bm.verts.new((cx, cy, cz - rz))
    for i in range(seg):
        f = bm.faces.new((rows[0][i], rows[0][(i + 1) % seg], top))
        f.material_index = mat
    for j in range(len(rows) - 1):
        for i in range(seg):
            f = bm.faces.new((rows[j][i], rows[j][(i + 1) % seg],
                              rows[j + 1][(i + 1) % seg], rows[j + 1][i]))
            f.material_index = mat
    for i in range(seg):
        f = bm.faces.new((rows[-1][i], rows[-1][(i + 1) % seg], bot))
        f.material_index = mat


def _tree(bm, x, y, z, h, rng):
    """San Francisco street tree: round or oval crown, never a cone."""
    trunk_h = h * rng.uniform(0.24, 0.38)
    _cyl(bm, x, y, z, h * 0.022, trunk_h, MI['bark'], 5)
    cz = z + trunk_h
    kind = rng.random()
    if kind < 0.46:                       # round crown, 2-3 overlapping lobes
        lobes = rng.randint(2, 3)
        for _ in range(lobes):
            r = h * rng.uniform(0.20, 0.30)
            _ball(bm, x + rng.uniform(-0.14, 0.14) * h, y + rng.uniform(-0.14, 0.14) * h,
                  cz + r * rng.uniform(0.55, 1.05), r, r * rng.uniform(0.72, 0.98),
                  MI['leaf'], 7, 4)
    elif kind < 0.80:                     # tall oval
        r = h * rng.uniform(0.18, 0.24)
        _ball(bm, x, y, cz + h * 0.26, r, r * rng.uniform(1.35, 1.85), MI['leaf'], 7, 5)
    else:                                 # irregular, 3-4 small lobes
        for _ in range(rng.randint(3, 4)):
            r = h * rng.uniform(0.13, 0.21)
            _ball(bm, x + rng.uniform(-0.22, 0.22) * h, y + rng.uniform(-0.22, 0.22) * h,
                  cz + rng.uniform(0.2, 1.1) * h * 0.5, r, r * rng.uniform(0.7, 1.1),
                  MI['leaf'], 6, 4)


def build_parks(data, dem, mats, index):
    """Grass and park polygons as real surfaces, so a park never reads as a void."""
    bm = bmesh.new()
    count = 0
    for poly in data['grass']:
        pts = _ccw(poly)
        if len(pts) < 3:
            continue
        vs = [bm.verts.new((x, y, dem.sample(x, y) + 0.10)) for x, y in pts]
        try:
            f = bm.faces.new(vs)
            f.material_index = MI['ground_aerial'] if 'ground_aerial' in mats else MI['grass']
            f.normal_update()
            if f.normal.z < 0:
                f.normal_flip()
            count += 1
        except ValueError:
            pass
    me = bpy.data.meshes.new('parks')
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new('parks', me)
    bpy.context.collection.objects.link(obj)
    apply_mats(obj, mats)
    return obj, count


def build_aerial_fill(data, dem, mats, index, tex_dir, near=160.0, step=3.0, min_area=340.0):
    """Buildings the OSM extract is missing, read off the aerial inside `near` m.

    Only large, compact pale patches are taken: they are flat roofs, not parking
    lots or streets. Roads and existing footprints are excluded.
    """
    sample = _aerial_sampler(tex_dir) if tex_dir else None
    if sample is None:
        return None, []
    rxf, ryf = O.RING_XY
    n = int(2 * near / step)
    x0, y0 = rxf - near, ryf - near
    pale = [[False] * n for _ in range(n)]
    taken = set()
    for b in data['buildings']:
        bx = [q[0] for q in b['pts']]
        by = [q[1] for q in b['pts']]
        for gx in _frange(min(bx) - 2.0, max(bx) + 2.0, step):
            for gy in _frange(min(by) - 2.0, max(by) + 2.0, step):
                taken.add((int((gx - x0) // step), int((gy - y0) // step)))
    for i in range(n):
        for j in range(n):
            px = x0 + (i + 0.5) * step
            py = y0 + (j + 0.5) * step
            if (i, j) in taken:
                continue
            if index.clearance((px, py)) < 7.0:
                continue
            if _paved(sample(px, py)):
                pale[i][j] = True
    seen = [[False] * n for _ in range(n)]
    added = []
    for i in range(n):
        for j in range(n):
            if not pale[i][j] or seen[i][j]:
                continue
            stack = [(i, j)]
            seen[i][j] = True
            cells = []
            while stack:
                ci, cj = stack.pop()
                cells.append((ci, cj))
                for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    ni, nj = ci + di, cj + dj
                    if 0 <= ni < n and 0 <= nj < n and pale[ni][nj] and not seen[ni][nj]:
                        seen[ni][nj] = True
                        stack.append((ni, nj))
            area = len(cells) * step * step
            ii = [c[0] for c in cells]
            jj = [c[1] for c in cells]
            w = (max(ii) - min(ii) + 1) * step
            d = (max(jj) - min(jj) + 1) * step
            fillr = len(cells) / float((max(ii) - min(ii) + 1) * (max(jj) - min(jj) + 1))
            ccx = x0 + (min(ii) + max(ii) + 1) * 0.5 * step
            ccy = y0 + (min(jj) + max(jj) + 1) * 0.5 * step
            if area >= 150:
                print('AERIAL_CAND area=%.0f w=%.0f d=%.0f fill=%.2f at (%.0f,%.0f)' % (
                    area, w, d, fillr, ccx, ccy))
            if area < min_area or fillr < 0.50:
                continue
            if w <= 60.0 and d <= 60.0:
                if math.hypot(ccx - rxf, ccy - ryf) < 34.0 + 0.5 * max(w, d):
                    continue
                added.append({'x': round(ccx, 1), 'y': round(ccy, 1),
                              'w': round(w, 1), 'd': round(d, 1), 'area': round(area)})
                continue
            # big merged patch: tile it so each box is one building, not a block
            tile = 45.0
            i0, i1 = min(ii), max(ii)
            j0, j1 = min(jj), max(jj)
            for ti in range(i0, i1 + 1, int(tile / step)):
                for tj in range(j0, j1 + 1, int(tile / step)):
                    cnt = 0
                    tot = 0
                    for ci in range(ti, min(ti + int(tile / step), i1 + 1)):
                        for cj in range(tj, min(tj + int(tile / step), j1 + 1)):
                            tot += 1
                            if pale[ci][cj]:
                                cnt += 1
                    if tot == 0 or cnt / float(tot) < 0.74 or cnt * step * step < 320:
                        continue
                    pis = [ci for ci in range(ti, min(ti + int(tile / step), i1 + 1))
                           for cj in range(tj, min(tj + int(tile / step), j1 + 1)) if pale[ci][cj]]
                    pjs = [cj for ci in range(ti, min(ti + int(tile / step), i1 + 1))
                           for cj in range(tj, min(tj + int(tile / step), j1 + 1)) if pale[ci][cj]]
                    bx = x0 + (min(pis) + max(pis) + 1) * 0.5 * step
                    by = y0 + (min(pjs) + max(pjs) + 1) * 0.5 * step
                    bw = (max(pis) - min(pis) + 1) * step - 1.0
                    bd = (max(pjs) - min(pjs) + 1) * step - 1.0
                    if math.hypot(bx - rxf, by - ryf) < 34.0 + 0.5 * max(bw, bd):
                        continue
                    added.append({'x': round(bx, 1), 'y': round(by, 1),
                                  'w': round(bw, 1), 'd': round(bd, 1),
                                  'area': int(cnt * step * step)})
    if not added:
        return None, []
    rng = random.Random(3311)
    bm = bmesh.new()
    for a in added:
        h = rng.choice((8.5, 9.5, 11.0))
        a['height'] = h
        hx, hy = a['w'] * 0.5 - 0.4, a['d'] * 0.5 - 0.4
        cx, cy = a['x'], a['y']
        corners = [(cx - hx, cy - hy), (cx + hx, cy - hy), (cx + hx, cy + hy), (cx - hx, cy + hy)]
        base = min(dem.sample(x, y) for x, y in corners) - 1.4
        top = base + 1.4 + h
        wall_idx = rng.randrange(len(WALL_PALETTE))
        wall_mat = MI['wall_%d' % wall_idx]
        for k in range(4):
            p0, p1 = corners[k], corners[(k + 1) % 4]
            ex, ey = p1[0] - p0[0], p1[1] - p0[1]
            L = math.hypot(ex, ey) or 1.0
            nx, ny = ey / L, -ex / L
            _add_face(bm, [(p0[0], p0[1], base), (p1[0], p1[1], base),
                           (p1[0], p1[1], top), (p0[0], p0[1], top)], wall_mat, (nx, ny, 0))
        _add_face(bm, [(corners[0][0], corners[0][1], top), (corners[1][0], corners[1][1], top),
                       (corners[2][0], corners[2][1], top), (corners[3][0], corners[3][1], top)],
                  MI['roof_aerial'], (0, 0, 1))
        a['roof'] = 'flat'
    me = bpy.data.meshes.new('aerial_fill')
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new('aerial_fill', me)
    bpy.context.collection.objects.link(obj)
    apply_mats(obj, mats)
    return obj, added


def build_vegetation(data, dem, mats, index, radius, tex_dir=None):
    bm = bmesh.new()
    rng = random.Random(5150)
    sample = _aerial_sampler(tex_dir) if tex_dir else None
    count = 0
    rxf, ryf = O.RING_XY
    near = [0]

    def plant(px, py, h, allow_near=False):
        nonlocal count
        d = math.hypot(px - rxf, py - ryf)
        if d > radius:
            return
        if index.clearance((px, py)) < 1.2:
            return
        if sample is not None and _paved(sample(px, py)):
            return
        if d < 100.0:
            if not allow_near or near[0] >= 9:
                return
            near[0] += 1
        _tree(bm, px, py, dem.sample(px, py), h, rng)
        count += 1

    for x, y in data['trees']:
        plant(x, y, rng.uniform(4.5, 11.0), allow_near=True)

    for poly in data['grass']:
        xs = [p[0] for p in poly]
        ys = [p[1] for p in poly]
        for gx in _frange(min(xs), max(xs), 17.0):
            for gy in _frange(min(ys), max(ys), 17.0):
                px = gx + rng.uniform(-5.0, 5.0)
                py = gy + rng.uniform(-5.0, 5.0)
                if _point_in_poly((px, py), poly):
                    plant(px, py, rng.uniform(4.0, 9.0))

    for poly in data['woods']:
        xs = [p[0] for p in poly]
        ys = [p[1] for p in poly]
        for gx in _frange(min(xs), max(xs), 10.0):
            for gy in _frange(min(ys), max(ys), 10.0):
                px = gx + rng.uniform(-4.0, 4.0)
                py = gy + rng.uniform(-4.0, 4.0)
                if _point_in_poly((px, py), poly):
                    plant(px, py, rng.uniform(6.0, 13.0))

    # Presidio edge north of Washington St: stands of trees, not an even scatter,
    # and never on paved ground.
    cells = set()
    for b in data['buildings']:
        bx = [q[0] for q in b['pts']]
        by = [q[1] for q in b['pts']]
        for gx in _frange(min(bx) - 4.0, max(bx) + 4.0, 8.0):
            for gy in _frange(min(by) - 4.0, max(by) + 4.0, 8.0):
                cells.add((int(gx // 8), int(gy // 8)))
    for cxg in _frange(rxf - radius, rxf + radius, 46.0):
        for cyg in _frange(ryf + 24.0, ryf + radius, 46.0):
            if math.hypot(cxg - rxf, cyg - ryf) > radius * 0.92:
                continue
            if rng.random() > 0.42:
                continue
            stand = rng.randint(3, 7)
            spread = rng.uniform(7.0, 15.0)
            for _ in range(stand):
                ang = rng.uniform(0, 2 * math.pi)
                rad = spread * (rng.random() ** 0.6)
                px = cxg + math.cos(ang) * rad + rng.uniform(-3, 3)
                py = cyg + math.sin(ang) * rad + rng.uniform(-3, 3)
                if (int(px // 8), int(py // 8)) in cells:
                    continue
                if index.clearance((px, py)) < 3.5:
                    continue
                plant(px, py, rng.uniform(5.0, 13.5))

    me = bpy.data.meshes.new('vegetation')
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new('vegetation', me)
    bpy.context.collection.objects.link(obj)
    apply_mats(obj, mats)
    return obj, count


# ---------------------------------------------------------------- street props
MAX_LIGHTS = 95


def _beam(bm, a, b, r, mat, sides=6):
    ax, ay, az = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    L = math.sqrt(ax * ax + ay * ay + az * az) or 1.0
    ax, ay, az = ax / L, ay / L, az / L
    ux, uy, uz = (0.0, 0.0, 1.0) if abs(az) < 0.9 else (1.0, 0.0, 0.0)
    nx = uy * az - uz * ay
    ny = uz * ax - ux * az
    nz = ux * ay - uy * ax
    nl = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
    nx, ny, nz = nx / nl, ny / nl, nz / nl
    vx = ay * nz - az * ny
    vy = az * nx - ax * nz
    vz = ax * ny - ay * nx
    rings = []
    for p in (a, b):
        ring = []
        for i in range(sides):
            ang = 2 * math.pi * i / sides
            ca, sa = math.cos(ang) * r, math.sin(ang) * r
            ring.append(bm.verts.new((p[0] + nx * ca + vx * sa,
                                      p[1] + ny * ca + vy * sa,
                                      p[2] + nz * ca + vz * sa)))
        rings.append(ring)
    for i in range(sides):
        j = (i + 1) % sides
        f = bm.faces.new((rings[0][i], rings[0][j], rings[1][j], rings[1][i]))
        f.material_index = mat
        f.normal_update()


def _box(bm, cx, cy, cz, sx, sy, sz, mat):
    hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
    v = [bm.verts.new((cx + x * hx, cy + y * hy, cz + z * hz))
         for x, y, z in ((-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1),
                         (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1))]
    for face in ((0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4),
                 (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
        f = bm.faces.new([v[i] for i in face])
        f.material_index = mat
        f.normal_update()


def build_lamps(roads, dem, mats, index):
    """Sparse 1969 street lighting: major streets only, irregular, uneven."""
    bm = bmesh.new()
    rng = random.Random(1969)
    cands = []
    for road in roads:
        if road['cls'] not in ('primary', 'secondary', 'tertiary', 'residential'):
            continue
        pts = O.densify(road['pts'], 58.0)
        for i, p in enumerate(pts):
            if math.hypot(p[0] - O.RING_XY[0], p[1] - O.RING_XY[1]) > 430:
                continue
            side = 1.0 if (i % 2 == 0) else -1.0
            if i + 1 < len(pts):
                dx, dy = pts[i + 1][0] - p[0], pts[i + 1][1] - p[1]
            else:
                dx, dy = p[0] - pts[i - 1][0], p[1] - pts[i - 1][1]
            L = math.hypot(dx, dy) or 1.0
            nx, ny = -dy / L, dx / L
            off = road['width'] * 0.5 + 0.9 + rng.uniform(-0.5, 1.5)
            px = p[0] + nx * off * side + rng.uniform(-1.5, 1.5)
            py = p[1] + ny * off * side + rng.uniform(-1.5, 1.5)
            if index.clearance((px, py)) < 0.5:
                continue
            if math.hypot(px - O.RING_XY[0], py - O.RING_XY[1]) < 13:
                continue
            cands.append((px, py, -nx * side, -ny * side))
    kept = []
    for c in cands:
        if all(math.hypot(c[0] - k[0], c[1] - k[1]) > 38 for k in kept):
            kept.append(c)
    kept.sort(key=lambda c: math.hypot(c[0] - O.RING_XY[0], c[1] - O.RING_XY[1]))
    lights = 0
    for idx, (px, py, dx, dy) in enumerate(kept):
        z = dem.sample(px, py)
        pole_h = rng.uniform(5.6, 7.3)
        top = z + pole_h
        _cyl(bm, px, py, z, 0.105, pole_h, MI['pole'], 6)
        fx, fy = px + dx * rng.uniform(1.1, 1.8), py + dy * rng.uniform(1.1, 1.8)
        _beam(bm, (px, py, top - 0.05), (fx, fy, top + 0.12), 0.045, MI['pole'])
        _box(bm, fx, fy, top + 0.12, 0.60, 0.30, 0.10, MI['pole'])
        dead = rng.random() < 0.14
        if idx < MAX_LIGHTS and not dead:
            kelvin = rng.uniform(1800.0, 2900.0)
            lamp = bpy.data.lights.new('lamp_%d' % idx, type='SPOT')
            lamp.energy = LAMP_W * rng.uniform(0.6, 1.4)
            lamp.color = blackbody_rgb(kelvin)
            lamp.spot_size = math.radians(rng.uniform(80, 102))
            lamp.spot_blend = 0.82
            lamp.shadow_soft_size = rng.uniform(0.18, 0.34)
            ob = bpy.data.objects.new('lamp_%d' % idx, lamp)
            ob.location = (fx, fy, top - 0.02)
            bpy.context.collection.objects.link(ob)
            lights += 1
    me = bpy.data.meshes.new('lamps')
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new('lamps', me)
    bpy.context.collection.objects.link(obj)
    apply_mats(obj, mats)
    return obj, len(kept), lights


def _car(bm, cx, cy, z, ang, rng):
    ca, sa = math.cos(ang), math.sin(ang)

    def P(fwd, lat, h):
        return (cx + ca * fwd - sa * lat, cy + sa * fwd + ca * lat, z + h)

    def box(f0, f1, l0, l1, h0, h1, mat):
        corners = [P(f0, l0, h0), P(f1, l0, h0), P(f1, l1, h0), P(f0, l1, h0),
                   P(f0, l0, h1), P(f1, l0, h1), P(f1, l1, h1), P(f0, l1, h1)]
        v = [bm.verts.new(c) for c in corners]
        for face in ((0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4),
                     (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
            f = bm.faces.new([v[i] for i in face])
            f.material_index = mat
            f.normal_update()
    body_h = rng.uniform(0.62, 0.72)
    box(-2.35, 2.35, -0.92, 0.92, 0.34, 0.34 + body_h, MI['car_body'])
    box(-1.15, 1.05, -0.82, 0.82, 0.34 + body_h, 1.42, MI['car_glass'])
    box(2.30, 2.40, -0.75, 0.75, 0.55, 0.72, MI['chrome'])
    box(-2.40, -2.30, -0.75, 0.75, 0.62, 0.74, MI['taillight'])
    for fwd in (-1.55, 1.45):
        for lat in (-0.86, 0.86):
            _wheel(bm, P(fwd, lat, 0.33), ca, sa, rng)


def _wheel(bm, centre, ca, sa, rng):
    cx, cy, cz = centre
    r = 0.33
    sides = 10
    outer, inner = [], []
    for i in range(sides):
        a = 2 * math.pi * i / sides
        dz = math.sin(a) * r
        dy = math.cos(a) * r
        for lat, store in ((0.11, outer), (-0.11, inner)):
            store.append(bm.verts.new((cx - sa * lat + ca * dy * 0,
                                       cy + ca * lat, cz + dz)))
    for i in range(sides):
        j = (i + 1) % sides
        f = bm.faces.new((outer[i], outer[j], inner[j], inner[i]))
        f.material_index = MI['pole']
        f.normal_update()


def build_cars(roads, dem, mats, index):
    bm = bmesh.new()
    rng = random.Random(77)
    placed = 0
    tries = 0
    while placed < 14 and tries < 4000:
        tries += 1
        road = rng.choice(roads)
        if road['cls'] not in ('residential', 'tertiary', 'secondary', 'unclassified'):
            continue
        pts = road['pts']
        if len(pts) < 2:
            continue
        i = rng.randrange(len(pts) - 1)
        a, b = pts[i], pts[i + 1]
        t = rng.random()
        px, py = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
        d = math.hypot(px - O.RING_XY[0], py - O.RING_XY[1])
        if d > 260 or d < 18:
            continue
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy) or 1.0
        ang = math.atan2(dy, dx)
        nx, ny = -dy / L, dx / L
        off = (road['width'] * 0.5 - 1.35) * rng.choice((-1, 1))
        cx, cy = px + nx * off, py + ny * off
        _car(bm, cx, cy, dem.sample(cx, cy), ang, rng)
        placed += 1
    me = bpy.data.meshes.new('cars')
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new('cars', me)
    bpy.context.collection.objects.link(obj)
    apply_mats(obj, mats)
    return obj, placed


def build_ring_and_route(roads, dem, mats):
    z = dem.sample(*O.RING_XY)
    bpy.ops.mesh.primitive_torus_add(major_radius=11.0, minor_radius=0.85,
                                     major_segments=64, minor_segments=10,
                                     location=(O.RING_XY[0], O.RING_XY[1], z + 0.35))
    ring = bpy.context.object
    ring.name = 'ring'
    ring.data.materials.append(mats['ring_red'])
    bpy.ops.mesh.primitive_torus_add(major_radius=11.0, minor_radius=0.85,
                                     major_segments=64, minor_segments=10,
                                     location=(O.RING_XY[0], O.RING_XY[1], z + 0.10))
    halo = bpy.context.object
    halo.name = 'ring_halo'
    halo.data.materials.append(mats['ring_glow'])
    best = None
    for road in roads:
        for p in O.densify(road['pts'], 6.0):
            d = math.hypot(p[0] - O.RING_XY[0], p[1] - O.RING_XY[1])
            if best is None or d < best[0]:
                best = (d, road)
    route = None
    if best is not None:
        pts = O.densify(best[1]['pts'], 6.0)
        seg = [p for p in pts
               if math.hypot(p[0] - O.RING_XY[0], p[1] - O.RING_XY[1]) < 200]
        if len(seg) > 3:
            bm = bmesh.new()
            left, right = O.ribbon(seg, 0.7)
            vl = [bm.verts.new((p[0], p[1], dem.sample(p[0], p[1]) + 0.12)) for p in left]
            vr = [bm.verts.new((p[0], p[1], dem.sample(p[0], p[1]) + 0.12)) for p in right]
            for i in range(len(seg) - 1):
                try:
                    f = bm.faces.new((vl[i], vr[i], vr[i + 1], vl[i + 1]))
                    f.normal_update()
                    if f.normal.z < 0:
                        f.normal_flip()
                except ValueError:
                    pass
            me = bpy.data.meshes.new('route')
            bm.to_mesh(me)
            bm.free()
            route = bpy.data.objects.new('route', me)
            bpy.context.collection.objects.link(route)
            route.data.materials.append(mats['gold'])
            for poly in me.polygons:
                poly.material_index = 0
    return ring, route


# ---------------------------------------------------------------- world / light
def setup_world(scn):
    world = bpy.data.worlds.new('world')
    world.use_nodes = True
    scn.world = world
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputWorld')
    bg = nt.nodes.new('ShaderNodeBackground')
    lin = tuple(srgb_to_linear(c) for c in WORLD_HEX)
    bg.inputs['Color'].default_value = (*lin, 1)
    bg.inputs['Strength'].default_value = WORLD_STRENGTH
    nt.links.new(bg.outputs['Background'], out.inputs['Surface'])
    return world


def setup_fog():
    """Bounded fog box: a world volume would extinguish the sky and the moon."""
    if VOLUME_DENSITY <= 0:
        return None
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 170))
    fog = bpy.context.object
    fog.name = 'fog'
    fog.scale = (2400.0, 2400.0, 400.0)
    mat = bpy.data.materials.new('fog')
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    vol = nt.nodes.new('ShaderNodeVolumePrincipled')
    vol.inputs['Density'].default_value = VOLUME_DENSITY
    vol.inputs['Color'].default_value = (0.88, 0.92, 1.0, 1)
    vol.inputs['Anisotropy'].default_value = 0.35
    nt.links.new(vol.outputs['Volume'], out.inputs['Volume'])
    fog.data.materials.append(mat)
    return fog


def setup_sun(scn):
    sun = bpy.data.lights.new('moon', type='SUN')
    sun.energy = SUN_STRENGTH
    sun.angle = math.radians(SUN_ANGLE_DEG)
    sun.color = (0.55, 0.68, 1.0)
    ob = bpy.data.objects.new('moon', sun)
    el = math.radians(SUN_ELEV_DEG)
    az = math.radians(SUN_AZIM_DEG)
    pos = Vector((math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el)))
    ob.location = pos * 500
    ob.rotation_euler = (-pos).to_track_quat('-Z', 'Y').to_euler()
    bpy.context.collection.objects.link(ob)
    bounce = bpy.data.lights.new('bounce', type='AREA')
    bounce.energy = 620.0
    bounce.size = 900.0
    bounce.color = (1.0, 0.86, 0.70)
    bo = bpy.data.objects.new('bounce', bounce)
    bo.location = (0, 0, 3.0)
    bo.rotation_euler = (math.pi, 0, 0)
    bpy.context.collection.objects.link(bo)
    glow = bpy.data.lights.new('skyglow', type='SUN')
    glow.energy = 0.88
    glow.angle = math.radians(35)
    glow.color = (0.86, 0.90, 1.0)
    g = bpy.data.objects.new('skyglow', glow)
    g.location = (0, 0, 400)
    bpy.context.collection.objects.link(g)
    return ob


def setup_camera(scn, dem):
    from bpy_extras.object_utils import world_to_camera_view
    target = Vector((O.RING_XY[0], O.RING_XY[1], dem.sample(*O.RING_XY)))
    cam_data = bpy.data.cameras.new('camera')
    cam_data.sensor_fit = 'VERTICAL'
    cam_data.sensor_height = 24.0
    cam_data.lens = (24.0 * 0.5) / math.tan(math.radians(FOV_V_DEG * 0.5))
    cam_data.clip_start = 1.0
    cam_data.clip_end = 6000.0
    cam = bpy.data.objects.new('camera', cam_data)
    bpy.context.collection.objects.link(cam)
    pos = Vector((target.x, target.y - CAM_HORIZ, target.z + CAM_HEIGHT))
    cam.location = pos
    cam.rotation_euler = (target - pos).to_track_quat('-Z', 'Y').to_euler()
    scn.camera = cam
    bpy.context.view_layer.update()

    def pixel(shift_x, shift_y):
        cam_data.shift_x = shift_x
        cam_data.shift_y = shift_y
        bpy.context.view_layer.update()
        co = world_to_camera_view(scn, cam, target)
        return co.x * RES_X, (1.0 - co.y) * RES_Y

    px, py = pixel(0.0, 0.0)
    px2, py2 = pixel(0.01, 0.0)
    px3, py3 = pixel(0.0, 0.01)
    kx = (px2 - px) / 0.01 or 1e-6
    ky = (py3 - py) / 0.01 or 1e-6
    sx = (RING_PIXEL[0] - px) / kx
    sy = (RING_PIXEL[1] - py) / ky
    px, py = pixel(sx, sy)
    cam_data.shift_x, cam_data.shift_y = sx, sy
    bpy.context.view_layer.update()
    if arg('--anim', '0') == '1':
        # slow push-in: frame 1 is 1.45x further out, frame 120 is the card framing
        end_pos, end_rot = pos.copy(), cam.rotation_euler.copy()
        start_pos = target + (pos - target) * ANIM_PULLBACK
        cam.location = start_pos
        cam.rotation_euler = (target - start_pos).to_track_quat('-Z', 'Y').to_euler()
        cam.keyframe_insert('location', frame=1)
        cam.keyframe_insert('rotation_euler', frame=1)
        cam.location = end_pos
        cam.rotation_euler = end_rot
        cam.keyframe_insert('location', frame=ANIM_FRAMES)
        cam.keyframe_insert('rotation_euler', frame=ANIM_FRAMES)
        if cam.animation_data and cam.animation_data.action:
            for fc in cam.animation_data.action.fcurves:
                for kp in fc.keyframe_points:
                    kp.interpolation = 'BEZIER'
                    kp.easing = 'EASE_IN_OUT'
        scn.frame_start = 1
        scn.frame_end = ANIM_FRAMES
        scn.frame_set(ANIM_FRAMES)
    info = {'camera_location': [round(v, 2) for v in cam.location],
            'lens_mm': round(cam_data.lens, 2),
            'shift_x': round(sx, 5), 'shift_y': round(sy, 5),
            'ring_pixel': [round(px, 1), round(py, 1)],
            'camera_height_above_ring': round(cam.location.z - target.z, 1),
            'horizontal_distance': round(CAM_HORIZ, 1),
            'tilt_deg': round(math.degrees(math.atan2(CAM_HEIGHT, CAM_HORIZ)), 2)}
    return cam, info


# ---------------------------------------------------------------- grade
def setup_color(scn):
    scn.view_settings.view_transform = 'AgX'
    for look in ('AgX - Medium High Contrast', 'AgX - Base Contrast', 'None'):
        try:
            scn.view_settings.look = look
            break
        except TypeError:
            continue
    scn.view_settings.exposure = EXPOSURE
    scn.view_settings.gamma = 1.0


def setup_compositor(scn):
    scn.use_nodes = True
    nt = scn.node_tree
    nt.nodes.clear()
    rl = nt.nodes.new('CompositorNodeRLayers')
    rl.location = (-800, 0)
    glare = nt.nodes.new('CompositorNodeGlare')
    glare.location = (-560, 0)
    glare.glare_type = 'FOG_GLOW'
    glare.threshold = GLARE_THRESHOLD
    glare.mix = GLARE_MIX
    glare.size = GLARE_SIZE
    glare.quality = 'HIGH'
    cb = nt.nodes.new('CompositorNodeColorBalance')
    cb.location = (-320, 0)
    cb.correction_method = 'OFFSET_POWER_SLOPE'
    cb.offset = (-0.0010, 0.0, 0.0040)
    cb.power = (0.965, 0.965, 0.972)
    cb.slope = (1.020, 1.0, 0.990)
    lens = nt.nodes.new('CompositorNodeLensdist')
    lens.location = (-80, 0)
    for sock, val in (('Distort', -0.004), ('Dispersion', DISPERSION)):
        if sock in lens.inputs:
            lens.inputs[sock].default_value = val
    for attr, val in (('distortion', -0.004), ('dispersion', DISPERSION)):
        if hasattr(lens, attr):
            setattr(lens, attr, val)
    mask = nt.nodes.new('CompositorNodeEllipseMask')
    mask.location = (-560, -320)
    mask.width = 0.92
    mask.height = 0.92
    mask.x = 0.5
    mask.y = 0.5
    blur = nt.nodes.new('CompositorNodeBlur')
    blur.location = (-340, -320)
    blur.filter_type = 'GAUSS'
    blur.size_x = 220
    blur.size_y = 220
    mix = nt.nodes.new('CompositorNodeMixRGB')
    mix.location = (160, 0)
    mix.blend_type = 'MULTIPLY'
    mix.inputs[0].default_value = VIGNETTE
    defocus = nt.nodes.new('CompositorNodeDefocus')
    defocus.location = (400, -240)
    for attr, val in (('use_zbuffer', True), ('f_stop', 2.5), ('blur_max', 1.6),
                      ('threshold', 9.0), ('use_gamma_correction', False)):
        if hasattr(defocus, attr):
            setattr(defocus, attr, val)
    comp = nt.nodes.new('CompositorNodeComposite')
    comp.location = (620, 0)
    nt.links.new(rl.outputs['Image'], glare.inputs['Image'])
    nt.links.new(glare.outputs['Image'], cb.inputs['Image'])
    nt.links.new(cb.outputs['Image'], lens.inputs['Image'])
    nt.links.new(mask.outputs['Mask'], blur.inputs['Image'])
    nt.links.new(lens.outputs['Image'], mix.inputs[1])
    nt.links.new(blur.outputs['Image'], mix.inputs[2])
    nt.links.new(mix.outputs[0], defocus.inputs['Image'])
    nt.links.new(defocus.outputs['Image'], comp.inputs['Image'])


def setup_cycles(scn):
    scn.render.engine = 'CYCLES'
    cy = scn.cycles
    cy.device = 'CPU'
    cy.samples = SAMPLES
    cy.use_adaptive_sampling = True
    cy.adaptive_threshold = 0.02
    cy.use_denoising = True
    cy.denoiser = 'OPENIMAGEDENOISE'
    cy.denoising_input_passes = 'RGB_ALBEDO_NORMAL'
    cy.denoising_prefilter = 'ACCURATE'
    cy.max_bounces = 8
    cy.diffuse_bounces = 3
    cy.glossy_bounces = 3
    cy.transmission_bounces = 2
    cy.volume_bounces = 1
    cy.transparent_max_bounces = 4
    cy.sample_clamp_indirect = INDIRECT_CLAMP
    cy.caustics_reflective = False
    cy.caustics_refractive = False
    cy.use_light_tree = True
    scn.render.image_settings.file_format = 'PNG'
    scn.render.image_settings.color_mode = 'RGB'
    scn.render.image_settings.color_depth = '8'
    scn.render.film_transparent = False
    scn.render.use_persistent_data = False


# ---------------------------------------------------------------- main
def arg(name, default=None):
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    if name in argv:
        i = argv.index(name)
        if i + 1 < len(argv):
            return argv[i + 1]
    return default


def main():
    osm_path = arg('--osm', 'data/osm_900m.json')
    dem_dir = arg('--dem', 'data/dem')
    tex_dir = arg('--tex', 'data/tex')
    out = arg('--out', '/tmp/cart51.blend')
    radius = float(arg('--radius', 900))
    global SAMPLES
    SAMPLES = int(arg('--samples', SAMPLES))

    clear_scene()
    scn = bpy.context.scene
    data = O.load_osm(osm_path)
    dem = O.DEM(dem_dir)
    mats = build_materials(tex_dir)
    index = SegIndex()

    build_terrain(dem, mats)
    roads_obj, road_quads = build_roads(data['roads'], dem, mats, index)
    walk_obj, walk_quads = build_sidewalks(data['roads'], dem, mats, index)
    park_obj, park_count = build_parks(data, dem, mats, index)
    city, bstats = build_buildings(data['buildings'], dem, mats, index, radius)
    fill_obj, fill_list = build_aerial_fill(data, dem, mats, index, tex_dir)
    for a in fill_list:
        print('AERIAL_FILL %s' % a)
    veg, tree_count = build_vegetation(data, dem, mats, index, radius, tex_dir=tex_dir)
    lamps, lamp_count, light_count = build_lamps(data['roads'], dem, mats, index)
    cars, car_count = build_cars(data['roads'], dem, mats, index)
    build_ring_and_route(data['roads'], dem, mats)
    setup_world(scn)
    setup_fog()
    setup_sun(scn)
    cam, cam_info = setup_camera(scn, dem)
    setup_color(scn)
    setup_compositor(scn)
    setup_cycles(scn)

    # Pack every image and store absolute paths: a saved .blend with relative
    # texture paths renders the magenta missing-image placeholder in CI.
    bpy.context.preferences.filepaths.use_relative_paths = False
    for img in bpy.data.images:
        if img.source == 'FILE' and not img.packed_file:
            try:
                img.pack()
            except RuntimeError:
                pass
    bpy.ops.wm.save_as_mainfile(filepath=out)
    import json as _json
    stats = {'osm_buildings': len(data['buildings']), 'roads': len(data['roads']),
             'road_quads': road_quads, 'sidewalk_quads': walk_quads,
             'trees': tree_count, 'lamps': lamp_count, 'lights': light_count,
             'cars': car_count, 'parks': park_count, 'objects': len(bpy.data.objects),
             'materials': len(bpy.data.materials), 'samples': SAMPLES,
             'camera': cam_info}
    stats.update(bstats)
    print('STATS ' + _json.dumps(stats))


if __name__ == '__main__':
    main()
