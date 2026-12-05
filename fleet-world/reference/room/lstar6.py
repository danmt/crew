# L* of floor points in a review render taken with ?cam=px,py,pz,tx,ty,tz (room-relative), fov 38.
# Usage: python3 lstar5.py img.png px py pz tx ty tz  -> floor L* at fixed open-floor points; then L* of bright clusters (droids) if boxes given
import sys, math
import numpy as np
from PIL import Image
img = np.asarray(Image.open(sys.argv[1]).convert("RGB")).astype(float) / 255; H, Wd = img.shape[:2]
px, py, pz, tx, ty, tz = map(float, sys.argv[2:8])
def lstar(rgb):
    c = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    Y = c[..., 0] * 0.2126 + c[..., 1] * 0.7152 + c[..., 2] * 0.0722
    return np.where(Y > 216 / 24389, 116 * np.cbrt(Y) - 16, Y * 24389 / 27)
L = lstar(img)
f = np.array([tx - px, ty - py, tz - pz]); f /= np.linalg.norm(f); r = np.cross(f, [0, 1, 0]); r /= np.linalg.norm(r); u = np.cross(r, f)
th = math.tan(math.radians(38) / 2); asp = Wd / H
def proj(x, y, z):
    v = np.array([x - px, y - py, z - pz]); d = v @ f
    return int((1 + (v @ r) / d / (th * asp)) / 2 * Wd), int((1 - (v @ u) / d / th) / 2 * H)
pts = {"open aisle": [(-6.0, -4.9), (6.0, -3.5), (3.0, 1.0), (-6.0, 6.5), (14.0, 6.2), (-15.0, -8.0)],
       "cubicle floor": [(-9.5, -10.0), (12.0, 0.5)], "office floor": [(-16.0, 1.5)], "pavilion": [(0.5, 12.5), (8.0, 10.0)]}
for k, ps in pts.items():
    vals = []
    for x, z in ps:
        i, j = proj(x, 0.2, z)
        if 3 <= i < Wd - 3 and 3 <= j < H - 3: vals.append(float(np.median(L[j - 3:j + 4, i - 3:i + 4])))
    print(f"{k:14s} L* {np.round(vals, 1)}  mean {np.mean(vals):.1f}")
for b in sys.argv[8:]:   # x0,y0,x1,y1 pixel boxes around droids: L* of the droid's pixels (those 8+ above the box's floor level)
    x0, y0, x1, y1 = map(int, b.split(",")); c = L[y0:y1, x0:x1]; fl = np.percentile(c, 20); m = c[c > fl + 8]
    print(f"box {b}: floor {fl:.1f}, droid pixels median {np.median(m):.1f} (p25 {np.percentile(m,25):.1f}), n={m.size}")
