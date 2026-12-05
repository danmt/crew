# quick closeup: bl.sh -b blend --python shot.py -- out.png tx ty tz ang el ortho res
import bpy, sys, math
from mathutils import Vector
a = sys.argv[sys.argv.index("--") + 1:]
out = a[0]; t = Vector(tuple(map(float, a[1:4]))); ang, el, ortho = map(float, a[4:7]); res = int(a[7])
sc = bpy.context.scene
sc.render.engine = "CYCLES"; sc.cycles.samples = 24; sc.cycles.use_denoising = True
sc.view_settings.view_transform = "AgX"; sc.view_settings.look = "AgX - Medium High Contrast"
w = sc.world or bpy.data.worlds.new("W"); sc.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.1, 0.09, 0.08, 1)
for o in list(sc.objects):
    if o.type in ("CAMERA", "LIGHT"): bpy.data.objects.remove(o)
def light(name, loc, e, col):
    l = bpy.data.lights.new(name, "AREA"); l.energy = e; l.size = 2.5; l.color = col
    o = bpy.data.objects.new(name, l); sc.collection.objects.link(o); o.location = loc
    o.rotation_euler = (Vector((0, 0, 0.9)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
light("key", (-2.2, -3.0, 3.2), 900, (1.0, 0.86, 0.7)); light("fill", (3.0, -2.2, 1.2), 160, (0.7, 0.8, 1.0)); light("rim", (0.5, 3.2, 2.8), 800, (1.0, 0.7, 0.45))
cd = bpy.data.cameras.new("c"); cd.type = "ORTHO"; cd.ortho_scale = ortho
cam = bpy.data.objects.new("c", cd); sc.collection.objects.link(cam); sc.camera = cam
r = math.radians(ang); cam.location = t + Vector((math.cos(r), math.sin(r), el)).normalized() * 6
cam.rotation_euler = (t - cam.location).to_track_quat("-Z", "Y").to_euler()
sc.render.resolution_x = sc.render.resolution_y = res; sc.render.filepath = out
bpy.ops.render.render(write_still=True)
