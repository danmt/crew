# Flag bridge v4: the centre slot of the fleet floor, split into three rooms inside the crew-room shell (W 14.0, D 21.3, F 0.2):
#   back half (z -D..0): the PLANNER's command room: window band + FLAG-1 board + four FLEET STATUS panels (FleetPanel0..3),
#                        helm, twin telegraphs, bell, war table (Holo + Sweep), liaison consoles, chart bench + pod, chart desk.
#   front left  (x < 0, z 0..D): SHOP, the MECHANIC's room: bench, work-order pigeonholes, tool wall, parts racks, gantry, pod.
#   front right (x > 0, z 0..D): WATCH, the SENTINEL's room (SQUIDDY, a hovering skull with whips, 2.6 m span):
#                        instrument wall (Instrument0..7), hover dock ring.
# A glass-topped partition along z = 0 (a doorway into each front room) and a full-height partition along x = 0 between the two
# front rooms; each front room has its own door in the front wall (x = -7 / +7).
# Usage: bl.sh -b --python bridge.py -- out_dir   (writes out_dir/bridge.blend, bridge.glb, bridge_layout.json)
# Three.js coords: x across, z toward the doors (+z), y up; floor top y = F.
# Materials the page recolours: RoomTint, Seat0 (planner glow), Holo, FleetPanel0..3, MechanicTint, SentinelTint, Instrument0..7.
# Groups: Base (static), Holo (the war table's light column), Sweep (its sweep arm, origin on the table axis).
import bpy, bmesh, math, os, sys, random, json
from mathutils import Vector, Matrix
OUT = sys.argv[sys.argv.index("--") + 1:][0]; HERE = os.path.dirname(os.path.abspath(__file__))
bpy.ops.wm.read_factory_settings(use_empty=True)

# ================= layout (also written to bridge_layout.json)
F = 0.2
W, D = 20.0, 16.0                      # inner half-width / half-depth: the landscape crew rooms' footprint (room/build/layout5.py)
try:   # follow the crew room if its layout exists: one source for the footprint
    import re as _re
    _t = open(os.path.join(HERE, "layout5.py")).read()
    _w = _re.search(r"^W\s*=\s*([0-9.]+)", _t, _re.M); _d = _re.search(r"^D\s*=\s*([0-9.]+)", _t, _re.M)
    if _w and _d: W, D = float(_w.group(1)), float(_d.group(1))
except OSError: pass
print("FOOTPRINT", W, D)
WIN_X = 7.7                            # window band half-width (centre of the back wall)
WIN_Y0, WIN_Y1 = 1.15, 2.35            # sill / head above the floor; the head leans out (raked)
PANEL_X = [-14.2, -10.2, 10.2, 14.2]   # FLEET STATUS panels on the back wall, either side of the window
PANEL_HW = 1.6
WATCH_Z = -D + 4.7                     # front edge of the watch area (darker plating by the window)
HELM = (-1.6, -D + 2.6)
TELES = [(-4.3, -D + 2.6), (4.3, -D + 2.6)]   # twin engine-order telegraphs, port and starboard
TABLE = (0.0, -7.2); TABLE_R = 2.2     # the war table
BENCH = (8.4, -7.2); BENCH_HX, BENCH_HZ = 0.30, 0.60   # planner's chart bench: 0.60 (x) by 1.20 (z), the planner on its -x side
STANDOFF = 0.37                        # planner NOTES: bench-edge standoff its Working clip was keyed at
POD = (-8.4, -7.2); MAST = (-10.15, -7.2)
CONSOLES = [(TABLE[0], TABLE[1] - 3.9, 0, 1), (TABLE[0] - 3.9, TABLE[1], 1, 0), (TABLE[0] + 3.9, TABLE[1], -1, 0), (TABLE[0], TABLE[1] + 3.9, 0, -1)]   # liaison consoles (N, W, E, S)
DESKS = [(-14.0, -4.0)]                # chart desk: 2.4 x 1.2, the stand side toward +z
DESK_HX, DESK_HZ = 1.2, 0.6
ROSE = (0.0, -1.5); ROSE_R = 1.2       # compass rose between the table and the doorways
LIGHTS = [(-17.2, -D + 2.8), (17.2, -D + 2.8)]   # searchlights in the back corners, aimed at the window
FIRE = (W, -11.5)                      # fire station on the starboard wall
COMMS = [(-W, -11.0)]                  # comms console on the port wall
DRAWERS = (-W, -6.0, -2.4)             # chart drawers on the port wall
FLAGS = (W, -6.4, -4.8)                # signal-flag locker on the starboard wall (faces -x)
LOCKERS = (W, -4.2, -1.2)              # chart lockers on the starboard wall

# --- partitions and doors
PZ = 0.0; PT = 0.1                     # the planner wall along z = 0 (crew-office glass); the centre partition along x = 0
P_DOORS = {"mechanic": (-6.6, -3.4), "sentinel": (3.4, 6.6)}   # doorways in the planner wall (x0, x1): 3.2 m, wide enough for the whips
DOORS = {"mechanic": -W / 2, "sentinel": W / 2}; DOOR_HW = 1.6  # front-wall doors (centre x), one per front room
ENSIGNS = [(P_DOORS["mechanic"][0] - 0.7, -0.8), (P_DOORS["sentinel"][1] + 0.7, -0.8)]
ROOMS = {"planner": [-W, W, -D, PZ - PT], "mechanic": [-W, -PT, PZ + PT, D], "sentinel": [PT, W, PZ + PT, D]}

# --- SHOP: the mechanic (squat, 1.45 m tall, 1.1 m wide: clearance radius 0.55)
M_R = 0.55
M_BENCH = (-W + 0.55, 5.4); M_BHX, M_BHZ = 0.30, 0.60   # bench centre, backing onto the port wall
m_front = (M_BENCH[0] + M_BHX, M_BENCH[1]); m_n = (1.0, 0.0)
M_WORK = [round(m_front[0] + 0.42, 3), m_front[1], -math.pi / 2]   # 0.42 m standoff, facing -x toward the bench
M_POD = [-15.6, 11.6, 0.0]; M_MAST = (-17.35, 11.6)
PIGEON = (1.4, 4.2)                    # work-order pigeonholes on the port wall: z0, z1 (face +x)
TOOLS = (6.8, 10.0)                    # tool wall on the port wall: z0, z1
SHELVES = (2.0, 8.0)                   # parts racks against the centre partition (face -x): z0, z1
GANTRY = (-12.0, 5.4)                  # engine gantry over a chassis stand
CART = (-7.5, 3.2)                     # a parts cart near the doorway
M_CRATES = [(-3.6, -1.2, 10.4, 12.4)]  # parts crates by the centre partition: x0, x1, z0, z1
DRUMS = [(-1.0, D - 1.8), (-1.0, D - 0.8), (-2.0, D - 1.0)]
COIL = (-7.0, 11.0); HATCH = (-14.0, 2.6)

# --- WATCH: the sentinel (SQUIDDY: a hovering skull with trailing whips, up to 2.6 m across: clearance radius 1.3; 1.4 kept clear round
# its work spot and dock)
S_R = 1.3; S_CLEAR = 1.4
INST = (8.0, 19.0, PZ + PT, 0.55)      # instrument wall cabinet against the planner wall: x0, x1, z0, z1 (front face)
INST_X = [9.3, 12.1, 14.9, 17.7]       # screens (Instrument0..3, top row) over dial gauges (Instrument4..7)
S_WORK = [round((INST[0] + INST[1]) / 2, 3), round(INST[3] + 1.3, 3), math.pi]   # 1.3 m out from the wall, facing it
S_POD = [13.5, 9.0, 0.0]; S_DOCK_R = 1.3                                        # hover dock: a raised ring 2.6 m across
S_CABS = (PT, PT + 0.6, 9.0, 13.0)    # sensor cabinets on the centre partition (face +x): x0, x1, z0, z1
PLOT = (6.0, 10.5, 1.8, 1.4)          # lit sensor plot inlaid in the floor: x, z, half-w, half-d (the sentinel hovers over it)
LOGS = (W - 0.75, W, 10.5, 13.3)       # log printer console on the starboard wall: x0, x1, z0, z1
S_MASTS = [(W - 1.1, D - 1.0), (3.0, D - 1.0)]   # listening masts in the front corners
INSTRUMENTS = [[x, round(F + 1.8, 3), round(INST[3] + 0.014, 3), 0.0, 1.0] for x in INST_X] + [[x, round(F + 1.15, 3), round(INST[3] + 0.065, 3), 0.0, 1.0] for x in INST_X]

bench_front = (BENCH[0] - BENCH_HX, BENCH[1]); bench_n = (-1.0, 0.0)
WORK = [bench_front[0] - STANDOFF, bench_front[1], math.pi / 2]   # rotY = +pi/2 faces +x, toward the bench

def layout_walls():
    R = []; t = 0.35
    R.append([-W - t, W + t, -D - t, -D])                                    # back wall
    for s in (-1, 1):
        R.append(sorted([s * W, s * (W + t)]) + [-D - t, D + t])            # side walls
        R.append(sorted([s * (W - 0.25), s * W]) + [-D, D])                 # conduits, junction boxes, lifebuoys on the side walls
    xs = sorted([DOORS["mechanic"] - DOOR_HW, DOORS["mechanic"] + DOOR_HW, DOORS["sentinel"] - DOOR_HW, DOORS["sentinel"] + DOOR_HW])
    for a, b in ((-W - t, xs[0]), (xs[1], xs[2]), (xs[3], W + t)): R.append([a, b, D, D + t])   # front wall either side of the two doors
    for x in xs: R.append([x - 0.15, x + 0.15, D - 0.05, D + 0.4])          # door posts
    pd = sorted(P_DOORS["mechanic"] + P_DOORS["sentinel"])
    for a, b in ((-W, pd[0]), (pd[1], pd[2]), (pd[3], W)): R.append([a, b, PZ - PT, PZ + PT])   # planner wall, minus its doorways
    for x in pd: R.append([x - 0.12, x + 0.12, PZ - 0.16, PZ + 0.16])       # doorway posts
    R.append([-PT, PT, PZ, D])                                               # centre partition between SHOP and WATCH
    # planner room
    R.append([-WIN_X, WIN_X, -D, -D + 0.5])                                  # window ledge console
    for x in PANEL_X: R.append([x - PANEL_HW - 0.05, x + PANEL_HW + 0.05, -D, -D + 0.45])
    R.append([HELM[0] - 0.85, HELM[0] + 0.85, HELM[1] - 0.35, HELM[1] + 0.3])
    for tx, tz in TELES: R.append([tx - 0.35, tx + 0.5, tz - 0.35, tz + 0.35])
    R.append([TABLE[0] - TABLE_R, TABLE[0] + TABLE_R, TABLE[1] - TABLE_R, TABLE[1] + TABLE_R])
    R.append([BENCH[0] - BENCH_HX, BENCH[0] + BENCH_HX + 0.25, BENCH[1] - BENCH_HZ, BENCH[1] + BENCH_HZ])   # planner's bench + chart rack
    R.append([MAST[0] - 0.2, MAST[0] + 0.2, MAST[1] - 0.2, MAST[1] + 0.2])
    for x, z, nx_, nz_ in CONSOLES: R.append([x - (0.3 if nx_ else 0.75), x + (0.3 if nx_ else 0.75), z - (0.75 if nx_ else 0.3), z + (0.75 if nx_ else 0.3)])
    for x, z in DESKS: R.append([x - DESK_HX, x + DESK_HX, z - DESK_HZ - 0.3, z + DESK_HZ])
    R.append([W - 1.05, W, FIRE[1] - 1.05, FIRE[1] + 1.05])
    for x, z in LIGHTS: R.append([x - 0.6, x + 0.6, z - 0.6, z + 0.6])
    for x, z in ENSIGNS: R.append([x - 0.2, x + 0.2, z - 0.2, z + 0.2])
    for x, z in COMMS: R.append(sorted([x, x - math.copysign(0.8, x)]) + [z - 1.4, z + 1.4])
    R.append([-W, -W + 0.65, DRAWERS[1], DRAWERS[2]])
    R.append([W - 0.6, W, FLAGS[1], FLAGS[2]])
    R.append([W - 0.65, W, LOCKERS[1], LOCKERS[2]])
    # SHOP
    R.append([M_BENCH[0] - M_BHX, M_BENCH[0] + M_BHX, M_BENCH[1] - M_BHZ, M_BENCH[1] + M_BHZ])
    R.append([-W, -W + 0.45, PIGEON[0], PIGEON[1]])
    R.append([-W, -W + 0.4, TOOLS[0], TOOLS[1]])
    R.append([-PT - 0.55, -PT, SHELVES[0], SHELVES[1]])
    gx, gz = GANTRY
    for sx in (-1, 1): R.append([gx + sx * 1.4 - 0.25, gx + sx * 1.4 + 0.25, gz - 0.6, gz + 0.6])   # gantry A-frame feet
    R.append([gx - 0.55, gx + 0.55, gz - 0.45, gz + 0.45])                  # chassis stand
    for x0, x1, z0, z1 in M_CRATES: R.append([x0, x1, z0, z1])
    for x, z in DRUMS: R.append([x - 0.35, x + 0.35, z - 0.35, z + 0.35])
    R.append([M_MAST[0] - 0.2, M_MAST[0] + 0.2, M_MAST[1] - 0.2, M_MAST[1] + 0.2])
    R.append([-W, -W + 2.3, D - 1.95, D])                                   # stores crates in the front corner
    R.append([COIL[0] - 0.55, COIL[0] + 0.55, COIL[1] - 0.55, COIL[1] + 0.55])     # cable drum
    R.append([-W, -W + 0.45, TOOLS[0] + 0.2, TOOLS[1] - 0.2])
    # WATCH
    R.append([INST[0], INST[1], INST[2], INST[3]])
    R.append([S_POD[0] - S_DOCK_R, S_POD[0] + S_DOCK_R, S_POD[1] - S_DOCK_R, S_POD[1] + S_DOCK_R])   # the raised hover dock
    R.append([LOGS[0], LOGS[1], LOGS[2], LOGS[3]])
    R.append(list(S_CABS))
    R.append([CART[0] - 0.5, CART[0] + 0.5, CART[1] - 0.35, CART[1] + 0.35])
    for x, z in S_MASTS: R.append([x - 0.3, x + 0.3, z - 0.3, z + 0.3])
    return [[round(v, 3) for v in r] for r in R]

SPOTS = [  # [kind, x, z, rotY, clip, [minS, maxS]]   rotY = 0 faces +z (the doors), pi faces the window
    ["window", 1.4, -D + 1.1, math.pi, "Idle", [8, 16]],
    ["helm", HELM[0], HELM[1] + 1.05, math.pi, "Idle", [6, 12]],
    ["telegraph", TELES[1][0], TELES[1][1] + 1.0, math.pi, "Idle", [5, 10]],
    ["fleetStatus", PANEL_X[1] + 0.2, -D + 1.2, math.pi, "Idle", [6, 12]],
    ["tableEast", TABLE[0] + TABLE_R + 0.6, TABLE[1] + 0.4, -math.pi / 2, "Idle", [6, 12]],
    ["tableSouth", TABLE[0] + 1.3, TABLE[1] + TABLE_R + 0.5, math.pi, "Idle", [6, 12]],
    ["chartDesk", DESKS[0][0] + 0.3, DESKS[0][1] + DESK_HZ + 0.6, math.pi, "Idle", [5, 10]],
    ["rose", ROSE[0] + 0.9, ROSE[1] + 0.1, 0.0, "Idle", [4, 8]],
]
M_SPOTS = [["orders", -W + 1.1, (PIGEON[0] + PIGEON[1]) / 2, -math.pi / 2, "Idle", [5, 10]],   # at the work-order pigeonholes
           ["toolWall", -W + 1.05, (TOOLS[0] + TOOLS[1]) / 2, -math.pi / 2, "Idle", [4, 8]],
           ["gantry", GANTRY[0], GANTRY[1] + 1.2, math.pi, "Idle", [5, 10]],
           ["parts", -1.3, (SHELVES[0] + SHELVES[1]) / 2, math.pi / 2, "Idle", [4, 8]]]
S_SPOTS = [["survey", DOORS["sentinel"], D - 3.5, 0.0, "Idle", [6, 12]],                     # near the door, looking out
           ["logs", LOGS[0] - 1.45, (LOGS[2] + LOGS[3]) / 2, math.pi / 2, "Idle", [5, 10]],
           ["listen", 4.0, 6.0, -math.pi / 2, "Idle", [5, 10]]]
def rs(L): return [[k, round(x, 3), round(z, 3), round(r, 4), c, s] for k, x, z, r, c, s in L]
SPOTS, S_SPOTS, M_SPOTS = rs(SPOTS), rs(S_SPOTS), rs(M_SPOTS)
FLEET_PANELS = [[x, round(F + 1.55, 3), round(-D + 0.33, 3), 0.0, 1.0] for x in PANEL_X]
LAYOUT = {"W": W, "D": D, "F": F,
          "bench": {"x": round(bench_front[0], 3), "z": round(bench_front[1], 3), "n": list(bench_n), "topY": round(F + 0.9, 3), "size": [1.2, 0.6]},
          "workMark": [round(WORK[0], 3), round(WORK[1], 3), round(WORK[2], 4)],
          "pod": list(POD), "podMark": [POD[0], POD[1], 0.0], "mast": list(MAST),
          "spots": SPOTS, "walls": layout_walls(),
          "door": [DOORS["mechanic"], D], "doorIn": [P_DOORS["mechanic"][0] / 2 + P_DOORS["mechanic"][1] / 2, PZ - 1.0],   # the planner comes in through SHOP
          "doors": {"mechanic": [DOORS["mechanic"], D], "sentinel": [DOORS["sentinel"], D]},
          "doorways": {k: [round((a + b) / 2, 3), PZ, round(b - a, 3)] for k, (a, b) in P_DOORS.items()},   # in the planner wall: x, z, width
          "sweepAxis": list(TABLE), "tableR": TABLE_R, "fleetPanels": FLEET_PANELS, "radius": 0.42,
          "mechanic": {"bench": {"x": round(m_front[0], 3), "z": round(m_front[1], 3), "n": list(m_n), "topY": round(F + 0.9, 3), "size": [1.2, 0.6], "workIn": 0.14},
                       "workMark": [round(v, 4) for v in M_WORK], "podMark": M_POD, "mast": list(M_MAST), "door": [DOORS["mechanic"], D],
                       "spots": M_SPOTS, "radius": M_R},
          "sentinel": {"workMark": [round(v, 4) for v in S_WORK], "podMark": S_POD, "dockR": S_DOCK_R, "door": [DOORS["sentinel"], D],
                       "spots": S_SPOTS, "radius": S_R, "clearR": S_CLEAR},
          "instruments": INSTRUMENTS, "rooms": ROOMS}

# --- self-check per droid (its own radius): stand points clear of every blocked rectangle, reachable from outside its door, inside its
# own room. The planner must also reach both front rooms. Exceptions: a bench's own droid at its work mark; the sentinel over its dock.
def clear(x, z, r=0.42, skip=()):
    for i, (x0, x1, z0, z1) in enumerate(LAYOUT["walls"]):
        if i in skip: continue
        dx = max(x0 - x, 0, x - x1); dz = max(z0 - z, 0, z - z1)
        if dx * dx + dz * dz < r * r - 1e-6: return False
    return True
def rect_of(x0, z0): return [i for i, r in enumerate(LAYOUT["walls"]) if r[0] == round(x0, 3) and r[2] == round(z0, 3)][0]
P_BENCH = rect_of(BENCH[0] - BENCH_HX, BENCH[1] - BENCH_HZ); M_BENCH_R = rect_of(M_BENCH[0] - M_BHX, M_BENCH[1] - M_BHZ)
S_DOCK = rect_of(S_POD[0] - S_DOCK_R, S_POD[1] - S_DOCK_R); S_INST = rect_of(INST[0], INST[2])
def inside(p, R): return R[0] <= p[0] <= R[1] and R[2] <= p[1] <= R[3]
G = 0.1; nx, nz = int(2 * W / G), int(2 * (D + 1.5) / G)
def cell(i, j): return (-W + (i + 0.5) * G, -D + (j + 0.5) * G)
def flood(r, door_x, skip=()):
    free = [[clear(*cell(i, j), r=r, skip=skip) for j in range(nz)] for i in range(nx)]
    start = (int((door_x + W) / G), int((2 * D + 1.0) / G)); seen = {start}; st = [start]
    while st:
        i, j = st.pop()
        for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            q = (i + a, j + b)
            if 0 <= q[0] < nx and 0 <= q[1] < nz and q not in seen and free[q[0]][q[1]]: seen.add(q); st.append(q)
    return seen
def cellof(x, z): return (int((x + W) / G), int((z + D) / G))
FAIL = 0
def report(who, k, ok, msg=""):
    global FAIL
    FAIL += 0 if ok else 1
    print("CHECK", who, k, "ok" if ok else "FAIL " + msg)
seenP = flood(0.42, DOORS["mechanic"]); seenP2 = flood(0.42, DOORS["sentinel"])
for k, (x, z) in {"work": WORK[:2], "pod": POD, "doorIn": LAYOUT["doorIn"], **{s[0]: s[1:3] for s in SPOTS}}.items():
    c = clear(x, z, skip=(P_BENCH,) if k == "work" else ())
    rx = x - 0.06 if k == "work" else x
    report("planner", k, c and cellof(rx, z) in seenP and cellof(rx, z) in seenP2 and inside((x, z), ROOMS["planner"]), f"clear={c}")
for room in ("mechanic", "sentinel"):
    R = ROOMS[room]; report("planner", "reaches " + room, cellof((R[0] + R[1]) / 2, 2.0) in seenP)
seenM = flood(M_R, DOORS["mechanic"])
for k, (x, z) in {"work": M_WORK[:2], "pod": M_POD[:2], **{s[0]: s[1:3] for s in M_SPOTS}}.items():
    c = clear(x, z, r=M_R, skip=(M_BENCH_R,) if k == "work" else ())
    rx = x + 0.14 if k == "work" else x
    report("mechanic", k, c and cellof(rx, z) in seenM and inside((x, z), ROOMS["mechanic"]), f"clear={c}")
seenS = flood(S_R, DOORS["sentinel"], skip=(S_DOCK,))
for k, (x, z) in {"work": S_WORK[:2], "pod": S_POD[:2], **{s[0]: s[1:3] for s in S_SPOTS}}.items():
    sk = (S_DOCK,) + ((S_INST,) if k == "work" else ())
    c = clear(x, z, r=S_CLEAR if k in ("work", "pod") else S_R, skip=sk)
    report("sentinel", k, c and cellof(x, z) in seenS and inside((x, z), ROOMS["sentinel"]), f"clear={c}")
print("CHECKS FAILED", FAIL)

# ================= materials
M = {}
def mat(n, c, metal=0.0, rough=0.6, em=None, es=0.0, tex=None, alpha=None):
    m = bpy.data.materials.new(n); m.use_nodes = True; b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*c, 1); b.inputs["Metallic"].default_value = metal; b.inputs["Roughness"].default_value = rough
    if tex:
        t = m.node_tree.nodes.new("ShaderNodeTexImage"); t.image = tex if not isinstance(tex, str) else bpy.data.images.load(os.path.join(HERE, tex))
        m.node_tree.links.new(t.outputs[0], b.inputs["Base Color"])
    if em: b.inputs["Emission Color"].default_value = (*em, 1); b.inputs["Emission Strength"].default_value = es
    if alpha is not None: b.inputs["Alpha"].default_value = alpha; m.blend_method = "BLEND"
    M[n] = m; return m
# office floors, matte and dark so the droids read against them: one tile texture per room, drawn here (no file), sRGB 0..255.
# Each image is one UV repeat holding 2 x 2 tiles; FLOOR_UV is the repeat in metres (tiles of FLOOR_UV / 2).
def floor_tex(name, base, seam, vary, grain, n=64, seed=1):
    rnd = random.Random(seed); img = bpy.data.images.new(name, n, n); px = []; h = n // 2
    shade = [[rnd.uniform(-vary, vary) for _ in range(2)] for _ in range(2)]
    for j in range(n):
        for i in range(n):
            on_seam = (i % h == 0) or (j % h == 0)
            d = (-seam if on_seam else shade[j // h][i // h] + rnd.uniform(-grain, grain))
            px += [max(0, min(255, c + d)) / 255.0 for c in base] + [1.0]
    img.pixels = px; img.pack(); return img
FLOOR_UV = {"FloorPlanner": 1.6, "FloorShop": 2.0, "FloorWatch": 1.6}      # tiles 0.8 m (carpet) / 1.0 m (sealed concrete bays) / 0.8 m
mat("FloorPlanner", (1, 1, 1), 0.0, 0.9, tex=floor_tex("floor_planner", (32, 35, 47), 3, 0.8, 1.2, seed=1))   # navy-charcoal command carpet
mat("FloorShop", (1, 1, 1), 0.0, 0.88, tex=floor_tex("floor_shop", (35, 33, 31), 4, 1.0, 0.8, seed=2))       # dark sealed concrete, saw-cut seams
mat("FloorWatch", (1, 1, 1), 0.0, 0.9, tex=floor_tex("floor_watch", (31, 33, 36), 3, 0.6, 1.0, seed=3))      # dark matte charcoal tile
mat("Wall", (1, 1, 1), 0.5, 0.55, tex="panel.png")       # and their wall panels
mat("WallDark", (0.04, 0.05, 0.065), 0.6, 0.5)
mat("Pillar", (0.14, 0.17, 0.21), 0.7, 0.4)
mat("Partition", (0.30, 0.34, 0.40), 0.3, 0.6)
mat("Metal", (0.42, 0.45, 0.5), 0.9, 0.35)
mat("SteelLo", (0.035, 0.04, 0.05), 0.6, 0.5)
mat("Brass", (0.50, 0.34, 0.12), 0.95, 0.32)             # antique brass
mat("BrassDk", (0.28, 0.19, 0.08), 0.9, 0.45)
mat("Sky", (0.004, 0.008, 0.014), 0.0, 0.35, em=(0.035, 0.07, 0.13), es=1.0)   # the window: night sky over a black sea
mat("Sea", (0.003, 0.005, 0.009), 0.0, 0.35, em=(0.008, 0.016, 0.03), es=1.0)
mat("Horizon", (0.02, 0.04, 0.06), 0.0, 0.4, em=(0.12, 0.22, 0.32), es=1.0)
mat("Black", (0.01, 0.01, 0.012), 0.2, 0.6)
mat("LampR", (0.4, 0.03, 0.02), 0.0, 0.4, em=(1.0, 0.1, 0.05), es=6.0)
mat("LampG", (0.05, 0.3, 0.1), 0.0, 0.4, em=(0.25, 1.0, 0.35), es=5.0)
mat("LampA", (0.4, 0.25, 0.02), 0.0, 0.4, em=(1.0, 0.55, 0.08), es=5.0)
mat("Lamp", (0.9, 0.85, 0.7), 0.0, 0.4, em=(1.0, 0.82, 0.55), es=6.0)
mat("SignText", (0.5, 0.35, 0.1), 0.6, 0.4, em=(1.0, 0.62, 0.22), es=4.0)
mat("Dial", (0.75, 0.7, 0.58), 0.0, 0.5, em=(0.95, 0.85, 0.62), es=0.9)
mat("Red", (0.55, 0.05, 0.03), 0.2, 0.45)
mat("Hazard", (0.85, 0.58, 0.06), 0.1, 0.5)
mat("Rug", (0.16, 0.035, 0.03), 0.0, 0.95)               # deep red deck rugs
mat("Navy", (0.03, 0.05, 0.12), 0.0, 0.9)                # rug borders, flag cloth
mat("Chart", (0.42, 0.38, 0.28), 0.0, 0.85, em=(0.5, 0.42, 0.25), es=0.25)
mat("PlotGlass", (0.01, 0.03, 0.035), 0.0, 0.1, em=(0.1, 0.55, 0.5), es=1.2)
mat("PlotLine", (0.05, 0.4, 0.35), 0.0, 0.3, em=(0.3, 1.0, 0.85), es=3.0)
mat("Cable", (0.02, 0.02, 0.022), 0.1, 0.7)
mat("RoomTint", (0.02, 0.02, 0.02), 0.0, 0.4, em=(1, 1, 1), es=2.0)
mat("Seat0", (0.02, 0.02, 0.021), 0.0, 0.4, em=(1, 1, 1), es=2.0)
for i in range(4):   # one per surrounding fleet; distinct values so the web optimiser does not merge them
    mat(f"FleetPanel{i}", (0.02, 0.02, 0.025 + i * 0.001), 0.0, 0.4, em=(1, 1, 1), es=1.5)
mat("SentinelTint", (0.02, 0.019, 0.02), 0.0, 0.4, em=(1.0, 0.19, 0.19), es=2.0)   # page: #ff3030
mat("MechanicTint", (0.019, 0.02, 0.02), 0.0, 0.4, em=(0.24, 1.0, 0.39), es=2.0)   # page: #3cff64
for i in range(8):   # the sentinel's instruments: screens 0..3, gauge faces 4..7; distinct values so they are not merged
    mat(f"Instrument{i}", (0.02, 0.022 + i * 0.001, 0.02), 0.0, 0.4, em=(0.3, 0.9, 0.6), es=1.5)
mat("Glass", (0.35, 0.55, 0.7), 0.2, 0.05, alpha=0.22)
mat("Holo", (0.0, 0.0, 0.0), 0.0, 0.3, em=(1, 1, 1), es=2.0, alpha=0.35)

# ================= helpers (room4 style; all coordinates are three.js x, y, z)
GROUP = "Base"; OBJ = {}
BEV_MIN = 0.02   # bevels under 2 cm are invisible from the page camera; skip them to keep the shipped json small
FONT = os.path.expanduser("~/.local/share/fonts/DejaVuSans-Bold.ttf")
def link(bm, name, m, bev=0.0):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o); o.data.materials.append(M[m])
    if bev >= BEV_MIN: md = o.modifiers.new("b", "BEVEL"); md.width = bev; md.segments = 1; md.limit_method = "ANGLE"
    OBJ.setdefault(GROUP, []).append(o); return o
DECAL = {"top": Vector((0, 0, 1)), "front": Vector((0, -1, 0)), "+x": Vector((1, 0, 0)), "-x": Vector((-1, 0, 0))}   # B(..., only=): keep one face
def B(name, x0, x1, y0, y1, z0, z1, m, bev=0.0, uv=None, only=None):
    x0, x1 = min(x0, x1), max(x0, x1); z0, z1 = min(z0, z1), max(z0, z1)
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.transform(bm, matrix=Matrix.Translation(((x0 + x1) / 2, -(z0 + z1) / 2, (y0 + y1) / 2)) @ Matrix.Diagonal((x1 - x0, z1 - z0, y1 - y0, 1)), verts=bm.verts)
    if only:
        bm.normal_update(); bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.normal.dot(DECAL[only]) < 0.99], context="FACES")
    if uv:
        lay = bm.loops.layers.uv.new()
        for f in bm.faces:
            n = f.normal; ax = max(range(3), key=lambda i: abs(n[i]))
            for l in f.loops:
                c = l.vert.co; u, v = [(c.y, c.z), (c.x, c.z), (c.x, c.y)][ax]; l[lay].uv = (u / uv, v / uv)
    return link(bm, name, m, bev)
def C(name, p0, p1, r, m, seg=12, r2=None):
    p0 = Vector((p0[0], -p0[2], p0[1])); p1 = Vector((p1[0], -p1[2], p1[1])); bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r if r2 is None else r2, depth=(p1 - p0).length)
    q = Vector((0, 0, 1)).rotation_difference((p1 - p0).normalized())
    bmesh.ops.transform(bm, matrix=Matrix.Translation((p0 + p1) / 2) @ q.to_matrix().to_4x4(), verts=bm.verts)
    ax = (p1 - p0).normalized(); bm.normal_update()
    for f in bm.faces: f.smooth = abs(f.normal.dot(ax)) < 0.9   # round sides, flat caps: fewer split vertices on export
    return link(bm, name, m)
def S(name, x, y, z, r, m, sub=1):
    bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=r)
    bmesh.ops.transform(bm, matrix=Matrix.Translation((x, -z, y)), verts=bm.verts)
    for f in bm.faces: f.smooth = True
    return link(bm, name, m)
def ring(name, x, z, r0, r1, y, m, seg=40, a0=0.0, a1=2 * math.pi):
    """flat floor annulus (or an arc of one, a0..a1 measured from +x toward +z)"""
    bm = bmesh.new(); vs = []; full = abs(a1 - a0 - 2 * math.pi) < 1e-6; n = seg if full else seg + 1
    for i in range(n):
        a = a0 + (a1 - a0) * i / seg; vs.append((bm.verts.new((x + r0 * math.cos(a), -(z + r0 * math.sin(a)), y)), bm.verts.new((x + r1 * math.cos(a), -(z + r1 * math.sin(a)), y))))
    for i in range(seg):
        a, b = vs[i], vs[(i + 1) % n]; f = bm.faces.new((a[0], b[0], b[1], a[1])); f.normal_update()
        if f.normal.z < 0: f.normal_flip()
    return link(bm, name, m)
def H(name, pts, m):
    """convex hull of three.js points: wedges, gussets, raked slabs"""
    bm = bmesh.new(); vs = [bm.verts.new((p[0], -p[2], p[1])) for p in pts]
    r = bmesh.ops.convex_hull(bm, input=vs); bmesh.ops.delete(bm, geom=[g for g in r["geom_interior"] if isinstance(g, bmesh.types.BMVert)], context="VERTS")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces); return link(bm, name, m)
def flat(name, pts, y, m):
    """a flat floor decal polygon (three.js x, z points)"""
    bm = bmesh.new(); f = bm.faces.new([bm.verts.new((p[0], -p[1], y)) for p in pts]); f.normal_update()
    if f.normal.z < 0: f.normal_flip()
    return link(bm, name, m)
def wheel_ring(name, cx, cy, cz, r0, r1, d, m, seg=24, axis="z", a0=0.0, a1=2 * math.pi):
    """an annulus standing in the x-y plane (facing +z; axis="x": in the y-z plane), d thick: helm rim, bezels, lifebuoys"""
    bm = bmesh.new(); L = []; full = abs(a1 - a0 - 2 * math.pi) < 1e-6; n = seg if full else seg + 1
    for i in range(n):
        a = a0 + (a1 - a0) * i / seg; c, s = math.cos(a), math.sin(a)
        if axis == "x": L.append([bm.verts.new((cx + zz, -(cz + r * c), cy + r * s)) for r in (r0, r1) for zz in (-d / 2, d / 2)])
        else: L.append([bm.verts.new((cx + r * c, -(cz + zz), cy + r * s)) for r in (r0, r1) for zz in (-d / 2, d / 2)])
    for i in range(seg):
        a, b = L[i], L[(i + 1) % n]
        for j, q in enumerate(((a[1], b[1], b[3], a[3]), (a[0], a[2], b[2], b[0]), (a[0], b[0], b[1], a[1]), (a[2], a[3], b[3], b[2]))): bm.faces.new(q).smooth = j < 2
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces); return link(bm, name, m)
def T(name, text, x, y, z, size, m, align="LEFT", face="+z"):
    """flat text, baseline at x, y, z, facing +z (or +x / -x)"""
    cu = bpy.data.curves.new(name, "FONT"); cu.body = text; cu.size = size; cu.align_x = align; cu.resolution_u = 1
    if os.path.exists(FONT): cu.font = bpy.data.fonts.load(FONT, check_existing=True)
    ob = bpy.data.objects.new(name + "_c", cu); bpy.context.scene.collection.objects.link(ob)
    dg = bpy.context.evaluated_depsgraph_get(); me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg)); bpy.data.objects.remove(ob)
    bm = bmesh.new(); bm.from_mesh(me); bpy.data.meshes.remove(me)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    rz = {"+z": 0.0, "+x": math.pi / 2, "-x": -math.pi / 2}[face]
    bmesh.ops.transform(bm, matrix=Matrix.Translation((x, -z, y)) @ Matrix.Rotation(rz, 4, "Z") @ Matrix.Rotation(math.pi / 2, 4, "X"), verts=bm.verts)
    return link(bm, name, m)

# ================= shell: exactly the crew room's (room4.py), the back wall opened for the window, the front wall with two doors
B("floor", -W - 0.35, W + 0.35, 0, F, -D - 0.35, D + 0.35, "FloorPlanner", uv=FLOOR_UV["FloorPlanner"])
for sx in (-1, 1):
    B(f"wall{sx}", sx * W, sx * (W + 0.35), 0, 1.9 + F, -D - 0.35, D + 0.35, "Wall", uv=1.2)
    B(f"trim{sx}", sx * (W - 0.02), sx * (W + 0.37), 1.9 + F, 1.96 + F, -D - 0.35, D + 0.35, "RoomTint")
    C(f"conduit{sx}", (sx * (W - 0.08), 1.8 + F, -D), (sx * (W - 0.08), 1.8 + F, D), 0.045, "Metal", 8)
    C(f"conduit2{sx}", (sx * (W - 0.08), 1.68 + F, -D), (sx * (W - 0.08), 1.68 + F, D), 0.03, "BrassDk", 8)
    B(f"base_strip{sx}", sx * (W - 0.03), sx * W, F, F + 0.06, -D, D, "RoomTint")
    for k in range(5):   # junction boxes on the conduit with drops to the deck
        z = -D + 4.0 + k * (2 * D - 8.0) / 4
        B(f"jbox{sx}{k}", sx * (W - 0.24), sx * W, F + 1.5, F + 1.86, z - 0.2, z + 0.2, "Pillar")
        B(f"jbox_lid{sx}{k}", sx * (W - 0.245), sx * (W - 0.24), F + 1.55, F + 1.81, z - 0.15, z + 0.15, "Hazard" if k % 2 else "SteelLo", only="-x" if sx > 0 else "+x")
        C(f"jdrop{sx}{k}", (sx * (W - 0.1), F + 1.5, z), (sx * (W - 0.1), F + 0.06, z), 0.022, "BrassDk", 6)
B("wall_back_low", -W - 0.35, W + 0.35, 0, F + WIN_Y0, -D - 0.35, -D, "Wall", uv=1.2)
for sx in (-1, 1): B(f"wall_back{sx}", sx * WIN_X, sx * (W + 0.35), F + WIN_Y0, 2.7 + F, -D - 0.35, -D, "Wall", uv=1.2)
B("wall_back_head", -WIN_X, WIN_X, F + WIN_Y1, 2.7 + F, -D - 0.35, -D, "Wall", uv=1.2)
B("trim_back", -W - 0.37, W + 0.37, 2.7 + F, 2.76 + F, -D - 0.37, -D + 0.02, "RoomTint")
# the front wall, a door into each front room (their thresholds in the room's own colour)
dxs = sorted([DOORS["mechanic"] - DOOR_HW, DOORS["mechanic"] + DOOR_HW, DOORS["sentinel"] - DOOR_HW, DOORS["sentinel"] + DOOR_HW])
for k, (a, b) in enumerate(((-W - 0.35, dxs[0]), (dxs[1], dxs[2]), (dxs[3], W + 0.35))):
    B(f"wall_front{k}", a, b, 0, 0.9 + F, D, D + 0.35, "Wall", uv=1.2)
    B(f"trim_front{k}", a - (0.02 if k == 0 else 0), b + (0.02 if k == 2 else 0), 0.9 + F, 0.96 + F, D - 0.02, D + 0.37, "RoomTint")
for room, tint in (("mechanic", "MechanicTint"), ("sentinel", "SentinelTint")):
    dc = DOORS[room]
    for sx in (-1, 1):
        x = dc + sx * DOOR_HW
        B(f"door_post{room}{sx}", x - 0.15, x + 0.15, 0, 1.25 + F, D - 0.05, D + 0.4, "Pillar")
        B(f"door_cap{room}{sx}", x - 0.18, x + 0.18, 1.25 + F, 1.31 + F, D - 0.08, D + 0.43, "Brass")
        B(f"door_strip{room}{sx}", x - 0.03, x + 0.03, 0.25 + F, 1.1 + F, D - 0.07, D - 0.05, tint, only="front")
    for k in range(9):
        x0 = dc - DOOR_HW + k * 0.36; B(f"door_haz{room}{k}", x0, x0 + 0.18, F, F + 0.006, D - 0.6, D, "Hazard", only="top")
for sx in (-1, 1): C(f"ext{sx}", (sx * (W - 0.15), F + 0.6, D - 2.4), (sx * (W - 0.15), F + 1.05, D - 2.4), 0.08, "Red", 10)

# ================= the planner wall along z = 0: crew-office glass (sill, glass to 1.25 m, rail), a doorway into each front room;
# the centre partition between SHOP and WATCH: solid, 1.9 m like the side walls, capped half in each room's colour
pd = sorted(P_DOORS["mechanic"] + P_DOORS["sentinel"])
for k, (a, b) in enumerate(((-W, pd[0]), (pd[1], pd[2]), (pd[3], W))):
    B(f"pw_g{k}", a, b, F + 0.12, F + 1.25, PZ - 0.03, PZ + 0.03, "Glass")
    B(f"pw_sill{k}", a, b, F, F + 0.12, PZ - PT, PZ + PT, "Partition")
    B(f"pw_rail{k}", a, b, F + 1.25, F + 1.3, PZ - PT, PZ + PT, "RoomTint")
    for x in [a + 0.06 if k == 0 else a, b - 0.06 if k == 2 else b] + [a + (b - a) * q / 4 for q in (1, 2, 3) if b - a > 6]:
        B(f"pw_post{k}{x:.1f}", x - 0.07, x + 0.07, F, F + 1.38, PZ - 0.12, PZ + 0.12, "Pillar")
for room, tint in (("mechanic", "MechanicTint"), ("sentinel", "SentinelTint")):
    a, b = P_DOORS[room]
    B(f"pw_thresh{room}", a, b, F, F + 0.007, PZ - 0.12, PZ + 0.12, tint, only="top")
    for x in (a, b): B(f"pw_postcap{room}{x:.1f}", x - 0.09, x + 0.09, F + 1.38, F + 1.43, PZ - 0.14, PZ + 0.14, tint)
B("cp_wall", -PT, PT, F, F + 1.9, PZ + PT, D, "Partition")
B("cp_cap_m", -PT - 0.01, 0, F + 1.9, F + 1.95, PZ + PT, D, "MechanicTint")
B("cp_cap_s", 0, PT + 0.01, F + 1.9, F + 1.95, PZ + PT, D, "SentinelTint")
B("cp_head", -0.2, 0.2, F, F + 1.95, D - 0.1, D + 0.05, "Pillar")
for sx, tint in ((-1, "MechanicTint"), (1, "SentinelTint")): B(f"cp_base{sx}", sorted([sx * PT, sx * (PT + 0.03)])[0], sorted([sx * PT, sx * (PT + 0.03)])[1], F, F + 0.06, PZ + PT, D, tint)

# ================= deck: the watch plating by the window, rugs, compass rose, runners in from each doorway
B("watch_edge", -W, W, F, F + 0.012, WATCH_Z - 0.05, WATCH_Z + 0.05, "Brass", only="top")
for k in range(-13, 14, 2): B(f"watch_stud{k}", k - 0.05, k + 0.05, F + 0.012, F + 0.02, WATCH_Z - 0.04, WATCH_Z + 0.04, "BrassDk", only="top")
def rug(name, x0, x1, z0, z1, bw=0.18):
    B(name, x0, x1, F, F + 0.008, z0, z1, "Rug", only="top")
    for k, (a, b, c, d) in enumerate(((x0, x1, z0, z0 + bw), (x0, x1, z1 - bw, z1), (x0, x0 + bw, z0, z1), (x1 - bw, x1, z0, z1))):
        B(f"{name}_b{k}", a, b, F + 0.008, F + 0.011, c, d, "Navy", only="top")
    for k, (a, b, c, d) in enumerate(((x0 + bw + 0.1, x1 - bw - 0.1, z0 + bw + 0.1, z0 + bw + 0.14), (x0 + bw + 0.1, x1 - bw - 0.1, z1 - bw - 0.14, z1 - bw - 0.1),
                                      (x0 + bw + 0.1, x0 + bw + 0.14, z0 + bw + 0.1, z1 - bw - 0.1), (x1 - bw - 0.14, x1 - bw - 0.1, z0 + bw + 0.1, z1 - bw - 0.1))):
        B(f"{name}_l{k}", a, b, F + 0.008, F + 0.012, c, d, "Brass", only="top")
rug("rug_table", TABLE[0] - 4.6, TABLE[0] + 4.6, TABLE[1] - 4.3, TABLE[1] + 4.3)
for k, (x, z) in enumerate(DESKS): rug(f"rug_desk{k}", x - 1.9, x + 2.0, z - 0.9, z + 2.1, 0.14)
rx, rz = ROSE
ring("rose_o", rx, rz, ROSE_R - 0.1, ROSE_R, F + 0.006, "Brass", 40)
ring("rose_t", rx, rz, ROSE_R - 0.42, ROSE_R - 0.37, F + 0.006, "RoomTint", 32)
for k in range(8):
    a = k * math.pi / 4; L_ = (ROSE_R - 0.12) if k % 2 == 0 else (ROSE_R - 0.6); wd = 0.18 if k % 2 == 0 else 0.11
    c, s_ = math.cos(a), math.sin(a); pc, ps = -s_, c
    flat(f"rose_pt{k}", [(rx + L_ * c, rz + L_ * s_), (rx + wd * pc, rz + wd * ps), (rx - wd * pc, rz - wd * ps)], F + 0.008 + 0.001 * (k % 2 == 0), "Brass" if k % 2 == 0 else "BrassDk")
C("rose_hub", (rx, F + 0.004, rz), (rx, F + 0.014, rz), 0.14, "Seat0", 12)
for room in ("mechanic", "sentinel"):   # dashed lead lines from each doorway toward the table
    a, b = P_DOORS[room]; xc = (a + b) / 2
    for k in range(3): B(f"lead{room}{k}", xc - 0.03, xc + 0.03, F + 0.004, F + 0.007, -1.0 - k * 1.3 - 0.5, -1.0 - k * 1.3, "RoomTint", only="top")

# ================= the window band: dark glass leaning out at the head, frame, far ships, running lights
def on_glass(t, inset=0.0):
    """point on the glass plane at height fraction t (0 sill, 1 head): (y, z)"""
    return F + WIN_Y0 + t * (WIN_Y1 - WIN_Y0), -D - 0.05 - t * 0.25 + inset
y0g, z0g = on_glass(0); y1g, z1g = on_glass(1)
HOR = 0.4; yhg, zhg = on_glass(HOR)
for nm, (ya, za, yb, zb) in (("Sea", (y0g, z0g, yhg, zhg)), ("Sky", (yhg, zhg, y1g, z1g))):
    H(f"glass_{nm}", [(-WIN_X, ya, za), (WIN_X, ya, za), (-WIN_X, yb, zb), (WIN_X, yb, zb),
                     (-WIN_X, ya, za - 0.02), (WIN_X, ya, za - 0.02), (-WIN_X, yb, zb - 0.02), (WIN_X, yb, zb - 0.02)], nm)
ya, za = on_glass(HOR - 0.012, 0.004); yb, zb = on_glass(HOR + 0.012, 0.004)
H("horizon", [(-WIN_X, ya, za), (WIN_X, ya, za), (-WIN_X, yb, zb), (WIN_X, yb, zb), (-WIN_X, ya, za - 0.004), (WIN_X, yb, zb - 0.004)], "Horizon")
for j, (xc, w, h) in enumerate(((-4.0, 2.4, 0.16), (0.8, 3.2, 0.22), (4.4, 1.5, 0.12))):
    ya, za = on_glass(HOR - 0.03, 0.012); yb, zb = on_glass(HOR - 0.03 + h / (WIN_Y1 - WIN_Y0), 0.012)
    H(f"far{j}", [(xc - w / 2, ya, za), (xc + w / 2, ya, za), (xc - w / 2 + 0.25, yb, zb), (xc + w / 2 - 0.4, yb, zb),
                  (xc - w / 2, ya, za - 0.005), (xc + w / 2, ya, za - 0.005)], "Black")
    yc, zc = on_glass(HOR - 0.03 + (h + 0.12) / (WIN_Y1 - WIN_Y0), 0.012)
    H(f"far_tower{j}", [(xc - 0.12, yb, zb), (xc + 0.12, yb, zb), (xc - 0.06, yc, zc), (xc + 0.06, yc, zc), (xc, yb, zb - 0.005)], "Black")
    ym, zm = on_glass(HOR - 0.03 + 0.5 * h / (WIN_Y1 - WIN_Y0), 0.02)
    for q, (dx, mm) in enumerate(((-w / 2 + 0.1, "LampR"), (w / 2 - 0.15, "LampG"), (0.0, "Lamp"))):
        yy, zz = (yc, zc + 0.01) if q == 2 else (ym, zm)
        B(f"runlt{j}{q}", xc + dx - 0.04, xc + dx + 0.04, yy - 0.04, yy + 0.04, zz, zz + 0.02, mm, only="front")
for k, (x, t, mm) in enumerate(((-5.4, 0.47, "Lamp"), (-1.9, 0.43, "LampR"), (3.0, 0.46, "Lamp"), (-4.6, 0.85, "Lamp"), (2.4, 0.9, "Lamp"), (5.6, 0.75, "Lamp"))):
    yy, zz = on_glass(t, 0.02); B(f"star{k}", x - 0.035, x + 0.035, yy - 0.035, yy + 0.035, zz, zz + 0.02, mm, only="front")
B("win_sill", -WIN_X - 0.1, WIN_X + 0.1, F + WIN_Y0 - 0.1, F + WIN_Y0 + 0.05, -D - 0.2, -D + 0.08, "Pillar")
B("win_head", -WIN_X - 0.1, WIN_X + 0.1, F + WIN_Y1 - 0.08, F + WIN_Y1 + 0.06, -D - 0.35, -D + 0.08, "Pillar")
NM = 7
for i in range(NM + 1):
    x = -WIN_X + i * (2 * WIN_X / NM); hw = 0.12 if i in (0, NM) else 0.07
    H(f"mull{i}", [(x - hw, y0g, -D + 0.06), (x + hw, y0g, -D + 0.06), (x - hw, y0g, z0g - 0.03), (x + hw, y0g, z0g - 0.03),
                   (x - hw, y1g, -D + 0.06), (x + hw, y1g, -D + 0.06), (x - hw, y1g, z1g - 0.03), (x + hw, y1g, z1g - 0.03)], "Pillar")
    for k in (0, 2):
        t = 0.15 + k * 0.33; yy, zz = on_glass(t, 0.09 + 0.2 * t)
        B(f"mrivet{i}{k}", x - 0.03, x + 0.03, yy - 0.03, yy + 0.03, zz, zz + 0.03, "BrassDk", only="front")
# the window ledge: a long low console under the glass, brass handrail on stanchions, small instruments
B("ledge", -WIN_X, WIN_X, 0, F + 0.95, -D, -D + 0.42, "Pillar")
B("ledge_top", -WIN_X - 0.03, WIN_X + 0.03, F + 0.95, F + 0.99, -D - 0.02, -D + 0.46, "Metal")
B("ledge_kick", -WIN_X, WIN_X, F, F + 0.12, -D + 0.42, -D + 0.44, "RoomTint", only="front")
for i in range(-5, 6): B(f"ledge_vent{i}", i * 1.1 - 0.32, i * 1.1 + 0.32, F + 0.35, F + 0.6, -D + 0.42, -D + 0.435, "SteelLo", only="front")
for i in range(-3, 4): C(f"stanchion{i}", (i * 2.0, F + 0.99, -D + 0.36), (i * 2.0, F + 1.18, -D + 0.36), 0.025, "Brass", 6)
C("handrail", (-WIN_X + 0.1, F + 1.18, -D + 0.36), (WIN_X - 0.1, F + 1.18, -D + 0.36), 0.035, "Brass", 8)
for k, x in enumerate((-5.0, -2.9, 0.4, 3.0, 5.2)):
    B(f"ledge_inst{k}", x - 0.3, x + 0.3, F + 0.99, F + 1.1, -D + 0.05, -D + 0.3, "SteelLo")
    B(f"ledge_inst_scr{k}", x - 0.24, x + 0.24, F + 1.1, F + 1.105, -D + 0.08, -D + 0.27, "PlotGlass", only="top")
C("bell_post", (-5.9, F + 0.99, -D + 0.12), (-5.9, F + 1.8, -D + 0.12), 0.03, "BrassDk", 6)
C("bell_arm", (-5.9, F + 1.8, -D + 0.12), (-5.9, F + 1.8, -D + 0.42), 0.025, "BrassDk", 6)
C("bell", (-5.9, F + 1.45, -D + 0.42), (-5.9, F + 1.77, -D + 0.42), 0.16, "Brass", 12, r2=0.07)

# FLAG-1 / FLEET COMMAND: the crew rooms' sign box above the back wall, on its struts, in brass and amber
B("sign_box", -3.2, 3.2, 2.85 + F, 3.85 + F, -D - 0.1, -D + 0.25, "SteelLo")
B("sign_rim", -3.28, 3.28, 2.8 + F, 2.85 + F, -D - 0.1, -D + 0.3, "RoomTint")
B("sign_rim_top", -3.28, 3.28, 3.85 + F, 3.9 + F, -D - 0.1, -D + 0.3, "RoomTint")
for sx in (-1, 1):
    B(f"sign_strut{sx}", sx * 2.6 - 0.06, sx * 2.6 + 0.06, 2.6 + F, 2.85 + F, -D - 0.05, -D + 0.1, "Metal")
    B(f"sign_side{sx}", sx * 3.2, sx * 3.28, 2.85 + F, 3.85 + F, -D - 0.1, -D + 0.3, "Brass")
T("sign_flag", "FLAG-1", -2.95, F + 3.25, -D + 0.255, 0.56, "SignText")
T("sign_fleet", "FLEET COMMAND", -2.92, F + 2.97, -D + 0.255, 0.21, "SignText")
B("sign_rule", -2.95, 2.95, F + 3.2, F + 3.215, -D + 0.25, -D + 0.26, "BrassDk", only="front")
for k in range(3): S(f"sign_led{k}", 2.4 + k * 0.25, F + 3.6, -D + 0.27, 0.06, "Seat0" if k == 0 else "LampG", 0)

# ================= FLEET STATUS: four big panels on the back wall, one per surrounding fleet
ROMAN = ["I", "II", "III", "IV"]
for i, x in enumerate(PANEL_X):
    B(f"fp_cab{i}", x - PANEL_HW, x + PANEL_HW, 0, F + 2.5, -D, -D + 0.3, "Pillar")
    B(f"fp_bez{i}", x - PANEL_HW + 0.08, x + PANEL_HW - 0.08, F + 0.78, F + 2.36, -D + 0.3, -D + 0.32, "Brass", only="front")
    B(f"fp_scr{i}", x - PANEL_HW + 0.16, x + PANEL_HW - 0.16, F + 0.86, F + 2.28, -D + 0.32, -D + 0.33, f"FleetPanel{i}", only="front")
    for k in range(1, 4):   # a display grid over the lit screen
        yy = F + 0.86 + k * 0.355; B(f"fp_gh{i}{k}", x - PANEL_HW + 0.16, x + PANEL_HW - 0.16, yy - 0.012, yy + 0.012, -D + 0.33, -D + 0.335, "SteelLo", only="front")
    for k in range(1, 5):
        xx = x - PANEL_HW + 0.16 + k * (2 * PANEL_HW - 0.32) / 5; B(f"fp_gv{i}{k}", xx - 0.012, xx + 0.012, F + 0.86, F + 2.28, -D + 0.33, -D + 0.335, "SteelLo", only="front")
    # the fleet's ship: a hull outline in the middle of its panel
    H(f"fp_hull{i}", [(x - 0.9, F + 1.45, -D + 0.34), (x + 0.75, F + 1.45, -D + 0.34), (x + 1.0, F + 1.62, -D + 0.34), (x - 1.0, F + 1.62, -D + 0.34), (x - 0.9, F + 1.45, -D + 0.335), (x + 1.0, F + 1.62, -D + 0.335)], "Black")
    H(f"fp_tower{i}", [(x - 0.2, F + 1.62, -D + 0.34), (x + 0.15, F + 1.62, -D + 0.34), (x - 0.1, F + 1.85, -D + 0.34), (x + 0.05, F + 1.85, -D + 0.34), (x, F + 1.62, -D + 0.335)], "Black")
    B(f"fp_plate{i}", x - 0.9, x + 0.9, F + 0.32, F + 0.68, -D + 0.3, -D + 0.33, "SteelLo")
    T(f"fp_label{i}", ROMAN[i], x, F + 0.4, -D + 0.335, 0.26, "SignText", "CENTER")
    for k in range(5): B(f"fp_lamp{i}{k}", x + 1.0 + (k % 2) * 0.2, x + 1.12 + (k % 2) * 0.2, F + 0.36 + (k // 2) * 0.12, F + 0.44 + (k // 2) * 0.12, -D + 0.3, -D + 0.33, ["LampG", "LampA", "LampG", "LampR", "LampG"][(k + i) % 5], only="front")
    B(f"fp_cap{i}", x - PANEL_HW - 0.03, x + PANEL_HW + 0.03, F + 2.5, F + 2.56, -D, -D + 0.33, "RoomTint")
    B(f"fp_kick{i}", x - PANEL_HW, x + PANEL_HW, F, F + 0.1, -D + 0.3, -D + 0.32, f"FleetPanel{i}", only="front")

# ================= the helm and twin telegraphs at the window
hx, hz = HELM
B("helm_foot", hx - 0.38, hx + 0.38, F, F + 0.08, hz - 0.33, hz + 0.28, "Pillar")
H("helm_ped", [(hx - 0.25, F + 0.08, hz - 0.25), (hx + 0.25, F + 0.08, hz - 0.25), (hx - 0.25, F + 0.08, hz + 0.2), (hx + 0.25, F + 0.08, hz + 0.2),
               (hx - 0.17, F + 1.05, hz - 0.2), (hx + 0.17, F + 1.05, hz - 0.2), (hx - 0.17, F + 1.05, hz + 0.08), (hx + 0.17, F + 1.05, hz + 0.08)], "WallDark")
B("helm_band", hx - 0.26, hx + 0.26, F + 0.3, F + 0.36, hz - 0.26, hz + 0.21, "Brass")
C("helm_binnacle", (hx, F + 1.05, hz - 0.06), (hx, F + 1.2, hz - 0.06), 0.2, "Brass", 14, r2=0.16)
C("helm_compass", (hx, F + 1.2, hz - 0.06), (hx, F + 1.27, hz - 0.06), 0.15, "PlotGlass", 14, r2=0.08)
hy = F + 1.1; wz = hz + 0.2
C("helm_axle", (hx, hy, hz + 0.05), (hx, hy, wz + 0.08), 0.04, "Brass", 8)
wheel_ring("helm_rim", hx, hy, wz, 0.56, 0.64, 0.06, "Brass", 28)
C("helm_hub", (hx, hy, wz - 0.05), (hx, hy, wz + 0.05), 0.09, "Brass", 12)
for k in range(8):
    a = k * math.pi / 4; c, s = math.cos(a), math.sin(a)
    C(f"helm_spoke{k}", (hx + 0.08 * c, hy + 0.08 * s, wz), (hx + 0.8 * c, hy + 0.8 * s, wz), 0.025, "Brass", 5, r2=0.035)
    S(f"helm_knob{k}", hx + 0.81 * c, hy + 0.81 * s, wz, 0.045, "Brass", 0)
for j, (tx, tz) in enumerate(TELES):
    C(f"tele_foot{j}", (tx, F, tz), (tx, F + 0.08, tz), 0.32, "Pillar", 14)
    C(f"tele_ped{j}", (tx, F + 0.08, tz), (tx, F + 0.95, tz), 0.13, "BrassDk", 12, r2=0.1)
    ty = F + 1.25
    C(f"tele_drum{j}", (tx, ty, tz - 0.12), (tx, ty, tz + 0.12), 0.32, "Brass", 20)
    C(f"tele_dial{j}", (tx, ty, tz + 0.12), (tx, ty, tz + 0.13), 0.26, "Dial", 20)
    wheel_ring(f"tele_bezel{j}", tx, ty, tz + 0.13, 0.26, 0.33, 0.03, "BrassDk", 20)
    for k in range(9):
        a = math.pi * (0.1 + 0.8 * k / 8); c, s = math.cos(a), math.sin(a)
        B(f"tele_tick{j}{k}", tx + 0.2 * c - 0.012, tx + 0.2 * c + 0.012, ty + 0.2 * s - 0.012, ty + 0.2 * s + 0.012, tz + 0.13, tz + 0.14, "Black", only="front")
    B(f"tele_stop{j}", tx - 0.018, tx + 0.018, ty + 0.12, ty + 0.25, tz + 0.13, tz + 0.142, "Red", only="front")
    C(f"tele_ptr{j}", (tx, ty, tz + 0.145), (tx + (0.1 if j else -0.12), ty + 0.2, tz + 0.145), 0.012, "Red", 6)
    C(f"tele_lever{j}", (tx + 0.3, ty - 0.05, tz), (tx + 0.42, ty + 0.38, tz), 0.025, "Brass", 6)
    S(f"tele_knob{j}", tx + 0.43, ty + 0.4, tz, 0.055, "Black", 0)
    S(f"tele_cap{j}", tx, ty + 0.33, tz, 0.07, "Brass", 1)

# ================= the war table: big, round, lit from inside, throws light up; the sweep arm is its own group
px_, pz_ = TABLE; R = TABLE_R
C("table_foot", (px_, F, pz_), (px_, F + 0.12, pz_), 1.45, "Pillar", 24)
C("table_ped", (px_, F + 0.12, pz_), (px_, F + 0.8, pz_), 1.05, "WallDark", 20, r2=1.5)
C("table_rim", (px_, F + 0.8, pz_), (px_, F + 0.92, pz_), R, "Brass", 40)
C("table_glass", (px_, F + 0.92, pz_), (px_, F + 0.925, pz_), R - 0.12, "PlotGlass", 40)
for k, r in enumerate((0.6, 1.15, 1.7)): ring(f"table_ring{k}", px_, pz_, r - 0.015, r + 0.015, F + 0.927, "PlotLine", 32)
B("table_cross_x", px_ - R + 0.15, px_ + R - 0.15, F + 0.926, F + 0.928, pz_ - 0.01, pz_ + 0.01, "PlotLine", only="top")
B("table_cross_z", px_ - 0.01, px_ + 0.01, F + 0.926, F + 0.928, pz_ - R + 0.15, pz_ + R - 0.15, "PlotLine", only="top")
for i, (dx, dz) in enumerate(((0, -1), (-1, 0), (1, 0), (0, 1))):   # the four fleets at their compass points on the table edge (N, W, E, S)
    cx_, cz_ = px_ + dx * (R - 0.35), pz_ + dz * (R - 0.35)
    flat(f"table_fleet{i}", [(cx_ + 0.16, cz_), (cx_, cz_ + 0.16), (cx_ - 0.16, cz_), (cx_, cz_ - 0.16)], F + 0.93, f"FleetPanel{i}")
for k, (r, a) in enumerate(((0.9, 0.6), (1.4, 2.4), (0.5, 4.0), (1.3, 5.2), (1.6, 3.4))):
    B(f"table_blip{k}", px_ + r * math.cos(a) - 0.05, px_ + r * math.cos(a) + 0.05, F + 0.926, F + 0.95, pz_ + r * math.sin(a) - 0.05, pz_ + r * math.sin(a) + 0.05, "LampA")
ring("table_kick", px_, pz_, 1.45, 1.52, F + 0.125, "RoomTint", 40)
for k in range(8):   # brass hand-grips around the rim
    a = (k + 0.5) * math.pi / 4; C(f"table_grip{k}", (px_ + (R + 0.04) * math.cos(a), F + 0.86, pz_ + (R + 0.04) * math.sin(a)), (px_ + (R + 0.04) * math.cos(a + 0.12), F + 0.86, pz_ + (R + 0.04) * math.sin(a + 0.12)), 0.03, "Brass", 6)
GROUP = "Holo"   # the light column off the table: transparent, page-tinted
C("table_beam", (px_, F + 0.93, pz_), (px_, F + 2.0, pz_), R - 0.25, "Holo", 40, r2=1.0)
GROUP = "Sweep"  # the sweep arm: a lit wedge trailing a bright leading line; origin on the table axis
bm = bmesh.new(); yy = F + 0.935; N = 8; R0 = R - 0.15
c0 = bm.verts.new((px_, -pz_, yy)); arc = [bm.verts.new((px_ + R0 * math.cos(-0.5 * i / N), -(pz_ + R0 * math.sin(-0.5 * i / N)), yy)) for i in range(N + 1)]
for i in range(N): f = bm.faces.new((c0, arc[i], arc[i + 1])); f.normal_update(); (f.normal.z < 0) and f.normal_flip()
link(bm, "sweep_wedge", "Holo")
B("sweep_arm", px_, px_ + R0, F + 0.93, F + 0.95, pz_ - 0.022, pz_ + 0.022, "PlotLine")
C("sweep_hub", (px_, F + 0.925, pz_), (px_, F + 0.97, pz_), 0.09, "Brass", 12)
# a thin bezel ring turns with the arm: it keeps the group's x/z bounds centred on the axis, because make_ship's quantize
# moves each node's origin to its bounding-box centre (an off-centre wedge alone would orbit instead of spin)
ring("sweep_bezel", px_, pz_, R0 + 0.01, R0 + 0.035, F + 0.931, "PlotLine", 40)
GROUP = "Base"

# ================= the leader's chart bench (Working): 1.20 x 0.60, top at 0.90, the top centre kept clear
bx, bz = BENCH; x0, x1, z0, z1 = bx - BENCH_HX, bx + BENCH_HX, bz - BENCH_HZ, bz + BENCH_HZ
B("bench_body", x0 + 0.06, x1 - 0.02, F, F + 0.86, z0 + 0.04, z1 - 0.04, "WallDark")
B("bench_top", x0, x1, F + 0.86, F + 0.9, z0, z1, "BrassDk")
B("bench_chart", x0 + 0.06, x1 - 0.06, F + 0.9, F + 0.902, z0 + 0.08, z1 - 0.08, "Chart", only="top")
for k in range(3): B(f"bench_grid{k}", x0 + 0.06, x1 - 0.06, F + 0.902, F + 0.904, z0 + 0.3 + k * 0.3 - 0.005, z0 + 0.3 + k * 0.3 + 0.005, "BrassDk", only="top")
B("bench_edge", x0 - 0.012, x0, F + 0.82, F + 0.88, z0 + 0.02, z1 - 0.02, "Seat0", only="-x")      # the lit front edge in the leader's colour
B("bench_kick", x0 + 0.05, x0 + 0.07, F, F + 0.1, z0 + 0.06, z1 - 0.06, "RoomTint", only="-x")
B("rack_body", x1, x1 + 0.25, F, F + 1.15, z0, z1, "Pillar")
B("rack_cap", x1 - 0.01, x1 + 0.27, F + 1.15, F + 1.19, z0 - 0.02, z1 + 0.02, "Brass")
for k in range(3):   # rolled charts lying on the rack
    C(f"rack_roll{k}", (x1 + 0.05 + k * 0.075, F + 1.235 + 0.02 * (k == 1), z0 + 0.12 + 0.05 * k), (x1 + 0.05 + k * 0.075, F + 1.235 + 0.02 * (k == 1), z1 - 0.1 - 0.06 * k), 0.04, "Chart", 8)
B("bench_mat", x0 - 0.95, x0 - 0.02, F, F + 0.012, z0 - 0.2, z1 + 0.2, "Navy", only="top")          # the standing mat
B("bench_mat_edge", x0 - 0.97, x0 - 0.95, F, F + 0.014, z0 - 0.2, z1 + 0.2, "Seat0", only="top")
C("bench_lamp_post", (x1 + 0.12, F + 1.19, z1 - 0.1), (x1 + 0.12, F + 1.75, z1 - 0.1), 0.02, "Brass", 6)
C("bench_lamp", (x1 + 0.12, F + 1.75, z1 - 0.1), (x1 - 0.15, F + 1.6, z1 - 0.1), 0.06, "Brass", 8, r2=0.12)

# ================= charging pod (room4 pod(): floor coil + mast + arm + head), in the leader's colour
def pod(i, px, pz, mx, mz, st):
    C(f"pod_plate{i}", (px, F, pz), (px, F + 0.03, pz), 1.0, "Pillar", 32)
    C(f"pod_core{i}", (px, F, pz), (px, F + 0.035, pz), 0.5, "SteelLo", 24)
    ring(f"pod_coil_a{i}", px, pz, 0.86, 0.94, F + 0.032, st)
    ring(f"pod_coil_b{i}", px, pz, 0.52, 0.56, F + 0.037, st)
    for a in range(8):
        ang = a * math.pi / 4; cx_, cz_ = px + 0.72 * math.cos(ang), pz + 0.72 * math.sin(ang)
        B(f"pod_tick{i}{a}", cx_ - 0.035, cx_ + 0.035, F + 0.03, F + 0.036, cz_ - 0.035, cz_ + 0.035, "Brass", only="top")
    C(f"pod_mast{i}", (mx, F, mz), (mx, F + 2.45, mz), 0.08, "Pillar", 10)
    C(f"pod_mast_foot{i}", (mx, F, mz), (mx, F + 0.12, mz), 0.18, "Brass", 12)
    B(f"pod_mast_led{i}", mx + 0.07, mx + 0.085, F + 1.2, F + 2.1, mz - 0.02, mz + 0.02, st)
    C(f"pod_arm{i}", (mx, F + 2.4, mz), (px, F + 2.4, pz), 0.05, "Brass", 8)
    C(f"pod_head{i}", (px, F + 2.44, pz), (px, F + 2.24, pz), 0.22, "SteelLo", 16)
    ring(f"pod_head_ring{i}", px, pz, 0.11, 0.19, F + 2.235, st)
pod(0, POD[0], POD[1], MAST[0], MAST[1], "Seat0")

# ================= chart desks in the middle deck, each with a lamp and a drawer cabinet behind
for d, (dx, dz) in enumerate(DESKS):
    x0, x1, z0, z1 = dx - DESK_HX, dx + DESK_HX, dz - DESK_HZ, dz + DESK_HZ
    B(f"desk_body{d}", x0 + 0.05, x1 - 0.05, F, F + 0.86, z0 + 0.05, z1 - 0.05, "WallDark")
    B(f"desk_top{d}", x0, x1, F + 0.86, F + 0.9, z0, z1, "BrassDk")
    B(f"desk_chart{d}", x0 + 0.1, x1 - 0.1, F + 0.9, F + 0.903, z0 + 0.1, z1 - 0.1, "Chart", only="top")
    for k in range(4): B(f"desk_line{d}{k}", x0 + 0.1 + k * 0.6, x0 + 0.13 + k * 0.6, F + 0.903, F + 0.905, z0 + 0.1, z1 - 0.1, "BrassDk", only="top")
    B(f"desk_edge{d}", x0 + 0.05, x1 - 0.05, F + 0.82, F + 0.88, z1, z1 + 0.012, "RoomTint", only="front")
    B(f"desk_cab{d}", x0, x1, F, F + 1.1, z0 - 0.3, z0, "Pillar")
    B(f"desk_cab_top{d}", x0 - 0.02, x1 + 0.02, F + 1.1, F + 1.14, z0 - 0.32, z0 + 0.02, "Brass")
    for k in range(4): B(f"desk_drw{d}{k}", x0 + 0.1 + k * 0.58, x0 + 0.6 + k * 0.58, F + 0.95, F + 1.1, z0 - 0.02, z0 + 0.0, "SteelLo")
    C(f"desk_lamp_post{d}", (x1 - 0.2, F + 1.14, z0 - 0.15), (x1 - 0.2, F + 1.7, z0 - 0.15), 0.02, "Brass", 6)
    C(f"desk_lamp{d}", (x1 - 0.2, F + 1.7, z0 - 0.15), (x1 - 0.5, F + 1.58, z0 + 0.15), 0.07, "Brass", 8, r2=0.14)
    C(f"desk_lamp_bulb{d}", (x1 - 0.5, F + 1.58, z0 + 0.15), (x1 - 0.52, F + 1.56, z0 + 0.17), 0.12, "Lamp", 8)
    B(f"desk_slate{d}", dx + 0.3, dx + 0.75, F + 0.903, F + 0.92, z0 + 0.15, z0 + 0.45, "PlotGlass")

# ================= searchlights: big brass signal lamps on pedestals, aimed up at the window
for k, (lx, lz) in enumerate(LIGHTS):
    C(f"sl_foot{k}", (lx, F, lz), (lx, F + 0.1, lz), 0.55, "Pillar", 16)
    C(f"sl_ped{k}", (lx, F + 0.1, lz), (lx, F + 0.9, lz), 0.14, "BrassDk", 10)
    for sx in (-1, 1): B(f"sl_yoke{k}{sx}", lx + sx * 0.45, lx + sx * 0.52, F + 0.9, F + 1.55, lz - 0.06, lz + 0.06, "Brass")
    B(f"sl_yoke_base{k}", lx - 0.52, lx + 0.52, F + 0.85, F + 0.93, lz - 0.08, lz + 0.08, "Brass")
    C(f"sl_drum{k}", (lx, F + 1.35, lz + 0.35), (lx, F + 1.55, lz - 0.45), 0.42, "WallDark", 16)
    C(f"sl_lens{k}", (lx, F + 1.55, lz - 0.45), (lx, F + 1.56, lz - 0.49), 0.36, "Lamp", 16)
    wheel_ring(f"sl_rim{k}", lx, F + 1.55, lz - 0.46, 0.36, 0.44, 0.05, "Brass", 16)

# ================= planner side walls: fire station, comms console, chart drawers, signal-flag locker, chart lockers, lifebuoy
fz = FIRE[1]; xi = W - 0.45
B("fire_back", W - 0.06, W, F, F + 1.75, fz - 1.0, fz + 1.0, "Red")
for s_ in (-1, 1): B(f"fire_side{s_}", xi, W, F, F + 1.75, fz + s_ * 1.0 - 0.05, fz + s_ * 1.0 + 0.05, "Red")
B("fire_top", xi - 0.03, W, F + 1.75, F + 1.83, fz - 1.05, fz + 1.05, "Red")
B("fire_shelf", xi + 0.03, W, F + 0.12, F + 0.18, fz - 0.95, fz + 0.95, "Pillar")
C("ext_body", (W - 0.24, F + 0.18, fz - 0.5), (W - 0.24, F + 1.05, fz - 0.5), 0.13, "Red", 14)
C("ext_neck", (W - 0.24, F + 1.05, fz - 0.5), (W - 0.24, F + 1.16, fz - 0.5), 0.05, "BrassDk", 8)
B("ext_band", W - 0.38, W - 0.1, F + 0.75, F + 0.82, fz - 0.64, fz - 0.36, "Hazard")
C("hose_reel", (W - 0.06, F + 1.0, fz + 0.5), (W - 0.32, F + 1.0, fz + 0.5), 0.38, "Pillar", 18)
wheel_ring("hose_coil", W - 0.2, F + 1.0, fz + 0.5, 0.2, 0.34, 0.24, "Red", 18, axis="x")
S("fire_beacon", W - 0.25, F + 1.98, fz, 0.1, "LampR", 1)
T("fire_text", "FIRE STATION", W - 0.47, F + 1.6, fz, 0.13, "Hazard", "CENTER", face="-x")
for ci, (cx, cz) in enumerate(COMMS):
    s_ = 1 if cx > 0 else -1; xf = cx - s_ * 0.75; z0, z1 = cz - 1.4, cz + 1.4
    B(f"comm_body{ci}", xf, cx, F, F + 0.8, z0, z1, "Pillar")
    H(f"comm_slope{ci}", [(xf, F + 0.8, z0), (xf, F + 0.8, z1), (cx, F + 0.8, z0), (cx, F + 0.8, z1), (cx - s_ * 0.3, F + 1.25, z0), (cx - s_ * 0.3, F + 1.25, z1), (cx, F + 1.25, z0), (cx, F + 1.25, z1)], "WallDark")
    for k in range(3):
        zc_ = z0 + 0.5 + k * 0.9
        H(f"comm_scr{ci}{k}", [(xf + s_ * 0.08, F + 0.84, zc_ - 0.36), (xf + s_ * 0.08, F + 0.84, zc_ + 0.36), (cx - s_ * 0.36, F + 1.2, zc_ - 0.36), (cx - s_ * 0.36, F + 1.2, zc_ + 0.36),
                               (xf + s_ * 0.06, F + 0.83, zc_), (cx - s_ * 0.34, F + 1.19, zc_)], "PlotGlass" if k != 1 else "Chart")
    B(f"comm_lip{ci}", xf - s_ * 0.03, xf + s_ * 0.02, F + 0.76, F + 0.82, z0, z1, "Brass")
    B(f"comm_strip{ci}", xf - s_ * 0.012, xf, F + 0.1, F + 0.16, z0 + 0.05, z1 - 0.05, "RoomTint")
    for k in range(4): C(f"tube{ci}{k}", (cx - s_ * 0.12, F + 1.25, z1 - 0.15 - k * 0.08), (cx - s_ * 0.12, F + 1.9, z1 - 0.15 - k * 0.08), 0.03, "Brass", 6)
    C(f"tube_mouth{ci}", (cx - s_ * 0.12, F + 1.4, z1 - 0.25), (cx - s_ * 0.32, F + 1.4, z1 - 0.25), 0.06, "Brass", 10, r2=0.1)
B("drawers", -W, -W + 0.6, F, F + 1.1, DRAWERS[1], DRAWERS[2], "Pillar")
B("drawers_top", -W, -W + 0.62, F + 1.1, F + 1.14, DRAWERS[1] - 0.02, DRAWERS[2] + 0.02, "Brass")
for r in range(4):
    for c in range(int((DRAWERS[2] - DRAWERS[1]) / 1.0)):
        B(f"drawer{r}{c}", -W + 0.6, -W + 0.61, F + 0.12 + r * 0.24, F + 0.3 + r * 0.24, DRAWERS[1] + 0.1 + c * 1.0, DRAWERS[1] + 0.9 + c * 1.0, "SteelLo", only="+x")
for k in range(3): C(f"drawer_roll{k}", (-W + 0.15 + k * 0.15, F + 1.19, DRAWERS[1] + 0.4), (-W + 0.15 + k * 0.15, F + 1.19, DRAWERS[1] + 2.2 + k * 0.3), 0.045, "Chart", 8)
fz0, fz1 = FLAGS[1], FLAGS[2]; xi = W - 0.55   # signal-flag locker on the starboard wall: pigeonholes of rolled flags, facing -x
B("flag_box", xi, W, F, F + 1.35, fz0, fz1, "Pillar")
B("flag_cap", xi - 0.03, W, F + 1.35, F + 1.39, fz0 - 0.03, fz1 + 0.03, "Brass")
fc = ["Red", "Hazard", "Navy", "Chart", "Red", "Navy", "Hazard", "Chart"]
for r in range(3):
    for c in range(4):
        y = F + 0.25 + r * 0.38; zc_ = fz0 + 0.2 + c * 0.4
        B(f"flag_hole{r}{c}", xi - 0.002, xi, y - 0.16, y + 0.16, zc_ - 0.17, zc_ + 0.17, "SteelLo", only="-x")
        C(f"flag_roll{r}{c}", (xi + 0.3, y, zc_), (xi - 0.06, y, zc_), 0.12, fc[(r * 4 + c * 3) % 8], 8)
lz0, lz1 = LOCKERS[1], LOCKERS[2]; xi = W - 0.6   # chart lockers: tall cabinets, lit name strips
n_l = int(round((lz1 - lz0) / 0.6))
for k in range(n_l):
    za, zb = lz0 + k * (lz1 - lz0) / n_l, lz0 + (k + 1) * (lz1 - lz0) / n_l
    B(f"locker{k}", xi, W, F, F + 1.75, za + 0.01, zb - 0.01, "Pillar")
    B(f"locker_door{k}", xi - 0.01, xi, F + 0.1, F + 1.65, za + 0.05, zb - 0.05, "SteelLo", only="-x")
    B(f"locker_vent{k}", xi - 0.015, xi - 0.01, F + 1.4, F + 1.55, za + 0.12, zb - 0.12, "Black", only="-x")
    B(f"locker_handle{k}", xi - 0.04, xi - 0.01, F + 0.85, F + 1.05, zb - 0.12, zb - 0.09, "Brass")
B("locker_cap", xi - 0.02, W, F + 1.75, F + 1.79, lz0, lz1, "RoomTint")
def buoy(k, x, z):
    for q in range(4):   # lifebuoy: four red/white quarters
        wheel_ring(f"buoy{k}{q}", x, F + 1.0, z, 0.18, 0.3, 0.1, "Red" if q % 2 else "Chart", 5, axis="x", a0=q * math.pi / 2, a1=(q + 1) * math.pi / 2)
buoy(0, -W + 0.1, -1.2)
# ensign poles flanking the two doorways, planner side
for k, (ex, ez) in enumerate(ENSIGNS):
    C(f"ens_base{k}", (ex, F, ez), (ex, F + 0.12, ez), 0.18, "Brass", 12)
    C(f"ens_pole{k}", (ex, F + 0.12, ez), (ex, F + 2.6, ez), 0.035, "Brass", 6)
    S(f"ens_finial{k}", ex, F + 2.65, ez, 0.07, "Brass", 0)
    s_ = -1 if ex < 0 else 1
    H(f"ens_flag{k}", [(ex, F + 2.5, ez), (ex, F + 1.75, ez), (ex + s_ * 1.0, F + 2.45, ez - 0.05), (ex + s_ * 1.0, F + 1.85, ez - 0.05), (ex + s_ * 0.5, F + 2.1, ez - 0.06)], "Navy")
    H(f"ens_band{k}", [(ex + s_ * 0.05, F + 2.2, ez - 0.012), (ex + s_ * 0.05, F + 2.05, ez - 0.012), (ex + s_ * 0.98, F + 2.2, ez - 0.062), (ex + s_ * 0.98, F + 2.08, ez - 0.062), (ex + s_ * 0.5, F + 2.13, ez - 0.07)], "Red")

# ================= SHOP: the mechanic's room (front left). Bench on the port wall, work-order pigeonholes and tool wall either side,
# parts racks on the centre partition, an engine gantry over a chassis stand, crates and drums by the door, its pod
B("m_floor", -W, -PT, F, F + 0.003, PZ + PT, D, "FloorShop", only="top", uv=FLOOR_UV["FloorShop"])
bx0, bx1 = M_BENCH[0] - M_BHX, M_BENCH[0] + M_BHX; bz0, bz1 = M_BENCH[1] - M_BHZ, M_BENCH[1] + M_BHZ
B("m_bench_body", bx0, bx1 - 0.05, F, F + 0.86, bz0 + 0.04, bz1 - 0.04, "Pillar")
B("m_bench_top", bx0, bx1, F + 0.86, F + 0.9, bz0, bz1, "Metal")
B("m_bench_edge", bx1, bx1 + 0.012, F + 0.82, F + 0.88, bz0 + 0.02, bz1 - 0.02, "MechanicTint", only="+x")
B("m_bench_kick", bx1 - 0.07, bx1 - 0.05, F, F + 0.1, bz0 + 0.06, bz1 - 0.06, "MechanicTint", only="+x")
B("m_vise", bx0 + 0.05, bx0 + 0.25, F + 0.9, F + 1.02, bz1 - 0.22, bz1 - 0.06, "WallDark")    # back corners: the top centre stays clear
B("m_stamp", bx0 + 0.06, bx0 + 0.2, F + 0.9, F + 0.98, bz0 + 0.06, bz0 + 0.2, "Red")          # the remedy stamp
B("m_orders_pile", bx0 + 0.06, bx0 + 0.22, F + 0.9, F + 0.93, bz0 + 0.26, bz0 + 0.5, "Chart")
B("m_mat", bx1 + 0.02, bx1 + 0.95, F, F + 0.012, bz0 - 0.1, bz1 + 0.1, "Navy", only="top")
B("m_mat_edge", bx1 + 0.95, bx1 + 0.97, F, F + 0.014, bz0 - 0.1, bz1 + 0.1, "MechanicTint", only="top")
C("m_lamp_post", (-W + 0.1, F + 0.9, bz1 - 0.1), (-W + 0.1, F + 1.6, bz1 - 0.1), 0.02, "Brass", 6)
C("m_lamp", (-W + 0.1, F + 1.6, bz1 - 0.1), (bx0 + 0.35, F + 1.45, bz1 - 0.1), 0.06, "Brass", 8, r2=0.12)
# work-order pigeonholes (face +x)
xi = -W + 0.42
B("m_pigeon", -W, xi, F, F + 1.35, PIGEON[0], PIGEON[1], "Pillar")
B("m_pigeon_cap", -W, xi + 0.02, F + 1.35, F + 1.39, PIGEON[0] - 0.02, PIGEON[1] + 0.02, "MechanicTint")
nc = int((PIGEON[1] - PIGEON[0]) / 0.5)
for r in range(4):
    for c in range(nc):
        z = PIGEON[0] + 0.08 + c * (PIGEON[1] - PIGEON[0] - 0.08) / nc; y = F + 0.12 + r * 0.3
        B(f"m_hole{r}{c}", xi, xi + 0.002, y, y + 0.24, z, z + 0.42, "SteelLo", only="+x")
        if (r * nc + c) % 3: B(f"m_order{r}{c}", xi + 0.002, xi + 0.005, y + 0.03, y + 0.2, z + 0.06, z + 0.36, "Chart", only="+x")
T("m_orders_label", "WORK ORDERS", xi + 0.03, F + 1.42, (PIGEON[0] + PIGEON[1]) / 2, 0.12, "SignText", "CENTER", face="+x")
# tool wall: a pegboard with tools hung (most of them unused)
B("m_peg", -W, -W + 0.03, F + 0.6, F + 1.6, TOOLS[0], TOOLS[1], "SteelLo", only="+x")
B("m_peg_rim", -W, -W + 0.06, F + 1.6, F + 1.64, TOOLS[0] - 0.03, TOOLS[1] + 0.03, "MechanicTint")
for k, (dz, w, h, mm) in enumerate(((0.2, 0.05, 0.55, "Metal"), (0.45, 0.05, 0.45, "Metal"), (0.7, 0.06, 0.35, "Metal"), (1.0, 0.26, 0.08, "Red"),
                                     (1.45, 0.05, 0.6, "BrassDk"), (1.75, 0.34, 0.06, "Metal"), (2.3, 0.06, 0.5, "Hazard"), (2.6, 0.05, 0.4, "Metal"))):
    z = TOOLS[0] + dz; B(f"m_tool{k}", -W + 0.03, -W + 0.08, F + 1.45 - h, F + 1.45, z, z + w, mm)
    B(f"m_hook{k}", -W + 0.03, -W + 0.1, F + 1.45, F + 1.5, z + w / 2 - 0.01, z + w / 2 + 0.01, "Black")
B("m_tool_chest", -W, -W + 0.4, F, F + 0.55, TOOLS[0] + 0.2, TOOLS[1] - 0.2, "Red")
for k in range(3): B(f"m_chest_drw{k}", -W + 0.4, -W + 0.41, F + 0.08 + k * 0.15, F + 0.2 + k * 0.15, TOOLS[0] + 0.3, TOOLS[1] - 0.3, "SteelLo", only="+x")
# parts racks on the centre partition (face -x): three shelves of boxes
sx0 = -PT - 0.5
B("m_rack_back", sx0, -PT, F, F + 1.8, SHELVES[0], SHELVES[1], "Pillar", only="-x")
for zz in (SHELVES[0], (SHELVES[0] + SHELVES[1]) / 2, SHELVES[1]): B(f"m_rack_up{zz:.1f}", sx0, -PT, F, F + 1.8, zz - 0.04, zz + 0.04, "Metal")
for r in range(4):
    y = F + 0.08 + r * 0.55
    B(f"m_shelf{r}", sx0, -PT, y, y + 0.04, SHELVES[0], SHELVES[1], "MechanicTint" if r == 3 else "Metal")
    if r < 3:
        for c in range(9):
            z = SHELVES[0] + 0.15 + c * 0.64
            if (r + c) % 4: B(f"m_box{r}{c}", sx0 + 0.05, sx0 + 0.45, y + 0.04, y + 0.04 + 0.22 + 0.06 * ((r + c) % 3), z, z + 0.5, ["BrassDk", "SteelLo", "Hazard", "BrassDk"][(r * 3 + c) % 4])
T("m_rack_label", "PARTS", sx0 - 0.01, F + 1.88, (SHELVES[0] + SHELVES[1]) / 2, 0.16, "SignText", "CENTER", face="-x")
# the engine gantry: an A-frame each side, a beam, a chain and hook over a chassis on a stand
gx, gz = GANTRY
for sx in (-1, 1):
    lx = gx + sx * 1.4
    for sz in (-1, 1): C(f"m_g_leg{sx}{sz}", (lx, F, gz + sz * 0.55), (lx, F + 2.2, gz), 0.05, "Hazard", 6)
    B(f"m_g_foot{sx}", lx - 0.08, lx + 0.08, F, F + 0.08, gz - 0.6, gz + 0.6, "Pillar")
B("m_g_beam", gx - 1.5, gx + 1.5, F + 2.2, F + 2.34, gz - 0.07, gz + 0.07, "Hazard")
B("m_g_trolley", gx - 0.15, gx + 0.15, F + 2.08, F + 2.2, gz - 0.12, gz + 0.12, "WallDark")
C("m_g_chain", (gx, F + 2.08, gz), (gx, F + 1.35, gz), 0.02, "Metal", 4)
C("m_g_hook", (gx - 0.08, F + 1.32, gz), (gx + 0.08, F + 1.32, gz), 0.04, "Brass", 6)
B("m_stand", gx - 0.5, gx + 0.5, F, F + 0.55, gz - 0.4, gz + 0.4, "Pillar")
B("m_stand_top", gx - 0.55, gx + 0.55, F + 0.55, F + 0.6, gz - 0.45, gz + 0.45, "MechanicTint")
C("m_chassis", (gx - 0.4, F + 0.82, gz), (gx + 0.4, F + 0.82, gz), 0.22, "WallDark", 12)
S("m_chassis_dome", gx, F + 0.95, gz, 0.2, "Metal", 1)
# parts crates and drums by the centre partition, toward the door; stores crates in the front corner
for k, (x0, x1, z0, z1) in enumerate(M_CRATES):
    B(f"m_crate{k}", x0, x1, F, F + 0.7, z0, z1, "BrassDk")
    B(f"m_crate_band{k}", x0 - 0.01, x1 + 0.01, F + 0.45, F + 0.5, z0 - 0.01, z1 + 0.01, "MechanicTint")
    B(f"m_crate_top{k}", x0 + 0.1, x0 + 1.1, F + 0.7, F + 1.2, z0 + 0.15, z0 + 1.0, "Pillar")
    T(f"m_crate_stencil{k}", "PARTS", (x0 + x1) / 2, F + 0.22, z1 + 0.005, 0.2, "Hazard", "CENTER")
for k, (x, z) in enumerate(DRUMS):
    C(f"m_drum{k}", (x, F, z), (x, F + 0.85, z), 0.3, "Red" if k != 1 else "Navy", 12)
    for yy in (0.28, 0.58): ring(f"m_drum_hoop{k}{yy}", x, z, 0.29, 0.31, F + yy, "BrassDk", 12)
cz = D - 0.95; x_in = -(W - 1.5)
B("crate_a", -(W - 0.05), x_in, F, F + 0.75, cz - 0.85, cz + 0.85, "BrassDk")
B("crate_b", -(W - 0.15), -(W - 1.05), F + 0.75, F + 1.3, cz - 0.6, cz + 0.4, "Pillar")
B("crate_c", x_in - 0.05, x_in - 0.75, F, F + 0.5, cz - 0.95, cz - 0.3, "BrassDk")
for yy in (F + 0.25, F + 0.6): B(f"crate_band{yy:.2f}", -(W - 0.05), x_in + 0.01, yy, yy + 0.04, cz - 0.86, cz + 0.86, "Hazard")
cx_, cz_ = COIL
C("coil_drum", (cx_, F, cz_), (cx_, F + 0.12, cz_), 0.55, "Pillar", 16)
for k in range(3): C(f"coilw{k}", (cx_, F + 0.12 + 0.03 * k, cz_), (cx_, F + 0.16 + 0.03 * k, cz_), 0.27 + k * 0.07, "Cable", 16)
HX, HZ = HATCH
B("hatch", HX - 0.8, HX + 0.8, F, F + 0.01, HZ - 0.8, HZ + 0.8, "Pillar", only="top")
for k in range(6): B(f"hatch_slot{k}", HX - 0.66, HX + 0.66, F + 0.01, F + 0.014, HZ - 0.64 + k * 0.25, HZ - 0.55 + k * 0.25, "SteelLo", only="top")
B("hatch_edge", HX - 0.85, HX + 0.85, F, F + 0.008, HZ + 0.8, HZ + 0.86, "Hazard", only="top")
pod(1, M_POD[0], M_POD[1], M_MAST[0], M_MAST[1], "MechanicTint")
# the work bay round the gantry: a dashed hazard outline on the deck
gx, gz = GANTRY; bw_, bd_ = 2.6, 2.2
for k in range(12):
    for q, (xa, za, xb) in enumerate(((gx - bw_, gz - bd_, gx + bw_), (gx - bw_, gz + bd_, gx + bw_))):
        x = xa + (xb - xa) * k / 12; B(f"bay_d{q}{k}", x, x + 0.22, F, F + 0.006, za - 0.05, za + 0.05, "Hazard", only="top")
for k in range(10):
    for q, x in enumerate((gx - bw_, gx + bw_)):
        z = gz - bd_ + k * (2 * bd_) / 10; B(f"bay_s{q}{k}", x - 0.05, x + 0.05, F, F + 0.006, z, z + 0.22, "Hazard", only="top")
# a parts cart by the doorway
cx_, cz_ = CART
B("cart_body", cx_ - 0.45, cx_ + 0.45, F + 0.15, F + 0.75, cz_ - 0.3, cz_ + 0.3, "Red")
B("cart_top", cx_ - 0.48, cx_ + 0.48, F + 0.75, F + 0.79, cz_ - 0.33, cz_ + 0.33, "Metal")
for k in range(3): B(f"cart_drw{k}", cx_ - 0.4, cx_ + 0.4, F + 0.22 + k * 0.17, F + 0.34 + k * 0.17, cz_ + 0.3, cz_ + 0.31, "SteelLo", only="front")
for sx in (-1, 1):
    for sz in (-1, 1): C(f"cart_wheel{sx}{sz}", (cx_ + sx * 0.38, F + 0.07, cz_ + sz * 0.22 - 0.03), (cx_ + sx * 0.38, F + 0.07, cz_ + sz * 0.22 + 0.03), 0.07, "Black", 8)
C("cart_handle", (cx_ + 0.5, F + 0.9, cz_ - 0.25), (cx_ + 0.5, F + 0.9, cz_ + 0.25), 0.02, "MechanicTint", 6)
B("cart_box", cx_ - 0.35, cx_ + 0.05, F + 0.79, F + 0.95, cz_ - 0.2, cz_ + 0.2, "BrassDk")
C("m_pod_cable", (M_MAST[0], F + 0.05, M_MAST[1]), (-W + 0.12, F + 0.05, M_MAST[1]), 0.04, "Cable", 6)
# name plate on the planner wall, facing into the room
B("m_plate", -15.8, -12.2, F + 1.45, F + 1.85, PZ + PT, PZ + PT + 0.05, "SteelLo")
B("m_plate_rim", -15.85, -12.15, F + 1.41, F + 1.45, PZ + PT, PZ + PT + 0.06, "MechanicTint")
for x in (-15.5, -12.5): B(f"m_plate_leg{x}", x - 0.04, x + 0.04, F + 1.3, F + 1.45, PZ + 0.02, PZ + PT + 0.03, "Metal")
T("m_name", "SHOP · MECHANIC", -14.0, F + 1.55, PZ + PT + 0.055, 0.2, "SignText", "CENTER")

# ================= WATCH: the sentinel's room (front right). Instrument wall against the planner wall (screens over dial gauges,
# Instrument0..7), a raised hover dock, a log printer, listening masts; the floor kept open for the whips
x0, x1, z0, z1 = INST; INST_Z = z1
B("w_floor", PT, W, F, F + 0.003, PZ + PT, D, "FloorWatch", only="top", uv=FLOOR_UV["FloorWatch"])
B("inst_cab", x0, x1, F, F + 2.35, z0, z1, "WallDark")
B("inst_cap", x0 - 0.02, x1 + 0.02, F + 2.35, F + 2.41, z0, z1 + 0.03, "SentinelTint")
B("inst_kick", x0, x1, F, F + 0.1, z1, z1 + 0.015, "SentinelTint", only="front")
B("inst_desk", x0 + 0.1, x1 - 0.1, F + 0.85, F + 0.9, z1, z1 + 0.2, "Pillar")
for k in range(8): B(f"inst_vent{k}", x0 + 0.3 + k * 1.08, x0 + 1.0 + k * 1.08, F + 0.3, F + 0.6, z1, z1 + 0.01, "SteelLo", only="front")
for i, x in enumerate(INST_X):
    B(f"inst_bez{i}", x - 0.9, x + 0.9, F + 1.42, F + 2.18, z1, z1 + 0.01, "Brass", only="front")
    B(f"inst_scr{i}", x - 0.85, x + 0.85, F + 1.46, F + 2.14, z1 + 0.01, z1 + 0.014, f"Instrument{i}", only="front")
    for k in range(1, 3):   # a trace grid over each screen
        yy = F + 1.46 + k * 0.227; B(f"inst_gh{i}{k}", x - 0.85, x + 0.85, yy - 0.006, yy + 0.006, z1 + 0.014, z1 + 0.017, "SteelLo", only="front")
    for k in range(1, 4):
        xx = x - 0.85 + k * 0.425; B(f"inst_gv{i}{k}", xx - 0.006, xx + 0.006, F + 1.46, F + 2.14, z1 + 0.014, z1 + 0.017, "SteelLo", only="front")
    C(f"gauge_body{i}", (x, F + 1.15, z1), (x, F + 1.15, z1 + 0.06), 0.27, "Brass", 18)
    C(f"gauge_face{i}", (x, F + 1.15, z1 + 0.06), (x, F + 1.15, z1 + 0.065), 0.23, f"Instrument{i + 4}", 18)
    a = math.pi * (0.25 + 0.15 * i); C(f"gauge_ptr{i}", (x, F + 1.15, z1 + 0.07), (x + 0.19 * math.cos(a), F + 1.15 + 0.19 * math.sin(a), z1 + 0.07), 0.012, "Black", 4)
    B(f"gauge_red{i}", x + 0.1, x + 0.2, F + 1.2, F + 1.26, z1 + 0.066, z1 + 0.068, "LampR", only="front")
    for k in range(3): B(f"inst_lamp{i}{k}", x + 0.45 + k * 0.13, x + 0.53 + k * 0.13, F + 1.12, F + 1.2, z1, z1 + 0.012, ["LampG", "LampA", "LampR"][(i + k) % 3], only="front")
cxw = (x0 + x1) / 2
B("inst_plate", cxw - 1.5, cxw + 1.5, F + 2.44, F + 2.76, z0, z0 + 0.06, "SteelLo")
B("inst_plate_rim", cxw - 1.55, cxw + 1.55, F + 2.41, F + 2.44, z0, z0 + 0.07, "SentinelTint")
for x in (cxw - 1.2, cxw + 1.2): B(f"inst_plate_strut{x:.1f}", x - 0.05, x + 0.05, F + 2.41, F + 2.44, z0, z0 + 0.04, "Metal")
T("inst_name", "WATCH · SENTINEL", cxw, F + 2.5, z0 + 0.065, 0.22, "SignText", "CENTER")
ring("w_stand", S_WORK[0], S_WORK[1], 1.36, 1.42, F + 0.008, "SentinelTint", 40)   # the clear circle the sentinel hovers in
B("w_stand_tick", S_WORK[0] - 0.03, S_WORK[0] + 0.03, F + 0.004, F + 0.009, S_WORK[1] - 0.3, S_WORK[1] + 0.3, "SentinelTint", only="top")
for k in range(5): B(f"w_lead{k}", DOORS["sentinel"] - 0.03, DOORS["sentinel"] + 0.03, F + 0.004, F + 0.008, D - 2.0 - k * 1.3 - 0.5, D - 2.0 - k * 1.3, "SentinelTint", only="top")
# the hover dock: a raised round cradle 2.6 m across, SentinelTint rim, a dished centre and eight rests for the coiled whips
px, pz = S_POD[0], S_POD[1]
C("sdock_plinth", (px, F, pz), (px, F + 0.22, pz), S_DOCK_R, "Pillar", 36)
C("sdock_skirt", (px, F, pz), (px, F + 0.06, pz), S_DOCK_R + 0.04, "SentinelTint", 36)
ring("sdock_rim", px, pz, S_DOCK_R - 0.1, S_DOCK_R, F + 0.222, "SentinelTint", 36)
C("sdock_dish", (px, F + 0.22, pz), (px, F + 0.23, pz), 0.75, "SteelLo", 24)
ring("sdock_inner", px, pz, 0.72, 0.77, F + 0.232, "SentinelTint", 28)
C("sdock_core", (px, F + 0.23, pz), (px, F + 0.27, pz), 0.22, "Brass", 12)
for a in range(8):
    ang = a * math.pi / 4 + math.pi / 8; cx_, cz_ = px + 1.0 * math.cos(ang), pz + 1.0 * math.sin(ang)
    B(f"sdock_rest{a}", cx_ - 0.1, cx_ + 0.1, F + 0.22, F + 0.25, cz_ - 0.1, cz_ + 0.1, "Brass")
C("sdock_cable", (px + S_DOCK_R, F + 0.04, pz), (W - 0.12, F + 0.04, pz), 0.04, "Cable", 6)
# the log printer: a console on the starboard wall feeding a paper strip of findings
lx0, lx1, lz0, lz1 = LOGS
B("logs_body", lx0, lx1, F, F + 0.95, lz0, lz1, "Pillar")
B("logs_top", lx0 - 0.03, lx1, F + 0.95, F + 0.99, lz0 - 0.03, lz1 + 0.03, "Metal")
B("logs_edge", lx0 - 0.012, lx0, F + 0.9, F + 0.96, lz0 + 0.05, lz1 - 0.05, "SentinelTint", only="-x")
for k in range(2):
    z = lz0 + 0.5 + k * 1.4
    B(f"logs_printer{k}", lx0 + 0.1, lx1 - 0.05, F + 0.99, F + 1.2, z - 0.35, z + 0.35, "WallDark")
    H(f"logs_paper{k}", [(lx0 + 0.1, F + 1.2, z - 0.2), (lx0 + 0.1, F + 1.2, z + 0.2), (lx0 - 0.05, F + 0.6, z - 0.2), (lx0 - 0.05, F + 0.6, z + 0.2), (lx0 + 0.08, F + 1.2, z)], "Chart")
B("logs_bin", lx0 - 0.3, lx0 - 0.02, F, F + 0.45, lz0 + 0.3, lz1 - 0.3, "SteelLo")
# listening masts in the front corners: tall and thin, a red beacon each
for k, (mx, mz) in enumerate(S_MASTS):
    C(f"w_mast{k}", (mx, F, mz), (mx, F + 2.6, mz), 0.05, "Pillar", 8)
    C(f"w_mast_foot{k}", (mx, F, mz), (mx, F + 0.1, mz), 0.25, "Brass", 10)
    for q in range(3): C(f"w_mast_ring{k}{q}", (mx, F + 1.2 + q * 0.45, mz), (mx, F + 1.25 + q * 0.45, mz), 0.14 - q * 0.03, "SentinelTint", 10)
    S(f"w_mast_beacon{k}", mx, F + 2.68, mz, 0.09, "LampR", 1)
buoy(1, W - 0.1, 6.0)
# sensor cabinets on the centre partition: tall racks of indicator lamps, SentinelTint caps
cx0, cx1, cz0, cz1 = S_CABS; n_c = 4
for k in range(n_c):
    za, zb = cz0 + k * (cz1 - cz0) / n_c, cz0 + (k + 1) * (cz1 - cz0) / n_c
    B(f"scab{k}", cx0, cx1, F, F + 1.8, za + 0.02, zb - 0.02, "WallDark")
    B(f"scab_face{k}", cx1, cx1 + 0.01, F + 0.9, F + 1.6, za + 0.12, zb - 0.12, "SteelLo", only="+x")
    for q in range(6): B(f"scab_lamp{k}{q}", cx1 + 0.01, cx1 + 0.02, F + 1.0 + (q // 3) * 0.3, F + 1.1 + (q // 3) * 0.3, za + 0.25 + (q % 3) * 0.2, za + 0.35 + (q % 3) * 0.2, ["LampG", "LampA", "LampG", "LampR", "LampG", "LampG"][(q + k) % 6], only="+x")
B("scab_cap", cx0, cx1 + 0.02, F + 1.8, F + 1.84, cz0, cz1, "SentinelTint")
# the sensor plot: a lit grid inlaid in the deck, findings marked on it
mx, mz, mw, md = PLOT
B("plot_glass", mx - mw, mx + mw, F + 0.004, F + 0.009, mz - md, mz + md, "Sky", only="top")
for k, (a, b, c, d) in enumerate(((mx - mw - 0.1, mx + mw + 0.1, mz - md - 0.1, mz - md), (mx - mw - 0.1, mx + mw + 0.1, mz + md, mz + md + 0.1),
                                  (mx - mw - 0.1, mx - mw, mz - md, mz + md), (mx + mw, mx + mw + 0.1, mz - md, mz + md))):
    B(f"plot_frame{k}", a, b, F, F + 0.014, c, d, "SentinelTint", only="top")
for k in range(1, 6): xx = mx - mw + k * mw / 3; B(f"plot_gx{k}", xx - 0.012, xx + 0.012, F + 0.009, F + 0.011, mz - md, mz + md, "PlotLine", only="top")
for k in range(1, 4): zz = mz - md + k * md / 2; B(f"plot_gz{k}", mx - mw, mx + mw, F + 0.009, F + 0.011, zz - 0.012, zz + 0.012, "PlotLine", only="top")
for k, (dx, dz, mm) in enumerate(((-0.9, -0.5, "LampR"), (0.6, 0.4, "LampA"), (1.2, -0.8, "LampR"), (-0.3, 0.9, "LampG"))):
    flat(f"plot_find{k}", [(mx + dx + 0.16, mz + dz), (mx + dx, mz + dz + 0.16), (mx + dx - 0.16, mz + dz), (mx + dx, mz + dz - 0.16)], F + 0.013, mm)


# ================= fleet liaison consoles round the war table, one per fleet, screens toward the table
for i, (x, z, nx_, nz_) in enumerate(CONSOLES):
    hx_, hz_ = (0.25, 0.7) if nx_ else (0.7, 0.25)   # half extents: thin along the normal
    B(f"lc_body{i}", x - hx_, x + hx_, F, F + 0.75, z - hz_, z + hz_, "WallDark")
    B(f"lc_kick{i}", x - hx_ - 0.01, x + hx_ + 0.01, F, F + 0.06, z - hz_ - 0.01, z + hz_ + 0.01, f"FleetPanel{i}")
    # sloped screen deck rising away from the table
    if nx_:
        xa, xb = x + nx_ * hx_, x - nx_ * hx_
        H(f"lc_deck{i}", [(xa, F + 0.75, z - hz_), (xa, F + 0.75, z + hz_), (xb, F + 0.75, z - hz_), (xb, F + 0.75, z + hz_), (xb, F + 1.15, z - hz_), (xb, F + 1.15, z + hz_)], "Pillar")
        H(f"lc_scr{i}", [(xa - nx_ * 0.06, F + 0.8, z - hz_ + 0.08), (xa - nx_ * 0.06, F + 0.8, z + hz_ - 0.08), (xb + nx_ * 0.04, F + 1.13, z - hz_ + 0.08), (xb + nx_ * 0.04, F + 1.13, z + hz_ - 0.08),
                         (xa - nx_ * 0.05, F + 0.795, z), (xb + nx_ * 0.05, F + 1.125, z)], f"FleetPanel{i}")
    else:
        za, zb = z + nz_ * hz_, z - nz_ * hz_
        H(f"lc_deck{i}", [(x - hx_, F + 0.75, za), (x + hx_, F + 0.75, za), (x - hx_, F + 0.75, zb), (x + hx_, F + 0.75, zb), (x - hx_, F + 1.15, zb), (x + hx_, F + 1.15, zb)], "Pillar")
        H(f"lc_scr{i}", [(x - hx_ + 0.08, F + 0.8, za - nz_ * 0.06), (x + hx_ - 0.08, F + 0.8, za - nz_ * 0.06), (x - hx_ + 0.08, F + 1.13, zb + nz_ * 0.04), (x + hx_ - 0.08, F + 1.13, zb + nz_ * 0.04),
                         (x, F + 0.795, za - nz_ * 0.05), (x, F + 1.125, zb + nz_ * 0.05)], f"FleetPanel{i}")
    B(f"lc_lip{i}", x - hx_ - 0.02, x + hx_ + 0.02, F + 0.73, F + 0.77, z - hz_ - 0.02, z + hz_ + 0.02, "Brass")

# ================= finish: one mesh per group, export
dg = bpy.context.evaluated_depsgraph_get(); mats = list(dict.fromkeys(M.values())); midx = {m.name: i for i, m in enumerate(mats)}
tris = {}
for g, objs in OBJ.items():
    bm_all = bmesh.new()
    for o in objs:
        me = o.evaluated_get(dg).to_mesh(); me.transform(o.matrix_world)
        for p in me.polygons: p.material_index = midx[o.data.materials[0].name]
        bm_all.from_mesh(me); o.evaluated_get(dg).to_mesh_clear()
    # the camera is always above the deck: drop every face that looks straight down (box bottoms, undersides)
    bm_all.normal_update(); bmesh.ops.delete(bm_all, geom=[f for f in bm_all.faces if f.normal.z < -0.99], context="FACES")
    me = bpy.data.meshes.new(g); bm_all.to_mesh(me); bm_all.free()
    for m in mats: me.materials.append(m)
    for o in objs: bpy.data.objects.remove(o)
    ob = bpy.data.objects.new(g, me); bpy.context.scene.collection.objects.link(ob)
    if g in ("Sweep", "Holo"):   # origin on the war table's axis, so the page can spin the sweep
        me.transform(Matrix.Translation((-TABLE[0], TABLE[1], 0))); ob.location = (TABLE[0], -TABLE[1], 0)
    tris[g] = sum(len(p.vertices) - 2 for p in me.polygons)
print("STATS", tris, "total", sum(tris.values()))
os.makedirs(OUT, exist_ok=True)
json.dump(LAYOUT, open(os.path.join(OUT, "bridge_layout.json"), "w"), indent=1)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "bridge.blend"))
bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, "bridge.glb"), export_format="GLB", export_yup=True)
print("SAVED")
