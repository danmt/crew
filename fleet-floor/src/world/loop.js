/* loop.js: the frame. Droids, chairs, construction, status, the locked view, the planet; then the main render,
   the live portrait into the Cell console's frame, the labels, and the HUD bridge's sync. Then boot. */
var PCV=document.createElement("canvas");PCV.id="pcv";var PR=new THREE.WebGLRenderer({canvas:PCV,antialias:true,alpha:true});PR.setPixelRatio(Math.min(2,window.devicePixelRatio||1));PR.outputEncoding=THREE.sRGBEncoding;PR.setClearColor(0x000000,0);
var portraitCam=new THREE.PerspectiveCamera(26,1,.1,60),clock=new THREE.Clock(),acc=0,uiAcc=0,labPos=new THREE.Vector3(),zp=new THREE.Vector3(),tmp=new THREE.Vector3();
portraitCam.layers.set(1); /* the portrait sees its subject and its own lights only (pSubject, pLights) */
var FSTAT={n:0,gaps:[],last:0,progs0:0};
function resize(){R.setSize(innerWidth,innerHeight);cam.aspect=innerWidth/innerHeight;cam.updateProjectionMatrix();}
window.addEventListener("resize",resize);
function camUpdate(dt){
  var k=CAM.dist*0.9*dt;
  if(KEYS.arrowup){CAM.target.z-=k;CAM.follow=null;CAM.goal=null;}
  if(KEYS.arrowdown){CAM.target.z+=k;CAM.follow=null;CAM.goal=null;}
  if(KEYS.arrowleft){CAM.target.x-=k;CAM.follow=null;CAM.goal=null;}
  if(KEYS.arrowright){CAM.target.x+=k;CAM.follow=null;CAM.goal=null;}
  if(CAM.follow){CAM.follow.root.getWorldPosition(tmp);CAM.goal=tmp.clone();}
  if(CAM.goal){CAM.target.lerp(CAM.goal,Math.min(1,dt*4));if(CAM.target.distanceTo(CAM.goal)<.05&&!CAM.follow)CAM.goal=null;}
  var cb=LOCK.B?bBox(LOCK.B):WB.on?[-TER,TER,-TER,TER]:worldBox(),cm=LOCK.B?2:10;CAM.target.x=Math.max(cb[0]-cm,Math.min(cb[1]+cm,CAM.target.x));CAM.target.z=Math.max(cb[2]-cm,Math.min(cb[3]+cm+4,CAM.target.z));
  /* the console covers the bottom: aim a little low so the target sits in the open */
  var off=CAM.dist*.1;cam.position.set(CAM.target.x,CAM.dist*.8,CAM.target.z+CAM.dist*.6+off);cam.lookAt(CAM.target.x,0,CAM.target.z+off-1);
}
function labels(){
  leadLabels();
  var near=CAM.dist<40;
  DROIDS.forEach(function(d){var u=d.u,sel=SEL.ds.indexOf(d)>=0;if(!dOpen(d)){d.label.classList.remove("on");d.say.classList.remove("on");return;}d.root.getWorldPosition(labPos);labPos.y+=ROLEM?ROLES[u.role].lab+(d.ph&&d.ph!=="floor"?.55:0):1.9;labPos.project(cam);
    var vis=labPos.z<1,x=(labPos.x+1)/2*innerWidth,y=(1-labPos.y)/2*innerHeight;
    var showN=vis&&(sel||d===HOVER||d===HILITE||KEYS.alt||near);d.label.classList.toggle("on",showN);d.label.classList.toggle("sel",sel);d.label.classList.add("name");d.label.style.setProperty("--sc",slotHex(d.st));
    if(showN){var nt='<i></i>'+esc(u.box)+' <small>· '+(d.st?"seat "+(d.st.i+1)+" · ":"")+SWORD[u.state]+'</small>';if(d.label._t!==nt){d.label.innerHTML=nt;d.label._t=nt;}d.label.style.left=x+"px";d.label.style.top=y+"px";}
    /* the plate: what it works on, or the served reason it is not working (doc 09 §3.3's badges) */
    var sayT=u.badge&&(near||u.state==="silent")?'<b style="color:'+(u.state==="silent"?"var(--bad)":u.state==="held"?"#ffd27a":"#cfe0f2")+'">'+esc(u.badge.length>38?u.badge.slice(0,36)+"…":u.badge)+'</b>':u.state==="working"&&near?esc(u.doing):u.state==="silent"?'<b style="color:var(--bad)">no signal</b>':"";
    var showS=vis&&!!sayT&&(near||u.state==="silent");d.say.classList.toggle("on",showS);
    if(showS){if(d.say._t!==sayT){d.say.innerHTML=sayT;d.say._t=sayT;}d.say.style.left=x+"px";d.say.style.top=(y-(showN?22:0))+"px";}});
  /* a seat in training: its phase over the seat (doc 09 §5.3) */
  ZONES.forEach(function(Z){Z.stations.forEach(function(st){var el=st.tlab;if(!st.trainBox||!dOpenZ(Z)){if(el)el.classList.remove("on");return;}
    if(!el){el=st.tlab=document.createElement("div");el.className="lab say";$("labels").appendChild(el);}
    st.marker.getWorldPosition(labPos);labPos.y+=1.8;labPos.project(cam);var t='<b style="color:#5fd6ff">training</b> '+esc(st.trainBox)+' · '+esc((st.trainInfo&&st.trainInfo.phase)||"queued");
    if(el._t!==t){el.innerHTML=t;el._t=t;}el.classList.toggle("on",labPos.z<1);el.style.left=((labPos.x+1)/2*innerWidth)+"px";el.style.top=((1-labPos.y)/2*innerHeight)+"px";});});
}
function dOpenZ(Z){return Z.placed&&bOpen(Z.B,.5);}
/* HOLD: draw nothing, simulate nothing, as a browser does for a background tab; polling and the HUD go on.
   FLEETWORLD.hold(true) is for a page that knows it is not being looked at (a test's other tab on software GL,
   where two worlds drawing at once starve each other's GPU process). */
var HOLD=false;
function frame(){if(HOLD){FSTAT.last=0;clock.getDelta();requestAnimationFrame(frame);return;}
  /* dt drives motion (capped, so a slow frame never teleports a droid); construction runs on wall time: it is the
     layout's built_at plus 8 s, whatever the frame rate */
  var rdt=Math.min(1,clock.getDelta()),dt=Math.min(.05,rdt);acc+=dt;var now=performance.now();if(FSTAT.last){FSTAT.gaps.push(now-FSTAT.last);if(FSTAT.gaps.length>600)FSTAT.gaps.shift();}FSTAT.last=now;FSTAT.n++;
  /* STALE: every droid holds its last pose, as setStale() does for the floor (doc 09 §3.3) */
  if(STRESS&&LDR.done&&ROLEM&&ZONES.some(function(Z){return Z.placed;}))stressFill();
  if(!DATA.stale){var nsub=STRESS&&STRESS.filled?STRESS.sub:1,sdt=STRESS&&STRESS.filled?STRESS.dt:dt;
    for(var si=0;si<nsub;si++){DROIDS.forEach(function(d){updateDroid(d,sdt);});collide();if(STRESS&&STRESS.filled)stressStep(sdt);}}
  trainTick(rdt);leadTick(dt);
  loaderTick();lockTick(dt);bldTick(dt);hoverTick(dt);consTick(rdt);stTick(dt);planetTick(dt);gtagTick();if(WB.on&&!PLACE)grid.material.uniforms.uC.value.set(CAM.target.x,CAM.target.z);
  camUpdate(dt);
  ZONES.forEach(function(Z){if(!Z.group)return;if(Z.holo)Z.holo.rotation.y+=dt*.7;if(Z.tip)Z.tip.material.color.set(Z.color).multiplyScalar(.5+Math.abs(Math.sin(acc*2+Z.x))*.5);
    seatLight(Z,dt);var tb=Z.trimBase||.55;Z.trim.emissiveIntensity=(HOVERZ===Z||SEL.Z===Z)?tb*1.6+Math.sin(acc*4)*.25:tb;
    if(Z.rise<1){Z.rise=Math.min(1,Z.rise+dt*.35);Z.walls.scale.y=Z.rise;Z.core.scale.y=Z.rise;if(Z.rise>=1)Z.label.visible=true;}
    Z.stations.forEach(function(s){if(s.marker.visible){s.plus.position.y=1.25+Math.sin(acc*2+s.i)*.08;s.ring.material.opacity=.45+Math.sin(acc*3+s.i)*.25;}});});
  for(var i=FX.length-1;i>=0;i--){var f=FX[i];f.t+=dt;var p=f.t/f.dur;if(f.col){f.m.material.opacity=.35*(1-p);f.m.scale.set(1-p*.5,1,1-p*.5);}else{var s=1+p*6;f.m.scale.set(s,s,s);f.m.material.opacity=1-p;}if(p>=1){f.Z.group.remove(f.m);FX.splice(i,1);}}
  PINGS.forEach(function(p){p.t+=dt*.8;});PINGS=PINGS.filter(function(p){return p.t<5;});
  uiAcc+=dt;if(uiAcc>.25){uiAcc=0;drawMini();hudTick();}
  R.setScissorTest(false);R.setViewport(0,0,innerWidth,innerHeight);R.clear();R.render(scene,cam);
  /* the portrait: its own small renderer, drawn into the Cell console's frame */
  var d=one()||chairPD(),pe=$("portrait");
  if(d&&pe&&document.body.classList.contains("room")){var w=pe.clientWidth,h=pe.clientHeight;if(w>0&&h>0){
    if(PCV.parentNode!==pe)pe.insertBefore(PCV,pe.firstChild);
    if(PR.domElement.width!==Math.round(w*PR.getPixelRatio())||PR.domElement.height!==Math.round(h*PR.getPixelRatio()))PR.setSize(w,h,false);
    d.root.getWorldPosition(tmp);portraitCam.aspect=w/h;portraitCam.updateProjectionMatrix();if(pView(d,tmp,dt)!==false)PR.render(scene,portraitCam);}}
  labels();
  requestAnimationFrame(frame);
}
/* the numbers a test reads: frame gaps, programs compiled since the loader, what is selected */
window.FLEETWORLD.hold=function(on){HOLD=!!on;return HOLD;};
window.FLEETWORLD.stats=function(){var g=FSTAT.gaps.slice().sort(function(a,b){return a-b;});return {frames:FSTAT.n,p50:g[g.length>>1]||0,worst:g[g.length-1]||0,
  programs:R.info.programs.length,warm:PRE.n,loaded:!!LDR.done,droids:DROIDS.length,zones:ZONES.length,placed:BLDS.filter(function(B){return B.placed;}).length,building:BLDS.filter(function(B){return B.placed&&(B.cons||B.demo);}).length,wb:!!WB.on,start:$("wstart").classList.contains("on"),assetsFailed:ASSET.failed||0,
  sel:SEL.kind,ds:SEL.ds.map(function(d){return d.u.box;}),open:LOCK.B?bKey(LOCK.B):null,mode:SANDBOX()?"demo":DATA.mode,stale:DATA.stale,
  calls:R.info.render.calls,tris:R.info.render.triangles};};
/* where a building or a droid is on screen, for the walks and the stress test: [x, y] in CSS pixels, or null */
window.FLEETWORLD.screenOf=function(what,id){var v=new THREE.Vector3();
  if(what==="building"){var B=BLDS.filter(function(b){return b.placed&&bKey(b)===id;})[0];if(!B)return null;v.set(B.x,2,B.z);}
  else if(what==="droid"){var d=droidOf(id);if(!d)return null;d.root.getWorldPosition(v);v.y+=.8;}
  else return null;
  v.project(cam);if(v.z>1)return null;return [Math.round((v.x+1)/2*innerWidth),Math.round((1-v.y)/2*innerHeight)];};
/* the programs compiled since the last call (doc 07: none after the loader) */
window.PRKEYS=function(){return PR.info.programs.map(function(p){return p.cacheKey.replace(/,/g," ");});};
var PSEEN=null;window.FLEETWORLD.progNames=function(){var all=R.info.programs.concat(PR.info.programs);if(!PSEEN){PSEEN={};all.forEach(function(p){PSEEN[p.id]=1;});return [];}
  var nu=all.filter(function(p){return !PSEEN[p.id];});nu.forEach(function(p){PSEEN[p.id]=1;});return nu.map(function(p){return p.name+":"+p.cacheKey.slice(0,140);});};
window.FLEETWORLD.droids=function(){return DROIDS.map(function(d){return {box:d.u.box,fleet:d.Z.id,role:d.u.role,state:d.u.state,seat:d.st?d.st.i:null};});};
dataBoot();loadCrew();["planner","sentinel","mechanic","crew"].forEach(extLoad);
setTimeout(bPrecompile,6000);setTimeout(bPrecompile,16000);
requestAnimationFrame(frame);
