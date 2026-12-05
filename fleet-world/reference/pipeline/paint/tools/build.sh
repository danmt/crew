#!/bin/sh
# build.sh droid -> dump, bake, webp, pack into www/after (and ship/ if SHIP=1)
D=/home/claude/droids/paint; k=$1
case $k in c7|grok|codex) SRC=/home/claude/droids/runclips/ship/$k.json;; leader) SRC=/home/claude/droids/leader/ship/leader.json;; mechanic) SRC=/home/claude/droids/mechanic/ship/mechanic.json;; esac
MATS=$(python3 -c "import json;print(','.join(k for k,v in json.load(open('$D/recipes/${k}_mats.json')).items() if v.get('textured')))")
node $D/tools/dump.mjs $SRC $D/work/$k $MATS >/dev/null || exit 1
rm -f $D/work/$k/out/*; $D/venv/bin/python $D/tools/bake.py $D/work/$k $D/recipes/$k.json || exit 1
$D/venv/bin/python -c "
from PIL import Image
Image.open('$D/work/$k/out/basecolor.png').save('$D/work/$k/out/${k}_basecolor.webp',quality=${Q:-78},method=6)
Image.open('$D/work/$k/out/mr.png').save('$D/work/$k/out/${k}_mr.webp',quality=75,method=6)"
node $D/tools/pack.mjs $SRC $D/work/$k $D/www/after/$k.json $k $D/recipes/${k}_mats.json || exit 1
cp $D/work/$k/out/${k}_*.webp $D/www/after/
ls -la $D/work/$k/out/*.webp | awk '{print $5, $9}'
