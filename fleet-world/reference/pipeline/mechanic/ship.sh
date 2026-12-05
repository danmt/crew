#!/bin/sh
# ship.sh TAG : M/TAG_a.glb -> strip static channels -> ship/mechanic.json (+webp) with the role tint
D=/home/claude/droids/mechanic; T=$1
python3 $D/tools/strip_static.py $D/M/${T}_a.glb $D/M/${T}_s.glb
cd /home/claude/droids/nodetest && RTOL=${RTOL:-1e-4} TINT=3cff64 node make_ship.mjs $D/M/${T}_s.glb mechanic $D/ship 0 | tail -1
python3 $D/tools/name_nodes.py $D/ship/mechanic.json $D/ship/mechanic.glb
ls -l $D/ship/ | awk '{print $9, $5}'
