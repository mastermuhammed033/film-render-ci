"""Washington & Cherry, Presidio Heights, SF, 1969. Night.

Blender Z-up convention throughout: plan = (x, y), height = z.
OSM data is stored as (x, z_south); y = -z_south.

Usage: blender -b --python scene.py -- --assets DIR --out DIR --res 1440x810 --samples 96
"""
import bpy, json, math, os, sys, random
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
def arg(name, default):
    return argv[argv.index(name) + 1] if name in argv else default

ASSETS = arg("--assets", "/tmp/scene/assets")
OUT = arg("--out", "/tmp/out")
RES = arg("--res", "1440x810")
SAMPLES = int(arg("--samples", "96"))
SEED = int(arg("--seed", "7"))
FRAME = int(arg("--frame", "1"))
TOP = "--top" in argv
SKY_ROT = float(arg("--skyrot", "0"))
SUN_E = float(arg("--sun", "0.06"))
SUN_EL = float(arg("--sunel", "35"))
SKYDARK = float(arg("--skydark", "0.11"))
ASPH = float(arg("--asph", "0.38"))
LAMP_E = float(arg("--lamp", "45000"))
LAMP_SZ = float(arg("--lampsize", "34"))
DBGLIGHT = "--dbglight" in argv
os.makedirs(OUT, exist_ok=True)
random.seed(SEED)
RES_X, RES_Y = (int(v) for v in RES.split("x"))

# ---------------------------------------------------------------- reset
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = SAMPLES
scene.cycles.use_denoising = True
scene.cycles.denoiser = "OPENIMAGEDENOISE"
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = 0.03
scene.cycles.adaptive_min_samples = 8
scene.cycles.max_bounces = 4
scene.cycles.diffuse_bounces = 1
scene.cycles.glossy_bounces = 1
scene.cycles.transmission_bounces = 0
scene.cycles.volume_bounces = 0
scene.cycles.caustics_reflective = False
scene.cycles.caustics_refractive = False
scene.render.use_persistent_data = True
scene.render.resolution_x = RES_X
scene.render.resolution_y = RES_Y
scene.render.resolution_percentage = 100
scene.render.use_border = False
scene.render.use_crop_to_border = False
scene.render.image_settings.file_format = "PNG"
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Punchy"
scene.view_settings.exposure = 0.0

# ---------------------------------------------------------------- world
# camera sees a real night sky (dikhololo, very low strength = backdrop only);
# glossy rays see the warm sunset HDRI for wet-asphalt reflections.
world = bpy.data.worlds.new("W")
scene.world = world
world.use_nodes = True
nt = world.node_tree
for n in list(nt.nodes):
    nt.nodes.remove(n)
wout = nt.nodes.new("ShaderNodeOutputWorld")
mix = nt.nodes.new("ShaderNodeMixShader")
lp = nt.nodes.new("ShaderNodeLightPath")

# cool ambient fill: not a light source, just enough to read the facades as silhouettes
bg_sky = nt.nodes.new("ShaderNodeBackground")
sky_path = os.path.join(ASSETS, "dikhololo_night_2k.hdr")
env_sky = None
if os.path.exists(sky_path):
    env_sky = nt.nodes.new("ShaderNodeTexEnvironment")
    env_sky.image = bpy.data.images.load(sky_path)
    mapn = nt.nodes.new("ShaderNodeMapping")
    mapn.inputs["Rotation"].default_value = (0, 0, math.radians(SKY_ROT))
    tcw = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(tcw.outputs["Generated"], mapn.inputs["Vector"])
    nt.links.new(mapn.outputs[0], env_sky.inputs["Vector"])
    nt.links.new(env_sky.outputs[0], bg_sky.inputs[0])
else:
    bg_sky.inputs[0].default_value = (0.353, 0.420, 0.478, 1)
bg_sky.inputs[1].default_value = 0.003

bg_ref = nt.nodes.new("ShaderNodeBackground")
bg_ref.inputs[1].default_value = 0.03
hdr_path = os.path.join(ASSETS, "qwantani_sunset_2k.hdr")
if os.path.exists(hdr_path):
    env2 = nt.nodes.new("ShaderNodeTexEnvironment")
    env2.image = bpy.data.images.load(hdr_path)
    nt.links.new(env2.outputs[0], bg_ref.inputs[0])
else:
    bg_ref.inputs[0].default_value = (0.02, 0.02, 0.03, 1)

nt.links.new(lp.outputs["Is Glossy Ray"], mix.inputs[0])
nt.links.new(bg_sky.outputs[0], mix.inputs[1])
nt.links.new(bg_ref.outputs[0], mix.inputs[2])

# the camera sees a much darker sky than the ambient the scene receives
bg_dark = nt.nodes.new("ShaderNodeBackground")
# camera sky: a plain grey-blue gradient, no HDRI, no stars (reference look)
_skyc = nt.nodes.new("ShaderNodeTexCoord")
_skysep = nt.nodes.new("ShaderNodeSeparateXYZ")
nt.links.new(_skyc.outputs["Window"], _skysep.inputs[0])
_skyramp = nt.nodes.new("ShaderNodeValToRGB")
_skyramp.color_ramp.elements[0].position = 0.35
_skyramp.color_ramp.elements[0].color = (0.022, 0.027, 0.035, 1)   # 1A1D22 lifted for AgX
_skyramp.color_ramp.elements[1].position = 0.95
_skyramp.color_ramp.elements[1].color = (0.045, 0.055, 0.073, 1)   # 232830 lifted for AgX
nt.links.new(_skysep.outputs["Y"], _skyramp.inputs["Fac"])
nt.links.new(_skyramp.outputs["Color"], bg_dark.inputs[0])
bg_dark.inputs[1].default_value = 1.0
mix2 = nt.nodes.new("ShaderNodeMixShader")
nt.links.new(lp.outputs["Is Camera Ray"], mix2.inputs[0])
nt.links.new(mix.outputs[0], mix2.inputs[1])
nt.links.new(bg_dark.outputs[0], mix2.inputs[2])
nt.links.new(mix2.outputs[0], wout.inputs[0])

print("PROBE world", scene.world.name, "nodes", len(nt.nodes), "links", len(nt.links))
for _l in nt.links:
    print("  PROBE wlink", _l.from_node.bl_idname, _l.from_socket.name, "->", _l.to_node.bl_idname, _l.to_socket.name)

# ---------------------------------------------------------------- helpers
def principled(name, base=(0.5, 0.5, 0.5), rough=0.5, metallic=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*base, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metallic
    return m

def quad(name, a, b, c, d, mat, z):
    me = bpy.data.meshes.new(name)
    me.from_pydata([(a[0], a[1], z), (b[0], b[1], z), (c[0], c[1], z), (d[0], d[1], z)], [], [(0, 1, 2, 3)])
    me.validate()
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    if mat:
        ob.data.materials.append(mat)
    return ob

def ribbon(name, pts2, width, mat, z=0.0):
    """pts2: list of (x, y) plan points; builds a strip of given width."""
    objs = []
    for i in range(len(pts2) - 1):
        ax, ay = pts2[i]
        bx, by = pts2[i + 1]
        dx, dy = bx - ax, by - ay
        L = math.hypot(dx, dy)
        if L < 1e-6:
            continue
        px, py = -dy / L * width / 2, dx / L * width / 2
        objs.append(quad(f"{name}_{i}", (ax + px, ay + py), (bx + px, by + py),
                         (bx - px, by - py), (ax - px, ay - py), mat, z))
    return objs

def asphalt_material():
    m = bpy.data.materials.new("wet_asphalt")
    m.use_nodes = True
    n = m.node_tree.nodes
    l = m.node_tree.links
    bsdf = n["Principled BSDF"]
    coord = n.new("ShaderNodeTexCoord")
    # 1 texture tile every 4 m: object coords are metres here
    mapping = n.new("ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = (0.125, 0.125, 0.125)   # 8 m tile
    l.new(coord.outputs["Object"], mapping.inputs["Vector"])

    albedo = os.path.join(ASSETS, "mat_asphalt_processed_1024.png")
    tex = n.new("ShaderNodeTexImage")
    l.new(mapping.outputs[0], tex.inputs["Vector"])
    if os.path.exists(albedo):
        tex.image = bpy.data.images.load(albedo)
        tex.image.colorspace_settings.name = "sRGB"
        # texture straight into base colour; the only darkening is an HSV value
        # node so the number is one knob and easy to put back
        hsv = n.new("ShaderNodeHueSaturation")
        hsv.inputs["Value"].default_value = ASPH
        l.new(tex.outputs["Color"], hsv.inputs["Color"])
        l.new(hsv.outputs["Color"], bsdf.inputs["Base Color"])
        print("PROBE asphalt hsv value", ASPH)
    else:
        bsdf.inputs["Base Color"].default_value = (0.09, 0.09, 0.10, 1)

    # roughness: 0.25 (glossy damp patches) .. 0.55 (dry grit), broken up by noise
    varp = os.path.join(ASSETS, "mat_asphalt_var_1024.png")
    rfac = None
    if os.path.exists(varp):
        var = n.new("ShaderNodeTexImage")
        var.image = bpy.data.images.load(varp)
        var.image.colorspace_settings.name = "Non-Color"
        vm = n.new("ShaderNodeMapping")
        vm.inputs["Scale"].default_value = (0.125, 0.125, 0.125)
        l.new(coord.outputs["Object"], vm.inputs["Vector"])
        l.new(vm.outputs[0], var.inputs["Vector"])
        ramp = n.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = 0.05
        ramp.color_ramp.elements[0].color = (0.22, 0.22, 0.22, 1)
        ramp.color_ramp.elements[1].position = 0.95
        ramp.color_ramp.elements[1].color = (0.38, 0.38, 0.38, 1)
        l.new(var.outputs["Color"], ramp.inputs["Fac"])
        rfac = ramp.outputs["Color"]
    if rfac is None:
        rgb = n.new("ShaderNodeRGB")
        rgb.outputs[0].default_value = (0.30, 0.30, 0.30, 1)
        rfac = rgb.outputs[0]
    noise = n.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 0.9
    noise.inputs["Detail"].default_value = 6.0
    noise.inputs["Roughness"].default_value = 0.6
    l.new(mapping.outputs[0], noise.inputs["Vector"])
    nmix = n.new("ShaderNodeMix")
    nmix.data_type = "RGBA"
    nmix.blend_type = "OVERLAY"
    nmix.inputs["Factor"].default_value = 0.28
    l.new(rfac, nmix.inputs[6])
    l.new(noise.outputs["Fac"], nmix.inputs[7])
    # fresnel-aware roughness: facing the camera stays glossy, grazing angles go matte
    lw = n.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.35
    g = n.new("ShaderNodeValToRGB")
    g.color_ramp.elements[0].position = 0.15
    g.color_ramp.elements[0].color = (0.15, 0.15, 0.15, 1)
    g.color_ramp.elements[1].position = 0.95
    g.color_ramp.elements[1].color = (0.52, 0.52, 0.52, 1)
    l.new(lw.outputs["Facing"], g.inputs["Fac"])
    fmix = n.new("ShaderNodeMix")
    fmix.data_type = "RGBA"
    fmix.inputs["Factor"].default_value = 0.55
    l.new(nmix.outputs[2], fmix.inputs[6])
    l.new(g.outputs["Color"], fmix.inputs[7])
    l.new(lw.outputs["Facing"], fmix.inputs[0])
    l.new(fmix.outputs[2], bsdf.inputs["Roughness"])

    bsdf.inputs["Specular IOR Level"].default_value = 0.3
    if os.path.exists(albedo):
        bump = n.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.60
        bump.inputs["Distance"].default_value = 0.03
        l.new(tex.outputs["Color"], bump.inputs["Height"])
        l.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    bsdf.inputs["Specular IOR Level"].default_value = 1.0
    bsdf.inputs["Coat Weight"].default_value = 0.0
    return m

ASPHALT = asphalt_material()
CONCRETE = principled("concrete", (0.20, 0.195, 0.185), 0.78)
METAL = principled("metal", (0.34, 0.34, 0.35), 0.42, 0.85)

# ---------------------------------------------------------------- plan frame
# x = east, y = north, z = up.  OSM pts are (x, south) so y = -south.
INTER = Vector((-24.69, 11.29, 0.0))

roads_path = os.path.join(ASSETS, "roads_osm.json")
roads = []
if os.path.exists(roads_path):
    with open(roads_path) as f:
        data = json.load(f)
    for rd in data["roads"]:
        pts = [(p[0], -p[1]) for p in rd["pts"]]
        near = [p for p in pts if (Vector((p[0], p[1], 0)) - INTER).length < 60]
        if len(near) > 1:
            roads.append(near)

# one continuous asphalt ground; the street reads from its sidewalks and curbs
bpy.ops.mesh.primitive_plane_add(size=2000, location=(INTER.x, INTER.y, 0.0))
ground_pl = bpy.context.object
ground_pl.data.materials.append(ASPHALT)

for i, pts in enumerate(roads):
    ribbon(f"road_{i}", pts, 11.0, ASPHALT, z=0.005)

# street axis: direction of the nearest long segment
def nearest_axis():
    best, bestd = Vector((0, 1, 0)), 1e9
    for pts in roads:
        for i in range(len(pts) - 1):
            a = Vector((pts[i][0], pts[i][1], 0))
            b = Vector((pts[i + 1][0], pts[i + 1][1], 0))
            seg = b - a
            L = seg.length
            if L < 4:
                continue
            t = max(0.0, min(1.0, (INTER - a).dot(seg) / (L * L)))
            d = (a + seg * t - INTER).length
            if d < bestd:
                bestd, best = d, seg.normalized()
    return best

AXIS = nearest_axis()
SIDE = AXIS.cross(Vector((0, 0, 1))).normalized()   # camera-right when looking along AXIS
print(f"PROBE axis ({AXIS.x:.3f},{AXIS.y:.3f}) side ({SIDE.x:.3f},{SIDE.y:.3f})")

# sidewalks + curbs on both sides of this street
for sgn in (-1.0, 1.0):
    inner = 5.6 * sgn
    outer = 8.6 * sgn
    ribbon(f"walk{sgn}", [(INTER + AXIS * t + SIDE * (inner + outer) / 2).xy[:] for t in range(-70, 71, 5)],
           3.0, CONCRETE, z=0.15)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(INTER + SIDE * (inner + 0.08)).to_tuple())
    curb = bpy.context.object
    curb.scale = (70, 0.18, 0.15)
    curb.rotation_euler = (0, 0, math.atan2(AXIS.y, AXIS.x))
    curb.location.z = 0.075
    curb.data.materials.append(CONCRETE)

# faded yellow centre line
LINEMAT = principled("centreline", (0.62, 0.50, 0.16), 0.75)
for _t in range(-60, 60, 6):
    _p = INTER + AXIS * _t
    bpy.ops.mesh.primitive_cube_add(size=1, location=(_p.x, _p.y, 0.012))
    _ln = bpy.context.object
    _ln.scale = (3.0, 0.10, 0.006)
    _ln.rotation_euler = (0, 0, math.atan2(AXIS.y, AXIS.x))
    _ln.data.materials.append(LINEMAT)

# ---------------------------------------------------------------- glb import
DROP_DEFAULT = ("Icosphere", "Plane", "Speedstone", "Area", "Camera", "Light", "Dop", "Sun", "Spot")

def import_glb(name, path, drop=()):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    for o in list(bpy.data.objects):
        if o not in before and any(o.name.startswith(d) for d in drop):
            bpy.data.objects.remove(o, do_unlink=True)
    bpy.context.view_layer.update()
    new = [o for o in bpy.data.objects if o not in before]
    root = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(root)
    bpy.context.view_layer.update()
    for o in [o for o in new if o.parent is None]:
        mw = o.matrix_world.copy()
        o.parent = root
        o.matrix_parent_inverse = Matrix.Identity(4)
        o.matrix_world = mw
    bpy.context.view_layer.update()
    return root

def world_pts(root):
    pts = []
    for ch in root.children_recursive:
        if ch.type == "MESH":
            pts += [ch.matrix_world @ Vector(c) for c in ch.bound_box]
    return pts

def world_bounds(root):
    pts = world_pts(root)
    if not pts:
        return None
    return (min(p.x for p in pts), max(p.x for p in pts),
            min(p.y for p in pts), max(p.y for p in pts),
            min(p.z for p in pts), max(p.z for p in pts))

def extent(root, axis):
    pts = world_pts(root)
    if not pts:
        return 0.0
    d = [p.dot(axis) for p in pts]
    return max(d) - min(d)

def ground(root):
    b = world_bounds(root)
    if b:
        root.location.z -= b[4]
        bpy.context.view_layer.update()

def find_glb(prefix):
    for f in sorted(os.listdir(ASSETS)):
        if f.startswith(prefix) and f.endswith(".glb"):
            return os.path.join(ASSETS, f)
    return None

# ---------------------------------------------------------------- the row, left side
HOUSE_FACADE = -8.4          # facade line, metres from street centre
ROW_FLIP = 0.0               # 0 or pi: which face looks at the street
CAB_FLIP = math.pi           # 0 or pi: which end of the cab faces down the street
row_keys = ["rowhouse_stoop", "rowhouse_bay", "rowhouse_corner", "rowhouse_garage",
            "house_v2_victorian", "house_v2_edwardian", "house_v2_brick", "house_v2_gable"]
glbs = {k: find_glb(k) for k in row_keys}
glbs = {k: v for k, v in glbs.items() if v}
print("PROBE glbs", list(glbs.keys()))

order = ["rowhouse_stoop", "rowhouse_bay", "house_v2_victorian", "rowhouse_corner",
         "house_v2_edwardian", "rowhouse_garage", "house_v2_brick", "rowhouse_bay",
         "house_v2_gable", "rowhouse_stoop", "rowhouse_bay", "house_v2_victorian",
         "rowhouse_corner", "house_v2_edwardian", "rowhouse_stoop", "rowhouse_bay"]
order_n = order[:6]
order_s = order[6:12]

house_roots = []

def build_row(keys, facade, flip, start, label):
    cur = start
    n = 0
    for i, key in enumerate(keys):
        if key not in glbs:
            continue
        root = import_glb(f"row_{label}_{i}_{key}", glbs[key])
        root.rotation_euler = (0, 0, math.atan2(AXIS.y, AXIS.x) + flip)
        bpy.context.view_layer.update()
        w = extent(root, AXIS)
        if w > 1e-3:
            f = (9.0 * random.uniform(0.88, 1.12)) / w
            root.scale = [c * f for c in root.scale]
            bpy.context.view_layer.update()
        w = extent(root, AXIS)
        dep = extent(root, SIDE)
        root.location = INTER + AXIS * (cur + w / 2) + SIDE * (facade + (dep / 2 if facade > 0 else -dep / 2))
        bpy.context.view_layer.update()
        root.scale = (root.scale[0], root.scale[1], root.scale[2] * random.uniform(0.88, 1.10))
        bpy.context.view_layer.update()
        ground(root)
        house_roots.append(root)
        cur += w + 0.35
        n += 1
    return n, cur

n1, c1 = build_row(order_n, HOUSE_FACADE, ROW_FLIP, -26.0, "n")
print("PROBE houses placed", n1, "cursor", round(c1, 1))
n2, c2 = build_row(order_s, -HOUSE_FACADE, ROW_FLIP + math.pi, -34.0, "s")
print("PROBE south houses", n2, "cursor", round(c2, 1))
# bevel every house: edges catch the light instead of reading as cut paper
_nmesh_all = 0
for _root in house_roots:
    for ob in [_root] + list(_root.children_recursive):
        if ob.type == "MESH":
            bv = ob.modifiers.new("bev", "BEVEL")
            bv.width = 0.02
            bv.segments = 2
            bv.limit_method = "ANGLE"
            bv.angle_limit = math.radians(30)
            _nmesh_all += 1
print("PROBE bevel houses", len(house_roots), "meshes", _nmesh_all)

for m in bpy.data.materials:
    low = m.name.lower()
    if "window" in low or "glass" in low:
        m.use_nodes = True
        b = m.node_tree.nodes.get("Principled BSDF")
        if b is not None:
            b.inputs["Roughness"].default_value = 0.08
            b.inputs["Transmission Weight"].default_value = 0.0
            print("PROBE glassmat", m.name)

# ---------------------------------------------------------------- the cab
POOL_C = INTER - SIDE * 4.7
cab_plan = POOL_C - AXIS * 4.0
cab = None
cabpath = find_glb("checker")
if cabpath:
    cab = import_glb("cab", cabpath, drop=DROP_DEFAULT)
    # the car's length is on local Y: spin local Y onto the street axis
    cab.rotation_euler = (0, 0, math.atan2(-AXIS.x, AXIS.y) + CAB_FLIP)
    bpy.context.view_layer.update()
    L = extent(cab, AXIS)
    if L > 1e-3:
        f = 5.33 / L
        cab.scale = [c * f for c in cab.scale]
        bpy.context.view_layer.update()
    cab.location = Vector((cab_plan.x, cab_plan.y, 0.0))
    bpy.context.view_layer.update()
    ground(cab)
    cb = world_bounds(cab)
    print(f"PROBE cab len={extent(cab, AXIS):.1f} wid={extent(cab, SIDE):.1f} h={cb[5]-cb[4]:.2f}")

if cab:
    cb = world_bounds(cab)
    cab_c = Vector(((cb[0] + cb[1]) / 2, (cb[2] + cb[3]) / 2, 0.0))
    # the checker beltline, as thin strips on both flanks: the detail that says "taxi"
    stripe = bpy.data.materials.new("checker_stripe")
    stripe.use_nodes = True
    _sb = stripe.node_tree.nodes["Principled BSDF"]
    _tc = stripe.node_tree.nodes.new("ShaderNodeTexCoord")
    _ssp = stripe.node_tree.nodes.new("ShaderNodeSeparateXYZ")
    stripe.node_tree.links.new(_tc.outputs["Object"], _ssp.inputs[0])
    _smx = stripe.node_tree.nodes.new("ShaderNodeMath")
    _smx.operation = "MULTIPLY"
    _smx.inputs[1].default_value = 21.5      # ~20 cm squares along a 4.3 m flank
    stripe.node_tree.links.new(_ssp.outputs["X"], _smx.inputs[0])
    _smy = stripe.node_tree.nodes.new("ShaderNodeMath")
    _smy.operation = "MULTIPLY"
    _smy.inputs[1].default_value = 0.65      # one row across a 13 cm band
    stripe.node_tree.links.new(_ssp.outputs["Y"], _smy.inputs[0])
    _scb = stripe.node_tree.nodes.new("ShaderNodeCombineXYZ")
    stripe.node_tree.links.new(_smx.outputs[0], _scb.inputs["X"])
    stripe.node_tree.links.new(_smy.outputs[0], _scb.inputs["Y"])
    _chk = stripe.node_tree.nodes.new("ShaderNodeTexChecker")
    _chk.inputs["Scale"].default_value = 1.0
    _chk.inputs["Color1"].default_value = (0.88, 0.86, 0.80, 1)
    _chk.inputs["Color2"].default_value = (0.008, 0.008, 0.010, 1)
    stripe.node_tree.links.new(_scb.outputs[0], _chk.inputs["Vector"])
    stripe.node_tree.links.new(_chk.outputs["Color"], _sb.inputs["Base Color"])
    _sb.inputs["Roughness"].default_value = 0.5
    _sb.inputs["Metallic"].default_value = 0.1
    for _sg in (-1.0, 1.0):
        _pp = cab_c + SIDE * (_sg * (extent(cab, SIDE) / 2 + 0.012))
        bpy.ops.mesh.primitive_plane_add(size=1, location=(_pp.x, _pp.y, cb[4] + 0.92))
        _st = bpy.context.object
        _st.scale = (extent(cab, AXIS) * 0.96, 0.13, 1.0)
        _st.rotation_euler = (math.radians(90), 0, math.atan2(AXIS.y, AXIS.x))
        _st.data.materials.append(stripe)
    print("PROBE stripe on both flanks")
    roof = cb[5]
else:
    cab_c = Vector((cab_plan.x, cab_plan.y, 0))
    roof = 2.0

# ---------------------------------------------------------------- cab materials
def hexc(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    return tuple((v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4) for v in c)

def add_env_reflection(m, strength=0.25):
    """Smooth surfaces get a bright sky reflection: the world's glossy rays are
    held at 0.03 so the asphalt stays dark, so glass/chrome/paint sample the
    same night sky themselves along their own reflection vector."""
    n = m.node_tree.nodes
    l = m.node_tree.links
    out = n.get("Material Output")
    b = n.get("Principled BSDF")
    if out is None or b is None:
        return
    env = n.new("ShaderNodeTexEnvironment")
    hdr = os.path.join(ASSETS, "dikhololo_night_2k.hdr")
    if os.path.exists(hdr):
        img = bpy.data.images.get("dikhololo_night_2k.hdr")
        env.image = img if img is not None else bpy.data.images.load(hdr)
    else:
        env.inputs["Color"].default_value = (0.05, 0.07, 0.11, 1)
    tc = n.new("ShaderNodeTexCoord")
    mapn = n.new("ShaderNodeMapping")
    mapn.inputs["Rotation"].default_value = (0, 0, math.radians(SKY_ROT))
    l.new(tc.outputs["Reflection"], mapn.inputs["Vector"])
    l.new(mapn.outputs[0], env.inputs["Vector"])
    em = n.new("ShaderNodeEmission")
    em.inputs["Strength"].default_value = strength
    l.new(env.outputs["Color"], em.inputs["Color"])
    lw = n.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.5
    mixs = n.new("ShaderNodeMixShader")
    l.new(lw.outputs["Fresnel"], mixs.inputs[0])
    l.new(b.outputs[0], mixs.inputs[1])
    l.new(em.outputs[0], mixs.inputs[2])
    l.new(mixs.outputs[0], out.inputs["Surface"])

TAXI = hexc("957614")
if cab:
    seen = set()
    for ob in cab.children_recursive:
        if ob.type != "MESH":
            continue
        for slot in ob.material_slots:
            m = slot.material
            if m is None or m.name in seen:
                continue
            seen.add(m.name)
            low = m.name.lower()
            m.use_nodes = True
            b = m.node_tree.nodes.get("Principled BSDF")
            if b is None:
                continue
            # the GLB ships an atlas on every socket; a flat number under it does nothing
            for _sock in ("Base Color", "Roughness", "Metallic", "Specular IOR Level", "Normal"):
                if _sock in b.inputs:
                    for _lnk in list(b.inputs[_sock].links):
                        m.node_tree.links.remove(_lnk)
            if "glass" in low:
                b.inputs["Base Color"].default_value = (*hexc("0B0D10"), 1)
                b.inputs["Roughness"].default_value = 0.02
                b.inputs["Specular IOR Level"].default_value = 1.0
                b.inputs["Transmission Weight"].default_value = 0.0
                add_env_reflection(m, 0.25)
                kind = "glass"
            elif low == "car body":
                b.inputs["Base Color"].default_value = (*TAXI, 1)
                b.inputs["Metallic"].default_value = 0.15
                b.inputs["Roughness"].default_value = 0.35
                b.inputs["Specular IOR Level"].default_value = 0.3
                b.inputs["Specular IOR Level"].default_value = 0.35
                # one belt only: the stripe mesh on each flank carries the checker
                kind = "taxi-body"
            elif "velg" in low:
                b.inputs["Base Color"].default_value = (*hexc("D8D8D8"), 1)
                b.inputs["Metallic"].default_value = 1.0
                b.inputs["Roughness"].default_value = 0.08
                add_env_reflection(m, 0.25)
                kind = "rim"
            elif "int lamp" in low:
                b.inputs["Emission Color"].default_value = (*hexc("FFD9A0"), 1)
                b.inputs["Emission Strength"].default_value = 1.5
                kind = "salon-lamp"
            elif "black window" in low:
                b.inputs["Base Color"].default_value = (*hexc("0B0D10"), 1)
                b.inputs["Roughness"].default_value = 0.02
                b.inputs["Specular IOR Level"].default_value = 1.0
                b.inputs["Transmission Weight"].default_value = 0.0
                add_env_reflection(m, 0.25)
                kind = "black-window"
            elif any(k in low for k in ("steel", "chrome", "metal", "bumper")):
                b.inputs["Base Color"].default_value = (*hexc("D8D8D8"), 1)
                b.inputs["Metallic"].default_value = 1.0
                b.inputs["Roughness"].default_value = 0.08
                add_env_reflection(m, 0.25)
                kind = "metal"
            elif any(k in low for k in ("tire", "tyre", "rubber", "wheel")):
                b.inputs["Base Color"].default_value = (*hexc("0A0A0A"), 1)
                b.inputs["Roughness"].default_value = 0.92
                b.inputs["Specular IOR Level"].default_value = 0.3
                _n = m.node_tree.nodes
                _l = m.node_tree.links
                _tc = _n.new("ShaderNodeTexCoord")
                _nz = _n.new("ShaderNodeTexNoise")
                _nz.inputs["Scale"].default_value = 80.0
                _nz.inputs["Detail"].default_value = 6.0
                _l.new(_tc.outputs["Object"], _nz.inputs["Vector"])
                _bp = _n.new("ShaderNodeBump")
                _bp.inputs["Strength"].default_value = 0.15
                _bp.inputs["Distance"].default_value = 0.005
                _l.new(_nz.outputs["Fac"], _bp.inputs["Height"])
                _l.new(_bp.outputs["Normal"], b.inputs["Normal"])
                kind = "rubber"
            elif any(k in low for k in ("int", "speedo", "fuel", "seat", "dash")):
                b.inputs["Base Color"].default_value = (0.10, 0.07, 0.05, 1)
                b.inputs["Roughness"].default_value = 0.65
                kind = "interior"
            else:
                b.inputs["Base Color"].default_value = (*TAXI, 1)
                b.inputs["Roughness"].default_value = 0.35
                b.inputs["Specular IOR Level"].default_value = 0.5
                kind = "taxi"
            print(f"PROBE cabmat {m.name} -> {kind}")

# cab interior light: a small warm area light inside the salon
if cab:
    ld = bpy.data.lights.new("salon", type="AREA")
    ld.shape = "RECTANGLE"
    ld.size = 0.3
    ld.size_y = 0.3
    ld.energy = 15.0
    ld.color = (1.0, 0.85, 0.63)
    lo = bpy.data.objects.new("salon", ld)
    bpy.context.collection.objects.link(lo)
    lo.location = Vector((cab_c.x, cab_c.y, 1.30))
    lo.rotation_euler = (0, 0, 0)

# cool fill from the front so the flank facing away from the lamp still reads
if cab:
    fd2 = bpy.data.lights.new("fill", type="AREA")
    fd2.shape = "RECTANGLE"
    fd2.size = 2.0
    fd2.size_y = 1.4
    fd2.energy = 65.0
    fd2.color = (0.078, 0.098, 0.140)   # #4a5568 linear
    fo2 = bpy.data.objects.new("fill", fd2)
    bpy.context.collection.objects.link(fo2)
    _fp = Vector((cab_c.x, cab_c.y, 0)) - AXIS * 4.0 + SIDE * 2.5
    fo2.location = Vector((_fp.x, _fp.y, 1.6))
    fo2.rotation_mode = "QUATERNION"
    fo2.rotation_quaternion = (Vector((cab_c.x, cab_c.y, 1.0)) - fo2.location).normalized().to_track_quat("-Z", "Y")

# rim light behind the cab so the silhouette separates from the black
if cab:
    rd = bpy.data.lights.new("rim", type="AREA")
    rd.shape = "RECTANGLE"
    rd.size = 1.0
    rd.size_y = 0.5
    rd.energy = 90.0
    rd.color = (0.561, 0.659, 0.741)   # #8fa8bd
    ro = bpy.data.objects.new("rim", rd)
    bpy.context.collection.objects.link(ro)
    rim_pos = Vector((cab_c.x, cab_c.y, 0)) + AXIS * -3.2 + SIDE * 2.6
    ro.location = Vector((rim_pos.x, rim_pos.y, 1.1))
    ro.rotation_mode = "QUATERNION"
    ro.rotation_quaternion = (Vector((cab_c.x, cab_c.y, 1.0)) - ro.location).normalized().to_track_quat("-Z", "Y")

# ---------------------------------------------------------------- cool fill
fd = bpy.data.lights.new("fill", type="AREA")
fd.shape = "RECTANGLE"
fd.size = 26.0
fd.size_y = 26.0
fd.energy = 220.0
fd.color = (0.353, 0.420, 0.478)   # #5a6b7a
fo = bpy.data.objects.new("fill", fd)
bpy.context.collection.objects.link(fo)
_fp = INTER + AXIS * -12.0 + SIDE * -2.0
fo.location = Vector((_fp.x, _fp.y, 16.0))
fo.rotation_mode = "QUATERNION"
fo.rotation_quaternion = (Vector((INTER.x, INTER.y, 0.0)) - fo.location).normalized().to_track_quat("-Z", "Y")

# ---------------------------------------------------------------- the one lamp
LAMP_S = 4.0                      # metres along the street from the cab
lamp_plan = INTER + SIDE * 5.4 + AXIS * LAMP_S
POLE_H = 7.6
pole_mat = principled("polepaint", hexc("2A2A2E"), 0.5)
_pb = pole_mat.node_tree.nodes["Principled BSDF"]
_pb.inputs["Metallic"].default_value = 0.8
_pb.inputs["Roughness"].default_value = 0.5
_pb.inputs["Specular IOR Level"].default_value = 0.5
bpy.ops.mesh.primitive_cylinder_add(radius=0.12, depth=POLE_H,
                                    location=(lamp_plan.x, lamp_plan.y, POLE_H / 2))
pole = bpy.context.object
pole.data.materials.append(pole_mat)
arm_len = 2.6
bpy.ops.mesh.primitive_cylinder_add(radius=0.055, depth=arm_len,
                                    location=(lamp_plan.x - SIDE.x * arm_len / 2,
                                              lamp_plan.y - SIDE.y * arm_len / 2,
                                              POLE_H - 0.1))
arm = bpy.context.object
arm.rotation_euler = (0, math.pi / 2, math.atan2(SIDE.y, SIDE.x))
arm.data.materials.append(pole_mat)
head = Vector((lamp_plan.x - SIDE.x * arm_len, lamp_plan.y - SIDE.y * arm_len, POLE_H - 0.16))

ld = bpy.data.lights.new("sodium", type="SPOT")
ld.color = (0.910, 0.863, 0.784)   # #e8dcc8
ld.energy = LAMP_E
ld.shadow_soft_size = 0.18
ld.spot_size = math.radians(LAMP_SZ)
ld.spot_blend = 0.85
light = bpy.data.objects.new("sodium", ld)
bpy.context.collection.objects.link(light)
light.location = head + Vector((0, 0, -0.30))
aim = Vector((cab_c.x + AXIS.x * 0.5, cab_c.y + AXIS.y * 0.5, 0.0)) - (head + Vector((0, 0, -0.30)))
light.rotation_mode = "QUATERNION"
light.rotation_quaternion = aim.to_track_quat("-Z", "Y")

bulb_mat = principled("bulb", (1.0, 0.7, 0.4), 0.4)
bb = bulb_mat.node_tree.nodes["Principled BSDF"]
bb.inputs["Emission Color"].default_value = (1.0, 0.620, 0.240, 1)
bb.inputs["Emission Strength"].default_value = 2.2
# the lamp's own spill, so the pole and arm read against the black
pd = bpy.data.lights.new("spill", type="POINT")
pd.energy = 140.0
pd.color = (1.0, 0.66, 0.32)
pd.shadow_soft_size = 0.2
po = bpy.data.objects.new("spill", pd)
bpy.context.collection.objects.link(po)
po.location = head + Vector((0, 0, -0.60))

pt2 = bpy.data.lights.new("shaft", type="POINT")
pt2.energy = 70.0
pt2.color = (1.0, 0.66, 0.32)
pt2.shadow_soft_size = 0.3
po2 = bpy.data.objects.new("shaft", pt2)
bpy.context.collection.objects.link(po2)
po2.location = Vector((lamp_plan.x - SIDE.x * 0.42, lamp_plan.y - SIDE.y * 0.42, POLE_H - 0.35))

# the fixture: a shallow metal shade sitting over the bulb
bpy.ops.mesh.primitive_cone_add(radius1=0.42, radius2=0.10, depth=0.22,
                                location=(head.x, head.y, head.z + 0.20))
shade = bpy.context.object
shade.data.materials.append(METAL)
bpy.ops.mesh.primitive_uv_sphere_add(radius=0.13, location=head)
bpy.context.object.data.materials.append(bulb_mat)

# ---------------------------------------------------------------- lit windows on the facades
WIN = principled("window_lit", (1.0, 0.8, 0.55), 0.5)
wn = WIN.node_tree.nodes["Principled BSDF"]
wn.inputs["Emission Color"].default_value = (*hexc("FFB765"), 1)
wn.inputs["Emission Strength"].default_value = 3.0

for i in range(7):
    s = -14.0 + i * 9.5 + random.uniform(-1.6, 1.6)
    h = random.choice([3.9, 4.1, 6.6, 6.8]) + random.uniform(-0.15, 0.15)
    wsize = random.uniform(0.45, 0.62)
    p = INTER + AXIS * s + SIDE * (HOUSE_FACADE - 0.60)
    bpy.ops.mesh.primitive_plane_add(size=wsize, location=(p.x, p.y, h))
    w = bpy.context.object
    w.rotation_mode = "QUATERNION"
    w.rotation_quaternion = SIDE.to_track_quat("Z", "Y")
    wm = WIN.copy()
    wm.name = f"win_lit_{i}"
    _wb = wm.node_tree.nodes["Principled BSDF"]
    _wb.inputs["Emission Strength"].default_value = 1.6 if random.random() < 0.45 else 0.0
    w.data.materials.append(wm)

# ---------------------------------------------------------------- flat materials -> real materials
def nodes_of(m):
    m.use_nodes = True
    return m.node_tree.nodes, m.node_tree.links, m.node_tree.nodes.get("Principled BSDF")

def tex_coord(n, l):
    c = n.new("ShaderNodeTexCoord")
    return c.outputs["Object"]

def setup_house_material(m):
    n, l, b = nodes_of(m)
    if b is None:
        return None
    low = m.name.lower()
    if low.startswith("door"):
        co = tex_coord(n, l)
        wv = n.new("ShaderNodeTexWave")
        wv.wave_type = "BANDS"
        wv.bands_direction = "Z"
        wv.inputs["Scale"].default_value = 6.0
        wv.inputs["Distortion"].default_value = 2.0
        wv.inputs["Detail"].default_value = 3.0
        l.new(co, wv.inputs["Vector"])
        ramp = n.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = 0.25
        ramp.color_ramp.elements[0].color = (*hexc("3A2418"), 1)
        ramp.color_ramp.elements[1].position = 0.80
        ramp.color_ramp.elements[1].color = (*hexc("6B4A32"), 1)
        l.new(wv.outputs["Fac"], ramp.inputs["Fac"])
        l.new(ramp.outputs["Color"], b.inputs["Base Color"])
        bump = n.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.15
        bump.inputs["Distance"].default_value = 0.01
        l.new(wv.outputs["Fac"], bump.inputs["Height"])
        l.new(bump.outputs["Normal"], b.inputs["Normal"])
        b.inputs["Roughness"].default_value = 0.45
        return "door"
    if low.startswith("trim"):
        # flat painted trim: one clean colour, no noise overlay, no variation
        b.inputs["Base Color"].default_value = (*hexc("D8D2C4"), 1)
        b.inputs["Roughness"].default_value = 0.55
        co = tex_coord(n, l)
        noise = n.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 2.0
        noise.inputs["Detail"].default_value = 2.0
        l.new(co, noise.inputs["Vector"])
        bump = n.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.02
        bump.inputs["Distance"].default_value = 0.02
        l.new(noise.outputs["Fac"], bump.inputs["Height"])
        l.new(bump.outputs["Normal"], b.inputs["Normal"])
        return "trim"
    if low.startswith("window") or low == "glass":
        # flat dark glazing, clean trim-coloured mullions, no noise anywhere
        b.inputs["Base Color"].default_value = (*hexc("0B0D10"), 1)
        b.inputs["Transmission Weight"].default_value = 0.0
        b.inputs["Roughness"].default_value = 0.05
        b.inputs["Specular IOR Level"].default_value = 1.0
        b.inputs["IOR"].default_value = 1.45
        co = tex_coord(n, l)
        sep = n.new("ShaderNodeSeparateXYZ")
        l.new(co, sep.inputs[0])

        def _bar(axis, half, thickness):
            sub = n.new("ShaderNodeMath")
            sub.operation = "SUBTRACT"
            sub.inputs[1].default_value = half
            l.new(sep.outputs[axis], sub.inputs[0])
            ab = n.new("ShaderNodeMath")
            ab.operation = "ABSOLUTE"
            l.new(sub.outputs[0], ab.inputs[0])
            lt = n.new("ShaderNodeMath")
            lt.operation = "LESS_THAN"
            lt.inputs[1].default_value = thickness
            l.new(ab.outputs[0], lt.inputs[0])
            return lt
        bar = n.new("ShaderNodeMath")
        bar.operation = "MAXIMUM"
        l.new(_bar("X", 0.5, 0.015).outputs[0], bar.inputs[0])
        l.new(_bar("Z", 0.5, 0.010).outputs[0], bar.inputs[1])
        mixc = n.new("ShaderNodeMix")
        mixc.data_type = "RGBA"
        l.new(bar.outputs[0], mixc.inputs[0])
        mixc.inputs[6].default_value = (*hexc("0B0D10"), 1)
        mixc.inputs[7].default_value = (*hexc("D8D2C4"), 1)
        l.new(mixc.outputs[2], b.inputs["Base Color"])
        return "glass"
    if low.startswith("metal"):
        b.inputs["Base Color"].default_value = (*hexc("2A2A2C"), 1)
        b.inputs["Metallic"].default_value = 0.9
        b.inputs["Roughness"].default_value = 0.55
        co = tex_coord(n, l)
        noise = n.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 30.0
        noise.inputs["Detail"].default_value = 8.0
        l.new(co, noise.inputs["Vector"])
        bump = n.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.1
        l.new(noise.outputs["Fac"], bump.inputs["Height"])
        l.new(bump.outputs["Normal"], b.inputs["Normal"])
        return "metal"
    if low.startswith("basecourse"):
        b.inputs["Roughness"].default_value = 0.6
        co = tex_coord(n, l)
        noise = n.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 14.0
        noise.inputs["Detail"].default_value = 8.0
        l.new(co, noise.inputs["Vector"])
        bump = n.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.10
        l.new(noise.outputs["Fac"], bump.inputs["Height"])
        l.new(bump.outputs["Normal"], b.inputs["Normal"])
        return "stone"
    return None

# ---------------------------------------------------------------- realism pass on the facades
def add_grunge_and_bevel(m):
    n = m.node_tree.nodes
    l = m.node_tree.links
    b = n.get("Principled BSDF")
    if b is None:
        return
    coord = n.new("ShaderNodeTexCoord")
    noise = n.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 3.0
    noise.inputs["Detail"].default_value = 6.0
    noise.inputs["Roughness"].default_value = 0.65
    l.new(coord.outputs["Object"], noise.inputs["Vector"])
    ramp = n.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.35
    ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1)
    ramp.color_ramp.elements[1].position = 0.65
    ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1)
    l.new(noise.outputs["Fac"], ramp.inputs["Fac"])

    # grunge lives in the roughness only: the cladding texture keeps its own colour
    rough = b.inputs["Roughness"]
    rmix = n.new("ShaderNodeMix")
    rmix.data_type = "RGBA"
    rmix.inputs["Factor"].default_value = 0.3
    if rough.links:
        l.new(rough.links[0].from_socket, rmix.inputs[6])
    else:
        rmix.inputs[6].default_value = (0.6, 0.6, 0.6, 1)
    rmix.inputs[7].default_value = (0.85, 0.85, 0.85, 1)
    l.new(ramp.outputs["Color"], rmix.inputs[0])
    l.new(rmix.outputs[2], rough)

    # (bevel moved to a modifier on the nearest house only)

for m in list(bpy.data.materials):
    if not m.use_nodes:
        continue
    kind = setup_house_material(m)
    if kind:
        print("PROBE house-mat", m.name, "->", kind)
        continue
    low = m.name.lower()
    if any(k in low for k in ("wall", "roof")):
        add_grunge_and_bevel(m)
        print("PROBE realism", m.name)

# ---------------------------------------------------------------- UV probe
if house_roots:
    _w = None
    for _ob in [house_roots[0]] + list(house_roots[0].children_recursive):
        if _ob.type != "MESH" or not _ob.data.uv_layers:
            continue
        if any(sl.material and "wall" in sl.material.name.lower() for sl in _ob.material_slots):
            _w = _ob
            break
    if _w is not None:
        _uv = _w.data.uv_layers[0].data
        _us = [d.uv[0] for d in _uv]
        _vs = [d.uv[1] for d in _uv]
        print("PROBE uvm wall %s min(%.3f,%.3f) max(%.3f,%.3f)" % (
            _w.name, min(_us), min(_vs), max(_us), max(_vs)))

# ---------------------------------------------------------------- colour-space audit
for _m in bpy.data.materials:
    if not _m.use_nodes:
        continue
    for _nd in _m.node_tree.nodes:
        if _nd.type != "TEX_IMAGE" or _nd.image is None:
            continue
        _cs = _nd.image.colorspace_settings.name
        _role = "base" if any(lk.to_socket.name == "Base Color" for lk in _nd.outputs["Color"].links) else "data"
        print("PROBE cs", _m.name, _nd.image.name, _cs, _role)
        if _role == "base" and _cs != "sRGB":
            _nd.image.colorspace_settings.name = "sRGB"
            print("PROBE cs fix -> sRGB", _m.name)
        if _role == "data" and _cs == "sRGB":
            _nd.image.colorspace_settings.name = "Non-Color"
            print("PROBE cs fix -> Non-Color", _m.name)

# ---------------------------------------------------------------- texture probe
def _img_of(matname):
    m = bpy.data.materials.get(matname)
    if not m or not m.use_nodes:
        return None
    for nd in m.node_tree.nodes:
        if nd.type == "TEX_IMAGE" and nd.image:
            return nd.image.name
    return None
for _mn in ("Wall", "Roof", "BaseCourse", "wet_asphalt"):
    print("PROBE tex", _mn, "->", _img_of(_mn))

# ---------------------------------------------------------------- street props
PROP_SPECS = [("fire_hydrant", 0.75, -3.0, -6.2), ("trash_can", 1.05, 9.0, -6.4),
              ("mailbox_us", 1.15, -16.0, -6.3), ("telephone_pole", 10.0, 22.0, 7.4)]
for prefix, target_h, s_pos, side_off in PROP_SPECS:
    path = find_glb(prefix)
    if not path:
        print("PROBE prop missing", prefix)
        continue
    pr = import_glb(f"prop_{prefix}", path, drop=DROP_DEFAULT)
    bpy.context.view_layer.update()
    bb = world_bounds(pr)
    h = bb[5] - bb[4]
    if h > 1e-3:
        f = target_h / h
        pr.scale = [c * f for c in pr.scale]
        bpy.context.view_layer.update()
    pr.rotation_euler = (0, 0, math.atan2(AXIS.y, AXIS.x) + random.uniform(-0.3, 0.3))
    pr.location = INTER + AXIS * s_pos + SIDE * side_off
    bpy.context.view_layer.update()
    ground(pr)
    bb = world_bounds(pr)
    print(f"PROBE prop {prefix} h={bb[5]-bb[4]:.2f} at s={s_pos} off={side_off}")

# ---------------------------------------------------------------- haze
bpy.ops.mesh.primitive_cube_add(size=1, location=(INTER.x + AXIS.x * 2.0, INTER.y + AXIS.y * 2.0, 6.0))
haze = bpy.context.object
haze.scale = (240, 240, 60)
haze.display_type = "BOUNDS"
vol = bpy.data.materials.new("haze")
vol.use_nodes = True
vn = vol.node_tree.nodes
pv = vn.new("ShaderNodeVolumePrincipled")
pv.inputs["Density"].default_value = 0.0016
pv.inputs["Color"].default_value = (0.102, 0.102, 0.118, 1)   # #1A1A1E
vol.node_tree.links.new(pv.outputs[0], vn["Material Output"].inputs["Volume"])
_tr = vn.new("ShaderNodeBsdfTransparent")
vol.node_tree.links.new(_tr.outputs[0], vn["Material Output"].inputs["Surface"])
haze.data.materials.append(vol)
# TEST: remove haze
bpy.data.objects.remove(haze, do_unlink=True)

# ---------------------------------------------------------------- tree line on the horizon
_tree_mat = bpy.data.materials.new("tree_silhouette")
_tree_mat.use_nodes = True
_tb = _tree_mat.node_tree.nodes["Principled BSDF"]
_tb.inputs["Base Color"].default_value = (0.0009, 0.0012, 0.0016, 1)   # #050608
_tb.inputs["Roughness"].default_value = 0.95
_tb.inputs["Specular IOR Level"].default_value = 0.1
random.seed(11)
_ntr = 0
_lat = -110.0
while _lat < 110.0:
    _dist = random.uniform(118.0, 182.0)
    if random.random() < 0.12:
        _h = random.uniform(14.0, 18.0)
        _r = random.uniform(2.2, 3.4)
    else:
        _h = random.uniform(5.0, 12.0)
        _r = random.uniform(1.25, 2.2)
    _base = random.uniform(-0.5, 3.0)      # bases at different heights: no straight line
    _pp = INTER + AXIS * _dist + SIDE * _lat
    bpy.ops.mesh.primitive_cone_add(vertices=7, radius1=_r, radius2=0.0, depth=_h,
                                    location=(_pp.x, _pp.y, _base + _h / 2))
    _to = bpy.context.object
    _to.rotation_euler = (0, 0, random.uniform(0, math.tau))
    _to.data.materials.append(_tree_mat)
    _ntr += 1
    _lat += random.uniform(0.2, 0.8)
print("PROBE trees", _ntr)

# ---------------------------------------------------------------- moon + moonlight
_moon_dir = None
try:
    _fwd0 = Vector((AXIS.x, AXIS.y, 0.0)).normalized()
except Exception:
    _fwd0 = AXIS.copy()
_az = math.atan2(_fwd0.y, _fwd0.x) + math.radians(7.0)   # left of the axis
_el = math.radians(15.0)
_moon_dir = Vector((math.cos(_az) * math.cos(_el), math.sin(_az) * math.cos(_el), math.sin(_el)))
moon_pos = Vector((INTER.x, INTER.y, 0.0)) + _moon_dir * 400.0
print("PROBE moon removed from frame")
sd = bpy.data.lights.new("moonlight", type="SUN")
sd.color = (0.486, 0.576, 0.722)   # #7C93B8
sd.energy = SUN_E
sd.angle = math.radians(2.5)
so = bpy.data.objects.new("moonlight", sd)
bpy.context.collection.objects.link(so)
so.rotation_mode = "QUATERNION"
# the moonlight is lifted to 35 deg so it rakes the roofs; the visible moon disc
# stays at 15 deg, where the 35 mm frame actually holds it
_el_sun = math.radians(SUN_EL)
_sun_dir = Vector((math.cos(_az) * math.cos(_el_sun), math.sin(_az) * math.cos(_el_sun), math.sin(_el_sun)))
so.rotation_quaternion = _sun_dir.to_track_quat("Z", "Y")
print("PROBE sun el %.0f energy %.2f skydark %.2f asph %.2f lamp %.0f spot %.0f" % (SUN_EL, SUN_E, SKYDARK, ASPH, LAMP_E, LAMP_SZ))
print("PROBE moon dir %.2f %.2f %.2f" % (_moon_dir.x, _moon_dir.y, _moon_dir.z))

# ---------------------------------------------------------------- camera (built, not guessed)
D_CAM = 14.0
cam_data = bpy.data.cameras.new("cam")
cam_data.lens = 35.0
cam_data.sensor_width = 36.0
cam_data.sensor_fit = "HORIZONTAL"
cam = bpy.data.objects.new("cam", cam_data)
bpy.context.collection.objects.link(cam)
scene.camera = cam
cam_data.dof.use_dof = True
cam_data.dof.aperture_fstop = 5.6

LAT = 8.2
cam_plan = Vector((cab_c.x, cab_c.y, 0)) - AXIS * D_CAM + SIDE * LAT
look_plan = INTER + AXIS * 20.0 + SIDE * -5.6
look = Vector((look_plan.x, look_plan.y, 0.0))
cam.location = Vector((cam_plan.x, cam_plan.y, 1.50))
look.z = roof + 2.30
fwd = (look - Vector(cam.location)).normalized()
cam.rotation_mode = "QUATERNION"
cam.rotation_quaternion = fwd.to_track_quat("-Z", "Y")
bpy.context.view_layer.update()

from bpy_extras.object_utils import world_to_camera_view
for nm, ob in (("cab", cab),):
    if not ob:
        continue
    bb2 = world_bounds(ob)
    c = Vector(((bb2[0] + bb2[1]) / 2, (bb2[2] + bb2[3]) / 2, (bb2[4] + bb2[5]) / 2))
    nd = world_to_camera_view(scene, cam, c)
    print(f"PROBE NDC {nm} x={nd.x:.2f} y={nd.y:.2f} depth={nd.z:.2f}")
for nm, pt in (("moon", moon_pos), ("pole_base", Vector((lamp_plan.x, lamp_plan.y, 0.0))),
               ("pole_top", Vector((lamp_plan.x, lamp_plan.y, POLE_H))),
               ("head", head)):
    nd = world_to_camera_view(scene, cam, pt)
    print(f"PROBE NDC {nm} x={nd.x:.2f} y={nd.y:.2f} depth={nd.z:.2f}")
print("PROBE spotdir %.2f %.2f %.2f head=(%.1f,%.1f,%.1f)" % ((aim.normalized()).x, (aim.normalized()).y, (aim.normalized()).z, head.x, head.y, head.z))
if cab:
    cam_data.dof.focus_object = cab
print(f"PROBE cam ({cam.location.x:.1f},{cam.location.y:.1f},{cam.location.z:.1f}) "
      f"look ({look.x:.1f},{look.y:.1f},{look.z:.1f}) fwd ({fwd.x:.2f},{fwd.y:.2f},{fwd.z:.2f})")

CABCLOSE = "--cabcloseup" in argv
if CABCLOSE and cab:
    _cc = Vector((cab_c.x, cab_c.y, 1.00))
    _cp = Vector((cab_c.x, cab_c.y, 0)) + SIDE * 4.2 - AXIS * 1.6
    cam.location = Vector((_cp.x, _cp.y, 1.35))
    cam.rotation_quaternion = (_cc - Vector(cam.location)).normalized().to_track_quat("-Z", "Y")
    cam_data.lens = 50.0
    cam_data.dof.use_dof = False
    print("PROBE cabcloseup cam (%.1f,%.1f,%.1f)" % (cam.location.x, cam.location.y, cam.location.z))

# ---------------------------------------------------------------- lit-window audit
_lit = [o for o in bpy.context.scene.objects
        if o.type == "MESH" and any(sl.material and "lit" in sl.material.name.lower() for sl in o.material_slots)]
print("PROBE litwin count", len(_lit))
# a lit window on a house far enough down the street reads as a rectangle
# floating in the sky: keep only the ones whose facade is actually in shot
for _o in list(_lit):
    _c = _o.matrix_world.translation
    if (Vector(cam.location) - _c).length > 25.0:
        print("PROBE litwin drop", _o.name)
        bpy.data.objects.remove(_o, do_unlink=True)

CLOSEUP = "--closeup" in argv
if CLOSEUP:
    _cu = INTER + AXIS * 6.0 + SIDE * (HOUSE_FACADE - 7.0)
    cam.location = Vector((_cu.x, _cu.y, 3.2))
    _tgt = INTER + AXIS * 6.0 + SIDE * HOUSE_FACADE
    _tgt = Vector((_tgt.x, _tgt.y, 3.4))
    cam.rotation_quaternion = (_tgt - cam.location).normalized().to_track_quat("-Z", "Y")
    cam_data.lens = 50.0

if TOP:
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = 70.0
    cam.location = Vector((INTER.x, INTER.y, 60.0))
    cam.rotation_euler = (0, 0, 0)
if DBGLIGHT:
    sd = bpy.data.lights.new("dbg", type="SUN")
    sd.energy = 3.0
    so = bpy.data.objects.new("dbg", sd)
    bpy.context.collection.objects.link(so)
    so.rotation_euler = (math.radians(55), 0, math.radians(30))

# ---------------------------------------------------------------- compositor: moon glow
scene.use_nodes = True
ct = scene.node_tree
for _cn in list(ct.nodes):
    ct.nodes.remove(_cn)
_rl = ct.nodes.new("CompositorNodeRLayers")
_gl = ct.nodes.new("CompositorNodeGlare")
_gl.glare_type = "FOG_GLOW"
try:
    _gl.quality = "HIGH"
except Exception:
    pass
for _key, _val in (("Threshold", 1.0), ("Size", 7), ("Strength", 1.0)):
    if _key in _gl.inputs:
        try:
            _gl.inputs[_key].default_value = _val
        except Exception as _e:
            print("PROBE glare skip", _key, _e)
print("PROBE glare fog_glow threshold 1.0 size 7")
_em = ct.nodes.new("CompositorNodeEllipseMask")
_em.width = 1.15
_em.height = 1.15
_bl = ct.nodes.new("CompositorNodeBlur")
try:
    _bl.filter_type = "GAUSS"
except Exception:
    pass
_bl.size_x = 260
_bl.size_y = 260
ct.links.new(_em.outputs[0], _bl.inputs[0])
_vig = ct.nodes.new("CompositorNodeValToRGB")
_vig.color_ramp.elements[0].position = 0.05
_vig.color_ramp.elements[0].color = (0.55, 0.55, 0.55, 1)
_vig.color_ramp.elements[1].position = 0.70
_vig.color_ramp.elements[1].color = (1, 1, 1, 1)
ct.links.new(_bl.outputs[0], _vig.inputs["Fac"])
_dep = ct.nodes.new("CompositorNodeMapRange")
print("PROBE rl outs", [o.name for o in _rl.outputs])
_dz = next((o for o in _rl.outputs if o.name in ("Depth", "Z", "Mist")), _rl.outputs[0])
print("PROBE depth socket", _dz.name)
ct.links.new(_dz, _dep.inputs[0])
_dep.inputs[1].default_value = 60.0
_dep.inputs[2].default_value = 400.0
_dep.inputs[3].default_value = 0.0
_dep.inputs[4].default_value = 0.96
_fog = ct.nodes.new("CompositorNodeMixRGB")
_fog.blend_type = "MIX"
ct.links.new(_dep.outputs[0], _fog.inputs[0])
ct.links.new(_gl.outputs["Image"], _fog.inputs[1])
_fog.inputs[2].default_value = (0.0018, 0.0024, 0.0032, 1)   # #06080A
print("PROBE distance fog on")
_vmul = ct.nodes.new("CompositorNodeMixRGB")
_vmul.blend_type = "MULTIPLY"
_vmul.inputs["Fac"].default_value = 1.0
ct.links.new(_fog.outputs[0], _vmul.inputs[1])
ct.links.new(_vig.outputs[0], _vmul.inputs[2])
_cmp = ct.nodes.new("CompositorNodeComposite")
ct.links.new(_rl.outputs["Image"], _gl.inputs["Image"])
_gtex = bpy.data.textures.new("grain", type="CLOUDS")
_gtex.noise_scale = 0.0012
_gtex.noise_depth = 0
_gn = ct.nodes.new("CompositorNodeTexture")
_gn.texture = _gtex
_gmap = ct.nodes.new("CompositorNodeMapRange")
_gmap.inputs[1].default_value = 0.0
_gmap.inputs[2].default_value = 1.0
_gmap.inputs[3].default_value = -0.0022
_gmap.inputs[4].default_value = 0.0022
ct.links.new(_gn.outputs["Color"], _gmap.inputs[0])
_gpad = ct.nodes.new("CompositorNodeMixRGB")
_gpad.blend_type = "ADD"
_gpad.inputs["Fac"].default_value = 1.0
ct.links.new(_vmul.outputs[0], _gpad.inputs[1])
ct.links.new(_gmap.outputs[0], _gpad.inputs[2])
ct.links.new(_gpad.outputs[0], _cmp.inputs["Image"])
print("PROBE vignette on + grain")

# ---------------------------------------------------------------- animation
ANIM = "--anim" in argv
FR_END = int(arg("--frameend", "648"))
if ANIM:
    scene.frame_start = 1
    scene.frame_end = FR_END
    # camera: 3 m push over the shot, eased in and out, frame 1 unchanged
    cam.rotation_mode = "XYZ"
    cam.rotation_euler = cam.rotation_quaternion.to_euler()
    _start = cam.location.copy()
    cam.keyframe_insert("location", frame=1)
    cam.keyframe_insert("rotation_euler", frame=1)
    cam.location = _start + fwd * 2.2
    cam.keyframe_insert("location", frame=FR_END)
    cam.keyframe_insert("rotation_euler", frame=FR_END)
    for _fc in cam.animation_data.action.fcurves:
        for _kp in _fc.keyframe_points:
            _kp.interpolation = "BEZIER"
            _kp.handle_left_type = "AUTO_CLAMPED"
            _kp.handle_right_type = "AUTO_CLAMPED"
        if _fc.data_path == "rotation_euler" and _fc.array_index in (0, 1):
            _nm = _fc.modifiers.new("NOISE")
            _nm.strength = 0.0052          # ~0.3 deg of handheld drift
            _nm.scale = 70.0
            _nm.phase = random.uniform(0, 100)
    print("PROBE anim push 2.2m handheld 0.3deg")
    # lamp: irregular +-4% flicker, a new value every 3-5 frames
    random.seed(23)
    _f = 1
    while _f <= FR_END:
        _ramp = 1.0 - 0.12 * ((_f - 1) / max(FR_END - 1, 1))   # the sodium settles: 100% -> 88%
        ld.energy = LAMP_E * _ramp * random.uniform(0.96, 1.04)
        ld.keyframe_insert("energy", frame=_f)
        _f += random.randint(3, 5)
    for _fc in ld.animation_data.action.fcurves:
        for _kp in _fc.keyframe_points:
            _kp.interpolation = "LINEAR"
    print("PROBE anim lamp flicker 4pct + 100->88pct ramp")
    # grain: a new offset every frame
    _off = _gn.inputs["Offset"]
    random.seed(97)
    for _fr in range(1, FR_END + 1):
        _off.default_value = (random.uniform(0, 40), random.uniform(0, 40), 0.0)
        _off.keyframe_insert("default_value", frame=_fr)
    print("PROBE grain animated")

import time
def _parse_frames(spec):
    out = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-")
            out.extend(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    return out

FRAMES = _parse_frames(arg("--frames", str(FRAME)))
print(f"PROBE res {scene.render.resolution_x}x{scene.render.resolution_y} "
      f"pct {scene.render.resolution_percentage} samples {scene.cycles.samples}")
for fr in FRAMES:
    scene.frame_set(fr)
    scene.render.filepath = os.path.join(OUT, "frame_%04d.png" % fr)
    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    dt = time.time() - t0
    print(f"PROBE frametime {fr} {dt:.1f}s")
    try:
        im = bpy.data.images.load(scene.render.filepath)
        px = list(im.pixels)
        n = len(px) // 4
        tot = 0.0
        cnt = 0
        for i in range(0, n, 7):
            tot += 0.2126 * px[4 * i] + 0.7152 * px[4 * i + 1] + 0.0722 * px[4 * i + 2]
            cnt += 1
        print(f"PROBE meanlum {fr} {tot / max(cnt, 1):.4f}")
        bpy.data.images.remove(im)
    except Exception as e:
        print("PROBE meanlum failed", e)
    print("PROBE rendered", scene.render.filepath)
