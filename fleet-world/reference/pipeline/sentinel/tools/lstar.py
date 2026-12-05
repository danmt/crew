# lstar.py img.png mask.png : median L* of hull (white mask), eyes (red mask), floor (rest, not background)
import sys, numpy as np
from PIL import Image
a = np.asarray(Image.open(sys.argv[1]).convert("RGB")).astype(float) / 255
m = np.asarray(Image.open(sys.argv[2]).convert("RGB")).astype(float) / 255
def L(c):
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    Y = lin @ np.array([0.2126, 0.7152, 0.0722])
    return np.where(Y > 0.008856, 116 * np.cbrt(Y) - 16, 903.3 * Y)
La = L(a)
hull = (m[..., 1] > 0.3); eye = (m[..., 0] > 0.3) & (m[..., 1] < 0.1)
def _sh(b, f):
    o = b.copy()
    for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        r = np.roll(np.roll(b, dy, 0), dx, 1); o = f(o, r)
    return o
def binary_erosion(b, iterations=1):
    for _ in range(iterations): b = _sh(b, np.logical_and)
    return b
def binary_dilation(b, iterations=1):
    for _ in range(iterations): b = _sh(b, np.logical_or)
    return b
hull_in = binary_erosion(hull, iterations=1)
dark = (m[..., 2] > 0.3) & (m[..., 1] < 0.1)
near = binary_dilation(hull | eye | dark, iterations=4)
bg = np.abs(a - np.array([0x0d, 0x0e, 0x14]) / 255).sum(-1) < 0.02
fl = ~near & ~bg
hall = np.median(La[binary_erosion(hull | dark, 1)])
h, e, f = np.median(La[hull_in]), (np.percentile(La[eye], 90) if eye.any() else 0), np.median(La[fl])
print(f"LSTAR all-incl-face {hall:.1f}  armour {h:.1f} (p25 {np.percentile(La[hull_in],25):.1f} p75 {np.percentile(La[hull_in],75):.1f})  eyes p90 {e:.1f}  floor {f:.1f}  dL {h - f:+.1f}  px {hull_in.sum()}")
