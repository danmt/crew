# Usage: bl.sh -b anims4/rig.blend --python anims4/build.py
# Builds Idle, Walk, Death, Working on the droid skeleton (hand-keyed procedurally + analytic IK, baked every frame)
# and saves anims4/anim4_library.blend.
import bpy, sys, os, math
HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in dir() else os.getcwd()
sys.path.insert(0, HERE)
import importlib, riglib; importlib.reload(riglib)
from riglib import *
import clips; importlib.reload(clips)

sc = bpy.context.scene
sc.render.fps = 30
arm.animation_data_create()
for t in list(arm.animation_data.nla_tracks): arm.animation_data.nla_tracks.remove(t)
arm.animation_data.action = None
for a in list(bpy.data.actions): bpy.data.actions.remove(a)
for pb in arm.pose.bones:
    pb.rotation_mode = "QUATERNION"; pb.rotation_quaternion = (1, 0, 0, 0); pb.location = (0, 0, 0); pb.scale = (1, 1, 1)

acts = []
for name in os.environ.get("CLIPS", "Idle,Walk,Death,Working").split(","):
    frames, fn, cyclic = getattr(clips, name)()
    acts.append(bake(name, frames, fn, cyclic))
    print("BAKED", name, frames, "cyclic" if cyclic else "one-shot")
for a in acts:
    tr = arm.animation_data.nla_tracks.new(); tr.name = a.name
    st = tr.strips.new(a.name, 1, a); st.name = a.name
    tr.mute = True
arm.animation_data.action = None
sc.frame_start = 1; sc.frame_end = int(max(a.frame_range[1] for a in acts))
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, os.environ.get("OUT", "anim4_library.blend")))
print("SAVED")
