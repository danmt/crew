# Run clip for the Codex builder spider: a fast alternating-tetrapod scuttle, in place (treadmill), body low and level.
# Reuses codex/build/canim.py (rig, IK, keying) without touching the clips already in the blend.
# Usage: CB_DIR=../codex/build bl.sh -b ../codex/L/C12_s.blend --python crun.py -- out.blend
import bpy, os, sys, math
src = open(os.path.join(os.environ["CB_DIR"], "canim.py")).read()
src = src.replace("for tr in list(ad.nla_tracks): ad.nla_tracks.remove(tr)\nfor a in list(bpy.data.actions): bpy.data.actions.remove(a)\n",
                  "for tr in list(ad.nla_tracks):\n    if tr.name in ('Run', 'WalkChk'): ad.nla_tracks.remove(tr)\n"
                  "for a in list(bpy.data.actions):\n    if a.name in ('Run', 'WalkChk'): bpy.data.actions.remove(a)\n")
src = src[:src.index("CLIPS = os.environ.get")]
exec(src)
from mathutils import Vector
E = os.environ.get
RN = int(E("CRUN_N", "14"))                       # frames per cycle
RT = RN / FPS
RV = float(E("CRUN_V", "2.75"))                   # ground speed, m/s
RSTRIDE = RV * RT / 2                             # stance length (duty 0.5)
RLIFT = float(E("CRUN_LIFT", "0.17"))
RDROP = float(E("CRUN_DROP", "0.035"))            # body lower than the walk
RPITCH = float(E("CRUN_PITCH", "2.5"))            # nose down, degrees
RSHIFT = float(E("CRUN_SHIFT", "-0.04"))          # stance centre shift (y, - = forward)

def hermite(p0, m0, p1, m1, u):
    u2, u3 = u * u, u * u * u
    return (2 * u3 - 3 * u2 + 1) * p0 + (u3 - 2 * u2 + u) * m0 + (-2 * u3 + 3 * u2) * p1 + (u3 - u2) * m1

def run_foot(u):
    """u in [0,1): stance first half (contact moves back +Y at RV), swing second half (velocity-matched at both ends)."""
    if u < 0.5:
        k = u / 0.5; return Vector((0, RSHIFT - RSTRIDE / 2 + RSTRIDE * k, 0))
    k = (u - 0.5) / 0.5
    m = RSTRIDE                                       # dy/dk of the stance (same units), so the foot leaves and lands moving back
    y = hermite(RSHIFT + RSTRIDE / 2, m, RSHIFT - RSTRIDE / 2, m, k)
    z = RLIFT * 16 * k * k * (1 - k) ** 2
    return Vector((0, y, z))

def run(t):
    u = (t / RT) % 1.0
    w2 = 4 * math.pi * u                              # twice per cycle (each tetrapod's push)
    pos = C0 + Vector((0, 0, -RDROP + 0.011 * math.cos(w2 - 0.6)))
    eul = (RPITCH + 0.8 * math.sin(w2 - 0.6), 1.4 * math.sin(2 * math.pi * u), 2.0 * math.sin(2 * math.pi * u + 0.5))
    G = Gmat(pos, eul)
    feet = {}
    for k in ALL:
        uu = (u + (0.0 if k in GROUP_A else 0.5)) % 1.0
        feet[k] = REST_FEET[k] + run_foot(uu)
    legs = legs_ik(G, feet)
    palps = {"L": (-22, 26, 12), "R": (-22, 26, 12)}
    ex = base_extra(t, -360 * t / RT, 3 * math.sin(w2), palps, 0.0)
    ex["Abdomen"] = piv(BONES["Abdomen"][0], rot((1, 0, 0), 2.5 + 2.2 * math.sin(w2 - 1.2)) @ rot((0, 0, 1), 3.0 * math.sin(2 * math.pi * u - 0.8)))
    return G, legs, ex

if E("CRUN_DRY"):
    lo = 9
    for f in range(RN):
        G, legs, ex = run(f / FPS)
        print("DRY", f, "lift", round(ground_lift(G, legs), 4))
    sys.exit(0)
if E("WALKCHK"):                                       # the current canim.py must reproduce the blend's Walk
    key_clip("WalkChk", 30, walk)
    A, B = bpy.data.actions["Walk"], bpy.data.actions["WalkChk"]; worst = 0
    for fc in B.fcurves:
        fa = A.fcurves.find(fc.data_path, index=fc.array_index)
        if fa is None: continue
        for f in range(1, 32): worst = max(worst, abs(fa.evaluate(f) - fc.evaluate(f)))
    print("WALKCHK max |diff|", worst)
    sys.exit(0)
key_clip("Run", RN, run)
print(f"RUN spider {RN + 1} keys, cycle {RT:.4f} s, stride {RSTRIDE:.4f} m, speed {RSTRIDE / (RT / 2):.4f} m/s")
out = sys.argv[sys.argv.index("--") + 1:][0]
bpy.ops.wm.save_as_mainfile(filepath=out); print("SAVED", out)
