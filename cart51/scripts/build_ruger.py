"""Build a Ruger Standard .22lr (Mark I) from primitives, profile-true.

Reference: /downloads/ruger_ref/ref_mk1.jpg (595x369). Scale: overall length
0.2296 m, 1 photo px = 0.3966 mm. Local frame: bore along X (muzzle at X=0),
up +Z, width along Y. The prop camera looks down +Y, so XZ is the screen plane
and the muzzle sits on the left.

Notes from review: the barrel must read long and thin (~58% of the length),
the receiver must be a real 32-gon cylinder with a flattened top and a rounded
rear, the grip needs a curved backstrap and a wood panel sunk inside a raised
metal rim, the trigger guard is a thick band not a wire, and every edge takes
a small bevel.
"""
import math
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

SEG = 48
L = 0.2296
PX = L / 580.0
AX = 56.0


def mx(px):
    return (px - 8.0) * PX


def mz(py):
    return (AX - py) * PX


def clear():
    bpy.ops.wm.read_factory_settings(use_empty=True)


# ---------------------------------------------------------------- primitives
def cyl(bm, x0, x1, z, r0, r1, mat, seg=SEG, cx=0.0, cap=True, z1=None):
    """Cylinder/cone along X; z1 lets the axis drift between the ends."""
    z1 = z if z1 is None else z1
    ring0, ring1 = [], []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        ring0.append(bm.verts.new((x0, cx + r0 * math.cos(a), z + r0 * math.sin(a))))
        ring1.append(bm.verts.new((x1, cx + r1 * math.cos(a), z1 + r1 * math.sin(a))))
    for i in range(seg):
        f = bm.faces.new((ring0[i], ring0[(i + 1) % seg], ring1[(i + 1) % seg], ring1[i]))
        f.material_index = mat
    if cap:
        f = bm.faces.new(list(reversed(ring0)))
        f.material_index = mat
        f = bm.faces.new(ring1)
        f.material_index = mat


def flat_top(bm, verts, top_z):
    for v in verts:
        if v.co.z > top_z:
            v.co.z = top_z


def rev_receiver(bm, x0, x1, z, r, top_z, mat, seg=SEG):
    """32-gon cylinder along X with its top clamped flat (the milled facet)."""
    rings = []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        y, zz = r * math.cos(a), z + r * math.sin(a)
        rings.append((y, min(zz, top_z)))
    r0 = [bm.verts.new((x0, y, zz)) for y, zz in rings]
    r1 = [bm.verts.new((x1, y, zz)) for y, zz in rings]
    for i in range(seg):
        f = bm.faces.new((r0[i], r0[(i + 1) % seg], r1[(i + 1) % seg], r1[i]))
        f.material_index = mat
    f = bm.faces.new(list(reversed(r0)))
    f.material_index = mat
    f = bm.faces.new(r1)
    f.material_index = mat


def dome(bm, x0, x1, z, r0, top_z, mat, seg=SEG, rings=5):
    """Rounded rear end: rings shrinking along a quarter circle, top clamped."""
    prev = None
    first = None
    for k in range(rings + 1):
        t = k / rings
        a = t * math.pi * 0.5
        r = r0 * math.cos(a)
        x = x0 + (x1 - x0) * math.sin(a)
        ring = []
        for i in range(seg):
            ang = 2 * math.pi * i / seg
            ring.append(bm.verts.new((x, r * math.cos(ang),
                                      min(z + r * math.sin(ang), top_z))))
        if prev is not None:
            for i in range(seg):
                f = bm.faces.new((prev[i], prev[(i + 1) % seg],
                                  ring[(i + 1) % seg], ring[i]))
                f.material_index = mat
        else:
            first = ring
        prev = ring
    f = bm.faces.new(list(reversed(first)))
    f.material_index = mat
    f = bm.faces.new(prev)
    f.material_index = mat


def prism(bm, prof, axis, a0, a1, mat):
    n = len(prof)
    area = 0.0
    for i in range(n):
        u0, v0 = prof[i]
        u1, v1 = prof[(i + 1) % n]
        area += u0 * v1 - u1 * v0
    prof = list(prof) if area > 0 else list(reversed(prof))
    lo, hi = [], []
    for u, v in prof:
        if axis == 'y':
            lo.append(bm.verts.new((u, a0, v)))
            hi.append(bm.verts.new((u, a1, v)))
        else:
            lo.append(bm.verts.new((a0, u, v)))
            hi.append(bm.verts.new((a1, u, v)))
    for i in range(n):
        j = (i + 1) % n
        f = bm.faces.new((lo[i], lo[j], hi[j], hi[i]))
        f.material_index = mat
    f = bm.faces.new(list(reversed(lo)))
    f.material_index = mat
    f = bm.faces.new(hi)
    f.material_index = mat


def band(bm, inner, outer, y0, y1, mat):
    """Solid band between two closed contours (same point count), XZ plane."""
    n = len(inner)
    for i in range(n):
        j = (i + 1) % n
        pts = [inner[i], inner[j], outer[j], outer[i]]
        v0 = [bm.verts.new((p[0], y0, p[1])) for p in pts]
        v1 = [bm.verts.new((p[0], y1, p[1])) for p in pts]
        for k in range(4):
            f = bm.faces.new((v0[k], v0[(k + 1) % 4], v1[(k + 1) % 4], v1[k]))
            f.material_index = mat



def sweep(bm, path, half_t, half_y, mat):
    """Sweep a rectangular cross-section along a closed path in the XZ plane."""
    n = len(path)
    rings = []
    for i in range(n):
        px, pz = path[i]
        qx, qz = path[(i + 1) % n]
        rx, rz = path[(i - 1) % n]
        ax, az = qx - rx, qz - rz
        L2 = math.hypot(ax, az) or 1.0
        nx, nz = az / L2, -ax / L2
        ring = []
        for dn, dy in ((-half_t, -half_y), (half_t, -half_y),
                       (half_t, half_y), (-half_t, half_y)):
            ring.append(bm.verts.new((px + nx * dn, dy, pz + nz * dn)))
        rings.append(ring)
    for i in range(n):
        a, b = rings[i], rings[(i + 1) % n]
        for k in range(4):
            f = bm.faces.new((a[k], a[(k + 1) % 4], b[(k + 1) % 4], b[k]))
            f.material_index = mat



def sweep_var(bm, path, half_ts, half_y, mat):
    """Sweep a rectangular cross-section along a closed path, per-point thickness."""
    n = len(path)
    rings = []
    for i in range(n):
        px, pz = path[i]
        qx, qz = path[(i + 1) % n]
        rx, rz = path[(i - 1) % n]
        ax, az = qx - rx, qz - rz
        L2 = math.hypot(ax, az) or 1.0
        nx, nz = az / L2, -ax / L2
        ht = half_ts[i]
        ring = []
        for dn, dy in ((-ht, -half_y), (ht, -half_y), (ht, half_y), (-ht, half_y)):
            ring.append(bm.verts.new((px + nx * dn, dy, pz + nz * dn)))
        rings.append(ring)
    for i in range(n):
        a, b = rings[i], rings[(i + 1) % n]
        for k in range(4):
            f = bm.faces.new((a[k], a[(k + 1) % 4], b[(k + 1) % 4], b[k]))
            f.material_index = mat


def box(bm, center, size, mat):
    cx, cy, cz = center
    sx, sy, sz = (s * 0.5 for s in size)
    prism(bm, [(cx - sx, cz - sz), (cx + sx, cz - sz),
               (cx + sx, cz + sz), (cx - sx, cz + sz)], 'y', cy - sy, cy + sy, mat)


def roundrect(cx, cz, w, h, r, n=10):
    """Closed rounded-rectangle contour in XZ."""
    pts = []
    hw, hh = w * 0.5 - r, h * 0.5 - r
    for ox, oz, a0 in ((hw, hh, 0), (-hw, hh, 90), (-hw, -hh, 180), (hw, -hh, 270)):
        for k in range(n + 1):
            a = math.radians(a0 + 90.0 * k / n)
            p = (cx + ox + r * math.cos(a), cz + oz + r * math.sin(a))
            if not pts or math.hypot(p[0] - pts[-1][0], p[1] - pts[-1][1]) > 1e-7:
                pts.append(p)
    if math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 1e-7:
        pts.pop()
    return pts


def offset(pts, d):
    """Grow a closed contour outward by d along its vertex normals."""
    n = len(pts)
    out = []
    for i in range(n):
        px, pz = pts[i]
        qx, qz = pts[(i + 1) % n]
        rx, rz = pts[(i - 1) % n]
        ax, az = qx - rx, qz - rz
        L2 = math.hypot(ax, az) or 1.0
        out.append((px + az / L2 * d, pz - ax / L2 * d))
    return out


# ---------------------------------------------------------------- materials
def mat_blued():
    m = bpy.data.materials.new('blued_steel')
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (0.058, 0.076, 0.120, 1)
    b.inputs['Metallic'].default_value = 0.60
    b.inputs['Roughness'].default_value = 0.26
    b.inputs['Anisotropic'].default_value = 0.65
    tc = nt.nodes.new('ShaderNodeTexCoord')
    mp = nt.nodes.new('ShaderNodeMapping')
    mp.inputs['Scale'].default_value = (0.06, 8.0, 8.0)   # streaks along the bore
    nz = nt.nodes.new('ShaderNodeTexNoise')
    nz.inputs['Scale'].default_value = 40.0
    nz.inputs['Detail'].default_value = 5.0
    mr = nt.nodes.new('ShaderNodeMapRange')
    mr.inputs['From Min'].default_value = 0.35
    mr.inputs['From Max'].default_value = 0.65
    mr.inputs['To Min'].default_value = 0.18
    mr.inputs['To Max'].default_value = 0.34
    nt.links.new(tc.outputs['Object'], mp.inputs['Vector'])
    nt.links.new(mp.outputs['Vector'], nz.inputs['Vector'])
    nt.links.new(nz.outputs['Fac'], mr.inputs['Value'])
    nt.links.new(mr.outputs['Result'], b.inputs['Roughness'])
    bump = nt.nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.06
    bump.inputs['Distance'].default_value = 0.0002
    nt.links.new(nz.outputs['Fac'], bump.inputs['Height'])
    nt.links.new(bump.outputs['Normal'], b.inputs['Normal'])
    return m


def mat_wood():
    m = bpy.data.materials.new('grip_wood')
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes['Principled BSDF']
    b.inputs['Metallic'].default_value = 0.0
    b.inputs['Roughness'].default_value = 0.52
    tc = nt.nodes.new('ShaderNodeTexCoord')
    mp = nt.nodes.new('ShaderNodeMapping')
    mp.inputs['Rotation'].default_value = (0, math.radians(-22), 0)
    nz = nt.nodes.new('ShaderNodeTexNoise')
    nz.inputs['Scale'].default_value = 24.0
    nz.inputs['Detail'].default_value = 6.0
    ramp = nt.nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.32
    ramp.color_ramp.elements[0].color = (0.016, 0.006, 0.002, 1)
    ramp.color_ramp.elements[1].position = 0.70
    ramp.color_ramp.elements[1].color = (0.150, 0.066, 0.024, 1)
    mid = ramp.color_ramp.elements.new(0.50)
    mid.color = (0.072, 0.029, 0.011, 1)
    wv = nt.nodes.new('ShaderNodeTexWave')
    wv.wave_type = 'BANDS'
    wv.bands_direction = 'X'
    wv.inputs['Scale'].default_value = 640.0
    wv.inputs['Distortion'].default_value = 3.2
    wv.inputs['Detail'].default_value = 3.0
    wv.inputs['Detail Scale'].default_value = 1.6
    mix = nt.nodes.new('ShaderNodeMixRGB')
    mix.blend_type = 'MULTIPLY'
    mix.inputs['Fac'].default_value = 0.9
    nt.links.new(tc.outputs['Object'], mp.inputs['Vector'])
    nt.links.new(mp.outputs['Vector'], nz.inputs['Vector'])
    nt.links.new(mp.outputs['Vector'], wv.inputs['Vector'])
    nt.links.new(nz.outputs['Fac'], ramp.inputs['Fac'])
    nt.links.new(ramp.outputs['Color'], mix.inputs['Color1'])
    nt.links.new(wv.outputs['Color'], mix.inputs['Color2'])
    nt.links.new(mix.outputs['Color'], b.inputs['Base Color'])
    bump = nt.nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.55
    bump.inputs['Distance'].default_value = 0.0004
    nt.links.new(wv.outputs['Fac'], bump.inputs['Height'])
    nt.links.new(bump.outputs['Normal'], b.inputs['Normal'])
    return m


def mat_sight():
    m = bpy.data.materials.new('sight_steel')
    m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (0.030, 0.033, 0.045, 1)
    b.inputs['Metallic'].default_value = 1.0
    b.inputs['Roughness'].default_value = 0.16
    b.inputs['Anisotropic'].default_value = 0.3
    return m


def main():
    out = sys.argv[sys.argv.index('--') + 1] if '--' in sys.argv else '/tmp/ruger.blend'
    clear()
    STEEL, WOOD, SIGHT = 0, 1, 2
    bm = bmesh.new()

    # ---- measured off the reference in pixels (L=580):
    #   barrel 8..296 = 288 px, receiver 296..570 = 274 px,
    #   grip height 118..300 = 182 px = 66% of the receiver,
    #   guard 329..402 x 118..173, grip width ~132 px.
    # barrel: rounded muzzle, dead-flat top at py 38, underside falling 74->84
    x_breech = mx(296)
    z0, z1 = mz(56.0), mz(61.0)
    cyl(bm, 0.0, mx(26), mz(52.5), 10.5 * PX, 18.0 * PX, STEEL)      # muzzle dome
    cyl(bm, mx(22), mx(160), mz(56.0), 18.0 * PX, 20.0 * PX, STEEL, z1=mz(58.2))
    cyl(bm, mx(160), mx(283), mz(58.2), 20.0 * PX, 21.5 * PX, STEEL, z1=mz(60.0))

    # ---- receiver: 48-gon cylinder, flat milled top, deep rounded rear
    rec_r = 30.0 * PX
    rec_z = mz(65.0)
    top_z = mz(36.0)
    rev_receiver(bm, mx(283), mx(540), rec_z, rec_r, top_z, STEEL)
    dome(bm, mx(540), mx(570), rec_z, rec_r, top_z, STEEL, rings=10)

    # ---- bolt end: proud disc with teeth + charging handle ear
    prev = None
    for x in (mx(566), mx(577)):
        ring = []
        for i in range(36):
            a = 2 * math.pi * i / 36
            r = (11.5 * PX) if i % 2 == 0 else (9.0 * PX)
            ring.append(bm.verts.new((x, r * math.cos(a), rec_z + r * math.sin(a))))
        if prev is not None:
            for i in range(36):
                f = bm.faces.new((prev[i], prev[(i + 1) % 36], ring[(i + 1) % 36], ring[i]))
                f.material_index = STEEL
        prev = ring
    f = bm.faces.new(list(reversed(prev)))
    f.material_index = STEEL
    cyl(bm, mx(542), mx(568), mz(60.0), 6.0 * PX, 5.4 * PX, STEEL, seg=24, cx=-0.0125)

    # ---- frame + grip: front edge curved, butt rounded, 132 px wide
    # grip: clean profile, every landmark measured off the reference row/column
    # scan (front edge, butt, backstrap, tang) -- no traced noise in the curve
    G = [(mx(417), mz(183)), (mx(428), mz(202)), (mx(440), mz(221)),
         (mx(449), mz(240)), (mx(457), mz(257)), (mx(464), mz(272)),
         (mx(474), mz(290)), (mx(488), mz(297)), (mx(505), mz(300)),
         (mx(523), mz(297)), (mx(530), mz(290)), (mx(560), mz(283)),
         (mx(580), mz(277)), (mx(587), mz(275)), (mx(586), mz(260)),
         (mx(582), mz(245)), (mx(574), mz(230)), (mx(566), mz(215)),
         (mx(556), mz(200)), (mx(546), mz(185)), (mx(536), mz(170)),
         (mx(525), mz(155)), (mx(516), mz(140)), (mx(513), mz(125)),
         (mx(519), mz(114))]
    # panel loop closes with a short edge tucked inside the frame, so the inset
    # stays a clean oval instead of folding over a long diagonal
    grip_loop = [(mx(405), mz(150))] + G + [(mx(508), mz(128))]
    # body: frame underside flowing into the grip, then the rear tang under the
    # receiver -- no step at the junction and no tooth behind the frame
    fprof = [(mx(283), mz(58)), (mx(283), mz(112)), (mx(316), mz(122)),
             (mx(340), mz(125)), (mx(366), mz(120)), (mx(392), mz(116)),
             (mx(408), mz(140)), (mx(414), mz(168))] + G + [(mx(541), mz(110))]
    prism(bm, fprof, 'y', -0.0105, 0.0105, STEEL)

    # ---- trigger guard: rounded arch entering the frame from the rear
    gpath = []
    for i in range(44):
        a = 2 * math.pi * i / 44
        gpath.append((mx(368) + 33.0 * PX * math.cos(a), mz(148) + 19.5 * PX * math.sin(a)))
    thick = []
    for (gx_, gz_) in gpath:
        t = min(1.0, max(0.0, (gx_ - mx(333)) / (mx(399) - mx(333))))
        thick.append((2.9 + 2.2 * t) * PX)
    sweep_var(bm, gpath, thick, 0.0098, STEEL)
    # front strap joining the arch to the frame
    prism(bm, [(mx(328), mz(92)), (mx(352), mz(92)), (mx(352), mz(150)),
               (mx(328), mz(150))], 'y', -0.0098, 0.0098, STEEL)
    # rear leg: joins the arch back into the grip's front edge
    prism(bm, [(mx(392), mz(118)), (mx(420), mz(118)), (mx(420), mz(186)),
               (mx(392), mz(186))], 'y', -0.0098, 0.0098, STEEL)

    # ---- trigger: curved blade
    tp = [(mx(357), mz(106)), (mx(370), mz(106)), (mx(375), mz(144)),
          (mx(371), mz(158)), (mx(363), mz(158)), (mx(359), mz(144))]
    prism(bm, tp, 'y', -0.0044, 0.0044, STEEL)

    # ---- grip: wood panel sunk inside a raised metal rim
    area = 0.0
    for i in range(len(grip_loop)):
        u0, v0 = grip_loop[i]
        u1, v1 = grip_loop[(i + 1) % len(grip_loop)]
        area += u0 * v1 - u1 * v0
    panel = offset(grip_loop, (-8.0 if area > 0 else 8.0) * PX)
    rim = offset(panel, 5.0 * PX)
    for side in (-1, 1):
        prism(bm, panel, 'y', side * 0.0104, side * 0.0122, WOOD)
        band(bm, panel, rim, side * 0.0102, side * 0.0126, STEEL)

    # ---- front sight: thin blade on a low base
    # front sight outline taken from the reference trace: at the muzzle, 21 px tall
    prism(bm, [(mx(19), mz(38)), (mx(19), mz(32)), (mx(23), mz(31)), (mx(24), mz(22)),
               (mx(28), mz(17)), (mx(47), mz(17)), (mx(44), mz(24)), (mx(46), mz(27)),
               (mx(56), mz(32)), (mx(61), mz(38))], 'y', -0.0022, 0.0022, SIGHT)

    # ---- rear sight: base with two ears and a notch between them
    box(bm, (mx(504), 0, mz(34)), (48 * PX, 0.0105, 6 * PX), SIGHT)
    for side in (-1, 1):
        box(bm, (mx(504), side * 0.0038, mz(29)), (42 * PX, 0.0030, 11 * PX), SIGHT)

    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=2e-6)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    me = bpy.data.meshes.new('ruger')
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new('ruger', me)
    for m in (mat_blued(), mat_wood(), mat_sight()):
        me.materials.append(m)
    bpy.context.collection.objects.link(obj)
    bpy.context.view_layer.objects.active = obj

    # every edge takes a small bevel (0.4-0.8 mm) so no corner reads as plastic
    bv = obj.modifiers.new('bevel', 'BEVEL')
    bv.width = 0.0006
    bv.segments = 5
    bv.limit_method = 'ANGLE'
    bv.angle_limit = math.radians(22)
    bv.harden_normals = False

    bpy.ops.wm.save_as_mainfile(filepath=out)
    tris = sum(len(p.vertices) - 2 for p in me.polygons)
    print('BUILT %s base_tris=%d verts=%d bevel=%s' % (out, tris, len(me.vertices), bv.width))


main()
