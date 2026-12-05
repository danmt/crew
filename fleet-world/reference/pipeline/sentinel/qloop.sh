#!/bin/sh
# qloop.sh TAG : SQUIDDY review sheets from ship/sentinel.json -> rb/TAG_loopA.png (every clip, page distance) + rb/TAG_loopB.png (close-ups, magenta backfaces)
D=/home/claude/droids/sentinel; T=$1; cd $D; G=${M:-ship/sentinel.json}; Q="&tint=ff3030&w=320&h=400"
F3="3.0,1.9,3.6,0,1.0,0,42"; SD="4.2,1.3,0,0,1.0,0,40"; BK="-2.6,1.8,-3.4,0,1.0,0,42"
k=0; fs=""
for spec in "Idle 1.3 $F3 -" "Idle 2.6 $BK -" "Walk 0.4 $F3 -" "Walk 1.0 $SD -" "Run 0.3 $F3 -" "Run 0.6 $SD -" \
            "Working 0.6 3.4,1.6,0.8,0,1.3,0.7,44 1" "Working 2.6 3.0,2.8,-0.6,0,1.2,0.7,44 1" "Sleep 2 $F3 -" "Sleep 2 0,3.6,1.2,0,0,0,40 -" "Death 1.0 $F3 -" "Death 3.9 $F3 -"; do
  set -- $spec; X=""; [ "$4" = 1 ] && X="&disp=1.3"
  ./shot.sh rb/_la$k.png "m=$G&cam=$3&clip=$1&t=$2$X$Q" & fs="$fs rb/_la$k.png"; k=$((k+1)); [ $((k % 6)) = 0 ] && wait
done; wait; python3 sheet.py rb/${T}_loopA.png 6 $fs
k=0; fs=""; C="&bf=1&bloom=0&w=360&h=360"
for spec in "Idle 1.3 0.35,1.75,1.4,0,1.65,0,30" "Idle 1.3 -1.2,1.9,0.7,0,1.6,0,30" "Idle 1.3 0.7,1.0,1.0,0,1.25,0,32" "Idle 1.3 0,0.4,0.3,0,1.3,0,60" \
            "Working 2.6 1.4,1.6,0.6,0,1.45,0.9,38" "Working 2.6 -0.8,1.5,2.2,0,1.4,0.6,36" "Sleep 2 1.4,0.7,1.4,0,0.2,0,36" "Sleep 2 0,2.4,0.3,0,0,0,44" \
            "Walk 0.4 1.6,1.3,0.8,0,1.1,0,36" "Run 0.3 1.6,1.3,0.8,0,1.1,0.2,36" "Death 3.9 1.3,0.6,1.5,0,0.2,0,36" "Death 1.2 -1.4,0.6,-1.4,0,0.3,0,40"; do
  set -- $spec; ./shot.sh rb/_lb$k.png "m=$G&cam=$3&clip=$1&t=$2$C" & fs="$fs rb/_lb$k.png"; k=$((k+1)); [ $((k % 6)) = 0 ] && wait
done; wait; python3 sheet.py rb/${T}_loopB.png 6 $fs
