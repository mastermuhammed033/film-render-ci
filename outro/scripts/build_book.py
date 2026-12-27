"""Build the CLOSED FILES outro: an antique leather case-file book on a dark desk.

Shot 28 - 149 frames at 24 fps, 1440x810. The book lies open with the composite
drawing on the right page, the camera pulls back, pushes into the drawing, then
the cover swings shut and the channel name bleeds through the leather while the
credit block comes up.

Run:  blender -b --python build_book.py -- --out /tmp/outro.blend --res 1440
"""
import argparse
import math
import os
import sys

import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, 'data')

# --- book dimensions (metres) -------------------------------------------------
PAGE_W = 0.155          # one page, gutter to fore edge
PAGE_H = 0.235
BLOCK_T = 0.013         # page block thickness of one half
COVER_T = 0.003
OVERHANG = 0.003        # the cover stands proud of the block
HINGE_Z = 0.016         # the hinge sits on top of the left block
OPEN_LIFT = 0.055       # radians the right half is lifted off the desk


def arg(name, default=None):
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    if name in argv:
        i = argv.index(name)
        if i + 1 < len(argv):
            return argv[i + 1]
    return default


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scn = bpy.context.scene
    scn.unit_settings.system = 'METRIC'
    scn.unit_settings.scale_length = 1.0
    return scn


# ----------------------------------------------------------------------------
# mesh helpers
# ----------------------------------------------------------------------------

def mesh_from(name, verts, faces, uvs=None, smooth=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    if uvs is not None:
        lay = me.uv_layers.new(name='UVMap')
        for poly in me.polygons:
            for li in poly.loop_indices:
                vi = me.loops[li].vertex_index
                lay.data[li].uv = uvs[vi]
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    return ob


def rounded_slab(name, w, h, t, z0, bevel=0.0016, segs=5, center=(0, 0), bow=0.0,
                 bow_axis='x'):
    """A slab with rounded edges: a box that gets bevelled, then gently bowed."""
    verts, faces = [], []
    hw, hh = w / 2, h / 2
    for z in (z0, z0 + t):
        for sy in (-1, 1):
            for sx in (-1, 1):
                verts.append((center[0] + sx * hw, center[1] + sy * hh, z))
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 2, 6, 4),
             (1, 5, 7, 3), (0, 4, 5, 1), (2, 3, 7, 6)]
    ob = mesh_from(name, verts, faces, smooth=True)
    m = ob.modifiers.new('bevel', 'BEVEL')
    m.width = bevel
    m.segments = segs
    m.limit_method = 'ANGLE'
    if bow:
        # subdivide first so the bow has something to bend
        s = ob.modifiers.new('sub', 'SUBSURF')
        s.levels = 3
        s.render_levels = 3
        tex = bpy.data.textures.new(name + '_bow', 'BLEND')
        tex.use_flip = bow_axis == 'x'
        d = ob.modifiers.new('bow', 'DISPLACE')
        d.texture = tex
        d.texture_coords = 'LOCAL'
        d.strength = bow
        d.mid_level = 0.5
    return ob


def page_surface(name, side, uvs_tex=True):
    """The visible face of an open page, curving up out of the gutter."""
    nu, nv = 150, 110
    verts, faces, uvs = [], [], []
    for i in range(nu + 1):
        u = i / nu
        for j in range(nv + 1):
            v = j / nv
            x = side * u * PAGE_W
            y = (v - 0.5) * PAGE_H
            rise = 0.0058 * (1.0 - math.exp(-(u * PAGE_W) / 0.016)) + 0.0018 * u * u
            dome = 0.0009 * (1.0 - (2 * v - 1) ** 2)
            wave = 0.00028 * math.sin(v * 8.5 + u * 3.0) + 0.00016 * math.sin(u * 11.0 + 1.7)
            verts.append((x, y, rise + dome + wave))
            uvs.append((1.0 - u if side < 0 else u, v) if uvs_tex else (u, v))
    for i in range(nu):
        for j in range(nv):
            a = i * (nv + 1) + j
            b = a + nv + 1
            faces.append((a, b, b + 1, a + 1))
    return mesh_from(name, verts, faces, uvs=uvs)


def box_mesh(name, sx, sy, sz, center=(0, 0, 0)):
    cx, cy, cz = center
    v = []
    for z in (-1, 1):
        for y in (-1, 1):
            for x in (-1, 1):
                v.append((cx + x * sx / 2, cy + y * sy / 2, cz + z * sz / 2))
    f = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 2, 6, 4), (1, 5, 7, 3), (0, 4, 5, 1), (2, 3, 7, 6)]
    return mesh_from(name, v, f)


def frame_mesh(name, w, h, band, t, z0, center=(0, 0)):
    """A raised leather panel border: four thin bars."""
    cx, cy = center
    hw, hh = w / 2, h / 2
    parts = []
    for sx in (-1, 1):
        parts.append(box_mesh(name + '_v%d' % sx, band, h, t,
                              (cx + sx * (hw - band / 2), cy, z0 + t / 2)))
    for sy in (-1, 1):
        parts.append(box_mesh(name + '_h%d' % sy, w - 2 * band, band, t,
                              (cx, cy + sy * (hh - band / 2), z0 + t / 2)))
    for p in parts:
        m = p.modifiers.new('bevel', 'BEVEL')
        m.width = 0.0006
        m.segments = 3
    return parts


# ----------------------------------------------------------------------------
# materials
# ----------------------------------------------------------------------------

def img_node(nt, path, non_color=False, interp='Linear'):
    tex = nt.nodes.new('ShaderNodeTexImage')
    tex.image = bpy.data.images.load(path)
    tex.interpolation = interp
    if non_color:
        tex.image.colorspace_settings.name = 'Non-Color'
    return tex


def leather4k():
    """A photographed cracked hide dropped in from the outside, if present."""
    d = os.path.join(DATA, 'leather4k')
    files = {}
    for key, names in (('color', ('color', 'diffuse', 'albedo', 'basecolor')),
                       ('normal', ('normal', 'nor_gl', 'nrm')),
                       ('rough', ('roughness', 'rough')),
                       ('disp', ('disp', 'displacement', 'height'))):
        for n in names:
            for ext in ('.jpg', '.png', '.jpeg'):
                p = os.path.join(d, (key if os.path.exists(os.path.join(d, key + ext)) else n) + ext)
                if os.path.exists(p):
                    files[key] = p
                    break
            if key in files:
                break
    return files if 'color' in files else None


def leather_material(name='leather'):
    """Old calf: a fine pebbled grain, a crack network, stains and worn edges."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    coord = nt.nodes.new('ShaderNodeTexCoord')
    obj = coord.outputs['Object']

    shot = leather4k()
    if shot:
        # a real hide: 25 cm of texture across, so the cracks read at book scale
        mp = nt.nodes.new('ShaderNodeMapping')
        mp.inputs['Scale'].default_value = (6.0, 6.0, 6.0)
        nt.links.new(obj, mp.inputs['Vector'])
        col = img_node(nt, shot['color'])
        nt.links.new(mp.outputs['Vector'], col.inputs['Vector'])
        hue = nt.nodes.new('ShaderNodeHueSaturation')
        hue.inputs['Saturation'].default_value = 0.55
        hue.inputs['Value'].default_value = 0.62
        nt.links.new(col.outputs['Color'], hue.inputs['Color'])
        tone = nt.nodes.new('ShaderNodeMixRGB')
        tone.blend_type = 'MULTIPLY'
        tone.inputs['Fac'].default_value = 0.85
        tone.inputs['Color2'].default_value = (0.80, 0.78, 0.58, 1)
        nt.links.new(hue.outputs['Color'], tone.inputs['Color1'])
        if 'normal' in shot:
            nm = img_node(nt, shot['normal'], non_color=True)
            nt.links.new(mp.outputs['Vector'], nm.inputs['Vector'])
            nmap = nt.nodes.new('ShaderNodeNormalMap')
            nmap.inputs['Strength'].default_value = 0.85
            nt.links.new(nm.outputs['Color'], nmap.inputs['Color'])
            nt.links.new(nmap.outputs['Normal'], bsdf.inputs['Normal'])
            if 'disp' in shot:
                dsp = img_node(nt, shot['disp'], non_color=True)
                nt.links.new(mp.outputs['Vector'], dsp.inputs['Vector'])
                dbump = nt.nodes.new('ShaderNodeBump')
                dbump.inputs['Strength'].default_value = 0.35
                dbump.inputs['Distance'].default_value = 0.0007
                nt.links.new(dsp.outputs['Color'], dbump.inputs['Height'])
                nt.links.new(nmap.outputs['Normal'], dbump.inputs['Normal'])
                nt.links.new(dbump.outputs['Normal'], bsdf.inputs['Normal'])
        if 'rough' in shot:
            rgh = img_node(nt, shot['rough'], non_color=True)
            nt.links.new(mp.outputs['Vector'], rgh.inputs['Vector'])
            rmap = nt.nodes.new('ShaderNodeMapRange')
            rmap.inputs['To Min'].default_value = 0.62
            rmap.inputs['To Max'].default_value = 0.86
            nt.links.new(rgh.outputs['Color'], rmap.inputs['Value'])
            nt.links.new(rmap.outputs['Result'], bsdf.inputs['Roughness'])
        else:
            bsdf.inputs['Roughness'].default_value = 0.58
        sep = nt.nodes.new('ShaderNodeSeparateXYZ')
        nt.links.new(obj, sep.inputs['Vector'])
        dy = nt.nodes.new('ShaderNodeMath')
        dy.operation = 'SUBTRACT'
        dy.inputs[1].default_value = 0.026
        nt.links.new(sep.outputs['Y'], dy.inputs[0])
        ady = nt.nodes.new('ShaderNodeMath')
        ady.operation = 'ABSOLUTE'
        nt.links.new(dy.outputs['Value'], ady.inputs[0])
        fall = nt.nodes.new('ShaderNodeMapRange')
        fall.interpolation_type = 'SMOOTHSTEP'
        fall.inputs['From Min'].default_value = 0.010
        fall.inputs['From Max'].default_value = 0.125
        fall.inputs['To Min'].default_value = 0.0
        fall.inputs['To Max'].default_value = 0.60
        nt.links.new(ady.outputs['Value'], fall.inputs['Value'])
        dark = nt.nodes.new('ShaderNodeMixRGB')
        dark.blend_type = 'MULTIPLY'
        dark.inputs['Color2'].default_value = (0.26, 0.22, 0.18, 1)
        nt.links.new(tone.outputs['Color'], dark.inputs['Color1'])
        nt.links.new(fall.outputs['Result'], dark.inputs['Fac'])
        nt.links.new(dark.outputs['Color'], bsdf.inputs['Base Color'])
        bsdf.inputs['Coat Weight'].default_value = 0.12
        bsdf.inputs['Coat Roughness'].default_value = 0.32
        bsdf.inputs['Specular IOR Level'].default_value = 0.42
        nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
        print('LEATHER4K %s' % shot['color'])
        return mat

    # 1. the pebbled grain of the hide
    pebble = nt.nodes.new('ShaderNodeTexVoronoi')
    pebble.feature = 'F1'
    pebble.inputs['Scale'].default_value = 620.0
    pebble.inputs['Randomness'].default_value = 0.85
    nt.links.new(obj, pebble.inputs['Vector'])
    peb_ramp = nt.nodes.new('ShaderNodeValToRGB')
    peb_ramp.color_ramp.elements[0].position = 0.0
    peb_ramp.color_ramp.elements[0].color = (0, 0, 0, 1)
    peb_ramp.color_ramp.elements[1].position = 0.35
    peb_ramp.color_ramp.elements[1].color = (1, 1, 1, 1)
    nt.links.new(pebble.outputs['Distance'], peb_ramp.inputs['Fac'])

    # 2. the crack network, a few millimetres apart, darker and deeper
    crack = nt.nodes.new('ShaderNodeTexVoronoi')
    crack.feature = 'DISTANCE_TO_EDGE'
    crack.inputs['Scale'].default_value = 330.0
    crack.inputs['Randomness'].default_value = 1.0
    nt.links.new(obj, crack.inputs['Vector'])
    cr_ramp = nt.nodes.new('ShaderNodeValToRGB')
    cr_ramp.color_ramp.elements[0].position = 0.0
    cr_ramp.color_ramp.elements[0].color = (0, 0, 0, 1)
    cr_ramp.color_ramp.elements[1].position = 0.012
    cr_ramp.color_ramp.elements[1].color = (1, 1, 1, 1)
    nt.links.new(crack.outputs['Distance'], cr_ramp.inputs['Fac'])
    # only part of the surface is crazed
    cr_mask = nt.nodes.new('ShaderNodeTexNoise')
    cr_mask.inputs['Scale'].default_value = 9.0
    cr_mask.inputs['Detail'].default_value = 4.0
    nt.links.new(obj, cr_mask.inputs['Vector'])
    cr_mask_r = nt.nodes.new('ShaderNodeValToRGB')
    cr_mask_r.color_ramp.elements[0].position = 0.40
    cr_mask_r.color_ramp.elements[0].color = (0, 0, 0, 1)
    cr_mask_r.color_ramp.elements[1].position = 0.62
    cr_mask_r.color_ramp.elements[1].color = (1, 1, 1, 1)
    nt.links.new(cr_mask.outputs['Fac'], cr_mask_r.inputs['Fac'])
    cr_mult = nt.nodes.new('ShaderNodeMath')
    cr_mult.operation = 'MULTIPLY'
    nt.links.new(cr_ramp.outputs['Color'], cr_mult.inputs[0])
    nt.links.new(cr_mask_r.outputs['Color'], cr_mult.inputs[1])

    # 3. colour: warm brown, lighter on the grain, dark in the cracks and stains
    hide = img_node(nt, os.path.join(DATA, 'leather', 'crack_color.jpg'))
    hide_map = nt.nodes.new('ShaderNodeMapping')
    hide_map.inputs['Scale'].default_value = (1.9, 1.9, 1.9)
    nt.links.new(obj, hide_map.inputs['Vector'])
    nt.links.new(hide_map.outputs['Vector'], hide.inputs['Vector'])
    hide_bw = nt.nodes.new('ShaderNodeHueSaturation')
    hide_bw.inputs['Saturation'].default_value = 0.15
    nt.links.new(hide.outputs['Color'], hide_bw.inputs['Color'])
    st_ramp = nt.nodes.new('ShaderNodeMapRange')
    st_ramp.inputs['From Min'].default_value = 0.05
    st_ramp.inputs['From Max'].default_value = 0.30
    st_ramp.inputs['To Min'].default_value = 0.58
    st_ramp.inputs['To Max'].default_value = 1.0
    nt.links.new(hide_bw.outputs['Color'], st_ramp.inputs['Value'])

    base = nt.nodes.new('ShaderNodeRGB')
    base.outputs['Color'].default_value = (0.225, 0.140, 0.080, 1)
    tone = nt.nodes.new('ShaderNodeMixRGB')
    tone.blend_type = 'MULTIPLY'
    tone.inputs['Fac'].default_value = 1.0
    nt.links.new(base.outputs['Color'], tone.inputs['Color1'])
    nt.links.new(st_ramp.outputs['Result'], tone.inputs['Color2'])

    grain_mix = nt.nodes.new('ShaderNodeMixRGB')
    grain_mix.blend_type = 'MULTIPLY'
    grain_mix.inputs['Fac'].default_value = 0.22
    nt.links.new(tone.outputs['Color'], grain_mix.inputs['Color1'])
    nt.links.new(peb_ramp.outputs['Color'], grain_mix.inputs['Color2'])

    crack_mix = nt.nodes.new('ShaderNodeMixRGB')
    crack_mix.blend_type = 'MULTIPLY'
    crack_mix.inputs['Fac'].default_value = 1.0
    crack_mix.inputs['Color2'].default_value = (0.10, 0.09, 0.08, 1)
    nt.links.new(grain_mix.outputs['Color'], crack_mix.inputs['Color1'])
    nt.links.new(cr_mult.outputs['Value'], crack_mix.inputs['Fac'])

    # 4. edges rubbed lighter and glossier
    geo = nt.nodes.new('ShaderNodeNewGeometry')
    edge = nt.nodes.new('ShaderNodeValToRGB')
    edge.color_ramp.elements[0].position = 0.50
    edge.color_ramp.elements[0].color = (0, 0, 0, 1)
    edge.color_ramp.elements[1].position = 0.57
    edge.color_ramp.elements[1].color = (1, 1, 1, 1)
    nt.links.new(geo.outputs['Pointiness'], edge.inputs['Fac'])
    emix = nt.nodes.new('ShaderNodeMixRGB')
    emix.blend_type = 'MIX'
    emix.inputs['Color2'].default_value = (0.34, 0.23, 0.14, 1)
    nt.links.new(crack_mix.outputs['Color'], emix.inputs['Color1'])
    nt.links.new(edge.outputs['Color'], emix.inputs['Fac'])

    # relief: grain on top of the crack grooves
    b_crack = nt.nodes.new('ShaderNodeBump')
    b_crack.inputs['Strength'].default_value = 0.85
    b_crack.inputs['Distance'].default_value = 0.00040
    nt.links.new(cr_mult.outputs['Value'], b_crack.inputs['Height'])
    b_peb = nt.nodes.new('ShaderNodeBump')
    b_peb.inputs['Strength'].default_value = 0.75
    b_peb.inputs['Distance'].default_value = 0.00034
    nt.links.new(peb_ramp.outputs['Color'], b_peb.inputs['Height'])
    nt.links.new(b_crack.outputs['Normal'], b_peb.inputs['Normal'])

    rough = nt.nodes.new('ShaderNodeMapRange')
    rough.inputs['To Min'].default_value = 0.74
    rough.inputs['To Max'].default_value = 0.56
    nt.links.new(peb_ramp.outputs['Color'], rough.inputs['Value'])
    rgloss = nt.nodes.new('ShaderNodeMapRange')
    rgloss.inputs['To Min'].default_value = 0.22
    rgloss.inputs['To Max'].default_value = 0.0
    nt.links.new(edge.outputs['Color'], rgloss.inputs['Value'])
    radd = nt.nodes.new('ShaderNodeMath')
    radd.operation = 'SUBTRACT'
    nt.links.new(rough.outputs['Result'], radd.inputs[0])
    nt.links.new(rgloss.outputs['Result'], radd.inputs[1])

    nt.links.new(emix.outputs['Color'], bsdf.inputs['Base Color'])
    nt.links.new(radd.outputs['Value'], bsdf.inputs['Roughness'])
    nt.links.new(b_peb.outputs['Normal'], bsdf.inputs['Normal'])
    bsdf.inputs['Coat Weight'].default_value = 0.12
    bsdf.inputs['Coat Roughness'].default_value = 0.30
    bsdf.inputs['Specular IOR Level'].default_value = 0.45
    nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    return mat


def paper_material(name, color_path, bump_path):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    col = img_node(nt, color_path)
    bsdf.inputs['Roughness'].default_value = 0.68
    bsdf.inputs['Specular IOR Level'].default_value = 0.30
    bsdf.inputs['Sheen Weight'].default_value = 0.20
    bsdf.inputs['Sheen Roughness'].default_value = 0.55
    bumpimg = img_node(nt, bump_path, non_color=True)
    bump = nt.nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.55
    bump.inputs['Distance'].default_value = 0.0011
    nt.links.new(bumpimg.outputs['Color'], bump.inputs['Height'])
    coord = nt.nodes.new('ShaderNodeTexCoord')
    fib = nt.nodes.new('ShaderNodeTexNoise')
    fib.inputs['Scale'].default_value = 2400.0
    fib.inputs['Detail'].default_value = 6.0
    fib.inputs['Roughness'].default_value = 0.75
    nt.links.new(coord.outputs['UV'], fib.inputs['Vector'])
    fbump = nt.nodes.new('ShaderNodeBump')
    fbump.inputs['Strength'].default_value = 0.30
    fbump.inputs['Distance'].default_value = 0.00025
    nt.links.new(fib.outputs['Fac'], fbump.inputs['Height'])
    nt.links.new(bump.outputs['Normal'], fbump.inputs['Normal'])
    nt.links.new(fbump.outputs['Normal'], bsdf.inputs['Normal'])
    nt.links.new(col.outputs['Color'], bsdf.inputs['Base Color'])
    nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    return mat


def edge_material():
    """The fore edge of the page block: hundreds of paper edges, seen as lines."""
    mat = bpy.data.materials.new('paper_edge')
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    coord = nt.nodes.new('ShaderNodeTexCoord')
    wave = nt.nodes.new('ShaderNodeTexWave')
    wave.wave_type = 'BANDS'
    wave.bands_direction = 'Z'
    wave.inputs['Scale'].default_value = 240.0
    wave.inputs['Distortion'].default_value = 8.0
    wave.inputs['Detail'].default_value = 3.0
    nt.links.new(coord.outputs['Object'], wave.inputs['Vector'])
    ramp = nt.nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].color = (0.16, 0.13, 0.09, 1)
    ramp.color_ramp.elements[1].color = (0.46, 0.40, 0.30, 1)
    nt.links.new(wave.outputs['Fac'], ramp.inputs['Fac'])
    bump = nt.nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.5
    bump.inputs['Distance'].default_value = 0.0003
    nt.links.new(wave.outputs['Fac'], bump.inputs['Height'])
    nt.links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    nt.links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = 0.80
    nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    return mat


def thread_material():
    mat = bpy.data.materials.new('thread')
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes['Principled BSDF']
    bsdf.inputs['Base Color'].default_value = (0.13, 0.10, 0.07, 1)
    bsdf.inputs['Roughness'].default_value = 0.84
    bsdf.inputs['Sheen Weight'].default_value = 0.45
    return mat


def blood_material():
    """The name, bled into the leather: dark crimson, wet, unevenly soaked."""
    mat = bpy.data.materials.new('blood')
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    col = img_node(nt, os.path.join(DATA, 'title_color.png'))
    alpha = img_node(nt, os.path.join(DATA, 'title_alpha.png'), non_color=True)
    core = img_node(nt, os.path.join(DATA, 'title_core.png'), non_color=True)

    noise = nt.nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 22.0
    noise.inputs['Detail'].default_value = 5.0
    coord = nt.nodes.new('ShaderNodeTexCoord')
    nt.links.new(coord.outputs['UV'], noise.inputs['Vector'])
    soak = nt.nodes.new('ShaderNodeMapRange')
    soak.inputs['From Min'].default_value = 0.30
    soak.inputs['From Max'].default_value = 0.72
    soak.inputs['To Min'].default_value = 0.82
    soak.inputs['To Max'].default_value = 1.0
    nt.links.new(noise.outputs['Fac'], soak.inputs['Value'])
    mul = nt.nodes.new('ShaderNodeMath')
    mul.operation = 'MULTIPLY'
    nt.links.new(alpha.outputs['Color'], mul.inputs[0])
    nt.links.new(soak.outputs['Result'], mul.inputs[1])
    gain = nt.nodes.new('ShaderNodeMath')
    gain.operation = 'MULTIPLY'
    gain.name = 'bleed'
    gain.inputs[1].default_value = 0.0
    nt.links.new(mul.outputs['Value'], gain.inputs[0])

    mix = nt.nodes.new('ShaderNodeMixShader')
    trans = nt.nodes.new('ShaderNodeBsdfTransparent')
    nt.links.new(gain.outputs['Value'], mix.inputs['Fac'])
    nt.links.new(trans.outputs['BSDF'], mix.inputs[1])
    nt.links.new(bsdf.outputs['BSDF'], mix.inputs[2])

    bump = nt.nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.10
    bump.inputs['Distance'].default_value = 0.00015
    nt.links.new(core.outputs['Color'], bump.inputs['Height'])

    nt.links.new(col.outputs['Color'], bsdf.inputs['Base Color'])
    nt.links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    bsdf.inputs['Emission Color'].default_value = (0.62, 0.026, 0.020, 1)
    bsdf.inputs['Emission Strength'].default_value = 0.42
    bsdf.inputs['Roughness'].default_value = 0.10
    bsdf.inputs['Coat Weight'].default_value = 0.95
    bsdf.inputs['Coat Roughness'].default_value = 0.05
    bsdf.inputs['Specular IOR Level'].default_value = 0.6
    nt.links.new(mix.outputs['Shader'], out.inputs['Surface'])
    return mat


def stain_material():
    """The wet halo the blood leaves in the leather around the letters."""
    mat = bpy.data.materials.new('blood_stain')
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    alpha = img_node(nt, os.path.join(DATA, 'title_stain.png'), non_color=True)
    gain = nt.nodes.new('ShaderNodeMath')
    gain.operation = 'MULTIPLY'
    gain.name = 'bleed'
    gain.inputs[1].default_value = 0.0
    nt.links.new(alpha.outputs['Color'], gain.inputs[0])
    mix = nt.nodes.new('ShaderNodeMixShader')
    trans = nt.nodes.new('ShaderNodeBsdfTransparent')
    nt.links.new(gain.outputs['Value'], mix.inputs['Fac'])
    nt.links.new(trans.outputs['BSDF'], mix.inputs[1])
    nt.links.new(bsdf.outputs['BSDF'], mix.inputs[2])
    bsdf.inputs['Base Color'].default_value = (0.020, 0.008, 0.007, 1)
    bsdf.inputs['Roughness'].default_value = 0.30
    nt.links.new(mix.outputs['Shader'], out.inputs['Surface'])
    return mat


def wood_material():
    mat = bpy.data.materials.new('desk')
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    coord = nt.nodes.new('ShaderNodeTexCoord')
    mapping = nt.nodes.new('ShaderNodeMapping')
    mapping.inputs['Scale'].default_value = (3.4, 3.4, 3.4)
    nt.links.new(coord.outputs['Object'], mapping.inputs['Vector'])
    col = img_node(nt, os.path.join(DATA, 'wood', 'wood_color.jpg'))
    rough = img_node(nt, os.path.join(DATA, 'wood', 'wood_rough.jpg'), non_color=True)
    nrm = img_node(nt, os.path.join(DATA, 'wood', 'wood_normal.jpg'), non_color=True)
    for n in (col, rough, nrm):
        nt.links.new(mapping.outputs['Vector'], n.inputs['Vector'])
    dark = nt.nodes.new('ShaderNodeMixRGB')
    dark.blend_type = 'MULTIPLY'
    dark.inputs['Fac'].default_value = 1.0
    dark.inputs['Color2'].default_value = (0.085, 0.070, 0.058, 1)
    nt.links.new(col.outputs['Color'], dark.inputs['Color1'])
    nmap = nt.nodes.new('ShaderNodeNormalMap')
    nmap.inputs['Strength'].default_value = 1.0
    nt.links.new(nrm.outputs['Color'], nmap.inputs['Color'])
    nt.links.new(dark.outputs['Color'], bsdf.inputs['Base Color'])
    nt.links.new(rough.outputs['Color'], bsdf.inputs['Roughness'])
    nt.links.new(nmap.outputs['Normal'], bsdf.inputs['Normal'])
    bsdf.inputs['Specular IOR Level'].default_value = 0.35
    nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    return mat


# ----------------------------------------------------------------------------
# scene
# ----------------------------------------------------------------------------

def build_desk(mat):
    me = bpy.data.meshes.new('desk')
    s = 2.5
    me.from_pydata([(-s, -s, 0), (s, -s, 0), (s, s, 0), (-s, s, 0)], [], [(0, 1, 2, 3)])
    me.update()
    ob = bpy.data.objects.new('desk', me)
    bpy.context.collection.objects.link(ob)
    ob.data.materials.append(mat)
    return ob


def build_spine(mat):
    """The rounded back of the book, resting under the gutter."""
    seg = 48
    r = 0.0075
    verts, faces = [], []
    y0, y1 = -PAGE_H / 2 - OVERHANG, PAGE_H / 2 + OVERHANG
    for i in range(seg + 1):
        a = math.pi + math.pi * i / seg
        verts.append((r * math.cos(a), y0, r + r * math.sin(a)))
        verts.append((r * math.cos(a), y1, r + r * math.sin(a)))
    for i in range(seg):
        a = i * 2
        faces.append((a, a + 1, a + 3, a + 2))
    ob = mesh_from('spine', verts, faces, smooth=True)
    ob.data.materials.append(mat)
    return ob


def page_rise(x):
    u = abs(x) / PAGE_W
    return 0.0058 * (1.0 - math.exp(-(u * PAGE_W) / 0.016)) + 0.0018 * u * u


def build_stitches(mat):
    """Thread stitches crossing the gutter valley every 25 mm."""
    objs = []
    n = 9
    for k in range(n):
        y = -PAGE_H / 2 + 0.022 + k * (PAGE_H - 0.044) / (n - 1)
        cu = bpy.data.curves.new('stitch%d' % k, 'CURVE')
        cu.dimensions = '3D'
        cu.bevel_depth = 0.00034
        cu.bevel_resolution = 3
        sp = cu.splines.new('POLY')
        xs = [-0.0075, -0.004, -0.0015, 0.0015, 0.004, 0.0075]
        sp.points.add(len(xs) - 1)
        for p, x in zip(sp.points, xs):
            lift = 0.0005 if abs(x) < 0.004 else 0.00075
            p.co = (x, y, HINGE_Z + page_rise(x) + lift, 1)
        ob = bpy.data.objects.new('stitch%d' % k, cu)
        bpy.context.collection.objects.link(ob)
        ob.data.materials.append(mat)
        objs.append(ob)
    return objs


def build_book():
    leather = leather_material()
    edge = edge_material()
    thread = thread_material()
    blood = blood_material()

    cov_w = PAGE_W + OVERHANG
    cov_h = PAGE_H + 2 * OVERHANG
    blk_w = PAGE_W - 0.0015
    blk_h = PAGE_H - 0.0015

    # --- left half: back cover, block, open page ---------------------------
    back = rounded_slab('back_cover', cov_w, cov_h, COVER_T, 0.0,
                        center=(-cov_w / 2, 0), bevel=0.0018, segs=6)
    back.data.materials.append(leather)
    blk_l = box_mesh('block_left', blk_w, blk_h, BLOCK_T,
                     (-blk_w / 2 - 0.0008, 0, COVER_T + BLOCK_T / 2))
    blk_l.data.materials.append(edge)
    page_l = page_surface('page_left', -1)
    page_l.location = (0, 0, HINGE_Z)
    page_l.data.materials.append(
        paper_material('paper_left', os.path.join(DATA, 'page_left_color.png'),
                       os.path.join(DATA, 'page_left_bump.png')))

    # --- right half: everything hangs off the hinge ------------------------
    hinge = bpy.data.objects.new('hinge', None)
    hinge.empty_display_size = 0.03
    hinge.location = (0, 0, HINGE_Z)
    bpy.context.collection.objects.link(hinge)

    front = rounded_slab('front_cover', cov_w, cov_h, COVER_T, -(BLOCK_T + COVER_T),
                         center=(cov_w / 2, 0), bevel=0.0018, segs=6)
    front.data.materials.append(leather)
    blk_r = box_mesh('block_right', blk_w, blk_h, BLOCK_T,
                     (blk_w / 2 + 0.0008, 0, -BLOCK_T / 2))
    blk_r.data.materials.append(edge)
    page_r = page_surface('page_right', 1)
    page_r.data.materials.append(
        paper_material('paper_right', os.path.join(DATA, 'page_right_color.png'),
                       os.path.join(DATA, 'page_right_bump.png')))

    # the raised panel border on the cover, and the place the name bleeds in
    frame = frame_mesh('cover_frame', cov_w - 0.024, cov_h - 0.024, 0.0055, 0.0005,
                       -(BLOCK_T + COVER_T) - 0.0005, center=(cov_w / 2, 0))
    for f in frame:
        f.data.materials.append(leather)

    stain = None
    decal = plane_mesh('title_decal', 0.142, 0.0444,
                       center=(cov_w / 2, 0.030), z=-(BLOCK_T + COVER_T) - 0.00035)
    decal.data.materials.append(blood)

    for ob in [front, blk_r, page_r, decal] + frame:
        ob.parent = hinge

    build_spine(leather)
    build_stitches(thread)
    return hinge, blood


def plane_mesh(name, w, h, center=(0, 0), z=0.0):
    cx, cy = center
    verts = [(cx - w / 2, cy - h / 2, z), (cx + w / 2, cy - h / 2, z),
             (cx + w / 2, cy + h / 2, z), (cx - w / 2, cy + h / 2, z)]
    uvs = [(1, 0), (0, 0), (0, 1), (1, 1)]
    return mesh_from(name, verts, [(0, 3, 2, 1)], uvs=uvs, smooth=False)


def add_area(name, loc, size, energy, color, target):
    d = bpy.data.lights.new(name, 'AREA')
    d.shape = 'RECTANGLE'
    d.size = size
    d.size_y = size * 0.7
    d.energy = energy
    d.color = color
    ob = bpy.data.objects.new(name, d)
    ob.location = loc
    bpy.context.collection.objects.link(ob)
    c = ob.constraints.new('TRACK_TO')
    c.target = target
    c.track_axis = 'TRACK_NEGATIVE_Z'
    c.up_axis = 'UP_Y'
    return ob


def build_lights(target):
    key = add_area('key', (-0.36, -0.26, 0.30), 0.34, 2.9, (1.0, 0.91, 0.80), target)
    rim = add_area('rim', (0.30, 0.26, 0.13), 0.15, 1.5, (0.55, 0.70, 1.0), target)
    fill = add_area('fill', (0.28, -0.40, 0.18), 0.7, 0.35, (0.85, 0.90, 1.0), target)
    world = bpy.data.worlds.new('world')
    world.use_nodes = True
    bg = world.node_tree.nodes['Background']
    bg.inputs['Color'].default_value = (0.0035, 0.0042, 0.0060, 1)
    bg.inputs['Strength'].default_value = 1.0
    bpy.context.scene.world = world
    return key, rim, fill


def build_camera(focus):
    d = bpy.data.cameras.new('cam')
    d.lens = 52.0
    d.sensor_width = 36.0
    d.dof.use_dof = True
    d.dof.focus_object = focus
    d.dof.aperture_fstop = 9.0
    cam = bpy.data.objects.new('cam', d)
    bpy.context.collection.objects.link(cam)
    c = cam.constraints.new('TRACK_TO')
    c.target = focus
    c.track_axis = 'TRACK_NEGATIVE_Z'
    c.up_axis = 'UP_Y'
    bpy.context.scene.camera = cam
    return cam


# ----------------------------------------------------------------------------
# animation
# ----------------------------------------------------------------------------

def key_bezier(idblock, path, index, frames_values, easing=True, ease='EASE_IN_OUT'):
    for f, v in frames_values:
        if path == 'location':
            idblock.location[index] = v
            idblock.keyframe_insert('location', index=index, frame=f)
        elif path == 'rotation_euler':
            idblock.rotation_euler[index] = v
            idblock.keyframe_insert('rotation_euler', index=index, frame=f)
    if easing:
        ad = idblock.animation_data
        if ad and ad.action:
            for fc in ad.action.fcurves:
                if fc.data_path.endswith(path) and fc.array_index == index:
                    for kp in fc.keyframe_points:
                        kp.interpolation = 'BEZIER'
                        kp.easing = ease
                        kp.handle_left_type = 'AUTO_CLAMPED'
                        kp.handle_right_type = 'AUTO_CLAMPED'


def animate(hinge, cam, focus, mat_blood):
    # the cover swings shut between 72 and 88, with a soft landing
    key_bezier(hinge, 'rotation_euler', 1,
               [(1, -OPEN_LIFT), (74, -OPEN_LIFT), (86, -math.pi), (149, -math.pi)],
               ease='EASE_OUT')

    cam_keys = [(1, (-0.175, -0.240, 0.215)),
                (36, (-0.085, -0.400, 0.315)),
                (72, (0.068, 0.006, 0.238)),
                (88, (-0.010, -0.300, 0.270)),
                (104, (-0.045, -0.330, 0.310)),
                (149, (-0.079, -0.352, 0.330))]
    for axis in range(3):
        key_bezier(cam, 'location', axis, [(f, v[axis]) for f, v in cam_keys])

    focus_keys = [(1, (-0.030, 0.000, 0.018)),
                  (36, (0.000, 0.000, 0.018)),
                  (72, (0.078, 0.024, 0.019)),
                  (88, (-0.050, -0.020, 0.024)),
                  (104, (-0.079, -0.026, 0.022)),
                  (149, (-0.079, -0.024, 0.021))]
    for axis in range(3):
        key_bezier(focus, 'location', axis, [(f, v[axis]) for f, v in focus_keys])

    for ob in bpy.data.objects:
        if ob.name.startswith('stitch'):
            for f, v in [(1, 1.0), (78, 1.0), (85, 0.02)]:
                ob.scale = (v, v, v)
                ob.keyframe_insert('scale', frame=f)

    # the name bleeds through the leather once the cover is shut
    for mat in bpy.data.materials:
        if not mat.node_tree or 'bleed' not in mat.node_tree.nodes:
            continue
        nt = mat.node_tree
        gain = nt.nodes['bleed']
        for f, v in [(1, 0.0), (90, 0.0), (104, 0.95), (149, 0.95)]:
            gain.inputs[1].default_value = v
            gain.inputs[1].keyframe_insert('default_value', frame=f)
        for fc in nt.animation_data.action.fcurves:
            for kp in fc.keyframe_points:
                kp.interpolation = 'BEZIER'
                kp.easing = 'EASE_IN_OUT'


# ----------------------------------------------------------------------------
# render
# ----------------------------------------------------------------------------

def render_settings(scn, res_x, res_y, samples):
    scn.render.engine = 'CYCLES'
    scn.cycles.device = 'CPU'
    scn.cycles.samples = samples
    scn.cycles.use_adaptive_sampling = True
    scn.cycles.adaptive_threshold = 0.008
    scn.cycles.use_denoising = True
    scn.cycles.denoiser = 'OPENIMAGEDENOISE'
    scn.cycles.max_bounces = 8
    scn.cycles.diffuse_bounces = 4
    scn.cycles.glossy_bounces = 4
    scn.cycles.transmission_bounces = 6
    scn.cycles.caustics_reflective = False
    scn.cycles.caustics_refractive = False
    scn.cycles.blur_glossy = 1.0
    scn.render.resolution_x = res_x
    scn.render.resolution_y = res_y
    scn.render.resolution_percentage = 100
    scn.render.fps = 24
    scn.frame_start = 1
    scn.frame_end = 149
    scn.render.image_settings.file_format = 'PNG'
    scn.render.image_settings.color_depth = '16'
    scn.render.film_transparent = False
    scn.render.use_motion_blur = True
    scn.render.motion_blur_shutter = 0.35
    scn.view_settings.view_transform = 'AgX'
    try:
        scn.view_settings.look = 'AgX - Medium High Contrast'
    except TypeError:
        pass
    scn.view_settings.exposure = -0.30

    scn.use_nodes = True
    nt = scn.node_tree
    nt.nodes.clear()
    rl = nt.nodes.new('CompositorNodeRLayers')
    glare = nt.nodes.new('CompositorNodeGlare')
    glare.glare_type = 'FOG_GLOW'
    glare.quality = 'HIGH'
    glare.threshold = 1.05
    glare.size = 7
    glare.mix = -0.88
    comp = nt.nodes.new('CompositorNodeComposite')
    nt.links.new(rl.outputs['Image'], glare.inputs['Image'])
    nt.links.new(glare.outputs['Image'], comp.inputs['Image'])


def main():
    out = arg('--out', '/tmp/outro.blend')
    res_x = int(arg('--res-x', 1440))
    res_y = int(arg('--res-y', 810))
    samples = int(arg('--samples', 64))

    scn = reset()
    desk = build_desk(wood_material())
    hinge, blood = build_book()
    focus = bpy.data.objects.new('focus', None)
    focus.empty_display_size = 0.02
    focus.location = (0, 0, 0.018)
    bpy.context.collection.objects.link(focus)
    build_lights(focus)
    cam = build_camera(focus)
    animate(hinge, cam, focus, blood)
    render_settings(scn, res_x, res_y, samples)
    scn.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=out)
    tris = 0
    for o in bpy.data.objects:
        if o.type == 'MESH':
            o.data.calc_loop_triangles()
            tris += len(o.data.loop_triangles)
    print('BUILD_OK %s tris=%d' % (out, tris))


if __name__ == '__main__':
    main()
