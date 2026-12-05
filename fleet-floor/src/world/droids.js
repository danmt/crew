/* droids.js: a crew member as a droid. Its body is chosen by its role only (builder, reviewer, triage), never by
   its vendor; its slot colour shows on its name label, floor ring and cubicle wash, never on the body. Then how a
   droid moves about its room: lanes, bays, pods, steering round the others, where a silent one falls. */
var DROIDS=[];
var GLBP=0;
/* a model: one .glb from assets/ (meshopt-compressed, textures beside it as .webp). The bytes come from the
   asset cache (assets.js), so a model loads once per visit and from Cache Storage on the next one. */
function glbLoad(url){GLBP++;var pr=new Promise(function(ok,fail){var l=new THREE.GLTFLoader();l.load(url,ok,undefined,fail);});
  pr.then(function(){GLBP--;},function(){GLBP--;});return pr;}
function loadCrew(){
  var keys=Object.keys(ROLES);
  Promise.all(keys.map(function(k){return glbLoad(ROLES[k].file);}).concat([glbLoad("assets/workbench.glb"),glbLoad("assets/crew_room.glb")])).then(function(gs){
    ROOMKIT=gs.pop();BENCH=gs.pop();ZONES.forEach(fitRoom);ROLEM={};keys.forEach(function(k,i){ROLEM[k]=gs[i];});
    ZONES.forEach(function(Z){Z.stations.forEach(fitBench);});
    DROIDS.forEach(swapBody);paintAll();
  }).catch(function(e){console.error(e);toast("The droid models did not load: the placeholders stay","bad");});}
/* the placeholder until the role models arrive: neutral, the same for every vendor */
function makeBody(){
  var g=new THREE.Group(),vc=0x8aa0b8;
  var metal=mat(0x5d6d84,{m:.65,r:.38}),dark=mat(0x1d2633,{m:.5,r:.55}),accent=mat(vc,{m:.3,r:.5,e:vc,ei:.25});
  var visor=new THREE.MeshStandardMaterial({color:0x0a0a0a,emissive:vc,emissiveIntensity:1.8});
  var parts={};
  function leg(x){var p=new THREE.Group();p.position.set(x,.46,0);var l=box(.15,.44,.17,dark);l.position.y=-.22;p.add(l);var f=box(.19,.07,.26,metal);f.position.set(0,-.43,.04);p.add(f);g.add(p);return p;}
  parts.lL=leg(-.13);parts.lR=leg(.13);
  var body=new THREE.Mesh(new THREE.CapsuleGeometry(.27,.28,4,12),metal);body.position.y=.82;body.castShadow=true;g.add(body);
  var chest=box(.3,.16,.06,accent);chest.position.set(0,.86,.25);g.add(chest);
  var head=new THREE.Group();head.position.y=1.22;g.add(head);parts.head=head;
  head.add(box(.42,.3,.36,dark));
  var v=box(.34,.08,.03,visor);v.position.set(0,.02,.19);head.add(v);parts.visor=visor;
  var an=box(.025,.22,.025,metal);an.position.set(.12,.26,0);head.add(an);
  var tip=new THREE.Mesh(new THREE.SphereGeometry(.04,10,8),new THREE.MeshBasicMaterial({color:vc}));tip.position.set(.12,.39,0);head.add(tip);
  function armf(x){var p=new THREE.Group();p.position.set(x,1.02,0);var a=box(.1,.4,.11,metal);a.position.y=-.2;p.add(a);var hnd=box(.12,.1,.12,accent);hnd.position.y=-.43;p.add(hnd);g.add(p);return p;}
  parts.aL=armf(-.37);parts.aR=armf(.37);
  g.userData.parts=parts;return g;
}
function addDroid(Z,u,spawn,st){
  var root=new THREE.Group();Z.group.add(root);
  st=st||pickSeat(Z,u.role);if(st){st.used=u;st.reserved=false;}
  Z.stations.forEach(syncSeat);
  var d={u:u,Z:Z,root:root,st:st,t:Math.random()*10,goal:null,wait:Math.random()*3};
  d.body=makeBody();root.add(d.body);
  var bp=u.role==="builder",proxy=new THREE.Mesh(bp?new THREE.CylinderGeometry(1.05,1.05,1.0,14):new THREE.CylinderGeometry(.5,.5,2.0,10),new THREE.MeshBasicMaterial({visible:false}));proxy.position.y=bp?.5:1.0;proxy.userData.pick={type:"droid",d:d};root.add(proxy);PICK.push(proxy);
  d.ring=new THREE.Mesh(new THREE.RingGeometry(.55,.66,40),new THREE.MeshBasicMaterial({color:0xf7bd4e,transparent:true,opacity:.95,depthWrite:false}));d.ring.rotation.x=-Math.PI/2;d.ring.position.y=.23;d.ring.visible=false;root.add(d.ring);
  d.alarm=new THREE.Mesh(new THREE.RingGeometry(.5,.62,40),new THREE.MeshBasicMaterial({color:0xff5147,transparent:true,opacity:.8,depthWrite:false}));d.alarm.rotation.x=-Math.PI/2;d.alarm.position.y=.22;d.alarm.visible=false;root.add(d.alarm);
  if(spawn){root.position.set(LAYOUT.doorX,.2,LAYOUT.doorZ-2.6);spawnFx(Z,root.position.clone());}
  else if(u.state==="working"&&st){var e0=(ROLEM?ROLES[u.role].edge+(ROLES[u.role].approach||0):.95);root.position.set(st.bench[0]+st.n[0]*e0,.2,st.bench[1]+st.n[1]*e0);root.rotation.y=Math.atan2(-st.n[0],-st.n[1]);}
  else if(u.state==="asleep"&&st){root.position.set(st.pod[0],.2,st.pod[1]);root.rotation.y=st.podFace;}
  else{var az=LAYOUT.aisleZ[Math.floor(Math.random()*LAYOUT.aisleZ.length)];root.position.set(rnd(-6,6),.2,az);}
  d.label=document.createElement("div");d.label.className="lab";$("labels").appendChild(d.label);
  d.say=document.createElement("div");d.say.className="lab say";$("labels").appendChild(d.say);
  if(ROLEM)swapBody(d);
  /* a droid made after the loader (a building finished, a member hired) warms its shaders too, so selecting it compiles nothing */
  DROIDS.push(d);if(typeof prePlan==="function")prePlan();return d;
}
var FX=[];
function spawnFx(Z,p){var r=new THREE.Mesh(new THREE.RingGeometry(.2,.35,40),new THREE.MeshBasicMaterial({color:Z.color,transparent:true,depthWrite:false,side:THREE.DoubleSide}));
  r.rotation.x=-Math.PI/2;r.position.copy(p);r.position.y=.25;Z.group.add(r);FX.push({m:r,t:0,dur:1.2,Z:Z});
  var col=new THREE.Mesh(new THREE.CylinderGeometry(.6,.6,3,24,1,true),new THREE.MeshBasicMaterial({color:Z.color,transparent:true,opacity:.35,depthWrite:false,side:THREE.DoubleSide}));
  col.position.copy(p);col.position.y=1.6;Z.group.add(col);FX.push({m:col,t:0,dur:1.2,Z:Z,col:true});}
function pickClip(d,re){if(!d.actions)return null;for(var k in d.actions)if(re.test(k))return d.actions[k];return null;}
function glowMats(col){
  function mk(side,grow,op){var m=new THREE.MeshBasicMaterial({color:col,transparent:true,opacity:op,blending:THREE.AdditiveBlending,depthWrite:false,side:side});
    m.onBeforeCompile=function(sh){sh.vertexShader=sh.vertexShader.replace("#include <skinning_vertex>","#include <skinning_vertex>\n#ifdef USE_SKINNING\ntransformed+=normalize(objectNormal)*"+grow.toFixed(4)+";\n#else\ntransformed+=normalize(normal)*"+grow.toFixed(4)+";\n#endif");};
    m.customProgramCacheKey=function(){return "glow"+grow;};return m;}
  return [mk(THREE.BackSide,.035,.55),mk(THREE.FrontSide,.004,.22)];}
function setGlow(d,on){
  if(!on&&!d.glow)return;
  if(!d.glow){var ms=glowMats(slotHex(d.st)),list=[];d.glow=list;
    d.body.traverse(function(o){if(!o.isMesh||o.userData.glow)return;list.push(o);});
    d.glow=[];list.forEach(function(o){ms.forEach(function(gm){var g;
      if(o.isSkinnedMesh){g=new THREE.SkinnedMesh(o.geometry,gm);g.bind(o.skeleton,o.bindMatrix);g.position.copy(o.position);g.quaternion.copy(o.quaternion);g.scale.copy(o.scale);o.parent.add(g);}
      else{g=new THREE.Mesh(o.geometry,gm);o.add(g);}
      g.userData.glow=true;g.frustumCulled=false;g.renderOrder=5;d.glow.push(g);});});}
  if(d.glowOn===on)return;d.glowOn=on;d.glow.forEach(function(g){g.visible=on;});}
function roleBody(d){
  var M=ROLEM[d.u.role]||ROLEM.reviewer,c=THREE.SkeletonUtils.clone(M.scene),sc=slotHex(d.st),g=new THREE.Group(),EM=[];
  c.traverse(function(o){if(!o.isMesh)return;o.castShadow=true;o.receiveShadow=true;o.frustumCulled=false;
    o.material=[].concat(o.material).map(function(m){var em=m.emissiveMap||m.emissive&&m.emissive.getHex();if(!m.userData.slotTint&&!em)return m;m=m.clone();if(m.userData.slotTint)m.emissive.set(0xffd2a0);EM.push([m,m.emissiveIntensity]);return m;});if(o.material.length===1)o.material=o.material[0];});
  d.em=EM;d.emk=1;g.add(c);d.root.remove(d.body);d.body=g;d.root.add(g);d.glow=null;d.glowOn=false;d.mixer=new THREE.AnimationMixer(c);d.actions={};d.cur=null;d.ph="floor";
  M.animations.forEach(function(cl){d.actions[cl.name]=d.mixer.clipAction(cl);});
  ["Death","ClimbUp","ClimbDown"].forEach(function(n){var a=d.actions[n];if(a){a.setLoop(THREE.LoopOnce);a.clampWhenFinished=true;}});}
function swapBody(d){if(ROLEM)roleBody(d);}
var CLIPOF={run:"Run",walk:"Walk",work:"Working",idle:"Idle",death:"Death",climbup:"ClimbUp",climbdown:"ClimbDown",sleep:"Sleep"};
function playClip(d,want,fade){
  if(!d.mixer)return;
  if(d.actions[CLIPOF[want]]){var b=d.actions[CLIPOF[want]];if(b===d.cur)return;b.reset();if(fade===0){if(d.cur)d.cur.stop();b.play();}else{b.fadeIn(fade||.25).play();if(d.cur)d.cur.fadeOut(fade||.25);}d.cur=b;return;}
  var a=want==="walk"?pickClip(d,/walk|run|move/):want==="work"?(pickClip(d,/work|type|interact|use/)||pickClip(d,/idle/)):pickClip(d,/idle|stand/);
  if(!a)a=d.actions[Object.keys(d.actions)[0]];
  if(a===d.cur)return;a.reset().fadeIn(.25).play();if(d.cur)d.cur.fadeOut(.25);d.cur=a;
}
/* ---------------- simulation ---------------- */
var tmp=new THREE.Vector3();
function rnd(a,b){return a+Math.random()*(b-a);}
/* --- moving about a room: bays are entered and left straight from the aisle; droids steer round each other */
function droidR(d){return d.u.role==="builder"&&ROLEM?1.25:.42;}  /* the builder counts its legs: 2.6 m across */
function inBay(x,z){return cubeAt(x,z)!==0;}
var POD_X=5.4;
function podAt(st){return st.pod;}
function laneX(d){return 3.4-droidR(d)-.02;}
function frontZ(d){return 8.0+droidR(d)+.1;}
function sgn(v){return v>0?1:-1;}
function route(p,g,d){return g;}   /* superseded by navPlan */
/* may this droid stand here? the lane, the open front, or the row of its own cubicle */
function legalX(d,x,z){return x;}
function steer(d,vx,vz){
  d.follow=0;
  var p=d.root.position,me=droidR(d),slow=1,ox,oz,q,rr,ah,cr,w;
  DROIDS.forEach(function(o){if(o===d||o.Z!==d.Z)return;var oc=bodyC(o);ox=oc[0]-p.x;oz=oc[1]-p.z;q=Math.hypot(ox,oz);rr=pairR(d,[0,0,me],o,oc);
    if(q<1e-4||q>rr+1.4)return;ah=(ox*vx+oz*vz)/q;if(ah<.15)return;
    cr=vx*oz-vz*ox;w=(rr+1.4-q)/1.4*ah;var s=cr>0?1:-1;vx+=vz*s*w*1.2;vz+=-vx*s*w*1.2;
    if(q<rr+.15&&ah>.7){slow=Math.min(slow,.3);if(o.mv&&o.dir&&o.dir[0]*vx+o.dir[1]*vz>.3)d.follow=1;}});
  (d.Z.obs||[]).forEach(function(c){ox=c[0]-p.x;oz=c[1]-p.z;q=Math.hypot(ox,oz);rr=me+c[2];if(q>rr+1.2||q<1e-4)return;ah=(ox*vx+oz*vz)/q;if(ah<.15)return;
    cr=vx*oz-vz*ox;w=(rr+1.2-q)/1.2*ah;var s=cr>0?1:-1;vx+=vz*s*w*1.2;vz+=-vx*s*w*1.2;});
  var n=Math.hypot(vx,vz)||1;return [vx/n,vz/n,slow];}
/* where a droid's body is for collisions: a fallen humanoid lies ahead of its feet */
function bodyC(d){var p=d.root.position;if(d.u.state==="silent"&&d.deathReady&&d.u.role!=="builder"){var y=d.root.rotation.y;return [p.x+Math.sin(y)*.95,p.z+Math.cos(y)*.95,.95];}return [p.x,p.z,droidR(d)];}
/* the facing closest to the current one with 2.2 m of free floor ahead: inside the walls, clear of other cubicles, benches, props and droids */
/* where and how a silent droid falls: the nearest spot (it may stumble up to 2 m) and facing whose body still leaves
   a builder a way through every corridor. Cells a builder fits in are flood-filled with and without the body; a spot is
   good if the body cuts nothing off but the floor it lies on. A way through must be three grid cells wide (a builder plus 0.1 m,
   with 0.5-0.75 m to spare), so no squeeze through a strip of the 25 cm grid counts. Its own cubicle doesn't count: no one else needs it */
function deathPlan(d){
  var N=navFor(d.Z),nx=N.nx,nz=N.nz,W=LAYOUT.W,D=LAYOUT.D,p=d.root.position,y0=d.root.rotation.y,own=d.st?d.st.cube:-99,
      hum=d.u.role!=="builder"&&!!ROLEM,rB=1.25+.1,me=droidR(d),n=nx*nz,i,j,k;
  var base=new Uint8Array(n),fm=new Uint8Array(n),others=DROIDS.filter(function(o){return o!==d&&o.Z===d.Z&&o.u.state==="silent";}).map(bodyC);
  for(k=0;k<n;k++){if(N.clr[k]<rB||N.cube[k]===own&&own>0)continue;var x=-W+(k%nx+.5)*NAVC,z=-D+(Math.floor(k/nx)+.5)*NAVC,ok=true;
    for(i=0;i<others.length;i++)if(Math.hypot(x-others[i][0],z-others[i][1])<others[i][2]+1.35)ok=false;if(ok)base[k]=1;}
  /* a 3x3 block of passable cells, the body's footprint (fm) taken out */
  function good(c){var ci=c%nx;if(ci>nx-3||c+2*nx+2>=n)return false;for(var a=0;a<3;a++)for(var b=0;b<3;b++){var e=c+a*nx+b;if(!base[e]||fm[e])return false;}return true;}
  var lab=new Int32Array(n),stack=new Int32Array(n);
  function flood(){lab.fill(0);var best=0,cells=0;
    for(var s0=0;s0<n;s0++){if(lab[s0]||!good(s0))continue;var sp=0,cnt=0;stack[sp++]=s0;lab[s0]=1;
      while(sp){var c=stack[--sp],ci=c%nx;cnt++;
        var nb=[ci>0?c-1:-1,ci<nx-1?c+1:-1,c-nx,c+nx];
        for(var q=0;q<4;q++){var m=nb[q];if(m<0||m>=n||lab[m]||!good(m))continue;lab[m]=1;stack[sp++]=m;}}
      cells+=cnt;if(cnt>best)best=cnt;}
    return [best,cells];}
  var F0=flood(),B0=F0[0],C0=F0[1];
  /* floor cut off from the main floor by a body here, beyond the floor the body itself takes */
  function cut(cx,cz,cr){var rr=cr+1.25+.1,i0=Math.max(0,Math.floor((cx-rr+W)/NAVC)),i1=Math.min(nx-1,Math.floor((cx+rr+W)/NAVC)),j0=Math.max(0,Math.floor((cz-rr+D)/NAVC)),j1=Math.min(nz-1,Math.floor((cz+rr+D)/NAVC)),ii,jj;
    for(jj=j0;jj<=j1;jj++)for(ii=i0;ii<=i1;ii++)if(Math.hypot(-W+(ii+.5)*NAVC-cx,-D+(jj+.5)*NAVC-cz)<rr)fm[jj*nx+ii]=1;
    var f=flood();for(jj=j0;jj<=j1;jj++)for(ii=i0;ii<=i1;ii++)fm[jj*nx+ii]=0;
    return (B0-f[0])-(C0-f[1]);}
  function rayOk(x0,z0,a){for(var t=.45;t<=2.2;t+=.25){var x=x0+Math.sin(a)*t,z=z0+Math.cos(a)*t,c=navCell(N,x,z);
      if(c<0||N.clr[c]<.35||N.cube[c]!==0&&N.cube[c]!==own)return false;
      for(var q=0;q<DROIDS.length;q++){var o=DROIDS[q];if(o!==d&&o.Z===d.Z){var b=bodyC(o);if(Math.hypot(x-b[0],z-b[1])<b[2]+.3)return false;}}}
    return true;}
  function stepOk(x,z){  /* can it stumble here in a straight line: open floor, not into someone else's cubicle */
    var L=Math.hypot(x-p.x,z-p.z),m=Math.max(1,Math.ceil(L/.12));
    for(var t=1;t<=m;t++){var xx=p.x+(x-p.x)*t/m,zz=p.z+(z-p.z)*t/m,c=navCell(N,xx,zz);if(c<0||N.clr[c]<me-.02||N.cube[c]!==0&&N.cube[c]!==own)return false;}
    for(var q=0;q<DROIDS.length;q++){var o=DROIDS[q];if(o!==d&&o.Z===d.Z&&anchored(o)){var b=bodyC(o);if(Math.hypot(x-b[0],z-b[1])<b[2]+me)return false;}}
    return true;}
  var cand=[];
  [0,.5,1,1.5,2].forEach(function(rad){var nd=rad?16:1;for(var q=0;q<nd;q++){var t=q/nd*Math.PI*2,x=p.x+Math.sin(t)*rad,z=p.z+Math.cos(t)*rad;
    if(rad&&!stepOk(x,z))continue;
    if(!hum){cand.push([x,z,y0,rad*2]);continue;}
    for(var a=0;a<24;a++){var ang=y0+Math.ceil(a/2)*(a%2?1:-1)*Math.PI/12;cand.push([x,z,ang,rad*2+Math.ceil(a/2)*.04]);}}});
  cand.sort(function(a,b){return a[3]-b[3];});
  var best=null,bc=1e9,tries=0;
  for(i=0;i<cand.length&&tries<2000;i++){var c0=cand[i];if(hum&&!rayOk(c0[0],c0[1],c0[2]))continue;
    if(best&&c0[3]>=bc)break;
    tries++;var bx=hum?c0[0]+Math.sin(c0[2])*.95:c0[0],bz=hum?c0[1]+Math.cos(c0[2])*.95:c0[1],ct=cut(bx,bz,hum?.95:1.25);
    var sc=c0[3]+(ct>6?100+ct*.01:0);if(sc<bc){bc=sc;best=c0;}
    if(ct<=6)break;}
  if(!best)return [p.x,p.z,deathFacing(d)];
  return [best[0],best[1],best[2]];}
function deathFacing(d){
  /* the facing closest to the current one with 2.2 m of open floor ahead: no walls, no one else's cubicle, no props or droids */
  var N=navFor(d.Z),p=d.root.position,y0=d.root.rotation.y,own=d.st?d.st.cube:-99,k,a,t,x,z,ok;
  for(k=0;k<24;k++){a=y0+Math.ceil(k/2)*(k%2?1:-1)*Math.PI/12;ok=true;
    for(t=.45;t<=2.2&&ok;t+=.25){x=p.x+Math.sin(a)*t;z=p.z+Math.cos(a)*t;var c=navCell(N,x,z);
      if(c<0||N.clr[c]<.35)ok=false;else if(N.cube[c]!==0&&N.cube[c]!==own)ok=false;
      if(ok)DROIDS.forEach(function(o){if(o!==d&&o.Z===d.Z){var b=bodyC(o);if(Math.hypot(x-b[0],z-b[1])<b[2]+.3)ok=false;}});}
    if(ok)return a;}
  return y0;}
/* idle activities: spots a droid reserves, walks to, faces and stays at a while */
function roomSpots(Z){
  if(Z.spots)return Z.spots;var holo=Z.variant&&Z.variant.mid==="A";
  return Z.spots=LAYOUT.spots.filter(function(q){return q[0]!=="holo"||holo;}).map(function(q){return {kind:q[0],x:q[1],z:q[2],face:q[3],clip:q[4],w:q[5],t:q[6],by:null};});}
function releaseSpot(d){if(d.spot){if(d.spot.by===d)d.spot.by=null;if(d.spot.mate)d.spot.mate.watchBy=null;}d.spot=null;d.acting=false;}
function fitsAt(d,x,z){var N=navFor(d.Z),k=navCell(N,x,z);return k>=0&&N.clr[k]>=droidR(d)-.08;}
function pickSpot(d){
  var Z=d.Z,role=d.u.role in {triage:1,reviewer:1,builder:1}?d.u.role:"reviewer",c=[],tot=0;
  var deskBusy=Z.stations[0]&&Z.stations[0].used&&Z.stations[0].used.state!=="asleep"&&Z.stations[0].used.state!=="silent";
  roomSpots(Z).forEach(function(sp){if(sp.by||sp===d.avoid||!fitsAt(d,sp.x,sp.z)||(sp.kind==="desk"&&!deskBusy))return;var w=sp.w[role]||0;if(w>0){c.push([sp,w]);tot+=w;}});
  /* look in on a working teammate from the aisle, just outside its cubicle's opening (never inside it): reviewers watch builders, triage hands work over */
  DROIDS.forEach(function(o){if(o===d||o.Z!==Z||o.u.state!=="working"||!o.st||o.st.kind!=="cube"||o.watchBy)return;
    var w=role==="reviewer"?(o.u.role==="builder"?5:2):role==="triage"?4:1,x=o.st.cx-.6,z=LAYOUT.cubes[o.st.cube-1][3]+LAYOUT.kerb+(d.u.role==="builder"?1.45:.75),wk=o.st.bench;
    c.push([{kind:"watch",x:x,z:z,face:Math.atan2(wk[0]+1-x,wk[1]-z),clip:"idle",t:[5,9],mate:o},w]);tot+=w;});
  /* or wait at its own desk */
  if(d.st&&d.avoid!=="own"){var e=ROLEM?ROLES[role].edge+(ROLES[role].approach||0):.95,w2=role==="builder"?5:role==="triage"?4:2;
    c.push([{kind:"own",x:d.st.bench[0]+d.st.n[0]*e,z:d.st.bench[1]+d.st.n[1]*e,face:Math.atan2(-d.st.n[0],-d.st.n[1]),clip:"idle",t:[6,12],own:true},w2]);tot+=w2;}
  if(!c.length)return null;
  var r=Math.random()*tot;for(var i=0;i<c.length;i++){r-=c[i][1];if(r<=0)break;}
  var sp=c[Math.min(i,c.length-1)][0];sp.by=d;if(sp.mate)sp.mate.watchBy=d;return sp;}
/* blocked by idle droids? ask them to move along */
function shoo(d,dir){var p=d.root.position;DROIDS.forEach(function(o){if(o===d||o.Z!==d.Z||o.u.state!=="idle")return;var q=o.root.position,dx=q.x-p.x,dz=q.z-p.z;
  if(Math.hypot(dx,dz)<droidR(d)+droidR(o)+.9&&dx*dir[0]+dz*dir[1]>0){o.avoid=o.spot&&o.spot.kind==="own"?"own":o.spot;releaseSpot(o);o.goal=null;o.wait=0;}});}
function anchored(d){var u=d.u;return (d.ph&&d.ph!=="floor")||u.state==="silent"||u.state==="held"||(d.atMark&&(u.state==="working"||u.state==="asleep"));}
var COLPEN=0;
/* until no pair overlaps: a walker pinned against a wall can only slide along the contact, which clears a few
   millimetres a pass, so a tight corner takes more passes than open floor (doc 07 B10: worst gap >= 1.00) */
function collide(){collidePasses();settleClear();}
function collidePasses(){for(var it=0;it<16;it++){COLPEN=0;collide1();if(it>=2&&COLPEN<.002)return;}
  /* still touching (two walkers in a corner, each sliding along the other): one straight pass, no slide, so no body
     ends a step inside another; the few centimetres it may take from a wall's margin the next step's walk gives back */
  for(it=0;it<12;it++){COLPEN=0;collide1(true);if(COLPEN<.002)return;}}
/* A step that cannot end clear is not taken (doc 07 B10). Where the walls leave no room to part (a builder, 2.5 m across,
   and anyone else side by side in an aisle one builder wide), pushing apart only fights the walls: the walker that
   yields goes back to where it last stood clear and waits, the builder last; if that is not enough, both go back.
   A droid that moved further than a step since (seated, arranged, respawned) is not sent back. */
function overlapPairs(){var o=[];for(var i=0;i<DROIDS.length;i++)for(var j=i+1;j<DROIDS.length;j++){var a=DROIDS[i],b=DROIDS[j];if(a.Z!==b.Z)continue;
  if(anchored(a)&&anchored(b))continue;var ca=bodyC(a),cb=bodyC(b);if(Math.hypot(cb[0]-ca[0],cb[1]-ca[1])<pairR(a,ca,b,cb)-.002)o.push([a,b]);}return o;}
function stepBack(d){if(anchored(d)||d.okx==null)return false;var p=d.root.position,m=Math.hypot(p.x-d.okx,p.z-d.okz);
  if(m<1e-6||m>.75)return false;p.x=d.okx;p.z=d.okz;return true;}
function settleClear(){for(var n=0;n<6;n++){var ov=overlapPairs();if(!ov.length)break;var moved=false;
    ov.forEach(function(pr){var y=pr[0].u.role==="builder"&&pr[1].u.role!=="builder"?pr[1]:pr[1].u.role==="builder"&&pr[0].u.role!=="builder"?pr[0]:pr[1];
      if(stepBack(y))moved=true;else if(stepBack(y===pr[0]?pr[1]:pr[0]))moved=true;});
    if(!moved)break;}
  DROIDS.forEach(function(d){var p=d.root.position;d.okx=p.x;d.okz=p.z;});}
function collide1(straight){
  for(var i=0;i<DROIDS.length;i++)for(var j=i+1;j<DROIDS.length;j++){
    var a=DROIDS[i],b=DROIDS[j];if(a.Z!==b.Z)continue;
    var pa=a.root.position,pb=b.root.position,ca=bodyC(a),cb=bodyC(b),dx=cb[0]-ca[0],dz=cb[1]-ca[1],q=Math.hypot(dx,dz),rr=pairR(a,ca,b,cb);
    if(q>=rr)continue;if(!(anchored(a)&&anchored(b))&&rr-q>COLPEN)COLPEN=rr-q;if(q<1e-4){dx=Math.random()-.5;dz=Math.random()-.5;q=Math.hypot(dx,dz);}
    var aa=anchored(a),ab=anchored(b);if(aa&&ab)continue;
    var ia=a.u.state==="idle",ib=b.u.state==="idle",fa=aa?0:ab?1:straight?.5:ia&&!ib?.85:ib&&!ia?.15:.5,fb=1-fa,pen=rr-q;dx/=q;dz/=q;
    /* one pinned against a wall can't take its share: the other moves */
    if(fa>0&&fb>0){if(!pushOk(a,pa.x-dx*pen*fa,pa.z-dz*pen*fa)){fa=0;fb=1;}else if(!pushOk(b,pb.x+dx*pen*fb,pb.z+dz*pen*fb)){fa=1;fb=0;}}
    /* the one giving way all alone can't go straight back (a wall, someone else's cubicle): it slides along the contact instead */
    var mv=fa===0?b:fb===0?a:null,sg=mv===b?1:-1;
    if(mv&&!straight){var mp=mv.root.position;if(!pushOk(mv,mp.x+sg*dx*pen,mp.z+sg*dz*pen)){var done=false;
      [[1,1],[1,-1],[0,1.5],[0,-1.5]].forEach(function(o){if(done)return;var x=mp.x+sg*(dx*o[0]-dz*o[1])*pen,z=mp.z+sg*(dz*o[0]+dx*o[1])*pen;if(pushOk(mv,x,z)){mp.x=x;mp.z=z;done=true;}});
      if(done)continue;}}
    pa.x-=dx*pen*fa;pa.z-=dz*pen*fa;pb.x+=dx*pen*fb;pb.z+=dz*pen*fb;}
  /* walls: push each droid's circle out of the wall rectangles */
  DROIDS.forEach(function(d){if(anchored(d))return;var p=d.root.position,r=droidR(d)-.08,N=navFor(d.Z);
    for(var k=0;k<N.rects.length;k++){var w=N.rects[k],cx=Math.max(w[0],Math.min(w[1],p.x)),cz=Math.max(w[2],Math.min(w[3],p.z)),dx=p.x-cx,dz=p.z-cz,q=Math.hypot(dx,dz);
      if(q>=r)continue;
      if(q<1e-4){var l=p.x-w[0],rt=w[1]-p.x,f=p.z-w[2],bk=w[3]-p.z,m=Math.min(l,rt,f,bk);if(m===l)p.x=w[0]-r;else if(m===rt)p.x=w[1]+r;else if(m===f)p.z=w[2]-r;else p.z=w[3]+r;}
      else{p.x=cx+dx/q*r;p.z=cz+dz/q*r;}}
    p.x=Math.max(-LAYOUT.W+r,Math.min(LAYOUT.W-r,p.x));p.z=Math.max(-LAYOUT.D+r,Math.min(LAYOUT.D-r,p.z));});}
var HALOTX=null;function haloTex(){if(HALOTX)return HALOTX;var c=document.createElement("canvas");c.width=c.height=128;var g=c.getContext("2d"),gr=g.createRadialGradient(64,64,0,64,64,64);
  gr.addColorStop(0,"rgba(255,255,255,.55)");gr.addColorStop(.55,"rgba(255,255,255,.28)");gr.addColorStop(.78,"rgba(255,255,255,.9)");gr.addColorStop(.86,"rgba(255,255,255,.35)");gr.addColorStop(1,"rgba(255,255,255,0)");
  g.fillStyle=gr;g.fillRect(0,0,128,128);HALOTX=new THREE.CanvasTexture(c);return HALOTX;}
function workHalo(d,on,dt){
  if(!d.halo){var R0=droidR(d)+.35;d.halo=new THREE.Mesh(new THREE.PlaneGeometry(R0*2,R0*2),new THREE.MeshBasicMaterial({map:haloTex(),color:slotHex(d.st),transparent:true,opacity:0,depthWrite:false,blending:THREE.AdditiveBlending}));
    d.halo.rotation.x=-Math.PI/2;d.halo.renderOrder=2;d.root.add(d.halo);d.hk=0;}
  var lv=on?1:d.u.state==="asleep"?.32:d.u.state==="silent"?.25:.45;d.hk+=(lv-d.hk)*Math.min(1,dt*3);d.halo.visible=d.ph!=="bench"||on;
  var p=on?.5+.5*Math.sin(d.t*3.2):.5;d.halo.material.opacity=d.hk*(.55+.35*p);var sc=1+(on?.06*p:0);d.halo.scale.set(sc,sc,1);
  if(d.ph==="floor"||!d.ph)d.fy=d.root.position.y;d.halo.position.y=(d.fy!=null?d.fy:d.root.position.y)-d.root.position.y+.02;}
var WASHTX=null;function washTex(){if(WASHTX)return WASHTX;var c=document.createElement("canvas");c.width=c.height=64;var g=c.getContext("2d");
  for(var y=0;y<64;y++)for(var x=0;x<64;x++){var ex=Math.min(x,63-x)/5,ez=Math.min(y,63-y)/5,a=Math.min(1,ex)*Math.min(1,ez);g.fillStyle="rgba(255,255,255,"+(a*(.8+.2*(1-y/63))).toFixed(3)+")";g.fillRect(x,y,1,1);}
  WASHTX=new THREE.CanvasTexture(c);return WASHTX;}
function seatLight(Z,dt){
  if(!Z.kit||!Z.stations)return;
  Z.stations.forEach(function(st){
    var d=null;for(var k=0;k<DROIDS.length;k++)if(DROIDS[k].st===st&&DROIDS[k].Z===Z){d=DROIDS[k];break;}
    var w=!!d&&d.u.state==="working",m=Z.seatMats[st.i];
    var tg=w?3.2+.5*Math.sin(acc*3.2+st.i):d?.22:0;m.emissiveIntensity+=(tg-m.emissiveIntensity)*Math.min(1,dt*2.5);
    if(!st.wash){var r=st.kind==="desk"?LAYOUT.deskZone:LAYOUT.cubes[st.cube-1];if(!r)return;
      st.wash=new THREE.Mesh(new THREE.PlaneGeometry(r[1]-r[0],r[3]-r[2]),new THREE.MeshBasicMaterial({map:washTex(),color:SLOTS[st.i][1],transparent:true,opacity:0,depthWrite:false}));
      st.wash.rotation.x=-Math.PI/2;st.wash.position.set((r[0]+r[1])/2,LAYOUT.F+.012,(r[2]+r[3])/2);st.wash.renderOrder=1;Z.kit.add(st.wash);st.wk=0;}
    st.wk+=((w?1:0)-st.wk)*Math.min(1,dt*2.5);st.wash.visible=st.wk>.01;st.wash.material.opacity=st.wk*(.5+.08*Math.sin(acc*3.2+st.i));});}
function prio(d){return d.u.state==='working'?2:d.u.state==='asleep'?1:0;}
function seatPts(d){var st=d.st;if(!st)return null;var RO=ROLEM?ROLES[d.u.role]:null,e=RO?RO.edge:.95,a=RO&&RO.approach&&d.actions&&d.actions.ClimbUp?RO.approach:0,b=st.bench,n=st.n;
  return {work:[b[0]+n[0]*e,b[1]+n[1]*e],app:[b[0]+n[0]*(e+a),b[1]+n[1]*(e+a)],face:Math.atan2(-n[0],-n[1]),climb:a>0};}
function turnTo(r,want,k){var dr=((want-r.rotation.y+Math.PI*3)%(Math.PI*2))-Math.PI;r.rotation.y+=dr*Math.min(1,k);return dr;}
function updateDroid(d,dt){if(!d.Z.placed)return;
  d.t+=dt;var u=d.u,r=d.root,goal=null,face=null,arrive=false,SP=seatPts(d);
  if(u.state==="silent"&&!(d.ph&&d.ph!=="floor")){
    d.stumble=false;
    if(!ROLEM)d.deathReady=true;
    else if(!d.deathReady){if(d.deathA==null){var dp=deathPlan(d);d.deathA=dp[2];d.deathP=[dp[0],dp[1]];}
      var sx=d.deathP[0]-r.position.x,sz=d.deathP[1]-r.position.z,sl=Math.hypot(sx,sz);
      if(sl>.03){var sv=Math.min(sl,.7*dt);r.position.x+=sx/sl*sv;r.position.z+=sz/sl*sv;turnTo(r,Math.atan2(sx,sz),dt*8);d.stumble=true;}   /* stumbles clear of the walkway */
      else if(u.role==="builder")d.deathReady=true;
      else if(Math.abs(turnTo(r,d.deathA,dt*7))<.05){r.rotation.y=d.deathA;d.deathReady=true;}}}
  else if(u.state!=="silent"){d.deathA=null;d.deathP=null;d.deathReady=false;d.stumble=false;}
  if(d.ph&&d.ph!=="floor"){benchPhase(d,dt,SP);return finishDroid(d,dt,false,true);}
  if(u.state!=="idle"&&d.spot)releaseSpot(d);
  if(u.state==="working"&&SP){goal=SP.app;face=SP.face;}
  else if(u.state==="asleep"&&d.st){goal=d.st.pod;face=d.st.podFace;}
  else if(u.state==="idle"){
    if(d.acting){var sp0=d.spot;d.actT-=dt;
      if(d.actT<=0||(sp0.mate&&sp0.mate.u.state!=="working")){d.avoid=sp0.kind==="own"?"own":sp0;releaseSpot(d);d.wait=rnd(.8,2.5);}
      else if(Math.hypot(r.position.x-sp0.x,r.position.z-sp0.z)>.6)d.acting=false;}
    if(!d.spot){d.wait-=dt;if(d.wait<=0){d.spot=pickSpot(d);d.acting=false;if(!d.spot)d.wait=2;}}
    if(d.spot){face=d.spot.face;goal=d.acting?null:[d.spot.x,d.spot.z];}}
  var moving=!!(u.state==="silent"&&d.stumble);
  if(d.acting){arrive=true;if(face!=null)turnTo(r,face,dt*6);}
  if(goal&&u.state!=="silent"&&u.state!=="held"){
    var gk=goal[0].toFixed(2)+","+goal[1].toFixed(2);
    if(d.gk!==gk){d.gk=gk;d.path=null;d.tries=0;d.stall=0;d.tk="";}
    var dG=Math.hypot(goal[0]-r.position.x,goal[1]-r.position.z);
    if(dG<=.08){arrive=true;d.path=null;if(u.state==="idle"&&d.spot){d.acting=true;d.avoid=null;d.actT=rnd(d.spot.t[0],d.spot.t[1]);}}
    else{
      if(!d.path)d.path=navPlan(d,goal)||[goal];
      var tg=d.path[0],dx=tg[0]-r.position.x,dz=tg[1]-r.position.z,dist=Math.hypot(dx,dz);
      while(d.path.length>1&&dist<.4){d.path.shift();tg=d.path[0];dx=tg[0]-r.position.x;dz=tg[1]-r.position.z;dist=Math.hypot(dx,dz);}
      /* stall watch: no progress toward the current waypoint for 1.6 s (following a moving droid doesn't count) */
      var tk=tg[0].toFixed(2)+","+tg[1].toFixed(2);if(d.tk!==tk){d.tk=tk;d.best=dist;d.stall=0;}
      if(dist<d.best-.1){d.best=dist;d.stall=0;}else if(!d.follow)d.stall+=dt;
      if(d.stall>1.6){d.stall=0;d.best=dist;d.tries++;
        if(u.state==="idle"&&d.tries>=2){d.avoid=d.spot&&d.spot.kind==="own"?"own":d.spot;releaseSpot(d);d.wait=rnd(.4,1.2);goal=null;}
        else{shoo(d,[dx/(dist||1),dz/(dist||1)]);
          /* face-off with another stalled droid: the less urgent one (idle < sleep < work) backs off and waits: aside, or straight
             back where the aisle has no side (one builder wide), whichever leaves the most floor */
          var me=prio(d),rival=null;DROIDS.forEach(function(o){if(o!==d&&o.Z===d.Z&&!anchored(o)&&o.stall>.4&&Math.hypot(o.root.position.x-r.position.x,o.root.position.z-r.position.z)<droidR(o)+droidR(d)+.8)rival=o;});
          if(rival&&(prio(rival)>me||prio(rival)===me&&DROIDS.indexOf(rival)<DROIDS.indexOf(d))){var bx=r.position.x-rival.root.position.x,bz=r.position.z-rival.root.position.z,bl=Math.hypot(bx,bz)||1;bx/=bl;bz/=bl;var best=null,bs=-1;[[-bz,bx],[bz,-bx],[bx*.71,bz*.71]].forEach(function(pp){var cx=pp[0]+bx*.35,cz=pp[1]+bz*.35,ok=0;for(var k=1;k<=6;k++)if(!wallHit(d,r.position.x+cx*k*.3,r.position.z+cz*k*.3))ok++;else break;if(ok>bs){bs=ok;best=[cx,cz];}});d.yieldT=1.6;d.yieldDir=best;}
          d.path=navPlan(d,goal,1)||[goal];d.tk="";}}
      if(d.yieldT>0){d.yieldT-=dt;d.stall=0;var yl=Math.hypot(d.yieldDir[0],d.yieldDir[1])||1;if(d.yieldT>.6){var ys=.8*dt,nx=r.position.x+d.yieldDir[0]/yl*ys,nz=r.position.z+d.yieldDir[1]/yl*ys;if(!wallHit(d,nx,nz)&&!offCube(d,nx,nz)){r.position.x=nx;r.position.z=nz;moving=true;}}if(d.yieldT<=0)d.path=null;}
      else if(goal&&dist>.02){d.run=u.state==="working"&&!!SP&&!(d.yieldT>0);var av=steer(d,dx/dist,dz/dist),spd=Math.min(dist,(u.role==="builder"?1.25:1.4)*(d.run?(d.actions&&d.actions.Run?(u.role==="builder"?2.2:3.0/1.4):2.2):1)*dt*av[2]);
        if(offCube(d,r.position.x+av[0]*spd,r.position.z+av[1]*spd)){av=[dx/dist,dz/dist,av[2]];if(!inForeign(d)&&offCube(d,r.position.x+av[0]*spd,r.position.z+av[1]*spd))spd=0;}   /* no swerving into someone else's cubicle; inside one, it follows its path out */
        r.position.x+=av[0]*spd;r.position.z+=av[1]*spd;moving=spd>1e-4;d.dir=[av[0],av[1]];turnTo(r,Math.atan2(av[0],av[1]),dt*8);}}
  }
  d.atMark=arrive;d.mv=moving;
  if(arrive&&face!=null&&(u.state==="working"||u.state==="asleep")){var dr=turnTo(r,face,dt*6);
    /* the builder: facing its bench on the approach mark, it climbs on. ClimbUp starts 0.8 m behind its root, so the root jumps to the work mark */
    if(SP&&SP.climb&&u.state==="working"&&Math.abs(dr)<.04){r.rotation.y=face;r.position.x=SP.work[0];r.position.z=SP.work[1];d.ph="up";playClip(d,"climbup",0);}}
  return finishDroid(d,dt,moving,arrive);
}
function benchPhase(d,dt,SP){
  var u=d.u,a=d.cur,done=a&&a.time>=a.getClip().duration-1e-3,frozen=u.state==="silent"||u.state==="held";
  d.mixer.timeScale=frozen?0:1;
  if(d.ph==="up"&&done)d.ph="bench";
  if(d.ph==="bench"){if(u.state==="working")playClip(d,"work",.2);else if(!frozen){d.ph="down";playClip(d,"climbdown",.2);}}
  else if(d.ph==="down"&&done){d.ph="floor";if(SP){d.root.position.x=SP.app[0];d.root.position.z=SP.app[1];}playClip(d,"idle",0);}
}
function podFx(d){
  var st=d.st;if(!st)return;
  if(!st.podfx){var col=new THREE.Color(SLOTS[st.i%10][1]),g=new THREE.Group(),mk=function(geo){return new THREE.Mesh(geo,new THREE.MeshBasicMaterial({color:col,transparent:true,opacity:0,blending:THREE.AdditiveBlending,depthWrite:false,side:THREE.DoubleSide}));};
    var ring=mk(new THREE.RingGeometry(.5,.98,48));ring.rotation.x=-Math.PI/2;ring.position.y=.255;
    var beam=mk(new THREE.CylinderGeometry(.18,.8,2.1,32,1,true));beam.position.y=1.27;
    g.add(ring,beam);g.position.set(st.pod[0],0,st.pod[1]);d.Z.group.add(g);st.podfx={g:g,ring:ring,beam:beam};}
  var on=d.u.state==="asleep"&&d.atMark&&Math.hypot(d.root.position.x-st.pod[0],d.root.position.z-st.pod[1])<.3,k=on?.5+.5*Math.sin(d.t*1.6):0;
  st.podfx.g.visible=on;if(on){st.podfx.ring.material.opacity=.3+.3*k;st.podfx.beam.material.opacity=.06+.06*k;}}
function finishDroid(d,dt,moving,arrive){
  if(!moving||arrive)d.run=false;
  podFx(d);
  var u=d.u,r=d.root,P=d.body.userData.parts||null,onBench=d.ph&&d.ph!=="floor";
  if(d.st&&d.st.mon)d.st.mon.material.emissiveIntensity=u.state==="working"&&(arrive||onBench)?.9+Math.sin(d.t*13)*.12+(Math.random()<.04?.6:0):.12;
  d.alarm.visible=u.state==="silent";if(d.alarm.visible){var s=1+((d.t*1.2)%1)*.8;d.alarm.scale.set(s,s,s);d.alarm.material.opacity=.9-((d.t*1.2)%1)*.8;}
  var sel=SEL.ds.indexOf(d)>=0,hl=HILITE===d;d.ring.visible=sel||hl;if(ROLEM)setGlow(d,d===HOVER||hl);
  if(d.ring.visible){d.ring.material.color.set(hl&&!sel?0x5fd6ff:SEL.ds.length>1?0x5fce9b:0xf7bd4e);var pul=hl?1+Math.sin(d.t*8)*.1:1;d.ring.scale.set(pul,pul,pul);}
  if(d.mixer){
    if(!onBench){var rn=d.run&&moving,fake=rn&&!(d.actions&&d.actions.Run);d.mixer.timeScale=u.state==="held"?0:fake?1.9:1;if(r.rotation.order!=="YXZ")r.rotation.order="YXZ";d.lean=(d.lean||0)+((fake?(u.role==="builder"?.05:.12):0)-(d.lean||0))*Math.min(1,dt*6);r.rotation.x=d.lean;
      if(u.state==="asleep"&&arrive&&!moving&&d.actions&&d.actions.Sleep)playClip(d,"sleep",.9);else playClip(d,u.state==="silent"&&!moving?(d.deathReady?"death":"idle"):moving?(d.run&&d.actions&&d.actions.Run?"run":"walk"):u.state==="idle"&&d.acting&&d.spot&&d.spot.clip==="work"&&u.role!=="builder"?"work":u.state==="working"&&arrive&&!(ROLEM&&ROLES[u.role].approach)?"work":"idle");}
    var wk=u.state==="working"&&(arrive||onBench)&&!moving;if(ROLEM)workHalo(d,wk,dt);
    if(d.em){var zz=d.cur&&d.cur===d.actions.Sleep,tg=zz?.14+.08*Math.sin(d.t*1.57):wk?1.7+.35*Math.sin(d.t*3.2):1;d.emk+=(tg-d.emk)*Math.min(1,dt*(zz?1.2:3));for(var ei=0;ei<d.em.length;ei++)d.em[ei][0].emissiveIntensity=d.em[ei][1]*d.emk;}
    var mt=mixDt(d.root,d,dt);if(mt)d.mixer.update(mt);}
  if(P){
    var sw=moving?Math.sin(d.t*9):0;
    P.lL.rotation.x=sw*.55;P.lR.rotation.x=-sw*.55;P.aL.rotation.x=-sw*.45;P.aR.rotation.x=sw*.45;
    d.body.position.y=moving?Math.abs(Math.sin(d.t*9))*.04:Math.sin(d.t*1.7)*.015;
    if(u.state==="working"&&arrive){P.aL.rotation.x=-1.1+Math.sin(d.t*11)*.18;P.aR.rotation.x=-1.1+Math.cos(d.t*13)*.18;P.head.rotation.x=.18;}else P.head.rotation.x=0;
    if(u.state==="asleep"){d.body.position.y=-.12;P.head.rotation.x=.45;P.visor.emissiveIntensity=.25;}
    else if(u.state==="silent"){P.head.rotation.z=.35;P.visor.emissive.set(0xff2a20);P.visor.emissiveIntensity=Math.random()<.12?0:1.4;}
    else if(u.state==="held"){P.head.rotation.z=0;P.visor.emissiveIntensity=.4;}
    else{P.head.rotation.z=0;P.visor.emissive.set(0x8aa0b8);P.visor.emissiveIntensity=1.8;}
  }else d.body.position.y=u.state==="asleep"&&!d.mixer?-.1:0;
}
