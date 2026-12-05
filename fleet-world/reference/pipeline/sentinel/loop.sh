#!/bin/sh
# loop.sh TAG : review sheets from ship/sentinel.json -> rb/TAG_loopA.png (page distance, every clip) + rb/TAG_loopB.png (close-ups, magenta backfaces)
D=/home/claude/droids/sentinel; T=$1; cd $D; G=ship/sentinel.json; Q="&tint=ff3030&w=320&h=400"
k=0; fs=""
for spec in "Idle 1.3 three -" "Idle 2.0 backT -" "Walk 0.2 three -" "Walk 0.55 side -" "Run 0.1 three -" "Run 0.2 side -" "Working 0.6 side 1" "Working 2.6 cam=2.2,1.7,-1.6,0,1.0,0.6,34 1" "Sleep 2 three -" "Sleep 2 side -" "Death 1.0 three -" "Death 3.9 three -"; do
  set -- $spec; V="view=$3"; case $3 in cam=*) V=$3;; esac; X=""; [ "$4" = 1 ] && X="&disp=1.3"
  ./shot.sh rb/_la$k.png "m=$G&$V&clip=$1&t=$2$X$Q" & fs="$fs rb/_la$k.png"; k=$((k+1)); [ $((k % 6)) = 0 ] && wait
done; wait; python3 sheet.py rb/${T}_loopA.png 6 $fs
k=0; fs=""; C="&bf=1&bloom=0&w=360&h=360"
for spec in "Idle 1.3 0.6,1.3,1.7,0,1.15,0.3,30" "Idle 1.3 -1.6,1.3,0.6,0,1.1,0,30" "Idle 1.3 0.9,0.4,1.4,0.25,0.25,0.45,30" "Idle 1.3 0.9,0.15,0.9,0,0.6,0,55" \
            "Working 2.6 1.8,1.2,0.6,0.1,0.9,0.5,32" "Working 2.6 -1.2,1.0,2.0,0,0.8,0.4,34" "Sleep 2 1.6,0.9,1.6,0,0.4,0,32" "Death 3.9 1.6,0.9,1.6,0,0.3,0,32" \
            "Walk 0.2 2.0,0.5,0.3,0,0.3,0,34" "Run 0.1 2.0,0.5,0.3,0,0.3,0,34" "Idle 1.3 0,3.2,0.3,0,1.2,0,40" "Death 3.9 -1.4,0.5,-1.4,0,0.3,0,34"; do
  set -- $spec; ./shot.sh rb/_lb$k.png "m=$G&cam=$3&clip=$1&t=$2$C" & fs="$fs rb/_lb$k.png"; k=$((k+1)); [ $((k % 6)) = 0 ] && wait
done; wait; python3 sheet.py rb/${T}_loopB.png 6 $fs
