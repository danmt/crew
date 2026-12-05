# stage 24: the locked building view, the asset loader and cache, the video-call portrait.
# 1. An open building is a locked single-building view. Opening one fades to the backdrop (0.2 s), cuts to that
#    building alone (every other building, the roads and lamps hidden, the far terrain lost in a close fog, the camera
#    clamped to it), fades back (0.3 s), then the roof lifts. Leaving (Esc, World, home, the minimap, the HUD selecting
#    something in another building) fades out and back the same way. A click on empty floor inside does not leave.
#    Other buildings' droids keep their simulation; their meshes are hidden and their mixers wait.
# 2. A loading screen at startup fetches every model and texture in parallel, with a bar driven by bytes, then warms
#    the GPU (every interior compiled, its textures uploaded) before the start screen. Fetched files are kept in
#    memory (the page's own fetches are served from it) and in Cache Storage for the next visit (feature-detected,
#    never blocking); the loader says "from cache" when it hits.
# 3. The selected droid's miniature is a video call: only the droid is rendered (its own layer and three lights of its
#    own), face-on at eye level with a per-role head-and-shoulders framing, its live clip playing, over a soft
#    defocused backdrop in its colour; a slight webcam sway; LIVE, a call timer, a name chip, a state pill and signal
#    bars on top. Asleep dims it; silent freezes the last frame, grey, with SIGNAL LOST.
import json, os, hashlib
s = open("index.html").read()
def R(a, b, n=1):
    global s
    c = s.count(a)
    assert c == n, (c, a[:90])
    s = s.replace(a, b)
def RF(name, new):
    global s
    a = s.index("\nfunction " + name + "(") + 1
    ends = [s.find(t, a + 10) for t in ("\nfunction ", "\n/*", "\nvar ", "\nwindow.")]; b = min(e for e in ends if e > 0) + 1
    s = s[:a] + new.strip("\n") + "\n" + s[b:]

# ---------- the asset manifest, at build time ----------
mods = ["m/builder.json", "m/reviewer.json", "m/triage.json", "m/leader.json", "m/mechanic.json", "m/sentinel.json", "m/workbench.json", "m/v6/crew_room.json", "m/v6/crew_room_ext.json"]
for t in ("planner_hq", "sentinel_watch", "mechanic_shop"):
    mods += ["m/host/%s.json" % t, "m/host/%s_ext.json" % t]
files = []
for m in mods:
    if not os.path.exists(m): continue
    files.append([m, os.path.getsize(m)])
    j = json.load(open(m)); g = j.get("gltf", j); base = os.path.dirname(m)
    for im in g.get("images", []):
        u = im.get("uri")
        if u and not u.startswith("data:"):
            p = os.path.normpath(os.path.join(base, u))
            if os.path.exists(p) and [p, os.path.getsize(p)] not in files: files.append([p, os.path.getsize(p)])
ver = hashlib.sha1(json.dumps(files).encode()).hexdigest()[:10]
total = sum(f[1] for f in files)
print("assets", len(files), "files", total, "bytes", ver)

# ---------- css and html ----------
s = s.replace('</style>', '''#wload{position:fixed;inset:0;z-index:60;background:radial-gradient(ellipse at 50% 40%,#0b1522,#03060c 70%);display:grid;place-items:center;transition:opacity .35s}
#wload.off{opacity:0;pointer-events:none}
#wload .box{width:min(420px,86vw);display:flex;flex-direction:column;gap:10px}
#wload h1{margin:0;font:700 15px var(--display);letter-spacing:.3em;text-transform:uppercase;color:var(--acc)}
#wload .bar{height:8px;border-radius:3px;background:#050b13;box-shadow:inset 0 0 0 1px #1c2b3f;overflow:hidden}
#wload .bar i{display:block;height:100%;width:0;background:linear-gradient(90deg,var(--acc),#a9e9ff);box-shadow:0 0 10px var(--acc);transition:width .12s}
#wload .ln{display:flex;justify-content:space-between;font:500 11px var(--mono);color:var(--muted)}
#wload .ln b{color:var(--soft);font-weight:500}
#wfade{position:fixed;inset:0;z-index:3;background:#03060c;opacity:0;pointer-events:none;display:grid;place-items:center}
#wfade span{font:700 12px var(--display);letter-spacing:.24em;text-transform:uppercase;color:var(--acc);opacity:.85}
#portrait::after{display:none}
.pframe{z-index:2;isolation:isolate}
#portrait{background:#0a1220 center/cover no-repeat}
#info .pframe .live,.pframe .live{display:none!important}
#pcall{position:absolute;inset:0;z-index:2;pointer-events:none;font:600 8.5px var(--mono);color:#e9f2ff}
#pcall .pl{position:absolute;left:6px;top:5px;display:flex;gap:4px;align-items:center;letter-spacing:.12em;font:700 8px var(--display);color:#fff;text-shadow:0 1px 2px #000}
#pcall .pl i{width:6px;height:6px;border-radius:50%;background:#ff4a3d;box-shadow:0 0 6px #ff4a3d;animation:pulse 1.4s infinite}
#pcall .pl b{font:600 8.5px var(--mono);letter-spacing:0;color:#dfe9f5}
#pcall .sig{position:absolute;right:6px;top:6px;display:flex;gap:1.5px;align-items:flex-end;height:9px}
#pcall .sig i{width:2.5px;background:rgba(255,255,255,.25);border-radius:1px}
#pcall .sig i.on{background:#e9f2ff}
#pcall .sig i:nth-child(1){height:3px}#pcall .sig i:nth-child(2){height:5px}#pcall .sig i:nth-child(3){height:7px}#pcall .sig i:nth-child(4){height:9px}
#pcall .pst{position:absolute;right:5px;bottom:5px;padding:1px 5px;border-radius:7px;background:rgba(3,6,12,.6);font:700 7.5px var(--display);letter-spacing:.1em;text-transform:uppercase}
#pcall .pnm{position:absolute;left:5px;bottom:5px;max-width:calc(100% - 56px);padding:2px 6px;border-radius:4px;background:rgba(3,6,12,.62);backdrop-filter:blur(2px);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#pcall .pnm small{color:#9fb4cc;font-weight:500}
#pcall .plost{position:absolute;inset:0;display:none;place-items:center;font:700 10px var(--display);letter-spacing:.2em;color:#ff8a7a;text-shadow:0 0 8px rgba(255,70,60,.6)}
#pcall .pzz{position:absolute;inset:0;display:none;place-items:center;font:600 10px var(--mono);letter-spacing:.3em;color:#cfe0ff;opacity:.8}
#pcall.lost .plost,#pcall.zz .pzz{display:grid}
#pcv.zz{filter:brightness(.5) saturate(.6)}#pcv.lost{filter:grayscale(1) brightness(.55) contrast(.9)}
</style>''', 1)
R('<div class="steps" id="steps">', '''<div id="wload"><div class="box"><h1>Fleet World</h1><div class="bar"><i id="wlbar"></i></div><div class="ln"><span id="wlwhat">Loading…</span><b id="wlbytes"></b></div></div></div>
<div id="wfade"><span id="wfadet"></span></div>
<div class="steps" id="steps">''')

# ---------- 2. the loader: installed first, before any fetch ----------
R('<script>\n(function(){', '<script>\n(function(){\n' + r'''/* ---- assets: one fetch per file, kept in memory, cached for the next visit ---- */
var ASSET={ver:"''' + ver + r'''",files:''' + json.dumps(files) + r''',total:''' + str(total) + r''',got:0,hits:0,mem:{},done:false,t0:performance.now(),what:""};
var FETCH0=window.fetch.bind(window);
function assetUrl(u){try{return new URL(u,location.href).href;}catch(e){return String(u);}}
function assetGet(f){var u=assetUrl(f[0]);if(ASSET.mem[u])return ASSET.mem[u];
  ASSET.mem[u]=(async function(){var r=null,cache=null,hit=false;
    try{if(window.caches&&ASSET.cache!==false){cache=await (ASSET.cp||(ASSET.cp=caches.open("fleetworld-"+ASSET.ver).catch(function(){return null;})));}}catch(e){cache=null;}
    try{if(cache){r=await cache.match(u);if(r)hit=true;}}catch(e){r=null;}
    if(!r){r=await FETCH0(u);if(cache&&r.ok){try{await cache.put(u,r.clone());}catch(e){}}}
    if(hit)ASSET.hits++;ASSET.what=f[0].split("/").pop()+(hit?" · from cache":"");
    var n=0,parts=[];if(r.body&&r.body.getReader){var rd=r.body.getReader();for(;;){var c=await rd.read();if(c.done)break;parts.push(c.value);n+=c.value.length;ASSET.got+=c.value.length;}}
    else{var b=new Uint8Array(await r.arrayBuffer());parts.push(b);n=b.length;ASSET.got+=n;}
    var out=new Uint8Array(n),o=0;parts.forEach(function(p){out.set(p,o);o+=p.length;});return {buf:out.buffer,type:r.headers.get("content-type")||""};})();
  return ASSET.mem[u];}
window.fetch=function(input,init){var u=assetUrl(typeof input==="string"?input:input&&input.url);if(ASSET.mem[u])return ASSET.mem[u].then(function(a){return new Response(a.buf.slice(0),{status:200,headers:{"content-type":a.type}});});return FETCH0(input,init);};
/* old caches go */
try{if(window.caches)caches.keys().then(function(ks){ks.forEach(function(k){if(k.indexOf("fleetworld-")===0&&k!=="fleetworld-"+ASSET.ver)caches.delete(k);});}).catch(function(){});}catch(e){}
ASSET.all=Promise.all(ASSET.files.map(function(f){return assetGet(f).catch(function(e){console.warn("asset",f[0],e);});})).then(function(){ASSET.done=true;ASSET.ms=Math.round(performance.now()-ASSET.t0);});
''')
R('function glbFromJson(url){return fetch(url)', 'var GLBP=0;\nfunction glbFromJson(url){GLBP++;var pr=glbFromJson0(url);pr.then(function(){GLBP--;},function(){GLBP--;});return pr;}\nfunction glbFromJson0(url){return fetch(url)')

# ---------- 1. the locked view ----------
R('BLDS.forEach(function(B){if(!B.placed)return;var tg=B===OPENB&&!B.cons&&!B.demo?1:0;', 'BLDS.forEach(function(B){if(!B.placed)return;var tg=B===OPENB&&B===LOCK.B&&LOCK.ph!==1&&!B.cons&&!B.demo?1:0;')
R('var cb=WB.on?[-TER,TER,-TER,TER]:worldBox();CAM.target.x=Math.max(cb[0]-10,Math.min(cb[1]+10,CAM.target.x));CAM.target.z=Math.max(cb[2]-10,Math.min(cb[3]+14,CAM.target.z));',
  'var cb=LOCK.B?bBox(LOCK.B):WB.on?[-TER,TER,-TER,TER]:worldBox(),cm=LOCK.B?2:10;CAM.target.x=Math.max(cb[0]-cm,Math.min(cb[1]+cm,CAM.target.x));CAM.target.z=Math.max(cb[2]-cm,Math.min(cb[3]+cm+4,CAM.target.z));')
R('var WB0=worldBox();CAM.dist=Math.max(9,Math.min(Math.max(120,1.45*fitDist(WB0[1]-WB0[0],WB0[3]-WB0[2])),',
  'var WB0=LOCK.B?bBox(LOCK.B):worldBox();CAM.dist=Math.max(9,Math.min(LOCK.B?Math.max(30,1.3*fitDist(WB0[1]-WB0[0],WB0[3]-WB0[2])):Math.max(120,1.45*fitDist(WB0[1]-WB0[0],WB0[3]-WB0[2])),')
R('  if(!p){if(!e.shiftKey)select("none");return;}', '  if(!p){if(!e.shiftKey&&!LOCK.B)select("none");return;}')
R('if(got.length)select("droids",got,e.shiftKey);else if(!e.shiftKey)select("none");return;}', 'if(got.length)select("droids",got,e.shiftKey);else if(!e.shiftKey&&!LOCK.B)select("none");return;}')
R('BLDS.forEach(function(B){var show=B.placed&&B.k<.55&&!PLACE;', 'BLDS.forEach(function(B){var show=B.placed&&B.k<.55&&!PLACE&&!LOCK.B;')
R('function homeView(now){tipOff();', 'function homeView(now){tipOff();if(LOCK.B)LOCK.home=true;')
R('  bldTick(dt);hoverTick(dt);consTick(dt);', '  lockTick(dt);bldTick(dt);hoverTick(dt);consTick(dt);')

# ---------- 3. the video-call portrait ----------
R('var PR=new THREE.WebGLRenderer({canvas:PCV,antialias:true});', 'var PR=new THREE.WebGLRenderer({canvas:PCV,antialias:true,alpha:true});')
R('PR.outputEncoding=THREE.sRGBEncoding;PR.setClearColor(0x05090f,1);', 'PR.outputEncoding=THREE.sRGBEncoding;PR.setClearColor(0x000000,0);')
R('pView(d,tmp,dt);\n    PR.render(scene,portraitCam);', 'if(pView(d,tmp,dt)!==false)PR.render(scene,portraitCam);')
R("return {root:b.root,keep:k===\"sentinel\"?.9:.6,", "return {root:b.root,ck:k,keep:k===\"sentinel\"?.9:.6,")
RF("pclTag", "function pclTag(){}")
RF("pView", r'''
function pView(d,t,dt){var root=d.root,ck=d.ck||null,u=ck?CHC[ck].o():d.u,st=u.state,role=ck?(ck==="lead"?"planner":ck):u.role,col=ck?CHC[ck].col:(d.Z?hex(d.Z.color):"#5fd6ff");
  var fresh=pSubject(root,col);var P=root.userData.pc||(root.userData.pc={ph:(root.id*1.618)%6.28,t0:performance.now()});if(fresh)P.t0=performance.now();
  root.getWorldDirection(PD);var ux=PD.x,uz=PD.z,n=Math.hypot(ux,uz)||1;ux/=n;uz/=n;
  /* the face: per-role framing, head and shoulders at eye level */
  var f=PFR[role]||PFR.reviewer;
  /* a humanoid is framed on its Head bone, sized by its hips-to-head length; the spider and the sentinel use their own framing */
  if(P.hd===undefined){P.hd=null;P.hp=null;if(role!=="builder"&&role!=="sentinel")root.traverse(function(o){if(!o.isBone)return;var nm=o.name.replace(/^mixamorig:?/i,"");if(!P.hd&&/^head$/i.test(nm))P.hd=o;if(!P.hp&&/^hips$/i.test(nm))P.hp=o;});}
  var hu=0;if(P.hd){P.hd.getWorldPosition(PL);if(P.hp){P.hp.getWorldPosition(PC);hu=Math.max(.25,PL.distanceTo(PC));}else hu=.5;f={ly:0,fw:0,d:2.1*hu,cy:.12*hu,fov:28};PL.y+=.14*hu;}
  else if(ck){var b=CHC[ck].b();chairTop(b,PL);PL.y+=f.ly;}else{if(!P.h){var bx=new THREE.Box3().setFromObject(root);P.h=Math.max(.6,bx.max.y-bx.min.y);}PL.set(t.x,t.y+P.h*f.ly,t.z);}
  PL.x+=ux*f.fw;PL.z+=uz*f.fw;
  var still=st==="silent",slow=st==="asleep",tt=performance.now()/1000,am=still?0:slow?.4:1,sp=slow?.45:1;
  PC.set(PL.x+ux*f.d,PL.y+f.cy,PL.z+uz*f.d);PC.x+=Math.sin(tt*1.1*sp+P.ph)*.018*am*(-uz);PC.z+=Math.sin(tt*1.1*sp+P.ph)*.018*am*ux;PC.y+=Math.sin(tt*.83*sp+P.ph*1.7)*.012*am;
  if(portraitCam.near!==.05||portraitCam.fov!==f.fov){portraitCam.near=.05;portraitCam.fov=f.fov;portraitCam.updateProjectionMatrix();}
  portraitCam.position.copy(PC);portraitCam.lookAt(PL);pLights(PC,PL,col);
  pOverlay(ck?CHC[ck].name+(CHC[ck].tag?" · "+CHC[ck].tag:""):u.box,ck?"host "+role:role,st,col,P.t0,fresh);
  if(still&&!fresh&&P.frozen)return false;P.frozen=still;return true;}
''')
R('/* ---------------- the world: buildings placed on the terrain ---------------- */', r'''/* ---------------- stage 24 ---------------- */
/* the locked building view */
var LOCK={B:null,ph:0,t:0,to:null,save:null,home:false,tt:0};
function lockApply(B){var prev=LOCK.B;if(!prev&&B&&LOCK.last)LOCK.save={t:LOCK.last.t.clone(),d:LOCK.last.d};LOCK.B=B;
  BLDS.forEach(function(X){X.root.visible=!B||X===B;});if(DECO.lamps){DECO.lamps.visible=DECO.heads.visible=!B;}DECO.roads.forEach(function(m){m.visible=!B;});
  if(B){var sp=Math.max(B.span,30);scene.fog.near=sp*1.7;scene.fog.far=sp*3.4;var d=bDims(B);frameBox(d[0],d[1],d[2],d[3]);CAM.target.copy(CAM.goal);CAM.goal=null;}
  else{scene.fog.near=240;scene.fog.far=560;if(LOCK.home){homeView(true);}else if(LOCK.save){CAM.target.copy(LOCK.save.t);CAM.dist=LOCK.save.d;CAM.goal=null;}LOCK.save=null;}
  LOCK.home=false;tipOff();if(prev)prev.k=0,prev.ka=-1;}
function lockTick(dt){if(!LOCK.B&&LOCK.ph===0&&!OPENB){if(!LOCK.last)LOCK.last={t:new THREE.Vector3(),d:0};LOCK.last.t.copy(CAM.goal||CAM.target);LOCK.last.d=CAM.dist;}var want=OPENB&&OPENB.placed&&!OPENB.cons&&!OPENB.demo&&!PLACE?OPENB:null,fd=$("wfade");
  if(LOCK.ph===0&&want!==LOCK.B){LOCK.ph=1;LOCK.t=0;LOCK.to=want;$("wfadet").textContent=want?"Opening "+(want.Z?want.Z.id:want.name)+"…":"";}
  var op=0;if(LOCK.ph===1){LOCK.t+=dt;op=Math.min(1,LOCK.t/.2);if(LOCK.t>=.2){lockApply(LOCK.to);LOCK.ph=2;LOCK.t=0;op=1;}}
  else if(LOCK.ph===2){LOCK.t+=Math.min(dt,.05);op=1-Math.min(1,LOCK.t/.3);if(LOCK.t>=.3)LOCK.ph=0;}
  if(fd&&fd._o!==op){fd._o=op;fd.style.opacity=op;}
  /* a tooltip left on screen keeps its text fresh */
  LOCK.tt+=dt;if(LOCK.tt>.5){LOCK.tt=0;if(PTR.on&&$("btip").style.display!=="none"&&!drag&&!PLACE)canvas.dispatchEvent(new PointerEvent("pointermove",{clientX:PTR.x,clientY:PTR.y}));}}
/* the startup loader: bytes, then the GPU warm-up, then the start screen or the restored world */
function loaderTick(){var el=$("wload");if(!el||el.classList.contains("off"))return;var f=Math.min(1,ASSET.got/ASSET.total);
  $("wlbar").style.width=Math.round((ASSET.done?.92:.9*f)*100)+"%";$("wlbytes").textContent=(ASSET.got/1048576).toFixed(1)+" / "+(ASSET.total/1048576).toFixed(1)+" MB"+(ASSET.hits?" · "+ASSET.hits+" from cache":"");
  $("wlwhat").textContent=ASSET.done?(GLBP?"Preparing models…":"Warming up the GPU…"):"Loading "+(ASSET.what||"…");
  if(ASSET.done&&!GLBP&&!LDR.warm){LDR.warm=true;setTimeout(function(){try{bPrecompile();}catch(e){console.warn(e);}$("wlbar").style.width="100%";LDR.ms=Math.round(performance.now()-ASSET.t0);window.__LOADT={ms:LDR.ms,fetch:ASSET.ms,bytes:ASSET.got,hits:ASSET.hits,files:ASSET.files.length};
    setTimeout(function(){el.classList.add("off");snapWarm();},120);},60);}}
/* the member-card thumbnails are rendered once each, spread over idle time after the loader */
function snapWarm(){if(!ROLEM)return;var q=[];["builder","reviewer","triage"].forEach(function(r){["idle","working","asleep","silent","held"].forEach(function(st){q.push([r,st]);});});
  (function nx(){var j=q.shift();if(!j)return;try{snap(j[0],j[1]);}catch(e){}(window.requestIdleCallback||setTimeout)(nx,{timeout:300});})();}
var LDR={warm:false};
/* the video call */
var PFR={builder:{ly:.62,fw:.3,d:2.5,cy:.55,fov:30},reviewer:{ly:.84,fw:0,d:1.55,cy:.06,fov:28},triage:{ly:.84,fw:0,d:1.55,cy:.06,fov:28},
  planner:{ly:-.32,fw:.05,d:1.6,cy:.04,fov:28},mechanic:{ly:-.38,fw:.05,d:1.8,cy:.05,fov:28},sentinel:{ly:-.1,fw:0,d:2.6,cy:.25,fov:30}};
var PSUB=null,PLK=null,PLF,PLR,PLA,PBG={};
function pSubject(root,col){if(PSUB===root)return false;if(PSUB)PSUB.traverse(function(o){o.layers.disable(1);});PSUB=root;
  root.traverse(function(o){var m=o.material&&[].concat(o.material)[0];if(o.isSprite||(m&&(m.blending===THREE.AdditiveBlending||(m.isMeshBasicMaterial&&m.transparent)))||o.userData.glow)return;o.layers.enable(1);});
  portraitCam.layers.set(1);var pe=$("portrait");if(pe)pe.style.backgroundImage="url("+pBackdrop(col)+")";return true;}
function pLights(C,L,col){if(!PLK){PLK=new THREE.DirectionalLight(0xfff4e6,2.4);PLF=new THREE.DirectionalLight(0xa9c8ff,.9);PLR=new THREE.DirectionalLight(0xffffff,1.6);PLA=new THREE.HemisphereLight(0xdfe9ff,0x1a1f28,.75);
    [PLK,PLF,PLR,PLA].forEach(function(l){l.layers.set(1);scene.add(l);if(l.target)scene.add(l.target);});}
  var rx=C.z-L.z,rz=L.x-C.x,n=Math.hypot(rx,rz)||1;rx/=n;rz/=n;
  PLK.position.set(C.x+rx*1.6,C.y+1.6,C.z+rz*1.6);PLK.target.position.copy(L);PLF.position.set(C.x-rx*1.8,C.y+.3,C.z-rz*1.8);PLF.target.position.copy(L);
  PLR.position.set(L.x-(C.x-L.x)*1.2,L.y+1.4,L.z-(C.z-L.z)*1.2);PLR.target.position.copy(L);if(PLR._c!==col){PLR._c=col;PLR.color.set(col).lerp(new THREE.Color(0xffffff),.35);}}
/* a soft, defocused backdrop in the droid's colour: generated once per colour */
function pBackdrop(col){if(PBG[col])return PBG[col];var c=document.createElement("canvas");c.width=80;c.height=100;var g=c.getContext("2d"),k=new THREE.Color(col),hx=function(a){return "rgba("+Math.round(k.r*255)+","+Math.round(k.g*255)+","+Math.round(k.b*255)+","+a+")";};
  g.fillStyle="#0a111c";g.fillRect(0,0,80,100);var r=g.createRadialGradient(40,35,5,40,45,75);r.addColorStop(0,hx(.42));r.addColorStop(.55,hx(.12));r.addColorStop(1,"rgba(6,10,18,0)");g.fillStyle=r;g.fillRect(0,0,80,100);
  /* bokeh: soft discs drawn as radial gradients (no canvas filter: that is very slow in software GL) */
  var rnd=bldRand(bldSeed(String(col)));for(var i=0;i<9;i++){var x=rnd()*80,y=rnd()*60,rr=3+rnd()*7,a=i%3?.1+rnd()*.12:.06+rnd()*.08,q=g.createRadialGradient(x,y,0,x,y,rr);
    q.addColorStop(0,i%3?hx(a):"rgba(255,236,200,"+a+")");q.addColorStop(.6,i%3?hx(a*.8):"rgba(255,236,200,"+a*.8+")");q.addColorStop(1,"rgba(0,0,0,0)");g.fillStyle=q;g.fillRect(x-rr,y-rr,rr*2,rr*2);}
  var lg=g.createLinearGradient(0,60,0,100);lg.addColorStop(0,"rgba(4,7,12,0)");lg.addColorStop(1,"rgba(4,7,12,.55)");g.fillStyle=lg;g.fillRect(0,60,80,40);
  PBG[col]=c.toDataURL("image/png");return PBG[col];}
var PSIG={working:4,idle:4,held:3,asleep:2,silent:0};
function pOverlay(name,role,st,col,t0,fresh){var pe=$("portrait");if(!pe)return;var o=pe.querySelector("#pcall");
  if(!o){o=document.createElement("div");o.id="pcall";o.innerHTML='<span class="pl"><i></i>LIVE <b></b></span><span class="sig"><i></i><i></i><i></i><i></i></span><span class="pzz">asleep</span><span class="plost">SIGNAL LOST</span><span class="pnm"></span><span class="pst"></span>';pe.appendChild(o);o._k="";if(PSUB)pe.style.backgroundImage="url("+pBackdrop(col)+")";}
  var sec=Math.floor((performance.now()-t0)/1000),tm=("0"+Math.floor(sec/60)).slice(-2)+":"+("0"+sec%60).slice(-2),k=name+role+st+col;
  var tb=o.querySelector(".pl b");if(tb.textContent!==tm)tb.textContent=tm;
  if(o._k!==k){o._k=k;o.querySelector(".pnm").innerHTML=esc(name)+' <small>· '+esc(role)+'</small>';var ps=o.querySelector(".pst");ps.textContent=SWORD[st]||st;ps.style.color=SC[st]||"#e9f2ff";
    var sg=PSIG[st]!=null?PSIG[st]:3;o.querySelectorAll(".sig i").forEach(function(b,i){b.classList.toggle("on",i<sg);});o.classList.toggle("lost",st==="silent");o.classList.toggle("zz",st==="asleep");
    PCV.classList.toggle("lost",st==="silent");PCV.classList.toggle("zz",st==="asleep");}}
/* ---------------- the world: buildings placed on the terrain ---------------- */''')
R('  lockTick(dt);bldTick(dt);', '  loaderTick();lockTick(dt);bldTick(dt);')
open("index.html", "w").write(s)
print("stage24 ok")
s = open("index.html").read()
R('  else if(sv&&!wCheck(sv))wLoad(sv,true);', '  else if(sv&&!wCheck(sv)&&sv.buildings.length)wLoad(sv,true);')
open("index.html", "w").write(s)
s = open("index.html").read()
R('pre:function(){', 'rt:function(){var g=R.getContext(),t=performance.now();R.render(scene,cam);g.finish();var a=performance.now()-t;R.shadowMap.autoUpdate=false;t=performance.now();R.render(scene,cam);g.finish();var b=performance.now()-t;R.shadowMap.autoUpdate=true;return [Math.round(a),Math.round(b),R.info.render.calls,R.info.render.triangles,R.info.programs.length,R.getPixelRatio(),R.shadowMap.type].join();},pre:function(){')
open("index.html", "w").write(s)
s = open("index.html").read()
RF("bPrecompile", r'''
function bPrecompile(){if(typeof R==="undefined"||!R.compile)return;var hid=[],fc=[],t0=performance.now(),p0=R.info.programs.length;
  /* every interior shown and nothing culled: compile for the screen (sRGB output), render one frame into an sRGB target
     (shadow programs, textures, bone data), then the fade variants; the portrait renderer compiles its own set */
  BLDS.forEach(function(B){if(B.placed&&!B.inner.visible){B.inner.visible=true;hid.push(B);}if(B.placed)B.inner.traverse(function(o){if(o.isMesh&&o.frustumCulled){o.frustumCulled=false;fc.push(o);}});});
  PRE.rt=PRE.rt||new THREE.WebGLRenderTarget(64,64,{encoding:THREE.sRGBEncoding});var ms=[];
  try{R.compile(scene,cam);R.setRenderTarget(PRE.rt);R.render(scene,cam);R.setRenderTarget(null);
    BLDS.forEach(function(B){B.parts.forEach(function(p){if(p.n==="Base"||p.n==="FacadeLower")return;p.mats.forEach(function(m){if(!m.transparent){m.transparent=true;m.depthWrite=false;ms.push(m);}});});});
    if(ms.length)R.compile(scene,cam);}catch(e){console.warn(e);}
  R.setRenderTarget(null);ms.forEach(function(m){m.transparent=false;m.depthWrite=true;});
  try{if(typeof PR!=="undefined"){pLights(new THREE.Vector3(0,1,3),new THREE.Vector3(),"#ffffff");PR.compile(scene,portraitCam);}}catch(e){console.warn(e);}
  fc.forEach(function(o){o.frustumCulled=true;});hid.forEach(function(B){B.inner.visible=false;});PRE.n++;PRE.ms=Math.round(performance.now()-t0);PRE.progs=R.info.programs.length-p0;}
''')
open("index.html", "w").write(s)
s = open("index.html").read()
R('pre:function(){', 'lights:function(){var o={};scene.traverse(function(q){if(q.isLight){var B=bOfObj(q);var k=(B?B.name:"scene")+":"+q.type+(q.castShadow?"*":"");o[k]=(o[k]||0)+1;}});return JSON.stringify(o);},pre:function(){')
open("index.html", "w").write(s)
s = open("index.html").read()
# interior point lights: a fixed pool that moves to the open building, so the light count (and every program) never changes
R('function lockTick(dt){', r'''var LPOOL=[];
function lightHarvest(){BLDS.forEach(function(B){var ls=[];B.inner.traverse(function(o){if(o.isLight&&!o.userData.pooled)ls.push(o);});
  ls.forEach(function(l){l.updateMatrixWorld(true);var p=new THREE.Vector3();l.getWorldPosition(p);B.root.updateMatrixWorld(true);B.root.worldToLocal(p);
    (B.lights||(B.lights=[])).push({p:p,c:l.color.clone(),i:l.intensity,d:l.distance,dc:l.decay});l.userData.pooled=true;l.parent.remove(l);});
  var n=B.lights?B.lights.length:0;while(LPOOL.length<n){var pl=new THREE.PointLight(0xffffff,0,10,2);pl.userData.pooled=true;scene.add(pl);LPOOL.push(pl);}});}
function lightTick(){var B=LOCK.B&&LOCK.B.k>0?LOCK.B:null,V=new THREE.Vector3();
  LPOOL.forEach(function(pl,i){var r=B&&B.lights&&B.lights[i];if(r){V.copy(r.p);B.root.localToWorld(V);pl.position.copy(V);pl.color.copy(r.c);pl.distance=r.d;pl.decay=r.dc;pl.intensity=r.i*Math.min(1,B.k*1.5);}else pl.intensity=0;});}
function lockTick(dt){LOCK.lh=(LOCK.lh||0)+dt;if(LOCK.lh>1){LOCK.lh=0;lightHarvest();}lightTick();''')
R('function bPrecompile(){if(typeof R==="undefined"||!R.compile)return;var hid=[]', 'function bPrecompile(){if(typeof R==="undefined"||!R.compile)return;lightHarvest();var hid=[]')
open("index.html", "w").write(s)
s = open("index.html").read()
R('setTimeout(function(){try{bPrecompile();}catch(e){console.warn(e);}', 'setTimeout(function(){try{bPrecompile();}catch(e){console.warn(e);}try{ZONES.forEach(function(Z){pBackdrop(hex(Z.color));});Object.keys(CHC).forEach(function(k){pBackdrop(CHC[k].col);});}catch(e){console.warn(e);}')
open("index.html", "w").write(s)
s = open("index.html").read()
R('pre:function(){', 'pdbg:function(){var r=PSUB;if(!r)return "none";var b=new THREE.Box3().setFromObject(r),lay=0,tot=0;r.traverse(function(o){if(o.isMesh||o.isSkinnedMesh){tot++;if(o.layers.test(portraitCam.layers))lay++;}});return JSON.stringify({min:b.min.toArray().map(function(x){return +x.toFixed(2);}),max:b.max.toArray().map(function(x){return +x.toFixed(2);}),h:r.userData.pc&&r.userData.pc.h,cam:portraitCam.position.toArray().map(function(x){return +x.toFixed(2);}),lay:lay,tot:tot,vis:r.visible,pvis:r.parent&&r.parent.visible,near:portraitCam.near,fov:portraitCam.fov});},pre:function(){')
open("index.html", "w").write(s)
