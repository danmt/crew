# SENTINEL "ARGUS" (SN-100): procedural rigid-part build, after proto-a-argus.html.
# Usage: AB_DIR=<this dir> bl.sh -b --python sbuild.py -- out.blend
# Blender: Z up, front = -Y (exports to +Z in glTF). 1 proto px = S_ m.
# Bones: Root (floor) > Body (hull) > Leg{k}_0..3 > Pad{k};  Body > MainEye;  Body > Eye{nn} (one per small eye, scale = blink).
import os
exec(open(os.path.join(os.environ["AB_DIR"], "lib.py")).read())
E = lambda k, d: float(os.environ.get(k, d))
def Rnd(i):
    x = math.sin(i * 127.1 + 13.7) * 43758.5453; return x - math.floor(x)

S_ = 0.00433
FLOOR_PX = 560
def pz(py): return (FLOOR_PX - py) * S_          # proto y -> world z

# ---------------------------------------------------------------- materials (linear)
mat("Hull", (0.085, 0.098, 0.125), 0.55, 0.42)
mat("HullDark", (0.04, 0.045, 0.058), 0.55, 0.48)
mat("Dark", (0.011, 0.012, 0.016), 0.5, 0.5)
MATS["Seam"] = MATS["Socket"] = MATS["Joint"] = MATS["Dark"]
mat("Bezel", (0.24, 0.25, 0.28), 0.75, 0.3)
MATS["Stencil"] = MATS["Bezel"]
mat("Armor", (0.075, 0.087, 0.11), 0.55, 0.4)
mat("DeadGlass", (0.012, 0.012, 0.016), 0.2, 0.08)

# glow texture 128x64, grey (the page's emissiveFactor sets the hue; make_ship TINT marks slotTint)
# left half: lens (hot core, soft rim) for the small eyes, pads, tips. right half: the master iris.
W_, H_ = 128, 64
yy, xx = np.mgrid[0:H_, 0:W_].astype(np.float32)
r1 = np.sqrt((xx - 31.5) ** 2 + (yy - 31.5) ** 2) / 32.0
lens = 0.35 + 0.65 * np.clip(1 - r1, 0, 1) ** 0.9
lens = np.where(r1 < 0.28, 1.0, lens)
r2 = np.sqrt((xx - 95.5) ** 2 + (yy - 31.5) ** 2) / 32.0
iris = 0.3 + 0.45 * np.clip(1 - r2, 0, 1)
iris = np.where((r2 > 0.5) & (r2 < 0.58), 0.95, iris)                       # iris ring
iris = np.where((r2 > 0.17) & (r2 < 0.36), 1.0, iris)                       # hot core
iris = np.where(r2 <= 0.17, 0.08, iris)                                     # pupil
iris = iris * (1 - 0.12 * (np.sin(np.arctan2(yy - 31.5, xx - 95.5) * 16) > 0.6) * ((r2 > 0.6) & (r2 < 0.95)))  # iris fibres
g = np.where(xx < 64, lens, iris); g = np.clip(g, 0, 1)
img = np.ones((H_, W_, 4), np.float32); img[..., 0] = g; img[..., 1] = g * 0.98; img[..., 2] = g * 0.97
srgb = np.where(img[..., :3] <= 0.0031308, img[..., :3] * 12.92, 1.055 * np.power(img[..., :3], 1 / 2.4) - 0.055)
img[..., :3] = srgb
gimg = bpy.data.images.new("SentinelGlowTex", W_, H_, alpha=False); gimg.pixels[:] = img.ravel(); gimg.pack()
def glowmat(name, strength):
    m = mat(name, (0.02, 0.01, 0.01), 0.0, 0.18)
    nt = m.node_tree; bs = nt.nodes["Principled BSDF"]
    tx = nt.nodes.new("ShaderNodeTexImage"); tx.image = gimg; tx.interpolation = "Linear"
    nt.links.new(tx.outputs[0], bs.inputs["Emission Color"]); bs.inputs["Emission Strength"].default_value = strength
    return m
glowmat("SentinelEye", E("GLOW", 1.3))
glowmat("SentinelGlow", E("GLOW2", 1.2))
GLOWM = ("SentinelEye", "SentinelGlow")

def set_uv(o, fn):
    me = o.data
    if not me.uv_layers: me.uv_layers.new(name="UVMap")
    uv = me.uv_layers[0].data
    for p in me.polygons:
        for li in p.loop_indices:
            uv[li].uv = fn(me.vertices[me.loops[li].vertex_index].co)

# ---------------------------------------------------------------- hull profile (surface of revolution about Z)
SKIRT_PX = 400; DOMEC_PX = 296; RX = 112; RYU = 140
P0 = (RX * S_, pz(SKIRT_PX - 10)); P1 = ((RX + 6) * S_, pz(DOMEC_PX - 40)); P2 = (RX * 0.72 * S_, pz(DOMEC_PX - RYU)); P3 = (0.0, pz(DOMEC_PX - RYU))
def bez2(t, a, b_, c, d):
    u = 1 - t; return tuple(u ** 3 * a[i] + 3 * u * u * t * b_[i] + 3 * u * t * t * c[i] + t ** 3 * d[i] for i in range(2))
PROF = [bez2(i / 400, P0, P1, P2, P3) for i in range(401)]
ZTOP = P3[1]; ZRIM = P0[1]
def R_at(z):
    """hull radius at height z (monotone profile part)."""
    best = None
    for (r, zz) in PROF:
        if best is None or abs(zz - z) < abs(best[1] - z): best = (r, zz)
    return best[0]
def surf(theta, z, off=0.0):
    """point on the hull at azimuth theta (0 = front, -Y; + toward +X) and height z, pushed `off` along the normal."""
    k = min(range(len(PROF)), key=lambda i: abs(PROF[i][1] - z))
    a = PROF[max(k - 1, 0)]; b_ = PROF[min(k + 1, len(PROF) - 1)]
    dr, dz = b_[0] - a[0], b_[1] - a[1]; L = math.hypot(dr, dz) or 1
    nr, nz = dz / L, -dr / L                     # outward normal in (r, z)
    if nr < 0: nr, nz = -nr, -nz
    r = PROF[k][0]
    rad = Vector((math.sin(theta), -math.cos(theta), 0))
    p = rad * r + Vector((0, 0, PROF[k][1]))
    n = (rad * nr + Vector((0, 0, nz))).normalized()
    return p + n * off, n

# rings along the profile (denser toward the crown), seams at 8 meridians (+22.5 deg offset so the front is a petal)
NSEAM = 8; PET = 6; GROOVE = 0.0055; DEL = 0.011
angs = []; seamflag = []
for s in range(NSEAM):
    a0 = math.radians(22.5 + 45 * s)
    angs += [a0 - DEL / 0.49, a0, a0 + DEL / 0.49]; seamflag += [0, 1, 0]
    for j in range(1, PET):
        angs.append(a0 + math.radians(45) * j / PET); seamflag.append(0)
order = sorted(range(len(angs)), key=lambda i: angs[i] % (2 * math.pi))
angs = [angs[i] % (2 * math.pi) for i in order]; seamflag = [seamflag[i] for i in order]
ts = [0.0, 0.04, 0.1, 0.17, 0.25, 0.33, 0.41, 0.49, 0.56, 0.63, 0.69, 0.745, 0.79, 0.83, 0.865, 0.895, 0.92, 0.945, 0.965, 0.98, 0.992]
CROWN_Z = pz(DOMEC_PX - RYU + 22)
bm = bmesh.new(); rings = []; ringz = []
for t in ts:
    r, z = bez2(t, P0, P1, P2, P3)
    ring = []
    for a, sf in zip(angs, seamflag):
        rr_ = r - (GROOVE * min(1.0, max(0.0, (r - 0.08) / 0.1)) if sf else 0.0)
        ring.append(bm.verts.new((rr_ * math.sin(a), -rr_ * math.cos(a), z)))
    rings.append(ring); ringz.append(z)
apex = bm.verts.new((0, 0, ZTOP)); n = len(angs)
seamfaces = []
for k in range(len(rings) - 1):
    for i in range(n):
        f = bm.faces.new((rings[k][i], rings[k][(i + 1) % n], rings[k + 1][(i + 1) % n], rings[k + 1][i]))
        if seamflag[i] or seamflag[(i + 1) % n]: seamfaces.append(f)
for i in range(n): bm.faces.new((rings[-1][i], rings[-1][(i + 1) % n], apex))
# underside: lip turning in, then a dark shallow vault
under = [(0.47, ZRIM - 0.012), (0.42, ZRIM - 0.01), (0.3, ZRIM + 0.03), (0.0, ZRIM + 0.06)]
prev = rings[0]; ufaces = []
for (r, z) in under[:-1]:
    ring = [bm.verts.new((r * math.sin(a), -r * math.cos(a), z)) for a in angs]
    for i in range(n): ufaces.append(bm.faces.new((prev[(i + 1) % n], prev[i], ring[i], ring[(i + 1) % n])))
    prev = ring
cv = bm.verts.new((0, 0, under[-1][1]))
for i in range(n): ufaces.append(bm.faces.new((prev[(i + 1) % n], prev[i], cv)))
bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
me = bpy.data.meshes.new("hull"); bm.to_mesh(me)
seam_idx = {f.index for f in seamfaces}; und_idx = {f.index for f in ufaces}; bm.free()
for m_ in ("Hull", "Seam", "HullDark"): me.materials.append(MATS[m_])
for p in me.polygons:
    p.material_index = 1 if p.index in seam_idx else (2 if p.index in und_idx else 0); p.use_smooth = True
hull = bpy.data.objects.new("hull", me); SC.collection.objects.link(hull)
hull["bone"] = "Body"; hull["bw"] = 0.0; hull["seg"] = 1; PARTS.append(hull)

# crown ring groove: a thin dark band riding the crown
def band(name, z0, z1, off, material, seg=64):
    r0 = R_at(z0) + off; r1_ = R_at(z1) + off
    b2 = bmesh.new(); A = []; B = []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        A.append(b2.verts.new((r0 * math.sin(a), -r0 * math.cos(a), z0))); B.append(b2.verts.new((r1_ * math.sin(a), -r1_ * math.cos(a), z1)))
    for i in range(seg):
        b2.faces.new((A[i], A[(i + 1) % seg], B[(i + 1) % seg], B[i]))
    for f in b2.faces:
        c = f.calc_center_median();
        if f.normal.dot(Vector((c.x, c.y, 0))) < 0: f.normal_flip()
    return part(name, b2, material, "Body", 0.0)
band("crownband", CROWN_Z - 0.006, CROWN_Z + 0.004, 0.0012, "Seam", 48)
band("rimband", ZRIM + 0.012, ZRIM + 0.024, 0.0015, "Seam", 64)

# ---------------------------------------------------------------- skirt: ribbed ring of hanging plates + a dark band behind
NPL = 20
for i in range(NPL):
    a = 2 * math.pi * (i + 0.5) / NPL
    rad = Vector((math.sin(a), -math.cos(a), 0)); tan = Vector((math.cos(a), math.sin(a), 0))
    M = Matrix.Identity(4)
    for r_ in range(3): M[r_][0], M[r_][1], M[r_][2] = tan[r_], Vector((0, 0, 1))[r_], rad[r_]
    M.translation = Vector((0, 0, 0))
    hw = 0.064; top = ZRIM + 0.03; bot = ZRIM - 0.085 + 0.012 * math.sin(i * 1.7)
    pts = [(-hw, top), (hw, top), (hw - 0.012, bot), (-hw + 0.012, bot)]
    o = part(f"skirt_{i}", bm_prism(M, pts, pts, 0.478, 0.496, 0.004), "HullDark", "Body", 0.0)
    c = rad * 0.497 + Vector((0, 0, bot + 0.03))
bm = bm_cyl(Matrix.Identity(4), 0.472, ZRIM - 0.075, ZRIM + 0.0, 24)
part("skirtcore", bm, "Seam", "Body", 0.0)

# ---------------------------------------------------------------- crown: three armoured stubs with red tips
ANT = []
for k, sx in enumerate((-0.087, 0.0, 0.087)):
    zb = ZTOP - 0.012 - (0.012 if sx else 0) - (0.02 if sx else 0)
    h = 0.06 if sx == 0 else 0.05
    pts = [(-0.017, 0), (0.017, 0), (0.014, h), (-0.014, h)]
    M = F_AT(F_FRONT, (sx, 0, zb))
    part(f"ant_{k}", bm_prism(M, pts, pts, -0.016, 0.016, 0.004), "Armor", "Body", 0.003, 1)
    o = part(f"anttip_{k}", bm_sphere((sx, 0, zb + h + 0.006), 0.0085, 8, 5), "SentinelGlow", "Body", 0.0)
    set_uv(o, lambda co, sx=sx, zb=zb, h=h: (0.25 + 0.2 * (co.x - sx) / 0.0085, 0.5 + 0.2 * (co.y) / 0.0085))

# ---------------------------------------------------------------- the eyes
EYEBONES = {}
def lens_bm(r, us, vs, sc, u0):
    """lens sphere in its local frame (pole along +Z = out of the hull), UVs projected from the front: centre = (u0, 0.5)."""
    b2 = bm_sphere((0, 0, 0), r, us, vs, sc); uvl = b2.loops.layers.uv.new("UVMap")
    for f in b2.faces:
        for l in f.loops:
            co = l.vert.co; l[uvl].uv = (u0 + 0.235 * co.x / r, 0.5 + 0.47 * co.y / r)
    return b2
def cone_ring(Mf, ro, ri, w0, w1, seg):
    """socket: outer wall from the hull (w0) up to a flat lip at w1 between ro and ri (no inner wall, no floor)."""
    b2 = bmesh.new()
    A = [b2.verts.new(Mf @ Vector((p[0], p[1], w0))) for p in ngon(seg, ro)]
    B = [b2.verts.new(Mf @ Vector((p[0], p[1], w1))) for p in ngon(seg, ro * 0.97)]
    C = [b2.verts.new(Mf @ Vector((p[0], p[1], w1 - (w1 - w0) * 0.25))) for p in ngon(seg, ri)]
    ax = Mf.to_3x3() @ Vector((0, 0, 1)); c0 = Mf.translation
    for i in range(seg):
        j = (i + 1) % seg
        for f in (b2.faces.new((A[i], A[j], B[j], B[i])), b2.faces.new((B[i], B[j], C[j], C[i]))):
            m = f.calc_center_median() - c0
            if f.normal.dot(m - ax * m.dot(ax) * 0.0 + ax * 0.02) < 0: f.normal_flip()
    return b2
def annulus(c, ro, ri, seg):
    b2 = bmesh.new(); O = []; I = []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        O.append(b2.verts.new(c + Vector((ro * math.cos(a), ro * math.sin(a), 0)))); I.append(b2.verts.new(c + Vector((ri * math.cos(a), ri * math.sin(a), 0))))
    for i in range(seg):
        f = b2.faces.new((O[i], O[(i + 1) % seg], I[(i + 1) % seg], I[i]))
        if f.normal.z < 0: f.normal_flip()
    return b2
def sideband(c, r, z0, z1, seg):
    b2 = bmesh.new(); A = []; B = []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        A.append(b2.verts.new(c + Vector((r * math.cos(a), r * math.sin(a), z0)))); B.append(b2.verts.new(c + Vector((r * math.cos(a), r * math.sin(a), z1))))
    for i in range(seg):
        f = b2.faces.new((A[i], A[(i + 1) % seg], B[(i + 1) % seg], B[i]))
        if f.normal.dot(f.calc_center_median() - c - Vector((0, 0, f.calc_center_median().z - c.z))) < 0: f.normal_flip()
    return b2
def disc(Mf, r, w, seg):
    b2 = bmesh.new(); vs = [b2.verts.new(Mf @ Vector((p[0], p[1], w))) for p in ngon(seg, r)]
    f = b2.faces.new(vs)
    if f.normal.dot(Mf.to_3x3() @ Vector((0, 0, 1))) < 0: f.normal_flip()
    return b2     # bone name -> (head, tail)
def eye(name, theta, z, r, dead=False, bone=None):
    """small eye: dark socket disc + chrome-ish socket ring on the hull, lens sphere (on its own bone)."""
    p, nrm = surf(theta, z)
    up = Vector((0, 0, 1)); xa = up.cross(nrm).normalized() if abs(nrm.z) < 0.99 else Vector((1, 0, 0)); ya = nrm.cross(xa)
    Mf = Matrix.Identity(4)
    for i in range(3): Mf[i][0], Mf[i][1], Mf[i][2] = xa[i], ya[i], nrm[i]
    Mf.translation = p
    # socket ring: annulus prism, outer 1.4r, inner 1.05r, standing 0.35r proud
    seg = 10 if r > 0.024 else 8
    part(name + "_ring", cone_ring(Mf, r * 1.45, r * 1.12, -0.006, r * 0.4, seg), "Socket", "Body", 0.0)
    part(name + "_cup", disc(Mf, r * 1.08, 0.0015, seg), "Seam", "Body", 0.0)
    bn = bone or ("Eye" + name[3:])
    c = p + nrm * (r * 0.25)
    us, vs = (10, 5) if r > 0.026 else (8, 4)
    bmL = lens_bm(r, us, vs, (1, 1, 1), 0.25)
    bmesh.ops.transform(bmL, matrix=Mf.to_3x3().to_4x4(), verts=bmL.verts); bmesh.ops.translate(bmL, vec=c, verts=bmL.verts)
    o = part(name, bmL, "DeadGlass" if dead else "SentinelEye", bn, 0.0)
    EYEBONES[bn] = (c.copy(), c + nrm * 0.04)
    return p, nrm, Mf

# master eye: heavy bezel with 8 bolts, a deep dark socket, iris lens on bone MainEye
ME_Z = pz(DOMEC_PX - 4); ME_R = 27 * S_
p, nrm = surf(0.0, ME_Z)
Mme = Matrix.Identity(4); xa = Vector((1, 0, 0)); ya = nrm.cross(xa)
for i in range(3): Mme[i][0], Mme[i][1], Mme[i][2] = xa[i], ya[i], nrm[i]
Mme.translation = p
part("me_bezel", bm_ring(Mme, ngon(28, ME_R + 7 * S_ + 0.008), ngon(28, ME_R + 0.002), -0.01, 0.028, ), "Bezel", "Body", 0.004, 1)
part("me_well", bm_ring(Mme, ngon(28, ME_R + 0.004), ngon(28, ME_R - 0.004), -0.05, 0.016), "Socket", "Body", 0.0)
part("me_back", bm_cyl(Mme, ME_R + 0.003, -0.055, -0.045, 28), "Socket", "Body", 0.0)
for k in range(8):
    a = k * math.pi / 4 + 0.4
    q = Mme @ Vector((math.cos(a) * (ME_R + 3.5 * S_ + 0.004), math.sin(a) * (ME_R + 3.5 * S_ + 0.004), 0.029))
    part(f"me_bolt_{k}", bm_sphere(q, 0.0065, 5, 3), "Seam", "Body", 0.0)
ME_C = p + nrm * (-0.035)
bmL = lens_bm(ME_R * 0.97, 20, 12, (1, 1, 0.62), 0.75)
bmesh.ops.transform(bmL, matrix=Mme.to_3x3().to_4x4(), verts=bmL.verts); bmesh.ops.translate(bmL, vec=ME_C, verts=bmL.verts)
o = part("me_lens", bmL, "SentinelEye", "MainEye", 0.0); OB_LENS = o
EYEBONES["MainEye"] = (ME_C.copy(), ME_C + nrm * 0.12)

# satellite eyes: the proto's ring layout, mapped from the front view onto the bell
RINGS = [[44, 8], [68, 12], [94, 15], [122, 13]]
ei = 0; EYES = []
MEx, MEy = 260, DOMEC_PX - 4
for ri, (rg, cnt) in enumerate(RINGS):
    for k in range(cnt):
        ei += 1
        a3 = (k / cnt) * math.pi * 2 + ri * 0.45 + (Rnd(ei) - 0.5) * 0.4
        ex = math.cos(a3) * rg; eyy = MEy - 6 + math.sin(a3) * rg * 0.92
        ndx = ex / RX; ndy = (eyy - (DOMEC_PX - 22)) / ((RYU + 104) / 2)
        if ndx * ndx + ndy * ndy > 0.88 or eyy > SKIRT_PX - 30 or eyy < DOMEC_PX - RYU + 16: continue
        er = (2.6 + Rnd(ei * 3) * 4.6 + 1.6) * S_
        z = pz(eyy); R = R_at(z); x = ex * S_
        if abs(x) > R * 0.97: continue
        th = math.asin(x / R) * 1.12                    # spread a little further round the bell
        EYES.append((th, z, er, a3))
EYES = sorted(EYES, key=lambda e: -e[2])[:int(E("NEYE", 26))]
# a few on the flanks and back: it watches all round
for k, (th, z, er) in enumerate([(1.75, 1.32, 0.022), (-1.8, 1.2, 0.02), (2.5, 1.45, 0.024), (-2.45, 1.05, 0.021),
                                 (3.05, 1.28, 0.026), (-2.2, 1.5, 0.019)]):
    EYES.append((th, z, er, None))
# drop eyes that collide with the master bezel or each other (keep the bigger)
keep = []
mp, _ = surf(0.0, ME_Z)
for e in sorted(EYES, key=lambda e: -e[2]):
    p_, _ = surf(e[0], e[1])
    if (p_ - mp).length < ME_R + 7 * S_ + 0.012 + e[2] * 1.42: continue
    if any((p_ - surf(f[0], f[1])[0]).length < (e[2] + f[2]) * 1.42 + 0.006 for f in keep): continue
    keep.append(e)
# the dead one: upper left (droid's right, -X) of the master eye, under a bent guard
dead_i = min(range(len(keep)), key=lambda i: (keep[i][0] + 0.55) ** 2 + (keep[i][1] - 1.33) ** 2 * 4 if keep[i][3] is not None else 9)
EYE_LIST = []
for i, (th, z, er, a3) in enumerate(keep):
    nm = f"eye{i:02d}"
    p_, n_, Mf = eye(nm, th, z, er, dead=(i == dead_i))
    EYE_LIST.append((nm, th, z, er, i == dead_i))
    if i == dead_i:            # crack: two thin pale slivers across the dead lens, and the bent guard plate
        DEAD = (th, z, er)
        for k, (ang, ln) in enumerate(((0.5, 1.5), (-0.9, 1.1))):
            q = Mf @ Vector((0, 0, er * 1.2))
            M2 = Mf.copy(); M2.translation = q
            M2 = M2 @ Matrix.Rotation(ang, 4, "Z")
            pts = rect(-er * ln * 0.5, er * ln * 0.5, -0.0011, 0.0011)
            part(f"crack_{k}", bm_prism(M2, pts, pts, -0.001, 0.0015), "Stencil", "Body", 0.0)
        M3 = Mf @ Matrix.Translation((-er * 1.9, er * 0.4, 0.0)) @ Matrix.Rotation(0.5, 4, "Z") @ Matrix.Rotation(-0.35, 4, "Y")
        gp = [(-0.006, -0.03), (0.022, -0.026), (0.018, 0.03), (-0.01, 0.024)]
        part("guard", bm_prism(M3, gp, gp, -0.004, 0.012, 0.002), "Armor", "Body", 0.002, 1)
print("EYES", len(EYE_LIST), "dead", dead_i)

# petal rivets on the four front seams + the left-petal dent plate
for s, a0 in enumerate((-67.5, -22.5, 22.5, 67.5)):
    for k, z in enumerate((0.88, 1.05, 1.24, 1.46)):
        p_, n_ = surf(math.radians(a0) + (0.035 if a0 > 0 else -0.035), z, 0.002)
        part(f"rivet_{s}_{k}", bm_sphere(p_, 0.0058, 5, 3), "Bezel", "Body", 0.0)
# dent: a dark crumpled patch low on the left petal (viewer's left = droid's right, -X)
p_, n_ = surf(math.radians(-62), 1.16, 0.0)
xa = Vector((0, 0, 1)).cross(n_).normalized(); ya = n_.cross(xa)
Md = Matrix.Identity(4)
for i in range(3): Md[i][0], Md[i][1], Md[i][2] = xa[i], ya[i], n_[i]
Md.translation = p_
dp = [(-0.05, -0.02), (0.05, 0.03), (0.045, 0.06), (-0.03, 0.02)]
part("dent", bm_prism(Md, dp, dp, -0.006, 0.0018), "Seam", "Body", 0.0)
part("dentlip", bm_prism(Md @ Matrix.Translation((0, 0.0, 0)), [(-0.05, -0.02), (0.05, 0.03), (0.05, 0.036), (-0.05, -0.014)], [(-0.05, -0.02), (0.05, 0.03), (0.05, 0.036), (-0.05, -0.014)], -0.004, 0.004), "Bezel", "Body", 0.0)

# stencil "SN-100", low on the bell to the droid's left (+X, viewer's right), wrapped onto the hull
cu = bpy.data.curves.new("sten", "FONT"); cu.body = "SN-100"; cu.size = 0.052; cu.align_x = "CENTER"
cu.resolution_u = 2; cu.fill_mode = "FRONT"
to = bpy.data.objects.new("sten", cu); SC.collection.objects.link(to)
dg = bpy.context.evaluated_depsgraph_get(); tme = bpy.data.meshes.new_from_object(to.evaluated_get(dg))
bpy.data.objects.remove(to); bm = bmesh.new(); bm.from_mesh(tme)
for v in bm.verts:
    u, w = v.co.x, v.co.y
    z = 0.83 + w; th0 = 0.62
    R = R_at(z) + 0.0016; th = th0 + u / R
    v.co = Vector((R * math.sin(th), -R * math.cos(th), z))
for f in bm.faces:
    c = f.calc_center_median()
    if f.normal.dot(Vector((c.x, c.y, 0))) < 0: f.normal_flip()
part("stencil", bm, "Stencil", "Body", 0.0)

# ---------------------------------------------------------------- legs: 8 segmented arms on 4 bones + a pad bone each
LEGS = []      # per leg: dict(name, theta, front, bones=[(head, tail)], pad=(head, tail))
def cbez(t, a, b_, c, d):
    u = 1 - t; return a * u ** 3 + b_ * 3 * u * u * t + c * 3 * u * t * t + d * t ** 3
for k in range(8):
    th = math.radians(22.5 + 45 * k) if k < 4 else -math.radians(22.5 + 45 * (k - 4))
    front = abs(th) < math.radians(30)
    rad = Vector((math.sin(th), -math.cos(th), 0))
    if front:   # the curled pair: shorter, rolls under onto a knuckle
        C = [(0.22, ZRIM - 0.03), (0.46, 0.46), (0.6, 0.16), (0.45, 0.075)]
        NSEG = 7; r0, r1 = 0.056, 0.034
    else:
        C = [(0.24, ZRIM - 0.03), (0.58, 0.5), (0.93, 0.42), (0.86, 0.056)]
        NSEG = 8; r0, r1 = 0.064, 0.03
    Cw = [rad * c[0] + Vector((0, 0, c[1])) for c in C]
    pts = [cbez(i / 300, *Cw) for i in range(301)]
    acc = [0.0]
    for i in range(300): acc.append(acc[-1] + (pts[i + 1] - pts[i]).length)
    Ltot = acc[-1]
    def at(s):
        s = min(max(s, 0), Ltot); j = max(0, min(299, next((i for i in range(300) if acc[i + 1] >= s), 299)))
        f = (s - acc[j]) / max(acc[j + 1] - acc[j], 1e-9); return pts[j].lerp(pts[j + 1], f)
    nm = f"Leg{k}"
    bnd = [Ltot * i / NSEG for i in range(NSEG + 1)]
    owner = [min(3, i * 4 // NSEG) for i in range(NSEG)]      # segment -> bone
    bstart = [bnd[owner.index(b_)] for b_ in range(4)] + [Ltot]
    bones = [(at(bstart[b_]), at(bstart[b_ + 1])) for b_ in range(4)]
    side = rad.cross(Vector((0, 0, 1))).normalized()
    gap = 0.012
    for i in range(NSEG):
        s0, s1 = bnd[i] + gap / 2, bnd[i + 1] - gap / 2
        a_, b2 = at(s0), at(s1); d = (b2 - a_).normalized()
        up = d.cross(side).normalized()
        M = Matrix.Identity(4)
        for r_ in range(3): M[r_][0], M[r_][1], M[r_][2] = side[r_], up[r_], d[r_]
        M.translation = a_
        ra = r0 + (r1 - r0) * (s0 / Ltot); rb = r0 + (r1 - r0) * (s1 / Ltot)
        oct0 = ngon(8, ra * 1.04, math.pi / 8, sx=1.0, sy=0.86); oct1 = ngon(8, rb * 0.93, math.pi / 8, sx=1.0, sy=0.86)
        part(f"{nm}_seg{i}", bm_prism(M, oct0, oct1, 0.0, (b2 - a_).length, 0.006), "Armor", f"{nm}_{owner[i]}", 0.0)
        # a pale wear stripe along the top of the armour (the proto's lit crown)
        if i % 2 == 0 and not front:
            st = [(-ra * 0.22, ra * 0.84), (ra * 0.22, ra * 0.84), (rb * 0.2, rb * 0.76), (-rb * 0.2, rb * 0.76)]
    # hose core, continuous and blended across the bone joints
    hb = bmesh.new(); hring = []; HS = NSEG + 1
    for j in range(HS + 1):
        s = Ltot * j / HS; c = at(s); d = (at(s + 0.01) - at(s - 0.01)).normalized(); up = d.cross(side).normalized()
        rr_ = (r0 + (r1 - r0) * s / Ltot) * 0.62
        hring.append(([hb.verts.new(c + (side * math.cos(2 * math.pi * q / 6) + up * math.sin(2 * math.pi * q / 6)) * rr_) for q in range(6)], s))
    for j in range(HS):
        for q in range(6):
            hb.faces.new((hring[j][0][q], hring[j][0][(q + 1) % 6], hring[j + 1][0][(q + 1) % 6], hring[j + 1][0][q]))
    hb.faces.new([v for v in reversed(hring[0][0])]); hb.faces.new(hring[-1][0])
    bmesh.ops.recalc_face_normals(hb, faces=hb.faces[:])
    ho = part(f"{nm}_hose", hb, "Joint", f"{nm}_0", 0.0)
    ho["hose"] = [bstart[1], bstart[2], bstart[3], Ltot]
    # root ball in the under-bell
    tip = at(Ltot); dlast = (at(Ltot) - at(Ltot - 0.05)).normalized()
    if front:      # knuckle: a rolled-under ball with a coil seam band, resting on the deck
        kc = Vector((tip.x, tip.y, 0.042))
        part(f"{nm}_knuckle", bm_sphere(kc, 0.042, 12, 8), "Armor", f"{nm}_3", 0.0)
        Mk = Matrix.Identity(4)
        for r_ in range(3): Mk[r_][0], Mk[r_][1], Mk[r_][2] = side[r_], Vector((0, 0, 1))[r_], (-side.cross(Vector((0, 0, 1))))[r_]
        Mk.translation = kc
        part(f"{nm}_coil", bm_ring(Mk @ Matrix.Rotation(math.pi / 2, 4, "Y") if False else F_AT(Matrix(((side.x, 0, rad.x, 0), (side.y, 0, rad.y, 0), (side.z, 1, rad.z, 0), (0, 0, 0, 1))), kc), ngon(14, 0.0435), ngon(14, 0.03), -0.006, 0.006), "Seam", f"{nm}_3", 0.0)
        gl = part(f"{nm}_kglow", bm_cyl(F_AT(Matrix(((side.x, 0, rad.x, 0), (side.y, 0, rad.y, 0), (side.z, 1, rad.z, 0), (0, 0, 0, 1))), kc + rad * 0.0), 0.012, 0.038, 0.046, 8), "SentinelGlow", f"{nm}_3", 0.0)
        set_uv(gl, lambda co: (0.45, 0.5))
        pad_h = kc; foot_z = 0.0
    else:          # suction pad: dark puck, red ring on top, red slot round the rim, ankle ball
        pc = Vector((tip.x, tip.y, 0.0))
        part(f"{nm}_pad", bm_cyl(F_AT(F_TOP, pc), 0.066, 0.0, 0.03, 14), "HullDark", f"{nm}_3", 0.0)
        gl = part(f"{nm}_padglow", annulus(pc + Vector((0, 0, 0.0305)), 0.058, 0.034, 14), "SentinelGlow", f"{nm}_3", 0.0)
        set_uv(gl, lambda co: (0.45, 0.5))
        gl = part(f"{nm}_padslot", sideband(pc, 0.0665, 0.012, 0.02, 14), "SentinelGlow", f"{nm}_3", 0.0)
        set_uv(gl, lambda co: (0.45, 0.5))
        part(f"{nm}_ankle", bm_sphere(tip, r1 * 1.3, 8, 5), "Joint", f"{nm}_3", 0.0)
        pad_h = tip; foot_z = 0.0
    LEGS.append(dict(name=nm, k=k, theta=th, front=front, bones=bones, pad=(pad_h.copy(), pad_h + rad * 0.06), L=Ltot))

def _uvdbg(tag, o):
    if not os.environ.get("UVDBG"): return
    me_ = o.data; uv_ = me_.uv_layers[0].data if me_.uv_layers else None
    vs_ = [v for v in me_.vertices]; ymin = min(v.co.y for v in vs_ if abs(v.co.x) < 0.01 and abs(v.co.z - 1.15) < 0.04) if o.name != "x" else 0
    for p_ in me_.polygons:
        for li in p_.loop_indices:
            v = me_.vertices[me_.loops[li].vertex_index].co
            if abs(v.y - ymin) < 1e-5 and abs(v.x) < 0.01: print("UVDBG", tag, [l.name for l in me_.uv_layers], tuple(round(c, 3) for c in uv_[li].uv)); return
_uvdbg("pre", OB_LENS) if "OB_LENS" in dir() else None
# ================================================================= finish: bevel, weighted normals, skin
for o in PARTS:
    bw, seg = float(o["bw"]), int(o["seg"])
    if bw > 0:
        md = o.modifiers.new("bev", "BEVEL"); md.width = bw; md.segments = seg
        md.limit_method = "ANGLE"; md.angle_limit = math.radians(40); md.use_clamp_overlap = True
    apply_mods(o)
    if o.data.materials[0].name not in GLOWM and o.name != "hull" and not o.name.startswith("eye"):
        bm = bmesh.new(); bm.from_mesh(o.data)
        for e in bm.edges:
            e.smooth = not (len(e.link_faces) == 2 and e.calc_face_angle(0) > math.radians(50))
        bm.to_mesh(o.data); bm.free()
        wn = o.modifiers.new("wn", "WEIGHTED_NORMAL"); wn.mode = "FACE_AREA"; wn.weight = 50; wn.keep_sharp = True
        apply_mods(o)
    o.data.transform(o.matrix_world); o.matrix_world = Matrix.Identity(4)
    if o.get("hose"):      # blend across bone joints over +-3 cm
        hs = list(o["hose"]); leg = o["bone"][:-2]
        bnames = [f"{leg}_{i}" for i in range(4)]
        gs = [o.vertex_groups.new(name=b_) for b_ in bnames]
        # arc-length of each vertex: nearest ring order is implicit; recompute via projection on bone chords
        L_ = next(L for L in LEGS if L["name"] == leg)
        for v in o.data.vertices:
            # find nearest bone chord
            best = None
            for bi, (h, t) in enumerate(L_["bones"]):
                d = t - h; u = max(0.0, min(1.0, (v.co - h).dot(d) / d.length_squared))
                dist = (h + d * u - v.co).length
                if best is None or dist < best[0]: best = (dist, bi, u, d.length)
            _, bi, u, ln = best
            w = {bi: 1.0}; bl = 0.03 / ln
            if u < bl and bi > 0: f = 0.5 * (1 - u / bl); w = {bi: 1 - f, bi - 1: f}
            elif u > 1 - bl and bi < 3: f = 0.5 * (1 - (1 - u) / bl); w = {bi: 1 - f, bi + 1: f}
            for bi2, ww in w.items(): gs[bi2].add([v.index], ww, "REPLACE")
    else:
        o.vertex_groups.new(name=o["bone"]).add(list(range(len(o.data.vertices))), 1.0, "REPLACE")

_uvdbg("prejoin", OB_LENS)
if os.environ.get("TRIS"):
    import re as _re
    from collections import Counter as _C
    _c = _C()
    for o in PARTS:
        o.data.calc_loop_triangles(); _c[_re.sub(r"(_?[0-9]+)", "", o.name)] += len(o.data.loop_triangles)
    for k_, v in _c.most_common(40): print("TRI", v, k_)

bpy.ops.object.select_all(action="DESELECT")
main = hull
with bpy.context.temp_override(active_object=main, selected_editable_objects=PARTS, selected_objects=PARTS):
    bpy.ops.object.join()
main.name = "Sentinel"; main.data.name = "Sentinel"
_uvdbg("post", main)
uniq = {}; me = main.data; remap = []
for i, m in enumerate(me.materials):
    if m.name not in uniq: uniq[m.name] = len(uniq)
    remap.append(uniq[m.name])
mi = np.zeros(len(me.polygons), np.int32); me.polygons.foreach_get("material_index", mi)
mi = np.array(remap)[mi]
names = list(uniq.keys()); me.materials.clear()
for n_ in names: me.materials.append(bpy.data.materials[n_])
me.polygons.foreach_set("material_index", mi)
while len(me.uv_layers) > 1: me.uv_layers.remove(me.uv_layers[-1])
if me.uv_layers: me.uv_layers[0].name = "UVMap"

# ---------------------------------------------------------------- armature
arm_data = bpy.data.armatures.new("Armature")
arm = bpy.data.objects.new("Armature", arm_data); SC.collection.objects.link(arm)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode="EDIT")
eb = arm_data.edit_bones
def nb(name, h, t, par=None, roll_up=None):
    e = eb.new(name); e.head = h; e.tail = t
    if par: e.parent = eb[par]; e.use_connect = False
    if roll_up is not None: e.align_roll(roll_up)
    return e
nb("Root", (0, 0, 0), (0, 0.0, 0.25), None, Vector((0, -1, 0)))
nb("Body", (0, 0, ZRIM), (0, 0, ZRIM + 0.4), "Root", Vector((0, -1, 0)))
for bn, (h, t) in EYEBONES.items():
    nb(bn, h, t, "Body", Vector((0, 0, 1)))
for L in LEGS:
    par = "Body"
    for i, (h, t) in enumerate(L["bones"]):
        side = Vector((math.sin(L["theta"]), -math.cos(L["theta"]), 0)).cross(Vector((0, 0, 1)))
        nb(f"{L['name']}_{i}", h, t, par, side); par = f"{L['name']}_{i}"
bpy.ops.object.mode_set(mode="OBJECT")
for p_ in arm.pose.bones: p_.rotation_mode = "QUATERNION"
for b_ in arm_data.bones:
    if main.vertex_groups.get(b_.name) is None: main.vertex_groups.new(name=b_.name)
main.parent = arm
md = main.modifiers.new("Armature", "ARMATURE"); md.object = arm
import json
arm["legs"] = json.dumps([dict(name=L["name"], k=L["k"], theta=L["theta"], front=L["front"], L=L["L"], eff=list(L["pad"][0])) for L in LEGS])
arm["eyes"] = json.dumps(EYE_LIST)
for m_ in bpy.data.materials:
    if m_.users == 0: bpy.data.materials.remove(m_)
me.calc_loop_triangles()
co = np.array([v.co for v in me.vertices])
print("STATS tris", len(me.loop_triangles), "verts", len(me.vertices), "bones", len(arm_data.bones),
      "bounds", co.min(0).round(3), co.max(0).round(3), "mats", [m_.name for m_ in me.materials])
bpy.ops.wm.save_as_mainfile(filepath=OUT)
