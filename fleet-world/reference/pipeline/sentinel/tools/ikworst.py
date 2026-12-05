import sys, math; sys.path.insert(0, "/home/claude/droids/sentinel/anims")
import sclips as C, numpy as np
me = C.bpy.data.objects["Sentinel"]; gi = me.vertex_groups["Body"].index
C.BODY_VERTS = np.array([tuple(v.co) for v in me.data.vertices if any(g.group == gi and g.weight > 0.5 for g in v.groups)])
for name in sys.argv[sys.argv.index("--") + 1:]:
    fr, fn, cy = getattr(C, name)(); C.reset_legs(); fn(0)
    we = (0,); wp = (0,)
    for i in range(fr):
        p = fn(i)
        for L in C.LEGS:
            if L.err > we[0]: we = (round(L.err, 4), i, L.k, np.round(L.phi - L.phr, 2).tolist())
            if L.pen > wp[0]: wp = (round(L.pen, 4), i, L.k, np.round(L.phi - L.phr, 2).tolist())
    print("W", name, "err", we, "pen", wp)
