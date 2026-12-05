# cigcheck.py -- Clip[,Clip]: cigar (+ ember) vs every other part of the droid, per frame, on the evaluated mesh.
# Reports intersecting tri-pairs per body part and the minimum clearance (mm) from the cigar to anything else.
import bpy, sys
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
acts = sys.argv[sys.argv.index("--") + 1].split(",")
sc = bpy.context.scene; ar = bpy.data.objects["Armature"]; me = bpy.data.objects["LeaderDroid"]; em = bpy.data.objects["CigarEmberCap"]
for t in ar.animation_data.nla_tracks: t.mute = True
vg = {g.index: g.name.replace("mixamorig:", "") for g in me.vertex_groups}
part = [vg[max(v.groups, key=lambda g: g.weight).group] if len(v.groups) else "" for v in me.data.vertices]
mats = [m.name for m in me.data.materials]
co0 = np.array([v.co for v in me.data.vertices])
cig = set()
cg_objs = [bpy.data.objects["Cigar"], em]
ALLOWED = {"jaw", "faceplate"}   # the cigar is clenched in the jaw grille (its mouth end is buried there)
print("CIG objects", [o.name for o in cg_objs], "body cigar-material faces", sum(1 for p in me.data.polygons if mats[p.material_index].startswith("Cigar")))
groups = {}
for p in me.data.polygons:
    if p.index in cig: continue
    groups.setdefault(part[p.vertices[0]], []).append(list(p.vertices))
# head faces near the mouth (jaw block / faceplate) are excluded: identify by rest position of the jaw box
def head_allowed(poly):
    c = co0[poly].mean(0); return c[2] < 1.66 and c[1] < -0.08 and abs(c[0]) < 0.11
groups["Head"] = [f for f in groups.get("Head", []) if not head_allowed(f)]
for act in acts:
    a = bpy.data.actions[act]; ar.animation_data.action = a
    f0, f1 = int(a.frame_range[0]), int(a.frame_range[1])
    worst = {}; clear = (9, None, None)
    for f in range(f0, f1 + 1):
        sc.frame_set(f); dg = bpy.context.evaluated_depsgraph_get()
        ev = me.evaluated_get(dg); m = ev.to_mesh(); co = np.empty(len(m.vertices) * 3); m.vertices.foreach_get("co", co); ev.to_mesh_clear()
        co = co.reshape(-1, 3) @ np.array(me.matrix_world)[:3, :3].T + np.array(me.matrix_world)[:3, 3]
        cv = [tuple(c) for c in co]
        allv = list(cv); cf = []
        for o in cg_objs:
            mw = o.matrix_world; off = len(allv)
            allv += [tuple(mw @ v.co) for v in o.data.vertices]
            cf += [[off + i for i in p.vertices] for p in o.data.polygons]
        tc = BVHTree.FromPolygons(allv, cf)
        cverts = sorted({i for f_ in cf for i in f_})
        for gname, faces in groups.items():
            if not faces: continue
            tg = BVHTree.FromPolygons(cv, faces)
            n = len(tc.overlap(tg))
            if n: worst[gname] = max(worst.get(gname, (0, 0)), (n, f))
            for i in cverts[::2]:
                hit = tg.find_nearest(allv[i], 0.4)
                if hit[0] is not None and hit[3] < clear[0]: clear = (hit[3], gname, f)
    print(f"== {act}: cigar intersections {worst if worst else 'NONE'}; min clearance {clear[0]*1000:.1f} mm to {clear[1]} @f{clear[2]}")
