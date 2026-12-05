# Usage: bl.sh -b --python rig.py -- clean.blend rigged.blend
# Builds a Mixamo-named skeleton, splits the mesh into rigid per-bone parts, skins it.
import bpy, bmesh, sys, math
import numpy as np
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
bpy.ops.wm.open_mainfile(filepath=argv[0])
out = argv[1]
obj = bpy.data.objects["ClaudeDroid"]
P = "mixamorig:"

Y = -0.03
# (name, head, tail, parent)   left side = +X (character faces -Y)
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

arm_data = bpy.data.armatures.new("Armature")
arm = bpy.data.objects.new("Armature", arm_data)
bpy.context.scene.collection.objects.link(arm)
bpy.context.view_layer.objects.active = arm
for o in bpy.context.selected_objects: o.select_set(False)
arm.select_set(True)
bpy.ops.object.mode_set(mode="EDIT")
eb = arm_data.edit_bones
for name, (h, t, par) in J.items():
    e = eb.new(P + name); e.head = h; e.tail = t
    if par:
        e.parent = eb[P + par]
        e.use_connect = (eb[P + par].tail - h).length < 1e-4
for e in eb:
    e.align_roll(Vector((0, -1, 0)) if abs((e.tail - e.head).normalized().y) < 0.9 else Vector((0, 0, 1)))
bpy.ops.object.mode_set(mode="OBJECT")

# ---------- face -> bone assignment (region rules + nearest segment)
def seg_dist(p, a, c):
    ab = c - a; t = max(0.0, min(1.0, (p - a).dot(ab) / ab.length_squared))
    return (p - (a + ab * t)).length

def nearest(p, names):
    return min(names, key=lambda n: seg_dist(p, J[n][0], J[n][1]))

def classify(c):
    x, y, z = c; ax = abs(x); side = "Left" if x > 0 else "Right"
    # pauldrons ride on the clavicle
    if ax > 0.2 and z > 1.22 and z < 1.47:
        if ax > 0.25 and z < 1.27:
            return side + "Arm"
        return side + "Shoulder"
    # arms
    if ax > 0.25 and 0.6 < z <= 1.22:
        return nearest(c, [side + n for n in ("Arm", "ForeArm", "Hand", "HandMiddle1")])
    if ax > 0.2 and 1.0 < z <= 1.22 and ax > 0.22:
        return side + "Arm"
    # legs
    if z < 0.80:
        return nearest(c, [side + n for n in ("UpLeg", "Leg", "Foot", "ToeBase")])
    # torso / head
    if z < 0.95: return "Hips"
    if z < 1.03: return "Spine"
    if z < 1.13: return "Spine1"
    if z < 1.45: return "Spine2"
    if z < 1.52: return "Neck"
    return "Head"

me = obj.data
# joint material
jm = bpy.data.materials.new("JointMat"); jm.use_nodes = True
jb = jm.node_tree.nodes["Principled BSDF"]
jb.inputs["Base Color"].default_value = (0.035, 0.037, 0.045, 1)
jb.inputs["Metallic"].default_value = 0.8; jb.inputs["Roughness"].default_value = 0.45
me.materials.append(jm); JM = len(me.materials) - 1

bm = bmesh.new(); bm.from_mesh(me)
# --- 1. clean ankle cut, then mirror feet so the toe wedge points forward (-Y)
FOOT_Z, FOOT_YC = 0.15, -0.05
bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], dist=1e-5,
                       plane_co=(0, 0, FOOT_Z), plane_no=(0, 0, 1))
bm.faces.ensure_lookup_table()
flay = bm.faces.layers.int.new("foot")
for f in bm.faces: f[flay] = 1 if f.calc_center_median().z < FOOT_Z else 0
cutf = [e for e in bm.edges if len(e.link_faces) == 2 and e.link_faces[0][flay] != e.link_faces[1][flay]]
bmesh.ops.split_edges(bm, edges=cutf)
foot_faces = [f for f in bm.faces if f[flay]]
fverts = {v for f in foot_faces for v in f.verts}
for v in fverts: v.co.y = 2 * FOOT_YC - v.co.y
bmesh.ops.reverse_faces(bm, faces=foot_faces)
print("FOOT_FACES", len(foot_faces))

# --- 2. classify faces -> bones
bm.faces.ensure_lookup_table()
names = list(J.keys())
layer = bm.faces.layers.int.new("bone")
for f in bm.faces:
    c = f.calc_center_median()
    if f[flay]:
        side = "Left" if c.x > 0 else "Right"
        n = side + ("ToeBase" if c.y < -0.17 else "Foot")
    else:
        n = classify(c)
        if n.endswith("Foot") or n.endswith("ToeBase"): n = n.replace("Foot", "Leg").replace("ToeBase", "Leg")
    f[layer] = names.index(n)

# --- 3. rigid split + cap every opening
cut = [e for e in bm.edges if len(e.link_faces) == 2 and e.link_faces[0][layer] != e.link_faces[1][layer]]
bmesh.ops.split_edges(bm, edges=cut)
# walk boundary loops, cap each with a centre fan
def boundary_loops():
    used = set(); loops = []
    for e0 in [e for e in bm.edges if e.is_boundary]:
        if e0 in used: continue
        loop = []; e = e0; v = e0.verts[0]
        while e is not None and e not in used:
            used.add(e); loop.append((v, e))
            v = e.other_vert(v)
            nxt = [x for x in v.link_edges if x.is_boundary and x not in used]
            e = nxt[0] if nxt else None
        loops.append(loop)
    return loops
caps = []
for loop in boundary_loops():
    if len(loop) < 3: continue
    bone = loop[0][1].link_faces[0][layer]
    vs = [v for v, _ in loop]
    # orient the cap opposite to the neighbouring face's winding along the first edge
    e0 = loop[0][1]; g = e0.link_faces[0]
    fwd = any(l.vert is vs[0] and l.link_loop_next.vert is e0.other_vert(vs[0]) for l in g.loops)
    if fwd: vs = vs[::-1]
    ctr = sum((v.co for v in vs), Vector()) / len(vs)
    cv = bm.verts.new(ctr)
    for i in range(len(vs)):
        a, c = vs[i], vs[(i + 1) % len(vs)]
        if a is c: continue
        try:
            f = bm.faces.new((a, c, cv))
        except ValueError:
            continue
        f[layer] = bone; f.material_index = JM; caps.append(f)
# second pass for leftover open edges
left = [e for e in bm.edges if e.is_boundary]
r2 = bmesh.ops.holes_fill(bm, edges=left, sides=0)
for f in r2["faces"]:
    f.material_index = JM
    for e in f.edges:
        nb = [g for g in e.link_faces if g is not f]
        if nb: f[layer] = nb[0][layer]; break
if r2["faces"]: bmesh.ops.triangulate(bm, faces=r2["faces"])
print("CAPS", len(caps), "boundary_edges_left", sum(1 for e in bm.edges if e.is_boundary))

# --- 4. joint plugs: low-poly balls at pivots, owned by the child bone
PLUGS = [("Neck", 0.045), ("Spine", 0.085), ("Spine1", 0.08), ("Spine2", 0.08)]
for sd in ("Left", "Right"):
    PLUGS += [(sd + "Arm", 0.06), (sd + "ForeArm", 0.052), (sd + "Hand", 0.04), (sd + "UpLeg", 0.07),
              (sd + "Leg", 0.062), (sd + "Foot", 0.05), (sd + "ToeBase", 0.035)]
for n, r in PLUGS:
    g = bmesh.ops.create_uvsphere(bm, u_segments=8, v_segments=6, radius=r,
                                  matrix=__import__("mathutils").Matrix.Translation(J[n][0]))
    fs = {f for v in g["verts"] for f in v.link_faces}
    for f in fs: f[layer] = names.index(n); f.material_index = JM
bm.to_mesh(me)
vb = {}
for f in bm.faces:
    for v in f.verts: vb[v.index] = names[f[layer]]
bm.free()

obj.vertex_groups.clear()
groups = {n: obj.vertex_groups.new(name=P + n) for n in names}
by = {}
for vi, n in vb.items(): by.setdefault(n, []).append(vi)
for n, vis in by.items(): groups[n].add(vis, 1.0, "REPLACE")
counts = {n: len(v) for n, v in by.items()}
print("PARTS", counts)

obj.parent = arm
mod = obj.modifiers.new("Armature", "ARMATURE"); mod.object = arm
bpy.ops.wm.save_as_mainfile(filepath=out)
print("RIGGED OK bones", len(arm_data.bones))
