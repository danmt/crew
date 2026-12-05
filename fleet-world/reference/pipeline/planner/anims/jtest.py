# Joint-limit test: bakes a "JT" action, one extreme pose per frame (both sides), for magenta-backface review.
import bpy, sys, os, math
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from riglib import *
import clips
from clips import torso, clav, plant, side_sign
def base():
    p = Pose(); torso(p, Q()); clav(p, "Left"); clav(p, "Right")
    arm_fk(p, "Left", 12, 0, 8, palm_in=80, curl=20); arm_fk(p, "Right", 12, 0, 8, palm_in=80, curl=20)
    plant(p, "Left", 0.13, -0.055); plant(p, "Right", -0.13, -0.055); return p
def leg_fk(p, side, flex, knee, abd=0, foot=0):
    sg = side_sign(side)
    p.chain(b(side + "UpLeg"), qax(Y, sg * abd) @ qax(X, -flex))
    p.chain(b(side + "Leg"), qax(X, knee)); p.chain(b(side + "Foot"), qax(X, foot)); p.chain(b(side + "ToeBase"), Q()); p.chain(b(side + "Toe_End"), Q())
P_ = []
def f(fn): P_.append(fn)
f(lambda p: torso(p, Q(), neck=qax(X, 25), head=qax(X, 30)))                       # 0 head down
f(lambda p: torso(p, Q(), neck=qax(X, -20) @ qax(Z, 25), head=qax(X, -25) @ qax(Z, 45)))  # 1 head back + turn
f(lambda p: torso(p, Q(), spine=[qax(X, 15), qax(X, 15), qax(X, 15)]))               # 2 spine forward 45
f(lambda p: torso(p, Q(), spine=[qax(Y, 10) @ qax(Z, 15), qax(Y, 10) @ qax(Z, 15), qax(Y, 8) @ qax(Z, 10)]))  # 3 side bend + twist
def armfwd(p):
    for s in ("Left", "Right"): arm_fk(p, s, 10, 95, 120, palm_in=60, curl=80, rel=p.D[b("Spine2")])
f(armfwd)                                                                             # 4 arms forward, elbows bent
def armup(p):
    for s in ("Left", "Right"): clav(p, s, 20, 0); arm_fk(p, s, 95, 0, 0, palm_in=0, curl=0)
f(armup)                                                                              # 5 arms abducted 95
def armback(p):
    for s in ("Left", "Right"): arm_fk(p, s, 10, -45, 30, palm_in=90, curl=60, wrist=-50)
f(armback)                                                                            # 6 arms back, wrists bent
def legsit(p):
    p.T = V((0, 0.0, -0.3)); leg_fk(p, "Left", 95, 120, 5, -25); leg_fk(p, "Right", 95, 120, -5, -25)
f(legsit)                                                                             # 7 thigh 95, knee 120
def legback(p):
    leg_fk(p, "Left", -35, 10, 0, 40); leg_fk(p, "Right", 40, 135, 25, -40)
f(legback)                                                                            # 8 leg back / leg up knee 135
def wide(p):
    leg_fk(p, "Left", 10, 20, 40, 30); leg_fk(p, "Right", 10, 20, 40, -30)
f(wide)                                                                               # 9 legs abducted 40, feet pitched
arm.animation_data_create()
for t in list(arm.animation_data.nla_tracks): arm.animation_data.nla_tracks.remove(t)
for a in list(bpy.data.actions): bpy.data.actions.remove(a)
def fn(i):
    p = base(); P_[i // 3](p); return p
act = bake("JT", 3 * len(P_), fn, False)
tr = arm.animation_data.nla_tracks.new(); tr.name = "JT"; tr.strips.new("JT", 1, act); tr.mute = True
arm.animation_data.action = None
bpy.ops.wm.save_as_mainfile(filepath=sys.argv[sys.argv.index("--") + 1])
print("JT", len(P_))
