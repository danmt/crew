import bpy, sys
p = sys.argv[sys.argv.index("--") + 1:][0]
bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=p)
arm = [o for o in bpy.data.objects if o.type == "ARMATURE"][0]
ad = arm.animation_data; print("ACTS", [a.name for a in bpy.data.actions])
for tr in ad.nla_tracks: tr.mute = True
import math
for a in bpy.data.actions:
    if not a.name.startswith("Working"): continue
    ad.action = a; f0, f1 = map(int, a.frame_range); prev = None; J = []
    for f in range(f0, f1 + 1):
        bpy.context.scene.frame_set(f); cur = {pb.name: pb.matrix.to_quaternion() for pb in arm.pose.bones}
        if prev:
            for n, q in cur.items():
                if n == "Rotor": continue
                d = math.degrees(q.rotation_difference(prev[n]).angle); J.append((round(min(d, 360 - d), 1), f, n))
        prev = cur
    J.sort(reverse=True); print("POPGLB", a.name, J[:10])
