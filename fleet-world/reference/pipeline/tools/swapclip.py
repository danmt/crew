# bl.sh -b library.blend --python swapclip.py -- src.blend Name : replace action Name in this library with src's
import bpy, sys
src, name = sys.argv[sys.argv.index("--") + 1:][:2]
old = bpy.data.actions.get(name)
ar = bpy.data.objects["Armature"]; ad = ar.animation_data
with bpy.data.libraries.load(src, link=False) as (s, d): d.actions = [name]
new = d.actions[0]
if old:
    for tr in ad.nla_tracks:
        for st in tr.strips:
            if st.action == old: st.action = new
    bpy.data.actions.remove(old)
new.name = name; new.use_fake_user = True
bpy.ops.wm.save_mainfile(); print("SWAPPED", name, new.frame_range[:])
