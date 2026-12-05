# Usage: MESH=MechanicDroid bl.sh -b L/Axx.blend --python anims/build.py -- out.blend
# Bakes Idle, Walk, Death, Working, Sleep onto the Armature (every frame, quaternions + Hips location), muted NLA tracks.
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
for name in os.environ.get("CLIPS", "Idle,Walk,Run,Death,Working,Sleep").split(","):
    frames, fn, cyclic = getattr(clips, name)()
    clips.MAXR = 0.0
    acts.append(bake(name, frames, fn, cyclic)); print("REACH", name, round(clips.MAXR, 4))
    print("BAKED", name, frames, "cyclic" if cyclic else "one-shot")
for a in acts:
    tr = arm.animation_data.nla_tracks.new(); tr.name = a.name
    st = tr.strips.new(a.name, 1, a); st.name = a.name
    tr.mute = True
arm.animation_data.action = None
sc.frame_start = 1; sc.frame_end = int(max(a.frame_range[1] for a in acts))
out = sys.argv[sys.argv.index("--") + 1:][0]
bpy.ops.wm.save_as_mainfile(filepath=out)
print("SAVED", out)
