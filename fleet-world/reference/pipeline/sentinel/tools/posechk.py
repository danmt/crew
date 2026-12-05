import bpy
arm = bpy.data.objects["Armature"]; sc = bpy.context.scene
for tr in arm.animation_data.nla_tracks:
    arm.animation_data.action = bpy.data.actions[tr.name]; sc.frame_set(10)
    pb = arm.pose.bones
    print("PC", tr.name, "MainEye", tuple(round(x, 3) for x in (arm.matrix_world @ pb["MainEye"].head)), "Body", tuple(round(x, 3) for x in pb["Body"].head), "Leg0_0", tuple(round(x,3) for x in pb["Leg0_0"].tail))
