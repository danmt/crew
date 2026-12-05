#!/bin/sh
# loop.sh N : build, glow kit, import clips, review renders, byte budget
S=$(cd "$(dirname "$0")/../.." && pwd); D=$S/variants/simple2; N=$1; T=$(printf "L%02d" $N); B=$S/bl.sh
$B -b --python $D/build.py -- $D/$T.blend 2>&1 | grep -E "^STATS|^ATLAS|Error|Traceback|line [0-9]" | tail -5
A=$D/${T}_anchors.json
eval $(python3 -c "import json;d=json.load(open('$A'));print(' '.join(f'export {k}={v}' for k,v in d.items()))")
OLD_MATS=GlowSlot BEZEL=0 $B -b $D/$T.blend --python $S/scripts/glowkit.py -- $D/${T}_g.blend 2>&1 | grep -E "LIGHT|GLOWKIT|Error|Traceback"
$B -b $D/${T}_g.blend --python $S/anims4/import_anim4_v2.py -- $D/${T}_a.blend 2>&1 | grep -E "IMPORTED|Error" | head -1
RT=1 $B -b $D/${T}_a.blend --python $D/review.py -- $D/r/$T 2>&1 | grep -E "REVIEW|Error|Traceback"
$B -b $D/${T}_a.blend --python $S/scripts/export_glb.py -- $D/${T}.glb 1 2>&1 | grep -E "Error" ; (cd $S/nodetest && node make_ship.mjs $D/${T}.glb ${T} $D/ship 0 2>/dev/null | tail -1)
