# Usage: bl.sh -b --python cleanup.py -- in.glb out.blend target_tris tex_res
import bpy, bmesh, sys, math
import numpy as np
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index("--") + 1:]
src, out = argv[0], argv[1]
target = int(argv[2]) if len(argv) > 2 else 8000
tex_res = int(argv[3]) if len(argv) > 3 else 512
HEIGHT = 1.8
ROT = float(argv[4]) if len(argv) > 4 else -90

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
obj = [o for o in bpy.context.scene.objects if o.type == "MESH"][0]
obj.name = "ClaudeDroid"; obj.data.name = "ClaudeDroid"
bpy.context.view_layer.objects.active = obj
obj.select_set(True)

# --- orient: model faces +X -> rotate to face -Y; then scale & ground
me = obj.data
me.transform(Matrix.Rotation(math.radians(ROT), 4, "Z"))
co = np.array([v.co for v in me.vertices])
mn, mx = co.min(0), co.max(0)
s = HEIGHT / (mx[2] - mn[2])
off = np.array([-(mn[0] + mx[0]) / 2, -(mn[1] + mx[1]) / 2, -mn[2]])
for v in me.vertices:
    v.co = (Vector(v.co) + Vector(off)) * s

# --- merge seams / doubles, drop debris
bm = bmesh.new(); bm.from_mesh(me)
bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0008)
# loose part filtering
bm.verts.ensure_lookup_table()
seen = set(); islands = []
for v in bm.verts:
    if v.index in seen: continue
    st = [v]; seen.add(v.index); isl = []
    while st:
        x = st.pop(); isl.append(x)
        for e in x.link_edges:
            y = e.other_vert(x)
            if y.index not in seen: seen.add(y.index); st.append(y)
    islands.append(isl)
removed = 0
for isl in islands:
    pts = np.array([v.co for v in isl])
    ext = (pts.max(0) - pts.min(0)).max()
    if len(isl) < 30 and ext < 0.02:
        bmesh.ops.delete(bm, geom=isl, context="VERTS"); removed += 1
bm.to_mesh(me); bm.free()
print(f"ISLANDS {len(islands)} removed_debris={removed}")

# --- decimate
me.calc_loop_triangles()
cur = len(me.loop_triangles)
mod = obj.modifiers.new("dec", "DECIMATE")
mod.decimate_type = "COLLAPSE"
mod.ratio = min(1.0, target / cur)
mod.use_collapse_triangulate = True
bpy.ops.object.modifier_apply(modifier="dec")
me.calc_loop_triangles()
print(f"DECIMATE {cur} -> {len(me.loop_triangles)}")

# --- feet came out reversed (toe wedge behind the leg): mirror foot verts in Y about leg centre
FOOT_Z = float(argv[5]) if len(argv) > 5 else 0.145
FOOT_YC = -0.05
bm = bmesh.new(); bm.from_mesh(me)
for v in bm.verts:
    if v.co.z < FOOT_Z:
        v.co.y = 2 * FOOT_YC - v.co.y
bm.to_mesh(me); bm.free()

# consistent winding on the (single, connected) decimated mesh
bm = bmesh.new(); bm.from_mesh(me)
bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
bm.to_mesh(me); bm.free()

# flat shading for faceted low-poly look
for p in me.polygons: p.use_smooth = False

# --- textures: downscale color, build emission mask, flat PBR
mat = obj.active_material
nt = mat.node_tree
color_img = orm_img = None
for n in nt.nodes:
    if n.type == "TEX_IMAGE":
        if n.image.name.startswith("Color"): color_img = n.image
        elif n.image.name.startswith("ORM"): orm_img = n.image

def to_np(img):
    a = np.array(img.pixels[:], dtype=np.float32).reshape(img.size[1], img.size[0], 4)
    return a

color_img.scale(tex_res, tex_res)
col = to_np(color_img)
# emission mask: saturated warm (orange/amber/red) bright pixels
r, g, b = col[..., 0], col[..., 1], col[..., 2]
mxc = np.maximum(np.maximum(r, g), b); mnc = np.minimum(np.minimum(r, g), b)
sat = (mxc - mnc) / np.maximum(mxc, 1e-4)
warm = (r >= g) & (g >= b * 0.9) & (r > 0.35) & (sat > 0.45)
emis = np.zeros_like(col); emis[..., 3] = 1
emis[warm, :3] = col[warm, :3] * 1.0
emis_img = bpy.data.images.new("Emission", tex_res, tex_res, alpha=False)
emis_img.pixels[:] = emis.ravel()
emis_img.pack()

# slight grade toward the concept's darker gunmetal
graded = col.copy()
graded[~warm, :3] = graded[~warm, :3] * 0.78
color_img.pixels[:] = graded.ravel()
color_img.pack()
print(f"EMISSIVE_PIXELS {warm.mean()*100:.2f}%")

for n in list(nt.nodes):
    if n.type != "OUTPUT_MATERIAL": nt.nodes.remove(n)
outn = [n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"][0]
bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
tc = nt.nodes.new("ShaderNodeTexImage"); tc.image = color_img; tc.interpolation = "Closest"
te = nt.nodes.new("ShaderNodeTexImage"); te.image = emis_img; te.interpolation = "Closest"
nt.links.new(tc.outputs[0], bsdf.inputs["Base Color"])
nt.links.new(te.outputs[0], bsdf.inputs["Emission Color"])
bsdf.inputs["Emission Strength"].default_value = 2.5
bsdf.inputs["Metallic"].default_value = 0.55
bsdf.inputs["Roughness"].default_value = 0.6
nt.links.new(bsdf.outputs[0], outn.inputs[0])
mat.name = "DroidMat"
for img in list(bpy.data.images):
    if img.users == 0: bpy.data.images.remove(img)

bpy.ops.wm.save_as_mainfile(filepath=out)
co = np.array([v.co for v in me.vertices])
print("BOUNDS", co.min(0).round(3), co.max(0).round(3), "verts", len(me.vertices))

# --- glow material: faces whose texture sample is warm/saturated
uvl = me.uv_layers.active.data
W = tex_res
cw = graded  # graded color array (H,W,4)
glow = bpy.data.materials.new("Glow"); glow.use_nodes = True
gb = glow.node_tree.nodes["Principled BSDF"]
gb.inputs["Base Color"].default_value = (1.0, 0.42, 0.08, 1)
gb.inputs["Emission Color"].default_value = (1.0, 0.32, 0.04, 1)
gb.inputs["Emission Strength"].default_value = 3.0
gb.inputs["Roughness"].default_value = 0.3
me.materials.append(glow)
nglow = 0
for p in me.polygons:
    cols = []
    for li in p.loop_indices:
        u, v = uvl[li].uv
        px = min(W - 1, max(0, int(u * W))); py = min(W - 1, max(0, int(v * W)))
        cols.append(cw[py, px, :3])
    # also centroid sample
    uc = sum(uvl[li].uv.x for li in p.loop_indices) / len(p.loop_indices)
    vc = sum(uvl[li].uv.y for li in p.loop_indices) / len(p.loop_indices)
    cols.append(cw[min(W-1,int(vc*W)), min(W-1,int(uc*W)), :3])
    c = np.mean(cols, 0)
    mxv, mnv = c.max(), c.min(); sat = (mxv - mnv) / max(mxv, 1e-4)
    if c[0] >= c[1] >= c[2] * 0.9 and c[0] > 0.3 and sat > 0.42:
        p.material_index = 1; nglow += 1
print("GLOW_FACES", nglow)
bpy.ops.wm.save_as_mainfile(filepath=out)
