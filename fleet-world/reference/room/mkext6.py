# Paints the v6 exterior's texture atlas: ext6_atlas.png (1024 base colour, sRGB), ext6_rough.png (512, roughness in grey),
# ext6_emit.png (512, lit window panes), and ext6.json (atlas regions + the roof units' positions, read by exterior6.py).
# Wear is placed where water and hands put it: grime runs down from sills and parapets, rust bleeds from bolts and vents,
# stress cracks start at window corners, the base is splash-stained, the roof is dirty around its units and along the walk pads.
import json, math, os, random
import numpy as np
from PIL import Image, ImageDraw, ImageFont
HERE = os.path.dirname(os.path.abspath(__file__))
exec(open(os.path.join(HERE, "layout6.py")).read().split('if __name__ == "__main__":')[0])
FONT = next(p for p in ("/home/claude/.local/share/fonts/DejaVuSans-Bold.ttf", "/home/claude/poc/sysroot/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf") if os.path.exists(p))
N = 1024
IMG = np.zeros((N, N, 3), np.float32) + 0.5
RGH = np.zeros((N, N), np.float32) + 0.85
EMI = np.zeros((N, N, 3), np.float32)
# ---------------------------------------------------------------- regions (x0, y0, x1, y1) in atlas pixels
REG = {}
for k in range(4):
    REG[f"main{k}"] = (k * 128, 0, k * 128 + 128, 288); REG[f"main{k + 4}"] = (512 + k * 128, 0, 512 + k * 128 + 128, 288)
    REG[f"pav{k}"] = (k * 128, 292, k * 128 + 128, 492); REG[f"pav{k + 4}"] = (512 + k * 128, 292, 512 + k * 128 + 128, 492)
X0, X1, Z0, Z1 = -W - 0.4, W + 0.4, -D - 0.4, D + 0.4
RH = round(512 * (Z1 - Z0) / (X1 - X0))
REG["roof"] = (0, 500, 512, 500 + RH)
for k in range(3): REG[f"winm{k}"] = (512 + k * 104, 500, 512 + k * 104 + 102, 615)
REG["vent"] = (830, 500, 888, 538)
for k in range(3): REG[f"winp{k}"] = (512 + k * 130, 620, 512 + k * 130 + 128, 697)
for k in range(2): REG[f"winc{k}"] = (512 + k * 158, 702, 512 + k * 158 + 154, 753)
REG["door"] = (512, 758, 794, 912)
REG["band"] = (512, 918, 896, 942)
REG["plinth"] = (512, 948, 896, 972)
REG["solar"] = (0, 914, 200, 1018)                                 # one 2.1 x 1.3 m solar panel: 6 x 4 cells
WIN = {"main": (1.6, 1.75, 3.55), "pav": (2.0, 1.3, 2.5)}          # window width, sill, head (m)
VENT = {"main": (0.9, 2.3, 2.9), "pav": (0.9, 1.7, 2.3)}
HGT = {"main": H_MAIN, "pav": H_PAV}
MODW = 2.6                                                          # the nominal module width the facade texture is painted for
# roof furniture (exterior6.py builds it from here)
TOP = H_MAIN + 0.2
HVAC = [[L3[0] + 9.0, L3[2] + 3.2, 1.1, 0.8, LV3], [L3[0] + 15.5, L3[2] + 3.2, 1.1, 0.8, LV3], [W - 3.0, FRONT_Z - 2.5, 1.1, 0.8, LV1]]   # x, z, half w, half d, base y
SKY = [[COLS[1][0] - HCW, COLS[1][1] + HCW, ROWS[1] - 1.0, ROWS[1] + 1.0], [COLS[1][2] - HCW, COLS[1][3] + HCW, ROWS[1] - 1.0, ROWS[1] + 1.0]]   # on the front terrace
HATCH = [COL_X + 2.5, FRONT_Z - 2.2]
ANT = [(TOWER[0] + TOWER[1]) / 2, (TOWER[2] + TOWER[3]) / 2]
DRAINS = [[W - 0.9, FRONT_Z - 0.9], [COL_X + 0.9, FRONT_Z - 0.9], [-W + 0.9, OFFICE[3] - 0.9], [W - 0.9, L2[3] + 0.9]]
rng = np.random.default_rng(6)

def vnoise(h, w, cell, seed):
    r = np.random.default_rng(seed); g = r.random((h // cell + 3, w // cell + 3)).astype(np.float32)
    im = Image.fromarray(g, "F").resize(((w // cell + 3) * cell, (h // cell + 3) * cell), Image.BICUBIC)
    return np.asarray(im)[cell:cell + h, cell:cell + w]
def fbm(h, w, seed, cells=(48, 24, 12, 6, 3), amp=(0.45, 0.25, 0.15, 0.1, 0.05)):
    return sum(a * vnoise(h, w, max(c, 1), seed + i) for i, (c, a) in enumerate(zip(cells, amp)))
def blend(a, col, alpha):
    alpha = np.clip(alpha, 0, 1)[..., None]; a[:] = a * (1 - alpha) + np.asarray(col, np.float32) * alpha
def text_mask(txt, px, pad=4):
    f = ImageFont.truetype(FONT, px); bb = f.getbbox(txt); im = Image.new("L", (bb[2] - bb[0] + 2 * pad, bb[3] - bb[1] + 2 * pad), 0)
    ImageDraw.Draw(im).text((pad - bb[0], pad - bb[1]), txt, font=f, fill=255); return np.asarray(im, np.float32) / 255
def stamp(a, r, mask, cx, cy, col, alpha, seed, rough=0.6):
    """a faded stencil: the mask, eaten away by noise, centred at (cx, cy) in region pixels"""
    h, w = mask.shape; y0, x0 = int(cy - h / 2), int(cx - w / 2)
    y0c, x0c = max(y0, 0), max(x0, 0); y1c, x1c = min(y0 + h, a.shape[0]), min(x0 + w, a.shape[1])
    m = mask[y0c - y0:y1c - y0, x0c - x0:x1c - x0] * np.clip((vnoise(y1c - y0c, x1c - x0c, 3, seed) - 0.22) * 2.2, 0, 1) * alpha
    blend(a[y0c:y1c, x0c:x1c], col, m); r[y0c:y1c, x0c:x1c] = r[y0c:y1c, x0c:x1c] * (1 - m) + rough * m
def walk(x, y, ang, n, step, jit, seed):
    r = random.Random(seed); P = [(x, y)]
    for _ in range(n):
        ang += r.uniform(-jit, jit); x += step * math.cos(ang); y += step * math.sin(ang); P.append((x, y))
    return P
def draw_line(a, P, width, k, rough=None, r=None):
    """multiply (darken) along a polyline; k < 1 darkens"""
    h, w = a.shape[:2]
    for (x0, y0), (x1, y1) in zip(P, P[1:]):
        n = int(max(abs(x1 - x0), abs(y1 - y0)) * 2) + 1
        for t in np.linspace(0, 1, n):
            x, y = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
            for dx in range(-(width // 2), width - width // 2):
                xi, yi = int(round(x + dx)), int(round(y))
                if 0 <= xi < w and 0 <= yi < h: a[yi, xi] *= k
def paint_line(a, P, width, col, alpha=1.0, r=None, rough=None):
    h, w = a.shape[:2]
    for (x0, y0), (x1, y1) in zip(P, P[1:]):
        n = int(max(abs(x1 - x0), abs(y1 - y0)) * 2) + 1
        for t in np.linspace(0, 1, n):
            x, y = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
            for dx in range(-(width // 2), width - width // 2):
                for dy in range(-(width // 2), width - width // 2):
                    xi, yi = int(round(x + dx)), int(round(y + dy))
                    if 0 <= xi < w and 0 <= yi < h:
                        a[yi, xi] = a[yi, xi] * (1 - alpha) + np.asarray(col) * alpha
                        if r is not None: r[yi, xi] = rough
def streaks(a, r, x0, x1, ytop, length_px, strength, col, seed, seam_boost=None):
    """runs of grime down from a ledge at row ytop, over columns x0..x1: uneven columns, fading with distance"""
    h, w = a.shape[:2]; R = np.random.default_rng(seed)
    cols = np.arange(max(int(x0), 0), min(int(x1), w))
    if not len(cols): return
    c1 = vnoise(1, len(cols) + 8, 3, seed)[0, :len(cols)]; c2 = vnoise(1, len(cols) + 8, 2, seed + 1)[0, :len(cols)]
    for i, x in enumerate(cols):
        s = strength * (0.35 + 0.9 * c1[i] ** 2); L = length_px * (0.35 + 1.1 * c2[i])
        if seam_boost is not None and min(abs(x - 0), abs(x - (w - 1))) < 3: s *= 1.6; L *= 1.5
        ys = np.arange(max(int(ytop), 0), min(int(ytop + L * 2.5), h))
        if not len(ys): continue
        d = (ys - ytop) / max(L, 1); al = s * np.exp(-d * 1.6) * (0.8 + 0.4 * R.random(len(ys)))
        a[ys, x] = a[ys, x] * (1 - al[:, None]) + np.asarray(col) * al[:, None]; r[ys, x] = np.minimum(0.95, r[ys, x] + 0.08 * al)
def rust_run(a, r, x, y, length_px, seed, alpha=0.6, width=2):
    R = random.Random(seed); xs = x
    for i in range(int(length_px)):
        al = alpha * math.exp(-i / (length_px * 0.45)); xs += R.uniform(-0.25, 0.25)
        for dx in range(width):
            xi, yi = int(round(xs + dx)), int(y + i)
            if 0 <= yi < a.shape[0] and 0 <= xi < a.shape[1]:
                a[yi, xi] = a[yi, xi] * (1 - al) + np.array([0.46, 0.25, 0.12]) * al; r[yi, xi] = 0.9

def module(key, kind, windowed, var):
    x0, y0, x1, y1 = REG[key]; a = IMG[y0:y1, x0:x1]; r = RGH[y0:y1, x0:x1]; h, w = a.shape[:2]
    Hm = HGT[kind]; mx = w / MODW; my = h / Hm; Y = lambda m: h - m * my; X = lambda m: m * mx
    seed = 100 + hash(key) % 1000
    tone = np.array([0.70, 0.685, 0.655], np.float32)
    n = fbm(h, w, seed); a[:] = tone * (0.93 + 0.13 * n[..., None]) + (np.random.default_rng(seed).random((h, w, 1)) - 0.5) * 0.035
    r[:] = 0.84 + 0.06 * n
    TS = random.Random(seed + 77)
    a[:] *= TS.uniform(0.84, 1.06)                                                    # module-to-module tone (weathered at different rates)
    a[int(Y(1.2)):, :] *= TS.uniform(0.9, 0.98)                                       # the lower panel, splashed
    a[int(Y(Hm - 0.45)):int(Y(1.2)), :w // 2] *= TS.uniform(0.92, 1.04)              # the two upper half-panels drift apart
    for _ in range(2):                                                                # broad water-run bands from the parapet
        bx = TS.uniform(0, w * 0.8); bw = TS.uniform(0.25, 0.6) * mx; bl = TS.uniform(1.4, 2.6) * my
        xs_ = np.arange(int(bx), min(int(bx + bw), w)); ys_ = np.arange(0, min(int(bl), h))
        if len(xs_) and len(ys_):
            fall = (1 - ys_ / bl)[:, None] * (0.6 + 0.4 * np.sin(np.linspace(0, math.pi, len(xs_))))[None, :]
            a[np.ix_(ys_, xs_)] *= (1 - 0.3 * fall)[..., None]
    # panel seams and bolts
    seams_y = [1.2, Hm - 0.45]; seams_x = [0, w - 1] + ([w // 2] if not windowed else [])
    for sy in seams_y:
        yy = int(Y(sy)); a[yy, :] *= 0.6; a[min(yy + 1, h - 1), :] *= 1.05
    for sx in seams_x: a[:, sx] *= 0.62
    R = random.Random(seed)
    bolts = [(bx, int(Y(sy)) + dy) for sy in seams_y for bx in (4, w - 5) + ((w // 2 - 4, w // 2 + 4) if not windowed else ()) for dy in (-4, 4)]
    for bx, by in bolts:
        a[by:by + 2, bx:bx + 2] *= 0.45
    for bx, by in R.sample(bolts, 1 + var % 3):
        rust_run(a, r, bx, by + 2, R.uniform(0.3, 0.9) * my, seed + bx + by, alpha=0.55)
    if windowed:
        ww, ws, wh = WIN[kind]; wx0, wx1 = X(MODW / 2 - ww / 2), X(MODW / 2 + ww / 2)
        a[int(Y(ws)):int(Y(ws)) + 2, int(wx0) - 2:int(wx1) + 2] *= 0.5               # the sill's shadow
        streaks(a, r, wx0 - 6, wx1 + 6, Y(ws) + 2, 1.0 * my, 0.5, (0.2, 0.18, 0.16), seed)
        if var == 1:                                                                  # hairline stress cracks from the window corners
            draw_line(a, walk(wx0, Y(ws), math.radians(120), 22, 2.0, 0.5, seed), 1, 0.55)
            draw_line(a, walk(wx1, Y(wh), math.radians(-60), 14, 2.0, 0.5, seed + 1), 1, 0.6)
        if var == 2:                                                                  # a repaired crack: sealant over the run, crack showing at its ends
            P = walk(wx1 - 6, Y(ws), math.radians(95), 40, 2.4, 0.45, seed + 2); draw_line(a, P, 2, 0.5)
            Q = P[5:-6]; Q = [(sum(p[0] for p in Q[max(0, i - 3):i + 4]) / len(Q[max(0, i - 3):i + 4]), sum(p[1] for p in Q[max(0, i - 3):i + 4]) / len(Q[max(0, i - 3):i + 4])) for i in range(len(Q))]
            paint_line(a, Q, 3, (0.78, 0.76, 0.70), 0.85, r, 0.55)
        if var == 3:                                                                  # a patched lower panel and a unit number
            px0, py0 = int(w * 0.5), int(Y(1.2)) + 2; py1 = int(Y(0.25))
            a[py0:py1, px0:w - 1] = a[py0:py1, px0:w - 1] * 0.55 + np.array([0.70, 0.73, 0.75]) * 0.45; r[py0:py1, px0:w - 1] = 0.7
            a[py0:py1, px0] *= 0.6; a[py1, px0:w - 1] *= 0.6
            for bx, by in ((px0 + 3, py0 + 3), (w - 5, py0 + 3), (px0 + 3, py1 - 4), (w - 5, py1 - 4)): a[by:by + 2, bx:bx + 2] *= 0.4
            stamp(a, r, text_mask("U-14", int(0.2 * my)), w * 0.72, Y(1.45), (0.12, 0.12, 0.13), 0.6, seed)
    else:
        if var == 4:                                                                  # the big faded "CREW" stencil
            stamp(a, r, text_mask("CREW", int(0.42 * my)), w / 2, Y(Hm * 0.55), (0.1, 0.1, 0.11), 0.7, seed)
            stamp(a, r, text_mask("06", int(0.25 * my)), w / 2, Y(Hm * 0.55 - 0.5), (0.1, 0.1, 0.11), 0.55, seed + 3)
        if var == 5:                                                                  # under the vent: rust runs, above it heat soot
            vw, vb, vt = VENT[kind]; vx0, vx1 = X(MODW / 2 - vw / 2), X(MODW / 2 + vw / 2)
            for k, fx in enumerate((0.1, 0.5, 0.85)): rust_run(a, r, vx0 + (vx1 - vx0) * fx, Y(vb), R.uniform(0.6, 1.3) * my, seed + k, 0.65, 3)
            ys = np.arange(max(int(Y(vt + 0.7)), 0), int(Y(vt)))
            for yi in ys:
                al = 0.35 * (yi - Y(vt + 0.7)) / (0.7 * my); a[yi, int(vx0):int(vx1)] *= (1 - al)
        if var == 6:                                                                  # a patched upper panel, a hairline crack up from the base
            px0, px1, py0, py1 = 4, w // 2 - 1, int(Y(Hm - 0.6)), int(Y(1.6))
            a[py0:py1, px0:px1] = a[py0:py1, px0:px1] * 0.5 + np.array([0.64, 0.63, 0.58]) * 0.5
            a[py0, px0:px1] *= 0.6; a[py1, px0:px1] *= 0.6; a[py0:py1, px0] *= 0.6; a[py0:py1, px1] *= 0.6
            draw_line(a, walk(w * 0.7, h - 2, math.radians(-100), 30, 2.0, 0.5, seed + 4), 1, 0.55)
        if var == 7:                                                                  # a long repaired diagonal crack, a small stencil
            P = walk(6, Y(Hm - 0.7), math.radians(55), 60, 2.4, 0.35, seed + 5); draw_line(a, P, 2, 0.5)
            paint_line(a, P[6:-8:2], 3, (0.78, 0.76, 0.70), 0.8, r, 0.55)
            stamp(a, r, text_mask("C-06 >", int(0.18 * my)), w * 0.62, Y(1.55), (0.12, 0.12, 0.13), 0.6, seed)
    # parapet grime (stronger down the seams), base splash staining
    streaks(a, r, 0, w, Y(Hm - 0.02), 0.9 * my, 0.42, (0.22, 0.2, 0.18), seed + 9, seam_boost=True)
    edge = Y(0.32 + 0.18 * vnoise(1, w + 8, 6, seed + 10)[0, :w])
    for x in range(w):
        ys = np.arange(int(edge[x]) - int(0.25 * my), h)
        al = np.clip((ys - (edge[x] - 0.25 * my)) / (0.3 * my), 0, 1) * 0.45
        a[ys, x] = a[ys, x] * (1 - al[:, None]) + np.array([0.27, 0.24, 0.2]) * al[:, None]; r[ys, x] = np.minimum(0.95, r[ys, x] + 0.06)
    sp = np.random.default_rng(seed + 11).random((h, w)) < 0.02 * np.clip((np.arange(h)[:, None] - Y(0.7)) / (0.7 * my), 0, 1)
    a[sp] *= 0.7

def window(key, size, cols, rows, lit=(), cool=(), blinds=(), seed=1, glow=1.0):
    x0, y0, x1, y1 = REG[key]; a = IMG[y0:y1, x0:x1]; r = RGH[y0:y1, x0:x1]; e = EMI[y0:y1, x0:x1]; h, w = a.shape[:2]
    mx, my = w / size[0], h / size[1]; f = max(2, int(0.07 * mx)); m = max(1, int(0.045 * mx))
    a[:] = np.array([0.27, 0.28, 0.30]) * (0.9 + 0.2 * fbm(h, w, seed)[..., None]); r[:] = 0.45
    pw = (w - 2 * f - (cols - 1) * m) / cols; ph = (h - 2 * f - (rows - 1) * m) / rows
    for j in range(rows):
        for i in range(cols):
            k = j * cols + i; px0 = int(f + i * (pw + m)); py0 = int(f + j * (ph + m)); px1 = int(px0 + pw); py1 = int(py0 + ph)
            t = np.linspace(0, 1, py1 - py0)[:, None, None]
            if k in lit or k in cool:
                top, bot = (np.array([0.72, 0.9, 1.0]), np.array([0.5, 0.72, 0.85])) if k in cool else (np.array([1.0, 0.88, 0.62]), np.array([0.9, 0.7, 0.45]))
                g = top * (1 - t) + bot * t; a[py0:py1, px0:px1] = g
                dy0 = py1 - int(0.2 * ph); a[dy0:dy0 + max(1, int(0.05 * ph)), px0 + int(0.1 * pw):px0 + int(0.85 * pw)] *= 0.3   # a desk edge,
                a[dy0 - int(0.22 * ph):dy0 - int(0.04 * ph), px0 + int(0.2 * pw):px0 + int(0.45 * pw)] *= 0.45                   # a monitor on it
                a[py0:py0 + max(1, int(0.06 * ph)), px0:px1] *= 0.6                                                               # the ceiling line
                e[py0:py1, px0:px1] = a[py0:py1, px0:px1] * glow; r[py0:py1, px0:px1] = 0.15
            else:
                g = np.array([0.33, 0.39, 0.45]) * (1 - t) + np.array([0.15, 0.19, 0.23]) * t
                a[py0:py1, px0:px1] = g; r[py0:py1, px0:px1] = 0.12
                d = np.arange(px1 - px0)[None, :] + np.arange(py1 - py0)[:, None]       # a reflection band
                a[py0:py1, px0:px1] += (np.abs(d - (px1 - px0) * 0.8) < (px1 - px0) * 0.15)[..., None] * 0.07
            if k in blinds:
                bh = int((py1 - py0) * 0.45)
                for yy in range(py0, py0 + bh): a[yy, px0:px1] = a[yy, px0:px1] * 0.3 + (np.array([0.78, 0.77, 0.74]) * (0.85 if yy % 3 == 0 else 1.0)) * 0.7
                e[py0:py0 + bh, px0:px1] *= 0.35
            gr = max(2, int((py1 - py0) * 0.15))                                      # dirt gathered at the pane's bottom
            for q in range(gr): a[py1 - gr + q, px0:px1] *= 1 - 0.3 * q / gr
    a[h - f:h, :] *= 0.8; streaks(a, r, 0, w, h - f, f * 2, 0.3, (0.2, 0.18, 0.16), seed + 5)

def vent():
    x0, y0, x1, y1 = REG["vent"]; a = IMG[y0:y1, x0:x1]; r = RGH[y0:y1, x0:x1]; h, w = a.shape[:2]
    a[:] = 0.24; r[:] = 0.55
    for y in range(3, h - 3): a[y, 3:w - 3] = 0.5 if (y // 3) % 2 == 0 else 0.07
    for k in range(5): rust_run(a, r, 4 + k * (w - 8) / 4, h * 0.5, h * 0.5, 50 + k, 0.5, 2)

def door():
    x0, y0, x1, y1 = REG["door"]; a = IMG[y0:y1, x0:x1]; r = RGH[y0:y1, x0:x1]; e = EMI[y0:y1, x0:x1]; h, w = a.shape[:2]
    Wd, Hd = 2 * DOOR_HW + 1.2, 2.41; mx, my = w / Wd, h / Hd; X = lambda m: int(m * mx); Y = lambda m: int(h - m * my)
    a[:] = np.array([0.66, 0.65, 0.62]) * (0.93 + 0.12 * fbm(h, w, 70)[..., None]); r[:] = 0.84
    j = 0.6                                                                           # the jambs: faded, chipped hazard chevrons
    for x in range(w):
        for y in range(h):
            if x < X(j) or x >= X(Wd - j):
                on = ((x + y) // 9) % 2 == 0; a[y, x] = (0.86, 0.66, 0.1) if on else (0.1, 0.1, 0.1); r[y, x] = 0.5
    chips = fbm(h, w, 71) > 0.62
    jm = np.zeros((h, w), bool); jm[:, :X(j)] = True; jm[:, X(Wd - j):] = True
    a[chips & jm] = a[chips & jm] * 0.3 + np.array([0.5, 0.48, 0.45]) * 0.7
    a[Y(0.4):, :][jm[Y(0.4):]] *= 0.7                                                 # scuffed at the bottom
    a[:, X(j) - 3:X(j) + 1] = 0.2; a[:, X(Wd - j) - 1:X(Wd - j) + 3] = 0.2
    dx0, dx1 = X(j), X(Wd - j); a[0:Y(2.25), dx0:dx1] = 0.25; r[0:Y(2.25), dx0:dx1] = 0.5   # the header plate with lettering
    msk = text_mask("CREW", int(0.13 * my), 2); stamp(a, r, msk, (dx0 + dx1) / 2, Y(2.33), (0.85, 0.84, 0.8), 0.9, 72, 0.5)
    for k in range(2):                                                                # two glass leaves, lit inside
        lx0, lx1 = dx0 + k * (dx1 - dx0) // 2, dx0 + (k + 1) * (dx1 - dx0) // 2; gy0, gy1 = Y(2.25), Y(0.0)
        a[gy0:gy1, lx0:lx1] = 0.22; r[gy0:gy1, lx0:lx1] = 0.45
        ix0, ix1, iy0, iy1 = lx0 + 5, lx1 - 5, gy0 + 5, Y(0.32)
        t = np.linspace(0, 1, iy1 - iy0)[:, None, None]
        a[iy0:iy1, ix0:ix1] = np.array([0.86, 0.78, 0.6]) * (1 - t) + np.array([0.6, 0.5, 0.36]) * t; r[iy0:iy1, ix0:ix1] = 0.12
        e[iy0:iy1, ix0:ix1] = a[iy0:iy1, ix0:ix1] * 0.55
        a[Y(0.32):Y(0.05), ix0:ix1] = 0.42; r[Y(0.32):Y(0.05), ix0:ix1] = 0.5        # kick plate, scuffed
        sc = np.random.default_rng(73 + k).random((Y(0.05) - Y(0.32), ix1 - ix0)) < 0.08; a[Y(0.32):Y(0.05), ix0:ix1][sc] *= 0.6
        bx = lx1 - 8 if k == 0 else lx0 + 4; a[Y(1.15):Y(0.95), bx:bx + 4] = 0.75       # push bars, hand grime around them
        hy, hx = (Y(1.15) + Y(0.95)) / 2, bx + 2; yy, xx = np.mgrid[0:h, 0:w]; dd = np.hypot((yy - hy) / (0.35 * my), (xx - hx) / (0.25 * mx))
        g = np.clip(1 - dd, 0, 1) * 0.35 * (fbm(h, w, 74 + k) > 0.35); g[iy0:iy1, ix0:ix1] *= 0.5
        a[:] = a * (1 - g[..., None]) + np.array([0.15, 0.13, 0.11]) * g[..., None]
    kx, ky = X(Wd - j) + 8, Y(1.35); a[ky:ky + 14, kx:kx + 10] = 0.15; a[ky + 3:ky + 6, kx + 2:kx + 8] = (0.3, 0.9, 0.5); e[ky + 3:ky + 6, kx + 2:kx + 8] = (0.3, 0.9, 0.5)
    yy, xx = np.mgrid[0:h, 0:w]; g = np.clip(1 - np.hypot(yy - ky - 7, xx - kx - 5) / 16, 0, 1) * 0.35; a[:] = a * (1 - g[..., None]) + 0.12 * g[..., None]

def band():
    x0, y0, x1, y1 = REG["band"]; a = IMG[y0:y1, x0:x1]; r = RGH[y0:y1, x0:x1]; h, w = a.shape[:2]
    a[:] = 0.9 * (0.94 + 0.08 * fbm(h, w, 80)[..., None]); r[:] = 0.45
    edge = np.zeros((h, 1)); edge[:3] = 0.25; edge[-4:] = 0.3
    ch = fbm(h, w, 81, cells=(12, 6, 3, 2, 1)) + edge > 0.74
    a[ch] = np.array([0.42, 0.41, 0.39]); r[ch] = 0.9
    rs = np.random.default_rng(82).random((h, w)) < 0.004; a[rs] = (0.45, 0.25, 0.12)
    a[-3:, :] *= 0.75

def plinth():
    x0, y0, x1, y1 = REG["plinth"]; a = IMG[y0:y1, x0:x1]; r = RGH[y0:y1, x0:x1]; h, w = a.shape[:2]
    a[:] = np.array([0.38, 0.39, 0.4]) * (0.9 + 0.2 * fbm(h, w, 90)[..., None]); r[:] = 0.6
    px = w / 6.0
    for k in range(7): x = int(k * px); a[:, max(x - 1, 0):x + 1] *= 0.5
    for y in (3, h - 5):
        for x in range(4, w - 2, int(0.12 * px)):
            a[y:y + 2, x:x + 2] = 0.62; a[y + 2, x:x + 2] *= 0.5
    R = random.Random(91)
    for _ in range(8): rust_run(a, r, R.uniform(4, w - 4), 6, h * 0.8, R.randint(0, 999), 0.5, 2)
    for y in range(h): a[y] *= 1 - 0.3 * max(0, (y - h * 0.5) / (h * 0.5))

def solar():
    x0, y0, x1, y1 = REG["solar"]; a = IMG[y0:y1, x0:x1]; r = RGH[y0:y1, x0:x1]; h, w = a.shape[:2]
    a[:] = np.array([0.55, 0.57, 0.6]); r[:] = 0.4                                      # the aluminium frame
    f = 4; cw, ch = (w - 2 * f) / 6, (h - 2 * f) / 4
    for i in range(6):
        for j in range(4):
            cx0, cy0 = int(f + i * cw) + 1, int(f + j * ch) + 1; cx1, cy1 = int(f + (i + 1) * cw) - 1, int(f + (j + 1) * ch) - 1
            t = np.linspace(0, 1, cy1 - cy0)[:, None, None]
            a[cy0:cy1, cx0:cx1] = np.array([0.16, 0.25, 0.48]) * (1 - t) + np.array([0.1, 0.16, 0.34]) * t; r[cy0:cy1, cx0:cx1] = 0.2
            a[cy0:cy1, (cx0 + cx1) // 2] *= 1.25                                       # bus bars
    a[:] *= 0.9 + 0.15 * fbm(h, w, 300)[..., None]                                    # dust
    a[-6:, :] *= 0.8
def roof():
    x0, y0, x1, y1 = REG["roof"]; a = IMG[y0:y1, x0:x1]; r = RGH[y0:y1, x0:x1]; h, w = a.shape[:2]
    P = lambda x, z: ((x - X0) / (X1 - X0) * w, (z - Z0) / (Z1 - Z0) * h); ppm = w / (X1 - X0)
    a[:] = np.array([0.44, 0.44, 0.425]) * (0.92 + 0.14 * fbm(h, w, 200)[..., None]); r[:] = 0.8
    for k in range(int((Z1 - Z0))):                                                   # membrane rolls, 1 m, laps
        y = int(P(0, Z0 + k)[1]); a[y, :] *= 1.06; a[min(y + 1, h - 1), :] *= 0.9
        off = (k * 2.3) % 6
        for xm in np.arange(X0 + off, X1, 6.0): x = int(P(xm, 0)[0]); a[y:int(P(0, Z0 + k + 1)[1]), x] *= 0.9
    yy, xx = np.mgrid[0:h, 0:w]
    def halo(cx, cz, hw, hd, grow, k):
        px, pz = P(cx, cz); dx = np.maximum(np.abs(xx - px) - hw * ppm, 0); dz = np.maximum(np.abs(yy - pz) - hd * ppm, 0)
        g = np.clip(1 - np.hypot(dx, dz) / (grow * ppm), 0, 1) ** 1.5 * k
        a[:] = a * (1 - g[..., None]) + np.array([0.2, 0.19, 0.18]) * g[..., None]; r[:] = np.minimum(0.95, r + 0.1 * g)
    R = random.Random(201)
    for _ in range(10):                                                               # patches of newer membrane
        cx, cz = R.uniform(-W + 2, W - 2), R.uniform(BACK_Z + 1, FRONT_Z - 1); pw_, pd_ = R.uniform(0.8, 3.0), R.uniform(0.8, 2.0)
        ax0, az0 = P(cx - pw_ / 2, cz - pd_ / 2); ax1, az1 = P(cx + pw_ / 2, cz + pd_ / 2); ax0, az0, ax1, az1 = map(int, (ax0, az0, ax1, az1))
        k = R.choice((0.82, 1.1, 0.88)); a[az0:az1, ax0:ax1] *= k; r[az0:az1, ax0:ax1] = 0.7
        a[az0, ax0:ax1] *= 0.75; a[az1, ax0:ax1] *= 0.75; a[az0:az1, ax0] *= 0.75; a[az0:az1, ax1] *= 0.75
    for hx, hz, hw, hd, hy in HVAC:
        halo(hx, hz, hw, hd, 1.0, 0.55); halo(hx - hw - 0.9, hz, 0.4, 0.3, 1.6, 0.35)     # under the unit, soot off the duct
        ax0, az0 = P(hx - hw - 0.4, hz - hd - 0.4); ax1, az1 = P(hx + hw + 0.4, hz + hd + 0.4)   # a patch under each unit
        a[int(az0):int(az1), int(ax0):int(ax1)] *= 0.85
    for s in SKY: halo((s[0] + s[1]) / 2, (s[2] + s[3]) / 2, (s[1] - s[0]) / 2, (s[3] - s[2]) / 2, 0.5, 0.35)
    halo(ANT[0], ANT[1], 0.35, 0.35, 0.8, 0.5)
    for k, (cx, cz) in enumerate([(-14.0, -7.0), (8.0, -9.5), (-1.0, 3.0), (13.0, 4.0)]):  # ponding: dark blotch, mineral ring
        px, pz = P(cx, cz); nn = vnoise(h, w, 8, 210 + k); d = np.hypot((xx - px) / (1.6 * ppm), (yy - pz) / (1.0 * ppm)) + (nn - 0.5) * 0.6
        a[d < 1.0] *= 0.82; r[d < 1.0] = 0.5; ring = (d >= 1.0) & (d < 1.12); a[ring] *= 1.1
    for dx_, dz_ in DRAINS: halo(dx_, dz_, 0.1, 0.1, 0.9, 0.55)
    for hx, hz, hw, hd, hy in HVAC:                                                   # walk pads from the hatch to each unit on the terrace
        if hy > LV1 + 0.1: continue
        L = math.hypot(hx - HATCH[0], hz - HATCH[1]); n = int(L / 0.9)
        for i in range(1, n):
            t = i / n; cx, cz = HATCH[0] + (hx - HATCH[0]) * t, HATCH[1] + (hz - HATCH[1]) * t
            if abs(cx - hx) < hw + 0.5 and abs(cz - hz) < hd + 0.5: continue
            ax0, az0 = P(cx - 0.3, cz - 0.3); ax1, az1 = P(cx + 0.3, cz + 0.3)
            a[int(az0):int(az1), int(ax0):int(ax1)] = np.array([0.465, 0.462, 0.445]) * (0.97 + 0.05 * R.random()); r[int(az0):int(az1), int(ax0):int(ax1)] = 0.9
    halo(HATCH[0], HATCH[1], 0.45, 0.45, 0.6, 0.4)

for k in range(8):
    module(f"main{k}", "main", k < 4, k); module(f"pav{k}", "pav", k < 4, k)
window("winm0", (1.6, 1.8), 3, 2, blinds=(0, 1, 2), seed=11)
window("winm1", (1.6, 1.8), 3, 2, lit=(3, 4), blinds=(0,), seed=12)
window("winm2", (1.6, 1.8), 3, 2, cool=(4,), blinds=(1, 2), seed=13)
window("winp0", (2.0, 1.2), 4, 1, lit=(1,), seed=14)
window("winp1", (2.0, 1.2), 4, 1, blinds=(0, 3), seed=15)
window("winp2", (2.0, 1.2), 4, 1, lit=(0, 2), cool=(3,), seed=16)
window("winc0", (2.4, 0.65), 4, 1, lit=(0, 1, 2, 3), seed=17)
window("winc1", (2.4, 0.65), 4, 1, lit=(0, 2), cool=(3,), seed=18)
vent(); door(); band(); plinth(); solar(); roof()
Image.fromarray((np.clip(IMG, 0, 1) * 255).astype(np.uint8)).save(os.path.join(HERE, "ext6_atlas.png"))
g = (np.clip(RGH, 0, 1) * 255).astype(np.uint8); Image.fromarray(np.stack([g] * 3, -1)).resize((512, 512), Image.BILINEAR).save(os.path.join(HERE, "ext6_rough.png"))
Image.fromarray((np.clip(EMI, 0, 1) * 255).astype(np.uint8)).resize((512, 512), Image.BILINEAR).save(os.path.join(HERE, "ext6_emit.png"))
json.dump({"N": N, "reg": REG, "roofBox": [X0, X1, Z0, Z1], "win": WIN, "vent": VENT, "modw": MODW, "hvac": HVAC, "sky": SKY, "hatch": HATCH,
           "ant": ANT, "drains": DRAINS}, open(os.path.join(HERE, "ext6.json"), "w"), indent=1)
print("ok")
