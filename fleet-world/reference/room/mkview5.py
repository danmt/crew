# room/view5/index.html = fleet/index.html (read only) with the v5 layout, the v5 room size, ?cam=px,py,pz,tx,ty,tz (relative to room 1) and ?clean (no HUD)
import json, re, shutil, os
H = "/home/claude/droids"; OUT = H + "/room/view5"
s = open(H + "/fleet/index.html").read()
L = json.load(open(H + "/room/out5/layout.json"))
def R(a, b, n=1, need=True):
    global s
    if not need and s.count(a) == 0: print("skip (already in the live page):", a[:50]); return
    assert s.count(a) == n, (a[:70], s.count(a)); s = s.replace(a, b)
s = re.sub(r"var LAYOUT=\{.*?\};\n", lambda m: "var LAYOUT=" + json.dumps(L, separators=(",", ":")) + ";\n", s, count=1, flags=re.S)
R("var ROOM={w:28.7,d:43.3,seats:10};", "var ROOM={w:%.1f,d:%.1f,seats:10};" % (2 * L["W"] + .7, 2 * L["D"] + .7), need=False)
R("cam.lookAt(CAM.target.x,0,CAM.target.z+off-1);\n}",
  "cam.lookAt(CAM.target.x,0,CAM.target.z+off-1);var QC=new URLSearchParams(location.search).get('cam');if(QC&&ZONES[0]){var q=QC.split(',').map(Number),z0=ZONES[0];cam.position.set(z0.x+q[0],q[1],z0.z+q[2]);cam.lookAt(z0.x+q[3],q[4],z0.z+q[5]);}if(/nobridge/.test(location.search)&&BRIDGE.group)BRIDGE.group.visible=false;if(/dbg/.test(location.search)&&ZONES[0].kit){var vv=[];ZONES[0].kit.traverse(function(o){if(/^v_|Holo/.test(o.name))vv.push(o.name+':'+o.visible+':'+(o.parent===ZONES[0].kit));});var e=document.getElementById('dbgv')||document.body.appendChild(Object.assign(document.createElement('pre'),{id:'dbgv'}));e.textContent=JSON.stringify(ZONES[0].variant)+' '+vv.join(' ');}\n}")
R("decal.position.set(0,.212,LAYOUT.D-1.3)", "decal.position.set(LAYOUT.doorX||0,.212,LAYOUT.D-1.3)", need=False)
s = s.replace("</head>", "<style>body.clean>*:not(canvas){display:none!important}</style><script>if(/clean/.test(location.search))addEventListener('DOMContentLoaded',function(){document.body.classList.add('clean');});</script></head>", 1)
R('Z.variant={back:"AB"[h%2],side:"ABC"[(h>>>3)%3],front:"ABC"[(h>>>6)%3],mid:"AB"[(h>>>9)%2]};',
  'h=Math.floor(h*4294967296);Z.variant={back:"AB"[h%2],side:"ABC"[(h>>>3)%3],front:"ABC"[(h>>>6)%3],mid:"AB"[(h>>>9)%2]};var QV=new URLSearchParams(location.search).get("v");if(QV)Z.variant={back:QV[0],side:QV[1],front:QV[2],mid:QV[3]};')
open(OUT + "/index.html", "w").write(s)
os.makedirs(OUT + "/m", exist_ok=True)
for f in os.listdir(H + "/fleet/m"): shutil.copy(H + "/fleet/m/" + f, OUT + "/m/" + f)
for f in os.listdir(H + "/room/ship5"):
    if f.endswith((".json", ".webp")): shutil.copy(H + "/room/ship5/" + f, OUT + "/m/" + f)
print("ok", len(s))
