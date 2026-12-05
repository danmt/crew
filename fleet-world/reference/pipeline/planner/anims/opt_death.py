# Hill-climb clips.DP (Death clasp release path + knee-rest hand) to minimise arm interpenetration.
import bpy, sys, os, random, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from riglib import *
import clips, coll
from clips import DP
random.seed(int(os.environ.get("SEED", 1)))
SIDE = ("Left", "Right")
ARMP = [b(s + n) for s in SIDE for n in ("Arm", "ForeArm", "Hand", "HandMiddle1")]
BODY = [b(n) for n in ("Hips", "Spine", "Spine1", "LeftUpLeg", "RightUpLeg", "LeftLeg", "RightLeg")]
pairs = [(a, c) for a in ARMP for c in BODY] + [(a, c) for a in ARMP[:4] for c in ARMP[4:]] + [(a, b("Spine2")) for a in ARMP if "Fore" in a or "Hand" in a]
N, fn, _ = clips.Death()
FR = list(range(6, 34, 2)) + list(range(74, 120, 5))
def cost(verbose=False):
    tot = 0; worst = {}; pen = 0
    for i in FR:
        p = fn(i); sc = coll.score(p, pairs)
        for k, v in sc.items():
            tot += v
            if v and verbose: worst[(k, i)] = v
        if i >= 100:   # the left hand must stay on the knee (near it), not float
            kn = np.array(p.point(b("LeftLeg"), HEAD[b("LeftLeg")])); hc = coll.centroid(p, b("LeftHand"))
            pen += 3000 * max(0, np.linalg.norm(hc - kn) - 0.12)
    if verbose: print("WORST", [(f"{k[0][0][10:]}/{k[0][1][10:]}@{k[1]}", v) for k, v in sorted(worst.items(), key=lambda x: -x[1])[:14]])
    return tot + pen, tot, pen
STEP = dict(sx=0.03, sy=0.03, sz=0.03, px=0.3, py=0.3, pz=0.3, mt=0.08, kx=0.02, ky=0.02, kz=0.02, kf=0.15, kc=10)
best = dict(DP); bc = cost(True); print("START", bc)
IT = int(os.environ.get("IT", 300))
for it in range(IT):
    cand = dict(best)
    for k in random.sample(list(STEP), random.randint(1, 3)):
        cand[k] = best[k] + random.gauss(0, STEP[k])
    cand["mt"] = min(0.8, max(0.2, cand["mt"]))
    DP.update(cand); c = cost()
    if c[0] < bc[0]: best, bc = cand, c; print(it, c, flush=True)
DP.update(best); cost(True)
print("BEST", json.dumps({k: round(v, 4) for k, v in best.items()}))
open(os.environ.get("OUT", "/tmp/dp.json"), "w").write(json.dumps(best))
