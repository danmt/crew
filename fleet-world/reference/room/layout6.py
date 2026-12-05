# Crew room v6 layout: a designed, non-rectangular building (920 m2 of floor, 28% less than v5's 1280), shared by room6.py and the page.
# The back (A0) and front (A1) aisles form a loop: the link corridor in the middle and a 3.2 m corridor between the office and the front row (LOOP_W).
# Three.js room coordinates: x across, z toward the door (+z), y up; floor top y = F; (0, 0) = the centre of the bounding box.
# Plan (back to front):
#   - an apse projecting from the back-left wall holds the console with the fleet's name sign; its forecourt opens onto the first row aisle;
#   - the back row: 5 cubicles side by side (a structural column in each 0.8 m gap), backing onto the back wall, opening onto aisle A0;
#   - the front row: 2 + 2 cubicles opening onto aisle A1, with a 6 m link aisle between the pairs joining A0 and A1;
#   - the manager's glass office fills the front-left, its door on A0; the building's front steps back in front of it;
#   - an entrance pavilion projects from the front of A1 on the link's axis: the main door, the commons, the holo table on a raised dais.
# All cubicles open toward +z (the page's watch spot assumes it) and keep the v4/v5 internals.
#
# layout.json keys (all lengths in metres, room coordinates; rects are [x0, x1, z0, z1]):
#   W, D        half extents of the bounding box (W 18.85, D 14.9; page ROOM 38.4 x 30.5): the nav grid spans -W..W, -D..D. Cells outside `inner` are blocked by `walls`.
#   F           floor top height.                        kerb    cubicle kerb width.            aisle   clear width of the row aisles.
#   cubes       9 cubicle rects (unchanged internals); index+1 = cube id. Every cubicle opens toward +z (cubes[i][3] is its open front).
#   seats       10 seats: i, cube (-1 = the office), bench, pod, podFace, door, mast, ... (as v5).
#   walls       every rect a droid must not enter: outer walls, the area outside the footprint, cubicle walls, office walls, props, columns.
#   holo, holoWall   the holo table centre and its blocked rect (variant mid A); the table stands on a 0.12 m dais of radius 0.95.
#   spots       idle spots [kind, x, z, face, clip, weights, timer] (as v5); none in a cubicle, the office, or within 1.42 m of a pod.
#   consoleX, consoleZ   the console centre (the page puts the screen and sign at x = consoleX on the back wall z = -D: the apse's back wall).
#   deskZone, deskZ, officeNum, bandZ   the office rect (cubeAt = -1), its desk z, the office number position, the front of the office band (as v5).
#   aisleX      CHANGED: one entry, the link aisle's centre x (v5 listed three vertical aisles).
#   aisleZ      CHANGED: the two row aisles' centre z (A0 behind the front row, A1 in front of it). The page spawns droids on these.
#   doorX, doorZ, doorW   the main door: centre x, the z of its wall (NEW doorZ; it is not D: the pavilion front is at z = D here), width.
#   officeDoor  CHANGED: [x, z, width] of the office door, now in the office's back partition on A0 (v5 gave [x, zCentre, width] on a side).
#   colX        x of the office's / apse's right edge (the line between the left part and the cubicles).
#   backZ, frontZ   z of the main back wall (the apse goes deeper, to -D) and of A1's front wall (the pavilion goes further, to doorZ).
#   footprint   NEW: the outer wall polygon [[x, z], ...] (counter-clockwise in plan), the same outline the exterior LOD is built on.
#   inner       NEW: the inner wall line (the floor's outline), footprint pushed in by the 0.35 m wall.
#   floorArea   NEW: floor area inside `inner`, m2.
#   columns     NEW: structural columns [x, z, half-size] (square 0.4 m in the cubicle gaps, round r 0.28 framing the pavilion); also in walls.
#   roofSign    NEW: the exterior sign face [centre x, centre y, z, width, height], facing +z: the vertical "CREW" panel on the sign tower.
import json, math
F = 0.2
CW, CD = 5.2, 4.6
HCW, HCD = CW / 2, CD / 2
KERB = 0.3
AISLE = 5.4                            # clear width between kerbs: two builders (2.5 m each) side by side
WALLS_GAP = AISLE + 2 * KERB           # wall to wall across an aisle (6.0)
WALL_GAP = 0.2                         # cubicles stand this far off a room wall
PITCH = CW + 0.8                       # adjacent cubicles: 0.8 m between their walls, a column stands in each gap
LCOL = 8.0                             # the left column: apse + console bay, office (8 m: a roomy west strip past the console to cube 1)
APSE = 1.6                             # how far the apse projects behind the back wall
OFFICE_D = 6.6
PAV_W, PAV_D = 14.0, 5.6               # the entrance pavilion
WALL_T = 0.08
EXT_T = 0.35                           # outer wall thickness (the footprint is the inner line pushed out by this)

# ---- plan coordinates (x from the left wall, z from the main back wall), shifted to the centred frame below
A0_GAP = WALLS_GAP + 0.3                # the back aisle: 0.3 m extra so watch spots stay clear of the facing cubicle openings
A1_GAP = WALLS_GAP + 0.9                # the front aisle: props stand along the front wall, two builders must still pass (>= 5.2 m clear)
_Z0 = 0.0; _ROW0 = _Z0 + WALL_GAP + HCD; _A0 = (_ROW0 + HCD, _ROW0 + HCD + A0_GAP)
_ROW1 = _A0[1] + HCD; _A1 = (_ROW1 + HCD, _ROW1 + HCD + A1_GAP); _FRONT = _A1[1]
_COLS0 = [LCOL + KERB + HCW + k * PITCH for k in range(5)]
_COLS1 = [_COLS0[0], _COLS0[1], _COLS0[3], _COLS0[4]]
_R = _COLS0[-1] + HCW + WALL_GAP                       # right wall
_LINK = (_COLS0[1] + HCW + KERB, _COLS0[3] - HCW - KERB)  # the link aisle between the two pairs of the front row
LOOP_W = 3.2                                           # a corridor between the office and the front row: the back and front aisles form a loop
_OFF = (0.0, LCOL - LOOP_W, _A0[1], _A0[1] + OFFICE_D)
_PAV0 = round((_LINK[0] + _LINK[1]) / 2 - PAV_W / 2, 2)   # the pavilion is centred on the link
_PAV = (_PAV0, round(_PAV0 + PAV_W, 2), _FRONT, _FRONT + PAV_D)
_ZMIN, _ZMAX = -APSE, _PAV[3]
OX, OZ = _R / 2, (_ZMIN + _ZMAX) / 2
def X(x): return round(x - OX, 3)
def Z(z): return round(z - OZ, 3)
W, D = round(_R / 2, 3), round((_ZMAX - _ZMIN) / 2, 3)

ROWS = [Z(_ROW0), Z(_ROW1)]
COLS = [[X(c) for c in _COLS0], [X(c) for c in _COLS1]]
AISLE_Z = [Z((_A0[0] + _A0[1]) / 2), Z((_A1[0] + _A1[1]) / 2)]
AISLE_X = [X((_LINK[0] + _LINK[1]) / 2)]
OFFICE = [X(_OFF[0]), X(_OFF[1]), Z(_OFF[2]), Z(_OFF[3])]
PAV = [X(_PAV[0]), X(_PAV[1]), Z(_PAV[2]), Z(_PAV[3])]
FRONT_Z = Z(_FRONT); BACK_Z = Z(_Z0); COL_X = X(LCOL)
DOOR_X, DOOR_HW, DOOR_Z = round((PAV[0] + PAV[1]) / 2, 3), 1.6, PAV[3]
# the inner wall line, clockwise seen from above (x right, z down the screen)
POLY = [(-W, -D), (COL_X, -D), (COL_X, BACK_Z), (W, BACK_Z), (W, FRONT_Z), (PAV[1], FRONT_Z), (PAV[1], PAV[3]), (PAV[0], PAV[3]),
        (PAV[0], FRONT_Z), (OFFICE[1], FRONT_Z), (OFFICE[1], OFFICE[3]), (-W, OFFICE[3])]
FLOOR_RECTS = [[-W, W, BACK_Z, OFFICE[3]], [OFFICE[1], W, OFFICE[3], FRONT_Z], [-W, COL_X, -D, BACK_Z], [PAV[0], PAV[1], FRONT_Z, PAV[3]]]
OUTSIDE = [[COL_X, W, -D, BACK_Z], [-W, OFFICE[1], OFFICE[3], D], [OFFICE[1], PAV[0], FRONT_Z, D], [PAV[1], W, FRONT_Z, D]]   # inside the box, outside the building

def inside(x, z, poly=None):
    poly = poly or POLY; c = False
    for i in range(len(poly)):
        (x1, z1), (x2, z2) = poly[i], poly[(i + 1) % len(poly)]
        if (z1 > z) != (z2 > z) and x < x1 + (z - z1) * (x2 - x1) / (z2 - z1): c = not c
    return c
def edges(poly=None):
    """[(a, b, (nx, nz) outward unit normal)] for an axis-aligned polygon"""
    poly = poly or POLY; out = []
    for i in range(len(poly)):
        a, b = poly[i], poly[(i + 1) % len(poly)]; dx, dz = b[0] - a[0], b[1] - a[1]; L = math.hypot(dx, dz)
        n = (dz / L, -dx / L); mx, mz = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        if inside(mx + n[0] * 0.05, mz + n[1] * 0.05, poly): n = (-n[0], -n[1])
        out.append((a, b, n))
    return out
def offset(poly, d):
    """push every edge of an axis-aligned polygon outward by d"""
    E = edges(poly); out = []
    for i in range(len(poly)):
        n1, n2 = E[i - 1][2], E[i][2]
        out.append((round(poly[i][0] + d * (n1[0] + n2[0]), 3), round(poly[i][1] + d * (n1[1] + n2[1]), 3)))
    return out
FOOTPRINT = offset(POLY, EXT_T)

CONSOLE_X = round(-W + 1.5 + 2.15, 3)
CONSOLE_Z = -D + 1.5
OFFICE_DOOR = (round(OFFICE[1] - 1.4, 3), 1.4)                            # door centre x (in the back partition, onto A0) and width
BENCH_Z = round(OFFICE[2] + 0.16 + 0.9, 3)                          # triage's standing spot: 0.9 m off the board's face
DESK_X, DESK_Z = round(-W + 2.2, 3), round(BENCH_Z + 0.88, 3)        # the desk behind it, its north edge 0.9 m off the spot
DESK_HW = 1.1
BOARD = (round(-W + 0.4, 3), round(OFFICE_DOOR[0] - OFFICE_DOOR[1] / 2 - 0.2, 3))   # the triage board: the back partition left of the door
CAB = (round(OFFICE[2] + 3.7, 3), round(OFFICE[3] - 0.3, 3))
POT = (round(-W + 1.45, 3), round(OFFICE[3] - 0.55, 3))                     # the plant: front-left, past the cabinet's end
SIDE_Z = round(AISLE_Z[0] - 2.4, 3)                                 # the forecourt's side-wall variant, north of the office's desk spots
HOLO = (round(DOOR_X + 2.2, 3), round((PAV[2] + PAV[3]) / 2, 3))
DAIS_R = 0.95                                                       # the raised dais under the holo table
HOLO_WALL = [HOLO[0] - DAIS_R, HOLO[0] + DAIS_R, HOLO[1] - DAIS_R, HOLO[1] + DAIS_R]
COLUMNS = []                                                        # structural columns: [x, z, half-size]
for cols, cz in zip(COLS, ROWS):
    for c in range(len(cols) - 1):
        if cols[c + 1] - cols[c] > PITCH + 0.1: continue            # no column across the link (it is an aisle, not a gap)
        gx = round((cols[c] + cols[c + 1]) / 2, 3)
        COLUMNS.append([gx, round(cz + HCD + 0.05, 3), 0.2])        # at the front of the gap between two cubicles
for x in (PAV[0], PAV[1]): COLUMNS.append([x, FRONT_Z, 0.28])        # framing the pavilion's opening
H_MAIN, H_PAV = 4.4, 3.0                                            # exterior: wall heights of the main block and the pavilion (roof slabs 0.2 on top)
# exterior massing (outer lines, exterior-only: the interior stays one floor). Levels: ground roof top LV1, storey height STOREY.
LV1, STOREY = round(H_MAIN + 0.2, 3), 3.4
LV2, LV3 = round(LV1 + STOREY + 0.2, 3), round(LV1 + 2 * (STOREY + 0.2), 3)          # roof tops of the 2nd and 3rd storeys
_E = EXT_T + 0.02
L2 = [round(-W - _E, 3), round(W + _E, 3), round(BACK_Z - _E, 3), round(AISLE_Z[0] + 2.8, 3)]      # 2nd storey over the back wing
LOGGIA = [round(COL_X + 9.5, 3), round(W - 5.0, 3), 1.6]                                # a recessed bay in its front: x0, x1, depth
L3 = [round(COL_X + 2.0, 3), round(W - 3.5, 3), round(BACK_Z - _E, 3), round(BACK_Z + 6.5, 3)]       # 3rd storey, stepped back
L3_OVER = 0.9                                                                           # its roof cantilevers this far at the front and sides
TOWER = [round(-W - _E, 3), round(-W + 4.0, 3), round(-D - _E, 3), round(-D + 4.0, 3)]; TOWER_H = 18.0   # the sign / stair tower
BRIDGE = [TOWER[1], L3[0], round(BACK_Z + 0.5, 3), round(-D + 3.4, 3)]                  # a glazed walkway, tower to 3rd storey
ATR_H, ATR_R, ATR_TEETH = 6.0, 9.0, 4                                                   # the atrium: glass walls up to ATR_H, sawtooth roof ridges at ATR_R
STAIR = [round(PAV[1] + _E + 1.0, 3), round(W - 0.4, 3), round(FRONT_Z + _E + 0.15, 3)]  # the fire stair in the front-right notch: x0, x1, z of its inner lane
ROOF_SIGN = [round((TOWER[0] + TOWER[1]) / 2, 3), round(TOWER_H - 4.6, 3), round(TOWER[3] + 0.03, 3), 1.5, 6.4]   # the tower's lit sign face: centre x, centre y, z, width, height (faces +z)

def cube_local(cx, cz):
    """everything inside one cubicle, from its centre (unchanged since v4)"""
    return {"bench": (round(cx - HCW + 0.66, 3), round(cz + 0.35, 3)), "n": (1.0, 0.0),
            "pod": (round(cx + 1.2, 3), round(cz - 0.95, 3)), "podFace": 0.0,
            "door": (round(cx - 0.4, 3), round(cz + HCD + KERB + AISLE / 2, 3)),
            "mast": (round(cx + 2.2, 3), round(cz - 1.95, 3))}

def seats():
    out = [{"i": 0, "kind": "desk", "bench": (DESK_X, BENCH_Z), "n": (0.0, -1.0),
            "pod": (round(OFFICE[1] - 1.9, 3), round(OFFICE[3] - 1.5, 3)), "podFace": 0.0, "door": (OFFICE_DOOR[0], round(OFFICE[2] - 0.9, 3)),
            "mast": (round(OFFICE[1] - 1.9, 3), round(OFFICE[3] - 0.3, 3)), "cube": -1}]   # on the pod's axis by the front wall: a short straight arm
    i = 1
    for cols, cz in zip(COLS, ROWS):
        for cx in cols:
            s = cube_local(cx, cz); s.update({"i": i, "kind": "cube", "cube": i, "cx": cx, "cz": cz}); out.append(s); i += 1
    return out

def cube_rects(cx, cz):
    t = WALL_T / 2; k = KERB
    return [[cx - HCW - k, cx + HCW + k, cz - HCD - t - k, cz - HCD + t],
            [cx - HCW - t - k, cx - HCW + t, cz - HCD, cz + HCD + k],
            [cx + HCW - t, cx + HCW + t + k, cz - HCD, cz + HCD + k],
            [cx + 1.5, cx + HCW + k, cz + HCD - t, cz + HCD + t + k]]

def walls():
    """rectangles droids may not stand in: [x0, x1, z0, z1]"""
    R = [list(r) for r in OUTSIDE]; t = WALL_T / 2
    for s in seats():
        if s["kind"] == "cube": R += cube_rects(s["cx"], s["cz"])
    for x, z, h in COLUMNS: R.append([x - h, x + h, z - h, z + h])
    cx = CONSOLE_X
    R.append([cx - 2.15, cx + 2.15, -D, CONSOLE_Z])                              # console and its side screens
    R.append([-W, -W + 1.5, -D, -D + 0.9])                                       # back-left corner variant (racks / shelving)
    R.append([-W, -W + 1.1, SIDE_Z - 1.05, SIDE_Z + 1.05])                # side variant against the forecourt's wall
    R.append([W - 1.45, W, FRONT_Z - 1.4, FRONT_Z])                              # front corner variants: the right end of A1 ...
    R.append([PAV[1] - 1.45, PAV[1], PAV[3] - 1.4, PAV[3]])                       # ... and the pavilion's right front corner
    ox0, ox1, oz0, oz1 = OFFICE; dx, dw = OFFICE_DOOR
    R.append([ox0, dx - dw / 2, oz0 - t, oz0 + t]); R.append([dx + dw / 2, ox1 + t, oz0 - t, oz0 + t])   # the back partition on A0, with the door
    R.append([ox1 - t, ox1 + t, oz0, oz1])                                       # the glass side against the first front cubicle
    R.append([DESK_X - DESK_HW, DESK_X + DESK_HW, DESK_Z + 0.02, DESK_Z + 0.8])
    R.append([DESK_X - 1.0, DESK_X + 1.0, DESK_Z + 1.2, DESK_Z + 1.8])
    R.append([BOARD[0], BOARD[1], oz0, oz0 + 0.16])
    R.append([ox0, ox0 + 0.55, CAB[0], CAB[1]])
    R.append([POT[0] - 0.35, POT[0] + 0.35, POT[1] - 0.35, POT[1] + 0.35])
    for sx in (-1, 1): R.append([DOOR_X + sx * 2.4 - 0.12, DOOR_X + sx * 2.4 + 0.12, DOOR_Z - 0.3, DOOR_Z])   # extinguishers by the door
    for p in props(): R.append(prop_rect(p))
    return [[round(v, 3) for v in r] for r in R]

SIZES = {"lockers": (1.1, .55), "vending": (.9, .55), "parts": (1.3, .4), "planter": (1.4, .5), "crates": (1.2, .55), "cooler": (.45, .45),
         "kiosk": (.6, .5), "seat": (1.6, .5), "charger": (.8, .45), "extinguisher": (.42, .3), "infopanel": (.9, .3)}

def props():
    """hall props: [kind, ox, oz, ux, uz, nx, nz, w, d] (o = middle of the back on the wall line, u along it, n out into the room)"""
    P = []; t = WALL_T / 2; sz = SIZES
    back = [("lockers", "vending"), ("parts", "planter"), ("crates", "cooler"), ("kiosk", "seat")]
    for (a, b), cx in zip(back, COLS[1]):          # the outside of the front row's back walls, facing A0
        for kind, lx in ((a, -1.25), (b, 1.2)): P.append([kind, cx + lx, ROWS[1] - HCD - t, 1, 0, 0, -1, *sz[kind]])
    P.append(["infopanel", COLS[1][1] + HCW + t, ROWS[1] - 0.6, 0, 1, 1, 0, *sz["infopanel"]])        # on the link's two cubicle walls
    P.append(["extinguisher", COLS[1][2] - HCW - t, ROWS[1] + 0.4, 0, -1, -1, 0, *sz["extinguisher"]])
    P.append(["storage", W, AISLE_Z[0], 0, -1, -1, 0, 2.6, .8])                  # the right ends of the two row aisles
    P.append(["maintenance", W, AISLE_Z[1], 0, -1, -1, 0, 2.6, .8])
    P.append(["planter", OFFICE[1], FRONT_Z - 0.6, 0, 1, 1, 0, *sz["planter"]])   # the front aisle's west end, in the corner by the loop corridor
    P.append(["charger", (COLS[1][0] + COLS[1][1]) / 2 + 0.2, FRONT_Z, -1, 0, 0, -1, *sz["charger"]])   # low things along A1's front wall
    P.append(["planter", W - 4.6, FRONT_Z, -1, 0, 0, -1, *sz["planter"]])
    P.append(["vendrow", PAV[0], HOLO[1], 0, 1, 1, 0, 2.6, .8])                  # the pavilion: vending on its left, a lounge on its right
    P.append(["lounge", PAV[1], HOLO[1], 0, -1, -1, 0, 2.6, .8])
    P.append(["seat", DOOR_X - 3.4, PAV[3], -1, 0, 0, -1, *sz["seat"]])           # a waiting bench left of the door, a planter in the corner
    P.append(["planter", PAV[0] + 0.7, PAV[3], -1, 0, 0, -1, *sz["planter"]])
    P.append(["seat", HOLO[0], PAV[3] - 0.45, -1, 0, 0, -1, *sz["seat"]])        # a bench facing the holo table
    return [[p[0]] + [round(v, 3) for v in p[1:]] for p in P]

def prop_rect(p):
    kind, ox, oz, ux, uz, nx, nz, w, d = p
    xs = [ox + ux * w / 2, ox - ux * w / 2, ox + ux * w / 2 + nx * d, ox - ux * w / 2 + nx * d]
    zs = [oz + uz * w / 2, oz - uz * w / 2, oz + uz * w / 2 + nz * d, oz - uz * w / 2 + nz * d]
    return [min(xs), max(xs), min(zs), max(zs)]

def spots():
    """idle places: [kind, x, z, facing (rotation.y, null = any), clip, weights {triage, reviewer, builder}, seconds [min, max]]"""
    S = []
    for x in (-1.3, 0.0, 1.3): S.append(["console", round(CONSOLE_X + x, 3), round(CONSOLE_Z + 1.25, 3), math.pi, "work", {"triage": 6, "reviewer": 2, "builder": 1}, [5, 10]])
    for z in (OFFICE[2] - 1.3, OFFICE[2] - 3.1):   # west of the office door line by 2+ m, looking in over the back partition
        S.append(["desk", round(-W + 1.3, 3), round(z, 3), 0.0, "idle", {"triage": 0, "reviewer": 3, "builder": 2}, [4, 8]])
    HR = DAIS_R + 1.3                                                 # 1.25 m clear of the dais: room for a builder to stand and others to pass
    S.append(["holo", round(HOLO[0] + HR, 3), HOLO[1], -math.pi / 2, "idle", {"triage": 2, "reviewer": 3, "builder": 2}, [5, 9]])   # east: off the door's walk line
    S.append(["holo", HOLO[0], round(HOLO[1] - HR, 3), 0.0, "idle", {"triage": 2, "reviewer": 3, "builder": 2}, [5, 9]])           # north, at the pavilion mouth
    for p in props():
        if p[0] in ("vending", "cooler", "lounge", "vendrow", "kiosk"):
            kind, ox, oz, ux, uz, nx, nz, w, d = p; fx, fz = ox + nx * (d + 1.3), oz + nz * (d + 1.3)
            S.append(["look", round(fx, 3), round(fz, 3), math.atan2(-nx, -nz), "idle", {"triage": 1, "reviewer": 2, "builder": 1}, [3, 6]])
    for x, z in ((-W + 4.0, SIDE_Z), ((COLS[1][0] + COLS[1][1]) / 2 + 0.2, FRONT_Z - 2.0), (DOOR_X - 3.4, PAV[2] + 1.4), (W - 3.4, FRONT_Z - 2.6)):
        S.append(["look", round(x, 3), round(z, 3), None, "idle", {"triage": 1, "reviewer": 1, "builder": 1}, [2, 4]])
    return S

def layout():
    return {"W": W, "D": D, "F": F, "aisle": AISLE, "seats": seats(), "walls": walls(), "holoWall": HOLO_WALL, "holo": HOLO,
            "spots": spots(), "cubes": [[s["cx"] - HCW, s["cx"] + HCW, s["cz"] - HCD, s["cz"] + HCD] for s in seats() if s["kind"] == "cube"],
            "deskZone": OFFICE, "consoleZ": CONSOLE_Z, "deskZ": DESK_Z, "officeNum": [round(-W + 3.4, 3), round(OFFICE[3] - 0.9, 3)],
            "consoleX": CONSOLE_X, "bandZ": OFFICE[3], "aisleZ": AISLE_Z, "aisleX": AISLE_X, "kerb": KERB,
            "doorX": DOOR_X, "doorZ": DOOR_Z, "doorW": 2 * DOOR_HW, "colX": COL_X, "backZ": BACK_Z, "frontZ": FRONT_Z,
            "officeDoor": [OFFICE_DOOR[0], OFFICE[2], OFFICE_DOOR[1]], "footprint": FOOTPRINT, "inner": POLY,
            "floorArea": round(sum((r[1] - r[0]) * (r[3] - r[2]) for r in FLOOR_RECTS), 1), "columns": COLUMNS, "roofSign": ROOF_SIGN}

def dump(path, extra=None):
    L = layout(); L.update(extra or {}); json.dump(L, open(path, "w"), indent=0)

if __name__ == "__main__":
    import sys; dump(sys.argv[1])
