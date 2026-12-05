# Grok "grounded stalker" — clean soft-edged hard-surface build on the C7 mixamorig skeleton.
# Usage: bl.sh -b --python gbuild.py -- out.blend
# Same method as the C7 simple droid: closed primitives per bone (rigid skin), bevel + weighted normals,
# deferred boolean cuts. Glow is authored geometry with a tiny gradient texture (no emissive atlas).
# The cable mane is the one exception to rigid skinning: cables blend Head -> Spine2 along their length.
import os
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)) if "__file__" in dir() else
                       os.environ["GB_DIR"], "lib.py")).read())
E = lambda k, d: float(os.environ.get(k, d))

# ---------------------------------------------------------------- materials (linear)
mat("Body", (0.030, 0.036, 0.058), 0.45, 0.5)      # war-metal, blue-violet slate
mat("BodyLight", (0.07, 0.082, 0.12), 0.5, 0.52)   # lamp-catching edge plates
mat("Dark", (0.016, 0.018, 0.026), 0.7, 0.45)        # joints, spine, sockets
mat("Cable", (0.005, 0.005, 0.007), 0.05, 0.68)      # mane
mat("Chrome", (0.45, 0.45, 0.5), 0.95, 0.5)          # tendon rods, claws, ferrules
mat("Bolt", (0.32, 0.32, 0.34), 0.9, 0.35)
mat("Claw", (0.11, 0.11, 0.13), 0.85, 0.45)
mat("Visor", (0.01, 0.009, 0.016), 0.3, 0.34)          # talons: dark honed steel
mat("Torn", (0.008, 0.008, 0.01), 0.0, 0.65)         # gouges, chip interiors
mat("Amber", (0.62, 0.40, 0.09), 0.3, 0.55)          # GX-07 stencil + tally marks
mat("Scorch", (0.10, 0.045, 0.02), 0.2, 0.75)        # reentry streaks
mat("Tile", (0.13, 0.07, 0.045), 0.1, 0.8)           # heat-tile patch
mat("Weld", (0.17, 0.17, 0.18), 0.8, 0.5)

# glow: a 128x64 gradient — left half a soft band (u along, v across), right half a radial dot
W_, H_ = 128, 64
img = np.zeros((H_, W_, 4), np.float32); img[..., 3] = 1
yy, xx = np.mgrid[0:H_, 0:W_].astype(np.float32)
hot = np.array([0.78, 0.6, 1.0]); vio = np.array([0.45, 0.18, 1.0]); deep = np.array([0.08, 0.02, 0.24])
def lerp(a, b, t): return a + (b - a) * np.clip(t, 0, 1)[..., None]
u = xx / 63.0; v = yy / 63.0
along = 0.55 + 0.45 * np.abs(np.cos((u - 0.5) * math.pi * 1.0)) ** 0.6
across = np.exp(-((v - 0.5) / 0.3) ** 2)
bnd = np.clip(along * across, 0, 1)
band = np.where((bnd > 0.65)[..., None], lerp(vio, hot, (bnd - 0.65) / 0.35), lerp(deep, vio, bnd / 0.65))
r = np.sqrt((xx - 95.5) ** 2 + (yy - 31.5) ** 2) / 32.0
dot = np.where((r < 0.35)[..., None], lerp(hot, vio, r / 0.35), lerp(vio, deep, (r - 0.35) / 0.65))
img[:, :64, :3] = band[:, :64]; img[:, 64:, :3] = dot[:, 64:]
gimg = bpy.data.images.new("GrokGlow", W_, H_, alpha=False)
srgb = np.where(img[..., :3] <= 0.0031308, img[..., :3] * 12.92, 1.055 * np.power(img[..., :3], 1 / 2.4) - 0.055)
im4 = img.copy(); im4[..., :3] = srgb
gimg.pixels[:] = im4.ravel(); gimg.pack()
gm = mat("GrokGlow", (0.03, 0.012, 0.06), 0.0, 0.3)
nt = gm.node_tree; bs = nt.nodes["Principled BSDF"]
tx = nt.nodes.new("ShaderNodeTexImage"); tx.image = gimg; tx.interpolation = "Linear"
nt.links.new(tx.outputs[0], bs.inputs["Emission Color"]); bs.inputs["Emission Strength"].default_value = E("GLOW", 5.0)

GLOW = []
def glow_strip(name, A, B, C, D, bone, n=6, uv=(0.0, 0.5)):
    """quad A(bottom-start) B(bottom-end) C(top-end) D(top-start), subdivided n along A->B, band UVs"""
    bm = bmesh.new(); uvl = bm.loops.layers.uv.new("UVMap")
    A, B, C, D = map(Vector, (A, B, C, D)); bot = []; top = []
    for i in range(n + 1):
        t = i / n
        bot.append(bm.verts.new(A.lerp(B, t))); top.append(bm.verts.new(D.lerp(C, t)))
    for i in range(n):
        f = bm.faces.new((bot[i], bot[i + 1], top[i + 1], top[i]))
        for l in f.loops:
            j = (bot + top).index(l.vert); col = j % (n + 1); is_top = j > n
            l[uvl].uv = (uv[0] + uv[1] * col / n, 0.9 if is_top else 0.1)
    o = part(name, bm, "GrokGlow", bone, 0.0); GLOW.append(o); return o
def face_front(o):
    for p_ in o.data.polygons:
        if p_.normal.y > 0: p_.flip()
    o.data.update()
def glow_ball(name, c, r, bone):
    bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=1, radius=r)
    uvl = bm.loops.layers.uv.new("UVMap")
    for vv in bm.verts: vv.co += Vector(c)
    for f in bm.faces:
        for l in f.loops: l[uvl].uv = (0.75, 0.5)
    o = part(name, bm, "GrokGlow", bone, 0.0); GLOW.append(o); return o

def frame_cols(xv, yv, zv, t):
    M = Matrix.Identity(4)
    for i in range(3): M[i][0], M[i][1], M[i][2] = xv[i], yv[i], zv[i]
    M.translation = Vector(t); return M
def seg_frame(p0, p1):
    p0, p1 = Vector(p0), Vector(p1); z = (p1 - p0).normalized(); x = z.orthogonal().normalized(); y = z.cross(x)
    return frame_cols(x, y, z, p0), (p1 - p0).length
def rod(name, p0, p1, r, m, bone, seg=6):
    M, L = seg_frame(p0, p1); return part(name, bm_cyl(M, r, 0, L, seg), m, bone, 0.0)
def cone(name, p0, p1, r, m, bone, seg=5):
    M, L = seg_frame(p0, p1); return part(name, bm_prism(M, ngon(seg, r), ngon(seg, r * 0.12), 0, L), m, bone, 0.0)
def rotz(o, deg, pivot):
    o.data.transform(Matrix.Translation(pivot) @ Matrix.Rotation(math.radians(deg), 4, "Z") @ Matrix.Translation(-Vector(pivot)))

# ================================================================= HEAD (machined mask)
def _sm(t): t = min(max(t, 0.0), 1.0); return t * t * (3 - 2 * t)
def face_dy(x, z):
    """forward push of the face surface: a centre keel plus a projecting muzzle low on the face."""
    keel = 0.016 * (1 - min(abs(x) / 0.115, 1.0)) - 0.034 * _sm((z - 1.6) / 0.15)
    muz = 0.0 * _sm((1.635 - z) / 0.085) * (1 - min(abs(x) / 0.072, 1.0)) ** 0.8
    brow = 0.008 * _sm((z - 1.66) / 0.03) * (1 - min(abs(x) / 0.115, 1.0))
    return -(keel + muz + brow)
FULL = (((0, 0, 0), (1, 0, 0)), ((0.05, 0, 0), (1, 0, 0)), ((-0.05, 0, 0), (1, 0, 0)), ((0, 0, 1.6), (0, 0, 1)), ((0, 0, 1.69), (0, 0, 1)))
LITE = (((0, 0, 0), (1, 0, 0)), ((0, 0, 1.6), (0, 0, 1)))
def FACE(bm, planes=LITE):
    for co, no in planes:
        bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=co, plane_no=no)
    for v in bm.verts:
        w = _sm((-0.03 - v.co.y) / 0.06)
        v.co.y += w * face_dy(v.co.x, v.co.z)
    return bm
part("cranium", bm_roundbox((-0.092, -0.07, 1.56), (0.092, 0.115, 1.742), 0.045, 3), "Body", "Head", 0.0)
mask_p = [(-0.09, 1.712), (0.09, 1.712), (0.114, 1.672), (0.104, 1.618), (0.074, 1.572), (0.046, 1.53),
          (-0.046, 1.53), (-0.074, 1.572), (-0.104, 1.618), (-0.114, 1.672)]
mask = part("mask", FACE(bm_prism(F_FRONT, mask_p, [(x * 0.86, z) for x, z in mask_p], -0.128, -0.03, 0.014), FULL), "Body", "Head", 0.004, 1)
for sx in (1, -1):                                      # cheek blades: angled planes that carve the face
    ck = [(0.06 * sx, 1.6), (0.112 * sx, 1.64), (0.104 * sx, 1.596), (0.07 * sx, 1.55)]
    part(f"cheek_{sx}", FACE(bm_prism(F_FRONT, ck, ck, -0.132, -0.07, 0.004)), "Dark", "Head", 0.003, 1)
part("jaw", FACE(bm_prism(F_FRONT, rect(-0.04, 0.04, 1.518, 1.556), rect(-0.03, 0.03, 1.518, 1.550), -0.124, -0.03, 0.006)), "Dark", "Head", 0.003, 1)
nose = [(-0.011, 1.6), (0.011, 1.6), (0.014, 1.66), (0.0, 1.676), (-0.014, 1.66)]
EYE = [(0.026, 1.634), (0.09, 1.668), (0.087, 1.678), (0.024, 1.645)]   # inner corner low: the predator scowl
cut(mask, FACE(bm_prism(F_FRONT, EYE, EYE, -0.26, -0.124)), "Dark")
cut(mask, FACE(bm_prism(F_FRONT, [(-x, z) for x, z in EYE], [(-x, z) for x, z in EYE], -0.26, -0.124)), "Dark")
for sx in (1, -1):
    e = [(x * sx, z) for x, z in EYE]; ins = 0.0032
    ey = lambda x, z: -0.1255 + face_dy(x, z)
    glow_strip(f"eye_{sx}", (e[0][0], ey(e[0][0], e[0][1]), e[0][1] + ins), (e[1][0], ey(e[1][0], e[1][1]), e[1][1] + ins),
               (e[2][0], ey(e[2][0], e[2][1]), e[2][1] - ins), (e[3][0], ey(e[3][0], e[3][1]), e[3][1] - ins), "Head", 4, (0.0, 0.5) if sx > 0 else (0.5, -0.5))
brow = [(0.008, 1.664), (0.104, 1.7), (0.104, 1.722), (0.008, 1.69)]
_bv = [(-0.158, 1.694), (-0.118, 1.728), (-0.06, 1.74), (-0.06, 1.69), (-0.12, 1.676)]   # side profile (y, z)
_bm = bm_prism(F_SIDE, _bv, _bv, -0.122, 0.122, 0.006)
bmesh.ops.bisect_plane(_bm, geom=_bm.verts[:] + _bm.edges[:] + _bm.faces[:], plane_co=(0, 0, 0), plane_no=(1, 0, 0))
for v in _bm.verts:
    t = 1 - min(abs(v.co.x) / 0.122, 1.0)
    v.co.z -= 0.016 * t                                   # V: low in the middle, the scowl
    v.co.y += 0.03 * (1 - t) ** 1.5                       # wings sweep back and bury into the skull at the temples
bmesh.ops.recalc_face_normals(_bm, faces=_bm.faces[:])
part("brow_visor", _bm, "Visor", "Head", 0.004, 1)
# grille: vertical slots under the nose + one cross bar
# the mouth: an armoured muzzle that juts out of the lower face, grille slots across its front
MZ_F = [(-0.054, 1.600), (0.054, 1.600), (0.062, 1.566), (0.03, 1.534), (-0.03, 1.534), (-0.062, 1.566)]     # front: jaw guard
MZ_B = [(-0.074, 1.636), (0.074, 1.636), (0.09, 1.572), (0.04, 1.52), (-0.04, 1.52), (-0.09, 1.572)]        # back: flares into the cheeks
_mb = bm_prism(F_FRONT, MZ_F, MZ_B, -0.158, -0.1, 0.006)
for v in _mb.verts:                                     # prow: top edge thrust forward, chin tucked back
    if v.co.y < -0.13: v.co.y -= 0.36 * (v.co.z - 1.566)
muzzle = part("muzzle", _mb, "Body", "Head", 0.004, 1)
for k in range(5):                                      # vertical slots: clenched teeth, not a grin
    x = -0.032 + 0.016 * k; zt = 1.592 - 0.006 * abs(k - 2)
    cut(muzzle, bm_prism(F_FRONT, rect(x - 0.0034, x + 0.0034, 1.542, zt), rect(x - 0.0034, x + 0.0034, 1.542, zt), -0.26, -0.138), "Dark")

# ================================================================= MANE (armoured cables, swept tubes)
def catmull(pts, n):
    P = [pts[0] + (pts[0] - pts[1])] + list(pts) + [pts[-1] + (pts[-1] - pts[-2])]
    out = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        for k in range(n):
            t = k / n
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(pts[-1]); return out
def tube_bm(pts, r0, r1, sides=6, n=4, rib=0.0):
    c = catmull([Vector(p) for p in pts], n); bm = bmesh.new(); rings = []
    t0 = (c[1] - c[0]).normalized(); ref = t0.orthogonal().normalized()
    for i, p in enumerate(c):
        t = (c[min(i + 1, len(c) - 1)] - c[max(i - 1, 0)]).normalized()
        ref = (ref - t * ref.dot(t)).normalized(); b2 = t.cross(ref)
        f = i / (len(c) - 1); r = (r0 + (r1 - r0) * f) * ((1 - rib) if (rib and i % 3 == 2 and 0 < i < len(c) - 2) else 1)
        rings.append([bm.verts.new(p + (ref * math.cos(2 * math.pi * k / sides) + b2 * math.sin(2 * math.pi * k / sides)) * r) for k in range(sides)])
    for i in range(len(rings) - 1):
        for k in range(sides):
            bm.faces.new((rings[i][k], rings[i][(k + 1) % sides], rings[i + 1][(k + 1) % sides], rings[i + 1][k]))
    bm.faces.new(rings[0][::-1]); bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:]); return bm
def cable(name, pts, r, bone="Head", blend=True, res=3, r1=None, sides=5, rib=0.0):
    o = part(name, tube_bm(pts, r, r1 if r1 else r * 0.8, sides, res, rib), "Cable", bone, 0.0); o["blend"] = 1 if blend else 0; return o
def ferrule(name, p_end, p_prev, r, lit=False, bone="Spine2"):
    d = (Vector(p_end) - Vector(p_prev)).normalized()
    M, L = seg_frame(Vector(p_end) - d * 0.014, Vector(p_end) + d * 0.024)
    part(name, bm_cyl(M, r * 1.3, 0, L, 6), "Chrome", bone, 0.0)
    if lit: glow_ball((name[:-2] + "_lit_L") if name.endswith("_L") else name + "_lit", Vector(p_end) + d * 0.026, r * 0.9, bone)
rng = np.random.default_rng(7)
MANE = []
V3 = Vector
# roots in three rows across the scalp (cranium top z ~1.742): front row rides highest, back row lies closest
ROWS = [  # (y, x list, lift, fall y, tag)
    (-0.012, (-0.05, 0.0, 0.05), 0.012, 0.285, "f"),
    (0.03, (-0.074, -0.026, 0.026, 0.074), 0.012, 0.268, "m"),
    (0.07, (-0.07, -0.024, 0.024, 0.07), 0.012, 0.25, "b"),
]
# centre dreads: up off the scalp, back over the skull, GATHER at the nape, then fan unevenly over the back
FAN = {"f0": (-0.19, 1.22), "f1": (0.025, 1.12), "f2": (0.2, 1.25), "m1": (-0.11, 1.29), "m2": (0.13, 1.17),
       "b1": (-0.045, 1.33), "b2": (0.075, 1.27)}
for ry, xs, lift, fy, tag in ROWS:
    for k, x in enumerate(xs):
        sgn = 1 if x > 0 else (-1 if x < 0 else 0)
        side = abs(x) > 0.06
        jit = rng.uniform(-0.008, 0.008)
        r0 = V3((x, ry, 1.728)); top = V3((x * 1.12, ry + 0.055, 1.745 + lift))
        if side:                                   # outer roots: sweep wide and fall behind the pauldrons
            over = V3((x * 1.5 + sgn * 0.03, 0.14, 1.735 + lift * 0.5))
            pts = [r0, top, over, V3((sgn * 0.17, 0.2, 1.57)), V3((sgn * 0.2, 0.235, 1.42)), V3((sgn * (0.215 + jit), 0.24, 1.27 + jit))]
        else:
            xe, ze = FAN[f"{tag}{k}"]
            over = V3((x * 1.2, 0.135 + 0.012 * (tag == "f"), 1.72 + lift * 0.5))
            nape = V3((x * 0.7 + 0.15 * xe, 0.19 + 0.012 * (tag == "f"), 1.53))
            mid = V3((x * 0.3 + 0.6 * xe, fy - 0.01, 1.4))
            pts = [r0, top, over, nape, mid, V3((xe + jit, fy - 0.02 + 0.02 * abs(xe), ze + jit))]
        MANE.append((f"dread_{tag}{k}", pts))
# one forelock per side: from the front corner of the scalp, over the temple and down onto the pec
MANE.append(("dread_fl_L", [V3((0.07, -0.01, 1.715)), V3((0.108, -0.025, 1.722)), V3((0.145, -0.06, 1.68)), V3((0.168, -0.12, 1.55)), V3((0.16, -0.224, 1.43)), V3((0.155, -0.236, 1.32))]))
part("scalp", bm_roundbox((-0.088, -0.066, 1.7), (0.088, 0.108, 1.756), 0.028, 2), "Cable", "Head", 0.0)
for nm, p in MANE:
    rr = 0.0175 * rng.uniform(0.86, 1.12)
    cable(nm, p, rr, r1=rr * 0.64, rib=0.22)
    d = (p[-1] - p[-2]).normalized()               # dark steel tip cap; the forelocks end lit
    cone("tip_" + nm, p[-1] - d * 0.012, p[-1] + d * 0.03, 0.0125, "Claw", "Spine2", 5)
    if nm.startswith("dread_fl"): glow_ball("dread_fl_lit_L", p[-1] + d * 0.034, 0.0075, "Spine2")

# ================================================================= NECK, TRAPS
part("neck_core", bm_cyl(F_AT(F_TOP, (0, 0.0, 0)), 0.042, 1.42, 1.56, 10), "Dark", "Neck", 0.003)
for sx in (1, -1):
    rod(f"neck_tendon_{sx}", (0.032 * sx, -0.035, 1.43), (0.026 * sx, -0.05, 1.55), 0.011, "Dark", "Neck", 6)
trap = [(0.04, 1.43), (0.205, 1.43), (0.205, 1.462), (0.075, 1.515), (0.04, 1.51)]
part("trap_L", bm_prism(F_FRONT, trap, trap, -0.09, 0.13, 0.012), "Body", "Spine2", 0.005, 1)

# ================================================================= CHEST (Spine2)
chest_p = [(-0.19, 1.16), (0.19, 1.16), (0.212, 1.22), (0.212, 1.4), (0.17, 1.448), (-0.17, 1.448), (-0.212, 1.4), (-0.212, 1.22)]
chest = part("chest", bm_prism(F_FRONT, chest_p, chest_p, -0.17, 0.19, 0.03), "Body", "Spine2", 0.007)
pec = [(0.032, 1.188), (0.196, 1.188), (0.212, 1.238), (0.206, 1.398), (0.162, 1.436), (0.032, 1.422)]
pecL = part("pec_L", bm_prism(F_FRONT, pec, [(x * 0.97 + 0.002, z) for x, z in pec], -0.208, -0.14, 0.012), "Body", "Spine2", 0.005, 1)
rotz(pecL, 7, (0.032, -0.2, 0))
# spine slit: dark housing, light frame, glowing core split by two rungs
part("slit_house", bm_prism(F_FRONT, rect(-0.03, 0.03, 1.198, 1.418), rect(-0.03, 0.03, 1.198, 1.418), -0.19, -0.16), "Dark", "Spine2", 0.0)
part("slit_frame", bm_ring(F_FRONT, rect(-0.036, 0.036, 1.19, 1.426), rect(-0.023, 0.023, 1.206, 1.41), -0.214, -0.186), "BodyLight", "Spine2", 0.0)
glow_strip("slit_glow", (0.0, -0.195, 1.212), (0.0, -0.195, 1.404), (0.0, -0.195, 1.404), (0.0, -0.195, 1.212), "Spine2", 8)
_s = GLOW[-1].data                                       # widen the zero-width strip sideways (x = +-0.016)
for vv in _s.vertices:
    vv.co.x = 0.0
for i, vv in enumerate(_s.vertices):
    vv.co.x = -0.0165 if i % 2 == 0 else 0.0165
_s.update()
for _g in GLOW: face_front(_g)
for z in (1.282, 1.338):
    part(f"slit_rung_{z}", bm_prism(F_FRONT, rect(-0.025, 0.025, z - 0.006, z + 0.006), rect(-0.025, 0.025, z - 0.006, z + 0.006), -0.203, -0.19), "Dark", "Spine2", 0.0)
for x in (0.07, 0.15):                                  # clavicle rivets
    part(f"clav_bolt_{x}_L", bm_cyl(F_AT(F_FRONT, (0, 0, 0)) @ Matrix.Translation((x, 1.408, 0)), 0.0065, -0.22, -0.2, 6), "Bolt", "Spine2", 0.0, 1)
# back: spine plate + vertebra ridge (mostly under the mane)
for sx in (1, -1):
    bp = [(0.022 * sx, 1.2), (0.16 * sx, 1.2), (0.17 * sx, 1.4), (0.022 * sx, 1.4)]
    part(f"backplate_{sx}", bm_prism(F_FRONT, bp, bp, 0.18, 0.21, 0.012), "Body", "Spine2", 0.004, 1)
for k in range(4):
    z = 1.2 + k * 0.055
    part(f"dorsal_{k}", bm_prism(F_FRONT, rect(-0.015, 0.015, z, z + 0.034), rect(-0.012, 0.012, z, z + 0.034), 0.18, 0.232, 0.006), "Dark", "Spine2", 0.0, 1)

# ================================================================= ABDOMEN: ribs over a bared spine
for bone, z0, z1 in (("Spine", 0.955, 1.05), ("Spine1", 1.05, 1.165)):
    part(f"spinecore_{bone}", bm_cyl(F_AT(F_TOP, (0, 0.03, 0)), 0.042, z0, z1, 10), "Dark", bone, 0.003)
    part(f"belly_channel_{bone}", bm_prism(F_FRONT, rect(-0.034, 0.034, z0 + 0.004, z1 - 0.004), rect(-0.034, 0.034, z0 + 0.004, z1 - 0.004), -0.07, 0.0), "Dark", bone, 0.003, 1)
    for x in (-0.017, 0.017):
        rod(f"belly_rod_{bone}_{x}", (x, -0.075, z0 + 0.006), (x, -0.075, z1 - 0.006), 0.0045, "Chrome", bone, 6)
for k in range(4):                                       # vertebrae discs (alternating bones by height)
    z = 0.975 + k * 0.05; bone = "Spine" if z < 1.05 else "Spine1"
    part(f"vert_{k}", bm_cyl(F_AT(F_TOP, (0, 0.05, 0)), 0.05, z, z + 0.018, 8), "Body", bone, 0.003, 1)
RIB = [(0.04, -0.078), (0.135, -0.07), (0.168, -0.02), (0.168, 0.04), (0.135, 0.085), (0.04, 0.09),
       (0.04, 0.062), (0.122, 0.058), (0.14, 0.03), (0.14, -0.01), (0.122, -0.044), (0.04, -0.05)]
for k, (z, sc_, bone) in enumerate(((1.128, 1.0, "Spine1"), (1.083, 0.94, "Spine1"), (1.022, 0.86, "Spine"))):
    rb = [(x * sc_, y) for x, y in RIB]
    part(f"rib_{k}_L", bm_prism(F_TOP, rb, rb, z, z + 0.026), "Body", bone, 0.005, 1)

# ================================================================= PELVIS (Hips)
gird = [(-0.2, 0.862), (0.2, 0.862), (0.216, 0.93), (0.19, 0.966), (-0.19, 0.966), (-0.216, 0.93)]
part("girdle", bm_prism(F_FRONT, gird, gird, -0.11, 0.11, 0.018), "Body", "Hips", 0.005, 1)
cod = [(-0.062, 0.885), (0.062, 0.885), (0.056, 0.8), (0.0, 0.736), (-0.056, 0.8)]
part("codpiece", bm_prism(F_FRONT, cod, cod, -0.138, -0.09, 0.01), "Body", "Hips", 0.004, 1)
for x in (-0.026, 0.026):
    part(f"cod_bolt_{x}", bm_cyl(F_AT(F_FRONT, (0, 0, 0)) @ Matrix.Translation((x, 0.86, 0)), 0.0065, -0.146, -0.134, 6), "Bolt", "Hips", 0.0, 1)
for sx in (1, -1):
    part(f"hipjoint_{sx}", bm_sphere((0.125 * sx, -0.03, 0.845), 0.066, 10, 6), "Dark", "Hips", 0.0)
    part(f"hipball_front_{sx}", bm_sphere((0.1 * sx, -0.105, 0.905), 0.034, 8, 5), "Dark", "Hips", 0.0)

# ================================================================= LEFT LEG (hindquarters: the predator's engine)
thigh = [(0.05, 0.5), (0.188, 0.5), (0.232, 0.71), (0.214, 0.832), (0.08, 0.812), (0.046, 0.66)]
part("thigh_L", bm_prism(F_FRONT, thigh, thigh, -0.092, 0.078, 0.024), "Body", "LeftUpLeg", 0.007, 1)
quad = [(0.092, 0.55), (0.2, 0.55), (0.222, 0.71), (0.206, 0.77), (0.11, 0.75)]
part("quad_L", bm_prism(F_FRONT, quad, [(x * 0.97 + 0.004, z) for x, z in quad], -0.112, -0.086, 0.007), "BodyLight", "LeftUpLeg", 0.003, 1)
flare = [(0.0, 0.0), (0.2, 0.012), (0.17, 0.05), (0.03, 0.036)]       # outer plate, pointed down at the knee
Mfl = frame_cols(Vector((0, 0, -1)), Vector((0, -1, 0)), Vector((1, 0, 0)), Vector((0.226, 0.03, 0.79)))
part("thigh_flare_L", bm_prism(Mfl, [(a, b - 0.025) for a, b in flare], [(a, b - 0.025) for a, b in flare], 0.0, 0.016, 0.004), "Body", "LeftUpLeg", 0.003, 1)
rod("thigh_rod_L", (0.078, -0.098, 0.77), (0.084, -0.098, 0.53), 0.0058, "Chrome", "LeftUpLeg")
tas = [(0.11, 0.875), (0.242, 0.875), (0.256, 0.785), (0.214, 0.722), (0.12, 0.762)]
part("tasset_L", bm_prism(F_FRONT, tas, tas, -0.13, -0.11, 0.004), "Body", "LeftUpLeg", 0.003, 1)
part("knee_L", bm_cyl(F_AT(F_SIDE, (0, 0, 0)) @ Matrix.Translation((-0.05, 0.46, 0)), 0.05, 0.055, 0.19, 12, rot=math.pi / 12), "Dark", "LeftLeg", 0.004)
kg = [(-0.07, 0.4), (-0.15, 0.45), (-0.175, 0.555), (-0.128, 0.515), (-0.06, 0.53)]   # side profile: spike thrown forward-up
part("kneeguard_L", bm_prism(F_SIDE, kg, kg, 0.07, 0.175, 0.01), "Body", "LeftLeg", 0.004, 1)
spk = [(0.165, 0.43), (0.246, 0.39), (0.19, 0.47)]
part("knee_spike_L", bm_prism(F_FRONT, spk, spk, -0.118, -0.072), "BodyLight", "LeftLeg", 0.002, 1)
part("shin_L", bm_prism(F_TOP, rect(0.072, 0.172, -0.092, 0.036), rect(0.088, 0.156, -0.078, 0.02), 0.17, 0.42, 0.016), "Body", "LeftLeg", 0.006, 1)
blade = [(-0.098, 0.405), (-0.128, 0.33), (-0.112, 0.2), (-0.088, 0.17), (-0.082, 0.39)]
part("shin_blade_L", bm_prism(F_SIDE, blade, blade, 0.094, 0.15, 0.006), "BodyLight", "LeftLeg", 0.003, 1)
part("calf_sleeve_L", bm_cyl(F_AT(F_TOP, (0.122, 0.052, 0)), 0.017, 0.19, 0.29, 8), "Dark", "LeftLeg", 0.002, 1)
part("calf_rod_L", bm_cyl(F_AT(F_TOP, (0.122, 0.052, 0)), 0.009, 0.28, 0.405, 8), "Chrome", "LeftLeg", 0.0)
part("ankle_L", bm_sphere((0.12, -0.06, 0.14), 0.045, 10, 6), "Dark", "LeftFoot", 0.0)
spur = [(-0.02, 0.16), (0.05, 0.12), (0.135, 0.04), (0.04, 0.085), (-0.02, 0.11)]
part("heel_spur_L", bm_prism(F_SIDE, spur, spur, 0.1, 0.14, 0.004), "Body", "LeftFoot", 0.003, 1)
deck = [(0.055, 0.0), (-0.17, 0.0), (-0.17, 0.062), (-0.085, 0.104), (0.0, 0.118), (0.055, 0.08)]
part("foot_L", bm_prism(F_SIDE, deck, deck, 0.042, 0.198, 0.016), "Body", "LeftFoot", 0.005, 1)
part("sole_L", bm_prism(F_SIDE, rect(-0.172, 0.058, 0.0, 0.014), rect(-0.172, 0.058, 0.0, 0.014), 0.038, 0.202, 0.003), "Dark", "LeftFoot", 0.002, 1)
toe = [(-0.165, 0.0), (-0.262, 0.0), (-0.288, 0.016), (-0.262, 0.052), (-0.165, 0.058)]
for k, xc in enumerate((0.07, 0.12, 0.17)):
    ln = 1.0 if k == 1 else 0.92
    tp = [(y * ln if y < -0.17 else y, z) for y, z in toe]
    part(f"toe_{k}_L", bm_prism(F_SIDE, tp, tp, xc - 0.021, xc + 0.021, 0.006), "Body", "LeftToeBase", 0.0, 1)
    tipy = min(y for y, z in tp)
    cone(f"toeclaw_{k}_L", (xc, tipy + 0.014, 0.026), (xc, tipy - 0.034, 0.002), 0.011, "Claw", "LeftToeBase", 5)

# ================================================================= LEFT ARM (heavy: menace lives in the forearms)
LP = [(0.18, 1.44), (0.232, 1.528), (0.36, 1.566), (0.452, 1.505), (0.474, 1.405), (0.436, 1.336), (0.33, 1.346), (0.24, 1.382)]
_c = (sum(x for x, z in LP) / len(LP), sum(z for x, z in LP) / len(LP))
LPb = [(_c[0] + (x - _c[0]) * 0.8 - 0.01, _c[1] + (z - _c[1]) * 0.8 + 0.02) for x, z in LP]
pd_ = part("pauldron_L", bm_prism(F_FRONT, LP, LPb, -0.158, 0.146, 0.034), "Body", "LeftShoulder", 0.008)
_ch = [(-0.25, 1.62), (-0.05, 1.62), (-0.25, 1.45)]
_cb = bm_prism(F_SIDE, _ch, _ch, 0.15, 0.5); bmesh.ops.recalc_face_normals(_cb, faces=_cb.faces[:])
cut(pd_, _cb, "Body")
lip = [(0.318, 1.356), (0.44, 1.344), (0.478, 1.272), (0.436, 1.24), (0.35, 1.282)]
part("pauldron_lip_L", bm_prism(F_FRONT, lip, lip, -0.136, 0.124, 0.014), "Body", "LeftShoulder", 0.005, 1)
ridge = [(0.232, 1.528), (0.36, 1.566), (0.452, 1.505), (0.442, 1.49), (0.358, 1.545), (0.24, 1.508)]
part("pauldron_ridge_L", bm_prism(F_FRONT, ridge, ridge, -0.161, 0.149, 0.0), "Dark", "LeftShoulder", 0.003, 1)
for bx, bz in ((0.27, 1.47), (0.41, 1.47)):
    part(f"paul_bolt_{bx}_L", bm_cyl(F_AT(F_FRONT, (0, 0, 0)) @ Matrix.Translation((bx, bz, 0)), 0.008, -0.168, -0.152, 6), "Bolt", "LeftShoulder", 0.0, 1)
# loop 10: side silhouette. Rake the front-bottom corner away and add a swept-back dorsal fin on the crest
fin = [(-0.14, 1.55), (-0.02, 1.585), (0.1, 1.615), (0.2, 1.665), (0.16, 1.585), (0.09, 1.545), (-0.11, 1.53)]
part("pauldron_fin_L", bm_prism(F_SIDE, fin, fin, 0.335, 0.385, 0.006), "Dark", "LeftShoulder", 0.003, 1)
MA = bone_frame("LeftArm")
part("shoulderball_L", bm_sphere(J["LeftArm"][0], 0.055, 10, 6), "Dark", "LeftArm", 0.0)
part("upperarm_L", bm_prism(MA, rect(-0.05, 0.052, -0.054, 0.054), rect(-0.042, 0.044, -0.046, 0.046), 0.04, 0.2, 0.014), "Body", "LeftArm", 0.006, 1)
ux, uy, uz = MA.col[0].xyz, MA.col[1].xyz, MA.col[2].xyz
uplate = rect(0.05, 0.18, -0.046, 0.046)
part("upperarm_plate_L", bm_prism(frame_cols(uz, uy, ux, MA.translation), uplate, [(a * 0.98, b * 0.9) for a, b in uplate], 0.05, 0.066, 0.006), "BodyLight", "LeftArm", 0.003, 1)
part("biceps_sleeve_L", bm_cyl(MA @ Matrix.Translation((0.0, 0.064, 0)), 0.013, 0.05, 0.13, 8), "Dark", "LeftArm", 0.002, 1)
part("biceps_rod_L", bm_cyl(MA @ Matrix.Translation((0.0, 0.064, 0)), 0.0068, 0.12, 0.215, 8), "Chrome", "LeftArm", 0.0)
MF = bone_frame("LeftForeArm")
part("elbow_L", bm_sphere(J["LeftForeArm"][0], 0.05, 10, 6), "Dark", "LeftForeArm", 0.0)
part("elbow_cop_L", bm_sphere(J["LeftForeArm"][0] + Vector((0.014, 0.034, 0.004)), 0.05, 8, 5, scale=(1.0, 0.55, 1.0)), "Body", "LeftForeArm", 0.0)
part("forearm_L", bm_prism(MF, rect(-0.046, 0.05, -0.05, 0.05), rect(-0.07, 0.078, -0.074, 0.074), 0.03, 0.19, 0.018), "Body", "LeftForeArm", 0.007)
fx, fy, fz = MF.col[0].xyz, MF.col[1].xyz, MF.col[2].xyz
Mfin = frame_cols(fz, fx, fy, MF.translation)
fin = [(0.06, 0.07), (0.185, 0.08), (0.03, 0.15), (0.05, 0.1)]       # blade swept back toward the elbow
part("forearm_fin_L", bm_prism(Mfin, fin, fin, -0.008, 0.008, 0.002), "BodyLight", "LeftForeArm", 0.003, 1)
part("forearm_plate_L", bm_prism(frame_cols(fz, fx, fy, MF.translation), rect(0.07, 0.18, -0.045, 0.045), rect(0.075, 0.175, -0.04, 0.04), 0.07, 0.082, 0.004), "Body", "LeftForeArm", 0.003, 1)
rod("forearm_rod_L", MF @ Vector((-0.03, 0.06, 0.05)), MF @ Vector((-0.04, 0.076, 0.18)), 0.0055, "Chrome", "LeftForeArm")
part("cuff_L", bm_prism(MF, rect(-0.078, 0.086, -0.08, 0.08), rect(-0.074, 0.08, -0.076, 0.076), 0.185, 0.222, 0.008), "Dark", "LeftForeArm", 0.004, 1)
MH = bone_frame("LeftHand")
part("wrist_L", bm_sphere(J["LeftHand"][0], 0.036, 8, 5), "Dark", "LeftHand", 0.0)
part("palm_L", bm_prism(MH, rect(-0.056, 0.056, -0.028, 0.03), rect(-0.062, 0.062, -0.024, 0.026), 0.012, 0.108, 0.009), "Body", "LeftHand", 0.004, 1)
part("knuckle_guard_L", bm_prism(MH, rect(-0.06, 0.06, -0.042, -0.026), rect(-0.064, 0.064, -0.038, -0.026), 0.046, 0.112, 0.005), "Body", "LeftHand", 0.003, 1)
Mt = MH @ Matrix.Translation((0.054, -0.012, 0.035)) @ Matrix.Rotation(math.radians(48), 4, "Y")
part("thumb_L", bm_prism(Mt, rect(-0.017, 0.017, -0.016, 0.016), rect(-0.013, 0.013, -0.012, 0.012), 0.0, 0.066), "Body", "LeftHand", 0.003, 1)
part("thumbtip_L", bm_prism(Mt @ Matrix.Translation((0, 0, 0.066)), rect(-0.012, 0.012, -0.011, 0.011), rect(-0.003, 0.003, -0.003, 0.003), 0.0, 0.026), "Claw", "LeftHand", 0.0)
MFi = bone_frame("LeftHandMiddle1")
for k, (yy_, ln) in enumerate(((-0.042, 0.066), (-0.014, 0.078), (0.014, 0.074), (0.042, 0.062))):
    Mk = MFi @ Matrix.Translation((yy_, 0, -0.01)) @ Matrix.Rotation(math.radians(yy_ * 140), 4, "Y")
    Mk = Mk @ Matrix.Rotation(math.radians(-12), 4, "X")
    part(f"finger_{k}_L", bm_prism(Mk, rect(-0.0145, 0.0145, -0.0138, 0.0138), rect(-0.0135, 0.0135, -0.0128, 0.0128), 0.0, ln * 0.55), "Body", "LeftHandMiddle1", 0.003, 1)
    part(f"knuckle_{k}_L", bm_sphere(Mk @ Vector((0, 0, ln * 0.55)), 0.0122, 6, 4), "Dark", "LeftHandMiddle1", 0.0)
    Md = Mk @ Matrix.Translation((0, 0, ln * 0.55)) @ Matrix.Rotation(math.radians(-30), 4, "X")
    part(f"fingertip_{k}_L", bm_prism(Md, rect(-0.013, 0.013, -0.012, 0.012), rect(-0.011, 0.011, -0.0095, 0.0095), 0.003, ln * 0.34), "Dark", "LeftHandMiddle1", 0.003, 1)
    Mc = Md @ Matrix.Translation((0, 0, ln * 0.34)) @ Matrix.Rotation(math.radians(-14), 4, "X")
    part(f"talon_{k}_L", bm_prism(Mc, rect(-0.0105, 0.0105, -0.009, 0.009), rect(-0.0015, 0.0015, -0.0015, 0.0015), 0.0, 0.028), "Claw", "LeftHandMiddle1", 0.0)

# ================================================================= mirror left -> right
for o in [o for o in PARTS if o.name.endswith("_L")]:
    me_ = o.data.copy(); bm = bmesh.new(); bm.from_mesh(me_)
    for vv in bm.verts: vv.co.x = -vv.co.x
    bmesh.ops.reverse_faces(bm, faces=bm.faces[:]); bm.to_mesh(me_); bm.free()
    r_ = bpy.data.objects.new(o.name[:-2] + "_R", me_); SC.collection.objects.link(r_)
    r_["bone"] = o["bone"].replace("Left", "Right"); r_["bw"] = o["bw"]; r_["seg"] = o["seg"]
    if "blend" in o: r_["blend"] = o["blend"]
    PARTS.append(r_)
    if o in GLOW: GLOW.append(r_)
    if o.name in CUTS:
        CUTS[r_.name] = []
        for cbm, cm in CUTS[o.name]:
            c2 = cbm.copy()
            for vv in c2.verts: vv.co.x = -vv.co.x
            bmesh.ops.reverse_faces(c2, faces=c2.faces[:]); CUTS[r_.name].append((c2, cm))
OB = {o.name: o for o in PARTS}

# ================================================================= asymmetric history
# reentry streaks across the RIGHT pauldron (it came back from orbit once)
for k, (x0, z0) in enumerate(((-0.25, 1.49), (-0.29, 1.47), (-0.33, 1.452), (-0.375, 1.44))):
    sl = [(x0, z0), (x0 - 0.008, z0 + 0.006), (x0 - 0.1 + 0.012 * k, z0 - 0.07), (x0 - 0.092 + 0.012 * k, z0 - 0.076)]
    part(f"streak_{k}", bm_prism(F_FRONT, sl, sl, -0.2, -0.163), "Scorch", "RightShoulder", 0.0)
# chipped outer corner of the LEFT pauldron
def blob(c, r, rough, sub=1):
    bm_ = bmesh.new(); bmesh.ops.create_icosphere(bm_, subdivisions=sub, radius=r)
    for vv in bm_.verts: vv.co = vv.co * (1 + rng.uniform(-rough, rough)) + c
    return bm_
cut(OB["pauldron_L"], blob(Vector((0.5, -0.17, 1.4)), 0.055, 0.2), "Torn")
cut(OB["pauldron_L"], blob(Vector((0.47, -0.17, 1.35)), 0.03, 0.2), "Torn")
# weld seam with stitch ticks across the RIGHT pec; two dents in the LEFT pec
pts, d0, d1 = slab((-0.185, 1.25), (-0.06, 1.282), 0.0055, -0.26, -0.2)
cut(OB["pec_R"], bm_prism(F_FRONT, pts, pts, d0, d1), "Torn")
for c_, rr in (((0.135, -0.222, 1.3), 0.02), ((0.162, -0.222, 1.252), 0.014)):
    cut(OB["pec_L"], bm_sphere(c_, rr, 10, 6), "Dark")
# GX-07 stencilled on the right pec, amber tally on the right forearm
def text_mesh(body, size):
    cu = bpy.data.curves.new("txt", "FONT"); cu.body = body; cu.size = size; cu.extrude = 0.0012
    cu.resolution_u = 1; cu.align_x = "LEFT"
    to = bpy.data.objects.new("txt", cu); SC.collection.objects.link(to)
    dg = bpy.context.evaluated_depsgraph_get()
    me_ = bpy.data.meshes.new_from_object(to.evaluated_get(dg)); bpy.data.objects.remove(to)
    bm = bmesh.new(); bm.from_mesh(me_); bpy.data.meshes.remove(me_)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6); return bm
bmt = text_mesh("GX-07", 0.03)
bmesh.ops.transform(bmt, matrix=Matrix.Translation((0.046, -0.214, 1.375)) @ Matrix.Rotation(math.radians(-7), 4, "Z") @ Matrix.Rotation(math.radians(90), 4, "X"), verts=bmt.verts)
part("stencil_gx07", bmt, "Amber", "Spine2", 0.0)
MFr = bone_frame("RightForeArm")
for k in range(4):
    a_ = 0.08 + k * 0.016
    part(f"tally_{k}", bm_prism(frame_cols(MFr.col[2].xyz, MFr.col[0].xyz, MFr.col[1].xyz, MFr.translation),
                                rect(a_, a_ + 0.008, -0.022, 0.022), rect(a_, a_ + 0.008, -0.022, 0.022), 0.064 + 0.03 * (a_ - 0.03) / 0.16, 0.072 + 0.03 * (a_ - 0.03) / 0.16), "Amber", "RightForeArm", 0.0)
# heat-tile patch on the LEFT middle rib
OB["heat_tile"] = part("heat_tile", bm_prism(F_FRONT, rect(0.1, 0.152, 1.08, 1.112), rect(0.1, 0.152, 1.08, 1.112), -0.084, -0.06, 0.002), "Tile", "Spine1", 0.0015, 1)
for x in (0.117, 0.135):
    cut(OB["heat_tile"], bm_prism(F_FRONT, rect(x - 0.0015, x + 0.0015, 1.076, 1.116), rect(x - 0.0015, x + 0.0015, 1.076, 1.116), -0.1, -0.08), "Dark")
cut(OB["heat_tile"], bm_prism(F_FRONT, rect(0.096, 0.156, 1.0945, 1.0975), rect(0.096, 0.156, 1.0945, 1.0975), -0.1, -0.08), "Dark")
# the trophies: three severed cables lashed to the LEFT tasset
for k in range(3):
    x = 0.17 + k * 0.022
    p = [Vector((x, -0.14, 0.82)), Vector((x + 0.004, -0.15, 0.75)), Vector((x - 0.006 + 0.006 * k, -0.146, 0.67 - 0.02 * k))]
    cable(f"trophy_{k}", p, 0.0085, "LeftUpLeg", blend=False)
part("trophy_lash", bm_prism(F_FRONT, rect(0.158, 0.236, 0.78, 0.796), rect(0.158, 0.236, 0.78, 0.796), -0.162, -0.128, 0.003), "Dark", "LeftUpLeg", 0.002, 1)

# ================================================================= finish: bevel, cuts, weighted normals, skin
total_parts = len(PARTS)
def _paul_M(sx):
    pv = Vector((0.2 * sx, 0.0, 1.43))
    return Matrix.Translation(pv) @ Matrix.Diagonal((0.82, 0.74, 0.82, 1.0)) @ Matrix.Translation(-pv)
for o in PARTS:
    if o.name.startswith(("pauldron", "paul_bolt", "streak_")):
        sx = 1 if o.name.endswith("_L") else -1
        Ms = _paul_M(sx); o.data.transform(Ms)
        for cbm, cm in CUTS.get(o.name, []): bmesh.ops.transform(cbm, matrix=Ms, verts=cbm.verts)
def smooth01(t): t = min(max(t, 0.0), 1.0); return t * t * (3 - 2 * t)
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
        is_cable = o.data.materials[0].name == "Cable"          # round cables: always smooth, never faceted
        for e in bm.edges:
            e.smooth = is_cable or not (len(e.link_faces) == 2 and e.calc_face_angle(0) > math.radians(50))
        bm.to_mesh(o.data); bm.free()
        wn = o.modifiers.new("wn", "WEIGHTED_NORMAL"); wn.mode = "FACE_AREA"; wn.weight = 50; wn.keep_sharp = True
        apply_mods(o)
    o.data.transform(o.matrix_world); o.matrix_world = Matrix.Identity(4)
    if o.get("blend"):
        gH = o.vertex_groups.new(name=P + "Head"); gN = o.vertex_groups.new(name=P + "Neck"); gS = o.vertex_groups.new(name=P + "Spine2")
        for vv in o.data.vertices:
            z = vv.co.z; wh = smooth01((z - 1.6) / 0.12); ws = smooth01((1.56 - z) / 0.14)
            wn_ = max(0.0, 1 - wh - ws)
            for g, w in ((gH, wh), (gN, wn_), (gS, ws)):
                if w > 1e-3: g.add([vv.index], w, "REPLACE")
    else:
        o.vertex_groups.new(name=P + o["bone"]).add(list(range(len(o.data.vertices))), 1.0, "REPLACE")

if os.environ.get("TRIS"):
    import re as _re
    from collections import Counter as _C
    _c = _C()
    for o in PARTS:
        o.data.calc_loop_triangles(); _c[_re.sub(r"(_[LR]|_-?1|_[0-9.]+|[0-9]+)$", "", _re.sub(r"_[LR]$", "", o.name))] += len(o.data.loop_triangles)
    for k, v in _c.most_common(45): print("TRI", v, k)
    _v = _C()
    for o in PARTS:
        me_ = o.data; seen = set()
        for l in me_.loops:
            n = me_.corner_normals[l.index].vector if hasattr(me_, "corner_normals") else l.normal
            seen.add((l.vertex_index, round(n.x, 3), round(n.y, 3), round(n.z, 3)))
        _v[_re.sub(r"(_[LR]|_-?1|_[0-9.]+|[0-9]+)$", "", _re.sub(r"_[LR]$", "", o.name))] += len(seen)
    for k, v in _v.most_common(40): print("VTX", v, k)
bpy.ops.object.select_all(action="DESELECT")
main = OB["chest"]
with bpy.context.temp_override(active_object=main, selected_editable_objects=PARTS, selected_objects=PARTS):
    bpy.ops.object.join()
main.name = "GrokDroid"; main.data.name = "GrokDroid"
for n in J:
    if main.vertex_groups.get(P + n) is None: main.vertex_groups.new(name=P + n)
uniq = {}; me = main.data; remap = []
for i, m in enumerate(me.materials):
    if m.name not in uniq: uniq[m.name] = len(uniq)
    remap.append(uniq[m.name])
mi = np.zeros(len(me.polygons), np.int32); me.polygons.foreach_get("material_index", mi)
mi = np.array(remap)[mi]
names = list(uniq.keys()); me.materials.clear()
for n in names: me.materials.append(bpy.data.materials[n])
me.polygons.foreach_set("material_index", mi)
while len(me.uv_layers) > 1: me.uv_layers.remove(me.uv_layers[-1])
if me.uv_layers: me.uv_layers[0].name = "UVMap"

# ---------------------------------------------------------------- armature (identical to the C7 rig)
arm_data = bpy.data.armatures.new("Armature")
arm = bpy.data.objects.new("Armature", arm_data); SC.collection.objects.link(arm)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode="EDIT")
eb = arm_data.edit_bones
for name, (h, t, par) in J.items():
    e = eb.new(P + name); e.head = h; e.tail = t
    if par:
        e.parent = eb[P + par]; e.use_connect = (eb[P + par].tail - h).length < 1e-4
for e in eb:
    e.align_roll(Vector((0, -1, 0)) if abs((e.tail - e.head).normalized().y) < 0.9 else Vector((0, 0, 1)))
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
