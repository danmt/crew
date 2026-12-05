#!/bin/sh
# lmeas.sh TAG : L* hull vs floor (#1c1c16, gallery lights) from front, back, overhead (Idle t=1.3)
D=/home/claude/droids/sentinel; cd $D; G=${M:-ship/sentinel.json}; T=$1
for v in "front:0,1.6,4.2,0,1.2,-0.4,40" "back:0.3,1.9,-4.6,0,1.1,-0.5,40" "over:1.6,6.0,4.0,0,0.8,-0.4,36" "gal:3.0,1.9,3.6,0,1.0,-0.4,42"; do
  n=${v%%:*}; c=${v#*:}; B="m=$G&cam=$c&clip=Idle&t=1.3&w=400&h=400&pl=g&fc=1c1c16&fr=8&bloom=0"
  ./shot.sh rb/${T}_L$n.png "$B" & ./shot.sh rb/_m$n.png "$B&mask=1" & wait
  printf "%-6s " $n; python3 tools/lstar.py rb/${T}_L$n.png rb/_m$n.png
done
python3 sheet.py rb/${T}_L.png 4 rb/${T}_Lfront.png rb/${T}_Lback.png rb/${T}_Lover.png rb/${T}_Lgal.png
