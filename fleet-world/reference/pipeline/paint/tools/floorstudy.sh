#!/bin/sh
D=/home/claude/droids/paint
[ -s $D/meas/after_d30_mask.png ] || $D/tools/shot.sh $D/meas/after_d30_mask.png "set=after&mode=mask&dist=30"
for spec in "base:" "0b0f15m5:&floor=0b0f15&fmat=Inset&fmetal=.5" "0b0f15:&floor=0b0f15&fmat=Inset&fmetal=.1&frough=.85" "141a22:&floor=141a22&fmat=Inset&fmetal=.1&frough=.85" "1c232c:&floor=1c232c&fmat=Inset&fmetal=.1&frough=.85" "262e38:&floor=262e38&fmat=Inset&fmetal=.1&frough=.85" "323b47:&floor=323b47&fmat=Inset&fmetal=.1&frough=.85" "base_nb:&nb=.03"; do
  f=${spec%%:*}; X=${spec#*:}; O=$D/meas/fl_$f
  $D/tools/shot.sh ${O}_full.png "set=after&mode=full&dist=30&bloom=0$X" &
  $D/tools/shot.sh ${O}_empty.png "set=after&mode=empty&dist=30&bloom=0$X" &
  wait
  echo "$f $(python3 $D/tools/measure.py ${O}_full.png ${O}_empty.png $D/meas/after_d30_mask.png)"
done
