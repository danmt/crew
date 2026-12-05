#!/bin/bash
# usage: rt.sh <bvh> <name> <start> <end> [opts]   (accumulates into $OUT, default anims/cand.blend)
S=/home/claude/tmp/claude-1000/-home-claude/1ac8234d-74ed-4dd1-9e04-17517a31464c/scratchpad
OUTF=${OUT:-$S/anims/cand.blend}
$S/bl.sh -b --python $S/anims/retarget.py -- $S/out/claude_droid_rigged.blend --legspread 8 --armspread 12 "$@" --out $OUTF 2>&1 | grep -E "SCALE|DONE|Error|Trace|line [0-9]"
