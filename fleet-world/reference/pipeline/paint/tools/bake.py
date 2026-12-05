#!/usr/bin/env python3
"""bake.py <workdir> <recipe.json>  (run with paint/venv python)
Reads dump.mjs output (decoded quantized prims), unwraps the listed primitives into ONE atlas (xatlas),
duplicates seam vertices (raw quantized attributes copied bit-exact), and bakes a procedural worn-paint
baseColor (sRGB) + metallicRoughness texture from the geometry itself:
  convex sharp edges -> paint chips showing dark steel; concave edges -> grime; low parts -> dust;
  vertical scuff streaks, fine noise, per-panel value jitter. Panels vs frame are chosen per material and
  per connected part (recipe rules). Writes <workdir>/out/: p<pi>_*.bin, basecolor.png, mr.png, roles.json."""
import json, sys, os, numpy as np, xatlas
from PIL import Image, ImageFilter
wd, recipe = sys.argv[1], json.load(open(sys.argv[2]))
R = recipe.get('res', 512); SS = 2; RS = R * SS
m = json.load(open(wd + '/meta.json')); B = np.array(m['bind0']).reshape(4, 4).T
os.makedirs(wd + '/out', exist_ok=True)
DT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5126: np.float32}
prims = []; P = []; F = []; N = []; J = []; W = []; off = 0
for e in m['prims']:
    raw = {s: np.fromfile(f"{wd}/p{e['pi']}_{s}.bin", dtype=DT[a['componentType']]).reshape(-1, a['elem']) for s, a in e['attrs'].items()}
    pos = (B @ np.c_[raw['POSITION'] / 32767.0, np.ones(len(raw['POSITION']))].T).T[:, :3]
    idx = np.fromfile(f"{wd}/p{e['pi']}_indices.bin", dtype=np.uint32).reshape(-1, 3)
    prims.append(dict(e=e, raw=raw, off=off, n=len(pos), f0=sum(len(f) for f in F), nf=len(idx)))
    P.append(pos); F.append(idx + off); J.append(raw['JOINTS_0']); W.append(raw['WEIGHTS_0']); off += len(pos)
P = np.vstack(P); F = np.vstack(F); J = np.vstack(J); W = np.vstack(W)
jn = m['jointNames']
SMOOTH = recipe.get('smoothEdges', 0)
NRM = np.vstack([p['raw']['NORMAL'] / 127.0 for p in prims])
# ---------- topology on position-welded vertices ----------
key = np.round(P / 2e-4).astype(np.int64)
_, weld = np.unique(key, axis=0, return_inverse=True); weld = weld.ravel()
WF = weld[F]
v0, v1, v2 = P[F[:, 0]], P[F[:, 1]], P[F[:, 2]]
fn = np.cross(v1 - v0, v2 - v0); area2 = np.linalg.norm(fn, axis=1); fn = fn / np.maximum(area2, 1e-12)[:, None]
fc = (v0 + v1 + v2) / 3
# edges: (face, local edge k opposite vertex k)
E = []
for k in range(3):
    a, b = WF[:, (k + 1) % 3], WF[:, (k + 2) % 3]
    E.append(np.c_[np.minimum(a, b), np.maximum(a, b), np.arange(len(F)), np.full(len(F), k)])
E = np.vstack(E); order = np.lexsort((E[:, 1], E[:, 0])); E = E[order]
edge_kind = np.zeros((len(F), 3), np.int8)  # 0 smooth, 1 convex sharp, 2 concave sharp, 3 open boundary
same = np.r_[False, (E[1:, 0] == E[:-1, 0]) & (E[1:, 1] == E[:-1, 1])]
grp = np.cumsum(~same) - 1
cnt = np.bincount(grp)
first = np.flatnonzero(~same)
for g0 in range(len(first)):
    s = first[g0]; c = cnt[g0]
    if c == 1:
        edge_kind[E[s, 2], E[s, 3]] = 3; continue
    fs = E[s:s + c, 2]
    for i in range(c):
        fi = fs[i]; best = 0
        for j in range(c):
            if i == j: continue
            fj = fs[j]; d = np.dot(fn[fi], fn[fj])
            if d > np.cos(np.radians(32)): continue
            if SMOOTH and d > np.cos(np.radians(SMOOTH)):
                ki, kj = E[s + i, 3], E[s + j, 3]
                ei = {F[fi, (ki + 1) % 3], F[fi, (ki + 2) % 3]}; ej = {F[fj, (kj + 1) % 3], F[fj, (kj + 2) % 3]}
                if ei == ej: continue   # shared (smooth-shaded) vertices: a facet line on a rounded surface, not a crease
            convex = np.dot(fn[fi], fc[fj] - fc[fi]) < 0
            best = max(best, 1 if convex else 2)
        edge_kind[fi, E[s + i, 3]] = best
# connected parts (welded)
parent = np.arange(weld.max() + 1)
def find(x):
    while parent[x] != x:
        parent[x] = parent[parent[x]]; x = parent[x]
    return x
for a, b, c in WF:
    ra, rb, rc = find(a), find(b), find(c); parent[rb] = ra; parent[find(rc)] = ra
part = np.array([find(x) for x in WF[:, 0]])
_, part = np.unique(part, return_inverse=True)
npart = part.max() + 1
parea = np.bincount(part, weights=area2 / 2, minlength=npart)
pmin = np.full((npart, 3), 9.0); pmax = np.full((npart, 3), -9.0)
np.minimum.at(pmin, part, np.minimum(np.minimum(v0, v1), v2)); np.maximum.at(pmax, part, np.maximum(np.maximum(v0, v1), v2))
# dominant joint per face
fj = J[F[:, 0], np.argmax(W[F[:, 0]], axis=1)]
# ---------- roles ----------
mat_of_face = np.concatenate([[p['e']['material']] * p['nf'] for p in prims])
roles = recipe['roles']  # material -> role name
role = np.array([roles.get(x, 'frame') for x in mat_of_face], dtype=object)
for rule in recipe.get('rules', []):
    sel = np.isin(mat_of_face, rule['materials'])
    if 'maxPartArea' in rule: sel &= parea[part] < rule['maxPartArea']
    if 'minPartArea' in rule: sel &= parea[part] >= rule['minPartArea']
    if 'joints' in rule: sel &= np.isin(np.array(jn)[fj], rule['joints'])
    if 'partMaxY' in rule: sel &= pmax[part, 1] < rule['partMaxY']
    if 'partMinYBelow' in rule: sel &= pmin[part, 1] < rule['partMinYBelow']
    if 'partMinY' in rule: sel &= pmin[part, 1] >= rule['partMinY']
    if 'faceMaxY' in rule: sel &= fc[:, 1] < rule['faceMaxY']
    if 'partMaxDim' in rule: sel &= (pmax[part] - pmin[part]).max(1) < rule['partMaxDim']
    role[sel] = rule['role']
print('roles', {r: int((role == r).sum()) for r in set(role)}, 'parts', npart)
# ---------- unwrap ----------
at = xatlas.Atlas(); at.add_mesh(P.astype(np.float32), F.astype(np.uint32))
co = xatlas.ChartOptions(); co.max_iterations = 2
po = xatlas.PackOptions(); po.resolution = R; po.padding = 3; po.bilinear = True; po.texels_per_unit = 0
at.generate(co, po); vm, ind, uv = at[0]
assert len(ind) == len(F)
print('verts', len(P), '->', len(vm), 'charts', at.chart_count)
for p in prims:
    fi = ind[p['f0']:p['f0'] + p['nf']]
    uniq, first_use = np.unique(fi.ravel(), return_index=True)
    uniq = uniq[np.argsort(first_use)]
    loc = np.full(len(vm), -1, np.int64); loc[uniq] = np.arange(len(uniq))
    src = vm[uniq] - p['off']; assert src.min() >= 0 and src.max() < p['n']
    pi = p['e']['pi']
    for s, a in p['raw'].items(): np.ascontiguousarray(a[src]).tofile(f"{wd}/out/p{pi}_{s}.bin")
    np.clip(np.round(uv[uniq] * 65535), 0, 65535).astype(np.uint16).tofile(f"{wd}/out/p{pi}_TEXCOORD_0.bin")
    loc[fi].astype(np.uint32).tofile(f"{wd}/out/p{pi}_indices.bin")
# ---------- noise ----------
rng = np.random.default_rng(recipe.get('seed', 7)); PERM = rng.permutation(4096)
def vnoise(x):
    i = np.floor(x).astype(np.int64); f = x - i; f = f * f * (3 - 2 * f); out = 0
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                h = PERM[(PERM[(PERM[(i[:, 0] + dx) & 4095] + i[:, 1] + dy) & 4095] + i[:, 2] + dz) & 4095] / 4095.0
                w = (f[:, 0] if dx else 1 - f[:, 0]) * (f[:, 1] if dy else 1 - f[:, 1]) * (f[:, 2] if dz else 1 - f[:, 2])
                out = out + h * w
    return out
def fbm(x, o=4):
    s, a, t = 0, 0.5, 0
    for k in range(o): s += a * vnoise(x * (2 ** k) + 17.3 * k); t += a; a *= 0.5
    return s / t
# ---------- rasterize to texel samples ----------
TU = uv[ind] * RS  # (F,3,2) texel coords
samples = []  # (texel y, x, face, b0, b1, b2)
for f in range(len(F)):
    t = TU[f]; x0, y0 = np.floor(t.min(0)).astype(int) - 1; x1, y1 = np.ceil(t.max(0)).astype(int) + 1
    xs, ys = np.meshgrid(np.arange(max(x0, 0), min(x1, RS)), np.arange(max(y0, 0), min(y1, RS)))
    if xs.size == 0: continue
    px = np.c_[xs.ravel() + .5, ys.ravel() + .5]
    a, b, c = t; d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
    if abs(d) < 1e-12: continue
    l0 = ((b[1] - c[1]) * (px[:, 0] - c[0]) + (c[0] - b[0]) * (px[:, 1] - c[1])) / d
    l1 = ((c[1] - a[1]) * (px[:, 0] - c[0]) + (a[0] - c[0]) * (px[:, 1] - c[1])) / d
    l2 = 1 - l0 - l1; ok = (l0 >= -.02) & (l1 >= -.02) & (l2 >= -.02)
    if ok.any(): samples.append(np.c_[px[ok, 1] - .5, px[ok, 0] - .5, np.full(ok.sum(), f), l0[ok], l1[ok], l2[ok]])
S = np.vstack(samples); ty, tx, sf = S[:, 0].astype(int), S[:, 1].astype(int), S[:, 2].astype(int); bc = np.clip(S[:, 3:6], 0, 1)
pos = bc[:, :1] * v0[sf] + bc[:, 1:2] * v1[sf] + bc[:, 2:3] * v2[sf]
# distance to each triangle edge k (opposite vertex k) = b_k * height_k
el = np.stack([np.linalg.norm(v1 - v2, axis=1), np.linalg.norm(v2 - v0, axis=1), np.linalg.norm(v0 - v1, axis=1)], 1)
hk = area2[:, None] / np.maximum(el, 1e-9)
dist = bc * hk[sf]
ek = edge_kind[sf]
BIG = 9.0
dvx = np.where((ek == 1) | (ek == 3), dist, BIG).min(1)
dcc = np.where(ek == 2, dist, BIG).min(1)
# per-vertex convexity (smooth surfaces): mean of n.(p - q)/|p - q|^2 over edge neighbours, welded
kv = np.zeros(len(P)); kc = np.zeros(len(P))
for a_, b_ in ((0, 1), (1, 2), (2, 0), (1, 0), (2, 1), (0, 2)):
    A, Bv = F[:, a_], F[:, b_]; dpos = P[A] - P[Bv]; l2 = np.maximum((dpos ** 2).sum(1), 1e-8)
    np.add.at(kv, weld[A], (NRM[A] * dpos).sum(1) / l2 * 2); np.add.at(kc, weld[A], 1)
kw = kv / np.maximum(kc, 1)
curv = (bc * kw[weld[F[sf]]]).sum(1)   # 1/m, positive = convex
# ---------- shading ----------
def srgb2lin(h): c = np.array([int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]); return np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)
def lin2srgb(c): c = np.clip(c, 0, 1); return np.where(c <= .0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - .055)
PAL = recipe['palette']  # role -> {color, metal, rough, wear(0..1), steel}
steel = srgb2lin(recipe.get('steel', '#2a2d31')); bare = srgb2lin(recipe.get('bare', '#5d6064'))
grime_c = srgb2lin(recipe.get('grime', '#1d1a16')); dust_c = srgb2lin(recipe.get('dust', '#6b6253'))
srole = role[sf]
col = np.zeros((len(S), 3)); met = np.zeros(len(S)); rough = np.zeros(len(S)); paintmask = np.zeros(len(S))
for r, spec in PAL.items():
    s = srole == r
    col[s] = srgb2lin(spec['color']); met[s] = spec['metal']; rough[s] = spec['rough']; paintmask[s] = spec.get('wear', 1.0)
# per-part value jitter + fine mottling
pj = (np.random.default_rng(3).random(npart) - .5) * recipe.get('partJitter', .14)
n1 = fbm(pos * 9.0); n2 = fbm(pos * 38.0, 3); n3 = fbm(pos * 140.0, 2)
col *= (1 + pj[part[sf]])[:, None] * (1 + (n2 - .5) * .30 + (n3 - .5) * .12 + (n1 - .5) * .18)[:, None]
# vertical scuffs / streaks
st = fbm(pos * np.array([90.0, 7.0, 90.0]), 3)
col *= (1 + np.clip(st - .62, 0, 1) * -0.9 * recipe.get('scuff', 1.0) * paintmask)[:, None]
# oil / water streaks running down (recipe 'oil': [threshold, darkening])
if recipe.get('oil'):
    ot, od = recipe['oil']
    ov = fbm(pos * np.array([34.0, 2.5, 34.0]) + 7.7, 4)
    oil = np.clip((ov - ot) / .08, 0, 1) * (paintmask > 0) * (.6 + .4 * n2)
    col = col * (1 - od * oil[:, None]) + srgb2lin('#2a2116') * (od * .5 * oil[:, None])
# edge chips: convex edges, width modulated by noise, plus sparse chips on flats
we = recipe.get('edgeWidth', .010)
chipw = we * (0.15 + 2.2 * fbm(pos * 26.0 + 3.1, 3) ** 2.4) * (0.6 + 0.8 * fbm(pos * 120.0, 2))
chip = (dvx < chipw) | ((fbm(pos * np.array([60.0, 24.0, 60.0]) + 9.7, 4) * .7 + fbm(pos * 160.0 + 2.2, 2) * .3) > recipe.get('flatChip', .80))
if recipe.get('curvChip'):
    cc = recipe['curvChip']   # [curvature 1/m where rounded rims start to chip, strength]
    chip |= (np.clip(curv / cc[0], 0, 3) * cc[1] * fbm(pos * 30.0 + 4.4, 3) ** 1.5) > .55
chip &= paintmask > 0
rim = (dvx < chipw * 1.6) & ~chip & (paintmask > 0)
# bare metal rim right at the edge, dark steel inside the chip
under = np.where((dvx < chipw * .35)[:, None], bare, steel)
for r, spec in PAL.items():
    if 'under' in spec:
        sel = srole == r; uc = srgb2lin(spec['under']); under[sel] = np.where((dvx[sel] < chipw[sel] * .35)[:, None], bare, uc)
col = np.where(chip[:, None], under * (1 + (n3[:, None] - .5) * .3), col)
col = np.where(rim[:, None], col * 1.10, col)
met = np.where(chip, .75, met); rough = np.where(chip, .38, rough)
# grime in concave creases, dust low down
gr = np.clip(1 - dcc / recipe.get('grimeWidth', .022), 0, 1) ** 1.5 * (.55 + .45 * n1)
if recipe.get('curvGrime'):
    cg = recipe['curvGrime']   # [concave curvature 1/m for full grime, strength]
    gr = np.maximum(gr, np.clip(-curv / cg[0], 0, 1) * cg[1] * (.5 + .5 * n1))
low = np.clip((recipe.get('dustY', .35) - pos[:, 1]) / recipe.get('dustY', .35), 0, 1) * (.35 + .65 * fbm(pos * 14.0 + 5, 3))
col = col * (1 - .8 * gr[:, None]) + grime_c * (.8 * gr[:, None])
col = col * (1 - .45 * low[:, None]) + dust_c * (.45 * low[:, None])
rough = np.clip(rough + .25 * gr + .2 * low + (n2 - .5) * .15, .2, .95)
# ---------- splat, downsample, dilate ----------
img = np.zeros((RS, RS, 3)); mr = np.zeros((RS, RS, 3)); wsum = np.zeros((RS, RS))
np.add.at(img, (ty, tx), col); np.add.at(mr[..., 1], (ty, tx), rough); np.add.at(mr[..., 2], (ty, tx), met); np.add.at(wsum, (ty, tx), 1)
cov = wsum > 0; img[cov] /= wsum[cov][:, None]; mr[cov] /= wsum[cov][:, None]
srgb = (lin2srgb(img) * 255).round().astype(np.uint8); mr8 = (np.clip(mr, 0, 1) * 255).round().astype(np.uint8); mr8[..., 0] = 255
def dilate(a, cov, n):
    a = a.astype(np.float32).copy(); cov = cov.copy()
    for _ in range(n):
        acc = np.zeros_like(a); c = np.zeros(cov.shape, np.float32)
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (-1, -1), (1, -1), (-1, 1)):
            acc += np.roll(np.roll(a * cov[..., None], dy, 0), dx, 1); c += np.roll(np.roll(cov, dy, 0), dx, 1)
        new = (~cov) & (c > 0); a[new] = acc[new] / c[new][:, None]; cov = cov | new
    return a
srgb = dilate(srgb, cov, 8); mr8 = dilate(mr8, cov, 8)
def pushpull(a, cov):
    # fill every uncovered texel from coarser averages of the covered ones, so small mips never pull in black
    a = a.astype(np.float32); cov = cov.astype(np.float32)
    if a.shape[0] <= 1: return a
    h = a.shape[0] // 2
    w4 = cov.reshape(h, 2, h, 2).sum((1, 3)); s4 = (a * cov[..., None]).reshape(h, 2, h, 2, -1).sum((1, 3))
    lo = np.where(w4[..., None] > 0, s4 / np.maximum(w4, 1e-6)[..., None], 0)
    lo = pushpull(lo, w4 > 0)
    up = lo.repeat(2, 0).repeat(2, 1)
    return np.where(cov[..., None] > 0, a, up)
cov8 = np.zeros(cov.shape, bool)
for dy, dx in [(0, 0)]: cov8 |= cov
cov2 = cov.copy()
for _ in range(8):
    cov2 = cov2 | np.roll(cov2, 1, 0) | np.roll(cov2, -1, 0) | np.roll(cov2, 1, 1) | np.roll(cov2, -1, 1)
srgb = pushpull(srgb, cov2); mr8 = pushpull(mr8, cov2)
Image.fromarray(srgb.clip(0, 255).astype(np.uint8)).resize((R, R), Image.LANCZOS).save(wd + '/out/basecolor.png')
Image.fromarray(mr8.clip(0, 255).astype(np.uint8)).resize((recipe.get('mrRes', 256),) * 2, Image.LANCZOS).save(wd + '/out/mr.png')
json.dump({'prims': [p['e']['pi'] for p in prims]}, open(wd + '/out/roles.json', 'w'))
print('baked', len(S), 'samples', 'wear stats: chip %.1f%% grime %.3f dust %.3f' % (100 * chip[paintmask > 0].mean(), gr[paintmask > 0].mean(), low[paintmask > 0].mean()))
