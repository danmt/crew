# Run clip for the mixamorig humanoid droids (C7 Reviewer, Grok Triage), in the anims4 style:
# hand-keyed procedurally, analytic two-bone IK, contact solved on the real mesh, baked every frame
# (rotation_quaternion on all 27 bones + Hips location, linear).
# Usage: MESH=ClaudeDroid bl.sh -b in.blend --python hrun.py -- out.blend
# Adds/replaces only the "Run" action + its muted NLA track; every other action and track is left untouched.
import bpy, sys, os, math
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import numpy as np
from riglib import *

E = os.environ.get
TAU = 2 * math.pi
N = int(E("RUN_N", "20"))                  # frames per cycle (2 steps)
ST = int(E("RUN_ST", "7"))                 # stance frames per foot (duty = ST/N < 0.5 -> flight phase)
DUTY = ST / N
LC = float(E("RUN_LC", "0.70"))            # stance length (m): treadmill speed = LC / (ST/30)
YC = float(E("RUN_YC", "0.10"))            # stance centre (y, + = behind; the droid faces -Y)
FX = float(E("RUN_FX", "0.112"))           # foot x
YAW = 3.0                                  # toe-out
TH_HEEL = float(E("RUN_THH", "7"))         # toe-up pitch at touchdown (light heel/midfoot strike)
TH_TOE = float(E("RUN_THT", "40"))         # heel-up pitch at toe-off
S_HEEL, S_OFF = 0.14, 0.42
ZB = float(E("RUN_ZB", "-0.04"))          # mean hips drop
ZA = float(E("RUN_ZA", "0.022"))           # hips bob amplitude (low at mid-stance, high in flight)
LEAN = float(E("RUN_LEAN", "9"))         # pelvis forward pitch (deg); the spine adds ~3 deg more
VEL = LC / (ST / 30.0)                     # m/s
DY = LC / ST                               # m per frame

A0 = HEAD[b("LeftFoot")].copy()
ANKLE_Z = A0.z
FOOTV = np.concatenate([VERTS[b("LeftFoot")], VERTS[b("LeftToeBase")]])
def _pivot(pitch_deg):
    v = FOOTV
    R = np.array(qax(X, pitch_deg).to_matrix())
    w = (v - np.array(A0)) @ R.T
    i = np.argmin(w[:, 2] - 1e-3 * w[:, 1])
    return V(v[i])
H0 = _pivot(-TH_HEEL)
T0 = _pivot(TH_TOE * float(E("RUN_TPF", "1.0")))

def foot_q(yaw, pitch, roll=0):
    return qax(Z, yaw) @ qax(X, pitch) @ qax(Y, roll)
def side_sign(side): return 1 if side == "Left" else -1
def torso(pose, hips_q, spine=(), neck=None, head=None):
    pose.D[b("Hips")] = hips_q
    names = ["Spine", "Spine1", "Spine2"]
    for n, L in zip(names, spine): pose.chain(b(n), L)
    for n in names[len(spine):]: pose.chain(b(n), Q())
    pose.chain(b("Neck"), neck or Q())
    pose.chain(b("Head"), head or Q())
    pose.chain(b("HeadTop_End"), Q())
def clav(pose, side, raise_deg=0, fwd_deg=0):
    sg = side_sign(side)
    pose.chain(b(side + "Shoulder"), qax(Z, -sg * fwd_deg) @ qax(Y, -sg * raise_deg))

def stance(sg, s):
    """stance foot at progress s (0 touchdown .. 1 toe-off): ankle, pitch. Contact point moves back at VEL."""
    yaw = sg * YAW
    g = YC - LC / 2 + LC * s
    flat = V((sg * FX, g, ANKLE_Z))
    Qy = qax(Z, yaw)
    if s < S_HEEL:
        u = 1 - s / S_HEEL
        pitch = -TH_HEEL * u * u * (1.6 - 0.6 * u)
        piv0 = H0 - A0
    elif s <= S_OFF:
        return flat, 0.0
    else:
        u = (s - S_OFF) / (1 - S_OFF)
        pitch = TH_TOE * u * u * (1.25 - 0.25 * u)
        piv0 = T0 - A0
    piv = flat + Qy @ piv0
    return piv - foot_q(yaw, pitch) @ piv0, pitch

def hermite(p0, m0, p1, m1, u):
    u2, u3 = u * u, u * u * u
    return (2 * u3 - 3 * u2 + 1) * p0 + (u3 - 2 * u2 + u) * m0 + (-2 * u3 + 3 * u2) * p1 + (u3 - u2) * m1

def spline(knots, m_start, m_end, u):
    """piecewise cubic Hermite through knots [(u, value)], end tangents given (d value / du), Catmull-Rom inside."""
    n = len(knots)
    tang = []
    for k in range(n):
        if k == 0: tang.append(m_start)
        elif k == n - 1: tang.append(m_end)
        else: tang.append((knots[k + 1][1] - knots[k - 1][1]) / (knots[k + 1][0] - knots[k - 1][0]))
    for k in range(n - 1):
        u0, u1 = knots[k][0], knots[k + 1][0]
        if u <= u1 or k == n - 2:
            h = u1 - u0; t = (u - u0) / h
            return hermite(knots[k][1], tang[k] * h, knots[k + 1][1], tang[k + 1] * h, t)

# swing path knots (relative: y offsets from the stance centre YC, z above the rest ankle height)
SW_Y = [float(x) for x in E("RUN_SWY", "0.30,0.08,-0.30").split(",")]       # recovery (heel up behind), under hip, reach
SW_Z = [float(x) for x in E("RUN_SWZ", "0.34,0.29,0.13").split(",")]
SW_U = [0.30, 0.58, 0.84]
SW_P = [float(x) for x in E("RUN_SWP", "75,24,-4").split(",")]              # foot pitch at the knots

def foot(sg, ph):
    """(ankle, pitch, in_stance) at cycle phase ph (0 = this foot's touchdown)."""
    ph %= 1.0
    if ph < DUTY:
        a, p = stance(sg, ph / DUTY); return a, p, True
    u = (ph - DUTY) / (1 - DUTY)
    e = 1e-4; k = (1 - DUTY) / DUTY                     # d(stance s)/d(swing u)
    a0, p0 = stance(sg, 1.0); a0b, p0b = stance(sg, 1.0 - e)
    a1, p1 = stance(sg, 0.0); a1b, p1b = stance(sg, e)
    va0 = (a0 - a0b) / e * k; va1 = (a1b - a1) / e * k
    vp0 = (p0 - p0b) / e * k; vp1 = (p1b - p1) / e * k
    ys = [(0.0, a0.y)] + [(SW_U[j], YC + SW_Y[j]) for j in range(3)] + [(1.0, a1.y)]
    zs = [(0.0, a0.z)] + [(SW_U[j], ANKLE_Z + SW_Z[j]) for j in range(3)] + [(1.0, a1.z)]
    ps = [(0.0, p0)] + [(SW_U[j], SW_P[j]) for j in range(3)] + [(1.0, p1)]
    y = spline(ys, va0.y, va1.y, u); z = spline(zs, va0.z, va1.z, u)
    x = sg * FX + sg * 0.018 * math.sin(math.pi * u) ** 2     # swing a little wide around the stance leg
    pitch = spline(ps, vp0 * 0.5, vp1, u)
    return V((x, y, z)), pitch, False

def Run():
    def fn(i):
        ph = (i % N) / N
        p = Pose()
        stp = (2 * ph) % 1.0                                   # step phase, 0 = a touchdown
        mid_st = DUTY / 2; mid_fl = (DUTY + 0.5) / 1.0 * 1.0   # in step units: stance = [0, 2*DUTY)
        sd = 2 * DUTY                                           # stance fraction of a step
        bob = -math.cos(TAU * (stp - sd / 2))                   # -1 at mid-stance, +1 mid-flight-ish
        c1 = math.sin(TAU * (ph - 0.02))                        # + = over the left foot
        p.T = V((0.010 * c1, -0.02, ZB + ZA * bob))
        pel_yaw = -7.0 * math.cos(TAU * (ph - 0.03))            # left hip forward as the left leg reaches
        pel_roll = -3.0 * c1
        hips = qax(Z, pel_yaw) @ qax(Y, pel_roll) @ qax(X, LEAN)
        imp = math.exp(-((stp - 0.06) / 0.07) ** 2)             # touchdown impact pulse (each step)
        chest_yaw = 9.0 * math.cos(TAU * (ph - 0.06))           # shoulders counter-rotate against the pelvis
        torso(p, hips,
              spine=[qax(Y, 1.2 * c1) @ qax(Z, 0.40 * (chest_yaw - pel_yaw)) @ qax(X, 1.6),
                     qax(Y, 0.6 * c1) @ qax(Z, 0.35 * (chest_yaw - pel_yaw)) @ qax(X, 1.0 + 1.6 * imp),
                     qax(Z, 0.25 * (chest_yaw - pel_yaw)) @ qax(X, 0.4 + 0.8 * imp)])
        # head stabilised in world space: eyes forward, small nod on each impact
        p.chain(b("Neck"), Q())
        neck_target = qax(Z, 0.3 * chest_yaw) @ qax(X, 4.0 + 1.0 * imp)
        p.D[b("Neck")] = p.D[b("Spine2")].slerp(neck_target, 0.5)
        p.D[b("Head")] = qax(Z, 0.15 * chest_yaw) @ qax(X, 2.0 + 2.0 * imp) @ qax(Y, 0.5 * c1)
        p.chain(b("HeadTop_End"), Q())
        # arms: bent ~90 deg, pumping opposite to the legs
        sw = math.cos(TAU * (ph - 0.05))                        # + = right arm forward
        clav(p, "Left", 1.0 + 1.2 * imp, -5.0 * sw)
        clav(p, "Right", 1.0 + 1.2 * imp, 5.0 * sw)
        AF, AB = float(E("RUN_AF", "34")), float(E("RUN_AB", "30"))
        for side, s in (("Left", -sw), ("Right", sw)):
            sg = side_sign(side)
            swing = (AF * s if s > 0 else AB * s) + 6.0        # + forward
            fwd = max(0.0, s)
            bk = max(0.0, -s)
            elbow = float(E("RUN_EL", "92")) + float(E("RUN_ELF", "4")) * fwd - float(E("RUN_ELB", "26")) * bk + 3 * imp
            abd = float(E("RUN_ABD", "13")) + float(E("RUN_ABF", "5")) * fwd + float(E("RUN_ABB", "7")) * bk
            arm_fk(p, side, abd, swing, elbow, palm_in=82, wrist=4, curl=48, elbow_out=0.35)
        p.reach = []
        for side, off in (("Left", 0.0), ("Right", 0.5)):
            sg = side_sign(side)
            ank, pitch, st = foot(sg, ph - off)
            yaw = sg * YAW
            pole = qax(Z, yaw) @ V((sg * 0.10, -1, 0))
            q = foot_q(yaw, pitch)
            r = leg_ik(p, side, ank, pole, q, q)
            mz = min_z(p, [b(side + "Foot"), b(side + "ToeBase")])
            if mz < 0:                                          # contact solve: the sole never goes through the floor
                ank = ank + V((0, 0, -mz)); r = leg_ik(p, side, ank, pole, q, q)
            p.reach.append(r)
        return p
    return N + 1, fn, True

if __name__ == "__main__" or True:
    frames, fn, cyc = Run()
    if E("RUN_DRY"):
        # numeric preview: reach, foot clearance, flight
        prev = None
        for i in range(N + 1):
            p = fn(i)
            co = deform(p, [b(n) for n in ("LeftFoot", "LeftToeBase", "RightFoot", "RightToeBase")])
            if prev is not None:
                c = (co[:, 2] < 0.004) & (prev[:, 2] < 0.004)
                if c.any():
                    d = co[c] - prev[c] - np.array([0, DY, 0]); print(f"SLIP f{i:02d} {np.abs(d[:, :2]).max() * 1000:.2f} mm n={c.sum()}")
            prev = co
            if i == N: break
            zl = min_z(p, [b("LeftFoot"), b("LeftToeBase")]); zr = min_z(p, [b("RightFoot"), b("RightToeBase")])
            hv = p.head(b("Neck")) - p.head(b("Hips")); lean = math.degrees(math.atan2(-hv.y, hv.z))
            hs = p.head(b("Spine2")) - p.head(b("Spine")); lean2 = math.degrees(math.atan2(-hs.y, hs.z))
            print(f"DRY lean hips->neck {lean:.1f} spine {lean2:.1f}  hipsZ {p.head(b('Hips')).z:.3f}")
            print(f"DRY f{i:02d} reach L{p.reach[0]:.3f} R{p.reach[1]:.3f}  footZ L{zl:.3f} R{zr:.3f} {'FLIGHT' if min(zl, zr) > 0.004 else ''}")
        print(f"DRY speed {VEL:.4f} m/s  cycle {N / 30:.4f} s")
        sys.exit(0)
    ad = arm.animation_data_create()
    for t in list(ad.nla_tracks):
        if t.name == "Run": ad.nla_tracks.remove(t)
    for t in ad.nla_tracks: t.mute = True
    for pb in arm.pose.bones: pb.rotation_mode = "QUATERNION"
    act = bake("Run", frames, fn, cyc)
    tr = ad.nla_tracks.new(); tr.name = "Run"; st_ = tr.strips.new("Run", 1, act); st_.name = "Run"; tr.mute = True
    ad.action = None
    print(f"RUN baked {frames} keys, speed {VEL:.4f} m/s ({DY * 1000:.2f} mm/frame), cycle {N / 30:.4f} s")
    out = sys.argv[sys.argv.index("--") + 1:][0]
    bpy.ops.wm.save_as_mainfile(filepath=out); print("SAVED", out)
