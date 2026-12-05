import bpy, numpy as np
o=bpy.data.objects["ClaudeDroid"]; me=o.data
co=np.array([v.co for v in me.vertices])
print("TOTAL", co.min(0).round(3), co.max(0).round(3), len(me.polygons))
print("MATS",[m.name for m in me.materials])
names=[g.name for g in o.vertex_groups]
gi=np.array([max(v.groups,key=lambda g:g.weight).group if v.groups else -1 for v in me.vertices])
for i,n in enumerate(names):
    c=co[gi==i]
    if len(c): print(n[10:].ljust(18), len(c), c.min(0).round(3), c.max(0).round(3), np.percentile(c,5,0).round(3), np.percentile(c,95,0).round(3))
print([o.name for o in bpy.data.objects])
