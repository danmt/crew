import bpy, numpy as np
o = bpy.data.objects["Sentinel"]; me = o.data; uv = me.uv_layers[0].data
mi = [m.name for m in me.materials].index("SentinelEye")
rows = []
for p in me.polygons:
    if p.material_index != mi: continue
    for li in p.loop_indices:
        v = me.vertices[me.loops[li].vertex_index].co
        if abs(v.z - 1.16) < 0.13 and abs(v.x) < 0.13: rows.append((round(v.y, 3), round(v.x, 3), round(v.z, 3), tuple(round(c, 3) for c in uv[li].uv)))
rows.sort()
for r in rows[:8]: print("UV", r)
print("UV n", len(rows))
