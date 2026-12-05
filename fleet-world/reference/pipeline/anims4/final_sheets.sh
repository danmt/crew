#!/bin/sh
# Renders the review contact sheets into anims4/sheets/ (one Blender at a time).
cd "$(dirname "$0")"; BL=../bl.sh; R=300; SM=12
rm -rf sheets; mkdir -p sheets
FIXED_H=1.95 CENTER=0,0,0.93 $BL -b anim4_library.blend --python render_sheet.py -- Idle 1,15,29,43,50,57,71,92 front,side,34 sheets/Idle $R $SM >/dev/null 2>&1
FIXED_H=1.95 CENTER=0,0,0.93 $BL -b anim4_library.blend --python render_sheet.py -- Walk 1,5,9,13,18,22,26,30 front,side,34 sheets/Walk $R $SM >/dev/null 2>&1
FIXED_H=2.3 CENTER=0,-0.7,0.8 $BL -b anim4_library.blend --python render_sheet.py -- Death 1,7,22,36,46,62,71,100 front,side,34 sheets/Death $R $SM >/dev/null 2>&1
FIXED_H=1.8 CENTER=0,-0.25,0.95 $BL -b anim4_library.blend --python render_sheet.py -- Working 1,4,7,10,40,62,74,92 front sheets/Working $R $SM >/dev/null 2>&1
BENCH=1 FIXED_H=1.8 CENTER=0,-0.25,0.95 $BL -b anim4_library.blend --python render_sheet.py -- Working 1,4,7,10,40,62,74,92 side,34 sheets/Working $R $SM >/dev/null 2>&1
for c in Idle Walk Death Working; do python3 compose.py sheets/$c $c; rm -rf sheets/${c}_tiles; done
echo DONE
