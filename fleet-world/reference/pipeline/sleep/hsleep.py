# Adds a looping "Sleep" clip (4 s, 30 fps) to a mixamo-rigged humanoid: a powered-down slump on top of Idle frame 1, with slow breathing.
# Usage: bl.sh -b in_a.blend --python hsleep.py -- out.blend
import bpy, math, sys
from mathutils import Matrix, Vector
arm = bpy.data.objects["Armature"]; ad = arm.animation_data; P = arm.pose.bones
if "Sleep" in bpy.data.actions:
    for t in list(ad.nla_tracks):
        if t.name == "Sleep": ad.nla_tracks.remove(t)
    bpy.data.actions.remove(bpy.data.actions["Sleep"])
for t in ad.nla_tracks: t.mute = True
W2A = arm.matrix_world.inverted().to_3x3()
def ax(v): return (W2A @ Vector(v)).normalized()
X, Y = ax((1, 0, 0)), ax((0, 1, 0))
m = "mixamorig:"
# world-axis rotations, degrees. Droid faces -Y; +X about X tilts the top forward; its left side is +X.
def slump(b):   # b = breathing phase value in [-1, 1]
    return [("Spine", X, 7 + 0.6 * b), ("Spine1", X, 6 + 0.6 * b), ("Spine2", X, 4 + 1.2 * b), ("Neck", X, 10), ("Head", X, 24 + 2.0 * b),
            ("LeftShoulder", Y, 7), ("RightShoulder", Y, -7),
            ("LeftArm", X, -9), ("RightArm", X, -9), ("LeftForeArm", X, -24), ("RightForeArm", X, -24),
            ("LeftHand", X, -12), ("RightHand", X, -12),
            ("LeftUpLeg", X, -15), ("RightUpLeg", X, -15), ("LeftLeg", X, 30), ("RightLeg", X, 30),
            ("LeftFoot", X, -15), ("RightFoot", X, -15)]
order = [b.name for b in arm.data.bones]   # parents come first
def feet_z():
    mw = arm.matrix_world
    return min((mw @ P[m + n].head).z for n in ("LeftToeBase", "RightToeBase", "LeftFoot", "RightFoot"))
idle = bpy.data.actions["Idle"]; sc = bpy.context.scene
NF = 120; keys = {}
for f in range(0, NF + 1, 10):
    b = math.sin(2 * math.pi * f / NF)
    ad.action = idle; sc.frame_set(1); bpy.context.view_layer.update()
    z0 = feet_z()
    rots = {m + n: (a, d) for n, a, d in slump(b)}
    for n in order:
        if n in rots:
            a, d = rots[n]; pb = P[n]; h = pb.head.copy()
            pb.matrix = Matrix.Translation(h) @ Matrix.Rotation(math.radians(d), 4, a) @ Matrix.Translation(-h) @ pb.matrix
            bpy.context.view_layer.update()
    rise = feet_z() - z0                      # knees bent lift the feet: lower the hips so they stay planted
    hp = P[m + "Hips"]; down = W2A @ Vector((0, 0, -(rise + 0.004 * (1 + b))))
    hp.matrix = Matrix.Translation(down) @ hp.matrix; bpy.context.view_layer.update()
    keys[f] = {pb.name: pb.matrix_basis.copy() for pb in P}
act = bpy.data.actions.new("Sleep"); ad.action = act
for f, pose in keys.items():
    for pb in P:
        loc, q, s = pose[pb.name].decompose()
        pb.rotation_mode = pb.rotation_mode  # keep
        pb.location = loc
        if pb.rotation_mode == "QUATERNION": pb.rotation_quaternion = q; pb.keyframe_insert("rotation_quaternion", frame=f + 1)
        else: pb.rotation_euler = q.to_euler(pb.rotation_mode); pb.keyframe_insert("rotation_euler", frame=f + 1)
        pb.keyframe_insert("location", frame=f + 1)
act.use_fake_user = True
tr = ad.nla_tracks.new(); tr.name = "Sleep"; st = tr.strips.new("Sleep", 1, act); st.name = "Sleep"; tr.mute = True
ad.action = None
print("SLEEP keys", len(keys), "rotmode", P[m + "Head"].rotation_mode)
out = sys.argv[sys.argv.index("--") + 1:][0]; bpy.ops.wm.save_as_mainfile(filepath=out); print("SAVED", out)
