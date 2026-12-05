# Joint-limit test: bakes a "JT" action, one extreme pose per 3 frames, for magenta-backface review.
import bpy, sys, os, math
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from riglib import *
import clips
from clips import torso, plant, fin, r_hang, l_hang
def base():
    p = Pose(); torso(p, Q()); r_hang(p); l_hang(p)
    plant(p, "L", 0.20, 0.0); plant(p, "R", -0.20, 0.0); return p
def legfk(p, sd, flex, knee, abd=0, foot=0):
    sg = 1 if sd == "L" else -1
    p.chain(sd + "_Thigh", qax(Y, sg * abd) @ qax(X, -flex)); p.chain(sd + "_Shin", qax(X, knee)); p.chain(sd + "_Foot", qax(X, foot))
def armfk(p, sd, fwd, out, elbow, wrist=0, twist=0):
    sg = 1 if sd == "L" else -1; ua, fa, hd = ARMB[sd]
    p.chain(ua, qax(Y, -sg * out) @ qax(X, -fwd)); p.chain(fa, qax(X, -elbow)); p.chain(hd, qax(Z, twist) @ qax(X, -wrist))
    if sd == "R": p.chain("ToolTip", Q())
    else: p.chain("L_Claw1", Q()); p.chain("L_Claw2", Q())
P_ = []
def f(fn): P_.append(fn)
f(lambda p: torso(p, Q(), chest=qax(X, 20), head=qax(X, 35)))                                     # 0 chest fwd, head down
f(lambda p: torso(p, Q(), chest=qax(X, -10) @ qax(Z, 25), head=qax(X, -25) @ qax(Z, 50)))         # 1 lean back, twist, head turn
f(lambda p: torso(p, Q(), spine=qax(Y, 15), chest=qax(Y, 12), head=qax(Y, 25)))                  # 2 side bend
def a1(p): armfk(p, "R", 100, 10, 110, 40, 90); armfk(p, "L", 100, 10, 120, 40, 90)
f(a1)                                                                                              # 3 arms forward, elbows bent, wrist flex + twist
def a2(p): armfk(p, "R", 0, 95, 10, 0, 0); armfk(p, "L", 0, 95, 10, 0, 0)
f(a2)                                                                                              # 4 arms out 95
def a3(p): armfk(p, "R", -45, 10, 60, -50, -90); armfk(p, "L", -45, 10, 70, -50, -90)
f(a3)                                                                                              # 5 arms back, wrists back
def a4(p): armfk(p, "R", 160, 0, 20, 0, 0); armfk(p, "L", 160, 0, 20, 0, 0); p.chain("L_Claw1", qax(X, 35)); p.chain("L_Claw2", qax(X, -35))
f(a4)                                                                                              # 6 arms overhead, claws open
def l1(p): p.T = V((0, 0, -0.22)); legfk(p, "L", 95, 130, 5, -30); legfk(p, "R", 95, 130, -5, -30)
f(l1)                                                                                              # 7 deep squat: thigh 95, knee 130
def l2(p): legfk(p, "L", -40, 10, 0, 40); legfk(p, "R", 70, 120, 25, -40)
f(l2)                                                                                              # 8 leg back / knee up 120
def l3(p): legfk(p, "L", 10, 20, 40, 30); legfk(p, "R", 10, 20, 40, -30)
f(l3)                                                                                              # 9 legs abducted 40, feet pitched
arm.animation_data_create()
for t in list(arm.animation_data.nla_tracks): arm.animation_data.nla_tracks.remove(t)
for a in list(bpy.data.actions): bpy.data.actions.remove(a)
def fn(i):
    p = base(); P_[i // 3](p); return fin(p)
act = bake("JT", 3 * len(P_), fn, False)
tr = arm.animation_data.nla_tracks.new(); tr.name = "JT"; tr.strips.new("JT", 1, act); tr.mute = True
arm.animation_data.action = None
bpy.ops.wm.save_as_mainfile(filepath=sys.argv[sys.argv.index("--") + 1])
print("JT", len(P_))
