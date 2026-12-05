# Exterior LOD of the v6 crew room (exec'd from room6.py after the interior is exported; uses its helpers and layout6 names).
# A weathered sci-fi building: textured facade modules (mkext6.py paints the atlas: grime under sills and parapets, rust from bolts
# and vents, cracks from window corners, patched panels, faded stencils, splash staining at the base), framed windows with some lit
# panes, a lit clerestory over the pavilion, conduits, downpipes, a riveted plinth, two dented panels, warning lamps at the door;
# on the roof: a patched, stained membrane, skylights, HVAC units with heat-sink fins, cable runs, an antenna cluster, and the sign.
# Nodes: Base (plinth, lower facade, the door), FacadeUpper (upper facade, windows, bands, canopy, clerestory, pipes), Roof.
# Materials the page tints to the room colour: SignTint (the sign's lit face, emissive white: tint its emissive), BandTint (the
# painted band under each parapet: a white, chipped paint texture: tint by multiplying its base colour, the chips stay dark).
import json
OBJ.clear()
X = json.load(open(os.path.join(HERE, "ext6.json"))); REG = X["reg"]; NA = X["N"]
IM = {k: bpy.data.images.load(os.path.join(HERE, f)) for k, f in (("atlas", "ext6_atlas.png"), ("rough", "ext6_rough.png"), ("emit", "ext6_emit.png"))}
IM["rough"].colorspace_settings.name = "Non-Color"
def tmat(name, rough_map=True, emit=False, rough=0.85):
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    t = nt.nodes.new("ShaderNodeTexImage"); t.image = IM["atlas"]; nt.links.new(t.outputs[0], b.inputs["Base Color"])
    b.inputs["Metallic"].default_value = 0.0; b.inputs["Roughness"].default_value = rough
    if rough_map:
        tr = nt.nodes.new("ShaderNodeTexImage"); tr.image = IM["rough"]; sp = nt.nodes.new("ShaderNodeSeparateColor")
        nt.links.new(tr.outputs[0], sp.inputs[0]); nt.links.new(sp.outputs[1], b.inputs["Roughness"])
    if emit:
        te = nt.nodes.new("ShaderNodeTexImage"); te.image = IM["emit"]; nt.links.new(te.outputs[0], b.inputs["Emission Color"]); b.inputs["Emission Strength"].default_value = 1.0
    M[name] = m; return m
tmat("ExtWall"); tmat("ExtWin", rough_map=False, emit=True, rough=0.2); tmat("BandTint"); tmat("RoofMat"); tmat("Solar", rough_map=False, rough=0.25)
M["Solar"].node_tree.nodes["Principled BSDF"].inputs["Metallic"].default_value = 0.4
for _n, _f in (("BandTint", 0.98), ("RoofMat", 0.99)):   # a base-colour factor keeps the optimiser from merging them into ExtWall
    _nt = M[_n].node_tree; _t = [q for q in _nt.nodes if q.type == "TEX_IMAGE" and q.image == IM["atlas"]][0]; _mx = _nt.nodes.new("ShaderNodeMix")
    _mx.data_type = "RGBA"; _mx.blend_type = "MULTIPLY"; _mx.inputs["Factor"].default_value = 1.0; _mx.inputs[7].default_value = (_f, _f, _f, 1)
    _nt.links.new(_t.outputs[0], _mx.inputs[6]); _nt.links.new(_mx.outputs[2], _nt.nodes["Principled BSDF"].inputs["Base Color"])
mat("ExtTrim", (0.05, 0.052, 0.056), 0.5, 0.55)
mat("ExtMetal", (0.16, 0.165, 0.17), 0.6, 0.5)
mat("Plinth", (0.06, 0.06, 0.058), 0.0, 0.9)
mat("SkyGlass", (0.06, 0.09, 0.12), 0.3, 0.1, em=(0.5, 0.7, 0.9), es=0.25)
mat("SignTint", (0.02, 0.02, 0.02), 0.0, 0.4, em=(1, 1, 1), es=2.5)
mat("SignInk", (0.012, 0.012, 0.014), 0.0, 0.7)
mat("WarnLamp", (0.3, 0.12, 0.0), 0.0, 0.4, em=(1.0, 0.45, 0.05), es=4.0)
mat("Cable", (0.015, 0.015, 0.017), 0.0, 0.6)
mat("Soil", (0.035, 0.025, 0.018), 0.0, 0.95)
mat("Leaf2", (0.03, 0.12, 0.035), 0.0, 0.8)
mat("Leaf3", (0.09, 0.2, 0.05), 0.0, 0.8)

def ruv(key, fu, fv):
    x0, y0, x1, y1 = REG[key]; return ((x0 + 0.5 + fu * (x1 - x0 - 1)) / NA, 1 - (y0 + 0.5 + fv * (y1 - y0 - 1)) / NA)
def poly(name, pts, uvs, m, normal=None):
    """one face from three.js points (x, y, z) with atlas uvs; turned to face `normal` (three.js x, z) if given"""
    bm = bmesh.new(); lay = bm.loops.layers.uv.new("UVMap")
    f = bm.faces.new([bm.verts.new((p[0], -p[2], p[1])) for p in pts])
    for l, uv in zip(f.loops, uvs): l[lay].uv = uv
    f.normal_update()
    if normal is not None and f.normal.x * normal[0] - f.normal.y * normal[1] < 0: f.normal_flip()
    return link(bm, name, m)
def grid(name, pts_fn, nu, nv, uv_fn, m, normal, dent=None):
    """a (nu x nv)-quad sheet: pts_fn(fu, fv) -> point, uv_fn(fu, fv) -> uv; dent = (fu, fv, depth) pushes that vertex in"""
    bm = bmesh.new(); lay = bm.loops.layers.uv.new("UVMap"); V = {}
    for i in range(nu + 1):
        for j in range(nv + 1):
            p = list(pts_fn(i / nu, j / nv))
            if dent and (i, j) == dent[:2]: p[0] -= normal[0] * dent[2]; p[2] -= normal[1] * dent[2]
            V[i, j] = bm.verts.new((p[0], -p[2], p[1]))
    for i in range(nu):
        for j in range(nv):
            f = bm.faces.new((V[i, j], V[i + 1, j], V[i + 1, j + 1], V[i, j + 1]))
            for l, (a, b) in zip(f.loops, ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))): l[lay].uv = uv_fn(a / nu, b / nv)
            f.normal_update()
            if f.normal.x * normal[0] - f.normal.y * normal[1] < -1e-6: f.normal_flip()
    return link(bm, name, m)
def prism(name, pts, y0, y1, m, sides=True, uvbox=None):
    bm = bmesh.new(); lay = bm.loops.layers.uv.new("UVMap")
    bot = [bm.verts.new((x, -z, y0)) for x, z in pts]; top = [bm.verts.new((x, -z, y1)) for x, z in pts]
    faces = [bm.faces.new(top), bm.faces.new(list(reversed(bot)))]
    if sides:
        for i in range(len(pts)): j = (i + 1) % len(pts); faces.append(bm.faces.new((bot[i], bot[j], top[j], top[i])))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if uvbox:
        k, (bx0, bx1, bz0, bz1) = uvbox
        for f in bm.faces:
            for l in f.loops: l[lay].uv = ruv(k, (l.vert.co.x - bx0) / (bx1 - bx0), (-l.vert.co.y - bz0) / (bz1 - bz0))
    return link(bm, name, m)

SH = 0.02                                                          # the facade stands 2 cm outside the footprint
OUTER = offset(POLY, EXT_T + SH)
def is_pav(a, b): return all(p[1] >= FRONT_Z - 1e-6 and PAV[0] - 1e-6 <= p[0] <= PAV[1] + 1e-6 for p in (a, b))
DOOR_EDGE = next(k for k, (a, b, n) in enumerate(EDGES) if n[1] > 0.5 and abs(a[1] - DOOR_Z) < 1e-6 and min(a[0], b[0]) < DOOR_X < max(a[0], b[0]))
LOW = 1.2
R = random.Random(66)
DENTS = {(2, 1), (9, 0)}                                           # (edge, module) of the two dented lower panels
def run(k):
    """edge k of the outer line, ordered left-to-right as seen from outside: start point, unit direction, length, normal"""
    a, b, n = EDGES[k]; A, Bp = OUTER[k], OUTER[(k + 1) % len(OUTER)]
    right = (n[1], -n[0]); d = (Bp[0] - A[0], Bp[1] - A[1])
    if d[0] * right[0] + d[1] * right[1] < 0: A, Bp = Bp, A
    L = math.hypot(Bp[0] - A[0], Bp[1] - A[1]); return A, ((Bp[0] - A[0]) / L, (Bp[1] - A[1]) / L), L, n
def facade_modules(k, s0, s1, kind, Hm, picks, tag):
    """facade modules over [s0, s1] metres along edge k: lower quad (Base) + upper quad (FacadeUpper), windows, vents"""
    global GROUP
    A, u, L, n = run(k); span = s1 - s0
    if span < 0.05: return
    nm = max(1, round(span / X["modw"])); mw = span / nm; ww, ws, wh = X["win"][kind]
    for i in range(nm):
        a0 = s0 + i * mw; var = picks(i, nm, mw); key = f"{kind}{var}"
        P = lambda fu, y, o=0.0: (A[0] + u[0] * (a0 + fu * mw) + n[0] * o, y, A[1] + u[1] * (a0 + fu * mw) + n[1] * o)
        for grp, y0, y1 in (("Base", 0.14, LOW), ("FacadeUpper", LOW, Hm)):
            GROUP = grp
            fv = lambda y: (Hm - y) / Hm
            dent = (1, 1, 0.07) if grp == "Base" and (k, i) in DENTS else None
            if dent:
                grid(f"fm{tag}{k}_{i}{grp}", lambda fu, fvv: P(fu, y1 + (y0 - y1) * fvv), 2, 2, lambda fu, fvv: ruv(key, fu, fv(y1 + (y0 - y1) * fvv)), "ExtWall", n, dent)
            else:
                poly(f"fm{tag}{k}_{i}{grp}", [P(0, y0), P(1, y0), P(1, y1), P(0, y1)], [ruv(key, 0, fv(y0)), ruv(key, 1, fv(y0)), ruv(key, 1, fv(y1)), ruv(key, 0, fv(y1))], "ExtWall", n)
        GROUP = "FacadeUpper"
        if var < 4 and mw > ww + 0.3:                                # a framed window, its sill
            f0, f1 = 0.5 - ww / 2 / mw, 0.5 + ww / 2 / mw; wk = f"win{'m' if kind == 'main' else 'p'}{R.randrange(3)}"
            poly(f"win{tag}{k}_{i}", [P(f0, ws, 0.03), P(f1, ws, 0.03), P(f1, wh, 0.03), P(f0, wh, 0.03)], [ruv(wk, 0, 1), ruv(wk, 1, 1), ruv(wk, 1, 0), ruv(wk, 0, 0)], "ExtWin", n)
            p0, p1 = P(f0 - 0.02, ws - 0.07, 0.0), P(f1 + 0.02, ws, 0.1)
            B(f"sill{tag}{k}_{i}", p0[0], p1[0], ws - 0.07, ws, p0[2], p1[2], "ExtMetal")
        if var == 5:                                                 # a vent grille where the texture's rust runs start
            vw, vb, vt = X["vent"][kind]; f0, f1 = 0.5 - vw / 2 / mw, 0.5 + vw / 2 / mw
            poly(f"vent{tag}{k}_{i}", [P(f0, vb, 0.02), P(f1, vb, 0.02), P(f1, vt, 0.02), P(f0, vt, 0.02)], [ruv("vent", 0, 1), ruv("vent", 1, 1), ruv("vent", 1, 0), ruv("vent", 0, 0)], "ExtWall", n)
def band_strip(k, s0, s1, y0, y1, tag, grp="FacadeUpper"):
    global GROUP
    GROUP = grp; A, u, L, n = run(k); s = s0
    while s < s1 - 0.01:
        e = min(s + 6.0, s1); P = lambda a, y: (A[0] + u[0] * a + n[0] * 0.015, y, A[1] + u[1] * a + n[1] * 0.015)
        key = "band" if tag == "b" else "plinth"
        poly(f"{tag}{k}_{s:.1f}", [P(s, y0), P(e, y0), P(e, y1), P(s, y1)], [ruv(key, 0, 1), ruv(key, (e - s) / 6, 1), ruv(key, (e - s) / 6, 0), ruv(key, 0, 0)], "BandTint" if tag == "b" else "ExtWall", n)
        s = e

# ---------------------------------------------------------------- the facade
DW = 2 * DOOR_HW + 1.2
for k, (a, b, n) in enumerate(EDGES):
    kind = "pav" if is_pav(a, b) else "main"; Hm = H_PAV if kind == "pav" else H_MAIN
    A, u, L, n = run(k)
    rr = random.Random(k * 7 + 3)
    def picks(i, nm, mw, rr=rr, k=k):
        if mw < 1.9: return rr.choice((5, 6, 7))
        if n[1] < -0.5 and i % 3 == 1: return 5                     # vents on the back walls
        return rr.choice((0, 1, 2, 3, 0, 1, 6, 7)) if rr.random() < 0.85 else 5
    if k == DOOR_EDGE:
        d0 = (DOOR_X - DW / 2) - A[0] if u[0] > 0 else A[0] - (DOOR_X + DW / 2); d1 = d0 + DW
        facade_modules(k, 0, d0, kind, Hm, lambda i, nm, mw: 4 if i == nm - 1 else 0, "L")     # the CREW stencil beside the door
        facade_modules(k, d1, L, kind, Hm, lambda i, nm, mw: (2, 3, 1)[i % 3], "R")
        P = lambda a_, y, o=0.0: (A[0] + u[0] * a_ + n[0] * o, y, A[1] + u[1] * a_ + n[1] * o)
        GROUP = "Base"
        poly("door", [P(d0, 0.14, 0.01), P(d1, 0.14, 0.01), P(d1, 2.55, 0.01), P(d0, 2.55, 0.01)], [ruv("door", 0, 1), ruv("door", 1, 1), ruv("door", 1, 0), ruv("door", 0, 0)], "ExtWin", n)
        GROUP = "FacadeUpper"
        fv = lambda y: (Hm - y) / Hm
        poly("door_over", [P(d0, 2.55), P(d1, 2.55), P(d1, Hm), P(d0, Hm)], [ruv("pav6", 0, fv(2.55)), ruv("pav6", 1, fv(2.55)), ruv("pav6", 1, fv(Hm)), ruv("pav6", 0, fv(Hm))], "ExtWall", n)
    else:
        facade_modules(k, 0, L, kind, Hm, picks, "")
    band_strip(k, 0, L, Hm - 0.35, Hm - 0.2, "b")
# the plinth: a dark ledge, riveted metal skirting on its face
GROUP = "Base"
PL = offset(POLY, EXT_T + 0.18)
prism("plinth", PL, -0.05, 0.14, "Plinth", sides=False)
for k, (a, b, n) in enumerate(edges(PL)):
    A, Bp = (a, b) if (b[0] - a[0]) * n[1] + (b[1] - a[1]) * -n[0] > 0 else (b, a)
    L = math.hypot(Bp[0] - A[0], Bp[1] - A[1]); u = ((Bp[0] - A[0]) / L, (Bp[1] - A[1]) / L); s = 0.0
    while s < L - 0.01:
        e = min(s + 6.0, L); P = lambda a_, y: (A[0] + u[0] * a_, y, A[1] + u[1] * a_)
        poly(f"pl{k}_{s:.1f}", [P(s, -0.05), P(e, -0.05), P(e, 0.14), P(s, 0.14)], [ruv("plinth", 0, 1), ruv("plinth", (e - s) / 6, 1), ruv("plinth", (e - s) / 6, 0), ruv("plinth", 0, 0)], "ExtWall", n)
        s = e
dz_ = OUTER[DOOR_EDGE][1]
B("door_step", DOOR_X - DOOR_HW - 0.5, DOOR_X + DOOR_HW + 0.5, 0.0, 0.14, dz_, dz_ + 1.3, "Plinth")
for sx in (-1, 1):                                                  # warning lamps either side of the door, under little hoods
    x = DOOR_X + sx * (DW / 2 + 0.25)
    B(f"warn{sx}", x - 0.09, x + 0.09, 2.2, 2.36, dz_, dz_ + 0.12, "WarnLamp")
    B(f"warn_hood{sx}", x - 0.13, x + 0.13, 2.36, 2.4, dz_, dz_ + 0.2, "ExtTrim")
# ---------------------------------------------------------------- canopy, pipes
GROUP = "FacadeUpper"
zc = FRONT_Z + EXT_T + SH; cx0, cx1 = PAV[0] - EXT_T - SH, PAV[1] + EXT_T + SH
cz_ = dz_
B("canopy", DOOR_X - 2.8, DOOR_X + 2.8, 2.62, 2.74, cz_, cz_ + 2.0, "ExtTrim")
B("canopy_fascia", DOOR_X - 2.85, DOOR_X + 2.85, 2.56, 2.8, cz_ + 1.95, cz_ + 2.05, "ExtMetal")
for sx in (-1, 1): C(f"canopy_rod{sx}", (DOOR_X + sx * 2.5, H_PAV - 0.05, cz_), (DOOR_X + sx * 2.5, 2.76, cz_ + 1.9), 0.03, "ExtMetal", 6)
def downpipe(tag, x, z, n, H):
    x, z = x + n[0] * 0.12, z + n[1] * 0.12
    C(f"dp{tag}", (x, 0.25, z), (x, H + 0.15, z), 0.07, "ExtMetal", 6)
    C(f"dp_shoe{tag}", (x, 0.25, z), (x + n[0] * 0.25, 0.14, z + n[1] * 0.25), 0.07, "ExtMetal", 6)
    for y in (1.2, 2.6): B(f"dp_clip{tag}{y}", x - 0.09, x + 0.09, y, y + 0.05, z - 0.09, z + 0.09, "ExtTrim")
# downpipes near the corners where the roof drains are
def at(k, s):
    A, u, L, n = run(k); s = s if s >= 0 else L + s; return A[0] + u[0] * s, A[1] + u[1] * s, n
for j, (k, s) in enumerate([(next(i for i, e in enumerate(EDGES) if e[2][0] > 0.5), 1.0), (next(i for i, e in enumerate(EDGES) if e[2][0] > 0.5), -1.0),
                           (next(i for i, e in enumerate(EDGES) if e[2][0] < -0.5), 3.0), (DOOR_EDGE, -0.5)]):
    x, z, n = at(k, s); downpipe(j, x, z, n, H_PAV if k == DOOR_EDGE else H_MAIN)
# a conduit run along the back wall with junction boxes, a riser on the right wall
kb = max(range(len(EDGES)), key=lambda i: (EDGES[i][2][1] < -0.5) * abs(EDGES[i][0][0] - EDGES[i][1][0]))
A, u, L, n = run(kb); y = H_MAIN - 0.55
p0 = (A[0] + u[0] * 1.5 + n[0] * 0.1, y, A[1] + u[1] * 1.5 + n[1] * 0.1); p1 = (A[0] + u[0] * (L - 1.5) + n[0] * 0.1, y, A[1] + u[1] * (L - 1.5) + n[1] * 0.1)
C("conduit_b", p0, p1, 0.06, "ExtMetal", 6); C("conduit_b2", (p0[0], y - 0.16, p0[2]), (p1[0], y - 0.16, p1[2]), 0.04, "ExtTrim", 6)
for t in (0.25, 0.6):
    q = (p0[0] + (p1[0] - p0[0]) * t, p0[2] + (p1[2] - p0[2]) * t)
    B(f"jbox{t}", q[0] - 0.25, q[0] + 0.25, y - 0.45, y + 0.12, q[1] - n[1] * 0.1, q[1] + n[1] * 0.08, "ExtTrim")
kr = next(i for i, e in enumerate(EDGES) if e[2][0] > 0.5); x, z, n = at(kr, 4.0)
C("riser", (x + n[0] * 0.1, 0.9, z), (x + n[0] * 0.1, H_MAIN + 0.3, z), 0.08, "ExtMetal", 6)
B("riser_box", x, x + n[0] * 0.25, 0.5, 1.0, z - 0.3, z + 0.3, "ExtTrim")
# ---------------------------------------------------------------- the ground roof (terrace)
GROUP = "Roof"
MAIN_POLY = [p for i, p in enumerate(POLY) if i not in (5, 6, 7, 8)]
RM = offset(MAIN_POLY, EXT_T + SH)
RB = ("roof", tuple(X["roofBox"]))
prism("roof_main", RM, H_MAIN, LV1, "RoofMat", uvbox=RB)
def parapet(tag, poly_, y, hgt=0.45, th=0.25, skip=(), m="ExtTrim"):
    for k, (a, b, n) in enumerate(edges(poly_)):
        if k in skip: continue
        if n[0] == 0: B(f"par{tag}{k}", min(a[0], b[0]), max(a[0], b[0]), y, y + hgt, a[1], a[1] - n[1] * th, m)
        else: B(f"par{tag}{k}", a[0], a[0] - n[0] * th, y, y + hgt, min(a[1], b[1]), max(a[1], b[1]), m)
parapet("m", RM, LV1)
for j, (x0, x1, z0, z1) in enumerate(X["sky"]):
    B(f"sky{j}", x0, x1, LV1, LV1 + 0.25, z0, z1, "ExtTrim")
    B(f"skyg{j}", x0 + 0.12, x1 - 0.12, LV1 + 0.25, LV1 + 0.3, z0 + 0.12, z1 - 0.12, "SkyGlass")
    nrib = int((x1 - x0) // 3.0)
    for rr_ in range(1, nrib): xr = x0 + rr_ * (x1 - x0) / nrib; B(f"skyr{j}{rr_}", xr - 0.05, xr + 0.05, LV1 + 0.25, LV1 + 0.33, z0, z1, "ExtTrim")
hx_, hz_ = X["hatch"]
B("hatch", hx_ - 0.45, hx_ + 0.45, LV1, LV1 + 0.35, hz_ - 0.45, hz_ + 0.45, "ExtMetal")
B("hatch_lid", hx_ - 0.5, hx_ + 0.5, LV1 + 0.35, LV1 + 0.4, hz_ - 0.5, hz_ + 0.5, "ExtTrim")
# the roof garden over the office: planter beds, shrubs, a pergola, two benches
gx0, gx1, gz0, gz1 = -W + 0.9, OFFICE[1] - 0.6, L2[3] + 0.8, OFFICE[3] - 0.5
for j in range(3):
    bx = gx0 + 0.3 + j * (gx1 - gx0 - 0.6) / 3; bw = (gx1 - gx0 - 0.6) / 3 - 0.6
    B(f"bed{j}", bx, bx + bw, LV1, LV1 + 0.5, gz1 - 1.3, gz1 - 0.2, "Pot")
    B(f"bed_soil{j}", bx + 0.06, bx + bw - 0.06, LV1 + 0.5, LV1 + 0.53, gz1 - 1.24, gz1 - 0.26, "Soil")
    for ri, (a0, a1, c0, c1) in enumerate(((bx - 0.04, bx + bw + 0.04, gz1 - 1.34, gz1 - 1.22), (bx - 0.04, bx + bw + 0.04, gz1 - 0.28, gz1 - 0.16),
                                           (bx - 0.04, bx + 0.08, gz1 - 1.22, gz1 - 0.28), (bx + bw - 0.08, bx + bw + 0.04, gz1 - 1.22, gz1 - 0.28))):
        B(f"bed_rim{j}{ri}", a0, a1, LV1 + 0.5, LV1 + 0.57, c0, c1, "ExtMetal")   # a coping lip around the soil
    rg = random.Random(40 + j)
    for q in range(3):                                              # rounded clusters, varied in size and tone
        rad = rg.uniform(0.26, 0.4); cx_ = bx + bw * (0.2 + 0.3 * q) + rg.uniform(-0.08, 0.08); cz_ = gz1 - 0.75 + rg.uniform(-0.15, 0.15)
        S(f"shrub{j}{q}", cx_, LV1 + 0.53 + rad * 0.85, cz_, rad, ("Leaf", "Leaf2", "Leaf3")[(q + j) % 3], 2)
        if q != 1: S(f"shrub_s{j}{q}", cx_ + rg.uniform(-0.2, 0.2), LV1 + 0.53 + rad * 0.6, cz_ + 0.25, rad * 0.6, ("Leaf2", "Leaf3", "Leaf")[(q + j) % 3], 2)
pz0, pz1 = gz0 + 0.3, gz1 - 1.6                                    # a pergola over most of the terrace, three bays deep
PZ = [pz0, (pz0 + pz1) / 2, pz1]
for px_ in (gx0 + 0.4, (gx0 + gx1) / 2, gx1 - 0.4):
    for pz_ in (pz0, pz1): B(f"perg_post{px_:.1f}{pz_:.1f}", px_ - 0.08, px_ + 0.08, LV1, LV1 + 2.7, pz_ - 0.08, pz_ + 0.08, "ExtMetal")
for pz_ in PZ: B(f"perg_beam{pz_:.1f}", gx0 + 0.2, gx1 - 0.2, LV1 + 2.7, LV1 + 2.86, pz_ - 0.08, pz_ + 0.08, "ExtMetal")
for j in range(11): x = gx0 + 0.4 + j * (gx1 - gx0 - 0.8) / 10; B(f"perg_slat{j}", x - 0.05, x + 0.05, LV1 + 2.86, LV1 + 2.96, pz0 - 0.3, pz1 + 0.3, "ExtTrim")
for j, x in enumerate((gx0 + 1.0, (gx0 + gx1) / 2 + 0.5)):
    B(f"gbench{j}", x, x + 1.8, LV1 + 0.4, LV1 + 0.48, pz0 + 0.9, pz0 + 1.4, "Crate")
    B(f"gtable{j}", x + 0.4, x + 1.4, LV1 + 0.7, LV1 + 0.75, pz0 + 1.8, pz0 + 2.5, "ExtMetal")
# ---------------------------------------------------------------- Upper: the exterior-only storeys (a child of Roof: it lifts with it)
GROUP = "Upper"
def rect_runs(x0, x1, z0, z1):
    return {"f": ((x0, z1), (1, 0), x1 - x0, (0, 1)), "r": ((x1, z1), (0, -1), z1 - z0, (1, 0)),
            "b": ((x1, z0), (-1, 0), x1 - x0, (0, -1)), "l": ((x0, z0), (0, 1), z1 - z0, (-1, 0))}
def storey(R_, yb, hs, picks, tag, s0=0.0, s1=None, mwin=2.3):
    """storey-high facade modules along a run (pavilion textures scaled to hs), with framed windows and vents"""
    A, u, L, n = R_; s1 = L if s1 is None else s1; span = s1 - s0
    if span < 0.05: return
    nm = max(1, round(span / X["modw"])); mw = span / nm; k3 = 3.0 / hs
    fv = lambda y: min(1.0, max(0.0, (3.0 - (y - yb) * k3) / 3.0))
    for i in range(nm):
        a0 = s0 + i * mw; var = picks(i, nm, mw); key = f"pav{var}"
        P = lambda fu, y, o=0.0: (A[0] + u[0] * (a0 + fu * mw) + n[0] * o, y, A[1] + u[1] * (a0 + fu * mw) + n[1] * o)
        poly(f"st{tag}_{i}", [P(0, yb), P(1, yb), P(1, yb + hs), P(0, yb + hs)], [ruv(key, 0, fv(yb)), ruv(key, 1, fv(yb)), ruv(key, 1, fv(yb + hs)), ruv(key, 0, fv(yb + hs))], "ExtWall", n)
        if var < 4 and mw > mwin:
            f0, f1 = 0.5 - 1.0 / mw, 0.5 + 1.0 / mw; y0, y1 = yb + 1.3 / k3, yb + 2.5 / k3; wk = f"winp{R.randrange(3)}"
            poly(f"stw{tag}_{i}", [P(f0, y0, 0.03), P(f1, y0, 0.03), P(f1, y1, 0.03), P(f0, y1, 0.03)], [ruv(wk, 0, 1), ruv(wk, 1, 1), ruv(wk, 1, 0), ruv(wk, 0, 0)], "ExtWin", n)
        if var == 5:
            f0, f1 = 0.5 - 0.45 / mw, 0.5 + 0.45 / mw; y0, y1 = yb + 1.7 / k3, yb + 2.3 / k3
            poly(f"stv{tag}_{i}", [P(f0, y0, 0.02), P(f1, y0, 0.02), P(f1, y1, 0.02), P(f0, y1, 0.02)], [ruv("vent", 0, 1), ruv("vent", 1, 1), ruv("vent", 1, 0), ruv("vent", 0, 0)], "ExtWall", n)
def band_run(R_, y0, y1, tag, s0=0.0, s1=None, o=0.015):
    A, u, L, n = R_; s1 = L if s1 is None else s1; s = s0
    while s < s1 - 0.01:
        e = min(s + 6.0, s1); P = lambda a, y: (A[0] + u[0] * a + n[0] * o, y, A[1] + u[1] * a + n[1] * o)
        poly(f"bt{tag}_{s:.1f}", [P(s, y0), P(e, y0), P(e, y1), P(s, y1)], [ruv("band", 0, 1), ruv("band", (e - s) / 6, 1), ruv("band", (e - s) / 6, 0), ruv("band", 0, 0)], "BandTint", n)
        s = e
busy = lambda rr: (lambda i, nm, mw: rr.choice((0, 1, 2, 3, 0, 1, 2)) if rr.random() < 0.9 else rr.choice((5, 6)))
solid = lambda rr: (lambda i, nm, mw: rr.choice((5, 6, 7)))
# 2nd storey over the back wing, with a recessed loggia in its front; its roof is a terrace with solar panels
x0, x1, z0, z1 = L2; RR = rect_runs(x0, x1, z0, z1); yb = LV1; hs = STOREY
lg0, lg1, lgd = LOGGIA
storey(RR["f"], yb, hs, busy(random.Random(1)), "2f0", 0, lg0 - x0); storey(RR["f"], yb, hs, busy(random.Random(2)), "2f2", lg1 - x0, x1 - x0)
storey(((x0, z1 - lgd), (1, 0), x1 - x0, (0, 1)), yb, hs, busy(random.Random(3)), "2f1", lg0 - x0, lg1 - x0)
storey(((lg0, z1), (0, -1), lgd, (1, 0)), yb, hs, solid(random.Random(4)), "2la")
storey(((lg1, z1 - lgd), (0, 1), lgd, (-1, 0)), yb, hs, solid(random.Random(5)), "2lb")
storey(RR["r"], yb, hs, busy(random.Random(6)), "2r")
storey(RR["b"], yb, hs, busy(random.Random(7)), "2b", 0, x1 - TOWER[1])
storey(RR["l"], yb, hs, busy(random.Random(8)), "2l", TOWER[3] - z0, z1 - z0)
B("loggia_glass", lg0, lg1, LV1 + 0.05, LV1 + 1.0, z1 - 0.06, z1 - 0.02, "SkyGlass")
B("loggia_rail", lg0, lg1, LV1 + 1.0, LV1 + 1.06, z1 - 0.08, z1, "ExtMetal")
for x in (lg0 + (lg1 - lg0) * t / 4 for t in range(1, 4)): B(f"loggia_post{x:.1f}", x - 0.03, x + 0.03, LV1, LV1 + 1.0, z1 - 0.07, z1 - 0.01, "ExtMetal")
prism("roof2", [(x0, z0), (x1, z0), (x1, z1), (x0, z1)], LV2 - 0.2, LV2, "RoofMat", uvbox=RB)
for k in ("f", "r", "l"): band_run(RR[k], LV2 - 0.2, LV2, "2" + k, o=0.02)
parapet("2", [(x0, z0), (x1, z0), (x1, z1), (x0, z1)], LV2, 0.35, 0.2)
sz0, sz1 = z0 + 1.0, z1 - 1.0                                       # solar panels on the 2nd storey's roof, left of the 3rd storey
SOL = [((TOWER[1] + 0.5, L3[0] - 0.5), zz) for zz in [sz0 - 0.3 + q * 2.3 for q in range(int((sz1 - sz0 - 0.4) // 2.3) + 1)]]
SOL += [((L3[0] + 1.6, L2[1] - 0.6), L2[3] - 1.75)]                  # the terrace row sits forward, clear of the 3rd storey windows
for j, ((xa, xb), zz) in enumerate(SOL):                           # rows of separate panels (gaps between them read from above)
    npn = max(1, round((xb - xa) / 2.2)); pw = (xb - xa) / npn
    for q in range(npn):
        p0, p1 = xa + q * pw + 0.08, xa + (q + 1) * pw - 0.08
        poly(f"solar{j}_{q}", [(p0, LV2 + 0.3, zz + 1.3), (p1, LV2 + 0.3, zz + 1.3), (p1, LV2 + 0.75, zz), (p0, LV2 + 0.75, zz)], [ruv("solar", 0, 1), ruv("solar", 1, 1), ruv("solar", 1, 0), ruv("solar", 0, 0)], "Solar", (0, 1))
    for xs in (xa + 0.3, xb - 0.3): B(f"solar_leg{j}{xs:.1f}", xs - 0.04, xs + 0.04, LV2, LV2 + 0.75, zz - 0.04, zz + 0.04, "ExtMetal")
# 3rd storey, stepped back, its roof cantilevered at the front and sides with a tinted fascia
x0, x1, z0, z1 = L3; RR = rect_runs(x0, x1, z0, z1); yb = LV2
for k, sd in (("f", 11), ("r", 12), ("b", 13), ("l", 14)): storey(RR[k], yb, STOREY, busy(random.Random(sd)), "3" + k)
OV = L3_OVER; ox0, ox1, oz1 = x0 - OV, x1 + OV, z1 + OV
prism("roof3", [(ox0, z0), (ox1, z0), (ox1, oz1), (ox0, oz1)], LV3 - 0.25, LV3, "RoofMat", uvbox=RB)
OR = rect_runs(ox0, ox1, z0, oz1)
for k in ("f", "r", "l"): band_run(OR[k], LV3 - 0.25, LV3, "3" + k, o=0.02)
parapet("3", [(ox0, z0), (ox1, z0), (ox1, oz1), (ox0, oz1)], LV3, 0.3, 0.18)
for xs in (x0 - OV + 0.3, x1 + OV - 0.3): B(f"l3_strut{xs:.1f}", xs - 0.06, xs + 0.06, LV2, LV3 - 0.25, oz1 - 0.36, oz1 - 0.24, "ExtMetal")
# the sign tower on the apse: storeys of solid panels, a lit stair slit, the vertical CREW sign, a tinted crown band, a cap
x0, x1, z0, z1 = TOWER; RR = rect_runs(x0, x1, z0, z1)
for k, yb0 in (("f", LV2 - 0.2), ("r", LV2 - 0.2), ("b", H_MAIN), ("l", H_MAIN)):
    ns = max(1, round((TOWER_H - yb0) / 3.4)); hs_ = (TOWER_H - yb0) / ns
    for q in range(ns): storey(RR[k], yb0 + q * hs_, hs_, (lambda i, nm, mw, q=q: (6, 7)[(i + q) % 2]) if k in "fr" else busy(random.Random(20 + q)), f"t{k}{q}", mwin=2.05)
A, u, L, n = RR["r"]; sl0, sl1 = LV2 + 0.6, TOWER_H - 1.2; zm = A[1] + u[1] * L * 0.5
poly("tower_slit", [(x1 + 0.03, sl0, zm + 0.4), (x1 + 0.03, sl0, zm - 0.4), (x1 + 0.03, sl1, zm - 0.4), (x1 + 0.03, sl1, zm + 0.4)],
     [ruv("winc0", 0, 1), ruv("winc0", 0, 0), ruv("winc0", 1, 0), ruv("winc0", 1, 1)], "ExtWin", (1, 0))
for k in "frbl": band_run(RR[k], TOWER_H - 0.7, TOWER_H - 0.35, "t" + k, o=0.02)
B("tower_cap", x0 - 0.35, x1 + 0.35, TOWER_H, TOWER_H + 0.35, z0 - 0.35, z1 + 0.35, "ExtTrim")
B("tower_cap2", x0 + 0.6, x1 - 0.6, TOWER_H + 0.35, TOWER_H + 1.3, z0 + 0.6, z1 - 0.6, "ExtMetal", 0.02)
sx_, sy_, sz_, sw_, sh_ = ROOF_SIGN
B("tsign_box", sx_ - sw_ / 2 - 0.15, sx_ + sw_ / 2 + 0.15, sy_ - sh_ / 2 - 0.15, sy_ + sh_ / 2 + 0.15, z1, sz_ + 0.12, "ExtTrim")
B("tsign_face", sx_ - sw_ / 2, sx_ + sw_ / 2, sy_ - sh_ / 2, sy_ + sh_ / 2, z1, sz_ + 0.15, "SignTint")
lw = sw_ * 0.68; lh = lw * 1.2; st = lw * 0.22; pitch = sh_ / 4
sxf, syf = st / lw, st / lh
LET = {"C": [(0, 0, sxf, 1), (0, 1 - syf, 1, 1), (0, 0, 1, syf)],
       "R": [(0, 0, sxf, 1), (0, 1 - syf, 1, 1), (0, 0.5 - syf / 2, 1, 0.5 + syf / 2), (1 - sxf, 0.5, 1, 1), "leg"],
       "E": [(0, 0, sxf, 1), (0, 1 - syf, 1, 1), (0, 0.5 - syf / 2, 0.8, 0.5 + syf / 2), (0, 0, 1, syf)],
       "W": [(0, 0, sxf, 1), (1 - sxf, 0, 1, 1), (0, 0, 1, syf), (0.5 - sxf / 2, 0, 0.5 + sxf / 2, 0.62)]}
zl = sz_ + 0.162
for li, ch in enumerate("CREW"):                                     # stacked top to bottom
    lx = sx_ - lw / 2; ly = sy_ + sh_ / 2 - (li + 0.5) * pitch - lh / 2
    for ri, rc in enumerate(LET[ch]):
        if rc == "leg":
            pts = [(lx + lw * 0.35, ly + lh * 0.5 - st / 2, zl), (lx + lw * 0.35 + st * 1.25, ly + lh * 0.5 - st / 2, zl), (lx + lw, ly, zl), (lx + lw - st * 1.25, ly, zl)]
        else:
            f0, g0, f1, g1 = rc; pts = [(lx + f0 * lw, ly + g0 * lh, zl), (lx + f1 * lw, ly + g0 * lh, zl), (lx + f1 * lw, ly + g1 * lh, zl), (lx + f0 * lw, ly + g1 * lh, zl)]
        poly(f"let{li}{ri}", pts, [(0, 0)] * 4, "SignInk", (0, 1))
# the glazed bridge from the tower to the 3rd storey
bx0, bx1, bz0, bz1 = BRIDGE
for zz, nn in ((bz1, (0, 1)), (bz0, (0, -1))):
    pts = [(bx0, LV2 + 0.3, zz), (bx1, LV2 + 0.3, zz), (bx1, LV2 + 2.5, zz), (bx0, LV2 + 2.5, zz)]
    poly(f"bridge_g{zz:.1f}", pts if nn[1] > 0 else pts[::-1], [ruv("winc1", 0, 1), ruv("winc1", 1, 1), ruv("winc1", 1, 0), ruv("winc1", 0, 0)] if nn[1] > 0 else [ruv("winc1", 0, 0), ruv("winc1", 1, 0), ruv("winc1", 1, 1), ruv("winc1", 0, 1)], "ExtWin", nn)
B("bridge_floor", bx0, bx1, LV2, LV2 + 0.3, bz0 - 0.05, bz1 + 0.05, "ExtTrim")
B("bridge_roof", bx0, bx1, LV2 + 2.5, LV2 + 2.75, bz0 - 0.15, bz1 + 0.15, "ExtMetal")
# ---------------------------------------------------------------- the atrium: glass walls on the pavilion, a framed sawtooth glass roof
zf = PAV[3] + EXT_T + SH
AR = rect_runs(cx0, cx1, zc, zf)
def curtain(R_, tag, y0, y1):
    A, u, L, n = R_; nm = max(1, round(L / 2.0)); mw = L / nm
    for i in range(nm):
        a0 = i * mw; P = lambda fu, y: (A[0] + u[0] * (a0 + fu * mw) + n[0] * 0.02, y, A[1] + u[1] * (a0 + fu * mw) + n[1] * 0.02)
        wk = f"winm{(i * 7 + len(tag)) % 3}"
        poly(f"cw{tag}{i}", [P(0, y0), P(1, y0), P(1, y1), P(0, y1)], [ruv(wk, 0, 1), ruv(wk, 1, 1), ruv(wk, 1, 0), ruv(wk, 0, 0)], "ExtWin", n)
    for i in range(nm + 1):
        a = i * mw; p = (A[0] + u[0] * a + n[0] * 0.06, A[1] + u[1] * a + n[1] * 0.06)
        B(f"cwm{tag}{i}", p[0] - 0.06, p[0] + 0.06, y0, y1, p[1] - 0.06, p[1] + 0.06, "ExtMetal")
for k in ("f", "r", "l"): curtain(AR[k], "a" + k, H_PAV, ATR_H)
B("atr_transom", cx0 - 0.08, cx1 + 0.08, H_PAV - 0.05, H_PAV + 0.12, zc, zf + 0.1, "ExtMetal")
B("atr_head", cx0 - 0.1, cx1 + 0.1, ATR_H - 0.05, ATR_H + 0.12, zc, zf + 0.12, "ExtTrim")
A, u, L, n = AR["b"]; fvp = lambda y: min(1.0, max(0.0, (H_MAIN - (y - (ATR_H - H_MAIN))) / H_MAIN))
poly("atr_back", [(cx1, LV1, zc - 0.02), (cx0, LV1, zc - 0.02), (cx0, ATR_H, zc - 0.02), (cx1, ATR_H, zc - 0.02)],
     [ruv("main6", 0, 0.75), ruv("main6", 1, 0.75), ruv("main6", 1, 0.1), ruv("main6", 0, 0.1)], "ExtWall", (0, -1))
tw = (cx1 - cx0) / ATR_TEETH
for i in range(ATR_TEETH):
    xa, xb = cx0 + i * tw, cx0 + (i + 1) * tw
    poly(f"saw_g{i}", [(xa, ATR_H, zc), (xa, ATR_H, zf), (xb, ATR_R, zf), (xb, ATR_R, zc)], [(0, 0)] * 4, "SkyGlass", (-0.5, 0))
    poly(f"saw_v{i}", [(xb, ATR_H, zf), (xb, ATR_H, zc), (xb, ATR_R, zc), (xb, ATR_R, zf)], [ruv("winc0", 0, 1), ruv("winc0", 1, 1), ruv("winc0", 1, 0), ruv("winc0", 0, 0)], "ExtWin", (1, 0))
    for zz, nn in ((zf, (0, 1)), (zc, (0, -1))): poly(f"saw_e{i}{zz:.0f}", [(xa, ATR_H, zz), (xb, ATR_H, zz), (xb, ATR_R, zz)], [(0, 0)] * 3, "ExtTrim", nn)
    C(f"saw_ridge{i}", (xb, ATR_R + 0.04, zc - 0.6), (xb, ATR_R + 0.04, zf + 0.8), 0.09, "ExtMetal", 4)
    B(f"saw_fin{i}", xb - 0.05, xb + 0.05, ATR_H, ATR_R + 0.5, zf - 0.05, zf + 0.25, "ExtTrim")      # a gable fin: the teeth read edge-on
    for t in (0.25, 0.5, 0.75): zz = zc + (zf - zc) * t; C(f"saw_raf{i}{t}", (xa, ATR_H + 0.05, zz), (xb, ATR_R + 0.05, zz), 0.04, "ExtMetal", 4)
# ---------------------------------------------------------------- the fire stair in the front-right notch, up to the terrace
GROUP = "FacadeUpper"
def ob(name, p0, p1, w, t, m):
    """a slab from p0 to p1 (three.js points), w wide across (horizontal), t thick"""
    d = Vector((p1[0] - p0[0], -(p1[2] - p0[2]), p1[1] - p0[1])); side = Vector((-d.y, d.x, 0)).normalized() * (w / 2); up = side.cross(d).normalized() * t
    if up.z < 0: up = -up
    a = Vector((p0[0], -p0[2], p0[1])); bm = bmesh.new()
    V = [bm.verts.new(a + s * side + e * d + h * up) for e in (0, 1) for s in (-1, 1) for h in (0, 1)]
    for f in ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)): bm.faces.new([V[i] for i in f])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces); return link(bm, name, m)
sx0, sx1, szi = STAIR; zl1, zl2 = szi + 0.5, szi + 1.55; xm = sx1 - 3.9
ob("flight1", (sx1, 0.14, zl1), (xm, 2.3, zl1), 1.0, 0.14, "ExtMetal")
B("landing1", sx0, xm, 2.16, 2.3, szi, szi + 2.1, "ExtMetal")
ob("flight2", (xm, 2.3, zl2), (sx1 - 1.1, LV1, zl2), 1.0, 0.14, "ExtMetal")
B("landing2", sx1 - 1.1, sx1, LV1 - 0.14, LV1, FRONT_Z + EXT_T, szi + 2.1, "ExtMetal")
for x, z, h in ((sx0, szi + 2.05, 2.16), (xm, szi + 2.05, 2.16), (sx1, szi + 2.05, LV1 - 0.14), (sx1 - 1.1, szi + 2.05, LV1 - 0.14)):
    C(f"st_post{x:.1f}{h:.1f}", (x, 0.14, z), (x, h, z), 0.05, "ExtMetal", 5)
C("rail1", (sx1, 1.1, zl1 - 0.5), (xm, 3.25, zl1 - 0.5), 0.045, "ExtTrim", 5)
C("rail2", (xm, 3.25, zl2 + 0.5), (sx1 - 1.1, LV1 + 0.95, zl2 + 0.5), 0.045, "ExtTrim", 5)
C("rail_l1", (sx0, 3.25, szi + 2.1), (xm, 3.25, szi + 2.1), 0.045, "ExtTrim", 5)
C("rail_l1b", (sx0, 3.25, szi), (sx0, 3.25, szi + 2.1), 0.045, "ExtTrim", 5)
C("rail_l2", (sx1 - 1.1, LV1 + 0.95, szi + 2.1), (sx1, LV1 + 0.95, szi + 2.1), 0.045, "ExtTrim", 5)
C("rail_l2b", (sx1, LV1 + 0.95, FRONT_Z + EXT_T), (sx1, LV1 + 0.95, szi + 2.1), 0.045, "ExtTrim", 5)
# ---------------------------------------------------------------- roof plant: HVAC with fins, cable runs, antennas on the tower
GROUP = "Upper"
for j, (hx, hz, hw, hd, hy) in enumerate(X["hvac"]):
    GROUP = "Roof" if hy < LV2 - 0.1 else "Upper"
    B(f"hvac{j}", hx - hw, hx + hw, hy, hy + 1.0, hz - hd, hz + hd, "ExtMetal", 0.03)
    C(f"hvac_fan{j}", (hx + 0.45, hy + 1.0, hz), (hx + 0.45, hy + 1.06, hz), 0.5, "ExtTrim", 12)
    C(f"hvac_duct{j}", (hx - hw, hy + 0.5, hz), (hx - hw - 0.7, hy + 0.5, hz), 0.18, "ExtMetal", 8)
    for f in range(6):
        fx = hx - 0.8 + f * 0.3; B(f"fin{j}{f}", fx - 0.02, fx + 0.02, hy + 0.15, hy + 0.85, hz + hd, hz + hd + 0.22, "ExtTrim")
GROUP = "Upper"
h0, h1 = X["hvac"][0], X["hvac"][1]
for c in range(3):
    o = (c - 1) * 0.07; C(f"cab01{c}", (h0[0] - h0[2], LV3 + 0.06, h0[1] + 0.4 + o), (h1[0] + h1[2], LV3 + 0.06, h1[1] + 0.4 + o), 0.03, "Cable", 5)
for c in range(2):
    o = (c - 0.5) * 0.07; C(f"cabt{c}", (L3[0] + 0.3, LV3 + 0.06, BRIDGE[2] + 0.6 + o), (h1[0] - h1[2], LV3 + 0.06, BRIDGE[2] + 0.6 + o), 0.03, "Cable", 5)
ax, az = X["ant"]; ay = TOWER_H + 1.3
for j, (dx, dz, hh) in enumerate(((-0.3, -0.2, 3.2), (0.3, 0.25, 2.2), (0.35, -0.35, 4.0))):
    C(f"ant{j}", (ax + dx, ay, az + dz), (ax + dx, ay + hh, az + dz), 0.03, "ExtMetal", 5)
S("ant_tip", ax + 0.35, ay + 4.05, az - 0.35, 0.08, "WarnLamp")
C("dish", (ax - 0.3, ay + 1.6, az - 0.2), (ax - 0.65, ay + 1.9, az + 0.2), 0.05, "ExtMetal", 8, r2=0.45)
tx, tz = L3[1] - 2.0, L3[2] + 2.2                                    # a water tank on legs: a skyline mark on the 3rd storey
for dx in (-0.7, 0.7):
    for dz in (-0.7, 0.7): C(f"tank_leg{dx}{dz}", (tx + dx, LV3, tz + dz), (tx + dx * 0.8, LV3 + 1.6, tz + dz * 0.8), 0.06, "ExtMetal", 4)
C("tank", (tx, LV3 + 1.6, tz), (tx, LV3 + 3.4, tz), 1.05, "ExtWall", 12)
C("tank_roof", (tx, LV3 + 3.4, tz), (tx, LV3 + 3.9, tz), 1.1, "ExtTrim", 12, r2=0.1)
C("tank_band", (tx, LV3 + 2.9, tz), (tx, LV3 + 3.1, tz), 1.07, "BandTint", 12)
finish("crew_room_ext.glb", origin_fix=False)
