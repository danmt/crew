# bl.sh -b in.blend --python export_glb.py -- out.glb [with_anims 0/1]
import bpy, sys
a = sys.argv[sys.argv.index("--") + 1:]; out = a[0]; anims = len(a) > 1 and a[1] == "1"
arm = bpy.data.objects["Armature"]
if arm.animation_data:
    arm.animation_data.action = None
    for t in arm.animation_data.nla_tracks: t.mute = not anims
for pb in arm.pose.bones:
    pb.location = (0, 0, 0); pb.rotation_quaternion = (1, 0, 0, 0); pb.rotation_euler = (0, 0, 0)
for m in bpy.data.materials: m.use_backface_culling = False
bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", export_animations=anims,
    export_animation_mode="NLA_TRACKS", export_skins=True,
    **({"export_vertex_color": "ACTIVE"} if "VCOL" in __import__("os").environ else {}))
print("EXPORTED", out)
