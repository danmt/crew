import bpy, sys
argv = sys.argv[sys.argv.index("--") + 1:]
anim_blend, clean_blend, od = argv
# rigged + animated
bpy.ops.wm.open_mainfile(filepath=anim_blend)
arm = bpy.data.objects["Armature"]
if "PoseTest" in bpy.data.actions:
    for t in list(arm.animation_data.nla_tracks):
        if t.name == "PoseTest": arm.animation_data.nla_tracks.remove(t)
    bpy.data.actions.remove(bpy.data.actions["PoseTest"])
arm.animation_data.action = None
for t in arm.animation_data.nla_tracks: t.mute = False
for m in bpy.data.materials: m.use_backface_culling = False
bpy.ops.export_scene.gltf(filepath=f"{od}/claude_droid.glb", export_format="GLB",
    export_animation_mode="NLA_TRACKS", export_apply=False, export_skins=True)
for t in arm.animation_data.nla_tracks: t.mute = True
arm.animation_data.action = None
for pbn in arm.pose.bones:
    pbn.location = (0, 0, 0); pbn.rotation_quaternion = (1, 0, 0, 0); pbn.rotation_euler = (0, 0, 0); pbn.scale = (1, 1, 1)
bpy.context.scene.frame_set(1)
for img in bpy.data.images:
    if img.packed_file is None and img.has_data: img.pack()
bpy.ops.export_scene.fbx(filepath=f"{od}/claude_droid_rigged_mixamorig.fbx", path_mode="COPY", embed_textures=True,
    add_leaf_bones=False, bake_anim=False, object_types={"ARMATURE", "MESH"}, apply_scale_options="FBX_SCALE_ALL")
bpy.ops.wm.save_as_mainfile(filepath=f"{od}/claude_droid_rigged.blend")
# unrigged for Mixamo auto-rigger: same scarred mesh, armature stripped
bpy.ops.wm.open_mainfile(filepath=anim_blend)
m = bpy.data.objects["ClaudeDroid"]
for md in list(m.modifiers): m.modifiers.remove(md)
mw = m.matrix_world.copy(); m.parent = None; m.matrix_world = mw
m.vertex_groups.clear()
bpy.data.objects.remove(bpy.data.objects["Armature"])
for im in bpy.data.images:
    if im.packed_file is None and im.has_data: im.pack()
bpy.ops.export_scene.fbx(filepath=f"{od}/claude_droid_for_mixamo_upload.fbx", path_mode="COPY", embed_textures=True,
    object_types={"MESH"}, apply_scale_options="FBX_SCALE_ALL")
bpy.ops.export_scene.gltf(filepath=f"{od}/claude_droid_static.glb", export_format="GLB")
print("EXPORT OK")
