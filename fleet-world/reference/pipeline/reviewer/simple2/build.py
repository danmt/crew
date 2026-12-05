# Clean, soft-edged hard-surface rebuild of the Claude droid.
# Usage: bl.sh -b --python build_simple.py -- out.blend
# Every part is a closed primitive (chamfered prism / rounded box / cylinder / sphere) placed on the
# baseline's bone layout, so skinning is rigid by construction. Edges are softened with a Bevel
# modifier (angle-limited) + Weighted Normal, which keeps big planes flat and edges catching light.
import bpy, bmesh, sys, math, random
import numpy as np
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index("--") + 1:]
OUT = argv[0]
bpy.ops.wm.read_factory_settings(use_empty=True)
SC = bpy.context.scene
P = "mixamorig:"

# ---------------------------------------------------------------- skeleton table (copied from rig.py)
Y = -0.03
J = {}
def b(name, head, tail, parent=None):
    J[name] = (Vector(head), Vector(tail), parent)
b("Hips", (0, Y, 0.88), (0, Y, 0.96))
b("Spine", (0, Y, 0.96), (0, Y, 1.05), "Hips")
b("Spine1", (0, Y, 1.05), (0, Y, 1.16), "Spine")
b("Spine2", (0, Y, 1.16), (0, Y, 1.42), "Spine1")
b("Neck", (0, -0.02, 1.42), (0, -0.02, 1.52), "Spine2")
b("Head", (0, -0.02, 1.52), (0, -0.02, 1.70), "Neck")
b("HeadTop_End", (0, -0.02, 1.70), (0, -0.02, 1.80), "Head")
for side, s in (("Left", 1), ("Right", -1)):
    b(f"{side}Shoulder", (0.07 * s, Y, 1.36), (0.27 * s, -0.02, 1.29), "Spine2")
    b(f"{side}Arm", (0.27 * s, -0.02, 1.29), (0.395 * s, -0.02, 1.07), f"{side}Shoulder")
    b(f"{side}ForeArm", (0.395 * s, -0.02, 1.07), (0.52 * s, -0.02, 0.85), f"{side}Arm")
    b(f"{side}Hand", (0.52 * s, -0.02, 0.85), (0.585 * s, -0.02, 0.76), f"{side}ForeArm")
    b(f"{side}HandMiddle1", (0.585 * s, -0.02, 0.76), (0.63 * s, -0.02, 0.68), f"{side}Hand")
    b(f"{side}UpLeg", (0.12 * s, Y, 0.84), (0.12 * s, -0.05, 0.46), "Hips")
    b(f"{side}Leg", (0.12 * s, -0.05, 0.46), (0.12 * s, -0.06, 0.14), f"{side}UpLeg")
    b(f"{side}Foot", (0.12 * s, -0.06, 0.14), (0.12 * s, -0.17, 0.04), f"{side}Leg")
    b(f"{side}ToeBase", (0.12 * s, -0.17, 0.04), (0.12 * s, -0.27, 0.03), f"{side}Foot")
    b(f"{side}Toe_End", (0.12 * s, -0.27, 0.03), (0.12 * s, -0.33, 0.03), f"{side}ToeBase")

# ---------------------------------------------------------------- materials
MATS = {}
def mat(name, col, metal=0.5, rough=0.5):
    m = bpy.data.materials.new(name); m.use_nodes = True
    bs = m.node_tree.nodes["Principled BSDF"]
    bs.inputs["Base Color"].default_value = (*col, 1)
    bs.inputs["Metallic"].default_value = metal
    bs.inputs["Roughness"].default_value = rough
    m.diffuse_color = (*col, 1)
    MATS[name] = m; return m
mat("Body", (0.055, 0.066, 0.095), 0.6, 0.4)       # slate gunmetal armour
mat("BodyLight", (0.2, 0.205, 0.21), 0.75, 0.33)     # worn steel top caps
mat("Dark", (0.03, 0.032, 0.038), 0.7, 0.45)         # joints, core, cuffs
mat("Rubber", (0.016, 0.016, 0.018), 0.1, 0.6)       # waist ribs, cables
mat("GlowSlot", (0.24, 0.075, 0.015), 0.0, 0.45)     # dark-amber recesses (glow geo added later)
mat("Gold", (0.62, 0.42, 0.10), 0.3, 0.55)           # C7 /// stencil
mat("PlateNew", (0.085, 0.12, 0.19), 0.8, 0.32)      # strap: newer, bluer steel
mat("PlateCrude", (0.045, 0.043, 0.041), 0.5, 0.8)   # welded over-plate
mat("Bolt", (0.40, 0.385, 0.35), 0.9, 0.35)
mat("Torn", (0.012, 0.011, 0.01), 0.0, 0.6)         # gouges, bite, crack interiors
mat("Chrome", (0.70, 0.70, 0.68), 1.0, 0.2)

# ---------------------------------------------------------------- geometry helpers
PARTS = []   # (obj, bone, bevel_width, bevel_segments)
def offset_poly(pts, c):
    pts = [Vector(p) for p in pts]
    n = len(pts)
    area = sum(pts[i].x * pts[(i + 1) % n].y - pts[(i + 1) % n].x * pts[i].y for i in range(n))
    sgn = 1 if area > 0 else -1
    out = []
    for i in range(n):
        a, p, q = pts[i - 1], pts[i], pts[(i + 1) % n]
        d1 = (p - a).normalized(); d2 = (q - p).normalized()
        n1 = Vector((-d1.y, d1.x)) * sgn; n2 = Vector((-d2.y, d2.x)) * sgn
        k = 1 + n1.dot(n2)
        out.append(p + (n1 + n2) * (c / max(k, 0.2)))
    return out

def bm_prism(M, P0, P1, w0, w1, c=0.0, bm=None):
    bm = bm or bmesh.new()
    if c > 0:
        rings = [(offset_poly(P0, c), w0), (P0, w0 + c), (P1, w1 - c), (offset_poly(P1, c), w1)]
    else:
        rings = [(P0, w0), (P1, w1)]
    vs = []
    for pts, w in rings:
        vs.append([bm.verts.new(M @ Vector((p[0], p[1], w))) for p in pts])
    n = len(P0)
    new = []
    for r in range(len(vs) - 1):
        for i in range(n):
            new.append(bm.faces.new((vs[r][i], vs[r][(i + 1) % n], vs[r + 1][(i + 1) % n], vs[r + 1][i])))
    new.append(bm.faces.new(vs[0])); new.append(bm.faces.new(vs[-1]))
    bmesh.ops.recalc_face_normals(bm, faces=new)
    return bm

def bm_ring(M, outer, inner, w0, w1, bm=None):
    bm = bm or bmesh.new(); n = len(outer)
    o0 = [bm.verts.new(M @ Vector((p[0], p[1], w0))) for p in outer]
    o1 = [bm.verts.new(M @ Vector((p[0], p[1], w1))) for p in outer]
    i0 = [bm.verts.new(M @ Vector((p[0], p[1], w0))) for p in inner]
    i1 = [bm.verts.new(M @ Vector((p[0], p[1], w1))) for p in inner]
    fs = []
    for k in range(n):
        j = (k + 1) % n
        fs += [bm.faces.new((o0[k], o0[j], o1[j], o1[k])), bm.faces.new((i0[k], i1[k], i1[j], i0[j])),
               bm.faces.new((o0[k], i0[k], i0[j], o0[j])), bm.faces.new((o1[k], o1[j], i1[j], i1[k]))]
    bmesh.ops.recalc_face_normals(bm, faces=fs)
    return bm

def rect(x0, x1, y0, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]

def ngon(n, r, rot=0.0, cx=0.0, cy=0.0, sx=1.0, sy=1.0):
    return [(cx + r * sx * math.cos(rot + 2 * math.pi * i / n), cy + r * sy * math.sin(rot + 2 * math.pi * i / n)) for i in range(n)]

# frames mapping (u, v, w) -> world
F_FRONT = Matrix(((1, 0, 0, 0), (0, 0, 1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))   # u=X v=Z w=Y
F_SIDE = Matrix(((0, 0, 1, 0), (1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 0, 1)))    # u=Y v=Z w=X
F_TOP = Matrix.Identity(4)                                                     # u=X v=Y w=Z
def F_AT(m, loc):
    m = m.copy(); m.translation = Vector(loc); return m
def bone_frame(name):
    h, t, _ = J[name]
    z = (t - h).normalized(); x = Vector((0, -1, 0)).cross(z).normalized(); y = z.cross(x)
    M = Matrix.Identity(4)
    for i in range(3):
        M[i][0], M[i][1], M[i][2] = x[i], y[i], z[i]
    M.translation = h
    return M

def bm_cyl(M, r, w0, w1, seg=12, bm=None, rot=0.0):
    return bm_prism(M, ngon(seg, r, rot), ngon(seg, r, rot), w0, w1, 0.0, bm)

def bm_sphere(center, r, u=14, v=9, scale=(1, 1, 1), bm=None):
    bm = bm or bmesh.new()
    g = bmesh.ops.create_uvsphere(bm, u_segments=u, v_segments=v, radius=r)
    for vv in g["verts"]:
        vv.co = Vector((vv.co.x * scale[0], vv.co.y * scale[1], vv.co.z * scale[2])) + Vector(center)
    return bm

def bm_roundbox(lo, hi, r, seg=3, bm=None):
    bm2 = bmesh.new()
    bmesh.ops.create_cube(bm2, size=1.0)
    lo, hi = Vector(lo), Vector(hi)
    for v in bm2.verts:
        v.co = Vector(((lo.x + hi.x) / 2 + v.co.x * (hi.x - lo.x), (lo.y + hi.y) / 2 + v.co.y * (hi.y - lo.y),
                       (lo.z + hi.z) / 2 + v.co.z * (hi.z - lo.z)))
    bmesh.ops.bevel(bm2, geom=bm2.verts[:] + bm2.edges[:], offset=r, segments=seg, profile=0.5,
                    affect="EDGES", clamp_overlap=True)
    if bm is None: return bm2
    me = bpy.data.meshes.new("tmp"); bm2.to_mesh(me); bm2.free(); bm.from_mesh(me); bpy.data.meshes.remove(me)
    return bm

def part(name, bm, material, bone, bw=0.006, seg=2):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    me.materials.append(MATS[material])
    for p in me.polygons: p.use_smooth = True
    o = bpy.data.objects.new(name, me); SC.collection.objects.link(o)
    o["bone"] = bone; o["bw"] = bw; o["seg"] = seg
    PARTS.append(o); return o

def apply_mods(o):
    with bpy.context.temp_override(object=o, active_object=o, selected_objects=[o]):
        for m in list(o.modifiers):
            bpy.ops.object.modifier_apply(modifier=m.name)

CUTS = {}
def cut(o, bm, material):
    """defer: boolean-subtract bm from part o after its bevel (so narrow grooves don't get
    over-bevelled into flipped faces); the wound faces get `material`."""
    CUTS.setdefault(o.name, []).append((bm, material))

def do_cut(o, bm, material):
    me = bpy.data.meshes.new("cutter"); bm.to_mesh(me); bm.free(); me.materials.append(MATS[material])
    c = bpy.data.objects.new("cutter", me); SC.collection.objects.link(c)
    md = o.modifiers.new("cut", "BOOLEAN"); md.operation = "DIFFERENCE"; md.object = c
    md.solver = "EXACT"; md.material_mode = "TRANSFER"
    apply_mods(o)
    bpy.data.objects.remove(c); bpy.data.meshes.remove(me)
    for p in o.data.polygons: p.use_smooth = True

def slab(a, b, width, depth0, depth1):
    """thin cutter along a 2D segment a->b in the front (XZ) plane, spanning y depth0..depth1"""
    a, b = Vector(a), Vector(b); d = (b - a).normalized(); n = Vector((-d.y, d.x)) * width / 2
    ext = d * width * 0.5
    pts = [a - ext + n, b + ext + n, b + ext - n, a - ext - n]
    return [(p.x, p.y) for p in pts], depth0, depth1

# ================================================================= BUILD (left side + centre)
# ---------------- head
hd = bm_roundbox((-0.105, -0.102, 1.55), (0.105, 0.12, 1.788), 0.078, seg=4)
head = part("head_shell", hd, "Body", "Head", 0.0)
# visor slit cut into the helmet front
cut(head, bm_prism(F_FRONT, rect(-0.074, 0.074, 1.646, 1.684), rect(-0.074, 0.074, 1.646, 1.684), -0.14, -0.084), "GlowSlot")
# two banks of back-of-head vents
for x0 in (-0.07, 0.018):
    for k in range(3):
        z = 1.632 + k * 0.022
        cut(head, bm_prism(F_FRONT, rect(x0, x0 + 0.052, z, z + 0.01), rect(x0, x0 + 0.052, z, z + 0.01), 0.1, 0.14), "Dark")
# face mask with a three-slot grille
mask_p = [(-0.088, 1.642), (0.088, 1.642), (0.082, 1.585), (0.048, 1.532), (-0.048, 1.532), (-0.082, 1.585)]
mask = part("face_mask", bm_prism(F_FRONT, mask_p, mask_p, -0.124, -0.05, 0.016), "Body", "Head", 0.004, 1)
for x in (-0.026, 0.0, 0.026):
    cut(mask, bm_prism(F_FRONT, rect(x - 0.0065, x + 0.0065, 1.548, 1.618), rect(x - 0.0065, x + 0.0065, 1.548, 1.618), -0.15, -0.112), "Dark")
for sx in (1, -1):
    part(f"ear_{sx}", bm_prism(Matrix(((0, 0, sx, 0.0), (1, 0, 0, 0.0), (0, 1, 0, 1.655), (0, 0, 0, 1))),
                  ngon(10, 0.036, cx=0.005), ngon(10, 0.03, cx=0.005), 0.098, 0.118, 0.0), "Dark", "Head", 0.003)
# antenna: socket + bent two-piece shaft (the "bent antenna" scar)
ant_base = Vector((0.062, 0.02, 1.768))
part("ant_socket", bm_cyl(F_AT(F_TOP, ant_base), 0.016, -0.01, 0.012, 8), "Dark", "Head", 0.003, 1)
a1 = ant_base + Vector((0.012, 0.0, 0.075)); a2 = a1 + Vector((0.034, -0.006, 0.04))
def shaft(p0, p1, r, name, m="Dark"):
    z = (p1 - p0).normalized(); x = z.orthogonal().normalized(); y = z.cross(x)
    M = Matrix.Identity(4)
    for i in range(3): M[i][0], M[i][1], M[i][2] = x[i], y[i], z[i]
    M.translation = p0
    return part(name, bm_cyl(M, r, 0, (p1 - p0).length, 6), m, "Head", 0.0)
shaft(ant_base, a1 + (a1 - ant_base).normalized() * 0.004, 0.0055, "ant_shaft1")
shaft(a1, a2, 0.0048, "ant_shaft2")
part("ant_knuckle", bm_sphere(a1, 0.0075, 8, 6), "Dark", "Head", 0.0)
part("ant_tip", bm_sphere(a2, 0.008, 8, 6), "Dark", "Head", 0.0)
# loop 6: brow hood over the visor, crest ridge, bolted antenna bracket (pre-drop coordinates)
brow = [(-0.1, 1.684), (0.1, 1.684), (0.094, 1.708), (-0.094, 1.708)]
part("brow_hood", bm_prism(F_FRONT, brow, [(x * 0.9, z) for x, z in brow], -0.128, -0.06, 0.006), "Body", "Head", 0.004, 1)
crest = [(-0.075, 1.778), (0.1, 1.762), (0.098, 1.79), (0.02, 1.806), (-0.06, 1.796)]
part("crest", bm_prism(F_SIDE, [(y, z) for y, z in crest], [(y, z) for y, z in crest], -0.011, 0.011, 0.004), "BodyLight", "Head", 0.003, 1)
part("ant_bracket", bm_prism(F_TOP, rect(0.038, 0.088, -0.004, 0.044), rect(0.042, 0.084, 0.0, 0.04), 1.756, 1.772, 0.003), "Dark", "Head", 0.002, 1)
for bx in (0.046, 0.08):
    part(f"ant_bolt_{bx}", bm_cyl(F_AT(F_TOP, (bx, 0.034, 0)), 0.005, 1.768, 1.777, 6), "Bolt", "Head", 0.0015, 1)
# ---------------- neck
part("neck", bm_cyl(F_AT(F_TOP, (0, 0.0, 0)), 0.05, 1.43, 1.54, 10), "Dark", "Neck", 0.003)
part("neck_ring", bm_cyl(F_AT(F_TOP, (0, 0.0, 0)), 0.062, 1.49, 1.512, 14), "Dark", "Neck", 0.004)   # bearing ring scar
# ---------------- chest (Spine2)
chest_p = [(-0.205, 1.14), (0.205, 1.14), (0.218, 1.2), (0.218, 1.395), (0.175, 1.452), (-0.175, 1.452), (-0.218, 1.395), (-0.218, 1.2)]
chest = part("chest", bm_prism(F_FRONT, chest_p, chest_p, -0.19, 0.195, 0.034), "Body", "Spine2", 0.008)
RZ = 1.268
oct_o = ngon(8, 0.104, math.pi / 8, 0, RZ); oct_i = ngon(8, 0.078, math.pi / 8, 0, RZ)
# recess for the reactor + the crack (with strap) on the left pec
part("reactor_core", bm_prism(F_FRONT, ngon(8, 0.08, math.pi / 8, 0, RZ), ngon(8, 0.08, math.pi / 8, 0, RZ), -0.198, -0.18), "GlowSlot", "Spine2", 0.0)
crack = [(0.034, 1.445), (0.05, 1.41), (0.098, 1.378), (0.112, 1.31), (0.104, 1.25), (0.116, 1.16)]
for i in range(len(crack) - 1):
    pts, d0, d1 = slab(crack[i], crack[i + 1], 0.0085, -0.25, -0.181)
    cut(chest, bm_prism(F_FRONT, pts, pts, d0, d1), "Torn")
part("reactor_frame", bm_ring(F_FRONT, oct_o, oct_i, -0.21, -0.17), "Dark", "Spine2", 0.004)
for k, z in enumerate((1.345, 1.205)):
    part(f"strap_{k}", bm_prism(F_FRONT, rect(0.072, 0.162, z - 0.014, z + 0.014), rect(0.072, 0.162, z - 0.014, z + 0.014), -0.2, -0.185, 0.003), "PlateNew", "Spine2", 0.0025, 1)
    for x in (0.083, 0.151):
        part(f"strap_bolt_{k}_{x}", bm_cyl(F_AT(F_FRONT, (0, 0, 0)) @ Matrix.Translation((x, z, 0)), 0.0062, -0.207, -0.196, 6), "Bolt", "Spine2", 0.0015, 1)
# loop 7: panel seams, top plate, flank vents, service patch
for x in (-0.172, 0.172):
    pts, d0, d1 = slab((x, 1.165), (x, 1.405), 0.006, -0.25, -0.18)
    cut(chest, bm_prism(F_FRONT, pts, pts, d0, d1), "Dark")
pts, d0, d1 = slab((-0.2, 1.41), (0.2, 1.41), 0.006, -0.25, -0.18)
cut(chest, bm_prism(F_FRONT, pts, pts, d0, d1), "Dark")
topp = [(-0.168, 1.418), (0.168, 1.418), (0.158, 1.446), (-0.158, 1.446)]
part("chest_topplate", bm_prism(F_FRONT, topp, topp, -0.196, -0.1, 0.004), "BodyLight", "Spine2", 0.003, 1)
for sx in (1, -1):
    for k in range(3):
        z = 1.25 + k * 0.026
        cut(chest, bm_prism(F_SIDE, rect(-0.1, 0.05, z, z + 0.011), rect(-0.1, 0.05, z, z + 0.011), 0.205 * sx, 0.24 * sx) if sx > 0 else
                   bm_prism(F_SIDE, rect(-0.1, 0.05, z, z + 0.011), rect(-0.1, 0.05, z, z + 0.011), -0.24, -0.205), "Dark")
pp = rect(-0.155, -0.088, 1.152, 1.196)
part("service_patch", bm_prism(F_FRONT, pp, pp, -0.2, -0.186, 0.003), "PlateNew", "Spine2", 0.0025, 1)
for bx, bz in ((-0.148, 1.159), (-0.095, 1.159), (-0.148, 1.189), (-0.095, 1.189)):
    part(f"patch_bolt_{bx}_{bz}", bm_cyl(F_AT(F_FRONT, (0, 0, 0)) @ Matrix.Translation((bx, bz, 0)), 0.0052, -0.205, -0.197, 6), "Bolt", "Spine2", 0.0012, 1)
# collar + back pack
part("collar", bm_prism(F_TOP, ngon(8, 0.135, math.pi / 8, 0, 0.01, 1.0, 0.78), ngon(8, 0.108, math.pi / 8, 0, 0.01, 1.0, 0.78), 1.43, 1.492, 0.01), "Body", "Spine2", 0.005, 1)
for sx in (1, -1):
    bp = [(0.022 * sx, 1.19), (0.15 * sx, 1.19), (0.162 * sx, 1.405), (0.022 * sx, 1.405)]
    part(f"backplate_{sx}", bm_prism(F_FRONT, bp, bp, 0.17, 0.222, 0.016), "Body", "Spine2", 0.004, 1)
for k in range(4):
    z = 1.21 + k * 0.05
    part(f"spine_block_{k}", bm_prism(F_FRONT, rect(-0.016, 0.016, z, z + 0.036), rect(-0.016, 0.016, z, z + 0.036), 0.17, 0.215, 0.006), "Dark", "Spine2", 0.003, 1)
# loop 8: back power unit with heat-sink fins + amber exhaust slot; cables into the collar
part("power_unit", bm_prism(F_FRONT, rect(-0.072, 0.072, 1.215, 1.385), rect(-0.064, 0.064, 1.222, 1.378), 0.214, 0.262, 0.008), "Dark", "Spine2", 0.004, 1)
for k in range(6):
    z = 1.262 + k * 0.019
    part(f"fin_{k}", bm_prism(F_FRONT, rect(-0.062, 0.062, z, z + 0.008), rect(-0.06, 0.06, z, z + 0.008), 0.258, 0.276), "BodyLight", "Spine2", 0.002, 1)
part("exhaust_light", bm_prism(F_FRONT, rect(-0.05, 0.05, 1.228, 1.246), rect(-0.05, 0.05, 1.228, 1.246), 0.258, 0.266), "GlowSlot", "Spine2", 0.0)
# ---------------- waist: core column + two ribbed bands
part("core_column", bm_cyl(F_AT(F_TOP, (0, 0.0, 0)), 0.062, 0.93, 1.16, 12), "Dark", "Spine", 0.004)
band = [(-0.152, -0.075), (-0.112, -0.112), (0.112, -0.112), (0.152, -0.075), (0.152, 0.085), (0.112, 0.118), (-0.112, 0.118), (-0.152, 0.085)]
band_s = [(x * 0.9, y * 0.94) for x, y in band]
for bone, (z0, z1) in (("Spine1", (1.07, 1.135)), ("Spine", (0.975, 1.04))):
    h = (z1 - z0 - 0.008) / 2
    part(f"rib_{bone}_a", bm_prism(F_TOP, band_s, band, z0, z0 + h, 0.006), "Rubber", bone, 0.003, 1)
    part(f"rib_{bone}_b", bm_prism(F_TOP, band, band, z1 - h, z1, 0.006), "Rubber", bone, 0.003, 1)
    part(f"rib_{bone}_core", bm_prism(F_TOP, [(x * 0.92, y * 0.92) for x, y in band], [(x * 0.92, y * 0.92) for x, y in band], z0 + h - 0.002, z1 - h + 0.002), "Dark", bone, 0.0)
# ---------------- pelvis (Hips)
part("belt", bm_prism(F_FRONT, [(-0.19, 0.885), (0.19, 0.885), (0.2, 0.952), (-0.2, 0.952)],
                      [(-0.19, 0.885), (0.19, 0.885), (0.2, 0.952), (-0.2, 0.952)], -0.122, 0.112, 0.014), "Body", "Hips", 0.005, 1)
cod = [(-0.078, 0.9), (0.078, 0.9), (0.064, 0.775), (0.03, 0.752), (-0.03, 0.752), (-0.064, 0.775)]
part("codpiece", bm_prism(F_FRONT, cod, cod, -0.13, 0.105, 0.02), "Body", "Hips", 0.005, 1)
part("cod_light", bm_prism(F_FRONT, rect(-0.011, 0.011, 0.795, 0.872), rect(-0.011, 0.011, 0.795, 0.872), -0.137, -0.129), "GlowSlot", "Hips", 0.0)
for sx in (1, -1):
    part(f"hipball_{sx}", bm_sphere((0.125 * sx, -0.03, 0.845), 0.072, 14, 9), "Dark", "Hips", 0.0)

# ---------------- left leg
thigh_p = [(0.035, 0.475), (0.218, 0.475), (0.228, 0.832), (0.19, 0.866), (0.142, 0.79), (0.04, 0.748)]
part("thigh_L", bm_prism(F_FRONT, thigh_p, thigh_p, -0.105, 0.085, 0.026), "Body", "LeftUpLeg", 0.007)
part("knee_L", bm_cyl(F_AT(F_SIDE, (0, 0, 0)) @ Matrix.Translation((-0.05, 0.46, 0)), 0.048, 0.055, 0.19, 12, rot=math.pi / 12), "Dark", "LeftLeg", 0.004)
kc = [(0.078, 0.415), (0.17, 0.415), (0.162, 0.505), (0.086, 0.505)]
part("kneecap_L", bm_prism(F_FRONT, kc, kc, -0.128, -0.05, 0.012), "Body", "LeftLeg", 0.004, 1)
part("shin_L", bm_prism(F_TOP, rect(0.03, 0.216, -0.135, 0.07), rect(0.044, 0.202, -0.112, 0.05), 0.165, 0.418, 0.024), "Body", "LeftLeg", 0.007)
part("ankle_L", bm_cyl(F_AT(F_SIDE, (0, 0, 0)) @ Matrix.Translation((-0.06, 0.14, 0)), 0.04, 0.07, 0.172, 12), "Dark", "LeftFoot", 0.003)
foot_p = [(0.075, 0.0), (-0.165, 0.0), (-0.165, 0.082), (-0.105, 0.118), (0.0, 0.122), (0.075, 0.095)]
part("foot_L", bm_prism(F_SIDE, foot_p, foot_p, 0.034, 0.21, 0.02), "Body", "LeftFoot", 0.006)
toe_p = [(-0.17, 0.0), (-0.292, 0.0), (-0.292, 0.032), (-0.258, 0.072), (-0.17, 0.08)]
part("toe_L", bm_prism(F_SIDE, toe_p, toe_p, 0.04, 0.205, 0.016), "Body", "LeftToeBase", 0.005, 1)
part("hamstring_L", bm_prism(F_FRONT, rect(0.06, 0.2, 0.52, 0.74), rect(0.07, 0.19, 0.53, 0.73), 0.085, 0.1, 0.005), "BodyLight", "LeftUpLeg", 0.003, 1)
# loop 5: knee light, calf hydraulics, thigh tasset, ankle guard
part("knee_light_L", bm_prism(F_FRONT, rect(0.106, 0.142, 0.448, 0.472), rect(0.106, 0.142, 0.448, 0.472), -0.134, -0.126), "GlowSlot", "LeftLeg", 0.0)
part("calf_sleeve_L", bm_cyl(F_AT(F_TOP, (0.123, 0.088, 0)), 0.017, 0.19, 0.3, 8), "Dark", "LeftLeg", 0.002, 1)
part("calf_rod_L", bm_cyl(F_AT(F_TOP, (0.123, 0.088, 0)), 0.0085, 0.29, 0.405, 8), "Chrome", "LeftLeg", 0.0)
part("calf_mount_L", bm_prism(F_FRONT, rect(0.1, 0.146, 0.395, 0.425), rect(0.1, 0.146, 0.395, 0.425), 0.062, 0.1, 0.004), "Dark", "LeftLeg", 0.002, 1)
tas = [(0.138, 0.872), (0.236, 0.872), (0.25, 0.79), (0.226, 0.752), (0.15, 0.77)]
part("tasset_L", bm_prism(F_FRONT, tas, tas, -0.122, -0.104, 0.004), "BodyLight", "LeftUpLeg", 0.003, 1)
part("ankle_guard_L", bm_prism(F_FRONT, rect(0.082, 0.162, 0.115, 0.2), rect(0.088, 0.156, 0.12, 0.194), -0.152, -0.134, 0.004), "Body", "LeftFoot", 0.003, 1)
# loop 9: rubber soles, heel block
part("sole_L", bm_prism(F_SIDE, rect(-0.168, 0.078, 0.0, 0.018), rect(-0.168, 0.078, 0.0, 0.018), 0.03, 0.214, 0.003), "Rubber", "LeftFoot", 0.002, 1)
part("toesole_L", bm_prism(F_SIDE, rect(-0.295, -0.168, 0.0, 0.016), rect(-0.295, -0.168, 0.0, 0.016), 0.036, 0.209, 0.003), "Rubber", "LeftToeBase", 0.002, 1)
heel = [(0.05, 0.016), (0.098, 0.016), (0.098, 0.07), (0.07, 0.094), (0.05, 0.094)]
part("heel_L", bm_prism(F_SIDE, heel, heel, 0.06, 0.184, 0.006), "Dark", "LeftFoot", 0.003, 1)
# ---------------- left arm
LP = [(0.196, 1.45), (0.246, 1.505), (0.392, 1.5), (0.462, 1.43), (0.47, 1.3), (0.43, 1.212), (0.35, 1.248), (0.268, 1.318), (0.205, 1.37)]
part("pauldron_L", bm_prism(F_FRONT, LP, LP, -0.165, 0.148, 0.04), "Body", "LeftShoulder", 0.009)
# loop 2: light worn-steel crown cap on the pauldron (concept's lighter top panel)
cap = [(0.25, 1.505), (0.392, 1.5), (0.462, 1.43), (0.445, 1.41), (0.385, 1.475), (0.258, 1.48)]
part("pauldron_cap_L", bm_prism(F_FRONT, cap, cap, -0.168, 0.151, 0.0), "BodyLight", "LeftShoulder", 0.003, 1)
MA = bone_frame("LeftArm")
part("shoulderball_L", bm_sphere(J["LeftArm"][0], 0.054, 12, 8), "Dark", "LeftArm", 0.0)
part("upperarm_L", bm_prism(MA, rect(-0.054, 0.054, -0.056, 0.056), rect(-0.042, 0.042, -0.046, 0.046), 0.03, 0.2, 0.014), "Body", "LeftArm", 0.006, 1)
part("piston_sleeve_L", bm_cyl(MA @ Matrix.Translation((0.064, 0.026, 0)), 0.014, 0.05, 0.13, 8), "Dark", "LeftArm", 0.002, 1)
part("piston_rod_L", bm_cyl(MA @ Matrix.Translation((0.064, 0.026, 0)), 0.0075, 0.12, 0.215, 8), "Chrome", "LeftArm", 0.0)
MF = bone_frame("LeftForeArm")
part("elbow_L", bm_sphere(J["LeftForeArm"][0], 0.048, 12, 8), "Dark", "LeftForeArm", 0.0)
part("gauntlet_L", bm_prism(MF, rect(-0.056, 0.058, -0.062, 0.062), rect(-0.072, 0.078, -0.072, 0.072), 0.025, 0.178, 0.018), "Body", "LeftForeArm", 0.007)
part("cuffband_L", bm_prism(MF, rect(-0.079, 0.085, -0.078, 0.078), rect(-0.079, 0.085, -0.078, 0.078), 0.172, 0.205, 0.008), "Dark", "LeftForeArm", 0.004, 1)
part("cuff_L", bm_prism(MF, rect(-0.068, 0.072, -0.068, 0.068), rect(-0.06, 0.062, -0.06, 0.06), 0.2, 0.245, 0.01), "Dark", "LeftForeArm", 0.004, 1)
# loop 3: bracer blade fin, indicator slot, upper-arm plate
def frame_cols(xv, yv, zv, t):
    M = Matrix.Identity(4)
    for i in range(3): M[i][0], M[i][1], M[i][2] = xv[i], yv[i], zv[i]
    M.translation = t; return M
fx, fy, fz = MF.col[0].xyz, MF.col[1].xyz, MF.col[2].xyz          # fx outward, fy toward -Y (front), fz along bone
Mfin = frame_cols(fz, fx, fy, MF.translation)                      # profile in (along-bone, outward), extruded front/back
fin = [(0.035, 0.066), (0.175, 0.078), (0.168, 0.112), (0.12, 0.118), (0.06, 0.092)]
part("bracer_fin_L", bm_prism(Mfin, fin, fin, -0.007, 0.007, 0.002), "Body", "LeftForeArm", 0.003, 1)
slot = rect(0.06, 0.15, -0.011, 0.011)                              # (along-bone, sideways) on the front face
Mslot = frame_cols(fz, fx, fy, MF.translation)
part("bracer_light_L", bm_prism(frame_cols(fz, fx, fy, MF.translation), [(w, x) for w, x in slot], [(w, x) for w, x in slot], 0.0655, 0.0705), "GlowSlot", "LeftForeArm", 0.0)
ux, uy, uz = MA.col[0].xyz, MA.col[1].xyz, MA.col[2].xyz
plate = rect(0.05, 0.17, -0.04, 0.04)
part("upperarm_plate_L", bm_prism(frame_cols(uz, ux, uy, MA.translation), plate, [(a * 0.97, b * 0.9) for a, b in plate], 0.054, 0.066, 0.004), "BodyLight", "LeftArm", 0.003, 1)
# loop 9: elbow cop + shoulder light
ec = J["LeftForeArm"][0]
part("elbow_cop_L", bm_sphere(ec + Vector((0.012, 0.03, 0.004)), 0.046, 10, 6, scale=(1.0, 0.55, 1.0)), "Body", "LeftForeArm", 0.0)
MH = bone_frame("LeftHand")
part("wrist_L", bm_sphere(J["LeftHand"][0], 0.034, 10, 7), "Dark", "LeftHand", 0.0)
part("palm_L", bm_prism(MH, rect(-0.052, 0.052, -0.026, 0.028), rect(-0.058, 0.058, -0.022, 0.024), 0.012, 0.11, 0.009), "Body", "LeftHand", 0.004, 1)
# loop 4: armoured knuckle guard on the back of the hand
part("knuckle_guard_L", bm_prism(MH, rect(-0.056, 0.056, -0.038, -0.024), rect(-0.06, 0.06, -0.034, -0.024), 0.05, 0.112, 0.005), "Body", "LeftHand", 0.003, 1)
part("thumb_L", bm_prism(MH @ Matrix.Translation((0.05, -0.012, 0.035)) @ Matrix.Rotation(math.radians(48), 4, "Y"),
                         rect(-0.017, 0.017, -0.016, 0.016), rect(-0.013, 0.013, -0.013, 0.013), 0.0, 0.07), "Body", "LeftHand", 0.003, 1)
MFi = bone_frame("LeftHandMiddle1")
for k, (yy, ln) in enumerate(((-0.038, 0.066), (-0.0127, 0.078), (0.0127, 0.074), (0.038, 0.062))):
    Mk = MFi @ Matrix.Translation((yy, 0, -0.01)) @ Matrix.Rotation(math.radians(yy * 160), 4, "Y")
    Mk = Mk @ Matrix.Rotation(math.radians(-12), 4, "X")
    part(f"finger_{k}_L", bm_prism(Mk, rect(-0.0145, 0.0145, -0.0135, 0.0135), rect(-0.0135, 0.0135, -0.0125, 0.0125), 0.0, ln * 0.55), "Body", "LeftHandMiddle1", 0.003, 1)
    part(f"knuckle_{k}_L", bm_sphere(Mk @ Vector((0, 0, ln * 0.55)), 0.0115, 8, 6), "Dark", "LeftHandMiddle1", 0.0)
    Md = Mk @ Matrix.Translation((0, 0, ln * 0.55)) @ Matrix.Rotation(math.radians(-32), 4, "X")
    part(f"fingertip_{k}_L", bm_prism(Md, rect(-0.013, 0.013, -0.012, 0.012), rect(-0.0105, 0.0105, -0.0095, 0.0095), 0.003, ln * 0.5), "Dark", "LeftHandMiddle1", 0.003, 1)

# ---------------- back cables (Spine2): neck to pauldrons
def cable(name, pts, r, bone):
    cu = bpy.data.curves.new(name, "CURVE"); cu.dimensions = "3D"; cu.resolution_u = 5
    cu.bevel_depth = r; cu.bevel_resolution = 1; cu.use_fill_caps = True
    sp = cu.splines.new("BEZIER"); sp.bezier_points.add(len(pts) - 1)
    for bp_, p in zip(sp.bezier_points, pts):
        bp_.co = p; bp_.handle_left_type = bp_.handle_right_type = "AUTO"
    co = bpy.data.objects.new(name, cu); SC.collection.objects.link(co)
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(co.evaluated_get(dg)); bpy.data.objects.remove(co)
    bm = bmesh.new(); bm.from_mesh(me); bpy.data.meshes.remove(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    return part(name, bm, "Rubber", bone, 0.0)
for sx in (1, -1):
    cable(f"cable_unit_{sx}", [Vector((0.045 * sx, 0.262, 1.36)), Vector((0.07 * sx, 0.29, 1.42)), Vector((0.06 * sx, 0.2, 1.5)), Vector((0.04 * sx, 0.06, 1.49))], 0.009, "Spine2")
for sx in (1, -1):
    cable(f"cable_back_{sx}", [Vector((0.05 * sx, 0.17, 1.42)), Vector((0.1 * sx, 0.17, 1.52)), Vector((0.2 * sx, 0.14, 1.53)), Vector((0.26 * sx, 0.11, 1.49))], 0.0085, "Spine2")

# ---- loop 1: head sits 25 mm lower
HEAD_DROP = 0.025
for o in PARTS:
    if o["bone"] == "Head":
        o.data.transform(Matrix.Translation((0, 0, -HEAD_DROP)))
        for cbm, _ in CUTS.get(o.name, []):
            bmesh.ops.translate(cbm, verts=cbm.verts, vec=(0, 0, -HEAD_DROP))
a2 = a2 - Vector((0, 0, HEAD_DROP))
ANCH = {"VISOR_Z": 1.665 - HEAD_DROP}
# ================================================================= mirror left -> right
for o in [o for o in PARTS if o.name.endswith("_L")]:
    me = o.data.copy(); bm = bmesh.new(); bm.from_mesh(me)
    for v in bm.verts: v.co.x = -v.co.x
    bmesh.ops.reverse_faces(bm, faces=bm.faces[:]); bm.to_mesh(me); bm.free()
    r = bpy.data.objects.new(o.name[:-2] + "_R", me); SC.collection.objects.link(r)
    r["bone"] = o["bone"].replace("Left", "Right"); r["bw"] = o["bw"]; r["seg"] = o["seg"]
    PARTS.append(r)
_lc = [o for o in PARTS if o.name == "pauldron_cap_L"]
for o in _lc:
    PARTS.remove(o); bpy.data.objects.remove(o)       # left pauldron carries the over-plate instead
OB = {o.name: o for o in PARTS}

# ================================================================= asymmetric scars
# claw rakes down the RIGHT thigh
for k, off in enumerate((-0.032, 0.0, 0.032)):
    print("THIGHR before", k, len(OB["thigh_R"].data.polygons))
    pts, d0, d1 = slab((-0.168 + off, 0.79), (-0.096 + off, 0.53), 0.0085, -0.2, -0.094)
    cut(OB["thigh_R"], bm_prism(F_FRONT, pts, pts, d0, d1), "Torn")
# bite out of the RIGHT pauldron's outer crown
rng = np.random.default_rng(8)
BC = Vector((-0.418, -0.125, 1.515))       # bite centre, just outside the outer-front crown
def blob(c, r, rough, sub=1):
    bm_ = bmesh.new(); bmesh.ops.create_icosphere(bm_, subdivisions=sub, radius=r)
    for v in bm_.verts:
        v.co = v.co * (1 + rng.uniform(-rough, rough)) + c
    return bm_
cut(OB["pauldron_R"], blob(BC, 0.07, 0.18), "Torn")
for k, ang in enumerate((-10, 22, 52, 82)):       # tooth scallops around the inner rim of the bite
    d = Vector((math.cos(math.radians(ang)), math.sin(math.radians(ang)), -0.15)).normalized()
    cut(OB["pauldron_R"], blob(BC + d * 0.07, 0.024, 0.15), "Torn")
# over-plated LEFT pauldron: crude square plate + three fat hex bolts
pl = part("overplate_L", bm_prism(F_TOP, rect(0.262, 0.43, -0.15, 0.05), rect(0.262, 0.43, -0.15, 0.05), 1.497, 1.508), "PlateCrude", "LeftShoulder", 0.003, 1)
pl.matrix_world = Matrix.Translation((0.35, 0, 1.506)) @ Matrix.Rotation(math.radians(-6), 4, "Y") @ Matrix.Translation((-0.35, 0, -1.506))
# drape a front lip down over the pauldron front face
part("overplate_lip_L", bm_prism(F_FRONT, rect(0.28, 0.42, 1.44, 1.508), rect(0.28, 0.42, 1.44, 1.508), -0.176, -0.161), "PlateCrude", "LeftShoulder", 0.003, 1)
for k, (bx, by) in enumerate(((0.3, -0.11), (0.405, -0.105), (0.352, -0.005))):
    bz = 1.508 + (bx - 0.35) * math.tan(math.radians(6)) * -1
    part(f"fatbolt_{k}", bm_cyl(F_AT(F_TOP, (bx, by, 0)), 0.016, bz - 0.004, bz + 0.016, 6), "Bolt", "LeftShoulder", 0.0035, 1)
# C7 /// gold stencil on the RIGHT pauldron front face
def text_mesh(body, size):
    cu = bpy.data.curves.new("txt", "FONT"); cu.body = body; cu.size = size; cu.extrude = 0.0012
    cu.resolution_u = 2; cu.align_x = "LEFT"
    to = bpy.data.objects.new("txt", cu); SC.collection.objects.link(to)
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(to.evaluated_get(dg)); bpy.data.objects.remove(to)
    bm = bmesh.new(); bm.from_mesh(me); bpy.data.meshes.remove(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    return bm
bmt = text_mesh("C7", 0.052)
R90 = Matrix.Rotation(math.radians(90), 4, "X")
bmesh.ops.transform(bmt, matrix=Matrix.Translation((-0.41, -0.1665, 1.35)) @ R90, verts=bmt.verts)
part("stencil_C7", bmt, "Gold", "RightShoulder", 0.0)
for k in range(3):
    x = -0.318 + k * 0.014
    sl = [(x, 1.35), (x + 0.006, 1.35), (x + 0.016, 1.388), (x + 0.01, 1.388)]
    part(f"stencil_slash_{k}", bm_prism(F_FRONT, sl, sl, -0.1665, -0.164), "Gold", "RightShoulder", 0.0)

# ================================================================= finish parts: bevel + weighted normals, skin
total_parts = len(PARTS)
for o in PARTS:
    bw, seg = float(o["bw"]), int(o["seg"])
    if bw > 0:
        md = o.modifiers.new("bev", "BEVEL"); md.width = bw; md.segments = seg
        md.limit_method = "ANGLE"; md.angle_limit = math.radians(40); md.use_clamp_overlap = True
        md.profile = 0.6 if seg > 1 else 0.5
    n0 = len(o.data.polygons)
    apply_mods(o)
    for cbm, cm in CUTS.get(o.name, []):
        do_cut(o, cbm, cm)
    bm = bmesh.new(); bm.from_mesh(o.data)
    for e in bm.edges:
        e.smooth = not (len(e.link_faces) == 2 and e.calc_face_angle(0) > math.radians(50))
    bm.to_mesh(o.data); bm.free()
    wn = o.modifiers.new("wn", "WEIGHTED_NORMAL"); wn.mode = "FACE_AREA"; wn.weight = 50; wn.keep_sharp = True
    apply_mods(o)
    o.data.calc_loop_triangles(); print("PART", o.name, n0, len(o.data.loop_triangles))
    o.data.transform(o.matrix_world); o.matrix_world = Matrix.Identity(4)
    o.vertex_groups.new(name=P + o["bone"]).add(list(range(len(o.data.vertices))), 1.0, "REPLACE")

bpy.ops.object.select_all(action="DESELECT")
main = OB["chest"]
with bpy.context.temp_override(active_object=main, selected_editable_objects=PARTS, selected_objects=PARTS):
    bpy.ops.object.join()
main.name = "ClaudeDroid"; main.data.name = "ClaudeDroid"
for n in J:
    if main.vertex_groups.get(P + n) is None: main.vertex_groups.new(name=P + n)
# merge duplicate material slots
uniq = {}
me = main.data
remap = []
for i, m in enumerate(me.materials):
    if m.name not in uniq: uniq[m.name] = len(uniq)
    remap.append(uniq[m.name])
mi = np.zeros(len(me.polygons), np.int32); me.polygons.foreach_get("material_index", mi)
mi = np.array(remap)[mi]
names = list(uniq.keys()); me.materials.clear()
for n in names: me.materials.append(bpy.data.materials[n])
me.polygons.foreach_set("material_index", mi)

# ---- loop 2: one baked atlas = base colour x AO x edge wear; collapse paint materials into it
TEX = int(__import__("os").environ.get("TEX", "0"))
if TEX:
  SC.render.engine = "CYCLES"; SC.cycles.device = "CPU"
if TEX:
  SC.world = SC.world or bpy.data.worlds.new("W")
if TEX:
    bpy.context.view_layer.objects.active = main
    for o in SC.objects: o.select_set(o is main)
    while me.uv_layers: me.uv_layers.remove(me.uv_layers[0])
    uv = me.uv_layers.new(name="UVMap"); me.uv_layers.active = uv; uv.active_render = True
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.004, area_weight=0.0, scale_to_bounds=True)
    bpy.ops.object.mode_set(mode="OBJECT")
    KEEP = ("GlowSlot", "Chrome")
    saved = {}
    def bake(kind, build=None, samples=16):
        SC.cycles.samples = samples
        im = bpy.data.images.new("bake_" + kind, TEX, TEX, alpha=False, float_buffer=True)
        for m in me.materials:
            nt = m.node_tree; t = nt.nodes.new("ShaderNodeTexImage"); t.image = im; nt.nodes.active = t; t.name = "BAKE"
            if build: build(m)
        bpy.ops.object.bake(type="EMIT" if build else kind, margin=4, use_clear=True)
        for m in me.materials:
            nt = m.node_tree; nt.nodes.remove(nt.nodes["BAKE"])
        return np.array(im.pixels[:], np.float32).reshape(TEX, TEX, 4)[..., :3]
    def emit_of(fn):
        def build(m):
            nt = m.node_tree; out = nt.nodes["Material Output"]; bs = nt.nodes["Principled BSDF"]
            saved.setdefault(m.name, bs.inputs["Base Color"].default_value[:])
            em = nt.nodes.new("ShaderNodeEmission"); em.name = "TMP_EM"
            fn(nt, bs, em); nt.links.new(em.outputs[0], out.inputs[0])
        return build
    def restore():
        for m in me.materials:
            nt = m.node_tree
            if "TMP_EM" in nt.nodes: nt.nodes.remove(nt.nodes["TMP_EM"])
            for n in [n for n in nt.nodes if n.name.startswith("TMP_")]: nt.nodes.remove(n)
            nt.links.new(nt.nodes["Principled BSDF"].outputs[0], nt.nodes["Material Output"].inputs[0])
    col = bake("COL", emit_of(lambda nt, bs, em: em.inputs[0].__setattr__("default_value", bs.inputs["Base Color"].default_value)), 4); restore()
    ao = bake("AO", None, 64)
    def edges(nt, bs, em):
        bv = nt.nodes.new("ShaderNodeBevel"); bv.name = "TMP_BV"; bv.samples = 8; bv.inputs[0].default_value = 0.012
        g = nt.nodes.new("ShaderNodeNewGeometry"); g.name = "TMP_G"
        dp = nt.nodes.new("ShaderNodeVectorMath"); dp.name = "TMP_DP"; dp.operation = "DOT_PRODUCT"
        nt.links.new(bv.outputs[0], dp.inputs[0]); nt.links.new(g.outputs["Normal"], dp.inputs[1])
        nt.links.new(dp.outputs["Value"], em.inputs[0])
    ed = bake("EDGE", emit_of(edges), 16); restore()
    aom = np.clip(ao.mean(-1), 0, 1); edm = np.clip((1 - ed.mean(-1)) * 9, 0, 1)
    yy, xx = np.mgrid[0:TEX, 0:TEX]
    grain = 1 + 0.04 * np.sin(xx * 0.9 + yy * 0.37) * np.sin(yy * 0.53 - xx * 0.21)
    out = col * (0.16 + 0.84 * aom ** 1.7)[..., None] * grain[..., None]
    out = out + edm[..., None] * 0.07 * (0.4 + 0.6 * aom[..., None])          # worn bright edges
    im = bpy.data.images.new("DroidAtlas", TEX, TEX, alpha=False)
    lin = np.clip(out, 0, 1)
    srgb = np.where(lin <= 0.0031308, lin * 12.92, 1.055 * np.power(lin, 1 / 2.4) - 0.055)
    a4 = np.ones((TEX, TEX, 4), np.float32); a4[..., :3] = srgb
    im.pixels[:] = a4.ravel(); im.pack()
    atlas = bpy.data.materials.new("DroidMat"); atlas.use_nodes = True
    bs = atlas.node_tree.nodes["Principled BSDF"]; t = atlas.node_tree.nodes.new("ShaderNodeTexImage"); t.image = im
    atlas.node_tree.links.new(t.outputs[0], bs.inputs["Base Color"])
    bs.inputs["Metallic"].default_value = 0.5; bs.inputs["Roughness"].default_value = 0.48
    names_now = [m.name for m in me.materials]
    keep_idx = {n: i for i, n in enumerate(names_now) if n in KEEP}
    mi = np.zeros(len(me.polygons), np.int32); me.polygons.foreach_get("material_index", mi)
    newmats = ["DroidMat"] + [n for n in names_now if n in KEEP]
    remap = np.array([newmats.index(n) if n in KEEP else 0 for n in names_now])
    me.materials.clear()
    for n in newmats: me.materials.append(atlas if n == "DroidMat" else bpy.data.materials[n])
    me.polygons.foreach_set("material_index", remap[mi])
    print("ATLAS", TEX, "ao mean", round(float(aom[aom > 0].mean()), 3), "edge frac", round(float((edm > 0.5).mean()), 3), "mats", newmats)
# ---------------------------------------------------------------- armature (exactly rig.py)
arm_data = bpy.data.armatures.new("Armature")
arm = bpy.data.objects.new("Armature", arm_data); SC.collection.objects.link(arm)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode="EDIT")
eb = arm_data.edit_bones
for name, (h, t, par) in J.items():
    e = eb.new(P + name); e.head = h; e.tail = t
    if par:
        e.parent = eb[P + par]; e.use_connect = (eb[P + par].tail - h).length < 1e-4
for e in eb:
    e.align_roll(Vector((0, -1, 0)) if abs((e.tail - e.head).normalized().y) < 0.9 else Vector((0, 0, 1)))
bpy.ops.object.mode_set(mode="OBJECT")
for p in arm.pose.bones: p.rotation_mode = "QUATERNION"
main.parent = arm
md = main.modifiers.new("Armature", "ARMATURE"); md.object = arm
for m in bpy.data.materials:
    if m.users == 0: bpy.data.materials.remove(m)
me.calc_loop_triangles()
co = np.array([v.co for v in me.vertices])
print("STATS parts", total_parts, "tris", len(me.loop_triangles), "verts", len(me.vertices),
      "bounds", co.min(0).round(3), co.max(0).round(3), "mats", [m.name for m in me.materials])
import json, os
ANCH = globals().get("ANCH", {})
ANCH.setdefault("REACTOR_Z", RZ); ANCH.setdefault("R_LENS", 0.072); ANCH.setdefault("VISOR_Z", 1.665); ANCH.setdefault("VISOR_H", 0.03)
ANCH.setdefault("VISOR_X", 0.07); ANCH.setdefault("ANT", ",".join(f"{v:.4f}" for v in a2))
json.dump(ANCH, open(os.path.splitext(OUT)[0] + "_anchors.json", "w"))
bpy.ops.wm.save_as_mainfile(filepath=OUT)
