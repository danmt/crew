# Use inside Blender (bl.sh -b <your.blend> --python-expr "exec(open('.../import_actions.py').read())")
# Appends the library actions onto "Armature" (same Mixamo-named skeleton) and sets quaternion rotation mode.
import bpy
LIB = "/home/claude/tmp/claude-1000/-home-claude/1ac8234d-74ed-4dd1-9e04-17517a31464c/scratchpad/anims/anim_library.blend"
NAMES = ["Run","Jump","Punch","Kick","CombatIdle","HitReact","Death","ChickenDance"]
with bpy.data.libraries.load(LIB, link=False) as (src, dst):
    dst.actions = [n for n in NAMES if n in src.actions]
ar = bpy.data.objects["Armature"]; ar.animation_data_create()
for pb in ar.pose.bones: pb.rotation_mode = 'QUATERNION'     # REQUIRED: clips key rotation_quaternion
for a in dst.actions:
    a.use_fake_user = True
    tr = ar.animation_data.nla_tracks.new(); tr.name = a.name
    tr.strips.new(a.name, 1, a).name = a.name; tr.mute = True
