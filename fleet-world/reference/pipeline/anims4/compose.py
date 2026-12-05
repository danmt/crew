#!/usr/bin/env python3
# compose.py OUTPREFIX TITLE -> OUTPREFIX_<view>.png rows + OUTPREFIX_all.png (views stacked)
import sys, os, glob, re
from PIL import Image, ImageDraw
out, title = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else ""
tiles = sorted(glob.glob(out + "_tiles/*.png"))
views = {}
for t in tiles:
    v, f = re.match(r"(.+)_(\d+)\.png", os.path.basename(t)).groups()
    views.setdefault(v, []).append((int(f), t))
order = [v for v in ["front", "side", "34", "back", "side_r", "34b"] if v in views]
rows = []
for v in order:
    ims = [(f, Image.open(p).convert("RGB")) for f, p in sorted(views[v])]
    w, h = ims[0][1].size
    row = Image.new("RGB", (w * len(ims), h))
    for i, (f, im) in enumerate(ims):
        d = ImageDraw.Draw(im); d.text((6, 4), f"{title} {v} f{f}", fill=(230, 230, 230))
        row.paste(im, (i * w, 0))
    row.save(f"{out}_{v}.png"); rows.append(row)
W = max(r.width for r in rows); allim = Image.new("RGB", (W, sum(r.height for r in rows)))
y = 0
for r in rows: allim.paste(r, (0, y)); y += r.height
allim.save(out + "_all.png"); print(out + "_all.png", allim.size)
