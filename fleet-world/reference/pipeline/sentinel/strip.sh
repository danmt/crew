#!/bin/sh
# strip.sh OUT CLIP DUR N CAM [extra] : N frames of CLIP across DUR seconds from camera CAM
D=/home/claude/droids/sentinel; cd $D; O=$1; C=$2; DUR=$3; N=$4; CAM=$5; X=$6; fs=""
for i in $(seq 0 $((N-1))); do t=$(python3 -c "print(round($DUR*$i/$N,3))")
  ./shot.sh rb/_s$(basename $O .png)_$i.png "m=${M:-ship/sentinel.json}&cam=$CAM&clip=$C&t=$t&tint=ff3030&w=300&h=300$X" & fs="$fs rb/_s$(basename $O .png)_$i.png"; [ $(((i+1) % 6)) = 0 ] && wait
done; wait; python3 sheet.py $O 6 $fs
