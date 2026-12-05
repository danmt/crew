# Glow kit: replaces the faceted decimation glow with authored, smoothly shaded light shapes.
# Usage: bl.sh -b in.blend --python glowkit.py -- out.blend
# Works on any variant with an "Armature" (mixamorig bones) and a skinned "ClaudeDroid" mesh.
import bpy, bmesh, sys, math
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

argv = sys.argv[sys.argv.index("--") + 1:]
out = argv[0]
P = "mixamorig:"
import os
E = lambda k, d: float(os.environ.get(k, d))
REACTOR_Z, R_LENS, BEZEL = E("REACTOR_Z", 1.234), E("R_LENS", 0.082), E("BEZEL", 1)
VISOR_Z, VISOR_H, VISOR_X = E("VISOR_Z", 1.627), E("VISOR_H", 0.026), E("VISOR_X", 0.072)
OLD = os.environ.get("OLD_MATS", "Glow,CoreHot").split(",")
ANT = tuple(map(float, os.environ["ANT"].split(","))) if "ANT" in os.environ else None
arm = bpy.data.objects["Armature"]; obj = bpy.data.objects["ClaudeDroid"]
if arm.animation_data:
    arm.animation_data.action = None
    for t in arm.animation_data.nla_tracks: t.mute = True
for pb in arm.pose.bones:
    pb.location = (0, 0, 0); pb.rotation_quaternion = (1, 0, 0, 0); pb.rotation_euler = (0, 0, 0)
bpy.context.scene.frame_set(1)
me = obj.data

# ---------------------------------------------------------------- glow texture (one small atlas)
W, H = 256, 128
img = np.zeros((H, W, 4), np.float32); img[..., 3] = 1
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
# left half: reactor lens, radial (Blender pixel rows are bottom-up; symmetric so fine)
cx, cy = 63.5, 63.5
r = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / 64.0
ang = np.arctan2(yy - cy, xx - cx)
hot = np.array([1.0, 0.86, 0.55]); amber = np.array([1.0, 0.42, 0.05]); deep = np.array([0.55, 0.12, 0.015]); rim = np.array([0.10, 0.025, 0.005])
def lerp(a, b, t): return a + (b - a) * np.clip(t, 0, 1)[..., None]
c = lerp(hot, amber, (r - 0.08) / 0.32)
c = np.where((r > 0.4)[..., None], lerp(amber, deep, (r - 0.4) / 0.45), c)
c = np.where((r > 0.85)[..., None], lerp(deep, rim, (r - 0.85) / 0.12), c)
ring = np.exp(-((r - 0.58) / 0.025) ** 2) * 0.35                      # one dark machined ring
vanes = (np.cos(ang * 8) > 0.92) * np.clip((r - 0.62) / 0.1, 0, 1) * 0.45  # 8 vanes toward the rim
c = c * (1 - ring - vanes)[..., None]
left = xx < 128
img[left, :3] = c[left]
# right half: visor band. u along the slit, v across.
u = (xx - 128) / 127.0; v = yy / 127.0
along = 0.55 + 0.45 * np.cos((u - 0.5) * math.pi * 1.05) ** 0.6
across = np.exp(-((v - 0.5) / 0.26) ** 2)
scan = 1 - 0.18 * (np.mod(yy, 8) < 2)
b = np.clip(along * across * scan, 0, 1)
vis = lerp(np.zeros(3), amber, b / 0.7)
vis = np.where((b > 0.7)[..., None], lerp(amber, hot, (b - 0.7) / 0.3), vis)
img[~left, :3] = vis[~left]
gimg = bpy.data.images.new("GlowKitTex", W, H, alpha=False)
gimg.pixels[:] = img.ravel(); gimg.pack()

def make_mat(name, base, metal, rough, emit_tex=False, strength=0.0, emit_col=None):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True; nt = m.node_tree
    for n in list(nt.nodes):
        if n.type not in ("BSDF_PRINCIPLED", "OUTPUT_MATERIAL"): nt.nodes.remove(n)
    b_ = nt.nodes["Principled BSDF"]
    b_.inputs["Base Color"].default_value = (*base, 1); b_.inputs["Metallic"].default_value = metal
    b_.inputs["Roughness"].default_value = rough
    if emit_tex:
        t = nt.nodes.new("ShaderNodeTexImage"); t.image = gimg; t.interpolation = "Linear"
        nt.links.new(t.outputs[0], b_.inputs["Emission Color"])
    elif emit_col:
        b_.inputs["Emission Color"].default_value = (*emit_col, 1)
    b_.inputs["Emission Strength"].default_value = strength
    return m

glowkit = make_mat("GlowKit", (0.05, 0.018, 0.006), 0.0, 0.25, emit_tex=True, strength=2.0)
bezel = make_mat("LensBezel", (0.035, 0.035, 0.04), 0.9, 0.35)
housing = make_mat("LensHousing", (0.025, 0.02, 0.018), 0.4, 0.6)
indicator = make_mat("IndicatorGlow", (0.08, 0.025, 0.005), 0.0, 0.4, emit_col=(1.0, 0.36, 0.05), strength=1.1)

# ---------------------------------------------------------------- retire the old glow faces
names = [m.name for m in me.materials]
def midx(mat):
    if mat.name not in [m.name for m in me.materials]: me.materials.append(mat)
    return [m.name for m in me.materials].index(mat.name)
old = {i for i, n in enumerate(names) if n in OLD}
hi, ii = midx(housing), midx(indicator)
bvh_src = bmesh.new(); bvh_src.from_mesh(me); bvh = BVHTree.FromBMesh(bvh_src); bvh_src.free()
def hit(o, d):
    loc, n, i, dist = bvh.ray_cast(Vector(o), Vector(d).normalized(), 5)
    if loc is None: raise RuntimeError(f"miss {o}")
    return loc, n
core_c = None
reactor_hit, reactor_n = hit((0, -1.0, REACTOR_Z), (0, 1, 0))
visor_hit, _ = hit((0, -1.0, VISOR_Z), (0, 1, 0))
n_house = n_ind = 0
for p in me.polygons:
    if p.material_index in old:
        c_ = p.center
        near_core = (c_ - reactor_hit).length < 0.13
        near_visor = abs(c_.z - VISOR_Z) < 0.05 and c_.y < visor_hit.y + 0.05 and abs(c_.x) < 0.11
        if near_core or near_visor:
            p.material_index = hi; n_house += 1
        else:
            p.material_index = ii; p.use_smooth = True; n_ind += 1
print("RETIRED", n_house, "INDICATORS", n_ind, flush=True)

# ---------------------------------------------------------------- helpers to add skinned parts
parts = []
def add_part(name, bm, bone, mats, smooth=True):
    m2 = bpy.data.meshes.new(name); bm.to_mesh(m2); bm.free()
    for mt in mats: m2.materials.append(mt)
    for p in m2.polygons: p.use_smooth = smooth
    o = bpy.data.objects.new(name, m2); bpy.context.scene.collection.objects.link(o)
    g = o.vertex_groups.new(name=P + bone); g.add(list(range(len(m2.vertices))), 1.0, "REPLACE")
    o.parent = arm; md = o.modifiers.new("Armature", "ARMATURE"); md.object = arm
    parts.append(o); return o

def frame(n, up=(0, 0, 1)):
    n = Vector(n).normalized(); x = Vector(up).cross(n)
    if x.length < 1e-4: x = Vector((1, 0, 0)).cross(n)
    x.normalize(); y = n.cross(x).normalized(); return x, y, n

def project(q, n, lift):
    loc, nr = None, None
    l2, n2, i2, d2 = bvh.ray_cast(q + n * 0.08, -n, 0.25)
    return (l2 + n * lift) if l2 is not None else (q + n * lift)

# ---------------------------------------------------------------- reactor lens + bezel
x, y, n = frame(reactor_n)
R_lens, R_bez = R_LENS, R_LENS * 1.18
SEG = 8
bm = bmesh.new(); uvl = bm.loops.layers.uv.new("UVMap")
rings = [0.0, 0.028, 0.056, R_lens]
rv = []
for ri, rr in enumerate(rings):
    if rr == 0:
        rv.append([bm.verts.new(project(reactor_hit, n, 0.004) + n * 0.003)]); continue
    ring = []
    for k in range(SEG):
        a = math.radians(22.5) + 2 * math.pi * k / SEG
        q = reactor_hit + x * math.cos(a) * rr + y * math.sin(a) * rr
        dome = 0.003 * (1 - (rr / R_lens) ** 2)
        ring.append(bm.verts.new(project(q, n, 0.004) + n * dome))
    rv.append(ring)
def uv_of(vtx):
    d = vtx.co - reactor_hit
    return ((d.dot(x) / (2 * R_lens) + 0.5) * 0.5, d.dot(y) / (2 * R_lens) + 0.5)
for k in range(SEG):
    f = bm.faces.new((rv[0][0], rv[1][k], rv[1][(k + 1) % SEG]))
    for ri in range(1, len(rings) - 1):
        bm.faces.new((rv[ri][k], rv[ri + 1][k], rv[ri + 1][(k + 1) % SEG], rv[ri][(k + 1) % SEG]))
for f in bm.faces:
    for l in f.loops: l[uvl].uv = uv_of(l.vert)
bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
for f in bm.faces:
    if f.normal.dot(n) < 0: f.normal_flip()
add_part("reactor_lens", bm, "Spine2", [glowkit], smooth=True)
# bezel: octagonal raised frame from R_lens to R_bez
bm = bmesh.new(); inner = []; outer = []; inner_hi = []; outer_hi = []
for k in (range(SEG) if BEZEL else []):
    a = math.radians(22.5) + 2 * math.pi * k / SEG
    qi = reactor_hit + (x * math.cos(a) + y * math.sin(a)) * R_lens * 0.98
    qo = reactor_hit + (x * math.cos(a) + y * math.sin(a)) * R_bez
    inner.append(bm.verts.new(project(qi, n, 0.003))); outer.append(bm.verts.new(project(qo, n, 0.0)))
    inner_hi.append(bm.verts.new(project(qi, n, 0.011))); outer_hi.append(bm.verts.new(project(qo, n, 0.009)))
for k in (range(SEG) if BEZEL else []):
    k2 = (k + 1) % SEG
    bm.faces.new((inner_hi[k], outer_hi[k], outer_hi[k2], inner_hi[k2]))   # top
    bm.faces.new((outer[k], outer[k2], outer_hi[k2], outer_hi[k]))         # outer wall
    bm.faces.new((inner[k2], inner[k], inner_hi[k], inner_hi[k2]))         # inner wall
bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
if BEZEL: add_part("reactor_bezel", bm, "Spine2", [bezel], smooth=False)
else: bm.free()

# ---------------------------------------------------------------- visor strip
VZ, VH = VISOR_Z, VISOR_H
xs = np.linspace(-VISOR_X, VISOR_X, 13)
bm = bmesh.new(); uvl = bm.loops.layers.uv.new("UVMap"); top = []; bot = []
for i, xv in enumerate(xs):
    taper = 1 - 0.55 * (abs(xv) / VISOR_X) ** 3
    for zz, row in ((VZ + VH / 2 * taper, top), (VZ - VH / 2 * taper, bot)):
        loc, nr = hit((xv, -1.0, zz), (0, 1, 0))
        row.append(bm.verts.new(loc + Vector((0, -1, 0)) * 0.0045))
for i in range(len(xs) - 1):
    f = bm.faces.new((bot[i], bot[i + 1], top[i + 1], top[i]))
    for l in f.loops:
        j = (top + bot).index(l.vert); col = j % len(xs); is_top = j < len(xs)
        l[uvl].uv = (0.5 + 0.5 * col / (len(xs) - 1), 0.92 if is_top else 0.08)
for f in bm.faces:
    if f.normal.y > 0: f.normal_flip()
add_part("visor_strip", bm, "Head", [glowkit], smooth=True)

# ---------------------------------------------------------------- antenna bulb
co = np.array([v.co for v in me.vertices])
ant = (co[:, 2] > 1.74) & (co[:, 0] > 0.06) & (co[:, 1] < -0.04)
tip = Vector(ANT) if ANT else (Vector(co[ant][np.argmax(co[ant][:, 2] + 0.5 * co[ant][:, 0])]) if ant.any() else Vector((0.1, -0.085, 1.8)))
bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.014)
uvl = bm.loops.layers.uv.new("UVMap")
for v_ in bm.verts: v_.co += tip
for f in bm.faces:
    for l in f.loops: l[uvl].uv = (0.25, 0.5)        # hottest texel of the lens gradient
add_part("antenna_bulb", bm, "Head", [glowkit], smooth=True)

# ---------------------------------------------------------------- indicator lights: shards -> clean light bars
bm = bmesh.new(); bm.from_mesh(me); bm.faces.ensure_lookup_table()
dl = bm.verts.layers.deform.verify()
gname = {g.index: g.name for g in obj.vertex_groups}
ind = [f for f in bm.faces if f.material_index == ii]; S = set(ind); seen = set(); clusters = []
for f in ind:
    if f in seen: continue
    st = [f]; seen.add(f); cl = []
    while st:
        g = st.pop(); cl.append(g)
        for e in g.edges:
            for h in e.link_faces:
                if h in S and h not in seen: seen.add(h); st.append(h)
    clusters.append(cl)
bars = []
for cl in clusters:
    area = sum(f.calc_area() for f in cl)
    for f in cl: f.material_index = hi            # every shard becomes dark housing
    cen = sum((f.calc_center_median() * f.calc_area() for f in cl), Vector()) / max(area, 1e-9)
    if area < 9e-4 or cen.z > 1.7: continue
    amax = max(f.calc_area() for f in cl)
    c0 = sum((f.calc_center_median() for f in cl), Vector()) / len(cl)
    radial = Vector((c0.x, c0.y, 0)).normalized() if Vector((c0.x, c0.y, 0)).length > 1e-6 else Vector((0, -1, 0))
    bigs = [f for f in cl if f.calc_area() > amax * 0.6]
    def exposure(f):
        o = f.calc_center_median() + f.normal * 0.003
        loc, n_, i_, d_ = bvh.ray_cast(o, f.normal, 0.25)
        return (1.0 if loc is None else min(d_, 0.25) / 0.25) + 0.05 * f.normal.dot(radial)
    big = max(bigs, key=exposure)
    nrm = big.normal.normalized()
    front = [f for f in cl if f.normal.dot(nrm) > 0.8]          # the slot's face, not its hidden back/sides
    cen = sum((f.calc_center_median() * f.calc_area() for f in front), Vector()) / max(sum(f.calc_area() for f in front), 1e-9)
    pts = np.array([v.co[:] for f in front for v in f.verts])
    bx, by, bn = frame(nrm)
    loc2 = np.stack([(pts - np.array(cen[:])) @ np.array(bx[:]), (pts - np.array(cen[:])) @ np.array(by[:])], 1)
    cov = np.cov(loc2.T); w_, vv = np.linalg.eigh(cov); major = vv[:, 1]
    ax = bx * major[0] + by * major[1]; ax.normalize(); side = bn.cross(ax).normalized()
    ext_major = np.ptp(loc2 @ major); ext_minor = np.ptp(loc2 @ vv[:, 0])
    L = min(max(ext_major * 0.75, 0.016), 0.075); Wd = min(max(ext_minor * 0.45, 0.007), 0.016)
    bone_w = {}
    for f in cl:
        for v in f.verts:
            for gi_, wt in v[dl].items(): bone_w[gi_] = bone_w.get(gi_, 0) + wt
    bone = gname[max(bone_w, key=bone_w.get)].replace(P, "")
    bars.append((cen, bn, ax, side, L, Wd, bone))
bm.to_mesh(me); bm.free()
for k, (cen, bn, ax, side, L, Wd, bone) in enumerate(bars):
    bm = bmesh.new(); uvl = bm.loops.layers.uv.new("UVMap"); top = []; bot = []; NS = 7
    for i in range(NS):
        t = i / (NS - 1); s_ = (t - 0.5) * L
        taper = 1 - 0.6 * abs(2 * t - 1) ** 3
        c0 = cen + bn * 0.003 + ax * s_
        top.append(bm.verts.new(c0 + side * Wd / 2 * taper)); bot.append(bm.verts.new(c0 - side * Wd / 2 * taper))
    for i in range(NS - 1):
        f = bm.faces.new((bot[i], bot[i + 1], top[i + 1], top[i]))
        if f.normal.dot(bn) < 0: f.normal_flip()
        for l in f.loops:
            j = (top + bot).index(l.vert); col = j % NS; is_top = j < NS
            l[uvl].uv = (0.5 + 0.5 * col / (NS - 1), 0.85 if is_top else 0.15)
    add_part(f"light_bar_{k}", bm, bone, [glowkit], smooth=True)
print("LIGHT BARS", len(bars), "from clusters", len(clusters), flush=True)

# visor crack (loop 8) must sit on top of the new strip
for o in [obj]:
    ci = [m.name for m in me.materials].index("CrackBlack") if "CrackBlack" in [m.name for m in me.materials] else -1
    if ci >= 0:
        vs = {vi for p in me.polygons if p.material_index == ci for vi in p.vertices}
        for vi in vs: me.vertices[vi].co.y -= 0.0045
        print("CRACK verts moved", len(vs))

# ---------------------------------------------------------------- join and save
for o in bpy.context.scene.objects: o.select_set(False)
for o in parts: o.select_set(True)
obj.select_set(True); bpy.context.view_layer.objects.active = obj
bpy.ops.object.join()
bpy.ops.wm.save_as_mainfile(filepath=out)
print("GLOWKIT OK tris", sum(len(p.vertices) - 2 for p in obj.data.polygons), flush=True)
