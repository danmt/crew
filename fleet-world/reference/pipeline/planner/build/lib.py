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

