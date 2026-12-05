# strip_static.py in.glb out.glb : drop animation channels whose keys are all equal to the node's rest TRS
# (Blender exports translation/scale for every bone even when only rotations are keyed). make_ship prunes the
# orphaned accessors. The page's mixer then leaves those properties at the node rest value, which is what they were.
import json, struct, sys
import numpy as np
src, dst = sys.argv[1], sys.argv[2]
raw = open(src, "rb").read()
jl = struct.unpack_from("<I", raw, 12)[0]; js = json.loads(raw[20:20 + jl])
binoff = 20 + jl; bl = struct.unpack_from("<I", raw, binoff)[0]; bin_ = raw[binoff + 8: binoff + 8 + bl]
CT = {5126: np.float32, 5123: np.uint16, 5122: np.int16, 5121: np.uint8}
NC = {"SCALAR": 1, "VEC3": 3, "VEC4": 4}
def acc(i):
    a = js["accessors"][i]; bv = js["bufferViews"][a["bufferView"]]
    off = bv.get("byteOffset", 0) + a.get("byteOffset", 0); n = NC[a["type"]]
    return np.frombuffer(bin_, CT[a["componentType"]], a["count"] * n, off).reshape(a["count"], n).astype(np.float64)
rest = {"translation": [0, 0, 0], "scale": [1, 1, 1], "rotation": [0, 0, 0, 1]}
drop = 0
for an in js["animations"]:
    keep = []
    for ch in an["channels"]:
        pth = ch["target"]["path"]; node = js["nodes"][ch["target"]["node"]]
        v = acc(an["samplers"][ch["sampler"]]["output"])
        r = np.array(node.get(pth, rest[pth]))
        if pth != "rotation" and np.abs(v - r).max() < 1e-5: drop += 1; continue
        keep.append(ch)
    used = sorted({c["sampler"] for c in keep}); remap = {o: n for n, o in enumerate(used)}
    an["samplers"] = [an["samplers"][o] for o in used]
    for c in keep: c["sampler"] = remap[c["sampler"]]
    an["channels"] = keep
j = json.dumps(js, separators=(",", ":")).encode(); j += b" " * ((4 - len(j) % 4) % 4)
out = struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(j) + 8 + len(bin_)) + struct.pack("<II", len(j), 0x4E4F534A) + j + struct.pack("<II", len(bin_), 0x004E4942) + bin_
open(dst, "wb").write(out)
print("stripped", drop, "static channels")
