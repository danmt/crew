# Usage: bl.sh -b in.blend --python export_glb.py -- out.glb
import bpy, sys
out = sys.argv[sys.argv.index("--") + 1]
for m in bpy.data.materials: m.use_backface_culling = True   # every part is closed
bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", export_animations=False, export_skins=True,
                          export_apply=False, export_normals=True, export_tangents=False, export_yup=True)
print("EXPORTED", out)
