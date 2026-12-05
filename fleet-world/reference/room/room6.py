# Crew room kit v6: a designed, non-rectangular building (apse + two cubicle rows + link + glass office + entrance pavilion),
# plus a closed exterior LOD of the same footprint. Layout: layout6.py.
# Usage: bl.sh -b --python room6.py -- out_dir   (writes crew_room.glb, crew_room_ext.glb, layout.json)
# Materials the page recolours: RoomTint (room colour), Seat0..Seat9 (crew-slot colours; Seat0 = the front desk), Holo.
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
# the floor: matte commercial carpet tile in a dark neutral-warm charcoal (about sRGB #100f0e albedo, L* ~12-15 under the page lights), so the mid-value droids stand
# well above it; 1 m tiles, seams every 4 m, all very low contrast (mkfloor5.py makes the texture)
mat("Floor", (1, 1, 1), 0.0, 0.92, tex="floor5.png")
FLOOR_TINT = (0.0113, 0.0113, 0.0075)        # warm charcoal (the hue of #1c1c16), scaled so the floor renders at L* <= 12
_m = M["Floor"]; _t = [n for n in _m.node_tree.nodes if n.type == "TEX_IMAGE"][0]; _mix = _m.node_tree.nodes.new("ShaderNodeMix")
_mix.data_type = "RGBA"; _mix.blend_type = "MULTIPLY"; _mix.inputs["Factor"].default_value = 1.0; _mix.inputs[7].default_value = (*FLOOR_TINT, 1)
_m.node_tree.links.new(_t.outputs[0], _mix.inputs[6]); _m.node_tree.links.new(_mix.outputs[2], _m.node_tree.nodes["Principled BSDF"].inputs["Base Color"])

mat("FloorFlat", (0.0085, 0.0085, 0.0056), 0.0, 0.9)                         # the same value, untextured: cubicle floors, the commons pad
mat("OfficeCarpet", (0.0092, 0.0079, 0.0056), 0.0, 0.92)                   # the office: a touch warmer
mat("Kerb", (0.017, 0.0165, 0.016), 0.0, 0.85)                              # a rubber edge, a step above the carpet
mat("PodPlate", (0.017, 0.017, 0.018), 0.15, 0.75)
mat("FloorPanel", (0.0068, 0.0065, 0.0062), 0.0, 0.85)                      # floor access panels at the aisle crossings
mat("GrateBar", (0.012, 0.0115, 0.011), 0.0, 0.8)
mat("Rug", (0.008, 0.0063, 0.0053), 0.0, 0.95)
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
mat("Glass", (0.35, 0.55, 0.7), 0.2, 0.05, alpha=0.22)
mat("Guide", (0.017, 0.0165, 0.016), 0.0, 0.9)
for _n in ("Floor", "FloorFlat", "OfficeCarpet", "Kerb", "Rug", "Guide", "PodPlate"):   # carpet and rubber: almost no specular, or the 4% sheen
    M[_n].node_tree.nodes["Principled BSDF"].inputs["Specular IOR Level"].default_value = 0.03   # of the room lights alone sets the floor near L* 15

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

exec(open(os.path.join(HERE, "layout6.py")).read().split('if __name__ == "__main__":')[0])
os.makedirs(OUT, exist_ok=True)
dump(os.path.join(OUT, "layout.json"))
SEATS = seats()
# ================= Base: floor, walls (built from the building's inner wall line), the door
for k, (x0, x1, z0, z1) in enumerate(FLOOR_RECTS): B(f"floor{k}", x0, x1, 0, F, z0, z1, "Floor", uv=4.0)
T = EXT_T
def wall_height(n):   # back walls are tall, side walls middling, front walls low so the camera sees in
    return 2.7 if n[1] < -0.5 else 0.9 if n[1] > 0.5 else 1.9
def convex(v, n1, n2): return inside(v[0] - 0.05 * (n1[0] + n2[0]), v[1] - 0.05 * (n1[1] + n2[1]))
EDGES = edges()
for k, (a, b, n) in enumerate(EDGES):
    h = wall_height(n); pa, pb = EDGES[k - 1][2], EDGES[(k + 1) % len(EDGES)][2]
    ea = T if convex(a, pa, n) else 0.0; eb = T if convex(b, n, pb) else 0.0
    if n[0] == 0:   # a wall along x
        xs = sorted([(a[0], -1 if a[0] < b[0] else 1), (b[0], -1 if b[0] < a[0] else 1)])
        x0 = min(a[0], b[0]) - (ea if a[0] < b[0] else eb); x1 = max(a[0], b[0]) + (eb if a[0] < b[0] else ea)
        z0, z1 = sorted([a[1], a[1] + n[1] * T])
        segs = [(x0, x1)]
        if abs(a[1] - DOOR_Z) < 1e-6 and min(a[0], b[0]) < DOOR_X < max(a[0], b[0]): segs = [(x0, DOOR_X - DOOR_HW), (DOOR_X + DOOR_HW, x1)]
        for j, (s0, s1) in enumerate(segs):
            B(f"wall{k}_{j}", s0, s1, 0, h + F, z0, z1, "Wall", uv=1.2)
            B(f"trim{k}_{j}", s0, s1, h + F, h + F + 0.06, min(z0, z1) - 0.02, max(z0, z1) + 0.02, "RoomTint")
            zi = a[1] - n[1] * 0.03; B(f"base_strip{k}_{j}", max(s0, min(a[0], b[0])), min(s1, max(a[0], b[0])), F, F + 0.06, min(zi, a[1]), max(zi, a[1]), "RoomTint")
    else:           # a wall along z
        z0 = min(a[1], b[1]) - (ea if a[1] < b[1] else eb); z1 = max(a[1], b[1]) + (eb if a[1] < b[1] else ea)
        x0, x1 = sorted([a[0], a[0] + n[0] * T])
        B(f"wall{k}", x0, x1, 0, h + F, z0, z1, "Wall", uv=1.2)
        B(f"trim{k}", min(x0, x1) - 0.02, max(x0, x1) + 0.02, h + F, h + F + 0.06, z0, z1, "RoomTint")
        xi = a[0] - n[0] * 0.03; B(f"base_strip{k}", min(xi, a[0]), max(xi, a[0]), F, F + 0.06, min(a[1], b[1]), max(a[1], b[1]), "RoomTint")
        if h > 1.0: C(f"conduit{k}", (a[0] - n[0] * 0.08, 1.8 + F, a[1]), (b[0] - n[0] * 0.08, 1.8 + F, b[1]), 0.04, "Metal", 8)
# the door in the pavilion's front
DL, DR = DOOR_X - DOOR_HW, DOOR_X + DOOR_HW; DZ = DOOR_Z
for sx, xd in ((-1, DL), (1, DR)):
    B(f"door_post{sx}", xd - 0.15, xd + 0.15, 0, 1.25 + F, DZ - 0.05, DZ + 0.4, "Pillar", 0.01)
    B(f"door_strip{sx}", xd - 0.03, xd + 0.03, 0.25 + F, 1.1 + F, DZ - 0.07, DZ - 0.05, "RoomTint")
    ex = DOOR_X + sx * 2.4
    B(f"ext_cab{sx}", ex - 0.12, ex + 0.12, F + 0.5, F + 1.1, DZ - 0.06, DZ, "Dark", 0.01)
    C(f"ext{sx}", (ex, F + 0.56, DZ - 0.16), (ex, F + 1.0, DZ - 0.16), 0.08, "Red", 10)
    B(f"ext_sign{sx}", ex - 0.12, ex + 0.12, F + 1.1, F + 1.2, DZ - 0.03, DZ, "Red")
for k in range(9):
    x0 = DL + k * 0.36; B(f"door_haz{k}", x0, x0 + 0.18, F, F + 0.006, DZ - 0.6, DZ, "Hazard")
for k in range(2):
    z = DZ - 1.4 - k * 0.7
    for sx in (-1, 1):
        bm = bmesh.new(); pts = [(DOOR_X, z), (DOOR_X + sx * 0.9, z + 0.5), (DOOR_X + sx * 0.9, z + 0.75), (DOOR_X, z + 0.25)]
        vs = [bm.verts.new((p[0], -p[1], F + 0.007)) for p in pts]; f = bm.faces.new(vs); f.normal_update()
        if f.normal.z < 0: f.normal_flip()
        link(bm, f"chev{k}{sx}", "WallDark")
# ================= sparse guide dashes along the aisle centre lines
def dashes(name, a0, a1, fixed, along_x, skip):
    bm = bmesh.new(); a = a0
    while a + 0.5 <= a1:
        if all(abs(a + 0.25 - q) > 0.95 for q in skip):
            if along_x: pts = [(a, fixed - 0.04), (a + 0.5, fixed - 0.04), (a + 0.5, fixed + 0.04), (a, fixed + 0.04)]
            else: pts = [(fixed - 0.04, a), (fixed + 0.04, a), (fixed + 0.04, a + 0.5), (fixed - 0.04, a + 0.5)]
            f = bm.faces.new([bm.verts.new((x, -z, F + 0.006)) for x, z in pts]); f.normal_update()
            if f.normal.z < 0: f.normal_flip()
        a += 2.4
    link(bm, name, "Guide")
dashes("guide_a0", -W + 4.5, W - 1.3, AISLE_Z[0], True, AISLE_X)
dashes("guide_a1", OFFICE[1] + 0.8, W - 1.3, AISLE_Z[1], True, AISLE_X)
dashes("guide_loop", AISLE_Z[0] + 1.6, AISLE_Z[1] - 1.0, round((OFFICE[1] + COL_X) / 2, 3), False, AISLE_Z)   # the loop corridor by the office
dashes("guide_link", AISLE_Z[0] + 1.2, PAV[3] - 2.8, AISLE_X[0], False, AISLE_Z)
# the pavilion: a framed carpet inlay so the commons reads as a place
cx0, cx1, cz0_, cz1_ = PAV[0] + 1.0, PAV[1] - 1.0, PAV[2] + 0.4, PAV[3] - 1.0
for nm, a in (("n", (cx0, cx1, cz0_, cz0_ + 0.06)), ("s", (cx0, cx1, cz1_ - 0.06, cz1_)), ("w", (cx0, cx0 + 0.06, cz0_, cz1_)), ("e", (cx1 - 0.06, cx1, cz0_, cz1_))):
    B(f"commons_trim_{nm}", a[0], a[1], F, F + 0.008, a[2], a[3], "Guide")
# the console bay: an apron along the console
B("bay_apron", -W, COL_X, F, F + 0.004, CONSOLE_Z, CONSOLE_Z + 0.25, "Kerb")
for k in range(10): x0 = CONSOLE_X - 2.1 + k * 0.44; B(f"bay_haz{k}", x0, x0 + 0.22, F + 0.004, F + 0.007, CONSOLE_Z, CONSOLE_Z + 0.25, "Hazard")
# structural columns in the gaps between cubicles, two round ones framing the pavilion
for k, (x, z, hs) in enumerate(COLUMNS):
    if hs < 0.25:
        B(f"col{k}", x - hs, x + hs, 0, 2.3 + F, z - hs, z + hs, "Pillar", 0.01)
        B(f"col_cap{k}", x - hs - 0.04, x + hs + 0.04, 2.3 + F, 2.38 + F, z - hs - 0.04, z + hs + 0.04, "Metal")
        B(f"col_band{k}", x - hs - 0.005, x + hs + 0.005, 1.5 + F, 1.54 + F, z - hs - 0.005, z + hs + 0.005, "RoomTint")
    else:
        C(f"col{k}", (x, 0, z), (x, 2.9 + F, z), hs, "Pillar", 16)
        C(f"col_cap{k}", (x, 2.9 + F, z), (x, 3.0 + F, z), hs + 0.06, "Metal", 16)
        C(f"col_band{k}", (x, 1.5 + F, z), (x, 1.55 + F, z), hs + 0.01, "RoomTint", 16)

# ================= the charging pod: floor coil, a mast behind it, the arm holds the charging head over the droid
def pod(i, px, pz, mx, mz, st):
    C(f"pod_plate{i}", (px, F, pz), (px, F + 0.03, pz), 1.0, "PodPlate", 32)
    C(f"pod_core{i}", (px, F, pz), (px, F + 0.035, pz), 0.5, "PodPlate", 24)
    ring(f"pod_coil_a{i}", px, pz, 0.86, 0.94, F + 0.032, st)
    ring(f"pod_coil_b{i}", px, pz, 0.52, 0.56, F + 0.037, st)
    for a in range(8):
        ang = a * math.pi / 4; cx_, cz_ = px + 0.72 * math.cos(ang), pz + 0.72 * math.sin(ang)
        B(f"pod_tick{i}{a}", cx_ - 0.035, cx_ + 0.035, F + 0.03, F + 0.036, cz_ - 0.035, cz_ + 0.035, "WallDark")
    C(f"pod_mast{i}", (mx, F, mz), (mx, F + 2.35, mz), 0.07, "Pillar", 10)
    C(f"pod_mast_foot{i}", (mx, F, mz), (mx, F + 0.1, mz), 0.16, "Dark", 12)
    B(f"pod_mast_led{i}", mx - 0.02, mx + 0.02, F + 1.2, F + 2.1, mz + 0.06, mz + 0.075, st)
    C(f"pod_arm{i}", (mx, F + 2.3, mz), (px, F + 2.3, pz), 0.05, "Metal", 8)
    C(f"pod_head{i}", (px, F + 2.34, pz), (px, F + 2.14, pz), 0.22, "Dark", 16)
    ring(f"pod_head_ring{i}", px, pz, 0.11, 0.19, F + 2.135, st)

# ================= the cubicles: a small room each, open toward the door
for s in SEATS:
    if s["kind"] != "cube": continue
    i, cx, cz = s["i"], s["cx"], s["cz"]; st = f"Seat{i}"; t = WALL_T / 2
    B(f"bay{i}", cx - HCW + t, cx + HCW - t, F, F + 0.003, cz - HCD + t, cz + HCD, "FloorFlat")
    B(f"bay_edge{i}", cx - HCW + t, cx + 1.5, F, F + 0.007, cz + HCD - 0.05, cz + HCD, st)          # the threshold in its colour
    # walls: back (taller), left; the last column also closes its right side
    B(f"back{i}", cx - HCW, cx + HCW, F, F + 1.25, cz - HCD - t, cz - HCD + t, "Partition", 0.005)
    B(f"back_cap{i}", cx - HCW, cx + HCW, F + 1.25, F + 1.29, cz - HCD - t - 0.01, cz - HCD + t + 0.01, st)
    B(f"back_strip{i}", cx - HCW + 0.1, cx + HCW - 0.1, F + 0.56, F + 0.6, cz - HCD + t, cz - HCD + t + 0.012, st)
    B(f"back_felt{i}", cx - HCW + 0.1, cx + HCW - 0.1, F + 0.68, F + 1.18, cz - HCD + t, cz - HCD + t + 0.01, "Felt")
    for x in (cx - HCW, cx + HCW):
        B(f"side{i}_{x:.1f}", x - t, x + t, F, F + 1.05, cz - HCD, cz + HCD, "Partition", 0.005)
        B(f"side_cap{i}_{x:.1f}", x - t - 0.01, x + t + 0.01, F + 1.05, F + 1.09, cz - HCD, cz + HCD, "Metal")
        B(f"side_post{i}_{x:.1f}", x - 0.07, x + 0.07, F, F + 1.2, cz + HCD - 0.07, cz + HCD + 0.07, "Pillar", 0.01)
    # the kerb: a low margin strip around the outside, so passing droids keep clear of the walls
    k = KERB; kh = F + 0.06
    B(f"kerb_b{i}", cx - HCW - k, cx + HCW + k, F, kh, cz - HCD - t - k, cz - HCD - t, "Kerb")
    for sx in (-1, 1):
        x0 = cx + sx * (HCW + t); B(f"kerb_s{i}{sx}", x0, x0 + sx * k, F, kh, cz - HCD - t - k, cz + HCD + k, "Kerb")
        B(f"kerb_sl{i}{sx}", x0 + sx * (k - 0.04), x0 + sx * k, kh, kh + 0.005, cz - HCD - t - k, cz + HCD + k, "Hazard")
    B(f"kerb_f{i}", cx + 1.5, cx + HCW + k, F, kh, cz + HCD + t, cz + HCD + t + k, "Kerb")
    B(f"kerb_fl{i}", cx + 1.5, cx + HCW + k, kh, kh + 0.005, cz + HCD + t + k - 0.04, cz + HCD + t + k, "Hazard")
    # the stub wall in front of the pod alcove, its end post lit in the seat colour
    B(f"stub{i}", cx + 1.5, cx + HCW, F, F + 1.05, cz + HCD - t, cz + HCD + t, "Partition", 0.005)
    B(f"stub_cap{i}", cx + 1.5, cx + HCW, F + 1.05, F + 1.09, cz + HCD - t - 0.01, cz + HCD + t + 0.01, st)
    B(f"stub_post{i}", cx + 1.43, cx + 1.57, F, F + 1.2, cz + HCD - 0.07, cz + HCD + 0.07, "Pillar", 0.01)
    B(f"stub_led{i}", cx + 1.45, cx + 1.55, F + 1.2, F + 1.26, cz + HCD - 0.05, cz + HCD + 0.05, st)
    # a parts shelf in the back-left corner
    x0, x1, z0, z1 = cx - HCW + 0.08, cx - HCW + 1.0, cz - HCD + 0.08, cz - HCD + 0.55
    for p in (x0, x1): B(f"shelf_post{i}{p:.2f}", p - 0.025, p + 0.025, F, F + 1.4, z0, z1, "Metal")
    rnd = random.Random(31 + i)
    for k, y in enumerate((0.3, 0.75, 1.2)):
        B(f"shelf{i}{k}", x0, x1, F + y, F + y + 0.03, z0, z1, "Metal")
        x = x0 + 0.05
        while x < x1 - 0.2:
            w = rnd.uniform(0.15, 0.3); h = rnd.uniform(0.12, 0.32)
            B(f"pbox{i}{k}{x:.2f}", x, x + w, F + y + 0.03, F + y + 0.03 + h, z0 + 0.04, z1 - 0.04, rnd.choice(["Crate", "Blue", "Orange", "Crate"]), 0.01)
            x += w + 0.04
    # the pod alcove: a darker floor and the pod
    px, pz = s["pod"]; mx, mz = s["mast"]
    B(f"alcove{i}", cx - 0.05, cx + HCW - t, F + 0.003, F + 0.005, cz - HCD + t, cz + 0.2, "FloorFlat")
    pod(i, px, pz, mx, mz, st)
    C(f"pod_cable{i}", (mx, F + 1.9, mz), (mx, F + 1.25, cz - HCD + 0.06), 0.025, "Black", 6)


# ================= hall props: each built in its own frame (u along the wall, n out into the aisle, y up), from layout.props()
def prop(idx, p):
    kind, ox, oz, ux, uz, nx, nz, w, d = p
    def P(a, nn): return (ox + ux * a + nx * nn, oz + uz * a + nz * nn)
    def LB(nm, a0, a1, y0, y1, n0, n1, m, bev=0.0):
        x0, z0 = P(a0, n0); x1, z1 = P(a1, n1); B(f"p{idx}_{nm}", x0, x1, F + y0, F + y1, z0, z1, m, bev)
    def LC(nm, a, nn, y0, y1, r, m, seg=12, r2=None):
        x, z = P(a, nn); C(f"p{idx}_{nm}", (x, F + y0, z), (x, F + y1, z), r, m, seg, r2)
    def LS(nm, a, nn, y, r, m):
        x, z = P(a, nn); S(f"p{idx}_{nm}", x, F + y, z, r, m)
    hw = w / 2; rnd = random.Random(100 + idx)
    if kind == "lockers":
        for j in range(2):
            a0 = -hw + j * w / 2
            LB(f"l{j}", a0 + 0.02, a0 + w / 2 - 0.02, 0, 1.7, 0.05, d, "Partition", 0.01)
            LB(f"lv{j}", a0 + 0.12, a0 + w / 2 - 0.12, 1.35, 1.55, d, d + 0.01, "Dark")
            LB(f"lh{j}", a0 + w / 2 - 0.12, a0 + w / 2 - 0.08, 0.85, 1.05, d, d + 0.02, "RoomTint")
    elif kind == "vending":
        LB("body", -hw, hw, 0, 1.85, 0.03, d, "Pillar", 0.02)
        LB("glass", -hw + 0.08, hw - 0.28, 0.55, 1.7, d, d + 0.01, "Screen")
        for k in range(4): LB(f"row{k}", -hw + 0.1, hw - 0.3, 0.7 + k * 0.26, 0.74 + k * 0.26, d + 0.01, d + 0.015, "Orange" if k % 2 else "Blue")
        LB("pad", hw - 0.24, hw - 0.08, 1.1, 1.45, d, d + 0.015, "Dark")
        LB("slot", -hw + 0.12, hw - 0.3, 0.2, 0.38, d, d + 0.01, "Black")
        LB("top", -hw, hw, 1.78, 1.85, d - 0.02, d + 0.005, "RoomTint")
    elif kind == "cooler":
        LB("base", -hw + 0.05, hw - 0.05, 0, 0.95, 0.05, d - 0.05, "Partition", 0.02)
        LC("bottle", 0, d / 2, 0.95, 1.4, 0.15, "Blue", 14)
        LB("tap", -0.05, 0.05, 0.7, 0.78, d - 0.05, d, "Metal")
        LB("tray", -0.12, 0.12, 0.45, 0.48, d - 0.08, d + 0.02, "Dark")
    elif kind == "planter":
        LB("box", -hw, hw, 0, 0.45, 0.05, d, "Pot", 0.02)
        LB("rim", -hw, hw, 0.45, 0.48, 0.05, d, "RoomTint")
        for k in range(5): LS(f"leaf{k}", -hw + 0.2 + k * (w - 0.4) / 4, d / 2 + rnd.uniform(-0.05, 0.05), 0.62 + rnd.uniform(0, 0.15), 0.24, "Leaf")
    elif kind == "crates":
        LB("c0", -hw, -hw + 0.62, 0, 0.6, 0.02, d, "Crate", 0.02); LB("c1", -hw + 0.66, hw, 0, 0.5, 0.05, d - 0.03, "Crate", 0.02)
        LB("c2", -hw + 0.08, -hw + 0.55, 0.6, 0.95, 0.08, d - 0.06, "Orange", 0.02)
        for yy in (0.2, 0.42): LB(f"band{yy}", -hw, -hw + 0.62, yy, yy + 0.03, 0.01, d + 0.005, "Black")
    elif kind == "parts":
        LB("board", -hw, hw, 0.3, 1.6, 0.04, 0.1, "WallDark", 0.01)
        for a in (-hw + 0.05, hw - 0.05): LB(f"post{a:.1f}", a - 0.03, a + 0.03, 0, 1.6, 0.04, 0.12, "Metal")
        for k in range(3):   # spare droid arms on hooks, heads on a shelf
            a = -hw + 0.3 + k * 0.38; LC(f"arm{k}", a, 0.2, 0.75, 1.4, 0.05, "Metal", 8); LS(f"hand{k}", a, 0.2, 0.72, 0.07, "Dark")
        LB("shelf", -hw + 0.05, hw - 0.05, 0.35, 0.38, 0.1, d, "Metal")
        LS("head0", hw - 0.3, 0.26, 0.5, 0.13, "Pillar"); LS("head1", hw - 0.05 - 0.55, 0.26, 0.5, 0.12, "Dark")
        LB("eye", hw - 0.38, hw - 0.22, 0.5, 0.53, 0.38, 0.395, "RoomTint")
    elif kind == "kiosk":
        LB("base", -0.18, 0.18, 0, 0.08, 0.1, d - 0.05, "Dark", 0.01)
        LC("col", 0, d / 2, 0.08, 1.05, 0.06, "Pillar", 10)
        LB("head", -hw + 0.04, hw - 0.04, 1.05, 1.45, 0.12, d - 0.02, "Dark", 0.01)
        LB("scr", -hw + 0.08, hw - 0.08, 1.09, 1.41, d - 0.02, d - 0.01, "Screen")
    elif kind == "seat":
        LB("seat", -hw, hw, 0.4, 0.47, 0.05, d, "Partition", 0.01)
        LB("back", -hw, hw, 0.47, 0.85, 0.05, 0.12, "Partition", 0.01)
        for a in (-hw + 0.15, hw - 0.15): LB(f"leg{a:.1f}", a - 0.04, a + 0.04, 0, 0.4, 0.1, d - 0.05, "Metal")
        LB("strip", -hw, hw, 0.37, 0.4, d - 0.02, d, "RoomTint")
    elif kind == "charger":
        LB("body", -hw, hw, 0, 1.1, 0.03, d, "Pillar", 0.02)
        for k in range(3):
            a = -hw + 0.18 + k * 0.22; LB(f"bat{k}", a - 0.07, a + 0.07, 0.6, 0.95, d, d + 0.08, "Dark", 0.01)
            LB(f"batl{k}", a - 0.05, a + 0.05, 0.85, 0.9, d + 0.08, d + 0.085, "RoomTint")
        LB("haz", -hw, hw, 1.1, 1.14, 0.03, d, "Hazard")
    elif kind == "extinguisher":
        LB("cab", -hw, hw, 0.2, 1.05, 0.02, d - 0.04, "Dark", 0.01)
        LC("can", 0, d / 2, 0.3, 0.9, 0.11, "Red", 12)
        LB("sign", -hw, hw, 1.05, 1.2, 0.02, 0.06, "Red")
    elif kind == "infopanel":
        LB("post", -0.04, 0.04, 0, 1.2, 0.08, 0.16, "Metal")
        LB("panel", -hw, hw, 1.0, 1.55, 0.06, 0.18, "Dark", 0.01)
        LB("scr", -hw + 0.05, hw - 0.05, 1.04, 1.51, 0.18, 0.19, "Screen")
        LB("tab", -hw, hw, 1.55, 1.58, 0.06, 0.18, "RoomTint")
    elif kind == "lounge":
        LB("sofa", -hw + 0.1, hw - 0.9, 0, 0.45, 0.05, d - 0.05, "Partition", 0.03)
        LB("sofab", -hw + 0.1, hw - 0.9, 0.45, 0.85, 0.05, 0.2, "Partition", 0.03)
        LB("sofas", -hw + 0.1, hw - 0.9, 0.42, 0.45, d - 0.08, d - 0.05, "RoomTint")
        LC("table", hw - 0.45, d / 2, 0, 0.5, 0.3, "Metal", 16)
        LC("plant", hw - 0.45, d / 2, 0.5, 0.75, 0.15, "Pot", 10); LS("pleaf", hw - 0.45, d / 2, 0.95, 0.25, "Leaf")
    elif kind == "storage":
        for a in (-hw + 0.05, 0, hw - 0.05): LB(f"up{a:.1f}", a - 0.03, a + 0.03, 0, 1.9, 0.05, d, "Metal")
        for k, y in enumerate((0.3, 0.9, 1.5)):
            LB(f"sh{k}", -hw + 0.05, hw - 0.05, y, y + 0.03, 0.05, d, "Metal")
            a = -hw + 0.12
            while a < hw - 0.35:
                bw = rnd.uniform(0.25, 0.45); bh = rnd.uniform(0.2, 0.45)
                LB(f"bx{k}_{a:.2f}", a, a + bw, y + 0.03, y + 0.03 + bh, 0.1, d - 0.05, rnd.choice(["Crate", "Blue", "Orange", "Crate"]), 0.01); a += bw + 0.06
    elif kind == "maintenance":
        LB("plate", -hw, hw, 0, 0.02, 0.0, d, "Hazard")
        LB("plate2", -hw + 0.08, hw - 0.08, 0.02, 0.025, 0.08, d - 0.08, "Dark")
        LC("base", -0.4, d / 2, 0.02, 0.14, 0.3, "Dark", 16); LC("col", -0.4, d / 2, 0.14, 1.2, 0.08, "Orange", 10)
        x0, z0 = P(-0.4, d / 2); x1, z1 = P(0.3, d / 2 + 0.1); x2, z2 = P(0.7, d / 2 + 0.15)
        C(f"p{idx}_up", (x0, F + 1.2, z0), (x1, F + 1.55, z1), 0.06, "Orange", 8); S(f"p{idx}_j", x1, F + 1.55, z1, 0.09, "Dark")
        C(f"p{idx}_fore", (x1, F + 1.55, z1), (x2, F + 1.05, z2), 0.045, "Orange", 8)
        LB("tool", 0.65, 0.75, 0.95, 1.05, d / 2 + 0.1, d / 2 + 0.2, "RoomTint")
        LB("cart", hw - 0.7, hw - 0.1, 0, 0.75, 0.1, d - 0.05, "Red", 0.02); LB("cartt", hw - 0.7, hw - 0.1, 0.75, 0.78, 0.1, d - 0.05, "Metal")
    elif kind == "vendrow":
        for j, a0 in enumerate((-hw + 0.05, -hw + 1.0)):
            LB(f"vb{j}", a0, a0 + 0.9, 0, 1.85, 0.05, d - 0.1, "Pillar", 0.02)
            LB(f"vg{j}", a0 + 0.08, a0 + 0.62, 0.55, 1.7, d - 0.1, d - 0.09, "Screen" if j == 0 else "White")
            LB(f"vt{j}", a0, a0 + 0.9, 1.78, 1.85, d - 0.12, d - 0.09, "RoomTint")
        LC("bin", hw - 0.35, d / 2, 0, 0.7, 0.22, "Dark", 12); LC("binr", hw - 0.35, d / 2, 0.7, 0.73, 0.23, "RoomTint", 12)

for idx, p in enumerate(props()): prop(idx, p)

# ================= the fleet manager's office: the front-left. Its back partition on A0 carries the door and (inside) the triage board;
# glass on the side against the first front cubicle; the building's low front wall with a glass band on top; the desk looks out the front
s0 = SEATS[0]; ox0, ox1, oz0, oz1 = OFFICE; dx, dw = OFFICE_DOOR; t = WALL_T / 2
B("off_floor", ox0, ox1, F, F + 0.003, oz0, oz1, "OfficeCarpet")
B("off_edge", dx - dw / 2, dx + dw / 2, F, F + 0.007, oz0 - 0.05, oz0 + 0.05, "Seat0")
def glass(nm, x0, x1, z0, z1, y0=0.12):
    B(f"{nm}_g", x0, x1, F + y0, F + 1.25, z0, z1, "Glass")
    if y0 < 0.5: B(f"{nm}_sill", x0 - 0.01, x1 + 0.01, F, F + 0.12, z0 - 0.01, z1 + 0.01, "Partition", 0.005)
    B(f"{nm}_rail", x0 - 0.015, x1 + 0.015, F + 1.25, F + 1.3, z0 - 0.015, z1 + 0.015, "Seat0")
glass("off_side", ox1 - t, ox1 + t, oz0 + t, oz1)
glass("off_front", ox0, ox1, oz1 + 0.02, oz1 + 0.12, y0=0.96)            # a glass band on the low front wall
# the back partition on A0: solid, with the door near its right end
for j, (a0, a1) in enumerate(((ox0, dx - dw / 2), (dx + dw / 2, ox1 + t))):
    B(f"off_back{j}", a0, a1, F, F + 1.9, oz0 - t, oz0 + t, "Partition", 0.005)
    B(f"off_back_cap{j}", a0, a1 + 0.01, F + 1.9, F + 1.95, oz0 - t - 0.01, oz0 + t + 0.01, "Seat0")
B("off_back_felt", ox0 + 0.3, dx - dw / 2 - 0.3, F + 0.45, F + 1.55, oz0 - t - 0.01, oz0 - t, "Felt")
B("off_lintel", dx - dw / 2 - 0.06, dx + dw / 2 + 0.06, F + 1.9, F + 2.0, oz0 - 0.07, oz0 + 0.07, "Pillar", 0.01)
for x in (dx - dw / 2, dx + dw / 2): B(f"off_jamb{x:.1f}", x - 0.06, x + 0.06, F, F + 1.95, oz0 - 0.07, oz0 + 0.07, "Pillar", 0.01)
B("off_plaque", dx + dw / 2 + 0.15, min(dx + dw / 2 + 1.05, ox1 - 0.12), F + 0.85, F + 1.15, oz0 - t - 0.02, oz0 - t, "Seat0")
for x, z in ((ox1, oz1), (ox1, oz0), (ox1, (oz0 + oz1) / 2)):
    B(f"off_post{x:.1f}_{z:.1f}", x - 0.06, x + 0.06, F, F + 1.38, z - 0.06, z + 0.06, "Pillar", 0.01)

# the desk: its front edge faces the triage (-z), monitors on the far side looking back at it
B("desk_body", DESK_X - DESK_HW, DESK_X + DESK_HW, F, F + 0.86, DESK_Z + 0.02, DESK_Z + 0.8, "Partition", 0.01)
B("desk_top", DESK_X - DESK_HW - 0.04, DESK_X + DESK_HW + 0.04, F + 0.86, F + 0.9, DESK_Z - 0.02, DESK_Z + 0.84, "Metal", 0.005)
B("desk_edge", DESK_X - DESK_HW, DESK_X + DESK_HW, F + 0.84, F + 0.88, DESK_Z - 0.04, DESK_Z - 0.02, "Seat0")
B("desk_modesty", DESK_X - DESK_HW + 0.05, DESK_X + DESK_HW - 0.05, F + 0.15, F + 0.8, DESK_Z + 0.8, DESK_Z + 0.82, "Dark")
for sx in (-1, 1):
    mx = DESK_X + sx * 0.5
    B(f"desk_mon{sx}", mx - 0.42, mx + 0.42, F + 0.95, F + 1.45, DESK_Z + 0.64, DESK_Z + 0.7, "Dark", 0.01)
    B(f"desk_mon_scr{sx}", mx - 0.38, mx + 0.38, F + 0.99, F + 1.41, DESK_Z + 0.63, DESK_Z + 0.64, "Screen")
    B(f"desk_mon_leg{sx}", mx - 0.04, mx + 0.04, F + 0.9, F + 0.95, DESK_Z + 0.62, DESK_Z + 0.72, "Metal")
B("desk_lamp_b", DESK_X + 0.85, DESK_X + 1.0, F + 0.9, F + 0.93, DESK_Z + 0.45, DESK_Z + 0.6, "Metal")
C("desk_lamp", (DESK_X + 0.92, F + 0.93, DESK_Z + 0.52), (DESK_X + 0.92, F + 1.3, DESK_Z + 0.52), 0.015, "Metal", 6)
B("desk_lamp_h", DESK_X + 0.8, DESK_X + 1.02, F + 1.27, F + 1.33, DESK_Z + 0.4, DESK_Z + 0.55, "Seat0")
B("desk_tray", DESK_X - 1.0, DESK_X - 0.7, F + 0.9, F + 0.98, DESK_Z + 0.1, DESK_Z + 0.35, "Crate")
# two visitor chairs on the door side, facing the desk
for k, cx in enumerate((DESK_X - 0.6, DESK_X + 0.6)):
    B(f"vchair_s{k}", cx - 0.3, cx + 0.3, F + 0.42, F + 0.48, DESK_Z + 1.25, DESK_Z + 1.75, "Partition", 0.01)
    B(f"vchair_b{k}", cx - 0.3, cx + 0.3, F + 0.48, F + 0.95, DESK_Z + 1.68, DESK_Z + 1.75, "Partition", 0.01)
    C(f"vchair_l{k}", (cx, F, DESK_Z + 1.5), (cx, F + 0.42, DESK_Z + 1.5), 0.04, "Metal", 8)
    C(f"vchair_f{k}", (cx, F, DESK_Z + 1.5), (cx, F + 0.03, DESK_Z + 1.5), 0.24, "Dark", 12)
# the triage board on the back partition behind the desk: columns of cards, readable through the front glass
bx0, bx1 = BOARD; cw_ = (bx1 - bx0) / 4; bz = oz0 + t
B("tboard", bx0, bx1, F + 0.6, F + 1.85, bz, bz + 0.1, "Dark", 0.01)
B("tboard_rim", bx0, bx1, F + 1.8, F + 1.85, bz + 0.1, bz + 0.12, "RoomTint")
for col in range(4):
    B(f"tboard_head{col}", bx0 + 0.08 + col * cw_, bx0 + cw_ - 0.08 + col * cw_, F + 1.66, F + 1.73, bz + 0.1, bz + 0.115, "Seat0")
rnd = random.Random(77)
for col in range(4):
    for row in range(rnd.randint(2, 4)):
        y = F + 1.58 - row * 0.23; x = bx0 + 0.11 + col * cw_
        B(f"tcard{col}{row}", x, x + cw_ - 0.22, y - 0.16, y, bz + 0.1, bz + 0.115, rnd.choice(["Screen", "White", "Orange", "Screen"]))
# a low cabinet along the side wall, a plant by the door, a rug under the desk
cz0, cz1 = CAB
B("cab", ox0, ox0 + 0.55, F, F + 0.7, cz0, cz1, "Partition", 0.01)
B("cab_top", ox0, ox0 + 0.57, F + 0.7, F + 0.73, cz0 - 0.02, cz1 + 0.02, "Metal")
for k in range(3): B(f"cab_h{k}", ox0 + 0.55, ox0 + 0.57, F + 0.5, F + 0.53, cz0 + 0.5 + k * 1.1, cz0 + 0.75 + k * 1.1, "Seat0")
B("cab_box0", ox0 + 0.1, ox0 + 0.45, F + 0.73, F + 0.95, cz0 + 0.2, cz0 + 0.7, "Blue", 0.01)
B("cab_box1", ox0 + 0.12, ox0 + 0.42, F + 0.73, F + 0.88, cz0 + 2.4, cz0 + 2.9, "Crate", 0.01)
B("off_wallscr", ox0, ox0 + 0.06, F + 1.05, F + 1.7, cz0 + 0.9, cz0 + 2.5, "Dark", 0.01)
B("off_wallscr_s", ox0 + 0.06, ox0 + 0.07, F + 1.09, F + 1.66, cz0 + 0.95, cz0 + 2.45, "Screen")
C("off_pot", (POT[0], F, POT[1]), (POT[0], F + 0.5, POT[1]), 0.28, "Pot", 12, r2=0.32)
for l in range(5): a_ = l * 1.3; S(f"off_leaf{l}", POT[0] + 0.15 * math.cos(a_), F + 0.72 + 0.1 * (l % 3), POT[1] + 0.15 * math.sin(a_), 0.22, "Leaf", 1)
B("rug", max(ox0 + 0.1, DESK_X - 1.8), DESK_X + 1.8, F + 0.003, F + 0.006, DESK_Z - 0.9, DESK_Z + 2.1, "Rug")
px, pz = s0["pod"]; mx, mz = s0["mast"]
pod(0, px, pz, mx, mz, "Seat0")
C("pod_cable0", (mx, F + 1.9, mz), (mx, F + 0.9, oz1 - 0.04), 0.025, "Black", 6)

# ================= back wall: the sign, the console, pipes, cable runs (built at x = 0, then moved into the back-left corner)
_pre = set(bpy.data.objects.keys())
B("sign_box", -3.2, 3.2, 2.85 + F, 3.85 + F, -D - 0.1, -D + 0.25, "Dark", 0.02)
B("sign_rim", -3.28, 3.28, 2.8 + F, 2.85 + F, -D - 0.1, -D + 0.3, "RoomTint")
B("sign_rim_top", -3.28, 3.28, 3.85 + F, 3.9 + F, -D - 0.1, -D + 0.3, "RoomTint")
for sx in (-1, 1): B(f"sign_strut{sx}", sx * 2.6 - 0.06, sx * 2.6 + 0.06, 2.6 + F, 2.85 + F, -D - 0.05, -D + 0.1, "Metal")
B("core_base", -1.7, 1.7, 0, 0.95 + F, -D, -D + 1.45, "Pillar", 0.03)
B("core_top", -1.75, 1.75, 0.95 + F, 1.0 + F, -D, -D + 1.5, "Metal", 0.01)
B("core_lip", -1.75, 1.75, 0.3 + F, 0.36 + F, -D + 1.44, -D + 1.5, "RoomTint")
B("core_screen_house", -1.6, 1.6, 1.0 + F, 2.35 + F, -D, -D + 0.44, "Dark", 0.02)
B("core_keys", -1.2, 1.2, 1.0 + F, 1.04 + F, -D + 0.9, -D + 1.3, "Black")
for k in range(10): B(f"core_key{k}", -1.1 + k * 0.22, -0.95 + k * 0.22, 1.04 + F, 1.06 + F, -D + 1.0, -D + 1.15, "Metal")
for sx in (-1, 1):
    B(f"core_side{sx}", sx * 1.75, sx * 2.15, 0, 1.6 + F, -D, -D + 1.0, "Dark", 0.02)
    B(f"core_side_scr{sx}", sx * 1.77, sx * 2.13, 0.9 + F, 1.5 + F, -D + 1.0, -D + 1.01, "Screen")
    for k, y in enumerate((2.05, 2.25)):   # pipes along the back wall: to the corner on the left, over the cubicles to the far wall on the right
        C(f"bpipe{sx}{k}", (sx * 1.8, y + F, -D + 0.08 + k * 0.1), ((-W + 0.2 if sx < 0 else COL_X - 0.2) - CONSOLE_X, y + F, -D + 0.08 + k * 0.1), 0.05, "Metal" if k else "Orange", 10)
    for k in range(3):
        C(f"cable{sx}{k}", (sx * 1.7, F + 0.03, -D + 0.25 + k * 0.08), (sx * 2.6, F + 0.03, -D + 0.25 + k * 0.08), 0.025, "Black", 6)
def rack(tag, sx, x_out, z0):
    x1 = sx * x_out; x0 = x1 - sx * 0.68
    B(f"rack{tag}", x0, x1, 0, 2.0 + F, z0, z0 + 0.85, "Dark", 0.015)
    for r in range(7):
        y = 0.35 + F + r * 0.22
        B(f"rack_u{tag}{r}", min(x0, x1) + 0.05, max(x0, x1) - 0.05, y, y + 0.14, z0 + 0.85, z0 + 0.86, "WallDark")
        for l in range(3):
            lx = min(x0, x1) + 0.1 + l * 0.05
            B(f"led{tag}{r}{l}", lx, lx + 0.025, y + 0.05, y + 0.08, z0 + 0.86, z0 + 0.87, "RoomTint" if (r + l) % 3 else "White")
def _shift(pre):
    for nm in set(bpy.data.objects.keys()) - pre:
        for v in bpy.data.objects[nm].data.vertices: v.co.x += CONSOLE_X
_shift(_pre)
# ================= variants
# the forecourt's side wall (left end of A0): A coolant tanks, B a generator, C planters. Built against a back wall at x = 0, then turned
# to stand against the left wall (its front facing +x), centred on A0
def _turn(pre, xc=3.65):
    for nm in set(bpy.data.objects.keys()) - pre:
        for v in bpy.data.objects[nm].data.vertices:
            lx, lz = v.co.x, -v.co.y
            nx_, nz_ = -W + (lz + D), SIDE_Z - (lx - xc)
            v.co.x, v.co.y = nx_, -nz_
sx = 1; _pre = set(bpy.data.objects.keys())
GROUP = "v_side_A"
for j, xx in enumerate((3.1, 4.1)):
    C(f"tank{sx}{j}", (sx * xx, F, -D + 0.5), (sx * xx, 1.5 + F, -D + 0.5), 0.3, "Metal", 16)
    C(f"tank_band{sx}{j}", (sx * xx, 1.1 + F, -D + 0.5), (sx * xx, 1.16 + F, -D + 0.5), 0.305, "RoomTint", 16)
    C(f"tank_pipe{sx}{j}", (sx * xx, 1.5 + F, -D + 0.5), (sx * xx, 1.8 + F, -D + 0.08), 0.04, "Metal", 8)
GROUP = "v_side_B"
B(f"gen{sx}", sx * 2.7, sx * 4.6, 0, 1.4 + F, -D, -D + 1.0, "Pillar", 0.03)
C(f"gen_fan{sx}", (sx * 3.65, 0.75 + F, -D + 1.0), (sx * 3.65, 0.75 + F, -D + 1.03), 0.42, "Black", 20)
for k in range(5): B(f"gen_blade{sx}{k}", sx * 3.65 - 0.38, sx * 3.65 + 0.38, 0.73 + F + (k - 2) * 0.12, 0.76 + F + (k - 2) * 0.12, -D + 1.03, -D + 1.05, "Metal")
B(f"gen_haz{sx}", sx * 2.7, sx * 4.6, 1.4 + F, 1.45 + F, -D, -D + 1.0, "Hazard")
B(f"gen_led{sx}", sx * 4.2, sx * 4.45, 1.2 + F, 1.3 + F, -D + 1.0, -D + 1.01, "RoomTint")
GROUP = "v_side_C"
for j, xx in enumerate((3.0, 4.2)):
    C(f"pot{sx}{j}", (sx * xx, F, -D + 0.55), (sx * xx, F + 0.55, -D + 0.55), 0.32, "Pot", 12, r2=0.38)
    for l in range(5):
        a = l * 1.3; S(f"leaf{sx}{j}{l}", sx * xx + 0.18 * math.cos(a), F + 0.75 + 0.12 * (l % 3), -D + 0.55 + 0.18 * math.sin(a), 0.26, "Leaf", 1)
_turn(_pre)
# the apse's left corner, left of the console: A racks, B shelving with boxes
sx = -1
GROUP = "v_back_A"
for j in range(2): rack(f"{sx}{j}", sx, W - 0.05 - j * 0.72, -D)
GROUP = "v_back_B"
x0, x1 = sx * (W - 0.05), sx * (W - 1.38)
for p in (x0, x1): B(f"shelf_post{sx}{p}", p - 0.03, p + 0.03, 0, 2.0 + F, -D, -D + 0.6, "Metal")
rnd = random.Random(7 + sx)
for k, y in enumerate((0.35, 0.95, 1.55)):
    B(f"shelf{sx}{k}", x0, x1, y + F, y + F + 0.03, -D, -D + 0.6, "Metal")
    x = min(x0, x1) + 0.08
    while x < max(x0, x1) - 0.3:
        w = rnd.uniform(0.22, 0.4); h = rnd.uniform(0.18, 0.45)
        B(f"box{sx}{k}{x:.2f}", x, x + w, y + F + 0.03, y + F + 0.03 + h, -D + 0.05, -D + 0.5, rnd.choice(["Crate", "Blue", "Orange", "Crate"]), 0.01)
        x += w + 0.05
# front corners (the right end of A1, the pavilion's right front corner): A crates, B lockers, C a maintenance arm
for tag, (XW, ZW) in (("a", (W, FRONT_Z)), ("p", (PAV[1], PAV[3]))):
    GROUP = "v_front_A"
    cx = XW - 0.5
    B(f"crate_a{tag}", cx - 0.42, cx + 0.42, F, F + 0.6, ZW - 0.95, ZW - 0.1, "Crate", 0.02)
    B(f"crate_b{tag}", cx - 0.3, cx + 0.3, F + 0.6, F + 1.0, ZW - 0.8, ZW - 0.2, "Crate", 0.02)
    for yy in (F + 0.2, F + 0.45): B(f"crate_band{tag}{yy}", cx - 0.43, cx + 0.43, yy, yy + 0.03, ZW - 0.96, ZW - 0.09, "Black")
    GROUP = "v_front_B"
    for j in range(2):
        z0 = ZW - 0.1 - (j + 1) * 0.55
        B(f"locker{tag}{j}", XW, XW - 0.55, F, F + 1.7, z0, z0 + 0.52, "Partition", 0.01)
        B(f"locker_vent{tag}{j}", XW - 0.55, XW - 0.56, F + 1.35, F + 1.55, z0 + 0.1, z0 + 0.42, "Dark")
        B(f"locker_h{tag}{j}", XW - 0.56, XW - 0.58, F + 0.9, F + 1.05, z0 + 0.4, z0 + 0.44, "RoomTint")
    GROUP = "v_front_C"
    bx = XW - 0.6; bz = ZW - 0.9
    C(f"arm_base{tag}", (bx, F, bz), (bx, F + 0.12, bz), 0.4, "Dark", 16)
    C(f"arm_col{tag}", (bx, F + 0.12, bz), (bx, F + 1.3, bz), 0.09, "Orange", 10)
    C(f"arm_up{tag}", (bx, F + 1.3, bz), (bx - 0.55, F + 1.65, bz - 0.2), 0.06, "Orange", 8)
    C(f"arm_fore{tag}", (bx - 0.55, F + 1.65, bz - 0.2), (bx - 0.85, F + 1.1, bz - 0.35), 0.045, "Orange", 8)
    S(f"arm_joint{tag}", bx - 0.55, F + 1.65, bz - 0.2, 0.09, "Dark")
    C(f"arm_tool{tag}", (bx - 0.85, F + 1.1, bz - 0.35), (bx - 0.88, F + 0.95, bz - 0.38), 0.03, "RoomTint", 8)
# the commons centrepiece on a raised dais (always there): A a holo table, B a floor emblem on the dais
GROUP = "Base"
DH = 0.12
C("dais", (HOLO[0], F, HOLO[1]), (HOLO[0], F + DH, HOLO[1]), DAIS_R, "Kerb", 32)
ring("dais_edge", HOLO[0], HOLO[1], DAIS_R - 0.06, DAIS_R - 0.02, F + DH + 0.002, "RoomTint", 32)
GROUP = "v_mid_A"
C("holo_base", (HOLO[0], F + DH, HOLO[1]), (HOLO[0], F + DH + 0.85, HOLO[1]), 0.55, "Pillar", 20, r2=0.42)
C("holo_top", (HOLO[0], F + DH + 0.85, HOLO[1]), (HOLO[0], F + DH + 0.92, HOLO[1]), 0.72, "Dark", 24)
ring("holo_ring", HOLO[0], HOLO[1], 0.6, 0.7, F + DH + 0.925, "RoomTint")
GROUP = "Holo"
C("holo_beam", (HOLO[0], F + DH + 0.93, HOLO[1]), (HOLO[0], F + DH + 1.9, HOLO[1]), 0.6, "Holo", 24, r2=0.12)
bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.3); bmesh.ops.transform(bm, matrix=Matrix.Translation((HOLO[0], -HOLO[1], F + DH + 1.55)), verts=bm.verts); link(bm, "holo_core", "Holo")
GROUP = "v_mid_B"
ring("emblem_o", HOLO[0], HOLO[1], 0.78, 0.84, F + DH + 0.004, "RoomTint", 40)
ring("emblem_i", HOLO[0], HOLO[1], 0.4, 0.44, F + DH + 0.004, "RoomTint", 32)
for a in range(8):
    ang = a * math.pi / 4; B(f"emblem_t{a}", HOLO[0] + 0.6 * math.cos(ang) - 0.04, HOLO[0] + 0.6 * math.cos(ang) + 0.04, F + DH, F + DH + 0.006, HOLO[1] + 0.6 * math.sin(ang) - 0.04, HOLO[1] + 0.6 * math.sin(ang) + 0.04, "RoomTint")

# ================= finish: one mesh per group, export
def finish(fname, origin_fix=True):
    dg = bpy.context.evaluated_depsgraph_get(); mats = list(M.values()); midx = {m.name: i for i, m in enumerate(mats)}
    tris = {}
    for g, objs in OBJ.items():
        bm_all = bmesh.new()
        for o in objs:
            me = o.evaluated_get(dg).to_mesh(); me.transform(o.matrix_world)
            for p in me.polygons: p.material_index = midx[o.data.materials[0].name]
            bm_all.from_mesh(me); o.evaluated_get(dg).to_mesh_clear()
        me = bpy.data.meshes.new(g); bm_all.to_mesh(me); bm_all.free()
        used = sorted({p.material_index for p in me.polygons}); remap = {u: k for k, u in enumerate(used)}
        for p in me.polygons: p.material_index = remap[p.material_index]
        for u in used: me.materials.append(mats[u])
        for o in objs: bpy.data.objects.remove(o)
        ob = bpy.data.objects.new(g, me); bpy.context.scene.collection.objects.link(ob)
        if g == "Holo" and origin_fix:
            me.transform(Matrix.Translation((-HOLO[0], HOLO[1], 0))); ob.location = (HOLO[0], -HOLO[1], 0)
        tris[g] = sum(len(p.vertices) - 2 for p in me.polygons)
    print("STATS", fname, tris, "total", sum(tris.values()))
    if "Upper" in OBJ and "Roof" in OBJ:   # the exterior's upper storeys ride on the roof node: lifting Roof lifts them too
        bpy.data.objects["Upper"].parent = bpy.data.objects["Roof"]
    bpy.ops.object.select_all(action="DESELECT")
    for ob in bpy.context.scene.objects: ob.select_set(ob.name in OBJ)
    bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, fname), export_format="GLB", export_yup=True, use_selection=True)
    for ob in list(bpy.context.scene.objects):
        if ob.name in OBJ: bpy.data.objects.remove(ob)
finish("crew_room.glb")
exec(open(os.path.join(HERE, "exterior6.py")).read())
print("SAVED")
