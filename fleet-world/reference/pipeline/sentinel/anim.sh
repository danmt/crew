#!/bin/sh
# anim.sh TAG : bake clips onto S/TAG.blend -> S/TAG_a.blend + S/TAG_a.glb
D=/home/claude/droids/sentinel; T=$1; B=/home/claude/droids/bl.sh
$B -b $D/S/$T.blend --python $D/anims/${CL:-qclips}.py -- $D/S/${T}_a.blend 2>&1 | grep -E "BAKED|QA|Error|Traceback|line [0-9]|^  "
$B -b $D/S/${T}_a.blend --python /home/claude/droids/scripts/export_glb.py -- $D/S/${T}_a.glb 1 2>&1 | grep -E "Error"; true
