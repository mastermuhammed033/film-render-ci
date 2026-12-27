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
scene.view_settings.exposure = 0.6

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

bg_sky = nt.nodes.new("ShaderNodeBackground")
bg_sky.inputs[1].default_value = 0.45
sky_path = os.path.join(ASSETS, "dikhololo_night_2k.hdr")
if os.path.exists(sky_path):
    env = nt.nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(sky_path)
    mapn = nt.nodes.new("ShaderNodeMapping")
    mapn.inputs["Rotation"].default_value = (0, 0, math.radians(SKY_ROT))
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(tc.outputs["Generated"], mapn.inputs["Vector"])
    nt.links.new(mapn.outputs[0], env.inputs["Vector"])
    nt.links.new(env.outputs[0], bg_sky.inputs[0])
else:
    bg_sky.inputs[0].default_value = (0.004, 0.005, 0.008, 1)

bg_ref = nt.nodes.new("ShaderNodeBackground")
bg_ref.inputs[1].default_value = 0.15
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
bg_dark.inputs[1].default_value = 0.045
if os.path.exists(sky_path):
    nt.links.new(env.outputs[0], bg_dark.inputs[0])
else:
    bg_dark.inputs[0].default_value = (0.002, 0.002, 0.004, 1)
mix2 = nt.nodes.new("ShaderNodeMixShader")
nt.links.new(lp.outputs["Is Camera Ray"], mix2.inputs[0])
nt.links.new(mix.outputs[0], mix2.inputs[1])
nt.links.new(bg_dark.outputs[0], mix2.inputs[2])
nt.links.new(mix2.outputs[0], wout.inputs[0])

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
    mapping.inputs["Scale"].default_value = (0.25, 0.25, 0.25)
    l.new(coord.outputs["Object"], mapping.inputs["Vector"])

    albedo = os.path.join(ASSETS, "mat_asphalt_processed_1024.png")
    tex = n.new("ShaderNodeTexImage")
    l.new(mapping.outputs[0], tex.inputs["Vector"])
    if os.path.exists(albedo):
        tex.image = bpy.data.images.load(albedo)
        tex.image.colorspace_settings.name = "sRGB"
        dark = n.new("ShaderNodeMix")
        dark.data_type = "RGBA"
        dark.blend_type = "MULTIPLY"
        dark.inputs["Factor"].default_value = 1.0
        l.new(tex.outputs["Color"], dark.inputs[6])
        dark.inputs[7].default_value = (0.25, 0.25, 0.25, 1)
        l.new(dark.outputs[2], bsdf.inputs["Base Color"])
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
        vm.inputs["Scale"].default_value = (0.25, 0.25, 0.25)
        l.new(coord.outputs["Object"], vm.inputs["Vector"])
        l.new(vm.outputs[0], var.inputs["Vector"])
        ramp = n.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = 0.10
        ramp.color_ramp.elements[0].color = (0.12, 0.12, 0.12, 1)
        ramp.color_ramp.elements[1].position = 0.90
        ramp.color_ramp.elements[1].color = (0.35, 0.35, 0.35, 1)
        l.new(var.outputs["Color"], ramp.inputs["Fac"])
        rfac = ramp.outputs["Color"]
    if rfac is None:
        rgb = n.new("ShaderNodeRGB")
        rgb.outputs[0].default_value = (0.40, 0.40, 0.40, 1)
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
    g.color_ramp.elements[1].color = (0.45, 0.45, 0.45, 1)
    l.new(lw.outputs["Facing"], g.inputs["Fac"])
    fmix = n.new("ShaderNodeMix")
    fmix.data_type = "RGBA"
    fmix.inputs["Factor"].default_value = 0.55
    l.new(nmix.outputs[2], fmix.inputs[6])
    l.new(g.outputs["Color"], fmix.inputs[7])
    l.new(lw.outputs["Facing"], fmix.inputs[0])
    l.new(fmix.outputs[2], bsdf.inputs["Roughness"])

    if os.path.exists(albedo):
        bump = n.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.25
        bump.inputs["Distance"].default_value = 0.03
        l.new(tex.outputs["Color"], bump.inputs["Height"])
        l.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    bsdf.inputs["Specular IOR Level"].default_value = 1.0
    bsdf.inputs["Coat Weight"].default_value = 0.0
    return m

ASPHALT = asphalt_material()
CONCRETE = principled("concrete", (0.09, 0.088, 0.085), 0.82)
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
           3.0, CONCRETE, z=0.14)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(INTER + SIDE * (inner + 0.08)).to_tuple())
    curb = bpy.context.object
    curb.scale = (70, 0.16, 0.16)
    curb.rotation_euler = (0, 0, math.atan2(AXIS.y, AXIS.x))
    curb.location.z = 0.14
    curb.data.materials.append(CONCRETE)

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
if house_roots:
    near = min(house_roots, key=lambda r: (r.location - INTER).length)
    nmesh = 0
    for ob in [near] + list(near.children_recursive):
        if ob.type == "MESH":
            bv = ob.modifiers.new("bev", "BEVEL")
            bv.width = 0.02
            bv.segments = 2
            bv.limit_method = "ANGLE"
            bv.angle_limit = math.radians(40)
            nmesh += 1
    print("PROBE bevel house", near.name, "meshes", nmesh)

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
cab_plan = INTER - SIDE * 4.7 + AXIS * 0.0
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
    roof = cb[5]
else:
    cab_c = Vector((cab_plan.x, cab_plan.y, 0))
    roof = 2.0

# ---------------------------------------------------------------- cab materials
def hexc(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    return tuple((v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4) for v in c)

TAXI = hexc("F2C31A")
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
            if "glass" in low:
                b.inputs["Base Color"].default_value = (0.02, 0.024, 0.03, 1)
                b.inputs["Roughness"].default_value = 0.08
                b.inputs["Specular IOR Level"].default_value = 1.0
                b.inputs["Transmission Weight"].default_value = 0.0
                kind = "glass"
            elif low == "car body":
                b.inputs["Base Color"].default_value = (*TAXI, 1)
                b.inputs["Metallic"].default_value = 0.3
                b.inputs["Roughness"].default_value = 0.3
                kind = "taxi-body"
            elif "velg" in low:
                b.inputs["Base Color"].default_value = (*hexc("C9C9C9"), 1)
                b.inputs["Metallic"].default_value = 1.0
                b.inputs["Roughness"].default_value = 0.12
                kind = "rim"
            elif "int lamp" in low:
                b.inputs["Emission Color"].default_value = (*hexc("FFD9A0"), 1)
                b.inputs["Emission Strength"].default_value = 0.6
                kind = "salon-lamp"
            elif "black window" in low:
                b.inputs["Base Color"].default_value = (0.01, 0.01, 0.01, 1)
                b.inputs["Roughness"].default_value = 0.2
                kind = "black-window"
            elif any(k in low for k in ("steel", "chrome", "metal", "bumper")):
                b.inputs["Base Color"].default_value = (0.85, 0.85, 0.87, 1)
                b.inputs["Metallic"].default_value = 1.0
                b.inputs["Roughness"].default_value = 0.15
                kind = "metal"
            elif any(k in low for k in ("tire", "tyre", "rubber", "wheel")):
                b.inputs["Base Color"].default_value = (0.02, 0.02, 0.02, 1)
                b.inputs["Roughness"].default_value = 0.8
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

# rim light behind the cab so the silhouette separates from the black
if cab:
    rd = bpy.data.lights.new("rim", type="AREA")
    rd.shape = "RECTANGLE"
    rd.size = 1.2
    rd.size_y = 0.4
    rd.energy = 30.0
    rd.color = (1.0, 0.88, 0.70)
    ro = bpy.data.objects.new("rim", rd)
    bpy.context.collection.objects.link(ro)
    rim_pos = Vector((cab_c.x, cab_c.y, 0)) + AXIS * -3.2 + SIDE * 2.6
    ro.location = Vector((rim_pos.x, rim_pos.y, 1.1))
    ro.rotation_mode = "QUATERNION"
    ro.rotation_quaternion = (Vector((cab_c.x, cab_c.y, 1.0)) - ro.location).normalized().to_track_quat("-Z", "Y")

# ---------------------------------------------------------------- the one lamp
LAMP_S = 4.0                      # metres along the street from the cab
lamp_plan = INTER + SIDE * 5.4 + AXIS * LAMP_S
POLE_H = 7.6
pole_mat = principled("polepaint", hexc("43474F"), 0.5)
_pb = pole_mat.node_tree.nodes["Principled BSDF"]
_pb.inputs["Metallic"].default_value = 0.0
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
ld.color = (1.0, 0.60, 0.24)
ld.energy = 26000.0
ld.shadow_soft_size = 0.18
ld.spot_size = math.radians(38)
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
    w.data.materials.append(WIN)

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
        co = tex_coord(n, l)
        noise = n.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 12.0
        noise.inputs["Detail"].default_value = 6.0
        l.new(co, noise.inputs["Vector"])
        ramp = n.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = 0.40
        ramp.color_ramp.elements[1].position = 0.60
        l.new(noise.outputs["Fac"], ramp.inputs["Fac"])
        mul = n.new("ShaderNodeMix")
        mul.data_type = "RGBA"
        mul.blend_type = "MULTIPLY"
        mul.inputs["Factor"].default_value = 0.85
        mul.inputs[6].default_value = (*hexc("D8D2C4"), 1)
        l.new(ramp.outputs["Color"], mul.inputs[7])
        l.new(mul.outputs[2], b.inputs["Base Color"])
        bump = n.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.08
        l.new(noise.outputs["Fac"], bump.inputs["Height"])
        l.new(bump.outputs["Normal"], b.inputs["Normal"])
        rr = n.new("ShaderNodeValToRGB")
        rr.color_ramp.elements[0].position = 0.3
        rr.color_ramp.elements[0].color = (0.35, 0.35, 0.35, 1)
        rr.color_ramp.elements[1].position = 0.7
        rr.color_ramp.elements[1].color = (0.65, 0.65, 0.65, 1)
        l.new(noise.outputs["Fac"], rr.inputs["Fac"])
        l.new(rr.outputs["Color"], b.inputs["Roughness"])
        return "trim"
    if low.startswith("window") or low == "glass":
        b.inputs["Base Color"].default_value = (*hexc("0B0D10"), 1)
        b.inputs["Transmission Weight"].default_value = 0.0
        b.inputs["Roughness"].default_value = 0.08
        b.inputs["Specular IOR Level"].default_value = 1.0
        b.inputs["IOR"].default_value = 1.45
        # glazing bars, faked in the shader: two band patterns crossed
        co = tex_coord(n, l)
        w1 = n.new("ShaderNodeTexWave")
        w1.wave_type = "BANDS"
        w1.bands_direction = "X"
        w1.inputs["Scale"].default_value = 1.7
        l.new(co, w1.inputs["Vector"])
        w2 = n.new("ShaderNodeTexWave")
        w2.wave_type = "BANDS"
        w2.bands_direction = "Z"
        w2.inputs["Scale"].default_value = 1.7
        l.new(co, w2.inputs["Vector"])
        mulw = n.new("ShaderNodeMath")
        mulw.operation = "MULTIPLY"
        l.new(w1.outputs["Fac"], mulw.inputs[0])
        l.new(w2.outputs["Fac"], mulw.inputs[1])
        bar = n.new("ShaderNodeValToRGB")
        bar.color_ramp.elements[0].position = 0.12
        bar.color_ramp.elements[0].color = (0, 0, 0, 1)
        bar.color_ramp.elements[1].position = 0.22
        bar.color_ramp.elements[1].color = (1, 1, 1, 1)
        l.new(mulw.outputs[0], bar.inputs["Fac"])
        mixc = n.new("ShaderNodeMix")
        mixc.data_type = "RGBA"
        mixc.inputs["Factor"].default_value = 0.0
        l.new(bar.outputs["Color"], mixc.inputs[0])
        mixc.inputs[6].default_value = (*hexc("0B0D10"), 1)
        mixc.inputs[7].default_value = (*hexc("05060A"), 1)
        l.new(mixc.outputs[2], b.inputs["Base Color"])
        bump = n.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.6
        bump.inputs["Distance"].default_value = 0.02
        l.new(bar.outputs["Color"], bump.inputs["Height"])
        l.new(bump.outputs["Normal"], b.inputs["Normal"])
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
        noise.inputs["Scale"].default_value = 40.0
        noise.inputs["Detail"].default_value = 8.0
        l.new(co, noise.inputs["Vector"])
        bump = n.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.3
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
    noise.inputs["Scale"].default_value = 8.0
    noise.inputs["Detail"].default_value = 6.0
    noise.inputs["Roughness"].default_value = 0.65
    l.new(coord.outputs["Object"], noise.inputs["Vector"])
    ramp = n.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.35
    ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1)
    ramp.color_ramp.elements[1].position = 0.65
    ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1)
    l.new(noise.outputs["Fac"], ramp.inputs["Fac"])

    base = b.inputs["Base Color"]
    if base.links:
        src = base.links[0].from_socket
        mul = n.new("ShaderNodeMix")
        mul.data_type = "RGBA"
        mul.blend_type = "MULTIPLY"
        mul.inputs["Factor"].default_value = 0.92
        l.new(src, mul.inputs[6])
        l.new(ramp.outputs["Color"], mul.inputs[7])
        l.new(mul.outputs[2], base)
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
haze.scale = (120, 120, 45)
haze.display_type = "BOUNDS"
vol = bpy.data.materials.new("haze")
vol.use_nodes = True
vn = vol.node_tree.nodes
pv = vn.new("ShaderNodeVolumePrincipled")
pv.inputs["Density"].default_value = 0.0
pv.inputs["Color"].default_value = (0.55, 0.55, 0.6, 1)
vol.node_tree.links.new(pv.outputs[0], vn["Material Output"].inputs["Volume"])
haze.data.materials.append(vol)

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
for nm, pt in (("pole_base", Vector((lamp_plan.x, lamp_plan.y, 0.0))),
               ("pole_top", Vector((lamp_plan.x, lamp_plan.y, POLE_H))),
               ("head", head)):
    nd = world_to_camera_view(scene, cam, pt)
    print(f"PROBE NDC {nm} x={nd.x:.2f} y={nd.y:.2f} depth={nd.z:.2f}")
print("PROBE spotdir %.2f %.2f %.2f head=(%.1f,%.1f,%.1f)" % ((aim.normalized()).x, (aim.normalized()).y, (aim.normalized()).z, head.x, head.y, head.z))
if cab:
    cam_data.dof.focus_object = cab
print(f"PROBE cam ({cam.location.x:.1f},{cam.location.y:.1f},{cam.location.z:.1f}) "
      f"look ({look.x:.1f},{look.y:.1f},{look.z:.1f}) fwd ({fwd.x:.2f},{fwd.y:.2f},{fwd.z:.2f})")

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

import time
FRAMES = [int(x) for x in arg("--frames", str(FRAME)).split(",") if x.strip()]
print(f"PROBE res {scene.render.resolution_x}x{scene.render.resolution_y} "
      f"pct {scene.render.resolution_percentage} samples {scene.cycles.samples}")
for fr in FRAMES:
    scene.frame_set(fr)
    scene.render.filepath = os.path.join(OUT, "frame_%04d.png" % fr)
    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    dt = time.time() - t0
    print(f"PROBE frametime {fr} {dt:.1f}s")
    print("PROBE rendered", scene.render.filepath)
