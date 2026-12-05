#!/usr/bin/env python3
# usage: sheet.py Action [ang=-60] [n=6] [lib] [suffix]   (needs frame count from action: reads via blender)
import sys, subprocess, os, json
from PIL import Image
S="/home/claude/tmp/claude-1000/-home-claude/1ac8234d-74ed-4dd1-9e04-17517a31464c/scratchpad"
act=sys.argv[1]; ang=sys.argv[2] if len(sys.argv)>2 else "-60"; n=int(sys.argv[3]) if len(sys.argv)>3 else 6
lib=sys.argv[4] if len(sys.argv)>4 else S+"/anims/anim_library.blend"
nf=int(sys.argv[5]) if len(sys.argv)>5 else 0
suffix=sys.argv[6] if len(sys.argv)>6 else ""
if not nf:
    out=subprocess.run([S+"/bl.sh","-b",lib,"--python-expr","import bpy;print('NF',int(bpy.data.actions['%s'].frame_range[1]))"%act],capture_output=True,text=True).stdout
    nf=int([l for l in out.split("\n") if l.startswith("NF")][0].split()[1])
frames=[1+round(i*(nf-1)/(n-1)) for i in range(n)] if n>1 else [1]
tmp=S+"/anims/sheets/_tmp"; os.makedirs(tmp,exist_ok=True)
procs=[]
for i,f in enumerate(frames):
    env=dict(os.environ,ACTION=act,FRAME=str(f),START_ANG=ang,FIXED_H="2.2")
    procs.append(subprocess.Popen([S+"/bl.sh","-b","--python",S+"/scripts/render_views.py","--",lib,f"{tmp}/{act}{suffix}_{i}",os.environ.get("RES","360"),"1"],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL))
    if len(procs)>=4:
        procs.pop(0).wait()
for p in procs: p.wait()
ims=[Image.open(f"{tmp}/{act}{suffix}_{i}_00.png") for i in range(n)]
w,h=ims[0].size
sheet=Image.new("RGB",(w*n,h))
for i,im in enumerate(ims): sheet.paste(im,(i*w,0))
name="front" if ang=="-90" else ""
dest=S+f"/anims/sheets/{act}{suffix}{'_front' if ang=='-90' else ''}.png"
sheet.save(dest); print(dest,frames,nf)
