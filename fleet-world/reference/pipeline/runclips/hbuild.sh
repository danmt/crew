#!/bin/sh
# hbuild.sh c7|grok : bake Run onto the humanoid source blend, export, merge into the shipped bundle, numeric QA
cd /home/claude/droids/runclips; B=../bl.sh; T=$1
case $T in c7) SRC=../variants/simple2/L11_s.blend; M=ClaudeDroid;; grok) SRC=../grok/L/G35_s.blend; M=GrokDroid;; esac
export MESH=$M
$B -b $SRC --python hrun.py -- work/${T}_r.blend 2>&1 | grep -E "^RUN|Error|Traceback|line [0-9]"
$B -b work/${T}_r.blend --python exp_clips.py -- work/${T}_rw.glb Run,Walk 2>&1 | grep -E "Error"
node merge_run.mjs ../anims_sleep/ship/$T.json work/${T}_rw.glb work/$T.json Walk
$B -b work/${T}_r.blend --python check.py -- Run 0.1 2>&1 | grep -vE "^(Blender|Read|Fontconfig|$)" | grep -v "minZ per"
