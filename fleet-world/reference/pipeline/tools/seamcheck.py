import bpy, sys
from mathutils import Vector, Matrix
arm = [o for o in bpy.data.objects if o.type == "ARMATURE"][0]; ad = arm.animation_data
for tr in ad.nla_tracks: tr.mute = True
def pose(act, f, shift=None):
    ad.action = bpy.data.actions[act]; bpy.context.scene.frame_set(f)
    M = {pb.name: pb.matrix.copy() for pb in arm.pose.bones}
    if shift: M = {n: Matrix.Translation(shift) @ m for n, m in M.items()}
    return M
def diff(A, B, skip=("Rotor",)):
    worst = (0, None)
    for n in A:
        if n in skip: continue
        d = max((A[n].col[3].xyz - B[n].col[3].xyz).length, max((A[n].col[i].xyz - B[n].col[i].xyz).length for i in range(3)))
        if d > worst[0]: worst = (round(d, 4), n)
    return worst
cu = bpy.data.actions["ClimbUp"]; n = int(cu.frame_range[1])
print("SEAM idle->climbup", diff(pose("Idle", 1, Vector((0, 0.8, 0))), pose("ClimbUp", 1)))
print("SEAM climbup->working", diff(pose("ClimbUp", n), pose("Working", 1)))
print("SEAM working->climbdown", diff(pose("Working", 1), pose("ClimbDown", 1)))
print("SEAM climbdown->idle", diff(pose("ClimbDown", n), pose("Idle", 1, Vector((0, 0.8, 0)))))
