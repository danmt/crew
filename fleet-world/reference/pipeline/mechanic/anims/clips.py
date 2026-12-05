# MECHANIC clips. Each clip function returns (n_frames, fn(i)->Pose, cyclic). 30 fps.
# Hand-keyed procedurally on the mechanic skeleton (riglib.py), analytic two-bone IK, contacts solved against the
# real (rigidly skinned) mesh: feet on the floor, probe tip on the bench work point, tool/tablet on the floor.
import math, os
import numpy as np
from mathutils import Vector as V, Quaternion as Q
from riglib import *

TAU = 2 * math.pi
A0 = HEAD["L_Foot"].copy()
ANKLE_Z = A0.z
FOOTV = VERTS["L_Foot"]
MAXR = 0.0
ALLB = list(VERTS.keys())

def _pivot(pitch_deg):
    """foot vertex that touches the ground when the rigid foot is pitched (rest coords, left foot)."""
    R = np.array(qax(X, pitch_deg).to_matrix())
    w = (FOOTV - np.array(A0)) @ R.T
    i = np.argmin(w[:, 2] - 1e-3 * w[:, 1])
    return V(FOOTV[i])

def foot_q(yaw, pitch, roll=0):
    return qax(Z, yaw) @ qax(X, pitch) @ qax(Y, roll)
def side_sign(side): return 1 if side == "L" else -1

def leg(pose, side, ank, yaw, pitch, pole_out=0.15, pole_dn=0.0):
    global MAXR
    sg = side_sign(side)
    pole = qax(Z, sg * yaw) @ V((sg * pole_out, -1, -pole_dn))
    r = leg_ik(pose, side, ank, pole, foot_q(sg * yaw, pitch)); MAXR = max(MAXR, r); return r
def plant(pose, side, x, y, yaw=0, z=0.0, pole_out=0.15):
    return leg(pose, side, V((x, y, ANKLE_Z + z)), yaw, 0, pole_out)

def torso(pose, hips_q, spine=None, chest=None, head=None):
    pose.D["Hips"] = hips_q
    pose.chain("Spine", spine or Q()); pose.chain("Chest", chest or Q()); pose.chain("Head", head or Q())

def cpt(p, pt): return p.point("Chest", V(pt))
def cdir(p, d): return p.D["Chest"] @ V(d)

REST_WR = HEAD["R_Tool"].copy(); REST_WL = HEAD["L_Hand"].copy()
SH_R = HEAD["R_Arm"].copy(); SH_L = HEAD["L_Arm"].copy()
def swing(rest_w, sh, deg_fwd, deg_out=0.0, sg=1):
    """rest wrist point swung about the shoulder (chest rest coords): forward (+) / outward."""
    return sh + qax(Y, -sg * deg_out) @ qax(X, -deg_fwd) @ (rest_w - sh)

def r_hang(p, fwd=0.0, out=0.0, twist=0.0, pole=(-0.35, 1, -0.1)):
    global MAXR
    w = cpt(p, swing(REST_WR, SH_R, fwd, out, -1))
    MAXR = max(MAXR, arm_ik(p, "R", w, cdir(p, pole))); tool_rel(p, qax(Z, twist))
def l_hang(p, fwd=0.0, out=0.0, pole=(0.35, 1, -0.1), grip=0.0):
    global MAXR
    w = cpt(p, swing(REST_WL, SH_L, fwd, out, 1))
    MAXR = max(MAXR, arm_ik(p, "L", w, cdir(p, pole))); hand_rel(p, None, grip)

def tablet_read(p, lift=0.0, tilt=0.0, up=0.0):
    """tablet raised in front of the chest, screen turned up toward the visor."""
    global MAXR
    w = cpt(p, (0.41, -0.30 - 0.02 * lift + 0.06 * up, 1.0 + 0.06 * lift + 0.12 * up))
    MAXR = max(MAXR, arm_ik(p, "L", w, cdir(p, (1.0, 0.5, -0.8))))
    hd = cdir(p, (-0.45, -0.8 + 0.3 * up, -0.45 - 0.2 * tilt + 0.15 * up)).normalized()
    eye = cpt(p, (0, -0.27, 1.21)); tab = w + hd * 0.17
    hand_world(p, hd, (eye - tab).normalized())

def blend_arm(p, qa, qb, w, bones):
    for n in bones: p.D[n] = qa.D[n].slerp(qb.D[n], w)
LARM = ["L_Arm", "L_ForeArm", "L_Hand", "L_Claw1", "L_Claw2"]
RARM = ["R_Arm", "R_ForeArm", "R_Tool", "ToolTip"]

def lowest(p, bones, target, place):
    """binary search a scalar s so that the lowest vertex of `bones` sits at target; place(p, s) poses."""
    lo, hi = -0.3, 0.5
    for _ in range(24):
        s = (lo + hi) / 2; place(p, s)
        if min_z(p, bones) > target: hi = s
        else: lo = s
    place(p, hi); return hi

CARD_N0 = None
def fin(p):
    """card: stowed rigidly on the chest unless a clip placed it; the stamp mark hidden unless a clip shows it."""
    # two cards, neither ever translates between clips: the bench card has one fixed placement (relative to the
    # root) in every clip and is shown (scale 1) only in Working; the stowed card rides the chest clip and is
    # hidden only in Working. A crossfade only scales them.
    card_on_bench(p)
    p.chain("CardStow", Q())
    p.chain("Mark", Q())
    return p

def floor_guard(p):
    mz = min_z(p, ALLB)
    if mz < 0: p.T = p.T + V((0, 0, -mz))

# =====================================================================================
def Idle():
    """Stands square on its stompers, the big tool arm hanging, the pincer holding the tablet. It lifts the
    tablet and reads it, glances at its probe with a twist of the tool wrist, and breathes (a slow hydraulic bob)."""
    N = 120
    def fn(i):
        t = (i % N) / N
        p = Pose()
        br = 0.5 - 0.5 * math.cos(TAU * 2 * t)
        ws = math.sin(TAU * t)
        read = win(t, 0.08, 0.22, 0.46, 0.60)
        look = win(t, 0.64, 0.72, 0.84, 0.94)
        p.T = V((0.008 * ws, 0.0, -0.012 - 0.004 * br))
        hips = qax(Z, 1.5 * ws) @ qax(Y, -1.2 * ws)
        torso(p, hips, spine=qax(X, 1.5 * read) @ qax(Y, 0.6 * ws),
              chest=qax(X, -1 - 1.2 * br + 2.5 * read) @ qax(Z, 5 * read - 6 * look),
              head=qax(Z, 10 * read - 16 * look) @ qax(X, -2 + 14 * read + 10 * look) @ qax(Y, -4 * look))
        r_hang(p, fwd=2 + 1.5 * br + 14 * look, out=3, twist=-70 * win(t, 0.70, 0.76, 0.80, 0.86))
        qa = p.copy(); l_hang(qa, fwd=4 + 1.0 * br, out=4)
        if read > 0:
            qb = p.copy(); tablet_read(qb, 0.4 * math.sin(math.pi * win(t, 0.22, 0.30, 0.38, 0.46)), 0)
            # carry the tablet out and around the barrel, not through it
            blend_arm(p, qa, qb, smoother(read), LARM)
            if 0 < read < 1:
                q2 = p.copy(); w = q2.head("L_Hand") + cdir(p, (0.07, -0.05, 0.0)) * math.sin(math.pi * read)
                arm_ik(q2, "L", w, cdir(p, (1.0, 0.4, -0.6))); p.D["L_Arm"], p.D["L_ForeArm"] = q2.D["L_Arm"], q2.D["L_ForeArm"]
        else:
            blend_arm(p, qa, qa, 0, LARM)
        plant(p, "L", 0.20, 0.0, yaw=6)
        plant(p, "R", -0.20, 0.0, yaw=6)
        return fin(p)
    return N + 1, fn, True

# =====================================================================================
WALK_N = 30                 # 1.0 s cycle
WALK_DUTY = 0.6
WALK_L = 0.36               # stance travel -> 0.36 / (0.6 * 1.0 s) = 0.60 m/s
WALK_FX = 0.205
WALK_YAW = 5
TH_HEEL, TH_TOE = 8.0, 16.0
H0 = _pivot(-TH_HEEL)
T0 = _pivot(TH_TOE)
S_HEEL, S_OFF = 0.12, 0.62
WALK_Y0 = -0.03

def walk_stance(sg, s):
    yaw = sg * WALK_YAW
    g = WALK_Y0 - WALK_L / 2 + WALK_L * s
    flat = V((sg * WALK_FX, g, ANKLE_Z))
    Qy = qax(Z, yaw)
    if s < S_HEEL:
        u = 1 - s / S_HEEL
        pitch = -TH_HEEL * u * u * (1.6 - 0.6 * u)
        piv0 = H0 - A0; piv = flat + Qy @ piv0
        return piv - foot_q(yaw, pitch) @ piv0, pitch
    if s <= S_OFF:
        return flat, 0.0
    u = (s - S_OFF) / (1 - S_OFF)
    pitch = TH_TOE * u * u * (1.35 - 0.35 * u)
    piv0 = T0 - A0; piv = flat + Qy @ piv0
    return piv - foot_q(yaw, pitch) @ piv0, pitch

def hermite(p0, m0, p1, m1, u):
    u2, u3 = u * u, u * u * u
    return (2 * u3 - 3 * u2 + 1) * p0 + (u3 - 2 * u2 + u) * m0 + (-2 * u3 + 3 * u2) * p1 + (u3 - u2) * m1

def walk_foot(sg, ph):
    ph %= 1.0
    if ph < WALK_DUTY:
        return walk_stance(sg, ph / WALK_DUTY) + (True,)
    u = (ph - WALK_DUTY) / (1 - WALK_DUTY); e = 1e-4
    a0, p0 = walk_stance(sg, 1.0); a0b, p0b = walk_stance(sg, 1.0 - e)
    a1, p1 = walk_stance(sg, 0.0); a1b, p1b = walk_stance(sg, e)
    k = (1 - WALK_DUTY) / WALK_DUTY
    va0 = (a0 - a0b) / e * k; va1 = (a1b - a1) / e * k
    vp0 = (p0 - p0b) / e * k; vp1 = (p1b - p1) / e * k
    ank = V([hermite(a0[j], va0[j], a1[j], va1[j], u) for j in range(3)])
    w = u ** 0.8
    ank.z += 0.075 * 16 * w * w * (1 - w) ** 2       # a high, heavy stomp
    ank.x += sg * 0.015 * 16 * u * u * (1 - u) ** 2   # swing foot clears the stance ankle
    pitch = hermite(p0, vp0 * 0.15, p1, vp1 * 0.6, u)
    return ank, pitch, False

def Walk():
    """Heavy, rolling stomp: the barrel sways over each planted foot, the big tool arm swings with momentum
    (lagging the body), the tablet arm stays tucked; the head stays level and steady."""
    N = WALK_N
    def fn(i):
        ph = (i % N) / N
        p = Pose()
        c1 = math.sin(TAU * (ph - 0.05))
        bob = math.cos(2 * TAU * (ph - 0.28))
        imp = math.exp(-((((2 * ph) % 1.0) - 0.06) / 0.06) ** 2)
        p.T = V((0.026 * c1, 0.0, -0.036 + 0.010 * bob - 0.006 * imp))
        pel_yaw = -6.0 * math.cos(TAU * ph)
        pel_roll = -4.0 * c1
        hips = qax(Z, pel_yaw) @ qax(Y, pel_roll) @ qax(X, 2.0)
        torso(p, hips, spine=qax(Z, 3.0 * math.cos(TAU * ph)) @ qax(Y, 2.5 * c1),
              chest=qax(Z, 2.5 * math.cos(TAU * (ph - 0.03))) @ qax(Y, 0.8 * c1) @ qax(X, 1.0 + 1.5 * imp))
        p.D["Head"] = qax(Z, -1.5 * math.cos(TAU * ph)) @ qax(X, -1.0 + 2.0 * imp) @ qax(Y, 0.6 * c1)
        sw = math.cos(TAU * (ph - 0.12))                 # arm swing, lagging the legs
        r_hang(p, fwd=4 + 16 * sw, out=4 + 2 * abs(sw), twist=0)
        l_hang(p, fwd=5 - 9 * sw, out=6)
        for side, off in (("L", 0.0), ("R", 0.5)):
            sg = side_sign(side)
            ank, pitch, st = walk_foot(sg, ph - off)
            leg(p, side, ank, WALK_YAW, pitch, 0.12)
            mz = min_z(p, [side + "_Foot"])
            if mz < 0:
                leg(p, side, ank + V((0, 0, -mz)), WALK_YAW, pitch, 0.12)
        return fin(p)
    return N + 1, fn, True

# =====================================================================================
# Run: a heavy, hustling jog. Short legs, so it runs at a high cadence with a short flight phase, the barrel
# pitched forward, the tool arm pumping hard and the tablet tucked up against the chest.
RUN_N = 13                  # 0.433 s cycle
RUN_DUTY = 0.34
RUN_L = 0.36                # stance travel -> 0.36 / (0.34 * 0.433 s) = 2.44 m/s
RUN_FX = 0.215
RUN_Y0 = -0.05

def run_stance(sg, s):
    yaw = sg * 3
    g = RUN_Y0 - RUN_L / 2 + RUN_L * s
    flat = V((sg * RUN_FX, g, ANKLE_Z))
    Qy = qax(Z, yaw)
    if s < 0.15:                                   # lands on the flat sole, a touch heel first
        u = 1 - s / 0.15; pitch = -6 * u * u
        piv0 = _pivot(-6) - A0; piv = flat + Qy @ piv0
        return piv - foot_q(yaw, pitch) @ piv0, pitch
    if s <= 0.55:
        return flat, 0.0
    u = (s - 0.55) / 0.45; pitch = 28 * u * u * (1.35 - 0.35 * u)   # strong toe-off
    piv0 = _pivot(28) - A0; piv = flat + Qy @ piv0
    return piv - foot_q(yaw, pitch) @ piv0, pitch

def run_foot(sg, ph):
    ph %= 1.0
    if ph < RUN_DUTY:
        return run_stance(sg, ph / RUN_DUTY)
    u = (ph - RUN_DUTY) / (1 - RUN_DUTY); e = 1e-4
    a0, p0 = run_stance(sg, 1.0); a0b, p0b = run_stance(sg, 1.0 - e)
    a1, p1 = run_stance(sg, 0.0); a1b, p1b = run_stance(sg, e)
    k = (1 - RUN_DUTY) / RUN_DUTY
    va0 = (a0 - a0b) / e * k; va1 = (a1b - a1) / e * k
    vp0 = (p0 - p0b) / e * k; vp1 = (p1b - p1) / e * k
    ank = V([hermite(a0[j], va0[j], a1[j], va1[j], u) for j in range(3)])
    ank.z = a0.z + (a1.z - a0.z) * smoother(u)       # no hermite overshoot in height (short legs)
    ank.z += 0.075 * math.sin(math.pi * u) ** 0.7     # a low, quick recovery that clears the toe at once
    ank.x += sg * 0.02 * 16 * u * u * (1 - u) ** 2
    pitch = hermite(p0, vp0 * 0.1, p1, vp1 * 0.5, u)
    return ank, pitch

def Run():
    N = RUN_N
    def fn(i):
        ph = (i % N) / N
        p = Pose()
        c1 = math.sin(TAU * (ph - 0.05))
        # lowest just after each landing (mid stance), highest in the flight phase
        bob = math.cos(2 * TAU * (ph - RUN_DUTY / 2 - 0.25))
        p.T = V((0.018 * c1, 0.0, -0.055 + 0.012 * bob))
        pel_yaw = -8.0 * math.cos(TAU * ph)
        hips = qax(Z, pel_yaw) @ qax(Y, -3.0 * c1) @ qax(X, 8.0)
        torso(p, hips, spine=qax(Z, 5.0 * math.cos(TAU * ph)) @ qax(X, 4 + 1.5 * bob),
              chest=qax(Z, 4.0 * math.cos(TAU * (ph - 0.03))) @ qax(Y, 1.0 * c1) @ qax(X, 4.0))
        p.D["Head"] = qax(Z, -2.0 * math.cos(TAU * ph)) @ qax(X, -4.0 + 1.5 * bob)
        sw = math.cos(TAU * (ph - 0.08))
        r_hang(p, fwd=18 + 30 * sw, out=8 + 3 * abs(sw), pole=(-0.5, 1, -0.3))
        qa = p.copy(); tablet_read(qa, 0.0, 0.0)                     # tablet tucked up at the chest
        qb = p.copy(); l_hang(qb, fwd=30 - 22 * sw, out=10)
        blend_arm(p, qa, qb, 0.55, LARM)
        for side, off in (("L", 0.0), ("R", 0.5)):
            sg = side_sign(side)
            ank, pitch = run_foot(sg, ph - off)
            leg(p, side, ank, 3, pitch, 0.12)
            mz = min_z(p, [side + "_Foot"])
            if mz < 0:
                leg(p, side, ank + V((0, 0, -mz)), 3, pitch, 0.12)
        return fin(p)
    return N + 1, fn, True

# =====================================================================================
# Working at the standard bench: top 0.90 m, front edge BENCH_E in front of the root, work point 0.14 m in.
# Paperwork plus judgement: the work-order card lies on the bench at the work point. It reads the diagnosis on its
# handheld (raised in the pincer), checks the card, then brings the stamp down on the card (the remedy mark lights
# up), checks the handheld again and gives the card a second, lighter confirming stamp. The mark clears at the loop end.
BENCH_Z = 0.90
BENCH_E = float(os.environ.get("BENCH_E", 0.42))
CARD_T = 0.002                                     # half thickness of the card
CARDC = V((-0.17, -(BENCH_E + 0.14), BENCH_Z + CARD_T))
TDIR = V((0.35, -0.55, -0.76)).normalized()      # must match build/mbuild.py _TD/_TF (stamp face built level)
TFRONT = V((0.0, -0.4, -1.0)).normalized()
RPOLE_W = V((-1.0, 0.2, -0.25))
TIPLEN = TIP0.length
# card on the bench: face up, its top edge away from the droid
_cn0 = (HEAD["Mark"] - HEAD["Card"]); _cn0.z = 0
_cv = VERTS["Card"] - VERTS["Card"].mean(0)
CARD_REST_N = V(np.linalg.svd(_cv, full_matrices=False)[2][2])        # card face normal (smallest spread)
if CARD_REST_N.dot(V((HEAD["Card"].x, HEAD["Card"].y, 0))) < 0: CARD_REST_N = -CARD_REST_N
CARD_REST_UP = V((0, 0, 1)) - CARD_REST_N * CARD_REST_N.z
def card_on_bench(p):
    p.D["Card"] = rot_frames(CARD_REST_UP, CARD_REST_N, V((0, -1, 0)), V((0, 0, 1)))
    p.TB["Card"] = CARDC.copy()

def stamp_at(p, tip, hover=0.0):
    """stamp face (lowest R_Tool vertex) on the card top + hover."""
    def place(q, s):
        global MAXR
        w = V((tip.x, tip.y, tip.z + s)) - TDIR * TIPLEN
        MAXR = max(MAXR, arm_ik(q, "R", w, RPOLE_W)); tool_world(q, TDIR, TFRONT)
    lowest(p, ["R_Tool"], tip.z + hover, place)

def Working():
    N = 150
    MARKF = V((0, 0, 0))
    def fn(i):
        f = i % N; t = f / N
        p = Pose()
        br = 0.5 - 0.5 * math.cos(TAU * 2 * t)
        read = win(f, -9, -1, 34, 44) + win(f, 86, 94, 112, 120) + win(f, 140, 149, 160, 170)
        card = win(f, 40, 48, 80, 88) + win(f, 116, 122, 136, 142)
        press1 = pulse(f, 66, 14, 10)              # big stamp
        press2 = pulse(f, 128, 6, 6)               # lighter confirming stamp
        p.T = V((0.0, -0.0, -0.014 - 0.003 * br - 0.012 * press1))
        hips = qax(X, 1 + 1 * press1) @ qax(Z, 7)
        torso(p, hips, spine=qax(X, 1 + 1 * press1) @ qax(Z, 4 + 2 * read),
              chest=qax(X, 3 - 1.0 * br + 1.5 * press1 + 1.0 * card) @ qax(Z, 4 + 4 * read),
              head=qax(Z, -26 + 34 * read - 6 * card) @ qax(X, 4 + 8 * card + 3 * read) @ qax(Y, 3 * read))
        p.S["Card"] = 1.0; p.S["CardStow"] = 0.001
        card_on_bench(p)
        tip = CARDC + V((0, 0, CARD_T))
        hover = 0.07 - 0.07 * (press1 + 0.75 * press2) + 0.01 * math.sin(TAU * t)
        stamp_at(p, tip, max(hover, 0.0))
        tablet_read(p, 0.6 * read, 0.3 * read, 1.0)
        plant(p, "L", 0.19, 0.03, yaw=16)
        plant(p, "R", -0.20, -0.04, yaw=2)
        fin(p)
        # remedy mark: appears at the first stamp contact, stays, clears over the last frames of the loop
        p.S["Mark"] = 0.001 + 0.999 * (smoother((f - 70) / 3) if f < 140 else 1 - smoother((f - 140) / 8))
        return p
    return N + 1, fn, True

# =====================================================================================
def Sleep():
    """Powered down in a crouch: knees folded, barrel tipped forward, head sunk into the collar, the tool arm's
    knuckles resting on the floor, the tablet arm hanging loose. One slow breath per loop."""
    N = 120
    def fn(i):
        t = (i % N) / N
        p = Pose()
        br = 0.5 - 0.5 * math.cos(TAU * t)
        p.T = V((0.0, 0.035, -0.17 - 0.006 * br))
        torso(p, qax(X, 12), spine=qax(X, 6 + 0.5 * br), chest=qax(X, 10 + 1.5 * br) @ qax(Z, -3),
              head=qax(X, 16 + 2 * br) @ qax(Y, -5))
        def place(q, s):
            global MAXR
            w = V((-0.45, -0.24, 0.30 + s))
            MAXR = max(MAXR, arm_ik(q, "R", w, V((-0.6, 1, 0.1)))); tool_world(q, V((0.15, -0.25, -1)).normalized(), V((0.2, -1, 0)))
        lowest(p, ["R_Tool"], 0.002, place)
        l_hang(p, fwd=10 + 1.5 * br, out=2, grip=0)
        plant(p, "L", 0.21, -0.02, yaw=10, pole_out=0.3)
        plant(p, "R", -0.21, -0.02, yaw=10, pole_out=0.3)
        return fin(p)
    return N + 1, fn, True

# =====================================================================================
def ground_snap(p, w=1.0):
    """lower/raise the root so the lowest vertex touches the floor (blend w: 0 keeps, 1 snaps)."""
    mz = min_z(p, ALLB)
    if mz < 0 or w > 0: p.T = p.T + V((0, 0, -mz * (1.0 if mz < 0 else w)))

def rigid(p, G, P):
    """rotate the whole pose rigidly by G about the world point P."""
    h0 = p.head("Hips")
    for n in NAMES: p.D[n] = G @ p.D[n]
    p.T = p.T + (P + G @ (h0 - P)) - h0

# what may take the landing: torso, head, pauldrons, legs (the hands/forearms re-solve to rest on the floor)
BODY = ["Hips", "Spine", "Chest", "Head", "R_Arm", "L_Arm", "L_Thigh", "R_Thigh", "L_Shin", "R_Shin"]
HANDS = ["R_ForeArm", "R_Tool", "ToolTip", "L_ForeArm", "L_Hand", "L_Claw1", "L_Claw2"]
NOHANDS = [n for n in ALLB if n not in HANDS]

def Death():
    """Power failure. A hard jolt (visor snaps up), the knees give and it sags; the top-heavy load (tank pack
    and the big tool arm) carries it over forward and a little to its right. It tips stiffly over the front edge
    of its toes - the feet roll up onto that edge, never sliding - the tool arm swings out to catch it, and it
    slams down face-and-chest first, the right pauldron and tool arm taking it, with a small bounce. The tank
    pack rolls it a little further onto its right side. It ends face-down, visor just off the floor, tanks up."""
    N = 120
    F0, FL = 20, 62                       # topple starts / lands
    ROLL = 12.0
    def internal(i):
        """pose before the topple: feet planted flat, knees buckling, arms going limp."""
        p = Pose()
        J = pulse(i, 5, 3, 6); J2 = pulse(i, 11, 2, 5)
        Bk = smoother((i - 8) / 14) * (1 - 0.6 * smoother((i - 22) / 24))      # knees give, then lock as it tips
        S = smoother((i - 14) / 40)                                            # slump
        p.T = V((0.0, 0.012 * Bk, -0.012 + 0.008 * J - 0.07 * Bk))
        torso(p, qax(X, -4 * J + 4 * Bk + 4 * S) @ qax(Z, 2 * J2),
              spine=qax(X, -2 * J + 3 * S) @ qax(Y, -3 * S),
              chest=qax(X, -3 * J + 5 * S) @ qax(Z, 3 * J2 - 5 * S),
              head=qax(X, -16 * J + 8 * J2 + 12 * S) @ qax(Z, 6 * J2 - 24 * smoother((i - 60) / 40)) @ qax(Y, -8 * S))
        plant(p, "L", 0.20, 0.0, yaw=6, pole_out=0.15)
        plant(p, "R", -0.20, 0.0, yaw=6, pole_out=0.15)
        # tool arm swings forward and out to catch the fall; tablet arm flops forward limp
        brace = smoother((i - 26) / 26)
        r_hang(p, fwd=3 + 8 * J2 + 40 * brace, out=4 + 4 * J + 40 * brace, twist=25 * brace, pole=(-0.8, 1, 0.1))
        l_hang(p, fwd=5 + 10 * J + 30 * S, out=5 + 5 * J2 + 18 * S, grip=0)
        return p
    # pivot: the front-right edge of the soles (the rest of each sole is behind / left of it, so it lifts)
    p0 = internal(F0)
    fv = deform(p0, ["L_Foot", "R_Foot"]); fv = fv[fv[:, 2] < 0.004]
    PIV = V((fv[:, 0].min(), fv[:, 1].min(), 0.0))
    def G(phi, psi): return qax(Y, -psi) @ qax(X, phi)
    # landing angle: the first pitch at which torso / head / pauldron / legs touch the floor
    pl = internal(FL)
    lo, hi = 0.0, 110.0
    for _ in range(28):
        m = (lo + hi) / 2; q = pl.copy(); rigid(q, G(m, ROLL * m / 80), PIV)
        if min_z(q, BODY) > min_z(q, ["L_Foot", "R_Foot"]): lo = m
        else: hi = m
    PHI = lo
    print(f"DEATH pivot {tuple(round(x, 3) for x in PIV)} landing pitch {PHI:.1f}")
    def angles(i):
        if i <= F0: return 0.0, 0.0
        if i < FL:
            u = (i - F0) / (FL - F0); f = 0.12 * u + 0.88 * u * u          # tips slowly, then falls
            return PHI * f, ROLL * PHI * f / 80
        b = 3.0 * pulse(i, FL + 4, 4, 7) + 0.8 * pulse(i, FL + 14, 3, 6)  # bounce
        return PHI - b, ROLL * PHI / 80 + 6.0 * smoother((i - FL - 8) / 40)   # tanks roll it a little further
    def fn(i):
        p = internal(i); ph, ps = angles(i)
        rigid(p, G(ph, ps), PIV)
        mz = min_z(p, NOHANDS)
        if i < FL or mz < 0: p.T = p.T + V((0, 0, -mz))          # floor: vertical correction only, never a slide
        # hands / forearms come to rest on the floor: re-solve an arm only if it would go through
        for side, bones in (("R", ["R_ForeArm", "R_Tool"]), ("L", ["L_ForeArm", "L_Hand", "L_Claw1", "L_Claw2"])):
            if min_z(p, bones) < 0.0015:
                ua, fa, hd = ARMB[side]; w0 = p.head(hd); Dh = p.D[hd].copy()
                Dc = {k: p.D[k].copy() for k in ("L_Claw1", "L_Claw2", "ToolTip")}
                pole = cdir(p, (-0.8, 1, 0.1) if side == "R" else (0.6, 1, -0.2))
                def place(q, s, w0=w0, pole=pole, side=side, hd=hd, Dh=Dh, Dc=Dc):
                    arm_ik(q, side, w0 + V((0, 0, s)), pole); q.D[hd] = Dh
                    for k, v in Dc.items(): q.D[k] = v
                lowest(p, bones, 0.0015, place)
        return fin(p)
    return N, fn, False

def pulse(i, c, rise, fall):
    if i <= c - rise or i >= c + fall: return 0.0
    if i < c: return smooth((i - (c - rise)) / rise)
    return 1 - smooth((i - c) / fall)
