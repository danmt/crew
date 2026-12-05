#!/bin/sh
# cbuild.sh : bake Run on the Codex spider, export, merge into the shipped bundle, numeric QA
cd /home/claude/droids/runclips; B=../bl.sh; export CB_DIR=../codex/build
$B -b ../codex/L/C12_s.blend --python crun.py -- work/codex_r.blend 2>&1 | grep -E "^RUN|Error|Traceback|line [0-9]"
$B -b work/codex_r.blend --python exp_clips.py -- work/codex_rw.glb Run,Walk 2>&1 | grep -E "Error"
node merge_run.mjs ../anims_sleep/ship/codex.json work/codex_rw.glb work/codex.json Walk
MESH=CodexDroid EXTRA= $B -b work/codex_r.blend --python check.py -- Run ${VY:-0.0917} 2>&1 | grep -vE "^(Blender|Read|Fontconfig|$)" | grep -v "minZ per"
