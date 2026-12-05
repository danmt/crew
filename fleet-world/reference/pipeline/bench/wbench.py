# Standard crew workbench (top 0.90 m, 1.20 x 0.60 m) with the clutter of real use.
# Usage: bl.sh -b --python wbench.py -- out_dir
# Asset space: origin = centre of the bench front edge on the floor, the bench extends toward -Y (away from the droid),
# so in a scene it is placed at y = -edge (Blender) / z = +edge (three.js). Writes workbench.glb, workbench.blend and
# workbench_boxes.json (axis-aligned obstacle boxes for collision checks; the work plate is the target, not an obstacle).
import bpy, bmesh, math, os, sys, json
from mathutils import Vector, Matrix
OUT = sys.argv[sys.argv.index("--") + 1:][0]; HERE = os.path.dirname(os.path.abspath(__file__))
bpy.ops.wm.read_factory_settings(use_empty=True)
M = {}
def mat(n, c, metal=0.0, rough=0.6, em=None, es=0.0, tex=None, emtex=None):
    m = bpy.data.materials.new(n); m.use_nodes = True; b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*c, 1); b.inputs["Metallic"].default_value = metal; b.inputs["Roughness"].default_value = rough
    nt = m.node_tree
    if tex:
        t = nt.nodes.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(os.path.join(HERE, tex)); nt.links.new(t.outputs[0], b.inputs["Base Color"])
    if em:
        b.inputs["Emission Color"].default_value = (*em, 1); b.inputs["Emission Strength"].default_value = es
    if emtex:
        t = nt.nodes.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(os.path.join(HERE, emtex))
        nt.links.new(t.outputs[0], b.inputs["Emission Color"]); b.inputs["Emission Strength"].default_value = es
    M[n] = m; return m
mat("Frame", (0.10, 0.115, 0.135), 0.75, 0.45)
mat("Top", (0.20, 0.21, 0.225), 0.7, 0.5)
mat("Mat", (0.035, 0.055, 0.05), 0.0, 0.92)
mat("Hazard", (0.78, 0.55, 0.06), 0.1, 0.5)
mat("Black", (0.012, 0.012, 0.014), 0.2, 0.6)
mat("Brass", (0.62, 0.45, 0.17), 0.9, 0.35)
mat("Peg", (1, 1, 1), 0.3, 0.7, tex="pegboard.png")
mat("Steel", (0.55, 0.56, 0.58), 0.95, 0.3)
mat("Red", (0.48, 0.05, 0.035), 0.1, 0.5)
mat("Orange", (0.85, 0.32, 0.04), 0.05, 0.55)
mat("Blue", (0.06, 0.16, 0.42), 0.1, 0.5)
mat("Grey", (0.32, 0.33, 0.35), 0.4, 0.55)
mat("Board", (0.03, 0.2, 0.09), 0.1, 0.5)
mat("Plate", (0.45, 0.47, 0.5), 0.7, 0.4)
mat("Lamp", (1, 0.93, 0.82), 0.0, 0.4, em=(1, 0.9, 0.78), es=6.0)
mat("Screen", (0.02, 0.02, 0.03), 0.0, 0.3, emtex="screen.png", es=1.6)
mat("Rubber", (0.02, 0.02, 0.022), 0.0, 0.85)

OBJ, BOXES = [], []
def link(bm, name, m, bev=0.0, seg=1, box=True):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o); o.data.materials.append(M[m])
    if bev > 0: md = o.modifiers.new("b", "BEVEL"); md.width = bev; md.segments = seg; md.limit_method = "ANGLE"
    OBJ.append(o)
    if box:
        vs = [v.co for v in me.vertices]
        BOXES.append([name] + [round(f(v[i] for v in vs), 4) for i in range(3) for f in (min, max)])
    return o
def box(name, x0, x1, d0, d1, z0, z1, m, bev=0.003, box_=True):
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.transform(bm, matrix=Matrix.Translation(((x0 + x1) / 2, -(d0 + d1) / 2, (z0 + z1) / 2)) @ Matrix.Diagonal((x1 - x0, d1 - d0, z1 - z0, 1)), verts=bm.verts)
    return link(bm, name, m, bev, 2 if bev > 0.004 else 1, box_)
def cyl(name, p0, p1, r, m, seg=12, bev=0.0, box_=True):
    p0, p1 = Vector(p0), Vector(p1); bm = bmesh.new(); L = (p1 - p0).length
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r, depth=L)
    q = Vector((0, 0, 1)).rotation_difference((p1 - p0).normalized())
    bmesh.ops.transform(bm, matrix=Matrix.Translation((p0 + p1) / 2) @ q.to_matrix().to_4x4(), verts=bm.verts)
    return link(bm, name, m, bev, 1, box_)
def P(x, d, z): return (x, -d, z)          # bench coords: x across, d depth from the front edge, z up

# ---------------- frame
for sx in (-1, 1):
    for d in (0.04, 0.56):
        box(f"leg{sx}{d}", sx * 0.56 - 0.025, sx * 0.56 + 0.025, d - 0.025, d + 0.025, 0.03, 0.855, "Frame", 0.004)
        cyl(f"foot{sx}{d}", P(sx * 0.56, d, 0.0), P(sx * 0.56, d, 0.03), 0.028, "Rubber", 10)
    box(f"rail_side{sx}", sx * 0.56 - 0.02, sx * 0.56 + 0.02, 0.065, 0.535, 0.10, 0.13, "Frame", 0.003)
box("rail_back", -0.535, 0.535, 0.545, 0.575, 0.10, 0.13, "Frame", 0.003)
box("apron_front", -0.535, 0.535, 0.025, 0.05, 0.80, 0.855, "Frame", 0.003)
box("apron_back", -0.535, 0.535, 0.55, 0.575, 0.80, 0.855, "Frame", 0.003)
box("shelf_low", -0.535, 0.535, 0.065, 0.535, 0.13, 0.15, "Grey", 0.003)
# ---------------- top: steel slab, hazard band on the front face, brass ruler, rubber work mat
box("top", -0.6, 0.6, 0.0, 0.6, 0.855, 0.9, "Top", 0.006)
for k in range(24):
    x0 = -0.6 + k * 0.05
    box(f"haz{k}", x0 + 0.002, x0 + 0.048, -0.002, 0.0, 0.86, 0.895, "Hazard" if k % 2 == 0 else "Black", 0.0, False)
box("ruler", -0.55, 0.55, 0.008, 0.026, 0.9, 0.9015, "Brass", 0.0, False)
for k in range(23):
    x = -0.55 + k * 0.05; box(f"tick{k}", x - 0.0012, x + 0.0012, 0.008, 0.018 if k % 2 else 0.024, 0.9015, 0.9025, "Black", 0.0, False)
box("mat", -0.36, 0.36, 0.04, 0.40, 0.9, 0.904, "Mat", 0.003)
# ---------------- the work: plate with a circuit board (target, not an obstacle)
box("work_plate", -0.1, 0.1, 0.08, 0.20, 0.904, 0.922, "Plate", 0.003, False)
box("work_board", -0.05, 0.05, 0.105, 0.175, 0.922, 0.925, "Board", 0.0, False)
for i, (x, d) in enumerate([(-0.03, 0.12), (0.0, 0.15), (0.025, 0.125), (0.03, 0.16)]):
    box(f"chip{i}", x - 0.009, x + 0.009, d - 0.007, d + 0.007, 0.925, 0.929, "Black", 0.0, False)
for i, (x, d) in enumerate([(-0.085, 0.095), (0.085, 0.095), (-0.085, 0.185), (0.085, 0.185)]):
    cyl(f"bolt{i}", P(x, d, 0.922), P(x, d, 0.928), 0.006, "Steel", 6, box_=False)
# ---------------- vise on the droid-left front corner
box("vise_base", 0.40, 0.56, 0.02, 0.17, 0.9, 0.93, "Blue", 0.004)
box("vise_jaw_fixed", 0.42, 0.54, 0.13, 0.17, 0.93, 1.0, "Blue", 0.004)
box("vise_jaw_move", 0.42, 0.54, 0.04, 0.08, 0.93, 1.0, "Blue", 0.004)
box("vise_pads", 0.43, 0.53, 0.08, 0.09, 0.95, 0.995, "Steel", 0.0, False)
cyl("vise_screw", P(0.48, 0.0, 0.955), P(0.48, 0.13, 0.955), 0.008, "Steel", 8)
cyl("vise_bar", P(0.42, 0.0, 0.955), P(0.54, 0.0, 0.955), 0.005, "Steel", 6)
# ---------------- back: pegboard, tools, parts shelf, terminal, lamp
bm = bmesh.new(); uv = bm.loops.layers.uv.new()
vs = [bm.verts.new(P(x, 0.585, z)) for x, z in ((-0.58, 0.9), (0.58, 0.9), (0.58, 1.5), (-0.58, 1.5))]
f = bm.faces.new(vs); f.normal_update()
if f.normal.y < 0: f.normal_flip()
for l in f.loops: l[uv].uv = ((l.vert.co.x + 0.58) / 0.1, (l.vert.co.z - 0.9) / 0.1)
link(bm, "pegboard", "Peg", box=False)
box("pegboard_back", -0.585, 0.585, 0.586, 0.6, 0.9, 1.505, "Frame", 0.002)
for sx in (-1, 1): box(f"post{sx}", sx * 0.585 - 0.012, sx * 0.585 + 0.012, 0.57, 0.6, 0.9, 1.52, "Frame", 0.003)
# wrenches (three sizes), screwdrivers, hammer, pliers, cable coil
for i, (x, L) in enumerate([(-0.48, 0.20), (-0.43, 0.17), (-0.385, 0.14)]):
    box(f"wrench{i}", x - 0.008, x + 0.008, 0.574, 0.58, 1.38 - L, 1.38, "Steel", 0.002)
    cyl(f"wrench_head{i}", P(x, 0.572, 1.39), P(x, 0.582, 1.39), 0.02 - i * 0.002, "Steel", 10)
    cyl(f"hook_w{i}", P(x, 0.585, 1.405), P(x, 0.56, 1.405), 0.003, "Steel", 6, box_=False)
for i, (x, c) in enumerate([(-0.31, "Red"), (-0.27, "Orange"), (-0.23, "Red"), (-0.19, "Blue")]):
    cyl(f"sd_handle{i}", P(x, 0.567, 1.30), P(x, 0.567, 1.39), 0.012, c, 8)
    cyl(f"sd_shaft{i}", P(x, 0.567, 1.16 + i * 0.015), P(x, 0.567, 1.30), 0.0035, "Steel", 6)
box("hammer_handle", 0.17, 0.19, 0.566, 0.58, 1.12, 1.40, "Orange", 0.003)
box("hammer_head", 0.13, 0.23, 0.562, 0.582, 1.40, 1.44, "Grey", 0.004)
box("pliers_a", 0.27, 0.285, 0.572, 0.58, 1.20, 1.40, "Steel", 0.002)
box("pliers_b", 0.30, 0.315, 0.572, 0.58, 1.20, 1.40, "Steel", 0.002)
box("pliers_grip_a", 0.268, 0.287, 0.57, 0.581, 1.20, 1.29, "Red", 0.003)
box("pliers_grip_b", 0.298, 0.317, 0.57, 0.581, 1.20, 1.29, "Red", 0.003)
bpy.ops.mesh.primitive_torus_add(major_radius=0.07, minor_radius=0.012, major_segments=20, minor_segments=6, location=P(0.46, 0.56, 1.33), rotation=(math.pi / 2, 0, 0))
o = bpy.context.active_object; o.name = "cable_coil"; o.data.materials.append(M["Orange"]); OBJ.append(o)
vs_ = [o.matrix_world @ v.co for v in o.data.vertices]; BOXES.append(["cable_coil"] + [round(f(v[i] for v in vs_), 4) for i in range(3) for f in (min, max)])
# parts shelf (narrow, centred, so the Builder's front legs pass either side of it)
box("shelf_top", -0.3, 0.3, 0.45, 0.585, 1.20, 1.22, "Grey", 0.003)
for sx in (-1, 1): box(f"shelf_bracket{sx}", sx * 0.28 - 0.006, sx * 0.28 + 0.006, 0.50, 0.585, 1.14, 1.20, "Frame", 0.002)
for i, (x, c) in enumerate([(-0.22, "Blue"), (-0.08, "Orange"), (0.06, "Blue"), (0.2, "Grey")]):
    box(f"bin{i}", x - 0.06, x + 0.06, 0.46, 0.58, 1.22, 1.29, c, 0.004)
    box(f"bin_label{i}", x - 0.03, x + 0.03, 0.458, 0.46, 1.25, 1.27, "Plate", 0.0, False)
# terminal on a pegboard bracket, droid-right
box("term_body", -0.56, -0.36, 0.555, 0.583, 1.10, 1.25, "Black", 0.005)
box("term_screen", -0.548, -0.372, 0.553, 0.555, 1.11, 1.24, "Screen", 0.0, False)
# overhead lamp: arm from the top of the pegboard to a head above the work
cyl("lamp_mount", P(0.0, 0.6, 1.50), P(0.0, 0.6, 1.56), 0.02, "Black", 10)
cyl("lamp_arm1", P(0.0, 0.6, 1.55), P(0.0, 0.42, 1.62), 0.01, "Grey", 8)
cyl("lamp_arm2", P(0.0, 0.42, 1.62), P(0.0, 0.30, 1.56), 0.01, "Grey", 8)
cyl("lamp_head", P(0.0, 0.28, 1.56), P(0.0, 0.28, 1.50), 0.06, "Black", 16)
cyl("lamp_glow", P(0.0, 0.28, 1.502), P(0.0, 0.28, 1.497), 0.05, "Lamp", 16, box_=False)
# screw tray at the back of the top
box("tray", -0.05, 0.20, 0.47, 0.56, 0.9, 0.93, "Grey", 0.003)
for k in range(1, 4): box(f"tray_div{k}", -0.05 + k * 0.0625 - 0.002, -0.05 + k * 0.0625 + 0.002, 0.47, 0.56, 0.9, 0.93, "Grey", 0.0, False)
# under the bench: drawer unit (droid-right), toolbox and bins on the low shelf
box("drawers", -0.53, -0.22, 0.05, 0.55, 0.60, 0.80, "Frame", 0.004)
for k, (z0, z1) in enumerate([(0.61, 0.70), (0.71, 0.79)]):
    box(f"drawer{k}", -0.52, -0.23, 0.045, 0.05, z0, z1, "Grey", 0.002, False)
    box(f"drawer_h{k}", -0.42, -0.33, 0.035, 0.045, (z0 + z1) / 2 - 0.006, (z0 + z1) / 2 + 0.006, "Steel", 0.002, False)
box("toolbox", -0.48, -0.12, 0.12, 0.42, 0.15, 0.33, "Red", 0.006)
box("toolbox_lid", -0.47, -0.13, 0.13, 0.41, 0.33, 0.35, "Red", 0.004)
box("toolbox_handle", -0.36, -0.24, 0.26, 0.28, 0.35, 0.38, "Black", 0.003)
for i, x in enumerate((0.05, 0.19, 0.33)):
    box(f"lbin{i}", x, x + 0.12, 0.10, 0.30, 0.15, 0.26, "Blue" if i != 1 else "Orange", 0.004)
cyl("spool", P(0.25, 0.42, 0.15), P(0.25, 0.42, 0.30), 0.09, "Grey", 16)
cyl("spool_wire", P(0.25, 0.42, 0.165), P(0.25, 0.42, 0.285), 0.094, "Orange", 16, box_=False)

# ---------------- finish: apply bevels, join into one mesh, export
for o in OBJ:
    bpy.context.view_layer.objects.active = o
    for md in list(o.modifiers): bpy.ops.object.modifier_apply(modifier=md.name) if False else None
dg = bpy.context.evaluated_depsgraph_get()
bm_all = bmesh.new()
mats = list(M.values()); midx = {m.name: i for i, m in enumerate(mats)}
for o in OBJ:
    me = o.evaluated_get(dg).to_mesh(); me.transform(o.matrix_world)
    for p in me.polygons: p.material_index = midx[o.data.materials[0].name]
    bm_all.from_mesh(me); o.evaluated_get(dg).to_mesh_clear()
me = bpy.data.meshes.new("Workbench"); bm_all.to_mesh(me); bm_all.free()
for m in mats: me.materials.append(m)
for o in OBJ: bpy.data.objects.remove(o)
wb = bpy.data.objects.new("Workbench", me); bpy.context.scene.collection.objects.link(wb)
for p in me.polygons: p.use_smooth = False
print("STATS tris", sum(len(p.vertices) - 2 for p in me.polygons), "boxes", len(BOXES))
os.makedirs(OUT, exist_ok=True)
json.dump(BOXES, open(os.path.join(OUT, "workbench_boxes.json"), "w"), indent=0)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "workbench.blend"))
bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, "workbench.glb"), export_format="GLB", export_yup=True)
print("SAVED")
