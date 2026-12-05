import json, sys, collections
d = json.load(open(sys.argv[1])); g = d["gltf"]
for a in g["animations"]:
    c = collections.Counter(); n = collections.Counter()
    for ch in a["channels"]:
        k = g["nodes"][ch["target"]["node"]].get("name", "?"); k = "Leg" if k.startswith("Leg") else ("Eye" if k.startswith("Eye") else k)
        c[k + ":" + ch["target"]["path"]] += g["accessors"][a["samplers"][ch["sampler"]]["input"]]["count"]; n[k + ":" + ch["target"]["path"]] += 1
    print(a["name"], {k: (n[k], c[k]) for k in c})
