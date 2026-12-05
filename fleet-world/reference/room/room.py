# Crew room kit v2: one standard room, 10 seats in cubicles (5 per side wall), known by its colour and the sign over its console.
# Usage: bl.sh -b --python room.py -- out_dir
# Coordinates are written in three.js terms (x across, y up, z toward the door) and converted to Blender (x, -z, y).
# Room origin: floor centre at ground level; floor top at y = 0.2. Inner walls: x = ±9.0, z = ±12; door gap 3.2 m at the front.
# Seats: z = -8 + 3.6 k on each side wall; seat i < 5 is on the left (x < 0), k = i % 5.
# Materials the page recolours: RoomTint (room colour), Seat0..Seat9 (crew-slot colours), Holo (room colour, see-through).
# Objects: "Base" always; variant sets "v_<place>_<letter>" (the page shows one per place per room); "Holo" spins.
import bpy, bmesh, math, os, sys, random
from mathutils import Vector, Matrix
OUT = sys.argv[sys.argv.index("--") + 1:][0]; HERE = os.path.dirname(os.path.abspath(__file__))
bpy.ops.wm.read_factory_settings(use_empty=True)
M = {}
def mat(n, c, metal=0.0, rough=0.6, em=None, es=0.0, tex=None, alpha=None):
    m = bpy.data.materials.new(n); m.use_nodes = True; b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*c, 1); b.inputs["Metallic"].default_value = metal; b.inputs["Roughness"].default_value = rough
    if tex:
        t = m.node_tree.nodes.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(os.path.join(HERE, tex)); m.node_tree.links.new(t.outputs[0], b.inputs["Base Color"])
    if em: b.inputs["Emission Color"].default_value = (*em, 1); b.inputs["Emission Strength"].default_value = es
    if alpha is not None: b.inputs["Alpha"].default_value = alpha; m.blend_method = "BLEND"
    M[n] = m; return m
mat("Floor", (1, 1, 1), 0.5, 0.7, tex="floor.png")
mat("Inset", (0.035, 0.042, 0.055), 0.5, 0.6)
mat("Bay", (0.055, 0.065, 0.08), 0.55, 0.55)
mat("Wall", (1, 1, 1), 0.5, 0.55, tex="panel.png")
mat("WallDark", (0.04, 0.05, 0.065), 0.6, 0.5)
mat("Pillar", (0.14, 0.17, 0.21), 0.7, 0.4)
mat("Partition", (0.30, 0.34, 0.40), 0.3, 0.6)
mat("Felt", (0.12, 0.14, 0.17), 0.0, 0.95)
mat("Metal", (0.42, 0.45, 0.5), 0.9, 0.35)
mat("Dark", (0.02, 0.024, 0.03), 0.4, 0.5)
mat("Hazard", (0.78, 0.55, 0.06), 0.1, 0.5)
mat("Black", (0.01, 0.01, 0.012), 0.2, 0.6)
mat("Crate", (0.22, 0.2, 0.15), 0.1, 0.8)
mat("Orange", (0.8, 0.3, 0.04), 0.1, 0.5)
mat("Red", (0.5, 0.04, 0.03), 0.2, 0.45)
mat("Blue", (0.05, 0.14, 0.38), 0.2, 0.5)
mat("Leaf", (0.05, 0.22, 0.08), 0.0, 0.8)
mat("Pot", (0.32, 0.3, 0.28), 0.1, 0.7)
mat("Screen", (0.01, 0.015, 0.02), 0.0, 0.3, em=(0.35, 0.55, 0.7), es=1.2)
mat("White", (0.9, 0.95, 1.0), 0.0, 0.4, em=(0.9, 0.95, 1.0), es=3.0)
mat("RoomTint", (0.02, 0.02, 0.02), 0.0, 0.4, em=(1, 1, 1), es=2.0)
for i in range(10):   # distinct values so the web optimiser does not merge them
    mat(f"Seat{i}", (0.02, 0.02, 0.021 + i * 0.001), 0.0, 0.4, em=(1, 1, 1), es=2.0)
mat("Holo", (0.0, 0.0, 0.0), 0.0, 0.3, em=(1, 1, 1), es=2.0, alpha=0.35)

GROUP = "Base"; OBJ = {}
def link(bm, name, m, bev=0.0):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o); o.data.materials.append(M[m])
    if bev > 0: md = o.modifiers.new("b", "BEVEL"); md.width = bev; md.segments = 1; md.limit_method = "ANGLE"
    OBJ.setdefault(GROUP, []).append(o); return o
def B(name, x0, x1, y0, y1, z0, z1, m, bev=0.0, uv=None):
    x0, x1 = min(x0, x1), max(x0, x1); z0, z1 = min(z0, z1), max(z0, z1)
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.transform(bm, matrix=Matrix.Translation(((x0 + x1) / 2, -(z0 + z1) / 2, (y0 + y1) / 2)) @ Matrix.Diagonal((x1 - x0, z1 - z0, y1 - y0, 1)), verts=bm.verts)
    if uv:
        lay = bm.loops.layers.uv.new()
        for f in bm.faces:
            n = f.normal; ax = max(range(3), key=lambda i: abs(n[i]))
            for l in f.loops:
                c = l.vert.co; u, v = [(c.y, c.z), (c.x, c.z), (c.x, c.y)][ax]; l[lay].uv = (u / uv, v / uv)
    return link(bm, name, m, bev)
def C(name, p0, p1, r, m, seg=12, r2=None):
    p0 = Vector((p0[0], -p0[2], p0[1])); p1 = Vector((p1[0], -p1[2], p1[1])); bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r if r2 is None else r2, depth=(p1 - p0).length)
    q = Vector((0, 0, 1)).rotation_difference((p1 - p0).normalized())
    bmesh.ops.transform(bm, matrix=Matrix.Translation((p0 + p1) / 2) @ q.to_matrix().to_4x4(), verts=bm.verts)
    return link(bm, name, m)
def S(name, x, y, z, r, m, sub=1):
    bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=r)
    bmesh.ops.transform(bm, matrix=Matrix.Translation((x, -z, y)), verts=bm.verts); return link(bm, name, m)
def ring(name, x, z, r0, r1, y, m, seg=40):
    bm = bmesh.new(); vs = []
    for i in range(seg):
        a = 2 * math.pi * i / seg; vs.append((bm.verts.new((x + r0 * math.cos(a), -(z + r0 * math.sin(a)), y)), bm.verts.new((x + r1 * math.cos(a), -(z + r1 * math.sin(a)), y))))
    for i in range(seg):
        a, b = vs[i], vs[(i + 1) % seg]; f = bm.faces.new((a[0], b[0], b[1], a[1])); f.normal_update()
        if f.normal.z < 0: f.normal_flip()
    return link(bm, name, m)

F = 0.2; W, D = 9.0, 12.0
SEATS = [-8.0 + 3.6 * k for k in range(5)]
BAY_IN = 4.0     # bays run from the wall to x = ±4.0
# ================= Base
# floor, aisle, door
B("floor", -W - 0.35, W + 0.35, 0, F, -D - 0.35, D + 0.35, "Floor", uv=2.0)
B("aisle", -3.0, 3.0, F, F + 0.004, -10.2, D, "Inset")
for sx in (-1, 1): B(f"aisle_edge{sx}", sx * 3.0 - 0.03, sx * 3.0 + 0.03, F, F + 0.008, -10.2, D, "RoomTint")
for k in range(9):
    x0 = -1.6 + k * 0.36; B(f"door_haz{k}", x0, x0 + 0.18, F, F + 0.006, D - 0.6, D, "Hazard")
for k in range(3):   # chevrons pointing into the room
    z = D - 1.4 - k * 0.7
    for sx in (-1, 1):
        bm = bmesh.new(); pts = [(0, z), (sx * 0.9, z + 0.5), (sx * 0.9, z + 0.75), (0, z + 0.25)]
        vs = [bm.verts.new((p[0], -p[1], F + 0.007)) for p in pts]; f = bm.faces.new(vs); f.normal_update()
        if f.normal.z < 0: f.normal_flip()
        link(bm, f"chev{k}{sx}", "WallDark")
B("hatch", -0.7, 0.7, F, F + 0.01, -1.4, 0.0, "Dark")
for k in range(6): B(f"hatch_slot{k}", -0.6, 0.6, F + 0.01, F + 0.014, -1.3 + k * 0.22, -1.22 + k * 0.22, "Metal")
# walls: side 1.9 m, back 2.7 m, front 0.9 m (a cutaway so the camera sees in)
for sx in (-1, 1):
    B(f"wall{sx}", sx * W, sx * (W + 0.35), 0, 1.9 + F, -D - 0.35, D + 0.35, "Wall", uv=1.2)
    B(f"trim{sx}", sx * (W - 0.02), sx * (W + 0.37), 1.9 + F, 1.96 + F, -D - 0.35, D + 0.35, "RoomTint")
    C(f"conduit{sx}", (sx * (W - 0.08), 1.8 + F, -D), (sx * (W - 0.08), 1.8 + F, D), 0.045, "Metal", 8)
    C(f"conduit2{sx}", (sx * (W - 0.08), 1.68 + F, -D), (sx * (W - 0.08), 1.68 + F, D), 0.03, "Orange", 8)
B("wall_back", -W - 0.35, W + 0.35, 0, 2.7 + F, -D - 0.35, -D, "Wall", uv=1.2)
B("trim_back", -W - 0.37, W + 0.37, 2.7 + F, 2.76 + F, -D - 0.37, -D + 0.02, "RoomTint")
for sx in (-1, 1):
    B(f"wall_front{sx}", sx * 1.6, sx * (W + 0.35), 0, 0.9 + F, D, D + 0.35, "Wall", uv=1.2)
    B(f"trim_front{sx}", sx * 1.6, sx * (W + 0.37), 0.9 + F, 0.96 + F, D - 0.02, D + 0.37, "RoomTint")
    B(f"door_post{sx}", sx * 1.6 - 0.15, sx * 1.6 + 0.15, 0, 1.25 + F, D - 0.05, D + 0.4, "Pillar", 0.01)
    B(f"door_strip{sx}", sx * 1.6 - 0.03, sx * 1.6 + 0.03, 0.25 + F, 1.1 + F, D - 0.07, D - 0.05, "RoomTint")
# cubicles: each seat owns its floor bay (outlined in its slot colour) and two partition panels capped in that colour
for sx in (-1, 1):
    for k, z in enumerate(SEATS):
        i = k if sx < 0 else 5 + k; st = f"Seat{i}"
        B(f"bay{i}", sx * W, sx * BAY_IN, F, F + 0.003, z - 1.68, z + 1.68, "Bay")
        B(f"bay_edge_in{i}", sx * BAY_IN, sx * (BAY_IN + 0.05), F, F + 0.007, z - 1.68, z + 1.68, st)
        for zz in (z - 1.68, z + 1.63): B(f"bay_edge_side{i}{zz}", sx * BAY_IN, sx * (W - 2.25), F, F + 0.007, zz, zz + 0.05, st)
        for e, zz in enumerate((z - 1.74, z + 1.74)):          # the two panels, 0.1 m clear of the neighbour's
            B(f"panel{i}{e}", sx * W, sx * (W - 2.2), F, F + 0.95, zz - 0.035, zz + 0.035, "Partition", 0.005)
            B(f"panel_felt{i}{e}", sx * (W - 0.05), sx * (W - 2.15), F + 0.22, F + 0.86, zz - 0.04, zz + 0.04, "Felt")
            B(f"panel_cap{i}{e}", sx * W, sx * (W - 2.2), F + 0.95, F + 0.99, zz - 0.045, zz + 0.045, st)
            B(f"panel_post{i}{e}", sx * (W - 2.2), sx * (W - 2.32), F, F + 1.1, zz - 0.06, zz + 0.06, "Pillar", 0.01)
            B(f"panel_post_led{i}{e}", sx * (W - 2.2), sx * (W - 2.32), F + 1.1, F + 1.16, zz - 0.06, zz + 0.06, st)
        # a slot-coloured plate high on the wall over the bench
        B(f"plate{i}", sx * (W - 0.02), sx * (W - 0.05), F + 1.86, F + 1.88, z - 0.5, z + 0.5, st)
# back wall: the sign, the console, pipes, cable runs
B("sign_box", -3.2, 3.2, 2.85 + F, 3.85 + F, -D - 0.1, -D + 0.25, "Dark", 0.02)
B("sign_rim", -3.28, 3.28, 2.8 + F, 2.85 + F, -D - 0.1, -D + 0.3, "RoomTint")
B("sign_rim_top", -3.28, 3.28, 3.85 + F, 3.9 + F, -D - 0.1, -D + 0.3, "RoomTint")
for sx in (-1, 1): B(f"sign_strut{sx}", sx * 2.6 - 0.06, sx * 2.6 + 0.06, 2.6 + F, 2.85 + F, -D - 0.05, -D + 0.1, "Metal")
B("core_base", -1.7, 1.7, 0, 0.95 + F, -D, -10.55, "Pillar", 0.03)
B("core_top", -1.75, 1.75, 0.95 + F, 1.0 + F, -D, -10.5, "Metal", 0.01)
B("core_lip", -1.75, 1.75, 0.3 + F, 0.36 + F, -10.56, -10.5, "RoomTint")
B("core_screen_house", -1.6, 1.6, 1.0 + F, 2.35 + F, -D, -11.56, "Dark", 0.02)
B("core_keys", -1.2, 1.2, 1.0 + F, 1.04 + F, -11.1, -10.7, "Black")
for k in range(10): B(f"core_key{k}", -1.1 + k * 0.22, -0.95 + k * 0.22, 1.04 + F, 1.06 + F, -11.0, -10.85, "Metal")
for sx in (-1, 1):
    B(f"core_side{sx}", sx * 1.75, sx * 2.15, 0, 1.6 + F, -D, -11.0, "Dark", 0.02)       # side screens on the console
    B(f"core_side_scr{sx}", sx * 1.77, sx * 2.13, 0.9 + F, 1.5 + F, -11.01, -11.0, "Screen")
    for k, y in enumerate((2.05, 2.25)):
        C(f"bpipe{sx}{k}", (sx * 1.8, y + F, -D + 0.08 + k * 0.1), (sx * (W - 0.2), y + F, -D + 0.08 + k * 0.1), 0.05, "Metal" if k else "Orange", 10)
    for k in range(3):   # cable runs on the floor from the console to the corner
        C(f"cable{sx}{k}", (sx * 1.7, F + 0.03, -D + 0.25 + k * 0.08), (sx * 5.0, F + 0.03, -D + 0.25 + k * 0.08), 0.025, "Black", 6)
# charging pods: one per seat, in the aisle half of its cubicle. An overhead gantry, so even a builder (2.6 m across) walks under it
POD_X = 5.4
for sx in (-1, 1):
    for k, z in enumerate(SEATS):
        i = k if sx < 0 else 5 + k; st = f"Seat{i}"; px = sx * POD_X
        C(f"pod_plate{i}", (px, F, z), (px, F + 0.03, z), 1.05, "Pillar", 32)
        C(f"pod_core{i}", (px, F, z), (px, F + 0.035, z), 0.5, "Dark", 24)
        ring(f"pod_coil_a{i}", px, z, 0.9, 0.98, F + 0.032, st)
        ring(f"pod_coil_b{i}", px, z, 0.56, 0.6, F + 0.037, st)
        for a in range(8):
            ang = a * math.pi / 4; cx, cz = px + 0.75 * math.cos(ang), z + 0.75 * math.sin(ang)
            B(f"pod_tick{i}{a}", cx - 0.035, cx + 0.035, F + 0.03, F + 0.036, cz - 0.035, cz + 0.035, "WallDark")
        for e, zz in enumerate((z - 1.66, z + 1.66)):
            inward = 1 if e == 0 else -1
            # side shells: the partition carried on through the pod, with a light strip facing the droid
            B(f"pod_shell{i}{e}", sx * (POD_X - 1.0), sx * (W - 2.2), F, F + 0.95, zz - 0.035, zz + 0.035, "Partition", 0.01)
            B(f"pod_shell_cap{i}{e}", sx * (POD_X - 1.0), sx * (W - 2.2), F + 0.95, F + 0.99, zz - 0.045, zz + 0.045, st)
            B(f"pod_strip{i}{e}", px - 0.5, px + 0.5, F + 0.5, F + 0.55, zz + inward * 0.035, zz + inward * 0.05, st)
        # one mast at the back of the pod (behind the droid from the camera), its arm holding the charging head overhead
        mx, mz = px + sx * 0.55, z - 1.5
        C(f"pod_mast{i}", (mx, F, mz), (mx, F + 2.3, mz), 0.07, "Pillar", 10)
        B(f"pod_mast_led{i}", mx - 0.02, mx + 0.02, F + 1.2, F + 2.1, mz + 0.06, mz + 0.075, st)
        C(f"pod_arm{i}", (mx, F + 2.28, mz), (px, F + 2.28, z), 0.05, "Metal", 8)
        C(f"pod_head{i}", (px, F + 2.32, z), (px, F + 2.12, z), 0.22, "Dark", 16)
        ring(f"pod_head_ring{i}", px, z, 0.11, 0.19, F + 2.115, st)
        C(f"pod_cable{i}", (mx, F + 2.0, mz), (sx * (W - 0.1), F + 1.9, mz), 0.025, "Black", 6)
    C(f"ext{sx}", (sx * (W - 0.15), F + 0.6, D - 2.4), (sx * (W - 0.15), F + 1.05, D - 2.4), 0.08, "Red", 10)

# ================= variants
def rack(tag, sx, x_out, z0):
    x1 = sx * x_out; x0 = x1 - sx * 0.68
    B(f"rack{tag}", x0, x1, 0, 2.0 + F, z0, z0 + 0.85, "Dark", 0.015)
    for r in range(7):
        y = 0.35 + F + r * 0.22
        B(f"rack_u{tag}{r}", min(x0, x1) + 0.05, max(x0, x1) - 0.05, y, y + 0.14, z0 + 0.85, z0 + 0.86, "WallDark")
        for l in range(3):
            lx = min(x0, x1) + 0.1 + l * 0.05
            B(f"led{tag}{r}{l}", lx, lx + 0.025, y + 0.05, y + 0.08, z0 + 0.86, z0 + 0.87, "RoomTint" if (r + l) % 3 else "White")
for sx in (-1, 1):
    # back corners: A racks, B shelving with boxes
    GROUP = "v_back_A"
    for j in range(2): rack(f"{sx}{j}", sx, W - 0.05 - j * 0.75, -D)
    GROUP = "v_back_B"
    x0, x1 = sx * (W - 0.05), sx * (W - 1.55)
    for p in (x0, x1): B(f"shelf_post{sx}{p}", p - 0.03, p + 0.03, 0, 2.0 + F, -D, -D + 0.6, "Metal")
    rnd = random.Random(7 + sx)
    for k, y in enumerate((0.35, 0.95, 1.55)):
        B(f"shelf{sx}{k}", x0, x1, y + F, y + F + 0.03, -D, -D + 0.6, "Metal")
        x = min(x0, x1) + 0.08
        while x < max(x0, x1) - 0.3:
            w = rnd.uniform(0.22, 0.4); h = rnd.uniform(0.18, 0.45)
            B(f"box{sx}{k}{x:.2f}", x, x + w, y + F + 0.03, y + F + 0.03 + h, -D + 0.05, -D + 0.5, rnd.choice(["Crate", "Blue", "Orange", "Crate"]), 0.01)
            x += w + 0.05
    # beside the console: A coolant tanks, B a generator, C planters
    GROUP = "v_side_A"
    for j, xx in enumerate((3.1, 4.1)):
        C(f"tank{sx}{j}", (sx * xx, F, -D + 0.5), (sx * xx, 1.5 + F, -D + 0.5), 0.3, "Metal", 16)
        C(f"tank_band{sx}{j}", (sx * xx, 1.1 + F, -D + 0.5), (sx * xx, 1.16 + F, -D + 0.5), 0.305, "RoomTint", 16)
        C(f"tank_pipe{sx}{j}", (sx * xx, 1.5 + F, -D + 0.5), (sx * xx, 2.05 + F, -D + 0.1), 0.04, "Metal", 8)
    GROUP = "v_side_B"
    B(f"gen{sx}", sx * 2.7, sx * 4.6, 0, 1.4 + F, -D, -D + 1.0, "Pillar", 0.03)
    C(f"gen_fan{sx}", (sx * 3.65, 0.75 + F, -D + 1.0), (sx * 3.65, 0.75 + F, -D + 1.03), 0.42, "Black", 20)
    ring(f"gen_fanring{sx}", 0, 0, 0, 0, 0, "Black") if False else None
    for k in range(5): B(f"gen_blade{sx}{k}", sx * 3.65 - 0.38, sx * 3.65 + 0.38, 0.73 + F + (k - 2) * 0.12, 0.76 + F + (k - 2) * 0.12, -D + 1.03, -D + 1.05, "Metal")
    B(f"gen_haz{sx}", sx * 2.7, sx * 4.6, 1.4 + F, 1.45 + F, -D, -D + 1.0, "Hazard")
    B(f"gen_led{sx}", sx * 4.2, sx * 4.45, 1.2 + F, 1.3 + F, -D + 1.0, -D + 1.01, "RoomTint")
    GROUP = "v_side_C"
    for j, xx in enumerate((3.0, 4.2)):
        C(f"pot{sx}{j}", (sx * xx, F, -D + 0.55), (sx * xx, F + 0.55, -D + 0.55), 0.32, "Pot", 12, r2=0.38)
        for l in range(5):
            a = l * 1.3; S(f"leaf{sx}{j}{l}", sx * xx + 0.18 * math.cos(a), F + 0.75 + 0.12 * (l % 3), -D + 0.55 + 0.18 * math.sin(a), 0.26, "Leaf", 1)
    # front corners: A crates, B lockers, C a maintenance arm on a stand
    GROUP = "v_front_A"
    cx = sx * (W - 0.5)
    B(f"crate_a{sx}", cx - 0.42, cx + 0.42, F, F + 0.6, D - 0.95, D - 0.1, "Crate", 0.02)
    B(f"crate_b{sx}", cx - 0.3, cx + 0.3, F + 0.6, F + 1.0, D - 0.8, D - 0.2, "Crate", 0.02)
    for yy in (F + 0.2, F + 0.45): B(f"crate_band{sx}{yy}", cx - 0.43, cx + 0.43, yy, yy + 0.03, D - 0.96, D - 0.09, "Black")
    GROUP = "v_front_B"
    for j in range(2):
        z0 = D - 0.1 - (j + 1) * 0.55
        B(f"locker{sx}{j}", sx * W, sx * (W - 0.55), F, F + 1.7, z0, z0 + 0.52, "Partition", 0.01)
        B(f"locker_vent{sx}{j}", sx * (W - 0.55), sx * (W - 0.56), F + 1.35, F + 1.55, z0 + 0.1, z0 + 0.42, "Dark")
        B(f"locker_h{sx}{j}", sx * (W - 0.56), sx * (W - 0.58), F + 0.9, F + 1.05, z0 + 0.4, z0 + 0.44, "RoomTint")
    GROUP = "v_front_C"
    bx = sx * (W - 0.6); bz = D - 0.9
    C(f"arm_base{sx}", (bx, F, bz), (bx, F + 0.12, bz), 0.4, "Dark", 16)
    C(f"arm_col{sx}", (bx, F + 0.12, bz), (bx, F + 1.3, bz), 0.09, "Orange", 10)
    C(f"arm_up{sx}", (bx, F + 1.3, bz), (bx - sx * 0.55, F + 1.65, bz - 0.2), 0.06, "Orange", 8)
    C(f"arm_fore{sx}", (bx - sx * 0.55, F + 1.65, bz - 0.2), (bx - sx * 0.85, F + 1.1, bz - 0.35), 0.045, "Orange", 8)
    S(f"arm_joint{sx}", bx - sx * 0.55, F + 1.65, bz - 0.2, 0.09, "Dark")
    C(f"arm_tool{sx}", (bx - sx * 0.85, F + 1.1, bz - 0.35), (bx - sx * 0.88, F + 0.95, bz - 0.38), 0.03, "RoomTint", 8)
# the aisle centrepiece: A a holo table, B a floor emblem
GROUP = "v_mid_A"
C("holo_base", (0, F, -8.4), (0, F + 0.85, -8.4), 0.55, "Pillar", 20, r2=0.42)
C("holo_top", (0, F + 0.85, -8.4), (0, F + 0.92, -8.4), 0.72, "Dark", 24)
ring("holo_ring", 0, -8.4, 0.6, 0.7, F + 0.925, "RoomTint")
GROUP = "Holo"
C("holo_beam", (0, F + 0.93, -8.4), (0, F + 1.9, -8.4), 0.6, "Holo", 24, r2=0.12)
bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.3); bmesh.ops.transform(bm, matrix=Matrix.Translation((0, 8.4, F + 1.55)), verts=bm.verts); link(bm, "holo_core", "Holo")
GROUP = "v_mid_B"
ring("emblem_o", 0, -8.0, 1.35, 1.45, F + 0.006, "RoomTint", 56)
ring("emblem_i", 0, -8.0, 0.85, 0.9, F + 0.006, "RoomTint", 48)
for a in range(8):
    ang = a * math.pi / 4; B(f"emblem_t{a}", 1.0 * math.cos(ang) - 0.05, 1.0 * math.cos(ang) + 0.05, F + 0.005, F + 0.008, -8.0 + 1.0 * math.sin(ang) - 0.05, -8.0 + 1.0 * math.sin(ang) + 0.05, "RoomTint")

# ================= finish: one mesh per group, export
dg = bpy.context.evaluated_depsgraph_get(); mats = list(M.values()); midx = {m.name: i for i, m in enumerate(mats)}
tris = {}
for g, objs in OBJ.items():
    bm_all = bmesh.new()
    for o in objs:
        me = o.evaluated_get(dg).to_mesh(); me.transform(o.matrix_world)
        for p in me.polygons: p.material_index = midx[o.data.materials[0].name]
        bm_all.from_mesh(me); o.evaluated_get(dg).to_mesh_clear()
    me = bpy.data.meshes.new(g); bm_all.to_mesh(me); bm_all.free()
    for m in mats: me.materials.append(m)
    for o in objs: bpy.data.objects.remove(o)
    ob = bpy.data.objects.new(g, me); bpy.context.scene.collection.objects.link(ob)
    if g == "Holo":   # its origin on the table's axis, so the page can spin it
        me.transform(Matrix.Translation((0, -8.4, 0))); ob.location = (0, 8.4, 0)
    tris[g] = sum(len(p.vertices) - 2 for p in me.polygons)
print("STATS", tris, "total", sum(tris.values()))
os.makedirs(OUT, exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "crew_room.blend"))
bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, "crew_room.glb"), export_format="GLB", export_yup=True)
print("SAVED")
