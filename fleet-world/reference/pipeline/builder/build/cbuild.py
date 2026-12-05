# Codex "builder" spider droid: soft-edged hard-surface build on a custom 8-leg skeleton.
# Usage: GB_DIR=<grok/build> CB_DIR=<codex/build> bl.sh -b --python cbuild.py -- out.blend
# Same method as the C7 / Grok droids: closed primitives per bone (rigid skin), bevel + weighted normals,
# deferred boolean cuts, glow as authored geometry sampling a tiny gradient texture.
import os
exec(open(os.path.join(os.environ["GB_DIR"], "lib.py")).read())
exec(open(os.path.join(os.environ["CB_DIR"], "crig.py")).read())
E = lambda k, d: float(os.environ.get(k, d))
J.clear()

# ---------------------------------------------------------------- materials (linear)
mat("Hull", (0.05, 0.062, 0.068), 0.55, 0.42)       # gunmetal with a teal cast
mat("HullLight", (0.1, 0.118, 0.124), 0.55, 0.45)   # lamp-catching plates
mat("Dark", (0.012, 0.014, 0.016), 0.7, 0.45)       # joints, sockets, belly
mat("Chrome", (0.45, 0.47, 0.48), 0.95, 0.35)       # pistons, bolts
mat("Claw", (0.11, 0.115, 0.12), 0.85, 0.4)         # fangs, foot tips
mat("Amber", (0.62, 0.40, 0.07), 0.3, 0.5)          # hazard stripes

W_, H_ = 128, 64
img = np.zeros((H_, W_, 4), np.float32); img[..., 3] = 1
yy, xx = np.mgrid[0:H_, 0:W_].astype(np.float32)
hot = np.array([0.8, 1.0, 0.95]); mid = np.array([0.1, 0.85, 0.7]); deep = np.array([0.0, 0.07, 0.06])
def lerp(a, b, t): return a + (b - a) * np.clip(t, 0, 1)[..., None]
u = xx / 63.0; v = yy / 63.0
along = 0.55 + 0.45 * np.abs(np.cos((u - 0.5) * math.pi)) ** 0.6
across = np.exp(-((v - 0.5) / 0.3) ** 2)
bnd = np.clip(along * across, 0, 1)
band = np.where((bnd > 0.65)[..., None], lerp(mid, hot, (bnd - 0.65) / 0.35), lerp(deep, mid, bnd / 0.65))
r_ = np.sqrt((xx - 95.5) ** 2 + (yy - 31.5) ** 2) / 32.0
dot = np.where((r_ < 0.35)[..., None], lerp(hot, mid, r_ / 0.35), lerp(mid, deep, (r_ - 0.35) / 0.65))
img[:, :64, :3] = band[:, :64]; img[:, 64:, :3] = dot[:, 64:]
gimg = bpy.data.images.new("CodexGlow", W_, H_, alpha=False)
srgb = np.where(img[..., :3] <= 0.0031308, img[..., :3] * 12.92, 1.055 * np.power(img[..., :3], 1 / 2.4) - 0.055)
im4 = img.copy(); im4[..., :3] = srgb; gimg.pixels[:] = im4.ravel(); gimg.pack()
for gname, gs in (("CodexGlow", E("GLOW", 5.0)), ("CodexEdge", E("EDGE", 2.2))):
    gm = mat(gname, (0.01, 0.05, 0.045), 0.0, 0.3)
    nt = gm.node_tree; bs = nt.nodes["Principled BSDF"]
    tx = nt.nodes.new("ShaderNodeTexImage"); tx.image = gimg; tx.interpolation = "Linear"
    nt.links.new(tx.outputs[0], bs.inputs["Emission Color"]); bs.inputs["Emission Strength"].default_value = gs

GLOW = []; OB = {}
def P_(name, bm, m, bone, bw=0.006, seg=2):
    o = part(name, bm, m, bone, bw, seg); OB[name] = o; return o
def glow_strip(name, A, B, C, D, bone, n=6, m="CodexGlow", out=None):
    bm = bmesh.new(); uvl = bm.loops.layers.uv.new("UVMap")
    A, B, C, D = map(Vector, (A, B, C, D)); bot = []; top = []
    for k in range(n + 1):
        t = k / n; bot.append(bm.verts.new(A.lerp(B, t))); top.append(bm.verts.new(D.lerp(C, t)))
    allv = bot + top
    for k in range(n):
        f = bm.faces.new((bot[k], bot[k + 1], top[k + 1], top[k]))
        for l in f.loops:
            j = allv.index(l.vert); l[uvl].uv = (0.5 * (j % (n + 1)) / n, 0.9 if j > n else 0.1)
    if out is not None and (B - A).cross(D - A).dot(Vector(out)) < 0: bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
    o = part(name, bm, m, bone, 0.0); GLOW.append(o); return o
def glow_ball(name, c, r, bone, scale=(1, 1, 1), uv=(0.75, 0.5)):
    bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=1, radius=r)
    uvl = bm.loops.layers.uv.new("UVMap")
    for vv in bm.verts: vv.co = Vector((vv.co.x * scale[0], vv.co.y * scale[1], vv.co.z * scale[2])) + Vector(c)
    for f in bm.faces:
        for l in f.loops: l[uvl].uv = uv
    o = part(name, bm, "CodexGlow", bone, 0.0); GLOW.append(o); return o
def glow_disc(name, M, rad, seg, bone, w=0.0):
    """flat disc in frame M (u,v plane at depth w): hot centre fading to deep teal at the rim"""
    bm = bmesh.new(); uvl = bm.loops.layers.uv.new("UVMap")
    c = bm.verts.new(M @ Vector((0, 0, w)))
    ring = [bm.verts.new(M @ Vector((rad * math.cos(2 * math.pi * k / seg), rad * math.sin(2 * math.pi * k / seg), w))) for k in range(seg)]
    for k in range(seg):
        f = bm.faces.new((c, ring[k], ring[(k + 1) % seg]))
        for l in f.loops:
            if l.vert is c: l[uvl].uv = (0.75 + 0.07, 0.5)
            else:
                a = 2 * math.pi * ring.index(l.vert) / seg; l[uvl].uv = (0.75 + 0.24 * math.cos(a), 0.5 + 0.48 * math.sin(a))
    o = part(name, bm, "CodexGlow", bone, 0.0); GLOW.append(o); return o
def frame_cols(xv, yv, zv, t):
    M = Matrix.Identity(4)
    for k in range(3): M[k][0], M[k][1], M[k][2] = xv[k], yv[k], zv[k]
    M.translation = Vector(t); return M
def seg_frame(p0, p1, xref=None):
    p0, p1 = Vector(p0), Vector(p1); z = (p1 - p0).normalized()
    x = (xref - z * xref.dot(z)).normalized() if xref is not None else z.orthogonal().normalized()
    y = z.cross(x); return frame_cols(x, y, z, p0), (p1 - p0).length
def rod(name, p0, p1, r, m, bone, seg=8, bw=0.0):
    M, L = seg_frame(p0, p1); return P_(name, bm_cyl(M, r, 0, L, seg), m, bone, bw)
def cone(name, p0, p1, r, m, bone, seg=6):
    M, L = seg_frame(p0, p1); return P_(name, bm_prism(M, ngon(seg, r), ngon(seg, r * 0.1), 0, L), m, bone, 0.0)
def chamrect(w, h, c):
    return [(-w + c, -h), (w - c, -h), (w, -h + c), (w, h - c), (w - c, h), (-w + c, h), (-w, h - c), (-w, -h + c)]
def ellipsoid(c, sc, u=16, v=10):
    return bm_sphere(c, 1.0, u, v, sc)
def mirror_bm(bm):
    for vv in bm.verts: vv.co.x = -vv.co.x
    bmesh.ops.reverse_faces(bm, faces=bm.faces[:]); return bm

# ================================================================= THORAX (bone Body)
TH_C = Vector((0, -0.03, 0.80)); TH_S = (0.25, 0.27, 0.19)
thor = P_("thorax", ellipsoid(TH_C, TH_S, 18, 12), "Hull", "Body", 0.0)
for x in (-0.11, 0.0, 0.11):                                    # dorsal plate seams, front to back
    cut(thor, bm_prism(F_SIDE, rect(-0.4, 0.3, 0.93, 1.2), rect(-0.4, 0.3, 0.93, 1.2), x - 0.004, x + 0.004), "Dark")
cut(thor, bm_prism(F_FRONT, rect(-0.4, 0.4, 0.93, 1.2), rect(-0.4, 0.4, 0.93, 1.2), 0.1, 0.108), "Dark")
P_("belly", ellipsoid(TH_C + Vector((0, 0.02, -0.035)), (0.22, 0.24, 0.16), 14, 8), "Dark", "Body", 0.0)
# armour skirt ring around the thorax equator (the leg sockets sit on it)
skirt = [(0.23 * math.cos(a), -0.03 + 0.25 * math.sin(a)) for a in [2 * math.pi * k / 20 for k in range(20)]]
P_("skirt", bm_prism(F_TOP, skirt, skirt, 0.75, 0.79, 0.008), "HullLight", "Body", 0.004, 1)
# core: a protruding ring on the front of the dome with a glowing disc behind the rotor
CORE = Vector((0, -0.268, 0.865))
fr = F_AT(F_FRONT, (0, 0, 0))
P_("core_ring", bm_ring(F_FRONT, [(x, z + CORE.z) for x, z in ngon(20, 0.095)], [(x, z + CORE.z) for x, z in ngon(20, 0.074)], -0.3, -0.225), "HullLight", "Body", 0.004, 1)
P_("core_back", bm_prism(F_FRONT, [(x, z + CORE.z) for x, z in ngon(20, 0.078)], [(x, z + CORE.z) for x, z in ngon(20, 0.078)], -0.262, -0.22), "Dark", "Body", 0.0)
glow_disc("core_glow", Matrix.Translation((0, -0.265, CORE.z)) @ Matrix.Rotation(math.radians(90), 4, "X"), 0.075, 20, "CoreGlow")
for k in range(4):                                              # bolts on the ring face
    a = math.radians(45 + 90 * k)
    rod(f"core_bolt{k}", (0.085 * math.cos(a), -0.301, CORE.z + 0.085 * math.sin(a)), (0.085 * math.cos(a), -0.292, CORE.z + 0.085 * math.sin(a)), 0.006, "Chrome", "Body", 6)
# rotor: three spokes + hub (spins on its own bone)
P_("rotor_hub", bm_cyl(F_FRONT, 0.018, -0.286, -0.268, 12) if False else bm_prism(F_FRONT, [(x, z + CORE.z) for x, z in ngon(12, 0.02)], [(x, z + CORE.z) for x, z in ngon(12, 0.016)], -0.29, -0.268, 0.0), "Dark", "Rotor", 0.0)
for k in range(3):
    a = math.radians(90 + 120 * k); ca, sa = math.cos(a), math.sin(a)
    pts = [(-0.008, 0.012), (0.008, 0.012), (0.012, 0.07), (-0.012, 0.07)]
    pts = [(CORE.x + px * sa * -1 + py * ca, CORE.z + px * ca + py * sa) for px, py in pts]
    P_(f"rotor_spoke{k}", bm_prism(F_FRONT, pts, pts, -0.282, -0.27, 0.0), "Dark", "Rotor", 0.0)
P_("dorsal_plate", bm_prism(F_TOP, [(x, y - 0.03) for x, y in chamrect(0.075, 0.1, 0.03)], [(x, y - 0.03) for x, y in chamrect(0.068, 0.092, 0.026)], 0.962, 0.996), "HullLight", "Body", 0.004, 1)
# top stacks (three short exhaust prongs)
for k, x in enumerate((-0.045, 0.0, 0.045)):
    h = 0.055 if k == 1 else 0.04
    P_(f"stack{k}", bm_prism(F_TOP, chamrect(0.013, 0.013, 0.004), chamrect(0.011, 0.011, 0.003), 0.95, 0.99 + h), "Dark", "Body", 0.003, 1)
    P_(f"stack_cap{k}", bm_prism(F_TOP, [(px + x, py - 0.06) for px, py in chamrect(0.016, 0.016, 0.004)], [(px + x, py - 0.06) for px, py in chamrect(0.016, 0.016, 0.004)], 0.99 + h, 1.0 + h), "HullLight", "Body", 0.002, 1)
for o in [OB[f"stack{k}"] for k in range(3)]:
    o.data.transform(Matrix.Translation((0, -0.06, 0)))
for k, x in enumerate((-0.045, 0.0, 0.045)): OB[f"stack{k}"].data.transform(Matrix.Translation((x, 0, 0)))
# hazard stripes on the dome flanks
for sd, s in SIDES:
    for k in range(5):
        y = -0.17 + 0.044 * k
        pts = [(y, 0.875), (y + 0.022, 0.875), (y + 0.05, 0.94), (y + 0.028, 0.94)]
        b = bm_prism(F_SIDE, pts, pts, 0.0, 0.03)
        for vv in b.verts:            # project onto the dome surface
            yy_ = vv.co.y; zz = vv.co.z
            t = 1 - ((yy_ - TH_C.y) / TH_S[1]) ** 2 - ((zz - TH_C.z) / TH_S[2]) ** 2
            xs = TH_S[0] * math.sqrt(max(t, 0.0)) + 0.002
            vv.co.x = s * (xs - 0.01 + vv.co.x * 0.33)
        if s < 0: bmesh.ops.reverse_faces(b, faces=b.faces[:])
        P_(f"haz{k}_{sd}", b, "Amber", "Body", 0.0)

# ================================================================= FACE (bone Face): eye plate + fangs
fp = [(-0.13, 0.79), (0.13, 0.79), (0.105, 0.62), (0.06, 0.58), (-0.06, 0.58), (-0.105, 0.62)]
P_("eye_plate", bm_prism(F_FRONT, fp, [(x * 0.8, z) for x, z in fp], -0.272, -0.16, 0.01), "Hull", "Face", 0.004, 1)
ep = [(-0.11, 0.765), (0.11, 0.765), (0.09, 0.64), (-0.09, 0.64)]
P_("eye_well", bm_prism(F_FRONT, ep, ep, -0.282, -0.262, 0.006), "Dark", "Face", 0.003, 1)
EYES = [(0.042, 0.712, 0.021), (-0.042, 0.712, 0.021), (0.085, 0.735, 0.01), (-0.085, 0.735, 0.01), (0.016, 0.748, 0.009),
        (-0.016, 0.748, 0.009), (0.078, 0.672, 0.01), (-0.078, 0.672, 0.01)]
for k, (x, z, r) in enumerate(EYES):
    glow_ball(f"eye{k}", (x, -0.283 + r * 0.25, z), r, "Eyes", (1, 0.6, 1), uv=(0.84, 0.5) if r > 0.015 else (0.8, 0.5))
    sg_ = 12 if r > 0.015 else 8
    P_(f"eye_rim{k}", bm_ring(F_FRONT, [(x + a, z + b) for a, b in ngon(sg_, r * 1.45)], [(x + a, z + b) for a, b in ngon(sg_, r * 1.08)], -0.291, -0.276), "Chrome" if r > 0.015 else "Dark", "Face", 0.0)
for k in range(5):                                             # vent slots under the eye well
    x = -0.04 + 0.02 * k
    cut(OB["eye_plate"], bm_prism(F_FRONT, rect(x - 0.005, x + 0.005, 0.597, 0.628), rect(x - 0.005, x + 0.005, 0.597, 0.628), -0.32, -0.25), "Dark")
for sd, s in SIDES:
    h, t, _ = BONES[f"Fang_{sd}"]; h, t = unsc(h), unsc(t)
    P_(f"fang_base_{sd}", bm_roundbox(h + Vector((-0.02, -0.02, -0.035)), h + Vector((0.02, 0.022, 0.012)), 0.008, 2), "Dark", f"Fang_{sd}", 0.0)
    cone(f"fang_{sd}", h + Vector((0, -0.002, -0.03)), t + Vector((-0.012 * s, -0.012, -0.01)), 0.014, "Claw", f"Fang_{sd}", 6)

# ================================================================= ABDOMEN (bone Abdomen)
AB_C = Vector((0, 0.34, 0.88)); AB_S = (0.27, 0.32, 0.23)
ab = P_("abdomen", ellipsoid(AB_C, AB_S, 18, 12), "Hull", "Abdomen", 0.0)
for y in (0.2, 0.3, 0.4, 0.5):                                   # segment bands
    cut(ab, bm_prism(F_FRONT, rect(-0.5, 0.5, 0.5, 1.3), rect(-0.5, 0.5, 0.5, 1.3), y - 0.005, y + 0.005), "Dark")
cut(ab, bm_prism(F_SIDE, rect(0.0, 0.7, 1.0, 1.2), rect(0.0, 0.7, 1.0, 1.2), -0.004, 0.004), "Dark")
P_("ab_belly", ellipsoid(AB_C + Vector((0, 0.0, -0.04)), (0.235, 0.29, 0.2), 14, 8), "Dark", "Abdomen", 0.0)
P_("waist", bm_cyl(F_SIDE.copy() if False else Matrix(((1, 0, 0, 0), (0, 0, 1, 0.07), (0, -1, 0, 0.84), (0, 0, 0, 1))), 0.09, -0.06, 0.08, 12), "Dark", "Abdomen", 0.0)
for sd, s in SIDES:                                              # hazard chevrons on the flanks
    for k in range(4):
        y = 0.215 + 0.044 * k
        pts = [(y - 0.025, 0.84), (y - 0.003, 0.84), (y + 0.025, 0.92), (y + 0.003, 0.92)]
        b = bm_prism(F_SIDE, pts, pts, 0.0, 0.03)
        for vv in b.verts:
            t = 1 - ((vv.co.y - AB_C.y) / AB_S[1]) ** 2 - ((vv.co.z - AB_C.z) / AB_S[2]) ** 2
            vv.co.x = s * (AB_S[0] * math.sqrt(max(t, 0.0)) - 0.008 + vv.co.x * 0.33)
        if s < 0: bmesh.ops.reverse_faces(b, faces=b.faces[:])
        P_(f"abhaz{k}_{sd}", b, "Amber", "Abdomen", 0.0)
# spinneret: tool nozzle at the rear with a status ring
nz = Matrix(((1, 0, 0, 0), (0, 0, 1, 0.6), (0, -1, 0, 0.84), (0, 0, 0, 1)))
nz = Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))
P_("spinneret", bm_prism(F_FRONT, [(x, z + 0.84) for x, z in ngon(12, 0.05)], [(x, z + 0.84) for x, z in ngon(12, 0.035)], 0.6, 0.7, 0.004), "Dark", "Abdomen", 0.003, 1)
glow_strip("spin_ring", (-0.04, 0.701, 0.82), (0.04, 0.701, 0.82), (0.04, 0.701, 0.86), (-0.04, 0.701, 0.86), "Abdomen", 4, out=(0, 1, 0))
P_("ab_plate", bm_prism(F_TOP, chamrect(0.07, 0.1, 0.02), chamrect(0.06, 0.09, 0.02), 1.08, 1.115), "HullLight", "Abdomen", 0.004, 1)
OB["ab_plate"].data.transform(Matrix.Translation((0, 0.3, 0)))

def beam(name, a, b, n, w0, h0, w1, h1, m, bone, c=0.006, bw=0.004):
    M, L = seg_frame(a, b, n)
    return P_(name, bm_prism(M, chamrect(w0, h0, c), chamrect(w1, h1, c * 0.8), 0, L, 0.0), m, bone, bw, 1)
# ================================================================= PALPS (tools)
for sd, s in SIDES:
    p = [mx(q, s) for q in PALP_D]
    P_(f"palp_mount_{sd}", bm_roundbox(p[0] + Vector((-0.025, -0.02, -0.025)), p[0] + Vector((0.025, 0.03, 0.025)), 0.008, 2), "Hull", f"Palp1_{sd}", 0.0)
    rod(f"palp1_{sd}", p[0], p[1], 0.018, "Dark", f"Palp1_{sd}", 8)
    beam(f"palp1_arm_{sd}", p[0] + (p[1] - p[0]) * 0.15, p[1] - (p[1] - p[0]) * 0.15, Vector((1, 0, 0)), 0.014, 0.024, 0.012, 0.02, "HullLight", f"Palp1_{sd}", 0.004, 0.003)
    rod(f"palp_j1_{sd}", p[1] + Vector((-0.02, 0, 0)), p[1] + Vector((0.02, 0, 0)), 0.02, "HullLight", f"Palp2_{sd}", 10)
    rod(f"palp2_{sd}", p[1], p[2], 0.015, "Hull", f"Palp2_{sd}", 8)
    rod(f"palp_j2_{sd}", p[2] + Vector((-0.016, 0, 0)), p[2] + Vector((0.016, 0, 0)), 0.016, "Dark", f"Palp3_{sd}", 10)
    if s > 0:      # left: two-finger gripper
        for k, dx in enumerate((-0.012, 0.012)):
            cone(f"grip{k}", p[2] + Vector((dx, 0, 0)), p[3] + Vector((dx * 1.8, -0.02, -0.03)), 0.008, "Claw", "Palp3_L", 5)
    else:          # right: welding torch
        rod("torch", p[2], p[3] + Vector((0, -0.012, -0.02)), 0.011, "Chrome", "Palp3_R", 8)
        hb = unsc(BONES["Spark"][0])
        glow_ball("spark", hb, 0.012, "Spark")

# scale the whole hull (everything not on a leg bone) about the body pivot
_S = Matrix.Translation(C0) @ Matrix.Diagonal((BS, BS, BS, 1)) @ Matrix.Translation(-C0_D)
for o in PARTS:
    if not o["bone"].startswith("Leg"):
        o.data.transform(_S)
        for cbm, cm in CUTS.get(o.name, []): bmesh.ops.transform(cbm, matrix=_S, verts=cbm.verts)
# ================================================================= LEGS
def beam(name, a, b, n, w0, h0, w1, h1, m, bone, c=0.006, bw=0.004):
    M, L = seg_frame(a, b, n)
    return P_(name, bm_prism(M, chamrect(w0, h0, c), chamrect(w1, h1, c * 0.8), 0, L, 0.0), m, bone, bw, 1)
def outward(a, b, n, d):
    z = (b - a).normalized(); w = z.cross(n).normalized()
    return w if w.dot(UP + d * 0.4) > 0 else -w
for i in range(4):
    for sd, s in SIDES:
        st = REST_LEG[(i, sd)]; d = st[0]; n = leg_normal(d)
        hp, p0, kn, mj, an, ft = fk(i, s, st)
        nm = lambda sg: leg_name(i, sd, sg)
        # coxa: servo housing on the skirt
        M, L = seg_frame(hp + d * -0.03, p0 + d * 0.01, n)
        P_(f"coxa_{i}{sd}", bm_prism(M, chamrect(0.0551, 0.0653, 0.0174), chamrect(0.0464, 0.0580, 0.0145), 0, L, 0.0), "Hull", nm("Coxa"), 0.004, 1)
        rod(f"hipj_{i}{sd}", p0 - n * 0.0522, p0 + n * 0.0522, 0.0493, "Dark", nm("Femur"), 12)
        # femur: tapered beam, dark underside rail and a chrome piston, glow on the outer edge
        beam(f"femur_{i}{sd}", p0, kn, n, 0.0406, 0.0609, 0.0333, 0.0464, "HullLight", nm("Femur"))
        w = outward(p0, kn, n, d)
        beam(f"femur_rail_{i}{sd}", p0 + (kn - p0) * 0.12 - w * 0.0435, kn - (kn - p0) * 0.12 - w * 0.0377, n, 0.0203, 0.0145, 0.0174, 0.0116, "Dark", nm("Femur"), 0.003, 0.0)
        rod(f"piston_{i}{sd}", p0 + (kn - p0) * 0.2 - w * 0.0653, kn - (kn - p0) * 0.25 - w * 0.0580, 0.0101, "Chrome", nm("Femur"), 6)
        a_, b_ = p0 + (kn - p0) * 0.1 + w * 0.0616, kn - (kn - p0) * 0.1 + w * 0.0471
        glow_strip(f"femur_glow_{i}{sd}", a_ - n * 0.0051, b_ - n * 0.0043, b_ + n * 0.0043, a_ + n * 0.0051, nm("Femur"), 4, "CodexEdge", w)
        if i == 0:                                              # hazard band on the front legs
            beam(f"femur_haz_{i}{sd}", p0 + (kn - p0) * 0.62, p0 + (kn - p0) * 0.72, n, 0.0428, 0.0565, 0.0428, 0.0551, "Amber", nm("Femur"), 0.002, 0.0)
        # knee
        rod(f"knee_{i}{sd}", kn - n * 0.0522, kn + n * 0.0522, 0.0493, "Dark", nm("Tibia"), 12)
        rod(f"knee_cap_{i}{sd}", kn + n * 0.0522, kn + n * 0.0638, 0.0319, "HullLight", nm("Tibia"), 10)
        rod(f"knee_capb_{i}{sd}", kn - n * 0.0638, kn - n * 0.0522, 0.0319, "HullLight", nm("Tibia"), 10)
        # tibia: tapered blade from the knee to the new mid joint, glow along its outer edge
        beam(f"tibia_{i}{sd}", kn, mj, n, 0.0348, 0.0508, 0.0275, 0.0391, "HullLight", nm("Tibia"), 0.005)
        w = outward(kn, mj, n, d)
        beam(f"tibia_rail_{i}{sd}", kn + (mj - kn) * 0.1 - w * 0.0319, mj - (mj - kn) * 0.14 - w * 0.0247, n, 0.0159, 0.0116, 0.0130, 0.0101, "Dark", nm("Tibia"), 0.003, 0.0)
        a_, b_ = kn + (mj - kn) * 0.1 + w * 0.0515, mj - (mj - kn) * 0.12 + w * 0.0399
        glow_strip(f"tibia_glow_{i}{sd}", a_ - n * 0.0043, b_ - n * 0.0036, b_ + n * 0.0036, a_ + n * 0.0043, nm("Tibia"), 4, "CodexEdge", w)
        # mid joint (patella): dark knuckle with chrome caps, rides on the metatarsus
        rod(f"midj_{i}{sd}", mj - n * 0.0435, mj + n * 0.0435, 0.0377, "Dark", nm("Metatarsus"), 10)
        rod(f"midj_cap_{i}{sd}", mj + n * 0.0435, mj + n * 0.0522, 0.0232, "HullLight", nm("Metatarsus"), 8)
        rod(f"midj_capb_{i}{sd}", mj - n * 0.0522, mj - n * 0.0435, 0.0232, "HullLight", nm("Metatarsus"), 8)
        # metatarsus: thinner blade down to the ankle, glow on the outer edge
        beam(f"meta_{i}{sd}", mj, an, n, 0.0261, 0.0362, 0.0188, 0.0261, "HullLight", nm("Metatarsus"), 0.004)
        w = outward(mj, an, n, d)
        a_, b_ = mj + (an - mj) * 0.12 + w * 0.0384, an - (an - mj) * 0.08 + w * 0.0268
        glow_strip(f"meta_glow_{i}{sd}", a_ - n * 0.0036, b_ - n * 0.0029, b_ + n * 0.0029, a_ + n * 0.0036, nm("Metatarsus"), 4, "CodexEdge", w)
        # ankle + tarsus + claw tip
        rod(f"ankle_{i}{sd}", an - n * 0.0290, an + n * 0.0290, 0.0261, "Dark", nm("Tarsus"), 10)
        beam(f"tarsus_{i}{sd}", an, an + (ft - an) * 0.7, n, 0.0174, 0.0203, 0.0145, 0.0145, "HullLight", nm("Tarsus"), 0.004, 0.003)
        cone(f"toe_{i}{sd}", an + (ft - an) * 0.6, ft, 0.0174, "Claw", nm("Tarsus"), 6)

# ================================================================= finish: bevel, cuts, weighted normals, skin
total_parts = len(PARTS)
for o in PARTS:
    bw, seg = float(o["bw"]), int(o["seg"])
    if bw > 0:
        md = o.modifiers.new("bev", "BEVEL"); md.width = bw; md.segments = seg
        md.limit_method = "ANGLE"; md.angle_limit = math.radians(40); md.use_clamp_overlap = True
        md.profile = 0.6 if seg > 1 else 0.5
    apply_mods(o)
    for cbm, cm in CUTS.get(o.name, []):
        do_cut(o, cbm, cm)
    if o not in GLOW:
        bm = bmesh.new(); bm.from_mesh(o.data)
        for e in bm.edges:
            e.smooth = not (len(e.link_faces) == 2 and e.calc_face_angle(0) > math.radians(50))
        bm.to_mesh(o.data); bm.free()
        wn = o.modifiers.new("wn", "WEIGHTED_NORMAL"); wn.mode = "FACE_AREA"; wn.weight = 50; wn.keep_sharp = True
        apply_mods(o)
    o.data.transform(o.matrix_world); o.matrix_world = Matrix.Identity(4)
    o.vertex_groups.new(name=o["bone"]).add(list(range(len(o.data.vertices))), 1.0, "REPLACE")

if os.environ.get("TRIS"):
    import re as _re
    from collections import Counter as _C
    _c = _C()
    for o in PARTS:
        o.data.calc_loop_triangles(); _c[_re.sub(r"_?[0-9]*[LR]?$", "", o.name)] += len(o.data.loop_triangles)
    for k, v in _c.most_common(40): print("TRI", v, k)
bpy.ops.object.select_all(action="DESELECT")
main = OB["thorax"]
with bpy.context.temp_override(active_object=main, selected_editable_objects=PARTS, selected_objects=PARTS):
    bpy.ops.object.join()
main.name = "CodexDroid"; main.data.name = "CodexDroid"
for n in BONES:
    if main.vertex_groups.get(n) is None: main.vertex_groups.new(name=n)
uniq = {}; me = main.data; remap = []
for k, m in enumerate(me.materials):
    if m.name not in uniq: uniq[m.name] = len(uniq)
    remap.append(uniq[m.name])
mi = np.zeros(len(me.polygons), np.int32); me.polygons.foreach_get("material_index", mi)
mi = np.array(remap)[mi]
names = list(uniq.keys()); me.materials.clear()
for n in names: me.materials.append(bpy.data.materials[n])
me.polygons.foreach_set("material_index", mi)
while len(me.uv_layers) > 1: me.uv_layers.remove(me.uv_layers[-1])
if me.uv_layers: me.uv_layers[0].name = "UVMap"

arm_data = bpy.data.armatures.new("Armature")
arm = bpy.data.objects.new("Armature", arm_data); SC.collection.objects.link(arm)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode="EDIT")
eb = arm_data.edit_bones
for name, (h, t, par) in BONES.items():
    e = eb.new(name); e.head = h; e.tail = t
    if par: e.parent = eb[par]; e.use_connect = False
bpy.ops.object.mode_set(mode="OBJECT")
for p in arm.pose.bones: p.rotation_mode = "QUATERNION"
main.parent = arm
md = main.modifiers.new("Armature", "ARMATURE"); md.object = arm
for m in bpy.data.materials:
    if m.users == 0: bpy.data.materials.remove(m)
me.calc_loop_triangles()
co = np.array([v.co for v in me.vertices])
print("STATS parts", total_parts, "tris", len(me.loop_triangles), "verts", len(me.vertices),
      "bounds", co.min(0).round(3), co.max(0).round(3), "mats", [m.name for m in me.materials])
bpy.ops.wm.save_as_mainfile(filepath=OUT)
