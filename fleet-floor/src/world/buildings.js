/* buildings.js: the buildings on the terrain. Helpers (mixer time while closed, shader warm-up, hover, roads and
   lamps as two InstancedMeshes), construction (8 s) and demolition (4 s) driven by bldanim.js, building status from
   the outside (closed / open / operating, doc 09 §3.3), and placing, opening and framing a building. */
/* the building whose interior holds o */
function bOfObj(o){for(var q=o;q;q=q.parent){if(q.userData&&q.userData.B)return q.userData.B;}return null;}
/* time for a droid's mixer: nothing while its building is closed (kept, and spent in one step when it opens) */
function mixDt(o,h,dt){var B=h._B||(h._B=bOfObj(o));h.mdt=(h.mdt||0)+dt;if(B&&!(B.k>0))return 0;var t=Math.min(h.mdt,30);h.mdt=0;return t;}
/* compile every interior and every fade variant ahead of time, and upload their textures */
var PRE={n:0};
function bPrecompile(){if(typeof R==="undefined"||!R.compile)return;lightHarvest();var hid=[],fc=[],t0=performance.now(),p0=R.info.programs.length;
  /* every interior shown and nothing culled: compile for the screen (sRGB output), render one frame into an sRGB target
     (shadow programs, textures, bone data), then the fade variants; the portrait renderer compiles its own set */
  BLDS.forEach(function(B){if(B.placed&&!B.inner.visible){B.inner.visible=true;hid.push(B);}if(B.placed)B.inner.traverse(function(o){if(o.isMesh&&o.frustumCulled){o.frustumCulled=false;fc.push(o);}});});
  /* the hover / selection shell is made on first use: show one per role for the compile, so selecting compiles nothing */
  var gl=[],rs={},rep=[];DROIDS.forEach(function(d){if(rs[d.u.role]||!d.body)return;rs[d.u.role]=1;rep.push(d);if(!d.glowOn){setGlow(d,true);gl.push(d);}});
  PRE.rt=PRE.rt||new THREE.WebGLRenderTarget(64,64,{encoding:THREE.sRGBEncoding});var ms=[];
  try{R.compile(scene,cam);R.setRenderTarget(PRE.rt);R.render(scene,cam);R.setRenderTarget(null);
    BLDS.forEach(function(B){B.parts.forEach(function(p){if(p.n==="Base"||p.n==="FacadeLower")return;p.mats.forEach(function(m){if(!m.transparent){m.transparent=true;m.depthWrite=false;ms.push(m);}});});});
    if(ms.length)R.compile(scene,cam);}catch(e){console.warn(e);}
  R.setRenderTarget(null);ms.forEach(function(m){m.transparent=false;m.depthWrite=true;});
  /* the portrait draws layer 1 only (its subject): put one droid of each role and each chair on it for the compile */
  var l1=[];rep.concat(HTS.map(function(t){var b=CHC[BT[t].chair].b();return b&&b.root?{root:b.root}:null;}).filter(Boolean)).forEach(function(d){if(PSUB===d.root)return;
    d.root.traverse(function(o){var m=o.material&&[].concat(o.material)[0];if(o.isSprite||(m&&(m.blending===THREE.AdditiveBlending||(m.isMeshBasicMaterial&&m.transparent)))||o.userData.glow||o.layers.isEnabled(1))return;o.layers.enable(1);l1.push(o);});});
  try{if(typeof PR!=="undefined"){pLights(new THREE.Vector3(0,1,3),new THREE.Vector3(),"#ffffff");PR.compile(scene,portraitCam);}}catch(e){console.warn(e);}
  l1.forEach(function(o){o.layers.disable(1);});
  gl.forEach(function(d){setGlow(d,false);});fc.forEach(function(o){o.frustumCulled=true;});hid.forEach(function(B){B.inner.visible=false;});PRE.n++;PRE.ms=Math.round(performance.now()-t0);PRE.progs=R.info.programs.length-p0;}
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
function pclTag(){}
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
/* ---------------- construction, demolition, the host chairs ---------------- */
var CONS_S=8,DEMO_S=4,HTS=["planner","sentinel","mechanic"],HST={planner:{has:false,q:null},sentinel:{has:false,q:null},mechanic:{has:false,q:null}},HNM={planner:"planner",sentinel:"sentinel",mechanic:"mechanic"},HIC={planner:"★",sentinel:"◉",mechanic:"⚒"};
function hostSel(){return SEL.kind==="lead"?"planner":SEL.kind==="chair"?CHT[SEL.chair]:null;}
/* a host building's chair: one per building. Training it is the chair-init job (doc 09 §3.6), not served by the
   collector yet: the HUD says so in LIVE; the demo trains it on a timer. */
function hWhy(t){var B=HB[t];if(!B||!B.placed)return "Build the "+BT[t].name+" first";if(B.cons)return "The "+BT[t].name+" is still being built";if(B.demo)return "The "+BT[t].name+" is being demolished";
  if(HST[t].has)return "The "+BT[t].name+" already has its "+HNM[t]+": one per building";if(HST[t].q||DATA.train[t])return "Its "+HNM[t]+" is in training";
  return "";}
/* Train a chair's member. In LIVE it is the training queue's chair item (POST /api/world/train): the trainer runs the
   host's chair-init job (`crew <chair> init --agent …`), then hires it. The agent is asked: the chair has one member. */
function hTrain(t){var w=hWhy(t);if(w){toast(w,"warn");return;}
  if(SANDBOX()){HST[t].q={left:12,dur:12};toast("Training the "+HNM[t]+" in the "+BT[t].name+" · demo: nothing was sent","ok");paintAll();return;}
  var agent=window.prompt("Train the "+HNM[t]+" in the "+BT[t].name+"\n\ncrew "+t+" init makes its fleet and its one member, then hires it. Which agent runs it?","claude");
  if(agent===null)return;agent=String(agent).trim();if(!agent)return;
  worldFetch("/api/world/train",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({fleet:t,role:t,agent:agent,size:"s"})})
    .then(function(r){return r.json().catch(function(){return {};}).then(function(a){
      if(!r.ok){toast("Train the "+HNM[t]+": "+(a.error||"HTTP "+r.status),"bad");return;}
      toast("Training the "+HNM[t]+" ("+agent+") · crew "+t+" init is queued","ok");pollTrain();paintAll();});})
    .catch(function(e){toast("Train the "+HNM[t]+": "+e.message,"bad");});}
/* the world's use of them: one building at a time under construction or coming down, driven by real time */
function consStart(B,p){consClear(B);B.cons={p:p||0,sv:0};B.fx=bldFxBuild(B.L.footprint,B.h,bldSeed(B.name),CONS_S);B.root.add(B.fx.g);if(B.Z)B.Z.rise=Math.max(.02,p);
  if(OPENB===B)OPENB=null;B.k=0;B.ka=-1;consApply(B);}
function consApply(B){if(B.ext)bldAnimBuild(B.ext,B.parts,B.cons.p,B.fx);else bldAnimBuild(null,[],B.cons.p,B.fx);}
function consDone(B){var Z=B.Z;consClear(B);if(Z){Z.rise=1;toast(Z.id+"'s building is finished · its crew moves in","ok");}
  else toast("The "+B.name+" is finished"+(HST[B.t].has?"":" · open it and train its "+HNM[B.t])+(B.t==="planner"?" · next: the Sentinel watch":B.t==="sentinel"?" · next: the Mechanic shop":" · next: the crew buildings"),"ok");
  wSave();wbPaint();paintAll();}
function consClear(B){bldFxDispose(B.fx);B.fx=null;B.cons=null;B.demo=null;bldAnimReset(B.ext,B.parts);if(B.lip)B.lip.material.opacity=.6;B.ka=-1;prePlan();}
function consCancel(B){if(!B.cons)return;var nm=B.name;consClear(B);unplaceB(B);if(WB.sel===B)WB.sel=null;wSave();wbPaint();toast("Stopped building "+nm+" · the site is clear","ok");}
function demoN(B){return B.Z?B.Z.members.length:HST[B.t].has?1:0;}
function demoAsk(B){var n=demoN(B);return n?"Demolish · discharge "+n+"?":"Demolish?";}
function demoStart(B){if(!SANDBOX()&&!B.gone){worldDemolish(B);return;}var n=demoN(B);
  if(B.Z){B.Z.members.forEach(function(u){if(u.state!=="silent")u.state="held";u.doing="discharged · its building is coming down";});log(B.Z,"floor","building demolished · "+n+" member"+(n===1?"":"s")+" discharged");}
  else if(HST[B.t].has||HST[B.t].q){var b=CHC[BT[B.t].chair].b();if(b&&b.root&&HST[B.t].has)floatAt(b.root,"discharged","#ff8a7a");HST[B.t].has=false;HST[B.t].q=null;}
  if(selB()===B)select("none");if(OPENB===B)OPENB=null;if(WB.sel===B)WB.sel=null;B.k=0;B.ka=-1;applyOpen(B);
  B.demo={p:0};B.fx=bldFxDemolish(B.L.footprint,B.h,bldSeed(B.name)+1,DEMO_S);B.root.add(B.fx.g);
  toast("Demolishing the "+(B.Z?B.Z.id+" building":B.name)+(n?" · "+n+" discharged":""),"warn");wSave();wbPaint();paintAll();}
function demoApply(B){var p=B.demo.p;bldAnimDemolish(B.ext,B.parts,p,B.fx);if(B.lip)B.lip.material.opacity=.6*(p<.86?1:Math.max(0,1-(p-.86)/.14));}
function demoDone(B){var nm=B.Z?B.Z.id+" building":B.name;consClear(B);unplaceB(B);wSave();wbPaint();paintAll();toast("The "+nm+" is gone","ok");if(B.Z)dropZone(B.Z);}
/* --- the tick: construction, demolition, host training, dust --- */
var CTU=0;
function consTick(dt){CTU+=dt;var ui=CTU>.25;if(ui)CTU=0;
  BLDS.forEach(function(B){
    if(B.cons){if(!window.__HOLD)B.cons.p=Math.min(1,B.cons.p+dt/CONS_S);if(B.Z)B.Z.rise=Math.max(.02,Math.min(.999,B.cons.p));consApply(B);
      if(ui&&WB.on){var r=document.querySelector('.wbi[data-wbk="'+(B.Z?"crew:"+B.Z.id:B.t)+'"]');if(r){var i=r.querySelector(".wbp i"),st=r.querySelector(".st");if(i)i.style.width=Math.round(B.cons.p*100)+"%";if(st)st.textContent="building "+Math.round(B.cons.p*100)+"%";}}
      if(B.cons.p>=1)consDone(B);}
    else if(B.demo){if(!window.__HOLD)B.demo.p=Math.min(1,B.demo.p+dt/DEMO_S);demoApply(B);if(B.demo.p>=1)demoDone(B);}});
  HTS.forEach(function(t){var h=HST[t],b=CHC[BT[t].chair].b();if(b&&b.root)b.root.visible=h.has;
    if(h.q){h.q.left-=dt;h.q.sv=(h.q.sv||0)+dt;if(h.q.left<=0){h.q=null;h.has=true;demoChair(t);if(b&&b.root){b.root.visible=true;floatAt(b.root,"+1 "+HNM[t],"#5fd6ff");}toast("The "+HNM[t]+" is on duty in the "+BT[t].name,"ok");paintAll();}
}});}
/* ---------------- stage 27: building status from the outside ---------------- */
var ST_GREY=new THREE.Color(0x6b7380);
/* closed: not staffed enough; open: staffed, nobody working; operating: someone working. null: under construction or being demolished */
function bState(B){if(!B.placed||B.cons||B.demo||!B.ext)return null;if(B.stF)return {s:B.stF,need:B.stF==="closed"?["(forced)"]:[]};
  if(B.Z&&B.Z.repoErr)return {s:"closed",need:[B.Z.repoErr]};
  if(B.Z){var ms=B.Z.members.filter(function(u){return u.state!=="training";}),need=["triage","builder","reviewer"].filter(function(r){return !ms.some(function(u){return u.role===r;});});
    if(need.length)return {s:"closed",need:need};return {s:ms.some(function(u){return u.state==="working";})?"operating":"open",need:[]};}
  var ch=BT[B.t].chair,who=ch==="lead"?"planner":ch;if(!HST[B.t].has)return {s:"closed",need:[who]};var st=CHC[ch].o().state;
return {s:st==="working"?"operating":"open",need:[]};}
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
/* ---------------- the world: buildings placed on the terrain ---------------- */
function extLoad(t){var f=BT[t].file+"_ext.glb";return EXTS[t]||(EXTS[t]=glbLoad(f).catch(function(e){console.error(e);return null;}));}
/* polygons: local footprint -> world, boxes, distances */
function bRot(r,p){var a=r*Math.PI/2,c=Math.cos(a),s=Math.sin(a);return [p[0]*c+p[1]*s,-p[0]*s+p[1]*c];}
function tPoly(P,x,z,r){return P.map(function(p){var q=bRot(r,p);return [x+q[0],z+q[1]];});}
function wPoly(B){return tPoly(B.L.footprint,B.x,B.z,B.r);}
function polyBox(P){var b=[1e9,-1e9,1e9,-1e9];P.forEach(function(p){b[0]=Math.min(b[0],p[0]);b[1]=Math.max(b[1],p[0]);b[2]=Math.min(b[2],p[1]);b[3]=Math.max(b[3],p[1]);});return b;}
function bBox(B){return polyBox(wPoly(B));}
function segX(a,b,c,d){function o(p,q,r){return (q[0]-p[0])*(r[1]-p[1])-(q[1]-p[1])*(r[0]-p[0]);}var d1=o(a,b,c),d2=o(a,b,d),d3=o(c,d,a),d4=o(c,d,b);return (d1>0)!==(d2>0)&&(d3>0)!==(d4>0);}
function polyDist(A,B){var i,j,m=1e9;for(i=0;i<A.length;i++)for(j=0;j<B.length;j++)if(segX(A[i],A[(i+1)%A.length],B[j],B[(j+1)%B.length]))return 0;
  if(pinPoly(A[0][0],A[0][1],B)||pinPoly(B[0][0],B[0][1],A))return 0;
  for(i=0;i<A.length;i++)for(j=0;j<B.length;j++){m=Math.min(m,segD(A[i][0],A[i][1],B[j],B[(j+1)%B.length]),segD(B[j][0],B[j][1],A[i],A[(i+1)%A.length]));}return m;}
function bAt(x,z){for(var i=BLDS.length-1;i>=0;i--){var B=BLDS[i];if(B.placed&&pinPoly(x,z,wPoly(B)))return B;}return null;}
/* the polygon pushed out by d (mitred: the footprints are orthogonal or a regular hexagon) */
function polyOff(P,d){var n=P.length,ar=0,i;for(i=0;i<n;i++){var a=P[i],b=P[(i+1)%n];ar+=a[0]*b[1]-b[0]*a[1];}var sg=ar>0?1:-1,out=[];
  for(i=0;i<n;i++){var p=P[(i+n-1)%n],c=P[i],q=P[(i+1)%n],e1=[c[0]-p[0],c[1]-p[1]],e2=[q[0]-c[0],q[1]-c[1]],l1=Math.hypot(e1[0],e1[1]),l2=Math.hypot(e2[0],e2[1]);
    var n1=[sg*e1[1]/l1,-sg*e1[0]/l1],n2=[sg*e2[1]/l2,-sg*e2[0]/l2],k=1+n1[0]*n2[0]+n1[1]*n2[1];out.push([c[0]+(n1[0]+n2[0])/k*d,c[1]+(n1[1]+n2[1])/k*d]);}return out;}
function shapeOf(P){var sh=new THREE.Shape();P.forEach(function(p,i){i?sh.lineTo(p[0],-p[1]):sh.moveTo(p[0],-p[1]);});return sh;}
/* a flat band round a footprint: the hover and selection glow, the ghost's outline */
function bandGeo(P,d0,d1){var sh=shapeOf(polyOff(P,d1)),h=new THREE.Path();polyOff(P,d0).forEach(function(p,i){i?h.lineTo(p[0],-p[1]):h.moveTo(p[0],-p[1]);});sh.holes.push(h);var g=new THREE.ShapeGeometry(sh);g.rotateX(-Math.PI/2);return g;}
function newB(t,L,Z,inner){
  var B={t:t,L:L,Z:Z||null,x:0,z:0,r:0,placed:false,k:0,ka:-1,root:new THREE.Group(),inner:inner||new THREE.Group(),parts:[],tints:[],shell:[],gl:0,h:8,ext:null};
  B.root.add(B.inner);B.inner.userData.B=B;B.span=Math.max(2*L.W,2*L.D)+.7;B.col=Z?hex(Z.color):BT[t].col;B.hex=Z?Z.color:BT[t].hex;B.name=Z?Z.id:BT[t].name;
  var ex=new THREE.ExtrudeGeometry(shapeOf(L.footprint),{depth:1,bevelEnabled:false});ex.rotateX(-Math.PI/2);
  B.pick=new THREE.Mesh(ex,new THREE.MeshBasicMaterial({visible:false}));B.pick.scale.y=B.h;B.pick.userData.pick={type:"bld",B:B};B.root.add(B.pick);PICK.push(B.pick);
  B.glow=new THREE.Mesh(bandGeo(L.footprint,.2,1.6),new THREE.MeshBasicMaterial({color:B.hex,transparent:true,opacity:0,depthWrite:false,blending:THREE.AdditiveBlending}));B.glow.position.y=.04;B.glow.renderOrder=2;B.glow.visible=false;B.root.add(B.glow);
  B.lip=new THREE.Mesh(bandGeo(L.footprint,.08,.42),new THREE.MeshBasicMaterial({color:B.hex,transparent:true,opacity:.6,depthWrite:false}));B.lip.position.y=.035;B.lip.renderOrder=1;B.root.add(B.lip);
  B.lab=document.createElement("div");B.lab.className="lab room bl";B.lab.style.color=B.col;$("labels").appendChild(B.lab);
  extLoad(t).then(function(G){if(G)extAttach(B,G);});BLDS.push(B);return B;}
/* the exterior: the gallery's tints; Roof, Upper, FacadeUpper lift and fade as the building opens */
function extAttach(B,G){if(B.ext)return;var e=G.scene.clone(true),hx=B.hex;
  e.traverse(function(o){if(!o.isMesh)return;o.castShadow=true;o.receiveShadow=true;o.material=[].concat(o.material).map(function(m){m=m.clone();
    if(m.name==="SignTint"){m.emissive=new THREE.Color(hx).lerp(new THREE.Color(0xffffff),.3);m.emissiveIntensity=1.5;B.tints.push([m,1.5]);}
    else if(m.name==="BandTint"){m.color.multiply(new THREE.Color(hx));m.emissive=new THREE.Color(hx);m.emissiveIntensity=.35;B.tints.push([m,.35]);}
    else if(m.name==="TrimLine"||m.name==="ExtTrim"){m.color=new THREE.Color(hx).lerp(new THREE.Color(0x30363e),.35);m.emissive=new THREE.Color(hx);m.emissiveIntensity=.55;B.tints.push([m,.55]);}
    else if(/Tint$/.test(m.name)){m.color=new THREE.Color(hx).multiplyScalar(.35);m.emissive=new THREE.Color(hx);m.emissiveIntensity=.8;B.tints.push([m,.8]);}
    else if(m.emissive&&!m.emissiveMap&&m.emissive.getHex()===0&&m.name!=="TrimLine"){m.emissive=new THREE.Color(hx);m.emissiveIntensity=0;B.shell.push(m);}
    return m;});if(o.material.length===1)o.material=o.material[0];});
  ["Roof","Upper","FacadeUpper","FacadeLower","Base"].forEach(function(n){var o=e.getObjectByName(n);if(!o)return;var ms=[];o.traverse(function(q){if(q.isMesh)[].concat(q.material).forEach(function(x){ms.push(x);});});B.parts.push({n:n,o:o,y:o.position.y,mats:ms});});
  B.root.add(e);B.ext=e;bldStatusMats(e);B.stDirty=true;var bb=new THREE.Box3().setFromObject(e);B.h=Math.max(3,bb.max.y-B.root.position.y);B.pick.scale.y=B.h;B.ka=-1;}
function applyOpen(B){bldAnimOpen(B.parts,B.k);B.inner.visible=B.k>0||!B.ext;}
function bOpen(B,t){return !!(B&&B.placed&&(B.k>t||!B.ext));}
function dOpen(d){return d.Z.placed&&bOpen(d.Z.B,.5);}
function selB(){if((SEL.kind==="zone"||SEL.kind==="seat"||SEL.kind==="droids")&&SEL.Z)return SEL.Z.B;if(SEL.kind==="lead")return HB.planner||null;if(SEL.kind==="hostb")return HB[SEL.t]||null;if(SEL.kind==="chair")return HB[CHT[SEL.chair]]||null;return null;}
var BCV=new THREE.Vector3();
function bldTick(dt){var sb=selB();if(OPENB&&!OPENB.placed)OPENB=null;
  BLDS.forEach(function(B){if(!B.placed)return;var tg=B===OPENB&&B===LOCK.B&&LOCK.ph!==1&&!B.cons&&!B.demo?1:0;
    if(B.k!==tg){B.k=tg>B.k?Math.min(tg,B.k+dt/.5):Math.max(tg,B.k-dt/.5);}
    if(Math.abs(B.k-B.ka)>.0005){B.ka=B.k;applyOpen(B);}
    var hv=B===HOVERB&&!PLACE,on=B===sb||B===OPENB||B===WB.sel,pu=.5+.5*Math.sin(acc*4);
    B.glow.visible=hv||on;if(B.glow.visible)B.glow.material.opacity=hv?.6+.3*pu:.45;
    var ti=hv?1.6+.4*pu:on?1.3:1;if(ti!==B.ti){B.ti=ti;B.stDirty=true;if(!B.sv)B.tints.forEach(function(e){e[0].emissiveIntensity=e[1]*ti;});}
    var gl=hv?.1+.06*pu:0;if(gl!==B.gl){B.gl=gl;B.shell.forEach(function(m){m.emissiveIntensity=gl;});}});}
/* the label over a closed building: its name and status */
function counts(ms){var c={working:0,idle:0,asleep:0,silent:0,held:0,training:0};ms.forEach(function(u){c[u.state]=(c[u.state]||0)+1;});return c;}
var BLV=new THREE.Vector3();
function bShort(B){if(B.st==="closed")return "closed · needs "+B.need.join(" · ");if(B.Z){var c=counts(B.Z.members),ov=(B.Z.overflow||[]).length;return B.Z.members.length+"/"+B.Z.seats+" · "+c.working+" working"+(c.silent?" · "+c.silent+" silent":"")+(ov?" · +"+ov+" no seat":"");}if(!HST[B.t].has)return HST[B.t].q?"training · "+Math.ceil(HST[B.t].q.left)+" s":"empty";return BT[B.t].chair==="lead"?"planner · "+SWORD[LEAD.state]:BT[B.t].chair+" · "+SWORD[CHC[BT[B.t].chair].o().state];}
function bStatus(B){if(B.cons)return "under construction · "+Math.round(B.cons.p*100)+"% · "+Math.ceil((1-B.cons.p)*CONS_S)+" s";if(B.demo)return "being demolished";if(!B.Z&&!HST[B.t].has)return HST[B.t].q?"training its "+BT[B.t].chair.replace("lead","planner")+" · "+Math.ceil(HST[B.t].q.left)+" s":"empty · open it to train its "+BT[B.t].chair.replace("lead","planner");if(B.Z){var Z=B.Z,c=counts(Z.members);var ov=(Z.overflow||[]).length;return Z.repo+" · "+Z.members.length+"/"+Z.seats+" seats · "+c.working+" working"+(c.silent?" · "+c.silent+" silent":"")+(ov?" · "+ov+" past the ten seats, without a droid":"");}
  var o=CHC[BT[B.t].chair].o();return BT[B.t].who+" · "+SWORD[o.state];}
function bldLabels(){BLDS.forEach(function(B){var show=B.placed&&B.k<.55&&!PLACE&&!LOCK.B;if(show){BLV.set(B.x,B.h+1.2,B.z);BLV.project(cam);show=BLV.z<1&&Math.abs(BLV.x)<1.1&&(1-BLV.y)/2*innerHeight>78&&BLV.y>-1;}
  B.lab.classList.toggle("on",show);if(!show)return;var t=B.cons?'<b>'+esc(B.Z?B.Z.id:BT[B.t].name)+'</b><small>under construction · '+Math.round(B.cons.p*100)+'%</small><span class="prog"><i style="width:'+Math.round(B.cons.p*100)+'%"></i></span>':B.demo?'<b>'+esc(B.Z?B.Z.id:BT[B.t].name)+'</b><small>demolishing</small>':(B.st==="operating"?'<i class="opdot"></i>':'')+'<b>'+esc(B.Z?B.Z.id:BT[B.t].name)+'</b><small>'+esc(bShort(B))+'</small>';if(B.lab._t!==t){B.lab.innerHTML=t;B.lab._t=t;B.lab.classList.toggle("closed",B.st==="closed");}
  B.lab.style.left=((BLV.x+1)/2*innerWidth)+"px";B.lab.style.top=((1-BLV.y)/2*innerHeight)+"px";B.lab.style.opacity=String(Math.min(1,(.55-B.k)*6));});}
/* hover: the building's band glows, its trims brighten, a tooltip says what it is */
function bOfPick(p){if(!p)return null;if(p.type==="bld")return p.B;if((p.type==="zone"||p.type==="seat")&&p.Z.B)return p.Z.B;if(p.type==="droid")return p.d.Z.B;if(p.type==="chair")return HB[CHT[p.w]]||null;return null;}
function bHover(p,e){HOVERB=bOfPick(p);var t=$("btip");if(!t)return;
  /* no tooltip over the building that is open: its console says it all, and the tip would sit over the cutaway */
  if(p&&p.type==="bld"&&!(p.B===OPENB||p.B===selB()||p.B===LOCK.B)){var B=p.B;t.innerHTML='<b style="color:'+B.col+'">'+esc(B.Z?B.Z.id:BT[B.t].name)+'</b>'+(B.st==="closed"?'<span class="stc">CLOSED · needs '+esc(B.need.join(" · "))+'</span>':B.st==="operating"?'<span class="sto">● operating</span>':B.st==="open"?'<span class="stn">open · nobody working</span>':'')+'<span>'+esc(bStatus(B))+'</span><small>'+(B.cons?"opens when it is finished":B.demo?"coming down":WB.on?"click to open · Move or Demolish in the builder":B.k>.9&&(B===selB()||B===OPENB)?"open":"click to open it")+'</small>';
    t.style.display="block";t.style.left=Math.min(innerWidth-260,e.clientX+16)+"px";t.style.top=(e.clientY+14)+"px";}else t.style.display="none";}
/* a click on a building opens it and frames it to fit */
function bDims(B){var b=bBox(B);return [(b[0]+b[1])/2,(b[2]+b[3])/2,b[1]-b[0],b[3]-b[2]];}
function frameB(B){if(!B||!B.placed)return;var d=bDims(B);OPENB=B;frameBox(d[0],d[1],d[2],d[3]);}
function openBld(B){if(!B||!B.placed)return;tipOff();if(B.cons||B.demo){toast(B.name+(B.cons?" is still being built · "+Math.round(B.cons.p*100)+"%":" is being demolished"),"warn");return;}if(WB.on){WB.sel=B;wbPaint();}
  if(B.Z)select("zone",B.Z);else select("hostb",B.t);frameB(B);}
/* the extent of the world: every placed building */
function worldBox(){var b=null;BLDS.forEach(function(B){if(!B.placed)return;var q=bBox(B);b=b?[Math.min(b[0],q[0]),Math.max(b[1],q[1]),Math.min(b[2],q[2]),Math.max(b[3],q[3])]:q;});return b||[-36,36,-30,30];}
function homeView(now){tipOff();if(LOCK.B)LOCK.home=true;var b=worldBox();frameBox((b[0]+b[1])/2,(b[2]+b[3])/2,b[1]-b[0]+6,b[3]-b[2]+6);OPENB=null;if(now){CAM.target.copy(CAM.goal);CAM.goal=null;}}
function wRefresh(){wDeco();planetClear();var b=worldBox(),cx=(b[0]+b[1])/2,cz=(b[2]+b[3])/2,r=Math.hypot(b[1]-b[0],b[3]-b[2])/2+8;
  sun.target.position.set(cx,0,cz);sun.position.set(cx+22,46,cz+18);scene.add(sun.target);var sc=sun.shadow.camera;sc.left=-r;sc.right=r;sc.top=r;sc.bottom=-r;sc.far=260;sc.updateProjectionMatrix();
  BRIDGE.x=HB.planner&&HB.planner.placed?HB.planner.x:0;BRIDGE.z=HB.planner&&HB.planner.placed?HB.planner.z:0;}
/* a crew room's group becomes its building's interior */
function bldZone(Z,g){var B=newB("crew",LAYOUT,Z,g);Z.B=B;Z.placed=false;}
/* a host building: its kit and its droid, made the first time it is placed */
function hostEnsure(t){if(HB[t])return HB[t];var B=newB(t,HL[t]);HB[t]=B;
  if(t==="planner"){buildBridge();return B;}
  glbLoad(BT[t].file+".glb").then(function(K){var k=K.scene,hx=BT[t].hex;
    k.traverse(function(o){if(!o.isMesh)return;o.castShadow=true;o.receiveShadow=true;o.material=[].concat(o.material).map(function(m){if(!/Tint$/.test(m.name))return m;m=m.clone();m.color=new THREE.Color(hx).multiplyScalar(.35);m.emissive=new THREE.Color(hx);m.emissiveIntensity=.45;return m;});if(o.material.length===1)o.material=o.material[0];});
    if(t==="sentinel")instMats(k);B.inner.add(k);B.kit=k;}).catch(function(e){console.error(e);});
  chLoad(B.inner,t);return B;}
function placeB(B,x,z,r){B.x=x;B.z=z;B.r=((r%4)+4)%4;B.root.position.set(x,0,z);B.root.rotation.y=B.r*Math.PI/2;B.root.updateMatrixWorld(true);
  if(!B.placed){scene.add(B.root);B.placed=true;B.k=0;B.ka=-1;}if(B.Z){B.Z.x=x;B.Z.z=z;B.Z.placed=true;}if(B.t==="planner"&&LD&&LD.cigFree)cigHome();wRefresh();}
function unplaceB(B){if(!B.placed)return;scene.remove(B.root);B.placed=false;B.lab.classList.remove("on");if(B.Z)B.Z.placed=false;if(B.t==="planner"&&LD&&LD.cigFree)cigHome();
  if(OPENB===B)OPENB=null;if(HOVERB===B)HOVERB=null;if(selB()===B)select("none");wRefresh();}
