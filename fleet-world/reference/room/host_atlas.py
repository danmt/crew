# Weathered sci-fi facade atlas for the host buildings' exteriors (host_buildings.py ... ext).
# Writes host_atlas.png (1024 RGBA: basecolor + decal alpha) and host_atlas_mr.png (512: G roughness, B metal) next to this file.
# Layout (image rows from the top; glTF/Blender v = 1 - row / 1024):
#   facade  x 0..1023, y 0..511   one 8 m x 5 m wall tile, repeating horizontally; ground at the bottom row (v 0.5), 5 m at the top (v 1.0)
#   roof    x 0..511,  y 512..1023  the whole roof once (mapped by the footprint's bounding box)
#   decals  x 512..1023, y 512..1023  a 4 x 4 grid of 128 px cells with alpha (stencils, chevrons, grilles, rust, patches)
# Wear is placed where water and hands put it: streaks below sills, joints and the parapet, rust under bolts, splash and damp at the
# base, scuffs at hand height; not uniform noise.
import os, math, random
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
HERE = os.path.dirname(os.path.abspath(__file__))
FONT = os.path.expanduser("~/.local/share/fonts/DejaVuSans-Bold.ttf")
rng = random.Random(7); nrng = np.random.default_rng(7)
N = 1024
col = np.zeros((N, N, 3), np.float32); alpha = np.ones((N, N), np.float32); rough = np.full((N, N), 0.85, np.float32); metal = np.zeros((N, N), np.float32)

def blur(a, r):
    im = Image.fromarray(np.clip(a * 255, 0, 255).astype(np.uint8)); return np.asarray(im.filter(ImageFilter.GaussianBlur(r)), np.float32) / 255
def noise(h, w, scale, seed):
    g = np.random.default_rng(seed).random((max(2, h // scale + 2), max(2, w // scale + 2))).astype(np.float32)
    im = Image.fromarray((g * 255).astype(np.uint8)).resize((w + scale * 2, h + scale * 2), Image.BICUBIC)
    return np.asarray(im, np.float32)[scale:scale + h, scale:scale + w] / 255
def mask_draw(h, w, fn):
    im = Image.new("L", (w, h), 0); fn(ImageDraw.Draw(im)); return np.asarray(im, np.float32) / 255
def mix(region, m, c, k=1.0):
    m = np.clip(m * k, 0, 1)[..., None]; region[:] = region * (1 - m) + np.array(c, np.float32) / 255 * m

# ---------------- facade tile: 1024 x 512, 128 px/m across, 102.4 px/m up
FW, FH = 1024, 512; PX, PY = 128.0, 102.4
def yrow(ym): return int(round(FH - 1 - ym * PY))
fac = col[0:FH, 0:FW]; frough = rough[0:FH, 0:FW]
fac[:] = np.array((150, 148, 142), np.float32) / 255                # composite panel, warm light grey
mott = noise(FH, FW, 64, 1) - 0.5; fac += mott[..., None] * 0.07     # broad mottling, low amplitude
fine = noise(FH, FW, 6, 2) - 0.5; fac += fine[..., None] * 0.025
JY = [1.1, 2.15, 3.2, 4.3]                                            # horizontal panel joints (m); the ground band below 0.9 m
JX = [0, 256, 512, 768]                                               # vertical joints every 2 m
# per-panel tone, two patched panels in a cooler cleaner tone
rows = [0.0] + JY + [5.0]
patched = {(1, 2), (2, 0)}
for i, x0 in enumerate(JX):
    for j in range(1, len(rows) - 1):
        y0, y1 = yrow(rows[j + 1]), yrow(rows[j])
        t = rng.uniform(-8, 8)
        if (i, j) in patched: fac[y0:y1, x0:x0 + 256] += np.array((-14, -6, 2), np.float32) / 255
        else: fac[y0:y1, x0:x0 + 256] += t / 255
# the ground band: darker armoured composite plates, 1 m wide, rivets along their edges
gb0 = yrow(JY[0]); fac[gb0:FH] = fac[gb0:FH] * 0.62 + np.array((20, 22, 24), np.float32) / 255
for x0 in range(0, FW, 128):
    fac[gb0:FH, x0:x0 + 2] *= 0.55
    for yy in (gb0 + 7, FH - 9):
        for xx in range(x0 + 10, x0 + 128, 22):
            d = Image.new("L", (8, 8), 0); ImageDraw.Draw(d).ellipse((1, 1, 6, 6), fill=255); m = np.asarray(d, np.float32) / 255
            fac[yy - 4:yy + 4, xx - 4:xx + 4] = fac[yy - 4:yy + 4, xx - 4:xx + 4] * (1 - m[..., None] * 0.5) + m[..., None] * np.array((120, 112, 100), np.float32) / 255 * 0.5
            metal[yy - 4:yy + 4, xx - 4:xx + 4] = np.maximum(metal[yy - 4:yy + 4, xx - 4:xx + 4], m * 0.6)
# joints: dark seam with a lighter lip below
for ym in JY:
    r = yrow(ym); fac[r - 1:r + 2] *= 0.45; fac[r + 2:r + 3] *= 1.08
for x0 in JX:
    fac[0:gb0, x0:x0 + 2] *= 0.45; fac[0:gb0, x0 + 2:x0 + 3] *= 1.06
# bolts at the panel corners, rust bleeding down from them
rust = np.zeros((FH, FW), np.float32)
for x0 in JX + [FW]:
    for ym in JY[1:]:
        for dx in (-10, 10):
            x = (x0 + dx) % FW; y = yrow(ym) + 8
            if rng.random() < 0.65:
                L_ = rng.randint(20, 90)
                rust[y:y + L_, max(0, x - 2):x + 3] += np.linspace(0.9, 0, L_)[:, None] * rng.uniform(0.4, 0.9)
            fac[y - 2:y + 3, max(0, x - 2):x + 3] = np.array((70, 58, 48), np.float32) / 255
rust = blur(rust, 1.6)
mix(fac, rust, (120, 68, 36), 0.85); frough += rust * 0.1
# grime streaks: from the parapet line (top) down, and from sills at ~1.3 m, concentrated under joints
streak = np.zeros((FH, FW), np.float32)
top = yrow(4.6)
for k in range(70):
    x = rng.choice([rng.randrange(FW), rng.choice(JX) + rng.randint(-14, 14)]) % FW
    L_ = int(abs(rng.gauss(110, 70))) + 20; w = rng.randint(2, 7); s = rng.uniform(0.25, 0.7)
    prof = np.linspace(1, 0, L_) ** 1.5 * s
    streak[top:top + L_, x:x + w] += prof[:, None]
for k in range(26):   # below the sill line (windows sit at 1.35..2.55 m on most walls)
    x = rng.randrange(FW - 8); y = yrow(1.38); L_ = rng.randint(20, 60)
    streak[y:y + L_, x:x + rng.randint(3, 10)] += (np.linspace(1, 0, L_) ** 1.3 * rng.uniform(0.25, 0.55))[:, None]
streak[0:top] += 0.35 + noise(top, FW, 12, 5) * 0.3           # the band under the coping is dirtiest
streak = blur(streak, 2.2)
mix(fac, streak, (52, 50, 46), 0.75); frough += streak * 0.08
# damp and splash at the base: darker toward the ground, ragged top edge
yy = np.arange(FH, dtype=np.float32)[:, None]
edge = yrow(0.55) + (noise(1, FW, 40, 9)[0] - 0.5) * 40
damp = np.clip((yy - edge[None, :]) / 45.0, 0, 1) * (0.55 + 0.25 * noise(FH, FW, 20, 11))
mix(fac, damp, (40, 40, 38), 0.8); frough -= damp * 0.12
# scuffs at hand and cart height near the panel joints
for k in range(18):
    x = rng.randrange(FW - 40); y = yrow(rng.uniform(1.15, 1.7))
    m = mask_draw(FH, FW, lambda d: d.ellipse((x, y, x + rng.randint(15, 45), y + rng.randint(4, 10)), fill=255))
    mix(fac, blur(m, 2), (95, 92, 86), 0.45)
# hairline cracks: random walks from joints and corners
def crack(d, x, y, n, step, wid):
    a = rng.uniform(math.pi * 0.35, math.pi * 0.65)
    pts = [(x, y)]
    for _ in range(n):
        a += rng.gauss(0, 0.3); a = min(max(a, 0.25), math.pi - 0.25); x += math.cos(a) * step; y += math.sin(a) * step; pts.append((x, y))
        if rng.random() < 0.08 and n > 6: crack(d, x, y, n // 3, step * 0.8, max(1, wid - 1))
    d.line(pts, fill=255, width=wid)
    return pts
cr = mask_draw(FH, FW, lambda d: [crack(d, rng.randrange(FW), yrow(rng.choice(JY[1:])) + 2, rng.randint(6, 16), 9, 1) for _ in range(14)])
mix(fac, cr, (38, 36, 34), 0.8)
# bigger repaired cracks: the crack, then a wider sealant bead over it in a lighter grey
for k in range(3):
    x0 = 120 + k * 330 + rng.randint(-40, 40); y0 = yrow(rng.uniform(2.4, 3.9))
    pts = []
    m1 = mask_draw(FH, FW, lambda d: pts.extend(crack(d, x0, y0, 14, 12, 2)))
    m2 = mask_draw(FH, FW, lambda d: d.line(pts, fill=255, width=7))
    mix(fac, blur(m2, 1.2), (178, 176, 170), 0.85); mix(fac, m1, (70, 68, 64), 0.5); rough[0:FH, 0:FW] -= blur(m2, 1) * 0.25
fac[:] = np.clip(fac, 0, 1)

# ---------------- roof: 512 x 512 for the whole roof; membrane sheets, tar patches, puddle stains, grime at the edges
ro = col[512:1024, 0:512]; rr = rough[512:1024, 0:512]
ro[:] = np.array((72, 72, 74), np.float32) / 255
ro += (noise(512, 512, 48, 21) - 0.5)[..., None] * 0.08 + (noise(512, 512, 4, 22) - 0.5)[..., None] * 0.03
for k in range(0, 512, 40): ro[:, k:k + 2] *= 0.8; ro[:, k + 2:k + 3] *= 1.1      # sheet laps
for k in range(14):   # tar patches
    x, y, w, h = rng.randrange(480), rng.randrange(480), rng.randint(20, 70), rng.randint(15, 60)
    m = mask_draw(512, 512, lambda d: d.polygon([(x + w / 2 + math.cos(t) * w / 2 * rng.uniform(0.6, 1), y + h / 2 + math.sin(t) * h / 2 * rng.uniform(0.6, 1)) for t in np.linspace(0, 6.28, 11)[:-1]], fill=255))
    m = m * (0.6 + 0.4 * noise(512, 512, 10, 40 + k)); mix(ro, blur(m, 2.5), (44, 43, 42), 0.85); rr -= m * 0.2
for k in range(9):    # dried puddles: a darker centre with a pale tide ring
    x, y, r = rng.randrange(40, 470), rng.randrange(40, 470), rng.randint(14, 40)
    m = mask_draw(512, 512, lambda d: d.ellipse((x - r, y - r * 0.7, x + r, y + r * 0.7), fill=255))
    ring_ = np.clip(blur(m, 3) - blur(m, 1) * 0.6, 0, 1)
    mix(ro, blur(m, 4), (55, 56, 58), 0.6); mix(ro, ring_ * 2, (120, 118, 112), 0.6); rr -= blur(m, 4) * 0.35
ed = np.zeros((512, 512), np.float32); ed[:14] = 1; ed[-14:] = 1; ed[:, :14] = 1; ed[:, -14:] = 1
mix(ro, blur(ed, 10), (40, 40, 38), 0.6)
ro[:] = np.clip(ro, 0, 1); rr[:] = np.clip(rr, 0.3, 1)

# ---------------- decals: 4 x 4 cells of 128 px with alpha
dec = Image.new("RGBA", (512, 512), (0, 0, 0, 0)); dd = ImageDraw.Draw(dec)
def cell(i): return (i % 4) * 128, (i // 4) * 128
def stencil(i, text, size, colr=(225, 222, 210), y=0):
    x0, y0 = cell(i); f = ImageFont.truetype(FONT, size)
    w = dd.textlength(text, font=f); dd.text((x0 + 64 - w / 2, y0 + 64 - size * 0.62 + y), text, font=f, fill=(*colr, 210))
STENCILS = ["AUTH ONLY", "H-01", "H-02", "H-03"]
stencil(0, "AUTH", 34, y=-18); stencil(0, "ONLY", 34, y=20)
for k, s in enumerate(STENCILS[1:]): stencil(1 + k, s, 44)
x0, y0 = cell(4)   # hazard chevrons
for k in range(-3, 6):
    dd.polygon([(x0 + k * 32, y0 + 128), (x0 + k * 32 + 16, y0 + 128), (x0 + k * 32 + 80, y0), (x0 + k * 32 + 64, y0)], fill=(230, 180, 30, 235))
dd.rectangle((x0 - 64, y0, x0 - 1, y0 + 127), fill=(0, 0, 0, 0))
x0, y0 = cell(5)   # vent grille
dd.rectangle((x0 + 8, y0 + 8, x0 + 119, y0 + 119), fill=(60, 62, 64, 255))
for k in range(9): dd.rectangle((x0 + 14, y0 + 14 + k * 11, x0 + 113, y0 + 19 + k * 11), fill=(20, 20, 22, 255))
dd.rectangle((x0 + 8, y0 + 8, x0 + 119, y0 + 119), outline=(110, 104, 96, 255), width=3)
x0, y0 = cell(6)   # rust bleed under a fixing
for k in range(7):
    xx = x0 + 40 + k * 7 + rng.randint(-3, 3); L_ = rng.randint(40, 110)
    for t in range(L_): dd.point((xx + rng.randint(-1, 1), y0 + 10 + t), fill=(125, 66, 30, int(200 * (1 - t / L_))))
dd.ellipse((x0 + 52, y0 + 4, x0 + 76, y0 + 16), fill=(90, 70, 56, 255))
x0, y0 = cell(7)   # a patch panel: riveted, a cooler tone
dd.rectangle((x0 + 4, y0 + 4, x0 + 123, y0 + 123), fill=(132, 140, 146, 255), outline=(70, 74, 78, 255), width=3)
for xx in (x0 + 12, x0 + 115):
    for yy in range(y0 + 12, y0 + 120, 25): dd.ellipse((xx - 3, yy - 3, xx + 3, yy + 3), fill=(170, 166, 158, 255))
stencil(8, "DANGER", 26, (230, 190, 40), y=-14); stencil(8, "HV", 40, (230, 190, 40), y=20)
stencil(9, "07", 70); stencil(10, "NO STEP", 22)
x0, y0 = cell(11)  # a grime splash for door jambs
for k in range(400):
    r = abs(rng.gauss(0, 30)); a = rng.uniform(0, 2 * math.pi); xx, yy = x0 + 64 + r * math.cos(a) * 1.3, y0 + 100 + r * math.sin(a) * 0.6
    dd.ellipse((xx - 2, yy - 2, xx + 2, yy + 2), fill=(40, 38, 34, int(max(0, 160 - r * 3))))
dec = dec.filter(ImageFilter.GaussianBlur(0.6))
# wear the stencils: knock holes into their alpha
da = np.asarray(dec, np.float32) / 255
holes = np.clip((noise(512, 512, 3, 31) * 0.6 + noise(512, 512, 14, 32) * 0.4 - 0.22) * 3.0, 0.1, 1)
for i in (0, 1, 2, 3, 4, 8, 9, 10):
    x0, y0 = cell(i); da[y0:y0 + 128, x0:x0 + 128, 3] *= holes[y0:y0 + 128, x0:x0 + 128]
da[..., 3] = np.where(np.arange(512)[None, :] < 0, 0, da[..., 3])
col[512:1024, 512:1024] = da[..., :3]; alpha[512:1024, 512:1024] = da[..., 3]
rough[512:1024, 512:1024] = 0.8

img = np.dstack([np.clip(col, 0, 1), np.clip(alpha, 0, 1)])
Image.fromarray((img * 255).astype(np.uint8), "RGBA").save(os.path.join(HERE, "host_atlas.png"))
mr = np.dstack([np.zeros_like(rough), np.clip(rough, 0.3, 1), np.clip(metal, 0, 1)])
Image.fromarray((mr * 255).astype(np.uint8), "RGB").resize((512, 512), Image.BILINEAR).save(os.path.join(HERE, "host_atlas_mr.png"))
print("atlas written", os.path.join(HERE, "host_atlas.png"))
