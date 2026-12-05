# Replays war-scar loops 1..N on the clean rig, writes a blend and review renders.
# Usage: bl.sh -b --python build.py -- N out.blend renderprefix [views_res] [closeup_res]
import bpy, sys, os, math, importlib
import numpy as np
from mathutils import Vector
S = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, S)
import scarlib, loops
importlib.reload(scarlib); importlib.reload(loops)

argv = sys.argv[sys.argv.index("--") + 1:]
N, out_blend, rpre = int(argv[0]), argv[1], argv[2]
VRES = int(argv[3]) if len(argv) > 3 else 700
CRES = int(argv[4]) if len(argv) > 4 else 520
ROOT = os.path.dirname(S)
R = 2048

bpy.ops.wm.open_mainfile(filepath=os.path.join(ROOT, "out/claude_droid_rigged.blend"))
sc = bpy.context.scene
arm = bpy.data.objects["Armature"]; obj = bpy.data.objects["ClaudeDroid"]
if arm.animation_data:
    arm.animation_data.action = None
    for t in arm.animation_data.nla_tracks: t.mute = True
for p in arm.pose.bones:
    p.location = (0, 0, 0); p.rotation_quaternion = (1, 0, 0, 0); p.rotation_euler = (0, 0, 0)
sc.frame_set(1)

maps = {n: np.load(os.path.join(ROOT, f"scars/maps/{n}.npy")) for n in ("pos", "nrm", "ao", "point", "cover")}
ctx = scarlib.Ctx(obj, arm, maps, R)

# base colour from the 4K Tripo albedo, graded toward the concept's gunmetal
src = bpy.data.images.load(os.path.join(ROOT, "scars/maps/src_Color.jpg"))
src.scale(R, R)
col = np.array(src.pixels[:], np.float32).reshape(R, R, 4)[..., :3].copy()
r, g, b = col[..., 0], col[..., 1], col[..., 2]
mx = col.max(-1); mn = col.min(-1); sat = (mx - mn) / np.maximum(mx, 1e-4)
warm = (r >= g) & (g >= b * 0.9) & (r > 0.35) & (sat > 0.45)
ctx.warm = warm
col[~warm] *= 0.78
ctx.col = col
ctx.emis = np.where(warm[..., None], col, 0).astype(np.float32)

for i, fn in enumerate(loops.LOOPS[:N]):
    fn(ctx); print(f"LOOP {i+1} {fn.__name__} applied", flush=True)
for n in ctx.notes: print("NOTE", n, flush=True)

# write textures
def write(name, arr):
    im = bpy.data.images.get(name) or bpy.data.images.new(name, R, R, alpha=True)
    if tuple(im.size) != (R, R): im.scale(R, R)
    a = np.ones((R, R, 4), np.float32); a[..., :3] = np.clip(arr, 0, 1)
    im.pixels[:] = a.ravel(); im.pack(); return im
cimg = write("DroidColor", ctx.col); eimg = write("DroidEmit", ctx.emis)
dm = bpy.data.materials["DroidMat"]
bsdf = [n for n in dm.node_tree.nodes if n.type == "BSDF_PRINCIPLED"][0]
for n in list(dm.node_tree.nodes):
    if n.type == "TEX_IMAGE":
        to = n.outputs[0].links[0].to_socket.name if n.outputs[0].links else ""
        if to == "Base Color":
            n.image = cimg; n.interpolation = "Closest"
        elif not getattr(ctx, "emit_texture", True):
            dm.node_tree.nodes.remove(n)
        else:
            n.image = eimg; n.interpolation = "Closest"
if not getattr(ctx, "emit_texture", True):
    bsdf.inputs["Emission Strength"].default_value = 0.0
for extra in getattr(ctx, "after", []): extra()
ctx.join_parts()
for im in list(bpy.data.images):
    if im.users == 0: bpy.data.images.remove(im)
bpy.ops.wm.save_as_mainfile(filepath=out_blend)
print("SAVED", out_blend, "tris", sum(len(p.vertices) - 2 for p in obj.data.polygons), flush=True)

# ---------------- review renders (full resolution, no pixel filter)
sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.cycles.samples = 28; sc.cycles.use_denoising = True
sc.cycles.max_bounces = 4
sc.view_settings.view_transform = "AgX"; sc.view_settings.look = "AgX - Medium High Contrast"
w = sc.world or bpy.data.worlds.new("W"); sc.world = w; w.use_nodes = True
bg = w.node_tree.nodes["Background"]; bg.inputs[0].default_value = (0.1, 0.09, 0.08, 1); bg.inputs[1].default_value = 1.0
for o in list(sc.objects):
    if o.type in ("CAMERA", "LIGHT"): bpy.data.objects.remove(o)
center = Vector((0, 0, 0.9)); H = 1.95
def light(name, loc, e, color=(1, 1, 1), size=2.5):
    l = bpy.data.lights.new(name, "AREA"); l.energy = e; l.size = size; l.color = color
    o = bpy.data.objects.new(name, l); sc.collection.objects.link(o); o.location = loc
    o.rotation_euler = (center - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
light("key", (-2.2, -3.0, 3.2), 900, (1.0, 0.86, 0.7))
light("fill", (3.0, -2.2, 1.2), 160, (0.7, 0.8, 1.0))
light("rim", (0.5, 3.2, 2.8), 800, (1.0, 0.7, 0.45))
cd = bpy.data.cameras.new("cam"); cam = bpy.data.objects.new("cam", cd); sc.collection.objects.link(cam); sc.camera = cam
files = []
def shot(path, target, ang, el, ortho, res):
    cd.type = "ORTHO"; cd.ortho_scale = ortho
    sc.render.resolution_x = sc.render.resolution_y = res
    a = math.radians(ang); t = Vector(target)
    cam.location = t + Vector((math.cos(a), math.sin(a), el)).normalized() * 6
    cam.rotation_euler = (t - cam.location).to_track_quat("-Z", "Y").to_euler()
    sc.render.filepath = path; bpy.ops.render.render(write_still=True); files.append(path)
# character faces -Y, its left is +X: front, front-left 3/4, front-right 3/4, back
for i, ang in enumerate((-90, -50, -130, 90)):
    shot(f"{rpre}_v{i}.png", center, ang, 0.12, H * 1.08, VRES)
for j, (tgt, ang, el, ortho) in enumerate(ctx.closeups):
    shot(f"{rpre}_c{j}.png", tgt, ang, el, ortho, CRES)
print("RENDERS", " ".join(files), flush=True)
