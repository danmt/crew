# v2 (simplified droid; Working reworked). Appends the anims4 clips (Idle, Walk, Death, Working) onto "Armature" (mixamorig-named droid skeleton)
# and pushes each to a muted NLA track. Any other actions / NLA tracks on the Armature are removed first.
# Usage (headless):
#   bl.sh -b target.blend --python import_anim4.py -- [out.blend]      (saves in place when no out path is given)
# or inside an open Blender session: exec(open(".../import_anim4.py").read())
import bpy, os, sys

LIB = __import__("os").environ.get("ALIB", "/home/claude/tmp/claude-1000/-home-claude/1ac8234d-74ed-4dd1-9e04-17517a31464c/scratchpad/grok/anims/grok_library.blend")
NAMES = ["Idle", "Walk", "Death", "Working"]

ar = bpy.data.objects["Armature"]
ad = ar.animation_data_create()

# 1) drop everything currently animating the armature, plus any action whose name would clash
old = set()
if ad.action: old.add(ad.action)
for tr in list(ad.nla_tracks):
    for st in tr.strips:
        if st.action: old.add(st.action)
    ad.nla_tracks.remove(tr)
ad.action = None
for a in list(bpy.data.actions):
    if a in old or a.name in NAMES or a.name.split(".")[0] in NAMES:
        bpy.data.actions.remove(a)

# 2) append the library actions
with bpy.data.libraries.load(LIB, link=False) as (src, dst):
    missing = [n for n in NAMES if n not in src.actions]
    if missing: raise RuntimeError(f"missing in library: {missing}")
    dst.actions = list(NAMES)

# 3) the clips key rotation_quaternion (+ Hips location) -> bones must be in QUATERNION mode
for pb in ar.pose.bones:
    pb.rotation_mode = "QUATERNION"
    pb.rotation_quaternion = (1, 0, 0, 0); pb.location = (0, 0, 0); pb.scale = (1, 1, 1)

for a in dst.actions:
    a.use_fake_user = True
    tr = ad.nla_tracks.new(); tr.name = a.name
    st = tr.strips.new(a.name, int(a.frame_range[0]), a); st.name = a.name
    tr.mute = True
ad.action = None
bpy.context.scene.render.fps = 30
print("IMPORTED", [(a.name, int(a.frame_range[1] - a.frame_range[0] + 1)) for a in dst.actions])

if "--" in sys.argv and bpy.app.background:
    args = sys.argv[sys.argv.index("--") + 1:]
    out = args[0] if args else bpy.data.filepath
    bpy.ops.wm.save_as_mainfile(filepath=out)
    print("SAVED", out)
