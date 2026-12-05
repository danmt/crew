# ADMIRAL (LD-01), the leader droid: soft-edged hard-surface build on the C7/Grok mixamorig skeleton.
# Usage: AB_DIR=<this dir> bl.sh -b --python abuild.py -- out.blend
# Same method as the Grok build: closed primitives per bone (rigid skin), bevel + weighted normals, deferred
# boolean cuts. Glow lives on dedicated geometry (optic slits, crest halo) with a small grey gradient texture.
import os
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)) if "__file__" in dir() else
                       os.environ["AB_DIR"], "lib.py")).read())
E = lambda k, d: float(os.environ.get(k, d))

# ---------------------------------------------------------------- materials (linear)
mat("Coat", (0.085, 0.095, 0.115), 0.55, 0.55)        # greatcoat: dark gunmetal slate
mat("CoatLight", (0.12, 0.13, 0.15), 0.55, 0.52)   # raised slab, pauldron faces, toe caps
mat("Dark", (0.025, 0.026, 0.03), 0.75, 0.42)          # chassis: joints, neck, spine
mat("Chrome", (0.42, 0.42, 0.44), 0.95, 0.28)          # rams, piston rods
mat("Brass", (0.66, 0.46, 0.18), 0.45, 0.34)            # semi-metal: the page has no env map, full metal reads black            # antique brass: boards, studs, crest, buckle
mat("BrassDull", (0.36, 0.25, 0.10), 0.35, 0.5)       # worn trouser stripes, cuff rings
mat("Bill", (0.006, 0.006, 0.008), 0.4, 0.14)          # glossy cap bill, visor glass
mat("Torn", (0.006, 0.006, 0.007), 0.0, 0.7)           # crack, notch, chip interiors
mat("Scorch", (0.06, 0.035, 0.02), 0.2, 0.8)           # hem scorch, grime weeps
mat("PlateNew", (0.058, 0.06, 0.066), 0.5, 0.5)       # bead-welded replacement plate
mat("Weld", (0.14, 0.13, 0.12), 0.8, 0.6)
mat("RibA", (0.30, 0.07, 0.05), 0.1, 0.7)              # dulled service ribbons
mat("RibB", (0.06, 0.10, 0.22), 0.1, 0.7)
mat("RibC", (0.30, 0.22, 0.06), 0.1, 0.7)
mat("Hose", (0.008, 0.008, 0.009), 0.05, 0.65)
mat("CigarLeaf", (0.11, 0.05, 0.02), 0.0, 0.72)          # cigar wrapper
mat("CigarAsh", (0.22, 0.21, 0.2), 0.0, 0.95)            # ash ring at the lit end

# glow: 128x64 grey gradient (left half a band, u along / v across; right half a radial dot). Grey so the page's
# emissiveFactor (the seat colour) sets the hue; make_ship TINT marks it slotTint.
W_, H_ = 128, 64
img = np.zeros((H_, W_, 4), np.float32); img[..., 3] = 1
yy, xx = np.mgrid[0:H_, 0:W_].astype(np.float32)
u = xx / 63.0; v = yy / 63.0
along = 0.6 + 0.4 * np.abs(np.cos((u - 0.5) * math.pi)) ** 0.6
across = np.exp(-((v - 0.5) / 0.32) ** 2)
band = np.clip(along * across, 0, 1) ** 0.8
r = np.sqrt((xx - 95.5) ** 2 + (yy - 31.5) ** 2) / 32.0
dot = np.clip(1.0 - r, 0, 1) ** 0.7
g = np.concatenate([band[:, :64], E("CRESTG", 0.22) * dot[:, 64:]], axis=1)   # crest star glows well below the eye slits
g = 0.06 + 0.94 * g
img[..., 0] = g; img[..., 1] = g * 0.98; img[..., 2] = g * 0.95
gimg = bpy.data.images.new("LeaderGlow", W_, H_, alpha=False)
srgb = np.where(img[..., :3] <= 0.0031308, img[..., :3] * 12.92, 1.055 * np.power(img[..., :3], 1 / 2.4) - 0.055)
im4 = img.copy(); im4[..., :3] = srgb
gimg.pixels[:] = im4.ravel(); gimg.pack()
gm = mat("LeaderGlow", (0.02, 0.016, 0.01), 0.0, 0.3)
nt = gm.node_tree; bs = nt.nodes["Principled BSDF"]
tx = nt.nodes.new("ShaderNodeTexImage"); tx.image = gimg; tx.interpolation = "Linear"
nt.links.new(tx.outputs[0], bs.inputs["Emission Color"]); bs.inputs["Emission Strength"].default_value = E("GLOW", 5.0)

GLOW = []
def glow_quad(name, A, B, C, D, bone, n=4, uv=(0.0, 0.5)):
    bm = bmesh.new(); uvl = bm.loops.layers.uv.new("UVMap")
    A, B, C, D = map(Vector, (A, B, C, D)); bot = []; top = []
    for i in range(n + 1):
        t = i / n
        bot.append(bm.verts.new(A.lerp(B, t))); top.append(bm.verts.new(D.lerp(C, t)))
    allv = bot + top
    for i in range(n):
        f = bm.faces.new((bot[i], bot[i + 1], top[i + 1], top[i]))
        for l in f.loops:
            j = allv.index(l.vert); col = j % (n + 1); is_top = j > n
            l[uvl].uv = (uv[0] + uv[1] * col / n, 0.9 if is_top else 0.1)
    o = part(name, bm, "LeaderGlow", bone, 0.0); face_front(o); GLOW.append(o); return o
def glow_disc(name, c, rr, bone, seg=10, normal=(0, -1, 0)):
    bm = bmesh.new(); uvl = bm.loops.layers.uv.new("UVMap")
    nrm = Vector(normal).normalized(); a1 = nrm.orthogonal().normalized(); a2 = nrm.cross(a1)
    cv = bm.verts.new(Vector(c)); ring = [bm.verts.new(Vector(c) + (a1 * math.cos(2 * math.pi * k / seg) + a2 * math.sin(2 * math.pi * k / seg)) * rr) for k in range(seg)]
    for k in range(seg):
        f = bm.faces.new((cv, ring[k], ring[(k + 1) % seg]))
        for l in f.loops:
            l[uvl].uv = (0.75 + 0.14, 0.5) if l.vert is cv else (0.75 + 0.24 * (l.vert.co - Vector(c)).dot(a1) / rr, 0.5 + 0.48 * (l.vert.co - Vector(c)).dot(a2) / rr)
        if f.normal.dot(nrm) < 0: f.normal_flip()
    o = part(name, bm, "LeaderGlow", bone, 0.0); GLOW.append(o); return o
def face_front(o):
    for p_ in o.data.polygons:
        if p_.normal.y > 0: p_.flip()
    o.data.update()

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
    M, L = seg_frame(p0, p1); return part(name, bm_prism(M, ngon(seg, r), ngon(seg, r * 0.15), 0, L), m, bone, 0.0)
def rotz(o, deg, pivot):
    o.data.transform(Matrix.Translation(pivot) @ Matrix.Rotation(math.radians(deg), 4, "Z") @ Matrix.Translation(-Vector(pivot)))
def bolt(name, x, z, y0, y1, r, bone, m="Bolt"):
    return part(name, bm_cyl(F_AT(F_FRONT, (0, 0, 0)) @ Matrix.Translation((x, z, 0)), r, y0, y1, 6), m, bone, 0.0, 1)
def stud(name, c, r, bone, m="Brass"):
    return part(name, bm_sphere(c, r, 8, 5, scale=(1, 0.55, 1)), m, bone, 0.0)
mat("Bolt", (0.20, 0.20, 0.21), 0.9, 0.4)

def catmull(pts, n):
    P = [pts[0] + (pts[0] - pts[1])] + list(pts) + [pts[-1] + (pts[-1] - pts[-2])]
    out = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        for k in range(n):
            t = k / n
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(pts[-1]); return out
def tube_bm(c, r0, r1, sides=6):
    bm = bmesh.new(); rings = []
    ref = (c[1] - c[0]).normalized().orthogonal().normalized()
    for i, p in enumerate(c):
        t = (c[min(i + 1, len(c) - 1)] - c[max(i - 1, 0)]).normalized()
        ref = (ref - t * ref.dot(t)).normalized(); b2 = t.cross(ref)
        rr = r0 + (r1 - r0) * i / (len(c) - 1)
        rings.append([bm.verts.new(p + (ref * math.cos(2 * math.pi * k / sides) + b2 * math.sin(2 * math.pi * k / sides)) * rr) for k in range(sides)])
    for i in range(len(rings) - 1):
        for k in range(sides):
            bm.faces.new((rings[i][k], rings[i][(k + 1) % sides], rings[i + 1][(k + 1) % sides], rings[i + 1][k]))
    bm.faces.new(rings[0][::-1]); bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:]); return bm
def hose(name, pts, r, bone, m="Hose", res=2, sides=5):
    o = part(name, tube_bm(catmull([Vector(p) for p in pts], res), r, r, sides), m, bone, 0.0); return o
def coil(name, p0, p1, R, wire, turns, bone, m="Chrome"):
    p0, p1 = Vector(p0), Vector(p1); ax = (p1 - p0); L = ax.length; ax.normalize()
    a1 = ax.orthogonal().normalized(); a2 = ax.cross(a1); n = int(turns * 5)
    pts = [p0 + ax * (L * i / n) + (a1 * math.cos(2 * math.pi * turns * i / n) + a2 * math.sin(2 * math.pi * turns * i / n)) * R for i in range(n + 1)]
    return part(name, tube_bm(pts, wire, wire, 4), m, bone, 0.0)
def star_pts(r, r2, cx, cy, rot=math.pi / 2):
    return [(cx + (r if k % 2 == 0 else r2) * math.cos(rot + math.pi * k / 5), cy + (r if k % 2 == 0 else r2) * math.sin(rot + math.pi * k / 5)) for k in range(10)]
def ell(n, rx, ry, cx=0.0, cy=0.0, a0=0.0, a1=2 * math.pi, closed=True):
    m = n if closed else n + 1
    return [(cx + rx * math.cos(a0 + (a1 - a0) * k / n), cy + ry * math.sin(a0 + (a1 - a0) * k / n)) for k in range(m)]

# ================================================================= HEAD (Head bone: 1.52 -> 1.70)
part("skull", bm_roundbox((-0.094, -0.085, 1.545), (0.094, 0.096, 1.70), 0.03, 2), "Coat", "Head", 0.0)
face_p = [(-0.104, 1.686), (0.104, 1.686), (0.106, 1.632), (0.084, 1.552), (-0.084, 1.552), (-0.106, 1.632)]
face = part("faceplate", bm_prism(F_FRONT, face_p, [(x * 0.9, z) for x, z in face_p], -0.128, -0.06, 0.008), "CoatLight", "Head", 0.004, 1)
# visor slot across the face, dark glass; the optics are glow slits set into it, lids cut on the glare angle
VS = [(-0.092, 1.651), (0.092, 1.651), (0.094, 1.676), (-0.094, 1.676)]
cut(face, bm_prism(F_FRONT, VS, VS, -0.25, -0.114), "Bill")
for sx in (1, -1):
    e = [(0.022, 1.657), (0.082, 1.655), (0.08, 1.662), (0.024, 1.668)]   # inner corner high: stern, level gaze
    e = [(x * sx, z) for x, z in e]
    glow_quad(f"optic_{sx}", (e[0][0], -0.1155, e[0][1]), (e[1][0], -0.1155, e[1][1]), (e[2][0], -0.1155, e[2][1]), (e[3][0], -0.1155, e[3][1]), "Head", 4, (0.0, 0.5) if sx > 0 else (0.5, -0.5))
# brow ledge over the slot (the lid) + cheek blades angled back
part("brow", bm_prism(F_FRONT, [(-0.1, 1.677), (0.1, 1.677), (0.104, 1.687), (-0.104, 1.687)], [(-0.1, 1.677), (0.1, 1.677), (0.104, 1.687), (-0.104, 1.687)], -0.134, -0.09, 0.004), "Coat", "Head", 0.003, 1)
for sx in (1, -1):
    ck = [(0.05 * sx, 1.642), (0.108 * sx, 1.642), (0.098 * sx, 1.592), (0.064 * sx, 1.566)]
    o = part(f"cheek_{sx}", bm_prism(F_FRONT, ck, ck, -0.137, -0.07, 0.004), "Coat", "Head", 0.003, 1)
    rotz(o, -sx * 10, (0.05 * sx, -0.137, 0))
# jaw: grilled block, vertical slots
jaw = part("jaw", bm_prism(F_FRONT, [(-0.056, 1.548), (0.056, 1.548), (0.06, 1.628), (-0.06, 1.628)], [(-0.05, 1.552), (0.05, 1.552), (0.054, 1.62), (-0.054, 1.62)], -0.145, -0.09, 0.006), "CoatLight", "Head", 0.003, 1)
for k in range(5):
    x = -0.03 + 0.015 * k
    cut(jaw, bm_prism(F_FRONT, rect(x - 0.0035, x + 0.0035, 1.562, 1.612), rect(x - 0.0035, x + 0.0035, 1.562, 1.612), -0.25, -0.138), "Dark")
# ear hubs (head-tilt chassis)
for sx in (1, -1):
    part(f"earhub_{sx}", bm_cyl(F_AT(F_SIDE, (0, 0, 0)) @ Matrix.Translation((0.0, 1.615, 0)), 0.034, 0.088 * sx, 0.106 * sx, 10) if sx > 0 else
         bm_cyl(F_AT(F_SIDE, (0, 0, 0)) @ Matrix.Translation((0.0, 1.615, 0)), 0.034, -0.106, -0.088, 10), "Dark", "Head", 0.002, 1)
    part(f"earbolt_{sx}", bm_cyl(F_AT(F_SIDE, (0, 0, 0)) @ Matrix.Translation((0.0, 1.615, 0)), 0.012, 0.104 * sx, 0.112 * sx, 6) if sx > 0 else
         bm_cyl(F_AT(F_SIDE, (0, 0, 0)) @ Matrix.Translation((0.0, 1.615, 0)), 0.012, -0.112, -0.104, 6), "Bolt", "Head", 0.0)
# crack: from the bill notch (droid's left) down across the visor glass to the cheek
CRACK = [(0.058, 1.705), (0.064, 1.684), (0.056, 1.662), (0.07, 1.638), (0.066, 1.612), (0.08, 1.585)]

# ---------------- the cap: armour, not a hat
CAPY = 0.005
band = part("cap_band", bm_prism(F_TOP, ell(20, 0.124, 0.131, 0, CAPY), ell(20, 0.126, 0.133, 0, CAPY), 1.688, 1.762, 0.006), "Coat", "Head", 0.003, 1)
_cr = bm_prism(F_TOP, ell(20, 0.126, 0.133, 0, CAPY), ell(20, 0.152, 0.163, 0, CAPY - 0.018), 1.76, 1.816, 0.012)
for vv in _cr.verts:                                      # the crown rises toward the front (peaked)
    f_ = max(0.0, -(vv.co.y - CAPY) / 0.19); h_ = max(0.0, (vv.co.z - 1.76) / 0.059)
    vv.co.z += 0.022 * f_ * h_
part("cap_crown", _cr, "Coat", "Head", 0.006, 2)
_tp = bm_prism(F_TOP, ell(20, 0.15, 0.161, 0, CAPY - 0.018), ell(20, 0.116, 0.124, 0, CAPY - 0.01), 1.814, 1.83, 0.0)
for vv in _tp.verts:
    f_ = max(0.0, -(vv.co.y - CAPY) / 0.19); vv.co.z += 0.022 * f_
part("cap_top", _tp, "Coat", "Head", 0.004, 1)
# brass cord across the band front + band bolts
part("cap_cord", bm_ring(F_TOP, ell(14, 0.1295, 0.1365, 0, CAPY), ell(14, 0.123, 0.13, 0, CAPY), 1.712, 1.722), "Brass", "Head")
for k in range(6):
    a_ = math.pi * (0.2 + 0.12 * k) + math.pi
    if abs(math.cos(a_)) < 0.25: continue
    c_ = Vector((0.127 * math.cos(a_), CAPY + 0.134 * math.sin(a_), 1.742))
    part(f"capbolt_{k}", bm_sphere(c_, 0.0055, 6, 4), "Brass", "Head", 0.0)
# crest: laurel wreath (two brass arcs of leaves) around a lit halo with the brass star
CR_Y = CAPY - 0.134; CR_Z = 1.74
glow_disc("crest_halo", (0, CR_Y - 0.0075, CR_Z), 0.019, "Head", 10)
part("crest_star", bm_prism(F_FRONT, star_pts(0.024, 0.0105, 0, CR_Z), star_pts(0.022, 0.0095, 0, CR_Z), CR_Y - 0.016, CR_Y - 0.004), "Brass", "Head", 0.0)
part("crest_ring", bm_ring(F_FRONT, ell(12, 0.037, 0.037, 0, CR_Z), ell(12, 0.032, 0.032, 0, CR_Z), CR_Y - 0.011, CR_Y + 0.004), "Brass", "Head")
part("crest_disc", bm_cyl(F_AT(F_FRONT, (0, 0, 0)) @ Matrix.Translation((0, CR_Z, 0)), 0.0335, CR_Y - 0.006, CR_Y + 0.004, 12), "Dark", "Head", 0.0)
for sx in (1, -1):                                         # laurel: two sprigs cradling the crest from below
    for k in range(5):
        a_ = math.radians(-100 + 19 * k) if sx > 0 else math.radians(-80 - 19 * k)
        cx = 0.05 * math.cos(a_); cz = CR_Z + 0.042 * math.sin(a_)
        lf = ell(6, 0.011, 0.0048, cx, cz)
        ang = a_ + math.pi / 2
        lf = [(cx + (x - cx) * math.cos(ang) - (z - cz) * math.sin(ang), cz + (x - cx) * math.sin(ang) + (z - cz) * math.cos(ang)) for x, z in lf]
        part(f"laurel_{sx}_{k}", bm_prism(F_FRONT, lf, lf, CR_Y - 0.01, CR_Y + 0.002), "Brass", "Head", 0.0)
# bill: glossy crescent, dropping toward the front, oak-leaf brass trim; a notch shot out of its left edge
BILL_O = ell(16, 0.142, 0.168, 0, CAPY - 0.062, math.pi * 1.02, math.pi * 1.98, closed=False)
BILL_I = ell(16, 0.124, 0.131, 0, CAPY, math.pi * 1.98, math.pi * 1.02, closed=False)
_bl = bm_prism(F_TOP, BILL_O + BILL_I, BILL_O + BILL_I, 1.686, 1.708, 0.0)
def bill_drop(vv):
    d_ = max(0.0, -(vv.co.y - CAPY) - 0.125); vv.co.z -= 0.28 * d_ + 0.6 * d_ * d_
for vv in _bl.verts: bill_drop(vv)
bill = part("bill", _bl, "Bill", "Head", 0.003, 1)
TR_O = ell(16, 0.144, 0.17, 0, CAPY - 0.062, math.pi * 1.04, math.pi * 1.96, closed=False)
TR_I = ell(16, 0.135, 0.161, 0, CAPY - 0.062, math.pi * 1.96, math.pi * 1.04, closed=False)
_tr = bm_prism(F_TOP, TR_O + TR_I, TR_O + TR_I, 1.703, 1.7095, 0.0)
for vv in _tr.verts: bill_drop(vv)
trim = part("bill_trim", _tr, "BrassDull", "Head", 0.0)
NOTCH = Vector((0.09, CAPY - 0.062 - 0.142, 1.676))

# ---------------- cigar: clenched in the mouth grille, droid's left of centre, 15 deg down, 20 deg out.
# Built in FINAL (post head-scale) metres: these parts are flagged noscale. 14 cm long, 2.2 cm thick.
CIG_P0 = Vector((0.022, -0.152, 1.596))
CIG_D = Vector((math.sin(math.radians(20)) * math.cos(math.radians(15)), -math.cos(math.radians(20)) * math.cos(math.radians(15)), -math.sin(math.radians(15)))).normalized()
CIG_L = 0.14
def cig_seg(bm_all, s0, s1, r0, r1, mi, n=12):
    """one closed cylinder segment of the cigar into bm_all, in cigar-local coords: +Z along the axis toward the tip,
    origin at mid-length (the centre of mass). mi = material slot."""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=n, radius1=r0, radius2=r1, depth=s1 - s0)
    bmesh.ops.translate(bm, vec=Vector((0, 0, (s0 + s1) / 2 - CIG_L / 2)), verts=bm.verts)
    for f in bm.faces: f.material_index = mi; f.smooth = abs(f.normal.z) < 0.5
    me_ = bpy.data.meshes.new("tmp"); bm.to_mesh(me_); bm.free(); bm_all.from_mesh(me_); bpy.data.meshes.remove(me_)
CIG_BM = bmesh.new()
cig_seg(CIG_BM, 0.0, 0.012, 0.0085, 0.011, 0)          # rounded-off mouth end (inside the grille)
cig_seg(CIG_BM, 0.012, 0.13, 0.011, 0.011, 0)          # wrapper
cig_seg(CIG_BM, 0.026, 0.04, 0.0118, 0.0118, 1)        # gold band near the mouth
cig_seg(CIG_BM, 0.128, 0.138, 0.0109, 0.0106, 2)       # ash ring
CIG_C = CIG_P0 + CIG_D * (CIG_L / 2)                    # cigar origin: mid-length on the axis
CIG_R = Vector((0, 0, 1)).rotation_difference(CIG_D)    # cigar-local +Z -> world axis toward the tip
CIG_TIP = CIG_P0 + CIG_D * 0.1395                                       # ember centre (CigarTip empty)

# ================================================================= NECK (Neck bone 1.42 -> 1.52)
part("neck_core", bm_cyl(F_AT(F_TOP, (0, 0.0, 0)), 0.046, 1.42, 1.565, 10), "Dark", "Neck", 0.003)
for k, z in enumerate((1.46, 1.5)):
    part(f"neck_ring_{k}", bm_cyl(F_AT(F_TOP, (0, 0.0, 0)), 0.054, z, z + 0.012, 10), "Dark", "Neck", 0.0)
for sx in (1, -1):                                         # twin head-tilt pistons
    part(f"neck_sleeve_{sx}", bm_cyl(F_AT(F_TOP, (0.04 * sx, -0.045, 0)), 0.0115, 1.425, 1.49, 6), "Dark", "Neck", 0.0)
    part(f"neck_rod_{sx}", bm_cyl(F_AT(F_TOP, (0.04 * sx, -0.045, 0)), 0.0065, 1.48, 1.565, 6), "Chrome", "Neck", 0.0)

# ================================================================= CHEST (Spine2 1.16 -> 1.42): the greatcoat
chest_p = [(-0.2, 1.15), (0.2, 1.15), (0.232, 1.24), (0.236, 1.40), (0.196, 1.448), (-0.196, 1.448), (-0.236, 1.40), (-0.232, 1.24)]
chest = part("chest", bm_prism(F_FRONT, chest_p, chest_p, -0.165, 0.17, 0.03), "Coat", "Spine2", 0.007)
slab_p = [(0.005, 1.142), (0.118, 1.142), (0.122, 1.43), (0.005, 1.43)]
part("slab_L", bm_prism(F_FRONT, slab_p, [(0.005, 1.145), (0.112, 1.145), (0.116, 1.426), (0.005, 1.426)], -0.222, -0.15, 0.01), "CoatLight", "Spine2", 0.004, 1)
part("seam", bm_prism(F_FRONT, rect(-0.006, 0.006, 1.142, 1.43), rect(-0.006, 0.006, 1.142, 1.43), -0.212, -0.15), "Dark", "Spine2", 0.0)
side = [(0.118, 1.17), (0.224, 1.2), (0.236, 1.396), (0.196, 1.438), (0.118, 1.43)]
sp_ = part("sidepanel_L", bm_prism(F_FRONT, side, [(x * 0.98 + 0.002, z) for x, z in side], -0.2, -0.14, 0.01), "Coat", "Spine2", 0.004, 1)
rotz(sp_, 16, (0.118, -0.2, 0))
# lapel line: a shallow dark groove on each panel, the coat's fold
pts, d0, d1 = slab((0.128, 1.43), (0.2, 1.25), 0.006, -0.25, -0.165)
cut(sp_, bm_prism(F_FRONT, pts, pts, d0, d1), "Dark")
# rivet rows down both coat seams
for k in range(1, 5):
    z = 1.21 + 0.045 * k
    part(f"rivet_{k}_L", bm_sphere((0.232, -0.11, z), 0.0055, 5, 3), "Bolt", "Spine2", 0.0)
# collar: high standing collar ring
part("collar", bm_ring(F_TOP, ell(12, 0.122, 0.11, 0, 0.0), ell(12, 0.074, 0.068, 0, 0.0), 1.42, 1.525), "Coat", "Spine2")
for sx in (1, -1):
    tab = [(0.05 * sx, 1.465), (0.095 * sx, 1.46), (0.093 * sx, 1.505), (0.05 * sx, 1.505)]
    part(f"collar_tab_{sx}", bm_prism(F_FRONT, tab, tab, -0.118, -0.098), "Brass", "Spine2", 0.0)
# intake gills on the flanks (cut into the chest sides)
for k in range(3):
    z = 1.19 + 0.028 * k
    for sx in (1, -1):
        cut(chest, bm_prism(F_SIDE, rect(-0.09, 0.03, z, z + 0.01), rect(-0.09, 0.03, z, z + 0.01), 0.21 * sx, 0.3 * sx) if sx > 0 else
            bm_prism(F_SIDE, rect(-0.09, 0.03, z, z + 0.01), rect(-0.09, 0.03, z, z + 0.01), -0.3, -0.21), "Dark")
# back: two raised plates, the spine channel between them, cables diving in
for sx in (1, -1):
    bp = [(0.028 * sx, 1.19), (0.18 * sx, 1.2), (0.2 * sx, 1.41), (0.028 * sx, 1.42)]
    part(f"backplate_{sx}", bm_prism(F_FRONT, bp, bp, 0.16, 0.19, 0.01), "CoatLight", "Spine2", 0.004, 1)
for k in range(5):
    z = 1.18 + 0.048 * k
    part(f"dorsal_{k}", bm_prism(F_FRONT, rect(-0.02, 0.02, z, z + 0.03), rect(-0.016, 0.016, z, z + 0.03), 0.16, 0.2, 0.004), "Dark", "Spine2", 0.0, 1)
for sx in (1, -1):                                          # power cables: out of the collar back, loop, into the back
    hose(f"cable_{sx}", [(0.05 * sx, 0.06, 1.47), (0.07 * sx, 0.13, 1.5), (0.1 * sx, 0.215, 1.42), (0.085 * sx, 0.212, 1.3), (0.06 * sx, 0.188, 1.24)], 0.012, "Spine2")
# greatcoat back: half-belt (martingale) with two brass buttons below the plates, a centre seam, plate rivets
part("halfbelt", bm_prism(F_FRONT, rect(-0.135, 0.135, 1.163, 1.19), rect(-0.13, 0.13, 1.166, 1.187), 0.15, 0.188, 0.004), "CoatLight", "Spine2", 0.003, 1)
for sx in (1, -1):
    stud(f"hb_button_{sx}", (0.1 * sx, 0.191, 1.1765), 0.0105, "Spine2")
    for z in (1.225, 1.385):
        stud(f"bp_rivet_{sx}_{z}", (0.17 * sx, 0.193, z), 0.0065, "Spine2")
# medals & rank: ribbons (droid's right breast, as on the prototype), brass bar + wing crest on the left
RIBM = ["RibA", "RibC", "RibB", "RibC", "RibB", "RibA", "RibC", "RibA"]
for k in range(8):
    row, col = divmod(k, 4)
    x0 = -0.103 + 0.0215 * col; z0 = 1.372 - 0.016 * row
    w_ = 0.019 if k != 6 else 0.009                          # one half torn away
    part(f"ribbon_{k}", bm_prism(F_FRONT, rect(x0, x0 + w_, z0, z0 + 0.012), rect(x0, x0 + w_, z0, z0 + 0.012), -0.231, -0.218), RIBM[k], "Spine2", 0.0)
part("namebar", bm_prism(F_FRONT, rect(0.032, 0.102, 1.365, 1.38), rect(0.032, 0.102, 1.365, 1.38), -0.232, -0.218), "Brass", "Spine2", 0.0015, 1)
wing = [(0.067, 1.318), (0.1, 1.336), (0.086, 1.326), (0.104, 1.326), (0.072, 1.31), (0.062, 1.31), (0.03, 1.326), (0.048, 1.326), (0.034, 1.336)]
part("wingcrest", bm_prism(F_FRONT, wing, wing, -0.23, -0.218), "BrassDull", "Spine2", 0.0)
# coat closure studs
for sx in (1, -1):
    stud(f"stud_c_{sx}", (0.062 * sx, -0.225, 1.172), 0.011, "Spine2")
    stud(f"stud_c2_{sx}", (0.062 * sx, -0.225, 1.25), 0.011, "Spine2")

# ================================================================= ABDOMEN (Spine1 1.05-1.16, Spine 0.96-1.05)
part("abd1", bm_prism(F_FRONT, [(-0.19, 1.05), (0.19, 1.05), (0.2, 1.17), (-0.2, 1.17)], [(-0.19, 1.05), (0.19, 1.05), (0.2, 1.17), (-0.2, 1.17)], -0.155, 0.15, 0.02), "Dark", "Spine1", 0.004, 1)
part("abd0", bm_prism(F_FRONT, [(-0.18, 0.96), (0.18, 0.96), (0.19, 1.06), (-0.19, 1.06)], [(-0.18, 0.96), (0.18, 0.96), (0.19, 1.06), (-0.19, 1.06)], -0.15, 0.145, 0.02), "Dark", "Spine", 0.004, 1)
for bone, z0, z1, wd in (("Spine1", 1.06, 1.148, 0.15), ("Spine", 0.975, 1.058, 0.145)):
    sk = part(f"skirt_{bone}", bm_prism(F_FRONT, rect(-wd, wd, z0, z1), rect(-wd + 0.006, wd - 0.006, z0, z1), -0.19, -0.14, 0.008), "Coat", bone, 0.004, 1)
    part(f"skirt_seam_{bone}", bm_prism(F_FRONT, rect(-0.005, 0.005, z0 + 0.004, z1 - 0.004), rect(-0.005, 0.005, z0 + 0.004, z1 - 0.004), -0.196, -0.17), "Dark", bone, 0.0)
    for sx in (1, -1):
        stud(f"stud_{bone}_{sx}", (0.062 * sx, -0.193, (z0 + z1) / 2), 0.011, bone)
    for sx in (1, -1):                                     # side ribs: the chassis showing at the waist
        for k in range(2):
            z = z0 + 0.012 + 0.036 * k
            part(f"rib_{bone}_{k}_{sx}", bm_prism(F_SIDE, rect(-0.12, 0.1, z, z + 0.018), rect(-0.12, 0.1, z, z + 0.018), (0.185 if sx > 0 else -0.215), (0.215 if sx > 0 else -0.185), 0.0), "Coat", bone, 0.003, 1)
    part(f"backpanel_{bone}", bm_prism(F_FRONT, rect(-0.15, 0.15, z0, z1), rect(-0.145, 0.145, z0, z1), 0.13, 0.17, 0.008), "Coat", bone, 0.004, 1)
    part(f"backseam_{bone}", bm_prism(F_FRONT, rect(-0.004, 0.004, z0 + 0.006, z1 - 0.006), rect(-0.004, 0.004, z0 + 0.006, z1 - 0.006), 0.165, 0.175), "Dark", bone, 0.0)
part("spinecore", bm_cyl(F_AT(F_TOP, (0, 0.02, 0)), 0.07, 0.95, 1.18, 10), "Dark", "Spine1", 0.003)
# scorched coat hem: streaks rising from the lower skirt edge
for k, (x0, w_) in enumerate(((-0.13, 0.03), (-0.07, 0.018), (0.09, 0.024))):
    sc_ = [(x0, 0.977), (x0 + w_, 0.977), (x0 + w_ * 0.6, 1.02 + 0.01 * k), (x0 + w_ * 0.3, 1.025 + 0.01 * k)]
    part(f"scorch_{k}", bm_prism(F_FRONT, sc_, sc_, -0.194, -0.188), "Scorch", "Spine", 0.0)

# ================================================================= PELVIS (Hips)
part("belt", bm_prism(F_FRONT, rect(-0.205, 0.205, 0.925, 0.988), rect(-0.205, 0.205, 0.925, 0.988), -0.168, 0.152, 0.01), "Dark", "Hips", 0.003, 1)
part("buckle", bm_prism(F_FRONT, rect(-0.05, 0.05, 0.928, 0.985), rect(-0.046, 0.046, 0.931, 0.982), -0.184, -0.16, 0.003), "Brass", "Hips", 0.002, 1)
part("buckle_star", bm_prism(F_FRONT, star_pts(0.019, 0.0078, 0, 0.9565), star_pts(0.019, 0.0078, 0, 0.9565), -0.1885, -0.18), "Dark", "Hips", 0.0)
pel = [(-0.19, 0.84), (0.19, 0.84), (0.2, 0.93), (-0.2, 0.93)]
part("pelvis", bm_prism(F_FRONT, pel, pel, -0.13, 0.13, 0.016), "Coat", "Hips", 0.004, 1)
cod = [(-0.07, 0.928), (0.07, 0.928), (0.062, 0.84), (0.0, 0.79), (-0.062, 0.84)]
part("codpiece", bm_prism(F_FRONT, cod, cod, -0.15, -0.1, 0.01), "CoatLight", "Hips", 0.004, 1)
for x in (-0.03, 0.03):
    bolt(f"cod_bolt_{x}", x, 0.9, -0.158, -0.146, 0.0065, "Hips")
for sx in (1, -1):
    part(f"hipjoint_{sx}", bm_sphere((0.12 * sx, -0.03, 0.84), 0.07, 10, 6), "Dark", "Hips", 0.0)
    # hip coil shock + actuator rod down the pelvis side
    coil(f"hipcoil_{sx}", (0.205 * sx, -0.06, 0.835), (0.205 * sx, -0.06, 0.925), 0.017, 0.0035, 4, "Hips")
    part(f"hiprod_{sx}", bm_cyl(F_AT(F_TOP, (0.205 * sx, -0.06, 0)), 0.006, 0.83, 0.93, 6), "Chrome", "Hips", 0.0)
    part(f"hipcap_{sx}", bm_cyl(F_AT(F_TOP, (0.205 * sx, -0.06, 0)), 0.02, 0.922, 0.934, 8), "Dark", "Hips", 0.0)

# ================================================================= LEFT LEG
thigh = [(0.03, 0.5), (0.208, 0.5), (0.228, 0.62), (0.22, 0.8), (0.05, 0.8), (0.024, 0.66)]
part("thigh_L", bm_prism(F_FRONT, thigh, thigh, -0.105, 0.088, 0.024), "Coat", "LeftUpLeg", 0.007, 1)
tp_ = [(0.055, 0.545), (0.2, 0.545), (0.212, 0.7), (0.198, 0.765), (0.065, 0.75)]
part("thighplate_L", bm_prism(F_FRONT, tp_, [(x * 0.97 + 0.004, z) for x, z in tp_], -0.123, -0.098, 0.007), "CoatLight", "LeftUpLeg", 0.003, 1)
for bx, bz in ((0.09, 0.73), (0.18, 0.73), (0.09, 0.565), (0.18, 0.565)):
    bolt(f"thighbolt_{bx}_{bz}_L", bx, bz, -0.131, -0.12, 0.006, "LeftUpLeg")
part("stripe_thigh_L", bm_prism(F_SIDE, rect(-0.012, 0.012, 0.51, 0.79), rect(-0.012, 0.012, 0.51, 0.79), 0.224, 0.234), "BrassDull", "LeftUpLeg", 0.0)
# knee: hub, cop, outboard spring
part("knee_L", bm_cyl(F_AT(F_SIDE, (0, 0, 0)) @ Matrix.Translation((-0.05, 0.46, 0)), 0.058, 0.05, 0.196, 12, rot=math.pi / 12), "Dark", "LeftLeg", 0.004)
part("kneehub_L", bm_cyl(F_AT(F_SIDE, (0, 0, 0)) @ Matrix.Translation((-0.05, 0.46, 0)), 0.026, 0.196, 0.21, 8), "Bolt", "LeftLeg", 0.0)
kc = [(-0.115, 0.4), (-0.15, 0.44), (-0.148, 0.53), (-0.11, 0.545), (-0.07, 0.52), (-0.08, 0.42)]
part("kneecop_L", bm_prism(F_SIDE, kc, kc, 0.06, 0.182, 0.012), "CoatLight", "LeftLeg", 0.004, 1)
bolt("kneecop_bolt_L", 0.121, 0.48, -0.16, -0.145, 0.008, "LeftLeg")
coil("kneecoil_L", (0.218, -0.03, 0.31), (0.218, -0.03, 0.42), 0.016, 0.0035, 4, "LeftLeg")
part("kneerod_L", bm_cyl(F_AT(F_TOP, (0.218, -0.03, 0)), 0.006, 0.3, 0.44, 6), "Chrome", "LeftLeg", 0.0)
for k_, z_ in enumerate((0.296, 0.436)):                    # rod brackets into the boot / knee
    part(f"kneerod_mount_{k_}_L", bm_prism(F_TOP, rect(0.188, 0.228, -0.042, -0.018), rect(0.188, 0.228, -0.042, -0.018), z_ - 0.008, z_ + 0.008), "Dark", "LeftLeg", 0.002, 1)
# long boot shaft: wider at the ankle, ribbed gaiter low on the front, cuff at the top, hose down the calf
part("boot_L", bm_prism(F_TOP, rect(0.036, 0.206, -0.112, 0.08), rect(0.05, 0.192, -0.098, 0.07), 0.17, 0.43, 0.016), "Coat", "LeftLeg", 0.006, 1)
part("bootcuff_L", bm_prism(F_TOP, rect(0.046, 0.196, -0.102, 0.076), rect(0.046, 0.196, -0.102, 0.076), 0.405, 0.435, 0.006), "Dark", "LeftLeg", 0.003, 1)
for k in range(5):
    z = 0.185 + 0.016 * k
    part(f"gaiter_{k}_L", bm_prism(F_TOP, rect(0.05, 0.194, -0.12, -0.104), rect(0.05, 0.194, -0.12, -0.104), z, z + 0.009), "Dark", "LeftLeg", 0.0)
part("stripe_boot_L", bm_prism(F_SIDE, rect(-0.012, 0.012, 0.19, 0.4), rect(-0.012, 0.012, 0.19, 0.4), 0.202, 0.21), "BrassDull", "LeftLeg", 0.0)
hose("calfhose_L", [(0.15, 0.07, 0.41), (0.16, 0.095, 0.33), (0.15, 0.095, 0.24), (0.14, 0.08, 0.18)], 0.009, "LeftLeg")
# foot
part("ankle_L", bm_sphere((0.12, -0.06, 0.14), 0.05, 10, 6), "Dark", "LeftFoot", 0.0)
deck = [(0.075, 0.0), (-0.17, 0.0), (-0.17, 0.085), (-0.07, 0.135), (0.075, 0.135)]
part("foot_L", bm_prism(F_SIDE, deck, deck, 0.034, 0.208, 0.016), "Coat", "LeftFoot", 0.005, 1)
part("heel_L", bm_prism(F_SIDE, rect(0.02, 0.082, 0.0, 0.06), rect(0.02, 0.082, 0.0, 0.06), 0.04, 0.202, 0.006), "Dark", "LeftFoot", 0.003, 1)
part("sole_L", bm_prism(F_SIDE, rect(-0.172, 0.08, 0.0, 0.016), rect(-0.172, 0.08, 0.0, 0.016), 0.031, 0.211, 0.003), "Dark", "LeftFoot", 0.002, 1)
toe = [(-0.165, 0.0), (-0.292, 0.0), (-0.302, 0.022), (-0.28, 0.07), (-0.165, 0.088)]
part("toecap_L", bm_prism(F_SIDE, toe, toe, 0.037, 0.206, 0.014), "Coat", "LeftToeBase", 0.005, 1)
part("toesole_L", bm_prism(F_SIDE, rect(-0.3, -0.164, 0.0, 0.016), rect(-0.3, -0.164, 0.0, 0.016), 0.034, 0.209, 0.003), "Dark", "LeftToeBase", 0.002, 1)

# ================================================================= LEFT ARM
# pauldron (clavicle bone): big trapezoid draping down over the arm, stepped shoulder board on top
LP = [(0.19, 1.488), (0.47, 1.488), (0.52, 1.37), (0.495, 1.235), (0.31, 1.222), (0.215, 1.33)]
_c = (sum(x for x, z in LP) / len(LP), sum(z for x, z in LP) / len(LP))
LPb = [(_c[0] + (x - _c[0]) * 0.88, _c[1] + (z - _c[1]) * 0.9 + 0.008) for x, z in LP]
pd_ = part("pauldron_L", bm_prism(F_FRONT, LP, LPb, -0.17, 0.16, 0.03), "CoatLight", "LeftShoulder", 0.008)
lip = [(0.3, 1.212), (0.5, 1.224), (0.508, 1.268), (0.302, 1.262)]
part("pauldron_lip_L", bm_prism(F_FRONT, lip, lip, -0.178, 0.168, 0.01), "Coat", "LeftShoulder", 0.004, 1)
cut(pd_, bm_prism(F_FRONT, [(0.31, 1.402), (0.4, 1.418), (0.398, 1.43), (0.308, 1.414)], [(0.31, 1.402), (0.4, 1.418), (0.398, 1.43), (0.308, 1.414)], -0.3, -0.16), "Dark")
for bx, bz in ((0.27, 1.3), (0.46, 1.31), (0.36, 1.27)):
    bolt(f"paul_bolt_{bx}_L", bx, bz, -0.178, -0.162, 0.008, "LeftShoulder")
# shoulder board: dark base, brass rim, four rank bars, button at the inner end
part("board_L", bm_prism(F_TOP, rect(0.172, 0.49, -0.15, 0.135), rect(0.176, 0.486, -0.146, 0.131), 1.486, 1.504, 0.004), "Coat", "LeftShoulder", 0.002, 1)
rim = part("board_rim_L", bm_ring(F_TOP, rect(0.166, 0.496, -0.156, 0.141), rect(0.178, 0.484, -0.144, 0.129), 1.488, 1.511), "Brass", "LeftShoulder")
for k in range(4):
    x = 0.4 + 0.02 * k
    part(f"rankbar_{k}_L", bm_prism(F_TOP, rect(x, x + 0.011, -0.12, 0.105), rect(x, x + 0.011, -0.12, 0.105), 1.5, 1.514), "Brass", "LeftShoulder", 0.0)
stud("board_button_L", (0.205, -0.005, 1.508), 0.014, "LeftShoulder")
part("board_step_L", bm_prism(F_TOP, rect(0.2, 0.37, -0.11, 0.095), rect(0.205, 0.365, -0.105, 0.09), 1.5, 1.508, 0.002), "CoatLight", "LeftShoulder", 0.0)
MA = bone_frame("LeftArm")
part("shoulderball_L", bm_sphere(J["LeftArm"][0], 0.062, 10, 6), "Dark", "LeftArm", 0.0)
part("upperarm_L", bm_prism(MA, rect(-0.042, 0.044, -0.046, 0.046), rect(-0.038, 0.04, -0.04, 0.04), 0.05, 0.2, 0.012), "Coat", "LeftArm", 0.005, 1)
# hydraulic ram down the upper arm (front)
part("ram_sleeve_L", bm_cyl(MA @ Matrix.Translation((0.0, -0.058, 0)), 0.014, 0.05, 0.14, 8), "Dark", "LeftArm", 0.002, 1)
part("ram_rod_L", bm_cyl(MA @ Matrix.Translation((0.0, -0.058, 0)), 0.0072, 0.13, 0.225, 8), "Chrome", "LeftArm", 0.0)
hose("armhose_L", [MA @ Vector((-0.03, 0.05, 0.06)), MA @ Vector((-0.045, 0.07, 0.13)), MA @ Vector((-0.03, 0.05, 0.2))], 0.008, "LeftArm")
MF = bone_frame("LeftForeArm")
part("elbow_L", bm_sphere(J["LeftForeArm"][0], 0.052, 10, 6), "Dark", "LeftForeArm", 0.0)
# elbow hinge: ring + hub bolt on the outside (along the elbow's hinge axis), guard horn behind
_hx = (J["LeftHand"][0] - J["LeftArm"][0]).cross(Vector((0, 1, 0))).normalized()
if _hx.x < 0: _hx = -_hx
Mh, Lh = seg_frame(J["LeftForeArm"][0] + _hx * 0.03, J["LeftForeArm"][0] + _hx * 0.062)
part("elbowring_L", bm_cyl(Mh, 0.036, 0, Lh, 12), "Coat", "LeftForeArm", 0.003, 1)
part("elbowhub_L", bm_cyl(Mh, 0.016, Lh, Lh + 0.01, 8), "Brass", "LeftForeArm", 0.0)
# (elbow guard horn removed: read as a stray spike)
# cone("elbowhorn_L", J["LeftForeArm"][0] + Vector((0.0, 0.03, 0.0)), J["LeftForeArm"][0] + Vector((0.012, 0.085, 0.03)), 0.018, "Coat", "LeftForeArm", 5)
part("forearm_L", bm_prism(MF, rect(-0.044, 0.046, -0.046, 0.046), rect(-0.05, 0.053, -0.052, 0.052), 0.04, 0.185, 0.014), "Coat", "LeftForeArm", 0.005, 1)
fx, fy, fz = MF.col[0].xyz, MF.col[1].xyz, MF.col[2].xyz
part("forearm_plate_L", bm_prism(frame_cols(fz, fx, fy, MF.translation), rect(0.07, 0.17, -0.04, 0.04), rect(0.072, 0.168, -0.034, 0.034), 0.054, 0.066, 0.004), "CoatLight", "LeftForeArm", 0.003, 1)
part("cuff_L", bm_prism(MF, rect(-0.057, 0.06, -0.059, 0.059), rect(-0.055, 0.058, -0.057, 0.057), 0.175, 0.21, 0.005), "Coat", "LeftForeArm", 0.004, 1)
part("cuffring_L", bm_prism(MF, rect(-0.06, 0.063, -0.062, 0.062), rect(-0.06, 0.063, -0.062, 0.062), 0.178, 0.188, 0.0), "BrassDull", "LeftForeArm", 0.0)
MH = bone_frame("LeftHand")
part("wrist_L", bm_sphere(J["LeftHand"][0], 0.036, 8, 5), "Dark", "LeftHand", 0.0)
part("palm_L", bm_prism(MH, rect(-0.054, 0.054, -0.028, 0.03), rect(-0.06, 0.06, -0.024, 0.026), 0.012, 0.105, 0.009), "Coat", "LeftHand", 0.004, 1)
part("knuckle_guard_L", bm_prism(MH, rect(-0.056, 0.056, -0.036, -0.018), rect(-0.06, 0.06, -0.034, -0.018), 0.055, 0.108, 0.006), "Coat", "LeftHand", 0.004, 1)   # flush back-of-hand plate
Mt = MH @ Matrix.Translation((0.052, -0.012, 0.035)) @ Matrix.Rotation(math.radians(48), 4, "Y")
part("thumb_L", bm_prism(Mt, rect(-0.016, 0.016, -0.015, 0.015), rect(-0.012, 0.012, -0.011, 0.011), 0.0, 0.07, 0.004), "Coat", "LeftHand", 0.003, 1)
MFi = bone_frame("LeftHandMiddle1")
for k, (yy_, ln) in enumerate(((-0.04, 0.064), (-0.0135, 0.074), (0.0135, 0.07), (0.04, 0.06))):
    Mk = MFi @ Matrix.Translation((yy_, 0, -0.01)) @ Matrix.Rotation(math.radians(yy_ * 100), 4, "Y")
    Mk = Mk @ Matrix.Rotation(math.radians(-10), 4, "X")
    part(f"finger_{k}_L", bm_prism(Mk, rect(-0.0135, 0.0135, -0.013, 0.013), rect(-0.0125, 0.0125, -0.012, 0.012), 0.0, ln * 0.58, 0.0), "Coat", "LeftHandMiddle1", 0.003, 1)
    Md = Mk @ Matrix.Translation((0, 0, ln * 0.55)) @ Matrix.Rotation(math.radians(-28), 4, "X")
    part(f"fingertip_{k}_L", bm_prism(Md, rect(-0.0125, 0.0125, -0.0115, 0.0115), rect(-0.0105, 0.0105, -0.0095, 0.0095), 0.003, ln * 0.42, 0.0), "Dark", "LeftHandMiddle1", 0.003, 1)

# ================================================================= mirror left -> right
for o in [o for o in PARTS if o.name.endswith("_L")]:
    me_ = o.data.copy(); bm = bmesh.new(); bm.from_mesh(me_)
    for vv in bm.verts: vv.co.x = -vv.co.x
    bmesh.ops.reverse_faces(bm, faces=bm.faces[:]); bm.to_mesh(me_); bm.free()
    r_ = bpy.data.objects.new(o.name[:-2] + "_R", me_); SC.collection.objects.link(r_)
    r_["bone"] = o["bone"].replace("Left", "Right"); r_["bw"] = o["bw"]; r_["seg"] = o["seg"]
    PARTS.append(r_)
    if o in GLOW: GLOW.append(r_)
    if o.name in CUTS:
        CUTS[r_.name] = []
        for cbm, cm in CUTS[o.name]:
            c2 = cbm.copy()
            for vv in c2.verts: vv.co.x = -vv.co.x
            bmesh.ops.reverse_faces(c2, faces=c2.faces[:]); CUTS[r_.name].append((c2, cm))
OB = {o.name: o for o in PARTS}
rng = np.random.default_rng(11)

# ================================================================= the wars: asymmetric history
def blob(c, r, rough, sub=1):
    bm_ = bmesh.new(); bmesh.ops.create_icosphere(bm_, subdivisions=sub, radius=r)
    for vv in bm_.verts: vv.co = vv.co * (1 + rng.uniform(-rough, rough)) + Vector(c)
    return bm_
# notch shot out of the bill's left edge, and the crack that runs from it through the visor to the cheek
cut(OB["bill"], blob(NOTCH, 0.022, 0.25), "Torn")
cut(OB["bill_trim"], blob(NOTCH, 0.024, 0.25), "Torn")
for a_, b_ in zip(CRACK[:-1], CRACK[1:]):
    pts, d0, d1 = slab(a_, b_, 0.0042, -0.3, -0.118)
    cut(OB["faceplate"], bm_prism(F_FRONT, pts, pts, d0, d1), "Torn")
    if a_[1] < 1.65:
        for cn in ("cheek_1",):
            cut(OB[cn], bm_prism(F_FRONT, pts, pts, d0, d1), "Torn")
# the left board's brass edge broken by an old hit
cut(OB["board_rim_L"], blob((0.49, -0.13, 1.5), 0.035, 0.25), "Torn")
cut(OB["board_L"], blob((0.5, -0.15, 1.5), 0.026, 0.25), "Torn")
cut(OB["pauldron_L"], blob((0.505, -0.17, 1.47), 0.03, 0.25), "Torn")
# grime weeping from the pauldron bolts
for nm, (bx, bz) in (("L", (0.27, 1.3)), ("L", (0.46, 1.31)), ("R", (-0.27, 1.3)), ("R", (-0.36, 1.27))):
    gw = [(bx - 0.005, bz - 0.008), (bx + 0.005, bz - 0.008), (bx + 0.002, bz - 0.06 - 0.02 * rng.random()), (bx - 0.002, bz - 0.06)]
    yfront = -0.172 - 0.0004
    part(f"weep_{bx}_{bz}", bm_prism(F_FRONT, gw, gw, yfront - 0.004, yfront + 0.002), "Scorch", "LeftShoulder" if nm == "L" else "RightShoulder", 0.0)
# bead-welded replacement plate on the coat (doesn't quite match), right flank low
pl = [(0.135, 1.175), (0.205, 1.182), (0.2, 1.24), (0.132, 1.234)]
o_ = part("patchplate", bm_prism(F_FRONT, pl, pl, -0.2, -0.17, 0.003), "PlateNew", "Spine2", 0.002, 1)
rotz(o_, 16, (0.118, -0.2, 0))
for k in range(14):
    t_ = k / 14
    if t_ < 0.25: p_ = Vector(pl[0]).lerp(Vector(pl[1]), t_ / 0.25)
    elif t_ < 0.5: p_ = Vector(pl[1]).lerp(Vector(pl[2]), (t_ - 0.25) / 0.25)
    elif t_ < 0.75: p_ = Vector(pl[2]).lerp(Vector(pl[3]), (t_ - 0.5) / 0.25)
    else: p_ = Vector(pl[3]).lerp(Vector(pl[0]), (t_ - 0.75) / 0.25)
    w_ = part(f"weld_{k}", bm_sphere((p_.x, -0.2, p_.y), 0.0045, 4, 3), "Weld", "Spine2", 0.0)
    rotz(w_, 16, (0.118, -0.2, 0))
# patched thigh armour (right thigh): a mismatched plate bolted over the old one
pp = [(-0.085, 0.6), (-0.175, 0.592), (-0.18, 0.67), (-0.09, 0.676)]
part("thighpatch", bm_prism(F_FRONT, pp, pp, -0.134, -0.12, 0.002), "PlateNew", "RightUpLeg", 0.002, 1)
for bx, bz in ((-0.095, 0.61), (-0.168, 0.605), (-0.17, 0.66), (-0.098, 0.665)):
    bolt(f"patchbolt_{bx}_{bz}", bx, bz, -0.14, -0.13, 0.0055, "RightUpLeg")
# chipped boot toe caps
cut(OB["toecap_L"], blob((0.19, -0.3, 0.06), 0.022, 0.3), "Torn")
cut(OB["toecap_R"], blob((-0.07, -0.295, 0.075), 0.018, 0.3), "Torn")

# ================================================================= finish: bevel, cuts, weighted normals, skin
total_parts = len(PARTS)
HS = E("HEADS", 1.2); HP = Vector((0, -0.02, 1.555))
M_head = Matrix.Translation(HP) @ Matrix.Diagonal((HS, HS, HS, 1.0)) @ Matrix.Translation(-HP)
for o in PARTS:
    if o["bone"] == "Head" and not o.get("noscale"):
        o.data.transform(M_head)
        for cbm, cm in CUTS.get(o.name, []): bmesh.ops.transform(cbm, matrix=M_head, verts=cbm.verts)
DROOP = E("DROOP", 9.0)
for o in PARTS:
    if o["bone"] in ("LeftShoulder", "RightShoulder"):
        sx = 1 if o["bone"].startswith("Left") else -1
        pv = Vector((0.19 * sx, 0, 1.49))
        Md = Matrix.Translation(pv) @ Matrix.Rotation(math.radians(DROOP * sx), 4, "Y") @ Matrix.Translation(-pv)
        o.data.transform(Md)
        for cbm, cm in CUTS.get(o.name, []): bmesh.ops.transform(cbm, matrix=Md, verts=cbm.verts)
def smooth01(t): t = min(max(t, 0.0), 1.0); return t * t * (3 - 2 * t)
for o in PARTS:
    bw, seg = float(o["bw"]), min(int(o["seg"]), int(E("MAXSEG", 1)))
    if bw > 0:
        md = o.modifiers.new("bev", "BEVEL"); md.width = bw; md.segments = seg
        md.limit_method = "ANGLE"; md.angle_limit = math.radians(40); md.use_clamp_overlap = True
        md.profile = 0.6 if seg > 1 else 0.5
    apply_mods(o)
    for cbm, cm in CUTS.get(o.name, []):
        do_cut(o, cbm, cm)
    if o not in GLOW:
        bm = bmesh.new(); bm.from_mesh(o.data)
        is_round = o.data.materials[0].name in ("Hose", "Chrome")
        for e in bm.edges:
            e.smooth = is_round or not (len(e.link_faces) == 2 and e.calc_face_angle(0) > math.radians(50))
        bm.to_mesh(o.data); bm.free()
        wn = o.modifiers.new("wn", "WEIGHTED_NORMAL"); wn.mode = "FACE_AREA"; wn.weight = 50; wn.keep_sharp = True
        apply_mods(o)
    o.data.transform(o.matrix_world); o.matrix_world = Matrix.Identity(4)
    FOLLOW = E("FOLLOW", 0.3)
    if o["bone"].endswith("Shoulder") and FOLLOW > 0:          # pauldron follows the upper arm part-way (soft skin)
        allv = list(range(len(o.data.vertices)))
        o.vertex_groups.new(name=P + o["bone"]).add(allv, 1.0 - FOLLOW, "REPLACE")
        o.vertex_groups.new(name=P + o["bone"].replace("Shoulder", "Arm")).add(allv, FOLLOW, "REPLACE")
    else:
        o.vertex_groups.new(name=P + o["bone"]).add(list(range(len(o.data.vertices))), 1.0, "REPLACE")

if os.environ.get("CAPCHK"):            # head geometry that pokes out of the cap: above the band bottom, outside the band
    zb = HP.z + HS * (1.688 - HP.z); rx = HS * 0.124; ry = HS * 0.131; cy = HP.y + HS * (CAPY - HP.y)
    for o in PARTS:
        if o["bone"] != "Head" or o.name.split("_")[0] in ("cap", "capbolt", "bill", "crest", "laurel"): continue
        bad = [v.co for v in o.data.vertices if v.co.z > zb + 1e-4 and (v.co.x / rx) ** 2 + ((v.co.y - cy) / ry) ** 2 > 1.0]
        if bad: print("CAPPOKE", o.name, len(bad), "max z", round(max(c.z for c in bad), 4), "zb", round(zb, 4))
if os.environ.get("FLOAT"):             # floating parts: no vertex within 3 mm of any other part
    from mathutils.bvhtree import BVHTree as _BT
    _T = {}
    for o in PARTS:
        _T[o.name] = _BT.FromPolygons([v.co.copy() for v in o.data.vertices], [list(p.vertices) for p in o.data.polygons])
    for o in PARTS:
        vs = [v.co for v in o.data.vertices]
        hit = False
        for q in PARTS:
            if q is o: continue
            t = _T[q.name]
            if t.overlap(_T[o.name]) or any(t.find_nearest(c, 0.003)[0] is not None for c in vs): hit = True; break
            # also inside test for small parts fully embedded: ray-free, skip
        if not hit: print("FLOATING", o.name, o["bone"])
if os.environ.get("CIGCHK"):             # cigar vs other head parts (the jaw is where it is meant to sit)
    from mathutils.bvhtree import BVHTree as _BT
    tr = lambda o: _BT.FromPolygons([v.co.copy() for v in o.data.vertices], [list(p.vertices) for p in o.data.polygons])
    cg = []
    for o in PARTS:
        if o in cg or o["bone"] not in ("Head", "Neck", "Spine2"): continue
        n = sum(len(tr(c).overlap(tr(o))) for c in cg)
        if n: print("CIGHIT", o.name, n)
if os.environ.get("TRIS"):
    import re as _re
    from collections import Counter as _C
    _c = _C()
    for o in PARTS:
        o.data.calc_loop_triangles(); _c[_re.sub(r"(_[LR]|_-?1|_[0-9.]+|[0-9]+)$", "", _re.sub(r"_[LR]$", "", o.name))] += len(o.data.loop_triangles)
    for k, v in _c.most_common(45): print("TRI", v, k)
bpy.ops.object.select_all(action="DESELECT")
main = OB["chest"]
with bpy.context.temp_override(active_object=main, selected_editable_objects=PARTS, selected_objects=PARTS):
    bpy.ops.object.join()
main.name = "LeaderDroid"; main.data.name = "LeaderDroid"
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

# ---------------------------------------------------------------- armature (identical to the C7/Grok rig)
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
# cigar: ONE rigid, non-skinned mesh node "Cigar" (wrapper / band / ash) bone-parented to Head, origin at mid-length,
# local +Z along the axis toward the lit end, so the page can detach it and let it fall. Under it: the empty
# "CigarTip" at the ember centre (smoke anchor), and under that the ember cap mesh (material CigarEmber, NOT slotTint).
# (CigarTip has a child, so glTF prune keeps it.)
em = bpy.data.materials.new("CigarEmber"); em.use_nodes = True
eb_ = em.node_tree.nodes["Principled BSDF"]
eb_.inputs["Base Color"].default_value = (0.12, 0.02, 0.004, 1); eb_.inputs["Roughness"].default_value = 0.8
eb_.inputs["Metallic"].default_value = 0.0
eb_.inputs["Emission Color"].default_value = (1.0, 0.102, 0.010, 1)       # #ff5a1a in linear
eb_.inputs["Emission Strength"].default_value = E("EMBER", 4.0)
cmd = bpy.data.meshes.new("Cigar"); CIG_BM.to_mesh(cmd); CIG_BM.free()
for mn in ("CigarLeaf", "Brass", "CigarAsh"): cmd.materials.append(bpy.data.materials[mn])
cig = bpy.data.objects.new("Cigar", cmd); SC.collection.objects.link(cig)
def bone_parent(o, Mw, par, bone=None):
    if bone: o.parent = par; o.parent_type = "BONE"; o.parent_bone = bone
    else: o.parent = par
    bpy.context.view_layer.update(); o.matrix_world = Mw; bpy.context.view_layer.update()
M_cig = Matrix.Translation(CIG_C) @ CIG_R.to_matrix().to_4x4()
bone_parent(cig, M_cig, arm, P + "Head")
tip = bpy.data.objects.new("CigarTip", None); SC.collection.objects.link(tip)
tip.empty_display_type = "SPHERE"; tip.empty_display_size = 0.01
bone_parent(tip, M_cig @ Matrix.Translation((0, 0, 0.1395 - CIG_L / 2)), cig)
bm = bmesh.new()
bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=12, radius1=0.0099, radius2=0.0092, depth=0.0055)
bmesh.ops.translate(bm, vec=Vector((0, 0, 0.0002)), verts=bm.verts)
emd = bpy.data.meshes.new("CigarEmber"); bm.to_mesh(emd); bm.free(); emd.materials.append(em)
ember = bpy.data.objects.new("CigarEmberCap", emd); SC.collection.objects.link(ember)
bone_parent(ember, tip.matrix_world.copy(), tip)
print("CIGAR origin", [round(x, 4) for x in cig.matrix_world.translation], "axis", [round(x, 3) for x in CIG_D], "tip", [round(x, 4) for x in tip.matrix_world.translation], "tris", sum(len(p.vertices) - 2 for p in cmd.polygons))
for m in bpy.data.materials:
    if m.users == 0: bpy.data.materials.remove(m)
me.calc_loop_triangles()
co = np.array([v.co for v in me.vertices])
print("STATS parts", total_parts, "tris", len(me.loop_triangles), "verts", len(me.vertices),
      "bounds", co.min(0).round(3), co.max(0).round(3), "mats", [m.name for m in me.materials])
bpy.ops.wm.save_as_mainfile(filepath=OUT)
