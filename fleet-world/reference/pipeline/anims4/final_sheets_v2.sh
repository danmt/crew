#!/bin/sh
# v2 contact sheets on the simplified droid mesh (anim4_library_v2.blend) -> sheets_v2/
cd "$(dirname "$0")"; BL=../bl.sh; R=300; SM=12; L=anim4_library_v2.blend; D=sheets_v2
rm -rf $D; mkdir -p $D
FIXED_H=1.95 CENTER=0,0,0.93 $BL -b $L --python render_sheet.py -- Idle 1,15,29,43,50,57,71,92 front,side,34 $D/Idle $R $SM >/dev/null 2>&1
FIXED_H=1.95 CENTER=0,0,0.93 $BL -b $L --python render_sheet.py -- Walk 1,5,9,13,18,22,26,30 front,side,34 $D/Walk $R $SM >/dev/null 2>&1
FIXED_H=2.3 CENTER=0,-0.7,0.8 $BL -b $L --python render_sheet.py -- Death 1,7,22,36,46,62,71,100 front,side,34 $D/Death $R $SM >/dev/null 2>&1
BENCH=0.84,-0.37 FIXED_H=1.8 CENTER=0,-0.25,0.92 $BL -b $L --python render_sheet.py -- Working 1,5,8,10,12,14,85,112 front,side,34 $D/Working $R $SM >/dev/null 2>&1
for c in Idle Walk Death Working; do python3 compose.py $D/$c $c; rm -rf $D/${c}_tiles; done
echo DONE
