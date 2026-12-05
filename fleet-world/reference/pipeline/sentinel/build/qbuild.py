# SENTINEL "SQUIDDY" (SN-100): procedural build after proto-c-squiddy.html. It flies.
# Usage: AB_DIR=<this dir> bl.sh -b --python qbuild.py -- out.blend
# Blender: Z up, front = -Y (exports to +Z in glTF). Proto px -> m: S_.
# Bones: Root (floor) > Body (skull + hub, the hover) > Whip{k}_0..4 (5 per whip) ; Body > MainEye ; Body > Eye{nn} (scale = blink / scan)
import os, json
exec(open(os.path.join(os.environ["AB_DIR"], "lib.py")).read())
E = lambda k, d: float(os.environ.get(k, d))
S_ = 0.0042
Z_HC = E("ZHC", 1.80)                     # proto HC (y = 0) height
def PZ(py): return Z_HC - py * S_

# ---------------------------------------------------------------- materials (linear)
mat("Hull", (0.1, 0.11, 0.135), 0.55, 0.4)          # machined casting, dark blue-steel
mat("HullLight", (0.15, 0.16, 0.19), 0.55, 0.36)    # proud plates, brow ridges
mat("Dark", (0.011, 0.012, 0.016), 0.5, 0.5)        # bowl, seams, sockets, cavities
mat("Bezel", (0.3, 0.31, 0.34), 0.8, 0.34)          # chrome sockets, ball joints, bolts
mat("Whip", (0.06, 0.066, 0.08), 0.6, 0.38)        # ribbed whips
mat("Matte", (0.02, 0.021, 0.024), 0.0, 0.92)       # manipulator stubs: no highlight anywhere
mat("DeadGlass", (0.012, 0.012, 0.016), 0.2, 0.08)
W_, H_ = 128, 64
yy, xx = np.mgrid[0:H_, 0:W_].astype(np.float32)
r1 = np.sqrt((xx - 31.5) ** 2 + (yy - 31.5) ** 2) / 32.0
lens = 0.3 + 0.7 * np.clip(1 - r1, 0, 1) ** 0.9; lens = np.where(r1 < 0.26, 1.0, lens)
r2 = np.sqrt((xx - 95.5) ** 2 + (yy - 31.5) ** 2) / 32.0
iris = 0.32 + 0.5 * np.clip(1 - r2, 0, 1)
iris = np.where((r2 > 0.5) & (r2 < 0.58), 0.95, iris)
iris = np.where((r2 > 0.15) & (r2 < 0.34), 1.0, iris)
iris = np.where(r2 <= 0.15, 0.1, iris)
g = np.clip(np.where(xx < 64, lens, iris), 0, 1)
img = np.ones((H_, W_, 4), np.float32); img[..., 0] = g; img[..., 1] = g * 0.98; img[..., 2] = g * 0.97
img[..., :3] = np.where(img[..., :3] <= 0.0031308, img[..., :3] * 12.92, 1.055 * np.power(img[..., :3], 1 / 2.4) - 0.055)
gimg = bpy.data.images.new("SentinelGlowTex", W_, H_, alpha=False); gimg.pixels[:] = img.ravel(); gimg.pack()
def glowmat(name, strength):
    m = mat(name, (0.02, 0.01, 0.01), 0.0, 0.16)
    nt = m.node_tree; bs = nt.nodes["Principled BSDF"]
    tx = nt.nodes.new("ShaderNodeTexImage"); tx.image = gimg; tx.interpolation = "Linear"
    nt.links.new(tx.outputs[0], bs.inputs["Emission Color"]); bs.inputs["Emission Strength"].default_value = strength
glowmat("SentinelEye", E("GLOW", 1.3)); glowmat("SentinelGlow", E("GLOW2", 1.2))
GLOWM = ("SentinelEye", "SentinelGlow")

def uv_const(bm, uv):
    uvl = bm.loops.layers.uv.new("UVMap")
    for f in bm.faces:
        for l in f.loops: l[uvl].uv = uv
    return bm
def lens_bm(r, us, vs, sc, u0):
    b2 = bm_sphere((0, 0, 0), r, us, vs, sc); uvl = b2.loops.layers.uv.new("UVMap")
    for f in b2.faces:
        for l in f.loops:
            co = l.vert.co; l[uvl].uv = (u0 + 0.235 * co.x / r, 0.5 + 0.47 * co.y / r)
    return b2
def cone_ring(Mf, ro, ri, w0, w1, seg):
    b2 = bmesh.new()
    A = [b2.verts.new(Mf @ Vector((p[0], p[1], w0))) for p in ngon(seg, ro)]
    B = [b2.verts.new(Mf @ Vector((p[0], p[1], w1))) for p in ngon(seg, ro * 0.96)]
    C = [b2.verts.new(Mf @ Vector((p[0], p[1], w1 - (w1 - w0) * 0.3))) for p in ngon(seg, ri)]
    ax = Mf.to_3x3() @ Vector((0, 0, 1)); c0 = Mf.translation
    for i in range(seg):
        j = (i + 1) % seg
        for f in (b2.faces.new((A[i], A[j], B[j], B[i])), b2.faces.new((B[i], B[j], C[j], C[i]))):
            if f.normal.dot(f.calc_center_median() - c0 + ax * 0.02) < 0: f.normal_flip()
    return b2
def frame(origin, z, xhint=Vector((1, 0, 0))):
    z = Vector(z).normalized(); x = (xhint - z * xhint.dot(z)); x = x.normalized() if x.length > 1e-6 else z.orthogonal().normalized(); y = z.cross(x)
    M = Matrix.Identity(4)
    for i in range(3): M[i][0], M[i][1], M[i][2] = x[i], y[i], z[i]
    M.translation = Vector(origin); return M

# ================================================================= SKULL: half-profile, mirrored, lofted front to back
HALF = [[0, -24, 98], [14, -36, 95], [30, -38, 89], [46, -38.5, 83], [60, -37, 78], [74, -33, 75], [88, -24, 66], [98, -10, 46], [104, 16, 16]]
P = []
for i in range(len(HALF) - 1, -1, -1): P.append((-HALF[i][0], HALF[i][1]))
for i in range(1, len(HALF)): P.append((HALF[i][0], HALF[i][1]))
for i in range(len(HALF) - 2, -1, -1): P.append((HALF[i][0], HALF[i][2]))
for i in range(1, len(HALF) - 1): P.append((-HALF[i][0], HALF[i][2]))
outline = []
n = len(P)
for i in range(n):                         # filleted corners: crisp on the crown, generous round the chin
    pv, cu, nx = P[i - 1], P[i], P[(i + 1) % n]
    r = 5 if cu[1] < 0 else 26
    d1 = math.hypot(cu[0] - pv[0], cu[1] - pv[1]) or 1; d2 = math.hypot(nx[0] - cu[0], nx[1] - cu[1]) or 1
    rr = min(r, d1 / 2, d2 / 2)
    a = (cu[0] + (pv[0] - cu[0]) / d1 * rr, cu[1] + (pv[1] - cu[1]) / d1 * rr)
    b_ = (cu[0] + (nx[0] - cu[0]) / d2 * rr, cu[1] + (nx[1] - cu[1]) / d2 * rr)
    K = 3 if r > 10 else 2
    for k in range(K):
        t = k / K; u = 1 - t
        outline.append((u * u * a[0] + 2 * u * t * cu[0] + t * t * b_[0], u * u * a[1] + 2 * u * t * cu[1] + t * t * b_[1]))
OUTL = [(x * S_, PZ(y)) for x, y in outline]            # (X, Z) metres
ZC = PZ(30)                                            # scaling centre
RINGS = [(-0.27, 0.9), (-0.262, 0.955), (-0.247, 0.985), (-0.222, 1.0), (0.03, 1.0), (0.1, 0.978), (0.165, 0.93), (0.22, 0.85), (0.262, 0.7), (0.29, 0.5), (0.302, 0.3)]
bm = bmesh.new(); RV = []
for y, sc in RINGS:
    RV.append([bm.verts.new((x * sc, y, ZC + (z - ZC) * sc)) for x, z in OUTL])
nO = len(OUTL)
for k in range(len(RV) - 1):
    for i in range(nO): bm.faces.new((RV[k][i], RV[k][(i + 1) % nO], RV[k + 1][(i + 1) % nO], RV[k + 1][i]))
bm.faces.new(list(reversed(RV[0]))); bm.faces.new(RV[-1])
bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
skull = part("skull", bm, "Hull", "Body", 0.0)
# the face bowl: an ellipsoid cut deep into the front, its wound faces dark
BOWL_C = Vector((0, -0.31, PZ(44) + 0.01)); BOWL_R = Vector((0.355, 0.17, 0.152))
cbm = bm_sphere((0, 0, 0), 1.0, 28, 16)
for v in cbm.verts: v.co = Vector((v.co.x * BOWL_R.x, v.co.y * BOWL_R.y, v.co.z * BOWL_R.z)) + BOWL_C
cut(skull, cbm, "Dark")
def bowl_pt(x, z, off=0.0):
    """point on the bowl floor (the far side of the ellipsoid) and its normal, pointing out of the face."""
    q = 1 - (x / BOWL_R.x) ** 2 - ((z - BOWL_C.z) / BOWL_R.z) ** 2
    y = BOWL_C.y + BOWL_R.y * math.sqrt(max(q, 0.0))
    p = Vector((x, y, z)); nrm = -Vector((x / BOWL_R.x ** 2, (y - BOWL_C.y) / BOWL_R.y ** 2, (z - BOWL_C.z) / BOWL_R.z ** 2)).normalized()
    return p + nrm * off, nrm

# brow ridges: one per lobe, sweeping down and out, so the shadow into the eye field is a V
for sg in (-1, 1):
    pts = [(sg * 18, 2), (sg * 48, -2), (sg * 76, 6), (sg * 92, 24), (sg * 72, 20), (sg * 46, 12), (sg * 18, 14)]
    pts = [(x * S_, PZ(y)) for x, y in pts]
    if sg < 0: pts = list(reversed(pts))
    part(f"brow_{sg}", bm_prism(F_FRONT, pts, pts, -0.29, -0.262, 0.006), "HullLight", "Body", 0.004, 1)
# crown plates (bolted), louvre bank on the left lobe, inspection hatch on the right
for sg in (-1, 1):
    pp = [(sg * 34, -28), (sg * 56, -31), (sg * 58, -22), (sg * 36, -19)]
    pp = [(x * S_, PZ(y)) for x, y in pp]
    if sg < 0: pp = list(reversed(pp))
    part(f"crownplate_{sg}", bm_prism(F_FRONT, pp, pp, -0.285, -0.262, 0.003), "HullLight", "Body", 0.002, 1)
for k in range(4):
    x0 = -64 + k * 3; y0 = -14 + k * 7.5
    pts = [(x0, y0), (x0 + 22, y0 - 5), (x0 + 22, y0 - 3.6), (x0, y0 + 1.4)]
    pts = [(x * S_, PZ(y)) for x, y in pts]
    part(f"louvre_{k}", bm_prism(F_FRONT, pts, pts, -0.28, -0.262, 0.0), "Dark", "Body", 0.0)
hp = [(36, -18), (70, -10), (66, 10), (32, 3)]; hp = [(x * S_, PZ(y)) for x, y in hp]
part("hatch", bm_prism(F_FRONT, hp, hp, -0.281, -0.262, 0.003), "HullLight", "Body", 0.002, 1)
for bx, by in ((42, -13), (64, -7), (61, 5), (38, -1), (38, -25), (54, -27), (-38, -25), (-54, -27)):
    part(f"bolt_{bx}_{by}", bm_sphere((bx * S_, -0.283, PZ(by)), 0.0055, 6, 3), "Bezel", "Body", 0.0)
# side sensor pods on the flanks, each with a small red lens
for sg in (-1, 1):
    c = Vector((sg * 0.395, -0.08, PZ(38)))
    part(f"pod_{sg}", bm_roundbox(c - Vector((0.03, 0.05, 0.035)), c + Vector((0.03, 0.05, 0.035)), 0.01, 1), "HullLight", "Body", 0.0)
    gl = bm_sphere(c + Vector((sg * 0.026, -0.03, 0)), 0.011, 8, 5); uv_const(gl, (0.25, 0.5))
    part(f"podlens_{sg}", gl, "SentinelGlow", "Body", 0.0)
# stencil SN-100, worn, low on the right cheek
cu = bpy.data.curves.new("sten", "FONT"); cu.body = "SN-100"; cu.size = 0.032; cu.align_x = "CENTER"; cu.resolution_u = 2; cu.fill_mode = "FRONT"
to = bpy.data.objects.new("sten", cu); SC.collection.objects.link(to)
tme = bpy.data.meshes.new_from_object(to.evaluated_get(bpy.context.evaluated_depsgraph_get())); bpy.data.objects.remove(to)
bm = bmesh.new(); bm.from_mesh(tme)
for v in bm.verts: v.co = Vector((0.3 + v.co.x, -0.2715, PZ(52) + v.co.y))
for f in bm.faces:
    if f.normal.y > 0: f.normal_flip()
part("stencil", bm, "Bezel", "Body", 0.0)

# ================================================================= EYES: berries in chrome sockets, packed across the bowl
EYEBONES = {}
EYES = [[0, 3, 16], [-28, -5, 8.5], [28, -5, 8.5], [-15, 18, 7], [15, 18, 7], [-48, 3, 6.5], [48, 3, 6.5], [0, -18, 6], [-35, -20, 5], [35, -20, 5],
        [-64, -3, 4.5], [64, -3, 4.5], [-54, 17, 4], [54, 17, 4], [-18, -29, 3.5], [18, -29, 3.5], [-32, 26, 3.5], [32, 26, 3.5]]
DEAD = 8
FY = PZ(44)
EYE_LIST = []
for i, (dx, dy, r) in enumerate(EYES):
    er = r * 0.85 * S_ * (1.0 if i else 0.98)
    p, nrm = bowl_pt(dx * S_, FY - dy * S_)
    Mf = frame(p, nrm)
    seg = 14 if i == 0 else (10 if er > 0.02 else 8)
    part(f"esock_{i}", cone_ring(Mf, er * 1.32, er * 1.04, -0.004, er * 0.42 + 0.003, seg), "Bezel", "Body", 0.0)
    c = p + nrm * (er * 0.3)
    us, vs = (18, 10) if i == 0 else ((10, 6) if er > 0.02 else (8, 5))
    bL = lens_bm(er, us, vs, (1, 1, 1), 0.75 if i == 0 else 0.25)
    bmesh.ops.transform(bL, matrix=Mf.to_3x3().to_4x4(), verts=bL.verts); bmesh.ops.translate(bL, vec=c, verts=bL.verts)
    bn = "MainEye" if i == 0 else f"Eye{i:02d}"
    part(f"elens_{i}", bL, "DeadGlass" if i == DEAD else "SentinelEye", "Body" if i == DEAD else bn, 0.0)
    if i != DEAD: EYEBONES[bn] = (c.copy(), c + nrm * (0.12 if i == 0 else 0.04))
    EYE_LIST.append((bn, dx, dy, er, i == DEAD))
    if i == DEAD:              # cracked: pale slivers across the dead lens
        for k, ang in enumerate((0.6, -0.8, 2.2)):
            M2 = Mf @ Matrix.Translation((0, 0, er * 1.28)) @ Matrix.Rotation(ang, 4, "Z")
            pts = rect(0, er * 1.0, -0.0009, 0.0009)
            part(f"crack_{k}", bm_prism(M2, pts, pts, -0.0008, 0.0012), "Bezel", "Body", 0.0)

# ================================================================= ROOT HUB under the chin
HUB_Y = 0.03
def hcyl(name, r, z0, z1, mat_, seg=16, bone="Body", bw=0.0):
    return part(name, bm_cyl(F_AT(F_TOP, (0, HUB_Y, 0)), r, z0, z1, seg), mat_, bone, bw, 1)
hcyl("collar", 0.155, 1.33, 1.405, "HullLight", 16, bw=0.006)
hcyl("collar_lip", 0.163, 1.322, 1.338, "Dark", 16)
# ribbed drum: a dark core, a lit core band seen through a cage of bars
hcyl("drum_core", 0.1, 1.19, 1.33, "Dark", 12)
gb = bm_cyl(F_AT(F_TOP, (0, HUB_Y, 0)), 0.104, 1.235, 1.3, 14); uv_const(gb, (0.25, 0.5))
part("core_glow", gb, "SentinelGlow", "Body", 0.0)
for k in range(10):
    a = 2 * math.pi * (k + 0.5) / 10; c = Vector((0.12 * math.sin(a), HUB_Y - 0.12 * math.cos(a), 0))
    part(f"cage_{k}", bm_roundbox(c + Vector((-0.009, -0.009, 1.225)), c + Vector((0.009, 0.009, 1.31)), 0.003, 1), "Hull", "Body", 0.0)
for z0 in (1.19, 1.31):
    part(f"drumring_{z0}", bm_ring(F_AT(F_TOP, (0, HUB_Y, 0)), ngon(16, 0.135), ngon(16, 0.095), z0, z0 + 0.02), "HullLight", "Body", 0.0)
hcyl("base", 0.088, 1.12, 1.19, "Hull", 14)
gl = bm_cyl(F_AT(F_TOP, (0, HUB_Y, 0)), 0.04, 1.112, 1.122, 12); uv_const(gl, (0.25, 0.5))
part("base_lens", gl, "SentinelGlow", "Body", 0.0)
# rear manifold: the back limbs run out from behind the hull with this block covering where they meet it
part("manifold", bm_roundbox((-0.2, 0.1, 1.3), (0.2, 0.27, 1.47), 0.025, 2), "Hull", "Body", 0.0)
# manipulator stubs under the chin: short, blunt, matte, at mixed depths and gauges (not teeth: no points, no highlight)
for k, (x, y, L, r, tilt) in enumerate(((-0.075, -0.17, 0.05, 0.011, 8), (-0.035, -0.2, 0.075, 0.009, -5), (0.005, -0.18, 0.06, 0.013, 3),
                                        (0.045, -0.205, 0.08, 0.008, 10), (0.085, -0.165, 0.045, 0.01, -8))):
    top = Vector((x, y, PZ(92) + 0.02)); d = Vector((math.sin(math.radians(tilt)) * 0.3, -0.35, -1)).normalized()
    M = frame(top, -d)
    part(f"stub_{k}", bm_cyl(M, r, -L, 0.0, 8), "Matte", "Body", 0.0)
    part(f"stubk_{k}", bm_cyl(M, r * 1.25, -L * 0.55, -L * 0.4, 8), "Matte", "Body", 0.0)
    part(f"stubtip_{k}", bm_sphere(top - d * L, r * 0.95, 8, 4), "Matte", "Body", 0.0)

# ================================================================= WHIPS: 8 ribbed tapered tubes, 5 bones each, grapple claw at the tip
NB = 5; LB = E("LB", 0.21); WL = NB * LB
WHIPS = []
FRONT = [(-30, 0.132, 1.25), (30, 0.132, 1.25), (-78, 0.132, 1.25), (78, 0.132, 1.25)]          # (azimuth deg, radius, z) on the drum
REAR = [(-158, Vector((-0.08, 0.27, 1.37))), (158, Vector((0.08, 0.27, 1.37))), (-122, Vector((-0.2, 0.22, 1.37))), (122, Vector((0.2, 0.22, 1.37)))]
roots = []
for az, rr_, z in FRONT:
    a = math.radians(az); roots.append((az, Vector((rr_ * math.sin(a), HUB_Y - rr_ * math.cos(a), z)), True))
for az, p in REAR: roots.append((az, p, False))
R0W = 0.034; R1W = 0.014
for k, (az, root, front) in enumerate(roots):
    a = math.radians(az); rad = Vector((math.sin(a), -math.cos(a), 0)); side = rad.cross(Vector((0, 0, 1))).normalized()
    up = side.cross(rad)
    nm = f"Whip{k}"
    # socket on the hull: mount plate + dark cup + chrome ball (front limbs mounted in the open)
    Mr = frame(root, rad)
    if front:
        part(f"{nm}_plate", bm_prism(Mr, rect(-0.04, 0.04, -0.045, 0.045), rect(-0.04, 0.04, -0.045, 0.045), -0.03, -0.012, 0.004), "Hull", "Body", 0.0)
    part(f"{nm}_cup", bm_cyl(Mr, 0.046, -0.02, 0.02, 12), "Dark", "Body", 0.0)
    part(f"{nm}_ball", bm_sphere(root + rad * 0.022, 0.038, 8, 5), "Bezel", "Body", 0.0)
    # ribbed tube along +rad: ring pairs (crown, groove)
    tb = bmesh.new(); rings = []; RIB = 0.07
    s = 0.0; ss = []
    while s < WL - 0.02: ss += [s, s + RIB * 0.62]; s += RIB
    ss.append(WL)
    for s in ss:
        t = s / WL; r = R0W + (R1W - R0W) * t
        crown = (ss.index(s) % 2 == 0)
        rr2 = r * (1.0 if crown else 0.74)
        c = root + rad * (0.02 + s)
        rings.append(([tb.verts.new(c + (side * math.cos(2 * math.pi * q / 8) + up * math.sin(2 * math.pi * q / 8)) * rr2) for q in range(8)], s))
    for j in range(len(rings) - 1):
        for q in range(8):
            tb.faces.new((rings[j][0][q], rings[j][0][(q + 1) % 8], rings[j + 1][0][(q + 1) % 8], rings[j + 1][0][q]))
    tb.faces.new(list(reversed(rings[0][0]))); tb.faces.new(rings[-1][0])
    bmesh.ops.recalc_face_normals(tb, faces=tb.faces[:])
    o = part(f"{nm}_tube", tb, "Whip", f"{nm}_0", 0.0); o["whip"] = k
    # grapple claw on the last bone: collar, red sensor hub, three hooked prongs
    tip = root + rad * (0.02 + WL)
    part(f"{nm}_collar", bm_cyl(frame(tip - rad * 0.03, rad), R1W * 1.5, 0.0, 0.035, 8), "Whip", f"{nm}_{NB - 1}", 0.0)
    hb = bm_sphere(tip + rad * 0.03, 0.02, 6, 4); uv_const(hb, (0.25, 0.5))
    part(f"{nm}_hub", hb, "SentinelGlow", f"{nm}_{NB - 1}", 0.0)
    for pi_ in range(3):
        ang = 2 * math.pi * pi_ / 3 + 0.3
        outw = side * math.cos(ang) + up * math.sin(ang)
        p0 = tip + rad * 0.03 + outw * 0.012; p1 = p0 + (rad * 0.8 + outw * 0.6).normalized() * 0.05; p2 = p1 + (rad * 0.9 - outw * 0.45).normalized() * 0.045
        for si, (pa, pb, ra, rb) in enumerate(((p0, p1, 0.0075, 0.006), (p1, p2, 0.006, 0.0025))):
            d = (pb - pa); Mp = frame(pa, d, outw)
            part(f"{nm}_prong{pi_}_{si}", bm_prism(Mp, ngon(4, ra, math.pi / 4), ngon(4, rb, math.pi / 4), 0.0, d.length + 0.003, 0.0), "Whip", f"{nm}_{NB - 1}", 0.0)
    bones = [(root + rad * (0.02 + LB * i), root + rad * (0.02 + LB * (i + 1))) for i in range(NB)]
    bones[0] = (root.copy(), bones[0][1])
    WHIPS.append(dict(name=nm, k=k, az=az, front=front, bones=bones, side=side, root=root, L=[(b_[1] - b_[0]).length for b_ in bones]))

# ================================================================= finish
for o in PARTS:
    bw, seg = float(o["bw"]), int(o["seg"])
    if bw > 0:
        md = o.modifiers.new("bev", "BEVEL"); md.width = bw; md.segments = seg
        md.limit_method = "ANGLE"; md.angle_limit = math.radians(40); md.use_clamp_overlap = True
    apply_mods(o)
    for cbm, cm in CUTS.get(o.name, []): do_cut(o, cbm, cm)
    if o.data.materials[0].name not in GLOWM and not o.name.startswith("elens"):
        bm = bmesh.new(); bm.from_mesh(o.data)
        for e in bm.edges: e.smooth = not (len(e.link_faces) == 2 and e.calc_face_angle(0) > math.radians(50))
        bm.to_mesh(o.data); bm.free()
        if not o.name.endswith("_tube"):
            wn = o.modifiers.new("wn", "WEIGHTED_NORMAL"); wn.mode = "FACE_AREA"; wn.weight = 50; wn.keep_sharp = True
            apply_mods(o)
    o.data.transform(o.matrix_world); o.matrix_world = Matrix.Identity(4)
    if o.get("whip") is not None:                       # tube: blend across each joint over +-5 cm
        W = WHIPS[int(o["whip"])]; gs = [o.vertex_groups.new(name=f"{W['name']}_{i}") for i in range(NB)]
        rad = (W["bones"][0][1] - W["bones"][0][0]).normalized()
        for v in o.data.vertices:
            s = (v.co - W["root"]).dot(rad); bi = max(0, min(NB - 1, int(s / LB))); u = s / LB - bi
            w = {bi: 1.0}; h = 0.05 / LB
            if u < h and bi > 0: f = 0.5 * (1 - u / h); w = {bi: 1 - f, bi - 1: f}
            elif u > 1 - h and bi < NB - 1: f = 0.5 * (1 - (1 - u) / h); w = {bi: 1 - f, bi + 1: f}
            for b_, ww in w.items(): gs[b_].add([v.index], ww, "REPLACE")
    else:
        o.vertex_groups.new(name=o["bone"]).add(list(range(len(o.data.vertices))), 1.0, "REPLACE")
if os.environ.get("TRIS"):
    import re as _re
    from collections import Counter as _C
    _c = _C()
    for o in PARTS: o.data.calc_loop_triangles(); _c[_re.sub(r"(_?-?[0-9.]+)", "", o.name)] += len(o.data.loop_triangles)
    for k_, v in _c.most_common(30): print("TRI", v, k_)
main = skull
with bpy.context.temp_override(active_object=main, selected_editable_objects=PARTS, selected_objects=PARTS):
    bpy.ops.object.join()
main.name = "Sentinel"; main.data.name = "Sentinel"
me = main.data; uniq = {}; remap = []
for m_ in me.materials:
    if m_.name not in uniq: uniq[m_.name] = len(uniq)
    remap.append(uniq[m_.name])
mi = np.zeros(len(me.polygons), np.int32); me.polygons.foreach_get("material_index", mi); mi = np.array(remap)[mi]
names = list(uniq.keys()); me.materials.clear()
for n_ in names: me.materials.append(bpy.data.materials[n_])
me.polygons.foreach_set("material_index", mi)
while len(me.uv_layers) > 1: me.uv_layers.remove(me.uv_layers[-1])
if me.uv_layers: me.uv_layers[0].name = "UVMap"
# ---------------------------------------------------------------- armature
BODY_Z = E("BODYZ", 1.55)
arm_data = bpy.data.armatures.new("Armature"); arm = bpy.data.objects.new("Armature", arm_data); SC.collection.objects.link(arm)
bpy.context.view_layer.objects.active = arm; bpy.ops.object.mode_set(mode="EDIT"); eb = arm_data.edit_bones
def nb(name, h, t, par=None, roll_up=None):
    e = eb.new(name); e.head = h; e.tail = t
    if par: e.parent = eb[par]; e.use_connect = False
    if roll_up is not None: e.align_roll(roll_up)
    return e
nb("Root", (0, 0, 0), (0, 0, 0.25), None, Vector((0, -1, 0)))
nb("Body", (0, HUB_Y, BODY_Z), (0, HUB_Y, BODY_Z + 0.3), "Root", Vector((0, -1, 0)))
for bn, (h, t) in EYEBONES.items(): nb(bn, h, t, "Body", Vector((0, 0, 1)))
for W in WHIPS:
    par = "Body"; upv = W["side"].cross((W["bones"][0][1] - W["bones"][0][0]).normalized())
    for i, (h, t) in enumerate(W["bones"]):
        e = nb(f"{W['name']}_{i}", h, t, par, upv); par = e.name
        if i: e.use_connect = True
bpy.ops.object.mode_set(mode="OBJECT")
for p_ in arm.pose.bones: p_.rotation_mode = "QUATERNION"
for b_ in arm_data.bones:
    if main.vertex_groups.get(b_.name) is None: main.vertex_groups.new(name=b_.name)
main.parent = arm; md = main.modifiers.new("Armature", "ARMATURE"); md.object = arm
arm["whips"] = json.dumps([dict(name=W["name"], k=W["k"], az=W["az"], front=W["front"]) for W in WHIPS])
arm["eyes"] = json.dumps(EYE_LIST)
for m_ in bpy.data.materials:
    if m_.users == 0: bpy.data.materials.remove(m_)
me.calc_loop_triangles(); co = np.array([v.co for v in me.vertices])
print("STATS tris", len(me.loop_triangles), "verts", len(me.vertices), "bones", len(arm_data.bones), "bounds", co.min(0).round(3), co.max(0).round(3), "mats", [m_.name for m_ in me.materials])
bpy.ops.wm.save_as_mainfile(filepath=OUT)
