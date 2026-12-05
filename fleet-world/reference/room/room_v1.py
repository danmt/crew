# Crew room kit: one standard room, 10 seats (5 per side wall), identified by its colour and the sign on its back wall.
# Usage: bl.sh -b --python room.py -- out_dir
# Coordinates are written in three.js terms (x across, y up, z toward the door) and converted to Blender (x, -z, y).
# Room origin: floor centre at ground level; the floor top is at y = 0.2 (droids stand there).
# Inner wall faces: x = ±7.5, back z = -10, front z = +10 (door gap 3.2 m centred). Seats: z = -6.8 + 2.8 k.
# Materials named "RoomTint" get the room colour at runtime (emissive); everything else is neutral.
import bpy, bmesh, math, os, sys
from mathutils import Vector, Matrix
OUT = sys.argv[sys.argv.index("--") + 1:][0]; HERE = os.path.dirname(os.path.abspath(__file__))
bpy.ops.wm.read_factory_settings(use_empty=True)
M = {}
def mat(n, c, metal=0.0, rough=0.6, em=None, es=0.0, tex=None):
    m = bpy.data.materials.new(n); m.use_nodes = True; b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*c, 1); b.inputs["Metallic"].default_value = metal; b.inputs["Roughness"].default_value = rough
    if tex:
        t = m.node_tree.nodes.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(os.path.join(HERE, tex)); m.node_tree.links.new(t.outputs[0], b.inputs["Base Color"])
    if em: b.inputs["Emission Color"].default_value = (*em, 1); b.inputs["Emission Strength"].default_value = es
    M[n] = m; return m
mat("Floor", (1, 1, 1), 0.5, 0.7, tex="floor.png")
mat("Inset", (0.035, 0.042, 0.055), 0.5, 0.6)
mat("Bay", (0.06, 0.07, 0.085), 0.55, 0.55)
mat("Wall", (1, 1, 1), 0.5, 0.55, tex="panel.png")
mat("WallDark", (0.04, 0.05, 0.065), 0.6, 0.5)
mat("Pillar", (0.14, 0.17, 0.21), 0.7, 0.4)
mat("Metal", (0.42, 0.45, 0.5), 0.9, 0.35)
mat("Dark", (0.02, 0.024, 0.03), 0.4, 0.5)
mat("Hazard", (0.78, 0.55, 0.06), 0.1, 0.5)
mat("Black", (0.01, 0.01, 0.012), 0.2, 0.6)
mat("Crate", (0.22, 0.2, 0.15), 0.1, 0.8)
mat("Orange", (0.8, 0.3, 0.04), 0.1, 0.5)
mat("Red", (0.5, 0.04, 0.03), 0.2, 0.45)
mat("Glass", (0.05, 0.1, 0.14), 0.2, 0.1)
mat("RoomTint", (0.02, 0.02, 0.02), 0.0, 0.4, em=(1, 1, 1), es=2.0)
mat("White", (0.9, 0.95, 1.0), 0.0, 0.4, em=(0.9, 0.95, 1.0), es=3.0)

OBJ = []
def link(bm, name, m, bev=0.0):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o); o.data.materials.append(M[m])
    if bev > 0: md = o.modifiers.new("b", "BEVEL"); md.width = bev; md.segments = 1; md.limit_method = "ANGLE"
    OBJ.append(o); return o
def B(name, x0, x1, y0, y1, z0, z1, m, bev=0.0, uv=None):
    """axis box in three.js coords"""
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.transform(bm, matrix=Matrix.Translation(((x0 + x1) / 2, -(z0 + z1) / 2, (y0 + y1) / 2)) @ Matrix.Diagonal((x1 - x0, z1 - z0, y1 - y0, 1)), verts=bm.verts)
    if uv:   # world-space planar uv, uv metres per tile, projected on the face's dominant plane
        lay = bm.loops.layers.uv.new()
        for f in bm.faces:
            n = f.normal; ax = max(range(3), key=lambda i: abs(n[i]))
            for l in f.loops:
                c = l.vert.co; u, v = [(c.y, c.z), (c.x, c.z), (c.x, c.y)][ax]; l[lay].uv = (u / uv, v / uv)
    return link(bm, name, m, bev)
def C(name, p0, p1, r, m, seg=12):
    p0 = Vector((p0[0], -p0[2], p0[1])); p1 = Vector((p1[0], -p1[2], p1[1])); bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r, depth=(p1 - p0).length)
    q = Vector((0, 0, 1)).rotation_difference((p1 - p0).normalized())
    bmesh.ops.transform(bm, matrix=Matrix.Translation((p0 + p1) / 2) @ q.to_matrix().to_4x4(), verts=bm.verts)
    return link(bm, name, m)
def ring(name, x, z, r0, r1, y, m, seg=40):
    bm = bmesh.new(); vs = []
    for i in range(seg):
        a = 2 * math.pi * i / seg; vs.append((bm.verts.new((x + r0 * math.cos(a), -(z + r0 * math.sin(a)), y)), bm.verts.new((x + r1 * math.cos(a), -(z + r1 * math.sin(a)), y))))
    for i in range(seg):
        a, b = vs[i], vs[(i + 1) % seg]; bm.faces.new((a[0], b[0], b[1], a[1]))
    return link(bm, name, m)
F = 0.2      # floor top
W, D = 7.5, 10.0
SEATS = [-6.8 + 2.8 * k for k in range(5)]
# ---------------- floor
B("floor", -W - 0.35, W + 0.35, 0, F, -D - 0.35, D + 0.35, "Floor", uv=2.0)
# centre aisle: inset plate with lit edges, hazard at the door
B("aisle", -2.2, 2.2, F, F + 0.004, -8.3, D, "Inset")
for sx in (-1, 1): B(f"aisle_edge{sx}", sx * 2.2 - 0.03, sx * 2.2 + 0.03, F, F + 0.008, -8.3, D, "RoomTint")
for k in range(9):
    x0 = -1.6 + k * 0.36; B(f"door_haz{k}", x0, x0 + 0.18, F, F + 0.006, D - 0.6, D, "Hazard")
# seat bays: a darker plate along each wall per seat, with corner marks
for sx in (-1, 1):
    for i, z in enumerate(SEATS):
        B(f"bay{sx}{i}", sx * W - sx * 3.6 if sx > 0 else -W, W if sx > 0 else -W + 3.6, F, F + 0.003, z - 1.25, z + 1.25, "Bay")
        for cz in (z - 1.25, z + 1.18):
            xi = sx * (W - 3.6); B(f"mark{sx}{i}{cz}", min(xi, xi - sx * 0.4), max(xi, xi - sx * 0.4) if False else max(xi, xi + sx * 0.4), F, F + 0.006, cz, cz + 0.07, "Hazard")
# floor hatch and drain in the aisle
B("hatch", -0.7, 0.7, F, F + 0.01, -2.4, -1.0, "Dark")
for k in range(6): B(f"hatch_slot{k}", -0.6, 0.6, F + 0.01, F + 0.014, -2.3 + k * 0.22, -2.22 + k * 0.22, "Metal")
# ---------------- walls: side 1.9 m, back 2.7 m, front 0.9 m (a cutaway, so the camera sees in)
for sx in (-1, 1):
    B(f"wall{sx}", sx * W, sx * (W + 0.35), 0, 1.9 + F, -D - 0.35, D + 0.35, "Wall", uv=1.2)
    B(f"trim{sx}", sx * (W - 0.02), sx * (W + 0.37), 1.9 + F, 1.96 + F, -D - 0.35, D + 0.35, "RoomTint")
    # pillars between seats, each with a vertical light strip
    for z in [SEATS[0] - 1.4] + [s + 1.4 for s in SEATS]:
        B(f"pillar{sx}{z}", sx * (W - 0.22), sx * W, 0, 2.05 + F, z - 0.16, z + 0.16, "Pillar", 0.01)
        B(f"pstrip{sx}{z}", sx * (W - 0.235), sx * (W - 0.22), 0.4 + F, 1.75 + F, z - 0.03, z + 0.03, "RoomTint")
    # conduit along the top of the wall
    C(f"conduit{sx}", (sx * (W - 0.08), 1.78 + F, -D), (sx * (W - 0.08), 1.78 + F, D), 0.045, "Metal", 8)
B("wall_back", -W - 0.35, W + 0.35, 0, 2.7 + F, -D - 0.35, -D, "Wall", uv=1.2)
B("trim_back", -W - 0.37, W + 0.37, 2.7 + F, 2.76 + F, -D - 0.37, -D + 0.02, "RoomTint")
for sx in (-1, 1):
    B(f"wall_front{sx}", sx * 1.6, sx * (W + 0.35), 0, 0.9 + F, D, D + 0.35, "Wall", uv=1.2)
    B(f"trim_front{sx}", sx * 1.6, sx * (W + 0.37), 0.9 + F, 0.96 + F, D - 0.02, D + 0.37, "RoomTint")
    # door posts with a light strip
    B(f"door_post{sx}", sx * 1.6 - 0.15, sx * 1.6 + 0.15, 0, 1.25 + F, D - 0.05, D + 0.4, "Pillar", 0.01)
    B(f"door_strip{sx}", sx * 1.6 - 0.03, sx * 1.6 + 0.03, 0.25 + F, 1.1 + F, D - 0.07, D - 0.05, "RoomTint")
# ---------------- back wall: the sign, the room console, conduit, racks
B("sign_box", -3.2, 3.2, 2.85 + F, 3.85 + F, -D - 0.1, -D + 0.25, "Dark", 0.02)
B("sign_rim", -3.28, 3.28, 2.8 + F, 2.85 + F, -D - 0.1, -D + 0.3, "RoomTint")
B("sign_rim_top", -3.28, 3.28, 3.85 + F, 3.9 + F, -D - 0.1, -D + 0.3, "RoomTint")
for sx in (-1, 1): B(f"sign_strut{sx}", sx * 2.6 - 0.06, sx * 2.6 + 0.06, 2.6 + F, 2.85 + F, -D - 0.05, -D + 0.1, "Metal")
# the console: a desk with a tall screen housing (the live screen is drawn by the page at z = -9.53)
B("core_base", -1.7, 1.7, 0, 0.95 + F, -D, -8.55, "Pillar", 0.03)
B("core_top", -1.75, 1.75, 0.95 + F, 1.0 + F, -D, -8.5, "Metal", 0.01)
B("core_lip", -1.75, 1.75, 0.3 + F, 0.36 + F, -8.56, -8.5, "RoomTint")
B("core_screen_house", -1.6, 1.6, 1.0 + F, 2.35 + F, -D, -9.56, "Dark", 0.02)
B("core_keys", -1.2, 1.2, 1.0 + F, 1.04 + F, -9.1, -8.7, "Black")
for k in range(10): B(f"core_key{k}", -1.1 + k * 0.22, -0.95 + k * 0.22, 1.04 + F, 1.06 + F, -9.0, -8.85, "Metal")
for sx in (-1, 1):
    for k, y in enumerate((2.05, 2.25)):
        C(f"bpipe{sx}{k}", (sx * 1.8, y + F, -D + 0.08 + k * 0.1), (sx * (W - 0.2), y + F, -D + 0.08 + k * 0.1), 0.05, "Metal" if k else "Orange", 10)
    # server racks in the back corners, with room-coloured status LEDs
    for j in range(2):
        x0 = sx * (W - 0.05 - j * 0.75); x1 = x0 - sx * 0.68
        B(f"rack{sx}{j}", min(x0, x1), max(x0, x1), 0, 2.0 + F, -D, -D + 0.85, "Dark", 0.015)
        for r in range(7):
            y = 0.35 + F + r * 0.22
            B(f"rack_u{sx}{j}{r}", min(x0, x1) + 0.05, max(x0, x1) - 0.05, y, y + 0.14, -D + 0.85, -D + 0.86, "WallDark")
            for l in range(3):
                lx = min(x0, x1) + 0.1 + l * 0.05
                B(f"led{sx}{j}{r}{l}", lx, lx + 0.025, y + 0.05, y + 0.08, -D + 0.86, -D + 0.87, "RoomTint" if (r + l + j) % 3 else "White")
    # a coolant tank beside the racks
    C(f"tank{sx}", (sx * (W - 1.85), F, -D + 0.5), (sx * (W - 1.85), 1.5 + F, -D + 0.5), 0.3, "Metal", 16)
    C(f"tank_band{sx}", (sx * (W - 1.85), 1.1 + F, -D + 0.5), (sx * (W - 1.85), 1.16 + F, -D + 0.5), 0.305, "RoomTint", 16)
    C(f"tank_pipe{sx}", (sx * (W - 1.85), 1.5 + F, -D + 0.5), (sx * (W - 1.85), 2.05 + F, -D + 0.1), 0.04, "Metal", 8)
# ---------------- front: charging pads, crates, a cart, an extinguisher
for sx in (-1, 1):
    for px in (3.4, 5.9):
        x = sx * px; z = 8.3
        C(f"pad{sx}{px}", (x, F, z), (x, F + 0.05, z), 0.75, "Pillar", 28)
        ring(f"padring{sx}{px}", x, z, 0.6, 0.68, F + 0.052, "RoomTint")
        B(f"pad_post{sx}{px}", x - 0.08, x + 0.08, F, F + 0.7, D - 0.25, D - 0.05, "Pillar", 0.01)
        B(f"pad_post_led{sx}{px}", x - 0.04, x + 0.04, F + 0.5, F + 0.62, D - 0.26, D - 0.25, "RoomTint")
    # crates stacked in the front corner
    cx = sx * (W - 0.5)
    B(f"crate_a{sx}", cx - 0.42, cx + 0.42, F, F + 0.6, D - 0.95, D - 0.1, "Crate", 0.02)
    B(f"crate_b{sx}", cx - 0.3, cx + 0.3, F + 0.6, F + 1.0, D - 0.8, D - 0.2, "Crate", 0.02)
    B(f"crate_c{sx}", cx - 0.35, cx + 0.35, F, F + 0.45, D - 1.9, D - 1.1, "Orange", 0.02)
    for yy in (F + 0.2, F + 0.45): B(f"crate_band{sx}{yy}", cx - 0.43, cx + 0.43, yy, yy + 0.03, D - 0.96, D - 0.09, "Black")
    # extinguisher on the first pillar of each wall
    C(f"ext{sx}", (sx * (W - 0.32), F + 0.6, SEATS[0] - 1.4), (sx * (W - 0.32), F + 1.05, SEATS[0] - 1.4), 0.08, "Red", 10)
# a parts cart on the left of the door
B("cart", -3.0, -2.4, F + 0.15, F + 0.85, D - 1.5, D - 0.9, "Pillar", 0.01)
B("cart_top", -3.05, -2.35, F + 0.85, F + 0.88, D - 1.55, D - 0.85, "Metal")
for x in (-2.95, -2.45):
    for z in (D - 1.45, D - 0.95): C(f"cart_wheel{x}{z}", (x - 0.03, F + 0.07, z), (x + 0.03, F + 0.07, z), 0.07, "Black", 8)
B("cart_bin", -2.95, -2.45, F + 0.88, F + 1.02, D - 1.45, D - 1.0, "Orange", 0.01)

# ---------------- finish: one mesh, export
dg = bpy.context.evaluated_depsgraph_get(); bm_all = bmesh.new(); mats = list(M.values()); midx = {m.name: i for i, m in enumerate(mats)}
for o in OBJ:
    me = o.evaluated_get(dg).to_mesh(); me.transform(o.matrix_world)
    for p in me.polygons: p.material_index = midx[o.data.materials[0].name]
    bm_all.from_mesh(me); o.evaluated_get(dg).to_mesh_clear()
me = bpy.data.meshes.new("CrewRoom"); bm_all.to_mesh(me); bm_all.free()
for m in mats: me.materials.append(m)
for o in OBJ: bpy.data.objects.remove(o)
ob = bpy.data.objects.new("CrewRoom", me); bpy.context.scene.collection.objects.link(ob)
for p in me.polygons: p.use_smooth = False
print("STATS tris", sum(len(p.vertices) - 2 for p in me.polygons))
os.makedirs(OUT, exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "crew_room.blend"))
bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, "crew_room.glb"), export_format="GLB", export_yup=True)
print("SAVED")
