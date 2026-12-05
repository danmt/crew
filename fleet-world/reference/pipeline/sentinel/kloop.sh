#!/bin/sh
# kloop.sh TAG : squid-hunter review sheets (M=model, default ship) -> rb/TAG_loopA.png (page distance, every clip) + rb/TAG_loopB.png (close-ups, magenta backfaces)
D=/home/claude/droids/sentinel; T=$1; cd $D; G=${M:-ship/sentinel.json}; Q="&w=320&h=400"
F3="3.0,1.9,3.6,0,1.0,-0.4,42"; SD="4.4,1.4,-0.5,0,1.0,-0.5,40"; OV="1.6,6.0,4.0,0,0.8,-0.4,36"; BK="-2.6,1.8,-3.4,0,1.0,0,42"
k=0; fs=""
for spec in "Idle 1.3 $OV -" "Idle 1.3 $F3 -" "Idle 2.6 $SD -" "Walk 0.4 $F3 -" "Walk 1.0 $OV -" "Run 0.3 $SD -" \
            "Working 0.6 3.4,1.6,0.8,0,1.3,0.7,44 1" "Working 2.6 3.0,2.8,-0.6,0,1.2,0.7,44 1" "Sleep 2 $F3 -" "Sleep 2 $OV -" "Death 1.0 $F3 -" "Death 3.9 $OV -"; do
  set -- $spec; X=""; [ "$4" = 1 ] && X="&disp=1.3"
  ./shot.sh rb/_ka$k.png "m=$G&cam=$3&clip=$1&t=$2$X$Q" & fs="$fs rb/_ka$k.png"; k=$((k+1)); [ $((k % 6)) = 0 ] && wait
done; wait; python3 sheet.py rb/${T}_loopA.png 6 $fs
k=0; fs=""; C="&bf=1&bloom=0&w=360&h=360"
for spec in "Idle 1.3 0.35,1.6,1.4,0,1.5,0.5,28" "Idle 1.3 -0.9,2.1,-1.3,0,1.5,0.2,34" "Idle 1.3 0.8,0.6,0.9,0,1.3,0.1,44" "Idle 1.3 1.6,0.9,-2.4,0,0.7,-1.4,40" \
            "Working 2.6 1.2,1.7,0.4,0.1,1.45,1.1,36" "Working 2.6 -1.0,1.9,-1.2,0,1.4,0.8,40" "Sleep 2 1.6,0.8,1.6,0,0.2,0,36" "Sleep 2 0,3.4,0.3,0,0,-0.3,44" \
            "Walk 0.4 2.2,1.2,-0.4,0,1.1,-0.7,40" "Run 0.3 2.2,1.3,-0.6,0,1.2,-0.9,44" "Death 3.9 1.4,0.7,1.6,0,0.2,-0.3,36" "Death 1.0 -1.6,1.0,-1.4,0,0.8,0,40"; do
  set -- $spec; ./shot.sh rb/_kb$k.png "m=$G&cam=$3&clip=$1&t=$2$C" & fs="$fs rb/_kb$k.png"; k=$((k+1)); [ $((k % 6)) = 0 ] && wait
done; wait; python3 sheet.py rb/${T}_loopB.png 6 $fs
