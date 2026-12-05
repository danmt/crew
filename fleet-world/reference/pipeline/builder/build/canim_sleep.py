# Procedural clips for the codex spider: Idle, Walk, Death, Working (+ optional PoseTest joint sweep).
# Usage: CB_DIR=<codex/build> bl.sh -b in.blend --python canim.py -- out.blend
# Every frame: body transform G + per-leg planar state (IK for planted feet, FK blends for curls)
# -> rest-space deltas D per bone -> pose basis = Rest_b^-1 D_parent^-1 D_b Rest_b, keyed on every frame.
import bpy, os, sys, math
from mathutils import Vector, Matrix, Quaternion, Euler
exec(open(os.path.join(os.environ["CB_DIR"], "crig.py")).read())
FPS = 30
arm = bpy.data.objects["Armature"]; ad = arm.animation_data_create()
for tr in list(ad.nla_tracks):
    if tr.name == "Sleep": ad.nla_tracks.remove(tr)
if "Sleep" in bpy.data.actions: bpy.data.actions.remove(bpy.data.actions["Sleep"])
REST = {b.name: b.matrix_local.copy() for b in arm.data.bones}
for pb in arm.pose.bones: pb.rotation_mode = "QUATERNION"

def sm(t): t = min(max(t, 0.0), 1.0); return t * t * (3 - 2 * t)
def win(t, a, b): return sm((t - a) / (b - a)) if b > a else float(t >= a)
def bump(t, a, b): return math.sin(math.pi * min(max((t - a) / (b - a), 0), 1))
def Gmat(pos, eul):
    return Matrix.Translation(pos) @ Euler([math.radians(e) for e in eul], "XYZ").to_matrix().to_4x4() @ Matrix.Translation(-C0)
def legs_ik(G, feet, kk=None):
    Gi = G.inverted(); kk = kk or {}; up = (Gi.to_3x3() @ UP).normalized()
    return {k: ik(k[0], 1 if k[1] == "L" else -1, Gi @ f, kk.get(k), up) for k, f in feet.items()}
REST_FEET = {(i, sd): rest_foot(i, 1 if sd == "L" else -1) for i in range(4) for sd, _ in SIDES}
ALL = list(REST_FEET.keys())

# hull points (rest space) used to keep the body above the floor
HULLPTS = [sc(p) for p in [Vector((x, y, z)) for x in (-0.2, 0, 0.2) for y in (-0.25, 0.0, 0.3, 0.6) for z in (0.62, 0.66)] + \
          [Vector((0, -0.29, 0.52)), Vector((0, 0.34, 0.65)), Vector((0, -0.06, 1.05)), Vector((0, 0.34, 1.11))]]
def ground_lift(G, legs):
    lo = min((G @ p).z for p in HULLPTS)
    for (i, sd), st in legs.items():
        for p in fk(i, 1 if sd == "L" else -1, st)[2:]:
            lo = min(lo, (G @ p).z - 0.012)
    return max(0.0, -lo)

def palp_pose(sd, a1, a2, a3, yaw=0.0):
    s = 1 if sd == "L" else -1; p = [mx(q, s) for q in PALP]
    return {f"Palp1_{sd}": piv(p[0], rot((0, 0, 1), yaw * s) @ rot((1, 0, 0), a1)),
            f"Palp2_{sd}": piv(p[1], rot((1, 0, 0), a2)),
            f"Palp3_{sd}": piv(p[2], rot((1, 0, 0), a3))}

def key_clip(name, nfr, fn, loop=True):
    act = bpy.data.actions.new(name); ad.action = act
    prev = {}
    for f in range(nfr + (1 if loop else 0)):
        t = f / FPS
        G, legs, extra = fn(t)
        D = pose_deltas(G, legs, extra)
        for pb in arm.pose.bones:
            n = pb.name; par = arm.data.bones[n].parent
            Dp = D[par.name] if par else Matrix.Identity(4)
            B = REST[n].inverted() @ Dp.inverted() @ D[n] @ REST[n]
            loc, q, sc = B.decompose()
            if n in prev and prev[n].dot(q) < 0: q = -q
            prev[n] = q
            pb.location = loc; pb.rotation_quaternion = q; pb.scale = sc
            pb.keyframe_insert("location", frame=f + 1); pb.keyframe_insert("rotation_quaternion", frame=f + 1)
            if n in ("Spark", "Eyes", "CoreGlow"): pb.keyframe_insert("scale", frame=f + 1)
    for fc in act.fcurves:
        for kp in fc.keyframe_points: kp.interpolation = "LINEAR"
    act.use_fake_user = True
    tr = ad.nla_tracks.new(); tr.name = name
    st = tr.strips.new(name, 1, act); st.name = name; tr.mute = True
    ad.action = None
    print("CLIP", name, nfr)

def base_extra(t, spin, fang=0.0, palps=None, spark=0.0):
    ex = {"Rotor": piv(BONES["Rotor"][0], rot((0, 1, 0), spin)),
          "Fang_L": piv(BONES["Fang_L"][0], rot((0, 1, 0), -fang) @ rot((1, 0, 0), fang * 0.4)),
          "Fang_R": piv(BONES["Fang_R"][0], rot((0, 1, 0), fang) @ rot((1, 0, 0), fang * 0.4))}
    for sd in ("L", "R"):
        ex.update(palp_pose(sd, *(palps[sd] if palps else (0, 0, 0))))
    hs = BONES["Spark"][0]
    ex["Spark"] = Matrix.Translation(hs) @ Matrix.Diagonal((spark, spark, spark, 1)) @ Matrix.Translation(-hs) if spark != 1 else Matrix.Identity(4)
    return ex

# ---------------------------------------------------------------- Idle (3 s loop): breathe, scan, one leg taps
def idle(t):
    ph = 2 * math.pi * t / 3.0
    pos = C0 + Vector((0.006 * math.sin(ph), 0, 0.012 * math.sin(ph) - 0.01))
    eul = (1.2 * math.sin(ph + 0.6), 0.8 * math.sin(ph), 4.0 * math.sin(ph) * (1 - 0.6 * bump(t, 1.2, 2.2)))
    G = Gmat(pos, eul)
    feet = dict(REST_FEET)
    tap = bump(t, 1.35, 1.95)
    feet[(0, "L")] = REST_FEET[(0, "L")] + Vector((0.0, -0.03 * tap, 0.09 * tap))
    lift2 = bump(t, 0.2, 0.55) * 0.5
    feet[(1, "R")] = REST_FEET[(1, "R")] + Vector((0, -0.015 * lift2, 0.05 * lift2))
    legs = legs_ik(G, feet)
    tw = 6 * bump(t, 0.6, 0.9) + 4 * bump(t, 2.3, 2.55)
    palps = {"L": (-8 + tw, 10 - tw, 6), "R": (-6 + 4 * math.sin(ph + 1), 8, 4 * math.sin(2 * ph))}
    ex = base_extra(t, -120 * t, 4 * bump(t, 2.2, 2.6), palps, 0.0)
    ex["Abdomen"] = piv(BONES["Abdomen"][0], rot((1, 0, 0), 2.0 * math.sin(ph - 0.8)) @ rot((0, 0, 1), 1.5 * math.sin(ph)))
    ex["Face"] = piv(BONES["Face"][0], rot((0, 0, 1), 5 * math.sin(ph * 2) * bump(t, 0.0, 1.5)))
    return G, legs, ex

# ---------------------------------------------------------------- Walk (1.0 s loop, in place): alternating tetrapod
STRIDE = 0.42; LIFT = 0.14; WT = 1.0
GROUP_A = {(0, "L"), (1, "R"), (2, "L"), (3, "R")}
def foot_cycle(u):
    """u in [0,1): stance first half (foot slides back +Y), swing second half"""
    if u < 0.5:
        k = u / 0.5; return Vector((0, -STRIDE / 2 + STRIDE * k, 0))
    k = (u - 0.5) / 0.5; e = sm(k)
    return Vector((0, STRIDE / 2 - STRIDE * e, LIFT * math.sin(math.pi * k)))
def walk(t):
    u = (t / WT) % 1.0
    pos = C0 + Vector((0, 0, 0.012 * math.cos(4 * math.pi * u) - 0.01))
    eul = (1.0 * math.sin(4 * math.pi * u), 1.6 * math.sin(2 * math.pi * u), 1.2 * math.sin(2 * math.pi * u + 0.5))
    G = Gmat(pos, eul)
    feet = {}
    for k in ALL:
        uu = (u + (0.0 if k in GROUP_A else 0.5)) % 1.0
        feet[k] = REST_FEET[k] + foot_cycle(uu)
    legs = legs_ik(G, feet)
    palps = {"L": (-14, 16, 8), "R": (-14, 16, 8)}
    ex = base_extra(t, -360 * t, 2 * math.sin(4 * math.pi * u), palps, 0.0)
    ex["Abdomen"] = piv(BONES["Abdomen"][0], rot((1, 0, 0), 1.8 * math.sin(4 * math.pi * u - 1.0)) @ rot((0, 0, 1), 2.5 * math.sin(2 * math.pi * u - 0.8)))
    return G, legs, ex

# ---------------------------------------------------------------- Working (3 s loop) at the standard station
# Station (shared by every droid): bench top z = 0.90, 0.60 deep, 1.20 wide. For the spider the bench front edge sits
# at y = BENCH_EDGE in front of its root. It rears up, plants both front feet on the bench top and works the piece at
# WORK with the gripper (left) and the torch (right), the palps solved onto the work point every frame.
BENCH_Z, BENCH_EDGE, BENCH_D = 0.90, float(os.environ.get('BENCH_EDGE', '-0.45')), 0.60
WORK = Vector((0.0, BENCH_EDGE - 0.14, BENCH_Z))
def palp_tip(G, sd, ang, pre=None):
    s = 1 if sd == "L" else -1; p = [mx(q, s) for q in PALP]
    yaw, a1, a2, a3 = ang
    D1 = G @ (pre if pre is not None else Matrix.Identity(4)) @ piv(p[0], rot((0, 0, 1), yaw * s) @ rot((1, 0, 0), a1))
    D2 = D1 @ piv(p[1], rot((1, 0, 0), a2)); D3 = D2 @ piv(p[2], rot((1, 0, 0), a3))
    return D3 @ p[3]
_PS = {}
def palp_ik(G, sd, target, a3_pref, key):
    """coordinate descent on (yaw, a1, a2, a3), warm-started from the last frame; a3 pulled toward a3_pref"""
    x = list(_PS.get(key, (0.0, -40.0, 40.0, a3_pref)))
    x0 = list(x)
    def cost(v): return (palp_tip(G, sd, v) - target).length ** 2 + 2e-6 * ((v[3] - a3_pref) ** 2 + v[0] ** 2) + 4e-6 * sum((v[j] - x0[j]) ** 2 for j in range(4))
    c = cost(x); step = 8.0
    while step > 0.02:
        moved = False
        for j in range(4):
            for sg in (1, -1):
                y = list(x); y[j] += sg * step; cy = cost(y)
                if cy < c: x, c, moved = y, cy, True
        if not moved: step *= 0.5
    _PS[key] = tuple(x); return tuple(x)
LAST = {}
def working(t):
    ph = 2 * math.pi * t / 3.0
    burst = max(win(t, 0.3, 0.4) * (1 - win(t, 1.3, 1.4)), win(t, 1.8, 1.9) * (1 - win(t, 2.7, 2.8)))
    look = bump(t, 1.35, 1.85)                       # pause between bursts: lean in and inspect
    pos = C0 + Vector((0.004 * math.sin(ph), RISE_Y - 0.02 * look, RISE + 0.006 * math.sin(2 * ph) - 0.015 * look))
    eul = (RISE_PITCH + 1.0 * math.sin(ph) - 3 * look, 0, 2.0 * math.sin(ph))
    G = Gmat(pos, eul)
    feet = dict(REST_FEET)
    shift = sm(bump(t, 1.25, 2.05))                 # left front foot re-grips the bench once per loop, slowly
    for sd, s in SIDES:
        feet[(0, sd)] = Vector((FRONT_X * s, BENCH_EDGE - FRONT_IN, BENCH_Z)) + Vector((0.0, 0.03 * shift, 0.04 * shift)) * (1 if sd == "L" else 0)
        feet[(1, sd)] = REST_FEET[(1, sd)] + Vector((0.06 * s, 0.24, 0))
        feet[(2, sd)] = REST_FEET[(2, sd)] + Vector((-0.08 * s, 0.10, 0))
        feet[(3, sd)] = REST_FEET[(3, sd)] + Vector((-0.05 * s, 0.12, 0))
    LAST.update(pos=pos, eul=eul, feet=dict(feet))
    legs = legs_ik(G, feet, {(0, 'L'): math.radians(FRONT_K), (0, 'R'): math.radians(FRONT_K)})
    jit = math.sin(37 * t) * 0.5 + math.sin(23 * t + 1) * 0.5
    # torch tip traces a short seam along x during bursts; the gripper holds the piece just left of it
    seam = 0.03 * math.sin(math.pi * (t % 1.5) / 1.5 * 2 - math.pi / 2)
    tgtR = WORK + Vector((-0.02 + seam * burst + 0.002 * jit * burst, 0.0, 0.035 + 0.025 * (1 - burst) + 0.003 * jit * burst))
    tgtL = WORK + Vector((0.075, 0.01, 0.03 + 0.004 * math.sin(ph)))
    palps = {"L": palp_ik(G, "L", tgtL, 10.0, "L"), "R": palp_ik(G, "R", tgtR, 20.0, "R")}
    LAST.update(palps=palps, tgt={"L": tgtL, "R": tgtR})
    ex = base_extra(t, -720 * t, 3 * bump(t, 1.4, 1.8), None, 0.0)
    for sd in ("L", "R"):
        ex.update(palp_pose(sd, palps[sd][1], palps[sd][2], palps[sd][3], palps[sd][0]))
    sp = burst * (0.75 + 0.5 * abs(math.sin(53 * t)))
    hs = BONES["Spark"][0]
    ex["Spark"] = Matrix.Translation(hs) @ Matrix.Diagonal((max(sp, 0.001),) * 3 + (1,)) @ Matrix.Translation(-hs)
    ex["Face"] = piv(BONES["Face"][0], rot((1, 0, 0), FACE_DOWN - 6 * look) @ rot((0, 0, 1), -4 + 2 * math.sin(ph)))
    ex["Abdomen"] = piv(BONES["Abdomen"][0], rot((1, 0, 0), ABD_DROOP + 1.5 * math.sin(ph)))
    return G, legs, ex
E_ = os.environ.get
RISE, RISE_Y, FRONT_X, FRONT_IN = float(E_("RISE", "0.33")), float(E_("RISE_Y", "0.02")), float(E_("FRONT_X", "0.5")), float(E_("FRONT_IN", "0.48"))
FRONT_K = float(E_("FRONT_K", "-55"))
RISE_PITCH = float(os.environ.get("RISE_PITCH", "-34")); FACE_DOWN = float(os.environ.get("FACE_DOWN", "16")); ABD_DROOP = float(os.environ.get("ABD_DROOP", "12"))

# ---------------------------------------------------------------- Death (3.5 s, one shot): jolt, buckle, legs fold over the back
CURL = {}
for i in range(4):
    for sd, s in SIDES:
        st = REST_LEG[(i, sd)]; v = (i * 7 + (3 if s > 0 else 0)) % 5 - 2
        front = 1.0 if i == 0 else 0.0
        CURL[(i, sd)] = (st[0], math.radians(30 + 3 * v + 14 * front), math.radians(-14 + 3 * v - 16 * front), math.radians(-62 - 12 * front), math.radians(-128 - 30 * front))
def death(t):
    jolt = bump(t, 0.0, 0.35)
    buck = win(t, 0.3, 1.0)                    # legs give, feet skid outward, body sinks
    land = win(t, 0.8, 1.45)                   # legs go slack, belly hits the floor
    tw = bump(t, 2.0, 2.3) - 0.6 * bump(t, 2.55, 2.8)
    z = C0.z + 0.03 * jolt - 0.08 * buck - 0.35 * land
    eul = (6 * jolt - 7 * land, -7 * buck + 3 * land, 5 * buck)
    G = Gmat(Vector((0.02 * buck, 0.03 * buck, z)), eul)
    feet = {k: REST_FEET[k] + Vector((REST_FEET[k].x * 0.22 * buck, (REST_FEET[k].y) * 0.22 * buck, 0)) for k in ALL}
    legs_p = legs_ik(G, feet)
    legs = {}
    for k in ALL:
        c = CURL[k]; w = 1.0 if k in ((1, "L"), (2, "R"), (0, "R")) else 0.3
        c = (c[0], c[1] + math.radians(6) * tw * w, c[2] - math.radians(6) * tw * w, c[3] - math.radians(10) * tw * w, c[4] - math.radians(25) * tw * w)
        legs[k] = blend_state(legs_p[k], c, land)
    G = Matrix.Translation((0, 0, ground_lift(G, legs))) @ G
    spin = -360 * t * (1 - win(t, 0.0, 1.6)) - 120 * win(t, 0.0, 1.6)
    palps = {"L": (-10 + 40 * land, 10 + 50 * land, 30 * land), "R": (-10 + 36 * land, 14 + 54 * land, 34 * land)}
    ex = base_extra(t, spin, 14 * jolt + 10 * land, palps, 0.0)
    ex["Abdomen"] = piv(BONES["Abdomen"][0], rot((1, 0, 0), 8 * jolt - 7 * land) @ rot((0, 1, 0), 4 * land))
    ex["Face"] = piv(BONES["Face"][0], rot((1, 0, 0), 10 * jolt - 10 * land))
    fl = 1.0 if (t < 0.95 or 1.08 < t < 1.2 or 1.3 < t < 1.36) else 0.55       # power flickers, then dies
    dim = max(0.42, 1 - 0.58 * win(t, 1.4, 2.0)) * (fl if t < 1.4 else 1.0)
    for bn in ("Eyes", "CoreGlow"):
        hb = BONES[bn][0]; ex[bn] = Matrix.Translation(hb) @ Matrix.Diagonal((dim, dim, dim, 1)) @ Matrix.Translation(-hb)
    return G, legs, ex


# ---------------------------------------------------------------- ClimbUp / ClimbDown (root stays on the work mark)
# ClimbUp starts exactly on Idle frame 0 shifted APPROACH m back (the approach mark) and ends exactly on Working frame 0.
# Legs step in the two tetrapod groups (two floor steps each), then the front pair swings up over the bench edge and
# plants on the bench while the body rears up. ClimbDown plays the same motion backwards.

def palp_pts(G, sd, ang):
    s = 1 if sd == "L" else -1; p = [mx(q, s) for q in PALP]
    yaw, a1, a2, a3 = ang
    D1 = G @ piv(p[0], rot((0, 0, 1), yaw * s) @ rot((1, 0, 0), a1))
    D2 = D1 @ piv(p[1], rot((1, 0, 0), a2)); D3 = D2 @ piv(p[2], rot((1, 0, 0), a3))
    return [D1 @ p[1], D2 @ p[1].lerp(p[2], 0.5), D2 @ p[2], D3 @ p[2].lerp(p[3], 0.5), D3 @ p[3], D3 @ (p[3] + (p[3] - p[2]) * 0.4)]
def _inside(q, m=0.03):
    return abs(q.x) < 0.6 + m and BENCH_EDGE - BENCH_D - m < q.y < BENCH_EDGE + m and q.z < BENCH_Z + 0.012
_CL = {}
def palp_clear(G, sd, ang, key):
    """smallest upper-palp rotation (2.5 deg steps, one fixed direction per palp) keeping the palp 3 cm off the bench
    and off the floor"""
    bad = lambda d: any(_inside(q) or q.z < 0.03 for q in palp_pts(G, sd, (ang[0], ang[1] + d, ang[2], ang[3])))
    if not bad(0.0): return 0.0
    sgs = (_CL[key],) if key in _CL else (-1, 1)
    for k in range(1, 37):
        for sg in sgs:
            if not bad(sg * 2.5 * k): _CL[key] = sg; return sg * 2.5 * k
    return 0.0

APPROACH = 0.80; CLIMB_T = 3.2; TUCK = float(os.environ.get('TUCK', '45'))
def _qlerp(A, B, t):
    la, qa, _ = A.decompose(); lb, qb, _ = B.decompose()
    return Matrix.Translation(la.lerp(lb, t)) @ qa.slerp(qb, t).to_matrix().to_4x4()
def climb(t, raw=False):
    u = min(max(t / CLIMB_T, 0.0), 1.0)
    keep = {k: v for k, v in _PS.items() if k.startswith("c")}
    _PS.clear(); w_G, w_legs, w_ex = working(0.0); W = dict(LAST); _PS.clear(); _PS.update(keep)
    i_G, i_legs, i_ex = idle(0.0)
    back = Vector((0, APPROACH, 0))
    i_pos = C0 + Vector((0, 0, -0.01)) + back; i_eul = (1.2 * math.sin(0.6), 0.0, 0.0)
    # body: walk forward (0.05-0.62), rear up (0.5-0.92)
    ru = sm((u - 0.42) / 0.36)
    fw = 0.85 * sm((u - 0.05) / 0.5) + 0.15 * sm((u - 0.74) / 0.2)       # rear up behind the edge, then lean in
    pos = Vector((i_pos.x, i_pos.y + (W["pos"].y - i_pos.y) * fw, i_pos.z + (W["pos"].z - i_pos.z) * ru))
    pos.z += 0.012 * math.sin(math.pi * 4 * min(fw, 1.0)) * (1 - ru)            # small bob per step
    eul = tuple(i_eul[j] + (W["eul"][j] - i_eul[j]) * (ru if j == 0 else fw) for j in range(3))
    G = Gmat(pos, eul)
    feet = {}; kk = {}
    for k in ALL:
        f0 = REST_FEET[k] + back; f1 = W["feet"][k]
        if k[0] == 0:                              # front legs: one floor step, then up and over the bench edge
            sd = k[1]; off = 0.0 if k in GROUP_A else 0.08
            mid = REST_FEET[k] + back * 0.45 + Vector((0.28 if sd == 'L' else -0.28, 0.0, 0.0))
            a = sm((u - 0.08 - off) / 0.16)
            v = min(max((u - 0.48 - off * 0.6) / 0.30, 0.0), 1.0)      # 0..1 over the bench move
            up_ = sm(v / 0.3); across = sm((v - 0.25) / 0.5); down = sm((v - 0.72) / 0.28)
            p = f0.lerp(mid, a)
            p = Vector((p.x + (f1.x - p.x) * across, p.y + (f1.y - p.y) * across, 0.0))
            p.z = (0.10 * math.sin(math.pi * min(max((u - 0.08 - off) / 0.16, 0), 1))
                   + up_ * (1 - down) * (BENCH_Z + 0.22) + down * f1.z)
            b = across
            feet[k] = p; kk[k] = KAPPA + (math.radians(FRONT_K) - KAPPA) * b
        else:                                       # two floor steps per leg, groups alternate
            off = 0.0 if k in GROUP_A else 0.13
            s1 = sm((u - 0.06 - off) / 0.13); s2 = sm((u - 0.32 - off) / 0.13)
            midp = f0.lerp(f1, 0.5)
            p = f0.lerp(midp, s1).lerp(f1, s2)
            lift = 0.12 * (math.sin(math.pi * min(max((u - 0.06 - off) / 0.13, 0), 1)) + math.sin(math.pi * min(max((u - 0.32 - off) / 0.13, 0), 1)))
            feet[k] = p + Vector((0, 0, lift))
    legs = legs_ik(G, feet, kk)
    # palps, face, abdomen: blend from the idle frame to the working frame late in the climb
    pb = sm((u - 0.62) / 0.38)
    ip = {"L": (0.0, -8.0, 10.0, 6.0), "R": (0.0, -6 + 4 * math.sin(1.0), 8.0, 0.0)}
    ex = base_extra(t, -120 * t - 300 * t * u, 0.0, None, 0.0)
    for sd in ("L", "R"):                                # tool tips follow a planned path: hang -> above the work -> onto it
        tip0 = palp_tip(G, sd, ip[sd]); safe = W["tgt"][sd] + Vector((0, 0.12, 0.28))
        w1 = sm((u - 0.36) / 0.26); w2 = sm((u - 0.80) / 0.17)
        tg = tip0.lerp(safe, w1).lerp(W["tgt"][sd], w2)
        if u < 1e-6 or ("c" + sd) not in _PS: _PS["c" + sd] = ip[sd]
        a = palp_ik(G, sd, tg, 10.0 if sd == "L" else 20.0, "c" + sd) if w1 > 0 else ip[sd]
        if w1 <= 0: _PS["c" + sd] = ip[sd]
        a = tuple(ip[sd][j] + (a[j] - ip[sd][j]) * sm(w1 * 4) for j in range(4))
        e = sm((u - 0.97) / 0.03); a = tuple(a[j] + (W["palps"][sd][j] - a[j]) * e for j in range(4))
        if raw: RAWA.setdefault(sd, []).append(a)
        else: a = palp_path(sd, t)
        ex.update(palp_pose(sd, a[1], a[2], a[3], a[0]))
    for bn in ("Face", "Abdomen"):
        ex[bn] = _qlerp(i_ex.get(bn, Matrix.Identity(4)), w_ex[bn], sm((u - 0.45) / 0.5))
    hs = BONES["Spark"][0]; ex["Spark"] = Matrix.Translation(hs) @ Matrix.Diagonal((0.001,) * 3 + (1,)) @ Matrix.Translation(-hs)
    return G, legs, ex
RAWCL, CLR = {}, {}
RAWA, SA = {}, {}
def palp_path(sd, t):
    """palp angles along the climb, solved once for every frame, then smoothed (ends pinned to Idle / Working)"""
    if not SA:
        n = int(CLIMB_T * FPS) + 1; _PS.pop("cL", None); _PS.pop("cR", None)
        for f in range(n): climb(f / FPS, raw=True)
        for k, r in RAWA.items():
            out = []
            for i in range(n):
                S = min(7, i, n - 1 - i); win_ = r[i - S:i + S + 1]
                out.append(tuple(sum(v[j] for v in win_) / len(win_) for j in range(4)))
            SA[k] = out
    c = SA[sd]; x = min(max(t * FPS, 0), len(c) - 1); i = int(x); j = min(i + 1, len(c) - 1)
    return tuple(c[i][q] + (c[j][q] - c[i][q]) * (x - i) for q in range(4))
def clear_curve(sd, t):
    if not CLR:
        n = int(CLIMB_T * FPS) + 1
        for f in range(n): climb(f / FPS, raw=True)
        for k, r in RAWCL.items():
            R = 10; dil = [max(r[max(0, i - R):i + R + 1], key=abs) for i in range(n)]
            S = 8; CLR[k] = [sum(dil[max(0, i - S):i + S + 1]) / len(dil[max(0, i - S):i + S + 1]) for i in range(n)]
            if os.environ.get('DEBUGCL'): print('RAWCL', k, [round(x) for x in r]); print('CLR', k, [round(x) for x in CLR[k]])
    c = CLR[sd]; x = min(max(t * FPS, 0), len(c) - 1); i = int(x); j = min(i + 1, len(c) - 1)
    return c[i] + (c[j] - c[i]) * (x - i)
def climb_down(t): return climb(CLIMB_T - t)

# ---------------------------------------------------------------- Sleep (4 s loop): crouched low, feet splayed, slow breathing, eyes dim
def sleep(t):
    ph = 2 * math.pi * t / 4.0; br = math.sin(ph)
    G = Gmat(Vector((0, 0.02, C0.z - 0.27 + 0.012 * br)), (-4 + 0.8 * br, 0, 0))
    feet = {k: REST_FEET[k] + Vector((REST_FEET[k].x * 0.2, REST_FEET[k].y * 0.12, 0)) for k in ALL}
    legs = legs_ik(G, feet)
    G = Matrix.Translation((0, 0, ground_lift(G, legs))) @ G
    palps = {"L": (22, 44, 26), "R": (20, 46, 28)}
    ex = base_extra(t, -90 * t, 6.0, palps, 0.0)
    ex["Abdomen"] = piv(BONES["Abdomen"][0], rot((1, 0, 0), -5 + 2.5 * br))
    ex["Face"] = piv(BONES["Face"][0], rot((1, 0, 0), -9 + 1.5 * br))
    dim = 0.45 + 0.08 * br
    for bn in ("Eyes", "CoreGlow"):
        hb = BONES[bn][0]; ex[bn] = Matrix.Translation(hb) @ Matrix.Diagonal((dim, dim, dim, 1)) @ Matrix.Translation(-hb)
    return G, legs, ex
key_clip("Sleep", 120, sleep)

if os.environ.get("POSETEST"):
    import json
    specs = json.loads(os.environ["POSETEST"])          # [{"bone": ..., "axis": [x,y,z], "deg": a}, ...] one per frame
    act = bpy.data.actions.new("PoseTest"); ad.action = act
    for f, sp in enumerate(specs):
        for pb in arm.pose.bones:
            q = Quaternion((1, 0, 0, 0))
            if pb.name == sp["bone"]:
                q = Quaternion(Vector(sp["axis"]).normalized(), math.radians(sp["deg"]))
            pb.rotation_quaternion = q; pb.location = (0, 0, 0)
            pb.keyframe_insert("rotation_quaternion", frame=f + 1)
    tr = ad.nla_tracks.new(); tr.name = "PoseTest"; st = tr.strips.new("PoseTest", 1, act); tr.mute = True; ad.action = None
bpy.context.scene.render.fps = FPS
out = sys.argv[sys.argv.index("--") + 1:][0]
bpy.ops.wm.save_as_mainfile(filepath=out); print("SAVED", out)
