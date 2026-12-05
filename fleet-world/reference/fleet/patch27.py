# stage 27: a building shows its status from the outside: closed, open, operating.
#   closed: not staffed enough (a host without its droid, a crew without a triage, a builder and a reviewer; a silent droid
#           or one still training does not count). Windows dark, sign and bands a dim grey, shutters down over the doors
#           with a CLOSED plate; the label, the tooltip and the map say what it needs.
#   open: staffed, nobody working. Windows lit warm and steady, the sign lit in its colour, doors open.
#   operating: staffed and someone working. The sign and bands pulse gently, windows flicker one by one, beacons blink,
#           steam rises from the roof; the mechanic shop throws sparks at its bay door, the sentinel watch turns its dish.
#   Transitions ease over 0.6 s. Only emissive intensities and colours, uniforms, transforms and visibility change:
#   no material swap, no recompile (the window flicker is compiled in once, when the exterior is attached).
# The status visuals are pure functions in the BUILDING ANIMATIONS block, so bldanim.js carries them (BldAnim.status).
import json, re
s = open("index.html").read()
def R(a, b, n=1):
    global s
    c = s.count(a)
    assert c == n, (c, a[:90])
    s = s.replace(a, b)

# ---------- pure status visuals, inside the animation block ----------
R('BLD_DUSTT=new THREE.CanvasTexture(c);BLD_DUSTT.encoding=THREE.sRGBEncoding;', 'BLD_DUSTT=bldSRGB(new THREE.CanvasTexture(c));')
R('/* ================= end of the building animations ================= */', r'''/* texture colour space: colorSpace on r152+, encoding before (no deprecation warning either way) */
function bldSRGB(t){if("colorSpace" in t)t.colorSpace="srgb";else t.encoding=THREE.sRGBEncoding;return t;}
/* ---- status from the outside: closed / open / operating ----
   s: "closed" | "open" | "operating", or a blend {lit:0..1, act:0..1, shut:0..1, spin:radians, hi:emphasis}; t: seconds.
   lit: windows, sign and bands lit (0 = dark windows, grey sign); act: activity (pulse, flicker, beacons, steam, sparks, dish);
   shut: shutters down. Writes emissive intensity/colour, two uniforms, transforms and visibility only. */
var BLD_ST={closed:{lit:0,act:0,shut:1},open:{lit:1,act:0,shut:0},operating:{lit:1,act:1,shut:0}},BLD_GREY=new THREE.Color(0x7d848e),BLD_WARM=new THREE.Color(1,.84,.6),BLD_GREYK=new THREE.Color(0x4a4f57);
/* per-window flicker, compiled into the window material once: world-space cells, each with its own rhythm */
function bldWinPatch(m,u){m.onBeforeCompile=function(sh){sh.uniforms.uBT=u.uBT;sh.uniforms.uBF=u.uBF;
    sh.vertexShader=sh.vertexShader.replace("#include <common>","#include <common>\nvarying vec3 vBW;varying float vBV;").replace("#include <project_vertex>","#include <project_vertex>\nvBW=(modelMatrix*vec4(transformed,1.0)).xyz;vBV=abs(normalize(mat3(modelMatrix)*objectNormal).y);");
    sh.fragmentShader=sh.fragmentShader.replace("#include <common>","#include <common>\nvarying vec3 vBW;varying float vBV;uniform float uBT;uniform float uBF;").replace("#include <emissivemap_fragment>",
      "#include <emissivemap_fragment>\nif(uBF>0.001&&vBV<.5){vec3 bc=floor(vBW*vec3(.55,.42,.55));float bh=fract(sin(dot(bc,vec3(12.9898,78.233,37.719)))*43758.5453);"+
      "float bf=fract(sin(dot(bc+floor(uBT*(.6+bh*1.4)),vec3(12.9898,78.233,37.719)))*43758.5453);totalEmissiveRadiance*=mix(1.,.35+.9*bf+.1*sin(uBT*(4.+bh*6.)),uBF);}");};
  m.customProgramCacheKey=function(){return "bldwin";};m.needsUpdate=true;}
/* the materials a status drives, found once by name and remembered with their rest values (call before the first render) */
function bldStatusMats(ext){var S=ext.userData.bst;if(S)return S;S=ext.userData.bst={win:[],tint:[],lamp:[],u:{uBT:{value:0},uBF:{value:0}}};
  ext.traverse(function(o){if(!o.isMesh)return;[].concat(o.material).forEach(function(m){var n=m.name||"",L=null;
    if(/^(ExtWin|Window)$/.test(n))L=S.win;else if(/Tint$|^TrimLine$|^ExtTrim$/.test(n))L=S.tint;else if(/^(Lamp|LampA|LampR|WarnLamp)$/.test(n))L=S.lamp;
    if(!L||L.indexOf(m)>=0||!m.emissive)return;if(L===S.win&&n==="ExtWin")m.emissive.multiply(BLD_WARM);
    m.userData.bs={e:m.emissiveIntensity,c:m.emissive.clone(),k:m.color.clone()};if(L===S.win)bldWinPatch(m,S.u);L.push(m);});});return S;}
/* where a door meets the footprint: the nearest edge, its direction and the outward normal */
function bldDoorAt(fp,x,z){var b=null;for(var i=0;i<fp.length;i++){var a=fp[i],q=fp[(i+1)%fp.length],dx=q[0]-a[0],dz=q[1]-a[1],l=Math.hypot(dx,dz),u=Math.max(0,Math.min(1,((x-a[0])*dx+(z-a[1])*dz)/(l*l))),px=a[0]+dx*u,pz=a[1]+dz*u,d=Math.hypot(x-px,z-pz);
    if(!b||d<b.d)b={d:d,x:px,z:pz,ex:dx/l,ez:dz/l};}
  b.nx=-b.ez;b.nz=b.ex;if(pinPoly(b.x+b.nx*.5,b.z+b.nz*.5,fp)){b.nx=-b.nx;b.nz=-b.nz;}return b;}
/* the roof height at (x,z) in the exterior's parent frame (a ray down onto the model), or null */
var BLD_RC=null;
function bldRoofY(ext,x,z){var p=ext.parent;if(!BLD_RC)BLD_RC=new THREE.Raycaster();(p||ext).updateMatrixWorld(true);var o=new THREE.Vector3(x,400,z),d=new THREE.Vector3(0,-1,0);
  if(p){p.localToWorld(o);d.transformDirection(p.matrixWorld);}BLD_RC.set(o,d);var h=BLD_RC.intersectObject(ext,true);if(!h.length)return null;var q=h[0].point.clone();if(p)p.worldToLocal(q);return q.y;}
var BLD_SHUTM=null,BLD_PLATEM=null,BLD_METM=null,BLD_TIPM=null,BLD_SPARKM=null;
function bldShutMat(){if(BLD_SHUTM)return BLD_SHUTM;var c=document.createElement("canvas");c.width=8;c.height=64;var g=c.getContext("2d");g.fillStyle="#b4bcc6";g.fillRect(0,0,8,64);
  for(var y=0;y<64;y+=8){g.fillStyle="#646c76";g.fillRect(0,y+6,8,2);g.fillStyle="#dbe2e9";g.fillRect(0,y,8,1);}
  var t=bldSRGB(new THREE.CanvasTexture(c));t.wrapS=t.wrapT=THREE.RepeatWrapping;t.repeat.set(1,5);BLD_SHUTM=new THREE.MeshStandardMaterial({map:t,color:0xa9b1bb,metalness:.45,roughness:.5});return BLD_SHUTM;}
function bldPlateMat(){if(BLD_PLATEM)return BLD_PLATEM;var c=document.createElement("canvas");c.width=128;c.height=44;var g=c.getContext("2d");g.fillStyle="#b3261e";g.fillRect(0,0,128,44);g.strokeStyle="#ffffff";g.lineWidth=3;g.strokeRect(4,4,120,36);
  g.fillStyle="#ffffff";g.font="bold 24px sans-serif";g.textAlign="center";g.textBaseline="middle";g.fillText("CLOSED",64,23);BLD_PLATEM=new THREE.MeshBasicMaterial({map:bldSRGB(new THREE.CanvasTexture(c)),toneMapped:false});return BLD_PLATEM;}
function bldHash(n){var x=Math.sin(n*127.1+311.7)*43758.5453;return x-Math.floor(x);}
/* the options for a building kind, from its layout (doors, vents, sparks, dish) */
function bldStatusOpts(kind,L,seed){var d=[];if(kind==="crew")d.push([L.doorX,L.doorZ,L.doorW+.4,3.0]);
  else{d.push([L.door[0],L.door[1],2.4,2.7]);if(L.bayDoor)d.push([(L.bayDoor.x0+L.bayDoor.x1)/2,L.bayDoor.z,L.bayDoor.x1-L.bayDoor.x0+.3,3.2]);}
  return {doors:d,vents:kind==="sentinel"?0:2,sparks:kind==="mechanic"&&L.bayDoor?[(L.bayDoor.x0+L.bayDoor.x1)/2,L.bayDoor.z]:null,dish:kind==="sentinel",seed:seed||7};}
/* the status props: shutters (and a CLOSED plate on the first), roof steam, sparks, a radar dish. ext must sit in its parent */
function bldStatusFx(ext,fp,o){var g=new THREE.Group(),rnd=bldRand(o.seed||7),fx={g:g,shut:[],plate:null,steam:[],sparks:[],sp:null,dish:null};g.name="StatusFx";
  (o.doors||[]).forEach(function(d,i){var e=bldDoorAt(fp,d[0],d[1]),w=d[2],hh=d[3]||2.7,a=Math.atan2(e.nx,e.nz),geo=new THREE.BoxGeometry(w,hh,.18);geo.translate(0,-hh/2,0);
    var m=new THREE.Mesh(geo,bldShutMat());m.position.set(e.x+e.nx*.14,hh+.06,e.z+e.nz*.14);m.rotation.y=a;m.castShadow=true;g.add(m);fx.shut.push(m);
    var box=new THREE.Mesh(new THREE.BoxGeometry(w+.2,.34,.36),bldShutMat());box.position.set(e.x+e.nx*.2,hh+.2,e.z+e.nz*.2);box.rotation.y=a;g.add(box);
    if(i===0){var pl=new THREE.Mesh(new THREE.PlaneGeometry(Math.min(2.2,w*.7),Math.min(2.2,w*.7)*.34),bldPlateMat());pl.position.set(e.x+e.nx*.25,hh*.62,e.z+e.nz*.25);pl.rotation.y=a;g.add(pl);fx.plate=pl;}});
  var cand=[],P=polyOff(fp,-2.2),bb=polyBox(P);
  for(var i=0;i<60&&cand.length<10&&o.vents;i++){var x=bb[0]+rnd()*(bb[1]-bb[0]),z=bb[2]+rnd()*(bb[3]-bb[2]);if(!pinPoly(x,z,P))continue;var y=bldRoofY(ext,x,z);if(y!=null)cand.push([x,y,z]);}
  cand.sort(function(a,b){return a[1]-b[1];});
  for(var v=0;v<(o.vents||0)&&cand.length;v++){var c=cand[Math.min(cand.length-1,Math.floor(cand.length*(.45+.3*v)))];
    for(var k=0;k<7;k++){var sp=new THREE.Sprite(new THREE.SpriteMaterial({map:bldDustTex(),color:0xe9eef4,transparent:true,opacity:0,depthWrite:false}));sp.visible=false;sp.renderOrder=3;g.add(sp);
      fx.steam.push({s:sp,x:c[0],y:c[1],z:c[2],o:k/7+v*.37,life:2.6+rnd()*.6,k:k});}}
  if(o.sparks){var e=bldDoorAt(fp,o.sparks[0],o.sparks[1]);if(!BLD_SPARKM){var sc=document.createElement("canvas");sc.width=sc.height=32;var sg=sc.getContext("2d"),sr=sg.createRadialGradient(16,16,0,16,16,15);sr.addColorStop(0,"rgba(255,255,255,1)");sr.addColorStop(.35,"rgba(255,190,90,.9)");sr.addColorStop(1,"rgba(255,120,20,0)");sg.fillStyle=sr;sg.fillRect(0,0,32,32);BLD_SPARKM=new THREE.SpriteMaterial({map:bldSRGB(new THREE.CanvasTexture(sc)),color:0xffa640,blending:THREE.AdditiveBlending,transparent:true,depthWrite:false});}
    fx.sp={x:e.x+e.nx*.7,y:1.1,z:e.z+e.nz*.7,nx:e.nx,nz:e.nz,ex:e.ex,ez:e.ez};
    for(var j=0;j<14;j++){var s2=new THREE.Sprite(BLD_SPARKM);s2.scale.setScalar(.16);s2.visible=false;s2.renderOrder=4;g.add(s2);fx.sparks.push(s2);}}
  if(o.dish){var cx=0,cz=0;fp.forEach(function(p){cx+=p[0];cz+=p[1];});cx/=fp.length;cz/=fp.length;var y0=bldRoofY(ext,cx,cz);y0=y0==null?6:y0;
    if(!BLD_METM){BLD_METM=new THREE.MeshStandardMaterial({color:0xc9d0d8,metalness:.55,roughness:.35,side:THREE.DoubleSide});BLD_TIPM=new THREE.MeshBasicMaterial({color:0xff3b30});}
    var dg=new THREE.Group(),mast=new THREE.Mesh(new THREE.CylinderGeometry(.07,.1,1.3,8),BLD_METM),head=new THREE.Group(),dish=new THREE.Mesh(new THREE.ConeGeometry(1.05,.42,22,1,true),BLD_METM),
      feed=new THREE.Mesh(new THREE.CylinderGeometry(.035,.035,.8,6),BLD_METM),tip=new THREE.Mesh(new THREE.SphereGeometry(.09,10,8),BLD_TIPM);
    mast.position.y=.65;dish.rotation.x=-Math.PI/2-.35;dish.position.set(0,0,.05);feed.rotation.x=Math.PI/2-.35;feed.position.set(0,.13,.36);tip.position.set(0,.27,.74);head.position.y=1.35;
    head.add(dish,feed,tip);dg.add(mast,head);dg.position.set(cx,y0,cz);dg.traverse(function(q){if(q.isMesh)q.castShadow=true;});g.add(dg);fx.dish={g:dg,head:head,tip:tip};}
  return fx;}
/* apply a status at time t: a pure function of (s, t) */
function bldStatus(ext,s,t,fx){var v=typeof s==="string"?BLD_ST[s]||BLD_ST.open:s,lit=v.lit,act=v.act,shut=v.shut!=null?v.shut:1-lit,hi=v.hi||1,spin=v.spin!=null?v.spin:t*1.4*act,S=bldStatusMats(ext);
  S.u.uBT.value=t%997;S.u.uBF.value=act;
  S.win.forEach(function(m){var b=m.userData.bs;m.emissiveIntensity=b.e*lit;m.color.copy(b.k).multiplyScalar(.3+.7*lit);});
  S.tint.forEach(function(m){var b=m.userData.bs;m.emissive.copy(b.c).lerp(BLD_GREY,1-lit);m.color.copy(b.k).lerp(BLD_GREYK,(1-lit)*.85);m.emissiveIntensity=b.e*hi*(.08+.92*lit)*(1+act*(.3+.4*Math.sin(t*2.3)));});
  S.lamp.forEach(function(m,i){var b=m.userData.bs,bl=Math.sin(t*3.4+i*1.9)>.35?1:0;m.emissiveIntensity=b.e*lit*((1-act)+act*(.15+1.7*bl));});
  if(!fx)return;
  fx.shut.forEach(function(m){m.scale.y=Math.max(.001,shut);m.visible=shut>.01;});if(fx.plate)fx.plate.visible=shut>.85;
  fx.steam.forEach(function(p){var ph=(t/p.life+p.o)%1,op=act*.7*Math.sin(Math.PI*ph);p.s.visible=op>.01;if(!p.s.visible)return;
    p.s.position.set(p.x+Math.sin(ph*3+p.k)*.25+ph*.6,p.y+.3+ph*2.8,p.z+Math.cos(ph*2+p.k)*.2);p.s.scale.setScalar(.9+ph*2.4);p.s.material.opacity=op;});
  if(fx.sp){var P=.75,kk=Math.floor(t/P),u=(t/P)-kk,on=bldHash(kk)>.3,q=fx.sp;
    fx.sparks.forEach(function(s2,i){var a=(bldHash(kk*31+i)-.5)*2.2,sp=2.4+bldHash(kk*17+i*3)*2.6,vy=1.2+bldHash(kk*7+i*5)*2.6,tt=u*.75,f=Math.cos(a)*sp*tt,l=Math.sin(a)*sp*tt,op=act*(on?1:0)*(1-u);
      s2.visible=op>.02;if(!s2.visible)return;s2.position.set(q.x+q.nx*f+q.ex*l,Math.max(.05,q.y+vy*tt-4.9*tt*tt),q.z+q.nz*f+q.ez*l);s2.scale.setScalar(.22+.2*(1-u));});
    BLD_SPARKM.opacity=1;}
  if(fx.dish){fx.dish.head.rotation.y=spin;fx.dish.tip.visible=lit>.5&&(act<.5||Math.sin(t*5)>0);}}
/* ================= end of the building animations ================= */''')

# ---------- the world: what state each building is in ----------
R('/* ---------------- the world: buildings placed on the terrain ---------------- */', r'''/* ---------------- stage 27: building status from the outside ---------------- */
var ST_GREY=new THREE.Color(0x6b7380);
/* closed: not staffed enough; open: staffed, nobody working; operating: someone working. null: under construction or being demolished */
function bState(B){if(!B.placed||B.cons||B.demo||!B.ext)return null;if(B.stF)return {s:B.stF,need:B.stF==="closed"?["(forced)"]:[]};
  if(B.Z){var ms=B.Z.members.filter(function(u){return u.state!=="silent";}),need=["triage","builder","reviewer"].filter(function(r){return !ms.some(function(u){return u.role===r;});});
    if(need.length)return {s:"closed",need:need};return {s:ms.some(function(u){return u.state==="working";})?"operating":"open",need:[]};}
  var ch=BT[B.t].chair,who=ch==="lead"?"planner":ch;if(!HST[B.t].has)return {s:"closed",need:[who]};var st=CHC[ch].o().state;
  if(st==="silent")return {s:"closed",need:[who+" (no signal)"]};return {s:st==="working"?"operating":"open",need:[]};}
function stFx(B){B.sfx=bldStatusFx(B.ext,B.L.footprint,bldStatusOpts(B.Z?"crew":B.t,B.L,bldSeed(B.name)));B.root.add(B.sfx.g);}
function stStep(a,b,dt){return a<b?Math.min(b,a+dt/.6):Math.max(b,a-dt/.6);}
var ST_T=0;
function stTick(dt){var now=performance.now();dt=ST_T?Math.min(.5,(now-ST_T)/1000):dt;ST_T=now;BLDS.forEach(function(B){if(!B.ext||!B.placed)return;var S=bState(B);B.st=S?S.s:null;B.need=S?S.need:[];
  if(!S){if(B.sfx)B.sfx.g.visible=false;return;}if(!B.sfx){if(B.k>0)return;stFx(B);}
  var g=BLD_ST[S.s],v=B.sv;if(!v){v=B.sv={lit:g.lit,act:g.act,shut:g.shut,spin:0,hi:1};B.stDirty=true;}
  var l0=v.lit,a0=v.act,s0=v.shut;v.lit=stStep(v.lit,g.lit,dt);v.act=stStep(v.act,g.act,dt);v.shut=stStep(v.shut,g.shut,dt);v.hi=B.ti||1;if(v.act>0)v.spin+=dt*1.5*v.act;
  B.sfx.g.visible=B.k<.01;var ch=v.lit!==l0||v.act!==a0||v.shut!==s0||B.stDirty;
  if(ch||v.act>0){bldStatus(B.ext,v,acc,B.sfx);B.stDirty=false;}
  if(v.lit!==B.slit){B.slit=v.lit;B.lip.material.color.set(B.hex).lerp(ST_GREY,1-v.lit);}});}
/* ---------------- the world: buildings placed on the terrain ---------------- */''')
# the materials are collected (and the window flicker compiled in) as soon as the exterior is attached
R('  B.root.add(e);B.ext=e;', '  B.root.add(e);B.ext=e;bldStatusMats(e);B.stDirty=true;')
# the hover emphasis goes through the status (one writer for the sign and band intensities)
R('if(ti!==B.ti){B.ti=ti;B.tints.forEach(function(e){e[0].emissiveIntensity=e[1]*ti;});}', 'if(ti!==B.ti){B.ti=ti;B.stDirty=true;if(!B.sv)B.tints.forEach(function(e){e[0].emissiveIntensity=e[1]*ti;});}')
R('hoverTick(dt);consTick(dt);', 'hoverTick(dt);consTick(dt);stTick(dt);')
# the label, the tooltip, the map
R('function bShort(B){', 'function bShort(B){if(B.st==="closed")return "closed · needs "+B.need.join(" · ");')
R("""'<b>'+esc(B.Z?B.Z.id:BT[B.t].name)+'</b><small>'+esc(bShort(B))+'</small>';if(B.lab._t!==t){B.lab.innerHTML=t;B.lab._t=t;}""",
  """(B.st==="operating"?'<i class="opdot"></i>':'')+'<b>'+esc(B.Z?B.Z.id:BT[B.t].name)+'</b><small>'+esc(bShort(B))+'</small>';if(B.lab._t!==t){B.lab.innerHTML=t;B.lab._t=t;B.lab.classList.toggle("closed",B.st==="closed");}""")
R("""'</b><span>'+esc(bStatus(B))+'</span><small>'""", """'</b>'+(B.st==="closed"?'<span class="stc">CLOSED · needs '+esc(B.need.join(" · "))+'</span>':B.st==="operating"?'<span class="sto">● operating</span>':B.st==="open"?'<span class="stn">open · nobody working</span>':'')+'<span>'+esc(bStatus(B))+'</span><small>'""")
R('var on=B===sb||B===OPENB,hv=B===HOVERB||B===WB.sel,c=B.col,P=wPoly(B);', 'var on=B===sb||B===OPENB,hv=B===HOVERB||B===WB.sel,c=B.st==="closed"?"#6b7380":B.col,P=wPoly(B);')
R('else miniBadge(x,cx,cz,c,{planner:"P",sentinel:"S",mechanic:"M"}[B.t]);x.textAlign="start";});',
  'else miniBadge(x,cx,cz,c,{planner:"P",sentinel:"S",mechanic:"M"}[B.t]);if(B.st==="operating"){var pz=.5+.5*Math.sin(performance.now()/260);x.beginPath();x.arc(X(q[1])-4,Z(q[2])+4,2.6+pz*1.6,0,7);x.fillStyle="rgba(125,255,184,"+(.6+.4*pz).toFixed(2)+")";x.fill();x.lineWidth=1;x.strokeStyle="#03060c";x.stroke();}x.textAlign="start";});')
s = s.replace('</style>', '''.lab.room.bl.closed{color:#8a929c!important;filter:saturate(.2) brightness(.85)}
.lab .opdot{display:inline-block;width:6px;height:6px;border-radius:50%;background:#5fce9b;box-shadow:0 0 6px #5fce9b;margin-right:5px;vertical-align:1px;animation:pulse 1.4s infinite}
#btip .stc{color:#ff8a7a;font-weight:700}#btip .sto{color:#5fce9b;font-weight:700}#btip .stn{color:#9fb4cc}
</style>''', 1)
# debug: force a state, discharge every member of a role from a crew
R('pre:function(){', 'sfxdbg:function(n){var B=n in HB?HB[n]:zoneById(n).B,f=B.sfx,V=new THREE.Vector3(),w=function(o){o.getWorldPosition(V);return [+V.x.toFixed(1),+V.y.toFixed(1),+V.z.toFixed(1),o.visible,+o.scale.y.toFixed(2)];};if(!f)return "none";return JSON.stringify({plate:f.plate?w(f.plate):null,g:f.g.visible,par:!!f.g.parent,root:[B.x,B.z,B.r],shut:f.shut.map(w),dish:f.dish?w(f.dish.g):null,steam:f.steam.length,st0:f.steam[0]?[f.steam[0].x,f.steam[0].y,f.steam[0].z]:null,sparks:f.sparks.length,h:B.h});},look:function(n,f){var B=n in HB?HB[n]:zoneById(n).B,d=bDims(B);f=f||1.25;frameBox(d[0],d[1],d[2]*f,d[3]*f);CAM.target.copy(CAM.goal);CAM.goal=null;},stForce:function(n,v){var B=n in HB?HB[n]:zoneById(n).B;B.stF=v||null;},stOf:function(){return JSON.stringify(BLDS.filter(function(B){return B.placed;}).map(function(B){return [B.name,B.st,B.need.join("+"),B.sv?[+B.sv.lit.toFixed(2),+B.sv.act.toFixed(2),+B.sv.shut.toFixed(2)]:null];}));},'
  + 'discharge:function(zid,role){var Z=zoneById(zid),n=0;Z.members.slice().forEach(function(u){if(u.role!==role)return;Z.members.splice(Z.members.indexOf(u),1);n++;for(var i=DROIDS.length-1;i>=0;i--){var d=DROIDS[i];if(d.u!==u)continue;if(d.st)d.st.used=null;if(d.root.parent)d.root.parent.remove(d.root);DROIDS.splice(i,1);}});Z.stations.forEach(syncSeat);log(Z,"floor",n+" "+role+(n===1?"":"s")+" discharged");paintAll();return n;},pre:function(){')
open("index.html", "w").write(s)

# ---------- bldanim.js, regenerated with the status visuals ----------
a = s.index("/* ================= BUILDING ANIMATIONS")
b = s.index("/* ================= end of the building animations ================= */")
blk = s[a:b]
helpers = []
for nm in ("polyBox", "polyOff", "shapeOf", "pinPoly"):
    m = re.search(r"\nfunction " + nm + r"\(.*?\n(?=function |/\*|var )", s, re.S)
    helpers.append(m.group(0).strip("\n"))
L = json.loads(re.search(r'var LAYOUT=(\{.*?\});', s).group(1)); H = json.loads(re.search(r'var HL=(\{.*?\});', s).group(1))
kinds = {"crew": {"footprint": L["footprint"], "doorX": L["doorX"], "doorZ": L["doorZ"], "doorW": L["doorW"]}}
for k in ("planner", "sentinel", "mechanic"):
    kinds[k] = {"footprint": H[k]["footprint"], "door": H[k]["door"]}
    if "bayDoor" in H[k]: kinds[k]["bayDoor"] = H[k]["bayDoor"]
open("bldanim.js", "w").write(r"""/* bldanim.js: the Fleet World building animations, standalone (generated from fleet/index.html by patch27.py; do not edit).
   Construction, demolition, open and status as pure, deterministic functions: construction, demolition and open of t01 in
   [0,1] (the same t01 always gives the same frame, so they scrub, loop and run backwards), status of (state, t).
   No world state; the only dependency is the THREE you pass in (tested on r146 and r160; colour space set without the
   texture.encoding deprecation).

   parts: an array, one entry per named exterior node, as made by BldAnim.parts(THREE, group):
     [{ n: "Base" | "FacadeLower" | "FacadeUpper" | "Upper" | "Roof",   the node name in the exterior model
        o: THREE.Object3D,                                              the node itself
        y: number,                                                      its rest position.y
        s: THREE.Vector3,                                               its rest scale (the nodes may carry a non-unit scale)
        mats: [THREE.Material] }]                                       every material under it (faded via opacity)
   group: the exterior root that holds those nodes; its other children are props (signs, lamps) shown or hidden.
   fx: optional effects (slab, scaffold with blinking lamps, dust; rubble and dust) from BldAnim.fxBuild / fxDemolish:
       footprint fp = [[x,z],...] in the group's own frame, height h in metres, an integer seed, the clip length in seconds.
       Add fx.g to the same parent as group; dispose with BldAnim.fxDispose(THREE, fx).

   Status (closed / open / operating), read from the outside:
     closed:    windows dark, sign/bands/trims a dim grey, shutters down over the doors with a CLOSED plate
     open:      windows lit warm and steady, sign lit in its colour, doors open
     operating: open + sign and bands pulse, windows flicker per window, beacons blink, steam from the roof,
                sparks at the mechanic shop's bay door, the sentinel watch's radar dish turns
     BldAnim.statusFx(THREE, group, kind, opts?) -> sfx   the props (shutters, plate, steam, sparks, dish) for a kind:
                "crew" | "planner" | "sentinel" | "mechanic" (footprints and doors built in, see BldAnim.kinds);
                group must already sit in its parent (the vents and the dish are placed by a ray down onto the roof).
                Add sfx.g to group's parent. opts may override {fp, doors:[[x,z,width,height]], vents, sparks:[x,z], dish, seed}.
     BldAnim.status(THREE, group, parts, state, t, sfx?)   state: "closed" | "open" | "operating", or a blend
                {lit:0..1, act:0..1, shut:0..1, spin:radians} for transitions (ease each over ~0.6 s); t: seconds, drives
                the pulses. Call it once before the first render: it compiles the per-window flicker into the window
                materials (by name: ExtWin, Window) and remembers every material's rest values. It changes emissive
                intensities/colours, two uniforms, transforms and visibility only (no material swaps, no recompiles).
                Materials are driven per material: clone them per building for independent states.

   API (every call takes THREE first):
     BldAnim.parts(THREE, group)                      -> parts
     BldAnim.build(THREE, group, parts, t01, fx?)     construction: slab, scaffold, bottom-up walls, roof drops in, dust
     BldAnim.demolish(THREE, group, parts, t01, fx?)  roof caves in, walls sink, dust, rubble fades, outline last
     BldAnim.open(THREE, group, parts, t01)           roof lifts 6 m, upper floor 3 m, upper facade fades (the click-open)
     BldAnim.reset(THREE, group, parts)               back to the built, closed rest state
     BldAnim.status(THREE, group, parts, state, t, sfx?)  /  BldAnim.statusFx(THREE, group, kind, opts?)
     BldAnim.fxBuild(THREE, fp, h, seed, dur)  /  BldAnim.fxDemolish(THREE, fp, h, seed, dur)  /  BldAnim.fxDispose(THREE, fx)
   The plain names bldAnimBuild(THREE, group, parts, t01, fx), bldAnimDemolish(...), bldAnimOpen(THREE, group, parts, t01)
   are exported too. Works as a classic <script> (window.BldAnim) or as a CommonJS module. */
(function(root){
var KINDS=""" + json.dumps(kinds) + r""";
var KITS=[];
function kit(THREE){for(var i=0;i<KITS.length;i++)if(KITS[i].T===THREE)return KITS[i].k;var k=make(THREE);KITS.push({T:THREE,k:k});return k;}
function make(THREE){
/* footprint helpers */
""" + "\n".join(helpers) + "\n" + blk + r"""return {parts:bldParts,build:bldAnimBuild,demolish:bldAnimDemolish,open:bldAnimOpen,reset:bldAnimReset,fxBuild:bldFxBuild,fxDemolish:bldFxDemolish,fxDispose:bldFxDispose,
  status:bldStatus,statusFx:bldStatusFx,statusOpts:bldStatusOpts};
}
var api={
  kinds:KINDS,
  parts:function(T,g){return kit(T).parts(g);},
  build:function(T,g,p,t,fx){kit(T).build(g,p,t,fx);},
  demolish:function(T,g,p,t,fx){kit(T).demolish(g,p,t,fx);},
  open:function(T,g,p,t){kit(T).open(p,t);},
  reset:function(T,g,p){kit(T).reset(g,p);},
  status:function(T,g,p,state,t,sfx){kit(T).status(g,state,t||0,sfx);},
  statusFx:function(T,g,kind,o){var K=KINDS[kind]||KINDS.crew,k=kit(T),d=k.statusOpts(kind,K,o&&o.seed);o=o||{};Object.keys(o).forEach(function(n){if(n!=="fp")d[n]=o[n];});return k.statusFx(g,o.fp||K.footprint,d);},
  fxBuild:function(T,fp,h,seed,dur){return kit(T).fxBuild(fp,h,seed,dur);},
  fxDemolish:function(T,fp,h,seed,dur){return kit(T).fxDemolish(fp,h,seed,dur);},
  fxDispose:function(T,fx){kit(T).fxDispose(fx);}
};
api.bldAnimBuild=api.build;api.bldAnimDemolish=api.demolish;api.bldAnimOpen=api.open;
if(typeof module!=="undefined"&&module.exports)module.exports=api;else{root.BldAnim=api;root.bldAnimBuild=api.build;root.bldAnimDemolish=api.demolish;root.bldAnimOpen=api.open;}
})(typeof window!=="undefined"?window:this);
""")
print("stage27 ok")
s = open("index.html").read()
# a test-only camera override (window.__CAMO=[x,y,z,tx,ty,tz]) for door-level screenshots
R('cam.lookAt(CAM.target.x,0,CAM.target.z+off-1);', 'cam.lookAt(CAM.target.x,0,CAM.target.z+off-1);if(window.__CAMO){var co=window.__CAMO;cam.position.set(co[0],co[1],co[2]);cam.lookAt(co[3],co[4],co[5]);}')
open("index.html", "w").write(s)
