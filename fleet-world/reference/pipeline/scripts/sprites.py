# Pre-rendered pixel sprites: N directions x clips at FPS, transparent PNG frames.
# Usage: bl.sh -b in.blend --python sprites.py -- outdir RES FPS NDIRS clip1,clip2,...
import bpy, sys, os, math, time
from mathutils import Vector
a = sys.argv[sys.argv.index("--") + 1:]
od, RES, FPS, ND, clips = a[0], int(a[1]), int(a[2]), int(a[3]), a[4].split(",")
os.makedirs(od, exist_ok=True)
sc = bpy.context.scene
arm = bpy.data.objects["Armature"]
sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.cycles.samples = 6; sc.cycles.use_denoising = False
sc.cycles.max_bounces = 2; sc.render.film_transparent = True
sc.render.resolution_x = sc.render.resolution_y = RES
sc.render.image_settings.file_format = "PNG"; sc.render.image_settings.color_mode = "RGBA"
sc.view_settings.view_transform = "AgX"; sc.view_settings.look = "AgX - Medium High Contrast"
sc.render.filter_size = 0.01   # crisp pixel edges
w = sc.world or bpy.data.worlds.new("W"); sc.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.1, 0.09, 0.08, 1)
for o in list(sc.objects):
    if o.type in ("CAMERA", "LIGHT"): bpy.data.objects.remove(o)
def light(name, loc, e, col):
    l = bpy.data.lights.new(name, "SUN"); l.energy = e; l.color = col
    o = bpy.data.objects.new(name, l); sc.collection.objects.link(o)
    o.rotation_euler = (Vector((0, 0, 0)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
light("key", (-2.2, -3.0, 3.2), 6.0, (1.0, 0.86, 0.7)); light("rim", (0.5, 3.2, 2.8), 4.0, (1.0, 0.7, 0.45)); light("fill", (3.0, -2.0, 0.8), 2.0, (0.7, 0.8, 1.0))
cd = bpy.data.cameras.new("c"); cd.type = "ORTHO"; cd.ortho_scale = 2.05
cam = bpy.data.objects.new("c", cd); sc.collection.objects.link(cam); sc.camera = cam
t0 = time.time(); n = 0
for clip in clips:
    act = bpy.data.actions[clip]
    arm.animation_data_create()
    for t in arm.animation_data.nla_tracks: t.mute = True
    arm.animation_data.action = act
    f0, f1 = int(act.frame_range[0]), int(act.frame_range[1])
    step = 30 / FPS
    frames = [round(f0 + i * step) for i in range(int((f1 - f0) / step) + 1)]
    for d in range(ND):
        ang = -math.pi / 2 + 2 * math.pi * d / ND
        t = Vector((0, 0, 0.95))
        cam.location = t + Vector((math.cos(ang), math.sin(ang), 0.55)).normalized() * 8
        cam.rotation_euler = (t - cam.location).to_track_quat("-Z", "Y").to_euler()
        for i, f in enumerate(frames):
            sc.frame_set(f)
            sc.render.filepath = os.path.join(od, f"{clip}_d{d}_{i:03d}.png")
            bpy.ops.render.render(write_still=True); n += 1
    print("CLIP", clip, "frames", len(frames), "x dirs", ND, flush=True)
print("SPRITES", n, "seconds", round(time.time() - t0, 1), flush=True)
