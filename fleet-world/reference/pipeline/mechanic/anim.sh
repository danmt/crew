#!/bin/sh
# anim.sh TAG : bake clips onto M/TAG.blend -> M/TAG_a.blend, export M/TAG_a.glb
D=/home/claude/droids/mechanic; T=$1; B=/home/claude/droids/bl.sh
$B -b $D/M/$T.blend --python $D/anims/build.py -- $D/M/${T}_a.blend 2>&1 | grep -E "REACH|DEATH|Error|Traceback|line [0-9]|Exception"
$B -b $D/M/${T}_a.blend --python /home/claude/droids/scripts/export_glb.py -- $D/M/${T}_a.glb 1 2>&1 | grep -E "Error"
