#!/bin/sh
# wtest.sh TAG [blend=C08] : rebake clips on a built blend, ship, shoot Working at the standard bench
S=$(cd "$(dirname "$0")/.." && pwd); D=$S/codex; T=$1; BL=${2:-C09}; B=$S/bl.sh
export CB_DIR=$D/build
$B -b $D/L/$BL.blend --python $D/build/canim.py -- $D/L/${T}_a.blend 2>&1 | grep -E "Error|Traceback|line [0-9]" | head -5
$B -b $D/L/${T}_a.blend --python $S/scripts/export_glb.py -- $D/L/${T}.glb 1 2>&1 | grep -E "Error"; (cd $S/nodetest && node make_ship.mjs $D/L/${T}.glb ${T} $D/ship 0 2>/dev/null | tail -1 | cut -c1-60)
SH=$S/grok/shot.sh; Q="m=cship/$T.glb&clip=Working&rim=4ad0c0&st=0.45"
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
