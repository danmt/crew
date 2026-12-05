# compact_json.py ship/x.json : shrink the glTF JSON inside the ship bundle without touching the binary:
# drop default "normalized": false, round node TRS and accessor min/max to 6 significant digits.
import json, sys
p = sys.argv[1]; d = json.load(open(p)); g = d["gltf"]; n0 = len(json.dumps(g, separators=(",", ":")))
def r6(x): return float("%.6g" % x)
for a in g["accessors"]:
    if a.get("normalized") is False: del a["normalized"]
    if a.get("byteOffset") == 0: del a["byteOffset"]
    for k in ("min", "max"):
        if k in a:
            # input (time) bounds must still bracket the data: round outward
            a[k] = [r6(v) for v in a[k]]
for nd in g["nodes"]:
    for k in ("translation", "rotation", "scale"):
        if k in nd: nd[k] = [r6(v) for v in nd[k]]
for an in g["animations"]:
    for s in an["samplers"]:
        if s.get("interpolation") == "LINEAR": del s["interpolation"]
s = json.dumps(d, separators=(",", ":")); open(p, "w").write(s)
print("compact json", n0, "->", len(json.dumps(g, separators=(",", ":"))), "bundle", len(s))
