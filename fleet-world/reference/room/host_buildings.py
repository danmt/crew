# Host buildings: three standalone buildings for the builder world, each a complete small crew-room-style building
# (four walls, trims, one door on the +z front wall, roofless top-down cutaway), origin at the interior centre on the floor.
#   planner_hq      (20 x 14 m): window band, FLAG-1 sign, FLEET STATUS panels (FleetPanel0..3), helm, telegraphs, bell,
#                                war table (Holo + Sweep groups), liaison consoles, chart bench + pod; navy-charcoal command carpet.
#   sentinel_watch  (14 x 10 m): instrument wall (Instrument0..7), hover dock with SentinelTint rim, sensor cabinets, sensor plot,
#                                log printer, listening masts; dark matte tile. The sentinel: a head-first squid hunter ~2.6 m long,
#                                tentacles trailing behind, hovering at 1.4..1.7 m.
#   mechanic_shop   (14 x 10 m): bench, work-order pigeonholes, tool wall, engine gantry over a chassis stand, layout table,
#                                parts racks, crates, pod; dark sealed concrete.
# Usage: bl.sh -b --python host_buildings.py -- out_dir planner_hq|sentinel_watch|mechanic_shop
#        writes out_dir/<name>.glb, <name>.blend, <name>_layout.json
# Three.js coords: x across, z toward the door (+z), y up; floor top y = F. rotY 0 faces +z (the door), pi faces the back wall.
# Materials the page recolours: RoomTint, Seat0, Holo, FleetPanel0..3, MechanicTint, SentinelTint, Instrument0..7.
import bpy, bmesh, math, os, sys, random, json
from mathutils import Vector, Matrix
ARGS = sys.argv[sys.argv.index("--") + 1:]; OUT, BLD = ARGS[0], ARGS[1]; EXT = len(ARGS) > 2 and ARGS[2] == "ext"
HERE = os.path.dirname(os.path.abspath(__file__))
bpy.ops.wm.read_factory_settings(use_empty=True)
F = 0.2
# ================= materials
M = {}
def mat(n, c, metal=0.0, rough=0.6, em=None, es=0.0, tex=None, alpha=None):
    m = bpy.data.materials.new(n); m.use_nodes = True; b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*c, 1); b.inputs["Metallic"].default_value = metal; b.inputs["Roughness"].default_value = rough
    if tex:
        t = m.node_tree.nodes.new("ShaderNodeTexImage"); t.image = tex if not isinstance(tex, str) else bpy.data.images.load(os.path.join(HERE, tex))
        m.node_tree.links.new(t.outputs[0], b.inputs["Base Color"])
    if em: b.inputs["Emission Color"].default_value = (*em, 1); b.inputs["Emission Strength"].default_value = es
    if alpha is not None: b.inputs["Alpha"].default_value = alpha; m.blend_method = "BLEND"
    M[n] = m; return m
# office floors, matte and dark so the droids read against them: one tile texture per room, drawn here (no file), sRGB 0..255.
# Each image is one UV repeat holding 2 x 2 tiles; FLOOR_UV is the repeat in metres (tiles of FLOOR_UV / 2).
def floor_tex(name, base, seam, vary, grain, n=64, seed=1):
    rnd = random.Random(seed); img = bpy.data.images.new(name, n, n); px = []; h = n // 2
    shade = [[rnd.uniform(-vary, vary) for _ in range(2)] for _ in range(2)]
    for j in range(n):
        for i in range(n):
            on_seam = (i % h == 0) or (j % h == 0)
            d = (-seam if on_seam else shade[j // h][i // h] + rnd.uniform(-grain, grain))
            px += [max(0, min(255, c + d)) / 255.0 for c in base] + [1.0]
    img.pixels = px; img.pack(); return img
FLOOR_UV = {"FloorPlanner": 1.6, "FloorShop": 2.0, "FloorWatch": 1.6}      # tiles 0.8 m (carpet) / 1.0 m (sealed concrete bays) / 0.8 m
mat("FloorPlanner", (1, 1, 1), 0.0, 0.9, tex=floor_tex("floor_planner", (32, 35, 47), 3, 0.8, 1.2, seed=1))   # navy-charcoal command carpet
mat("FloorShop", (1, 1, 1), 0.0, 0.88, tex=floor_tex("floor_shop", (35, 33, 31), 4, 1.0, 0.8, seed=2))       # dark sealed concrete, saw-cut seams
mat("FloorWatch", (1, 1, 1), 0.0, 0.9, tex=floor_tex("floor_watch", (31, 33, 36), 3, 0.6, 1.0, seed=3))      # dark matte charcoal tile
mat("Wall", (1, 1, 1), 0.5, 0.55, tex="panel.png")       # and their wall panels
mat("WallDark", (0.04, 0.05, 0.065), 0.6, 0.5)
mat("Pillar", (0.14, 0.17, 0.21), 0.7, 0.4)
mat("Partition", (0.30, 0.34, 0.40), 0.3, 0.6)
mat("Metal", (0.42, 0.45, 0.5), 0.9, 0.35)
mat("SteelLo", (0.035, 0.04, 0.05), 0.6, 0.5)
mat("Brass", (0.50, 0.34, 0.12), 0.95, 0.32)             # antique brass
mat("BrassDk", (0.28, 0.19, 0.08), 0.9, 0.45)
mat("Sky", (0.004, 0.008, 0.014), 0.0, 0.35, em=(0.035, 0.07, 0.13), es=1.0)   # the window: night sky over a black sea
mat("Sea", (0.003, 0.005, 0.009), 0.0, 0.35, em=(0.008, 0.016, 0.03), es=1.0)
mat("Horizon", (0.02, 0.04, 0.06), 0.0, 0.4, em=(0.12, 0.22, 0.32), es=1.0)
mat("Black", (0.01, 0.01, 0.012), 0.2, 0.6)
mat("LampR", (0.4, 0.03, 0.02), 0.0, 0.4, em=(1.0, 0.1, 0.05), es=6.0)
mat("LampG", (0.05, 0.3, 0.1), 0.0, 0.4, em=(0.25, 1.0, 0.35), es=5.0)
mat("LampA", (0.4, 0.25, 0.02), 0.0, 0.4, em=(1.0, 0.55, 0.08), es=5.0)
mat("Lamp", (0.9, 0.85, 0.7), 0.0, 0.4, em=(1.0, 0.82, 0.55), es=6.0)
mat("SignText", (0.5, 0.35, 0.1), 0.6, 0.4, em=(1.0, 0.62, 0.22), es=4.0)
mat("Dial", (0.75, 0.7, 0.58), 0.0, 0.5, em=(0.95, 0.85, 0.62), es=0.9)
mat("Red", (0.55, 0.05, 0.03), 0.2, 0.45)
mat("Hazard", (0.85, 0.58, 0.06), 0.1, 0.5)
mat("Rug", (0.16, 0.035, 0.03), 0.0, 0.95)               # deep red deck rugs
mat("Navy", (0.03, 0.05, 0.12), 0.0, 0.9)                # rug borders, flag cloth
mat("Chart", (0.42, 0.38, 0.28), 0.0, 0.85, em=(0.5, 0.42, 0.25), es=0.25)
mat("PlotGlass", (0.01, 0.03, 0.035), 0.0, 0.1, em=(0.1, 0.55, 0.5), es=1.2)
mat("PlotLine", (0.05, 0.4, 0.35), 0.0, 0.3, em=(0.3, 1.0, 0.85), es=3.0)
mat("Cable", (0.02, 0.02, 0.022), 0.1, 0.7)
mat("RoomTint", (0.02, 0.02, 0.02), 0.0, 0.4, em=(1, 1, 1), es=2.0)
mat("Seat0", (0.02, 0.02, 0.021), 0.0, 0.4, em=(1, 1, 1), es=2.0)
for i in range(4):   # one per surrounding fleet; distinct values so the web optimiser does not merge them
    mat(f"FleetPanel{i}", (0.02, 0.02, 0.025 + i * 0.001), 0.0, 0.4, em=(1, 1, 1), es=1.5)
mat("SentinelTint", (0.02, 0.019, 0.02), 0.0, 0.4, em=(1.0, 0.19, 0.19), es=2.0)   # page: #ff3030
mat("MechanicTint", (0.019, 0.02, 0.02), 0.0, 0.4, em=(0.24, 1.0, 0.39), es=2.0)   # page: #3cff64
for i in range(8):   # the sentinel's instruments: screens 0..3, gauge faces 4..7; distinct values so they are not merged
    mat(f"Instrument{i}", (0.02, 0.022 + i * 0.001, 0.02), 0.0, 0.4, em=(0.3, 0.9, 0.6), es=1.5)
mat("Glass", (0.35, 0.55, 0.7), 0.2, 0.05, alpha=0.22)
mat("Holo", (0.0, 0.0, 0.0), 0.0, 0.3, em=(1, 1, 1), es=2.0, alpha=0.35)

# ================= helpers (room4 style; all coordinates are three.js x, y, z)
GROUP = "Base"; OBJ = {}
BEV_MIN = 0.02   # bevels under 2 cm are invisible from the page camera; skip them to keep the shipped json small
FONT = os.path.expanduser("~/.local/share/fonts/DejaVuSans-Bold.ttf")
def link(bm, name, m, bev=0.0):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o); o.data.materials.append(M[m])
    if bev >= BEV_MIN: md = o.modifiers.new("b", "BEVEL"); md.width = bev; md.segments = 1; md.limit_method = "ANGLE"
    OBJ.setdefault(GROUP, []).append(o); return o
DECAL = {"top": Vector((0, 0, 1)), "front": Vector((0, -1, 0)), "+x": Vector((1, 0, 0)), "-x": Vector((-1, 0, 0))}   # B(..., only=): keep one face
def B(name, x0, x1, y0, y1, z0, z1, m, bev=0.0, uv=None, only=None):
    x0, x1 = min(x0, x1), max(x0, x1); z0, z1 = min(z0, z1), max(z0, z1)
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.transform(bm, matrix=Matrix.Translation(((x0 + x1) / 2, -(z0 + z1) / 2, (y0 + y1) / 2)) @ Matrix.Diagonal((x1 - x0, z1 - z0, y1 - y0, 1)), verts=bm.verts)
    if only:
        bm.normal_update(); bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.normal.dot(DECAL[only]) < 0.99], context="FACES")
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
    ax = (p1 - p0).normalized(); bm.normal_update()
    for f in bm.faces: f.smooth = abs(f.normal.dot(ax)) < 0.9   # round sides, flat caps: fewer split vertices on export
    return link(bm, name, m)
def S(name, x, y, z, r, m, sub=1):
    bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=r)
    bmesh.ops.transform(bm, matrix=Matrix.Translation((x, -z, y)), verts=bm.verts)
    for f in bm.faces: f.smooth = True
    return link(bm, name, m)
def ring(name, x, z, r0, r1, y, m, seg=40, a0=0.0, a1=2 * math.pi):
    """flat floor annulus (or an arc of one, a0..a1 measured from +x toward +z)"""
    bm = bmesh.new(); vs = []; full = abs(a1 - a0 - 2 * math.pi) < 1e-6; n = seg if full else seg + 1
    for i in range(n):
        a = a0 + (a1 - a0) * i / seg; vs.append((bm.verts.new((x + r0 * math.cos(a), -(z + r0 * math.sin(a)), y)), bm.verts.new((x + r1 * math.cos(a), -(z + r1 * math.sin(a)), y))))
    for i in range(seg):
        a, b = vs[i], vs[(i + 1) % n]; f = bm.faces.new((a[0], b[0], b[1], a[1])); f.normal_update()
        if f.normal.z < 0: f.normal_flip()
    return link(bm, name, m)
def H(name, pts, m):
    """convex hull of three.js points: wedges, gussets, raked slabs"""
    bm = bmesh.new(); vs = [bm.verts.new((p[0], -p[2], p[1])) for p in pts]
    r = bmesh.ops.convex_hull(bm, input=vs); bmesh.ops.delete(bm, geom=[g for g in r["geom_interior"] if isinstance(g, bmesh.types.BMVert)], context="VERTS")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces); return link(bm, name, m)
def flat(name, pts, y, m):
    """a flat floor decal polygon (three.js x, z points)"""
    bm = bmesh.new(); f = bm.faces.new([bm.verts.new((p[0], -p[1], y)) for p in pts]); f.normal_update()
    if f.normal.z < 0: f.normal_flip()
    return link(bm, name, m)
def wheel_ring(name, cx, cy, cz, r0, r1, d, m, seg=24, axis="z", a0=0.0, a1=2 * math.pi):
    """an annulus standing in the x-y plane (facing +z; axis="x": in the y-z plane), d thick: helm rim, bezels, lifebuoys"""
    bm = bmesh.new(); L = []; full = abs(a1 - a0 - 2 * math.pi) < 1e-6; n = seg if full else seg + 1
    for i in range(n):
        a = a0 + (a1 - a0) * i / seg; c, s = math.cos(a), math.sin(a)
        if axis == "x": L.append([bm.verts.new((cx + zz, -(cz + r * c), cy + r * s)) for r in (r0, r1) for zz in (-d / 2, d / 2)])
        else: L.append([bm.verts.new((cx + r * c, -(cz + zz), cy + r * s)) for r in (r0, r1) for zz in (-d / 2, d / 2)])
    for i in range(seg):
        a, b = L[i], L[(i + 1) % n]
        for j, q in enumerate(((a[1], b[1], b[3], a[3]), (a[0], a[2], b[2], b[0]), (a[0], b[0], b[1], a[1]), (a[2], a[3], b[3], b[2]))): bm.faces.new(q).smooth = j < 2
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces); return link(bm, name, m)
def T(name, text, x, y, z, size, m, align="LEFT", face="+z"):
    """flat text, baseline at x, y, z, facing +z (or +x / -x)"""
    cu = bpy.data.curves.new(name, "FONT"); cu.body = text; cu.size = size; cu.align_x = align; cu.resolution_u = 1
    if os.path.exists(FONT): cu.font = bpy.data.fonts.load(FONT, check_existing=True)
    ob = bpy.data.objects.new(name + "_c", cu); bpy.context.scene.collection.objects.link(ob)
    dg = bpy.context.evaluated_depsgraph_get(); me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg)); bpy.data.objects.remove(ob)
    bm = bmesh.new(); bm.from_mesh(me); bpy.data.meshes.remove(me)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    rz = {"+z": 0.0, "+x": math.pi / 2, "-x": -math.pi / 2}[face]
    bmesh.ops.transform(bm, matrix=Matrix.Translation((x, -z, y)) @ Matrix.Rotation(rz, 4, "Z") @ Matrix.Rotation(math.pi / 2, 4, "X"), verts=bm.verts)
    return link(bm, name, m)

import zlib
mat("Window", (0.03, 0.05, 0.08), 0.3, 0.15, em=(0.95, 0.72, 0.4), es=0.35)
mat("WindowDark", (0.02, 0.03, 0.045), 0.4, 0.12)
mat("SignTint", (0.9, 0.85, 0.7), 0.0, 0.5, em=(1.0, 0.9, 0.7), es=2.0)
# weathered skin: one shared atlas (host_atlas.py) for facade, plinth and roof; the factor darkens it per use (glTF baseColorFactor),
# distinct so the web optimiser keeps them apart. Roughness and metal come from the small host_atlas_mr.png (G, B).
ATLAS = bpy.data.images.load(os.path.join(HERE, "host_atlas.png")); ATLAS_MR = bpy.data.images.load(os.path.join(HERE, "host_atlas_mr.png"))
ATLAS_MR.colorspace_settings.name = "Non-Color"
SKINS = set()
def skin(n, k, decal=False):
    m = bpy.data.materials.new(n); m.use_nodes = True; nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    t = nt.nodes.new("ShaderNodeTexImage"); t.image = ATLAS
    if decal:   # stencils, chevrons, grilles, rust bleeds: alpha-tested quads over the walls
        nt.links.new(t.outputs[0], b.inputs["Base Color"]); r = nt.nodes.new("ShaderNodeMath"); r.operation = "ROUND"
        nt.links.new(t.outputs[1], r.inputs[0]); nt.links.new(r.outputs[0], b.inputs["Alpha"]); m.blend_method = "CLIP"
        b.inputs["Roughness"].default_value = 0.8
    else:
        mx = nt.nodes.new("ShaderNodeMix"); mx.data_type = "RGBA"; mx.blend_type = "MULTIPLY"; mx.inputs[0].default_value = 1.0
        nt.links.new(t.outputs[0], mx.inputs[6]); mx.inputs[7].default_value = (*k, 1); nt.links.new(mx.outputs[2], b.inputs["Base Color"])
        t2 = nt.nodes.new("ShaderNodeTexImage"); t2.image = ATLAS_MR; sp = nt.nodes.new("ShaderNodeSeparateColor")
        nt.links.new(t2.outputs[0], sp.inputs[0]); nt.links.new(sp.outputs[1], b.inputs["Roughness"]); nt.links.new(sp.outputs[2], b.inputs["Metallic"])
    M[n] = m; SKINS.add(n); return m
skin("Facade", (0.62, 0.63, 0.66))       # composite panels, lit grey
skin("FacadeLow", (0.5, 0.505, 0.52))    # ground band, pilasters, armour plates
skin("Plinth", (0.4, 0.4, 0.41))
skin("RoofTop", (0.9, 0.9, 0.91))
skin("ShellSkin", (0.55, 0.56, 0.6))     # the interiors' outer wall faces
skin("Decal", None, decal=True)
mat("ExtInner", (0.07, 0.075, 0.09), 0.2, 0.75)   # the exterior walls' inside faces
ROOF_BOX = None; FACADE_S = 1.0          # roof bbox (blender x0, x1, y0, y1); facade height scale so the parapet meets the atlas grime band
def skin_uv(o, only=None):
    """world-projected UVs into the atlas: walls run along their own tangent (8 m per repeat), height up the facade tile (v 0.5 at
    the ground); faces looking up map the roof square once over ROOF_BOX (or a dark strip of the ground band without one)"""
    me = o.data; uv = (me.uv_layers[0] if me.uv_layers else me.uv_layers.new(name="UVMap")).data
    hsh = zlib.crc32(o.name.encode()); off = (hsh % 997) / 997.0; mir = -1.0 if (hsh >> 11) & 1 else 1.0   # per object: offset, mirror
    for p in me.polygons:
        if only is not None and p.material_index != only:
            for li in p.loop_indices: uv[li].uv = (0, 0)
            continue
        n = p.normal
        for li in p.loop_indices:
            c = me.vertices[me.loops[li].vertex_index].co
            if abs(n.z) > 0.5:
                if ROOF_BOX and c.z > 2.0:
                    x0, x1, y0, y1 = ROOF_BOX; uv[li].uv = (min(max((c.x - x0) / (x1 - x0), 0.004), 0.996) * 0.5, min(max((c.y - y0) / (y1 - y0), 0.004), 0.996) * 0.5)
                else: uv[li].uv = ((c.x + c.y) / 8.0, 0.505)
            else:
                L_ = math.hypot(n.x, n.y) or 1; s_ = (c.x * -n.y + c.y * n.x) / L_
                uv[li].uv = (s_ / 8.0 * mir + off, 0.5 + min(max(c.z * FACADE_S, 0.02), 4.95) / 10.0)
def decal(name, a, u, ni, tc, yc, w, h, cell, d, sub=(0, 0, 1, 1)):
    """an alpha-tested decal quad on a wall plane: cell 0..15 of the atlas' decal grid, sub = (u0, v0, u1, v1) within the cell"""
    o = quad(name, a, u, ni, tc - w / 2, tc + w / 2, d, yc - h / 2, yc + h / 2, "Decal")
    cu, cv = 0.5 + (cell % 4) * 0.125, 0.5 - (cell // 4 + 1) * 0.125
    me = o.data; uvd = me.uv_layers.new(name="UVMap").data
    tx, tz = u
    for p in me.polygons:
        for li in p.loop_indices:
            c = me.vertices[me.loops[li].vertex_index].co; t = (c.x - a[0]) * tx + (-c.y - a[1]) * tz
            fu = (t - (tc - w / 2)) / w; fv = (c.z - (yc - h / 2)) / h
            if (ni[0] * -tz + ni[1] * tx) > 0: fu = 1 - fu   # read left-to-right from outside
            uvd[li].uv = (cu + 0.125 * (sub[0] + (sub[2] - sub[0]) * fu), cv + 0.125 * (sub[1] + (sub[3] - sub[1]) * fv))
    return o
# ================= polygon footprints: interior outline (x, z) points, walls 0.35 thick outside it
WT = 0.35; DOOR_HW = 1.6
def p_area(P): return 0.5 * sum(P[i][0] * P[(i + 1) % len(P)][1] - P[(i + 1) % len(P)][0] * P[i][1] for i in range(len(P)))
def edges(P):
    """per edge: p0, p1, unit dir u, length, outward normal n (x, z)"""
    s = 1 if p_area(P) > 0 else -1; out = []
    for i in range(len(P)):
        a, b = P[i], P[(i + 1) % len(P)]; dx, dz = b[0] - a[0], b[1] - a[1]; L_ = math.hypot(dx, dz); u = (dx / L_, dz / L_)
        n = (u[1] * s, -u[0] * s)
        out.append((a, b, u, L_, n))
    return out
def offset(P, d):
    """outline offset outward by d (mitred corners)"""
    E = edges(P); Q = []
    for i in range(len(P)):
        _, _, u0, _, n0 = E[i - 1]; _, _, u1, _, n1 = E[i]
        bx, bz = n0[0] + n1[0], n0[1] + n1[1]; k = d / max(1e-6, (1 + n0[0] * n1[0] + n0[1] * n1[1]))
        Q.append((P[i][0] + bx * k, P[i][1] + bz * k))
    return Q
def inside_poly(P, x, z):
    c = False
    for i in range(len(P)):
        (x0, z0), (x1, z1) = P[i], P[(i + 1) % len(P)]
        if (z0 > z) != (z1 > z) and x < x0 + (z - z0) * (x1 - x0) / (z1 - z0): c = not c
    return c
def prism(name, quad, y0, y1, m):
    return H(name, [(x, y, z) for (x, z) in quad for y in (y0, y1)], m)
def strip(name, a, u, n_in, t0, t1, d0, d1, y0, y1, m):
    """box along a wall: from t0 to t1 along u from point a, d0..d1 along the inward normal n_in"""
    q = [(a[0] + u[0] * t + n_in[0] * d, a[1] + u[1] * t + n_in[1] * d) for t, d in ((t0, d0), (t1, d0), (t1, d1), (t0, d1))]
    prism(name, q, y0, y1, m)
def wall_h(n): return 0.9 if n[1] > 0.7 else (2.7 if n[1] < -0.4 else 1.9)
def extrude_poly(name, P, y0, y1, m, uv=None, sides=True):
    bm = bmesh.new()
    if p_area(P) < 0: P = P[::-1]
    top = bm.faces.new([bm.verts.new((x, -z, y1)) for x, z in P])
    top.normal_update()
    if top.normal.z < 0: top.normal_flip()
    if sides:
        bot = [bm.verts.new((x, -z, y0)) for x, z in P]; tv = list(top.verts)
        for i in range(len(P)):
            j = (i + 1) % len(P); bm.faces.new((bot[i], bot[j], tv[j], tv[i]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if uv:
        lay = bm.loops.layers.uv.new()
        for f in bm.faces:
            for l in f.loops: c = l.vert.co; l[lay].uv = (c.x / uv, c.y / uv) if abs(f.normal.z) > 0.5 else ((c.x + c.y) / uv, c.z / uv)
    return link(bm, name, m)

def shell(P, tint, floor_m, door, sign=None, window=None, shutter=None):
    """crew-room walls along the outline P: 0.9 m facing the door side, 2.7 m at the back, 1.9 m elsewhere; trims and base strips in
    the building's tint, conduits on the taller walls. door = (edge, centre t along it); window = (edge, centre t, half-width, y0, y1);
    shutter = (edge, t0, t1): a roll-up bay door, half raised"""
    E = edges(P); Q = offset(P, WT); OFF = {}
    def corner(k, d):   # vertex k of the outline offset outward by d
        if d not in OFF: OFF[d] = offset(P, d) if abs(d) > 1e-9 else list(P)
        return OFF[d][k % len(P)]
    extrude_poly("floor", offset(P, WT), 0, F, floor_m, uv=FLOOR_UV[floor_m])
    for i, (a, b, u, L_, n) in enumerate(E):
        ni = (-n[0], -n[1]); h = wall_h(n); qa, qb = Q[i], Q[(i + 1) % len(Q)]
        def piece(nm, t0, t1, y0, y1, m, d0=0.0, d1=-WT, mit=True):
            """d0, d1: inward distances of the two long faces; at the outline's corners the ends are mitred"""
            pa = (a[0] + u[0] * t0, a[1] + u[1] * t0); pb = (a[0] + u[0] * t1, a[1] + u[1] * t1)
            sa = mit and t0 <= 1e-6; sb = mit and t1 >= L_ - 1e-6
            ia = corner(i, -d0) if sa else (pa[0] + ni[0] * d0, pa[1] + ni[1] * d0)
            ib = corner(i + 1, -d0) if sb else (pb[0] + ni[0] * d0, pb[1] + ni[1] * d0)
            oa = corner(i, -d1) if sa else (pa[0] + ni[0] * d1, pa[1] + ni[1] * d1)
            ob = corner(i + 1, -d1) if sb else (pb[0] + ni[0] * d1, pb[1] + ni[1] * d1)
            o = prism(nm, [ia, ib, ob, oa], y0, y1, m)
            if m == "Wall":   # the outer face wears the exterior skin
                o.data.materials.append(M["ShellSkin"]); nb = Vector((n[0], -n[1], 0))
                for p in o.data.polygons:
                    if p.normal.dot(nb) > 0.9: p.material_index = 1
                skin_uv(o, only=1)
        gaps = []
        if door and door[0] == i: gaps.append((door[1] - DOOR_HW, door[1] + DOOR_HW, "door"))
        if shutter and shutter[0] == i: gaps.append((shutter[1], shutter[2], "shutter"))
        cuts = [0.0] + [g for a_, b_, _ in sorted(gaps) for g in (a_, b_)] + [L_]
        for k in range(0, len(cuts), 2):
            t0, t1 = cuts[k], cuts[k + 1]
            if window and window[0] == i:
                wc, wh, wy0, wy1 = window[1:]
                piece(f"wall{i}lo", t0, t1, 0, F + wy0, "Wall")
                for s_, (ta, tb) in enumerate(((t0, wc - wh), (wc + wh, t1))): piece(f"wall{i}w{s_}", ta, tb, F + wy0, F + h, "Wall")
                piece(f"wall{i}head", wc - wh, wc + wh, F + wy1, F + h, "Wall", mit=False)
            else:
                piece(f"wall{i}_{k}", t0, t1, 0, F + h, "Wall")
            piece(f"trim{i}_{k}", t0, t1, F + h, F + h + 0.05, tint, d0=0.02, d1=-0.08)   # a thin cap on the inner edge
            piece(f"cap{i}_{k}", t0, t1, F + h, F + h + 0.03, "Pillar", d0=-0.08, d1=-WT - 0.02)
            piece(f"base{i}_{k}", t0, t1, F, F + 0.06, tint, d0=0.03, d1=0.0, mit=False)
        for a_, b_, kind in gaps:
            for s_, t in enumerate((a_, b_)):
                strip(f"post{i}{kind}{s_}", a, u, ni, t - 0.15, t + 0.15, 0.05, -WT - 0.05, 0, F + 1.25, "Pillar")
                strip(f"postcap{i}{kind}{s_}", a, u, ni, t - 0.18, t + 0.18, 0.08, -WT - 0.08, F + 1.25, F + 1.31, "Brass")
                strip(f"poststrip{i}{kind}{s_}", a, u, ni, t - 0.03, t + 0.03, 0.05, 0.07, F + 0.25, F + 1.1, tint)
            if kind == "door":
                for k in range(9):
                    t = a_ + k * (b_ - a_) / 9; strip(f"door_haz{i}{k}", a, u, ni, t, t + (b_ - a_) / 18, 0.0, 0.6, F, F + 0.006, "Hazard")
            else:   # roll-up shutter: slats up to half height, a drum box over the opening
                for k in range(6): strip(f"shut{i}{k}", a, u, ni, a_, b_, -0.1, -0.2, F + 0.12 + k * 0.16, F + 0.25 + k * 0.16, "SteelLo" if k % 2 else "Metal")
                strip(f"shut_drum{i}", a, u, ni, a_ - 0.1, b_ + 0.1, -0.05, -0.3, F + 1.7, F + 1.95, "WallDark")
                strip(f"shut_haz{i}", a, u, ni, a_, b_, -0.05, -0.32, F + 1.95, F + 2.0, tint)
                for k in range(int((b_ - a_) / 0.5)):
                    t = a_ + k * 0.5; strip(f"shut_floor{i}{k}", a, u, ni, t, t + 0.25, 0.0, 0.5, F, F + 0.006, "Hazard")
        if h >= 1.9 and L_ > 2.0:   # conduits along the taller walls
            for cy, cr, cm in ((1.8, 0.045, "Metal"), (1.68, 0.03, "BrassDk")):
                C(f"conduit{i}{cy}", (a[0] + ni[0] * 0.08, F + cy, a[1] + ni[1] * 0.08), (b[0] + ni[0] * 0.08, F + cy, b[1] + ni[1] * 0.08), cr, cm, 8)
            nj = int(L_ / 5.0)
            for k in range(nj):
                t = (k + 0.5) * L_ / nj
                strip(f"jbox{i}{k}", a, u, ni, t - 0.2, t + 0.2, 0.0, 0.24, F + 1.5, F + 1.86, "Pillar")
                strip(f"jlid{i}{k}", a, u, ni, t - 0.15, t + 0.15, 0.24, 0.245, F + 1.55, F + 1.81, "Hazard" if k % 2 else "SteelLo")
    if sign:   # the crew rooms' sign box over the back wall
        text, sub, hw, zb = sign
        B("sign_box", -hw, hw, 2.85 + F, 3.85 + F, zb - 0.1, zb + 0.25, "SteelLo")
        B("sign_rim", -hw - 0.08, hw + 0.08, 2.8 + F, 2.85 + F, zb - 0.1, zb + 0.3, tint)
        B("sign_rim_top", -hw - 0.08, hw + 0.08, 3.85 + F, 3.9 + F, zb - 0.1, zb + 0.3, tint)
        for sx in (-1, 1):
            B(f"sign_strut{sx}", sx * (hw - 0.6) - 0.06, sx * (hw - 0.6) + 0.06, 2.6 + F, 2.85 + F, zb - 0.05, zb + 0.1, "Metal")
            B(f"sign_side{sx}", sx * hw, sx * (hw + 0.08), 2.85 + F, 3.85 + F, zb - 0.1, zb + 0.3, "Brass")
        T("sign_main", text, 0, F + 3.33, zb + 0.255, 0.46, "SignText", "CENTER")
        if sub: T("sign_sub", sub, 0, F + 2.92, zb + 0.255, 0.32, "SignText", "CENTER")
        B("sign_rule", -hw + 0.25, hw - 0.25, F + 3.26, F + 3.275, zb + 0.25, zb + 0.26, "BrassDk", only="front")

def shell_walls(P, door, shutter=None):
    """layout rectangles: each wall strip from 0.25 inside (conduits, boxes) to the outer face, minus the door; diagonal walls as a run
    of small rectangles"""
    R = []
    for i, (a, b, u, L_, n) in enumerate(edges(P)):
        ni = (-n[0], -n[1]); gaps = []
        if door and door[0] == i: gaps.append((door[1] - DOOR_HW + 0.15, door[1] + DOOR_HW - 0.15))
        cuts = [0.0] + [g for ab in sorted(gaps) for g in ab] + [L_]
        for k in range(0, len(cuts), 2):
            t0, t1 = cuts[k], cuts[k + 1]
            axis = abs(u[0]) < 1e-6 or abs(u[1]) < 1e-6
            steps = [(t0, t1)] if axis else [(t0 + j * 0.25, min(t1, t0 + (j + 1) * 0.25)) for j in range(int(math.ceil((t1 - t0) / 0.25)))]
            for ta, tb in steps:
                pts = [(a[0] + u[0] * t + ni[0] * d, a[1] + u[1] * t + ni[1] * d) for t in (ta, tb) for d in (0.25, -WT)]
                R.append([min(p[0] for p in pts), max(p[0] for p in pts), min(p[1] for p in pts), max(p[1] for p in pts)])
    return R
def wall_rects_along(a, u, ni, t0, t1, d0, d1, step=0.25):
    """rectangles covering a box set along a (possibly diagonal) wall"""
    axis = abs(u[0]) < 1e-6 or abs(u[1]) < 1e-6; R = []
    steps = [(t0, t1)] if axis else [(t0 + j * step, min(t1, t0 + (j + 1) * step)) for j in range(int(math.ceil((t1 - t0) / step)))]
    for ta, tb in steps:
        pts = [(a[0] + u[0] * t + ni[0] * d, a[1] + u[1] * t + ni[1] * d) for t in (ta, tb) for d in (d0, d1)]
        R.append([min(p[0] for p in pts), max(p[0] for p in pts), min(p[1] for p in pts), max(p[1] for p in pts)])
    return R

def rug(name, x0, x1, z0, z1, bw=0.18):
    B(name, x0, x1, F, F + 0.008, z0, z1, "Rug", only="top")
    for k, (a, b, c, d) in enumerate(((x0, x1, z0, z0 + bw), (x0, x1, z1 - bw, z1), (x0, x0 + bw, z0, z1), (x1 - bw, x1, z0, z1))):
        B(f"{name}_b{k}", a, b, F + 0.008, F + 0.011, c, d, "Navy", only="top")
    for k, (a, b, c, d) in enumerate(((x0 + bw + 0.1, x1 - bw - 0.1, z0 + bw + 0.1, z0 + bw + 0.14), (x0 + bw + 0.1, x1 - bw - 0.1, z1 - bw - 0.14, z1 - bw - 0.1),
                                      (x0 + bw + 0.1, x0 + bw + 0.14, z0 + bw + 0.1, z1 - bw - 0.1), (x1 - bw - 0.14, x1 - bw - 0.1, z0 + bw + 0.1, z1 - bw - 0.1))):
        B(f"{name}_l{k}", a, b, F + 0.008, F + 0.012, c, d, "Brass", only="top")
def buoy(k, x, z, axis="x"):
    for q in range(4):   # lifebuoy: four red/white quarters
        wheel_ring(f"buoy{k}{q}", x, F + 1.0, z, 0.18, 0.3, 0.1, "Red" if q % 2 else "Chart", 5, axis=axis, a0=q * math.pi / 2, a1=(q + 1) * math.pi / 2)

# ================= the exterior LOD: a closed building on the same footprint. Groups (= glb nodes): FacadeLower (plinth, the lower
# 0.9 m of wall, canopy, door), FacadeUpper (the wall above, windows, sign), Roof (slab, parapet and the rooftop details)
EXT_H = 3.6
def quad(name, a, u, ni, t0, t1, d, y0, y1, m):
    """a single outward-facing quad on a wall plane (d inward; negative = outside the inner line)"""
    pts = [(a[0] + u[0] * t + ni[0] * d, a[1] + u[1] * t + ni[1] * d) for t in (t0, t1)]
    bm = bmesh.new(); vs = [bm.verts.new((x, -z, y)) for (x, z), y in ((pts[0], y0), (pts[1], y0), (pts[1], y1), (pts[0], y1))]
    f = bm.faces.new(vs); f.normal_update()
    if f.normal.x * -ni[0] + f.normal.y * ni[1] < 0: f.normal_flip()   # face outward (three z = -blender y)
    return link(bm, name, m)
def exterior(P, door, tint, sign_text, win_edges=None, shutter=None, h=3.6, seed=1, roof=True, canopy="posts", shutter_top=None,
             glacis=None, back_frac=0.68, slits=False, sign_top=None, sign_w=2.6, parapet_gaps=None):
    """the ground storey every building shares: plinth, the ground band (FacadeLower), the upper wall band, door, canopy, sign,
    windows, wear (FacadeUpper) and, with roof=True, a flat roof with a parapet (Roof). glacis = (top, out): a battered armour skirt
    from out metres beyond the wall at the ground up to the wall at top. The buildings add their own massing on top."""
    global GROUP, EXT_H, RY, ROOF_BOX, FACADE_S
    EXT_H = h; RY = h + 0.18; rnd = random.Random(seed)
    matte_metals()
    E = edges(P); Pl = offset(P, WT + 0.25 + (glacis[1] if glacis else 0)); FO = -WT - 0.03   # the facade plane, inward distance
    QR = offset(P, WT + 0.06); ROOF_BOX = (min(x for x, _ in QR), max(x for x, _ in QR), min(-z for _, z in QR), max(-z for _, z in QR))
    FACADE_S = 4.7 / (EXT_H + 0.5)
    # the back wall's heat-sink unit, chosen first so no window lands under it
    back = [k for k, e in enumerate(E) if e[4][1] < -0.4 and e[3] > 3] or [0]
    bi_ = max(back, key=lambda k: E[k][3]); bt_ = E[bi_][3] * back_frac
    GROUP = "FacadeLower"
    extrude_poly("ext_plinth", Pl, 0, F + 0.06, "Plinth")
    def band(nm, y0, y1, m, d=0.0, bays=False):
        QQ = offset(P, WT + 0.03 + d)
        for i in range(len(QQ)):
          A_, B_, U_, L__, N_ = E[i]; nb_ = max(1, int(round(L__ / 3.5))) if bays else 1   # split at the pilasters: each bay its own UV offset
          for k_ in range(nb_):
            t0_, t1_ = k_ * L__ / nb_, (k_ + 1) * L__ / nb_; dd_ = WT + 0.03 + d
            ai = P[i] if k_ == 0 else (A_[0] + U_[0] * t0_, A_[1] + U_[1] * t0_)
            bi = P[(i + 1) % len(P)] if k_ == nb_ - 1 else (A_[0] + U_[0] * t1_, A_[1] + U_[1] * t1_)
            a = QQ[i] if k_ == 0 else (ai[0] + N_[0] * dd_, ai[1] + N_[1] * dd_)
            b = QQ[(i + 1) % len(QQ)] if k_ == nb_ - 1 else (bi[0] + N_[0] * dd_, bi[1] + N_[1] * dd_)
            o = prism(f"{nm}{i}_{k_}", [ai, bi, b, a], y0, y1, m)
            # seen from inside once the roof lifts: a dark inner wall, the skin bands capped in Pillar
            o.data.materials.append(M["ExtInner"]); o.data.materials.append(M["Pillar"]); nb = Vector((E[i][4][0], -E[i][4][1], 0))
            for p in o.data.polygons:
                if p.normal.dot(nb) < -0.9: p.material_index = 1
                elif p.normal.z > 0.9 and m in SKINS: p.material_index = 2
    band("ext_low", F, F + 0.9, "FacadeLow", 0.03)                       # the ground-floor band: darker, slightly proud
    M["TrimLine"].node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*TRIM_COL.get(tint, (0.4, 0.4, 0.4)), 1)
    band("ext_lowtrim", F + 0.9, F + 0.96, "TrimLine", 0.05)
    i, t = door; a, b, u, L_, n = E[i]; ni = (-n[0], -n[1]); c = (a[0] + u[0] * t, a[1] + u[1] * t)
    strip("ext_door", a, u, ni, t - 1.0, t + 1.0, FO - 0.03, FO - 0.05, F, F + 2.3, "WallDark")
    strip("ext_door_glow", a, u, ni, t - 1.1, t + 1.1, FO - 0.03, FO - 0.06, F + 2.3, F + 2.38, tint)
    strip("ext_step", a, u, ni, t - 1.6, t + 1.6, FO, -WT - 1.0 - (glacis[1] if glacis else 0), 0, F + 0.04, "Plinth")
    if glacis: glacis_skirt(P, E, door, glacis, tint)
    GROUP = "FacadeUpper"
    band("ext_up", F + 0.96, EXT_H, "Facade", bays=True)
    band("ext_flash", EXT_H - 0.14, EXT_H, "Metal", 0.05)                  # roof-edge flashing
    if canopy == "portal":   # an armoured portal: cheeks and a lintel standing out from the wall, round the door
        po = -WT - 0.03 - glacis[1] - 0.2
        for s_ in (-1, 1):
            strip(f"ext_portal{s_}", a, u, ni, t + s_ * 1.15, t + s_ * 1.75, FO, po, 0, F + 2.55, "FacadeLow")
            strip(f"ext_portal_strip{s_}", a, u, ni, t + s_ * 1.43 - 0.025, t + s_ * 1.43 + 0.025, po, po - 0.015, F + 0.2, F + 2.3, tint)
        strip("ext_portal_lintel", a, u, ni, t - 1.75, t + 1.75, FO, po, F + 2.4, F + 2.75, "FacadeLow")
        strip("ext_portal_lip", a, u, ni, t - 1.75, t + 1.75, po, po - 0.03, F + 2.42, F + 2.46, tint)
    else:
        strip("ext_canopy", a, u, ni, t - 2.0, t + 2.0, FO, -WT - 1.6, F + 2.45, F + 2.57, "Metal")
        strip("ext_canopy_edge", a, u, ni, t - 2.0, t + 2.0, -WT - 1.6, -WT - 1.63, F + 2.47, F + 2.55, "TrimLine")
        for s_ in (-1, 1):
            if canopy == "columns":   # round columns, brass bases and capitals
                p = wpt(a, u, ni, t + s_ * 1.85, -WT - 1.4, 0)
                C(f"ext_col{s_}", (p[0], 0, p[2]), (p[0], F + 2.45, p[2]), 0.16, "Pillar", 10)
                for y_, r_ in ((F, 0.24), (F + 2.3, 0.22)): C(f"ext_colring{s_}{y_:.1f}", (p[0], y_ - 0.06 if y_ < 1 else y_, p[2]), (p[0], y_ + 0.12, p[2]), r_, "Brass", 10)
            else: strip(f"ext_canopy_post{s_}", a, u, ni, t + s_ * 1.9 - 0.06, t + s_ * 1.9 + 0.06, -WT - 1.45, -WT - 1.57, 0, F + 2.45, "Metal")
    # the sign: a lit panel over the canopy, big dark block letters filling it
    sy0, sy1 = F + 2.66 + (0.1 if canopy == "portal" else 0), (sign_top or EXT_H - 0.16); sw = sign_w
    strip("ext_sign", a, u, ni, t - sw, t + sw, FO, FO - 0.08, sy0, sy1, "SignTint")
    strip("ext_sign_rim", a, u, ni, t - sw - 0.06, t + sw + 0.06, FO, FO - 0.06, sy0 - 0.06, sy1 + 0.06, "Metal")
    fs = min((sy1 - sy0 - 0.16) / 0.73, (2 * sw - 0.3) / (0.72 * len(sign_text)))   # DejaVu Bold: caps 0.73 em, ~0.72 em advance
    T("ext_sign_text", sign_text, c[0], sy0 + (sy1 - sy0 - 0.73 * fs) / 2, c[1] + WT + 0.115, fs, "Black", "CENTER")
    if shutter:
        si, s0, s1 = shutter; a2, b2, u2, L2, n2 = E[si]; ni2 = (-n2[0], -n2[1]); top = shutter_top or F + 2.45
        for k in range(int((top - F) / 0.3)): quad(f"ext_shut{k}", a2, u2, ni2, s0, s1, FO - 0.03, F + k * 0.3, F + k * 0.3 + 0.26, "SteelLo")
        strip("ext_shut_box", a2, u2, ni2, s0 - 0.15, s1 + 0.15, FO, -WT - 0.3, top, top + 0.3, "SteelLo")
        strip("ext_shut_line", a2, u2, ni2, s0 - 0.15, s1 + 0.15, -WT - 0.3, -WT - 0.315, top + 0.02, top + 0.08, "TrimLine")
        for s_ in (s0 - 0.12, s1 + 0.12): strip(f"ext_shut_rail{s_:.1f}", a2, u2, ni2, s_ - 0.06, s_ + 0.06, FO, FO - 0.12, 0, top, "Hazard")
    for i, (a, b, u, L_, n) in enumerate(E):
        ni = (-n[0], -n[1])
        # pilasters at the corners and every ~3.5 m
        npl = max(1, int(round(L_ / 3.5)))
        for k in range(npl + 1):
            tp = min(max(k * L_ / npl, 0.15), L_ - 0.15)
            strip(f"ext_pil{i}{k}", a, u, ni, tp - 0.15, tp + 0.15, FO, FO - 0.08, F + 0.96, EXT_H - 0.14, "FacadeLow")
        if L_ < 2.5: continue
        skip = []
        if i == door[0]: skip.append((door[1] - sw - 0.3, door[1] + sw + 0.3))
        if shutter and i == shutter[0]: skip.append((shutter[1] - 0.3, shutter[2] + 0.3))
        if i == bi_ and not glacis: skip.append((bt_ - 1.1, bt_ + 1.1))
        if slits:   # armour: long slit windows glowing in the tint, just over the glacis
            for k in range(npl):
                t0 = k * L_ / npl + 0.4; t1 = (k + 1) * L_ / npl - 0.4
                if t1 - t0 < 0.8 or any(not (t1 < s0 or t0 > s1) for s0, s1 in skip): continue
                quad(f"ext_slitf{i}{k}", a, u, ni, t0 - 0.06, t1 + 0.06, FO - 0.005, slits[0] - 0.06, slits[1] + 0.06, "Pillar")
                quad(f"ext_slit{i}{k}", a, u, ni, t0, t1, FO - 0.01, slits[0], slits[1], tint)
            continue
        if win_edges is not None and i not in win_edges: continue
        for k in range(npl):   # one window per bay between pilasters: frame, three panes (some dark), two mullions, sill
            t0 = k * L_ / npl + 0.45; t1 = (k + 1) * L_ / npl - 0.45
            for s0, s1 in skip:   # a bay partly under the sign or the shutter keeps a narrower window
                if t1 < s0 or t0 > s1: continue
                if s0 - t0 >= t1 - s1: t1 = min(t1, s0 - 0.15)
                else: t0 = max(t0, s1 + 0.15)
            if t1 - t0 < 0.9: continue
            quad(f"ext_wf{i}{k}", a, u, ni, t0 - 0.08, t1 + 0.08, FO - 0.005, F + 1.27, F + 2.63, "Pillar")
            npn = 3 if t1 - t0 > 1.6 else 2
            for q in range(npn):
                pa_, pb_ = t0 + q * (t1 - t0) / npn + 0.03, t0 + (q + 1) * (t1 - t0) / npn - 0.03
                quad(f"ext_wp{i}{k}{q}", a, u, ni, pa_, pb_, FO - 0.01, F + 1.35, F + 2.55, "Window" if rnd.random() < 0.6 else "WindowDark")
            strip(f"ext_sill{i}{k}", a, u, ni, t0 - 0.1, t1 + 0.1, FO, FO - 0.1, F + 1.2, F + 1.27, "TrimLine")
    weather(P, E, door, tint, shutter, FO, sw, rnd, seed, glacis, (bi_, bt_))
    GROUP = "Roof"
    if roof:
        extrude_poly("roof_slab", offset(P, WT + 0.06), EXT_H, EXT_H + 0.18, "RoofTop")
        parapet_ring(P, EXT_H + 0.18, 0.32, tint, gaps=parapet_gaps)
        weather_roof(P, E, rnd)
    GROUP = "Base"
def parapet_ring(P, y0, hh, tint, out=WT + 0.06, nm="parapet", gaps=None):
    """a parapet on the outline P offset by out: skin wall, a thin tinted cap on its inner edge, metal flashing; gaps = {edge: (t0, t1)}
    leaves an opening (t along the edge of P)"""
    QQ = offset(P, out); QI = offset(P, out - 0.24); QC = offset(P, out - 0.19)   # tinted cap 5 cm wide
    E_ = edges(P)
    for i in range(len(P)):
        a0, b0, u, L_, n = E_[i]
        def at_(t, d): return (a0[0] + u[0] * t + n[0] * d, a0[1] + u[1] * t + n[1] * d)
        spans = [(None, None)] if not (gaps and i in gaps) else [(None, gaps[i][0]), (gaps[i][1], None)]
        for k, (t0, t1) in enumerate(spans):
            def pts(Q, d):
                pa = Q[i] if t0 is None else at_(t0, d); pb = Q[(i + 1) % len(Q)] if t1 is None else at_(t1, d); return pa, pb
            a, b = pts(QQ, out); ai, bi = pts(QI, out - 0.24); ci, cj = pts(QC, out - 0.19)
            prism(f"{nm}{i}_{k}", [ai, bi, b, a], y0, y0 + hh, "Facade")
            prism(f"{nm}_cap{i}_{k}", [ai, bi, cj, ci], y0 + hh, y0 + hh + 0.04, tint)
            prism(f"{nm}_flash{i}_{k}", [ci, cj, b, a], y0 + hh, y0 + hh + 0.03, "Metal")
def glacis_skirt(P, E, door, glacis, tint):
    """battered armour round the base: out metres proud at the ground, back to the wall at top; open at the door. The slice up to
    the ground-floor line stays in FacadeLower, the rest goes to FacadeUpper"""
    global GROUP
    top, out = glacis; n_ = len(P); din = WT + 0.03
    def d_at(y): return din + 0.02 + out * (1 - y / top)
    OFF = {}
    def off(d):
        if d not in OFF: OFF[d] = offset(P, d)
        return OFF[d]
    for y0, y1, g in ((0.0, F + 0.96, "FacadeLower"), (F + 0.96, top, "FacadeLower")):   # all of it stays (<= 3 m): no lip on open
        GROUP = g
        for i, (a, b, u, L_, n) in enumerate(E):
            segs = [(0.0, L_)] if i != door[0] else [(0.0, door[1] - 1.75), (door[1] + 1.75, L_)]
            for t0, t1 in segs:
                pts = []
                for d, y in ((din, y0), (din, y1), (d_at(y0), y0), (d_at(y1), y1)):
                    for tt in (t0, t1):
                        if tt <= 1e-6: x, z = off(d)[i]
                        elif tt >= L_ - 1e-6: x, z = off(d)[(i + 1) % n_]
                        else: x, z = a[0] + u[0] * tt + n[0] * d, a[1] + u[1] * tt + n[1] * d
                        pts.append((x, y, z))
                H(f"glacis{i}_{t0:.1f}_{g}", pts, "FacadeLow")
    GROUP = "FacadeLower"
    for i, (a, b, u, L_, n) in enumerate(E):   # a red line where the armour meets the wall
        segs = [(0.0, L_)] if i != door[0] else [(0.0, door[1] - 1.75), (door[1] + 1.75, L_)]
        for t0, t1 in segs: strip(f"glacis_line{i}_{t0:.1f}", a, u, (-n[0], -n[1]), t0, t1, -din, -din - 0.04, top, top + 0.05, tint)
RY = EXT_H + 0.18   # roof top

def skew_panel(name, a, u, ni, t0, t1, d0, d1, y0, y1, m, rot=0.0, bulge=0.0):
    """a proud wall panel knocked out of true: rotated by rot (radians) in the wall plane, one corner pushed out by bulge (a dent's rim)"""
    tc, yc = (t0 + t1) / 2, (y0 + y1) / 2; pts = []
    for tt, yy in ((t0, y0), (t1, y0), (t1, y1), (t0, y1)):
        dt, dy = tt - tc, yy - yc; tr, yr = tc + dt * math.cos(rot) - dy * math.sin(rot), yc + dt * math.sin(rot) + dy * math.cos(rot)
        for d in (d0, d1 - (bulge if (tt, yy) == (t1, y1) else 0.0)):
            pts.append((a[0] + u[0] * tr + ni[0] * d, yr, a[1] + u[1] * tr + ni[1] * d))
    return H(name, pts, m)
def wpt(a, u, ni, t, d, y): return (a[0] + u[0] * t + ni[0] * d, y, a[1] + u[1] * t + ni[1] * d)
def weather(P, E, door, tint, shutter, FO, sw, rnd, seed, glacis=None, back=None):
    """the wear and the sci-fi clutter: stencils and chevrons at the door, warning lamps, armour plates on the ground band, patch
    panels, one panel knocked askew, a pipe run up the longest side wall, a heat-sink unit with fins and a grille on the back wall"""
    global GROUP
    DU, DL = FO - 0.012, -WT - 0.072          # decal planes just proud of the upper and the ground band
    di, dt = door; a, b, u, L_, n = E[di]; ni = (-n[0], -n[1])
    GROUP = "FacadeLower"
    G0 = glacis[0] if glacis else 0.0
    for s_ in (-1, 1):
        decal(f"wx_chev{s_}", a, u, ni, dt + s_ * 1.13, F + 0.55, 0.2, 0.7, 4, DL, sub=(0.15, 0.05, 0.45, 0.95))
        if not glacis: decal(f"wx_splash{s_}", a, u, ni, dt + s_ * 1.7, F + 0.3, 1.1, 0.5, 11, DL, sub=(0.0, 0.0, 1.0, 0.55))
    GROUP = "FacadeUpper"
    for s_ in (-1, 1):   # amber warning lamps either side of the door, under little hoods
        strip(f"wx_lamp{s_}", a, u, ni, dt + s_ * 1.3 - 0.07, dt + s_ * 1.3 + 0.07, FO, FO - 0.09, F + 2.02, F + 2.2, "LampA")
        strip(f"wx_hood{s_}", a, u, ni, dt + s_ * 1.3 - 0.11, dt + s_ * 1.3 + 0.11, FO, FO - 0.14, F + 2.2, F + 2.25, "SteelLo")
    decal("wx_auth", a, u, ni, dt - 1.5, F + 1.65, 0.62, 0.62, 0, DU)
    tu = dt + sw + 0.75 if dt + sw + 1.2 < L_ - 0.4 else (dt - sw - 0.75 if dt - sw - 1.2 > 0.4 else None)
    if tu is not None: decal("wx_unit", a, u, ni, tu, EXT_H - 0.5, 1.1, 0.55, 1 + seed % 3, DU, sub=(0.0, 0.25, 1.0, 0.75))
    # per wall: armour plates on the ground band (one dented), patch panels above the windows
    dented = False
    for i, (a, b, u, L_, n) in enumerate(E):
        ni = (-n[0], -n[1]); npl = max(1, int(round(L_ / 3.5)))
        if L_ < 2.5: continue
        skip = []
        if i == di: skip += [(dt - 2.2, dt + 2.2)] + ([(tu - 0.7, tu + 0.7)] if tu is not None else [])
        if shutter and i == shutter[0]: skip.append((shutter[1] - 0.3, shutter[2] + 0.3))
        GROUP = "FacadeLower"
        for k in range(npl):
            t0 = k * L_ / npl + 0.35; t1 = (k + 1) * L_ / npl - 0.35; tw = 1.05
            if (i + k) % 2 or glacis: continue
            for q in range(int((t1 - t0) / (tw + 0.12))):
                pa_ = t0 + q * (tw + 0.12); pb_ = pa_ + tw
                if any(not (pb_ < s0 or pa_ > s1) for s0, s1 in skip): continue
                if not dented and q == 1: skew_panel(f"wx_arm{i}{k}{q}", a, u, ni, pa_, pb_, -WT - 0.06, -WT - 0.1, F + 0.1, F + 0.78, "FacadeLow", 0.035, 0.05); dented = True
                else: strip(f"wx_arm{i}{k}{q}", a, u, ni, pa_, pb_, -WT - 0.06, -WT - 0.1, F + 0.1, F + 0.78, "FacadeLow")
        GROUP = "FacadeUpper"
        for k in range(npl):
            tc = (k + 0.5) * L_ / npl + rnd.uniform(-0.6, 0.6)
            if any(not (tc + 0.5 < s0 or tc - 0.5 > s1) for s0, s1 in skip) or rnd.random() < 0.45: continue
            decal(f"wx_patch{i}{k}", a, u, ni, tc, min(F + 3.15, EXT_H - 0.55), 0.85, 0.6, 7, DU)
    # the longest plain side wall: a pipe run from the ground over the parapet onto the roof, brackets, rust under them, a junction box
    side = [i for i, e in enumerate(E) if i != di and not (shutter and i == shutter[0]) and abs(e[4][1]) < 0.9 and e[3] > 3]
    side = side or [i for i in range(len(E)) if i != di]
    i = max(side, key=lambda k: E[k][3]); a, b, u, L_, n = E[i]; ni = (-n[0], -n[1])
    npl_ = max(1, int(round(L_ / 3.5))); tp = (L_ / npl_ - 0.11) if npl_ > 1 else 0.45; yt = EXT_H + 0.66   # the pipes straddle a pilaster
    for q, (r, dd) in enumerate(((0.065, FO - 0.14), (0.042, FO - 0.12))):
        x = tp + q * 0.22
        C(f"wx_pipe{q}", wpt(a, u, ni, x, dd, max(F + 0.05, G0 - 0.1)), wpt(a, u, ni, x, dd, yt), r, "SteelLo" if q == 0 else "Metal", 6)
        C(f"wx_pipeover{q}", wpt(a, u, ni, x, dd, yt), wpt(a, u, ni, x, -WT + 0.6, yt), r, "SteelLo" if q == 0 else "Metal", 6)
        C(f"wx_pipedown{q}", wpt(a, u, ni, x, -WT + 0.6, yt), wpt(a, u, ni, x, -WT + 0.6, EXT_H + 0.18), r, "SteelLo" if q == 0 else "Metal", 6)
    for k, by in enumerate((F + 1.0, F + 2.2, EXT_H - 0.4)):
        if by < G0 + 0.2: continue
        strip(f"wx_brk{k}", a, u, ni, tp - 0.12, tp + 0.34, FO, FO - 0.2, by - 0.04, by + 0.04, "Metal")
        decal(f"wx_rust{k}", a, u, ni, tp + 0.11, by - 0.32, 0.45, 0.55, 6, DU if by > F + 1.0 else DL, sub=(0.2, 0.05, 0.8, 1.0))
    xr = min(tp + 2.4, L_ - 0.6); yc_ = (F + 2.75 + EXT_H - 0.16) / 2   # a conduit above the windows to a junction box with its HV stencil
    C("wx_conduit", wpt(a, u, ni, tp + 0.22, FO - 0.08, yc_), wpt(a, u, ni, xr, FO - 0.08, yc_), 0.03, "Metal", 5)
    strip("wx_jbox", a, u, ni, xr - 0.3, xr + 0.3, FO, FO - 0.18, yc_ - 0.3, yc_ + 0.3, "Pillar")
    decal("wx_hv", a, u, ni, xr, yc_, 0.44, 0.44, 8, FO - 0.186)
    if not glacis: decal("wx_nostep", a, u, ni, tp + 0.11, F + 0.55, 0.7, 0.2, 10, DL, sub=(0.05, 0.4, 0.95, 0.62))
    if glacis: GROUP = "FacadeUpper"; return
    # the back wall: a heat-sink unit with cooling fins, a grille above it, cables up to the roof
    i, tc = back; a, b, u, L_, n = E[i]; ni = (-n[0], -n[1]); hw = 0.85; y0, y1 = F + 1.55, F + 2.55
    strip("wx_hs", a, u, ni, tc - hw, tc + hw, FO, FO - 0.16, y0, y1, "SteelLo")
    for k in range(10):
        t = tc - hw + 0.08 + k * (2 * hw - 0.16) / 9
        strip(f"wx_fin{k}", a, u, ni, t - 0.018, t + 0.018, FO - 0.16, FO - 0.36, y0 + 0.06, y1 - 0.06, "Metal")
    decal("wx_hs_rust", a, u, ni, tc - 0.3, y0 - 0.32, 0.5, 0.6, 6, DU, sub=(0.2, 0.05, 0.8, 1.0))
    decal("wx_grille", a, u, ni, tc + hw + 0.55, F + 2.95, 0.6, 0.6, 5, DU)
    decal("wx_grille2", a, u, ni, tc - hw - 0.55, F + 2.95, 0.6, 0.6, 5, DU)
    for q in range(3):
        x = tc - 0.25 + q * 0.12
        C(f"wx_cab{q}", wpt(a, u, ni, x, FO - 0.08, y1), wpt(a, u, ni, x, FO - 0.08, EXT_H + 0.6), 0.025, "Cable", 4)
        C(f"wx_cabover{q}", wpt(a, u, ni, x, FO - 0.08, EXT_H + 0.6), wpt(a, u, ni, x + 0.3, -WT + 0.9, RY + 0.04), 0.025, "Cable", 4)
    GROUP = "FacadeUpper"
def weather_roof(P, E, rnd):
    """an antenna cluster in a roof corner, a cable bundle from it across the membrane to a junction box, roof hatches"""
    global GROUP
    GROUP = "Roof"
    QI = offset(P, WT - 0.6); k = min(range(len(QI)), key=lambda j: QI[j][0] - QI[j][1])   # the back-left-most corner
    cx, cz = QI[k]
    for q, (dx, dz, hh, r) in enumerate(((0, 0, 2.1, 0.03), (0.35, 0.1, 1.4, 0.025), (0.1, 0.38, 1.0, 0.04))):
        C(f"wx_ant{q}", (cx + dx, RY, cz + dz), (cx + dx, RY + hh, cz + dz), r, "Metal", 4)
    C("wx_ant_x", (cx - 0.3, RY + 1.7, cz), (cx + 0.3, RY + 1.7, cz), 0.015, "Metal", 4)
    B("wx_ant_tip", cx - 0.05, cx + 0.05, RY + 2.1, RY + 2.18, cz - 0.05, cz + 0.05, "LampR")
    B("wx_ant_box", cx - 0.25, cx + 0.25, RY, RY + 0.35, cz + 0.55, cz + 0.95, "SteelLo")
    ex, ez = cx * 0.35, cz * 0.35
    for q in range(3):
        o = (q - 1) * 0.07
        C(f"wx_bundle{q}", (cx, RY + 0.05 + q * 0.02, cz + 0.75 + o), (ex, RY + 0.05 + q * 0.02, ez + o), 0.03, "Cable", 4)
    B("wx_jb_roof", ex - 0.3, ex + 0.3, RY, RY + 0.4, ez - 0.25, ez + 0.25, "Pillar")
    B("wx_jb_lid", ex - 0.25, ex + 0.25, RY + 0.4, RY + 0.42, ez - 0.2, ez + 0.2, "Hazard", only="top")

# ================= massing helpers for the exterior-only upper storeys (groups Upper / Roof)
def rect(x0, x1, z0, z1): return [(x0, z0), (x1, z0), (x1, z1), (x0, z1)]
def block(name, Q, y0, y1, m="Facade", band=None, band_y=None):
    """an extruded storey on outline Q (sides + top), with an optional proud horizontal band (brass or tint) near its top"""
    o = extrude_poly(name, Q, y0, y1, m)
    if band: extrude_poly(name + "_band", offset(Q, 0.05), (band_y or y1 - 0.4), (band_y or y1 - 0.4) + 0.14, band)
    return o
def glazing(name, Q, y0, y1, step=1.2, m="Window", edges_=None, frame="Pillar"):
    """a continuous window band on the faces of Q: glass quads just proud of the wall, mullions every step, a frame head and sill"""
    for i, (a, b, u, L_, n) in enumerate(edges(Q)):
        if edges_ is not None and i not in edges_: continue
        ni = (-n[0], -n[1]); quad(f"{name}{i}", a, u, ni, 0.25, L_ - 0.25, -0.012, y0, y1, m)
        strip(f"{name}_head{i}", a, u, ni, 0.15, L_ - 0.15, 0.0, -0.1, y1, y1 + 0.1, frame)
        strip(f"{name}_sill{i}", a, u, ni, 0.15, L_ - 0.15, 0.0, -0.12, y0 - 0.1, y0, frame)
        nm_ = max(1, int((L_ - 0.5) / step))
        for k in range(1, nm_): t = 0.25 + k * (L_ - 0.5) / nm_; quad(f"{name}_mul{i}{k}", a, u, ni, t - 0.04, t + 0.04, -0.02, y0, y1, frame)
def railing(name, Q, y, h=1.0, step=1.5, m="Metal"):
    for i, (a, b, u, L_, n) in enumerate(edges(Q)):
        C(f"{name}_top{i}", (a[0], y + h, a[1]), (b[0], y + h, b[1]), 0.035, m, 4)
        C(f"{name}_mid{i}", (a[0], y + h * 0.5, a[1]), (b[0], y + h * 0.5, b[1]), 0.02, m, 4)
        for k in range(int(L_ / step) + 1):
            p = (a[0] + u[0] * k * L_ / max(1, int(L_ / step)), a[1] + u[1] * k * L_ / max(1, int(L_ / step)))
            C(f"{name}_post{i}{k}", (p[0], y, p[1]), (p[0], y + h, p[1]), 0.03, m, 4)
def ladder(name, p0, along, y0, y1, out, m="Metal"):
    """a wall ladder: two rails, rungs every 0.35, standing out from the wall by out (a 2D unit vector away from it)"""
    px, pz = p0; ox, oz = out
    for s_ in (-0.25, 0.25):
        x, z = px + along[0] * s_ + ox * 0.18, pz + along[1] * s_ + oz * 0.18
        C(f"{name}_rail{s_}", (x, y0, z), (x, y1 + 0.9, z), 0.03, m, 4)
    for k in range(int((y1 - y0) / 0.35)):
        y = y0 + 0.3 + k * 0.35
        C(f"{name}_rung{k}", (px - along[0] * 0.25 + ox * 0.18, y, pz - along[1] * 0.25 + oz * 0.18), (px + along[0] * 0.25 + ox * 0.18, y, pz + along[1] * 0.25 + oz * 0.18), 0.018, m, 4)
def searchlight(name, x, y, z, dx, dz, tilt=-0.35):
    """a yoked searchlight on a pedestal, aimed out along (dx, dz) and down by tilt"""
    L_ = math.hypot(dx, dz); dx, dz = dx / L_, dz / L_; dy = tilt
    C(f"{name}_ped", (x, y, z), (x, y + 0.35, z), 0.1, "SteelLo", 6)
    c0 = (x - dx * 0.25, y + 0.55 - dy * 0.25, z - dz * 0.25); c1 = (x + dx * 0.3, y + 0.55 + dy * 0.3, z + dz * 0.3)
    C(f"{name}_body", c0, c1, 0.2, "WallDark", 10)
    C(f"{name}_lens", c1, (c1[0] + dx * 0.03, c1[1] + dy * 0.03, c1[2] + dz * 0.03), 0.17, "Lamp", 10)
    C(f"{name}_yoke", (x - dz * 0.24, y + 0.35, z + dx * 0.24), (x + dz * 0.24, y + 0.35, z - dx * 0.24), 0.03, "Metal", 4)
def flat_decal(name, x, z, w, d, y, cell, rot=0.0, sub=(0, 0, 1, 1)):
    """a decal lying on a floor or roof (oil stains, soot, hazard paint), rotated by rot about y"""
    bm = bmesh.new(); cs, sn = math.cos(rot), math.sin(rot); vs = []; uvs = []
    cu, cv = 0.5 + (cell % 4) * 0.125, 0.5 - (cell // 4 + 1) * 0.125
    for fu, fv in ((0, 0), (1, 0), (1, 1), (0, 1)):
        lx, lz = (fu - 0.5) * w, (0.5 - fv) * d
        vs.append(bm.verts.new((x + lx * cs - lz * sn, -(z + lx * sn + lz * cs), y)))
        uvs.append((cu + 0.125 * (sub[0] + (sub[2] - sub[0]) * fu), cv + 0.125 * (sub[1] + (sub[3] - sub[1]) * fv)))
    f = bm.faces.new(vs); lay = bm.loops.layers.uv.new("UVMap")
    for l, uv in zip(f.loops, uvs): l[lay].uv = uv
    f.normal_update()
    if f.normal.z < 0: f.normal_flip()
    return link(bm, name, "Decal")
def tone(n, k):   # per-building skin shade (the atlas times k)
    M[n].node_tree.nodes["Mix"].inputs[7].default_value = (*k, 1)

def matte_metals():   # the page has no environment map: metals render near-black, so the exterior's go mostly dielectric and lighter
    for n, col, mt, r in (("Metal", (0.55, 0.57, 0.6), 0.3, 0.45), ("Brass", (0.72, 0.52, 0.22), 0.3, 0.4), ("BrassDk", (0.46, 0.33, 0.14), 0.3, 0.5),
                          ("Pillar", (0.2, 0.23, 0.27), 0.25, 0.5), ("SteelLo", (0.09, 0.095, 0.105), 0.25, 0.55)):
        b = M[n].node_tree.nodes["Principled BSDF"]; b.inputs["Base Color"].default_value = (*col, 1); b.inputs["Metallic"].default_value = mt; b.inputs["Roughness"].default_value = r
matte_metals()   # interiors too: the page has no environment map
mat("RoofPale", (0.62, 0.62, 0.58), 0.0, 0.7)
mat("TrimLine", (0.4, 0.4, 0.4), 0.0, 0.55)   # painted trim lines (sills, ground band): coloured per building, not tinted by the page
TRIM_COL = {"RoomTint": (0.62, 0.42, 0.16), "SentinelTint": (0.5, 0.07, 0.06), "MechanicTint": (0.16, 0.42, 0.2)}
def wall_poly(name, a, u, ni, d, pts, m):
    """one face on a wall plane: pts = (t along the wall, y); d inward (negative = outside)"""
    bm = bmesh.new(); vs = [bm.verts.new((a[0] + u[0] * t + ni[0] * d, -(a[1] + u[1] * t + ni[1] * d), y)) for t, y in pts]
    f = bm.faces.new(vs); f.normal_update()
    if f.normal.x * -ni[0] + f.normal.y * ni[1] < 0: f.normal_flip()
    return link(bm, name, m)
mat("Paint", (0.85, 0.84, 0.8), 0.0, 0.6)
def poly(name, pts, m):
    """one flat face through three.js points (skylights on slopes), turned to face up"""
    bm = bmesh.new(); f = bm.faces.new([bm.verts.new((p[0], -p[2], p[1])) for p in pts]); f.normal_update()
    if f.normal.z < 0: f.normal_flip()
    return link(bm, name, m)

# ================= self-check: every stand point clear of the blocked rectangles at the droid's radius, reachable from outside the door,
# inside the outline. trail: for the sentinel, the tentacles trail behind its centre; that point must be clear too.
def rs(L): return [[k, round(x, 3), round(z, 3), round(r, 4), c, s] for k, x, z, r, c, s in L]
def run_checks(layout, P, door_xz, who, r, points, skips=None, trail=0.0, r_pts=None, reach_win=None, flood_skip=()):
    reach_win = reach_win or {}
    walls = layout["walls"]; skips = skips or {}; r_pts = r_pts or {}
    xs = [p[0] for p in P]; zs = [p[1] for p in P]; X0, X1, Z0, Z1 = min(xs) - 1.5, max(xs) + 1.5, min(zs) - 1.5, max(zs) + 1.5
    def clear(x, z, rr, skip=()):
        for i, (x0, x1, z0, z1) in enumerate(walls):
            if i in skip: continue
            dx = max(x0 - x, 0, x - x1); dz = max(z0 - z, 0, z - z1)
            if dx * dx + dz * dz < rr * rr - 1e-6: return False
        return True
    G = 0.1; nx, nz = int((X1 - X0) / G), int((Z1 - Z0) / G)
    def cell(x, z): return (int((x - X0) / G), int((z - Z0) / G))
    free = {}
    def isfree(q):
        if q not in free: free[q] = clear(X0 + (q[0] + 0.5) * G, Z0 + (q[1] + 0.5) * G, r, flood_skip)
        return free[q]
    start = cell(door_xz[0], door_xz[1] + 1.0); seen = {start}; st = [start]
    while st:
        i, j = st.pop()
        for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            q = (i + a, j + b)
            if 0 <= q[0] < nx and 0 <= q[1] < nz and q not in seen and isfree(q): seen.add(q); st.append(q)
    fails = 0
    for k, (x, z, ry) in points.items():
        sk = skips.get(k, ()); rr = r_pts.get(k, r)
        ok_c = clear(x, z, rr, sk); ok_t = True
        if trail:   # facing (sin ry, cos ry); the tentacles trail the other way
            tx, tz = x - trail * math.sin(ry), z - trail * math.cos(ry); ok_t = clear(tx, tz, r, sk) and inside_poly(P, tx, tz)
        ci, cj = cell(x, z)
        w_ = reach_win.get(k, 3); ok_r = any((ci + a, cj + b) in seen for a in range(-w_, w_ + 1) for b in range(-w_, w_ + 1))
        ok_in = inside_poly(P, x, z)
        ok = ok_c and ok_t and ok_r and ok_in; fails += 0 if ok else 1
        print("CHECK", who, k, "ok" if ok else f"FAIL clear={ok_c} trail={ok_t} reach={ok_r} inside={ok_in}")
    print("CHECKS FAILED", fails)
    return fails
def rect_index(walls, x0, z0): return [i for i, r in enumerate(walls) if abs(r[0] - round(x0, 3)) < 1e-3 and abs(r[2] - round(z0, 3)) < 1e-3][0]

def pod(i, px, pz, mx, mz, st):
    C(f"pod_plate{i}", (px, F, pz), (px, F + 0.03, pz), 1.0, "Pillar", 32)
    C(f"pod_core{i}", (px, F, pz), (px, F + 0.035, pz), 0.5, "SteelLo", 24)
    ring(f"pod_coil_a{i}", px, pz, 0.86, 0.94, F + 0.032, st)
    ring(f"pod_coil_b{i}", px, pz, 0.52, 0.56, F + 0.037, st)
    for a in range(8):
        ang = a * math.pi / 4; cx_, cz_ = px + 0.72 * math.cos(ang), pz + 0.72 * math.sin(ang)
        B(f"pod_tick{i}{a}", cx_ - 0.035, cx_ + 0.035, F + 0.03, F + 0.036, cz_ - 0.035, cz_ + 0.035, "Brass", only="top")
    C(f"pod_mast{i}", (mx, F, mz), (mx, F + 2.45, mz), 0.08, "Pillar", 10)
    C(f"pod_mast_foot{i}", (mx, F, mz), (mx, F + 0.12, mz), 0.18, "Brass", 12)
    B(f"pod_mast_led{i}", mx + 0.07, mx + 0.085, F + 1.2, F + 2.1, mz - 0.02, mz + 0.02, st)
    C(f"pod_arm{i}", (mx, F + 2.4, mz), (px, F + 2.4, pz), 0.05, "Brass", 8)
    C(f"pod_head{i}", (px, F + 2.44, pz), (px, F + 2.24, pz), 0.22, "SteelLo", 16)
    ring(f"pod_head_ring{i}", px, pz, 0.11, 0.19, F + 2.235, st)

FAILS = 0; GROUP = "Base"
if BLD == "planner_hq":
    # ---- PLANNER HQ: a T. The command hall across the back (20 x 7 m: window band, FLAG-1, FLEET STATUS panels, helm, telegraphs,
    # chart bench, pod) and the war-room stem toward the door (11 x 7 m: war table with its liaison consoles, ensigns).
    W, D = 10.0, 7.0                       # half extents of the bounding box (origin = its centre on the floor)
    STEM = 5.5
    P = [(-W, -D), (W, -D), (W, 0.0), (STEM, 0.0), (STEM, D), (-STEM, D), (-STEM, 0.0), (-W, 0.0)]
    DOOR = (4, STEM)                       # edge 4 runs (5.5, 7) -> (-5.5, 7): the door at x = 0
    WIN_X = 3.4; ws = WIN_X / 6.3
    WIN_Y0, WIN_Y1 = 1.15, 2.35
    PANEL_X = [-7.9, -5.0, 5.0, 7.9]; PANEL_HW = 1.25
    WATCH_Z = -D + 3.6
    HELM = (-1.6, -D + 2.4)
    TELES = [(-4.0, -D + 2.4), (4.0, -D + 2.4)]
    TABLE = (0.0, 3.0); TABLE_R = 2.2
    BENCH = (7.6, -1.8); BENCH_HX, BENCH_HZ = 0.30, 0.60   # chart bench 0.60 (x) by 1.20 (z), the planner on its -x side
    STANDOFF = 0.37
    POD = (-7.2, -2.0); MAST = (-7.2, -0.3)
    CONSOLES = [(-1.9, TABLE[1] - 3.9, 0, 1), (-3.9, TABLE[1], 1, 0), (3.9, TABLE[1], -1, 0), (1.9, TABLE[1] - 3.9, 0, 1)]   # NW, W, E, NE (the door is south)
    DESKS = []
    LIGHTS = [(-8.6, -D + 2.4), (8.6, -D + 2.4)]
    FIRE = (W, -2.4); COMMS = [(-W, -2.4)]
    DRAWERS = (-STEM, 4.4, 6.4); FLAGS = (STEM, 4.4, 6.0)
    ENSIGNS = [(-3.2, D - 0.6), (3.2, D - 0.6)]   # flags swing in toward the door, clear of the lockers
    if EXT:
        # HQ: the T-shaped hall (one storey), a stepped command tower rising over the back of the command hall to a slanted-glass bridge
        # with a cantilevered observation deck; the war-room stem stays low under a roof terrace and skylight; a column-fronted entrance
        tone("RoofTop", (1.3, 1.3, 1.25))   # a pale HQ roof
        exterior(P, DOOR, "RoomTint", "FLAG-1", win_edges=[0, 1, 3, 4, 5, 6, 7], h=4.2, seed=1, canopy="columns", back_frac=0.86, parapet_gaps={2: (3.25, 4.15)})
        GROUP = "Roof"
        for k, x in enumerate((-8.4, -6.6, 5.6)): B(f"hvac{k}", x, x + 1.4, RY, RY + 0.8, -2.6, -1.4, "SteelLo")
        B("skylight", -2.6, 2.6, RY, RY + 0.35, 1.0, 5.0, "Window")
        B("skylight_rim", -2.75, 2.75, RY, RY + 0.25, 0.85, 5.15, "RoomTint")
        B("terrace", -5.0, 5.0, RY, RY + 0.05, 0.5, 6.8, "Pillar")
        railing("terrace_rail", rect(-4.9, 4.9, 0.6, 6.7), RY + 0.05, 0.95, 1.6, "Brass")
        for k, x in enumerate((-3.8, 3.8)): B(f"terrace_bench{k}", x - 0.25, x + 0.25, RY, RY + 0.45, 2.0, 4.0, "BrassDk")
        GROUP = "Upper"
        T2 = rect(-4.4, 4.4, -7.38, -2.2); Y2 = 7.9
        block("tower2", T2, RY, Y2, "Facade", band="Brass", band_y=Y2 - 0.55)
        glazing("tower2_win", T2, 5.3, 6.7, 1.1)
        for i, (a, b, u, L_, n) in enumerate(edges(T2)):   # vertical fins (brise-soleil) on every second mullion line
            nm_ = max(1, int((L_ - 0.5) / 1.1))
            for k in range(0, nm_ + 1, 2):
                t = 0.25 + k * (L_ - 0.5) / nm_; strip(f"t2_fin{i}{k}", a, u, (-n[0], -n[1]), t - 0.07, t + 0.07, 0.0, -0.32, RY + 0.3, Y2 - 0.7, "FacadeLow")
        parapet_ring(T2, Y2, 0.3, "RoomTint", out=0.0, nm="t2_par")
        T3 = rect(-3.0, 3.0, -6.6, -3.2); Y3 = 10.3
        block("tower3", T3, Y2, Y3, "Facade", band="Brass", band_y=Y3 - 0.5)
        glazing("tower3_win", T3, 8.4, 9.4, 1.0, edges_=[0, 1, 3])
        B("tower_sign", -2.5, 2.5, 8.35, 9.75, -3.2, -3.1, "SignTint")
        B("tower_sign_rim", -2.58, 2.58, 8.28, 9.82, -3.2, -3.13, "Brass")
        T("tower_sign_text", "FLAG-1", 0.0, 8.35 + (1.4 - 0.73 * 1.04) / 2, -3.09, 1.04, "Black", "CENTER")
        # the observation deck: a slab cantilevered round the bridge, tinted edge, brass railing
        DK = rect(-4.7, 4.7, -7.8, -1.6)
        extrude_poly("deck", DK, Y3, Y3 + 0.25, "Pillar")
        extrude_poly("deck_edge", offset(DK, 0.03), Y3 + 0.06, Y3 + 0.16, "RoomTint")
        railing("deck_rail", rect(-4.6, 4.6, -7.7, -1.7), Y3 + 0.25, 1.0, 1.55, "Brass")
        # the bridge: glass sloping outward all round (control-tower style), mullions on the slope, an overhanging brass-edged roof
        YC0, YC1, XP = Y3 + 0.25, Y3 + 2.0, 0.55
        TB = rect(-3.0, 3.0, -6.6, -3.2); TT = offset(TB, XP)
        H("bridge_glass", [(x, YC0, z) for x, z in TB] + [(x, YC1, z) for x, z in TT], "Window")
        for i, (a, b, u, L_, n) in enumerate(edges(TB)):
            nm_ = int(L_ / 1.4)
            for k in range(nm_ + 1):
                t = k * L_ / nm_; p0 = (a[0] + u[0] * t + n[0] * 0.03, a[1] + u[1] * t + n[1] * 0.03)
                sc = 1 + 2 * XP / L_; tt = (t - L_ / 2) * sc + L_ / 2
                p1 = (a[0] + u[0] * tt + n[0] * (XP + 0.03), a[1] + u[1] * tt + n[1] * (XP + 0.03))
                C(f"bridge_mul{i}{k}", (p0[0], YC0, p0[1]), (p1[0], YC1, p1[1]), 0.045, "Pillar", 4)
        RF = offset(TT, 0.4)
        extrude_poly("bridge_roof", RF, YC1, YC1 + 0.35, "RoofPale")
        extrude_poly("bridge_roof_brass", offset(RF, 0.04), YC1 + 0.05, YC1 + 0.16, "Brass")
        YR = YC1 + 0.35
        # on top: the flag mast, a radar bar and whip antennas
        C("flagpole", (-3.4, YR, -2.6), (-3.4, YR + 4.6, -2.6), 0.06, "Metal", 8)
        H("flag", [(-3.4, YR + 4.5, -2.6), (-3.4, YR + 3.5, -2.6), (-1.8, YR + 4.45, -2.6), (-1.8, YR + 3.6, -2.6), (-3.4, YR + 4.5, -2.58)], "Seat0")
        S("flag_truck", -3.4, YR + 4.65, -2.6, 0.09, "Brass", 1)
        C("radar_mast", (2.9, YR, -6.7), (2.9, YR + 1.3, -6.7), 0.1, "Metal", 8)
        B("radar_bar", 1.6, 4.2, YR + 1.3, YR + 1.48, -6.85, -6.55, "Pillar")
        B("radar_face", 1.65, 4.15, YR + 1.32, YR + 1.46, -6.55, -6.52, "RoomTint", only="front")
        # a helipad marking on the pale bridge roof: a yellow ring and a white H
        hx, hz = -0.5, -4.9
        ring("helipad", hx, hz, 2.0, 2.2, YR + 0.006, "Hazard", 32)
        for k, (x0, x1, z0, z1) in enumerate(((-0.75, -0.4, -0.95, 0.95), (0.4, 0.75, -0.95, 0.95), (-0.4, 0.4, -0.16, 0.16))):
            flat(f"helipad_h{k}", [(hx + x0, hz + z0), (hx + x1, hz + z0), (hx + x1, hz + z1), (hx + x0, hz + z1)], YR + 0.006, "Paint")
        for k, (x, z, hh) in enumerate(((3.2, -7.1, 3.0), (2.6, -7.2, 2.2), (-3.3, -7.1, 2.6))):
            C(f"whip{k}", (x, YR, z), (x, YR + hh, z), 0.025, "Metal", 4)
        S("whip_lamp", 3.2, YR + 3.05, -7.1, 0.08, "LampR", 1)
        # an outside stair up the east wing's front wall to the hall roof
        GROUP = "FacadeUpper"
        # dog-leg at ~37 deg: flight 1 (outer) rises east to a mid landing past the corner, flight 2 (against the wall) rises back west
        GROUP = "FacadeLower"
        ns = 7; rh = RY / 2; xa_, xb_ = 6.75, 9.65; tr = (xb_ - xa_) / ns
        for k in range(ns):
            yt = (k + 1) * rh / ns; B(f"stair1_{k}", xa_ + k * tr, xa_ + (k + 1) * tr, yt - 0.08, yt, 1.48, 2.45, "Metal")
        B("stair_mid", xb_, 10.7, rh - 0.12, rh, 0.42, 2.45, "Metal")
        for x_, z_ in ((10.6, 0.5), (10.6, 2.37), (xb_ + 0.05, 2.37)): C(f"stair_midpost{x_}{z_}", (x_, 0, z_), (x_, rh - 0.12, z_), 0.05, "SteelLo", 4)
        C("stair1_str", (xa_, 0.02, 2.45), (xb_, rh - 0.06, 2.45), 0.05, "SteelLo", 4)
        C("stair1_rail", (xa_, 1.0, 2.47), (xb_, rh + 1.0, 2.47), 0.03, "Brass", 4)
        C("stair_mid_rail", (xb_, rh + 1.0, 2.47), (10.7, rh + 1.0, 2.47), 0.03, "Brass", 4)
        C("stair_mid_rail2", (10.7, rh + 1.0, 2.47), (10.7, rh + 1.0, 0.42), 0.03, "Brass", 4)
        for x_ in (xa_, (xa_ + xb_) / 2, xb_, 10.7): y_ = min(rh, rh * (x_ - xa_) / (xb_ - xa_)); C(f"stair1_post{x_:.1f}", (x_, y_, 2.47), (x_, y_ + 1.0, 2.47), 0.025, "Brass", 4)
        GROUP = "FacadeUpper"
        for k in range(ns):
            yt = rh + (k + 1) * rh / ns; B(f"stair2_{k}", xb_ - (k + 1) * tr, xb_ - k * tr, yt - 0.08, yt, 0.42, 1.42, "Metal")
        C("stair2_str", (xb_, rh, 1.44), (xa_, RY - 0.06, 1.44), 0.05, "SteelLo", 4)
        C("stair2_rail", (xb_, rh + 1.0, 1.46), (xa_, RY + 1.0, 1.46), 0.03, "Brass", 4)
        x1s = xa_
        C("stair_toppost", (6.1, 0, 1.3), (6.1, RY - 0.1, 1.3), 0.05, "SteelLo", 4)
        B("stair_landing", 5.95, x1s, RY - 0.1, RY, 0.42, 1.4, "Metal")
        B("stair_bridge", 5.95, 6.75, RY - 0.02, RY + 0.03, -0.6, 0.42, "Metal")   # over the wall top, through the parapet opening
        for x_ in (5.95, 6.75): C(f"stair_gate{x_}", (x_, RY, 0.4), (x_, RY + 1.0, 0.4), 0.03, "Brass", 4)
        B("roof_hatch", 6.0, 6.7, RY, RY + 0.22, -1.7, -1.0, "SteelLo")
        B("roof_hatch_lid", 6.05, 6.65, RY + 0.22, RY + 0.24, -1.65, -1.05, "Hazard", only="top")
    else:
        bench_front = (BENCH[0] - BENCH_HX, BENCH[1]); bench_n = (-1.0, 0.0)
        WORK = [round(bench_front[0] - STANDOFF, 3), bench_front[1], round(math.pi / 2, 4)]
        R = shell_walls(P, DOOR)
        R.append([-WIN_X - 0.1, WIN_X + 0.1, -D, -D + 0.5])
        for x in PANEL_X: R.append([x - PANEL_HW - 0.05, x + PANEL_HW + 0.05, -D, -D + 0.45])
        R.append([HELM[0] - 0.85, HELM[0] + 0.85, HELM[1] - 0.35, HELM[1] + 0.3])
        for tx, tz in TELES: R.append([tx - 0.35, tx + 0.5, tz - 0.35, tz + 0.35])
        R.append([TABLE[0] - TABLE_R, TABLE[0] + TABLE_R, TABLE[1] - TABLE_R, TABLE[1] + TABLE_R])
        R.append([BENCH[0] - BENCH_HX, BENCH[0] + BENCH_HX + 0.25, BENCH[1] - BENCH_HZ, BENCH[1] + BENCH_HZ]); I_BENCH = len(R) - 1
        R.append([MAST[0] - 0.2, MAST[0] + 0.2, MAST[1] - 0.2, MAST[1] + 0.2])
        for x, z, nx_, nz_ in CONSOLES: R.append([x - (0.3 if nx_ else 0.75), x + (0.3 if nx_ else 0.75), z - (0.75 if nx_ else 0.3), z + (0.75 if nx_ else 0.3)])
        for x, z in LIGHTS: R.append([x - 0.6, x + 0.6, z - 0.6, z + 0.6])
        R.append([W - 1.05, W, FIRE[1] - 1.05, FIRE[1] + 1.05])
        for x, z in COMMS: R.append(sorted([x, x - math.copysign(0.8, x)]) + [z - 1.4, z + 1.4])
        R.append([DRAWERS[0], DRAWERS[0] + 0.65, DRAWERS[1], DRAWERS[2]]); R.append([FLAGS[0] - 0.6, FLAGS[0], FLAGS[1], FLAGS[2]])
        for x, z in ENSIGNS: R.append([x - 0.2, x + 0.2, z - 0.2, z + 0.2])
        WALLS = [[round(v, 3) for v in r] for r in R]
        def face_to(x, z, tx, tz): return math.atan2(tx - x, tz - z)
        SPOTS = rs([
            ["window", 1.4, -D + 1.1, math.pi, "Idle", [8, 16]],
            ["helm", HELM[0], HELM[1] + 1.05, math.pi, "Idle", [6, 12]],
            ["telegraph", TELES[1][0], TELES[1][1] + 1.0, math.pi, "Idle", [5, 10]],
            ["fleetStatus", PANEL_X[1] + 0.2, -D + 1.2, math.pi, "Idle", [6, 12]],
            ["tableE", 2.9, TABLE[1] - 2.0, face_to(2.9, TABLE[1] - 2.0, *TABLE), "Idle", [6, 12]],
            ["tableSW", -2.5, TABLE[1] + 2.7, face_to(-2.5, TABLE[1] + 2.7, *TABLE), "Idle", [6, 12]],
            ["comms", -W + 1.7, COMMS[0][1], -math.pi / 2, "Idle", [5, 10]],
            ["liaison", 1.9, TABLE[1] - 3.0, math.pi, "Idle", [5, 10]]])   # at the fourth (NE) console
        LAYOUT = {"name": BLD, "W": W, "D": D, "F": F, "footprint": [[round(x, 3), round(z, 3)] for x, z in offset(P, WT)],
                  "interior": [list(p) for p in P], "door": [0.0, D], "doorIn": [0.0, D - 1.2], "radius": 0.42,
                  "bench": {"x": round(bench_front[0], 3), "z": round(bench_front[1], 3), "n": list(bench_n), "topY": round(F + 0.9, 3), "size": [1.2, 0.6]},
                  "workMark": WORK, "pod": list(POD), "podMark": [POD[0], POD[1], 0.0], "mast": list(MAST),
                  "spots": SPOTS, "walls": WALLS, "sweepAxis": list(TABLE), "tableR": TABLE_R,
                  "fleetPanels": [[x, round(F + 1.55, 3), round(-D + 0.33, 3), 0.0, 1.0] for x in PANEL_X]}
        pts = {"work": WORK, "pod": [POD[0], POD[1], 0.0], "doorIn": [0.0, D - 1.2, 0.0], **{s[0]: s[1:4] for s in SPOTS}}
        FAILS = run_checks(LAYOUT, P, (0.0, D), "planner", 0.42, pts, skips={"work": (I_BENCH,)})

        shell(P, "RoomTint", "FloorPlanner", DOOR, window=(0, W, WIN_X, WIN_Y0, WIN_Y1))
        B("watch_edge", -W, W, F, F + 0.012, WATCH_Z - 0.05, WATCH_Z + 0.05, "Brass", only="top")
        for k in range(-9, 10, 2): B(f"watch_stud{k}", k - 0.05, k + 0.05, F + 0.012, F + 0.02, WATCH_Z - 0.04, WATCH_Z + 0.04, "BrassDk", only="top")
        rug("rug_table", TABLE[0] - 4.7, TABLE[0] + 4.7, TABLE[1] - 3.2, TABLE[1] + 2.9)
        for k in range(2): B(f"lead{k}", -0.03, 0.03, F + 0.004, F + 0.007, D - 0.7 - k * 0.9 - 0.45, D - 0.7 - k * 0.9, "RoomTint", only="top")
        # ================= the window band: dark glass leaning out at the head, frame, far ships, running lights
        def on_glass(t, inset=0.0):
            """point on the glass plane at height fraction t (0 sill, 1 head): (y, z)"""
            return F + WIN_Y0 + t * (WIN_Y1 - WIN_Y0), -D - 0.05 - t * 0.25 + inset
        y0g, z0g = on_glass(0); y1g, z1g = on_glass(1)
        HOR = 0.4; yhg, zhg = on_glass(HOR)
        for nm, (ya, za, yb, zb) in (("Sea", (y0g, z0g, yhg, zhg)), ("Sky", (yhg, zhg, y1g, z1g))):
            H(f"glass_{nm}", [(-WIN_X, ya, za), (WIN_X, ya, za), (-WIN_X, yb, zb), (WIN_X, yb, zb),
                             (-WIN_X, ya, za - 0.02), (WIN_X, ya, za - 0.02), (-WIN_X, yb, zb - 0.02), (WIN_X, yb, zb - 0.02)], nm)
        ya, za = on_glass(HOR - 0.012, 0.004); yb, zb = on_glass(HOR + 0.012, 0.004)
        H("horizon", [(-WIN_X, ya, za), (WIN_X, ya, za), (-WIN_X, yb, zb), (WIN_X, yb, zb), (-WIN_X, ya, za - 0.004), (WIN_X, yb, zb - 0.004)], "Horizon")
        for j, (xc, w, h) in enumerate(((-4.0 * ws, 2.4 * ws, 0.16), (0.8 * ws, 3.2 * ws, 0.22), (4.4 * ws, 1.5 * ws, 0.12))):
            ya, za = on_glass(HOR - 0.03, 0.012); yb, zb = on_glass(HOR - 0.03 + h / (WIN_Y1 - WIN_Y0), 0.012)
            H(f"far{j}", [(xc - w / 2, ya, za), (xc + w / 2, ya, za), (xc - w / 2 + 0.25, yb, zb), (xc + w / 2 - 0.4, yb, zb),
                          (xc - w / 2, ya, za - 0.005), (xc + w / 2, ya, za - 0.005)], "Black")
            yc, zc = on_glass(HOR - 0.03 + (h + 0.12) / (WIN_Y1 - WIN_Y0), 0.012)
            H(f"far_tower{j}", [(xc - 0.12, yb, zb), (xc + 0.12, yb, zb), (xc - 0.06, yc, zc), (xc + 0.06, yc, zc), (xc, yb, zb - 0.005)], "Black")
            ym, zm = on_glass(HOR - 0.03 + 0.5 * h / (WIN_Y1 - WIN_Y0), 0.02)
            for q, (dx, mm) in enumerate(((-w / 2 + 0.1, "LampR"), (w / 2 - 0.15, "LampG"), (0.0, "Lamp"))):
                yy, zz = (yc, zc + 0.01) if q == 2 else (ym, zm)
                B(f"runlt{j}{q}", xc + dx - 0.04, xc + dx + 0.04, yy - 0.04, yy + 0.04, zz, zz + 0.02, mm, only="front")
        for k, (x, t, mm) in enumerate(((-5.4, 0.47, "Lamp"), (-1.9, 0.43, "LampR"), (3.0, 0.46, "Lamp"), (-4.6, 0.85, "Lamp"), (2.4, 0.9, "Lamp"), (5.6, 0.75, "Lamp"))):
            x = x * ws; yy, zz = on_glass(t, 0.02); B(f"star{k}", x - 0.035, x + 0.035, yy - 0.035, yy + 0.035, zz, zz + 0.02, mm, only="front")
        B("win_sill", -WIN_X - 0.1, WIN_X + 0.1, F + WIN_Y0 - 0.1, F + WIN_Y0 + 0.05, -D - 0.2, -D + 0.08, "Pillar")
        B("win_head", -WIN_X - 0.1, WIN_X + 0.1, F + WIN_Y1 - 0.08, F + WIN_Y1 + 0.06, -D - 0.35, -D + 0.08, "Pillar")
        NM = 4
        for i in range(NM + 1):
            x = -WIN_X + i * (2 * WIN_X / NM); hw = 0.12 if i in (0, NM) else 0.07
            H(f"mull{i}", [(x - hw, y0g, -D + 0.06), (x + hw, y0g, -D + 0.06), (x - hw, y0g, z0g - 0.03), (x + hw, y0g, z0g - 0.03),
                           (x - hw, y1g, -D + 0.06), (x + hw, y1g, -D + 0.06), (x - hw, y1g, z1g - 0.03), (x + hw, y1g, z1g - 0.03)], "Pillar")
            for k in (0, 2):
                t = 0.15 + k * 0.33; yy, zz = on_glass(t, 0.09 + 0.2 * t)
                B(f"mrivet{i}{k}", x - 0.03, x + 0.03, yy - 0.03, yy + 0.03, zz, zz + 0.03, "BrassDk", only="front")
        # the window ledge: a long low console under the glass, brass handrail on stanchions, small instruments
        B("ledge", -WIN_X, WIN_X, 0, F + 0.95, -D, -D + 0.42, "Pillar")
        B("ledge_top", -WIN_X - 0.03, WIN_X + 0.03, F + 0.95, F + 0.99, -D - 0.02, -D + 0.46, "Metal")
        B("ledge_kick", -WIN_X, WIN_X, F, F + 0.12, -D + 0.42, -D + 0.44, "RoomTint", only="front")
        for i in range(-2, 3): B(f"ledge_vent{i}", i * 1.1 - 0.32, i * 1.1 + 0.32, F + 0.35, F + 0.6, -D + 0.42, -D + 0.435, "SteelLo", only="front")
        for i in range(-1, 2): C(f"stanchion{i}", (i * 3.0, F + 0.99, -D + 0.36), (i * 3.0, F + 1.18, -D + 0.36), 0.025, "Brass", 6)
        C("handrail", (-WIN_X + 0.1, F + 1.18, -D + 0.36), (WIN_X - 0.1, F + 1.18, -D + 0.36), 0.035, "Brass", 8)
        for k, x in enumerate((-2.6, -1.3, 0.4, 1.6, 2.8)):
            B(f"ledge_inst{k}", x - 0.3, x + 0.3, F + 0.99, F + 1.1, -D + 0.05, -D + 0.3, "SteelLo")
            B(f"ledge_inst_scr{k}", x - 0.24, x + 0.24, F + 1.1, F + 1.105, -D + 0.08, -D + 0.27, "PlotGlass", only="top")
        C("bell_post", (-3.0, F + 0.99, -D + 0.12), (-3.0, F + 1.8, -D + 0.12), 0.03, "BrassDk", 6)
        C("bell_arm", (-3.0, F + 1.8, -D + 0.12), (-3.0, F + 1.8, -D + 0.42), 0.025, "BrassDk", 6)
        C("bell", (-3.0, F + 1.45, -D + 0.42), (-3.0, F + 1.77, -D + 0.42), 0.16, "Brass", 12, r2=0.07)

        # FLAG-1 / FLEET COMMAND: the crew rooms' sign box above the back wall, on its struts, in brass and amber
        B("sign_box", -3.2, 3.2, 2.85 + F, 3.85 + F, -D - 0.1, -D + 0.25, "SteelLo")
        B("sign_rim", -3.28, 3.28, 2.8 + F, 2.85 + F, -D - 0.1, -D + 0.3, "RoomTint")
        B("sign_rim_top", -3.28, 3.28, 3.85 + F, 3.9 + F, -D - 0.1, -D + 0.3, "RoomTint")
        for sx in (-1, 1):
            B(f"sign_strut{sx}", sx * 2.6 - 0.06, sx * 2.6 + 0.06, 2.6 + F, 2.85 + F, -D - 0.05, -D + 0.1, "Metal")
            B(f"sign_side{sx}", sx * 3.2, sx * 3.28, 2.85 + F, 3.85 + F, -D - 0.1, -D + 0.3, "Brass")
        T("sign_flag", "FLAG-1", -2.95, F + 3.25, -D + 0.255, 0.56, "SignText")
        T("sign_fleet", "FLEET COMMAND", -2.92, F + 2.97, -D + 0.255, 0.21, "SignText")
        B("sign_rule", -2.95, 2.95, F + 3.2, F + 3.215, -D + 0.25, -D + 0.26, "BrassDk", only="front")
        for k in range(3): S(f"sign_led{k}", 2.4 + k * 0.25, F + 3.6, -D + 0.27, 0.06, "Seat0" if k == 0 else "LampG", 0)

        # ================= FLEET STATUS: four big panels on the back wall, one per surrounding fleet
        ROMAN = ["I", "II", "III", "IV"]
        for i, x in enumerate(PANEL_X):
            B(f"fp_cab{i}", x - PANEL_HW, x + PANEL_HW, 0, F + 2.5, -D, -D + 0.3, "Pillar")
            B(f"fp_bez{i}", x - PANEL_HW + 0.08, x + PANEL_HW - 0.08, F + 0.78, F + 2.36, -D + 0.3, -D + 0.32, "Brass", only="front")
            B(f"fp_scr{i}", x - PANEL_HW + 0.16, x + PANEL_HW - 0.16, F + 0.86, F + 2.28, -D + 0.32, -D + 0.33, f"FleetPanel{i}", only="front")
            for k in range(1, 4):   # a display grid over the lit screen
                yy = F + 0.86 + k * 0.355; B(f"fp_gh{i}{k}", x - PANEL_HW + 0.16, x + PANEL_HW - 0.16, yy - 0.012, yy + 0.012, -D + 0.33, -D + 0.335, "SteelLo", only="front")
            for k in range(1, 5):
                xx = x - PANEL_HW + 0.16 + k * (2 * PANEL_HW - 0.32) / 5; B(f"fp_gv{i}{k}", xx - 0.012, xx + 0.012, F + 0.86, F + 2.28, -D + 0.33, -D + 0.335, "SteelLo", only="front")
            # the fleet's ship: a hull outline in the middle of its panel
            H(f"fp_hull{i}", [(x - 0.9, F + 1.45, -D + 0.34), (x + 0.75, F + 1.45, -D + 0.34), (x + 1.0, F + 1.62, -D + 0.34), (x - 1.0, F + 1.62, -D + 0.34), (x - 0.9, F + 1.45, -D + 0.335), (x + 1.0, F + 1.62, -D + 0.335)], "Black")
            H(f"fp_tower{i}", [(x - 0.2, F + 1.62, -D + 0.34), (x + 0.15, F + 1.62, -D + 0.34), (x - 0.1, F + 1.85, -D + 0.34), (x + 0.05, F + 1.85, -D + 0.34), (x, F + 1.62, -D + 0.335)], "Black")
            B(f"fp_plate{i}", x - 0.9, x + 0.9, F + 0.32, F + 0.68, -D + 0.3, -D + 0.33, "SteelLo")
            T(f"fp_label{i}", ROMAN[i], x, F + 0.4, -D + 0.335, 0.26, "SignText", "CENTER")
            for k in range(5): B(f"fp_lamp{i}{k}", x + 0.72 + (k % 2) * 0.2, x + 0.84 + (k % 2) * 0.2, F + 0.36 + (k // 2) * 0.12, F + 0.44 + (k // 2) * 0.12, -D + 0.3, -D + 0.33, ["LampG", "LampA", "LampG", "LampR", "LampG"][(k + i) % 5], only="front")
            B(f"fp_cap{i}", x - PANEL_HW - 0.03, x + PANEL_HW + 0.03, F + 2.5, F + 2.56, -D, -D + 0.33, "RoomTint")
            B(f"fp_kick{i}", x - PANEL_HW, x + PANEL_HW, F, F + 0.1, -D + 0.3, -D + 0.32, f"FleetPanel{i}", only="front")

        # ================= the helm and twin telegraphs at the window
        hx, hz = HELM
        B("helm_foot", hx - 0.38, hx + 0.38, F, F + 0.08, hz - 0.33, hz + 0.28, "Pillar")
        H("helm_ped", [(hx - 0.25, F + 0.08, hz - 0.25), (hx + 0.25, F + 0.08, hz - 0.25), (hx - 0.25, F + 0.08, hz + 0.2), (hx + 0.25, F + 0.08, hz + 0.2),
                       (hx - 0.17, F + 1.05, hz - 0.2), (hx + 0.17, F + 1.05, hz - 0.2), (hx - 0.17, F + 1.05, hz + 0.08), (hx + 0.17, F + 1.05, hz + 0.08)], "WallDark")
        B("helm_band", hx - 0.26, hx + 0.26, F + 0.3, F + 0.36, hz - 0.26, hz + 0.21, "Brass")
        C("helm_binnacle", (hx, F + 1.05, hz - 0.06), (hx, F + 1.2, hz - 0.06), 0.2, "Brass", 14, r2=0.16)
        C("helm_compass", (hx, F + 1.2, hz - 0.06), (hx, F + 1.27, hz - 0.06), 0.15, "PlotGlass", 14, r2=0.08)
        hy = F + 1.1; wz = hz + 0.2
        C("helm_axle", (hx, hy, hz + 0.05), (hx, hy, wz + 0.08), 0.04, "Brass", 8)
        wheel_ring("helm_rim", hx, hy, wz, 0.56, 0.64, 0.06, "Brass", 28)
        C("helm_hub", (hx, hy, wz - 0.05), (hx, hy, wz + 0.05), 0.09, "Brass", 12)
        for k in range(8):
            a = k * math.pi / 4; c, s = math.cos(a), math.sin(a)
            C(f"helm_spoke{k}", (hx + 0.08 * c, hy + 0.08 * s, wz), (hx + 0.8 * c, hy + 0.8 * s, wz), 0.025, "Brass", 5, r2=0.035)
            S(f"helm_knob{k}", hx + 0.81 * c, hy + 0.81 * s, wz, 0.045, "Brass", 0)
        for j, (tx, tz) in enumerate(TELES):
            C(f"tele_foot{j}", (tx, F, tz), (tx, F + 0.08, tz), 0.32, "Pillar", 14)
            C(f"tele_ped{j}", (tx, F + 0.08, tz), (tx, F + 0.95, tz), 0.13, "BrassDk", 12, r2=0.1)
            ty = F + 1.25
            C(f"tele_drum{j}", (tx, ty, tz - 0.12), (tx, ty, tz + 0.12), 0.32, "Brass", 20)
            C(f"tele_dial{j}", (tx, ty, tz + 0.12), (tx, ty, tz + 0.13), 0.26, "Dial", 20)
            wheel_ring(f"tele_bezel{j}", tx, ty, tz + 0.13, 0.26, 0.33, 0.03, "BrassDk", 20)
            for k in range(9):
                a = math.pi * (0.1 + 0.8 * k / 8); c, s = math.cos(a), math.sin(a)
                B(f"tele_tick{j}{k}", tx + 0.2 * c - 0.012, tx + 0.2 * c + 0.012, ty + 0.2 * s - 0.012, ty + 0.2 * s + 0.012, tz + 0.13, tz + 0.14, "Black", only="front")
            B(f"tele_stop{j}", tx - 0.018, tx + 0.018, ty + 0.12, ty + 0.25, tz + 0.13, tz + 0.142, "Red", only="front")
            C(f"tele_ptr{j}", (tx, ty, tz + 0.145), (tx + (0.1 if j else -0.12), ty + 0.2, tz + 0.145), 0.012, "Red", 6)
            C(f"tele_lever{j}", (tx + 0.3, ty - 0.05, tz), (tx + 0.42, ty + 0.38, tz), 0.025, "Brass", 6)
            S(f"tele_knob{j}", tx + 0.43, ty + 0.4, tz, 0.055, "Black", 0)
            S(f"tele_cap{j}", tx, ty + 0.33, tz, 0.07, "Brass", 1)

        # ================= the war table: big, round, lit from inside, throws light up; the sweep arm is its own group
        px_, pz_ = TABLE; R = TABLE_R
        C("table_foot", (px_, F, pz_), (px_, F + 0.12, pz_), 1.45, "Pillar", 24)
        C("table_ped", (px_, F + 0.12, pz_), (px_, F + 0.8, pz_), 1.05, "WallDark", 20, r2=1.5)
        C("table_rim", (px_, F + 0.8, pz_), (px_, F + 0.92, pz_), R, "Brass", 40)
        C("table_glass", (px_, F + 0.92, pz_), (px_, F + 0.925, pz_), R - 0.12, "PlotGlass", 40)
        for k, r in enumerate((0.6, 1.15, 1.7)): ring(f"table_ring{k}", px_, pz_, r - 0.015, r + 0.015, F + 0.927, "PlotLine", 32)
        B("table_cross_x", px_ - R + 0.15, px_ + R - 0.15, F + 0.926, F + 0.928, pz_ - 0.01, pz_ + 0.01, "PlotLine", only="top")
        B("table_cross_z", px_ - 0.01, px_ + 0.01, F + 0.926, F + 0.928, pz_ - R + 0.15, pz_ + R - 0.15, "PlotLine", only="top")
        for i, (dx, dz) in enumerate(((0, -1), (-1, 0), (1, 0), (0, 1))):   # the four fleets at their compass points on the table edge (N, W, E, S)
            cx_, cz_ = px_ + dx * (R - 0.35), pz_ + dz * (R - 0.35)
            flat(f"table_fleet{i}", [(cx_ + 0.16, cz_), (cx_, cz_ + 0.16), (cx_ - 0.16, cz_), (cx_, cz_ - 0.16)], F + 0.93, f"FleetPanel{i}")
        for k, (r, a) in enumerate(((0.9, 0.6), (1.4, 2.4), (0.5, 4.0), (1.3, 5.2), (1.6, 3.4))):
            B(f"table_blip{k}", px_ + r * math.cos(a) - 0.05, px_ + r * math.cos(a) + 0.05, F + 0.926, F + 0.95, pz_ + r * math.sin(a) - 0.05, pz_ + r * math.sin(a) + 0.05, "LampA")
        ring("table_kick", px_, pz_, 1.45, 1.52, F + 0.125, "RoomTint", 40)
        for k in range(8):   # brass hand-grips around the rim
            a = (k + 0.5) * math.pi / 4; C(f"table_grip{k}", (px_ + (R + 0.04) * math.cos(a), F + 0.86, pz_ + (R + 0.04) * math.sin(a)), (px_ + (R + 0.04) * math.cos(a + 0.12), F + 0.86, pz_ + (R + 0.04) * math.sin(a + 0.12)), 0.03, "Brass", 6)
        GROUP = "Holo"   # the light column off the table: transparent, page-tinted
        C("table_beam", (px_, F + 0.93, pz_), (px_, F + 2.0, pz_), R - 0.25, "Holo", 40, r2=1.0)
        GROUP = "Sweep"  # the sweep arm: a lit wedge trailing a bright leading line; origin on the table axis
        bm = bmesh.new(); yy = F + 0.935; N = 8; R0 = R - 0.15
        c0 = bm.verts.new((px_, -pz_, yy)); arc = [bm.verts.new((px_ + R0 * math.cos(-0.5 * i / N), -(pz_ + R0 * math.sin(-0.5 * i / N)), yy)) for i in range(N + 1)]
        for i in range(N): f = bm.faces.new((c0, arc[i], arc[i + 1])); f.normal_update(); (f.normal.z < 0) and f.normal_flip()
        link(bm, "sweep_wedge", "Holo")
        B("sweep_arm", px_, px_ + R0, F + 0.93, F + 0.95, pz_ - 0.022, pz_ + 0.022, "PlotLine")
        C("sweep_hub", (px_, F + 0.925, pz_), (px_, F + 0.97, pz_), 0.09, "Brass", 12)
        # a thin bezel ring turns with the arm: it keeps the group's x/z bounds centred on the axis, because make_ship's quantize
        # moves each node's origin to its bounding-box centre (an off-centre wedge alone would orbit instead of spin)
        ring("sweep_bezel", px_, pz_, R0 + 0.01, R0 + 0.035, F + 0.931, "PlotLine", 40)
        GROUP = "Base"

        # ================= the leader's chart bench (Working): 1.20 x 0.60, top at 0.90, the top centre kept clear
        bx, bz = BENCH; x0, x1, z0, z1 = bx - BENCH_HX, bx + BENCH_HX, bz - BENCH_HZ, bz + BENCH_HZ
        B("bench_body", x0 + 0.06, x1 - 0.02, F, F + 0.86, z0 + 0.04, z1 - 0.04, "WallDark")
        B("bench_top", x0, x1, F + 0.86, F + 0.9, z0, z1, "BrassDk")
        B("bench_chart", x0 + 0.06, x1 - 0.06, F + 0.9, F + 0.902, z0 + 0.08, z1 - 0.08, "Chart", only="top")
        for k in range(3): B(f"bench_grid{k}", x0 + 0.06, x1 - 0.06, F + 0.902, F + 0.904, z0 + 0.3 + k * 0.3 - 0.005, z0 + 0.3 + k * 0.3 + 0.005, "BrassDk", only="top")
        B("bench_edge", x0 - 0.012, x0, F + 0.82, F + 0.88, z0 + 0.02, z1 - 0.02, "Seat0", only="-x")      # the lit front edge in the leader's colour
        B("bench_kick", x0 + 0.05, x0 + 0.07, F, F + 0.1, z0 + 0.06, z1 - 0.06, "RoomTint", only="-x")
        B("rack_body", x1, x1 + 0.25, F, F + 1.15, z0, z1, "Pillar")
        B("rack_cap", x1 - 0.01, x1 + 0.27, F + 1.15, F + 1.19, z0 - 0.02, z1 + 0.02, "Brass")
        for k in range(3):   # rolled charts lying on the rack
            C(f"rack_roll{k}", (x1 + 0.05 + k * 0.075, F + 1.235 + 0.02 * (k == 1), z0 + 0.12 + 0.05 * k), (x1 + 0.05 + k * 0.075, F + 1.235 + 0.02 * (k == 1), z1 - 0.1 - 0.06 * k), 0.04, "Chart", 8)
        B("bench_mat", x0 - 0.95, x0 - 0.02, F, F + 0.012, z0 - 0.2, z1 + 0.2, "Navy", only="top")          # the standing mat
        B("bench_mat_edge", x0 - 0.97, x0 - 0.95, F, F + 0.014, z0 - 0.2, z1 + 0.2, "Seat0", only="top")
        C("bench_lamp_post", (x1 + 0.12, F + 1.19, z1 - 0.1), (x1 + 0.12, F + 1.75, z1 - 0.1), 0.02, "Brass", 6)
        C("bench_lamp", (x1 + 0.12, F + 1.75, z1 - 0.1), (x1 - 0.15, F + 1.6, z1 - 0.1), 0.06, "Brass", 8, r2=0.12)

        # ================= charging pod (room4 pod(): floor coil + mast + arm + head), in the leader's colour
        def pod(i, px, pz, mx, mz, st):
            C(f"pod_plate{i}", (px, F, pz), (px, F + 0.03, pz), 1.0, "Pillar", 32)
            C(f"pod_core{i}", (px, F, pz), (px, F + 0.035, pz), 0.5, "SteelLo", 24)
            ring(f"pod_coil_a{i}", px, pz, 0.86, 0.94, F + 0.032, st)
            ring(f"pod_coil_b{i}", px, pz, 0.52, 0.56, F + 0.037, st)
            for a in range(8):
                ang = a * math.pi / 4; cx_, cz_ = px + 0.72 * math.cos(ang), pz + 0.72 * math.sin(ang)
                B(f"pod_tick{i}{a}", cx_ - 0.035, cx_ + 0.035, F + 0.03, F + 0.036, cz_ - 0.035, cz_ + 0.035, "Brass", only="top")
            C(f"pod_mast{i}", (mx, F, mz), (mx, F + 2.45, mz), 0.08, "Pillar", 10)
            C(f"pod_mast_foot{i}", (mx, F, mz), (mx, F + 0.12, mz), 0.18, "Brass", 12)
            B(f"pod_mast_led{i}", mx + 0.07, mx + 0.085, F + 1.2, F + 2.1, mz - 0.02, mz + 0.02, st)
            C(f"pod_arm{i}", (mx, F + 2.4, mz), (px, F + 2.4, pz), 0.05, "Brass", 8)
            C(f"pod_head{i}", (px, F + 2.44, pz), (px, F + 2.24, pz), 0.22, "SteelLo", 16)
            ring(f"pod_head_ring{i}", px, pz, 0.11, 0.19, F + 2.235, st)
        pod(0, POD[0], POD[1], MAST[0], MAST[1], "Seat0")

        # ================= searchlights: big brass signal lamps on pedestals, aimed up at the window
        for k, (lx, lz) in enumerate(LIGHTS):
            C(f"sl_foot{k}", (lx, F, lz), (lx, F + 0.1, lz), 0.55, "Pillar", 16)
            C(f"sl_ped{k}", (lx, F + 0.1, lz), (lx, F + 0.9, lz), 0.14, "BrassDk", 10)
            for sx in (-1, 1): B(f"sl_yoke{k}{sx}", lx + sx * 0.45, lx + sx * 0.52, F + 0.9, F + 1.55, lz - 0.06, lz + 0.06, "Brass")
            B(f"sl_yoke_base{k}", lx - 0.52, lx + 0.52, F + 0.85, F + 0.93, lz - 0.08, lz + 0.08, "Brass")
            C(f"sl_drum{k}", (lx, F + 1.35, lz + 0.35), (lx, F + 1.55, lz - 0.45), 0.42, "WallDark", 16)
            C(f"sl_lens{k}", (lx, F + 1.55, lz - 0.45), (lx, F + 1.56, lz - 0.49), 0.36, "Lamp", 16)
            wheel_ring(f"sl_rim{k}", lx, F + 1.55, lz - 0.46, 0.36, 0.44, 0.05, "Brass", 16)

        # ================= planner side walls: fire station, comms console, chart drawers, signal-flag locker, chart lockers, lifebuoy
        fz = FIRE[1]; xi = W - 0.45
        B("fire_back", W - 0.06, W, F, F + 1.75, fz - 1.0, fz + 1.0, "Red")
        for s_ in (-1, 1): B(f"fire_side{s_}", xi, W, F, F + 1.75, fz + s_ * 1.0 - 0.05, fz + s_ * 1.0 + 0.05, "Red")
        B("fire_top", xi - 0.03, W, F + 1.75, F + 1.83, fz - 1.05, fz + 1.05, "Red")
        B("fire_shelf", xi + 0.03, W, F + 0.12, F + 0.18, fz - 0.95, fz + 0.95, "Pillar")
        C("ext_body", (W - 0.24, F + 0.18, fz - 0.5), (W - 0.24, F + 1.05, fz - 0.5), 0.13, "Red", 14)
        C("ext_neck", (W - 0.24, F + 1.05, fz - 0.5), (W - 0.24, F + 1.16, fz - 0.5), 0.05, "BrassDk", 8)
        B("ext_band", W - 0.38, W - 0.1, F + 0.75, F + 0.82, fz - 0.64, fz - 0.36, "Hazard")
        C("hose_reel", (W - 0.06, F + 1.0, fz + 0.5), (W - 0.32, F + 1.0, fz + 0.5), 0.38, "Pillar", 18)
        wheel_ring("hose_coil", W - 0.2, F + 1.0, fz + 0.5, 0.2, 0.34, 0.24, "Red", 18, axis="x")
        S("fire_beacon", W - 0.25, F + 1.98, fz, 0.1, "LampR", 1)
        T("fire_text", "FIRE STATION", W - 0.47, F + 1.6, fz, 0.13, "Hazard", "CENTER", face="-x")
        for ci, (cx, cz) in enumerate(COMMS):
            s_ = 1 if cx > 0 else -1; xf = cx - s_ * 0.75; z0, z1 = cz - 1.4, cz + 1.4
            B(f"comm_body{ci}", xf, cx, F, F + 0.8, z0, z1, "Pillar")
            H(f"comm_slope{ci}", [(xf, F + 0.8, z0), (xf, F + 0.8, z1), (cx, F + 0.8, z0), (cx, F + 0.8, z1), (cx - s_ * 0.3, F + 1.25, z0), (cx - s_ * 0.3, F + 1.25, z1), (cx, F + 1.25, z0), (cx, F + 1.25, z1)], "WallDark")
            for k in range(3):
                zc_ = z0 + 0.5 + k * 0.9
                H(f"comm_scr{ci}{k}", [(xf + s_ * 0.08, F + 0.84, zc_ - 0.36), (xf + s_ * 0.08, F + 0.84, zc_ + 0.36), (cx - s_ * 0.36, F + 1.2, zc_ - 0.36), (cx - s_ * 0.36, F + 1.2, zc_ + 0.36),
                                       (xf + s_ * 0.06, F + 0.83, zc_), (cx - s_ * 0.34, F + 1.19, zc_)], "PlotGlass" if k != 1 else "Chart")
            B(f"comm_lip{ci}", xf - s_ * 0.03, xf + s_ * 0.02, F + 0.76, F + 0.82, z0, z1, "Brass")
            B(f"comm_strip{ci}", xf - s_ * 0.012, xf, F + 0.1, F + 0.16, z0 + 0.05, z1 - 0.05, "RoomTint")
            for k in range(4): C(f"tube{ci}{k}", (cx - s_ * 0.12, F + 1.25, z1 - 0.15 - k * 0.08), (cx - s_ * 0.12, F + 1.9, z1 - 0.15 - k * 0.08), 0.03, "Brass", 6)
            C(f"tube_mouth{ci}", (cx - s_ * 0.12, F + 1.4, z1 - 0.25), (cx - s_ * 0.32, F + 1.4, z1 - 0.25), 0.06, "Brass", 10, r2=0.1)
        B("drawers", DRAWERS[0], DRAWERS[0] + 0.6, F, F + 1.1, DRAWERS[1], DRAWERS[2], "Pillar")
        B("drawers_top", DRAWERS[0], DRAWERS[0] + 0.62, F + 1.1, F + 1.14, DRAWERS[1] - 0.02, DRAWERS[2] + 0.02, "Brass")
        for r in range(4):
            for c in range(int((DRAWERS[2] - DRAWERS[1]) / 1.0)):
                B(f"drawer{r}{c}", DRAWERS[0] + 0.6, DRAWERS[0] + 0.61, F + 0.12 + r * 0.24, F + 0.3 + r * 0.24, DRAWERS[1] + 0.1 + c * 1.0, DRAWERS[1] + 0.9 + c * 1.0, "SteelLo", only="+x")
        for k in range(3): C(f"drawer_roll{k}", (DRAWERS[0] + 0.15 + k * 0.15, F + 1.19, DRAWERS[1] + 0.4), (DRAWERS[0] + 0.15 + k * 0.15, F + 1.19, DRAWERS[1] + 2.2 + k * 0.3), 0.045, "Chart", 8)
        fz0, fz1 = FLAGS[1], FLAGS[2]; xi = FLAGS[0] - 0.55   # signal-flag locker on the starboard wall: pigeonholes of rolled flags, facing -x
        B("flag_box", xi, FLAGS[0], F, F + 1.35, fz0, fz1, "Pillar")
        B("flag_cap", xi - 0.03, FLAGS[0], F + 1.35, F + 1.39, fz0 - 0.03, fz1 + 0.03, "Brass")
        fc = ["Red", "Hazard", "Navy", "Chart", "Red", "Navy", "Hazard", "Chart"]
        for r in range(3):
            for c in range(4):
                y = F + 0.25 + r * 0.38; zc_ = fz0 + 0.2 + c * 0.4
                B(f"flag_hole{r}{c}", xi - 0.002, xi, y - 0.16, y + 0.16, zc_ - 0.17, zc_ + 0.17, "SteelLo", only="-x")
                C(f"flag_roll{r}{c}", (xi + 0.3, y, zc_), (xi - 0.06, y, zc_), 0.12, fc[(r * 4 + c * 3) % 8], 8)
        # ensign poles flanking the two doorways, planner side
        for k, (ex, ez) in enumerate(ENSIGNS):
            C(f"ens_base{k}", (ex, F, ez), (ex, F + 0.12, ez), 0.18, "Brass", 12)
            C(f"ens_pole{k}", (ex, F + 0.12, ez), (ex, F + 2.6, ez), 0.035, "Brass", 6)
            S(f"ens_finial{k}", ex, F + 2.65, ez, 0.07, "Brass", 0)
            s_ = 1 if ex < 0 else -1
            H(f"ens_flag{k}", [(ex, F + 2.5, ez), (ex, F + 1.75, ez), (ex + s_ * 1.0, F + 2.45, ez - 0.05), (ex + s_ * 1.0, F + 1.85, ez - 0.05), (ex + s_ * 0.5, F + 2.1, ez - 0.06)], "Navy")
            H(f"ens_band{k}", [(ex + s_ * 0.05, F + 2.2, ez - 0.012), (ex + s_ * 0.05, F + 2.05, ez - 0.012), (ex + s_ * 0.98, F + 2.2, ez - 0.062), (ex + s_ * 0.98, F + 2.08, ez - 0.062), (ex + s_ * 0.5, F + 2.13, ez - 0.07)], "Red")

        # ================= fleet liaison consoles round the war table, one per fleet, screens toward the table
        for i, (x, z, nx_, nz_) in enumerate(CONSOLES):
            hx_, hz_ = (0.25, 0.7) if nx_ else (0.7, 0.25)   # half extents: thin along the normal
            B(f"lc_body{i}", x - hx_, x + hx_, F, F + 0.75, z - hz_, z + hz_, "WallDark")
            B(f"lc_kick{i}", x - hx_ - 0.01, x + hx_ + 0.01, F, F + 0.06, z - hz_ - 0.01, z + hz_ + 0.01, f"FleetPanel{i}")
            # sloped screen deck rising away from the table
            if nx_:
                xa, xb = x + nx_ * hx_, x - nx_ * hx_
                H(f"lc_deck{i}", [(xa, F + 0.75, z - hz_), (xa, F + 0.75, z + hz_), (xb, F + 0.75, z - hz_), (xb, F + 0.75, z + hz_), (xb, F + 1.15, z - hz_), (xb, F + 1.15, z + hz_)], "Pillar")
                H(f"lc_scr{i}", [(xa - nx_ * 0.06, F + 0.8, z - hz_ + 0.08), (xa - nx_ * 0.06, F + 0.8, z + hz_ - 0.08), (xb + nx_ * 0.04, F + 1.13, z - hz_ + 0.08), (xb + nx_ * 0.04, F + 1.13, z + hz_ - 0.08),
                                 (xa - nx_ * 0.05, F + 0.795, z), (xb + nx_ * 0.05, F + 1.125, z)], f"FleetPanel{i}")
            else:
                za, zb = z + nz_ * hz_, z - nz_ * hz_
                H(f"lc_deck{i}", [(x - hx_, F + 0.75, za), (x + hx_, F + 0.75, za), (x - hx_, F + 0.75, zb), (x + hx_, F + 0.75, zb), (x - hx_, F + 1.15, zb), (x + hx_, F + 1.15, zb)], "Pillar")
                H(f"lc_scr{i}", [(x - hx_ + 0.08, F + 0.8, za - nz_ * 0.06), (x + hx_ - 0.08, F + 0.8, za - nz_ * 0.06), (x - hx_ + 0.08, F + 1.13, zb + nz_ * 0.04), (x + hx_ - 0.08, F + 1.13, zb + nz_ * 0.04),
                                 (x, F + 0.795, za - nz_ * 0.05), (x, F + 1.125, zb + nz_ * 0.05)], f"FleetPanel{i}")
            B(f"lc_lip{i}", x - hx_ - 0.02, x + hx_ + 0.02, F + 0.73, F + 0.77, z - hz_ - 0.02, z + hz_ + 0.02, "Brass")

        buoy(0, -W + 0.1, -5.6)

if BLD == "sentinel_watch":
    # ---- SENTINEL WATCH: a hexagonal watch room. The three back facets form the instrument apse (screens over dial gauges, Instrument0..7);
    # a raised hover dock to one side, sensor cabinets and the log printer on the front facets, a sensor plot inlaid in the deck.
    # The sentinel: a head-first squid hunter ~2.6 m long, tentacles trailing behind, hovering at 1.4..1.7 m: clearance radius 1.3 at its
    # centre and again 1.3 m behind it (the trail), 1.4 m kept clear round its work spot and dock.
    A_ = 5.5; S_ = 2 * A_ / math.sqrt(3)
    W, D = S_, A_
    P = [(-S_ / 2, -A_), (S_ / 2, -A_), (S_, 0.0), (S_ / 2, A_), (-S_ / 2, A_), (-S_, 0.0)]
    E = edges(P)
    DOOR = (3, S_ / 2)
    S_R = 1.3; S_CLEAR = 1.4; TRAIL = 1.3; DOCK_R = 1.3
    CAB_D = 0.45                                       # instrument cabinet depth
    S_WORK = [0.0, round(-A_ + CAB_D + 1.35, 3), round(math.pi, 4)]   # ~1.3 m out from the back facet, facing it
    S_POD = [3.3, -0.9, round(math.pi / 2, 4)]         # the dock; settles facing +x, the tentacles coiled behind
    PLOT = (0.0, 0.9, 1.3, 0.8)
    def at(i, t, d):   # point on edge i at t (from its start), d inward
        a, b, u, L_, n = E[i]; return (a[0] + u[0] * t - n[0] * d, a[1] + u[1] * t - n[1] * d)
    def facing_out(i): n = E[i][4]; return math.atan2(n[0], n[1])
    # instruments: [edge, t] for screens 0..3 left to right across the apse; gauge i+4 under screen i
    INST_AT = [(5, E[5][3] / 2), (0, E[0][3] / 2 - 1.35), (0, E[0][3] / 2 + 1.35), (1, E[1][3] / 2)]
    CABS = (2, 0.45, 0.95, 0.85)                       # sensor cabinets on the front-right facet: edge, t0, t1 (fractions), depth
    LOGS = (4, 0.05, 0.55, 0.7)                        # log printer on the front-left facet
    MASTS = [(-S_ + 0.75, 0.0), (S_ - 0.75, 0.0)]
    RACK = (4, 0.62, 0.86, 0.5)                        # a low sensor rack on the front-left facet, by the log printer
    TRAYS = [(2, 0.05, 0.38, 0.3), (3, 0.04, 0.22, 0.3), (3, 0.78, 0.96, 0.3)]   # low cable trays along the front facets
    PROPS = [RACK] + TRAYS
    HATCH = (-3.1, 1.9, 0.55, 0.45)                    # a floor hatch with a grille, flush with the deck
    if EXT:
        # a squat armoured bunker: battered glacis round the hex with red-lit slits over it, buttresses at the corners carrying
        # searchlights, an armoured portal; a slim sensor tower from the roof centre with a radar dish and a red beacon. Dark palette.
        tone("Facade", (0.3, 0.3, 0.32)); tone("FacadeLow", (0.24, 0.24, 0.26)); tone("Plinth", (0.22, 0.22, 0.23)); tone("RoofTop", (0.42, 0.42, 0.44))
        exterior(P, DOOR, "SentinelTint", "WATCH", h=3.9, seed=2, canopy="portal", glacis=(2.4, 1.1), slits=(2.52, 2.66), sign_top=3.9 + 0.62, sign_w=2.85)
        GROUP = "FacadeLower"   # ground-level: buttresses stay when the upper shell fades
        Pw = offset(P, WT + 0.03); P1 = offset(P, 1.0)
        for k in range(len(P)):   # buttresses: raking wedges out along each corner's bisector
            cx, cz = Pw[k]; bx, bz = P1[k][0] - P[k][0], P1[k][1] - P[k][1]; bl = math.hypot(bx, bz); bx, bz = bx / bl, bz / bl; px_, pz_ = -bz, bx
            pts = []
            for s_ in (-0.38, 0.38):
                pts += [(cx + px_ * s_, 0.0, cz + pz_ * s_), (cx + px_ * s_, 2.9, cz + pz_ * s_),
                        (cx + bx * 2.1 + px_ * s_, 0.0, cz + bz * 2.1 + pz_ * s_), (cx + bx * 2.1 + px_ * s_, 0.45, cz + bz * 2.1 + pz_ * s_)]
            H(f"buttress{k}", pts, "Plinth")
            C(f"buttress_line{k}", (cx + bx * 2.12, 0.47, cz + bz * 2.12), (cx + bx * 0.02, 2.92, cz + bz * 0.02), 0.03, "SentinelTint", 4)
        GROUP = "Roof"
        ring("roof_ring", 0.0, 0.0, 4.95, 5.08, RY + 0.012, "SentinelTint", 6)   # a red hex ring on the dark roof (reads from the air)
        Pp = offset(P, WT - 0.1)
        for k in (0, 1, 2, 5):   # searchlights on the back and side corners of the parapet
            bx, bz = P1[k][0] - P[k][0], P1[k][1] - P[k][1]
            searchlight(f"slight{k}", Pp[k][0], EXT_H + 0.54, Pp[k][1], bx, bz)
        # the sensor tower
        C("tw_base", (0, RY, 0), (0, RY + 0.9, 0), 1.25, "Plinth", 6)
        C("tw_base_line", (0, RY + 0.78, 0), (0, RY + 0.84, 0), 1.28, "SentinelTint", 6)
        C("tw_shaft", (0, RY + 0.9, 0), (0, RY + 5.6, 0), 0.5, "FacadeLow", 6)
        for k in range(3): C(f"tw_ring{k}", (0, RY + 1.8 + k * 0.9, 0), (0, RY + 1.86 + k * 0.9, 0), 0.53, "SentinelTint", 6)
        C("tw_collar", (0, RY + 3.9, 0), (0, RY + 4.1, 0), 1.3, "WallDark", 12)
        C("tw_collar_line", (0, RY + 3.88, 0), (0, RY + 3.93, 0), 1.32, "SentinelTint", 12)
        railing("tw_rail", [(1.2 * math.cos(a_), 1.2 * math.sin(a_)) for a_ in [k * math.pi / 3 for k in range(6)]], RY + 4.1, 0.8, 1.3, "Metal")
        C("tw_head", (0, RY + 5.6, 0), (0, RY + 6.4, 0), 0.8, "WallDark", 6)
        C("tw_head_slit", (0, RY + 5.95, 0), (0, RY + 6.05, 0), 0.81, "SentinelTint", 6)
        C("tw_dish_mast", (0, RY + 6.4, 0), (0, RY + 7.0, 0), 0.1, "Metal", 6)
        C("tw_dish", (0, RY + 7.0, 0), (0.45, RY + 7.6, -0.75), 0.15, "Pillar", 14, r2=1.25)
        C("tw_dish_feed", (0.2, RY + 7.3, -0.35), (0.7, RY + 8.0, -1.2), 0.03, "Metal", 4)
        C("tw_beacon_mast", (-0.5, RY + 6.4, 0.3), (-0.5, RY + 8.4, 0.3), 0.04, "Metal", 4)
        S("tw_beacon", -0.5, RY + 8.5, 0.3, 0.17, "LampR", 1)
    else:
        R = shell_walls(P, DOOR)
        for i, t in INST_AT: pass
        for i in (5, 0, 1): R += wall_rects_along(E[i][0], E[i][2], (-E[i][4][0], -E[i][4][1]), 0.25, E[i][3] - 0.25, 0.0, CAB_D)
        for (i, f0, f1, dd) in (CABS, LOGS): R += wall_rects_along(E[i][0], E[i][2], (-E[i][4][0], -E[i][4][1]), f0 * E[i][3], f1 * E[i][3], 0.0, dd)
        for (i, f0, f1, dd) in PROPS: R += wall_rects_along(E[i][0], E[i][2], (-E[i][4][0], -E[i][4][1]), f0 * E[i][3], f1 * E[i][3], 0.0, dd)
        R.append([S_POD[0] - DOCK_R, S_POD[0] + DOCK_R, S_POD[1] - DOCK_R, S_POD[1] + DOCK_R]); I_DOCK = len(R) - 1
        for x, z in MASTS: R.append([x - 0.3, x + 0.3, z - 0.3, z + 0.3])
        WALLS = [[round(v, 3) for v in r] for r in R]
        cab_mid = at(CABS[0], 0.75 * E[CABS[0]][3], CABS[3] + 1.7); log_mid = at(LOGS[0], 0.25 * E[LOGS[0]][3], LOGS[3] + 1.7)
        S_SPOTS = rs([["survey", 0.0, 3.2, 0.0, "Idle", [6, 12]],
                      ["logs", log_mid[0], log_mid[1], facing_out(LOGS[0]), "Idle", [5, 10]],
                      ["sensors", cab_mid[0], cab_mid[1], facing_out(CABS[0]), "Idle", [5, 10]]])
        INSTRUMENTS = []
        for k, (i, t) in enumerate(INST_AT):
            ni = (-E[i][4][0], -E[i][4][1]); p = at(i, t, CAB_D + 0.014); g = at(i, t, CAB_D + 0.065)
            INSTRUMENTS.append([round(p[0], 3), round(F + 1.8, 3), round(p[1], 3), round(ni[0], 3), round(ni[1], 3)])
        for k, (i, t) in enumerate(INST_AT):
            ni = (-E[i][4][0], -E[i][4][1]); g = at(i, t, CAB_D + 0.065)
            INSTRUMENTS.append([round(g[0], 3), round(F + 1.15, 3), round(g[1], 3), round(ni[0], 3), round(ni[1], 3)])
        LAYOUT = {"name": BLD, "W": round(W, 3), "D": D, "F": F, "footprint": [[round(x, 3), round(z, 3)] for x, z in offset(P, WT)],
                  "interior": [[round(x, 3), round(z, 3)] for x, z in P], "door": [0.0, D], "doorIn": [0.0, D - 1.8],
                  "workMark": S_WORK, "podMark": S_POD, "dockR": DOCK_R, "radius": S_R, "clearR": S_CLEAR, "trail": TRAIL, "hoverY": [1.4, 1.7],
                  "spots": S_SPOTS, "walls": WALLS, "instruments": INSTRUMENTS}
        pts = {"work": S_WORK, "pod": S_POD, "doorIn": [0.0, D - 1.8, 0.0], **{s[0]: s[1:4] for s in S_SPOTS}}
        FAILS = run_checks(LAYOUT, P, (0.0, D), "sentinel", S_R, pts, skips={"pod": (I_DOCK,)}, trail=TRAIL, r_pts={"pod": S_CLEAR}, flood_skip=(I_DOCK,))   # it hovers over its low dock

        shell(P, "SentinelTint", "FloorWatch", DOOR, sign=("WATCH", "SENTINEL", 2.6, -D))
        # the instrument apse: a cabinet along each back facet, screens with a trace grid, brass-bezelled gauges, lamps
        for i in (5, 0, 1):
            a, b, u, L_, n = E[i]; ni = (-n[0], -n[1])
            strip(f"inst_cab{i}", a, u, ni, 0.2, L_ - 0.2, 0.0, CAB_D, F, F + 2.35, "WallDark")
            strip(f"inst_cap{i}", a, u, ni, 0.18, L_ - 0.18, 0.0, CAB_D + 0.03, F + 2.35, F + 2.4, "Pillar")
            strip(f"inst_capline{i}", a, u, ni, 0.18, L_ - 0.18, CAB_D - 0.06, CAB_D + 0.04, F + 2.4, F + 2.42, "SentinelTint")
            strip(f"inst_kick{i}", a, u, ni, 0.2, L_ - 0.2, CAB_D, CAB_D + 0.015, F, F + 0.1, "SentinelTint")
            strip(f"inst_desk{i}", a, u, ni, 0.3, L_ - 0.3, CAB_D, CAB_D + 0.2, F + 0.85, F + 0.9, "Pillar")
            for k in range(int((L_ - 0.8) / 1.1)): strip(f"inst_vent{i}{k}", a, u, ni, 0.5 + k * 1.1, 1.1 + k * 1.1, CAB_D, CAB_D + 0.01, F + 0.3, F + 0.6, "SteelLo")
        for k, (i, t) in enumerate(INST_AT):
            a, b, u, L_, n = E[i]; ni = (-n[0], -n[1])
            strip(f"inst_bez{k}", a, u, ni, t - 0.75, t + 0.75, CAB_D, CAB_D + 0.01, F + 1.42, F + 2.18, "Brass")
            strip(f"inst_scr{k}", a, u, ni, t - 0.7, t + 0.7, CAB_D + 0.01, CAB_D + 0.014, F + 1.46, F + 2.14, f"Instrument{k}")
            for q in range(1, 3): strip(f"inst_gh{k}{q}", a, u, ni, t - 0.7, t + 0.7, CAB_D + 0.014, CAB_D + 0.017, F + 1.46 + q * 0.227 - 0.006, F + 1.46 + q * 0.227 + 0.006, "SteelLo")
            for q in range(1, 4): strip(f"inst_gv{k}{q}", a, u, ni, t - 0.7 + q * 0.35 - 0.006, t - 0.7 + q * 0.35 + 0.006, CAB_D + 0.014, CAB_D + 0.017, F + 1.46, F + 2.14, "SteelLo")
            p0 = at(i, t, CAB_D); p1 = at(i, t, CAB_D + 0.06); p2 = at(i, t, CAB_D + 0.065)
            C(f"gauge_body{k}", (p0[0], F + 1.15, p0[1]), (p1[0], F + 1.15, p1[1]), 0.27, "Brass", 18)
            C(f"gauge_face{k}", (p1[0], F + 1.15, p1[1]), (p2[0], F + 1.15, p2[1]), 0.23, f"Instrument{k + 4}", 18)
            ang = math.pi * (0.25 + 0.15 * k); pp = at(i, t + 0.19 * math.cos(ang), CAB_D + 0.07); pc = at(i, t, CAB_D + 0.07)
            C(f"gauge_ptr{k}", (pc[0], F + 1.15, pc[1]), (pp[0], F + 1.15 + 0.19 * math.sin(ang), pp[1]), 0.012, "Black", 4)
            for q in range(3): strip(f"inst_lamp{k}{q}", a, u, ni, t + 0.4 + q * 0.12, t + 0.48 + q * 0.12, CAB_D, CAB_D + 0.012, F + 1.12, F + 1.2, ["LampG", "LampA", "LampR"][(k + q) % 3])
        ring("w_stand", S_WORK[0], S_WORK[1], S_CLEAR - 0.04, S_CLEAR + 0.02, F + 0.008, "SentinelTint", 40)
        B("w_stand_tick", -0.03, 0.03, F + 0.004, F + 0.009, S_WORK[1] - 0.3, S_WORK[1] + 0.3, "SentinelTint", only="top")
        for k in range(2): B(f"w_lead{k}", -0.03, 0.03, F + 0.004, F + 0.008, D - 1.0 - k * 1.0 - 0.5, D - 1.0 - k * 1.0, "SentinelTint", only="top")
        # the hover dock: a raised round cradle 2.6 m across, SentinelTint rim, a dished centre, rests for the coiled tentacles
        px, pz = S_POD[0], S_POD[1]
        C("sdock_plinth", (px, F, pz), (px, F + 0.22, pz), DOCK_R, "Pillar", 36)
        C("sdock_skirt", (px, F, pz), (px, F + 0.06, pz), DOCK_R + 0.04, "SentinelTint", 36)
        ring("sdock_rim", px, pz, DOCK_R - 0.1, DOCK_R, F + 0.222, "SentinelTint", 36)
        C("sdock_dish", (px, F + 0.22, pz), (px, F + 0.23, pz), 0.75, "SteelLo", 24)
        ring("sdock_inner", px, pz, 0.72, 0.77, F + 0.232, "SentinelTint", 28)
        C("sdock_core", (px, F + 0.23, pz), (px, F + 0.27, pz), 0.22, "Brass", 12)
        for k in range(8):
            ang = k * math.pi / 4 + math.pi / 8; cx_, cz_ = px + 1.0 * math.cos(ang), pz + 1.0 * math.sin(ang)
            B(f"sdock_rest{k}", cx_ - 0.1, cx_ + 0.1, F + 0.22, F + 0.25, cz_ - 0.1, cz_ + 0.1, "Brass")
        C("sdock_cable", (px + DOCK_R, F + 0.04, pz), (MASTS[1][0], F + 0.04, MASTS[1][1]), 0.04, "Cable", 6)
        # sensor cabinets (front-right facet): chunky racks of indicator lamps; dark tops with a thin tint lip, vent slats and status lamps
        i, f0, f1, dd = CABS; a, b, u, L_, n = E[i]; ni = (-n[0], -n[1]); t0, t1 = f0 * L_, f1 * L_; nc = 3
        for k in range(nc):
            ta, tb = t0 + k * (t1 - t0) / nc, t0 + (k + 1) * (t1 - t0) / nc
            strip(f"scab{k}", a, u, ni, ta + 0.03, tb - 0.03, 0.0, dd, F, F + 1.75, "WallDark")
            strip(f"scab_top{k}", a, u, ni, ta + 0.01, tb - 0.01, 0.0, dd + 0.03, F + 1.75, F + 1.8, "Pillar")
            strip(f"scab_lip{k}", a, u, ni, ta + 0.01, tb - 0.01, dd, dd + 0.035, F + 1.8, F + 1.82, "SentinelTint")
            for q in range(4): strip(f"scab_slat{k}{q}", a, u, ni, ta + 0.15, tb - 0.15, 0.1 + q * 0.14, 0.16 + q * 0.14, F + 1.8, F + 1.815, "SteelLo")
            for q in range(2): strip(f"scab_tl{k}{q}", a, u, ni, ta + 0.15 + q * 0.18, ta + 0.27 + q * 0.18, dd - 0.15, dd - 0.05, F + 1.8, F + 1.83, "LampG" if (k + q) % 3 else "LampA")
            strip(f"scab_face{k}", a, u, ni, ta + 0.1, tb - 0.1, dd, dd + 0.01, F + 0.75, F + 1.62, "SteelLo")
            for q in range(9):
                la = ta + 0.2 + (q % 3) * (tb - ta - 0.4) / 3; lw = (tb - ta - 0.4) / 3 - 0.08
                strip(f"scab_lamp{k}{q}", a, u, ni, la, la + lw, dd + 0.01, dd + 0.025, F + 0.85 + (q // 3) * 0.25, F + 1.0 + (q // 3) * 0.25, ["LampG", "LampA", "LampG", "LampR", "LampG", "LampG", "LampA", "LampG", "LampG"][(q + k) % 9])
            strip(f"scab_kick{k}", a, u, ni, ta + 0.03, tb - 0.03, dd, dd + 0.015, F, F + 0.1, "SentinelTint")
            strip(f"scab_vent{k}", a, u, ni, ta + 0.15, tb - 0.15, dd, dd + 0.01, F + 0.2, F + 0.55, "Black")
        # low props that keep the floor clear for the tentacles: a sensor rack, cable trays, a floor hatch
        i, f0, f1, dd = RACK; a, b, u, L_, n = E[i]; ni = (-n[0], -n[1]); t0, t1 = f0 * L_, f1 * L_
        strip("srack", a, u, ni, t0, t1, 0.0, dd, F, F + 0.85, "Pillar")
        strip("srack_top", a, u, ni, t0 - 0.02, t1 + 0.02, 0.0, dd + 0.02, F + 0.85, F + 0.89, "WallDark")
        strip("srack_lip", a, u, ni, t0, t1, dd, dd + 0.025, F + 0.86, F + 0.88, "SentinelTint")
        for q in range(3):
            strip(f"srack_unit{q}", a, u, ni, t0 + 0.08, t1 - 0.08, dd, dd + 0.02, F + 0.1 + q * 0.24, F + 0.28 + q * 0.24, "SteelLo")
            for r in range(4): strip(f"srack_led{q}{r}", a, u, ni, t0 + 0.15 + r * 0.12, t0 + 0.21 + r * 0.12, dd + 0.02, dd + 0.03, F + 0.17 + q * 0.24, F + 0.21 + q * 0.24, ["LampG", "LampG", "LampA", "LampR"][(q + r) % 4])
        sc_ = at(i, (t0 + t1) / 2, 0.2)
        C("srack_sensor", (sc_[0], F + 0.89, sc_[1]), (sc_[0], F + 1.0, sc_[1]), 0.16, "Brass", 10)
        S("srack_eye", sc_[0], F + 1.05, sc_[1], 0.1, "Instrument1", 1)
        for k, (i, f0, f1, dd) in enumerate(TRAYS):
            a, b, u, L_, n = E[i]; ni = (-n[0], -n[1]); t0, t1 = f0 * L_, f1 * L_
            strip(f"tray{k}", a, u, ni, t0, t1, 0.02, dd, F, F + 0.04, "SteelLo")
            for s_ in (0.02, dd - 0.02): strip(f"tray_side{k}{s_}", a, u, ni, t0, t1, s_ - 0.015, s_ + 0.015, F, F + 0.2, "Metal")
            for q in range(3):
                p0, p1 = at(i, t0 + 0.02, 0.09 + q * 0.07), at(i, t1 - 0.02, 0.09 + q * 0.07)
                C(f"tray_cab{k}{q}", (p0[0], F + 0.08, p0[1]), (p1[0], F + 0.08, p1[1]), 0.035, ["Cable", "SentinelTint", "Cable"][q] if q != 1 or k == 0 else "Cable", 6)
            for q in range(int((t1 - t0) / 0.45)): strip(f"tray_rung{k}{q}", a, u, ni, t0 + 0.2 + q * 0.45, t0 + 0.24 + q * 0.45, 0.02, dd, F + 0.17, F + 0.2, "Metal")
        hx, hz, hw_, hd_ = HATCH
        B("hatch_frame", hx - hw_ - 0.08, hx + hw_ + 0.08, F, F + 0.012, hz - hd_ - 0.08, hz + hd_ + 0.08, "SentinelTint", only="top")
        B("hatch_well", hx - hw_, hx + hw_, F, F + 0.014, hz - hd_, hz + hd_, "Black", only="top")
        for q in range(9):
            xx = hx - hw_ + 0.06 + q * (2 * hw_ - 0.12) / 8
            B(f"hatch_bar{q}", xx - 0.025, xx + 0.025, F + 0.014, F + 0.02, hz - hd_ + 0.03, hz + hd_ - 0.03, "SteelLo", only="top")
        for sx in (-1, 1): B(f"hatch_hinge{sx}", hx + sx * (hw_ - 0.15) - 0.08, hx + sx * (hw_ - 0.15) + 0.08, F, F + 0.03, hz - hd_ - 0.1, hz - hd_ - 0.02, "Brass")
        # the log printer (front-left facet): a console feeding paper strips of findings
        i, f0, f1, dd = LOGS; a, b, u, L_, n = E[i]; ni = (-n[0], -n[1]); t0, t1 = f0 * L_, f1 * L_
        strip("logs_body", a, u, ni, t0, t1, 0.0, dd, F, F + 0.95, "Pillar")
        strip("logs_top", a, u, ni, t0 - 0.03, t1 + 0.03, 0.0, dd + 0.03, F + 0.95, F + 0.99, "Metal")
        strip("logs_edge", a, u, ni, t0 + 0.05, t1 - 0.05, dd, dd + 0.012, F + 0.9, F + 0.96, "SentinelTint")
        for k in range(2):
            tc = t0 + (k + 0.5) * (t1 - t0) / 2
            strip(f"logs_printer{k}", a, u, ni, tc - 0.35, tc + 0.35, 0.05, dd - 0.1, F + 0.99, F + 1.2, "WallDark")
            p0, p1 = at(i, tc - 0.2, dd - 0.1), at(i, tc + 0.2, dd - 0.1); q0, q1 = at(i, tc - 0.2, dd + 0.05), at(i, tc + 0.2, dd + 0.05)
            H(f"logs_paper{k}", [(p0[0], F + 1.2, p0[1]), (p1[0], F + 1.2, p1[1]), (q0[0], F + 0.6, q0[1]), (q1[0], F + 0.6, q1[1]), (p0[0], F + 1.19, p0[1] + 0.001)], "Chart")
        # the sensor plot: a lit grid inlaid in the deck, findings marked on it
        mx, mz, mw, md = PLOT
        B("plot_glass", mx - mw, mx + mw, F + 0.004, F + 0.009, mz - md, mz + md, "Sky", only="top")
        for k, (a_, b_, c_, d_) in enumerate(((mx - mw - 0.1, mx + mw + 0.1, mz - md - 0.1, mz - md), (mx - mw - 0.1, mx + mw + 0.1, mz + md, mz + md + 0.1),
                                              (mx - mw - 0.1, mx - mw, mz - md, mz + md), (mx + mw, mx + mw + 0.1, mz - md, mz + md))):
            B(f"plot_frame{k}", a_, b_, F, F + 0.014, c_, d_, "SentinelTint", only="top")
        for k in range(1, 6): xx = mx - mw + k * mw / 3; B(f"plot_gx{k}", xx - 0.012, xx + 0.012, F + 0.009, F + 0.011, mz - md, mz + md, "PlotLine", only="top")
        for k in range(1, 4): zz = mz - md + k * md / 2; B(f"plot_gz{k}", mx - mw, mx + mw, F + 0.009, F + 0.011, zz - 0.012, zz + 0.012, "PlotLine", only="top")
        for k, (dx, dz, mm) in enumerate(((-0.7, -0.3, "LampR"), (0.4, 0.3, "LampA"), (0.9, -0.5, "LampR"), (-0.2, 0.55, "LampG"))):
            flat(f"plot_find{k}", [(mx + dx + 0.14, mz + dz), (mx + dx, mz + dz + 0.14), (mx + dx - 0.14, mz + dz), (mx + dx, mz + dz - 0.14)], F + 0.013, mm)
        # listening masts at the side corners
        for k, (mx_, mz_) in enumerate(MASTS):
            C(f"w_mast{k}", (mx_, F, mz_), (mx_, F + 2.6, mz_), 0.05, "Pillar", 8)
            C(f"w_mast_foot{k}", (mx_, F, mz_), (mx_, F + 0.1, mz_), 0.25, "Brass", 10)
            for q in range(3): C(f"w_mast_ring{k}{q}", (mx_, F + 1.2 + q * 0.45, mz_), (mx_, F + 1.25 + q * 0.45, mz_), 0.14 - q * 0.03, "SentinelTint", 10)
            S(f"w_mast_beacon{k}", mx_, F + 2.68, mz_, 0.09, "LampR", 1)

if BLD == "mechanic_shop":
    # ---- MECHANIC SHOP: an L. The workshop (14 x 8 m: bench, work-order pigeonholes and tool wall across the back, parts racks, a layout
    # table, a droid lift, crates, pod) and a vehicle bay wing to the front right (6.5 x 4 m) behind a roll-up shutter: the engine gantry
    # over a chassis stand. The mechanic: squat, 1.45 m tall, 1.1 m wide (clearance radius 0.55).
    W, D = 7.0, 6.0
    WX = 0.5                                           # the bay wing spans x WX..W, z 2..D
    P = [(-W, -D), (W, -D), (W, D), (WX, D), (WX, 2.0), (-W, 2.0)]
    DOOR = (4, WX + 3.75)                              # edge 4 runs (0.5, 2) -> (-7, 2): the door at x = -3.75
    DOOR_X = WX - DOOR[1]
    SHUTTER = (2, 1.0, 5.5)                            # edge 2 runs (7, 6) -> (0.5, 6): the roll-up from x 6.0 to 1.5
    M_R = 0.55
    M_BENCH = (0.0, -D + 0.3); M_BHX, M_BHZ = 0.60, 0.30   # the standard bench on the back wall: 1.2 (x) by 0.6 (z), top 0.90
    m_front = (M_BENCH[0], M_BENCH[1] + M_BHZ); m_n = (0.0, 1.0)
    M_WORK = [m_front[0], round(m_front[1] + 0.42, 3), round(math.pi, 4)]   # 0.42 m standoff, facing the bench (-z)
    M_POD = [-5.2, -0.3, 0.0]; M_MAST = (-6.45, 0.95)
    PIGEON = (-4.6, -1.4)                              # work-order pigeonholes on the back wall: x0, x1 (face +z)
    TOOLS = (1.4, 4.6)                                 # tool wall on the back wall
    RACKS = (-6.6, -4.0, -3.45, -2.95)                 # parts racks: a free-standing run facing +z (the page camera): x0, x1, z0, z1
    LTABLE = (-2.4, -2.3, 1.1, 0.55)                   # layout table: x, z, half sizes
    LIFT = (3.3, -2.0, 1.0, 0.8)                       # droid lift platform
    GANTRY = (3.75, 3.6)
    CRATES = [(5.6, W - 0.25, -4.6, -2.6), (5.9, W - 0.25, -2.4, -1.2)]
    DRUMS = [(1.2, 5.2), (1.2, 4.4)]
    CART = (-1.2, 0.6)
    if EXT:
        # an industrial hangar: a sawtooth north-light roof over the shop, a taller bay wing with a big roll-up door, an outdoor gantry
        # over a hazard-painted loading apron, sooty exhaust stacks, fuel tanks on a frame, a lean-to shed and a pipe rack at the back
        exterior(P, DOOR, "MechanicTint", "SHOP", shutter=SHUTTER, h=4.0, seed=3, roof=False, shutter_top=4.6, back_frac=0.75)
        tone("RoofTop", (0.32, 0.32, 0.33))   # tar-black sawtooth
        GROUP = "Roof"
        extrude_poly("roof_slab", rect(-W - 0.41, W + 0.41, -D - 0.41, 2.41), EXT_H, EXT_H + 0.18, "RoofTop")
        extrude_poly("roof_gutter", rect(-W - 0.5, W + 0.5, -D - 0.5, 2.5), EXT_H - 0.02, EXT_H + 0.12, "Metal")
        # sawtooth: four teeth stepping across x (the zig-zag skyline reads from the street), glazed faces looking west
        TZ0, TZ1, TH = -D - 0.2, 1.4, 2.2
        for k in range(4):
            xa = -W - 0.2 + k * (2 * W + 0.4) / 4; xb = xa + (2 * W + 0.4) / 4
            H(f"tooth{k}", [(x, y, z) for z in (TZ0, TZ1) for (x, y) in ((xa, RY), (xb, RY), (xa, RY + TH))], "RoofTop")
            B(f"tooth_glass{k}", xa - 0.01, xa, RY + 0.15, RY + TH - 0.15, TZ0 + 0.2, TZ1 - 0.2, "Window", only="-x")
            B(f"tooth_line{k}", xa - 0.03, xa, RY, RY + 0.07, TZ0, TZ1, "TrimLine", only="-x")
            sl = lambda x: RY + TH * (xb - x) / (xb - xa) + 0.03
            for q, (z0, z1) in enumerate(((-5.8, -4.1), (-3.3, -1.6), (-0.8, 0.9))):   # skylights on the slope
                poly(f"tooth_sky{k}{q}", [(xa + 0.9, sl(xa + 0.9), z0), (xa + 2.4, sl(xa + 2.4), z0), (xa + 2.4, sl(xa + 2.4), z1), (xa + 0.9, sl(xa + 0.9), z1)], "Window")
            for q in range(7): z = TZ0 + 0.2 + (q + 0.5) * (TZ1 - TZ0 - 0.4) / 7; B(f"tooth_mul{k}{q}", xa - 0.02, xa - 0.01, RY + 0.15, RY + TH - 0.15, z - 0.05, z + 0.05, "Pillar", only="-x")
        for k, x in enumerate((-5.7, -4.8)):   # exhaust stacks, sooted at the top
            C(f"stack{k}", (x, RY, -5.4), (x, RY + 4.6 - k * 0.6, -5.4), 0.27, "SteelLo", 10)
            C(f"stack_soot{k}", (x, RY + 3.8 - k * 0.6, -5.4), (x, RY + 4.62 - k * 0.6, -5.4), 0.285, "Cable", 10)
            C(f"stack_cap{k}", (x, RY + 4.75 - k * 0.6, -5.4), (x, RY + 4.85 - k * 0.6, -5.4), 0.45, "Cable", 10)
            C(f"stack_band{k}", (x, RY + 1.0, -5.4), (x, RY + 1.15, -5.4), 0.29, "Hazard", 10)
        C("stack_strut", (-5.7, RY + 2.2, -5.4), (-4.8, RY + 2.2, -5.4), 0.04, "Metal", 4)
        GROUP = "Upper"
        WG = rect(WX - WT - 0.03, W + WT + 0.03, 1.4, D + WT + 0.03); YW = 6.7
        block("wing", WG, EXT_H, YW, "Facade", band="Metal", band_y=YW - 0.6)
        ew = edges(WG)
        for i, (a, b, u, L_, n) in enumerate(ew):
            if n[0] > 0.7: glazing("wing_clere", [a, b, (b[0] - n[0] * 0.3, b[1] - n[1] * 0.3), (a[0] - n[0] * 0.3, a[1] - n[1] * 0.3)], 5.1, 5.8, 1.2, edges_=[0])
            if n[1] > 0.7:
                decal("wing_num", a, u, (-n[0], -n[1]), L_ * 0.5, 5.65, 1.3, 1.1, 9, -0.012)
                ni_ = (-n[0], -n[1]); strip("wing_chevband", a, u, ni_, L_ * 0.5 - 2.4, L_ * 0.5 + 2.4, 0.0, -0.03, 4.82, 5.2, "SteelLo")
                for q in range(8):   # painted V chevrons on a dark band
                    tc = L_ * 0.5 + (q - 3.5) * 0.58
                    wall_poly(f"wing_chev{q}", a, u, ni_, -0.035, [(tc - 0.24, 5.14), (tc - 0.12, 5.14), (tc, 4.99), (tc + 0.12, 5.14), (tc + 0.24, 5.14), (tc, 4.87)], "Hazard")
        parapet_ring(WG, YW, 0.35, "MechanicTint", out=0.0, nm="wing_par")
        B("ac_unit", 2.0, 4.3, YW, YW + 0.9, 2.6, 4.2, "SteelLo")
        B("ac_grill", 2.1, 4.2, YW + 0.9, YW + 0.92, 2.7, 4.1, "Black")
        C("ac_fan", (5.6, YW, 3.4), (5.6, YW + 0.5, 3.4), 0.45, "SteelLo", 10)
        ladder("wing_ladder", (W + WT + 0.03, 4.6), (0.0, 1.0), 0.3, YW, (1.0, 0.0))
        # the outdoor gantry over the apron: two legs, runway beams back to the wing wall, a bridge with a hoist
        ZF = 10.0
        for k, x in enumerate((0.6, 7.2)):
            C(f"gan_leg{k}", (x, 0.2, ZF), (x, 5.6, ZF), 0.15, "Hazard", 8)
            B(f"gan_run{k}", x - 0.15, x + 0.15, 5.3, 5.6, D + 0.4, ZF + 0.15, "Hazard")
            C(f"gan_brace{k}", (x, 3.9, ZF), (x, 5.3, ZF - 1.3), 0.06, "Hazard", 4)
            B(f"gan_foot{k}", x - 0.3, x + 0.3, 0.0, 0.3, ZF - 0.3, ZF + 0.3, "SteelLo")
        B("gan_bridge", 0.45, 7.35, 5.0, 5.3, 8.0, 8.35, "SteelLo")
        B("gan_hoist", 3.6, 4.3, 4.55, 5.0, 7.95, 8.4, "WallDark")
        C("gan_cable", (3.95, 4.55, 8.17), (3.95, 2.4, 8.17), 0.015, "Metal", 4)
        B("gan_hook", 3.85, 4.05, 2.2, 2.4, 8.07, 8.27, "Black")
        # the lean-to shed on the back wall (ground-level, stays when the shell fades) and the pipe rack over it
        GROUP = "FacadeLower"
        ZB = -D - WT - 0.03
        H("shed", [(x, y, z) for x in (-6.2, -2.4) for (z, y) in ((ZB, 0.0), (ZB - 2.1, 0.0), (ZB - 2.1, 2.2), (ZB, 2.8))], "FacadeLow")
        H("shed_roof", [(x, y, z) for x in (-6.4, -2.2) for (z, y) in ((ZB, 2.85), (ZB - 2.4, 2.15), (ZB - 2.4, 2.25), (ZB, 2.95))], "SteelLo")
        B("shed_door", -2.41, -2.38, 0.15, 2.1, ZB - 1.8, ZB - 0.7, "WallDark", only="+x")
        B("shed_lamp", -2.42, -2.36, 2.15, 2.25, ZB - 1.4, ZB - 1.1, "LampA")
        GROUP = "FacadeUpper"
        for k, (yy, r) in enumerate(((3.35, 0.08), (3.6, 0.06), (3.82, 0.05))):
            C(f"rack_pipe{k}", (-2.2, yy, ZB - 0.3), (6.8, yy, ZB - 0.3), r, ["SteelLo", "Hazard", "Metal"][k], 6)
        for k in range(5): x = -1.6 + k * 2.0; B(f"rack_brk{k}", x - 0.05, x + 0.05, 3.2, 3.95, ZB - 0.45, ZB, "Metal")
        C("rack_riser", (6.8, 3.35, ZB - 0.3), (6.8, 4.7, ZB - 0.3), 0.08, "SteelLo", 6)
        C("rack_over", (6.8, 4.7, ZB - 0.3), (6.8, 4.7, -D + 0.6), 0.08, "SteelLo", 6)
        # fuel and gas outside the west wall, on a frame
        GROUP = "FacadeLower"
        XT = -W - WT - 0.03
        B("tank_pad", XT - 2.6, XT - 0.2, 0.0, 0.15, -5.2, -0.4, "Plinth")
        for z in (-4.3, -1.6): B(f"tank_saddle{z}", XT - 2.1, XT - 0.7, 0.15, 0.7, z - 0.12, z + 0.12, "Hazard")
        C("tank", (XT - 1.4, 1.2, -4.9), (XT - 1.4, 1.2, -1.0), 0.6, "Metal", 12)
        for z in (-4.9, -1.0): S(f"tank_end{z}", XT - 1.4, 1.2, z, 0.6, "Metal", 1)
        C("tank_band", (XT - 1.4, 1.2, -3.0), (XT - 1.4, 1.2, -2.8), 0.62, "MechanicTint", 12)
        C("tank_pipe", (XT - 1.4, 1.85, -2.0), (XT - 1.4, 2.3, -2.0), 0.05, "SteelLo", 4)
        C("tank_pipe2", (XT - 1.4, 2.3, -2.0), (XT, 2.3, -2.0), 0.05, "SteelLo", 4)
        for k in range(3): C(f"gas{k}", (XT - 0.6 - k * 0.45, 0.15, -0.8), (XT - 0.6 - k * 0.45, 1.45, -0.8), 0.18, "Red", 8)
        GROUP = "FacadeLower"
        # the loading apron in front of the roll-up: hazard stripes along its edge, oil stains, bollards
        B("apron", WX - 0.2, W + 0.55, 0.0, 0.2, D + 0.6, ZF + 0.5, "Plinth")
        for k in range(9): x0 = WX + k * 0.8; flat(f"apron_haz{k}", [(x0, ZF + 0.45), (x0 + 0.4, ZF + 0.45), (x0 + 0.75, ZF), (x0 + 0.35, ZF)], 0.205, "Hazard")
        flat_decal("apron_oil0", 3.4, 8.2, 2.2, 1.4, 0.206, 11, 0.3, sub=(0.0, 0.0, 1.0, 0.55))
        flat_decal("apron_oil1", 5.6, 7.3, 1.4, 1.0, 0.207, 11, -0.6, sub=(0.0, 0.0, 1.0, 0.55))
        for k, x in enumerate((WX, W + 0.3)): C(f"bollard{k}", (x, 0.2, ZF + 0.3), (x, 1.05, ZF + 0.3), 0.11, "Hazard", 8)
    else:
        R = shell_walls(P, DOOR)
        R.append([M_BENCH[0] - M_BHX, M_BENCH[0] + M_BHX, M_BENCH[1] - M_BHZ, M_BENCH[1] + M_BHZ]); I_BENCH = len(R) - 1
        R.append([PIGEON[0], PIGEON[1], -D, -D + 0.4])
        R.append([TOOLS[0], TOOLS[1], -D, -D + 0.45])
        R.append(list(RACKS))
        R.append([LTABLE[0] - LTABLE[2], LTABLE[0] + LTABLE[2], LTABLE[1] - LTABLE[3], LTABLE[1] + LTABLE[3]])
        R.append([LIFT[0] - LIFT[2], LIFT[0] + LIFT[2], LIFT[1] - LIFT[3], LIFT[1] + LIFT[3]])
        gx, gz = GANTRY
        for sx in (-1, 1): R.append([gx + sx * 1.4 - 0.25, gx + sx * 1.4 + 0.25, gz - 0.6, gz + 0.6])
        R.append([gx - 0.55, gx + 0.55, gz - 0.45, gz + 0.45])
        for c in CRATES: R.append(list(c))
        for x, z in DRUMS: R.append([x - 0.35, x + 0.35, z - 0.35, z + 0.35])
        R.append([CART[0] - 0.5, CART[0] + 0.5, CART[1] - 0.35, CART[1] + 0.35])
        R.append([M_MAST[0] - 0.2, M_MAST[0] + 0.2, M_MAST[1] - 0.2, M_MAST[1] + 0.2])
        WALLS = [[round(v, 3) for v in r] for r in R]
        M_SPOTS = rs([["orders", (PIGEON[0] + PIGEON[1]) / 2, -D + 1.1, math.pi, "Idle", [5, 10]],
                      ["toolWall", (TOOLS[0] + TOOLS[1]) / 2, -D + 1.1, math.pi, "Idle", [4, 8]],
                      ["parts", (RACKS[0] + RACKS[1]) / 2, RACKS[3] + 0.8, math.pi, "Idle", [4, 8]],
                      ["layoutTable", LTABLE[0], LTABLE[1] + LTABLE[3] + 0.75, math.pi, "Idle", [5, 10]],
                      ["lift", LIFT[0], LIFT[1] + LIFT[3] + 0.8, math.pi, "Idle", [5, 10]],
                      ["gantry", GANTRY[0], GANTRY[1] - 1.4, 0.0, "Idle", [5, 10]]])
        LAYOUT = {"name": BLD, "W": W, "D": D, "F": F, "footprint": [[round(x, 3), round(z, 3)] for x, z in offset(P, WT)],
                  "interior": [list(p) for p in P], "door": [DOOR_X, 2.0], "doorIn": [DOOR_X, 0.8], "radius": M_R,
                  "bench": {"x": m_front[0], "z": round(m_front[1], 3), "n": list(m_n), "topY": round(F + 0.9, 3), "size": [1.2, 0.6], "workIn": 0.14},
                  "workMark": M_WORK, "podMark": M_POD, "mast": list(M_MAST), "spots": M_SPOTS, "walls": WALLS,
                  "bayDoor": {"x0": W - SHUTTER[2], "x1": W - SHUTTER[1], "z": D}}
        pts = {"work": M_WORK, "pod": M_POD, "doorIn": [DOOR_X, 0.8, 0.0], **{s[0]: s[1:4] for s in M_SPOTS}}
        FAILS = run_checks(LAYOUT, P, (DOOR_X, 2.0), "mechanic", M_R, pts, skips={"work": (I_BENCH,)})

        shell(P, "MechanicTint", "FloorShop", DOOR, sign=("SHOP", "MECHANIC", 2.4, -D), shutter=SHUTTER)
        # the bench on the back wall, its top centre kept clear
        bx0, bx1 = M_BENCH[0] - M_BHX, M_BENCH[0] + M_BHX; bz0, bz1 = M_BENCH[1] - M_BHZ, M_BENCH[1] + M_BHZ
        B("m_bench_body", bx0 + 0.04, bx1 - 0.04, F, F + 0.86, bz0, bz1 - 0.05, "Pillar")
        B("m_bench_top", bx0, bx1, F + 0.86, F + 0.9, bz0, bz1, "Metal")
        B("m_bench_edge", bx0 + 0.02, bx1 - 0.02, F + 0.82, F + 0.88, bz1, bz1 + 0.012, "MechanicTint", only="front")
        B("m_bench_kick", bx0 + 0.06, bx1 - 0.06, F, F + 0.1, bz1 - 0.07, bz1 - 0.05, "MechanicTint", only="front")
        B("m_vise", bx1 - 0.22, bx1 - 0.06, F + 0.9, F + 1.02, bz0 + 0.05, bz0 + 0.25, "WallDark")
        B("m_stamp", bx0 + 0.06, bx0 + 0.2, F + 0.9, F + 0.98, bz0 + 0.06, bz0 + 0.2, "Red")
        B("m_orders_pile", bx0 + 0.26, bx0 + 0.5, F + 0.9, F + 0.93, bz0 + 0.06, bz0 + 0.22, "Chart")
        B("m_mat", bx0 - 0.1, bx1 + 0.1, F, F + 0.012, bz1 + 0.02, bz1 + 0.95, "Navy", only="top")
        B("m_mat_edge", bx0 - 0.1, bx1 + 0.1, F, F + 0.014, bz1 + 0.95, bz1 + 0.97, "MechanicTint", only="top")
        C("m_lamp_post", (bx1 - 0.1, F + 0.9, -D + 0.1), (bx1 - 0.1, F + 1.6, -D + 0.1), 0.02, "Brass", 6)
        C("m_lamp", (bx1 - 0.1, F + 1.6, -D + 0.1), (bx1 - 0.1, F + 1.45, bz0 + 0.35), 0.06, "Brass", 8, r2=0.12)
        # work-order pigeonholes (face +z)
        zf = -D + 0.4
        B("m_pigeon", PIGEON[0], PIGEON[1], F, F + 1.35, -D, zf, "Pillar")
        B("m_pigeon_cap", PIGEON[0] - 0.02, PIGEON[1] + 0.02, F + 1.35, F + 1.39, -D, zf + 0.02, "MechanicTint")
        nc = int((PIGEON[1] - PIGEON[0]) / 0.5)
        for r_ in range(4):
            for c in range(nc):
                x = PIGEON[0] + 0.08 + c * (PIGEON[1] - PIGEON[0] - 0.08) / nc; y = F + 0.12 + r_ * 0.3
                B(f"m_hole{r_}{c}", x, x + 0.42, y, y + 0.24, zf, zf + 0.002, "SteelLo", only="front")
                if (r_ * nc + c) % 3: B(f"m_order{r_}{c}", x + 0.06, x + 0.36, y + 0.03, y + 0.2, zf + 0.002, zf + 0.005, "Chart", only="front")
        T("m_orders_label", "WORK ORDERS", (PIGEON[0] + PIGEON[1]) / 2, F + 1.43, zf - 0.05, 0.14, "SignText", "CENTER")
        # tool wall: pegboard with tools hung, a tool chest under it
        B("m_peg", TOOLS[0], TOOLS[1], F + 0.75, F + 1.75, -D, -D + 0.03, "SteelLo", only="front")
        B("m_peg_rim", TOOLS[0] - 0.03, TOOLS[1] + 0.03, F + 1.75, F + 1.79, -D, -D + 0.06, "MechanicTint")
        for k, (dx, w, h, mm) in enumerate(((0.2, 0.05, 0.55, "Metal"), (0.45, 0.05, 0.45, "Metal"), (0.7, 0.06, 0.35, "Metal"), (1.0, 0.26, 0.08, "Red"),
                                             (1.45, 0.05, 0.6, "BrassDk"), (1.75, 0.34, 0.06, "Metal"), (2.3, 0.06, 0.5, "Hazard"), (2.6, 0.05, 0.4, "Metal"))):
            x = TOOLS[0] + dx; B(f"m_tool{k}", x, x + w, F + 1.6 - h, F + 1.6, -D + 0.03, -D + 0.08, mm)
            B(f"m_hook{k}", x + w / 2 - 0.01, x + w / 2 + 0.01, F + 1.6, F + 1.65, -D + 0.03, -D + 0.1, "Black")
        B("m_tool_chest", TOOLS[0] + 0.2, TOOLS[1] - 0.2, F, F + 0.6, -D, -D + 0.45, "Red")
        for k in range(3): B(f"m_chest_drw{k}", TOOLS[0] + 0.3, TOOLS[1] - 0.3, F + 0.08 + k * 0.16, F + 0.2 + k * 0.16, -D + 0.45, -D + 0.46, "SteelLo", only="front")
        # parts racks: a free-standing run facing +z, three shelves of boxes, a low tinted kick and a back panel
        rx0, rx1, rz0, rz1 = RACKS
        B("m_rack_back", rx0, rx1, F, F + 1.5, rz0, rz0 + 0.03, "Pillar")
        for xx in (rx0, (rx0 + rx1) / 2, rx1): B(f"m_rack_up{xx:.1f}", xx - 0.04, xx + 0.04, F, F + 1.5, rz0, rz1, "Metal")
        B("m_rack_kick", rx0, rx1, F, F + 0.12, rz1 - 0.03, rz1, "MechanicTint")
        for r_ in range(3):
            y = F + 0.12 + r_ * 0.46
            B(f"m_shelf{r_}", rx0, rx1, y, y + 0.04, rz0, rz1, "MechanicTint" if r_ == 2 else "Metal")
            for c in range(5):
                x = rx0 + 0.1 + c * 0.5
                if (r_ + c) % 4: B(f"m_box{r_}{c}", x, x + 0.4, y + 0.04, y + 0.24 + 0.06 * ((r_ + c) % 3), rz0 + 0.06, rz1 - 0.06, ["BrassDk", "SteelLo", "Hazard", "BrassDk"][(r_ * 3 + c) % 4])
        B("m_rack_top", rx0 - 0.02, rx1 + 0.02, F + 1.5, F + 1.54, rz0, rz1, "MechanicTint")
        T("m_rack_label", "PARTS", (rx0 + rx1) / 2, F + 1.56, rz0 + 0.05, 0.2, "SignText", "CENTER")
        # the layout table: a droid opened up, parts laid out
        lx, lz, lw, ld = LTABLE
        B("lt_body", lx - lw + 0.06, lx + lw - 0.06, F, F + 0.82, lz - ld + 0.06, lz + ld - 0.06, "Pillar")
        B("lt_top", lx - lw, lx + lw, F + 0.82, F + 0.86, lz - ld, lz + ld, "Metal")
        B("lt_edge", lx - lw, lx + lw, F + 0.8, F + 0.86, lz + ld, lz + ld + 0.012, "MechanicTint", only="front")
        S("lt_head", lx - 0.5, F + 1.0, lz, 0.18, "SteelLo", 1)
        C("lt_arm", (lx - 0.1, F + 0.9, lz - 0.15), (lx + 0.6, F + 0.9, lz - 0.2), 0.05, "Metal", 6)
        C("lt_leg", (lx + 0.1, F + 0.9, lz + 0.2), (lx + 0.8, F + 0.9, lz + 0.25), 0.06, "BrassDk", 6)
        for k in range(4): B(f"lt_part{k}", lx - 0.9 + k * 0.22, lx - 0.78 + k * 0.22, F + 0.86, F + 0.9, lz + 0.2, lz + 0.35, ["Brass", "Metal", "Red", "Metal"][k])
        # the droid lift: a raised platform with corner posts and tinted edges
        fx, fz, fw, fd = LIFT
        B("lift_plat", fx - fw, fx + fw, F, F + 0.25, fz - fd, fz + fd, "Pillar")
        B("lift_deck", fx - fw + 0.08, fx + fw - 0.08, F + 0.25, F + 0.27, fz - fd + 0.08, fz + fd - 0.08, "SteelLo")
        for k, (a_, b_, c_, d_) in enumerate(((fx - fw, fx + fw, fz + fd - 0.06, fz + fd), (fx - fw, fx + fw, fz - fd, fz - fd + 0.06))):
            B(f"lift_edge{k}", a_, b_, F + 0.25, F + 0.28, c_, d_, "MechanicTint")
        for sx in (-1, 1):
            for sz in (-1, 1): C(f"lift_post{sx}{sz}", (fx + sx * (fw - 0.1), F + 0.25, fz + sz * (fd - 0.1)), (fx + sx * (fw - 0.1), F + 1.6, fz + sz * (fd - 0.1)), 0.05, "Hazard", 6)
        B("lift_ctrl", fx + fw + 0.05, fx + fw + 0.25, F + 0.8, F + 1.2, fz - 0.2, fz + 0.2, "WallDark")
        # the vehicle bay: the engine gantry over a chassis stand inside a dashed hazard bay
        gx, gz = GANTRY
        for sx in (-1, 1):
            lx_ = gx + sx * 1.4
            for sz in (-1, 1): C(f"m_g_leg{sx}{sz}", (lx_, F, gz + sz * 0.55), (lx_, F + 2.2, gz), 0.05, "Hazard", 6)
            B(f"m_g_foot{sx}", lx_ - 0.08, lx_ + 0.08, F, F + 0.08, gz - 0.6, gz + 0.6, "Pillar")
        B("m_g_beam", gx - 1.5, gx + 1.5, F + 2.2, F + 2.34, gz - 0.07, gz + 0.07, "Hazard")
        B("m_g_trolley", gx - 0.15, gx + 0.15, F + 2.08, F + 2.2, gz - 0.12, gz + 0.12, "WallDark")
        C("m_g_chain", (gx, F + 2.08, gz), (gx, F + 1.35, gz), 0.02, "Metal", 4)
        C("m_g_hook", (gx - 0.08, F + 1.32, gz), (gx + 0.08, F + 1.32, gz), 0.04, "Brass", 6)
        B("m_stand", gx - 0.5, gx + 0.5, F, F + 0.55, gz - 0.4, gz + 0.4, "Pillar")
        B("m_stand_top", gx - 0.55, gx + 0.55, F + 0.55, F + 0.6, gz - 0.45, gz + 0.45, "MechanicTint")
        C("m_chassis", (gx - 0.4, F + 0.82, gz), (gx + 0.4, F + 0.82, gz), 0.22, "WallDark", 12)
        S("m_chassis_dome", gx, F + 0.95, gz, 0.2, "Metal", 1)
        bw_, bd_ = 2.0, 1.35
        for k in range(9):
            for q, zz in enumerate((gz - bd_, gz + bd_)):
                x = gx - bw_ + k * (2 * bw_) / 9; B(f"bay_d{q}{k}", x, x + 0.22, F, F + 0.006, zz - 0.05, zz + 0.05, "Hazard", only="top")
        for k in range(6):
            for q, x in enumerate((gx - bw_, gx + bw_)):
                z = gz - bd_ + k * (2 * bd_) / 6; B(f"bay_s{q}{k}", x - 0.05, x + 0.05, F, F + 0.006, z, z + 0.22, "Hazard", only="top")
        # crates, drums, the parts cart
        for k, (x0, x1, z0, z1) in enumerate(CRATES):
            B(f"m_crate{k}", x0, x1, F, F + 0.7 - 0.15 * k, z0, z1, "BrassDk")
            B(f"m_crate_band{k}", x0 - 0.01, x1 + 0.01, F + 0.4, F + 0.45, z0 - 0.01, z1 + 0.01, "MechanicTint")
        B("m_crate_top", CRATES[0][0] + 0.1, CRATES[0][1] - 0.1, F + 0.7, F + 1.15, CRATES[0][2] + 0.2, CRATES[0][2] + 1.0, "Pillar")
        T("m_crate_stencil", "PARTS", (CRATES[0][0] + CRATES[0][1]) / 2, F + 0.15, CRATES[0][3] + 0.005, 0.14, "Hazard", "CENTER")
        for k, (x, z) in enumerate(DRUMS):
            C(f"m_drum{k}", (x, F, z), (x, F + 0.85, z), 0.3, "Red" if k != 1 else "Navy", 12)
            for yy in (0.28, 0.58): ring(f"m_drum_hoop{k}{yy}", x, z, 0.29, 0.31, F + yy, "BrassDk", 12)
        cx_, cz_ = CART
        B("cart_body", cx_ - 0.45, cx_ + 0.45, F + 0.15, F + 0.75, cz_ - 0.3, cz_ + 0.3, "Red")
        B("cart_top", cx_ - 0.48, cx_ + 0.48, F + 0.75, F + 0.79, cz_ - 0.33, cz_ + 0.33, "Metal")
        for k in range(3): B(f"cart_drw{k}", cx_ - 0.4, cx_ + 0.4, F + 0.22 + k * 0.17, F + 0.34 + k * 0.17, cz_ + 0.3, cz_ + 0.31, "SteelLo", only="front")
        C("cart_handle", (cx_ + 0.5, F + 0.9, cz_ - 0.25), (cx_ + 0.5, F + 0.9, cz_ + 0.25), 0.02, "MechanicTint", 6)
        B("cart_box", cx_ - 0.35, cx_ + 0.05, F + 0.79, F + 0.95, cz_ - 0.2, cz_ + 0.2, "BrassDk")
        pod(1, M_POD[0], M_POD[1], M_MAST[0], M_MAST[1], "MechanicTint")
        buoy(0, W - 0.1, -0.2)

# ================= finish: one mesh per group, export
dg = bpy.context.evaluated_depsgraph_get(); mats = list(dict.fromkeys(M.values())); midx = {m.name: i for i, m in enumerate(mats)}
tris = {}
for g, objs in OBJ.items():   # weathered skin: world-projected atlas UVs
    for o in objs:
        if not o.data.uv_layers and o.data.materials[0].name in SKINS: skin_uv(o)
dg = bpy.context.evaluated_depsgraph_get(); dg.update()
for g, objs in OBJ.items():
    bm_all = bmesh.new(); used = set()
    for o in objs:
        me = o.evaluated_get(dg).to_mesh(); me.transform(o.matrix_world)
        for p in me.polygons: p.material_index = midx[o.data.materials[min(p.material_index, len(o.data.materials) - 1)].name]
        used.add(o.data.materials[0].name)
        bm_all.from_mesh(me); o.evaluated_get(dg).to_mesh_clear()
    # the camera is always above the deck: drop every face that looks straight down (box bottoms, undersides)
    # (the exterior's upper storeys keep theirs: cantilevered decks and overhangs are seen from below in the low views)
    if g != "Upper": bm_all.normal_update(); bmesh.ops.delete(bm_all, geom=[f for f in bm_all.faces if f.normal.z < -0.99], context="FACES")
    me = bpy.data.meshes.new(g); bm_all.to_mesh(me); bm_all.free()
    for m in mats: me.materials.append(m)
    for o in objs: bpy.data.objects.remove(o)
    ob = bpy.data.objects.new(g, me); bpy.context.scene.collection.objects.link(ob)
    if g in ("Sweep", "Holo"):   # origin on the war table's axis, so the page can spin the sweep
        me.transform(Matrix.Translation((-TABLE[0], TABLE[1], 0))); ob.location = (TABLE[0], -TABLE[1], 0)
    tris[g] = sum(len(p.vertices) - 2 for p in me.polygons)
NAME = BLD + ("_ext" if EXT else "")
print("STATS", NAME, tris, "total", sum(tris.values()))
os.makedirs(OUT, exist_ok=True)
if not EXT: json.dump(LAYOUT, open(os.path.join(OUT, BLD + "_layout.json"), "w"), indent=1)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, NAME + ".blend"))
bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, NAME + ".glb"), export_format="GLB", export_yup=True)
print("SAVED", NAME)
