#!/bin/sh
# posesheet.sh blend outname "Action:frame ..." 
D=$(cd "$(dirname "$0")/.." && pwd); B=$1; O=$2; shift 2
i=0; files=""
for af in $@; do
  a=${af%%:*}; f=${af##*:}
  ACTION=$a FRAME=$f START_ANG=-60 FIXED_H=2.0 $D/bl.sh -b --python $D/scripts/render_views.py -- $B $D/render/${O}_$i 360 2 >/dev/null 2>&1
  files="$files $D/render/${O}_${i}_00.png $D/render/${O}_${i}_01.png"; i=$((i+1))
done
python3 -c "
import sys
from PIL import Image
fs=sys.argv[2:]; ims=[Image.open(f) for f in fs]
c=Image.new('RGB',(360*len(ims),360))
for k,im in enumerate(ims): c.paste(im,(360*k,0))
c.save(sys.argv[1])" $D/render/${O}_sheet.png $files
