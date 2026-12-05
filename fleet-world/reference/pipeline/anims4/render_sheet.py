# Usage: bl.sh -b lib.blend --python render_sheet.py -- ACTION FRAMES(comma) VIEWS(comma: front,side,34,back,side_r,34b) OUTPREFIX [res] [samples]
# env: BENCH=1 draws the Working reference bench; CENTER="x,y,z"; FIXED_H=2.3
# Renders each (view, frame) tile with Cycles, writes OUTPREFIX_<view>.png (row of frames) via tiles in OUTPREFIX_tiles/.
import bpy, sys, math, os
from mathutils import Vector

a = sys.argv[sys.argv.index("--") + 1:]
ACTION, FRAMES, VIEWS, OUT = a[0], [int(x) for x in a[1].split(",")], a[2].split(","), a[3]
RES = int(a[4]) if len(a) > 4 else 300
SAMP = int(a[5]) if len(a) > 5 else 10
ANG = {"front": -90, "side": 0, "34": -45, "back": 90, "side_r": 180, "34b": -135, "34r": -135 + 0}
sc = bpy.context.scene
ar = bpy.data.objects["Armature"]
ar.animation_data_create()
for t in ar.animation_data.nla_tracks: t.mute = True
ar.animation_data.action = bpy.data.actions[ACTION] if ACTION != "REST" else None
for o in list(sc.objects):
    if o.type in ("CAMERA", "LIGHT"): bpy.data.objects.remove(o)

H = float(os.environ.get("FIXED_H", "2.3"))
center = Vector([float(v) for v in os.environ.get("CENTER", "0,0,0.95").split(",")])

def mat(name, col, rough=0.8):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]; b.inputs["Base Color"].default_value = (*col, 1); b.inputs["Roughness"].default_value = rough
    return m

# floor with grid lines (checker) to read contacts
bpy.ops.mesh.primitive_plane_add(size=6, location=(0, 0, 0))
fl = bpy.context.object; fl.name = "Floor"
fm = bpy.data.materials.new("floor"); fm.use_nodes = True
nt = fm.node_tree; ck = nt.nodes.new("ShaderNodeTexChecker"); ck.inputs["Scale"].default_value = 12
ck.inputs["Color1"].default_value = (0.045, 0.045, 0.05, 1); ck.inputs["Color2"].default_value = (0.025, 0.025, 0.03, 1)
nt.links.new(ck.outputs["Color"], nt.nodes["Principled BSDF"].inputs["Base Color"])
fl.data.materials.append(fm)
if os.environ.get("BENCH"):
    # bench "top_z,front_y" (BENCH=1 -> v1 0.95,-0.36): 1.1 m wide, 0.5 m deep, 4 cm slab + two legs at the far side
    bz, by = (0.95, -0.36) if os.environ["BENCH"] == "1" else map(float, os.environ["BENCH"].split(","))
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, by - 0.25, bz - 0.02))
    b = bpy.context.object; b.scale = (1.1, 0.5, 0.04); b.data.materials.append(mat("bench", (0.25, 0.2, 0.14)))
    for x in (-0.5, 0.5):
        bpy.ops.mesh.primitive_cube_add(size=1, location=(x, by - 0.45, (bz - 0.04) / 2))
        l = bpy.context.object; l.scale = (0.05, 0.05, bz - 0.04); l.data.materials.append(mat("bench", (0.25, 0.2, 0.14)))

sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.cycles.samples = SAMP
sc.cycles.use_denoising = True; sc.cycles.max_bounces = 3
sc.render.resolution_x = RES; sc.render.resolution_y = RES
w = sc.world or bpy.data.worlds.new("W"); sc.world = w; w.use_nodes = True
bg = w.node_tree.nodes.get("Background"); bg.inputs[0].default_value = (0.09, 0.08, 0.075, 1)
sc.view_settings.view_transform = "AgX"; sc.view_settings.look = "AgX - Medium High Contrast"

def add_light(name, loc, energy, size=3):
    l = bpy.data.lights.new(name, "AREA"); l.energy = energy; l.size = size
    o = bpy.data.objects.new(name, l); sc.collection.objects.link(o); o.location = loc
    o.rotation_euler = (center - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return o
cd = bpy.data.cameras.new("cam"); cd.type = "ORTHO"; cd.ortho_scale = H * 1.1
cam = bpy.data.objects.new("cam", cd); sc.collection.objects.link(cam); sc.camera = cam
lights = []
os.makedirs(OUT + "_tiles", exist_ok=True)
for v in VIEWS:
    ang = math.radians(ANG[v])
    for l in lights: bpy.data.objects.remove(l)
    # lights follow the camera so every view is lit the same way
    def rot(p):
        c, s = math.cos(ang + math.pi / 2), math.sin(ang + math.pi / 2)
        return Vector((c * p[0] - s * p[1], s * p[0] + c * p[1], p[2]))
    lights = [add_light("key", center + rot((-2, -3, 2)) * H * .8, 260 * H * H),
              add_light("fill", center + rot((3, -2, .5)) * H * .8, 70 * H * H),
              add_light("rim", center + rot((0, 3, 2)) * H * .8, 300 * H * H)]
    d = H * 3
    cam.location = center + Vector((math.cos(ang) * d, math.sin(ang) * d, H * 0.12))
    cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
    for f in FRAMES:
        sc.frame_set(f)
        sc.render.filepath = f"{OUT}_tiles/{v}_{f:04d}.png"
        bpy.ops.render.render(write_still=True)
print("RENDERED", OUT)
