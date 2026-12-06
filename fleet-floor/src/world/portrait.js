/* portrait.js: the video call. The selected member (or chair) is rendered live by a second, small renderer into
   the Cell console's portrait frame (#portrait, put there by hud-bridge.js): framed on its head per role, the view
   turned only as far as needed to see past a wall or a bench, lit by its own three lights on layer 1, over a soft
   backdrop in its colour, with the call overlay (LIVE timer, signal bars, its name and state). */
var PFR={builder:{ly:.62,fw:.3,d:2.5,cy:.55,fov:30},reviewer:{ly:.84,fw:0,d:1.55,cy:.06,fov:28},triage:{ly:.84,fw:0,d:1.55,cy:.06,fov:28},
  planner:{ly:-.32,fw:.05,d:1.6,cy:.04,fov:28},mechanic:{ly:-.38,fw:.05,d:1.8,cy:.05,fov:28},sentinel:{ly:-.1,fw:0,d:2.6,cy:.25,fov:30}};
var PSUB=null,PLK=null,PLF,PLR,PLA,PBG={};
function pSubject(root,col){if(PSUB===root)return false;if(PSUB)PSUB.traverse(function(o){o.layers.disable(1);});PSUB=root;
  root.traverse(function(o){var m=o.material&&[].concat(o.material)[0];if(o.isSprite||(m&&(m.blending===THREE.AdditiveBlending||(m.isMeshBasicMaterial&&m.transparent)))||o.userData.glow)return;o.layers.enable(1);});
  portraitCam.layers.set(1);var pe=$("portrait");if(pe)pe.style.backgroundImage="url("+pBackdrop(col)+")";return true;}
var PLG={triage:1.9,reviewer:1.1};
function pLights(C,L,col,g){g=g||1;if(!PLK){PLK=new THREE.DirectionalLight(0xfff4e6,2.4);PLF=new THREE.DirectionalLight(0xa9c8ff,.9);PLR=new THREE.DirectionalLight(0xffffff,1.6);PLA=new THREE.HemisphereLight(0xdfe9ff,0x1a1f28,.75);
    [PLK,PLF,PLR,PLA].forEach(function(l){l.layers.set(1);scene.add(l);if(l.target)scene.add(l.target);});}
  var rx=C.z-L.z,rz=L.x-C.x,n=Math.hypot(rx,rz)||1;rx/=n;rz/=n;
  PLK.position.set(C.x+rx*1.6,C.y+1.6,C.z+rz*1.6);PLK.target.position.copy(L);PLF.position.set(C.x-rx*1.8,C.y+.3,C.z-rz*1.8);PLF.target.position.copy(L);
  PLR.position.set(L.x-(C.x-L.x)*1.2,L.y+1.4,L.z-(C.z-L.z)*1.2);PLR.target.position.copy(L);PLK.intensity=2.4*g;PLF.intensity=.9*g;PLA.intensity=.75*g;PLR.intensity=1.6*Math.sqrt(g);if(PLR._c!==col){PLR._c=col;PLR.color.set(col).lerp(new THREE.Color(0xffffff),.35);}}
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
/* the miniature looks at the droid's face: its own facing, turned only as far as needed to see past a wall, a desk or a bench */
var PRC=new THREE.Raycaster(),PC=new THREE.Vector3(),PL=new THREE.Vector3(),PD=new THREE.Vector3(),POFF=[0,.45,-.45,.9,-.9,1.35,-1.35,1.8,-1.8,2.4,-2.4,Math.PI];
function pGeo(d,t,ux,uz,C,L){if(d.geo)return d.geo(t,ux,uz,C,L);var bld=d.u.role==="builder"&&ROLEM,up=d.ph&&d.ph!=="floor"?.4:0,r=bld?3.6:2.6;L.set(t.x,t.y+(bld?.45:1.05)+up,t.z);C.set(t.x+ux*r,t.y+(bld?2.1:1.75)+up,t.z+uz*r);}
/* how far from the look point toward the camera the view is open (1 = clear); cast both ways, single-sided walls and bay panels face one way only */
function pHit(A,B,root){PD.subVectors(B,A);var len=PD.length()||1;PD.divideScalar(len);PRC.set(A,PD);PRC.near=0;PRC.far=len;PRC.camera=portraitCam;
  var hs=PRC.intersectObject(scene,true);
  for(var i=0;i<hs.length;i++){var o=hs[i].object,m=o.material,ok=true;if(Array.isArray(m))m=m[0];if(!m||m.visible===false||o.isSprite||o.isLine||o.isPoints||o.userData.glow)continue;
    if(m.transparent&&(m.opacity<.5||m.blending===THREE.AdditiveBlending))continue;
    for(var q=o;q;q=q.parent){if(q===root||!q.visible){ok=false;break;}}if(!ok)continue;return hs[i].distance/len;}return 1;}
function pClear(C,L,root){var f=pHit(L,C,root);if(f<.97)return f;var r=pHit(C,L,root);return r<.97?Math.max(0,1-r-.05):1;}
/* three rays, the centre and a hand either side, so a gap between two monitors does not count as a clear view */
var PS=new THREE.Vector3(),PC2=new THREE.Vector3();
function pClear3(C,L,root){PS.set(L.z-C.z,0,C.x-L.x);var n=PS.length()||1;PS.multiplyScalar(.32/n);var f=pClear(C,L,root);if(f<.97)return f;
  PC2.copy(C).add(PS);f=Math.min(f,pClear(PC2,L,root));PC2.copy(C).sub(PS);f=Math.min(f,pClear(PC2,L,root));return f;}
/* how far in front of the camera the nearest obstruction ends: rays from the camera to the face and the chest, on and either side of the axis */
var PNV=new THREE.Vector3(),PNS=new THREE.Vector3();
function pNear(C,L,root,keep){var len=C.distanceTo(L),far=.1;PNS.set(L.z-C.z,0,C.x-L.x).normalize();
  [[0,0],[.3,0],[-.3,0],[0,-.45],[.25,-.7],[-.25,-.7]].forEach(function(o){PNV.copy(L).addScaledVector(PNS,o[0]);PNV.y+=o[1];PD.subVectors(PNV,C);var l=PD.length();PD.divideScalar(l);
    PRC.set(C,PD);PRC.near=0;PRC.far=Math.max(.1,l-keep);PRC.camera=portraitCam;var hs=PRC.intersectObject(scene,true);
    for(var i=0;i<hs.length;i++){var ob=hs[i].object,m=ob.material,ok=true;if(Array.isArray(m))m=m[0];if(!m||m.visible===false||ob.isSprite||ob.isLine||ob.isPoints||ob.userData.glow)continue;
      if(m.transparent&&(m.opacity<.3||m.blending===THREE.AdditiveBlending))continue;for(var q=ob;q;q=q.parent){if(q===root||!q.visible){ok=false;break;}}if(!ok)continue;far=Math.max(far,hs[i].distance+.06);}});
  return Math.min(far,Math.max(.1,len-keep));}
function pView(d,t,dt){var root=d.root,ck=d.ck||null,u=ck?CHC[ck].o():d.u,st=u.state,role=ck?(ck==="lead"?"planner":ck):u.role,col=ck?CHC[ck].col:(d.Z?hex(d.Z.color):"#5fd6ff");
  var fresh=pSubject(root,col);var P=root.userData.pc||(root.userData.pc={ph:(root.id*1.618)%6.28,t0:performance.now()});if(fresh)P.t0=performance.now();
  root.getWorldDirection(PD);var ux=PD.x,uz=PD.z,n=Math.hypot(ux,uz)||1;ux/=n;uz/=n;
  /* the face: per-role framing, head and shoulders at eye level */
  var f=PFR[role]||PFR.reviewer;
  /* a humanoid is framed on its Head bone, sized by its hips-to-head length; the spider and the sentinel use their own framing */
  if(P.hd===undefined){P.hd=null;P.hp=null;if(role!=="builder"&&role!=="sentinel")root.traverse(function(o){if(!o.isBone)return;var nm=o.name.replace(/^mixamorig:?/i,"");if(!P.hd&&/^head$/i.test(nm))P.hd=o;if(!P.hp&&/^hips$/i.test(nm))P.hp=o;});}
  var hu=0;if(P.hd){P.hd.getWorldPosition(PL);if(P.hp){P.hp.getWorldPosition(PC);hu=Math.max(.25,Math.min(1.2,PL.distanceTo(PC)));}else hu=.5;if(st==="silent")hu=P.hu||hu;else P.hu=hu;f={ly:0,fw:0,d:2.1*hu,cy:(st==="silent"?1.1:role==="triage"?-.22:.12)*hu,fov:28,sx:role==="triage"&&st!=="silent"?.3*hu:0};if(role==="triage"&&st!=="silent")PL.y-=.12*hu;PL.y+=.14*hu;}
  else if(ck){var b=CHC[ck].b();chairTop(b,PL);PL.y+=f.ly;}else{if(!P.h){var bx=new THREE.Box3().setFromObject(root);P.h=Math.max(.6,bx.max.y-bx.min.y);}PL.set(t.x,t.y+P.h*f.ly,t.z);}
  PL.x+=ux*f.fw;PL.z+=uz*f.fw;
  var still=st==="silent",slow=st==="asleep",tt=performance.now()/1000,am=still?0:slow?.4:1,sp=slow?.45:1;
  PC.set(PL.x+ux*f.d-uz*(f.sx||0),PL.y+f.cy,PL.z+uz*f.d+ux*(f.sx||0));PC.x+=Math.sin(tt*1.1*sp+P.ph)*.018*am*(-uz);PC.z+=Math.sin(tt*1.1*sp+P.ph)*.018*am*ux;PC.y+=Math.sin(tt*.83*sp+P.ph*1.7)*.012*am;
  if(portraitCam.near!==.05||portraitCam.fov!==f.fov){portraitCam.near=.05;portraitCam.fov=f.fov;portraitCam.updateProjectionMatrix();}
  portraitCam.position.copy(PC);portraitCam.lookAt(PL);pLights(PC,PL,col,PLG[role]||1);
  pOverlay(ck?CHC[ck].name+(CHC[ck].tag?" · "+CHC[ck].tag:""):u.box,ck?"host "+role:role,st,col,P.t0,fresh);
  if(!still||fresh)P.fz=0;else if(pVis(root))P.fz=(P.fz||0)+dt;
  if(still&&P.fz>1.2&&P.frozen)return false;P.frozen=still&&P.fz>1.2;return true;}
function pVis(o){for(;o;o=o.parent)if(!o.visible)return false;return true;}
