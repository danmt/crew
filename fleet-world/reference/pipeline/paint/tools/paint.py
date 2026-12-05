#!/usr/bin/env python3
"""paint.py: repaint shipped droid JSONs (material factors only; geometry/skins/clips/slotTint untouched).
PAL[file][material] = (sRGB hex, metallic, roughness). Writes paint/ship/<file>.json and www/after/."""
import json, shutil, os
D='/home/claude/droids'
SRC={'c7':D+'/runclips/ship/c7.json','grok':D+'/runclips/ship/grok.json','codex':D+'/runclips/ship/codex.json','leader':D+'/leader/ship/leader.json'}
def lin(h):
    c=[int(h[i:i+2],16)/255 for i in (1,3,5)]
    return [round(x/12.92 if x<=0.04045 else ((x+0.055)/1.055)**2.4,4) for x in c]
PAL=json.load(open(D+'/paint/tools/palette.json'))
for k,src in SRC.items():
    o=json.load(open(src)); mats={m['name']:m for m in o['gltf']['materials']}
    for name,(hx,met,rough) in PAL.get(k,{}).items():
        m=mats[name]; assert not (m.get('extras') or {}).get('slotTint')
        p=m.setdefault('pbrMetallicRoughness',{}); p['baseColorFactor']=lin(hx)+[1]; p['metallicFactor']=met; p['roughnessFactor']=rough
    s=json.dumps(o,separators=(',',':'))
    for out in (D+'/paint/ship/'+k+'.json',D+'/paint/www/after/'+k+'.json'): open(out,'w').write(s)
    print(k,os.path.getsize(src),len(s),'%+.2f%%'%(100*(len(s)/os.path.getsize(src)-1)))
for f in ('c7','grok','codex','leader'): shutil.copy(D+'/paint/www/before/'+f+'_emissive.webp',D+'/paint/www/after/')
shutil.copy(D+'/mechanic/ship/mechanic.json',D+'/paint/www/after/'); shutil.copy(D+'/mechanic/ship/mechanic_emissive.webp',D+'/paint/www/after/')
