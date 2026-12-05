#!/bin/sh
# loop.sh N : build, clips, export, ship, browser review sheet
S=$(cd "$(dirname "$0")/.." && pwd); D=$S/codex; T=$(printf "C%02d" $1); B=$S/bl.sh
export GB_DIR=$S/grok/build CB_DIR=$D/build
$B -b --python $D/build/cbuild.py -- $D/L/$T.blend 2>&1 | grep -E "^STATS|Error|Traceback|line [0-9]" | tail -5 | cut -c1-140
$B -b $D/L/$T.blend --python $D/build/canim.py -- $D/L/${T}_a.blend 2>&1 | grep -E "Error|Traceback|line [0-9]" | head -5
$B -b $D/L/${T}_a.blend --python $S/scripts/export_glb.py -- $D/L/${T}.glb 1 2>&1 | grep -E "Error"; (cd $S/nodetest && node make_ship.mjs $D/L/${T}.glb ${T} $D/ship 0 2>/dev/null | tail -1 | cut -c1-90)
$D/sheet.sh $T
