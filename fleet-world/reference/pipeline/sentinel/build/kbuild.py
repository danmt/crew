# SENTINEL hunter-seeker squid (SN-100): armoured egg head pod, dense red eye cluster in a dark face, 6 trailing tentacles from the rear rim + 2 work arms. It flies.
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
mat("Hull", (0.2, 0.21, 0.235), 0.6, 0.5)
mat("HullLight", (0.42, 0.43, 0.46), 0.7, 0.44)       # worn plate edges, keels
mat("Dark", (0.011, 0.012, 0.016), 0.5, 0.5)        # bowl, seams, sockets, cavities
mat("Bezel", (0.3, 0.31, 0.34), 0.8, 0.46)          # chrome sockets, ball joints, bolts
mat("Whip", (0.15, 0.16, 0.18), 0.55, 0.5)
mat("WhipRing", (0.34, 0.35, 0.38), 0.7, 0.46)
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
img = np.ones((H_, W_, 4), np.float32); img[..., 0] = g; img[..., 1] = g * 0.03; img[..., 2] = g * 0.03     # fixed red glow (no slot tint)
img[..., :3] = np.where(img[..., :3] <= 0.0031308, img[..., :3] * 12.92, 1.055 * np.power(img[..., :3], 1 / 2.4) - 0.055)
gimg = bpy.data.images.new("SentinelGlowTex", W_, H_, alpha=False); gimg.pixels[:] = img.ravel(); gimg.pack()
def glowmat(name, strength):
    m = mat(name, (0.02, 0.01, 0.01), 0.0, 0.16)
    nt = m.node_tree; bs = nt.nodes["Principled BSDF"]
    tx = nt.nodes.new("ShaderNodeTexImage"); tx.image = gimg; tx.interpolation = "Linear"
    nt.links.new(tx.outputs[0], bs.inputs["Emission Color"]); bs.inputs["Emission Strength"].default_value = strength
glowmat("SentinelEye", E("GLOW", 1.3)); glowmat("SentinelGlow", E("GLOW2", 1.2))
GLOWM = ("SentinelEye", "SentinelGlow")

# ---------------------------------------------------------------- PAINT: one 256^2 baseColor atlas (sRGB), worn oxide-red coat over gunmetal
#  A u0-.5  v0-1 : carapace plate (v=front->rear lip, u=across the arc): chips at the rear lip and the side edges, grime where it tucks under
#  B u.5-.75 v0-.5: core hull paint, scuffs   C u.5-.75 v.5-1: bare worn metal edge (lips, keels, rims) with paint flecks
#  D u.75-1 v0-.5 : arm armour band paint, chipped at both band edges   E u.75-1 v.5-1: gunmetal arm hose with grime
PX = 256; rng_ = np.random.RandomState(7)
def noise(sz, cells, oct_=3):
    out = np.zeros((sz, sz), np.float32); amp = 1.0; tot = 0
    for o in range(oct_):
        c = cells * 2 ** o; g0 = rng_.rand(c + 1, c + 1).astype(np.float32)
        xs = np.linspace(0, c, sz, endpoint=False); i0 = xs.astype(int); f = xs - i0; f = f * f * (3 - 2 * f)
        a0 = g0[i0][:, i0] * (1 - f)[None, :] + g0[i0][:, i0 + 1] * f[None, :]
        a1 = g0[i0 + 1][:, i0] * (1 - f)[None, :] + g0[i0 + 1][:, i0 + 1] * f[None, :]
        out += amp * (a0 * (1 - f)[:, None] + a1 * f[:, None]); tot += amp; amp *= 0.5
    return out / tot
PAINT = np.array([E('PR', 0.31), E('PG', 0.275), E('PB', 0.225)]); PAINT2 = np.array([0.22, 0.135, 0.095]); METAL = np.array([0.6, 0.575, 0.53]); GUN = np.array([E('GR', 0.45), E('GG', 0.41), E('GB', 0.34)]); GRIME = np.array([0.022, 0.018, 0.016])
n1 = noise(PX, 8); n2 = noise(PX, 32); n3 = noise(PX, 64, 2)
V_, U_ = np.mgrid[0:PX, 0:PX].astype(np.float32) / PX          # row = v (flipped below), col = u
col = np.zeros((PX, PX, 3), np.float32)
def paint_coat(mask_chip, mask_grime, n1=n1, n2=n2, n3=n3):
    base = PAINT[None, None] * (1 - 0.5 * n1[..., None]) + PAINT2[None, None] * 0.5 * n1[..., None]
    base *= (0.86 + 0.28 * n2[..., None])                          # mottled, dusty
    scuff = np.clip((n3 - 0.72) * 6, 0, 1)[..., None] * 0.35
    base = base * (1 - scuff) + METAL * 0.7 * scuff
    chip = np.clip(mask_chip + (n3 - 0.5) * 1.2, 0, 1)
    chip = (chip > 0.62).astype(np.float32)[..., None]
    out = base * (1 - chip) + (METAL * (0.75 + 0.3 * n2[..., None])) * chip
    gr = np.clip(mask_grime * (0.6 + 0.8 * n1), 0, 1)[..., None]
    return out * (1 - gr) + GRIME * gr
def edge(x, w): return np.clip(1 - x / w, 0, 1)
# A: plates
sq = (np.arange(PX) * 0.18).astype(int)          # plates map 15 cm onto the full v range: squash noise rows so the coat reads isotropic on the hull
ua = U_ / 0.5; A = paint_coat(0.85 * edge(1 - V_, 0.16) + 0.6 * edge(ua, 0.08) + 0.6 * edge(1 - ua, 0.08), 0.8 * edge(V_, 0.25), n1[sq], n2[sq], n3[sq])
col[:, :128] = A[:, :128]
B = paint_coat(0.25 * n1, 0.25 * edge(V_ * 2, 0.15)) * E("BEL", 1.8)          # belly: a lighter worn tone so the underside holds up against the floor
for vf in (0.1, 0.2, 0.3, 0.4):                      # underside panel seams with worn bright edges
    ln = (np.abs(V_ - vf) < 0.006)[..., None]; B = B * (1 - ln) + METAL * (0.85 + 0.25 * n2[..., None]) * ln
col[:128, 128:192] = B[:128, 128:192]
C = METAL * (0.7 + 0.35 * n2[..., None]); fl = (n3 > 0.7)[..., None] * 1.0; C = C * (1 - fl) + PAINT * 0.9 * fl
col[128:, 128:192] = C[128:, 128:192]
RIB_ = E("RIB", 0.145); TUBE_L = 2.0              # right column = arm hose, v = s / TUBE_L, armour bands painted at the rib crowns
sv = V_ * TUBE_L; ph = (sv % RIB_) / (RIB_ * 0.3); inb = (ph < 1.0) & (sv < 1.3)
D = paint_coat(0.9 * edge(np.clip(ph, 0, 1), 0.22) + 0.9 * edge(np.clip(1 - ph, 0, 1), 0.22), 0.0 * ph)
E_ = GUN * (0.75 + 0.4 * n2[..., None]); gr = np.clip((n1 - 0.45) * 2, 0, E("GRM", 0.35))[..., None]; E_ = E_ * (1 - gr) + GRIME * gr
lit = ((ph >= 1.0) & (ph < 1.12)) | ((sv % RIB_) > RIB_ * 0.965)          # worn bright metal edge either side of each band
T_ = np.where(inb[..., None], D, np.where(lit[..., None], METAL * (0.9 + 0.3 * n2[..., None]), E_))
col[:, 192:] = T_[:, 192:]
pimg = np.ones((PX, PX, 4), np.float32); pimg[..., :3] = np.clip(col, 0, 1)     # blender pixels start bottom-left: row 0 = v 0
pimg[..., :3] = np.where(pimg[..., :3] <= 0.0031308, pimg[..., :3] * 12.92, 1.055 * np.power(pimg[..., :3], 1 / 2.4) - 0.055)
paint_img = bpy.data.images.new("SentinelPaint", PX, PX, alpha=False); paint_img.pixels[:] = pimg.ravel(); paint_img.pack()
if os.environ.get("PAINTPNG"):
    paint_img.filepath_raw = os.environ["PAINTPNG"]; paint_img.file_format = "PNG"; paint_img.save()
def paintmat(name, metal, rough):
    if name in bpy.data.materials: bpy.data.materials.remove(bpy.data.materials[name])
    m = mat(name, (1, 1, 1), metal, rough); nt = m.node_tree; bs = nt.nodes["Principled BSDF"]
    tx = nt.nodes.new("ShaderNodeTexImage"); tx.image = paint_img; tx.interpolation = "Linear"
    nt.links.new(tx.outputs[0], bs.inputs["Base Color"]); return m
paintmat("Hull", E("MH", 0.08), 0.56); paintmat("HullLight", E("ML", 0.3), 0.4); paintmat("Whip", E("MW", 0.1), 0.5); paintmat("WhipRing", 0.3, 0.6)
GLOWM = GLOWM + ()
def set_uvs(bm, fn):
    """fn(face, loop) -> (u, v) in atlas space"""
    uvl = bm.loops.layers.uv.get("UVMap") or bm.loops.layers.uv.new("UVMap")
    for f in bm.faces:
        for l in f.loops: l[uvl].uv = fn(f, l)
    return bm
def sec_param(co):
    a, b, zc = prof(min(max(co.y, YN), YT - 0.001)); a = max(a, 1e-3); b = max(b, 1e-3)
    return math.atan2(co.x / a, (co.z - zc) / b)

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


ZB = E("ZB", 1.55)
YN, YT = E("YN", -0.47), E("YT", 0.5)
def sm(a, b, x): x = min(1.0, max(0.0, (x - a) / (b - a))); return x * x * (3 - 2 * x)
def lerp_(a, b, u): return a + (b - a) * u
def prof(y):
    """egg head pod: broad blunt face, widest at 40 %, tapering to the rear rim (t .86) and a small rear cap."""
    t = (y - YN) / (YT - YN)
    if t < 0.36: a = 0.25 + 0.11 * math.sin(0.5 * math.pi * t / 0.36)
    elif t < 0.86: a = 0.36 - 0.18 * sm(0.36, 0.86, t)
    else: a = 0.18 * math.sqrt(max(0.0, 1 - ((t - 0.86) / 0.14) ** 2))
    return a, a * 0.9, ZB + 0.02 * sm(0.3, 0.9, t)
def sec(y, th, s=1.0, belly=0.86):
    a, b, zc = prof(y); c = math.cos(th)
    zz = b * s * c * (1.0 + 0.07 * c ** 10) if c >= 0 else b * s * c * belly
    return Vector((a * s * math.sin(th), y, zc + zz))
# core hull
NT = 20; core = bmesh.new(); rings = []
ys = [YN + (YT - YN) * u for u in (0.0, 0.03, 0.08, 0.15, 0.24, 0.34, 0.44, 0.54, 0.64, 0.74, 0.82, 0.88, 0.93, 0.97, 0.993)]
for y in ys: rings.append([core.verts.new(sec(y, 2 * math.pi * i / NT, 0.97)) for i in range(NT)])
for k in range(len(rings) - 1):
    for i in range(NT): core.faces.new((rings[k][i], rings[k][(i + 1) % NT], rings[k + 1][(i + 1) % NT], rings[k + 1][i]))
core.faces.new(list(reversed(rings[0])))
tipv = core.verts.new((0, YT, prof(YT - 0.01)[2]))
for i in range(NT): core.faces.new((rings[-1][i], rings[-1][(i + 1) % NT], tipv))
bmesh.ops.recalc_face_normals(core, faces=core.faces[:])
def _core_uv(f, l):
    co = l.vert.co; th = sec_param(co); fc = f.calc_center_median(); thc = sec_param(fc)
    if abs(th - thc) > math.pi: th += 2 * math.pi * (1 if thc > th else -1)
    return (0.5 + 0.25 * (th / (2 * math.pi) + 0.5), 0.5 * min(1.0, max(0.0, (co.y - YN) / (YT - YN))))
set_uvs(core, _core_uv)
part("core", core, "Hull", "Body", 0.0)
# smooth overlapping ridged shells: each wraps the top and sides, its flared rear lip over the next
PL = [YN - 0.03] + [YN + (YT - YN) * u for u in (0.3, 0.58, 0.85)]
TH = 2.9; NTH = 16
for k in range(len(PL) - 1):
    y0, y1 = PL[k] - (0.0 if k == 0 else 0.03), PL[k + 1]
    bm = bmesh.new(); outer = []; inner = []
    for j, y in enumerate((y0, (y0 + y1) / 2, y1)):
        yy = max(y, YN + 0.005); s = (1.02, 1.045, 1.07)[j] + (0.03 if k == 0 and j == 0 else 0)
        outer.append([bm.verts.new(sec(yy, -TH / 2 + TH * i / NTH, s) + Vector((0, y - yy, 0))) for i in range(NTH + 1)])
        inner.append([bm.verts.new(sec(yy, -TH / 2 + TH * i / NTH, s - 0.035) + Vector((0, y - yy, 0))) for i in range(NTH + 1)])
    for j in range(2):
        for i in range(NTH):
            bm.faces.new((outer[j][i], outer[j][i + 1], outer[j + 1][i + 1], outer[j + 1][i]))
            bm.faces.new((inner[j][i + 1], inner[j][i], inner[j + 1][i], inner[j + 1][i + 1]))
    for j in (0, 2):
        for i in range(NTH): bm.faces.new((outer[j][i], inner[j][i], inner[j][i + 1], outer[j][i + 1]))
    for i in (0, NTH):
        for j in range(2): bm.faces.new((outer[j][i], outer[j + 1][i], inner[j + 1][i], inner[j][i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    set_uvs(bm, lambda f, l, y0=y0, y1=y1: (0.5 * min(1.0, max(0.0, sec_param(l.vert.co) / TH + 0.5)) * 0.98 + 0.005, min(0.995, max(0.005, (l.vert.co.y - y0) / (y1 - y0)))))
    part(f"plate_{k}", bm, "Hull", "Body", 0.0)
    lb = bmesh.new(); A = []; B = []
    for i in range(NTH + 1):
        th = -TH / 2 + TH * i / NTH
        A.append(lb.verts.new(sec(y1 - 0.012, th, 1.068))); B.append(lb.verts.new(sec(y1, th, 1.078)))
    for i in range(NTH): lb.faces.new((A[i], A[i + 1], B[i + 1], B[i]))
    lb.normal_update()
    for f in lb.faces:
        if f.normal.dot(f.calc_center_median() - Vector((0, f.calc_center_median().y, prof(y1)[2]))) < 0: f.normal_flip()
    for f in list(lb.faces):
        vv = [lb.verts.new(v.co + f.normal * -0.004) for v in f.verts]; lb.faces.new(list(reversed(vv)))
    set_uvs(lb, lambda f, l: (0.505 + 0.24 * min(1.0, max(0.0, sec_param(l.vert.co) / TH + 0.5)), 0.52 + 0.46 * ((k * 0.37) % 1.0)))
    part(f"lip_{k}", lb, "HullLight", "Body", 0.0)
# dorsal ridge: a raised spine strip along the crown (ridged armour)
sp = bmesh.new(); SA = []; SB = []
for j in range(9):
    y = YN + 0.06 + (YT - YN - 0.2) * j / 8; top = sec(y, 0.0, 1.075)
    SA.append(sp.verts.new(top + Vector((-0.018, 0, -0.01)))); SB.append(sp.verts.new(top + Vector((0.018, 0, -0.01))))
    SA.append(sp.verts.new(top + Vector((-0.008, 0, 0.022)))); SB.append(sp.verts.new(top + Vector((0.008, 0, 0.022))))
for j in range(8):
    a0, a1, b0, b1 = SA[2 * j], SA[2 * j + 1], SB[2 * j], SB[2 * j + 1]; a2, a3, b2, b3 = SA[2 * j + 2], SA[2 * j + 3], SB[2 * j + 2], SB[2 * j + 3]
    sp.faces.new((a0, a2, a3, a1)); sp.faces.new((a1, a3, b3, b1)); sp.faces.new((b1, b3, b2, b0))
bmesh.ops.recalc_face_normals(sp, faces=sp.faces[:])
set_uvs(sp, lambda f, l: (0.6 + 0.3 * (l.vert.co.y - YN) / (YT - YN), 0.7))
pass
# stencil on the left flank
cu = bpy.data.curves.new("sten", "FONT"); cu.body = "SN-100"; cu.size = 0.04; cu.align_x = "CENTER"; cu.resolution_u = 2; cu.fill_mode = "FRONT"
to = bpy.data.objects.new("sten", cu); SC.collection.objects.link(to)
tme = bpy.data.meshes.new_from_object(to.evaluated_get(bpy.context.evaluated_depsgraph_get())); bpy.data.objects.remove(to)
bm = bmesh.new(); bm.from_mesh(tme); ps = sec(0.02, -1.15, 1.082)
for v in bm.verts: v.co = Vector((ps.x - 0.003, ps.y - v.co.x, ps.z + v.co.y))
for f in bm.faces:
    if f.normal.x > 0: f.normal_flip()
pass  # stencil dropped: it showed through at grazing silhouettes

# ================================================================= FACE: dark front, armoured brow, dense eye cluster
_, _, zf = prof(YN); DC = Vector((0, YN + 0.01, zf - 0.025)); DR = Vector((0.225, 0.075, 0.19))
db = bm_sphere((0, 0, 0), 1.0, 18, 10)
for v in db.verts: v.co = Vector((v.co.x * DR.x, v.co.y * DR.y, v.co.z * DR.z)) + DC
part("dish", db, "Dark", "Body", 0.0)
def dish_pt(x, z):
    q = 1 - (x / DR.x) ** 2 - ((z - DC.z) / DR.z) ** 2
    y = DC.y - DR.y * math.sqrt(max(q, 0.02))
    nrm = Vector((x / DR.x ** 2, (y - DC.y) / DR.y ** 2, (z - DC.z) / DR.z ** 2)).normalized()
    return Vector((x, y, z)), nrm
for sg in (-1, 1):       # armoured brow: two heavy ridges meeting low in the middle, overhanging the eye cluster
    pts = [(0.0, 0.12), (sg * 0.11, 0.165), (sg * 0.235, 0.1), (sg * 0.25, 0.04), (sg * 0.2, 0.075), (sg * 0.1, 0.12), (0.0, 0.085)]
    pts = [(x, DC.z + z) for x, z in pts]
    if sg < 0: pts = list(reversed(pts))
    bb = bm_prism(F_FRONT, pts, pts, YN - 0.07, YN + 0.08, 0.008)
    set_uvs(bb, lambda f, l: (0.1 + 0.5 * (0.5 + l.vert.co.x), 0.45 + 0.3 * (l.vert.co.y - YN)))
    part(f"brow_{sg}", bb, "Hull", "Body", 0.0)
# cheek guards wrapping the face sides
for sg in (-1, 1):
    pts = [(sg * 0.25, 0.04), (sg * 0.27, -0.06), (sg * 0.22, -0.16), (sg * 0.2, -0.13), (sg * 0.235, -0.05), (sg * 0.225, 0.03)]
    pts = [(x, DC.z + z) for x, z in pts]
    if sg < 0: pts = list(reversed(pts))
    bb = bm_prism(F_FRONT, pts, pts, YN - 0.03, YN + 0.1, 0.006)
    set_uvs(bb, lambda f, l: (0.1 + 0.5 * (0.5 + l.vert.co.x), 0.6 + 0.3 * (l.vert.co.y - YN)))
    part(f"cheek_{sg}", bb, "Hull", "Body", 0.0)
EYEBONES = {}
EYES = [(0.0, -0.03, 0.055),
        (-0.092, 0.045, 0.034), (0.092, 0.045, 0.034), (-0.125, -0.055, 0.03), (0.125, -0.055, 0.03),
        (0.0, 0.075, 0.026), (-0.058, -0.125, 0.024), (0.058, -0.125, 0.024),
        (-0.172, 0.025, 0.02), (0.172, 0.025, 0.02), (-0.165, -0.12, 0.017), (0.165, -0.12, 0.017),
        (-0.048, 0.128, 0.016), (0.048, 0.128, 0.016)]
DEAD = 10
ANIM = set(range(14)) - {DEAD}
EYE_LIST = []
for i, (dx, dz, er) in enumerate(EYES):
    p, nrm = dish_pt(dx, DC.z + dz)
    Mf = frame(p, nrm)
    seg = 14 if i == 0 else (10 if er > 0.025 else 8)
    part(f"esock_{i}", cone_ring(Mf, er * 1.3, er * 1.03, -0.004, er * 0.42 + 0.003, seg), "Bezel", "Body", 0.0)
    if i != DEAD:        # iris shutter behind the lens: shows as a closed metal iris when the eye shrinks (dim / dead)
        sh = bmesh.new(); nseg = 8; base_ = [sh.verts.new(Mf @ Vector((er * 1.02 * math.cos(2 * math.pi * j / nseg), er * 1.02 * math.sin(2 * math.pi * j / nseg), er * 0.12))) for j in range(nseg)]
        top_ = sh.verts.new(Mf @ Vector((0, 0, er * 0.62)))
        for j in range(nseg): sh.faces.new((base_[j], base_[(j + 1) % nseg], top_))
        sh.normal_update()
        for f in sh.faces:
            if f.normal.dot(Mf.to_3x3() @ Vector((0, 0, 1))) < 0: f.normal_flip()
        uv_const(sh, (0.6, 0.75)); part(f"eshut_{i}", sh, "Bezel", "Body", 0.0)
    c = p + nrm * (er * 0.32)
    us, vs = (18, 10) if i == 0 else ((10, 6) if er > 0.025 else (8, 5))
    bL = lens_bm(er, us, vs, (1, 1, 1), 0.75 if i == 0 else 0.25)
    bmesh.ops.transform(bL, matrix=Mf.to_3x3().to_4x4(), verts=bL.verts); bmesh.ops.translate(bL, vec=c, verts=bL.verts)
    bn = "MainEye" if i == 0 else f"Eye{i:02d}"
    static = i == DEAD or i not in ANIM
    part(f"elens_{i}", bL, "DeadGlass" if i == DEAD else "SentinelEye", "Body" if static else bn, 0.0)
    if not static: EYEBONES[bn] = (c.copy(), c + nrm * (0.12 if i == 0 else 0.04))
    EYE_LIST.append((bn, dx / S_, -dz / S_, er, static))
    if i == DEAD:
        for k, ang in enumerate((0.6, -0.8, 2.2)):
            M2 = Mf @ Matrix.Translation((0, 0, er * 1.28)) @ Matrix.Rotation(ang, 4, "Z")
            pts = rect(0, er * 1.0, -0.0009, 0.0009)
            part(f"crack_{k}", bm_prism(M2, pts, pts, -0.0008, 0.0012), "Bezel", "Body", 0.0)
# ================================================================= REAR RIM collar (tentacle roots) + ventral lights
RIM_Y = YN + (YT - YN) * 0.86; RIM_C = Vector((0, RIM_Y, prof(RIM_Y)[2] - 0.03)); RIM_R = 0.125
Mr = frame(RIM_C, Vector((0, 1, 0)))
rb = bm_ring(Mr, ngon(20, 0.19), ngon(20, 0.11), -0.03, 0.035); set_uvs(rb, lambda f, l: (0.505 + 0.24 * (0.5 + 0.5 * math.atan2(l.vert.co.x, l.vert.co.z - RIM_C.z) / math.pi), 0.6))
part("rim", rb, "HullLight", "Body", 0.0)
part("rim_core", bm_cyl(Mr, 0.115, -0.02, 0.05, 16), "Dark", "Body", 0.0)
for j, y in enumerate((-0.18, 0.02, 0.2)):
    a, b, zc = prof(y); p = Vector((0, y, zc - 0.86 * b * 0.97 - 0.004))
    gl = bm_sphere(p, 0.02, 8, 4, (1.0, 1.6, 0.5)); uv_const(gl, (0.25, 0.5))
    part(f"vlight_{j}", gl, "SentinelGlow", "Belly", 0.0)

NB = 5
WHIPS = []
SPEC = [(-1, True), (1, True)] + [(ang, False) for ang in (35, -35, 95, -95, 155, -155)]   # work arms (side), tentacles (angle round the rim from the top)
for k, (az, work) in enumerate(SPEC):
    LB = E("LBW", 0.34) if work else E("LBT", 0.37); WL = NB * LB
    R0W, R1W = (0.058, 0.02) if work else (0.05, 0.0055)
    if work:
        y_ = -0.2; a_, b_, zc_ = prof(y_)
        root = Vector((az * a_ * 0.72, y_, zc_ - b_ * 0.62)); rad = Vector((az * 0.4, 0.5, -0.77)).normalized()
    else:
        ar = math.radians(az); off = Vector((math.sin(ar), 0, math.cos(ar)))
        root = RIM_C + off * RIM_R + Vector((0, 0.03, 0)); rad = (Vector((0, 1, 0.08)) + off * 0.36).normalized()
    side = rad.cross(Vector((0, 0, 1))).normalized(); up = side.cross(rad)
    nm = f"Arm{k}"
    part(f"{nm}_ball", bm_sphere(root, R0W * 1.12, 8, 5), "Bezel", "Body", 0.0)
    tb = bmesh.new(); rings_ = []; RIB = E("RIB", 0.145); kinds = []
    ss = []; s = 0.0
    while s < WL - 0.03: ss += [s, s + RIB * 0.3, s + RIB * 0.62]; s += RIB
    ss.append(WL)
    NS = 8
    for n_, s in enumerate(ss):
        t = min(1.0, s / WL); r = R1W + (R0W - R1W) * (1 - t) ** (0.95 if work else 1.45)
        kind = n_ % 3
        rr2 = r * (1.0, 1.0, 0.8)[kind] if s < WL else r * 0.6
        c = root + rad * (0.02 + s)
        kinds.append(kind)
        rings_.append([tb.verts.new(c + (side * math.cos(2 * math.pi * q_ / NS) + up * math.sin(2 * math.pi * q_ / NS)) * rr2) for q_ in range(NS)])
    for j in range(len(rings_) - 1):
        for q_ in range(NS):
            f_ = tb.faces.new((rings_[j][q_], rings_[j][(q_ + 1) % NS], rings_[j + 1][(q_ + 1) % NS], rings_[j + 1][q_]))
    tb.faces.new(list(reversed(rings_[0]))); tb.faces.new(rings_[-1])
    bmesh.ops.recalc_face_normals(tb, faces=tb.faces[:])
    vinfo = {}
    for j, rg in enumerate(rings_):
        for q_, v_ in enumerate(rg): vinfo[v_] = (j, q_)
    def _tube_uv(f, l, vinfo=vinfo, ss=ss, kinds=kinds, WL=WL):
        if l.vert not in vinfo: return (0.87, 0.99)
        j, q_ = vinfo[l.vert]; qs = [vinfo[x][1] for x in f.verts if x in vinfo]
        if q_ == 0 and max(qs) == NS - 1: q_ = NS
        return (0.755 + 0.24 * q_ / NS, min(0.997, ss[j] / TUBE_L))
    set_uvs(tb, _tube_uv)
    o = part(f"{nm}_tube", tb, "Whip", f"{nm}_0", 0.0); o["whip"] = k
    tip = root + rad * (0.02 + WL)
    if work:     # manipulator claw: wrist collar, red sensor hub, three hooked prongs
        part(f"{nm}_collar", uv_const(bm_cyl(frame(tip - rad * 0.035, rad), R1W * 1.6, 0.0, 0.04, 8), (0.87, 0.99)), "Whip", f"{nm}_{NB - 1}", 0.0)
        hb = bm_sphere(tip + rad * 0.03, 0.022, 8, 5); uv_const(hb, (0.25, 0.5))
        part(f"{nm}_hub", hb, "SentinelGlow", f"Tip{k}", 0.0)
        for pi_ in range(3):
            ang = 2 * math.pi * pi_ / 3 + 0.3
            outw = side * math.cos(ang) + up * math.sin(ang)
            p0 = tip + rad * 0.03 + outw * 0.014; p1 = p0 + (rad * 0.8 + outw * 0.6).normalized() * 0.065; p2 = p1 + (rad * 0.9 - outw * 0.45).normalized() * 0.06
            for si, (pa, pb, ra, rb) in enumerate(((p0, p1, 0.009, 0.007), (p1, p2, 0.007, 0.003))):
                d = (pb - pa); Mp = frame(pa, d, outw)
                part(f"{nm}_prong{pi_}_{si}", uv_const(bm_prism(Mp, ngon(4, ra, math.pi / 4), ngon(4, rb, math.pi / 4), 0.0, d.length + 0.003, 0.0), (0.6, 0.75)), "HullLight", f"{nm}_{NB - 1}", 0.0)
        tipoff = 0.12
    else:        # tentacle tip: small red light
        hb = bm_sphere(tip + rad * 0.004, 0.011, 6, 4); uv_const(hb, (0.25, 0.5))
        part(f"{nm}_tip", hb, "SentinelGlow", f"Tip{k}", 0.0)
        tipoff = 0.012
    bones = [(root + rad * (0.02 + LB * i), root + rad * (0.02 + LB * (i + 1))) for i in range(NB)]
    bones[0] = (root.copy(), bones[0][1])
    WHIPS.append(dict(tip=tip.copy(), rad=rad.copy(), name=nm, k=k, az=az, front=work, bones=bones, side=side, root=root, LB=LB, r0=R0W, r1=R1W, tipoff=tipoff, WL=WL))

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
    if o.get("whip") is not None or o.get("tube_of") is not None:     # tube + bands: blend across each joint over +-5 cm
        W = WHIPS[int(o["whip"] if o.get("whip") is not None else o["tube_of"])]; gs = [o.vertex_groups.new(name=f"{W['name']}_{i}") for i in range(NB)]; LB = W["LB"]
        rad = (W["bones"][0][1] - W["bones"][0][0]).normalized()
        for v in o.data.vertices:
            s = (v.co - W["root"]).dot(rad); bi = max(0, min(NB - 1, int(s / LB))); u = s / LB - bi
            w = {bi: 1.0}; h = E("BLEND", 0.14) / LB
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
main = PARTS[0]; CORE_NV = len(main.data.vertices)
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
BODY_Z = ZB
arm_data = bpy.data.armatures.new("Armature"); arm = bpy.data.objects.new("Armature", arm_data); SC.collection.objects.link(arm)
bpy.context.view_layer.objects.active = arm; bpy.ops.object.mode_set(mode="EDIT"); eb = arm_data.edit_bones
def nb(name, h, t, par=None, roll_up=None):
    e = eb.new(name); e.head = h; e.tail = t
    if par: e.parent = eb[par]; e.use_connect = False
    if roll_up is not None: e.align_roll(roll_up)
    return e
nb("Root", (0, 0, 0), (0, 0, 0.25), None, Vector((0, -1, 0)))
nb("Body", (0, 0, BODY_Z), (0, 0, BODY_Z + 0.3), "Root", Vector((0, -1, 0)))
for bn, (h, t) in EYEBONES.items(): nb(bn, h, t, "Body", Vector((0, 0, 1)))
for W in WHIPS:
    par = "Body"; upv = W["side"].cross((W["bones"][0][1] - W["bones"][0][0]).normalized())
    for i, (h, t) in enumerate(W["bones"]):
        e = nb(f"{W['name']}_{i}", h, t, par, upv); par = e.name
        if i: e.use_connect = True
    nb(f"Tip{W['k']}", W["tip"], W["tip"] + W["rad"] * 0.05, par, upv)     # lamp bone: scaled to 0 when the lights go out
nb("Belly", (0, 0, BODY_Z - 0.12), (0, 0, BODY_Z + 0.05), "Body", Vector((0, -1, 0)))
bpy.ops.object.mode_set(mode="OBJECT")
for p_ in arm.pose.bones: p_.rotation_mode = "QUATERNION"
for b_ in arm_data.bones:
    if main.vertex_groups.get(b_.name) is None: main.vertex_groups.new(name=b_.name)
main.parent = arm; md = main.modifiers.new("Armature", "ARMATURE"); md.object = arm
arm["whips"] = json.dumps([dict(name=W["name"], k=W["k"], az=W["az"], front=W["front"], r0=W["r0"], r1=W["r1"], tipoff=W["tipoff"]) for W in WHIPS])
arm["eyes"] = json.dumps(EYE_LIST); arm["core_nv"] = CORE_NV
for m_ in bpy.data.materials:
    if m_.users == 0: bpy.data.materials.remove(m_)
me.calc_loop_triangles(); co = np.array([v.co for v in me.vertices])
print("STATS tris", len(me.loop_triangles), "verts", len(me.vertices), "bones", len(arm_data.bones), "bounds", co.min(0).round(3), co.max(0).round(3), "mats", [m_.name for m_ in me.materials])
bpy.ops.wm.save_as_mainfile(filepath=OUT)
