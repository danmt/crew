import bpy, bmesh
from mathutils import Vector
o=bpy.data.objects["ClaudeDroid"]; bm=bmesh.new(); bm.from_mesh(o.data)
bm.verts.ensure_lookup_table()
seen=set(); bad=0
for f0 in bm.faces:
    if f0.index in seen: continue
    st=[f0]; isl=[]; seen.add(f0.index)
    while st:
        f=st.pop(); isl.append(f)
        for e in f.edges:
            for g in e.link_faces:
                if g.index not in seen: seen.add(g.index); st.append(g)
    vol=sum(f.verts[0].co.dot(f.verts[i].co.cross(f.verts[i+1].co)) for f in isl for i in range(1,len(f.verts)-1))/6
    nm=sum(1 for f in isl for e in f.edges if not e.is_manifold)
    c=sum((f.calc_center_median() for f in isl),Vector())/len(isl)
    if vol<=0 or nm: bad+=1; print("BAD island faces",len(isl),"vol",round(vol,7),"nonmanifold",nm,"at",tuple(round(x,3) for x in c))
print("CHECK done bad",bad)
