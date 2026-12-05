# floor5.png: commercial carpet tile as a near-white detail map (the material's base colour factor carries the dark warm value):
# 512 px = 4 m, 50 cm tiles with a random per-tile shift within about +-1 L* when rendered dark, quarter-turned pile,
# fine fibre noise, joints and the 4 m seam only ever darker.
import numpy as np
from PIL import Image, ImageFilter
N, T = 512, 64; rng = np.random.default_rng(7)
y, x = np.mgrid[0:N, 0:N]
tile = rng.uniform(0.97, 1.03, (N // T, N // T)); k = tile[y // T, x // T]
fib = rng.normal(0, 1, (N, N)); fib = np.asarray(Image.fromarray(((fib * 40) + 128).clip(0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.6)), float) - 128
streak = np.where(((x // T) + (y // T)) % 2 == 0, np.roll(fib, 2, axis=0), np.roll(fib, 2, axis=1))
k = k * (1 + 0.0012 * (0.6 * fib + 0.4 * streak))
k = np.where((x % T == 0) | (y % T == 0), k * 0.92, k)
k = np.where((x < 2) | (y < 2) | (x >= N - 2) | (y >= N - 2), k * 0.86, k)
img = (225 * k).clip(0, 255).round().astype(np.uint8)
Image.fromarray(np.stack([img] * 3, -1)).save("floor5.png")
