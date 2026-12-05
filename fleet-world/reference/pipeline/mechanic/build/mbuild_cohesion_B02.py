# MECHANIC (MX-07 "Wrench"): host-wide maintenance droid. Squat barrel-chested stomper on short piston legs,
# one oversized hydraulic tool arm (welding torch + open-end wrench jaw), a small pincer arm, a sunk head with a
# wide work visor and a lamp, a backpack with two gas cylinders, a hose coil, a spares crate and a beacon.
# Usage: AB_DIR=<this dir> bl.sh -b --python mbuild.py -- out.blend
# Same method as the leader build: closed primitives per bone (rigid skin), bevel + weighted normals, deferred
# boolean cuts. Glow lives on dedicated geometry with a small grey gradient texture (make_ship TINT -> slotTint).
import os
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)) if "__file__" in dir() else
                       os.environ["AB_DIR"], "lib.py")).read())
E = lambda k, d: float(os.environ.get(k, d))

# ---------------------------------------------------------------- skeleton (Blender: Z up, -Y forward, Left = +X)
b("Hips", (0, 0, 0.50), (0, 0, 0.60))
b("Spine", (0, 0, 0.60), (0, 0, 0.74), "Hips")
b("Chest", (0, 0, 0.74), (0, 0, 1.10), "Spine")
b("Head", (0, -0.09, 1.13), (0, -0.09, 1.30), "Chest")
# big tool arm (right, -X)
b("R_Arm", (-0.41, 0.0, 1.02), (-0.46, 0.03, 0.75), "Chest")
b("R_ForeArm", (-0.46, 0.03, 0.75), (-0.47, -0.03, 0.47), "R_Arm")
b("R_Tool", (-0.47, -0.03, 0.47), (-0.47, -0.05, 0.30), "R_ForeArm")
b("ToolTip", (-0.45, -0.20, 0.30), (-0.45, -0.216, 0.288), "R_Tool")
# small pincer arm (left, +X)
b("L_Arm", (0.37, 0.0, 1.00), (0.40, 0.03, 0.78), "Chest")
b("L_ForeArm", (0.40, 0.03, 0.78), (0.41, -0.02, 0.57), "L_Arm")
b("L_Hand", (0.41, -0.02, 0.57), (0.41, -0.03, 0.50), "L_ForeArm")
b("L_Claw1", (0.41, -0.055, 0.505), (0.41, -0.07, 0.42), "L_Hand")
b("L_Claw2", (0.41, 0.005, 0.505), (0.41, 0.01, 0.42), "L_Hand")
CARD_TH = math.radians(-52)
_cp = None
b("Card", (0.0, 0.0, 0.0), (0.0, 0.0, 0.1))          # placeholder, set below once the barrel helpers exist
b("Mark", (0.0, 0.0, 0.0), (0.0, 0.0, 0.05), "Card")
b("CardStow", (0.0, 0.0, 0.0), (0.0, 0.0, 0.1), "Chest")
for side, s in (("L", 1), ("R", -1)):
    b(f"{side}_Thigh", (0.17 * s, 0.0, 0.47), (0.185 * s, -0.04, 0.28), "Hips")
    b(f"{side}_Shin", (0.185 * s, -0.04, 0.28), (0.19 * s, 0.0, 0.105), f"{side}_Thigh")
    b(f"{side}_Foot", (0.19 * s, 0.0, 0.105), (0.19 * s, -0.17, 0.05), f"{side}_Shin")

# ---------------------------------------------------------------- materials (linear)
mat("Steel", (0.085, 0.095, 0.115), 0.55, 0.55)      # fleet dark steel (leader coat)
mat("SteelLt", (0.12, 0.13, 0.15), 0.55, 0.52)       # raised plates
mat("TankSteel", (0.055, 0.065, 0.08), 0.6, 0.42)
mat("Paint", (0.50, 0.30, 0.035), 0.3, 0.52)        # ochre accents, worn
mat("PaintDk", (0.27, 0.16, 0.025), 0.3, 0.58)        # shaded / older yellow panels
mat("Hazard", (0.012, 0.012, 0.013), 0.2, 0.6)       # hazard stripe black
mat("Gun", (0.07, 0.075, 0.085), 0.6, 0.45)          # gunmetal chassis
mat("Dark", (0.022, 0.023, 0.026), 0.7, 0.45)        # joints, bellows
mat("Chrome", (0.45, 0.45, 0.47), 0.95, 0.25)        # piston rods
mat("Bare", (0.30, 0.29, 0.28), 0.85, 0.5)           # scuffed bare metal (chips, edges)
mat("Rubber", (0.01, 0.01, 0.011), 0.0, 0.8)         # soles, hoses
mat("TankRed", (0.38, 0.035, 0.025), 0.3, 0.45)      # acetylene
mat("TankBlue", (0.06, 0.12, 0.2), 0.3, 0.45)        # oxygen
mat("Copper", (0.55, 0.22, 0.09), 0.8, 0.35)         # torch nozzle, valves
mat("Glass", (0.006, 0.008, 0.008), 0.3, 0.12)       # visor glass
mat("Lens", (0.35, 0.36, 0.33), 0.3, 0.12)           # head lamp lens (unlit)
mat("Bolt", (0.20, 0.20, 0.21), 0.9, 0.4)
mat("Torn", (0.006, 0.006, 0.007), 0.0, 0.7)

# glow texture: 128x64 grey gradient (left half a band, right half a radial dot), as in the leader build
W_, H_ = 128, 64
img = np.zeros((H_, W_, 4), np.float32); img[..., 3] = 1
yy, xx = np.mgrid[0:H_, 0:W_].astype(np.float32)
u = xx / 63.0; v = yy / 63.0
along = 0.6 + 0.4 * np.abs(np.cos((u - 0.5) * math.pi)) ** 0.6
across = np.exp(-((v - 0.5) / 0.32) ** 2)
band = np.clip(along * across, 0, 1) ** 0.8
r = np.sqrt((xx - 95.5) ** 2 + (yy - 31.5) ** 2) / 32.0
dot = np.clip(1.0 - r, 0, 1) ** 0.7
g = np.concatenate([band[:, :64], dot[:, 64:]], axis=1)
g = 0.06 + 0.94 * g
img[..., 0] = g; img[..., 1] = g; img[..., 2] = g
gimg = bpy.data.images.new("MechGlow", W_, H_, alpha=False)
srgb = np.where(img[..., :3] <= 0.0031308, img[..., :3] * 12.92, 1.055 * np.power(img[..., :3], 1 / 2.4) - 0.055)
im4 = img.copy(); im4[..., :3] = srgb
gimg.pixels[:] = im4.ravel(); gimg.pack()
gm = mat("MechGlow", (0.02, 0.02, 0.02), 0.0, 0.3)
nt = gm.node_tree; bs = nt.nodes["Principled BSDF"]
tx = nt.nodes.new("ShaderNodeTexImage"); tx.image = gimg; tx.interpolation = "Linear"
nt.links.new(tx.outputs[0], bs.inputs["Emission Color"]); bs.inputs["Emission Strength"].default_value = E("GLOW", 2.0)
GLOW = []
def face_dir(o, d):
    d = Vector(d)
    for p_ in o.data.polygons:
        if p_.normal.dot(d) < 0: p_.flip()
    o.data.update()
def glow_quad(name, A, B, C, D, bone, n=4, uv=(0.0, 0.5), facing=(0, -1, 0), dim=0.0):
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
            l[uvl].uv = (uv[0] + uv[1] * col / n, (0.9 if is_top else 0.1) if dim == 0 else 0.5 + 0.3 * dim)
    o = part(name, bm, "MechGlow", bone, 0.0); face_dir(o, facing); GLOW.append(o); return o
def glow_disc(name, c, rr, bone, seg=10, normal=(0, -1, 0), level=1.0):
    bm = bmesh.new(); uvl = bm.loops.layers.uv.new("UVMap")
    nrm = Vector(normal).normalized(); a1 = nrm.orthogonal().normalized(); a2 = nrm.cross(a1)
    cv = bm.verts.new(Vector(c)); ring = [bm.verts.new(Vector(c) + (a1 * math.cos(2 * math.pi * k / seg) + a2 * math.sin(2 * math.pi * k / seg)) * rr) for k in range(seg)]
    s = 0.24 * level
    for k in range(seg):
        f = bm.faces.new((cv, ring[k], ring[(k + 1) % seg]))
        for l in f.loops:
            l[uvl].uv = (0.75 + 0.24 * (1 - level) + 0.0, 0.5) if l.vert is cv else (0.75 + 0.24 * (1 - level) + s * (l.vert.co - Vector(c)).dot(a1) / rr, 0.5 + 0.48 * level * (l.vert.co - Vector(c)).dot(a2) / rr)
        if f.normal.dot(nrm) < 0: f.normal_flip()
    o = part(name, bm, "MechGlow", bone, 0.0); GLOW.append(o); return o
def glow_dome(name, c, rr, bone, level=0.8, scale=(1, 1, 1)):
    bm = bm_sphere(c, rr, 12, 6, scale=scale); uvl = bm.loops.layers.uv.new("UVMap")
    for f in bm.faces:
        for l in f.loops:
            d = (l.vert.co - Vector(c)); l[uvl].uv = (0.75 + 0.2 * d.x / rr * (1 - 0.5 * level) + 0.24 * (1 - level), 0.5 + 0.2 * d.y / rr)
    o = part(name, bm, "MechGlow", bone, 0.0); GLOW.append(o); return o

def frame_cols(xv, yv, zv, t):
    M = Matrix.Identity(4)
    for i in range(3): M[i][0], M[i][1], M[i][2] = xv[i], yv[i], zv[i]
    M.translation = Vector(t); return M
def seg_frame(p0, p1):
    p0, p1 = Vector(p0), Vector(p1); z = (p1 - p0).normalized(); x = z.orthogonal().normalized(); y = z.cross(x)
    return frame_cols(x, y, z, p0), (p1 - p0).length
def rod(name, p0, p1, r, m, bone, seg=8, bw=0.0):
    M, L = seg_frame(p0, p1); return part(name, bm_cyl(M, r, 0, L, seg), m, bone, bw, 1)
def xcyl(name, c, r, x0, x1, m, bone, seg=12, bw=0.003):       # cylinder along X
    return part(name, bm_cyl(F_AT(F_SIDE, (0, 0, 0)) @ Matrix.Translation((c[1], c[2], 0)), r, x0, x1, seg), m, bone, bw, 1)
def ycyl(name, c, r, y0, y1, m, bone, seg=12, bw=0.003):       # cylinder along Y
    return part(name, bm_cyl(F_AT(F_FRONT, (0, 0, 0)) @ Matrix.Translation((c[0], c[2], 0)), r, y0, y1, seg), m, bone, bw, 1)
def zcyl(name, c, r, z0, z1, m, bone, seg=12, bw=0.003):
    return part(name, bm_cyl(Matrix.Translation((c[0], c[1], 0)), r, z0, z1, seg), m, bone, bw, 1)
def ball(name, c, r, m, bone, u=12, v=7, scale=(1, 1, 1)):
    return part(name, bm_sphere(c, r, u, v, scale=scale), m, bone, 0.0)
def rbox(name, lo, hi, r, m, bone, seg=2):
    return part(name, bm_roundbox(lo, hi, r, seg), m, bone, 0.0)
def bolt(name, x, z, y0, y1, r, bone, m="Bolt"):
    return part(name, bm_cyl(F_AT(F_FRONT, (0, 0, 0)) @ Matrix.Translation((x, z, 0)), r, y0, y1, 6), m, bone, 0.0, 1)

def bm_loft(rings, bm=None):
    bm = bm or bmesh.new(); vs = [[bm.verts.new(Vector(p)) for p in rg] for rg in rings]; n = len(rings[0]); fs = []
    for r_ in range(len(vs) - 1):
        for i in range(n):
            fs.append(bm.faces.new((vs[r_][i], vs[r_][(i + 1) % n], vs[r_ + 1][(i + 1) % n], vs[r_ + 1][i])))
    fs.append(bm.faces.new(vs[0])); fs.append(bm.faces.new(vs[-1]))
    bmesh.ops.recalc_face_normals(bm, faces=fs); return bm
def se_pt(th, z, rx, ry, p=2.6, cx=0.0, cy=0.0):
    c, s = math.cos(th), math.sin(th)
    return Vector((cx + rx * math.copysign(abs(c) ** (2 / p), c), cy + ry * math.copysign(abs(s) ** (2 / p), s), z))
def se_ring(z, rx, ry, n=24, p=2.6, cx=0.0, cy=0.0):
    return [se_pt(2 * math.pi * k / n, z, rx, ry, p, cx, cy) for k in range(n)]
def bm_patch(fn, nu, bm=None):
    """closed curved slab: fn(u, v, w) -> point, u 0..1 along (nu steps), v 0/1 bottom/top, w 0/1 inner/outer."""
    bm = bm or bmesh.new()
    V_ = [[[bm.verts.new(fn(i / nu, v_, w_)) for w_ in (0, 1)] for v_ in (0, 1)] for i in range(nu + 1)]
    fs = []
    for i in range(nu):
        a, c_ = V_[i], V_[i + 1]
        fs.append(bm.faces.new((a[0][1], c_[0][1], c_[1][1], a[1][1])))     # outer
        fs.append(bm.faces.new((a[1][0], c_[1][0], c_[0][0], a[0][0])))     # inner
        fs.append(bm.faces.new((a[0][0], c_[0][0], c_[0][1], a[0][1])))     # bottom
        fs.append(bm.faces.new((a[1][1], c_[1][1], c_[1][0], a[1][0])))     # top
    fs.append(bm.faces.new((V_[0][0][0], V_[0][0][1], V_[0][1][1], V_[0][1][0])))
    fs.append(bm.faces.new((V_[nu][0][1], V_[nu][0][0], V_[nu][1][0], V_[nu][1][1])))
    bmesh.ops.recalc_face_normals(bm, faces=fs); return bm
def flat_stripes(name, origin, eu, ev, en, w, h, n, bone, shear=0.5, t0=-0.003, t1=0.004, m="Hazard", skip_last=False):
    """n diagonal black stripes on a flat face: origin = corner, eu along (width w), ev up (height h), en outward."""
    o_ = Vector(origin); eu, ev, en = Vector(eu).normalized(), Vector(ev).normalized(), Vector(en).normalized()
    sw = w / (2 * n); out = []
    for k in range(n):
        u0 = (2 * k + 0.5) * sw
        def fn(uu, v_, w_, u0=u0):
            uu_ = u0 + sw * uu + v_ * shear * sw * 2
            uu_ = min(max(uu_, 0), w)
            return o_ + eu * uu_ + ev * (h * v_) + en * (t1 if w_ else t0)
        out.append(part(f"{name}_{k}", bm_patch(fn, 1), m, bone, 0.0))
    return out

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
def hose(name, pts, r, bone, m="Rubber", res=2, sides=5):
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


# ================================================================= TORSO
# barrel profile: (z, rx, ry)
PROF = [(0.66, 0.20, 0.17), (0.69, 0.285, 0.225), (0.76, 0.335, 0.265), (0.90, 0.37, 0.29), (1.02, 0.365, 0.285),
        (1.09, 0.33, 0.26), (1.135, 0.26, 0.205), (1.16, 0.15, 0.12)]
def prof(z):
    for (z0, a0, b0), (z1, a1, b1) in zip(PROF, PROF[1:]):
        if z0 <= z <= z1:
            t = (z - z0) / (z1 - z0); return a0 + (a1 - a0) * t, b0 + (b1 - b0) * t
    return PROF[-1][1], PROF[-1][2]
NB = 28
part("barrel", bm_loft([se_ring(z, rx, ry, NB) for z, rx, ry in PROF]), "Steel", "Chest", 0.0)
# hazard band low on the barrel front: black diagonal stripes on a yellow band
def band_fn(th0, th1, z0, z1, sh, off0, off1):
    def fn(uu, v_, w_):
        th = th0 + (th1 - th0) * uu + sh * v_; z = z0 + (z1 - z0) * v_
        rx, ry = prof(z); o = off1 if w_ else off0
        return se_pt(th, z, rx + o, ry + o)
    return fn
TH0, TH1 = math.radians(205), math.radians(335)
part("band", bm_patch(band_fn(TH0, TH1, 0.735, 0.815, 0.0, -0.01, 0.005), 14), "Paint", "Chest", 0.0)
NS = 7; dth = (TH1 - TH0) / (2 * NS)
for k in range(NS):
    a0 = TH0 + (2 * k + 0.5) * dth
    part(f"bandstripe_{k}", bm_patch(band_fn(a0, a0 + dth, 0.739, 0.811, -0.07, -0.004, 0.0075), 2), "Hazard", "Chest", 0.0)
# rim rings: top shoulder ring, bottom skirt ring
part("skirt", bm_loft([se_ring(0.655, 0.205, 0.175, NB), se_ring(0.69, 0.295, 0.235, NB), se_ring(0.715, 0.30, 0.24, NB), se_ring(0.70, 0.22, 0.19, NB)]), "Gun", "Chest", 0.0)
# chest service panel (gunmetal) with status lights and a vent grille
pp = [(-0.165, 0.85), (0.165, 0.85), (0.175, 1.0), (0.12, 1.045), (-0.12, 1.045), (-0.175, 1.0)]
panel = part("panel", bm_prism(F_FRONT, pp, pp, -0.302, -0.22, 0.006), "Gun", "Chest", 0.004, 1)
for k in range(5):
    z = 0.875 + 0.022 * k
    cut(panel, bm_prism(F_FRONT, rect(-0.13, 0.02, z, z + 0.009), rect(-0.13, 0.02, z, z + 0.009), -0.4, -0.293), "Dark")
for k, x in enumerate((0.075, 0.115, 0.155)):
    zz = 0.885 + 0.0 * k
    part(f"lightcup_{k}", bm_cyl(F_AT(F_FRONT, (0, 0, 0)) @ Matrix.Translation((x - 0.03, 0.885, 0)), 0.016, -0.31, -0.29, 10), "Dark", "Chest", 0.0)
    glow_disc(f"status_{k}", (x - 0.03, -0.3105, 0.885), 0.008, "Chest", 10, level=(0.3, 0.22, 0.15)[k])
for x, z in ((-0.15, 0.865), (0.15, 0.865), (-0.155, 0.99), (0.155, 0.99), (-0.1, 1.03), (0.1, 1.03)):
    bolt(f"pbolt_{x}_{z}", x, z, -0.307, -0.298, 0.007, "Chest")
# number plate block on the panel top-left: raised plate
part("plate", bm_prism(F_FRONT, rect(0.03, 0.15, 0.94, 1.02), rect(0.03, 0.15, 0.94, 1.02), -0.308, -0.29, 0.003), "Paint", "Chest", 0.002, 1)
flat_stripes("platestr", (0.03, -0.309, 0.94), (1, 0, 0), (0, 0, 1), (0, -1, 0), 0.12, 0.08, 3, "Chest", 0.4, -0.002, 0.0015)
# neck collar
part("collar", bm_ring(Matrix.Translation((0, -0.09, 0)), ell(20, 0.19, 0.165), ell(20, 0.145, 0.125), 1.10, 1.165), "Gun", "Chest", 0.0)
# shoulder sockets
xcyl("sock_R", (0, 0.0, 1.02), 0.125, -0.37, -0.30, "Dark", "Chest", 16)
xcyl("sock_L", (0, 0.0, 1.00), 0.085, 0.29, 0.345, "Dark", "Chest", 14)
# side vents on the barrel flanks
for sx in (1, -1):
    for k in range(3):
        z = 0.84 + 0.035 * k
        part(f"fin_{sx}_{k}", bm_prism(F_SIDE, rect(-0.09, 0.09, z, z + 0.012), rect(-0.09, 0.09, z, z + 0.012), 0.355 * sx, 0.385 * sx, 0.0) if sx > 0 else
             bm_prism(F_SIDE, rect(-0.09, 0.09, z, z + 0.012), rect(-0.09, 0.09, z, z + 0.012), -0.385, -0.355, 0.0), "Gun", "Chest", 0.0)

# ---------------- waist bellows (Spine) and pelvis (Hips)
for k, (z0, z1, rr) in enumerate(((0.585, 0.615, 0.19), (0.615, 0.64, 0.205), (0.64, 0.67, 0.19), (0.67, 0.695, 0.2))):
    part(f"bellow_{k}", bm_prism(Matrix.Identity(4), ell(20, rr, rr * 0.82), ell(20, rr, rr * 0.82), z0, z1, 0.0), "Dark", "Spine", 0.0)
part("pelvis", bm_loft([se_ring(z, rx, ry, 20, 3.0, 0, -0.005) for z, rx, ry in ((0.41, 0.10, 0.10), (0.44, 0.135, 0.13), (0.52, 0.19, 0.15), (0.60, 0.205, 0.15))]), "Gun", "Hips", 0.0)
part("codplate", bm_prism(F_FRONT, [(-0.08, 0.45), (0.08, 0.45), (0.12, 0.57), (-0.12, 0.57)], [(-0.07, 0.46), (0.07, 0.46), (0.11, 0.56), (-0.11, 0.56)], -0.165, -0.12, 0.006), "SteelLt", "Hips", 0.004, 1)
# tool belt: dark band with pouches at the back and a hammer loop at the back right
part("belt", bm_ring(Matrix.Identity(4), ell(24, 0.235, 0.175), ell(24, 0.2, 0.14), 0.525, 0.575), "Rubber", "Hips", 0.0)
part("buckle", bm_prism(F_FRONT, rect(-0.04, 0.04, 0.52, 0.58), rect(-0.035, 0.035, 0.525, 0.575), -0.19, -0.165, 0.003), "Bare", "Hips", 0.002, 1)
for k, x in enumerate((-0.12, 0.0, 0.12)):
    rbox(f"pouch_{k}", (x - 0.05, 0.15, 0.47), (x + 0.05, 0.215, 0.57), 0.015, "Gun" if k != 1 else "PaintDk", "Hips")
# hammer hanging off the back of the belt, droid's left
rod("hammer_handle", (0.185, 0.13, 0.565), (0.205, 0.175, 0.40), 0.011, "Rubber", "Hips")
part("hammer_head", bm_roundbox((0.17, 0.135, 0.38), (0.24, 0.215, 0.415), 0.008, 1), "Bare", "Hips")

# ================================================================= HEAD (sunk at the front of the barrel top)
HP = [(-0.265, 1.13), (0.05, 1.13), (0.05, 1.27), (-0.02, 1.315), (-0.19, 1.31), (-0.265, 1.255)]
head = part("head", bm_prism(F_SIDE, HP, HP, -0.155, 0.155, 0.025), "Steel", "Head", 0.006, 1)
# visor recess, glass and glow
VZ0, VZ1 = 1.188, 1.238
cut(head, bm_prism(F_FRONT, rect(-0.125, 0.125, VZ0, VZ1), rect(-0.125, 0.125, VZ0, VZ1), -0.4, -0.245), "Dark")
part("visor", bm_prism(F_FRONT, rect(-0.122, 0.122, VZ0 + 0.003, VZ1 - 0.003), rect(-0.122, 0.122, VZ0 + 0.003, VZ1 - 0.003), -0.262, -0.24, 0.0), "Glass", "Head", 0.0)
glow_quad("visor_glow", (-0.112, -0.2635, VZ0 + 0.01), (0.112, -0.2635, VZ0 + 0.01), (0.112, -0.2635, VZ1 - 0.01), (-0.112, -0.2635, VZ1 - 0.01), "Head", 6)
# visor hood (brow) and cheek guards
part("hood", bm_prism(F_SIDE, [(-0.30, 1.238), (-0.2, 1.238), (-0.2, 1.268), (-0.29, 1.258)], [(-0.30, 1.238), (-0.2, 1.238), (-0.2, 1.268), (-0.29, 1.258)], -0.165, 0.165, 0.004), "Gun", "Head", 0.003, 1)
for sx in (1, -1):
    cp = [(-0.29, 1.15), (-0.16, 1.15), (-0.16, 1.25), (-0.285, 1.24)]
    part(f"cheek_{sx}", bm_prism(F_SIDE, cp, cp, 0.15 * sx, 0.172 * sx, 0.004) if sx > 0 else bm_prism(F_SIDE, cp, cp, -0.172, -0.15, 0.004), "Gun", "Head", 0.003, 1)
    xcyl(f"ear_{sx}", (0, -0.12, 1.20), 0.038, 0.165 * sx if sx > 0 else -0.19, 0.19 if sx > 0 else -0.165, "Dark", "Head", 12)
# mouth grille under the visor
mg = part("grille", bm_prism(F_FRONT, rect(-0.075, 0.075, 1.142, 1.178), rect(-0.07, 0.07, 1.145, 1.175), -0.282, -0.24, 0.004), "Gun", "Head", 0.003, 1)
for k in range(3):
    z = 1.149 + 0.01 * k
    cut(mg, bm_prism(F_FRONT, rect(-0.06, 0.06, z, z + 0.005), rect(-0.06, 0.06, z, z + 0.005), -0.4, -0.276), "Torn")
# head lamp on the droid's left of the crown
ycyl("lamp", (0.085, 0, 1.345), 0.036, -0.205, -0.10, "Gun", "Head", 14)
ycyl("lamp_bezel", (0.085, 0, 1.345), 0.041, -0.215, -0.198, "Bare", "Head", 14)
ycyl("lamp_lens", (0.085, 0, 1.345), 0.032, -0.212, -0.204, "Lens", "Head", 14, 0.0)
part("lamp_mount", bm_prism(F_FRONT, rect(0.065, 0.105, 1.28, 1.32), rect(0.065, 0.105, 1.28, 1.32), -0.17, -0.12, 0.0), "Dark", "Head", 0.0)
# crown service hatch with hazard stripes (droid's right of the crown)
part("hatch", bm_prism(F_TOP, rect(-0.125, -0.02, -0.17, -0.05), rect(-0.12, -0.025, -0.165, -0.055), 1.300, 1.322, 0.0), "PaintDk", "Head", 0.003, 1)
flat_stripes("hatchstr", (-0.12, -0.16, 1.3225), (1, 0, 0), (0, 1, 0), (0, 0, 1), 0.09, 0.10, 3, "Head", 0.45, -0.002, 0.0015)
for bx, by in ((-0.115, -0.06), (-0.03, -0.06), (-0.115, -0.16), (-0.03, -0.16)):
    zcyl(f"hbolt_{bx}_{by}", (bx, by), 0.006, 1.318, 1.327, "Bolt", "Head", 6, 0.0)
# antenna stub, droid's right
rod("antenna", (-0.1, -0.05, 1.30), (-0.115, 0.0, 1.43), 0.006, "Dark", "Head", 6)
ball("antenna_tip", (-0.115, 0.0, 1.435), 0.012, "Copper", "Head", 8, 5)
zcyl("antenna_base", (-0.1, -0.05), 0.02, 1.29, 1.32, "Dark", "Head", 8)

# ================================================================= BACKPACK (Chest)
part("pack", bm_roundbox((-0.23, 0.2, 0.72), (0.23, 0.305, 1.10), 0.03, 2), "Gun", "Chest", 0.0)
for sx, mtl in ((-1, "TankSteel"), (1, "TankSteel")):
    cx = 0.115 * sx; cy = 0.37; R = 0.085
    part(f"tank_{sx}", bm_loft([se_ring(z, rr, rr, 16, 2.0, cx, cy) for z, rr in
                                ((0.68, 0.06), (0.70, R), (1.18, R), (1.23, 0.07), (1.255, 0.04))]), mtl, "Chest", 0.0)
    for z in (0.78, 1.10):
        part(f"strap_{sx}_{z}", bm_ring(Matrix.Translation((cx, cy, 0)), ell(16, R + 0.008, R + 0.008), ell(16, R - 0.004, R - 0.004), z, z + 0.025), "Dark", "Chest", 0.0)
    part(f"tankcap_{sx}", bm_loft([se_ring(z, rr, rr, 16, 2.0, cx, cy) for z, rr in ((1.15, R + 0.004), (1.185, R + 0.004), (1.232, 0.073), (1.258, 0.042))]), "Paint", "Chest", 0.0)
    zcyl(f"valve_{sx}", (cx, cy), 0.018, 1.25, 1.30, "Copper", "Chest", 8)
    part(f"wheel_{sx}", bm_ring(Matrix.Translation((cx, cy, 0)), ell(10, 0.032, 0.032), ell(10, 0.024, 0.024), 1.295, 1.305), "Dark", "Chest", 0.0)
# beacon between the tank tops
zcyl("beacon_base", (0, 0.33), 0.04, 1.08, 1.20, "Dark", "Chest", 12)
zcyl("beacon_cage", (0, 0.33), 0.046, 1.195, 1.21, "Gun", "Chest", 12)
glow_dome("beacon", (0, 0.33, 1.215), 0.038, "Chest", 0.7, (1, 1, 1.25))
# hose: red tank valve over the right shoulder, into the back of the shoulder socket
hose("hose", [(-0.115, 0.37, 1.30), (-0.2, 0.34, 1.33), (-0.31, 0.2, 1.2), (-0.335, 0.1, 1.11), (-0.33, 0.07, 1.06)], 0.016, "Chest", res=3, sides=7)
# coiled spare hose hanging on the right of the pack
coil("hosecoil", (-0.245, 0.27, 0.86), (-0.245, 0.27, 0.98), 0.055, 0.012, 3.0, "Chest", "Rubber")
zcyl("coilpeg", (-0.245, 0.27), 0.02, 0.85, 0.99, "Gun", "Chest", 8)
# spares crate on the left of the pack, with a wrench and gear sticking out
part("crate", bm_roundbox((0.215, 0.2, 0.78), (0.31, 0.38, 0.96), 0.01, 1), "PaintDk", "Chest", 0.0)
flat_stripes("cratestr", (0.311, 0.2, 0.80), (0, 1, 0), (0, 0, 1), (1, 0, 0), 0.18, 0.05, 3, "Chest", 0.5, -0.004, 0.003)
rod("spare_wrench", (0.25, 0.29, 0.93), (0.27, 0.33, 1.05), 0.009, "Bare", "Chest")
part("spare_wrench_head", bm_prism(F_SIDE, [(0.315, 1.04), (0.35, 1.04), (0.35, 1.075), (0.315, 1.075)], [(0.315, 1.04), (0.35, 1.04), (0.35, 1.075), (0.315, 1.075)], 0.255, 0.285, 0.0), "Bare", "Chest", 0.0)
part("gear", bm_prism(F_FRONT, star_pts(0.04, 0.03, 0.27, 0.975) if False else [(0.27 + (0.04 if k % 2 == 0 else 0.032) * math.cos(math.pi * k / 8), 0.97 + (0.04 if k % 2 == 0 else 0.032) * math.sin(math.pi * k / 8)) for k in range(16)],
                      [(0.27 + (0.04 if k % 2 == 0 else 0.032) * math.cos(math.pi * k / 8), 0.97 + (0.04 if k % 2 == 0 else 0.032) * math.sin(math.pi * k / 8)) for k in range(16)], 0.23, 0.245, 0.0), "Copper", "Chest", 0.0)

# ================================================================= BIG TOOL ARM (right)
# shoulder ball + pauldron (on the arm)
ball("sh_R", (-0.41, 0.0, 1.02), 0.105, "Dark", "R_Arm", 14, 8)
paul = part("paul_R", bm_loft([se_ring(z, rx, ry, 20, 2.4, -0.445, 0.0) for z, rx, ry in
                               ((0.96, 0.10, 0.125), (0.97, 0.13, 0.15), (1.06, 0.145, 0.16), (1.13, 0.12, 0.135), (1.16, 0.07, 0.085))]), "SteelLt", "R_Arm", 0.0)
part("paul_R_rim", bm_ring(Matrix.Identity(4), se_ring(0, 0.152, 0.167, 20, 2.4, -0.445, 0)[:], se_ring(0, 0.12, 0.135, 20, 2.4, -0.445, 0), 0.975, 0.995) if False else
     bm_loft([se_ring(z, rx, ry, 20, 2.4, -0.445, 0.0) for z, rx, ry in ((0.955, 0.135, 0.152), (0.975, 0.152, 0.168), (1.0, 0.152, 0.168), (1.01, 0.135, 0.152))]), "Paint", "R_Arm", 0.0)
for k, th in enumerate((150, 180, 210)):
    t = math.radians(th); pnt = se_pt(t, 1.09, 0.142, 0.157, 2.4, -0.445, 0.0)
    part(f"paulbolt_{k}", bm_sphere(pnt, 0.011, 6, 4), "Bolt", "R_Arm", 0.0)
# upper arm: heavy dark strut with an outer yellow plate and a front ram
rod("uarm_R", (-0.41, 0.0, 0.98), (-0.46, 0.03, 0.75), 0.07, "Dark", "R_Arm", 12)
up_ = [(-0.06, 0.95), (0.08, 0.95), (0.075, 0.79), (-0.05, 0.79)]
part("uplate_R", bm_prism(F_SIDE, up_, up_, -0.535, -0.50, 0.006), "Paint", "R_Arm", 0.004, 1)
rod("uram_R", (-0.43, -0.09, 0.96), (-0.455, -0.075, 0.84), 0.026, "Gun", "R_Arm", 10)
rod("uram_rod_R", (-0.455, -0.075, 0.86), (-0.462, -0.07, 0.76), 0.012, "Chrome", "R_Arm", 8)
# elbow drum
xcyl("elbow_R", (0, 0.03, 0.75), 0.075, -0.53, -0.39, "Dark", "R_ForeArm", 14)
xcyl("elbowcap_R", (0, 0.03, 0.75), 0.05, -0.545, -0.528, "Bare", "R_ForeArm", 10)
# forearm: massive tapered block, yellow with hazard stripes on the outer face and a top rib
FA0, FA1 = 0.71, 0.48
part("farm_R", bm_prism(F_FRONT, [(-0.545, FA1), (-0.395, FA1), (-0.40, FA0), (-0.54, FA0)], [(-0.545, FA1), (-0.395, FA1), (-0.40, FA0), (-0.54, FA0)], -0.115, 0.085, 0.018) if False else
     bm_loft([[Vector((x, y, z)) for x, y in ((-0.395 - dx, -0.115 - dy), (-0.395 - dx, 0.075 + dy), (-0.545 + dx, 0.075 + dy), (-0.545 + dx, -0.115 - dy))]
              for z, dx, dy in ((0.705, 0.025, -0.012), (0.69, 0.0, 0.0), (0.50, -0.006, 0.006), (0.47, 0.02, -0.01))]), "Paint", "R_ForeArm", 0.012, 2)
flat_stripes("farmstr", (-0.548, 0.055, 0.52), (0, -1, 0), (0, 0, 1), (-1, 0, 0), 0.15, 0.15, 3, "R_ForeArm", 0.45, -0.006, 0.0025)
rod("fram_R", (-0.47, -0.13, 0.70), (-0.47, -0.13, 0.52), 0.016, "Chrome", "R_ForeArm", 8)
for z in (0.69, 0.51):
    part(f"framclip_{z}", bm_roundbox((-0.49, -0.14, z - 0.012), (-0.45, -0.115, z + 0.012), 0.004, 1), "Dark", "R_ForeArm")
for z in (0.55, 0.65):
    for y in (-0.08, 0.04):
        bolt(f"fbolt_{z}_{y}", y, z, -0.395, -0.385, 0.008, "R_ForeArm") if False else part(f"fbolt_{z}_{y}", bm_cyl(F_AT(F_SIDE, (0, 0, 0)) @ Matrix.Translation((y, z, 0)), 0.008, -0.398, -0.388, 6), "Bolt", "R_ForeArm", 0.0)
# wrist rotator + tool head
zcyl("wrist_R", (-0.47, -0.03), 0.072, 0.43, 0.48, "Dark", "R_Tool", 16)
part("wristring_R", bm_ring(Matrix.Translation((-0.47, -0.03, 0)), ell(16, 0.078, 0.078), ell(16, 0.06, 0.06), 0.445, 0.465), "Paint", "R_Tool", 0.0)
part("toolblock", bm_roundbox((-0.53, -0.10, 0.33), (-0.41, 0.035, 0.435), 0.018, 2), "Gun", "R_Tool")
# remedy stamp (inner front): its face is built level for the Working press angle (the tool comes down
# tilted, see anims/clips.py TDIR/TFRONT), so it reads as an angled stamp head on the tool block.
def _fm(y, n):
    y = y.normalized(); n = (n - y * n.dot(y)).normalized(); z = n.cross(y)
    return Matrix((n, y, z)).transposed()
_TIP = J["ToolTip"][0]; _WR = J["R_Tool"][0]
_TD = Vector((0.35, -0.55, -0.76)).normalized(); _TF = Vector((0.0, -0.4, -1.0)).normalized()
_R = (_fm(_TD, _TF) @ _fm(_TIP - _WR, Vector((0, -1, 0))).transposed())
SAX = (_R.transposed() @ Vector((0, 0, -1))).normalized()          # stamp axis (toward the face) in rest
STAMP_AX = SAX
s0 = _TIP - SAX * 0.105
rod("stamp_shaft", Vector((-0.452, -0.06, 0.37)), s0 + SAX * 0.01, 0.02, "Dark", "R_Tool", 10)
print("STAMP axis", SAX, "s0", s0)
M_, L_ = seg_frame(s0, _TIP - SAX * 0.012)
part("stamp_body", bm_prism(M_, ngon(4, 0.042, math.pi / 4), ngon(4, 0.046, math.pi / 4), 0, L_, 0.004), "Paint", "R_Tool", 0.003, 1)
M_, L_ = seg_frame(_TIP - SAX * 0.0125, _TIP)
part("stamp_pad", bm_prism(M_, ngon(4, 0.043, math.pi / 4), ngon(4, 0.043, math.pi / 4), 0, L_, 0.0), "Rubber", "R_Tool", 0.0)
M_, L_ = seg_frame(s0 + SAX * 0.03, s0 + SAX * 0.045)
o_ = part("stamp_ring", bm_prism(M_, ngon(4, 0.049, math.pi / 4), ngon(4, 0.049, math.pi / 4), 0, L_, 0.0), "MechGlow", "R_Tool", 0.0)
uvl = o_.data.uv_layers.new(name="UVMap")
for l in o_.data.loops: uvl.data[l.index].uv = (0.25, 0.98)
GLOW.append(o_)
# open-end wrench jaw (outer)
JP = [(-0.555, 0.0), (-0.495, 0.0), (-0.495, 0.05), (-0.512, 0.05), (-0.512, 0.03), (-0.538, 0.03), (-0.538, 0.05), (-0.555, 0.05)]
JP = [(x, 0.33 - z * 1.6) for x, z in JP]
part("jaw", bm_prism(F_FRONT, JP, JP, -0.06, -0.02, 0.0), "Bare", "R_Tool", 0.003, 1)
# ================================================================= SMALL PINCER ARM (left)
ball("sh_L", (0.37, 0.0, 1.00), 0.06, "Dark", "L_Arm", 12, 7)
part("paul_L", bm_loft([se_ring(z, rx, ry, 16, 2.4, 0.39, 0.0) for z, rx, ry in ((0.955, 0.06, 0.07), (0.965, 0.085, 0.09), (1.04, 0.09, 0.095), (1.085, 0.06, 0.07), (1.095, 0.03, 0.035))]), "SteelLt", "L_Arm", 0.0)
for dy in (-0.022, 0.022):
    rod(f"uarm_L_{dy}", (0.375, dy, 0.98), (0.40, 0.03 + dy, 0.78), 0.017, "Gun", "L_Arm", 8)
ball("elb_L", (0.40, 0.03, 0.78), 0.042, "Dark", "L_ForeArm", 10, 6)
part("farm_L", bm_loft([se_ring(z, rr, rr, 12, 2.6, 0.405, yc) for z, rr, yc in ((0.76, 0.032, 0.025), (0.66, 0.04, 0.005), (0.585, 0.042, -0.015))]), "Gun", "L_ForeArm", 0.0)
part("cuff_L", bm_ring(Matrix.Translation((0.407, -0.012, 0)), ell(14, 0.05, 0.05), ell(14, 0.036, 0.036), 0.59, 0.63), "Paint", "L_ForeArm", 0.0)
ball("wrist_L", (0.41, -0.02, 0.57), 0.032, "Dark", "L_Hand", 10, 6)
part("palm_L", bm_roundbox((0.385, -0.065, 0.495), (0.435, 0.02, 0.555), 0.012, 1), "Gun", "L_Hand")
for nm, y0, y1, sgn in (("L_Claw1", -0.055, -0.075, 1), ("L_Claw2", 0.005, 0.02, -1)):
    pts = [Vector((0.41, y0, 0.51)), Vector((0.41, y1, 0.46)), Vector((0.41, y1 + sgn * 0.022, 0.415))]
    part(f"claw_{nm}", tube_bm(catmull(pts, 3), 0.014, 0.007, 6), "Bare", nm, 0.0)
    ball(f"knuckle_{nm}", (0.41, y0, 0.505), 0.015, "Dark", nm, 8, 5)

# diagnostic tablet gripped by its top edge between the pincer jaws; screen faces forward at rest
TB = (0.345, 0.475, 0.275, 0.425)          # x0, x1, z0, z1
part("tablet", bm_roundbox((TB[0], -0.052, TB[2]), (TB[1], -0.024, TB[3]), 0.008, 1), "Gun", "L_Hand")
part("tablet_glass", bm_prism(F_FRONT, rect(TB[0] + 0.012, TB[1] - 0.012, TB[2] + 0.022, TB[3] - 0.012), rect(TB[0] + 0.012, TB[1] - 0.012, TB[2] + 0.022, TB[3] - 0.012), -0.056, -0.05, 0.0), "Glass", "L_Hand", 0.0)
glow_quad("tablet_glow", (TB[0] + 0.018, -0.0565, TB[2] + 0.03), (TB[1] - 0.018, -0.0565, TB[2] + 0.03), (TB[1] - 0.018, -0.0565, TB[3] - 0.018), (TB[0] + 0.018, -0.0565, TB[3] - 0.018), "L_Hand", 4, dim=1.25)
part("tablet_bumper", bm_prism(F_FRONT, rect(TB[0] - 0.004, TB[1] + 0.004, TB[2] - 0.004, TB[2] + 0.014), rect(TB[0] - 0.004, TB[1] + 0.004, TB[2] - 0.004, TB[2] + 0.014), -0.055, -0.021, 0.0), "Paint", "L_Hand", 0.003, 1)
for k, x in enumerate((0.385, 0.41, 0.435)):
    ball(f"tbtn_{k}", (x, -0.054, TB[2] + 0.012), 0.004, "Bare", "L_Hand", 6, 4)

# ================================================================= LEGS
for side, s in (("L", 1), ("R", -1)):
    X = lambda x: x * s
    ball(f"hipball_{side}", (X(0.17), 0.0, 0.47), 0.07, "Dark", f"{side}_Thigh", 12, 7)
    rod(f"thigh_{side}", (X(0.17), 0.0, 0.47), (X(0.185), -0.04, 0.28), 0.058, "Gun", f"{side}_Thigh", 12)
    rod(f"thighram_{side}", (X(0.24), 0.03, 0.45), (X(0.24), 0.0, 0.32), 0.017, "Chrome", f"{side}_Thigh", 8)
    rod(f"thighcyl_{side}", (X(0.24), 0.035, 0.47), (X(0.24), 0.02, 0.40), 0.024, "Dark", f"{side}_Thigh", 8)
    tp = [(-0.09, 0.44), (0.05, 0.44), (0.04, 0.32), (-0.08, 0.31)]
    part(f"thighplate_{side}", bm_prism(F_SIDE, tp, tp, X(0.12), X(0.12) + s * 0.0001, 0.0) if False else
         bm_prism(F_FRONT, [(X(0.11), 0.44), (X(0.255), 0.44), (X(0.25), 0.32), (X(0.125), 0.31)], [(X(0.11), 0.44), (X(0.255), 0.44), (X(0.25), 0.32), (X(0.125), 0.31)], -0.085, -0.05, 0.005), "SteelLt", f"{side}_Thigh", 0.004, 1)
    # knee: drum + yellow cap
    xcyl(f"knee_{side}", (0, -0.04, 0.28), 0.055, X(0.13) if s > 0 else X(0.24), X(0.24) if s > 0 else X(0.13), "Dark", f"{side}_Shin", 12)
    part(f"kneecap_{side}", bm_roundbox((X(0.13) if s > 0 else X(0.245), -0.125, 0.235), (X(0.245) if s > 0 else X(0.13), -0.06, 0.33), 0.022, 2), "Paint", f"{side}_Shin")
    # shin greave: tapered boot shell, wider at the ankle
    part(f"shin_{side}", bm_loft([se_ring(z, rx, ry, 16, 2.6, X(0.19), yc) for z, rx, ry, yc in
                                  ((0.27, 0.055, 0.055, -0.03), (0.25, 0.07, 0.07, -0.025), (0.15, 0.085, 0.085, -0.005), (0.12, 0.08, 0.08, 0.0))]), "Steel", f"{side}_Shin", 0.0)
    part(f"shinband_{side}", bm_loft([se_ring(z, rx, ry, 16, 2.6, X(0.19), yc) for z, rx, ry, yc in
                                      ((0.175, 0.086, 0.086, -0.01), (0.18, 0.091, 0.091, -0.01), (0.20, 0.088, 0.088, -0.015), (0.205, 0.083, 0.083, -0.015))]), "Paint", f"{side}_Shin", 0.0)
    ball(f"ankle_{side}", (X(0.19), 0.0, 0.105), 0.05, "Dark", f"{side}_Foot", 10, 6)
    # foot: big flat stomper with a rubber sole, a yellow toe cap with stripes and a heel spur
    fx0, fx1 = X(0.19) - 0.095, X(0.19) + 0.095
    part(f"foot_{side}", bm_roundbox((fx0, -0.20, 0.025), (fx1, 0.10, 0.10), 0.025, 2), "Gun", f"{side}_Foot")
    part(f"sole_{side}", bm_roundbox((fx0 - 0.005, -0.215, 0.0), (fx1 + 0.005, 0.11, 0.032), 0.01, 1), "Rubber", f"{side}_Foot")
    tc = part(f"toecap_{side}", bm_roundbox((fx0 + 0.004, -0.255, 0.02), (fx1 - 0.004, -0.13, 0.092), 0.03, 2), "Paint", f"{side}_Foot")
    part(f"toesole_{side}", bm_roundbox((fx0 + 0.0, -0.262, 0.0), (fx1 - 0.0, -0.12, 0.03), 0.012, 1), "Rubber", f"{side}_Foot")
    flat_stripes(f"toestr_{side}", (fx0 + 0.02, -0.2565, 0.035), (1, 0, 0), (0, 0, 1), (0, -1, 0), 0.15, 0.04, 3, f"{side}_Foot", 0.5, -0.004, 0.0025)
    part(f"heel_{side}", bm_roundbox((X(0.19) - 0.06, 0.08, 0.0), (X(0.19) + 0.06, 0.15, 0.06), 0.015, 1), "Dark", f"{side}_Foot")

# ---------------- work-order card, clipped on the barrel front-left (stowed)
mat("Paper", (0.62, 0.6, 0.52), 0.0, 0.75)
_c = se_pt(CARD_TH, 0.93, *prof(0.93)); rx_, ry_ = prof(0.93)
CN = Vector((_c.x / rx_ ** 2, _c.y / ry_ ** 2, 0)).normalized()          # outward normal (approx)
CT = Vector((0, 0, 1)).cross(CN).normalized()                              # card width axis
CC = _c + CN * 0.012                                                       # card centre
J["Card"] = (CC.copy(), CC + Vector((0, 0, 0.08)), None)
J["CardStow"] = (CC.copy(), CC + Vector((0, 0, 0.08)), "Chest")
J["Mark"] = (CC + Vector((0, 0, -0.025)) + CN * 0.0035, CC + Vector((0, 0, -0.025)) + CN * 0.0035 + Vector((0, 0, 0.03)), "Card")
CW, CH = 0.10, 0.135
def cbox(u0, u1, v0, v1, t0, t1):
    return bm_patch(lambda uu, v_, w_: CC + CT * (u0 + (u1 - u0) * uu) + Vector((0, 0, v0 + (v1 - v0) * v_)) + CN * (t1 if w_ else t0), 1)
for _cb in ("Card", "CardStow"):
    part(f"card_{_cb}", cbox(-CW / 2, CW / 2, -CH / 2, CH / 2, -0.002, 0.002), "Paper", _cb, 0.0)
    part(f"cardhead_{_cb}", cbox(-CW / 2 + 0.006, CW / 2 - 0.006, CH / 2 - 0.03, CH / 2 - 0.008, 0.0015, 0.0028), "Paint", _cb, 0.0)
    for k in range(4):
        v0 = CH / 2 - 0.045 - 0.014 * k
        part(f"card_line_{_cb}_{k}", cbox(-CW / 2 + 0.01, CW / 2 - (0.01 if k % 2 == 0 else 0.035), v0 - 0.004, v0, 0.0015, 0.0026), "Dark", _cb, 0.0)
MC = J["Mark"][0]
glow_quad("mark", MC - CT * 0.032 - Vector((0, 0, 0.013)), MC + CT * 0.032 - Vector((0, 0, 0.013)), MC + CT * 0.032 + Vector((0, 0, 0.013)), MC - CT * 0.032 + Vector((0, 0, 0.013)), "Mark", 4, facing=CN, dim=0.6)
# chest clip that holds the stowed card (stays on the chest)
part("cardclip", bm_patch(lambda uu, v_, w_: CC + CT * (-0.03 + 0.06 * uu) + Vector((0, 0, CH / 2 - 0.022 + 0.035 * v_)) + CN * ((0.0045 if w_ else -0.016)), 1), "Bare", "Chest", 0.0)

# ---------------- wear: chipped paint on the barrel, pauldron, forearm and toe caps
def blob(c, r_, rough, sub=1):
    bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=r_)
    rnd = random.Random(hash(tuple(round(x, 3) for x in c)) & 0xffff)
    for v_ in bm.verts: v_.co = v_.co * (1 + rough * (rnd.random() - 0.5)) + Vector(c)
    bm.verts.ensure_lookup_table(); return bm
OB = {o.name: o for o in PARTS}
for nm, c, rr in (("barrel", (0.23, -0.27, 0.99), 0.025), ("barrel", (-0.30, -0.19, 0.95), 0.02), ("barrel", (-0.12, -0.285, 1.06), 0.016),
                  ("paul_R", (-0.58, -0.05, 1.06), 0.022), ("farm_R", (-0.47, -0.125, 0.62), 0.02), ("toecap_L", (0.12, -0.25, 0.08), 0.02),
                  ("toecap_R", (-0.24, -0.25, 0.07), 0.018), ("head", (0.13, -0.24, 1.29), 0.015), ("kneecap_R", (-0.16, -0.125, 0.31), 0.016)):
    cut(OB[nm], blob(c, rr, 0.35), "Bare")

# ================================================================= finish: bevel, cuts, weighted normals, skin
total_parts = len(PARTS)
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
        is_round = o.data.materials[0].name in ("Rubber", "Chrome") or o.name.split("_")[0] in ("barrel", "tank", "shin", "paul", "hose", "sh", "ball")
        for e in bm.edges:
            e.smooth = is_round and not (len(e.link_faces) == 2 and e.calc_face_angle(0) > math.radians(70)) or \
                       not (len(e.link_faces) == 2 and e.calc_face_angle(0) > math.radians(50))
        bm.to_mesh(o.data); bm.free()
        wn = o.modifiers.new("wn", "WEIGHTED_NORMAL"); wn.mode = "FACE_AREA"; wn.weight = 50; wn.keep_sharp = True
        apply_mods(o)
    o.data.transform(o.matrix_world); o.matrix_world = Matrix.Identity(4)
    o.vertex_groups.new(name=P + o["bone"]).add(list(range(len(o.data.vertices))), 1.0, "REPLACE")

if os.environ.get("FLOAT"):
    from mathutils.bvhtree import BVHTree as _BT
    _T = {o.name: _BT.FromPolygons([v.co.copy() for v in o.data.vertices], [list(p.vertices) for p in o.data.polygons]) for o in PARTS}
    for o in PARTS:
        vs = [v.co for v in o.data.vertices]; hit = False
        for q in PARTS:
            if q is o: continue
            t = _T[q.name]
            if t.overlap(_T[o.name]) or any(t.find_nearest(c, 0.003)[0] is not None for c in vs): hit = True; break
        if not hit: print("FLOATING", o.name, o["bone"])
if os.environ.get("TRIS"):
    import re as _re
    from collections import Counter as _C
    _c = _C()
    for o in PARTS:
        o.data.calc_loop_triangles(); _c[_re.sub(r"(_[LR]|_-?1|_[0-9.\-]+|[0-9]+)$", "", _re.sub(r"_[LR]$", "", o.name))] += len(o.data.loop_triangles)
    for k, v in _c.most_common(45): print("TRI", v, k)
bpy.ops.object.select_all(action="DESELECT")
main = OB["barrel"]
with bpy.context.temp_override(active_object=main, selected_editable_objects=PARTS, selected_objects=PARTS):
    bpy.ops.object.join()
main.name = "MechanicDroid"; main.data.name = "MechanicDroid"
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

# ---------------------------------------------------------------- armature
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
