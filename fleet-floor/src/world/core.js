/* core.js: the world's constants, renderer, scene, ground, build grid, building types and small helpers.
   Every world module is a plain script fragment; build.sh concatenates them, in WORLD_MODULES order, into one
   strict-mode closure after app.js, so they share one scope and nothing leaks onto window but FLEETWORLD.
   The numbers are the prototype's (fleet-world/reference/fleet/index.html), unchanged. */
var $=function(id){return document.getElementById(id);};
function esc(s){return String(s).replace(/[&<>"]/g,function(c){return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c];});}
var SC={working:"#f7bd4e",idle:"#5fce9b",asleep:"#7f97b0",silent:"#ff5147",held:"#8aa0b8",training:"#5fd6ff"};
var SWORD={working:"working",idle:"idle",asleep:"asleep",silent:"silent",held:"held",training:"training"};
var MAXSEATS=10;
var SLOTS=[["Red","#ff4646"],["Orange","#ff8f1f"],["Yellow","#ffd400"],["Lime","#95f53a"],["Mint","#2cf5a6"],["Cyan","#27d4ff"],["Blue","#3e6bff"],["Violet","#9a5cff"],["Magenta","#ff40c8"],["White","#f2f4ff"]];
/* droids by role: the model, and how far ahead of its work mark the bench edge sits */
var ROLES={builder:{file:"assets/builder.glb",edge:.45,approach:.8,name:"Builder",lab:.95},reviewer:{file:"assets/reviewer.glb",edge:.37,name:"Reviewer",lab:2.05},triage:{file:"assets/triage.glb",edge:.37,name:"Triage",lab:1.95}};
var SEATGAP=2.8,BENCH=null,ROLEM=null,ROOMKIT=null;
/* the standard crew room: inner walls at x ±14 and z ±22.7, walls 0.35 m thick; seats in cubicles at z = -8 + 3.6 k on both side walls */
var ROOM={w:38.4,d:30.5,seats:10};
var GAP=2.6,RX=ROOM.w+GAP,RZ=ROOM.d+GAP;
function slotHex(st){return st?SLOTS[st.i%10][1]:"#8aa0b8";}
/* ---------------- three.js world ---------------- */
var TER=150; /* |x|, |z| of the terrain (doc 03; the collector's TER) */
var canvas=$("world");
/* the world is the stage's own layer: in #stage (the HUD's fixed, full-screen parent), first, so the HUD sits over it
   and a click on nothing reaches the canvas */
(function(){var st=$("stage");if(st){st.insertBefore($("boxsel"),st.firstChild);st.insertBefore($("labels"),st.firstChild);st.insertBefore(canvas,st.firstChild);}})();
/* no WebGL, no world: say so and stop here (the HUD, app.js, still runs) */
(function(){var ok=false;try{var c=document.createElement("canvas");ok=!!(window.WebGLRenderingContext&&(c.getContext("webgl2")||c.getContext("webgl")));}catch(e){}
  if(!ok){$("wnogl").classList.add("on");$("wload").classList.add("off");throw new Error("Fleet World: this browser gave no WebGL context");}})();
var R=new THREE.WebGLRenderer({canvas:canvas,antialias:true});
R.setPixelRatio(Math.min(2,window.devicePixelRatio||1));R.setSize(innerWidth,innerHeight);
R.shadowMap.enabled=true;R.shadowMap.type=THREE.PCFSoftShadowMap;R.outputEncoding=THREE.sRGBEncoding;R.autoClear=false;
var scene=new THREE.Scene();scene.background=new THREE.Color(0x03060c);
var cam=new THREE.PerspectiveCamera(38,innerWidth/innerHeight,0.1,700);
var CAM={target:new THREE.Vector3(0,0,2),dist:190,goal:null,follow:null};
scene.add(new THREE.HemisphereLight(0x8fa8c8,0x0a0f18,0.7));
var sun=new THREE.DirectionalLight(0xcfe2ff,0.85);sun.position.set(22,46,18);sun.castShadow=true;
sun.shadow.mapSize.set(2048,2048);sun.shadow.normalBias=.03;sun.shadow.bias=-.0005;var sc=sun.shadow.camera;sc.left=-(RX+ROOM.w/2+4);sc.right=RX+ROOM.w/2+4;sc.top=RZ+ROOM.d/2+4;sc.bottom=-(RZ+ROOM.d/2+4);sc.near=1;sc.far=220;scene.add(sun);
/* the ground: dusty, low-contrast soil. A tileable value-noise detail map (12 m tile) times a low-frequency colour wash in the vertices */
function vnoise(n,seed){var a=new Float32Array(n*n),r=seed;for(var i=0;i<n*n;i++){r=(r*16807)%2147483647;a[i]=r/2147483647;}
  return function(x,y){var x0=Math.floor(x),y0=Math.floor(y),fx=x-x0,fy=y-y0;fx=fx*fx*(3-2*fx);fy=fy*fy*(3-2*fy);var X0=((x0%n)+n)%n,Y0=((y0%n)+n)%n,X1=(X0+1)%n,Y1=(Y0+1)%n;
    return (a[Y0*n+X0]*(1-fx)+a[Y0*n+X1]*fx)*(1-fy)+(a[Y1*n+X0]*(1-fx)+a[Y1*n+X1]*fx)*fy;};}
function groundTex(){var N=512,c=document.createElement("canvas");c.width=c.height=N;var g=c.getContext("2d"),im=g.createImageData(N,N),d=im.data;
  var O=[[4,.30],[8,.24],[16,.17],[32,.12],[64,.09],[128,.08]].map(function(q,i){var f=vnoise(q[0],97+i*31);return [f,q[0]/N,q[1]];}),seed=12345;
  for(var y=0;y<N;y++)for(var x=0;x<N;x++){var v=0;for(var i=0;i<O.length;i++)v+=O[i][0](x*O[i][1],y*O[i][1])*O[i][2];
    seed=(seed*16807)%2147483647;var gr=seed/2147483647,k=.74+.5*v+(gr-.5)*.1,j=(y*N+x)*4;
    d[j]=Math.min(255,58*k);d[j+1]=Math.min(255,53*k);d[j+2]=Math.min(255,45*k);d[j+3]=255;}
  g.putImageData(im,0,0);
  /* pebbles and small dark pits, sparse and soft */
  for(var p=0;p<900;p++){var px=Math.random()*N,py=Math.random()*N,r=.6+Math.random()*1.6,l=Math.random()<.5;g.fillStyle=l?"rgba(120,112,98,.22)":"rgba(14,13,11,.25)";g.beginPath();g.arc(px,py,r,0,7);g.fill();}
  var t=new THREE.CanvasTexture(c);t.wrapS=t.wrapT=THREE.RepeatWrapping;t.encoding=THREE.sRGBEncoding;t.anisotropy=8;return t;}
var GSZ=640,gtx=groundTex();gtx.repeat.set(GSZ/12,GSZ/12);
var ggeo=new THREE.PlaneGeometry(GSZ,GSZ,128,128),gcol=[],gn1=vnoise(16,7),gn2=vnoise(16,11);
for(var gi=0;gi<ggeo.attributes.position.count;gi++){var gx=ggeo.attributes.position.getX(gi),gy=ggeo.attributes.position.getY(gi),u=gx/GSZ*5+8,w=gy/GSZ*5+8,m=.82+.3*gn1(u,w)+.08*gn2(u*3,w*3),wm=gn2(u*.7+3,w*.7)-.5;
  gcol.push(m*(1+wm*.08),m,m*(1-wm*.1));}
ggeo.setAttribute("color",new THREE.Float32BufferAttribute(gcol,3));
var GMAC={value:null},gmat=new THREE.MeshStandardMaterial({map:gtx,vertexColors:true,roughness:1,metalness:0});
gmat.onBeforeCompile=function(sh){sh.uniforms.uMac=GMAC;sh.vertexShader=sh.vertexShader.replace("#include <common>","#include <common>\nvarying vec2 vMac;").replace("#include <begin_vertex>","#include <begin_vertex>\nvMac=uv;");
  sh.fragmentShader=sh.fragmentShader.replace("#include <common>","#include <common>\nvarying vec2 vMac;uniform sampler2D uMac;").replace("#include <map_fragment>","#include <map_fragment>\ndiffuseColor.rgb*=texture2D(uMac,vMac).rgb*2.0;");};
var ground=new THREE.Mesh(ggeo,gmat);
ground.rotation.x=-Math.PI/2;ground.receiveShadow=true;scene.add(ground);
scene.fog=new THREE.Fog(0x03060c,240,560);
/* the build grid: 1 m lines near the cursor, 10 m lines across the terrain, only while building */
var grid=new THREE.Mesh(new THREE.PlaneGeometry(2*TER+20,2*TER+20),new THREE.ShaderMaterial({transparent:true,depthWrite:false,extensions:{derivatives:true},
  uniforms:{uC:{value:new THREE.Vector2()},uR:{value:46},uCol:{value:new THREE.Color(0xd8c8a8)}},
  vertexShader:"varying vec2 vW;void main(){vec4 w=modelMatrix*vec4(position,1.);vW=w.xz;gl_Position=projectionMatrix*viewMatrix*w;}",
  fragmentShader:"uniform vec2 uC;uniform float uR;uniform vec3 uCol;varying vec2 vW;float ln(vec2 p,float s){vec2 q=p/s;vec2 g=abs(fract(q-.5)-.5)/fwidth(q);return 1.-min(min(g.x,g.y),1.);}"+
    "void main(){float f=1.-smoothstep(uR*.35,uR,length(vW-uC));float e=step(abs(vW.x),"+TER.toFixed(1)+")*step(abs(vW.y),"+TER.toFixed(1)+");float a=(ln(vW,1.)*.16*f+ln(vW,10.)*(.07+.16*f))*e;gl_FragColor=vec4(uCol,a);}"}));
grid.rotation.x=-Math.PI/2;grid.position.y=.03;grid.renderOrder=1;grid.visible=false;scene.add(grid);
var PICK=[],BLDS=[],HB={},EXTS={},OPENB=null,HOVERB=null,PLACE=null,WB={on:false,sel:null};
var CHT={lead:"planner",mechanic:"mechanic",sentinel:"sentinel"};
var BT={planner:{name:"Planner HQ",file:"assets/planner_hq",col:"#ffb050",hex:0xffb050,chair:"lead",who:"the planner"},
  sentinel:{name:"Sentinel watch",file:"assets/sentinel_watch",col:"#ff3030",hex:0xff3030,chair:"sentinel",who:"the sentinel"},
  mechanic:{name:"Mechanic shop",file:"assets/mechanic_shop",col:"#3cff64",hex:0x3cff64,chair:"mechanic",who:"the mechanic"},
  crew:{name:"Crew building",file:"assets/crew_room"}};

function mat(c,o){o=o||{};return new THREE.MeshStandardMaterial({color:c,metalness:o.m!==undefined?o.m:.4,roughness:o.r!==undefined?o.r:.6,emissive:o.e||0,emissiveIntensity:o.ei||1});}
function box(w,h,d,m){var b=new THREE.Mesh(new THREE.BoxGeometry(w,h,d),m);b.castShadow=true;b.receiveShadow=true;return b;}
function textTex(lines,w,h,opt){opt=opt||{};var c=document.createElement("canvas");c.width=w;c.height=h;var x=c.getContext("2d");
  if(opt.bg){x.fillStyle=opt.bg;x.fillRect(0,0,w,h);}
  lines.forEach(function(l){x.font=l.f;x.fillStyle=l.c;x.textAlign="center";x.textBaseline="middle";x.fillText(l.t,w/2,l.y);});
  var t=new THREE.CanvasTexture(c);t.encoding=THREE.sRGBEncoding;t.anisotropy=4;return t;}
function hex(n){return "#"+n.toString(16).padStart(6,"0");}
function tileTex(color){var c=document.createElement("canvas");c.width=c.height=256;var x=c.getContext("2d");
  x.fillStyle="#0b1420";x.fillRect(0,0,256,256);x.strokeStyle=hex(color)+"22";x.lineWidth=2;
  for(var i=0;i<=256;i+=64){x.beginPath();x.moveTo(i,0);x.lineTo(i,256);x.stroke();x.beginPath();x.moveTo(0,i);x.lineTo(256,i);x.stroke();}
  x.fillStyle="#0e1a28";x.fillRect(4,4,56,56);x.fillRect(132,132,56,56);
  var t=new THREE.CanvasTexture(c);t.wrapS=t.wrapT=THREE.RepeatWrapping;t.encoding=THREE.sRGBEncoding;return t;}
var plusTex=textTex([{t:"+",f:"300 110px 'IBM Plex Sans', sans-serif",c:"#5fce9b",y:64}],128,128);

