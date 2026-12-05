#!/bin/sh
# close.sh SET OUTPREFIX [names] [extra] -> per droid 4 angles on the crew floor, montage OUTPREFIX.png
D=/home/claude/droids/paint; S=$1; O=$2; N=${3:-c7,grok,codex,leader,mechanic}; X=$4
mkdir -p $D/meas/cl
for n in $(echo $N | tr , ' '); do
  for v in "pg:0,4.6,0.9,0,0.8,-2.9,30" "tq:2.7,1.9,0.5,0,0.85,-2.9,30" "sd:4.4,1.3,-2.9,0,0.85,-2.9,30" "bk:-2.7,2.0,-6.4,0,0.85,-2.9,30"; do
    k=${v%%:*}; c=${v#*:}
    $D/tools/shot.sh $D/meas/cl/${S}_${n}_$k.png "set=$S&ms=$n&tints=${T:-6}&mode=full&w=420&h=480&cam=$c&bloom=1&bs=.45&nb=.03$X" &
  done
  wait
done
python3 - "$D" "$S" "$O" "$N" <<'PY'
import sys
from PIL import Image, ImageDraw
D,S,O,N=sys.argv[1:5]; N=N.split(','); ks=['pg','tq','sd','bk']
im=Image.new('RGB',(420*4,480*len(N)),(0,0,0)); dr=ImageDraw.Draw(im)
for r,n in enumerate(N):
    for c,k in enumerate(ks):
        try: im.paste(Image.open(f"{D}/meas/cl/{S}_{n}_{k}.png").convert('RGB'),(c*420,r*480))
        except Exception as e: print(e)
    dr.text((6,r*480+4),f"{S} {n}",fill=(255,255,255))
im.save(O)
PY
