# Crew room v4 layout, shared by the Blender kit (room4.py) and the page (layout.json).
# Three.js room coordinates: x across, z toward the door (+z), y up; floor top y = F.
# Back row (z = -D): [ the fleet's name and its screen (the console) | the manager's office (the room's one triage) ].
# Then a 3x3 grid of cubicles, each opening toward the door with an aisle in front, aisles between the columns. Front: the door.
import json, math
F = 0.2
CW, CD = 5.2, 4.6                      # cubicle size (x, z)
HCW, HCD = CW / 2, CD / 2
KERB = 0.3                             # a raised margin around every cubicle's outside; droids keep off it
AISLE = 5.4                            # clear width between kerbs: two builders (2.5 m each) side by side, with room to spare
WALLS_GAP = AISLE + 2 * KERB           # wall to wall across an aisle
COLS = [-(CW + WALLS_GAP), 0.0, CW + WALLS_GAP]   # three separate cubicles with a vertical aisle between each pair
W = round(COLS[-1] + HCW + 0.2, 2)     # inner half-width: the outer cubicles stand against the side walls
BAND = 4.8                             # the back row's depth
_len = BAND + WALLS_GAP + 3 * (CD + WALLS_GAP)   # back row, back aisle, 3 rows each with its aisle; the last aisle meets the front wall (no dead strip)
D = round(_len / 2, 2)                 # inner half-depth
BAND_Z = round(-D + BAND, 2)           # its front: the office's glass, and the line the back aisle starts from
CONSOLE_Z = -D + 1.5                   # console front face
ROWS = [BAND_Z + WALLS_GAP + HCD + k * (CD + WALLS_GAP) for k in range(3)]   # cubicle centres, back to front
LAST_AISLE = ROWS[2] + HCD + WALLS_GAP
# the back row: the console with the fleet's name on the left, the fleet manager's glass office on the right
OFFICE = [1.2, W, -D, BAND_Z]                               # x0, x1, z0 (back wall), z1 (its glass front, toward the cubicles)
CONSOLE_X = round((-W + OFFICE[0]) / 2, 2)                  # the console and the sign are centred on the left part
OFFICE_DOOR = (5.6, 1.4)                                    # door centre x (on the right vertical aisle) and width
DESK_X, DESK_Z = 8.6, round(-D + 1.5, 2)                    # desk front edge centre; the triage stands on its -z side, facing out over the floor
DESK_HW = 1.1
WALL_T = 0.08

def cube_local(cx, cz):
    """everything inside one cubicle, from its centre"""
    return {
        "bench": (cx - HCW + 0.66, cz + 0.35),    # bench front-edge centre; it backs onto the left wall
        "n": (1.0, 0.0),                          # from the bench toward the droid
        "pod": (cx + 1.2, cz - 0.95), "podFace": 0.0,
        "door": (cx - 0.4, cz + HCD + KERB + AISLE / 2),  # in the aisle, in front of the opening
        "mast": (cx + 2.2, cz - 1.95),
    }

def seats():
    out = [{"i": 0, "kind": "desk", "bench": (DESK_X, DESK_Z), "n": (0.0, -1.0),
            "pod": (12.3, -D + 1.55), "podFace": 0.0, "door": (OFFICE_DOOR[0], BAND_Z + 0.9), "mast": (13.45, -D + 0.5), "cube": -1}]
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
    R.append([-W, -(W - 1.6), -D, -D + 0.9])                                     # back-left corner racks / shelving
    for s in (-1, 1):
        R.append(sorted([cx + s * 2.6, cx + s * 4.7]) + [-D, -D + 1.1])           # beside the console
        R.append(sorted([s * (W - 1.45), s * W]) + [D - 1.4, D])                 # front corner props
    ox0, ox1, oz0, oz1 = OFFICE; dx, dw = OFFICE_DOOR
    R.append([ox0 - t, dx - dw / 2, oz1 - t, oz1 + t]); R.append([dx + dw / 2, ox1, oz1 - t, oz1 + t])   # the glass front, with its door
    R.append([ox0 - t, ox0 + t, oz0, oz1])                                       # the glass side, toward the console
    R.append([DESK_X - DESK_HW, DESK_X + DESK_HW, DESK_Z + 0.02, DESK_Z + 0.8])    # the desk
    R.append([DESK_X - 1.0, DESK_X + 1.0, DESK_Z + 1.2, DESK_Z + 1.8])            # visitor chairs in front of it
    R.append([2.0, 6.2, oz0, oz0 + 0.45])                                        # the triage board on the back wall
    R.append([ox1 - 0.55, ox1, oz0 + 2.75, oz1 - 0.2])                           # the low cabinet along the side wall
    for p in props(): R.append(prop_rect(p))                                     # hall props
    return R

def props():
    """hall props standing outside the cubicles: [kind, ox, oz, ux, uz, nx, nz, w, d]
    (o = the middle of the prop's back on the wall/kerb line, u = along the wall, n = outward into the aisle; w along u, d along n)"""
    P = []; t = WALL_T / 2
    back = [("lockers", "vending"), ("parts", "planter"), ("crates", "cooler"), ("kiosk", "seat"), ("vending", "crates"),
            ("planter", "charger"), ("seat", "parts"), ("cooler", "lockers"), ("charger", "kiosk")]
    sizes = {"lockers": (1.1, .55), "vending": (.9, .55), "parts": (1.3, .4), "planter": (1.4, .5), "crates": (1.2, .55), "cooler": (.45, .45),
             "kiosk": (.6, .5), "seat": (1.6, .5), "charger": (.8, .45), "extinguisher": (.42, .3), "infopanel": (.9, .3)}
    n = 0
    for r, cz in enumerate(ROWS):
        for c, cx in enumerate(COLS):
            a, b = back[n]; n += 1
            for kind, lx in ((a, -1.25), (b, 1.2)):
                w, d = sizes[kind]
                P.append([kind, cx + lx, cz - HCD - t, 1, 0, 0, -1, w, d])      # on the outside of the cubicle's back wall
            if c < 2:   # the vertical aisle to its right: one small thing on each facing side wall
                k1, k2 = ("extinguisher", "infopanel") if (r + c) % 2 == 0 else ("infopanel", "extinguisher")
                P.append([k1, cx + HCW + t, cz - 0.9, 0, 1, 1, 0, *sizes[k1]])
                P.append([k2, COLS[c + 1] - HCW - t, cz + 0.4, 0, -1, -1, 0, *sizes[k2]])
    # aisle ends against the side walls: bigger set pieces
    ends = ["lounge", "storage", "maintenance", "vendrow"]
    zc = [BAND_Z + WALLS_GAP / 2] + [cz + HCD + WALLS_GAP / 2 for cz in ROWS]
    for j, z in enumerate(zc):
        for sx in (-1, 1):
            kind = ends[(j + (sx > 0) * 2) % 4]
            P.append([kind, sx * W, z, 0, -sx, -sx, 0, 2.6, .8])
    return P

def prop_rect(p):
    kind, ox, oz, ux, uz, nx, nz, w, d = p
    xs = [ox + ux * w / 2, ox - ux * w / 2, ox + ux * w / 2 + nx * d, ox - ux * w / 2 + nx * d]
    zs = [oz + uz * w / 2, oz - uz * w / 2, oz + uz * w / 2 + nz * d, oz - uz * w / 2 + nz * d]
    return [min(xs), max(xs), min(zs), max(zs)]

HOLO = (6.4, round(D - 1.6, 2))
HOLO_WALL = [HOLO[0] - 0.75, HOLO[0] + 0.75, HOLO[1] - 0.75, HOLO[1] + 0.75]

def spots():
    """idle places: [kind, x, z, facing (rotation.y, null = any), clip, weights {triage, reviewer, builder}, seconds [min, max]]"""
    S = []
    for x in (-1.3, 0.0, 1.3): S.append(["console", CONSOLE_X + x, CONSOLE_Z + 0.6, math.pi, "work", {"triage": 6, "reviewer": 2, "builder": 1}, [5, 10]])
    for x in (OFFICE_DOOR[0] - 1.7, OFFICE_DOOR[0] + 1.9): S.append(["desk", x, BAND_Z + 0.95, math.pi, "idle", {"triage": 0, "reviewer": 3, "builder": 2}, [4, 8]])   # at the office's glass, facing in
    S.append(["holo", HOLO[0] - 1.45, HOLO[1], math.pi / 2, "idle", {"triage": 2, "reviewer": 3, "builder": 2}, [5, 9]])
    S.append(["holo", HOLO[0], HOLO[1] - 1.45, 0.0, "idle", {"triage": 2, "reviewer": 3, "builder": 2}, [5, 9]])
    for p in props():   # droids hang around the vending machines, coolers and lounges
        if p[0] in ("vending", "cooler", "lounge", "vendrow", "kiosk"):
            kind, ox, oz, ux, uz, nx, nz, w, d = p; fx, fz = ox + nx * (d + 0.75), oz + nz * (d + 0.75)
            S.append(["look", round(fx, 2), round(fz, 2), math.atan2(-nx, -nz), "idle", {"triage": 1, "reviewer": 2, "builder": 1}, [3, 6]])
    for x, z in ((-(W - 2.2), -D + 2.4), (W - 2.2, BAND_Z + WALLS_GAP / 2), (W - 2.4, D - 2.2), (-(W - 2.4), D - 2.2), (2.6, D - 1.9)): S.append(["look", x, z, None, "idle", {"triage": 1, "reviewer": 1, "builder": 1}, [2, 4]])
    return S

def dump(path):
    json.dump({"W": W, "D": D, "F": F, "aisle": AISLE, "seats": seats(), "walls": walls(), "holoWall": HOLO_WALL, "holo": HOLO,
               "spots": spots(), "cubes": [[s["cx"] - HCW, s["cx"] + HCW, s["cz"] - HCD, s["cz"] + HCD] for s in seats() if s["kind"] == "cube"],
               "deskZone": OFFICE, "consoleZ": CONSOLE_Z, "deskZ": DESK_Z, "officeNum": [OFFICE_DOOR[0] + 1.4, BAND_Z - 0.7], "consoleX": CONSOLE_X, "bandZ": BAND_Z,
               "aisleZ": [BAND_Z + WALLS_GAP / 2] + [cz + HCD + WALLS_GAP / 2 for cz in ROWS],
               "aisleX": [(COLS[j] + COLS[j + 1]) / 2 for j in range(2)], "kerb": KERB}, open(path, "w"), indent=0)

if __name__ == "__main__":
    import sys; dump(sys.argv[1])
