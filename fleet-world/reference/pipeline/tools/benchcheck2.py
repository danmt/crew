# bl.sh -b x_a.blend --python benchcheck.py -- EDGE [Clip] : penetration of the standard bench and floor, per clip
import bpy, sys, numpy as np
a = sys.argv[sys.argv.index("--") + 1:]; E = float(a[0]); clips = a[1].split(",") if len(a) > 1 else ["Working"]
arm = [o for o in bpy.data.objects if o.type == "ARMATURE"][0]
meshes = [o for o in bpy.data.objects if o.type == "MESH" and o.find_armature() == arm]
import json, os
BX = json.load(open(os.environ.get("BOXES", "bench/out/workbench_boxes.json")))
boxes = {b[0]: ((b[1], b[2]), (b[3] + E, b[4] + E), (b[5], b[6])) for b in BX}
ad = arm.animation_data
for c in clips:
    act = bpy.data.actions[c]
    for tr in ad.nla_tracks: tr.mute = True
    ad.action = act
    f0, f1 = map(int, act.frame_range); worst = {}; floor = 0.0
    for f in range(f0, f1 + 1, 1):
        bpy.context.scene.frame_set(f); dg = bpy.context.evaluated_depsgraph_get()
        for o in meshes:
            oe = o.evaluated_get(dg); m = oe.to_mesh()
            v = np.empty(len(m.vertices) * 3); m.vertices.foreach_get("co", v); v = v.reshape(-1, 3)
            M = np.array(o.matrix_world); v = v @ M[:3, :3].T + M[:3, 3]; oe.to_mesh_clear()
            floor = min(floor, v[:, 2].min())
            for k, (bx, by, bz) in boxes.items():
                ins = (v[:, 0] > bx[0]) & (v[:, 0] < bx[1]) & (v[:, 1] > by[0]) & (v[:, 1] < by[1]) & (v[:, 2] > bz[0]) & (v[:, 2] < bz[1])
                if ins.any():
                    p = v[ins]; d = np.minimum.reduce([p[:, 0] - bx[0], bx[1] - p[:, 0], p[:, 1] - by[0], by[1] - p[:, 1], p[:, 2] - bz[0], bz[1] - p[:, 2]]).max()
                    if d > worst.get(k, (0, 0, 0))[0]:
                        idx = np.nonzero(ins)[0]; dd = np.minimum.reduce([p[:, 0] - bx[0], bx[1] - p[:, 0], p[:, 1] - by[0], by[1] - p[:, 1], p[:, 2] - bz[0], bz[1] - p[:, 2]])
                        vi = int(idx[int(dd.argmax())]); gs = o.data.vertices[vi].groups
                        g = o.vertex_groups[max(gs, key=lambda g: g.weight).group].name if len(gs) else "?"
                        worst[k] = (round(float(d), 4), f, g, [round(float(x), 3) for x in v[vi]], len(o.data.vertices), len(v))
    worst = {k: v[:4] for k, v in worst.items() if v[0] > 0.003}
    print("CHECK", c, "floor_min", round(float(floor), 4), "bench_pen(depth,frame)", worst, flush=True)
