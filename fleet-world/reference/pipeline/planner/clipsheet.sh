#!/bin/sh
# clipsheet.sh GLB TAG VIEW [extra query] : 5 frames per clip -> rb/TAG_<clip>.png and rb/TAG_clips.png
G=$1; T=$2; V=${3:-three}; X=$4; D=/home/claude/droids/leader; cd $D
for spec in "Idle:0 0.8 1.6 2.4 3.2" "Walk:0 0.23 0.45 0.68 0.9" "Working:0.3 1.0 2.0 3.2 4.3" "Sleep:0 1 2 3 3.9" "Death:0.4 1.0 1.8 2.6 3.6" "Run:0 0.12 0.24 0.37 0.49 0.61"; do
  c=${spec%%:*}; ts=${spec#*:}; k=0; fs=""
  for t in $ts; do ./shot.sh rb/_${T}_${c}_$k.png "m=$G&view=$V&clip=$c&t=$t&tint=ffb050&w=360&h=460$X" & fs="$fs rb/_${T}_${c}_$k.png"; k=$((k+1)); done; wait
  python3 sheet.py rb/${T}_${c}.png 6 $fs
done
python3 sheet.py rb/${T}_clips.png 1 rb/${T}_Idle.png rb/${T}_Walk.png rb/${T}_Working.png rb/${T}_Sleep.png rb/${T}_Death.png rb/${T}_Run.png
