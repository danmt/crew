# bl.sh -b in.blend --python exp_clips.py -- out.glb Clip[,Clip..]
# Exports the mesh + skin with only the named NLA tracks (unsaved; the .blend is not modified).
import bpy, sys
a = sys.argv[sys.argv.index("--") + 1:]; out = a[0]; keep = a[1].split(",")
arm = bpy.data.objects["Armature"]; ad = arm.animation_data
ad.action = None
for t in list(ad.nla_tracks):
    if t.name in keep: t.mute = False
    else: ad.nla_tracks.remove(t)
for pb in arm.pose.bones:
    pb.location = (0, 0, 0); pb.rotation_quaternion = (1, 0, 0, 0); pb.rotation_euler = (0, 0, 0)
bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", export_animations=True,
    export_animation_mode="NLA_TRACKS", export_skins=True, export_optimize_animation_size=False)
print("EXPORTED", out, [t.name for t in ad.nla_tracks])
