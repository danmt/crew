#!/bin/bash
# Rebuilds anim_library.blend actions (without NLA push; run finalize.py afterwards)
cd /home/claude/tmp/claude-1000/-home-claude/1ac8234d-74ed-4dd1-9e04-17517a31464c/scratchpad/anims
export OUT=$PWD/anim_library.blend
rm -f $OUT $OUT.bak*
C=$PWD/src/cmu_bvh
./rt.sh $C/16_35.bvh Run 12 108 --cyclic --xy detrend --repeat 2 --legspread 10 --armspread 15
./rt.sh $C/13_39.bvh Jump 16 288 --xy zero
./rt.sh $C/13_17.bvh Punch 320 470 --speed 0.8 --xy zero
./rt.sh $C/75_16.bvh Kick 168 312 --speed 0.9 --xy zero
./rt.sh $C/13_17.bvh CombatIdle 30 210 --cyclic --blend 10 --xy zero
./rt.sh $C/77_09.bvh HitReact 215 500 --speed 1.5 --xy zero
./rt.sh $C/90_18.bvh Death 60 220 --speed 0.8 --xy zero --ground-pct 2 --hold 8
./rt.sh $C/20_01.bvh ChickenDance 220 580 --speed 1.1 --xy zero
