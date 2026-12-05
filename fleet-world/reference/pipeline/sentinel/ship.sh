#!/bin/sh
# ship.sh TAG : S/TAG_a.glb -> strip static channels -> ship/sentinel.json (+webp), slot tint ff3030
D=/home/claude/droids/sentinel; T=$1
SHARE=${SHARE:-2} TOLR=${TOLR:-1e-3} python3 $D/tools/strip_static.py $D/S/${T}_a.glb $D/S/${T}_s.glb
cd /home/claude/droids/nodetest && RTOL=${RTOL:-1e-7} TINT=${TINT-} node make_ship.mjs $D/S/${T}_s.glb sentinel $D/ship 0 | tail -1
python3 $D/tools/name_nodes.py $D/ship/sentinel.json $D/ship/sentinel.glb
python3 $D/tools/compact_json.py $D/ship/sentinel.json
ls -l $D/ship/sentinel.json | awk '{print "sentinel.json", $5}'
