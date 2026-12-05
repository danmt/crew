import bpy, collections
me = bpy.data.objects["Sentinel"].data; me.calc_loop_triangles()
uv = me.uv_layers[0].data if me.uv_layers else None
try: me.calc_normals_split()
except Exception: pass
per = collections.defaultdict(set)
vg = {g.index: g.name for g in bpy.data.objects["Sentinel"].vertex_groups}
for p in me.polygons:
    m = me.materials[p.material_index].name
    for li in p.loop_indices:
        l = me.loops[li]; n = tuple(round(x, 3) for x in l.normal); u = tuple(round(x, 4) for x in uv[li].uv) if uv else ()
        v = me.vertices[l.vertex_index]; g = vg[max(v.groups, key=lambda g: g.weight).group] if len(v.groups) else "?"
        g = "Leg" if g.startswith("Leg") else ("Eye" if g.startswith("Eye") else g)
        per[(m, g)].add((l.vertex_index, n, u))
for k, v in sorted(per.items(), key=lambda kv: -len(kv[1])): print("V", len(v), k)
