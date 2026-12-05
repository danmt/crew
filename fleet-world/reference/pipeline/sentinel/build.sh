#!/bin/sh
# build.sh TAG : model S/TAG.blend
D=/home/claude/droids/sentinel; T=$1; B=/home/claude/droids/bl.sh
AB_DIR=$D/build $B -b --python $D/build/kbuild.py -- $D/S/$T.blend 2>&1 | grep -E "^STATS|^EYES|^TRI|Error|Traceback|line [0-9]|^  " | head -60
