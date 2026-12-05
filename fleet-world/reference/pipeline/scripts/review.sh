#!/bin/sh
# review.sh N : build loops 1..N, render, tile sheet (views row + closeups row)
S=$(cd "$(dirname "$0")/.." && pwd); N=$1; T=$(printf "L%02d" $N)
$S/bl.sh -b --python $S/scripts/build.py -- $N $S/scars/$T.blend $S/render/$T ${2:-700} ${3:-520} 2>&1 | grep -E "LOOP|SAVED|rror|Trace|line |NOTE"
python3 - "$S/render/$T" <<'PY'
import sys, glob
from PIL import Image
p = sys.argv[1]
v = [Image.open(f) for f in sorted(glob.glob(p + "_v*.png"))]
c = [Image.open(f) for f in sorted(glob.glob(p + "_c*.png"))]
W = sum(i.width for i in v); H = v[0].height + (c[0].height if c else 0)
sh = Image.new("RGB", (max(W, sum(i.width for i in c)), H), (16, 16, 16)); x = 0
for i in v: sh.paste(i, (x, 0)); x += i.width
x = 0
for i in c: sh.paste(i, (x, v[0].height)); x += i.width
sh.save(p + "_sheet.png"); print(p + "_sheet.png")
PY
