# SQUIDDY clips. Usage: bl.sh -b S/TAG.blend --python anims/qclips.py -- out.blend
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
            out[n] = RQ[n].inverted() @ Dp.inverted() @ self.D[n] @ RQ[n]
        return out, RQ["Body"].inverted() @ self.T

# ---------------------------------------------------------------- collision: skull + hub as a BVH in body rest space
_me = bpy.data.objects["Sentinel"]
_gi = _me.vertex_groups["Body"].index
_bv = [v for v in _me.data.vertices if any(g.group == _gi and g.weight > 0.5 for g in v.groups)]
_idx = {v.index: i for i, v in enumerate(_bv)}
_polys = [[_idx[i] for i in p.vertices] for p in _me.data.polygons if all(i in _idx for i in p.vertices)]
BVH = BVHTree.FromPolygons([v.co.copy() for v in _bv], _polys)
BODY_VERTS = np.array([tuple(v.co) for v in _bv])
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

# ---------------------------------------------------------------- whips
class Whip:
    def __init__(self, info):
        self.k = info["k"]; self.az = info["az"]; self.front = info["front"]
        self.b = [f"{info['name']}_{i}" for i in range(NB)]
        self.R0 = RQ[self.b[0]]
        self.L = [(TAIL[b] - HEAD[b]).length for b in self.b]
        self.root = HEAD[self.b[0]].copy()
        self.r = [0.034 - 0.02 * (i + 0.5) / NB for i in range(NB)]
        self.x = np.zeros(2 * NB)
    def fk(self, p, x):
        Qa = p.D["Body"] @ self.R0; pts = [p.bodyp(self.root)]; Ds = []
        for i in range(NB):
            Qa = Qa @ Q(V((1, 0, 0)), x[2 * i]) @ Q(V((0, 0, 1)), x[2 * i + 1])
            Ds.append(Qa)
            pts.append(pts[-1] + Qa @ V((0, self.L[i], 0)))
        return pts, Ds
    def tipclaw(self, pts, Ds):
        return pts[-1] + Ds[-1] @ V((0, 0.085, 0))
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
                if skull and i <= 3: r.append(30 * min(0.0, inside_depth(q, p, ri + 0.012)))
        ct = self.tipclaw(pts, Ds); r.append(60 * min(0.0, ct.z - 0.045))
        return np.array(r)
    def solve(self, p, prior, wp=1.0, tgt=None, wt=40.0, floor_lie=None, iters=8, skull=True):
        x = self.x.copy()
        for it in range(iters):
            r0 = self.resid(p, x, prior, wp, tgt, wt, floor_lie, skull)
            J = np.zeros((len(r0), len(x)))
            for j in range(len(x)):
                x2 = x.copy(); x2[j] += 1e-4; J[:, j] = (self.resid(p, x2, prior, wp, tgt, wt, floor_lie, skull) - r0) / 1e-4
            dx = np.linalg.solve(J.T @ J + 1e-2 * np.eye(len(x)), -J.T @ r0)
            x += np.clip(dx, -0.3, 0.3)
            if np.abs(dx).max() < 1e-4: break
        self.x = x
        p.wp[self.k] = (x.copy(), prior.copy(), wp, tgt, wt, floor_lie, skull)
        self.apply(p, x)
    def apply(self, p, x):
        _, Ds = self.fk(p, x)
        for i, b in enumerate(self.b): p.D[b] = Ds[i] @ self.R0.inverted()

WH = [Whip(i) for i in WI]
def reset():
    for w in WH: w.x = np.zeros(2 * NB)

# procedural shapes: (a0, curl per joint, side) in degrees, per whip index (see qbuild FRONT/REAR order)
#  0,1 front pair (+-30)  2,3 side pair (+-78)  4,5 rear pair (+-158)  6,7 rear-side pair (+-122)
SHAPE = {0: (-62, 13, 4), 1: (-62, 13, -4), 2: (-38, 17, -6), 3: (-38, 17, 6), 4: (52, -4, 10), 5: (52, -4, -10), 6: (8, 16, 8), 7: (8, 16, -8)}
SPLAY = {0: [0, 0, 0, 0, 0], 4: [0, -14, -6, 10, 22]}
def prior_shape(w, t, w_ang, amp=1.0, ampb=1.0, phase=0.0, extra=None):
    a0, c, s = SHAPE[w.k]; x = np.zeros(2 * NB)
    ph = phase + 1.7 * w.k
    for i in range(NB):
        a = (a0 if i == 0 else c) + (SPLAY.get(w.k & ~1, [0] * 5)[i] if w.k in (4, 5) else 0)
        a += amp * 7 * math.sin(w_ang * t - 0.9 * i + ph)
        b = s * (1 if i else 0.5) + ampb * 8 * math.sin(w_ang * t - 0.8 * i + ph * 1.3 + 1.0)
        x[2 * i] = rad(a); x[2 * i + 1] = rad(b)
    if extra is not None: x += extra
    return x

def eyes_on(p, s=1.0):
    for b in EYEB: p.S[b] = V((s, s, s))
    p.S["MainEye"] = V((1, 1, 1))
def blink(t, t0, dur=0.26):
    x = (t - t0) / dur
    if x < 0 or x > 1: return 1.0
    return 1.0 - 0.85 * math.sin(math.pi * x) ** 0.7

HOVER = 0.0     # Body rest is the hover pose: skull 1.39..1.96, hub base 1.11
def Idle():
    N = 120; Tn = N / FPS; w = 2 * math.pi / Tn
    BL = [(EYEB[(5 * j + 2) % len(EYEB)], 0.3 + 0.55 * j) for j in range(7)]
    def fn(i):
        t = (i % N) / FPS; p = Pose()
        T = V((0.05 * math.sin(w * t), 0.035 * math.sin(2 * w * t), HOVER + 0.025 * math.sin(2 * w * t + 0.8)))
        D = eul(yaw=3 * math.sin(w * t + 0.5), pitch=1.5 * math.sin(2 * w * t + 1.6), roll=-3.0 * math.cos(w * t))
        p.body_set(T, D)
        p.D["MainEye"] = D @ eul(yaw=8 * math.sin(w * t + 2.0), pitch=3 * math.sin(2 * w * t))
        eyes_on(p)
        for b, t0 in BL: p.S[b] = V([blink(t, t0)] * 3)
        for wh in WH: wh.solve(p, prior_shape(wh, t, 2 * w))
        return p
    return N + 1, fn, True

def trail_extra(wh, k_back, k_down):
    """bias a whip to stream backwards (+Y) when flying forward: front/side whips curl down-and-under then back,
    rear whips straighten out level behind."""
    a = math.radians(wh.az); fwd = -math.cos(a)            # +1 pointing forward, -1 pointing back
    side = math.sin(a)
    x = np.zeros(2 * NB)
    for i in range(NB):
        x[2 * i] = rad(-k_down * (0.6 if i == 0 else 0.15) - k_back * max(fwd, 0) * (0.5 if i == 0 else 0.2) + k_back * max(-fwd, 0) * (-0.25 if i == 0 else -0.1))
        x[2 * i + 1] = rad(k_back * 0.22 * (1 if side > 0 else -1) * (1 - abs(fwd)) * (1 if i else 0.4))
    return x
WALK_V = 1.0; RUN_V = 3.0
def trail_goal(p, wh, t, w_ang, back, drop, wav, spread=1.4):
    """tip goal for a whip streaming behind the body: out to the side by its root offset x spread, back by `back`,
    down by `drop` (body frame), with a travelling wave."""
    r = wh.root; sg = 1 if r.x >= 0 else -1
    ph = w_ang * t + 1.3 * wh.k
    lat = sg * (0.16 + abs(r.x) * spread) + wav * 0.6 * math.sin(ph)
    loc = V((lat, r.y + back + wav * 0.3 * math.cos(ph), r.z - drop + wav * math.sin(ph + 1.0) - 0.07 * (wh.k % 4)))
    return p.bodyp(loc)
def Walk():
    N = 60; Tn = N / FPS; w = 2 * math.pi / Tn
    def fn(i):
        t = (i % N) / FPS; p = Pose()
        T = V((0.015 * math.sin(w * t), 0.0, -0.03 + 0.02 * math.sin(2 * w * t)))
        D = eul(pitch=8 + 1.5 * math.sin(2 * w * t), roll=2 * math.sin(w * t), yaw=1.5 * math.sin(w * t + 0.4))
        p.body_set(T, D); p.D["MainEye"] = D @ eul(pitch=-6); eyes_on(p)
        for wh in WH:
            g = trail_goal(p, wh, t, w, 0.62, 0.62, 0.08, 1.0)
            wh.solve(p, prior_shape(wh, t, 2 * w, 1.2, 1.0), wp=0.35, tgt=g, wt=8.0, iters=10)
        return p
    return N + 1, fn, True
def Run():
    N = 30; Tn = N / FPS; w = 2 * math.pi / Tn
    def fn(i):
        t = (i % N) / FPS; p = Pose()
        T = V((0.0, 0.0, -0.08 + 0.015 * math.sin(2 * w * t)))
        D = eul(pitch=16 + 1.5 * math.sin(2 * w * t), roll=1.5 * math.sin(w * t))
        p.body_set(T, D); p.D["MainEye"] = D @ eul(pitch=-12); eyes_on(p)
        for wh in WH:
            g = trail_goal(p, wh, t, w, 0.98, 0.1, 0.06, 0.9)
            wh.solve(p, prior_shape(wh, t, 2 * w, 1.0, 0.8), wp=0.25, tgt=g, wt=12.0, iters=12)
        return p
    return N + 1, fn, True

DISPLAY = 1.30        # instrument wall: a vertical plane this far ahead of the root (blender -Y)
def Working():
    N = 150; Tn = N / FPS; w = 2 * math.pi / Tn
    tapper = WH[0]
    def fn(i):
        t = (i % N) / FPS; p = Pose()
        reach = win(t, 1.6, 2.2, 3.3, 3.9)
        yaw = 7 * math.sin(w * t) + 3 * math.sin(2 * w * t + 0.7)
        T = V((0.03 * math.sin(w * t) + 0.03 * reach, -0.06 - 0.06 * reach, 0.01 * math.sin(2 * w * t)))
        D = eul(yaw=yaw - 4 * reach, pitch=7 + 2 * math.sin(2 * w * t + 1.3) + 2 * reach, roll=2.5 * math.sin(w * t + 0.9))
        p.body_set(T, D)
        focus = 0.5 + 0.5 * math.sin(7 * w * t)
        narrow = 1.0 - 0.3 * win(t, 1.3, 1.9, 3.6, 4.3) - 0.1 * focus
        p.S["MainEye"] = V((1.0 + 0.06 * focus, 1.0, narrow))
        p.D["MainEye"] = D @ eul(yaw=6 * math.sin(w * t + 0.8), pitch=-2 + 2 * math.sin(2 * w * t))
        for b in EYEB:                     # scan wave: a crest sweeping across the bowl, left to right, twice per loop
            crest = -80 + 160 * ((t / 2.5) % 1.0)
            v = 0.8 + 0.45 * math.exp(-((EYE_X[b] - crest) / 14.0) ** 2)
            p.S[b] = V((v, v, v))
        for wh in WH:
            pr = prior_shape(wh, t, 2 * w, 0.8, 0.8)
            if wh is tapper and reach > 0:
                tap = 0.035 * (win(t, 2.3, 2.38, 2.42, 2.5) + win(t, 2.65, 2.73, 2.77, 2.85) + win(t, 3.0, 3.08, 3.12, 3.2))
                goal = V((-0.16, -DISPLAY + 0.015 + tap, 1.55))
                rest_tip = wh.tipclaw(*wh.fk(p, pr))
                wh.solve(p, pr, wp=0.3, tgt=rest_tip.lerp(goal, smoother(reach)), wt=40 * reach + 0.5, iters=12)
            else:
                wh.solve(p, pr)
        return p
    return N + 1, fn, True

def lie_prior(wh, t, w_ang, curl, rng_b=None):
    """whip laid on the deck: down from the hub, level out, then hook sideways (a coil seen from above)."""
    x = np.zeros(2 * NB); sg = 1 if (wh.k % 2 == 0) else -1
    x[0] = rad(-50); x[2] = rad(40)
    for i in range(1, NB):
        x[2 * i + 1] = rad(sg * curl * (0.4 + 0.3 * i)) + (rng_b[i] if rng_b is not None else 0.0)
        x[2 * i] += rad(1.5 * math.sin(w_ang * t + i + wh.k))
    return x
def Sleep():
    N = 120; Tn = N / FPS; w = 2 * math.pi / Tn
    def fn(i):
        t = (i % N) / FPS; p = Pose()
        D = eul(pitch=3.0 + 0.4 * math.sin(w * t), roll=-1.5)
        p.body_set(V((0, 0, 0)), D)
        p.T.z = -body_min_z(p) + 0.004 * (1 + math.sin(w * t))
        p.D["MainEye"] = D @ eul(pitch=-8); eyes_on(p, 1.0)
        p.S["MainEye"] = V((1.0, 1.0, 0.28 + 0.03 * math.sin(w * t)))
        for wh in WH: wh.solve(p, lie_prior(wh, t, w, 16), wp=0.6, floor_lie=2, iters=10)
        return p
    return N + 1, fn, True

def Death():
    N = 121; rng = np.random.RandomState(5); jit = rng.randn(N, 3)
    crump = {wh.k: rng.uniform(-1, 1, NB) * rad(30) for wh in WH}
    def fn(i):
        t = i / FPS; p = Pose()
        shud = win(t, 0.0, 0.06, 0.4, 0.6)
        fall = min(1.0, max(0.0, (t - 0.45) / 0.75)) ** 2
        roll = 24 * smooth((t - 0.6) / 1.1) + shud * 3 * jit[i, 0]
        pitch = 13 * smooth((t - 0.7) / 1.2) + shud * 2 * jit[i, 1]
        yaw = 8 * smooth((t - 0.5) / 2.0) + shud * 3 * jit[i, 2]
        D = eul(yaw=yaw, pitch=pitch, roll=roll)
        p.body_set(V((0.04 * fall, 0.03 * fall, 0)), D)
        zfloor = -body_min_z(p)
        bounce = 0.04 * math.sin(math.pi * min(1, max(0, (t - 1.2) / 0.28))) * (t > 1.2)
        p.T.z = max(lerp(0.0, zfloor, fall) + bounce + shud * 0.01 * jit[i, 0], zfloor)
        p.D["MainEye"] = D @ eul(pitch=-12 * smooth((t - 1.2) / 1.0), yaw=12 * shud * math.sin(t * 40))
        eyes_on(p)
        for j, b in enumerate(EYEB):
            p.S[b] = V([1.0 - 0.55 * shud * (0.5 + 0.5 * math.sin(t * 41 + j * 2.3))] * 3)
        p.S["MainEye"] = V((1.0, 1.0, lerp(1.0, 0.5, smooth((t - 1.1) / 1.0)) - 0.35 * shud * abs(math.sin(t * 23))))
        for wh in WH:
            land = smooth((t - 0.7 - 0.04 * wh.k) / 0.8)
            lag = win(t, 0.5, 0.8, 1.0, 1.4)
            pr = prior_shape(wh, t, 9.0, 1.0 + 2.5 * shud, 1.0 + 2 * shud) * (1 - land)
            pr[0::2] += rad(25) * lag * (1 - land)
            pr = pr + land * lie_prior(wh, 0, 1, 10, crump[wh.k])
            wh.solve(p, pr, wp=lerp(1.0, 0.6, land), floor_lie=(2 if land > 0.5 else None), iters=20)
        return p
    return N, fn, False

# ---------------------------------------------------------------- bake
def bake(name, frames, fn, cyclic):
    if name in bpy.data.actions: bpy.data.actions.remove(bpy.data.actions[name])
    act = bpy.data.actions.new(name); act.use_fake_user = True
    reset(); fn(0)
    poses = [fn(i) for i in range(frames)]
    SIG = float(os.environ.get("IKSIG", "1.0"))
    ker = np.exp(-0.5 * (np.arange(-3, 4) / SIG) ** 2); ker /= ker.sum()
    for wh in WH:
        xs = np.array([p.wp[wh.k][0] for p in poses]); n_ = frames - 1 if cyclic else frames; base = xs[:n_]
        pad = np.concatenate([base[-3:], base, base[:3]]) if cyclic else np.concatenate([base[:1].repeat(3, 0), base, base[-1:].repeat(3, 0)])
        sm = np.array([(pad[i:i + 7] * ker[:, None]).sum(0) for i in range(n_)])
        if cyclic: sm = np.concatenate([sm, sm[:1]])
        for i, p in enumerate(poses): wh.apply(p, sm[i]); p.wp[wh.k] = (sm[i],) + p.wp[wh.k][1:]
    rot = {n: [] for n in NAMES}; locs = []; scl = {}; prev = {}
    for p in poses:
        q, loc = p.basis()
        for n in NAMES:
            qq = q[n]
            if n in prev and prev[n].dot(qq) < 0: qq = -qq
            prev[n] = qq; rot[n].append(qq)
        locs.append(loc)
        for b in EYEB + ["MainEye"]: scl.setdefault(b, []).append(p.S.get(b, V((1, 1, 1))))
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
        for wh in WH[:1]:
            pts, Ds = wh.fk(p, p.wp[wh.k][0]); c = wh.tipclaw(pts, Ds)
            if name == "Working" and wh.k == 0: tapgap = min(tapgap, c.y + DISPLAY)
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
