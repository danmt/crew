#!/bin/sh
# quad.sh OUT GLB "clip t cam;clip t cam;..." [extra] : arbitrary shots tiled 3 per row
O=$1; G=$2; L=$3; X=$4; D=/home/claude/droids/mechanic; cd $D; k=0; fs=""
IFS=';'; for spec in $L; do
  IFS=' '; set -- $spec; st=""; [ "$1" = Working ] && st="&st=0.42"
  ./shot.sh rb/_q_$k.png "m=$G&clip=$1&t=$2&cam=$3&tint=3cff64&w=${W:-480}&h=${W:-480}$st$X" & fs="$fs rb/_q_$k.png"; k=$((k+1)); [ $((k % 6)) = 0 ] && wait
  IFS=';'
done; wait; IFS=' '
python3 sheet.py $O 3 $fs
