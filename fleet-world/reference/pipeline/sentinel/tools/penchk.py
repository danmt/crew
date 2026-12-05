import sys, math; sys.path.insert(0, "/home/claude/droids/sentinel/anims")
import sclips as C, numpy as np
me = C.bpy.data.objects["Sentinel"]; gi = me.vertex_groups["Body"].index
C.BODY_VERTS = np.array([tuple(v.co) for v in me.data.vertices if any(g.group == gi and g.weight > 0.5 for g in v.groups)])
NAMES = ["j1", "j2", "j3", "j4", "m12", "m23", "m34", "b0end"]
for name in sys.argv[sys.argv.index("--") + 1:]:
    fr, fn, cy = getattr(C, name)(); C.reset_legs(); fn(0); worst = (0,)
    for i in range(fr):
        p = fn(i)
        for L in C.LEGS:
            phi, tgt, u = p.leg[L.k]; h = p.head(L.b[0])
            r = L.resid(phi, tgt, h, u, p, 0.0)[7:]
            j = int(r.argmin())
            if -r[j] / C.PW > worst[0]: worst = (-r[j] / C.PW, i, L.k, NAMES[j // 2], "floor" if j % 2 == 0 else "hull/skirt")
    print("P", name, worst)
