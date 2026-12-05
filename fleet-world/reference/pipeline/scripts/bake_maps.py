# Bake texel-space maps for the droid atlas: object position, object normal, AO, pointiness, coverage.
# Usage: bl.sh -b --python bake_maps.py -- rigged.blend outdir RES
import bpy, bmesh, sys, os
import numpy as np

argv = sys.argv[sys.argv.index("--") + 1:]
src, od, R = argv[0], argv[1], int(argv[2])
bpy.ops.wm.open_mainfile(filepath=src)
sc = bpy.context.scene
sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.cycles.samples = 64
arm = bpy.data.objects["Armature"]
if arm.animation_data:
    arm.animation_data.action = None
    for t in arm.animation_data.nla_tracks: t.mute = True
for p in arm.pose.bones:
    p.location = (0, 0, 0); p.rotation_quaternion = (1, 0, 0, 0); p.rotation_euler = (0, 0, 0)
obj = bpy.data.objects["ClaudeDroid"]
mats = [m.name for m in obj.data.materials]
keep = {i for i, n in enumerate(mats) if n in ("DroidMat", "Glow")}

# duplicate mesh data, drop joint faces (caps/plugs share bogus UVs)
me = obj.data.copy(); bm = bmesh.new(); bm.from_mesh(me)
bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index not in keep], context="FACES")
bm.to_mesh(me); bm.free()
dup = bpy.data.objects.new("BakeDup", me); sc.collection.objects.link(dup)
obj.hide_render = True
for o in sc.objects:
    if o is not dup and o.type == "MESH": o.hide_render = True
bm_mat = bpy.data.materials.new("BakeMat"); bm_mat.use_nodes = True
me.materials.clear(); me.materials.append(bm_mat)
for p in me.polygons: p.material_index = 0
nt = bm_mat.node_tree; nt.nodes.clear()
out = nt.nodes.new("ShaderNodeOutputMaterial")
img_node = nt.nodes.new("ShaderNodeTexImage"); nt.nodes.active = img_node
for o in sc.objects: o.select_set(False)
dup.select_set(True); bpy.context.view_layer.objects.active = dup

def new_img(name):
    im = bpy.data.images.new(name, R, R, alpha=True, float_buffer=True)
    im.generated_color = (0, 0, 0, 0)
    return im

def save(im, name):
    a = np.array(im.pixels[:], dtype=np.float32).reshape(R, R, 4)
    np.save(os.path.join(od, name + ".npy"), a)

def bake_emit(name, build):
    for n in list(nt.nodes):
        if n not in (out, img_node): nt.nodes.remove(n)
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(build(), em.inputs[0]); nt.links.new(em.outputs[0], out.inputs[0])
    im = new_img(name); img_node.image = im
    bpy.ops.object.bake(type="EMIT", margin=3, use_clear=True)
    save(im, name); print("BAKED", name, flush=True)

def pos_sock():
    g = nt.nodes.new("ShaderNodeNewGeometry"); return g.outputs["Position"]
bake_emit("pos", pos_sock)                  # object==world here (identity transforms)
def nrm_sock():
    g = nt.nodes.new("ShaderNodeNewGeometry")
    # flat face normal -> encode 0..1
    vm = nt.nodes.new("ShaderNodeVectorMath"); vm.operation = "MULTIPLY_ADD"
    vm.inputs[1].default_value = (0.5, 0.5, 0.5); vm.inputs[2].default_value = (0.5, 0.5, 0.5)
    nt.links.new(g.outputs["True Normal"], vm.inputs[0]); return vm.outputs[0]
bake_emit("nrm", nrm_sock)
def point_sock():
    g = nt.nodes.new("ShaderNodeNewGeometry"); return g.outputs["Pointiness"]
bake_emit("point", point_sock)
def cover_sock():
    rgb = nt.nodes.new("ShaderNodeRGB"); rgb.outputs[0].default_value = (1, 1, 1, 1); return rgb.outputs[0]
bake_emit("cover", cover_sock)
# AO
for n in list(nt.nodes):
    if n not in (out, img_node): nt.nodes.remove(n)
d = nt.nodes.new("ShaderNodeBsdfDiffuse"); nt.links.new(d.outputs[0], out.inputs[0])
im = new_img("ao"); img_node.image = im
sc.world = sc.world or bpy.data.worlds.new("W")
sc.cycles.samples = 48
bpy.ops.object.bake(type="AO", margin=3, use_clear=True)
save(im, "ao"); print("BAKED ao", flush=True)
