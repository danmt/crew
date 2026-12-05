#!/bin/sh
# anim.sh TAG : bake clips onto L/TAG.blend -> L/TAG_a.blend, export L/TAG_a.glb
D=/home/claude/droids/leader; T=$1; B=/home/claude/droids/bl.sh
$B -b $D/L/$T.blend --python $D/anims/build.py -- $D/L/${T}_a.blend 2>&1 | grep -E "REACH|DEATH|Error|Traceback|line [0-9]"
$B -b $D/L/${T}_a.blend --python /home/claude/droids/scripts/export_glb.py -- $D/L/${T}_a.glb 1 2>&1 | grep -E "Error"
