#!/bin/sh
# bsheet.sh TAG : browser review sheet of ship/TAG.glb (4 views + 3 clip frames + head)
D=$(cd "$(dirname "$0")" && pwd); T=$1; mkdir -p $D/rb
for spec in "three:Idle:0.5:three" "front:Idle:0.5:front" "back:Idle:0.5:back" "side:Idle:0.5:side" "head:Idle:0.5:head" "walk:Walk:0.3:three" "work:Working:${WT:-0.42}:threeL" "death:Death:3.3:far"; do
  n=${spec%%:*}; r=${spec#*:}; c=${r%%:*}; r=${r#*:}; t=${r%%:*}; v=${r#*:}
  $D/shot.sh $D/rb/${T}_$n.png "m=ship/$T.glb&view=$v&clip=$c&t=$t" &
done; wait
python3 - "$D/rb/$T" <<'P'
import sys; from PIL import Image
b=sys.argv[1]; n=["three","front","back","side","head","walk","work","death"]
c=Image.new("RGB",(2080,1240))
for i,k in enumerate(n): c.paste(Image.open(f"{b}_{k}.png").convert("RGB"),(520*(i%4),620*(i//4)))
c.save(f"{b}_sheet.png")
P
