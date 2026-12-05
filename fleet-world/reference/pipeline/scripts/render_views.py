# Usage: bl.sh -b --python render_views.py -- in.(glb|fbx|blend) out_prefix [res] [nviews]
# Renders N views around the model (Cycles CPU) and composes a contact sheet.
import bpy, sys, math, os
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
src, out = argv[0], argv[1]
res = int(argv[2]) if len(argv) > 2 else 512
nviews = int(argv[3]) if len(argv) > 3 else 4

if src.endswith(".blend"):
    bpy.ops.wm.open_mainfile(filepath=src)
else:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if src.endswith(".glb") or src.endswith(".gltf"):
        bpy.ops.import_scene.gltf(filepath=src)
    elif src.endswith(".fbx"):
        bpy.ops.import_scene.fbx(filepath=src)

scene = bpy.context.scene
ACTION = os.environ.get("ACTION"); FRAME = int(os.environ.get("FRAME", "1"))
if ACTION and "Armature" in bpy.data.objects:
    ar = bpy.data.objects["Armature"]; ar.animation_data_create()
    for t in ar.animation_data.nla_tracks: t.mute = True
    ar.animation_data.action = bpy.data.actions[ACTION]
scene.frame_set(FRAME)
START_ANG = float(os.environ.get("START_ANG", "-90"))
for o in list(scene.objects):
    if o.type in ("CAMERA", "LIGHT"):
        bpy.data.objects.remove(o)

meshes = [o for o in scene.objects if o.type == "MESH" and not o.hide_render]
mn = Vector((1e9,) * 3); mx = Vector((-1e9,) * 3)
dg = bpy.context.evaluated_depsgraph_get()
for o in meshes:
    ev = o.evaluated_get(dg)
    for c in ev.bound_box:
        w = o.matrix_world @ Vector(c)
        mn = Vector(map(min, mn, w)); mx = Vector(map(max, mx, w))
center = (mn + mx) / 2
size = mx - mn
H = float(os.environ.get("FIXED_H", 0)) or max(size.z, size.x, size.y)

scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 24
scene.cycles.use_denoising = True
scene.render.resolution_x = res
scene.render.resolution_y = res
scene.render.film_transparent = False
world = bpy.data.worlds.new("W") if not scene.world else scene.world
scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes.get("Background")
bg.inputs[0].default_value = (0.09, 0.08, 0.075, 1)
bg.inputs[1].default_value = 1.0
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"

def add_light(name, loc, energy, size=3):
    l = bpy.data.lights.new(name, "AREA"); l.energy = energy; l.size = size
    o = bpy.data.objects.new(name, l); scene.collection.objects.link(o)
    o.location = loc
    d = center - Vector(loc); o.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
add_light("key", center + Vector((-2, -3, 2)) * H * 0.8, 260 * H * H)
add_light("fill", center + Vector((3, -2, 0.5)) * H * 0.8, 60 * H * H)
add_light("rim", center + Vector((0, 3, 2)) * H * 0.8, 300 * H * H)
scene.cycles.max_bounces = 4

cam_data = bpy.data.cameras.new("cam"); cam_data.type = "ORTHO"
cam_data.ortho_scale = H * 1.15
cam = bpy.data.objects.new("cam", cam_data); scene.collection.objects.link(cam)
scene.camera = cam

files = []
for i in range(nviews):
    a = math.radians(START_ANG + i * 360 / nviews)  # start at front (-Y)
    dist = H * 3
    cam.location = center + Vector((math.cos(a) * dist, math.sin(a) * dist, H * 0.1))
    cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
    f = f"{out}_{i:02d}.png"
    scene.render.filepath = f
    bpy.ops.render.render(write_still=True)
    files.append(f)

tris = 0
for o in meshes:
    ev = o.evaluated_get(dg); m = ev.to_mesh()
    m.calc_loop_triangles(); tris += len(m.loop_triangles); ev.to_mesh_clear()
print(f"STATS meshes={len(meshes)} tris={tris} size={tuple(round(v,3) for v in size)} center={tuple(round(v,3) for v in center)}")
print("FILES", " ".join(files))
