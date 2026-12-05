/* bldanim.js: the Fleet World building animations, standalone (generated from fleet/index.html by patch27.py and patch29.py; do not edit).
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
var KINDS={"crew": {"footprint": [[-19.2, -15.25], [-10.5, -15.25], [-10.5, -13.65], [19.2, -13.65], [19.2, 9.65], [11.4, 9.65], [11.4, 15.25], [-3.3, 15.25], [-3.3, 9.65], [-14.4, 9.65], [-14.4, 4.75], [-19.2, 4.75]], "doorX": 4.05, "doorZ": 14.9, "doorW": 3.2}, "planner": {"footprint": [[-10.35, -7.35], [10.35, -7.35], [10.35, 0.35], [5.85, 0.35], [5.85, 7.35], [-5.85, 7.35], [-5.85, 0.35], [-10.35, 0.35]], "door": [0.0, 7.0]}, "sentinel": {"footprint": [[-3.377, -5.85], [3.377, -5.85], [6.755, 0.0], [3.377, 5.85], [-3.377, 5.85], [-6.755, 0.0]], "door": [0.0, 5.5]}, "mechanic": {"footprint": [[-7.35, -6.35], [7.35, -6.35], [7.35, 6.35], [0.15, 6.35], [0.15, 2.35], [-7.35, 2.35]], "door": [-3.75, 2.0], "bayDoor": {"x0": 1.5, "x1": 6.0, "z": 6.0}}};
var KITS=[];
function kit(THREE){for(var i=0;i<KITS.length;i++)if(KITS[i].T===THREE)return KITS[i].k;var k=make(THREE);KITS.push({T:THREE,k:k});return k;}
function make(THREE){
/* footprint helpers */
function polyBox(P){var b=[1e9,-1e9,1e9,-1e9];P.forEach(function(p){b[0]=Math.min(b[0],p[0]);b[1]=Math.max(b[1],p[0]);b[2]=Math.min(b[2],p[1]);b[3]=Math.max(b[3],p[1]);});return b;}
function polyOff(P,d){var n=P.length,ar=0,i;for(i=0;i<n;i++){var a=P[i],b=P[(i+1)%n];ar+=a[0]*b[1]-b[0]*a[1];}var sg=ar>0?1:-1,out=[];
  for(i=0;i<n;i++){var p=P[(i+n-1)%n],c=P[i],q=P[(i+1)%n],e1=[c[0]-p[0],c[1]-p[1]],e2=[q[0]-c[0],q[1]-c[1]],l1=Math.hypot(e1[0],e1[1]),l2=Math.hypot(e2[0],e2[1]);
    var n1=[sg*e1[1]/l1,-sg*e1[0]/l1],n2=[sg*e2[1]/l2,-sg*e2[0]/l2],k=1+n1[0]*n2[0]+n1[1]*n2[1];out.push([c[0]+(n1[0]+n2[0])/k*d,c[1]+(n1[1]+n2[1])/k*d]);}return out;}
function shapeOf(P){var sh=new THREE.Shape();P.forEach(function(p,i){i?sh.lineTo(p[0],-p[1]):sh.moveTo(p[0],-p[1]);});return sh;}
function pinPoly(x,z,P){var c=false;for(var i=0,j=P.length-1;i<P.length;j=i++){var a=P[i],b=P[j];if((a[1]>z)!==(b[1]>z)&&x<(b[0]-a[0])*(z-a[1])/(b[1]-a[1])+a[0])c=!c;}return c;}
/* ================= BUILDING ANIMATIONS: pure, deterministic functions of t01 =================
   Shared with the Building Gallery (looping clips): the same t01 always gives the same frame, so they scrub and loop.
   parts: [{n:"Base"|"FacadeLower"|"FacadeUpper"|"Upper"|"Roof", o:Object3D, y:rest y, mats:[materials]}] (bldParts(ext))
   ext: the exterior root; its children that are not parts are props (signs, lamps). fx: from bldFxBuild / bldFxDemolish,
   its .g added to the same parent as ext. Footprints are [[x,z],…] in the building's own frame. */
function bldRand(seed){var s=(seed>>>0)||1;return function(){s=(Math.imul(s,1664525)+1013904223)>>>0;return s/4294967296;};}
function bldSeed(str){var h=7;for(var i=0;i<str.length;i++)h=(Math.imul(h,31)+str.charCodeAt(i))>>>0;return h;}
function bldParts(ext){var out=[];["Roof","Upper","FacadeUpper","FacadeLower","Base"].forEach(function(n){var o=ext.getObjectByName(n);if(!o)return;var ms=[];o.traverse(function(q){if(q.isMesh)[].concat(q.material).forEach(function(x){if(ms.indexOf(x)<0)ms.push(x);});});out.push({n:n,o:o,y:o.position.y,s:o.scale.clone(),mats:ms});});return out;}
function bldS(q){return q.s||(q.s=q.o.scale.clone());}
function bldSY(q,f){var b=bldS(q);q.o.scale.set(b.x,b.y*f,b.z);}
function bldFade(q,op){var mid=op<.999;q.mats.forEach(function(m){if(m.transparent!==mid){m.transparent=mid;m.depthWrite=!mid;}m.opacity=mid?op:1;});}
function bldProps(ext,parts,show){var named=parts.map(function(q){return q.o;});ext.children.forEach(function(o){if(named.indexOf(o)<0)o.visible=show;});}
function bldAnimReset(ext,parts){parts.forEach(function(q){q.o.visible=true;bldSY(q,1);q.o.position.y=q.y;q.o.rotation.z=0;bldFade(q,1);});if(ext)bldProps(ext,parts,true);}
/* open: Roof lifts 6 m, Upper 3 m, FacadeUpper fades; Base and FacadeLower stay */
function bldAnimOpen(parts,t01){var k=Math.max(0,Math.min(1,t01)),e=k*k*(3-2*k);
  parts.forEach(function(p){if(p.n==="Base"||p.n==="FacadeLower")return;var f=p.n==="Roof"?Math.min(1,e*1.25):p.n==="Upper"?Math.min(1,e*1.1):Math.min(1,Math.max(0,(e-.15)*1.6));
    if(p.n==="Roof")p.o.position.y=p.y+f*6;else if(p.n==="Upper"&&!(p.o.parent&&p.o.parent.name==="Roof"))p.o.position.y=p.y+f*3;
    p.o.visible=f<.999;bldFade(p,k>0&&k<1?1-f:1);});}
/* dust: a fixed set of puffs, each with its own start time, place and size; their state is a function of t01 */
var BLD_DUSTT=null;
function bldDustTex(){if(BLD_DUSTT)return BLD_DUSTT;var c=document.createElement("canvas");c.width=c.height=64;var g=c.getContext("2d"),r=g.createRadialGradient(32,32,2,32,32,31);
  r.addColorStop(0,"rgba(196,184,162,.9)");r.addColorStop(.5,"rgba(160,150,132,.45)");r.addColorStop(1,"rgba(140,130,115,0)");g.fillStyle=r;g.fillRect(0,0,64,64);BLD_DUSTT=bldSRGB(new THREE.CanvasTexture(c));return BLD_DUSTT;}
function bldEdge(P,rnd){var i=Math.floor(rnd()*P.length),a=P[i],b=P[(i+1)%P.length],u=rnd();return [a[0]+(b[0]-a[0])*u,a[1]+(b[1]-a[1])*u];}
function bldDust(P,n,rnd,t0,t1,yMax,s0,s1,life,inward){var g=new THREE.Group(),it=[],cx=0,cz=0;P.forEach(function(p){cx+=p[0];cz+=p[1];});cx/=P.length;cz/=P.length;
  for(var i=0;i<n;i++){var e=bldEdge(P,rnd),k=inward?rnd()*.6:0,sp=new THREE.Sprite(new THREE.SpriteMaterial({map:bldDustTex(),transparent:true,opacity:0,depthWrite:false}));sp.renderOrder=3;sp.visible=false;g.add(sp);
    it.push({s:sp,t:t0+(t1-t0)*i/n,x:e[0]+(cx-e[0])*k,z:e[1]+(cz-e[1])*k,y:.3+rnd()*yMax,sz:s0+rnd()*(s1-s0),life:life,vx:(rnd()-.5)*.6,vz:(rnd()-.5)*.6});}return {g:g,it:it};}
function bldDustSet(d,t01,dur){d.it.forEach(function(p){var age=(t01-p.t)*dur,f=age/p.life;if(f<0||f>=1){p.s.visible=false;return;}p.s.visible=true;
  p.s.position.set(p.x+p.vx*age,p.y+age*.7,p.z+p.vz*age);p.s.scale.setScalar(p.sz*(1+f*1.6));p.s.material.opacity=.85*Math.sin(Math.PI*Math.min(1,f*1.3));});}
function bldFxDispose(fx){if(!fx)return;if(fx.g.parent)fx.g.parent.remove(fx.g);fx.g.traverse(function(o){if(o.isSprite)o.material.dispose();});if(fx.rub)fx.rub.material.dispose();}
/* construction fx: slab, scaffolding with lamps, dust. dur: seconds, for the lamp blink and the dust */
var BLD_SCAFM=new THREE.LineBasicMaterial({color:0xffb43a,transparent:true,opacity:.85}),BLD_SLAB=new THREE.MeshStandardMaterial({color:0x6f6a63,roughness:.95,metalness:0}),BLD_LAMP=new THREE.MeshBasicMaterial({color:0xffa020}),BLD_LAMPG=new THREE.BoxGeometry(.28,.28,.28);
function bldFxBuild(fp,h,seed,dur){var rnd=bldRand(seed),g=new THREE.Group(),P=polyOff(fp,.7),H=h+1.2,v=[],lamps=[];
  var slab=new THREE.Mesh(new THREE.ShapeGeometry(shapeOf(polyOff(fp,.25))).rotateX(-Math.PI/2),BLD_SLAB);slab.position.y=.02;slab.receiveShadow=true;g.add(slab);
  for(var i=0;i<P.length;i++){var a=P[i],b=P[(i+1)%P.length],len=Math.hypot(b[0]-a[0],b[1]-a[1]),n=Math.max(1,Math.round(len/3));
    for(var j=0;j<n;j++){var x=a[0]+(b[0]-a[0])*j/n,z=a[1]+(b[1]-a[1])*j/n;v.push(x,0,z,x,H,z);}for(var y=1.6;y<=H+.01;y+=1.6)v.push(a[0],y,a[1],b[0],y,b[1]);}
  var sg=new THREE.BufferGeometry();sg.setAttribute("position",new THREE.Float32BufferAttribute(v,3));var scaf=new THREE.Group();scaf.add(new THREE.LineSegments(sg,BLD_SCAFM));
  P.forEach(function(a,i){if(i%2)return;var m=new THREE.Mesh(BLD_LAMPG,BLD_LAMP);m.position.set(a[0],H+.2,a[1]);scaf.add(m);lamps.push(m);});g.add(scaf);
  var d=bldDust(fp,34,rnd,0,.88,h*.5,1.2,2.6,1.5,false);g.add(d.g);return {g:g,scaf:scaf,lamps:lamps,slab:slab,dust:d,dur:dur||8};}
/* build: Base, FacadeLower, then FacadeUpper/Upper grow bottom-up; the Roof drops in last; the scaffold rises ahead and goes */
function bldAnimBuild(ext,parts,t01,fx){var p=Math.max(0,Math.min(1,t01));
  parts.forEach(function(q){bldFade(q,1);q.o.rotation.z=0;
    if(q.n==="Roof"){var r=Math.max(0,Math.min(1,(p-.78)/.18));q.o.visible=r>0;q.o.position.y=q.y+(1-r*r)*4;bldSY(q,1);return;}
    var f=q.n==="Base"?p/.14:q.n==="FacadeLower"?(p-.12)/.36:(p-.44)/.32;f=Math.max(0,Math.min(1,f));var e=1-(1-f)*(1-f);q.o.visible=f>0;bldSY(q,Math.max(.001,e));q.o.position.y=q.y;});
  if(ext)bldProps(ext,parts,p>.9);
  if(fx){var so=p<.9?1:Math.max(0,1-(p-.9)/.1);fx.scaf.scale.y=Math.min(1,.05+p*1.5);fx.scaf.visible=so>.001;BLD_SCAFM.opacity=.85;
    fx.lamps.forEach(function(m,i){m.visible=so>0&&(Math.floor(p*fx.dur*2.5+i)%2===0);});fx.slab.visible=p<.98;bldDustSet(fx.dust,p,fx.dur);}}
/* demolition fx: rubble (instanced) and a dust cloud */
var BLD_RUBG=new THREE.BoxGeometry(1,1,1),BLD_RUBM=new THREE.MeshStandardMaterial({color:0x5d5852,roughness:1,transparent:true,opacity:1});
function bldFxDemolish(fp,h,seed,dur){var rnd=bldRand(seed),g=new THREE.Group(),bb=polyBox(fp),M=new THREE.Matrix4(),Q=new THREE.Quaternion(),E=new THREE.Euler(),S=new THREE.Vector3(),V=new THREE.Vector3(),rub=new THREE.InstancedMesh(BLD_RUBG,BLD_RUBM.clone(),48),c=0;
  for(var i=0;i<400&&c<48;i++){var x=bb[0]+rnd()*(bb[1]-bb[0]),z=bb[2]+rnd()*(bb[3]-bb[2]);if(!pinPoly(x,z,fp))continue;var s=.4+rnd()*1.3;
    E.set(rnd()*3,rnd()*3,rnd()*3);Q.setFromEuler(E);S.set(s,s*.6,s*.8);V.set(x,s*.25,z);M.compose(V,Q,S);rub.setMatrixAt(c++,M);}
  rub.count=c;rub.castShadow=true;rub.visible=false;g.add(rub);var d=bldDust(fp,40,rnd,.02,.72,h*.5,2.2,4.6,2.2,true);g.add(d.g);return {g:g,rub:rub,dust:d,dur:dur||4};}
/* demolish: the roof caves in and fades, the walls sink, the base goes, rubble stays a moment and settles away */
function bldAnimDemolish(ext,parts,t01,fx){var p=Math.max(0,Math.min(1,t01));
  parts.forEach(function(q){var f;q.o.position.y=q.y;q.o.rotation.z=0;bldSY(q,1);
    if(q.n==="Roof"){f=Math.min(1,p/.32);q.o.position.y=q.y-f*f*6;q.o.rotation.z=f*.12;bldFade(q,p>0?Math.max(.001,1-Math.max(0,(p-.2)/.18)):1);q.o.visible=p<.38;}
    else if(q.n==="Base"){f=Math.max(0,Math.min(1,(p-.5)/.3));bldSY(q,Math.max(.001,1-f));bldFade(q,1);q.o.visible=f<1;}
    else{var a=q.n==="FacadeLower"?.28:.12;f=Math.max(0,Math.min(1,(p-a)/.36));bldSY(q,Math.max(.001,1-f*f));bldFade(q,p>0?Math.max(.001,1-Math.max(0,f-.6)/.4):1);q.o.visible=f<1;}});
  if(ext)bldProps(ext,parts,p<.25);
  if(fx){fx.rub.visible=p>.3&&p<.9;fx.rub.material.opacity=p<.72?1:Math.max(0,1-(p-.72)/.16);fx.rub.position.y=p<.72?0:-(p-.72)*1.2;bldDustSet(fx.dust,p,fx.dur);}}
/* texture colour space: colorSpace on r152+, encoding before (no deprecation warning either way) */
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
  return {doors:d,vents:kind==="sentinel"?0:2,sparks:kind==="mechanic"&&L.bayDoor?[(L.bayDoor.x0+L.bayDoor.x1)/2,L.bayDoor.z]:null,dish:kind==="sentinel"?{y:10.55}:null,seed:seed||7};}
/* a model's own radar dish: the triangles above y0 (in the exterior's parent frame) within 3.5 m of the footprint's centre
   move from their meshes into a "StatusDish" group under the same node, pivoting on that centre. Returns the group or null */
function bldDishSplit(ext,fp,y0){var par=ext.parent||ext;par.updateMatrixWorld(true);var inv=new THREE.Matrix4().copy(par.matrixWorld).invert(),cx=0,cz=0,V=new THREE.Vector3(),W=new THREE.Matrix4(),hits=[];
  fp.forEach(function(p){cx+=p[0];cz+=p[1];});cx/=fp.length;cz/=fp.length;
  ext.traverse(function(m){if(!m.isMesh||!m.geometry.index||!m.parent||m.parent.name==="StatusDish")return;W.multiplyMatrices(inv,m.matrixWorld);var p=m.geometry.attributes.position,ix=m.geometry.index.array,up=new Uint8Array(p.count),take=[],keep=[];
    for(var i=0;i<p.count;i++){V.fromBufferAttribute(p,i).applyMatrix4(W);up[i]=V.y>y0&&Math.hypot(V.x-cx,V.z-cz)<3.5?1:0;}
    for(var t=0;t<ix.length;t+=3){if(up[ix[t]]&&up[ix[t+1]]&&up[ix[t+2]])take.push(ix[t],ix[t+1],ix[t+2]);else keep.push(ix[t],ix[t+1],ix[t+2]);}
    if(take.length)hits.push({m:m,take:take,keep:keep});});
  if(!hits.length)return null;var P=hits[0].m.parent;hits=hits.filter(function(h){return h.m.parent===P;});
  var piv=new THREE.Vector3(cx,0,cz).applyMatrix4(new THREE.Matrix4().copy(P.matrixWorld).invert().multiply(par.matrixWorld)),grp=new THREE.Group();grp.name="StatusDish";grp.position.copy(piv);P.add(grp);
  hits.forEach(function(h){var src=h.m.geometry,ng=new THREE.BufferGeometry(),nm=new THREE.Matrix3().getNormalMatrix(h.m.matrix),n=h.take.length;
    var pa=new Float32Array(n*3),na=src.attributes.normal?new Float32Array(n*3):null,ua=src.attributes.uv?new Float32Array(n*2):null;
    for(var j=0;j<n;j++){var k=h.take[j];V.fromBufferAttribute(src.attributes.position,k).applyMatrix4(h.m.matrix).sub(piv);pa[j*3]=V.x;pa[j*3+1]=V.y;pa[j*3+2]=V.z;
      if(na){V.fromBufferAttribute(src.attributes.normal,k).applyMatrix3(nm).normalize();na[j*3]=V.x;na[j*3+1]=V.y;na[j*3+2]=V.z;}if(ua){ua[j*2]=src.attributes.uv.getX(k);ua[j*2+1]=src.attributes.uv.getY(k);}}
    ng.setAttribute("position",new THREE.BufferAttribute(pa,3));if(na)ng.setAttribute("normal",new THREE.BufferAttribute(na,3));else ng.computeVertexNormals();if(ua)ng.setAttribute("uv",new THREE.BufferAttribute(ua,2));
    var dm=new THREE.Mesh(ng,h.m.material);dm.castShadow=h.m.castShadow;dm.receiveShadow=h.m.receiveShadow;grp.add(dm);
    var kg=src.clone();kg.setIndex(h.keep);h.m.geometry=kg;});
  return grp;}
/* the status props: shutters (and a CLOSED plate on the first), roof steam, sparks, a radar dish. ext must sit in its parent */
function bldStatusFx(ext,fp,o){var g=new THREE.Group(),rnd=bldRand(o.seed||7),fx={g:g,shut:[],plate:null,steam:[],sparks:[],sp:null,dish:null};g.name="StatusFx";
  (o.doors||[]).forEach(function(d,i){var e=bldDoorAt(fp,d[0],d[1]),w=d[2],hh=d[3]||2.7,a=Math.atan2(e.nx,e.nz),geo=new THREE.BoxGeometry(w,hh,.18);geo.translate(0,-hh/2,0);
    var m=new THREE.Mesh(geo,bldShutMat());m.position.set(e.x+e.nx*.14,hh+.06,e.z+e.nz*.14);m.rotation.y=a;m.castShadow=true;g.add(m);fx.shut.push(m);
    var box=new THREE.Mesh(new THREE.BoxGeometry(w+.2,.34,.36),bldShutMat());box.position.set(e.x+e.nx*.2,hh+.2,e.z+e.nz*.2);box.rotation.y=a;g.add(box);
    if(i===0){var pw=Math.min(2.7,w*.85),ph=pw*.36,py=hh*.5,cy=bldRoofY(ext,e.x+e.nx*.55,e.z+e.nz*.55);if(cy!=null&&cy>1.2&&cy<hh+.6)py=Math.min(py,cy-.45-ph/2);py=Math.max(ph/2+.35,py);var pl=new THREE.Mesh(new THREE.PlaneGeometry(pw,ph),bldPlateMat());pl.position.set(e.x+e.nx*.26,py,e.z+e.nz*.26);pl.rotation.y=a;g.add(pl);fx.plate=pl;}});
  var cand=[],P=polyOff(fp,-2.2),bb=polyBox(P);
  for(var i=0;i<60&&cand.length<10&&o.vents;i++){var x=bb[0]+rnd()*(bb[1]-bb[0]),z=bb[2]+rnd()*(bb[3]-bb[2]);if(!pinPoly(x,z,P))continue;var y=bldRoofY(ext,x,z);if(y!=null)cand.push([x,y,z]);}
  cand.sort(function(a,b){return a[1]-b[1];});
  for(var v=0;v<(o.vents||0)&&cand.length;v++){var c=cand[Math.min(cand.length-1,Math.floor(cand.length*(.45+.3*v)))];
    for(var k=0;k<7;k++){var sp=new THREE.Sprite(new THREE.SpriteMaterial({map:bldDustTex(),color:0xe9eef4,transparent:true,opacity:0,depthWrite:false}));sp.visible=false;sp.renderOrder=3;g.add(sp);
      fx.steam.push({s:sp,x:c[0],y:c[1],z:c[2],o:k/7+v*.37,life:2.6+rnd()*.6,k:k});}}
  if(o.sparks){var e=bldDoorAt(fp,o.sparks[0],o.sparks[1]);if(!BLD_SPARKM){var sc=document.createElement("canvas");sc.width=sc.height=32;var sg=sc.getContext("2d"),sr=sg.createRadialGradient(16,16,0,16,16,15);sr.addColorStop(0,"rgba(255,255,255,1)");sr.addColorStop(.35,"rgba(255,190,90,.9)");sr.addColorStop(1,"rgba(255,120,20,0)");sg.fillStyle=sr;sg.fillRect(0,0,32,32);BLD_SPARKM=new THREE.SpriteMaterial({map:bldSRGB(new THREE.CanvasTexture(sc)),color:0xffa640,blending:THREE.AdditiveBlending,transparent:true,depthWrite:false});}
    fx.sp={x:e.x+e.nx*.7,y:1.1,z:e.z+e.nz*.7,nx:e.nx,nz:e.nz,ex:e.ex,ez:e.ez};
    for(var j=0;j<14;j++){var s2=new THREE.Sprite(BLD_SPARKM);s2.scale.setScalar(.16);s2.visible=false;s2.renderOrder=4;g.add(s2);fx.sparks.push(s2);}}
  if(o.dish&&(fx.dsp=bldDishSplit(ext,fp,o.dish.y||10.5)))fx.dish={g:fx.dsp,head:fx.dsp,tip:null};
  else if(o.dish){var cx=0,cz=0;fp.forEach(function(p){cx+=p[0];cz+=p[1];});cx/=fp.length;cz/=fp.length;var y0=bldRoofY(ext,cx,cz);y0=y0==null?6:y0;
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
  S.lamp.forEach(function(m,i){var b=m.userData.bs,bl=Math.sin(t*3.4+i*1.9)>.35?1:0;m.emissiveIntensity=b.e*lit*((1-act)+act*(.15+1.7*bl));m.color.copy(b.k).multiplyScalar(.25+.75*lit);});
  if(!fx)return;
  fx.shut.forEach(function(m){m.scale.y=Math.max(.001,shut);m.visible=shut>.01;});if(fx.plate)fx.plate.visible=shut>.85;
  fx.steam.forEach(function(p){var ph=(t/p.life+p.o)%1,op=act*.7*Math.sin(Math.PI*ph);p.s.visible=op>.01;if(!p.s.visible)return;
    p.s.position.set(p.x+Math.sin(ph*3+p.k)*.25+ph*.6,p.y+.3+ph*2.8,p.z+Math.cos(ph*2+p.k)*.2);p.s.scale.setScalar(.9+ph*2.4);p.s.material.opacity=op;});
  if(fx.sp){var P=.75,kk=Math.floor(t/P),u=(t/P)-kk,on=bldHash(kk)>.3,q=fx.sp;
    fx.sparks.forEach(function(s2,i){var a=(bldHash(kk*31+i)-.5)*2.2,sp=2.4+bldHash(kk*17+i*3)*2.6,vy=1.2+bldHash(kk*7+i*5)*2.6,tt=u*.75,f=Math.cos(a)*sp*tt,l=Math.sin(a)*sp*tt,op=act*(on?1:0)*(1-u);
      s2.visible=op>.02;if(!s2.visible)return;s2.position.set(q.x+q.nx*f+q.ex*l,Math.max(.05,q.y+vy*tt-4.9*tt*tt),q.z+q.nz*f+q.ez*l);s2.scale.setScalar(.22+.2*(1-u));});
    BLD_SPARKM.opacity=1;}
  if(fx.dish){fx.dish.head.rotation.y=spin;if(fx.dish.tip)fx.dish.tip.visible=lit>.5&&(act<.5||Math.sin(t*5)>0);}}
return {parts:bldParts,build:bldAnimBuild,demolish:bldAnimDemolish,open:bldAnimOpen,reset:bldAnimReset,fxBuild:bldFxBuild,fxDemolish:bldFxDemolish,fxDispose:bldFxDispose,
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
