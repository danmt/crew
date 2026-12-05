import bpy, numpy as np
arm = bpy.data.objects["Armature"]; ob = bpy.data.objects["Sentinel"]; sc = bpy.context.scene
gi = ob.vertex_groups["Body"].index
body = np.array([any(g.group == gi and g.weight > 0.5 for g in v.groups) for v in ob.data.vertices])
for name in ("Idle", "Working", "Sleep", "Death", "Walk", "Run"):
    act = bpy.data.actions[name]; arm.animation_data.action = act
    n = int(act.frame_range[1]); lo = np.array([9.0] * 3); hi = -lo; blo = lo.copy(); bhi = hi.copy(); zs = []
    for f in range(1, n + 1, 3):
        sc.frame_set(f); dg = bpy.context.evaluated_depsgraph_get(); me = ob.evaluated_get(dg).to_mesh()
        co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3) @ np.array(ob.matrix_world.to_3x3()).T
        lo = np.minimum(lo, co.min(0)); hi = np.maximum(hi, co.max(0)); blo = np.minimum(blo, co[body].min(0)); bhi = np.maximum(bhi, co[body].max(0))
        ob.evaluated_get(dg).to_mesh_clear()
    print("FP %-8s all x[%.2f %.2f] y[%.2f %.2f] z[%.2f %.2f] | body x[%.2f %.2f] y[%.2f %.2f] z[%.2f %.2f]" % ((name,) + tuple(np.array([lo[0], hi[0], lo[1], hi[1], lo[2], hi[2], blo[0], bhi[0], blo[1], bhi[1], blo[2], bhi[2]]))))
