#!/bin/sh
# strip.sh TAG Clip N cam [dur] : N-frame filmstrip of a clip from ship/TAG.glb (at the standard bench)
D=$(cd "$(dirname "$0")" && pwd); T=$1; C=$2; N=$3; CAM=$4; DUR=${5:-3.0}; SH=$D/../grok/shot.sh
i=0; T0=${T0:-0}; while [ $i -lt $N ]; do t=$(python3 -c "print(round($T0+$DUR*$i/$N,3))"); $SH $D/rb/${T}_s$i.png "m=cship/$T.glb&clip=$C&rim=4ad0c0&st=${ST:-0.45}&cam=$CAM&t=$t&w=360&h=300" & i=$((i+1)); done; wait
python3 - "$D/rb/${T}" $N <<'P'
import sys; from PIL import Image
b,n=sys.argv[1],int(sys.argv[2]); c=Image.new("RGB",(360*6,300*((n+5)//6)))
for i in range(n): c.paste(Image.open(f"{b}_s{i}.png").convert("RGB"),(360*(i%6),300*(i//6)))
c.save(f"{b}_strip.png")
P
