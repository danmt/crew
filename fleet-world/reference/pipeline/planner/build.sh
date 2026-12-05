#!/bin/sh
# build.sh TAG : build model L/TAG.blend + static glb L/TAG.glb + review sheet rb/TAG_*.png
D=/home/claude/droids/leader; T=$1; B=/home/claude/droids/bl.sh
AB_DIR=$D/build $B -b --python $D/build/abuild.py -- $D/L/$T.blend 2>&1 | grep -E "^STATS|Error|Traceback|line [0-9]" | tail -5
$B -b $D/L/$T.blend --python /home/claude/droids/scripts/export_glb.py -- $D/L/$T.glb 0 2>&1 | grep -E "Error"
cd $D; for v in front three side back head headS; do ./shot.sh rb/${T}_$v.png "m=L/$T.glb&view=$v&tint=${TINTV:-ffb050}" & done; wait
python3 sheet.py rb/${T}_sheet.png 3 rb/${T}_front.png rb/${T}_three.png rb/${T}_side.png rb/${T}_back.png rb/${T}_head.png rb/${T}_headS.png
