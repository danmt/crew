import bpy, math
from mathutils import Vector
o = bpy.data.objects["Sentinel"]; me = o.data
for mi, m in enumerate(me.materials):
    if m.name not in ("Hull", "HullLight"): continue
    bad = []
    for p in me.polygons:
        if p.material_index != mi: continue
        c = p.center
        if c.y < -0.45 or c.y > 0.5 or c.z < 1.4: continue
        r = Vector((c.x, 0, c.z - 1.55))
        if r.length < 0.2: continue
        d = p.normal.dot(r.normalized())
        bad.append((round(d, 2), round(r.length, 3)))
    neg = [b for b in bad if b[0] < -0.3]
    print("NCHK", m.name, len(bad), "inward", len(neg), sorted(neg)[:6], "maxr", max(b[1] for b in bad))
