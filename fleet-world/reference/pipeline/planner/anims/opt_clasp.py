# Random hill-climb on clips.CP (clasp parameters) to minimise arm/hand interpenetration in Idle + Walk.
import bpy, sys, os, random, json, math
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from riglib import *
import clips, coll
from clips import CP
CP["ps"] = float(os.environ.get("PS", -1))
random.seed(int(os.environ.get("SEED", 1)))
SIDE = ("Left", "Right")
ARMP = [b(s + n) for s in SIDE for n in ("Arm", "ForeArm", "Hand", "HandMiddle1")]
BODY = [b(n) for n in ("Hips", "Spine", "Spine1", "Spine2", "LeftUpLeg", "RightUpLeg")]
pairs = []
for a in ARMP:
    for c in BODY:
        if not (a.endswith("Arm") and not a.endswith("ForeArm") and c.endswith("Spine2")): pairs.append((a, c))
for a in ARMP[:4]:
    for c in ARMP[4:]: pairs.append((a, c))
nI, fI, _ = clips.Idle(); nW, fW, _ = clips.Walk()
FR = [(fI, 0), (fI, 45), (fI, 90), (fW, 0), (fW, 9), (fW, 17), (fW, 26)]
def cost(verbose=False):
    tot = 0; pen = 0; worst = {}
    for fn, i in FR:
        p = fn(i)
        sc = coll.score(p, pairs)
        for k, v in sc.items():
            tot += v
            if v and verbose: worst[k] = max(worst.get(k, 0), v)
        # read as a clasp: left palm over the right wrist, right hand near the back
        lp = coll.centroid(p, b("LeftHand")); rp_ = coll.centroid(p, b("RightHand"))
        d = np.linalg.norm(lp - rp_); pen += 3000 * max(0, d - float(os.environ.get("DH", 0.06)))
        rh = coll.centroid(p, b("RightHand")); sp = np.array(p.head(b("Spine")))
        pen += 3000 * max(0, (rh[1] - sp[1]) - 0.33)
    if verbose: print("WORST", {f"{k[0][10:]}/{k[1][10:]}": v for k, v in sorted(worst.items(), key=lambda x: -x[1])[:12]})
    return tot + pen, tot, pen
STEP = dict(ps=0, rx=0.02, ry=0.02, rz=0.02, lx=0.02, ly=0.02, lz=0.02, rpx=0.3, rpy=0.3, rpz=0.3, lpx=0.3, lpy=0.3, lpz=0.3,
            rfz=0.15, rcurl=15, lfz=0.15, lcurl=15, rpalm=0.2, lpalm=0.2)
if os.environ.get("INIT"): CP.update(json.loads(open(os.environ["INIT"]).read()))
best = dict(CP); bc = cost(True); print("START", bc)
IT = int(os.environ.get("IT", 250))
for it in range(IT):
    cand = dict(best)
    for k in random.sample(list(STEP), random.randint(1, 4)):
        cand[k] = best[k] + random.gauss(0, STEP[k] * (1.0 if it < IT * 0.6 else 0.4))
    for k in ("rfz", "lfz", "rpalm", "lpalm"): cand[k] = max(-0.35, min(0.35, cand[k]))
    cand["rcurl"] = min(100, max(0, cand["rcurl"])); cand["lcurl"] = min(100, max(0, cand["lcurl"]))
    CP.update(cand); c = cost()
    if c[0] < bc[0]: best, bc = cand, c; print(it, c, flush=True)
CP.update(best); cost(True)
print("BEST", json.dumps({k: round(v, 4) for k, v in best.items()}))
open(os.environ.get("OUT", "/tmp/cp.json"), "w").write(json.dumps(best))
