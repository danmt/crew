# name_nodes.py ship/leader.json ship/leader.glb : give unnamed mesh nodes (made by make_ship's quantize step when a
# mesh node also has children, e.g. "Cigar") the name "<mesh name>Mesh", in both the json and the glb.
import json, struct, sys
def fix(g):
    n = 0
    for nd in g["nodes"]:
        if "name" not in nd and "mesh" in nd:
            nd["name"] = g["meshes"][nd["mesh"]].get("name", "mesh") + "Mesh"; n += 1
    return n
js, gb = sys.argv[1], sys.argv[2]
d = json.load(open(js)); n = fix(d["gltf"]); json.dump(d, open(js, "w"), separators=(",", ":"))
raw = open(gb, "rb").read(); jl = struct.unpack_from("<I", raw, 12)[0]; g = json.loads(raw[20:20 + jl]); fix(g)
rest = raw[20 + jl:]; j = json.dumps(g, separators=(",", ":")).encode(); j += b" " * ((4 - len(j) % 4) % 4)
open(gb, "wb").write(struct.pack("<III", 0x46546C67, 2, 20 + len(j) + len(rest)) + struct.pack("<II", len(j), 0x4E4F534A) + j + rest)
print("named", n, "mesh nodes")
