# Clip definitions. Each clip function returns (n_frames, fn(i)->Pose, cyclic).
import math
import numpy as np
from mathutils import Vector as V, Quaternion as Q
from riglib import *

TAU = 2 * math.pi
A0 = HEAD[b("LeftFoot")].copy()          # rest ankle (left)
J0 = HEAD[b("LeftToeBase")].copy()       # rest toe joint
ANKLE_Z = A0.z

FOOTV = np.concatenate([VERTS[b("LeftFoot")], VERTS[b("LeftToeBase")]])
def _pivot(pitch_deg):
    """foot vertex that touches the ground when the (rigid) foot is pitched (rest coords, left foot)."""
    v = FOOTV
    R = np.array(qax(X, pitch_deg).to_matrix())
    w = (v - np.array(A0)) @ R.T
    i = np.argmin(w[:, 2] - 1e-3 * w[:, 1])
    return V(v[i])


def foot_q(yaw, pitch, roll=0):
    return qax(Z, yaw) @ qax(X, pitch) @ qax(Y, roll)

def side_sign(side): return 1 if side == "Left" else -1

def plant(pose, side, x, y, yaw=0, z=0.0, pole_out=0.12):
    """foot flat on the floor, ankle at (x, y); toe-out yaw in degrees (positive = outward)."""
    sg = side_sign(side)
    q = foot_q(sg * yaw, 0)
    pole = qax(Z, sg * yaw) @ V((sg * pole_out, -1, 0))
    return leg_ik(pose, side, V((x, y, ANKLE_Z + z)), pole, q)

def torso(pose, hips_q, spine=(), neck=None, head=None):
    pose.D[b("Hips")] = hips_q
    names = ["Spine", "Spine1", "Spine2"]
    for n, L in zip(names, spine): pose.chain(b(n), L)
    for n in names[len(spine):]: pose.chain(b(n), Q())
    pose.chain(b("Neck"), neck or Q())
    if head is not None: pose.chain(b("Head"), head)
    else: pose.chain(b("Head"), Q())
    pose.chain(b("HeadTop_End"), Q())

def clav(pose, side, raise_deg=0, fwd_deg=0):
    """clavicle (pauldron carrier): raise = lateral end up, fwd = lateral end forward."""
    sg = side_sign(side)
    pose.chain(b(side + "Shoulder"), qax(Z, -sg * fwd_deg) @ qax(Y, -sg * raise_deg))

# =====================================================================================
def Idle():
    """Grok: the coil. Hips dropped and pitched forward, chest over the knees, head held level and jutting,
    knees thrown out, arms hanging forward with half-closed hands. One weight shift, two shallow breaths,
    a slow scan to its right and a quick predator head-tilt."""
    N = 108                                   # 3.6 s loop
    def fn(i):
        t = (i % N) / N
        p = Pose()
        br = 0.5 - 0.5 * math.cos(TAU * 2 * t)
        ws = math.sin(TAU * t)
        ws2 = math.sin(TAU * t - 0.6)
        p.T = V((0.018 * ws, 0.035, -0.078 - 0.005 * br + 0.005 * abs(ws)))
        hips = qax(Z, 2.0 * ws) @ qax(Y, -2.0 * ws) @ qax(X, 10.0)
        look = win(t, 0.30, 0.38, 0.52, 0.60)          # slow scan to its right and back
        tilt = win(t, 0.70, 0.72, 0.80, 0.84)          # sharp head-tilt: listening
        torso(p, hips,
              spine=[qax(Y, 1.4 * ws2) @ qax(X, 5.0),
                     qax(X, 5.0 - 0.8 * br) @ qax(Y, 0.6 * ws2) @ qax(Z, -1.2 * ws - 3 * look),
                     qax(X, 4.0 - 1.2 * br) @ qax(Z, -1.0 * look)],
              neck=qax(Z, -8 * look) @ qax(X, -11 + 1.5 * look),
              head=qax(Z, -16 * look) @ qax(X, -9 - 1.2 * br) @ qax(Y, -3 * look + 14 * tilt))
        clav(p, "Left", 2.0 + 1.6 * br - 0.6 * ws, 6)
        clav(p, "Right", 2.0 + 1.6 * br + 0.6 * ws, 6)
        lag = math.sin(TAU * t - 1.0)
        arm_fk(p, "Left", 19 + 0.8 * br + 0.8 * lag, 14 + 1.2 * lag, 38 + 2 * br, palm_in=62, wrist=10, curl=46)
        arm_fk(p, "Right", 19 + 0.8 * br - 0.8 * lag, 14 - 1.2 * lag, 38 + 2 * br, palm_in=62, wrist=10, curl=46)
        plant(p, "Left", 0.178, -0.07, yaw=12, pole_out=0.3)
        plant(p, "Right", -0.172, 0.0, yaw=15, pole_out=0.3)
        return p
    return N + 1, fn, True

# =====================================================================================
WALK_N = 34                 # frames per cycle (1.13 s)
WALK_DUTY = 0.6
WALK_L = 0.50               # stance length (m): treadmill speed = L / (duty * cycle) = 0.74 m/s
WALK_FX = 0.15             # foot x
WALK_YAW = 4                # toe-out
TH_HEEL, TH_TOE = 14.0, 28.0
H0 = _pivot(-TH_HEEL)        # back-bottom edge of the heel
T0 = _pivot(TH_TOE)          # front-bottom edge of the toe cap (the foot is one rigid block: toe stays aligned)
S_HEEL, S_OFF = 0.13, 0.55  # stance sub-phases: heel rocker ends, heel-off starts

def walk_stance(sg, s):
    """stance foot state at stance progress s (0 = heel strike, 1 = toe-off).
    returns ankle(V), foot pitch, toe world pitch."""
    yaw = sg * WALK_YAW
    g = -0.045 - WALK_L / 2 + WALK_L * s             # ankle y when flat (moves with the treadmill)
    flat = V((sg * WALK_FX, g, ANKLE_Z))
    Qy = qax(Z, yaw)
    if s < S_HEEL:
        u = 1 - s / S_HEEL
        pitch = -TH_HEEL * u * u * (1.6 - 0.6 * u)    # slap down, settling
        piv0 = H0 - A0
        piv = flat + Qy @ piv0
        ank = piv - foot_q(yaw, pitch) @ piv0
        return ank, pitch, pitch
    if s <= S_OFF:
        return flat, 0.0, 0.0
    u = (s - S_OFF) / (1 - S_OFF)
    pitch = TH_TOE * u * u * (1.35 - 0.35 * u)
    piv0 = T0 - A0
    piv = flat + Qy @ piv0
    ank = piv - foot_q(yaw, pitch) @ piv0
    return ank, pitch, pitch

def hermite(p0, m0, p1, m1, u):
    u2, u3 = u * u, u * u * u
    return (2 * u3 - 3 * u2 + 1) * p0 + (u3 - 2 * u2 + u) * m0 + (-2 * u3 + 3 * u2) * p1 + (u3 - u2) * m1

def walk_foot(sg, ph):
    """foot state at cycle phase ph (0 = this foot's heel strike)."""
    ph %= 1.0
    if ph < WALK_DUTY:
        return walk_stance(sg, ph / WALK_DUTY) + (True,)
    u = (ph - WALK_DUTY) / (1 - WALK_DUTY)
    e = 1e-4
    a0, p0, t0 = walk_stance(sg, 1.0); a0b, p0b, _ = walk_stance(sg, 1.0 - e)
    a1, p1, t1 = walk_stance(sg, 0.0); a1b, p1b, _ = walk_stance(sg, e)
    k = (1 - WALK_DUTY) / WALK_DUTY                 # d(stance s)/d(swing u)
    va0 = (a0 - a0b) / e * k; va1 = (a1b - a1) / e * k
    vp0 = (p0 - p0b) / e * k; vp1 = (p1b - p1) / e * k
    ank = V([hermite(a0[j], va0[j], a1[j], va1[j], u) for j in range(3)])
    w = u ** 0.75
    ank.z += 0.105 * 16 * w * w * (1 - w) ** 2       # lift, peak early in swing
    ank.x += sg * 0.012 * 16 * u * u * (1 - u) ** 2  # swing a hair wide around the stance leg
    pitch = hermite(p0, vp0 * 0.15, p1, vp1 * 0.6, u)
    return ank, pitch, pitch, False

def Walk():
    N = WALK_N
    def fn(i):
        ph = (i % N) / N
        p = Pose()
        c1 = math.sin(TAU * (ph - 0.05))                       # + = weight over left
        bob = math.cos(2 * TAU * (ph - 0.30))                  # + = high (mid-stance)
        p.T = V((0.020 * c1, 0.02, -0.075 + 0.014 * bob))
        pel_yaw = -5.0 * math.cos(TAU * ph)                    # left hip forward at left heel strike
        pel_roll = -2.6 * c1
        hips = qax(Z, pel_yaw) @ qax(Y, pel_roll) @ qax(X, 10.0)
        imp = math.exp(-((((2 * ph) % 1.0) - 0.07) / 0.06) ** 2)  # heel-strike impact pulse (both feet)
        chest_yaw = 4.0 * math.cos(TAU * (ph - 0.03))           # shoulders counter-rotate
        torso(p, hips,
              spine=[qax(Y, 1.6 * c1) @ qax(Z, 0.4 * (chest_yaw - pel_yaw)) @ qax(X, 5.0),
                     qax(Y, 0.8 * c1) @ qax(Z, 0.3 * (chest_yaw - pel_yaw)) @ qax(X, 4.5 + 1.2 * imp),
                     qax(Z, 0.3 * (chest_yaw - pel_yaw)) @ qax(X, 4.0 + 0.6 * imp)])
        # head stabilised in world space: small nod on impacts, faces forward
        p.chain(b("Neck"), Q())
        neck_target = qax(Z, 0.4 * chest_yaw) @ qax(X, -22 + 0.8 * imp)
        p.D[b("Neck")] = p.D[b("Spine2")].slerp(neck_target, 0.5)
        p.D[b("Head")] = qax(Z, 0.2 * chest_yaw) @ qax(X, -1.0 + 1.5 * imp) @ qax(Y, 0.6 * c1)
        p.chain(b("HeadTop_End"), Q())
        sw = math.cos(TAU * (ph - 0.06))                       # + = right arm forward
        clav(p, "Left", 0.5 + 0.8 * imp, -2.5 * sw)
        clav(p, "Right", 0.5 + 0.8 * imp, 2.5 * sw)
        AS = 17.0
        swL = -AS * sw if sw < 0 else -0.65 * AS * sw          # backswing smaller (chest/hip clearance)
        swR = AS * sw if sw > 0 else 0.65 * AS * sw
        arm_fk(p, "Left", 18, 10 + swL, 34 + 12 * max(0, -sw) + 3 * imp, palm_in=65, wrist=8, curl=44)
        arm_fk(p, "Right", 18, 10 + swR, 34 + 12 * max(0, sw) + 3 * imp, palm_in=65, wrist=8, curl=44)
        for side, off in (("Left", 0.0), ("Right", 0.5)):
            sg = side_sign(side)
            ank, pitch, toe_pitch, st = walk_foot(sg, ph - off)
            yaw = sg * WALK_YAW
            pole = qax(Z, yaw) @ V((sg * 0.10, -1, 0))
            r = leg_ik(p, side, ank, pole, foot_q(yaw, pitch), foot_q(yaw, toe_pitch))
            mz = min_z(p, [b(side + "Foot"), b(side + "ToeBase")])
            if mz < 0:            # contact solve: never let the sole go through the floor
                ank = ank + V((0, 0, -mz))
                r = leg_ik(p, side, ank, pole, foot_q(yaw, pitch), foot_q(yaw, toe_pitch))
            p.reach = getattr(p, "reach", []) + [r]
        return p
    return N + 1, fn, True

def pulse(i, c, rise, fall):
    """0..1..0 bump peaking at frame c."""
    if i <= c - rise or i >= c + fall: return 0.0
    if i < c: return smooth((i - (c - rise)) / rise)
    return 1 - smooth((i - c) / fall)

UPPER = [b(n) for n in ("Hips", "Spine", "Spine1", "Spine2", "Neck", "Head", "LeftShoulder", "RightShoulder")]
ARMS = [b(s + n) for s in ("Left", "Right") for n in ("Arm", "ForeArm", "Hand", "HandMiddle1")]
LEGS_UP = [b(s + "UpLeg") for s in ("Left", "Right")]

import os as _os
DEATH_NECK, DEATH_HEAD = map(float, _os.environ.get("DEATH_HEADDROP", "20,24").split(","))   # v1: 20,24

def Death():
    N = 100
    IK_, II = 44, 70            # knees hit the ground / chest hits the ground
    YAWF, TH_K = 6, 76.0
    TK = _pivot(TH_K)           # toe-tip contact used while the heels come up

    def feet(p, pitch, down=0.0):
        for side in ("Left", "Right"):
            sg = side_sign(side); yaw = sg * YAWF
            flat = V((sg * 0.14, -0.06, ANKLE_Z)); piv0 = TK - A0
            ank = flat + qax(Z, yaw) @ piv0 - foot_q(yaw, pitch) @ piv0
            pole = qax(Z, yaw) @ V((sg * 0.12 * (1 - down), -1 + 0.4 * down, -1.6 * down))
            leg_ik(p, side, ank, pole, foot_q(yaw, pitch))

    def upper(p, i, hips_pitch, slump, P_extra=0.0, fall_u=0.0):
        J = pulse(i, 6, 3, 5); J2 = pulse(i, 13, 2, 4)
        F = smooth((i - 10) / 16) ** 1.5                    # power failing: head & arms go limp
        hips = qax(X, hips_pitch - 3 * J) @ qax(Z, 2 * J2)
        sp = [qax(X, slump * 0.30 - 2 * J), qax(X, slump * 0.35 - 3 * J) @ qax(Z, -3 * J2),
              qax(X, slump * 0.35 - 5 * J) @ qax(Y, 2 * J2)]
        head_turn = 48 * smoother((i - (II - 12)) / 14)      # head rolls to its side as it falls
        torso(p, hips, spine=sp,
              neck=qax(X, -6 * J + DEATH_NECK * F * (1 - 0.7 * fall_u)) @ qax(Z, 4 * J2),
              head=qax(Z, 9 * J2 + 0.6 * head_turn) @ qax(X, -10 * J + DEATH_HEAD * F * (1 - 0.8 * fall_u)) @ qax(Y, -4 * J2 - 0.25 * head_turn))
        clav(p, "Left", 6 * J - 5 * F, 2 * J)
        clav(p, "Right", 6 * J - 5 * F + 3 * J2, 2 * J)
        return J, J2, F

    def arms(p, J, J2, F, rel_swing, ab_extra=0.0, el=None):
        rel = p.D[b("Spine2")]
        for side, tw in (("Left", 0.0), ("Right", J2)):
            ab = 15 + 14 * J + 6 * tw - 2 * F + ab_extra
            elbow = (22 - 14 * J) * (1 - F) + 7 * F if el is None else el
            arm_fk(p, side, ab, rel_swing + 6 * (1 - F), elbow, palm_in=72 + 10 * F, wrist=6 * (1 - F) - 4 * J,
                   curl=22 * (1 - F) + 8 * F - 15 * J, rel=rel)

    # ---- phase A: stand -> knees buckle -> kneel (toes tucked) ----
    T_stand = V((0, 0, -0.022))
    def phaseA(i, T_kneel):
        Bk = max(0.0, (i - 24) / (IK_ - 24)) ** 2 if i < IK_ else 1.0
        p = Pose()
        p.T = T_stand.lerp(T_kneel, Bk) + V((0, 0, 0.010 * pulse(i, 6, 3, 5)))
        hp = 2 + 13 * Bk + 3 * smooth((i - 12) / 14)
        slump = 4 + 10 * smooth((i - 10) / 20) + 6 * Bk
        J, J2, F = upper(p, i, hp, slump)
        Ptot = hp + slump
        arms(p, J, J2, F, 0.85 * Ptot)
        feet(p, TH_K * Bk ** 1.4, down=Bk)
        return p

    # solve the kneel analytically: knees on the floor in front of the tucked feet, thighs ~vertical
    def kneel_T(kz, lean=4.0):
        p0 = phaseA(IK_, V((0, 0, 0)))                     # only for the ankle & hips rotation at the kneel
        Hs = []
        for side in ("Left", "Right"):
            A = p0.head(b(side + "Foot"))
            sg = side_sign(side)
            dz = A.z - kz; kx = sg * 0.135; dxs = kx - A.x
            K = V((kx, A.y - math.sqrt(max(1e-6, L_SHIN ** 2 - dz * dz - dxs * dxs)), kz))
            dxt = sg * 0.12 - kx; l1 = math.sqrt(L_THIGH ** 2 - dxt * dxt)
            Hs.append(K + V((dxt, -l1 * math.sin(rad(lean)), l1 * math.cos(rad(lean)))))
        off = ((HEAD[b("LeftUpLeg")] + HEAD[b("RightUpLeg")]) / 2) - HEAD[b("Hips")]
        return (Hs[0] + Hs[1]) / 2 - p0.D[b("Hips")] @ off - HEAD[b("Hips")]
    lo, hi = 0.0, 0.3
    for _ in range(30):
        kz = (lo + hi) / 2; T_k = kneel_T(kz)
        if min_z(phaseA(IK_, T_k), [b("LeftLeg"), b("RightLeg")]) > 0: hi = kz
        else: lo = kz
    T_k = kneel_T(hi)
    PK = phaseA(IK_, T_k)
    K_L, K_R = PK.head(b("LeftLeg")), PK.head(b("RightLeg"))
    TH_L = PK.head(b("LeftUpLeg")) - K_L; TH_R = PK.head(b("RightUpLeg")) - K_R
    HIPS_K = PK.D[b("Hips")]; HP_K = 2 + 13 + 3

    # ---- phase B: topple forward about the knees ----
    def phaseB(i, a, arm_land=0.0, extra_settle=0.0):
        u = min(1.0, max(0.0, (i - IK_) / (II - IK_)))
        p = Pose()
        R = qax(X, a)
        hp = HP_K - 8 * u + a
        slump = 20 * (1 - 0.75 * u) + 3 * pulse(i, IK_ + 2, 2, 6)
        J, J2, F = upper(p, i, hp, slump, fall_u=u)
        # place hips so both thigh heads sit on their rotated thigh vectors (knees stay planted)
        tl, tr = K_L + R @ TH_L, K_R + R @ TH_R
        off = ((HEAD[b("LeftUpLeg")] + HEAD[b("RightUpLeg")]) / 2) - HEAD[b("Hips")]
        p.T = (tl + tr) / 2 - p.D[b("Hips")] @ off - HEAD[b("Hips")]
        for side, (Ks, th) in (("Left", (K_L, TH_L)), ("Right", (K_R, TH_R))):
            for n in ("UpLeg",): p.D[b(side + n)] = R @ PK.D[b(side + n)]
            for n in ("Leg", "Foot", "ToeBase", "Toe_End"): p.D[b(side + n)] = PK.D[b(side + n)]
        Ptot = hp + slump
        hang = 0.85 * Ptot                                   # limp arms keep hanging in world space...
        lie = ARM_LIE                                        # ...until they land along the body
        def put(w):
            arms(p, J, J2, F, hang * (1 - w) + lie * w, ab_extra=ARM_AB * w, el=7 + 8 * w)
            return min_z(p, ARMS)
        w = smoother(arm_land)
        if put(w) < 0.0:          # the arms hit the floor first and get pushed back along the body
            lo, hi = w, 1.0
            for _ in range(20):
                m = (lo + hi) / 2
                if put(m) < 0.0: lo = m
                else: hi = m
            put(hi)
        return p

    def body_min(p): return min_z(p, UPPER + LEGS_UP)
    global ARM_LIE, ARM_AB
    ARM_LIE, ARM_AB = 0.0, 8.0
    lo, hi = 20.0, 120.0
    for _ in range(30):
        a = (lo + hi) / 2
        if body_min(phaseB(II, a)) > 0: lo = a
        else: hi = a
    A_END = lo
    # arms: rotate (in the torso frame) until they rest on the floor
    lo, hi = -40.0, 60.0
    for _ in range(30):
        ARM_LIE = (lo + hi) / 2
        if min_z(phaseB(II, A_END, 1.0), ARMS) > 0: lo = ARM_LIE
        else: hi = ARM_LIE
    ARM_LIE = lo
    print(f"DEATH kneel T={tuple(round(v,3) for v in T_k)} A_END={A_END:.1f} ARM_LIE={ARM_LIE:.1f}")

    def fn(i):
        if i <= IK_: return phaseA(i, T_k)
        if i <= II:
            u = (i - IK_) / (II - IK_)
            return phaseB(i, A_END * u ** 2.2, arm_land=0.85 * smooth((u - 0.3) / 0.7))
        k = i - II
        a = A_END - 2.4 * pulse(k, 3, 3, 4) - 0.6 * pulse(k, 9, 2, 3)       # chest bounce
        land = 0.85 + 0.15 * smooth(k / 5)                                  # arms settle just after
        return phaseB(i, a, arm_land=land)
    return N, fn, False

BENCH1_Z, BENCH1_Y = 0.95, -0.36        # v1 bench (kept for reference; anim4_library.blend v1)

def Working_v1():
    N = 108                                   # 3.6 s loop: 4 strokes, pause & lean in to inspect, resume
    ST = 13                                   # frames per stroke
    def stroke(f):
        """right-hand stroke position 0 (back) .. 1 (forward)."""
        if f >= 4 * ST: return 0.0
        k = f % ST
        if k < 5: return smoother(k / 5)
        return 1 - smooth((k - 5) / (ST - 5))
    def fn(i):
        f = i % N; t = f / N
        p = Pose()
        s = stroke(f)
        push = s if f < 4 * ST else 0.0
        # inspect: lean in & look closer between frames ~56..92
        insp = win(f, 54, 66, 80, 94)
        br = 0.5 - 0.5 * math.cos(TAU * 2 * t)
        p.T = V((0.004 * math.sin(TAU * t), 0.035 - 0.006 * push - 0.010 * insp, -0.070 - 0.004 * br - 0.010 * insp))
        hips = qax(Z, -3 - 0.8 * push) @ qax(X, 6 + 1.0 * insp)
        torso(p, hips,
              spine=[qax(X, 4 + 1.5 * insp) @ qax(Z, -1 + 0.6 * push),
                     qax(X, 4 - 0.6 * br + 2 * insp) @ qax(Z, 0.8 * push) @ qax(Y, -1.5 * insp),
                     qax(X, 3 - 0.8 * br + 1.5 * insp) @ qax(Z, 1.2 * push) @ qax(Y, -1.0 * insp)],
              neck=qax(X, 10 + 4 * insp) @ qax(Z, 4 * insp),
              head=qax(X, 16 + 5 * insp + 1.5 * push) @ qax(Z, 8 + 6 * insp) @ qax(Y, 8 * insp))
        clav(p, "Left", 1.0 * br, 12)
        clav(p, "Right", 1.0 * br + 1.5 * push, 14 + 6 * push)
        # left hand steadies the work piece, palm down, fingers forward/in
        lw = V((0.19, -0.52 - 0.005 * push, BENCH1_Z + 0.145 - 0.004 * push + 0.022 * insp))
        arm_ik(p, "Left", lw, V((0.85, 0.3, -0.75)))
        hand_world(p, "Left", V((-0.3, -0.95, -0.42)), V((0.05, -0.4, -1)), 42)
        share_twist(p, "Left", 0.55)
        # right hand: tool grip, short forward strokes along the seam; during the pause it lifts a little and tilts the tool
        d = V((0.35, -0.9, -0.2)).normalized()
        rw = V((-0.165, -0.47, BENCH1_Z + 0.215)) + d * (0.09 * s) + V((0, 0, -0.010 * math.sin(math.pi * s)))
        rw += V((-0.01, 0.03, 0.035)) * insp
        arm_ik(p, "Right", rw, V((-1.0, 0.25, -0.6)))
        hand_world(p, "Right", V((0.4, -0.85, -0.38)) + V((0, 0.1, 0.25)) * insp, V((0.75, 0.0, -0.6)), 75)
        share_twist(p, "Right", 0.55)
        plant(p, "Left", 0.175, -0.10, yaw=9, pole_out=0.2)
        plant(p, "Right", -0.175, 0.01, yaw=12, pole_out=0.2)
        return p
    return N + 1, fn, True


# ===================== Working v2: waist-height bench, hinge lean, hammer/press strokes =====================
BENCH_Z, BENCH_Y = 0.90, -0.37          # bench top height, front edge (reference only, not in the rig)
HAND_L = [b("LeftHand"), b("LeftHandMiddle1")]; HAND_R = [b("RightHand"), b("RightHandMiddle1")]

def _hand_bottom_solve(p, side, wrist_xy, fwd, palm, curl, target_z, pole):
    """put the wrist at (x, y, z) with z chosen so the hand's lowest point sits at target_z."""
    lo, hi = target_z - 0.1, target_z + 0.35
    for _ in range(22):
        z = (lo + hi) / 2
        arm_ik(p, side, V((wrist_xy[0], wrist_xy[1], z)), pole)
        hand_world(p, side, fwd, palm, curl)
        if min_z(p, HAND_L if side == "Left" else HAND_R) > target_z: hi = z
        else: lo = z
    return hi

def Working():
    N = 120                                    # 4.0 s loop: 4 hammer/press strokes, pause & look closer, reset
    SL = 18                                    # frames per stroke
    NS = 4
    LIFT = 0.15
    def stroke(f):
        """returns lift 0..~1.05, wrist cock (-0.3..1), impact pulse (0..1) for the hammer hand."""
        if f >= NS * SL: return 0.0, 0.0, 0.0
        k = f % SL
        if k < 7:   # wind-up / anticipation
            u = smoother(k / 7); return u, u, 0.0
        if k < 10:  # hang at the top, slow-in
            u = (k - 7) / 3; return 1 + 0.06 * smooth(u), 1 + 0.1 * smooth(u), 0.0
        if k < 13:  # strike: accelerating down
            u = (k - 10) / 3; return 1.06 * (1 - u ** 2.5), 1.1 - 1.4 * u ** 2, 0.0
        # impact at k=13, small rebound and settle
        u = (k - 13) / (SL - 13)
        reb = 0.07 * math.sin(math.pi * min(1.0, u * 1.6)) * (1 - u)
        return reb, -0.3 * (1 - smoother(u)), math.exp(-4.0 * u) * (1 - smooth(u))
    up = V((0, 0, 1))
    def fn(i):
        f = i % N; t = f / N
        p = Pose()
        lift, cock, imp = stroke(f)
        lf = lift if f < NS * SL else 0.0
        insp = win(f, 73, 84, 98, 110)          # pause: lean in & look closer, then settle back
        br = 0.5 - 0.5 * math.cos(TAU * 2 * t)
        p.T = V((0.004 * math.sin(TAU * t) - 0.006 * lf, 0.075 - 0.012 * insp, -0.085 - 0.004 * br - 0.012 * imp - 0.012 * insp + 0.006 * lf))
        hips = qax(Z, -4 - 2.0 * lf) @ qax(X, 15 + 2 * insp + 1.5 * imp - 1.0 * lf)
        torso(p, hips,
              spine=[qax(X, 6 + 2 * insp + 0.8 * imp) @ qax(Z, 1.0 * lf),
                     qax(X, 6 - 0.6 * br + 2 * insp + 1.2 * imp - 1.5 * lf) @ qax(Z, 1.5 * lf) @ qax(Y, -1.5 * insp + 1.0 * lf),
                     qax(X, 4 - 0.8 * br + 2 * insp + 1.0 * imp - 1.5 * lf) @ qax(Z, 2.0 * lf) @ qax(Y, -1.5 * insp)],
              neck=qax(X, 6 + 1 * insp - 2 * imp) @ qax(Z, 5 * insp),
              head=qax(X, 12 + 2 * insp + 3 * imp) @ qax(Z, 6 + 10 * insp) @ qax(Y, 12 * insp))
        clav(p, "Left", 1.0 * br - 1.5 * imp, 8)
        clav(p, "Right", 1.0 * br + 7 * lf - 2 * imp, 8 - 3 * lf)
        # left hand braces the work: palm flat, fingers spread over it (piece 2.5 cm thick)
        lfwd, lpalm, lpole = V((-0.25, -0.9, -0.3)), V((0.05, -0.3, -1)), V((0.75, 0.45, -0.5))
        lz = _hand_bottom_solve(p, "Left", (0.175 + 0.004 * imp, -0.50), lfwd, lpalm, 30, BENCH_Z + 0.025 - 0.004 * imp, lpole)
        share_twist(p, "Left", 0.55)
        # right hand: fist on a short hammer / press handle, rhythm up - hang - strike - settle
        rfwd0, rpalm0 = V((0.3, -0.75, -0.6)).normalized(), V((0.85, 0.1, -0.35))
        ax = rfwd0.cross(up).normalized()
        Rc = Q(ax, rad(38 * cock))               # cock the wrist back as it rises, snap through on the strike
        rfwd, rpalm = Rc @ rfwd0, Rc @ rpalm0
        if not hasattr(Working, "_rz"):           # wrist height at impact: fist bottom 7 cm above the work (tool head below)
            q = p.copy()
            Working._rz = _hand_bottom_solve(q, "Right", (-0.15, -0.47), rfwd0, rpalm0, 80, BENCH_Z + 0.07, V((-0.7, 0.7, -0.4)))
        rw = V((-0.15, -0.47, Working._rz)) + V((-0.01, 0.045, 1.0)) * (LIFT * lf) + V((-0.02, 0.03, 0.05)) * insp
        rpole = V((-0.7, 0.7, -0.4)).lerp(V((-0.9, 0.35, -0.5)), min(1.0, lf))
        arm_ik(p, "Right", rw, rpole)
        hand_world(p, "Right", rfwd, rpalm, 80)
        share_twist(p, "Right", 0.55)
        plant(p, "Left", 0.19, -0.07, yaw=10, pole_out=0.25)
        plant(p, "Right", -0.185, 0.07, yaw=14, pole_out=0.25)
        return p
    return N + 1, fn, True
