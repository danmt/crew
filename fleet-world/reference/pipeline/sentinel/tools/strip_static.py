# strip_static.py in.glb out.glb : drop animation channels (node, path) whose keys equal the node's rest TRS in EVERY clip.
# A channel that moves in any clip is kept in all of them, so crossfades never inherit a stale value from another clip.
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
moving = set()
for an in js["animations"]:
    for ch in an["channels"]:
        pth = ch["target"]["path"]; node = js["nodes"][ch["target"]["node"]]
        v = acc(an["samplers"][ch["sampler"]]["output"]); r = np.array(node.get(pth, rest[pth]))
        if pth == "rotation": d = np.minimum(np.abs(v - r).max(1), np.abs(v + r).max(1)).max()
        else: d = np.abs(v - r).max()
        if d > 1e-5: moving.add((ch["target"]["node"], pth))
drop = 0
PERCLIP = __import__("os").environ.get("PERCLIP", "1") == "1"
def static(an, ch):
    pth = ch["target"]["path"]; node = js["nodes"][ch["target"]["node"]]
    v = acc(an["samplers"][ch["sampler"]]["output"]); r = np.array(node.get(pth, rest[pth]))
    d = np.minimum(np.abs(v - r).max(1), np.abs(v + r).max(1)).max() if pth == "rotation" else np.abs(v - r).max()
    return d <= 1e-5
for an in js["animations"]:
    if PERCLIP: keep = [c for c in an["channels"] if not static(an, c)]   # three.js restores rest for unbound tracks
    else: keep = [c for c in an["channels"] if (c["target"]["node"], c["target"]["path"]) in moving]
    drop += len(an["channels"]) - len(keep)
    used = sorted({c["sampler"] for c in keep}); remap = {o: n for n, o in enumerate(used)}
    an["samplers"] = [an["samplers"][o] for o in used]
    for c in keep: c["sampler"] = remap[c["sampler"]]
    an["channels"] = keep
# ---- error-bounded key reduction (Ramer-Douglas-Peucker on the whole value vector, absolute tolerance).
# make_ship's greedy resample erases slow, smooth motion (each key is judged against its original neighbours, so the
# error accumulates); run make_ship with RTOL=1e-7 and reduce keys here instead.
import os
TOL = {"rotation": float(os.environ.get("TOLR", "6e-4")), "translation": float(os.environ.get("TOLT", "4e-4")), "scale": float(os.environ.get("TOLS", "4e-3"))}
def rdp(t, v, tol):
    keep = np.zeros(len(t), bool); keep[0] = keep[-1] = True; stack = [(0, len(t) - 1)]
    while stack:
        a, b_ = stack.pop()
        if b_ - a < 2: continue
        f = ((t[a + 1:b_] - t[a]) / (t[b_] - t[a]))[:, None]
        err = np.abs(v[a + 1:b_] - (v[a] * (1 - f) + v[b_] * f)).max(1)
        k = int(err.argmax())
        if err[k] > tol: keep[a + 1 + k] = True; stack += [(a, a + 1 + k), (a + 1 + k, b_)]
    return keep
extra = bytearray(); nkeys = [0, 0]
def add_acc(arr, typ, minmax=False, i16=False):
    global extra
    while len(extra) % 4: extra.append(0)
    off = len(extra)
    if i16: extra += np.round(np.clip(arr, -1, 1) * 32767).astype(np.int16).tobytes()
    else: extra += arr.astype(np.float32).tobytes()
    a = {"bufferView": len(js["bufferViews"]), "byteOffset": off, "componentType": 5122 if i16 else 5126, "count": len(arr), "type": typ}
    if i16: a["normalized"] = True
    if minmax: a["min"] = [float(arr.min())]; a["max"] = [float(arr.max())]
    js["accessors"].append(a); return len(js["accessors"]) - 1
SHARE = os.environ.get("SHARE", "0") == "1"; I16 = os.environ.get("I16", "1") == "1"
TYP = {"rotation": "VEC4", "translation": "VEC3", "scale": "VEC3"}
for an in js["animations"]:
    chans = []
    T0 = min(float(acc(sm_["input"])[:, 0].min()) for sm_ in an["samplers"]) if os.environ.get("T0SHIFT", "1") == "1" else 0.0   # blender frame 1 -> t = 0
    for ch in an["channels"]:
        sm = an["samplers"][ch["sampler"]]; pth = ch["target"]["path"]
        t = acc(sm["input"])[:, 0] - T0; v = acc(sm["output"])
        if pth == "rotation":
            for i in range(1, len(v)):
                if np.dot(v[i], v[i - 1]) < 0: v[i] = -v[i]
        chans.append((ch, sm, pth, t, v))
    if os.environ.get("SHARE") == "2":     # one time base per group: a leg's four bones share their key times
        groups = {}
        for c in chans:
            nm = js["nodes"][c[0]["target"]["node"]].get("name", "")
            groups.setdefault(nm.split("_")[0] if nm.startswith(("Leg", "Whip")) else nm + c[2], []).append(c)
        for gk, cs in groups.items():
            t = max((c[3] for c in cs), key=len)
            cs = [(ch, sm, pth, t, v if len(tt) == len(t) else np.stack([np.interp(t, tt, v[:, j]) for j in range(v.shape[1])], 1)) for ch, sm, pth, tt, v in cs]
            V_ = np.concatenate([c[4] / TOL[c[2]] for c in cs], 1)
            k = rdp(t, V_, 1.0); ti = add_acc(t[k], "SCALAR", True)
            for ch, sm, pth, _, v in cs:
                sm["input"] = ti; sm["output"] = add_acc(v[k], TYP[pth], i16=(I16 and pth == "rotation"))
                nkeys[0] += len(t); nkeys[1] += int(k.sum())
    elif SHARE:      # one time base per clip: joint RDP over every channel, each scaled by its own tolerance
        t = max((c[3] for c in chans), key=len)
        chans = [(ch, sm, pth, t, v if len(tt) == len(t) else np.stack([np.interp(t, tt, v[:, j]) for j in range(v.shape[1])], 1))
                 for ch, sm, pth, tt, v in chans]
        V_ = np.concatenate([c[4] / TOL[c[2]] for c in chans], 1)
        k = rdp(t, V_, 1.0); ti = add_acc(t[k], "SCALAR", True)
        for ch, sm, pth, _, v in chans:
            sm["input"] = ti; sm["output"] = add_acc(v[k], TYP[pth], i16=(I16 and pth == "rotation"))
            nkeys[0] += len(t); nkeys[1] += int(k.sum())
    else:
        for ch, sm, pth, t, v in chans:
            k = rdp(t, v, TOL[pth]); nkeys[0] += len(t); nkeys[1] += int(k.sum())
            sm["input"] = add_acc(t[k], "SCALAR", True); sm["output"] = add_acc(v[k], TYP[pth], i16=(I16 and pth == "rotation"))
pad = (4 - len(bin_) % 4) % 4
js["bufferViews"].append({"buffer": 0, "byteOffset": len(bin_) + pad, "byteLength": len(extra)})
bin_ = bin_ + b"\0" * pad + bytes(extra); js["buffers"][0]["byteLength"] = len(bin_)
print("keys", nkeys[0], "->", nkeys[1])
j = json.dumps(js, separators=(",", ":")).encode(); j += b" " * ((4 - len(j) % 4) % 4)
out = struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(j) + 8 + len(bin_)) + struct.pack("<II", len(j), 0x4E4F534A) + j + struct.pack("<II", len(bin_), 0x004E4942) + bin_
open(dst, "wb").write(out)
print("stripped", drop, "static channels; kept", sum(len(a["channels"]) for a in js["animations"]))
