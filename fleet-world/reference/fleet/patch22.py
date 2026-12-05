# stage 22: buildings open on click only, and the polish pass.
# 1. No distance-based opening. Every building stays closed (roof and facade on) at every zoom. Clicking a building, or
#    selecting its zone, chair or a droid in it, opens it with one short roof lift (0.5 s); only one is open at a time.
#    Esc back to nothing, the home view or a click on empty terrain closes it again. Fade materials switch to transparent
#    only at the start and end of the animation. While closed, the interior is hidden and its droids' animation mixers
#    are not stepped (their simulation runs on). Interiors and fade variants are compiled and their textures uploaded
#    ahead of time, so the first open does not stall on shader compiles.
# 2. The hover tooltip is never stale: it hides while the camera moves and is recomputed once it rests, and an open
#    building's shell stops the pointer, so nothing behind it is hovered or clicked through it.
# 3. Portraits cut the room away, never the droid: the portrait renderer clips every room mesh in front of the droid
#    (floors excepted), so the spider builder at its bench and the sentinel at its instrument wall are seen whole.
# 4. A role-coloured accent on every building, visible from far: a lit sign, a coloured parapet trim and a thin
#    coloured lip on the ground round the footprint.
# 5. The demo is laid out with room to breathe: the three host buildings as a plaza in front, the four crew buildings
#    set back behind a wide street, 12 m or more between buildings. Roads run round every building and a few lamp
#    posts (instanced) stand at the corners. Self-built worlds keep 1 m between buildings (was 2 m); old saves load.
# 6. Minimap badges for the host buildings, MOVING on the row of a building being moved, the first-steps panel folded
#    once the start screen closes.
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

# ---------- 1. click to open ----------
RF("bldTick", r'''
function bldTick(dt){var sb=selB();if(OPENB&&!OPENB.placed)OPENB=null;
  BLDS.forEach(function(B){if(!B.placed)return;var tg=B===OPENB?1:0;
    if(B.k!==tg){B.k=tg>B.k?Math.min(tg,B.k+dt/.5):Math.max(tg,B.k-dt/.5);}
    if(Math.abs(B.k-B.ka)>.0005){B.ka=B.k;applyOpen(B);}
    var hv=B===HOVERB&&!PLACE,on=B===sb||B===OPENB||B===WB.sel,pu=.5+.5*Math.sin(acc*4);
    B.glow.visible=hv||on;if(B.glow.visible)B.glow.material.opacity=hv?.6+.3*pu:.45;
    var ti=hv?1.6+.4*pu:on?1.3:1;if(ti!==B.ti){B.ti=ti;B.tints.forEach(function(e){e[0].emissiveIntensity=e[1]*ti;});}
    var gl=hv?.1+.06*pu:0;if(gl!==B.gl){B.gl=gl;B.shell.forEach(function(m){m.emissiveIntensity=gl;});}});}
''')
RF("applyOpen", r'''
function applyOpen(B){bldAnimOpen(B.parts,B.k);B.inner.visible=B.k>0||!B.ext;}
''')
R('  if(kind==="lead"){SEL={kind:"lead",Z:null,ds:[],L:null,st:null};if(TAB!=="msg")TAB="lov";CAM.follow=null;paintAll();return;}',
  '  if(kind==="lead"){SEL={kind:"lead",Z:null,ds:[],L:null,st:null};if(TAB!=="msg")TAB="lov";CAM.follow=null;OPENB=selB()||OPENB;paintAll();return;}')
R('  if(kind==="chair"){SEL={kind:"chair",chair:o,Z:null,ds:[],L:null,st:null};if(TAB!=="msg")TAB="cov";CAM.follow=null;paintAll();return;}',
  '  if(kind==="chair"){SEL={kind:"chair",chair:o,Z:null,ds:[],L:null,st:null};if(TAB!=="msg")TAB="cov";CAM.follow=null;OPENB=selB()||OPENB;paintAll();return;}')
R('  if(SEL.kind==="none")OPENB=null;\n  paintAll();\n}', '  if(SEL.kind==="none")OPENB=null;else if(selB())OPENB=selB();\n  paintAll();\n}')
# the interior knows its building; mixers of droids in a closed building wait (their time is kept and spent on open)
R('B.root.add(B.inner);B.span=', 'B.root.add(B.inner);B.inner.userData.B=B;B.span=')
R('    d.mixer.update(dt);}\n  if(P){', '    var mt=mixDt(d.root,d,dt);if(mt)d.mixer.update(mt);}\n  if(P){')
R('    C.mixer.update(dt);\n', '    var cmt=mixDt(C.root,C,dt);if(cmt)C.mixer.update(cmt);\n')
R('LD.mixer.timeScale=lf?1.9:1;LD.mixer.update(dt);', 'LD.mixer.timeScale=lf?1.9:1;var lmt=mixDt(LD.root,LD,dt);if(lmt)LD.mixer.update(lmt);')

# ---------- 2. tooltip and hit ----------
RF("hit", r'''
function hit(x,y){if(PLACE)return null;ndc.set(x/innerWidth*2-1,-(y/innerHeight)*2+1);ray.setFromCamera(ndc,cam);var h=ray.intersectObjects(PICK,false).filter(function(q){return live(q.object);}),i,p;
  /* an open building's shell stops the pointer: only its own interior, or what stands in front of it, can be hovered */
  var ob=null,od=0;for(i=0;i<h.length;i++){p=h[i].object.userData.pick;if(p&&p.type==="bld"&&bOpen(p.B,.5)){ob=p.B;od=h[i].distance;break;}}
  if(ob)h=h.filter(function(q){var pp=q.object.userData.pick;if(pp&&pp.type==="bld"&&pp.B===ob)return false;return q.distance<=od||bOfPick(pp)===ob;});
  for(i=0;i<h.length;i++){p=h[i].object.userData.pick;if(p&&(p.type==="droid"||p.type==="chair"))return p;}
  for(i=0;i<h.length;i++){p=h[i].object.userData.pick;if(p&&p.type==="seat"&&!p.st.used)return p;}
  for(i=0;i<h.length;i++){p=h[i].object.userData.pick;if(p&&p.type!=="seat")return p;}return null;}
''')
R('function openBld(B){if(!B||!B.placed)return;', 'function openBld(B){if(!B||!B.placed)return;tipOff();')
R('function homeView(now){var b=worldBox();', 'function homeView(now){tipOff();var b=worldBox();')
R('  bldTick(dt);gtagTick();', '  bldTick(dt);hoverTick(dt);gtagTick();')

# ---------- 3. portraits: clip the room, not the droid ----------
RF("pView", r'''
function pView(d,t,dt){d.root.getWorldDirection(PD);var b0=Math.atan2(PD.x,PD.z);pGeo(d,t,Math.sin(b0),Math.cos(b0),PC,PL);
  if(portraitCam.near!==.05){portraitCam.near=.05;portraitCam.updateProjectionMatrix();}
  portraitCam.position.copy(PC);portraitCam.lookAt(PL);
  var keep=d.geo?(d.keep||.6):(d.u.role==="builder"&&ROLEM?.1:.3);PCLV.subVectors(PL,PC).normalize();PCLQ.copy(PL).addScaledVector(PCLV,-keep);PCLIP.setFromNormalAndCoplanarPoint(PCLV,PCLQ);
  PCLT-=dt;if(PCLT<=0){PCLT=1.5;pclTag();}}
''')
R("return {root:b.root,geo:function(t,ux,uz,C,L){chairTop(b,CHV);var h=Math.max(.8,CHV.y-t.y),q=D.pc;",
  "return {root:b.root,keep:k===\"sentinel\"?.9:.6,geo:function(t,ux,uz,C,L){chairTop(b,CHV);var h=Math.max(.8,CHV.y-t.y),q=D.pc;")

# ---------- 4. accents ----------
R('m.emissive=new THREE.Color(hx).lerp(new THREE.Color(0xffffff),.6);m.emissiveIntensity=.9;B.tints.push([m,.9]);',
  'm.emissive=new THREE.Color(hx).lerp(new THREE.Color(0xffffff),.3);m.emissiveIntensity=1.5;B.tints.push([m,1.5]);')
R('else if(m.name==="BandTint"){m.color.multiply(new THREE.Color(hx));}',
  'else if(m.name==="BandTint"){m.color.multiply(new THREE.Color(hx));m.emissive=new THREE.Color(hx);m.emissiveIntensity=.35;B.tints.push([m,.35]);}\n'
  '    else if(m.name==="TrimLine"||m.name==="ExtTrim"){m.color=new THREE.Color(hx).lerp(new THREE.Color(0x30363e),.35);m.emissive=new THREE.Color(hx);m.emissiveIntensity=.55;B.tints.push([m,.55]);}')
R('m.emissive=new THREE.Color(hx);m.emissiveIntensity=.45;B.tints.push([m,.45]);}', 'm.emissive=new THREE.Color(hx);m.emissiveIntensity=.8;B.tints.push([m,.8]);}')
R('B.glow.renderOrder=2;B.glow.visible=false;B.root.add(B.glow);',
  'B.glow.renderOrder=2;B.glow.visible=false;B.root.add(B.glow);\n'
  '  B.lip=new THREE.Mesh(bandGeo(L.footprint,.08,.42),new THREE.MeshBasicMaterial({color:B.hex,transparent:true,opacity:.6,depthWrite:false}));B.lip.position.y=.035;B.lip.renderOrder=1;B.root.add(B.lip);')

# ---------- 5. demo layout, 1 m gap, roads and lamps ----------
R('''var DEMO={version:1,buildings:[{type:"planner",x:0,z:0,rot:0},{type:"sentinel",x:-21,z:0,rot:0},{type:"mechanic",x:22,z:0,rot:0},
  {type:"crew",zone:"crew",x:-21,z:-27,rot:0},{type:"crew",zone:"box",x:21,z:-27,rot:0},{type:"crew",zone:"site",x:-21,z:27,rot:180},{type:"crew",zone:"ceremony",x:21,z:27,rot:180}]};''',
  '''var DEMO={version:1,buildings:[{type:"planner",x:0,z:30,rot:0},{type:"sentinel",x:-30,z:30,rot:0},{type:"mechanic",x:30,z:30,rot:0},
  {type:"crew",zone:"crew",x:-26,z:-5,rot:0},{type:"crew",zone:"box",x:26,z:-5,rot:0},{type:"crew",zone:"site",x:-26,z:-48,rot:0},{type:"crew",zone:"ceremony",x:26,z:-48,rot:0}]};
var WGAP=1;''')
R('if(polyDist(P,ps[j][1])<2)return ps[j][0]+" and "+key+" overlap (2 m apart at least)";', 'if(polyDist(P,ps[j][1])<WGAP-.01)return ps[j][0]+" and "+key+" overlap ("+WGAP+" m apart at least)";')
R('if(dd<2)why=dd===0?"overlaps "+B.name:"too close to "+B.name+": keep 2 m";', 'if(dd<WGAP-.01)why=dd===0?"overlaps "+B.name:"too close to "+B.name+": keep "+WGAP+" m";')
R('band=new THREE.Mesh(bandGeo(L.footprint,0,2),', 'band=new THREE.Mesh(bandGeo(L.footprint,0,WGAP),')
R('keep 2 m apart.', 'keep 1 m apart.')
R('function wRefresh(){', 'function wRefresh(){wDeco();')

# ---------- 6. minimap, MOVING, first steps ----------
R('var tx=B.Z?B.Z.id:{planner:"HQ",sentinel:"watch",mechanic:"shop"}[B.t];if(x.measureText(tx).width<(q[1]-q[0])*s-2)x.fillText(tx,X((q[0]+q[1])/2),Z((q[2]+q[3])/2)+3);',
  'var cx=X((q[0]+q[1])/2),cz=Z((q[2]+q[3])/2);if(B.Z){x.font="700 9px \'IBM Plex Mono\', monospace";if(x.measureText(B.Z.id).width<(q[1]-q[0])*s-2)x.fillText(B.Z.id,cx,cz+3);else miniBadge(x,cx,cz,c,B.Z.id[0].toUpperCase());}'
  'else miniBadge(x,cx,cz,c,{planner:"P",sentinel:"S",mechanic:"M"}[B.t]);')
R('lbl={placed:"placed",next:"next",avail:"ready",locked:"locked"}[st];', 'lbl={placed:"placed",next:"next",avail:"ready",locked:"locked"}[st];if(cur&&PLACE.mv)lbl="moving";')
R('function wStart(on){$("wstart").classList.toggle("on",!!on);}', 'function wStart(on){$("wstart").classList.toggle("on",!!on);if(!on)stepsFold();}')
R('worldBoot();wPlatform();\n', 'worldBoot();wPlatform();if(!$("wstart").classList.contains("on"))stepsFold();setTimeout(bPrecompile,6000);setTimeout(bPrecompile,16000);\n')
R('open:function(n){openBld(', 'close:function(){select("none");OPENB=null;},iso:function(t,v){var B=HB[t];if(B&&B.kit)B.kit.visible=v;},pre:function(){return PRE.n+" warm "+PRE.ms+"ms";},ft:function(){return BLDS.map(function(B){return B.name+":"+B.k.toFixed(2)+(B.inner.visible?"v":"h");}).join(" ");},open:function(n){openBld(')

# ---------- the new functions ----------
R('/* ---------------- the world: buildings placed on the terrain ---------------- */', r'''/* ---------------- stage 22 helpers ---------------- */
/* the building whose interior holds o */
function bOfObj(o){for(var q=o;q;q=q.parent){if(q.userData&&q.userData.B)return q.userData.B;}return null;}
/* time for a droid's mixer: nothing while its building is closed (kept, and spent in one step when it opens) */
function mixDt(o,h,dt){var B=h._B||(h._B=bOfObj(o));h.mdt=(h.mdt||0)+dt;if(B&&!(B.k>0))return 0;var t=Math.min(h.mdt,30);h.mdt=0;return t;}
/* compile every interior and every fade variant ahead of time, and upload their textures */
var PRE={n:0};
function bPrecompile(){if(typeof R==="undefined"||!R.compile)return;var hid=[],fc=[],t0=performance.now();
  /* one real frame into a small target with every interior shown and nothing culled: compiles the main and shadow
     programs, uploads textures and bone data, so the first open has nothing left to prepare */
  BLDS.forEach(function(B){if(B.placed&&!B.inner.visible){B.inner.visible=true;hid.push(B);}if(B.placed)B.inner.traverse(function(o){if(o.isMesh&&o.frustumCulled){o.frustumCulled=false;fc.push(o);}});});
  PRE.rt=PRE.rt||new THREE.WebGLRenderTarget(64,64);var ms=[];
  try{R.setRenderTarget(PRE.rt);R.render(scene,cam);
    BLDS.forEach(function(B){B.parts.forEach(function(p){if(p.n==="Base"||p.n==="FacadeLower")return;p.mats.forEach(function(m){if(!m.transparent){m.transparent=true;m.depthWrite=false;ms.push(m);}});});});
    if(ms.length)R.render(scene,cam);}catch(e){console.warn(e);}
  R.setRenderTarget(null);ms.forEach(function(m){m.transparent=false;m.depthWrite=true;});
  fc.forEach(function(o){o.frustumCulled=true;});hid.forEach(function(B){B.inner.visible=false;});pclTag();PRE.n++;PRE.ms=Math.round(performance.now()-t0);}
function prePlan(){clearTimeout(PRE.t);PRE.t=setTimeout(bPrecompile,1200);}
/* the hover tooltip: off while the camera moves, recomputed once it rests */
var PTR={x:0,y:0,on:false,dirty:false,t:0},PCAM=new THREE.Vector3();
canvas.addEventListener("pointermove",function(e){PTR.x=e.clientX;PTR.y=e.clientY;PTR.on=true;});
canvas.addEventListener("pointerleave",function(){PTR.on=false;tipOff();});
function tipOff(){var t=$("btip");if(t)t.style.display="none";HOVERB=null;}
function hoverTick(dt){var mv=cam.position.distanceToSquared(PCAM)>1e-5;PCAM.copy(cam.position);
  if(mv){if(HOVERB||$("btip").style.display!=="none")tipOff();PTR.dirty=true;PTR.t=0;return;}
  if(PTR.dirty&&PTR.on&&!drag&&!PLACE){PTR.t+=dt;if(PTR.t>.15){PTR.dirty=false;canvas.dispatchEvent(new PointerEvent("pointermove",{clientX:PTR.x,clientY:PTR.y}));}}}
/* portraits: room meshes get a clipping plane, used by the portrait renderer only (the main view never clips) */
var PCLIP=new THREE.Plane(),PCLA=[PCLIP],PCLV=new THREE.Vector3(),PCLQ=new THREE.Vector3(),PCLT=0,PCLF=/^(Floor|FloorFlat|FloorWatch|FloorPlanner|FloorShop|OfficeCarpet|Rug|Kerb|PodPlate|Guide)$/;
function pclTag(){if(typeof PR==="undefined")return;PR.localClippingEnabled=true;var roots=new Set();DROIDS.forEach(function(d){roots.add(d.root);});Object.keys(CHC).forEach(function(k){var b=CHC[k].b();if(b&&b.root)roots.add(b.root);});
  (function walk(o){if(roots.has(o)||o===ground||o===grid)return;if(o.isMesh){var ms=Array.isArray(o.material)?o.material:[o.material];for(var i=0;i<ms.length;i++){var m=ms[i];if(m&&!m.clippingPlanes&&!m.isShaderMaterial&&!PCLF.test(m.name||""))m.clippingPlanes=PCLA;}}
    for(var j=0;j<o.children.length;j++)walk(o.children[j]);})(scene);}
/* roads round every building and lamp posts at their corners: rebuilt when the world changes */
var DECO={roads:[],lamps:null,heads:null},ROADM=new THREE.MeshStandardMaterial({map:gtx,color:0x9c958a,roughness:1,metalness:0,polygonOffset:true,polygonOffsetFactor:-1,polygonOffsetUnits:-1});
function wDeco(){DECO.roads.forEach(function(m){scene.remove(m);m.geometry.dispose();});DECO.roads=[];
  var pl=BLDS.filter(function(B){return B.placed;}),pts=[];
  pl.forEach(function(B){var g=bandGeo(B.L.footprint,1.2,6);var m=new THREE.Mesh(g,ROADM);m.position.set(B.x,.012,B.z);m.rotation.y=B.r*Math.PI/2;m.receiveShadow=true;m.renderOrder=0;scene.add(m);DECO.roads.push(m);
    tPoly(polyOff(B.L.footprint,1.6),B.x,B.z,B.r).forEach(function(p,i,a){var q=a[(i+a.length-1)%a.length],r=a[(i+1)%a.length],e1=Math.hypot(p[0]-q[0],p[1]-q[1]),e2=Math.hypot(r[0]-p[0],r[1]-p[1]);if(e1<5||e2<5)return;
      if(pl.some(function(C){return C!==B&&polyDist([[p[0]-.3,p[1]-.3],[p[0]+.3,p[1]-.3],[p[0]+.3,p[1]+.3],[p[0]-.3,p[1]+.3]],wPoly(C))<1.2;}))return;
      if(pts.some(function(o){return Math.hypot(o[0]-p[0],o[1]-p[1])<6;}))return;pts.push(p);});});
  if(!DECO.lamps){var pg=new THREE.CylinderGeometry(.07,.1,3.2,6);pg.translate(0,1.6,0);var hg=new THREE.BoxGeometry(.42,.1,.22);hg.translate(0,3.22,0);
    DECO.lamps=new THREE.InstancedMesh(pg,new THREE.MeshStandardMaterial({color:0x3a4049,roughness:.6,metalness:.5}),96);DECO.heads=new THREE.InstancedMesh(hg,new THREE.MeshStandardMaterial({color:0x262a30,emissive:0xffd9a0,emissiveIntensity:1.4}),96);
    scene.add(DECO.lamps);scene.add(DECO.heads);}
  var M=new THREE.Matrix4(),n=Math.min(96,pts.length);for(var i=0;i<n;i++){M.makeTranslation(pts[i][0],0,pts[i][1]);DECO.lamps.setMatrixAt(i,M);DECO.heads.setMatrixAt(i,M);}
  DECO.lamps.count=DECO.heads.count=n;DECO.lamps.instanceMatrix.needsUpdate=DECO.heads.instanceMatrix.needsUpdate=true;prePlan();}
/* a minimap badge: a coloured disc with the building's letter */
function miniBadge(x,cx,cz,c,t){x.beginPath();x.arc(cx,cz,6.5,0,7);x.fillStyle=c;x.fill();x.lineWidth=1;x.strokeStyle="#03060c";x.stroke();x.fillStyle="#03060c";x.font="700 9px 'IBM Plex Mono', monospace";x.textAlign="center";x.fillText(t,cx,cz+3.2);x.fillStyle=c;}
/* the first-steps checklist folds away once the world is up; its header opens it again */
function stepsFold(){var st=$("steps"),b=$("stepmin");if(st&&!st.classList.contains("min")){st.classList.add("min");if(b)b.textContent="▸";}}
/* ---------------- the world: buildings placed on the terrain ---------------- */''')
open("index.html", "w").write(s)
print("stage22 ok")
