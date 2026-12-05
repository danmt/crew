import bpy, sys, os, itertools, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from riglib import *
import clips, coll
N, fn, _ = clips.Working()
FR = list(range(0, 150, 10))
for side, sg in (("Left", 1), ("Right", -1)):
    pre = "l" if side == "Left" else "r"
    pairs = [(b(side + "Arm"), b("Spine2")), (b(side + "ForeArm"), b("Spine2")), (b(side + "Arm"), b("Spine1")), (b(side + "ForeArm"), b("Spine1"))]
    res = []
    for px, py, pz in itertools.product((0.6, 0.9, 1.2, 1.6), (-0.2, 0.1, 0.35, 0.6), (-0.6, -0.3, 0.0, 0.3)):
        clips.WP.update({pre + "px": sg * px, pre + "py": py, pre + "pz": pz})
        tot = sum(sum(coll.score(fn(i), pairs).values()) for i in FR)
        res.append((tot, px, py, pz))
    res.sort(); print(side, res[:5])
    _, px, py, pz = res[0]; clips.WP.update({pre + "px": sg * px, pre + "py": py, pre + "pz": pz})
print("WP", json.dumps(clips.WP))
