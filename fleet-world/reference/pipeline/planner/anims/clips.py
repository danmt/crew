# LEADER (ex-ADMIRAL) clips. Each clip function returns (n_frames, fn(i)->Pose, cyclic).
# Hand-keyed procedurally on the mixamorig skeleton (riglib.py, copied from the Grok/anims4 pipeline), analytic IK,
# contact solved against the real (rigidly skinned) mesh. 30 fps.
import math, os
import numpy as np
from mathutils import Vector as V, Quaternion as Q
from riglib import *

TAU = 2 * math.pi
A0 = HEAD[b("LeftFoot")].copy()
ANKLE_Z = A0.z
FOOTV = np.concatenate([VERTS[b("LeftFoot")], VERTS[b("LeftToeBase")]])

def _pivot(pitch_deg):
    """foot vertex that touches the ground when the rigid foot is pitched (rest coords, left foot)."""
    R = np.array(qax(X, pitch_deg).to_matrix())
    w = (FOOTV - np.array(A0)) @ R.T
    i = np.argmin(w[:, 2] - 1e-3 * w[:, 1])
    return V(FOOTV[i])

def foot_q(yaw, pitch, roll=0):
    return qax(Z, yaw) @ qax(X, pitch) @ qax(Y, roll)
def side_sign(side): return 1 if side == "Left" else -1

def plant(pose, side, x, y, yaw=0, z=0.0, pole_out=0.12):
    sg = side_sign(side)
    global MAXR; 
    q = foot_q(sg * yaw, 0)
    pole = qax(Z, sg * yaw) @ V((sg * pole_out, -1, 0))
    r = leg_ik(pose, side, V((x, y, ANKLE_Z + z)), pole, q); MAXR = max(MAXR, r); return r
MAXR = 0.0

def torso(pose, hips_q, spine=(), neck=None, head=None):
    pose.D[b("Hips")] = hips_q
    names = ["Spine", "Spine1", "Spine2"]
    for n, L in zip(names, spine): pose.chain(b(n), L)
    for n in names[len(spine):]: pose.chain(b(n), Q())
    pose.chain(b("Neck"), neck or Q())
    pose.chain(b("Head"), head if head is not None else Q())
    pose.chain(b("HeadTop_End"), Q())

def clav(pose, side, raise_deg=0, fwd_deg=0):
    sg = side_sign(side)
    pose.chain(b(side + "Shoulder"), qax(Z, -sg * fwd_deg) @ qax(Y, -sg * raise_deg))

HAND_L = [b("LeftHand"), b("LeftHandMiddle1")]; HAND_R = [b("RightHand"), b("RightHandMiddle1")]

# ------------------------------------------------------------------ parade rest: hands clasped behind the back
# wrist targets in REST coords of the Spine bone (they ride with the lower back). The right hand sits against the
# back palm-in, the left hand behind it, its fingers wrapped over the right wrist.
CP = dict(rx=-0.0592, ry=0.2538, rz=1.0104, lx=0.0702, ly=0.3176, lz=1.0241, rpx=-1.2209, rpy=1.8846, rpz=1.1203, lpx=0.6013, lpy=0.7511, lpz=-0.4686, rfz=-0.3024, rcurl=10.4246, lfz=-0.35, lcurl=41.0853, rpalm=-0.1213, lpalm=0.0477, ps=1.0)
def clasp(p, breath=0.0, carry="Spine"):
    c = CP; sp = p.D[b(carry)]
    rw = p.point(b(carry), V((c["rx"], c["ry"], c["rz"]))); lw = p.point(b(carry), V((c["lx"], c["ly"], c["lz"])))
    arm_ik(p, "Right", rw, sp @ V((c["rpx"], c["rpy"], c["rpz"])))
    hand_world(p, "Right", sp @ V((1.0, 0.0, c["rfz"])).normalized(), sp @ V((0, c.get("ps", -1), c["rpalm"])).normalized(), c["rcurl"])
    share_twist(p, "Right", 0.5)
    arm_ik(p, "Left", lw, sp @ V((c["lpx"], c["lpy"], c["lpz"])))
    hand_world(p, "Left", sp @ V((-1.0, 0.0, c["lfz"])).normalized(), sp @ V((0, c.get("ps", -1), c["lpalm"])).normalized(), c["lcurl"])
    share_twist(p, "Left", 0.5)

# =====================================================================================
def Idle():
    """Parade rest: feet shoulder width and planted, knees just soft, chest up, chin up, hands clasped behind the back.
    One slow weight shift, two breaths, a slow survey of the room to its left and back."""
    N = 120                                    # 4.0 s loop
    def fn(i):
        t = (i % N) / N
        p = Pose()
        br = 0.5 - 0.5 * math.cos(TAU * 2 * t)          # two breaths
        ws = math.sin(TAU * t); ws2 = math.sin(TAU * t - 0.7)
        p.T = V((0.012 * ws, 0.0, -0.009 - 0.002 * br + 0.002 * abs(ws)))
        hips = qax(Z, 1.0 * ws) @ qax(Y, -1.4 * ws) @ qax(X, -1.0)
        look = win(t, 0.22, 0.36, 0.52, 0.68)            # slow survey to its left and back
        torso(p, hips,
              spine=[qax(Y, 1.0 * ws2) @ qax(X, -1.0),
                     qax(X, -1.5 - 0.6 * br) @ qax(Y, 0.5 * ws2) @ qax(Z, -0.8 * ws + 2 * look),
                     qax(X, -2.0 - 1.0 * br) @ qax(Z, 1.5 * look)],
              neck=qax(Z, 6 * look) @ qax(X, -2.0),
              head=qax(Z, 14 * look) @ qax(X, -5.0 + 0.8 * br) @ qax(Y, -1.5 * look))
        clav(p, "Left", -1.0 + 1.2 * br, -4)            # shoulders squared back
        clav(p, "Right", -1.0 + 1.2 * br, -4)
        clasp(p)
        plant(p, "Left", 0.17, -0.055, yaw=8, pole_out=0.15)
        plant(p, "Right", -0.17, -0.055, yaw=8, pole_out=0.15)
        return p
    return N + 1, fn, True

# =====================================================================================
WALK_N = 34                 # 1.13 s cycle: same treadmill speed as the other crew (0.735 m/s)
WALK_DUTY = 0.6
WALK_L = 0.50
WALK_FX = 0.145
WALK_YAW = 5
TH_HEEL, TH_TOE = 12.0, 24.0
H0 = _pivot(-TH_HEEL)
T0 = _pivot(TH_TOE)
S_HEEL, S_OFF = 0.13, 0.55

def walk_stance(sg, s):
    yaw = sg * WALK_YAW
    g = -0.045 - WALK_L / 2 + WALK_L * s
    flat = V((sg * WALK_FX, g, ANKLE_Z))
    Qy = qax(Z, yaw)
    if s < S_HEEL:
        u = 1 - s / S_HEEL
        pitch = -TH_HEEL * u * u * (1.6 - 0.6 * u)
        piv0 = H0 - A0; piv = flat + Qy @ piv0
        return piv - foot_q(yaw, pitch) @ piv0, pitch, pitch
    if s <= S_OFF:
        return flat, 0.0, 0.0
    u = (s - S_OFF) / (1 - S_OFF)
    pitch = TH_TOE * u * u * (1.35 - 0.35 * u)
    piv0 = T0 - A0; piv = flat + Qy @ piv0
    return piv - foot_q(yaw, pitch) @ piv0, pitch, pitch

def hermite(p0, m0, p1, m1, u):
    u2, u3 = u * u, u * u * u
    return (2 * u3 - 3 * u2 + 1) * p0 + (u3 - 2 * u2 + u) * m0 + (-2 * u3 + 3 * u2) * p1 + (u3 - u2) * m1

def walk_foot(sg, ph):
    ph %= 1.0
    if ph < WALK_DUTY:
        return walk_stance(sg, ph / WALK_DUTY) + (True,)
    u = (ph - WALK_DUTY) / (1 - WALK_DUTY); e = 1e-4
    a0, p0, _ = walk_stance(sg, 1.0); a0b, p0b, _ = walk_stance(sg, 1.0 - e)
    a1, p1, _ = walk_stance(sg, 0.0); a1b, p1b, _ = walk_stance(sg, e)
    k = (1 - WALK_DUTY) / WALK_DUTY
    va0 = (a0 - a0b) / e * k; va1 = (a1b - a1) / e * k
    vp0 = (p0 - p0b) / e * k; vp1 = (p1b - p1) / e * k
    ank = V([hermite(a0[j], va0[j], a1[j], va1[j], u) for j in range(3)])
    w = u ** 0.75
    ank.z += 0.085 * 16 * w * w * (1 - w) ** 2      # a measured, low lift
    ank.x += sg * 0.012 * 16 * u * u * (1 - u) ** 2
    pitch = hermite(p0, vp0 * 0.15, p1, vp1 * 0.6, u)
    return ank, pitch, pitch, False

def Walk():
    """Measured and upright: hands stay clasped behind the back, chest up, the head held level and steady.
    Small hip bob and sway, restrained shoulder counter-rotation."""
    N = WALK_N
    def fn(i):
        ph = (i % N) / N
        p = Pose()
        c1 = math.sin(TAU * (ph - 0.05))
        bob = math.cos(2 * TAU * (ph - 0.30))
        p.T = V((0.014 * c1, 0.0, -0.038 + 0.011 * bob))
        pel_yaw = -4.0 * math.cos(TAU * ph)
        pel_roll = -2.0 * c1
        hips = qax(Z, pel_yaw) @ qax(Y, pel_roll) @ qax(X, 1.5)
        imp = math.exp(-((((2 * ph) % 1.0) - 0.07) / 0.06) ** 2)
        chest_yaw = 2.5 * math.cos(TAU * (ph - 0.03))
        torso(p, hips,
              spine=[qax(Y, 1.2 * c1) @ qax(Z, 0.4 * (chest_yaw - pel_yaw)) @ qax(X, -0.5),
                     qax(Y, 0.6 * c1) @ qax(Z, 0.3 * (chest_yaw - pel_yaw)) @ qax(X, -1.0 + 0.8 * imp),
                     qax(Z, 0.3 * (chest_yaw - pel_yaw)) @ qax(X, -1.5 + 0.4 * imp)])
        # head stabilised in world space, chin up, a small nod on each heel strike
        p.chain(b("Neck"), Q())
        p.D[b("Neck")] = p.D[b("Spine2")].slerp(qax(Z, 0.3 * chest_yaw) @ qax(X, -2.0), 0.5)
        p.D[b("Head")] = qax(Z, 0.2 * chest_yaw) @ qax(X, -4.0 + 1.0 * imp) @ qax(Y, 0.4 * c1)
        p.chain(b("HeadTop_End"), Q())
        clav(p, "Left", -0.5 + 0.5 * imp, -4)
        clav(p, "Right", -0.5 + 0.5 * imp, -4)
        clasp(p, carry="Spine1")
        for side, off in (("Left", 0.0), ("Right", 0.5)):
            sg = side_sign(side)
            ank, pitch, toe_pitch, st = walk_foot(sg, ph - off)
            yaw = sg * WALK_YAW
            pole = qax(Z, yaw) @ V((sg * 0.10, -1, 0))
            r = leg_ik(p, side, ank, pole, foot_q(yaw, pitch), foot_q(yaw, toe_pitch))
            mz = min_z(p, [b(side + "Foot"), b(side + "ToeBase")])
            if mz < 0:
                ank = ank + V((0, 0, -mz))
                r = leg_ik(p, side, ank, pole, foot_q(yaw, pitch), foot_q(yaw, toe_pitch))
            p.reach = getattr(p, "reach", []) + [r]
        return p
    return N + 1, fn, True

# =====================================================================================
# RUN: an officer's purposeful jog to the duty station. In place (treadmill) like Walk, 2.8 m/s.
RUN_N = 22                  # 0.733 s stride (two steps): cadence 164 steps/min
RUN_V = 2.8                 # m/s; the planted foot slides back at RUN_V / 30 m per frame
RUN_DUTY = 0.34             # each foot on the ground 34% of the stride: two short flight phases (16% each)
RUN_L = RUN_V * RUN_DUTY * RUN_N / 30.0      # ground travelled during one stance (0.698 m)
RUN_Y0 = -0.29              # landing point, ahead of the hips
RUN_FX = 0.115
RUN_YAW = 3
R_HEEL, R_TOE = 6.0, 34.0
RH0 = _pivot(-R_HEEL)
RT0 = _pivot(R_TOE)
RS_HEEL, RS_OFF = 0.10, 0.50

def run_stance(sg, s):
    """ankle + pitch while the foot is on the ground: the contact point moves back at exactly RUN_V."""
    yaw = sg * RUN_YAW
    g = RUN_Y0 + RUN_L * s
    flat = V((sg * RUN_FX, g, ANKLE_Z))
    Qy = qax(Z, yaw)
    if s < RS_HEEL:                                    # brief heel-to-flat (midfoot) strike
        u = 1 - s / RS_HEEL
        pitch = -R_HEEL * u * u
        piv0 = RH0 - A0; piv = flat + Qy @ piv0
        return piv - foot_q(yaw, pitch) @ piv0, pitch, pitch
    if s <= RS_OFF:
        return flat, 0.0, 0.0
    u = (s - RS_OFF) / (1 - RS_OFF)                    # roll over the toe and push off
    pitch = R_TOE * u * u * (1.3 - 0.3 * u)
    piv0 = RT0 - A0; piv = flat + Qy @ piv0
    return piv - foot_q(yaw, pitch) @ piv0, pitch, pitch * 0.55

def run_foot(sg, ph):
    ph %= 1.0
    if ph < RUN_DUTY:
        return run_stance(sg, ph / RUN_DUTY) + (True,)
    u = (ph - RUN_DUTY) / (1 - RUN_DUTY); e = 1e-4
    a0, p0, t0 = run_stance(sg, 1.0); a0b, p0b, _ = run_stance(sg, 1.0 - e)
    a1, p1, t1 = run_stance(sg, 0.0); a1b, p1b, _ = run_stance(sg, e)
    k = (1 - RUN_DUTY) / RUN_DUTY
    va0 = (a0 - a0b) / e * k; va1 = (a1b - a1) / e * k
    ank = V([hermite(a0[j], va0[j] * 0.5, a1[j], va1[j] * 0.3, u) for j in range(3)])
    w = u ** 0.8
    ank.z += RP["lift"] * 16 * w * w * (1 - w) ** 2              # heel kicks up behind, then the knee drives through
    ank.y += RP["kick"] * math.sin(math.pi * min(1.0, u / 0.55)) * (1 - u)   # heel recovers up and back
    ank.x += sg * 0.01 * 16 * u * u * (1 - u) ** 2
    pitch = hermite(p0, 0.0, p1 - 4.0, 0.0, u) if u < 0.9 else lerp(p1 - 4.0, p1, (u - 0.9) / 0.1)
    toe = hermite(t0, 0.0, p1 - 4.0, 0.0, u) if u < 0.9 else lerp(p1 - 4.0, p1, (u - 0.9) / 0.1)
    fold = RP["fold"] * math.sin(math.pi * min(1.0, u / 0.75)) ** 1.5   # foot follows the folded shin (toes down)
    return ank, pitch + fold, toe + fold * 0.8, False

RP = dict(fold=38, lift=0.24, kick=0.10, tz=-0.088, bob=0.034, lean=9.0, arm_fwd=46, arm_back=32, elbow=88, abd=16)

def Run():
    """Purposeful officer's jog: torso leaning ~9 deg into the run, head level and eyes front (cap and cigar steady),
    elbows bent ~90 deg pumping fore and aft against the legs, fists loosely closed. Short flight phase each step."""
    N = RUN_N
    def fn(i):
        ph = (i % N) / N
        p = Pose()
        mid = 0.5 * RUN_DUTY
        bob = math.cos(2 * TAU * (ph - mid))                 # +1 at each mid-stance (lowest), -1 mid-flight
        c1 = math.sin(TAU * (ph - 0.05))
        p.T = V((0.008 * c1, 0.0, RP["tz"] - RP["bob"] * bob))
        pel_yaw = -6.0 * math.cos(TAU * ph)                  # pelvis turns with the swinging leg
        chest_yaw = 5.0 * math.cos(TAU * ph)                 # shoulders counter-rotate (arms)
        L = RP["lean"]
        land = math.exp(-((((2 * ph) % 1.0) - 0.06) / 0.07) ** 2)   # small impact at each landing
        hips = qax(Z, pel_yaw) @ qax(Y, -2.0 * c1) @ qax(X, 0.45 * L)
        torso(p, hips,
              spine=[qax(Z, 0.35 * (chest_yaw - pel_yaw)) @ qax(X, 0.2 * L),
                     qax(Z, 0.35 * (chest_yaw - pel_yaw)) @ qax(X, 0.2 * L + 1.0 * land),
                     qax(Z, 0.3 * (chest_yaw - pel_yaw)) @ qax(X, 0.15 * L + 0.5 * land)])
        # head held level in world: eyes front, cap and cigar steady; a slight nod on landings
        p.D[b("Neck")] = p.D[b("Spine2")].slerp(qax(X, 2.0), 0.6)
        p.D[b("Head")] = qax(Z, 0.15 * chest_yaw) @ qax(X, 2.0 + 1.2 * land)
        p.chain(b("HeadTop_End"), Q())
        clav(p, "Left", 1.0, 2); clav(p, "Right", 1.0, 2)
        # arms: elbows ~90, pumping opposite to the legs (right arm forward as the left foot lands)
        for side in ("Left", "Right"):
            sg = side_sign(side)
            sw = -sg * math.cos(TAU * (ph - 0.02))           # +1 forward
            swing = RP["arm_fwd"] * max(sw, 0) - RP["arm_back"] * max(-sw, 0)
            elbow = RP["elbow"] + 14 * max(sw, 0)            # hand comes up a little on the forward pump
            arm_fk(p, side, RP["abd"] + 3 * max(-sw, 0), swing, elbow, palm_in=82, wrist=6, curl=75, elbow_out=0.35,
                   rel=p.D[b("Spine2")])
        for side, off in (("Left", 0.0), ("Right", 0.5)):
            sg = side_sign(side)
            ank, pitch, toe_pitch, st = run_foot(sg, ph - off)
            yaw = sg * RUN_YAW
            pole = qax(Z, yaw) @ V((sg * 0.08, -1, 0))
            r = leg_ik(p, side, ank, pole, foot_q(yaw, pitch), foot_q(yaw, toe_pitch))
            mz = min_z(p, [b(side + "Foot"), b(side + "ToeBase")])
            if mz < 0:
                ank = ank + V((0, 0, -mz))
                r = leg_ik(p, side, ank, pole, foot_q(yaw, pitch), foot_q(yaw, toe_pitch))
            global MAXR; MAXR = max(MAXR, r)
        return p
    return N + 1, fn, True

# =====================================================================================
def pulse(i, c, rise, fall):
    if i <= c - rise or i >= c + fall: return 0.0
    if i < c: return smooth((i - (c - rise)) / rise)
    return 1 - smooth((i - c) / fall)

UPPER = [b(n) for n in ("Hips", "Spine", "Spine1", "Spine2", "Neck", "Head", "LeftShoulder", "RightShoulder")]
DP = dict(sx=0.2722, sy=0.2946, sz=0.937, px=1.1115, py=0.8968, pz=0.7758, mt=0.2942, kx=-0.0084, ky=0.0578, kz=0.0929, kf=-0.2754, kc=39.7527)
ARMS = [b(s + n) for s in ("Left", "Right") for n in ("Arm", "ForeArm", "Hand", "HandMiddle1")]

def Death():
    """Power-down, kept dignified. The systems fail with one short shudder; the hands come out from behind the back
    and fall to the sides. It steps its right foot back, and comes down onto the right knee (a genuflect, the
    left foot planted), the left hand settling on the left knee; then the chest settles forward a little and the
    head bows. It ends kneeling, head bowed, not sprawled, and stays inside its own footprint."""
    N = 120
    S0, S1 = 24, 44            # right foot steps back
    K1 = 84                    # right knee on the floor
    TH_K = 62.0
    TK = _pivot(TH_K)
    piv0 = TK - A0
    YAWR = -8
    BACK = V((-0.15, 0.30, ANKLE_Z))      # right ankle's flat position after the step (behind)
    START_R = V((-0.17, -0.055, ANKLE_Z))
    YH_END = 0.07                          # hips end a little behind the rest root

    def rfoot(i):
        """right foot: ankle position + pitch."""
        if i < S0: return START_R, 0.0
        if i < S1:
            u = smoother((i - S0) / (S1 - S0))
            flat = START_R.lerp(BACK, u)
            pitch = 30 * u
            a = flat + qax(Z, YAWR) @ piv0 - foot_q(YAWR, pitch) @ piv0
            return a + V((0, 0, 0.07 * math.sin(math.pi * u))), pitch
        u = smoother((i - S1) / (K1 - S1))
        pitch = 30 + (TH_K - 30) * u
        return BACK + qax(Z, YAWR) @ piv0 - foot_q(YAWR, pitch) @ piv0, pitch

    def pose_at(i, zk):
        p = Pose()
        J = pulse(i, 5, 3, 6); J2 = pulse(i, 12, 2, 5)            # shudder
        F = smooth((i - 8) / 26)                                    # power failing
        D = smoother((i - S1 + 6) / (K1 - S1 + 6))                  # going down
        S = smooth((i - K1 + 6) / 26)                               # settle once down
        sh = smooth((i - 16) / 12) * (1 - D)                        # weight onto the left foot for the step
        T_stand = V((0.035 * sh, 0.0, -0.009 - 0.01 * sh))
        T_end = V((0.02, YH_END, zk))
        p.T = T_stand.lerp(T_end, D) + V((0, 0, 0.006 * J))
        hp = -1 + 4 * D + 2 * S
        torso(p, qax(X, hp - 1.5 * J) @ qax(Z, 1.5 * J2 + 3 * D) @ qax(Y, -2 * sh),
              spine=[qax(X, -1 + 1 * F + 2 * S - J) @ qax(Y, 1.5 * sh), qax(X, -1.5 + 1.5 * F + 3 * S - 2 * J) @ qax(Z, -2 * J2 - 1.5 * D),
                     qax(X, -2 + 1.5 * F + 3 * S - 2.5 * J) @ qax(Y, 1.5 * J2)],
              neck=qax(X, -2 - 3 * J + 4 * F + 5 * S),
              head=qax(Z, 4 * J2) @ qax(X, -5 - 4 * J + 8 * F + 12 * S) @ qax(Y, -3 * J2))
        clav(p, "Left", -1 + 3 * J - 4 * F, -4 * (1 - F))
        clav(p, "Right", -1 + 3 * J - 4 * F + 2 * J2, -4 * (1 - F))
        # legs
        plant(p, "Left", 0.17, -0.055, yaw=8, pole_out=0.15)
        ra, rp = rfoot(i)
        pole = qax(Z, YAWR) @ V((-0.12, -1, -1.2 * D))
        leg_ik(p, "Right", ra, pole, foot_q(YAWR, rp))
        # arms: clasp releases (f8-28), they hang at the sides; the left hand comes to rest on the left knee
        rel = smoother((i - 8) / 20)
        q0 = p.copy(); clasp(q0)
        q1 = p.copy()
        arm_fk(q1, "Left", 17 + 3 * J, 4 + 6 * D, 10 + 8 * D, palm_in=78, wrist=4, curl=30 + 10 * F, rel=p.D[b("Spine2")])
        arm_fk(q1, "Right", 17 + 3 * J + 2 * J2, 4 + 4 * D, 10 + 10 * D, palm_in=78, wrist=4, curl=30 + 10 * F, rel=p.D[b("Spine2")])
        # release: each wrist first slides straight out sideways along the back (IK), clear of the other hand and
        # the belt, then the arm swings down to hang (rotation blend)
        d = DP; m1 = d["mt"]; ua = smoother(min(1.0, rel / m1)); ub = smoother(max(0.0, (rel - m1) / (1 - m1)))
        sp = p.D[b("Spine")]
        qm = q0.copy()
        for side, sg in (("Left", 1), ("Right", -1)):
            w0 = q0.head(b(side + "Hand"))
            w1 = p.point(b("Spine"), V((sg * d["sx"], d["sy"], d["sz"])))
            arm_ik(qm, side, w0.lerp(w1, ua), sp @ V((sg * d["px"], d["py"], d["pz"])))
            hd = b(side + "Hand"); fi = b(side + "HandMiddle1")
            qm.D[hd] = q0.D[hd].slerp(q1.D[hd], ua * 0.6); qm.D[fi] = q0.D[fi].slerp(q1.D[fi], ua * 0.6)
        for n in ARMS:
            p.D[n] = qm.D[n].slerp(q1.D[n], ub) if rel > 0 else q0.D[n]
        kw = smoother((i - K1 + 14) / 26)
        if kw > 0:
            q2 = p.copy()
            kn = q2.point(b("LeftLeg"), HEAD[b("LeftLeg")] + V((0.0, -0.06, 0.07)))
            arm_ik(q2, "Left", kn + V((d["kx"], d["ky"], d["kz"])), V((1.0, 0.6, 0.0)))
            hand_world(q2, "Left", V((-0.1, -1, d["kf"])).normalized(), V((0.1, -0.3, -1)).normalized(), d["kc"])
            share_twist(q2, "Left", 0.5)
            for n in [b("Left" + x) for x in ("Arm", "ForeArm", "Hand", "HandMiddle1")]:
                p.D[n] = p.D[n].slerp(q2.D[n], kw)
        return p

    # hips height at the end: the lowest at which the right knee stays on (not in) the floor
    lo, hi = -0.6, 0.0
    for _ in range(30):
        zk = (lo + hi) / 2
        if min_z(pose_at(N - 1, zk), [b("RightLeg"), b("LeftLeg")]) > 0: hi = zk
        else: lo = zk
    ZK = hi
    print(f"DEATH kneel zk={ZK:.3f}")
    def fn(i):
        return pose_at(i, ZK)
    return N, fn, False

# =====================================================================================
# Working: the admiral never codes; it commands. At the standard bench (top 0.90 m, front edge 0.37 m in front of
# the root, work point 0.14 m in from the edge) it leans on the plot with its left hand, taps a slate three times,
# sweeps the flat of its hand across the board, then straightens with both hands on the edge and surveys, chin up.
BENCH_Z, BENCH_Y = 0.90, -0.37

def _hand_bottom(p, side, wrist_xy, fwd, palm, curl, target_z, pole):
    lo, hi = target_z - 0.1, target_z + 0.4
    for _ in range(22):
        z = (lo + hi) / 2
        arm_ik(p, side, V((wrist_xy[0], wrist_xy[1], z)), pole)
        hand_world(p, side, fwd, palm, curl)
        if min_z(p, HAND_L if side == "Left" else HAND_R) > target_z: hi = z
        else: lo = z
    arm_ik(p, side, V((wrist_xy[0], wrist_xy[1], hi)), pole); hand_world(p, side, fwd, palm, curl)
    return hi

WP = dict(rpx=-1.6, rpy=0.1, rpz=-0.3, lpx=0.9, lpy=-0.2, lpz=0.3)
RPOLE = V((-0.9, 0.35, -0.35))
FWD_TAP, PALM_TAP = V((0.35, -0.9, -0.55)).normalized(), V((0.25, -0.3, -0.9)).normalized()
FWD_FLAT, PALM_FLAT = V((0.25, -0.95, -0.15)).normalized(), V((0, 0, -1))
FWD_BR_R, FWD_BR_L = V((0.2, -0.95, -0.1)).normalized(), V((-0.2, -0.95, -0.1)).normalized()

def _board_state(f):
    """right hand on the plot: (x, y, fwd, palm, curl, height above the top)."""
    def tap(hover):
        return (-0.13, -0.53, FWD_TAP, PALM_TAP, 10, 0.006 + hover)
    def sweep(u):
        return (-0.13 + 0.22 * u, -0.53 - 0.07 * math.sin(math.pi * u), FWD_FLAT, PALM_FLAT, 4, 0.016)
    if f < 40:
        k = f % 12
        return tap(0.035 * (1 - pulse(k, 7, 4, 4)) if f < 36 else 0.035)
    if f >= 120:
        return tap(0.035)
    if f < 50:
        s = smoother((f - 40) / 10); a, b_ = tap(0.035), sweep(0.0)
        return (lerp(a[0], b_[0], s), lerp(a[1], b_[1], s), a[2].lerp(b_[2], s).normalized(), a[3].lerp(b_[3], s).normalized(),
                lerp(a[4], b_[4], s), lerp(a[5], b_[5], s))
    return sweep(smoother((f - 50) / 30))

def _solve_hand(p, side, st, pole):
    x, y, fw, pm, cu, h = st
    _hand_bottom(p, side, (x, y), fw, pm, cu, BENCH_Z + h, pole)
    return p.head(b(side + "Hand")), p.D[b(side + "Hand")].copy(), cu

def Working():
    N = 150                                   # 5.0 s loop
    def fn(i):
        f = i % N; t = f / N
        p = Pose()
        up = win(f, 86, 100, 128, 142)                   # straighten, both hands on the edge, survey
        tapw = win(f, 0, 4, 36, 44)
        sweep = win(f, 44, 52, 84, 96)
        sw_u = smoother((f - 50) / 30)
        br = 0.5 - 0.5 * math.cos(TAU * 2 * t)
        lean = 1 - 0.75 * up
        scan = math.sin(TAU * (f - 100) / 56) if 100 <= f < 142 else 0.0
        p.T = V((0.004 * math.sin(TAU * t), 0.035 + 0.012 * lean, -0.012 - 0.006 * lean - 0.002 * br))
        hips = qax(Z, -2 * lean) @ qax(X, 2 + 4 * lean)
        gz = (-8 + 16 * sw_u) * sweep
        torso(p, hips,
              spine=[qax(X, 1 + 1.5 * lean), qax(X, 1 + 2.5 * lean - 0.6 * br) @ qax(Z, 0.2 * gz),
                     qax(X, 2 * lean - 0.8 * br) @ qax(Z, 0.15 * gz)],
              neck=qax(X, 3 * lean - 2 * up) @ qax(Z, 0.5 * gz + 8 * scan * up),
              head=qax(X, 12 * lean - 6 * up) @ qax(Z, gz + 14 * scan * up + 6 * tapw) @ qax(Y, -4 * tapw))
        clav(p, "Left", 0.5 * br, 4 * lean)
        clav(p, "Right", 0.5 * br, 6 * lean)
        # left hand: braced flat on the board near the front edge
        RPOLE = V((WP["rpx"], WP["rpy"], WP["rpz"]))
        _hand_bottom(p, "Left", (0.24, -0.44), FWD_BR_L, V((0, 0, -1)), 12, BENCH_Z + 0.004, V((WP["lpx"], WP["lpy"], WP["lpz"])))
        share_twist(p, "Left", 0.5)
        # right hand: on the plot (tap / sweep), or braced on the edge; lifted over between the two
        w = smoother(up)
        if w <= 0.0:
            _solve_hand(p, "Right", _board_state(f), RPOLE)
        elif w >= 1.0:
            _solve_hand(p, "Right", (-0.24, -0.44, FWD_BR_R, V((0, 0, -1)), 12, 0.004), RPOLE)
        else:
            qa = p.copy(); wa, ha, ca = _solve_hand(qa, "Right", _board_state(f), RPOLE)
            qb = p.copy(); wb, hb, cb = _solve_hand(qb, "Right", (-0.24, -0.44, FWD_BR_R, V((0, 0, -1)), 12, 0.004), RPOLE)
            wr = wa.lerp(wb, w) + V((0, 0, 0.07 * math.sin(math.pi * w)))
            arm_ik(p, "Right", wr, RPOLE)
            p.D[b("RightHand")] = ha.slerp(hb, w)
            h0 = (TAIL[b("RightHand")] - HEAD[b("RightHand")]).normalized()
            p.D[b("RightHandMiddle1")] = p.D[b("RightHand")] @ Q(h0.cross(V((0, -1, 0))).normalized(), rad(lerp(ca, cb, w)))
        share_twist(p, "Right", 0.5)
        plant(p, "Left", 0.16, -0.03, yaw=8, pole_out=0.2)
        plant(p, "Right", -0.16, 0.02, yaw=10, pole_out=0.2)
        return p
    return N + 1, fn, True

# =====================================================================================
def Sleep():
    """Asleep standing at attention (an admiral does not slump): heels together, toes out, arms straight at the
    sides, fists closed. The head bows a little, the chest rises and falls slowly. The page dims the optics."""
    N = 120                                    # 4.0 s loop
    def fn(i):
        t = (i % N) / N
        p = Pose()
        br = 0.5 - 0.5 * math.cos(TAU * t)               # one slow breath per loop
        p.T = V((0, 0.004, -0.006 - 0.002 * br))
        torso(p, qax(X, -0.5),
              spine=[qax(X, 0.5), qax(X, 1.0 - 0.8 * br), qax(X, 1.5 - 1.2 * br)],
              neck=qax(X, 6 + 0.6 * br), head=qax(X, 9 + 1.2 * br))
        clav(p, "Left", -1.5 + 0.8 * br, -2)
        clav(p, "Right", -1.5 + 0.8 * br, -2)
        arm_fk(p, "Left", 11, 2, 6, palm_in=82, wrist=2, curl=55, rel=p.D[b("Spine2")])
        arm_fk(p, "Right", 11, 2, 6, palm_in=82, wrist=2, curl=55, rel=p.D[b("Spine2")])
        plant(p, "Left", 0.128, -0.045, yaw=12, pole_out=0.1)
        plant(p, "Right", -0.128, -0.045, yaw=12, pole_out=0.1)
        return p
    return N + 1, fn, True
