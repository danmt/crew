# bl.sh -b --python finalize.py -- anim_library.blend : push each library action as a muted NLA track, QA numbers
import bpy, sys
from mathutils import Vector
lib = sys.argv[sys.argv.index("--") + 1]
bpy.ops.wm.open_mainfile(filepath=lib)
ar = bpy.data.objects["Armature"]; ad = ar.animation_data
NAMES = ["Run","Jump","Punch","Kick","CombatIdle","HitReact","Death","ChickenDance"]
for t in list(ad.nla_tracks):
    if t.name in NAMES: ad.nla_tracks.remove(t)
for t in ad.nla_tracks: t.mute = True
for n in NAMES:
    a = bpy.data.actions.get(n)
    if not a: continue
    a.use_fake_user = True
    tr = ad.nla_tracks.new(); tr.name = n
    st = tr.strips.new(n, 1, a); st.name = n; tr.mute = True
ad.action = None
bpy.context.scene.frame_start = 1
bpy.context.scene.frame_end = max(int(bpy.data.actions[n].frame_range[1]) for n in NAMES if n in bpy.data.actions)
bpy.context.scene.render.fps = 30
# QA
ad.action = None
for t in ad.nla_tracks: t.mute = True
pb = ar.pose.bones
for n in NAMES:
    a = bpy.data.actions.get(n)
    if not a: continue
    ad.action = a
    f0, f1 = int(a.frame_range[0]), int(a.frame_range[1])
    minz = 9; hx = []; hy = []; hz = []; pts = []
    for f in range(f0, f1 + 1):
        bpy.context.scene.frame_set(f); bpy.context.view_layer.update()
        zs = []
        for s in ("Left", "Right"):
            for b in ("Foot", "ToeBase"):
                zs.append((ar.matrix_world @ pb[f"mixamorig:{s}{b}"].head).z)
        minz = min(minz, min(zs))
        h = pb["mixamorig:Hips"].head; hx.append(h.x); hy.append(h.y); hz.append(h.z)
    print(f"QA {n:13s} frames {f1-f0+1:3d} ({(f1-f0+1)/30:.2f}s) hipsXY range x {max(hx)-min(hx):.2f} y {max(hy)-min(hy):.2f} z {min(hz):.2f}..{max(hz):.2f} minFootJointZ {minz:.3f}")
    # loop seam: pose delta last->first vs typical frame delta
    def snap(f):
        bpy.context.scene.frame_set(f); bpy.context.view_layer.update()
        return [p.matrix.translation.copy() for p in pb]
    s0, s1, s2 = snap(f0), snap(f1), snap(f0 + 1)
    seam = max((a_ - b_).length for a_, b_ in zip(s0, s1)); step = max((a_ - b_).length for a_, b_ in zip(s0, s2))
    print(f"   seam(last->first) max joint dist {seam:.3f} vs one-frame step {step:.3f}")
ad.action = None
bpy.ops.wm.save_as_mainfile(filepath=lib)
