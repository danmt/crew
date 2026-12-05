#!/bin/sh
# loop.sh N : build, import clips, review renders, export, byte budget
S=$(cd "$(dirname "$0")/.." && pwd); D=$S/grok; T=$(printf "G%02d" $1); B=$S/bl.sh
GB_DIR=$D/build $B -b --python $D/build/gbuild.py -- $D/L/$T.blend 2>&1 | grep -E "^STATS|Error|Traceback|line [0-9]" | tail -5
$B -b $D/L/$T.blend --python ${ANIMS:-$D/anims/import_grok.py} -- $D/L/${T}_a.blend 2>&1 | grep -E "IMPORTED|Error" | head -1
: skip blender review

$B -b $D/L/${T}_a.blend --python $S/scripts/export_glb.py -- $D/L/${T}.glb 1 2>&1 | grep -E "Error"; (cd $S/nodetest && node make_ship.mjs $D/L/${T}.glb ${T} $D/ship 0 2>/dev/null | tail -1)
./bsheet.sh $T
