# Usage: bl.sh -b --python joint_test.py -- animated.blend outdir
# Bends each joint to its limits, renders 3 zoomed views per test; backfaces glow magenta to expose tears.
import bpy, sys, math, os, json
from mathutils import Vector, Quaternion, Matrix

argv = sys.argv[sys.argv.index("--") + 1:]
bpy.ops.wm.open_mainfile(filepath=argv[0]); outdir = argv[1]
os.makedirs(outdir, exist_ok=True)
sc = bpy.context.scene
arm = bpy.data.objects["Armature"]
if arm.animation_data:
    arm.animation_data.action = None
    for t in arm.animation_data.nla_tracks: t.mute = True
P = ""
pb = arm.pose.bones
for p in pb: p.rotation_mode = "XYZ"

# magenta backfaces
for m in bpy.data.materials:
    if not m.use_nodes: continue
    nt = m.node_tree
    outn = [n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"][0]
    src = outn.inputs[0].links[0].from_socket
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    em = nt.nodes.new("ShaderNodeEmission"); em.inputs[0].default_value = (1, 0, 1, 1); em.inputs[1].default_value = 3
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(geo.outputs["Backfacing"], mix.inputs[0])
    nt.links.new(src, mix.inputs[1]); nt.links.new(em.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], outn.inputs[0])
    m.use_backface_culling = False

sc.render.engine = "CYCLES"; sc.cycles.samples = 10; sc.cycles.use_denoising = True
sc.cycles.max_bounces = 3
R = int(os.environ.get("RES", "300"))
sc.render.resolution_x = sc.render.resolution_y = R
w = sc.world or bpy.data.worlds.new("W"); sc.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.35, 0.37, 0.4, 1)
w.node_tree.nodes["Background"].inputs[1].default_value = 1.6
sc.view_settings.view_transform = "Standard"
for o in list(sc.objects):
    if o.type in ("CAMERA", "LIGHT"): bpy.data.objects.remove(o)
ld = bpy.data.lights.new("sun", "SUN"); ld.energy = 3
lo = bpy.data.objects.new("sun", ld); sc.collection.objects.link(lo); lo.rotation_euler = (0.8, 0.2, -0.6)
cd = bpy.data.cameras.new("c"); cd.type = "ORTHO"
cam = bpy.data.objects.new("c", cd); sc.collection.objects.link(cam); sc.camera = cam

X, Yax, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)
def world_rot(bone_name, axis, deg):
    bone = arm.data.bones[P + bone_name]
    Rm = bone.matrix_local.to_3x3()
    return (Rm.inverted() @ Quaternion(Vector(axis), math.radians(deg)).to_matrix() @ Rm)

TESTS = json.loads(os.environ["TESTS"]) if "TESTS" in os.environ else [
    ["Neck", "X", 40], ["Neck", "X", -40], ["Head", "Z", 75], ["Head", "X", 35], ["Head", "Y", 30],
    ["Spine", "X", 40], ["Spine", "X", -25], ["Spine1", "Z", 40], ["Spine2", "Y", 25], ["Spine2", "X", 30],
    ["LeftShoulder", "Y", -30], ["LeftShoulder", "X", -30],
    ["LeftArm", "Y", -115], ["LeftArm", "Y", 35], ["LeftArm", "X", -100], ["LeftArm", "X", 60], ["LeftArm", "Z", 80],
    ["LeftForeArm", "X", -130], ["LeftForeArm", "Z", 90],
    ["LeftHand", "X", 70], ["LeftHand", "X", -70], ["LeftHand", "Z", 45],
    ["LeftUpLeg", "X", -100], ["LeftUpLeg", "X", 45], ["LeftUpLeg", "Y", -50], ["LeftUpLeg", "Z", 45],
    ["LeftLeg", "X", 130],
    ["LeftFoot", "X", 40], ["LeftFoot", "X", -40], ["LeftFoot", "Y", 25],
    ["LeftToeBase", "X", 40], ["LeftToeBase", "X", -30],
]
AX = {"X": X, "Y": Yax, "Z": Z}
views = [(-90, 0.15), (0, 0.15), (135, 0.35)]  # front, left side, back-3/4 (degrees around Z, elevation)
files = []
for ti, (bone, ax, deg) in enumerate(TESTS):
    for p in pb: p.rotation_euler = (0, 0, 0)
    pb[P + bone].rotation_euler = world_rot(bone, AX[ax] if isinstance(ax, str) else ax, deg).to_euler("XYZ")
    bpy.context.view_layer.update()
    jw = arm.matrix_world @ pb[P + bone].head
    tw = arm.matrix_world @ pb[P + bone].tail
    c = jw if "Tibia" in bone or "Tarsus" in bone or "Femur" in bone else jw.lerp(tw, 0.25)
    cd.ortho_scale = float(os.environ.get("OS", "0.5"))
    for vi, (ang, el) in enumerate(views):
        a = math.radians(ang)
        cam.location = c + Vector((math.cos(a), math.sin(a), el)).normalized() * 4
        cam.rotation_euler = (c - cam.location).to_track_quat("-Z", "Y").to_euler()
        f = os.path.join(outdir, f"t{ti:02d}_v{vi}.png")
        sc.render.filepath = f; bpy.ops.render.render(write_still=True); files.append(f)
    print("TEST", ti, bone, ax, deg, flush=True)
json.dump(TESTS, open(os.path.join(outdir, "tests.json"), "w"))
