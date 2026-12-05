#!/bin/sh
# shots.sh T : re-shoot the Working test sheet for ship/T.glb (no rebake)
D=$(cd "$(dirname "$0")" && pwd); T=$1; SH=$D/../grok/shot.sh; Q="m=cship/$T.glb&clip=Working&rim=4ad0c0&st=${ST:-0.45}"
for spec in "side:0.5:4.4,1.0,0.6,0,0.6,0.5,30" "three:0.5:3.0,1.9,3.4,0,0.6,0.4,30" "sideB:1.6:4.4,1.0,0.6,0,0.6,0.5,30" "close:0.5:1.2,1.3,1.8,0,0.85,0.55,22" "front:0.5:0,1.3,4.2,0,0.6,0,30" "back:0.5:-3.2,2.2,-3.0,0,0.4,0,30"; do
  n=${spec%%:*}; r=${spec#*:}; t=${r%%:*}; v=${r#*:}
  $SH $D/rb/${T}_w$n.png "$Q&cam=$v&t=$t" &
done; wait
python3 - "$D/rb/$T" <<'P'
import sys; from PIL import Image
b=sys.argv[1]; n=["side","three","sideB","close","front","back"]
c=Image.new("RGB",(1560,1240))
for i,k in enumerate(n): c.paste(Image.open(f"{b}_w{k}.png").convert("RGB"),(520*(i%3),620*(i//3)))
c.save(f"{b}_wsheet.png")
P
