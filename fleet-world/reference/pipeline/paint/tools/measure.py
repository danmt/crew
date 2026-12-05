#!/usr/bin/env python3
"""measure.py full.png empty.png mask.png [names] -> per-droid body luminance vs the floor behind it.
Mask: droid i flat in MASKC[i]; glow materials black (excluded). Mask eroded 1 px to drop AA edges."""
import sys, json, numpy as np
from PIL import Image
MASKC=[(255,0,0),(0,255,0),(0,0,255),(255,255,0),(255,0,255),(0,255,255)]
def lin(a):
    a=a/255.0; return np.where(a<=0.04045,a/12.92,((a+0.055)/1.055)**2.4)
def Y(img): l=lin(img[...,:3].astype(np.float64)); return 0.2126*l[...,0]+0.7152*l[...,1]+0.0722*l[...,2]
def lab(img):
    l=lin(img[...,:3].astype(np.float64)); M=np.array([[0.4124,0.3576,0.1805],[0.2126,0.7152,0.0722],[0.0193,0.1192,0.9505]])
    xyz=l@M.T/np.array([0.95047,1.0,1.08883]); f=np.where(xyz>0.008856,np.cbrt(xyz),7.787*xyz+16/116)
    return np.stack([116*f[...,1]-16,500*(f[...,0]-f[...,1]),200*(f[...,1]-f[...,2])],-1)
def Lstar(y): return np.where(y>0.008856,116*np.cbrt(y)-16,903.3*y)
full=np.asarray(Image.open(sys.argv[1]).convert('RGB')); empty=np.asarray(Image.open(sys.argv[2]).convert('RGB')); mask=np.asarray(Image.open(sys.argv[3]).convert('RGB')).astype(int)
names=(sys.argv[4] if len(sys.argv)>4 else 'c7,grok,codex,leader,mechanic').split(',')
Yf,Ye=Y(full),Y(empty); Af,Ae=lab(full),lab(empty); out={}
for i,n in enumerate(names):
    c=MASKC[i]; m=(np.abs(mask-np.array(c)).sum(-1)<60)
    e=m.copy(); e[1:]&=m[:-1]; e[:-1]&=m[1:]; e[:,1:]&=m[:,:-1]; e[:,:-1]&=m[:,1:]
    if e.sum()<20: e=m
    yd,yb=Yf[e],Ye[e]; Ld,Lb=Lstar(yd),Lstar(yb)
    out[n]=dict(px=int(e.sum()),Ld=round(float(Ld.mean()),1),Lfloor=round(float(Lb.mean()),1),dL=round(float(Ld.mean()-Lb.mean()),1),
        absdL=round(float(np.abs(Ld-Lb).mean()),1),wcag=round(float((max(yd.mean(),yb.mean())+.05)/(min(yd.mean(),yb.mean())+.05)),2),
        weber=round(float((yd.mean()-yb.mean())/yb.mean()),2),sep10=round(float((np.abs(Ld-Lb)>10).mean()*100)),Lp90=round(float(np.percentile(Ld,90)),1),Lsd=round(float(Ld.std()),1),dE=round(float(np.linalg.norm(Af[e]-Ae[e],axis=-1).mean()),1),C=round(float(np.hypot(Af[e][:,1],Af[e][:,2]).mean()),1))
print(json.dumps(out))
