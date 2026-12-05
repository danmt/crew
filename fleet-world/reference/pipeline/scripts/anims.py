# Usage: bl.sh -b --python anims.py -- rigged.blend out.blend
# Adds procedural test/preview actions on the mixamorig skeleton: Idle, Wave, Walk, PoseTest.
import bpy, sys, math
from mathutils import Euler, Quaternion, Vector, Matrix

argv = sys.argv[sys.argv.index("--") + 1:]
bpy.ops.wm.open_mainfile(filepath=argv[0]); out = argv[1]
arm = bpy.data.objects["Armature"]
P = "mixamorig:"
sc = bpy.context.scene
sc.render.fps = 30
if arm.animation_data:
    for t in list(arm.animation_data.nla_tracks): arm.animation_data.nla_tracks.remove(t)
for a_ in list(bpy.data.actions): bpy.data.actions.remove(a_)
pb = arm.pose.bones
for p in pb: p.rotation_mode = "QUATERNION"

def world_rot(bone_name, axis, deg):
    """Euler in pose-bone local space that rotates the bone by deg about a WORLD axis (rest frame)."""
    bone = arm.data.bones[P + bone_name]
    R = bone.matrix_local.to_3x3()
    q = Quaternion(Vector(axis), math.radians(deg))
    local = R.inverted() @ q.to_matrix() @ R
    return local.to_euler("XYZ")

def key(frame, poses):
    for p in pb:
        p.rotation_quaternion = (1, 0, 0, 0)
        p.location = (0, 0, 0)
    for name, rots in poses.items():
        if name == "_loc":
            continue
        m = Matrix.Identity(3)
        for axis, deg in rots:
            m = world_rot(name, axis, deg).to_matrix() @ m
        pb[P + name].rotation_quaternion = m.to_quaternion()
    if "_loc" in poses:
        pb[P + "Hips"].location = arm.data.bones[P + "Hips"].matrix_local.to_3x3().inverted() @ Vector(poses["_loc"])
    for p in pb:
        p.keyframe_insert("rotation_quaternion", frame=frame)
        p.keyframe_insert("location", frame=frame)

X, Yax, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)

def new_action(name):
    arm.animation_data_create()
    a = bpy.data.actions.new(name); a.use_fake_user = True
    arm.animation_data.action = a
    return a

# arms-down base (A-pose ~ 61deg below horizontal; bring arms to the sides a bit)
def arms_relaxed(extra=0):
    return {"LeftArm": [(Yax, 18 + extra)], "RightArm": [(Yax, -18 - extra)]}

acts = []
# Idle: breathing + slight sway + head look
a = new_action("Idle"); acts.append(a)
for f, t in [(1, 0), (30, 1), (60, 0)]:
    p = arms_relaxed()
    p["Spine1"] = [(X, 2 * t)]; p["Spine2"] = [(X, -1.5 * t)]
    p["Head"] = [(Z, 8 * t - 4)]; p["_loc"] = (0, 0, -0.008 * t)
    p["LeftForeArm"] = [(X, -6 * t)]; p["RightForeArm"] = [(X, -6 * t)]
    key(f, p)
a.frame_range = (1, 60)

# Wave: right arm up waving
a = new_action("Wave"); acts.append(a)
for i, f in enumerate(range(1, 62, 10)):
    p = arms_relaxed()
    p["RightArm"] = [(Yax, 95), (X, -15)]
    p["RightForeArm"] = [(Yax, 25 + (25 if i % 2 else -25))]
    p["Head"] = [(Z, -10)]
    p["Spine2"] = [(Yax, -3)]
    key(f, p)
a.frame_range = (1, 61)

# Walk cycle
a = new_action("Walk"); acts.append(a)
N = 32
for i in range(0, N + 1, 4):
    ph = 2 * math.pi * i / N
    s = math.sin(ph); c = math.cos(ph)
    p = arms_relaxed(6)
    p["LeftUpLeg"] = [(X, -28 * s)]
    p["RightUpLeg"] = [(X, 28 * s)]
    p["LeftLeg"] = [(X, 35 * max(0, -c) + 5)]
    p["RightLeg"] = [(X, 35 * max(0, c) + 5)]
    p["LeftFoot"] = [(X, -8 * s)]
    p["RightFoot"] = [(X, 8 * s)]
    p["LeftArm"] += [(X, 22 * s)]
    p["RightArm"] += [(X, -22 * s)]
    p["LeftForeArm"] = [(X, -15)]
    p["RightForeArm"] = [(X, -15)]
    p["Spine1"] = [(Z, 5 * s)]
    p["_loc"] = (0, 0, -0.02 + 0.02 * abs(c))
    key(i + 1, p)
a.frame_range = (1, N + 1)

# push each action to an NLA track so glTF exports all of them
for a in acts:
    tr = arm.animation_data.nla_tracks.new(); tr.name = a.name
    tr.strips.new(a.name, int(a.frame_range[0]), a)
    tr.mute = True
arm.animation_data.action = None
bpy.ops.wm.save_as_mainfile(filepath=out)
print("ANIMS OK", [a.name for a in acts])
