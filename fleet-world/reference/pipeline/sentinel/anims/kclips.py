# Hunter-seeker squid clips. Usage: bl.sh -b S/TAG.blend --python anims/kclips.py -- out.blend
# Pose = world rotation deltas D[bone] + Body translation T + per-bone scale S (eyes).
# Whips: 5-bone chains, local params (a_i about bone X = curl up/down, b_i about bone Z = sideways). Each frame a whip is
# solved by damped Gauss-Newton: stay near a procedural prior, optional tip target, keep out of the skull/hub (BVH),
# keep above the floor (or lie on it). Then temporal smoothing.
import bpy, sys, os, math, json
import numpy as np
from mathutils import Vector as V, Quaternion as Q, Matrix as M
from mathutils.bvhtree import BVHTree

FPS = 30
arm = bpy.data.objects["Armature"]
BONES = arm.data.bones
NAMES = [b.name for b in BONES]
PARENT = {b.name: (b.parent.name if b.parent else None) for b in BONES}
RQ = {b.name: b.matrix_local.to_quaternion() for b in BONES}
HEAD = {b.name: b.head_local.copy() for b in BONES}
TAIL = {b.name: b.tail_local.copy() for b in BONES}
WI = json.loads(arm["whips"]); EI = json.loads(arm["eyes"])
ZUP = V((0, 0, 1)); BH = HEAD["Body"]
EYEB = [e[0] for e in EI if not e[4] and e[0] != "MainEye"]
LAMPS = [b.name for b in BONES if b.name.startswith("Tip") or b.name == "Belly"]
EYE_X = {e[0]: e[1] for e in EI}; EYE_Y = {e[0]: e[2] for e in EI}
NB = 5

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
    """yaw about Z (+ turns the face toward +X), pitch about X (+ tips the face down / leans forward), roll about Y."""
    return Q(ZUP, rad(-yaw)) @ Q(V((1, 0, 0)), rad(-pitch)) @ Q(V((0, 1, 0)), rad(roll))

class Pose:
    def __init__(self):
        self.D = {n: Q() for n in NAMES}; self.T = V((0, 0, 0)); self.S = {}; self.wp = {}
    def body_set(self, T, D):
        self.T = V(T); self.D["Body"] = D.copy()
        for n in NAMES:
            if PARENT[n] == "Body": self.D[n] = D.copy()
    def bodyp(self, p):        # rest point on the body -> world
        return self.D["Body"] @ (V(p) - BH) + BH + self.T
    def basis(self):
        out = {}
        for n in NAMES:
            par = PARENT[n]; Dp = self.D[par] if par else Q()
            Dn = Dp if n in LAMPS else self.D[n]           # lamp bones ride their parent
            out[n] = RQ[n].inverted() @ Dp.inverted() @ Dn @ RQ[n]
        return out, RQ["Body"].inverted() @ self.T

# ---------------------------------------------------------------- collision: skull + hub as a BVH in body rest space
_me = bpy.data.objects["Sentinel"]
_gi = _me.vertex_groups["Body"].index
_bv = [v for v in _me.data.vertices if v.index < arm["core_nv"]]   # closed core hull only (plates are open shells)
_idx = {v.index: i for i, v in enumerate(_bv)}
_polys = [[_idx[i] for i in p.vertices] for p in _me.data.polygons if all(i in _idx for i in p.vertices)]
BVH = BVHTree.FromPolygons([v.co.copy() for v in _bv], _polys)
BODY_VERTS = np.array([tuple(v.co) for v in _me.data.vertices if any(g.group == _gi and g.weight > 0.5 for g in v.groups)])
def body_min_z(p):
    R = np.array(p.D["Body"].to_matrix()); bh = np.array(BH)
    return ((BODY_VERTS - bh) @ R.T + bh + np.array(p.T))[:, 2].min()
def inside_depth(pw, p, clear):
    """signed clearance of world point pw from the body surface (negative = inside or closer than `clear`)."""
    pb = p.D["Body"].inverted() @ (pw - BH - p.T) + BH
    loc, nrm, idx, dist = BVH.find_nearest(pb, 0.4)
    if loc is None: return 1.0
    s = dist if (pb - loc).dot(nrm) >= 0 else -dist
    return s - clear

# ---------------------------------------------------------------- arms (5-bone chains; a = curl up/down about bone X, b = sideways about bone Z)
class Whip:
    def __init__(self, info):
        self.k = info["k"]; self.az = info["az"]; self.front = info["front"]
        self.b = [f"{info['name']}_{i}" for i in range(NB)]
        self.R0 = RQ[self.b[0]]
        self.L = [(TAIL[b] - HEAD[b]).length for b in self.b]
        self.root = HEAD[self.b[0]].copy()
        r0, r1 = info["r0"], info["r1"]
        self.r = [r1 + (r0 - r1) * (1 - (i + 0.5) / NB) ** 0.95 for i in range(NB)]
        self.tipoff = info["tipoff"]
        self.x = np.zeros(2 * NB)
    def fk(self, p, x):
        Qa = p.D["Body"] @ self.R0; pts = [p.bodyp(self.root)]; Ds = []
        for i in range(NB):
            Qa = Qa @ Q(V((1, 0, 0)), x[2 * i]) @ Q(V((0, 0, 1)), x[2 * i + 1])
            Ds.append(Qa); pts.append(pts[-1] + Qa @ V((0, self.L[i], 0)))
        return pts, Ds
    def tipclaw(self, pts, Ds): return pts[-1] + Ds[-1] @ V((0, self.tipoff, 0))
    def resid(self, p, x, prior, wp, tgt, wt, floor_lie, skull=True):
        pts, Ds = self.fk(p, x)
        r = list(wp * (x - prior))
        if tgt is not None:
            e = self.tipclaw(pts, Ds) - tgt; r += [wt * e.x, wt * e.y, wt * e.z]
        for i in range(1, NB + 1):
            for f in (0.5, 1.0):
                q = pts[i - 1].lerp(pts[i], f); ri = self.r[i - 1]
                r.append(60 * min(0.0, q.z - ri - 0.016))
                if floor_lie is not None and i >= floor_lie: r.append(6 * (q.z - ri - 0.016))
                if skull and (i > 1 or f > 0.6) and i <= 4: r.append(30 * min(0.0, inside_depth(q, p, ri + 0.015)))
        ct = self.tipclaw(pts, Ds); r.append(60 * min(0.0, ct.z - 0.03))
        return np.array(r)
    def solve(self, p, prior, wp=1.0, tgt=None, wt=40.0, floor_lie=None, iters=8, skull=True):
        x = self.x.copy(); lam = 1e-2
        r0 = self.resid(p, x, prior, wp, tgt, wt, floor_lie, skull); c0 = float(r0 @ r0)
        for it in range(iters):
            J = np.zeros((len(r0), len(x)))
            for j in range(len(x)):
                x2 = x.copy(); x2[j] += 1e-4; J[:, j] = (self.resid(p, x2, prior, wp, tgt, wt, floor_lie, skull) - r0) / 1e-4
            JJ = J.T @ J; g = J.T @ r0; ok = False
            for _ in range(6):         # Levenberg-Marquardt: only accept steps that lower the cost
                dx = np.clip(np.linalg.solve(JJ + lam * (np.eye(len(x)) + np.diag(np.diag(JJ))), -g), -0.3, 0.3)
                r1 = self.resid(p, x + dx, prior, wp, tgt, wt, floor_lie, skull); c1 = float(r1 @ r1)
                if c1 < c0: x = x + dx; r0, c0 = r1, c1; lam = max(lam * 0.3, 1e-4); ok = True; break
                lam *= 8
            if not ok or np.abs(dx).max() < 1e-4: break
        self.x = x
        p.wp[self.k] = (x.copy(), prior.copy(), wp, tgt, wt, floor_lie, skull)
        self.apply(p, x)
    def apply(self, p, x):
        _, Ds = self.fk(p, x)
        for i, b in enumerate(self.b): p.D[b] = Ds[i] @ self.R0.inverted()

WH = [Whip(i) for i in WI]
ARML = WH[0]; ARMR = WH[1]
TRANK = {}
for _wh in WH:
    if not _wh.front:
        zs = sorted({round(w2.root.z, 3) for w2 in WH if not w2.front}, reverse=True)
        TRANK[_wh.k] = zs.index(round(_wh.root.z, 3))
RIMC = sum((w2.root for w2 in WH if not w2.front), V()) / sum(1 for w2 in WH if not w2.front)
SLEEP_SD = (1, 1, -1, 1, -1, 1)
def E_(k, d): return float(os.environ.get(k, d))
XRANK = {w2.k: i for i, w2 in enumerate(sorted([w2 for w2 in WH if not w2.front], key=lambda q: (-q.root.x, q.root.z)))}
def reset():
    for w in WH: w.x = np.zeros(2 * NB)

def prior_shape(w, t, w_ang, amp=1.0, ampb=1.0, phase=0.0, tuck=True):
    """tentacles: trail back and a little down from the rear rim, drawing into a loose bundle, a wave travelling to the tip.
    work arms: tucked forward under the face, claws curled up (tuck) or relaxed back along the body."""
    x = np.zeros(2 * NB); ph = phase + 1.7 * w.k; sg = 1 if w.root.x >= 0 else -1
    if w.front:
        base = [-15, -35, -35, -30, -20] if tuck else [-10, -20, -15, -10, -5]; side = [(-10 * sg if tuck else 0)] * 5
        wa = 0.5
    else:
        top = (w.root.z - HEAD["Body"].z) / 0.15                # +1 upper root, -1 lower
        base = [-15 - 6 * top, -9, -7, -5, -3]; side = [3 * sg, 4 * sg, 4 * sg, 3 * sg, 2 * sg]
        wa = 1.0
    for i in range(NB):
        a = base[i] + wa * amp * (3 + 2.6 * i) * math.sin(w_ang * t - 1.15 * i + ph)
        bb = side[i] + wa * ampb * (2.5 + 2.4 * i) * math.sin(w_ang * t - 1.0 * i + ph * 1.3 + 1.0)
        x[2 * i] = rad(a); x[2 * i + 1] = rad(bb)
    return x

def eyes_on(p, s=1.0):
    for b in EYEB: p.S[b] = V((s, s, s))
    p.S["MainEye"] = V((1, 1, 1))
def blink(t, t0, dur=0.26):
    x = (t - t0) / dur
    if x < 0 or x > 1: return 1.0
    return 1.0 - 0.85 * math.sin(math.pi * x) ** 0.7

def Idle():
    N = 120; Tn = N / FPS; w = 2 * math.pi / Tn
    BL = [(EYEB[(3 * j + 1) % len(EYEB)], 0.35 + 0.6 * j) for j in range(6)]
    def fn(i):
        t = (i % N) / FPS; p = Pose()
        T = V((0.025 * math.sin(w * t), 0.03 * math.sin(w * t + 1.2), 0.04 * math.sin(2 * w * t + 0.8)))
        D = eul(yaw=4 * math.sin(w * t + 0.5), pitch=5 + 2 * math.sin(2 * w * t + 1.6), roll=-2.5 * math.cos(w * t))
        p.body_set(T, D)
        p.D["MainEye"] = D @ eul(yaw=9 * math.sin(w * t + 2.0), pitch=3 * math.sin(2 * w * t))
        eyes_on(p)
        for b, t0 in BL: p.S[b] = V([blink(t, t0)] * 3)
        for wh in WH:
            wh.solve(p, prior_shape(wh, t, 2 * w, tuck=False), wp=0.3, tgt=bundle_goal(p, wh, t, w), wt=5.0, iters=10)
        return p
    return N + 1, fn, True

WALK_V = 1.0; RUN_V = 3.0
def bundle_goal(p, wh, t, w_ang):
    """rest: tentacle tips gather in a loose bundle behind and below the head; work arms trail along the belly."""
    r = wh.root; ph = w_ang * t + 1.3 * wh.k; zb = HEAD["Body"].z
    if wh.front: loc = V((r.x * 0.3, r.y + 1.45, zb - 0.62 + 0.05 * math.sin(ph)))
    else:                # fanned up and out a little, so the 55-degree page camera sees the tail past the head
        off = r - RIMC; ox, oz = off.x / 0.125, off.z / 0.125
        up = max(oz, 0.0)                                  # the top pair fans out wide and stays low: a trailing fan, not raised fingers
        loc = V((ox * E_("SPX", 0.65) * (1 + 0.6 * up) + 0.06 * math.sin(ph), r.y + 1.45 + 0.04 * math.cos(ph), zb - E_("DRP", 0.55) + oz * 0.22 - 0.2 * up + 0.06 * math.sin(ph + 1.0)))
    return p.bodyp(loc)
def trail_goal(p, wh, t, w_ang, back, drop, wav, lat0=0.0, spread=0.6):
    r = wh.root; sg = 1 if r.x >= 0 else -1
    ph = w_ang * t + 1.3 * wh.k
    lat = r.x * spread + sg * lat0 + wav * 0.8 * math.sin(ph)
    loc = V((lat, r.y + back + wav * 0.3 * math.cos(ph), r.z - drop + (r.z - HEAD["Body"].z) * 0.5 + wav * math.sin(ph + 1.0)))
    return p.bodyp(loc)
def Walk():
    N = 60; Tn = N / FPS; w = 2 * math.pi / Tn
    def fn(i):
        t = (i % N) / FPS; p = Pose()
        T = V((0.015 * math.sin(w * t), 0.0, 0.02 * math.sin(2 * w * t)))
        D = eul(pitch=8 + 1.5 * math.sin(2 * w * t), roll=2 * math.sin(w * t), yaw=1.5 * math.sin(w * t + 0.4))
        p.body_set(T, D); p.D["MainEye"] = D @ eul(pitch=-5); eyes_on(p)
        for wh in WH:
            if wh.front: wh.solve(p, prior_shape(wh, t, 2 * w, 0.6, 0.6, tuck=False), wp=0.3, tgt=trail_goal(p, wh, t, w, 1.35, 0.45, 0.07, 0.0, 0.35), wt=6.0, iters=10); continue
            g = trail_goal(p, wh, t, w, 1.72, 0.5, 0.1)
            wh.solve(p, prior_shape(wh, t, 2 * w, 1.2, 1.0), wp=0.3, tgt=g, wt=6.0, iters=10)
        return p
    return N + 1, fn, True
def Run():
    N = 30; Tn = N / FPS; w = 2 * math.pi / Tn
    def fn(i):
        t = (i % N) / FPS; p = Pose()
        T = V((0.0, 0.0, -0.05 + 0.012 * math.sin(2 * w * t)))
        D = eul(pitch=10 + 1.0 * math.sin(2 * w * t), roll=1.2 * math.sin(w * t))
        p.body_set(T, D); p.D["MainEye"] = D @ eul(pitch=-8); eyes_on(p)
        for wh in WH:
            g = trail_goal(p, wh, t, w, 1.95 if not wh.front else 1.55, 0.12 if not wh.front else 0.35, 0.04, 0.0, 0.35)
            wh.solve(p, prior_shape(wh, t, 2 * w, 0.6, 0.5, tuck=False), wp=0.2, tgt=g, wt=12.0, iters=12)
        return p
    return N + 1, fn, True

DISPLAY = 1.30
def Working():
    N = 150; Tn = N / FPS; w = 2 * math.pi / Tn
    tapper = ARMR; pointer = ARML
    def fn(i):
        t = (i % N) / FPS; p = Pose()
        reach = win(t, 1.4, 2.0, 3.4, 4.0)
        yaw = 6 * math.sin(w * t) + 2.5 * math.sin(2 * w * t + 0.7)
        T = V((0.03 * math.sin(w * t), -0.05 - 0.06 * reach, 0.015 * math.sin(2 * w * t)))
        D = eul(yaw=yaw + 3 * reach, pitch=7 + 2 * math.sin(2 * w * t + 1.3) + 2 * reach, roll=2 * math.sin(w * t + 0.9))
        p.body_set(T, D)
        focus = 0.5 + 0.5 * math.sin(7 * w * t)
        narrow = 1.0 - 0.3 * win(t, 1.3, 1.9, 3.6, 4.3) - 0.1 * focus
        p.S["MainEye"] = V((1.0 + 0.06 * focus, 1.0, narrow))
        p.D["MainEye"] = D @ eul(yaw=6 * math.sin(w * t + 0.8), pitch=-2 + 2 * math.sin(2 * w * t))
        for b in EYEB:
            crest = -45 + 90 * ((t / 2.5) % 1.0)
            v = 0.8 + 0.45 * math.exp(-((EYE_X[b] - crest) / 13.0) ** 2)
            p.S[b] = V((v, v, v))
        for wh in WH:
            pr = prior_shape(wh, t, 2 * w, 0.9, 0.9)
            if wh.front: pr = np.array([rad(v) for v in (30, -10 * (1 if wh.root.x >= 0 else -1), 10, 0, 0, 0, 5, 0, 10, 0)])
            if wh is tapper:
                tap = -0.025 * (win(t, 2.2, 2.28, 2.32, 2.4) + win(t, 2.55, 2.63, 2.67, 2.75) + win(t, 2.9, 2.98, 3.02, 3.1))
                hold = V((0.2, -DISPLAY + 0.3, 1.3))
                goal = V((0.18 + 0.05 * math.sin(3 * t), -DISPLAY + 0.03 + tap, 1.52))
                wh.solve(p, pr, wp=0.25, tgt=hold.lerp(goal, smoother(reach)), wt=30, iters=12)
            elif wh is pointer:
                sweep = math.sin(w * t * 1.0 + 0.4)
                goal = V((-0.3 + 0.18 * sweep, -DISPLAY + 0.09, 1.42 + 0.1 * math.sin(2 * w * t)))
                wh.solve(p, pr, wp=0.25, tgt=goal, wt=30, iters=12)
            else:
                wh.solve(p, pr)
        return p
    return N + 1, fn, True

def lie_prior(wh, t, w_ang, curl, rng_b=None):
    """laid on the dock: tentacles drop from the rim, then sweep round the sides and coil; work arms fold under the face."""
    x = np.zeros(2 * NB); sg = 1 if wh.root.x >= 0 else -1
    if wh.front:
        x[0] = rad(40); x[2] = rad(30); x[4] = rad(30)
        for i in range(NB): x[2 * i + 1] = rad(-sg * 12)
        return x
    x[0] = rad(-38); x[2] = rad(30)
    for i in range(1, NB):
        x[2 * i + 1] = rad(-(sg if rng_b is not None else SLEEP_SD[XRANK[wh.k]]) * curl * (0.7 + 0.25 * (XRANK[wh.k] % 3)) * (0.35 + 0.3 * i)) + (rng_b[i] if rng_b is not None else 0.0)
        x[2 * i] += rad(1.5 * math.sin(w_ang * t + i + wh.k))
    return x
def rest_goal(p, wh, kind, t=0.0, w_ang=1.0):
    """floor goals (world) for the tentacle tips. sleep: coiled round the sides of the head; death: limp, fanned out behind."""
    sg = 1 if wh.root.x >= 0 else -1; zb = HEAD["Body"].z
    if wh.front:
        loc = V((sg * 0.3, -0.62, zb)) if kind == 'sleep' else V((sg * 0.42, 0.75, zb))
    else:
        rk = TRANK[wh.k]                                   # 0 upper .. 2 lower
        if kind == 'sleep':
            o = XRANK[wh.k]                                # loose tangle: per-tentacle side, sweep and reach vary; two left roots cross to the right
            sd, ph0, rr = ((1, 62, 0.58), (1, 128, 0.84), (-1, 84, 0.66), (1, 98, 0.95), (-1, 140, 0.78), (1, 76, 1.02))[o]
            phi = math.radians(ph0 + 3 * math.sin(w_ang * t + wh.k))
            loc = V((sd * (0.1 + rr * math.sin(phi)), 0.35 + rr * math.cos(phi), zb))
        else:
            loc = V((sg * (0.2 + 0.42 * rk), 0.45 + (1.5, 1.4, 1.2)[rk], zb))
    g = p.bodyp(loc); g.z = 0.03
    return g
def Sleep():
    N = 120; Tn = N / FPS; w = 2 * math.pi / Tn
    def fn(i):
        t = (i % N) / FPS; p = Pose()
        D = eul(pitch=3 + 0.5 * math.sin(w * t))
        p.body_set(V((0, 0.05, 0)), D)
        p.T.z = -body_min_z(p) + 0.06 + 0.006 * (1 + math.sin(w * t))
        p.D["MainEye"] = D @ eul(pitch=-8); eyes_on(p, 0.3)
        p.S["MainEye"] = V([0.45 + 0.03 * math.sin(w * t)] * 3)
        for wh in WH:
            g = rest_goal(p, wh, 'sleep', t, w)
            wh.solve(p, lie_prior(wh, t, w, 30), wp=0.4, tgt=g, wt=6.0, floor_lie=(2 if wh.front else 1), iters=16)
        return p
    return N + 1, fn, True

def Death():
    N = 121; rng = np.random.RandomState(5); jit = rng.randn(N, 3)
    crump = {wh.k: rng.uniform(-1, 1, NB) * rad(20) for wh in WH}
    def fn(i):
        t = i / FPS; p = Pose()
        shud = win(t, 0.0, 0.06, 0.4, 0.6)
        fall = min(1.0, max(0.0, (t - 0.45) / 0.75)) ** 2
        roll = 16 * smooth((t - 0.6) / 1.1) + shud * 3 * jit[i, 0]
        pitch = 12 * smooth((t - 0.6) / 1.0) + shud * 2 * jit[i, 1]
        yaw = 8 * smooth((t - 0.5) / 2.0) + shud * 3 * jit[i, 2]
        D = eul(yaw=yaw, pitch=pitch, roll=roll)
        p.body_set(V((0.03 * fall, 0.05 * fall, 0)), D)
        zfloor = -body_min_z(p) + 0.01
        bounce = 0.04 * math.sin(math.pi * min(1, max(0, (t - 1.2) / 0.28))) * (t > 1.2)
        p.T.z = max(lerp(0.0, zfloor, fall) + bounce + shud * 0.01 * jit[i, 0], zfloor)
        p.D["MainEye"] = D @ eul(pitch=-12 * smooth((t - 1.2) / 1.0), yaw=12 * shud * math.sin(t * 40))
        eyes_on(p)
        for j, b in enumerate(EYEB):
            out = smooth((t - 0.5 - 0.09 * j) / 0.35)                 # eyes flicker, then go out one by one
            fl = 1.0 - 0.6 * shud * (0.5 + 0.5 * math.sin(t * 17 + j * 2.3))
            p.S[b] = V([max(0.02, fl * (1 - out))] * 3)
        mo = smooth((t - 1.3) / 0.9)
        for j, b in enumerate(LAMPS): p.S[b] = V([max(0.02, 1 - smooth((t - 0.9 - 0.07 * j) / 0.3))] * 3)     # tip + belly lamps go out
        p.S["MainEye"] = V([max(0.03, lerp(1.0, 0.03, mo) - 0.35 * shud * abs(math.sin(t * 23)))] * 3)
        for wh in WH:
            land = max(smooth((t - 0.6 - 0.04 * wh.k) / 0.7), smooth(2.4 * fall))
            pr = prior_shape(wh, t, 6.0, 1.0 + 1.2 * shud, 1.0 + 1.0 * shud, tuck=False) * (1 - land)
            lp = lie_prior(wh, 0, 1, 8, crump[wh.k])
            if not wh.front: lp[0] = rad(-22)
            pr = pr + land * lp
            g = bundle_goal(p, wh, t, 6.0).lerp(rest_goal(p, wh, 'death'), smooth(land))
            wh.solve(p, pr, wp=lerp(0.3, 0.5, land), tgt=g, wt=lerp(5.0, 8.0, land), floor_lie=(2 if fall > 0.9 and land > 0.5 else None), iters=30)
        return p
    return N, fn, False

# ---------------------------------------------------------------- bake
def bake(name, frames, fn, cyclic):
    if name in bpy.data.actions: bpy.data.actions.remove(bpy.data.actions[name])
    act = bpy.data.actions.new(name); act.use_fake_user = True
    reset(); fn(0)
    if cyclic:
        for i in range(frames): fn(i)          # warm-up lap: frame 0 starts from the end-of-loop branch
    poses = [fn(i) for i in range(frames)]
    SIG = float(os.environ.get("IKSIG", "1.0"))
    ker = np.exp(-0.5 * (np.arange(-3, 4) / SIG) ** 2); ker /= ker.sum()
    for wh in WH:
        xs = np.array([p.wp[wh.k][0] for p in poses]); n_ = frames - 1 if cyclic else frames; base = xs[:n_]
        pad = np.concatenate([base[-3:], base, base[:3]]) if cyclic else np.concatenate([base[:1].repeat(3, 0), base, base[-1:].repeat(3, 0)])
        sm = np.array([(pad[i:i + 7] * ker[:, None]).sum(0) for i in range(n_)])
        if cyclic: sm = np.concatenate([sm, sm[:1]])
        for i, p in enumerate(poses):
            x = sm[i]
            pts, _ = wh.fk(p, x)
            if min(min(pts[j - 1].lerp(pts[j], f).z - wh.r[j - 1] for j in range(1, NB + 1) for f in (0.0, 0.5, 1.0)), 1.0) < 0.012:
                wh.x = x.copy(); wh.solve(p, x, wp=1.5, iters=12, skull=False); x = wh.x.copy()   # smoothing pushed it into the floor: lift it back out
            wh.apply(p, x); p.wp[wh.k] = (x,) + p.wp[wh.k][1:]
    rot = {n: [] for n in NAMES}; locs = []; scl = {}; prev = {}
    for p in poses:
        q, loc = p.basis()
        for n in NAMES:
            qq = q[n]
            if n in prev and prev[n].dot(qq) < 0: qq = -qq
            prev[n] = qq; rot[n].append(qq)
        locs.append(loc)
        for b in EYEB + ["MainEye"] + LAMPS: scl.setdefault(b, []).append(p.S.get(b, V((1, 1, 1))))
    def put(path, idx, grp, vals):
        fc = act.fcurves.new(path, index=idx, action_group=grp); fc.keyframe_points.add(len(vals))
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
    qa(name, poses)
    return act, poses

def qa(name, poses):
    """floor, skull/hub intrusion of the whips, span (max horizontal radius x2), lowest body point."""
    minz = 9; deep = 0; span = 0; bodyz = 9; tapgap = 9; wf = -1
    for fi, p in enumerate(poses):
        xs = []; ys = []
        bodyz = min(bodyz, body_min_z(p))
        for wh in WH:
            pts, Ds = wh.fk(p, p.wp[wh.k][0])
            for i in range(1, NB + 1):
                for f in (0.25, 0.5, 0.75, 1.0):
                    q = pts[i - 1].lerp(pts[i], f); ri = wh.r[i - 1]
                    mz0 = minz; minz = min(minz, q.z - ri); wf = fi if minz < mz0 else wf; xs.append(q.x); ys.append(q.y)
                    if i <= 4: deep = min(deep, inside_depth(q, p, ri))
            c = wh.tipclaw(pts, Ds); xs.append(c.x); ys.append(c.y); minz = min(minz, c.z - 0.01)
        span = max(span, max(xs) - min(xs) + 0.07, max(ys) - min(ys) + 0.07)
        for wh in [ARMR]:
            pts, Ds = wh.fk(p, p.wp[wh.k][0]); c = wh.tipclaw(pts, Ds)
            if name == "Working" and wh is ARMR: tapgap = min(tapgap, c.y + DISPLAY)
    print("QA %-8s whip floor clearance %.3f (f%d)  skull/hub intrusion %.3f  bbox span %.2f  body min z %.3f%s" % (
        name, minz, wf, -deep, span, bodyz, ("  claw-to-wall %.3f" % tapgap) if name == "Working" else ""))

if __name__ == "__main__":
    sc = bpy.context.scene; sc.render.fps = FPS
    arm.animation_data_create()
    for tr in list(arm.animation_data.nla_tracks): arm.animation_data.nla_tracks.remove(tr)
    arm.animation_data.action = None
    for a in list(bpy.data.actions): bpy.data.actions.remove(a)
    acts = []
    for name in os.environ.get("CLIPS", "Idle,Walk,Run,Working,Sleep,Death").split(","):
        frames, fn, cyc = globals()[name]()
        a, _ = bake(name, frames, fn, cyc); acts.append(a); print("BAKED", name, frames)
    for a in acts:
        tr = arm.animation_data.nla_tracks.new(); tr.name = a.name
        st = tr.strips.new(a.name, 1, a); st.name = a.name; tr.mute = True
    arm.animation_data.action = None
    sc.frame_start = 1; sc.frame_end = int(max(a.frame_range[1] for a in acts))
    bpy.ops.wm.save_as_mainfile(filepath=sys.argv[sys.argv.index("--") + 1:][0])
