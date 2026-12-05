# bl.sh -b x_a.blend --python popcheck.py -- Clip[,Clip] : biggest frame-to-frame world rotation jumps per bone
import bpy, sys, math
clips = sys.argv[sys.argv.index("--") + 1:][0].split(",")
arm = [o for o in bpy.data.objects if o.type == "ARMATURE"][0]; ad = arm.animation_data
for tr in ad.nla_tracks: tr.mute = True
for c in clips:
    act = bpy.data.actions[c]; ad.action = act; f0, f1 = map(int, act.frame_range)
    prev = None; jumps = []
    for f in range(f0, f1 + 1):
        bpy.context.scene.frame_set(f)
        cur = {pb.name: pb.matrix.to_quaternion() for pb in arm.pose.bones}
        if prev:
            for n, q in cur.items():
                if n == "Rotor": continue
                d = math.degrees(q.rotation_difference(prev[n]).angle)
                if d > 180: d = 360 - d
                jumps.append((round(d, 1), f, n))
        prev = cur
    jumps.sort(reverse=True)
    med = sorted(j[0] for j in jumps)[len(jumps) // 2]
    print("POP", c, "median", med, "top", jumps[:12], flush=True)
