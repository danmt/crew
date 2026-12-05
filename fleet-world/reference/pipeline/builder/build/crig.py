# Codex builder spider: shared rig definition (rest skeleton, leg IK/FK, pose -> bone deltas).
# Exec'd by cbuild.py (mesh + armature) and canim.py (clips). Coordinates: Blender, front = -Y, left = +X.
import math
from mathutils import Vector, Matrix, Quaternion

UP = Vector((0, 0, 1))
C0_D = Vector((0, 0, 0.80))               # thorax centre in the hull design coordinates
BODY_Z = 0.45                             # tarantula stance: thorax centre this high (was 0.80)
C0 = Vector((0, 0, BODY_Z))               # body pivot in rest space
HIP_Y = [-0.155, -0.052, 0.052, 0.155]    # front -> back
YAW = [54, 19, -17, -47]                  # leg direction, degrees toward the front from lateral
REACH = [1.20, 1.10, 1.10, 1.22]          # rest foot distance from femur base (horizontal)
BS = 1.25                                 # hull scale about C0 (design coords are at 1.0)
HIP_X = 0.15 * BS
L0, L1 = 0.07, 0.56                       # coxa, femur
L2A, L2B = 0.56, 0.50                     # tibia, metatarsus (the extra joint)
KAPPA = math.radians(-28)                 # rest bend of the metatarsus against the tibia (down)
TAR = (0.13, -0.075)                       # tarsus vector in the leg plane (out, up)
L3 = math.hypot(*TAR)
SIDES = (("L", 1), ("R", -1))

def leg_name(i, side, seg): return f"Leg{i + 1}_{side}_{seg}"

def yaw_dir(i, s, extra=0.0):
    th = math.radians(YAW[i] + extra)
    return Vector((s * math.cos(th), -math.sin(th), 0.0))

def hip(i, s): return Vector((s * HIP_X, HIP_Y[i], C0.z))

def rest_foot(i, s):
    d = yaw_dir(i, s); f = hip(i, s) + d * (L0 + REACH[i]); f.z = 0.0; return f

def chord(k):
    """tibia+metatarsus as one rigid link at bend k: (length, angle offset of the chord from the tibia)"""
    cx, cz = L2A + L2B * math.cos(k), L2B * math.sin(k)
    return math.hypot(cx, cz), math.atan2(cz, cx)

def ik(i, s, foot, k=None, up=None):
    """rest-space foot -> leg state (d, a1, a2, k, a3): planar angles (radians) of femur, tibia, metatarsus bend, tarsus."""
    k = KAPPA if k is None else k
    LE, PHI = chord(k)
    h = hip(i, s); dh = Vector((foot.x - h.x, foot.y - h.y, 0))
    d = dh.normalized() if dh.length > 1e-6 else yaw_dir(i, s)
    p0 = h + d * L0
    if up is None: tr, tz = TAR
    else:                                  # keep the tarsus at its rest angle against the world floor, not the body
        hz = (d - up * d.dot(up)).normalized(); tv = hz * TAR[0] + up * TAR[1]
        tr, tz = tv.dot(d), tv.dot(UP); nrm = math.hypot(tr, tz) / L3; tr, tz = tr / nrm, tz / nrm
    ank = foot - d * tr - UP * tz
    v = ank - p0; r = v.dot(d); z = v.z
    dist = min(math.hypot(r, z), L1 + LE - 1e-4)
    base = math.atan2(z, r)
    cA = (L1 * L1 + dist * dist - LE * LE) / (2 * L1 * dist)
    a1 = base + math.acos(max(-1, min(1, cA)))
    kr, kz = L1 * math.cos(a1), L1 * math.sin(a1)
    a2 = math.atan2(z - kz, r - kr) - PHI
    a3 = math.atan2(tz, tr)
    return (d, a1, a2, k, a3)

def fk(i, s, st):
    d, a1, a2, k, a3 = st
    def dv(a): return d * math.cos(a) + UP * math.sin(a)
    h = hip(i, s); p0 = h + d * L0
    kn = p0 + dv(a1) * L1
    m = kn + dv(a2) * L2A
    a = m + dv(a2 + k) * L2B
    f = a + dv(a3) * L3
    return [h, p0, kn, m, a, f]

def blend_state(A, B, t):
    d = A[0].lerp(B[0], t).normalized()
    return (d,) + tuple(A[j] + (B[j] - A[j]) * t for j in (1, 2, 3, 4))

SEGS = ("Coxa", "Femur", "Tibia", "Metatarsus", "Tarsus")

# ---------------------------------------------------------------- non-leg bones (rest)
PALP = [Vector((0.075, -0.245, 0.665)), Vector((0.132, -0.37, 0.685)), Vector((0.112, -0.47, 0.575)), Vector((0.102, -0.51, 0.51))]
def mx(v, s): return Vector((v.x * s, v.y, v.z))
def sc(v): return C0 + (Vector(v) - C0_D) * BS
def unsc(v): return C0_D + (Vector(v) - C0) / BS
PALP_D = PALP; PALP = [sc(q) for q in PALP_D]
BONES = {}   # name -> (head, tail, parent)
def _b(n, h, t, p=None, s_=True): BONES[n] = ((sc(h), sc(t), p) if s_ else (Vector(h), Vector(t), p))
_b("Body", C0_D, C0_D + Vector((0, 0, 0.15)))
_b("Abdomen", (0, 0.13, 0.84), (0, 0.5, 0.9), "Body")
_b("Face", (0, -0.2, 0.70), (0, -0.31, 0.70), "Body")
_b("Rotor", (0, -0.26, 0.865), (0, -0.33, 0.865), "Body")
_b("CoreGlow", (0, -0.25, 0.865), (0, -0.3, 0.865), "Body")
_b("Eyes", (0, -0.27, 0.71), (0, -0.32, 0.71), "Face")
for sd, s in SIDES:
    _b(f"Fang_{sd}", (0.036 * s, -0.27, 0.625), (0.03 * s, -0.295, 0.52), "Face")
    _b(f"Palp1_{sd}", mx(PALP_D[0], s), mx(PALP_D[1], s), "Body")
    _b(f"Palp2_{sd}", mx(PALP_D[1], s), mx(PALP_D[2], s), f"Palp1_{sd}")
    _b(f"Palp3_{sd}", mx(PALP_D[2], s), mx(PALP_D[3], s), f"Palp2_{sd}")
_b("Spark", mx(PALP_D[3], -1) + Vector((0, -0.012, -0.02)), mx(PALP_D[3], -1) + Vector((0, -0.03, -0.04)), "Palp3_R")
REST_LEG = {}
for i in range(4):
    for sd, s in SIDES:
        st = ik(i, s, rest_foot(i, s)); REST_LEG[(i, sd)] = st
        pts = fk(i, s, st); par = "Body"
        for k, sg in enumerate(SEGS):
            n = leg_name(i, sd, sg); _b(n, pts[k], pts[k + 1], par, False); par = n

def leg_frame(a, b, n):
    z = (b - a).normalized(); x = (n - z * n.dot(z)).normalized(); y = z.cross(x)
    M = Matrix.Identity(3)
    for r in range(3): M[r][0], M[r][1], M[r][2] = x[r], y[r], z[r]
    return M

def leg_normal(d): return d.cross(UP).normalized()

def piv(p, R):
    """rotation R (3x3 or quaternion) about rest-space point p, as a 4x4"""
    R = R.to_matrix() if isinstance(R, Quaternion) else R
    return Matrix.Translation(p) @ R.to_4x4() @ Matrix.Translation(-p)

def rot(axis, deg): return Quaternion(Vector(axis).normalized(), math.radians(deg))

def pose_deltas(G, legs, extra):
    """G: 4x4 body transform (rest space -> posed). legs: {(i,sd): state}. extra: {bone: local 4x4 delta in
    rest space, applied after the parent's delta}. Returns {bone: D} with posed armature matrix = D @ rest."""
    D = {"Body": G}
    order = ["Abdomen", "Face", "Rotor", "CoreGlow", "Eyes", "Fang_L", "Fang_R", "Palp1_L", "Palp2_L", "Palp3_L", "Palp1_R", "Palp2_R", "Palp3_R", "Spark"]
    for n in order:
        D[n] = D[BONES[n][2]] @ extra.get(n, Matrix.Identity(4))
    Gr = G.to_3x3()
    for (i, sd), st in legs.items():
        s = 1 if sd == "L" else -1
        rp = fk(i, s, REST_LEG[(i, sd)]); pp = fk(i, s, st)
        nr = leg_normal(REST_LEG[(i, sd)][0]); npz = leg_normal(st[0])
        for k, sg in enumerate(SEGS):
            Fr = leg_frame(rp[k], rp[k + 1], nr); Fp = leg_frame(pp[k], pp[k + 1], npz)
            R = Fp @ Fr.transposed()
            D[leg_name(i, sd, sg)] = G @ Matrix.Translation(pp[k]) @ R.to_4x4() @ Matrix.Translation(-rp[k])
    return D
