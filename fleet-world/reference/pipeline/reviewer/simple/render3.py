# Usage: bl.sh -b --python render3.py -- in.(blend|glb) out_prefix [res]
# front / 3-4 / back, same lighting as scripts/render_views.py (fixed H so variants compare 1:1)
import bpy, sys, math, os
from mathutils import Vector
argv = sys.argv[sys.argv.index("--") + 1:]
src, out = argv[0], argv[1]; res = int(argv[2]) if len(argv) > 2 else 700
if src.endswith(".blend"): bpy.ops.wm.open_mainfile(filepath=src)
else:
    bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=src)
sc = bpy.context.scene
for o in list(sc.objects):
    if o.type in ("CAMERA", "LIGHT"): bpy.data.objects.remove(o)
center = Vector((0, 0, 0.92)); H = 1.85
sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.cycles.samples = int(os.environ.get("SAMPLES", 24))
sc.cycles.use_denoising = True; sc.render.resolution_x = sc.render.resolution_y = res
w = bpy.data.worlds.new("W"); sc.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.09, 0.08, 0.075, 1)
sc.view_settings.view_transform = "AgX"; sc.view_settings.look = "AgX - Medium High Contrast"
def add_light(name, loc, energy, size=3):
    l = bpy.data.lights.new(name, "AREA"); l.energy = energy; l.size = size
    o = bpy.data.objects.new(name, l); sc.collection.objects.link(o); o.location = loc
    o.rotation_euler = (center - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
add_light("key", center + Vector((-2, -3, 2)) * H * 0.8, 260 * H * H)
add_light("fill", center + Vector((3, -2, 0.5)) * H * 0.8, 60 * H * H)
add_light("rim", center + Vector((0, 3, 2)) * H * 0.8, 300 * H * H)
sc.cycles.max_bounces = 4
cd = bpy.data.cameras.new("cam"); cd.type = "ORTHO"; cd.ortho_scale = float(os.environ.get("OSCALE", H * 1.12))
cam = bpy.data.objects.new("cam", cd); sc.collection.objects.link(cam); sc.camera = cam
if "CENTER" in os.environ: center = Vector(map(float, os.environ["CENTER"].split(",")))
views = os.environ.get("VIEWS", "front:-90,34:-50,back:90").split(",")
for v in views:
    nm, ang = v.split(":"); a = math.radians(float(ang)); d = 6
    cam.location = center + Vector((math.cos(a) * d, math.sin(a) * d, float(os.environ.get("ELEV", 0.9))))
    cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
    sc.render.filepath = f"{out}_{nm}.png"; bpy.ops.render.render(write_still=True)
    print("WROTE", sc.render.filepath)
