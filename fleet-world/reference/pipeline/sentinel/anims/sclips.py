# ARGUS clips. Usage: bl.sh -b S/TAG.blend --python anims/sclips.py -- out.blend
# Pose = world rotation deltas D[bone] (about each bone's head, armature space) + Body translation T + per-bone scale S.
# Legs: planar 4-link IK in a vertical plane through the leg root, with a rest-shape prior, floor and skirt penalties.
import bpy, sys, os, math, json
import numpy as np
from mathutils import Vector as V, Quaternion as Q, Matrix as M

FPS = 30
PW = float(os.environ.get('PW', '40'))
WPRI = float(os.environ.get("WPRI", "3.0")); W3 = float(os.environ.get("W3", "8.0"))
arm = bpy.data.objects["Armature"]
BONES = arm.data.bones
NAMES = [b.name for b in BONES]
PARENT = {b.name: (b.parent.name if b.parent else None) for b in BONES}
RQ = {b.name: b.matrix_local.to_quaternion() for b in BONES}
HEAD = {b.name: b.head_local.copy() for b in BONES}
TAIL = {b.name: b.tail_local.copy() for b in BONES}
LEGI = json.loads(arm["legs"]); EYEI = json.loads(arm["eyes"])
ZUP = V((0, 0, 1))
EYEB = [b for b in NAMES if b.startswith("Eye")]
EYE_AZ = {b: math.atan2(HEAD[b].x, -HEAD[b].y) for b in EYEB}
EYE_UP = {b: HEAD[b].z for b in EYEB}
DEADB = ["Eye" + e[0][3:] for e in EYEI if e[4]]

def rad(d): return math.radians(d)
def smooth(t): t = min(1.0, max(0.0, t)); return t * t * (3 - 2 * t)
def smoother(t): t = min(1.0, max(0.0, t)); return t * t * t * (t * (6 * t - 15) + 10)
def lerp(a, b, t): return a + (b - a) * t
def win(t, a, b, c, d):
    if t < a or t > d: return 0.0
    if t < b: return smoother((t - a) / (b - a))
    if t <= c: return 1.0
    return 1.0 - smoother((t - c) / (d - c))
def eul(yaw=0.0, pitch=0.0, roll=0.0):
    """body rotation: yaw about Z (+ turns the face toward +X), pitch about X (+ leans the top forward, toward -Y), roll about Y."""
    return Q(ZUP, rad(-yaw)) @ Q(V((1, 0, 0)), rad(-pitch)) @ Q(V((0, 1, 0)), rad(roll))

def frame_mat(y, n):
    y = y.normalized(); n = (n - y * n.dot(y)).normalized(); z = n.cross(y)
    return M((n, y, z)).transposed()
def rot_frames(y0, n0, y1, n1):
    return (frame_mat(y1, n1) @ frame_mat(y0, n0).transposed()).to_quaternion()

class Pose:
    def __init__(self):
        self.D = {n: Q() for n in NAMES}; self.T = V((0, 0, 0)); self.S = {}; self.leg = {}
    def head(self, n):
        par = PARENT[n]
        if par is None: return HEAD[n] + (self.T if n == "Body" else V())
        base = self.head(par) + self.D[par] @ (HEAD[n] - HEAD[par])
        return base + (self.T if n == "Body" else V())
    def basis(self):
        out = {}
        for n in NAMES:
            par = PARENT[n]; Dp = self.D[par] if par else Q()
            out[n] = RQ[n].inverted() @ Dp.inverted() @ self.D[n] @ RQ[n]
        return out, RQ["Body"].inverted() @ self.T
    def body_set(self, T, D):
        self.T = V(T); self.D["Body"] = D.copy()
        for n in NAMES:
            if PARENT[n] == "Body": self.D[n] = D.copy()

# ---------------------------------------------------------------- legs
class Leg:
    def __init__(self, info):
        self.k = info["k"]; self.front = info["front"]; self.theta = info["theta"]
        self.b = [f"{info['name']}_{i}" for i in range(4)]
        self.rad = V((math.sin(self.theta), -math.cos(self.theta), 0))
        self.n0 = self.rad.cross(ZUP).normalized()
        self.y0 = [(TAIL[b] - HEAD[b]).normalized() for b in self.b]
        self.L = np.array([(TAIL[b] - HEAD[b]).length for b in self.b])
        self.phr = np.array([math.atan2(y.z, y.dot(self.rad)) for y in self.y0])
        tip = TAIL[self.b[3]]; ph = V(info["eff"])
        self.off = np.array([(ph - tip).dot(self.rad), ph.z - tip.z])
        self.rest_eff = ph.copy(); self.w3 = 25.0
        self.foot0 = V((ph.x, ph.y, 0.0)); self.effz = ph.z          # planted: effector (pad head) height
        self.r = np.array([0.062, 0.052, 0.042, 0.034]) * (0.9 if self.front else 1.0)
        self.phi = self.phr.copy()
    def chain2d(self, phi):
        pts = [np.zeros(2)]
        for i in range(4): pts.append(pts[-1] + self.L[i] * np.array([math.cos(phi[i]), math.sin(phi[i])]))
        a = phi[3] - self.phr[3]; c, s = math.cos(a), math.sin(a)
        eff = pts[4] + np.array([c * self.off[0] - s * self.off[1], s * self.off[0] + c * self.off[1]])
        return pts, eff
    def resid(self, phi, tgt, h, u, pose, wprior):
        pts, eff = self.chain2d(phi)
        r = [200 * (eff[0] - tgt[0]), 200 * (eff[1] - tgt[1]), wprior * (phi[0] - self.phr[0]) * 0.6]
        for i in range(1, 4): r.append(wprior * ((phi[i] - phi[i - 1]) - (self.phr[i] - self.phr[i - 1])))
        r.append(self.w3 * (phi[3] - self.phr[3]))      # last link holds its world angle: the pad stays flat
        Dinv = pose.D["Body"].inverted(); bh = HEAD["Body"] + pose.T
        samples = [(pts[1], 0), (pts[2], 1), (pts[3], 2), (pts[4], 3), ((pts[1] + pts[2]) / 2, 1), ((pts[2] + pts[3]) / 2, 2), ((pts[3] + pts[4]) / 2, 3), (pts[0] * 0.2 + pts[1] * 0.8, 0)]
        for p2, j in samples:
            P = h + u * p2[0] + ZUP * p2[1]
            zf = P.z - self.r[j] - 0.004
            r.append(PW * min(0.0, zf))
            Pb = Dinv @ (P - bh) + HEAD["Body"]
            rb = math.hypot(Pb.x, Pb.y)
            rr = self.r[j] * 0.86                                              # vertical half-thickness of the armour
            if 0.46 < rb < 0.515 and Pb.z + rr > 0.643:                       # the skirt plate band
                r.append(PW * max(rb - 0.515, 0.643 - rr - Pb.z))
            elif 0.3 < rb <= 0.46 and Pb.z + rr > 0.728:                      # up into the under-bell vault
                r.append(PW * (0.728 - rr - Pb.z))
            else: r.append(0.0)
        return np.array(r)
    def solve(self, pose, eff_world, wprior=WPRI, iters=30, w3=W3):
        self.w3 = w3
        h = pose.head(self.b[0]); d = eff_world - h
        hz = V((d.x, d.y, 0));
        u = hz.normalized() if hz.length > 1e-4 else self.rad
        tgt = np.array([hz.length, d.z])
        best = None
        for phi0 in (self.phi.copy(), self.phr.copy()):
            phi = phi0
            for it in range(iters):          # prioritised: the effector target first, the rest in its null space
                r0 = self.resid(phi, tgt, h, u, pose, wprior)
                J = np.zeros((len(r0), 4))
                for j in range(4):
                    p2 = phi.copy(); p2[j] += 1e-5; J[:, j] = (self.resid(p2, tgt, h, u, pose, wprior) - r0) / 1e-5
                Jt, et = J[:2] / 200, r0[:2] / 200; Js, es = J[2:], r0[2:]
                Jp = Jt.T @ np.linalg.inv(Jt @ Jt.T + 1e-6 * np.eye(2))
                d1 = Jp @ (-et); Nn = np.eye(4) - Jp @ Jt
                A = Js @ Nn
                d2 = np.linalg.solve(A.T @ A + 1e-3 * np.eye(4), A.T @ (-(es + Js @ d1)))
                dphi = d1 + Nn @ d2
                phi += np.clip(dphi, -0.25, 0.25)
                if np.abs(dphi).max() < 1e-6: break
            for it in range(6):              # polish: effector only
                _, eff = self.chain2d(phi); e = eff - tgt
                Jt = np.zeros((2, 4))
                for j in range(4):
                    p2 = phi.copy(); p2[j] += 1e-6; Jt[:, j] = (self.chain2d(p2)[1] - eff) / 1e-6
                phi += Jt.T @ np.linalg.solve(Jt @ Jt.T + 1e-9 * np.eye(2), -e)
            _, eff = self.chain2d(phi)
            cost = 1e4 * float(np.sum((eff - tgt) ** 2)) + float(np.sum(self.resid(phi, tgt, h, u, pose, wprior)[2:] ** 2))
            if best is None or cost < best[0] - 1e-9: best = (cost, phi.copy())
        phi = best[1]
        self.phi = phi
        pose.leg[self.k] = (phi.copy(), tgt.copy(), u.copy())
        pts, eff = self.chain2d(phi)
        self.err = math.hypot(eff[0] - tgt[0], eff[1] - tgt[1])
        rr = self.resid(phi, tgt, h, u, pose, 0.0)[7:]
        self.pen = -min(0.0, rr.min()) / PW
        self.apply(pose, phi, u)
        return self.err
    def polish(self, phi, tgt):
        phi = phi.copy()
        for it in range(8):
            _, eff = self.chain2d(phi); e = eff - tgt
            Jt = np.zeros((2, 4))
            for j in range(4):
                p2 = phi.copy(); p2[j] += 1e-6; Jt[:, j] = (self.chain2d(p2)[1] - eff) / 1e-6
            phi += Jt.T @ np.linalg.solve(Jt @ Jt.T + 1e-9 * np.eye(2), -e)
        return phi
    def apply(self, pose, phi, u):
        n1 = u.cross(ZUP).normalized()
        for i, b in enumerate(self.b):
            y1 = u * math.cos(phi[i]) + ZUP * math.sin(phi[i])
            pose.D[b] = rot_frames(self.y0[i], self.n0, y1, n1)
        return self.err
    def foot(self, plant):
        """effector world target for a planted foot at floor point `plant` (x, y)."""
        return V((plant[0], plant[1], self.effz))

LEGS = [Leg(i) for i in LEGI]
def reset_legs():
    for L in LEGS: L.phi = L.phr.copy()

def eyes_base(p, s=1.0):
    for b in EYEB:
        if b not in DEADB: p.S[b] = V((s, s, s))
    p.S["MainEye"] = V((1, 1, 1))
def blink(t, t0, dur=0.28):
    """1 -> 0.12 -> 1 around t0."""
    x = (t - t0) / dur
    if x < 0 or x > 1: return 1.0
    return 1.0 - 0.88 * math.sin(math.pi * x) ** 0.7

def plant_all(p, spread=1.0):
    for L in LEGS:
        f = L.foot0 * spread
        L.solve(p, L.foot(f))

# ---------------------------------------------------------------- clips: each returns (frames, fn(i) -> Pose, cyclic)
def Idle():
    N = 120; Tn = N / FPS; w = 2 * math.pi / Tn
    BL = [(EYEB[(7 * j + 3) % len(EYEB)], 0.35 + 0.53 * j) for j in range(7)]
    def fn(i):
        t = (i % N) / FPS; p = Pose()
        T = V((0.012 * math.sin(w * t), 0.009 * math.sin(2 * w * t), 0.008 * math.sin(2 * w * t + 1.0)))
        D = eul(yaw=2.5 * math.sin(w * t + 0.4), pitch=0.9 * math.sin(2 * w * t + 0.3), roll=1.3 * math.sin(w * t + 1.2))
        p.body_set(T, D)
        p.D["MainEye"] = D @ eul(yaw=7 * math.sin(w * t + 2.0), pitch=3 * math.sin(2 * w * t))
        eyes_base(p, 1.0)
        for b, t0 in BL:
            if b in p.S: p.S[b] = V([blink(t, t0)] * 3)
        me = 0.985 + 0.015 * math.sin(2 * w * t)
        p.S["MainEye"] = V((me, me, me))
        plant_all(p)
        return p
    return N + 1, fn, True

WALK_V = 0.45; WALK_T = 1.0; DUTY = 0.6
GROUP = {0: 0, 2: 0, 7: 0, 5: 0, 1: 1, 3: 1, 6: 1, 4: 1}
def Walk():
    N = int(round(WALK_T * FPS)); stride = WALK_V * WALK_T * DUTY
    def fn(i):
        t = (i % N) / FPS; ph = t / WALK_T; p = Pose()
        T = V((0.004 * math.sin(2 * math.pi * ph), 0.0, 0.012 * math.cos(4 * math.pi * ph) - 0.01))
        D = eul(pitch=3.0 + 0.6 * math.sin(4 * math.pi * ph), roll=1.2 * math.sin(2 * math.pi * ph), yaw=1.0 * math.sin(2 * math.pi * ph + 0.5))
        p.body_set(T, D)
        p.D["MainEye"] = D @ eul(pitch=-2.0)
        eyes_base(p, 1.0)
        for L in LEGS:
            q = (ph + 0.5 * GROUP[L.k]) % 1.0
            f0 = L.foot0 * 0.9
            if q < DUTY:      # stance: foot slides back (+Y) at the walk speed (root moves forward on the page)
                s = q / DUTY; dy = lerp(-stride / 2, stride / 2, s); lift = 0.0
            else:
                s = (q - DUTY) / (1 - DUTY); dy = lerp(stride / 2, -stride / 2, smoother(s)); lift = 0.085 * math.sin(math.pi * s) ** 0.8
            tgt = V((f0.x, f0.y + dy, L.effz + lift))
            L.solve(p, tgt)
        return p
    return N + 1, fn, True

RUN_V = 2.5; RUN_T = 0.2667; RUN_DUTY = 0.5
def Run():
    """fast scuttle, in place: stance feet slide back at exactly RUN_V (the page moves the root forward at RUN_V)."""
    N = int(round(RUN_T * FPS)); stride = RUN_V * RUN_T * RUN_DUTY
    def fn(i):
        t = (i % N) / FPS; ph = t / RUN_T; p = Pose()
        T = V((0.0, 0.0, -0.05 + 0.012 * math.cos(4 * math.pi * ph)))
        D = eul(pitch=4.5 + 0.8 * math.sin(4 * math.pi * ph + 0.6), roll=0.8 * math.sin(2 * math.pi * ph))
        p.body_set(T, D)
        p.D["MainEye"] = D @ eul(pitch=-4.0)
        eyes_base(p, 1.0)
        for L in LEGS:
            q = (ph + 0.5 * GROUP[L.k]) % 1.0; f0 = L.foot0 * 0.88
            if q < RUN_DUTY:
                s_ = q / RUN_DUTY; dy = lerp(-stride / 2, stride / 2, s_); lift = 0.0
            else:
                s_ = (q - RUN_DUTY) / (1 - RUN_DUTY); dy = lerp(stride / 2, -stride / 2, smooth(s_)); lift = 0.11 * math.sin(math.pi * s_) ** 0.7
            L.solve(p, V((f0.x, f0.y + dy, L.effz + lift)))
        return p
    return N + 1, fn, True

DISPLAY = 1.30      # Working: the evidence wall, a vertical plane this far ahead of the root (blender -Y)
def Working():
    N = 150; Tn = N / FPS; w = 2 * math.pi / Tn
    tapL = next(L for L in LEGS if L.k == 0)       # front leg on the droid's left (+X) points / taps
    def fn(i):
        t = (i % N) / FPS; p = Pose()
        lift = win(t, 1.5, 2.2, 3.4, 4.1)
        yaw = 11 * math.sin(w * t) + 4 * math.sin(2 * w * t + 0.7)
        T = V((-0.03 * lift + 0.01 * math.sin(w * t), -0.03 + 0.01 * math.sin(2 * w * t), -0.02 + 0.006 * math.sin(3 * w * t)))
        D = eul(yaw=yaw, pitch=6.5 + 2.0 * math.sin(2 * w * t + 1.3) + 1.5 * lift, roll=3.0 * math.sin(w * t + 0.9) - 2.5 * lift)
        p.body_set(T, D)
        focus = 0.5 + 0.5 * math.sin(7 * w * t)          # 1.4 Hz pulse
        narrow = 1.0 - 0.32 * win(t, 1.3, 1.9, 3.6, 4.3) - 0.12 * focus
        p.S["MainEye"] = V((1.0 + 0.05 * focus, 1.0, narrow))
        p.D["MainEye"] = D @ eul(yaw=0.5 * yaw * 0 + 6 * math.sin(w * t + 0.8), pitch=-3.0 + 2 * math.sin(2 * w * t))
        eyes_base(p, 0.8)
        for b in EYEB:            # scan wave: a crest sweeping across the bell, three passes per loop
            if b in DEADB: continue
            crest = -2.2 + 4.4 * ((t / 2.5) % 1.0)
            dd = (EYE_AZ[b] - crest + math.pi) % (2 * math.pi) - math.pi
            v = 0.78 + 0.42 * math.exp(-(dd / 0.28) ** 2)
            p.S[b] = V((v, v, v))
        for L in LEGS:
            if L is tapL and lift > 0:
                plant = L.foot(L.foot0)
                tap = 0.03 * (win(t, 2.35, 2.45, 2.5, 2.6) + win(t, 2.75, 2.85, 2.9, 3.0) + win(t, 3.15, 3.25, 3.3, 3.4))
                point = V((0.2, -0.82 - tap, 1.02))
                L.solve(p, plant.lerp(point, smoother(lift)), wprior=lerp(WPRI, 1.0, lift), w3=lerp(W3, 0.3, smooth(lift * 1.5)))
            else:
                L.solve(p, L.foot(L.foot0))
        return p
    return N + 1, fn, True

def Sleep():
    N = 120; Tn = N / FPS; w = 2 * math.pi / Tn
    def fn(i):
        t = (i % N) / FPS; p = Pose()
        T = V((0.0, 0.02, -0.30 + 0.005 * math.sin(w * t)))
        D = eul(pitch=4.0 + 0.4 * math.sin(w * t), roll=-2.0)
        p.body_set(T, D)
        p.D["MainEye"] = D @ eul(pitch=-8)
        eyes_base(p, 1.0)      # small eyes: the page dims them; only the master eye closes down
        p.S["MainEye"] = V((1.0, 1.0, 0.3 + 0.03 * math.sin(w * t)))
        for L in LEGS:
            L.solve(p, L.foot(L.foot0 * 1.16))
        return p
    return N + 1, fn, True

BODY_VERTS = None
def body_min_z(p):
    R = np.array(p.D["Body"].to_matrix()); bh = np.array(HEAD["Body"]); T = np.array(p.T)
    return ((BODY_VERTS - bh) @ R.T + bh + T)[:, 2].min()

def Death():
    N = 121
    rng = np.random.RandomState(7); jit = rng.randn(N, 3)
    def fn(i):
        t = i / FPS; p = Pose()
        shud = win(t, 0.0, 0.08, 0.45, 0.7)
        buck = smooth((t - 0.55) / 1.0)                      # legs give way
        fall = min(1.0, max(0.0, (t - 0.75) / 0.6)) ** 2      # hull drops, accelerating
        bounce = 0.03 * math.sin(math.pi * min(1, max(0, (t - 1.35) / 0.3))) * (t > 1.35)
        settle = smooth((t - 1.35) / 1.2)
        zt = lerp(0.0, -0.53, max(buck * 0.25, fall)) + bounce
        roll = 5.0 * smooth((t - 0.9) / 1.3) + shud * 2.0 * jit[i, 0]
        pitch = 4.0 * smooth((t - 1.0) / 1.4) - 3 * win(t, 0.5, 0.7, 0.8, 1.1) + shud * 1.5 * jit[i, 1]
        yaw = 6.0 * smooth((t - 0.6) / 2.0) + shud * 2.5 * jit[i, 2]
        D = eul(yaw=yaw, pitch=pitch, roll=roll)
        T = V((0.03 * buck, 0.02 * buck, zt))
        p.body_set(T, D)
        mz = body_min_z(p)
        if mz < 0.0: p.T.z -= mz
        p.D["MainEye"] = D @ eul(pitch=-10 * settle, yaw=15 * shud * math.sin(t * 40))
        eyes_base(p, 1.0)
        for j, b in enumerate(EYEB):
            if b in p.S and j % 4 == 1:
                fl = 1.0 - 0.5 * shud * (0.5 + 0.5 * math.sin(t * 37 + j * 2.1)) - 0.35 * win(t, 1.3 + 0.03 * j, 1.4 + 0.03 * j, 1.5 + 0.03 * j, 1.9 + 0.03 * j)
                p.S[b] = V([fl] * 3)
        p.S["MainEye"] = V((1.0, 1.0, lerp(1.0, 0.55, smooth((t - 1.2) / 1.0)) - 0.3 * shud * abs(math.sin(t * 23))))
        for L in LEGS:
            st = smooth((t - 0.6 - 0.04 * L.k) / 1.5)
            sag = 1.0 + 0.3 * st
            f = L.foot0 * sag
            L.solve(p, V((f.x, f.y, L.effz)), wprior=lerp(WPRI, 0.8, st), w3=lerp(W3, 1.5, st))
        return p
    return N, fn, False

# ---------------------------------------------------------------- bake
def bake(name, frames, fn, cyclic):
    if name in bpy.data.actions: bpy.data.actions.remove(bpy.data.actions[name])
    act = bpy.data.actions.new(name); act.use_fake_user = True
    rot = {n: [] for n in NAMES}; locs = []; scl = {}
    prev = {}; errs = []; pens = []
    reset_legs()
    fn(0)                                   # warm the leg solver
    poses = []
    for i in range(frames):
        p = fn(i); poses.append(p)
        pens.append(max(L.pen for L in LEGS))
    # temporal smoothing of the leg solutions (cyclic for loops), then re-polish every foot onto its target
    SIG = float(os.environ.get("IKSIG", "1.2"))
    ker = np.exp(-0.5 * (np.arange(-4, 5) / SIG) ** 2); ker /= ker.sum()
    for L in LEGS:
        ph = np.array([p.leg[L.k][0] for p in poses])
        n_ = frames - 1 if cyclic else frames
        base = ph[:n_]
        pad = np.concatenate([base[-4:], base, base[:4]]) if cyclic else np.concatenate([base[:1].repeat(4, 0), base, base[-1:].repeat(4, 0)])
        sm = np.array([(pad[i:i + 9] * ker[:, None]).sum(0) for i in range(n_)])
        if cyclic: sm = np.concatenate([sm, sm[:1]])
        for i, p in enumerate(poses):
            _, tgt, u = p.leg[L.k]
            phi = L.polish(sm[i], tgt); L.apply(p, phi, u)
            _, eff = L.chain2d(phi); p.leg[L.k] = (phi, tgt, u)
            errs.append(math.hypot(*(eff - tgt)))
    for p in poses:
        q, loc = p.basis()
        for n in NAMES:
            qq = q[n]
            if n in prev and prev[n].dot(qq) < 0: qq = -qq
            prev[n] = qq; rot[n].append(qq)
        locs.append(loc)
        for b in EYEB + ["MainEye"]:
            scl.setdefault(b, []).append(p.S.get(b, V((1, 1, 1))))
    def put(path, idx, grp, vals):
        fc = act.fcurves.new(path, index=idx, action_group=grp)
        fc.keyframe_points.add(len(vals))
        co = []
        for i, v in enumerate(vals): co += [i + 1, v]
        fc.keyframe_points.foreach_set("co", co)
        for kp in fc.keyframe_points: kp.interpolation = "LINEAR"
        fc.update()
    for n in NAMES:
        if n == "Root": continue
        for k in range(4): put(f'pose.bones["{n}"].rotation_quaternion', k, n, [qq[k] for qq in rot[n]])
    for k in range(3): put('pose.bones["Body"].location', k, "Body", [l[k] for l in locs])
    for b, vals in scl.items():
        for k in range(3): put(f'pose.bones["{b}"].scale', k, b, [v[k] for v in vals])
    act.frame_range = (1, frames); act.use_frame_range = True; act.use_cyclic = cyclic
    print("BAKED", name, frames, "maxIKerr %.4f" % max(errs), "max penalty depth %.4f" % max(pens))
    return act, poses

if __name__ == "__main__":
    me = bpy.data.objects["Sentinel"]
    gi = me.vertex_groups["Body"].index
    BODY_VERTS = np.array([tuple(v.co) for v in me.data.vertices if any(g.group == gi and g.weight > 0.5 for g in v.groups)])
    sc = bpy.context.scene; sc.render.fps = FPS
    arm.animation_data_create()
    for tr in list(arm.animation_data.nla_tracks): arm.animation_data.nla_tracks.remove(tr)
    arm.animation_data.action = None
    for a in list(bpy.data.actions): bpy.data.actions.remove(a)
    acts = []; ALLP = {}
    for name in os.environ.get("CLIPS", "Idle,Walk,Run,Working,Sleep,Death").split(","):
        frames, fn, cyc = globals()[name]()
        a, poses = bake(name, frames, fn, cyc); acts.append(a); ALLP[name] = poses
    for a in acts:
        tr = arm.animation_data.nla_tracks.new(); tr.name = a.name
        st = tr.strips.new(a.name, 1, a); st.name = a.name; tr.mute = True
    arm.animation_data.action = None
    sc.frame_start = 1; sc.frame_end = int(max(a.frame_range[1] for a in acts))
    out = sys.argv[sys.argv.index("--") + 1:][0]
    bpy.ops.wm.save_as_mainfile(filepath=out)
    print("SAVED", out)
