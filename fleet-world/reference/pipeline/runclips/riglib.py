# Pose library for the mixamorig droid skeleton (run inside Blender).
# A pose = per-bone WORLD rotation delta D_b (armature space, relative to rest) + Hips translation T (world).
# Pose-bone basis quaternion: q_b = R_b^-1 @ D_parent^-1 @ D_b @ R_b   (R_b = rest orientation).
import bpy, math
import numpy as np
from mathutils import Vector as V, Quaternion as Q, Matrix as M

P = "mixamorig:"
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
    def copy(self):
        p = Pose(); p.D = {k: v.copy() for k, v in self.D.items()}; p.T = self.T.copy(); return p
    def head(self, n):
        """world position of bone head n."""
        par = PARENT[n]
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

# ---------- IK helpers ----------
L_THIGH = (HEAD[b("LeftLeg")] - HEAD[b("LeftUpLeg")]).length
L_SHIN = (HEAD[b("LeftFoot")] - HEAD[b("LeftLeg")]).length
L_UARM = (HEAD[b("LeftForeArm")] - HEAD[b("LeftArm")]).length
L_FARM = (HEAD[b("LeftHand")] - HEAD[b("LeftForeArm")]).length

def two_bone(h, a, pole, l1, l2, maxr=0.995):
    """returns knee/elbow position, hinge n, reach ratio. Joint is displaced toward pole."""
    e = a - h; d = e.length; r = d / (l1 + l2)
    d = min(d, (l1 + l2) * maxr); e.normalize()
    ca = (l1 * l1 + d * d - l2 * l2) / (2 * l1 * d); ca = max(-1, min(1, ca)); sa = math.sqrt(1 - ca * ca)
    p = (pole - e * pole.dot(e)).normalized()
    k = h + (e * ca + p * sa) * l1
    n = e.cross(p).normalized()
    return k, n, r, h + e * d

def leg_ik(pose, side, ankle, pole, foot_q, toe_q=None):
    """side 'Left'/'Right'. ankle: world target for Foot head. pole: knee direction. foot_q/toe_q world D."""
    up, lg, ft, to, te = (b(side + s) for s in ("UpLeg", "Leg", "Foot", "ToeBase", "Toe_End"))
    h = pose.head(up)
    k, n, r, a2 = two_bone(h, ankle, pole, L_THIGH, L_SHIN)
    pole0 = V((0, -1, 0))
    y0t = HEAD[lg] - HEAD[up]; y0s = HEAD[ft] - HEAD[lg]
    n0 = (HEAD[ft] - HEAD[up]).cross(pole0).normalized()
    pose.D[up] = rot_frames(y0t, n0, k - h, n)
    pose.D[lg] = rot_frames(y0s, n0, a2 - k, n)
    pose.D[ft] = foot_q
    pose.D[to] = toe_q if toe_q is not None else foot_q
    pose.D[te] = pose.D[to]
    return r

def arm_ik(pose, side, wrist, pole):
    """two-bone arm to put Hand head at wrist; elbow displaced toward pole (usually back/out/down)."""
    ua, fa, hd = (b(side + s) for s in ("Arm", "ForeArm", "Hand"))
    s = pose.head(ua)
    k, n, r, a2 = two_bone(s, wrist, pole, L_UARM, L_FARM, 0.999)
    pole0 = V((0, 1, 0))
    y0 = HEAD[fa] - HEAD[ua]; y1 = HEAD[hd] - HEAD[fa]
    n0 = (HEAD[hd] - HEAD[ua]).cross(pole0).normalized()
    pose.D[ua] = rot_frames(y0, n0, k - s, n)
    pose.D[fa] = rot_frames(y1, n0, a2 - k, n)
    return r

def arm_fk(pose, side, abduct, swing, elbow, palm_in=70, wrist=0, curl=15, elbow_out=0.25, rel=None):
    """arm hanging from the shoulder: abduct = degrees from vertical (outward), swing = forward degrees,
    elbow = flexion degrees, palm_in = wrist twist turning the (anatomically forward) palm toward the body,
    wrist = extra wrist flexion (+ = palm side), curl = finger curl."""
    sg = 1 if side == "Left" else -1
    ua, fa, hd, fi = (b(side + s) for s in ("Arm", "ForeArm", "Hand", "HandMiddle1"))
    # rotation about +X takes -Z toward +Y, so a forward swing is a negative X angle
    u = V((0, 0, -1)); u = qax(Y, -sg * abduct) @ u; u = qax(X, -swing) @ u
    pole = V((sg * elbow_out, 1, -0.2))              # elbow points back, a bit out
    if rel is not None:                               # angles given in a (rotated) torso frame
        u = rel @ u; pole = rel @ pole
    s = pose.head(ua)
    n = u.cross(pole).normalized()
    f = Q(n, -rad(elbow)) @ u                        # bend away from pole (forward)
    pole0 = V((0, 1, 0))
    y0 = HEAD[fa] - HEAD[ua]; y1 = HEAD[hd] - HEAD[fa]
    n0 = (HEAD[hd] - HEAD[ua]).cross(pole0).normalized()
    pose.D[ua] = rot_frames(y0, n0, u, n)
    pose.D[fa] = rot_frames(y1, n0, f, n)
    hand_rel(pose, side, palm_in, wrist, curl)

def hand_rel(pose, side, twist, flex, curl, dev=0):
    """hand relative to forearm: twist about forearm axis (palm toward body), flexion toward palm, finger curl."""
    sg = 1 if side == "Left" else -1
    fa, hd, fi = (b(side + s) for s in ("ForeArm", "Hand", "HandMiddle1"))
    ax = (HEAD[hd] - HEAD[fa]).normalized()            # forearm axis at rest
    # rest palm faces -Y. Twist +: palm turns toward the body (-X for left) => rotation about axis by -sg
    Lt = Q(ax, sg * rad(twist))
    hinge_flex = ax.cross(V((0, -1, 0))).normalized()  # rotating about this moves the hand toward -Y (palm side)
    Lf = Q(hinge_flex, rad(flex))
    Ld = Q(V((0, 1, 0)), sg * rad(dev))
    pose.chain(hd, Lt @ Lf @ Ld)
    hax = (TAIL[hd] - HEAD[hd]).normalized()
    hinge_c = hax.cross(V((0, -1, 0))).normalized()
    pose.D[fi] = pose.D[hd] @ Q(hinge_c, rad(curl))

def hand_world(pose, side, fwd, palm, curl):
    """set hand world orientation: hand bone direction -> fwd, palm normal -> palm."""
    hd, fi = b(side + "Hand"), b(side + "HandMiddle1")
    h0 = (TAIL[hd] - HEAD[hd]).normalized(); p0 = V((0, -1, 0))
    # frame: y = bone dir, n = palm normal
    pose.D[hd] = rot_frames(h0, p0, fwd, palm)
    hinge_c = h0.cross(p0).normalized()
    pose.D[fi] = pose.D[hd] @ Q(hinge_c, rad(curl))

# ---------- mesh (rigid skin) for contact / collision maths ----------
import os as _o; _mesh = bpy.data.objects[_o.environ.get("MESH", "ClaudeDroid")]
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
def bake(name, frames, fn, cyclic):
    """fn(i) -> Pose for i in range(frames); keys frames 1..frames. For cyclic clips, pass frames=N+1 with fn(N)==fn(0)."""
    if name in bpy.data.actions: bpy.data.actions.remove(bpy.data.actions[name])
    act = bpy.data.actions.new(name); act.use_fake_user = True
    data = {n: [] for n in NAMES}; locs = []
    prev = {}
    for i in range(frames):
        q, loc = fn(i).basis()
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
    act.frame_range = (1, frames)
    act.use_frame_range = True
    act.use_cyclic = cyclic
    return act


def share_twist(pose, side, frac=0.5):
    """move part of the hand's twist (relative to the forearm) into the forearm roll (robot pronation)."""
    fa, hd = b(side + "ForeArm"), b(side + "Hand")
    a = (HEAD[hd] - HEAD[fa]).normalized()
    q = pose.D[fa].inverted() @ pose.D[hd]
    q = q if q.w >= 0 else -q
    ang = 2 * math.atan2(V(q[1:]).dot(a), q.w)
    pose.D[fa] = pose.D[fa] @ Q(a, frac * ang)
    return math.degrees(ang)
