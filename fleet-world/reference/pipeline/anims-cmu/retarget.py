"""Retarget a CMU-style BVH (T-pose rest, Y-up, +Z forward, left=+X) onto the Mixamo-named
claude droid rig by world-space rotation transfer.

  bl.sh -b --python retarget.py -- <target.blend> <src.bvh> <ActionName> <start> <end> [options]

<start>/<end> are SOURCE frame indices (0-based). Result is appended to --out (default
anims/anim_library.blend; if it exists it is opened and accumulated, otherwise <target.blend> is used).
Options:
  --cyclic            blend last frames into the lead-in so the clip loops (end = same phase as start)
  --blend N           loop blend length in output frames (default 6)
  --xy MODE           root XY handling: zero | detrend | keep0 (default keep0: relative to first frame)
  --speed F           time scale (2 = twice as fast)
  --ground-pct P      percentile of lowest-body-point height placed at z=0 (default 4)
  --dz D              extra hips Z offset (m)
  --yaw DEG           extra yaw added after auto-facing (-Y)
  --nofacing          do not auto-normalise start facing
  --repeat N          repeat the (cyclic) clip N times
  --legspread D / --armspread D   constant outward abduction in degrees
  --hold N            hold last pose N extra frames
  --out FILE
BVH files are parsed as plain data only.
"""
import bpy, sys, os, math, argparse
from mathutils import Matrix, Vector, Quaternion

HERE = os.path.dirname(os.path.abspath(__file__))
argv = sys.argv[sys.argv.index("--") + 1:]
ap = argparse.ArgumentParser()
ap.add_argument("target"); ap.add_argument("src"); ap.add_argument("name")
ap.add_argument("start", type=int); ap.add_argument("end", type=int)
ap.add_argument("--cyclic", action="store_true"); ap.add_argument("--blend", type=int, default=6)
ap.add_argument("--xy", default="keep0"); ap.add_argument("--speed", type=float, default=1.0)
ap.add_argument("--ground-pct", type=float, default=4.0); ap.add_argument("--dz", type=float, default=0.0)
ap.add_argument("--yaw", type=float, default=0.0); ap.add_argument("--nofacing", action="store_true")
ap.add_argument("--hold", type=int, default=0); ap.add_argument("--repeat", type=int, default=1)
ap.add_argument("--legspread", type=float, default=0.0); ap.add_argument("--armspread", type=float, default=0.0)
ap.add_argument("--out", default=os.path.join(HERE, "anim_library.blend"))
A = ap.parse_args(argv)

# ---------------------------------------------------------------- BVH parse
def parse_bvh(path):
    txt = open(path).read()
    head, motion = txt.split("MOTION")
    toks = head.replace("{", " { ").replace("}", " } ").split()
    joints = []; stack = []; i = 0
    while i < len(toks):
        t = toks[i]
        if t in ("ROOT", "JOINT"):
            j = dict(name=toks[i + 1], parent=stack[-1] if stack else None, offset=None, chan=[], children=[])
            joints.append(j)
            if j["parent"] is not None: joints[j["parent"]]["children"].append(len(joints) - 1)
            stack.append(len(joints) - 1); i += 2
        elif t == "End":  # End Site { OFFSET .. }
            stack.append(None); i += 2
        elif t == "OFFSET":
            if stack[-1] is not None:
                joints[stack[-1]]["offset"] = Vector((float(toks[i + 1]), float(toks[i + 2]), float(toks[i + 3])))
            i += 4
        elif t == "CHANNELS":
            n = int(toks[i + 1]); joints[stack[-1]]["chan"] = toks[i + 2:i + 2 + n]; i += 2 + n
        elif t == "}":
            stack.pop(); i += 1
        else:
            i += 1
    lines = motion.strip().split("\n")
    nfr = int(lines[0].split()[1]); ft = float(lines[1].split()[2])
    data = [list(map(float, l.split())) for l in lines[2:2 + nfr]]
    return joints, data, ft

joints, data, ftime = parse_bvh(A.src)
src_fps = 1.0 / ftime
JI = {j["name"]: i for i, j in enumerate(joints)}
# BVH(Y up, +Z fwd, +X left) -> Blender (Z up, -Y fwd, +X left)
M = Matrix(((1, 0, 0), (0, 0, -1), (0, 1, 0)))
RX = lambda a: Matrix.Rotation(math.radians(a), 3, 'X')
RY = lambda a: Matrix.Rotation(math.radians(a), 3, 'Y')
RZ = lambda a: Matrix.Rotation(math.radians(a), 3, 'Z')
AX = {"X": RX, "Y": RY, "Z": RZ}
cache = {}
def src_frame(f):
    """-> (list of world rotations (3x3, target space) per joint, hips pos target space)"""
    f = max(0, min(len(data) - 1, f))
    if f in cache: return cache[f]
    row = data[f]; c = 0; world = [None] * len(joints); pos = None
    for i, j in enumerate(joints):
        R = Matrix.Identity(3); p = Vector((0, 0, 0))
        for ch in j["chan"]:
            v = row[c]; c += 1
            if ch.endswith("position"):
                p["XYZ".index(ch[0])] = v
            else:
                R = R @ AX[ch[0]](v)
        if j["parent"] is None:
            world[i] = R; pos = p
        else:
            world[i] = world[j["parent"]] @ R
    out = ([M @ w @ M.transposed() for w in world], M @ pos)
    cache[f] = out
    return out

# ---------------------------------------------------------------- target
bpy.ops.wm.open_mainfile(filepath=A.out if os.path.exists(A.out) else A.target)
scene = bpy.context.scene
scene.render.fps = 30
arm = bpy.data.objects["Armature"]
bones = arm.data.bones
P = "mixamorig:"
Rrest = {b.name[len(P):]: b.matrix_local.to_3x3() for b in bones}
Hrest = {b.name[len(P):]: b.head_local.copy() for b in bones}
Par = {b.name[len(P):]: (b.parent.name[len(P):] if b.parent else None) for b in bones}
order = [b.name[len(P):] for b in bones]  # parents precede children

# target bone -> source joint
MAP = {"Hips": "Hips", "Spine": "LowerBack", "Spine1": "Spine", "Spine2": "Spine1", "Neck": "Neck1", "Head": "Head"}
for s in ("Left", "Right"):
    for t, sj in (("Shoulder", "Shoulder"), ("Arm", "Arm"), ("ForeArm", "ForeArm"), ("Hand", "Hand"),
                  ("UpLeg", "UpLeg"), ("Leg", "Leg"), ("Foot", "Foot"), ("ToeBase", "ToeBase")):
        MAP[s + t] = s + sj
# rest-direction alignment only where rest poses differ (A-pose arms vs T-pose)
ALIGN = {}
for s, sg in (("Left", 1), ("Right", -1)):
    ALIGN[s + "Shoulder"] = (Hrest[s + "Arm"] - Hrest[s + "Shoulder"], Vector((sg, 0, 0)))
    ALIGN[s + "Arm"] = (Hrest[s + "ForeArm"] - Hrest[s + "Arm"], Vector((sg, 0, 0)))
    ALIGN[s + "ForeArm"] = (Hrest[s + "Hand"] - Hrest[s + "ForeArm"], Vector((sg, 0, 0)))
    ALIGN[s + "Hand"] = (Hrest[s + "HandMiddle1"] - Hrest[s + "Hand"], Vector((sg, 0, 0)))
Crot = {k: a.normalized().rotation_difference(b.normalized()).to_matrix() for k, (a, b) in ALIGN.items()}
Rtgt0 = {k: Crot.get(k, Matrix.Identity(3)) @ Rrest[k] for k in MAP}

# scale from leg length
def srclen(a, b): return joints[JI[b]]["offset"].length
src_leg = joints[JI["LeftLeg"]]["offset"].length + joints[JI["LeftFoot"]]["offset"].length
tgt_leg = (Hrest["LeftLeg"] - Hrest["LeftUpLeg"]).length + (Hrest["LeftFoot"] - Hrest["LeftLeg"]).length
SCALE = tgt_leg / src_leg

# ground contact points (rest-space points attached to bones, with margin radius)
PTS = []
for s, sg in (("Left", 1), ("Right", -1)):
    PTS.append((s + "Foot", Vector((sg * 0.12, -0.02, 0.0)), 0.0))       # heel
    PTS.append((s + "ToeBase", Vector((sg * 0.12, -0.30, 0.0)), 0.0))    # toe tip
    PTS.append((s + "Hand", Hrest[s + "Hand"], 0.04))
    PTS.append((s + "ForeArm", Hrest[s + "ForeArm"], 0.05))
PTS += [("Hips", Hrest["Hips"], 0.12), ("Spine2", Hrest["Spine2"], 0.14), ("Head", Hrest["Head"] + Vector((0, 0, 0.1)), 0.12),
        ("Head", Hrest["Head"], 0.12)]

# ---------------------------------------------------------------- sampling
step = src_fps / 30.0 * A.speed
nout = int(round((A.end - A.start) / step))
if not A.cyclic: nout += 1  # include the end frame
facing_rot = Matrix.Identity(3)
if not A.nofacing:
    w0, _ = src_frame(A.start)
    fwd = w0[JI["Hips"]] @ Vector((0, -1, 0)); fwd.z = 0
    if fwd.length > 1e-4:
        ang = math.atan2(fwd.y, fwd.x); want = -math.pi / 2
        facing_rot = Matrix.Rotation(want - ang, 3, 'Z')
facing_rot = Matrix.Rotation(math.radians(A.yaw), 3, 'Z') @ facing_rot

def sample(fi):
    """fractional source frame -> dict bone->Quaternion basis, hips location basis (before xy/z fix) as armature-space pos"""
    f0 = int(math.floor(fi)); t = fi - f0
    w_a, p_a = src_frame(f0)
    if t > 1e-6:
        w_b, p_b = src_frame(f0 + 1)
        rots = [wa.to_quaternion().slerp(wb.to_quaternion(), t).to_matrix() for wa, wb in zip(w_a, w_b)]
        pos = p_a.lerp(p_b, t)
    else:
        rots, pos = w_a, p_a
    return [facing_rot @ r for r in rots], facing_rot @ pos * SCALE

def retarget_pose(rots):
    """-> dict bone -> armature-space pose rotation for mapped bones"""
    out = {k: rots[JI[sj]] @ Rtgt0[k] for k, sj in MAP.items()}
    # constant abduction so the chunky rig does not cross legs / clip arms into torso
    for side, sg in (("Left", 1), ("Right", -1)):
        for grp, ang in ((("UpLeg", "Leg"), A.legspread), (("Arm", "ForeArm", "Hand"), A.armspread)):
            if ang:
                Rs = Matrix.Rotation(math.radians(-sg * ang), 3, 'Y')
                for g in grp: out[side + g] = Rs @ out[side + g]
    return out

def basis_quats(Rpose):
    q = {}
    for k in order:
        if k not in MAP: continue
        p = Par[k]
        if p is None: B = Rrest[k].inverted() @ Rpose[k]
        else:
            Rp = Rpose.get(p, Rrest[p]); B = Rrest[k].inverted() @ Rrest[p] @ Rp.inverted() @ Rpose[k]
        q[k] = B.to_quaternion()
    return q

def body_min_z(Rpose, hips_pos):
    pos = {}; Rp = {k: Rpose.get(k, None) for k in order}
    for k in order:
        if Rp[k] is None: Rp[k] = Rp[Par[k]] @ Rrest[Par[k]].inverted() @ Rrest[k]
    for k in order:
        p = Par[k]
        pos[k] = hips_pos.copy() if p is None else pos[p] + Rp[p] @ Rrest[p].inverted() @ (Hrest[k] - Hrest[p])
    zs = []
    for b, pt, r in PTS:
        w = pos[b] + Rp[b] @ Rrest[b].inverted() @ (pt - Hrest[b])
        zs.append(w.z - r)
    return min(zs)

frames = []  # per k: (quats, hips pos)
rawxy = []
for k in range(nout):
    fi = A.start + k * step
    rots, pos = sample(fi)
    rawxy.append((pos.x, pos.y))
    if A.cyclic and A.blend > 0 and k >= nout - A.blend:
        w = (k - (nout - A.blend) + 1) / (A.blend + 1)
        r2, p2 = sample(fi - nout * step)
        rots = [a.to_quaternion().slerp(b.to_quaternion(), w).to_matrix() for a, b in zip(rots, r2)]
        pos = pos.lerp(p2, w)
    frames.append((rots, pos))

# root XY
n = len(frames)
xs = [r[0] for r in rawxy]; ys = [r[1] for r in rawxy]
def detrend(v, i0):
    if n < 2: return [0] * n
    if A.cyclic:
        endp = sample(A.start + nout * step)[1]
        slope = ((endp.x if i0 == 0 else endp.y) - v[0]) / nout
    else:
        slope = (v[-1] - v[0]) / (n - 1)
    m = sum(v[i] - slope * i for i in range(n)) / n
    return [v[i] - slope * i - m for i in range(n)]
if A.xy == "zero": X = [0] * n; Y = [0] * n
elif A.xy == "detrend": X = detrend(xs, 0); Y = detrend(ys, 1)
else: X = [x - xs[0] for x in xs]; Y = [y - ys[0] for y in ys]

poses = []
zmins = []
for k, (rots, pos) in enumerate(frames):
    Rp = retarget_pose(rots)
    hp = Vector((X[k], Y[k], pos.z))
    # keep hips XY around the rig's rest XY
    hp.x += Hrest["Hips"].x; hp.y += Hrest["Hips"].y
    poses.append((Rp, hp)); zmins.append(body_min_z(Rp, hp))
poses = poses * A.repeat; nout = len(poses)
zs = sorted(zmins)
pi = max(0, min(len(zs) - 1, int(len(zs) * A.ground_pct / 100.0)))
DZ = -zs[pi] + A.dz
print(f"SCALE {SCALE:.4f} frames {nout} dz {DZ:.3f} zmin range {zs[0]:.3f}..{zs[-1]:.3f}")

# ---------------------------------------------------------------- write action
for a in list(bpy.data.actions):
    if a.name == A.name: bpy.data.actions.remove(a)
act = bpy.data.actions.new(A.name); act.use_fake_user = True
arm.animation_data_create()
for pb in arm.pose.bones: pb.rotation_mode = 'QUATERNION'
allq = {k: [] for k in MAP}; locs = []
prev = {}
total = nout + A.hold
for k in range(total):
    Rp, hp = poses[min(k, nout - 1)]
    qs = basis_quats(Rp)
    for key, q in qs.items():
        if key in prev and prev[key].dot(q) < 0: q = Quaternion((-q.w, -q.x, -q.y, -q.z))
        prev[key] = q; allq[key].append(q)
    h = Vector((hp.x, hp.y, hp.z + DZ))
    locs.append(Rrest["Hips"].inverted() @ (h - Hrest["Hips"]))

def add_curve(path, idx, grp, vals):
    fc = act.fcurves.new(path, index=idx, action_group=grp)
    fc.keyframe_points.add(len(vals))
    co = []
    for i, v in enumerate(vals): co += [1 + i, v]
    fc.keyframe_points.foreach_set("co", co)
    for kp in fc.keyframe_points: kp.interpolation = 'LINEAR'
    fc.update()
for key, qlist in allq.items():
    bn = P + key
    for i in range(4): add_curve(f'pose.bones["{bn}"].rotation_quaternion', i, bn, [q[i] for q in qlist])
for i in range(3): add_curve(f'pose.bones["{P}Hips"].location', i, P + "Hips", [l[i] for l in locs])
act.use_frame_range = True; act.frame_start = 1; act.frame_end = total
if A.cyclic and hasattr(act, "use_cyclic"): act.use_cyclic = True
act["source_file"] = os.path.basename(A.src); act["source_frames"] = f"{A.start}-{A.end}"
scene.frame_start = 1; scene.frame_end = max(scene.frame_end, total)
bpy.ops.wm.save_as_mainfile(filepath=A.out)
print(f"DONE {A.name} {total} frames -> {A.out}")
