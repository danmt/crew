# Usage: bl.sh -b anims4/anim4_library.blend --python anims4/check.py -- Action[,Action..] [treadmill_vy_per_frame]
# Numeric QA on the evaluated (skinned) mesh: min z per frame, contact-vertex slip, loop seam, part interpenetration.
import bpy, sys, itertools, os
import numpy as np
from mathutils.bvhtree import BVHTree

args = sys.argv[sys.argv.index("--") + 1:]
acts = args[0].split(",")
vy = float(args[1]) if len(args) > 1 else 0.0
BE = float(os.environ.get("BENCH_E", 0.42))
sc = bpy.context.scene
ar = bpy.data.objects["Armature"]; me = bpy.data.objects["MechanicDroid"]
for t in ar.animation_data.nla_tracks: t.mute = True
vg = {g.index: g.name.replace("", "") for g in me.vertex_groups}
part = np.full(len(me.data.vertices), "", dtype=object)
for v in me.data.vertices:
    if len(v.groups): part[v.index] = vg[max(v.groups, key=lambda g: g.weight).group]
polys = {}
for p in me.data.polygons:
    ps = set(part[list(p.vertices)])
    if len(ps) == 1: polys.setdefault(ps.pop(), []).append(list(p.vertices))
par = {bn.name.replace("", ""): (bn.parent.name.replace("", "") if bn.parent else None) for bn in ar.data.bones}
names = sorted(polys)
import os
EXTRA = [tuple(x.split("/")) for x in os.environ.get("EXTRA", "R_Arm/Chest,L_Arm/Chest").split(",") if x]
pairs = [(a, c) for a, c in itertools.combinations(names, 2) if (par.get(a) != c and par.get(c) != a) or (a, c) in EXTRA or (c, a) in EXTRA]
valid = np.array([x != "" for x in part])

def coords():
    dg = bpy.context.evaluated_depsgraph_get()
    ev = me.evaluated_get(dg); m = ev.to_mesh()
    co = np.empty(len(m.vertices) * 3); m.vertices.foreach_get("co", co); ev.to_mesh_clear()
    co = co.reshape(-1, 3)
    return co @ np.array(me.matrix_world)[:3, :3].T + np.array(me.matrix_world)[:3, 3]

LOC = {}
def overlaps(co):
    trees = {n: BVHTree.FromPolygons([tuple(c) for c in co], polys[n], all_triangles=False) for n in names}
    out = {}
    for pr in pairs:
        ov = trees[pr[0]].overlap(trees[pr[1]])
        out[pr] = len(ov)
        if ov:
            pts = np.array([co[polys[pr[0]][i]].mean(axis=0) for i, _ in ov])
            LOC[pr] = (pts.min(axis=0).round(2), pts.max(axis=0).round(2))
    return out

# rest baseline
ar.animation_data.action = None
for pb in ar.pose.bones: pb.rotation_quaternion = (1, 0, 0, 0); pb.location = (0, 0, 0)
sc.frame_set(1)
base = overlaps(coords())
BENCHZ = []; BENCHN = []
for act in acts:
    a = bpy.data.actions[act]; ar.animation_data.action = a
    f0, f1 = int(a.frame_range[0]), int(a.frame_range[1])
    prev = None; minz = []; slip = []; worst = {}
    for f in range(f0, f1 + 1):
        sc.frame_set(f); co = coords()
        z = co[valid, 2]; minz.append(z.min())
        if act == "Working":
            fp = valid & (co[:, 1] < -BE) & (co[:, 1] > -BE - 0.6) & (np.abs(co[:, 0]) < 0.6)
            BENCHZ.append(co[fp, 2].min() if fp.any() else 9); BENCHN.append(int(((co[fp, 2] < 0.899) & (co[fp, 2] > 0.85)).sum()))
        if prev is not None:
            c = (co[:, 2] < 0.004) & (prev[:, 2] < 0.004) & valid
            if c.any():
                d = co[c] - prev[c] - np.array([0, vy, 0])
                slip.append((f, np.abs(d[:, :2]).max(axis=1).max(), c.sum()))
        prev = co
        if f % 2 == 1 or f == f1:
            ov = overlaps(co)
            for pr, n in ov.items():
                if n > base[pr] + 2 and n > worst.get(pr, (0, 0))[0]: worst[pr] = (n, f, LOC.get(pr))
    # seam
    def fc_vals(f):
        return np.array([fc.evaluate(f) for fc in a.fcurves])
    seam = np.abs(fc_vals(f0) - fc_vals(f1)).max()
    acc = lambda a_, b_, c_: np.abs(fc_vals(a_) - 2 * fc_vals(b_) + fc_vals(c_)).max()
    vel = acc(f0 + 1, f0, f1 - 1)                      # 2nd difference across the seam
    typ = max(acc(f + 1, f, f - 1) for f in range(f0 + 1, f1))
    mz = np.array(minz)
    if act == "Working":
        print(f"   bench: lowest vertex over the bench footprint {min(BENCHZ):.4f} (top 0.900); verts inside the top slab max {max(BENCHN)}")
    print(f"== {act}: frames {f0}-{f1}  minZ min={mz.min():.4f} (f{f0 + mz.argmin()}) max={mz.max():.4f}")
    print("   minZ per frame:", " ".join(f"{v:.3f}" for v in mz))
    if slip:
        s = max(slip, key=lambda x: x[1]); print(f"   contact slip max {s[1]*1000:.2f} mm/frame at f{s[0]} ({s[2]} verts); mean {np.mean([x[1] for x in slip])*1000:.2f}")
    print(f"   loop seam: pose diff first-last {seam:.5f}, seam accel {vel:.5f} vs max interior accel {typ:.5f}")
    print("   new interpenetrations (pair: tri-pairs @frame):", "\n     ".join(f"{p[0]}/{p[1]}:{n}@{f} box {l[0]}..{l[1]}" for p, (n, f, l) in sorted(worst.items(), key=lambda x: -x[1][0])) or "none")
print("BASELINE rest overlaps:", ", ".join(f"{p[0]}/{p[1]}:{n}" for p, n in base.items() if n))
