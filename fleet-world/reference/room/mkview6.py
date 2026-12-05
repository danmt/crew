# room/view6/index.html = fleet/index.html (read only) with the v6 layout and kit, the v6 room size, ?cam=, ?clean, ?nobridge, ?v=XXXX,
# and ?ext=lift,fade : the exterior LOD (ship6/crew_room_ext) on room 1 with its Roof lifted by `lift` m and FacadeUpper at opacity `fade`
import json, re, shutil, os
H = "/home/claude/droids"; OUT = H + "/room/view6"
s = open(H + "/fleet/index.html").read()
L = json.load(open(H + "/room/out6/layout.json"))
def R(a, b, n=1, need=True):
    global s
    if not need and s.count(a) == 0: print("skip:", a[:50]); return
    assert s.count(a) == n, (a[:70], s.count(a)); s = s.replace(a, b)
s = re.sub(r"var LAYOUT=\{.*?\};\n", lambda m: "var LAYOUT=" + json.dumps(L, separators=(",", ":")) + ";\n", s, count=1, flags=re.S)
s = re.sub(r"var ROOM=\{w:[\d.]+,d:[\d.]+,seats:10\};", "var ROOM={w:%.1f,d:%.1f,seats:10};" % (2 * L["W"] + .7, 2 * L["D"] + .7), s, count=1)
R("cam.lookAt(CAM.target.x,0,CAM.target.z+off-1);\n}",
  "cam.lookAt(CAM.target.x,0,CAM.target.z+off-1);var QC=new URLSearchParams(location.search).get('cam');if(QC&&ZONES[0]){var q=QC.split(',').map(Number),z0=ZONES[0];cam.position.set(z0.x+q[0],q[1],z0.z+q[2]);cam.lookAt(z0.x+q[3],q[4],z0.z+q[5]);}if(/nobridge/.test(location.search)&&BRIDGE.group)BRIDGE.group.visible=false;if(window.__SILE){var SE=window.__SILE;scene.background=new THREE.Color(0xffffff);scene.traverse(function(o){if(!(o.isMesh||o.isLine||o.isSprite||o.isPoints))return;var p=o,inE=false;while(p){if(p===SE){inE=true;break;}p=p.parent;}if(!inE)o.visible=false;else if(!o.userData.sil){o.userData.sil=1;o.material=new THREE.MeshBasicMaterial({color:0});}});}var QP=new URLSearchParams(location.search).get('probe');if(QP&&ZONES[0]){var pp=QP.split(',').map(Number),z0=ZONES[0],P=new THREE.Vector3(z0.x+pp[0],1.2,z0.z+pp[1]),hits=[];scene.traverse(function(o){if(o.isMesh&&o.visible){var bb=new THREE.Box3().setFromObject(o);if(bb.containsPoint(P))hits.push((o.name||'?')+'<'+(o.parent&&o.parent.name)+'> '+bb.min.toArray().map(function(v){return v.toFixed(1)})+' '+bb.max.toArray().map(function(v){return v.toFixed(1)}));}});var e=document.getElementById('probe')||document.body.appendChild(Object.assign(document.createElement('pre'),{id:'probe'}));e.textContent='PROBE '+hits.join(' | ');}\n}")
R("decal.position.set(0,.212,LAYOUT.D-1.3)", "decal.position.set(LAYOUT.doorX||0,.212,(LAYOUT.doorZ||LAYOUT.D)-1.3)", need=False)
s = s.replace("</head>", "<style>body.clean>*:not(canvas){display:none!important}</style><script>if(/clean/.test(location.search))addEventListener('DOMContentLoaded',function(){document.body.classList.add('clean');});</script></head>", 1)
R('Z.variant={back:"AB"[h%2],side:"ABC"[(h>>>3)%3],front:"ABC"[(h>>>6)%3],mid:"AB"[(h>>>9)%2]};',
  'Z.variant={back:"AB"[h%2],side:"ABC"[(h>>>3)%3],front:"ABC"[(h>>>6)%3],mid:"AB"[(h>>>9)%2]};var QV=new URLSearchParams(location.search).get("v");if(QV)Z.variant={back:QV[0],side:QV[1],front:QV[2],mid:QV[3]};')
R("Z.walls.add(k);Z.kit=k;Z.floor.material.visible=false;}",
  "Z.walls.add(k);Z.kit=k;Z.floor.material.visible=false;var QE=new URLSearchParams(location.search).get('ext');if(QE&&Z===ZONES[0])glbFromJson('m/crew_room_ext.json').then(function(g){var e=g.scene,p=QE.split(',').map(Number);e.traverse(function(o){if(o.isMesh){o.castShadow=o.receiveShadow=true;}if(o.name==='Roof')o.position.y+=p[0];if(o.name==='FacadeUpper')o.traverse(function(m){if(m.isMesh){m.material=m.material.clone();m.material.transparent=true;m.material.opacity=p[1];m.material.depthWrite=p[1]>.99;}});if(o.isMesh)o.material=[].concat(o.material).map(function(m){if(m.name==='SignTint'){m=m.clone();m.emissive.set(Z.color);}else if(m.name==='BandTint'){m=m.clone();m.color.set(Z.color);}return m;}).reduce(function(a,m,i,arr){return arr.length===1?m:arr;},null);});Z.walls.add(e);if(/sil/.test(location.search))window.__SILE=e;});}")
# the live page (2026-12-04) reads TER in the grid shader before it is assigned: assign it first in the review copy
if "TER.toFixed" in s and "TER=150;var grid" not in s: s = s.replace("var grid=new THREE.Mesh(new THREE.PlaneGeometry(2*TER", "TER=150;var grid=new THREE.Mesh(new THREE.PlaneGeometry(2*TER", 1)
# the live page (2026-12-04, mid-edit) uses BT before its definition runs: move the table up in the review copy
_m = re.search(r"var CHT=\{.*?\n  crew:\{[^\n]*\}\};\n", s, flags=re.S)
if _m and s.index(_m.group(0)) > s.index("var PICK=[]"):
    s = s.replace(_m.group(0), "", 1); s = s.replace("var PICK=[]", _m.group(0) + "var PICK=[]", 1)
# the shipped models now live in m/v6 and m/host: mirror the page's model tree
for _d, _sub, _fs in os.walk(H + "/fleet/m"):
    _o = OUT + "/m" + _d[len(H + "/fleet/m"):]; os.makedirs(_o, exist_ok=True)
    for _f in _fs: shutil.copy(os.path.join(_d, _f), os.path.join(_o, _f))
os.makedirs(OUT + "/m/v6", exist_ok=True)
for _f in os.listdir(H + "/room/ship6"):
    if _f.endswith((".json", ".webp")): shutil.copy(H + "/room/ship6/" + _f, OUT + "/m/v6/" + _f)
open(OUT + "/index.html", "w").write(s)
os.makedirs(OUT + "/m", exist_ok=True)
for f in os.listdir(H + "/fleet/m"):
    if os.path.isfile(H + "/fleet/m/" + f): shutil.copy(H + "/fleet/m/" + f, OUT + "/m/" + f)
for f in os.listdir(H + "/room/ship6"):
    if f.endswith((".json", ".webp")): shutil.copy(H + "/room/ship6/" + f, OUT + "/m/" + f)
print("ok", len(s))
