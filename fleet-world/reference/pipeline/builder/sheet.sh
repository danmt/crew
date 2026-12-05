#!/bin/sh
# sheet.sh TAG : 8-view browser review sheet of ship/TAG.glb
D=$(cd "$(dirname "$0")" && pwd); T=$1; SH=$D/../grok/shot.sh
for spec in "three:Idle:0.5:4.2,2.2,4.8,0,0.35,0,30" "front:Idle:0.5:0,1.0,6.0,0,0.4,0,30" "side:Idle:0.5:6.0,1.0,0.1,0,0.4,0.1,30" "top:Idle:0.5:0.8,6.0,2.0,0,0.3,0.1,30" \
            "face:none:0:0.5,0.7,1.7,0,0.45,-0.2,24" "walk:Walk:0.25:4.2,2.2,4.8,0,0.35,0,30" "work:Working:0.6:-2.6,1.6,3.4,0,0.7,-0.2,30&st=0.45" "death:Death:3.4:3.6,2.6,4.2,0,0.25,0.1,30"; do
  n=${spec%%:*}; r=${spec#*:}; c=${r%%:*}; r=${r#*:}; t=${r%%:*}; v=${r#*:}
  $SH $D/rb/${T}_$n.png "m=cship/$T.glb&cam=$v&clip=$c&t=$t&rim=4ad0c0" &
done; wait
python3 - "$D/rb/$T" <<'P'
import sys; from PIL import Image
b=sys.argv[1]; n=["three","front","side","top","face","walk","work","death"]
c=Image.new("RGB",(2080,1240))
for i,k in enumerate(n): c.paste(Image.open(f"{b}_{k}.png").convert("RGB"),(520*(i%4),620*(i//4)))
c.save(f"{b}_sheet.png")
P
