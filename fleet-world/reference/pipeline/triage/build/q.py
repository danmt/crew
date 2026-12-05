import bpy, bmesh
from collections import Counter
from mathutils.bvhtree import BVHTree
from mathutils import Vector
o = bpy.data.objects["GrokDroid"]; me = o.data
names = [m.name for m in me.materials]
c = Counter()
for p in me.polygons:
    x, y, z = p.center
    if 0.04 < x < 0.26 and 0.5 < z < 0.86: c[names[p.material_index]] += 1
print("THIGH MATS", dict(c))
# inward-facing check: per connected island, signed volume < 0 means normals point inward
bm = bmesh.new(); bm.from_mesh(me)
seen = set(); bad = []
for f in bm.faces:
    if f.index in seen: continue
    st = [f]; isl = []; seen.add(f.index)
    while st:
        g = st.pop(); isl.append(g)
        for e in g.edges:
            for h in e.link_faces:
                if h.index not in seen: seen.add(h.index); st.append(h)
    vol = 0.0
    for g in isl:
        vs = [v.co for v in g.verts]
        for i in range(1, len(vs) - 1): vol += vs[0].dot(vs[i].cross(vs[i + 1])) / 6
    if vol < -1e-7:
        cen = sum((g.calc_center_median() for g in isl), Vector()) / len(isl)
        bad.append((round(vol * 1e6, 2), tuple(round(a, 3) for a in cen), names[isl[0].material_index], len(isl)))
print("INVERTED", len(bad))
for b_ in sorted(bad)[:40]: print("  ", b_)
