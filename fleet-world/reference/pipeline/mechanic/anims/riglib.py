# Pose library for the mechanic droid skeleton (run inside Blender).
# A pose = per-bone WORLD rotation delta D_b (armature space, relative to rest) + Hips translation T (world).
# Pose-bone basis quaternion: q_b = R_b^-1 @ D_parent^-1 @ D_b @ R_b   (R_b = rest orientation).
import bpy, math
import numpy as np
from mathutils import Vector as V, Quaternion as Q, Matrix as M

P = ""
arm = bpy.data.objects["Armature"]
BONES = arm.data.bones
NAMES = [b.name for b in BONES]                    # bones are stored parent-before-child
PARENT = {b.name: (b.parent.name if b.parent else None) for b in BONES}
RQ = {b.name: b.matrix_local.to_quaternion() for b in BONES}
HEAD = {b.name: b.head_local.copy() for b in BONES}
TAIL = {b.name: b.tail_local.copy() for b in BONES}

def b(n): return P + n
def rad(d): return math.radians(d)
def qax(axis, deg): return Q(V(axis), rad(deg))
X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)

def smooth(t):  # smoothstep 0..1
    t = min(1.0, max(0.0, t)); return t * t * (3 - 2 * t)
def smoother(t):
    t = min(1.0, max(0.0, t)); return t * t * t * (t * (6 * t - 15) + 10)
def lerp(a, b_, t): return a + (b_ - a) * t
def win(t, a, b_, c, d):
    """periodic-safe trapezoid window: 0 before a, smooth up a..b, 1 until c, smooth down c..d."""
    if t < a or t > d: return 0.0
    if t < b_: return smoother((t - a) / (b_ - a))
    if t <= c: return 1.0
    return 1.0 - smoother((t - c) / (d - c))

def frame_mat(y, n):
    y = y.normalized(); n = (n - y * n.dot(y)).normalized()
    z = n.cross(y)
    return M((n, y, z)).transposed()            # columns n, y, z

def rot_frames(y0, n0, y1, n1):
    """world rotation mapping rest frame (y0 along bone, n0 hinge) to (y1, n1)."""
    return (frame_mat(y1, n1) @ frame_mat(y0, n0).transposed()).to_quaternion()

class Pose:
    def __init__(self):
        self.D = {n: Q() for n in NAMES}
        self.T = V((0, 0, 0))
        self.TB = {}                                  # world head of free root bones (Card)
        self.S = {}                                   # uniform scale of flagged bones (Mark)
    def copy(self):
        p = Pose(); p.D = {k: v.copy() for k, v in self.D.items()}; p.T = self.T.copy()
        p.TB = {k: v.copy() for k, v in self.TB.items()}; p.S = dict(self.S); return p
    def head(self, n):
        """world position of bone head n."""
        par = PARENT[n]
        if n in self.TB: return self.TB[n]
        if par is None: return HEAD[n] + self.T
        return self.head(par) + self.D[par] @ (HEAD[n] - HEAD[par])
    def point(self, n, rest_pt):
        """world position of a point rigidly attached to bone n (given in rest armature coords)."""
        return self.head(n) + self.D[n] @ (V(rest_pt) - HEAD[n])
    def chain(self, n, L):
        """set D[n] = D[parent] @ L  (L = rotation about rest-world axes)."""
        self.D[n] = self.D[PARENT[n]] @ L
    def basis(self):
        out = {}
        for n in NAMES:
            par = PARENT[n]
            Dp = self.D[par] if par else Q()
            out[n] = RQ[n].inverted() @ Dp.inverted() @ self.D[n] @ RQ[n]
        loc = RQ[b("Hips")].inverted() @ self.T
        return out, loc

# ---------- IK helpers (mechanic skeleton) ----------
def blen(a, c): return (HEAD[c] - HEAD[a]).length
L_THIGH = blen("L_Thigh", "L_Shin"); L_SHIN = blen("L_Shin", "L_Foot")
LEN = {"R": (blen("R_Arm", "R_ForeArm"), blen("R_ForeArm", "R_Tool")), "L": (blen("L_Arm", "L_ForeArm"), blen("L_ForeArm", "L_Hand"))}

def two_bone(h, a, pole, l1, l2, maxr=0.995):
    e = a - h; d = e.length; r = d / (l1 + l2)
    d = min(d, (l1 + l2) * maxr); e.normalize()
    ca = (l1 * l1 + d * d - l2 * l2) / (2 * l1 * d); ca = max(-1, min(1, ca)); sa = math.sqrt(1 - ca * ca)
    p = (pole - e * pole.dot(e)).normalized()
    k = h + (e * ca + p * sa) * l1
    n = e.cross(p).normalized()
    return k, n, r, h + e * d

def leg_ik(pose, side, ankle, pole, foot_q):
    up, lg, ft = side + "_Thigh", side + "_Shin", side + "_Foot"
    h = pose.head(up)
    k, n, r, a2 = two_bone(h, ankle, pole, L_THIGH, L_SHIN)
    pole0 = V((0, -1, 0))
    y0t = HEAD[lg] - HEAD[up]; y0s = HEAD[ft] - HEAD[lg]
    n0 = (HEAD[ft] - HEAD[up]).cross(pole0).normalized()
    pose.D[up] = rot_frames(y0t, n0, k - h, n)
    pose.D[lg] = rot_frames(y0s, n0, a2 - k, n)
    pose.D[ft] = foot_q
    return r

ARMB = {"R": ("R_Arm", "R_ForeArm", "R_Tool"), "L": ("L_Arm", "L_ForeArm", "L_Hand")}
def arm_ik(pose, side, wrist, pole):
    ua, fa, hd = ARMB[side]
    s = pose.head(ua)
    k, n, r, a2 = two_bone(s, wrist, pole, LEN[side][0], LEN[side][1], 0.999)
    pole0 = V((0, 1, 0))
    y0 = HEAD[fa] - HEAD[ua]; y1 = HEAD[hd] - HEAD[fa]
    n0 = (HEAD[hd] - HEAD[ua]).cross(pole0).normalized()
    pose.D[ua] = rot_frames(y0, n0, k - s, n)
    pose.D[fa] = rot_frames(y1, n0, a2 - k, n)
    return r

TIP0 = HEAD["ToolTip"] - HEAD["R_Tool"]                 # wrist -> probe tip (rest)
TAB0 = TAIL["L_Hand"] - HEAD["L_Hand"]                  # wrist -> pincer (rest)
def tool_world(pose, tdir, tfront):
    """probe: wrist->tip along tdir, tool front (rest -Y) toward tfront."""
    pose.D["R_Tool"] = rot_frames(TIP0, V((0, -1, 0)), tdir, tfront)
    pose.chain("ToolTip", Q())
def hand_world(pose, hdir, screen, grip=0.0):
    """pincer: wrist->claws along hdir, tablet screen normal (rest -Y) toward screen. grip = jaw close degrees."""
    pose.D["L_Hand"] = rot_frames(TAB0, V((0, -1, 0)), hdir, screen)
    pose.chain("L_Claw1", qax(X, -grip)); pose.chain("L_Claw2", qax(X, grip))
def hand_rel(pose, L=None, grip=0.0):
    pose.chain("L_Hand", L or Q()); pose.chain("L_Claw1", qax(X, -grip)); pose.chain("L_Claw2", qax(X, grip))
def tool_rel(pose, L=None):
    pose.chain("R_Tool", L or Q()); pose.chain("ToolTip", Q())

# ---------- mesh (rigid skin) for contact / collision maths ----------
import os
_mesh = bpy.data.objects[os.environ.get("MESH", "MechanicDroid")]
_vg = {g.index: g.name for g in _mesh.vertex_groups}
VERTS = {}
for v in _mesh.data.vertices:
    if not len(v.groups): continue
    g = max(v.groups, key=lambda g: g.weight)
    VERTS.setdefault(_vg[g.group], []).append(tuple(_mesh.matrix_world @ v.co))
VERTS = {k: np.array(v) for k, v in VERTS.items()}

def deform(pose, names):
    out = []
    for n in names:
        if n not in VERTS: continue
        R = np.array(pose.D[n].to_matrix())
        hw = np.array(pose.head(n))
        out.append((VERTS[n] - np.array(HEAD[n])) @ R.T + hw)
    return np.concatenate(out) if out else np.zeros((0, 3))

def min_z(pose, names=None):
    return deform(pose, names or list(VERTS.keys()))[:, 2].min()

# ---------- baking ----------
SCALED = {"Mark": 0.001, "Card": 0.001, "CardStow": 1.0}     # visibility by scale (default per bone)
def bake(name, frames, fn, cyclic):
    """fn(i) -> Pose for i in range(frames); keys frames 1..frames. For cyclic clips, pass frames=N+1 with fn(N)==fn(0)."""
    if name in bpy.data.actions: bpy.data.actions.remove(bpy.data.actions[name])
    act = bpy.data.actions.new(name); act.use_fake_user = True
    data = {n: [] for n in NAMES}; locs = []; clocs = []; mscale = []
    prev = {}
    for i in range(frames):
        pz = fn(i); q, loc = pz.basis()
        clocs.append(RQ["Card"].inverted() @ (pz.TB.get("Card", HEAD["Card"]) - HEAD["Card"]))
        mscale.append({k: pz.S.get(k, d) for k, d in SCALED.items()})
        for n in NAMES:
            qq = q[n]
            if n in prev and prev[n].dot(qq) < 0: qq = -qq
            prev[n] = qq; data[n].append(qq)
        locs.append(loc)
    def put(path, idx, grp, vals):
        fc = act.fcurves.new(path, index=idx, action_group=grp)
        fc.keyframe_points.add(len(vals))
        co = []
        for i, v in enumerate(vals): co += [i + 1, v]
        fc.keyframe_points.foreach_set("co", co)
        for kp in fc.keyframe_points: kp.interpolation = "LINEAR"
        fc.update()
    for n in NAMES:
        for k in range(4):
            put(f'pose.bones["{n}"].rotation_quaternion', k, n, [qq[k] for qq in data[n]])
    for k in range(3):
        put(f'pose.bones["{b("Hips")}"].location', k, b("Hips"), [l[k] for l in locs])
    for k in range(3):
        put('pose.bones["Card"].location', k, "Card", [l[k] for l in clocs])
        for sb in SCALED: put(f'pose.bones["{sb}"].scale', k, sb, [m[sb] for m in mscale])
    act.frame_range = (1, frames)
    act.use_frame_range = True
    act.use_cyclic = cyclic
    return act


