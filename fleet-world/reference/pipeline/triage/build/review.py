# review renders: 4 views of rest pose + Walk/Working/Death frames + head/torso closeups; tiled sheet
import bpy, sys, math, os
from mathutils import Vector
out = sys.argv[sys.argv.index("--") + 1:][0]
sc = bpy.context.scene; arm = bpy.data.objects["Armature"]
sc.render.engine = "CYCLES"; sc.cycles.samples = 20; sc.cycles.use_denoising = True; sc.cycles.max_bounces = 4
sc.view_settings.view_transform = "AgX"; sc.view_settings.look = "AgX - Medium High Contrast"
w = sc.world or bpy.data.worlds.new("W"); sc.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.07, 0.075, 0.1, 1)
for o in list(sc.objects):
    if o.type in ("CAMERA", "LIGHT"): bpy.data.objects.remove(o)
def light(name, loc, e, col):
    l = bpy.data.lights.new(name, "AREA"); l.energy = e; l.size = 2.5; l.color = col
    o = bpy.data.objects.new(name, l); sc.collection.objects.link(o); o.location = loc
    o.rotation_euler = (Vector((0, 0, 0.9)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
light("key", (-2.2, -3.0, 3.2), 1100, (0.92, 0.92, 1.0)); light("fill", (3.0, -2.2, 1.2), 200, (0.7, 0.75, 1.0)); light("rim", (0.5, 3.2, 2.8), 1400, (0.75, 0.55, 1.0))
cd = bpy.data.cameras.new("c"); cd.type = "ORTHO"; cam = bpy.data.objects.new("c", cd); sc.collection.objects.link(cam); sc.camera = cam
def pose(action, frame):
    arm.animation_data_create()
    for t in arm.animation_data.nla_tracks: t.mute = True
    arm.animation_data.action = bpy.data.actions[action] if action else None
    if not action:
        for p in arm.pose.bones: p.rotation_quaternion = (1, 0, 0, 0); p.location = (0, 0, 0)
    sc.frame_set(frame)
def shot(path, t, ang, el, ortho, res):
    cd.ortho_scale = ortho; sc.render.resolution_x = sc.render.resolution_y = res
    a = math.radians(ang); t = Vector(t)
    cam.location = t + Vector((math.cos(a), math.sin(a), el)).normalized() * 6
    cam.rotation_euler = (t - cam.location).to_track_quat("-Z", "Y").to_euler()
    sc.render.filepath = path; bpy.ops.render.render(write_still=True)
import os
if os.environ.get("RT"):
    sc.cycles.max_bounces = 0
    for o in sc.objects:
        if o.type == "LIGHT": o.data.cycles.cast_shadow = False
    w.node_tree.nodes["Background"].inputs[1].default_value = 0.7
shots = []
pose(None, 1)
for i, ang in enumerate((-90, -55, -125, 90)):
    p = f"{out}_v{i}.png"; shot(p, (0, 0, 0.93), ang, 0.12, 2.05, 520); shots.append(p)
p = f"{out}_head.png"; shot(p, (0, -0.05, 1.5), -60, 0.15, 0.75, 520); shots.append(p)
for act, fr, ang in (("Walk", 9, -55), ("Working", 10, -30), ("Death", 100, -55)):
    pose(act, fr); p = f"{out}_{act}.png"; shot(p, (0, 0, 0.85), ang, 0.2, 2.3, 520); shots.append(p)
print("REVIEW", " ".join(shots))
