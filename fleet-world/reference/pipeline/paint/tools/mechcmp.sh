#!/bin/sh
D=/home/claude/droids/paint; O=$1
$D/tools/shot.sh $D/meas/mc_pg.png "set=after&ms=grok,mechanic,c7&tints=6,3,6&dx=1.6&mode=full&w=900&h=520&dist=9&bloom=1&bs=.45" &
$D/tools/shot.sh $D/meas/mc_z.png "set=after&ms=mechanic&tints=3&mode=full&w=520&h=620&cam=1.2,1.3,-1.6,0,0.75,-2.9,34&bloom=1&bs=.45&nb=.03" &
$D/tools/shot.sh $D/meas/mc_bk.png "set=after&ms=mechanic&tints=3&mode=full&w=520&h=620&cam=-1.3,1.5,-4.4,0,0.75,-2.9,34&bloom=1&bs=.45&nb=.03" &
wait
python3 -c "
from PIL import Image
a=Image.open('$D/meas/mc_pg.png').convert('RGB');b=Image.open('$D/meas/mc_z.png').convert('RGB');c=Image.open('$D/meas/mc_bk.png').convert('RGB')
o=Image.new('RGB',(900+1040,620));o.paste(a,(0,50));o.paste(b,(900,0));o.paste(c,(1420,0));o.save('$O')"
