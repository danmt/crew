#!/bin/sh
# zoom.sh SET OUT -> torso/abdomen detail shots for the four droids, side by side
D=/home/claude/droids/paint; S=$1; O=$2
$D/tools/shot.sh $D/meas/z_c7.png "set=$S&ms=c7&tints=6&mode=full&w=520&h=620&cam=1.2,1.55,-1.4,0,1.1,-2.9,34&bloom=1&bs=.45&nb=.03" &
$D/tools/shot.sh $D/meas/z_grok.png "set=$S&ms=grok&tints=6&mode=full&w=520&h=620&cam=1.2,1.5,-1.4,0,1.05,-2.9,34&bloom=1&bs=.45&nb=.03" &
$D/tools/shot.sh $D/meas/z_codex.png "set=$S&ms=codex&tints=6&mode=full&w=520&h=620&cam=1.3,1.4,-1.5,0,0.55,-2.9,34&bloom=1&bs=.45&nb=.03" &
$D/tools/shot.sh $D/meas/z_leader.png "set=$S&ms=leader&tints=b&mode=full&w=520&h=620&cam=1.1,1.75,-1.5,0,1.35,-2.9,34&bloom=1&bs=.45&nb=.03" &
wait
python3 -c "
from PIL import Image
ims=[Image.open('$D/meas/z_'+k+'.png').convert('RGB') for k in ('c7','grok','codex','leader')]
o=Image.new('RGB',(520*4,620));[o.paste(im,(i*520,0)) for i,im in enumerate(ims)];o.save('$O')"
