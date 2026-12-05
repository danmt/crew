#!/bin/sh
# meshsize.sh TAG : shipped size of the static mesh alone (no clips)
D=/home/claude/droids/sentinel; T=$1
/home/claude/droids/bl.sh -b $D/S/$T.blend --python /home/claude/droids/scripts/export_glb.py -- $D/S/$T.glb 0 2>&1 | grep -E "Error"
cd /home/claude/droids/nodetest && TINT=ff3030 node make_ship.mjs $D/S/$T.glb static /tmp/sent_static 0 >/dev/null
python3 -c "
import json,struct; d=json.load(open('/tmp/sent_static/static.json')); g=d['gltf']
raw=open('/tmp/sent_static/static.glb','rb').read(); jl=struct.unpack_from('<I',raw,12)[0]; js=json.loads(raw[20:20+jl])
nv=sum(js['accessors'][p['attributes']['POSITION']]['count'] for m in js['meshes'] for p in m['primitives'])
print('mesh-only bundle', len(json.dumps(d)), 'b64', len(d['bin64']), 'verts', nv)"
