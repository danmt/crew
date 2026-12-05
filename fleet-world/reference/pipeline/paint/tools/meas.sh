#!/bin/sh
# meas.sh SET DIST [extra query] -> renders full/empty/mask and prints measure json
D=/home/claude/droids/paint; S=$1; T=$2; X=$3; O=$D/meas/${S}_d${T}
$D/tools/shot.sh ${O}_full.png "set=$S&mode=full&dist=$T&bloom=0$X" &
$D/tools/shot.sh ${O}_empty.png "set=$S&mode=empty&dist=$T&bloom=0$X" &
$D/tools/shot.sh ${O}_mask.png "set=$S&mode=mask&dist=$T$X" &
wait
python3 $D/tools/measure.py ${O}_full.png ${O}_empty.png ${O}_mask.png
