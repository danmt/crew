# Checks a layout.json the way the page navigates it: 25 cm cells, clearance to the wall rects and the room walls,
# other droids' cubicles and the office off limits. Usage: python3 navcheck5.py layout.json [doorX ...]
import json, math, sys, heapq
L = json.load(open(sys.argv[1])); W, D = L["W"], L["D"]; C = 0.25
nx, nz = round(2 * W / C), round(2 * D / C)
rects = L["walls"] + [L["holoWall"]]
def cubeAt(x, z):
    for i, b in enumerate(L["cubes"]):
        if b[0] < x < b[1] and b[2] < z < b[3]: return i + 1
    q = L["deskZone"]; return -1 if q[0] < x < q[1] and q[2] < z < q[3] else 0
def pt(i, j): return -W + (i + .5) * C, -D + (j + .5) * C
clr = [[0.0] * nx for _ in range(nz)]; cub = [[0] * nx for _ in range(nz)]
for j in range(nz):
    for i in range(nx):
        x, z = pt(i, j); m = min(x + W, W - x, z + D, D - z)
        for r in rects:
            q = math.hypot(max(r[0] - x, 0, x - r[1]), max(r[2] - z, 0, z - r[3]))
            if q < m: m = q
        clr[j][i] = m; cub[j][i] = cubeAt(x, z)
def cell(x, z): return int((x + W) // C), int((z + D) // C)
def path(a, b, r, own):
    """Dijkstra length from a to b for a droid of radius r allowed in cube `own` (and the start/goal cells' own)"""
    S, G = cell(*a), cell(*b); allow = {0, own, cub[S[1]][S[0]], cub[G[1]][G[0]]}
    def ok(i, j):
        if not (0 <= i < nx and 0 <= j < nz): return False
        x, z = pt(i, j)
        if cub[j][i] not in allow: return False
        return clr[j][i] >= r or math.hypot(x - a[0], z - a[1]) < .9 or math.hypot(x - b[0], z - b[1]) < .9
    dist = {S: 0}; h = [(0, S)]
    while h:
        d, k = heapq.heappop(h)
        if k == G: return d * C
        if d > dist.get(k, 1e9): continue
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                if not di and not dj: continue
                kk = (k[0] + di, k[1] + dj)
                if not ok(*kk) or (di and dj and (not ok(k[0] + di, k[1]) or not ok(k[0], k[1] + dj))): continue
                nd = d + (1.414 if di and dj else 1)
                if nd < dist.get(kk, 1e9): dist[kk] = nd; heapq.heappush(h, (nd, kk))
    return None
def clearAt(x, z): i, j = cell(x, z); return clr[j][i]
pods = [s["pod"] for s in L["seats"]]
doorX = L["doorX"]; ENTRY = (doorX, D - 0.4)
bad = 0
print("seat  door->reach r.46 / builder r1.29   door->bench(own) r.46   door->pod(own)")
for s in L["seats"]:
    own = s["cube"]; bx, bz = s["bench"]; n = s["n"]; work = (bx + n[0] * .55, bz + n[1] * .55)
    a = path(ENTRY, s["door"], .46, 0); ab = path(ENTRY, s["door"], 1.29, 0)
    b = path(s["door"], work, .46, own); c = path(s["door"], s["pod"], .46, own)
    if a is None or b is None or c is None: bad += 1
    print(f"{s['i']:>3}  {a and round(a,1)!s:>6} / {ab and round(ab,1)!s:>6}   {b and round(b,1)!s:>6}   {c and round(c,1)!s:>6}   door clr {clearAt(*s['door']):.2f}")
print("spot                          reach r.46  builder r1.29  clearance  in cube/office  near pod")
for q in L["spots"]:
    x, z = q[1], q[2]; a = path(ENTRY, (x, z), .46, 0); ab = path(ENTRY, (x, z), 1.29, 0)
    inz = cubeAt(x, z); np_ = min(math.hypot(x - p[0], z - p[1]) for p in pods)
    flag = a is None or inz != 0 or np_ < 1.0 + .42 or clearAt(x, z) < .42
    bad += flag
    print(f"{q[0]:>8} {x:7.2f} {z:7.2f}   {a and round(a,1)!s:>8}  {ab and round(ab,1)!s:>8}   {clearAt(x,z):6.2f}   {inz:>3}   {np_:5.2f} {'BAD' if flag else ''}")
print("problems:", bad)
for dx in [float(v) for v in sys.argv[2:]]:
    e = (dx, D - 0.4); ps = [path(e, s["door"], .46, 0) for s in L["seats"]] + [path(e, (q[1], q[2]), .46, 0) for q in L["spots"]]
    ps = [p for p in ps if p is not None]
    print(f"door at x={dx:6.2f}: mean path to the 10 seat doors {sum(ps[:10])/10:5.1f} m, to all seat doors + spots {sum(ps)/len(ps):5.1f} m, worst {max(ps):5.1f} m")
