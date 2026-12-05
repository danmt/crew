import bpy, sys, math
from mathutils import Vector
argv = sys.argv[sys.argv.index("--") + 1:]
bpy.ops.wm.open_mainfile(filepath=argv[0]); out = argv[1]
sc = bpy.context.scene
sc.render.engine = "CYCLES"; sc.cycles.samples = 8; sc.cycles.use_denoising = True
sc.render.resolution_x = sc.render.resolution_y = 1000
w = sc.world or bpy.data.worlds.new("W"); sc.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (1, 1, 1, 1)
w.node_tree.nodes["Background"].inputs[1].default_value = 1.5
cd = bpy.data.cameras.new("c"); cd.type = "ORTHO"; cd.ortho_scale = 2.0
cam = bpy.data.objects.new("c", cd); sc.collection.objects.link(cam); sc.camera = cam
for name, loc, rot in [("front", (0, -5, 0.9), (math.pi/2, 0, 0)), ("side", (5, 0, 0.9), (math.pi/2, 0, math.pi/2))]:
    cam.location = loc; cam.rotation_euler = rot
    sc.render.filepath = f"{out}_{name}.png"; bpy.ops.render.render(write_still=True)
