# stage 8: the lead's FLAG-1 bridge north of the rooms, with the leader droid (ADMIRAL LD-01) living in it.
# One per host, reserved fleet "lead". Command brass, no slot colour. Offline it sleeps at attention in its pod with its optics dark.
# Click the bridge or the leader: the Host panel opens on the Lead tab.
import json
s = open("index.html").read()
def R(a, b, n=1):
    global s
    c = s.count(a)
    assert c == n, (c, a[:90])
    s = s.replace(a, b)
BL = json.load(open("../room/outB/bridge_layout.json"))
keep = {k: BL[k] for k in ("W", "D", "F", "fleetPanels", "workMark", "podMark", "spots", "walls", "door", "doorIn", "sweepAxis", "mechanic", "sentinel", "instruments", "rooms", "doors") if k in BL}

R('var HOSTTAB="sched";', 'var HOSTTAB="sched";var BRIDGE=' + json.dumps(keep, separators=(",", ":")) + ';BRIDGE.x=0;BRIDGE.z=0;BRIDGE.S=1;')

# minimap and camera reach the bridge
R('MB={x0:-48,x1:48,z0:-49.5,z1:49.5}', 'MB={x0:-48,x1:48,z0:-67,z1:49.5}')
R('CAM.target.z=Math.max(-51,Math.min(51,CAM.target.z));', 'CAM.target.z=Math.max(-66,Math.min(51,CAM.target.z));')
R('  MINI={s:s,ox:ox,oz:oz};', '''  x.strokeStyle="#ffb050";x.lineWidth=1.2;x.strokeRect(X(BRIDGE.x-BRIDGE.W*BRIDGE.S),Z(BRIDGE.z-BRIDGE.D*BRIDGE.S),2*BRIDGE.W*BRIDGE.S*s,2*BRIDGE.D*BRIDGE.S*s);x.fillStyle="#ffb050";x.font="600 8px 'IBM Plex Mono', monospace";x.fillText("lead",X(BRIDGE.x-BRIDGE.W*BRIDGE.S)+3,Z(BRIDGE.z-BRIDGE.D*BRIDGE.S)+9);
  if(LD&&LD.root){x.beginPath();x.arc(X(LD.root.position.x),Z(LD.root.position.z),2.2,0,7);x.fill();}
  MINI={s:s,ox:ox,oz:oz};''')

R('/* ---------------- selection: none → room → member, Esc goes back up ---------------- */', r'''/* ---------------- the lead's bridge and the leader droid ---------------- */
var LD=null,BRASS=0xffb050;
function bridgeNav(){var W=BRIDGE.W,D=BRIDGE.D,c=.25,nx=Math.round(2*W/c),nz=Math.round(2*D/c),bl=new Uint8Array(nx*nz),r=.42;
  BRIDGE.walls.forEach(function(q){for(var j=Math.max(0,Math.floor((q[2]-r+D)/c));j<Math.min(nz,Math.ceil((q[3]+r+D)/c));j++)for(var i=Math.max(0,Math.floor((q[0]-r+W)/c));i<Math.min(nx,Math.ceil((q[1]+r+W)/c));i++)bl[j*nx+i]=1;});
  return {nx:nx,nz:nz,c:c,bl:bl};}
function bridgePath(a,b){var N=BRIDGE.nav||(BRIDGE.nav=bridgeNav()),W=BRIDGE.W,D=BRIDGE.D,c=N.c;
  function ix(p){return Math.max(0,Math.min(N.nz-1,Math.floor((p[1]+D)/c)))*N.nx+Math.max(0,Math.min(N.nx-1,Math.floor((p[0]+W)/c)));}
  var s0=ix(a),g=ix(b),dist=new Float32Array(N.nx*N.nz).fill(1e9),from=new Int32Array(N.nx*N.nz).fill(-1),open=[s0];dist[s0]=0;
  while(open.length){var bi=0;for(var k=1;k<open.length;k++)if(dist[open[k]]<dist[open[bi]])bi=k;var cur=open.splice(bi,1)[0];if(cur===g)break;
    var cx=cur%N.nx,cz=(cur/N.nx)|0;for(var dz=-1;dz<=1;dz++)for(var dx=-1;dx<=1;dx++){if(!dx&&!dz)continue;var x=cx+dx,z=cz+dz;if(x<0||z<0||x>=N.nx||z>=N.nz)continue;var n=z*N.nx+x;
      if(N.bl[n]&&n!==g)continue;if(dx&&dz&&(N.bl[cz*N.nx+x]||N.bl[z*N.nx+cx]))continue;var nd=dist[cur]+(dx&&dz?1.414:1);if(nd<dist[n]){if(dist[n]>=1e9)open.push(n);dist[n]=nd;from[n]=cur;}}}
  var pts=[],k2=g;while(k2>=0&&k2!==s0){pts.push([(k2%N.nx+.5)*c-W,(((k2/N.nx)|0)+.5)*c-D]);k2=from[k2];}pts.reverse();
  var out=[],step=0;for(var i=0;i<pts.length;i++){if(++step>=4||i===pts.length-1){out.push(pts[i]);step=0;}}out.push([b[0],b[1]]);return out;}
function buildBridge(){
  var g=new THREE.Group();g.position.set(BRIDGE.x,0,BRIDGE.z);g.scale.setScalar(BRIDGE.S);scene.add(g);BRIDGE.group=g;
  var hit=new THREE.Mesh(new THREE.BoxGeometry(2*BRIDGE.W,.3,2*BRIDGE.D),new THREE.MeshBasicMaterial({visible:false}));hit.position.y=.15;hit.userData.pick={type:"lead"};g.add(hit);PICK.push(hit);
  BRIDGE.lab=document.createElement("div");BRIDGE.lab.className="lab room on";BRIDGE.lab.style.color="#ffb050";$("labels").appendChild(BRIDGE.lab);
  glbFromJson("m/bridge.json").then(function(K){var k=K.scene;
    BRIDGE.trim=new THREE.MeshStandardMaterial({color:0x050505,emissive:BRASS,emissiveIntensity:.8});
    BRIDGE.seat=new THREE.MeshStandardMaterial({color:0x050505,emissive:BRASS,emissiveIntensity:1.2});
    BRIDGE.holo=new THREE.MeshBasicMaterial({color:BRASS,transparent:true,opacity:.25,blending:THREE.AdditiveBlending,depthWrite:false,side:THREE.DoubleSide});
    k.traverse(function(o){if(o.name==="Sweep")BRIDGE.sweep=o;if(!o.isMesh)return;o.receiveShadow=true;o.castShadow=true;
      o.material=[].concat(o.material).map(function(m){return m.name==="RoomTint"?BRIDGE.trim:/^Seat\d$/.test(m.name)?BRIDGE.seat:m.name==="Holo"?BRIDGE.holo:/^FleetPanel\d$/.test(m.name)?fleetPanelMat(+m.name.slice(10),m):m;});if(o.material.length===1)o.material=o.material[0];});
    g.add(k);}).catch(function(e){console.error(e);});
  glbFromJson("m/leader.json").then(function(M){
    var c=THREE.SkeletonUtils.clone(M.scene),EM=[];
    var EMB=[];
    c.traverse(function(o){if(!o.isMesh)return;o.castShadow=true;o.frustumCulled=false;o.userData.pick={type:"lead"};PICK.push(o);
      o.material=[].concat(o.material).map(function(m){if(m.name==="CigarEmber"){m=m.clone();EMB.push([m,m.emissiveIntensity||1]);return m;}var em=m.emissiveMap||m.emissive&&m.emissive.getHex();if(!m.userData.slotTint&&!em)return m;m=m.clone();if(m.userData.slotTint)m.emissive.set(BRASS);EM.push([m,m.emissiveIntensity]);return m;});if(o.material.length===1)o.material=o.material[0];});
    var root=new THREE.Group();root.add(c);g.add(root);
    window.__LDDBG=function(){return {tip:!!(LD&&LD.tip),ember:LD?LD.ember.length:0,smoke:SMOKE.filter(function(x){return x.alive;}).length,mode:LD&&LD.mode,state:LEAD.state,op:SMOKE.length?SMOKE[0].material.opacity:null,pos:SMOKE.length?SMOKE[0].position.toArray():null};};
    LD={tip:c.getObjectByName("CigarTip"),ember:EMB,root:root,em:EM,emk:1,mixer:new THREE.AnimationMixer(c),actions:{},cur:null,path:[],mode:null,t:0,wait:0,fy:0};
    M.animations.forEach(function(cl){LD.actions[cl.name]=LD.mixer.clipAction(cl);});
    var h=new THREE.Mesh(new THREE.PlaneGeometry(1.7,1.7),new THREE.MeshBasicMaterial({map:haloTex(),color:BRASS,transparent:true,opacity:.5,depthWrite:false,blending:THREE.AdditiveBlending}));
    h.rotation.x=-Math.PI/2;h.position.y=.215;h.renderOrder=2;root.add(h);LD.halo=h;
    var pm=BRIDGE.podMark;root.position.set(pm[0],.2,pm[1]);root.rotation.y=pm[2];
    LD.lab=document.createElement("div");LD.lab.className="lab name on";LD.lab.style.setProperty("--sc","#ffb050");$("labels").appendChild(LD.lab);
    LD.say=document.createElement("div");LD.say.className="lab say";$("labels").appendChild(LD.say);
  }).catch(function(e){console.error(e);toast("The leader model did not load","bad");});}
/* the four fleet status panels (and the table's liaison screens) glow in the colours of the fleets around the bridge: N, W, E, S */
BRIDGE.panels=[];function fleetPanelMat(i,m){var Z=ZONES[i];if(!Z)return m;var k=BRIDGE.panels[i];if(k)return k;k=m.clone();k.emissive=new THREE.Color(Z.color);k.emissiveIntensity=Math.max(1,m.emissiveIntensity||1);BRIDGE.panels[i]=k;return k;}
function ldClip(n,f){if(!LD||!LD.actions[n])return;var a=LD.actions[n];if(a===LD.cur)return;a.reset().fadeIn(f||.3).play();if(LD.cur)LD.cur.fadeOut(f||.3);LD.cur=a;}
function ldGo(x,z,rot,mode){LD.path=bridgePath([LD.root.position.x,LD.root.position.z],[x,z]);LD.goalRot=rot;LD.mode=mode;LD.arrived=false;}
/* what the lead does: working at its chart bench, idle around the bridge, offline asleep at attention in its pod */
function ldPlan(){var st=LEAD.state;
  if(st==="working"){var w=BRIDGE.workMark;if(LD.mode!=="work")ldGo(w[0],w[1],w[2],"work");}
  else if(st==="asleep"){var p=BRIDGE.podMark;if(LD.mode!=="sleep")ldGo(p[0],p[1],p[2],"sleep");}
  else if(LD.mode!=="spot"||LD.arrived&&LD.wait<=0){var sp=BRIDGE.spots[Math.floor(Math.random()*BRIDGE.spots.length)];ldGo(sp[1],sp[2],sp[3],"spot");LD.wait=sp[5][0]+Math.random()*(sp[5][1]-sp[5][0]);}}
var LEADT=0;
function leadTick(dt){
  if(!BRIDGE.group){buildBridge();schedTick(false);paintAll(true);}
  if(BRIDGE.sweep)BRIDGE.sweep.rotation.y-=dt*.9;
  if(BRIDGE.trim)BRIDGE.trim.emissiveIntensity=(.8+(HOVERZ==="lead"?.5+.25*Math.sin(acc*4):0))*(LEAD.state==="asleep"?.45:1);
  /* the lead's own day: work, a turn around the bridge, now and then offline until its next wake */
  LEADT-=dt;if(LEADT<=0){var r=Math.random(),was=LEAD.state;LEAD.state=r<.55?"working":r<.85?"idle":"asleep";LEADT=LEAD.state==="asleep"?22:35+Math.random()*20;
    if(LEAD.state==="working"&&was!=="working"){var w=["escalation#site#1214 · cross-repo blocker","log#58 · weekly digest","plan#daily · today's order","a Message from you"][Math.floor(Math.random()*4)];LEAD.doing="woke on "+w;}
    if(LEAD.state!==was&&$("hostp")&&$("hostp").classList.contains("on")&&HOSTTAB==="lead")paintHostP();}
  if(!LD)return;LD.t+=dt;ldPlan();
  var p=LD.root.position;
  if(LD.path.length){var q=LD.path[0],dx=q[0]-p.x,dz=q[1]-p.z,d=Math.hypot(dx,dz),v=1.15*dt;
    if(d<=v){p.x=q[0];p.z=q[1];LD.path.shift();}else{p.x+=dx/d*v;p.z+=dz/d*v;var tr=Math.atan2(dx,dz),dr=Math.atan2(Math.sin(tr-LD.root.rotation.y),Math.cos(tr-LD.root.rotation.y));LD.root.rotation.y+=dr*Math.min(1,dt*7);}
    ldClip("Walk");}
  else{if(!LD.arrived){LD.arrived=true;}var dr=Math.atan2(Math.sin(LD.goalRot-LD.root.rotation.y),Math.cos(LD.goalRot-LD.root.rotation.y));LD.root.rotation.y+=dr*Math.min(1,dt*5);
    ldClip(LD.mode==="work"?"Working":LD.mode==="sleep"?"Sleep":"Idle");if(LD.mode==="spot")LD.wait-=dt;}
  LD.mixer.update(dt);
  /* asleep: the crest dies and the optics go dark */
  var tk=LD.mode==="sleep"&&!LD.path.length?.04:LEAD.state==="working"?1.5+.3*Math.sin(LD.t*3):1;LD.emk+=(tk-LD.emk)*Math.min(1,dt*2);LD.em.forEach(function(e){e[0].emissiveIntensity=e[1]*LD.emk;});
  smokeTick(dt);
  var on=LEAD.state==="working"&&!LD.path.length,lv=on?1:LEAD.state==="asleep"?.3:.5,pp=on?.5+.5*Math.sin(LD.t*3.2):.5;LD.halo.material.opacity=lv*(.55+.35*pp);}
function leadLabels(){if(!BRIDGE.lab)return;var v=new THREE.Vector3(BRIDGE.x,3,BRIDGE.z-BRIDGE.D*BRIDGE.S-.6);v.project(cam);
  BRIDGE.lab.style.display=v.z<1&&CAM.dist>26?"block":"none";BRIDGE.lab.style.left=((v.x+1)/2*innerWidth)+"px";BRIDGE.lab.style.top=((1-v.y)/2*innerHeight)+"px";
  BRIDGE.lab.textContent="FLAG-1 · fleet command · the lead · "+SWORD[LEAD.state];
  if(!LD||!LD.lab)return;LD.root.getWorldPosition(v);v.y+=2.3*BRIDGE.S;v.project(cam);var vis=v.z<1,x=(v.x+1)/2*innerWidth,y=(1-v.y)/2*innerHeight,near=CAM.dist<45;
  LD.lab.style.display=vis&&(near||HOVERZ==="lead")?"block":"none";var nt='<i></i>lead <small>· ADMIRAL LD-01 · '+SWORD[LEAD.state]+'</small>';if(LD.lab._t!==nt){LD.lab.innerHTML=nt;LD.lab._t=nt;}LD.lab.style.left=x+"px";LD.lab.style.top=y+"px";
  var sy=LEAD.state==="working"&&near?esc(LEAD.doing):LEAD.proposals.some(function(p){return !p.approved;})&&near?'<b style="color:#ffb050">'+LEAD.proposals.filter(function(p){return !p.approved;}).length+' proposals</b> wait for you':"";
  LD.say.style.display=vis&&sy?"block":"none";LD.say.classList.toggle("on",!!(vis&&sy));if(sy){if(LD.say._t!==sy){LD.say.innerHTML=sy;LD.say._t=sy;}LD.say.style.left=x+"px";LD.say.style.top=(y-22)+"px";}}
/* cigar smoke: soft sprites from the CigarTip node, rising and spreading; a bigger puff now and then; a thin thread while it sleeps */
var SMOKE=[],SMOKETX=null,SMV=new THREE.Vector3();
function smokeTex(){if(SMOKETX)return SMOKETX;var c=document.createElement("canvas");c.width=c.height=64;var g=c.getContext("2d"),gr=g.createRadialGradient(32,32,2,32,32,31);
  gr.addColorStop(0,"rgba(255,255,255,.9)");gr.addColorStop(.45,"rgba(255,255,255,.35)");gr.addColorStop(1,"rgba(255,255,255,0)");g.fillStyle=gr;g.fillRect(0,0,64,64);SMOKETX=new THREE.CanvasTexture(c);return SMOKETX;}
function smokeEmit(k){var s=null;for(var i=0;i<SMOKE.length;i++)if(!SMOKE[i].alive){s=SMOKE[i];break;}
  if(!s){if(SMOKE.length>=70)return;s=new THREE.Sprite(new THREE.SpriteMaterial({map:smokeTex(),color:0xc4c8d0,transparent:true,depthWrite:false,opacity:0}));s.renderOrder=3;scene.add(s);SMOKE.push(s);}
  LD.tip.getWorldPosition(s.position);s.alive=true;s.age=0;s.seed=Math.random()*6;s.life=2.6+Math.random()*1.6;s.k=k;s.s0=.1*k;
  s.v=new THREE.Vector3((Math.random()-.5)*.08*k,.28+Math.random()*.12,(Math.random()-.5)*.08*k);s.visible=true;}
function smokeTick(dt){if(!LD||!LD.tip){return;}var asleep=LD.mode==="sleep"&&!LD.path.length;
  LD.puff=(LD.puff==null?3:LD.puff)-dt;LD.drag=Math.max(0,(LD.drag||0)-dt);
  if(LD.puff<=0&&!asleep){LD.puff=7+Math.random()*7;LD.drag=1.2;}
  /* a drag: the ember brightens, then the puff comes out */
  if(LD.drag>0&&LD.drag<.5&&!LD.puffed){LD.puffed=true;for(var i=0;i<12;i++)smokeEmit(1.7);}if(LD.drag<=0)LD.puffed=false;
  LD.sacc=(LD.sacc||0)+dt*(asleep?1.3:4.5);while(LD.sacc>1){LD.sacc--;smokeEmit(1);}
  var fl=(asleep?.35:.85)+.18*Math.sin(acc*11)+.1*Math.sin(acc*23.7)+(LD.drag>.5?1.4:0);LD.ember.forEach(function(e){e[0].emissiveIntensity=e[1]*Math.max(.15,fl)*2;});
  SMOKE.forEach(function(s){if(!s.alive)return;s.age+=dt;if(s.age>=s.life){s.alive=false;s.visible=false;return;}var t=s.age/s.life;
    s.v.x+=Math.sin(acc*.7+s.seed)*.02*dt;s.position.addScaledVector(s.v,dt);s.v.y*=1-.35*dt;s.v.x+=.05*dt;
    var sz=s.s0+t*.8*s.k;s.scale.set(sz,sz,1);s.material.opacity=Math.min(1,s.age*5)*(1-t)*(s.k>1?.6:.45);});}
function openLead(){HOSTTAB="lead";schedTick(false);$("hostp").classList.add("on");paintHostP();}
''' + '/* ---------------- selection: none → room → member, Esc goes back up ---------------- */')

# frame: tick the lead, its labels
R('  SCHED.next-=dt;if(SCHED.next<=0){SCHED.next=20;schedTick();paintAll(true);}', '  SCHED.next-=dt;if(SCHED.next<=0){SCHED.next=20;schedTick();paintAll(true);}\n  leadTick(dt);')
R('function labels(){\n', 'function labels(){\n  leadLabels();\n')
# picking: hover and click on the bridge / leader
R('HOVERZ=p&&(p.type==="zone"||p.type==="seat")?p.Z:p&&p.type==="droid"?p.d.Z:null;', 'HOVERZ=p&&(p.type==="zone"||p.type==="seat")?p.Z:p&&p.type==="droid"?p.d.Z:p&&p.type==="lead"?"lead":null;')
R('p.type==="zone"?p.Z.id+": click to see its crew":"Empty lot: click to found a room"', 'p.type==="zone"?p.Z.id+": click to see its crew":p.type==="lead"?"FLAG-1: the lead · click for its state, last decision and proposals":"Empty lot: click to found a room"')
R('else if(p.type==="lot")select("lot",p.L);\n});', 'else if(p.type==="lot")select("lot",p.L);else if(p.type==="lead")openLead();\n});')
# the room hover label must ignore the lead
R('var hz=HOVERZ&&HOVERZ!==SEL.Z?HOVERZ:null;', 'var hz=HOVERZ&&HOVERZ!=="lead"&&HOVERZ!==SEL.Z?HOVERZ:null;')
# the lead's awake time
R('var LEAD={box:"lead",agent:"lead",role:"lead",state:"working",', 'var LEAD={box:"lead",agent:"lead",role:"lead",state:"working",')
open("index.html", "w").write(s)
print("stage8 ok")
