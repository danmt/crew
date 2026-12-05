#!/bin/sh
# build.sh TAG : model M/TAG.blend + static glb M/TAG.glb + review sheet rb/TAG_sheet.png
D=/home/claude/droids/mechanic; T=$1; B=/home/claude/droids/bl.sh
AB_DIR=$D/build $B -b --python $D/build/mbuild.py -- $D/M/$T.blend 2>&1 | grep -E "^STATS|^TRI|FLOAT|Error|Traceback|line [0-9]" | tail -${TAILN:-8}
$B -b $D/M/$T.blend --python /home/claude/droids/scripts/export_glb.py -- $D/M/$T.glb 0 2>&1 | grep -E "Error"
cd $D; for v in front three side back threeL top; do ./shot.sh rb/${T}_$v.png "m=M/$T.glb&view=$v&tint=${TINTV:-3cff64}" & done; wait
python3 sheet.py rb/${T}_sheet.png 3 rb/${T}_front.png rb/${T}_three.png rb/${T}_side.png rb/${T}_back.png rb/${T}_threeL.png rb/${T}_top.png
