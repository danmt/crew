#!/bin/sh
# loop.sh TAG : review sheet from ship/leader.json -> rb/TAG_loopA.png (page distance, every clip) and rb/TAG_loopB.png (close-ups)
D=/home/claude/droids/leader; T=$1; cd $D; G=ship/leader.json; Q="&tint=ffb050&w=320&h=400"
k=0; fs=""
for spec in "Idle 1.3 three" "Idle 2.0 backT" "Walk 0.3 three" "Walk 0.85 side" "Working 0.6 three" "Working 3.9 three" "Sleep 2 three" "Sleep 2 side" "Death 1.0 three" "Death 3.9 three" "Death 3.9 side" "Death 0.4 backT"; do
  set -- $spec; ./shot.sh rb/_la$k.png "m=$G&view=$3&clip=$1&t=$2&st=0.37$Q" & fs="$fs rb/_la$k.png"; k=$((k+1)); [ $((k % 4)) = 0 ] && wait
done; wait; python3 sheet.py rb/${T}_loopA.png 4 $fs
k=0; fs=""; C="&bf=1&bloom=0&w=360&h=360"
for spec in "Idle 1.3 0.75,1.85,1.35,0,1.72,0,22" "Idle 1.3 0,1.72,1.6,0,1.72,0,20" "Sleep 2 -1.0,1.9,-1.1,0,1.7,0,22" "Death 3.9 1.0,1.5,1.2,0,1.3,0,22" \
            "Idle 1.3 0,1.05,-1.2,0,0.98,0,35" "Walk 0.5 -0.9,1.1,-0.7,0,0.98,0,35" "Working 0.6 -0.6,1.2,0.9,-0.1,0.95,0.4,30" "Working 3.9 0.6,1.2,0.9,0.1,0.95,0.4,30" \
            "Idle 1.3 1.0,1.5,0.5,0.25,1.3,0,25" "Working 2.0 -1.0,1.4,0.9,-0.25,1.25,0,25" "Idle 1.3 0.7,0.35,1.0,0,0.1,0.05,30" "Walk 0.3 -0.8,0.4,0.9,0,0.12,0,32"; do
  set -- $spec; ./shot.sh rb/_lb$k.png "m=$G&cam=$3&clip=$1&t=$2$C" & fs="$fs rb/_lb$k.png"; k=$((k+1)); [ $((k % 4)) = 0 ] && wait
done; wait; python3 sheet.py rb/${T}_loopB.png 4 $fs
