#!/bin/sh
# ship.sh TAG : L/TAG_a.glb -> strip static channels -> ship/leader.json (+webp) with the slot tint
D=/home/claude/droids/leader; T=$1
python3 $D/tools/strip_static.py $D/L/${T}_a.glb $D/L/${T}_s.glb
cd /home/claude/droids/nodetest && RTOL=${RTOL:-1e-4} TINT=ffb050 node make_ship.mjs $D/L/${T}_s.glb leader $D/ship 0 | tail -1
python3 $D/tools/name_nodes.py $D/ship/leader.json $D/ship/leader.glb
ls -l $D/ship/leader.json | awk '{print "leader.json", $5}'
