import bpy
o = bpy.data.objects["Sentinel"]; me = o.data; uv = me.uv_layers[0].data
gi = o.vertex_groups["MainEye"].index
vs = {v.index for v in me.vertices if any(g.group == gi and g.weight > 0.5 for g in v.groups)}
best = []
for p in me.polygons:
    for li in p.loop_indices:
        vi = me.loops[li].vertex_index
        if vi in vs: best.append((round(me.vertices[vi].co.y, 4), tuple(round(c, 3) for c in me.vertices[vi].co), tuple(round(c, 3) for c in uv[li].uv)))
best.sort(); print("ME n", len(vs)); [print("ME", b) for b in best[:4]]
ys = [b[0] for b in best]; print("ME yrange", min(ys), max(ys))
