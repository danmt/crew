/* camera.js: the locked building view (one building shown, the rest hidden, a 0.2 s fade out and 0.3 s in), the
   fixed pool of point lights an open interior borrows (no light count change, so no shader recompiles), the
   startup loader, and selection: world -> building -> member, Esc one level up, framing to fit. */
/* the locked building view */
var LOCK={B:null,ph:0,t:0,to:null,save:null,home:false,tt:0};
function lockApply(B){var prev=LOCK.B;if(!prev&&B&&LOCK.last)LOCK.save={t:LOCK.last.t.clone(),d:LOCK.last.d};LOCK.B=B;
  BLDS.forEach(function(X){X.root.visible=!B||X===B;});if(DECO.lamps){DECO.lamps.visible=DECO.heads.visible=!B;}DECO.roads.forEach(function(m){m.visible=!B;});
  if(B){var sp=Math.max(B.span,30);scene.fog.near=sp*1.7;scene.fog.far=sp*3.4;var d=bDims(B);frameBox(d[0],d[1],d[2],d[3]);CAM.target.copy(CAM.goal);CAM.goal=null;}
  else{scene.fog.near=240;scene.fog.far=560;if(LOCK.home){homeView(true);}else if(LOCK.save){CAM.target.copy(LOCK.save.t);CAM.dist=LOCK.save.d;CAM.goal=null;}LOCK.save=null;}
  LOCK.home=false;tipOff();if(prev)prev.k=0,prev.ka=-1;}
var LPOOL=[];
function lightHarvest(){BLDS.forEach(function(B){var ls=[];B.inner.traverse(function(o){if(o.isLight&&!o.userData.pooled)ls.push(o);});
  ls.forEach(function(l){l.updateMatrixWorld(true);var p=new THREE.Vector3();l.getWorldPosition(p);B.root.updateMatrixWorld(true);B.root.worldToLocal(p);
    (B.lights||(B.lights=[])).push({p:p,c:l.color.clone(),i:l.intensity,d:l.distance,dc:l.decay});l.userData.pooled=true;l.parent.remove(l);});
  var n=B.lights?B.lights.length:0;while(LPOOL.length<n){var pl=new THREE.PointLight(0xffffff,0,10,2);pl.userData.pooled=true;scene.add(pl);LPOOL.push(pl);}});}
function lightTick(){var B=LOCK.B&&LOCK.B.k>0?LOCK.B:null,V=new THREE.Vector3();
  LPOOL.forEach(function(pl,i){var r=B&&B.lights&&B.lights[i];if(r){V.copy(r.p);B.root.localToWorld(V);pl.position.copy(V);pl.color.copy(r.c);pl.distance=r.d;pl.decay=r.dc;pl.intensity=r.i*Math.min(1,B.k*1.5);}else pl.intensity=0;});}
function lockTick(dt){LOCK.lh=(LOCK.lh||0)+dt;if(LOCK.lh>1){LOCK.lh=0;lightHarvest();}lightTick();if(!LOCK.B&&LOCK.ph===0&&!OPENB){if(!LOCK.last)LOCK.last={t:new THREE.Vector3(),d:0};LOCK.last.t.copy(CAM.goal||CAM.target);LOCK.last.d=CAM.dist;}var want=OPENB&&OPENB.placed&&!OPENB.cons&&!OPENB.demo&&!PLACE?OPENB:null,fd=$("wfade");
  if(LOCK.ph===0&&want!==LOCK.B){LOCK.ph=1;LOCK.t=0;LOCK.w0=window.__FCLK!=null?window.__FCLK:performance.now();LOCK.to=want;$("wfadet").textContent=want?"Opening "+(want.Z?want.Z.id:want.name)+"…":"";}
  var op=0,now=window.__FCLK!=null?window.__FCLK:performance.now();if(LOCK.ph===1){LOCK.t=(now-LOCK.w0)/1000;op=Math.min(1,LOCK.t/.2);if(LOCK.t>=.2){lockApply(LOCK.to);LOCK.ph=2;LOCK.t=0;LOCK.w0=0;op=1;}}
  else if(LOCK.ph===2){if(!LOCK.w0)LOCK.w0=now;LOCK.t=(now-LOCK.w0)/1000;op=1-Math.min(1,LOCK.t/.3);if(LOCK.t>=.3)LOCK.ph=0;}
  if(fd&&fd._o!==op){fd._o=op;fd.style.opacity=op;}
  /* a tooltip left on screen keeps its text fresh */
  LOCK.tt+=dt;if(LOCK.tt>.5){LOCK.tt=0;if(PTR.on&&$("btip").style.display!=="none"&&!drag&&!PLACE)canvas.dispatchEvent(new PointerEvent("pointermove",{clientX:PTR.x,clientY:PTR.y}));}}
/* the startup loader: bytes, then the GPU warm-up, then the start screen or the restored world */
function loaderTick(){var el=$("wload");if(!el||el.classList.contains("off"))return;var f=Math.min(1,ASSET.got/ASSET.total);
  $("wlbar").style.width=Math.round((ASSET.done?.92:.9*f)*100)+"%";$("wlbytes").textContent=(ASSET.got/1048576).toFixed(1)+" / "+(ASSET.total/1048576).toFixed(1)+" MB"+(ASSET.hits?" · "+ASSET.hits+" from cache":"");
  $("wlwhat").textContent=ASSET.done?(GLBP?"Preparing models…":"Warming up the GPU…"):"Loading "+(ASSET.what||"…");
  if(ASSET.done&&!GLBP&&!LDR.warm){LDR.warm=true;setTimeout(function(){try{bPrecompile();}catch(e){console.warn(e);}try{ZONES.forEach(function(Z){pBackdrop(hex(Z.color));});Object.keys(CHC).forEach(function(k){pBackdrop(CHC[k].col);});}catch(e){console.warn(e);}$("wlbar").style.width="100%";LDR.ms=Math.round(performance.now()-ASSET.t0);window.__LOADT={ms:LDR.ms,fetch:ASSET.ms,bytes:ASSET.got,hits:ASSET.hits,files:ASSET.files.length};
    setTimeout(function(){el.classList.add("off");LDR.done=true;},120);},60);}}
var LDR={warm:false};
/* ---------------- selection: none → room → member, Esc goes back up ---------------- */
var SEL={kind:"none",Z:null,ds:[],L:null,st:null},HOVER=null,HOVERZ=null,HILITE=null,LASTALERT=null;
function select(kind,o,add,opt){
  opt=opt||{};
  if(kind==="lead"){SEL={kind:"lead",Z:null,ds:[],L:null,st:null};CAM.follow=null;OPENB=selB()||OPENB;paintAll();return;}
  if(kind==="chair"){SEL={kind:"chair",chair:o,Z:null,ds:[],L:null,st:null};CAM.follow=null;OPENB=selB()||OPENB;paintAll();return;}
  if(kind==="hostb"){SEL={kind:"hostb",t:o,Z:null,ds:[],L:null,st:null};CAM.follow=null;OPENB=selB()||OPENB;paintAll();return;}
  if(kind==="droids"){
    var ds=o;if(add&&SEL.kind==="droids"){ds=SEL.ds.slice();o.forEach(function(d){var i=ds.indexOf(d);if(i>=0)ds.splice(i,1);else ds.push(d);});}
    SEL={kind:ds.length?"droids":"none",Z:ds.length?ds[0].Z:null,ds:ds,L:null,st:null};
    if(ds.length===1&&opt.focus)focusDroid(ds[0]);
  }else if(kind==="zone"){SEL={kind:"zone",Z:o,ds:[],L:null,st:null};}
  else if(kind==="seat"){SEL={kind:"seat",Z:o.Z,ds:[],L:null,st:o.st};}
  else SEL={kind:"none",Z:null,ds:[],L:null,st:null};
  if(!(SEL.kind==="droids"&&SEL.ds.length===1))CAM.follow=null;
  if(SEL.kind==="none")OPENB=null;else if(selB())OPENB=selB();
  paintAll();
}
function back(){if(one())return select("zone",one().Z);
  /* a member with no droid (the overflow strip's) has its console over the building: Esc closes the console, not the building */
  if(SEL.kind==="zone"&&document.body.classList.contains("room")){var A=window.FLOORAPP;if(A)A.nav("#/");return;}
if(SEL.kind==="lead"||SEL.kind==="chair")return select("hostb",SEL.kind==="lead"?"planner":SEL.chair);if(SEL.kind==="droids"||SEL.kind==="seat")return select("zone",SEL.Z);select("none");}
function one(){return SEL.kind==="droids"&&SEL.ds.length===1?SEL.ds[0]:null;}
function fitDist(w,d){var vf=cam.fov*Math.PI/360,asp=innerWidth/innerHeight,hf=Math.atan(Math.tan(vf)*asp),ux=Math.max(.45,(innerWidth-680)/innerWidth),uy=Math.max(.5,(innerHeight-260)/innerHeight);
  return 1.04*Math.max(w/(2*Math.tan(hf)*ux),.8*d/(2*Math.tan(vf)*uy))+.3*d;}
function frameBox(x,z,w,d){CAM.goal=new THREE.Vector3(x,0,z+.5);CAM.follow=null;CAM.dist=fitDist(w,d);}
function focusZone(Z){if(!Z.placed){toast(Z.id+" has no building yet: place it from World › Builder","warn");return false;}frameB(Z.B);return true;}
window.__CAMX=function(){return {sel:SEL.kind,d:CAM.dist,g:CAM.goal&&CAM.goal.toArray(),t:CAM.target.toArray(),fit:fitDist(ROOM.w,ROOM.d),f:!!CAM.follow};};
function focusDroid(d){var v=new THREE.Vector3();d.root.getWorldPosition(v);CAM.goal=v;CAM.follow=null;CAM.dist=Math.min(CAM.dist,30);}

