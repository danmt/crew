# Crew room v5 layout (landscape, 40 x 32 m), shared by the Blender kit (room5.py) and the page (layout.json).
# Three.js room coordinates: x across, z toward the door (+z), y up; floor top y = F.
# Left column (x = -W .. COL_X), back to front: the console bay (the fleet's name sign and its screen, in the back-left corner),
# the manager's glass office (the room's one triage, its door on the left aisle), then the commons (holo table, lounges) by the front.
# Then the left aisle, and the unchanged 3x3 grid of cubicles: the top row backs onto the back wall, each row has its aisle in front,
# the last aisle meets the front wall. The door is in the front wall, on the centre vertical aisle.
import json, math
F = 0.2
CW, CD = 5.2, 4.6                      # cubicle size (x, z)
HCW, HCD = CW / 2, CD / 2
KERB = 0.3                             # a raised margin around every cubicle's outside; droids keep off it
AISLE = 5.4                            # clear width between kerbs: two builders (2.5 m each) side by side, with room to spare
WALLS_GAP = AISLE + 2 * KERB           # wall to wall across an aisle
WALL_GAP = 0.2                         # outer cubicles stand this far off the room wall (as v4)
LCOL = 6.2                             # the left column's width: console bay, office, commons
_wid = LCOL + WALLS_GAP + 3 * CW + 2 * WALLS_GAP + WALL_GAP   # column, left aisle, 3 cubicle columns with 2 aisles between, wall gap
W = round(_wid / 2, 2)                 # inner half-width (20.0)
_len = WALL_GAP + 3 * (CD + WALLS_GAP) # the top row backs onto the back wall; 3 rows each with its aisle in front; the last meets the front wall
D = round(_len / 2, 2)                 # inner half-depth (16.0)
COL_X = round(-W + LCOL, 2)            # the left column's edge: the office's glass side, the left aisle's left side
COLS = [round(COL_X + WALLS_GAP + HCW + k * (CW + WALLS_GAP), 2) for k in range(3)]
ROWS = [round(-D + WALL_GAP + HCD + k * (CD + WALLS_GAP), 2) for k in range(3)]   # cubicle centres, back to front
AISLE_X = [round(COL_X + WALLS_GAP / 2, 2)] + [round((COLS[j] + COLS[j + 1]) / 2, 2) for j in range(2)]   # vertical aisle centre lines
AISLE_Z = [round(cz + HCD + WALLS_GAP / 2, 2) for cz in ROWS]                                            # horizontal aisle centre lines
# the left column
BAY = 5.2                              # the console bay's depth (back wall to the office's back partition)
OFFICE_D = 7.8                         # the office's depth
OZ0 = round(-D + BAY, 2); OZ1 = round(OZ0 + OFFICE_D, 2)
OFFICE = [-W, COL_X, OZ0, OZ1]                              # x0 (side wall), x1 (its glass side, on the left aisle), z0 (back partition), z1 (glass front)
CONSOLE_X = round(-W + 1.5 + 2.15, 2)                       # the console with its side screens, 1.5 m off the side wall (the corner variant stands there)
CONSOLE_Z = -D + 1.5                                        # console front face
OFFICE_DOOR = (AISLE_Z[0], 1.4)                             # door centre z (in the east glass, on the left aisle, facing the first row's aisle) and width
DESK_X, DESK_Z = round(-W + 1.7, 2), round(OZ0 + 1.5, 2)    # desk front edge centre; the triage stands on its -z side, facing out toward the door
DESK_HW = 1.1
BOARD = (-W + 0.3, -W + 3.7)                                # the triage board on the office's back partition, behind the desk
CAB = (OZ0 + 3.6, OZ1 - 0.2)                                # the low cabinet along the side wall
POT = (COL_X - 0.6, OFFICE_DOOR[0] + 1.6)                   # a plant by the door, inside
WALL_T = 0.08
DOOR_X, DOOR_HW = AISLE_X[1], 1.6                           # the room's door: on the centre vertical aisle, the middle of the cubicle grid
HOLO = (round(COL_X - 1.6, 2), round(AISLE_Z[1] + 5.1, 2))  # the holo table in the commons
HOLO_WALL = [HOLO[0] - 0.75, HOLO[0] + 0.75, HOLO[1] - 0.75, HOLO[1] + 0.75]

def cube_local(cx, cz):
    """everything inside one cubicle, from its centre (unchanged from v4)"""
    return {
        "bench": (cx - HCW + 0.66, cz + 0.35),    # bench front-edge centre; it backs onto the left wall
        "n": (1.0, 0.0),                          # from the bench toward the droid
        "pod": (cx + 1.2, cz - 0.95), "podFace": 0.0,
        "door": (cx - 0.4, cz + HCD + KERB + AISLE / 2),  # in the aisle, in front of the opening
        "mast": (cx + 2.2, cz - 1.95),
    }

def seats():
    out = [{"i": 0, "kind": "desk", "bench": (DESK_X, DESK_Z), "n": (0.0, -1.0),
            "pod": (COL_X - 1.4, round(OZ0 + 1.2, 2)), "podFace": 0.0, "door": (round(COL_X + 0.9, 2), OFFICE_DOOR[0]),
            "mast": (round(COL_X - 0.45, 2), round(OZ0 + 0.35, 2)), "cube": -1}]
    i = 1
    for r, cz in enumerate(ROWS):
        for c, cx in enumerate(COLS):
            s = cube_local(cx, cz); s.update({"i": i, "kind": "cube", "cube": i, "cx": cx, "cz": cz}); out.append(s); i += 1
    return out

def walls():
    """rectangles droids may not stand in: [x0, x1, z0, z1]"""
    R = []
    t = WALL_T / 2
    k = KERB
    for cz in ROWS:
        for cx in COLS:   # each cubicle: back and side walls with the kerb outside them, the stub in front of the pod
            R.append([cx - HCW - k, cx + HCW + k, cz - HCD - t - k, cz - HCD + t])
            R.append([cx - HCW - t - k, cx - HCW + t, cz - HCD, cz + HCD + k])
            R.append([cx + HCW - t, cx + HCW + t + k, cz - HCD, cz + HCD + k])
            R.append([cx + 1.5, cx + HCW + k, cz + HCD - t, cz + HCD + t + k])
    cx = CONSOLE_X
    R.append([cx - 2.15, cx + 2.15, -D, CONSOLE_Z])                              # console and its side screens
    R.append([-W, -W + 1.5, -D, -D + 0.9])                                       # back-left corner variant: racks / shelving
    R.append([cx + 2.6, cx + 4.7, -D, -D + 1.1])                                 # side variant, in the left aisle's back pocket
    for s in (-1, 1):
        R.append(sorted([s * (W - 1.45), s * W]) + [D - 1.4, D])                 # front corner variants
    ox0, ox1, oz0, oz1 = OFFICE; dz, dw = OFFICE_DOOR
    R.append([ox0, ox1 + t, oz0 - t, oz0 + t])                                   # the back partition (the triage board's wall)
    R.append([ox0, ox1 + t, oz1 - t, oz1 + t])                                   # the glass front
    R.append([ox1 - t, ox1 + t, oz0, dz - dw / 2]); R.append([ox1 - t, ox1 + t, dz + dw / 2, oz1])   # the glass side on the aisle, with its door
    R.append([DESK_X - DESK_HW, DESK_X + DESK_HW, DESK_Z + 0.02, DESK_Z + 0.8])    # the desk
    R.append([DESK_X - 1.0, DESK_X + 1.0, DESK_Z + 1.2, DESK_Z + 1.8])            # visitor chairs in front of it
    R.append([BOARD[0], BOARD[1], oz0, oz0 + 0.16])                              # the triage board on the back partition
    R.append([ox0, ox0 + 0.55, CAB[0], CAB[1]])                                  # the low cabinet along the side wall
    R.append([POT[0] - 0.35, POT[0] + 0.35, POT[1] - 0.35, POT[1] + 0.35])       # the plant by the door
    R.append([DOOR_X - 2.4 - 0.12, DOOR_X - 2.4 + 0.12, D - 0.3, D])       # extinguishers on the front wall by the door
    R.append([DOOR_X + 2.4 - 0.12, DOOR_X + 2.4 + 0.12, D - 0.3, D])
    for p in props(): R.append(prop_rect(p))                                     # hall props
    return R

SIZES = {"lockers": (1.1, .55), "vending": (.9, .55), "parts": (1.3, .4), "planter": (1.4, .5), "crates": (1.2, .55), "cooler": (.45, .45),
         "kiosk": (.6, .5), "seat": (1.6, .5), "charger": (.8, .45), "extinguisher": (.42, .3), "infopanel": (.9, .3)}

def props():
    """hall props standing outside the cubicles: [kind, ox, oz, ux, uz, nx, nz, w, d]
    (o = the middle of the prop's back on the wall/kerb line, u = along the wall, n = outward into the aisle; w along u, d along n)"""
    P = []; t = WALL_T / 2; sz = SIZES
    # the outside of the back wall of the middle and front rows' cubicles (the top row backs onto the room wall)
    back = [("lockers", "vending"), ("parts", "planter"), ("crates", "cooler"),
            ("kiosk", "seat"), ("vending", "crates"), ("cooler", "lockers")]
    n = 0
    for r, cz in enumerate(ROWS[1:]):
        for c, cx in enumerate(COLS):
            a, b = back[n]; n += 1
            for kind, lx in ((a, -1.25), (b, 1.2)):
                P.append([kind, cx + lx, cz - HCD - t, 1, 0, 0, -1, *sz[kind]])
    # the side walls along the vertical aisles: one small thing on each facing wall, the left aisle too
    for r, cz in enumerate(ROWS):
        k0 = ("infopanel", "extinguisher")[r % 2]
        P.append([k0, COLS[0] - HCW - t, cz + 0.2, 0, -1, -1, 0, *sz[k0]])
        for c in range(2):
            k1, k2 = ("extinguisher", "infopanel") if (r + c) % 2 == 0 else ("infopanel", "extinguisher")
            P.append([k1, COLS[c] + HCW + t, cz - 0.9, 0, 1, 1, 0, *sz[k1]])
            P.append([k2, COLS[c + 1] - HCW - t, cz + 0.4, 0, -1, -1, 0, *sz[k2]])
    # bigger set pieces: the back ends of the two vertical aisles between the cubicles, the right ends of the three row aisles, and the commons' side wall
    for x, kind in zip(AISLE_X[1:], ("lounge", "vendrow")):
        P.append([kind, x, -D, -1, 0, 0, 1, 2.6, .8])
    for z, kind in zip(AISLE_Z, ("storage", "maintenance", "storage")):
        P.append([kind, W, z, 0, -1, -1, 0, 2.6, .8])
    for z, kind in zip(COMMONS_Z, ("vendrow", "maintenance", "lounge")):
        P.append([kind, -W, z, 0, 1, 1, 0, 2.6, .8])
    # small things between them on the commons' wall, and a waiting bench against the office's glass front
    for z, kind in ((AISLE_Z[1] + 0.2, "lockers"), (HOLO[1], "planter"), (D - 3.0, "charger")):
        P.append([kind, -W, z, 0, 1, 1, 0, *sz[kind]])
    P.append(["seat", COL_X - 2.4, OZ1 + t, 1, 0, 0, 1, *sz["seat"]])
    P.append(["seat", HOLO[0], HOLO[1] + 2.4, -1, 0, 0, -1, *sz["seat"]])          # a bench facing the holo table
    return P

COMMONS_Z = [round(OZ1 + 3.0, 2), round(OZ1 + 8.0, 2), round(OZ1 + 13.0, 2)]   # the commons' set pieces along the side wall

def prop_rect(p):
    kind, ox, oz, ux, uz, nx, nz, w, d = p
    xs = [ox + ux * w / 2, ox - ux * w / 2, ox + ux * w / 2 + nx * d, ox - ux * w / 2 + nx * d]
    zs = [oz + uz * w / 2, oz - uz * w / 2, oz + uz * w / 2 + nz * d, oz - uz * w / 2 + nz * d]
    return [min(xs), max(xs), min(zs), max(zs)]

def spots():
    """idle places: [kind, x, z, facing (rotation.y, null = any), clip, weights {triage, reviewer, builder}, seconds [min, max]]"""
    S = []
    for x in (-1.3, 0.0, 1.3): S.append(["console", round(CONSOLE_X + x, 2), CONSOLE_Z + 0.6, math.pi, "work", {"triage": 6, "reviewer": 2, "builder": 1}, [5, 10]])
    for z in (OFFICE_DOOR[0] - 1.9, OFFICE_DOOR[0] + 1.9):   # at the office's glass side, facing in
        S.append(["desk", round(COL_X + 0.95, 2), round(z, 2), -math.pi / 2, "idle", {"triage": 0, "reviewer": 3, "builder": 2}, [4, 8]])
    S.append(["holo", HOLO[0] - 1.45, HOLO[1], math.pi / 2, "idle", {"triage": 2, "reviewer": 3, "builder": 2}, [5, 9]])
    S.append(["holo", HOLO[0], round(HOLO[1] - 1.45, 2), 0.0, "idle", {"triage": 2, "reviewer": 3, "builder": 2}, [5, 9]])
    for p in props():   # droids hang around the vending machines, coolers and lounges
        if p[0] in ("vending", "cooler", "lounge", "vendrow", "kiosk"):
            kind, ox, oz, ux, uz, nx, nz, w, d = p; fx, fz = ox + nx * (d + 0.75), oz + nz * (d + 0.75)
            S.append(["look", round(fx, 2), round(fz, 2), math.atan2(-nx, -nz), "idle", {"triage": 1, "reviewer": 2, "builder": 1}, [3, 6]])
    for x, z in ((AISLE_X[0] + 0.2, -D + 1.9), (HOLO[0] - 1.0, round(AISLE_Z[1] - 0.3, 2)), (HOLO[0] + 0.2, D - 2.6), (W - 3.4, D - 1.3), (AISLE_X[2], -D + 4.0)):
        S.append(["look", round(x, 2), round(z, 2), None, "idle", {"triage": 1, "reviewer": 1, "builder": 1}, [2, 4]])
    return S

def dump(path):
    json.dump({"W": W, "D": D, "F": F, "aisle": AISLE, "seats": seats(), "walls": walls(), "holoWall": HOLO_WALL, "holo": HOLO,
               "spots": spots(), "cubes": [[s["cx"] - HCW, s["cx"] + HCW, s["cz"] - HCD, s["cz"] + HCD] for s in seats() if s["kind"] == "cube"],
               "deskZone": OFFICE, "consoleZ": CONSOLE_Z, "deskZ": DESK_Z, "officeNum": [round(-W + 3.8, 2), round(OZ1 - 0.9, 2)], "consoleX": CONSOLE_X, "bandZ": OZ1,
               "aisleZ": AISLE_Z, "aisleX": AISLE_X, "kerb": KERB,
               # new in v5
               "doorX": DOOR_X, "doorW": 2 * DOOR_HW, "colX": COL_X, "bayZ": OZ0,
               "officeDoor": [COL_X, OFFICE_DOOR[0], OFFICE_DOOR[1]]}, open(path, "w"), indent=0)

if __name__ == "__main__":
    import sys; dump(sys.argv[1])
