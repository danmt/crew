# stage 16: the other two host chairs as droids in the centre's front rooms.
# The mechanic works at its SHOP bench while it proposes a remedy; the sentinel hovers at its WATCH instrument wall while it
# diagnoses. Otherwise they idle around their own room. Click either one to open its window. The instrument screens
# pulse red while any critical finding is open.
s = open("index.html").read()
def R(a, b, n=1):
    global s
    c = s.count(a)
    assert c == n, (c, a[:90])
    s = s.replace(a, b)

R('else if(p.type==="lead")select("lead")', 'else if(p.type==="chair")openWin(p.w);else if(p.type==="lead")select("lead")')
R('    g.add(k);}).catch(function(e){console.error(e);});\n  glbFromJson("m/leader.json")',
  '    g.add(k);instMats(k);}).catch(function(e){console.error(e);});\n  chLoad(g);\n  glbFromJson("m/leader.json")')
R('function ldGo(x,z,rot,mode){', r'''/* ---------------- the mechanic and the sentinel ---------------- */
var CH={},INST=[];
function instMats(k){k.traverse(function(o){if(!o.isMesh)return;o.material=[].concat(o.material).map(function(m){if(!/^Instrument\d$/.test(m.name))return m;m=m.clone();INST.push([m,m.emissiveIntensity||1,m.emissive.clone()]);return m;});if(o.material.length===1)o.material=o.material[0];});}
var CHDEF={mechanic:{file:"m/mechanic.json",o:function(){return MECH;},glow:0x3cff64,walk:.6,run:2.44},sentinel:{file:"m/sentinel.json",o:function(){return SENT;},glow:0xff3030,walk:1.0,run:3.0}};
function chLoad(g){Object.keys(CHDEF).forEach(function(k){var D=CHDEF[k],L=BRIDGE[k];if(!L)return;
  glbFromJson(D.file).then(function(M){var c=THREE.SkeletonUtils.clone(M.scene),EM=[];
    c.traverse(function(o){if(!o.isMesh)return;o.castShadow=true;o.frustumCulled=false;o.userData.pick={type:"chair",w:k};PICK.push(o);
      o.material=[].concat(o.material).map(function(m){var em=m.emissiveMap||m.emissive&&m.emissive.getHex();if(!m.userData.slotTint&&!em)return m;m=m.clone();if(m.userData.slotTint)m.emissive.set(D.glow);EM.push([m,m.emissiveIntensity]);return m;});if(o.material.length===1)o.material=o.material[0];});
    var root=new THREE.Group();root.add(c);g.add(root);var p0=L.podMark;root.position.set(p0[0],0,p0[1]);root.rotation.y=p0[2];
    var h=new THREE.Mesh(new THREE.PlaneGeometry(2.4,2.4),new THREE.MeshBasicMaterial({map:haloTex(),color:D.glow,transparent:true,opacity:0,depthWrite:false,blending:THREE.AdditiveBlending}));h.rotation.x=-Math.PI/2;h.position.y=.03;root.add(h);
    var C={k:k,D:D,L:L,root:root,em:EM,emk:1,halo:h,mixer:new THREE.AnimationMixer(c),actions:{},cur:null,path:[],mode:null,wait:0,t:0};
    M.animations.forEach(function(cl){C.actions[cl.name]=C.mixer.clipAction(cl);});
    if(C.actions.Death){C.actions.Death.setLoop(THREE.LoopOnce,1);C.actions.Death.clampWhenFinished=true;}
    CH[k]=C;}).catch(function(e){console.error(e);});});}
function chClip(C,n){if(C.cur===n||!C.actions[n])return;var a=C.actions[n];a.reset().play();if(C.cur&&C.actions[C.cur])C.actions[C.cur].crossFadeTo(a,.3,false);C.cur=n;}
function chGo(C,x,z,rot,mode){C.path=bridgePath([C.root.position.x,C.root.position.z],[x,z]);C.goalRot=rot;C.mode=mode;C.arrived=false;}
function chTick(dt){var crit=SUST.findings.some(function(f){return f.sev==="critical";});
  INST.forEach(function(e,i){var m=e[0];if(crit){m.emissive.setRGB(1,.12,.1);m.emissiveIntensity=e[1]*(1.1+.9*Math.max(0,Math.sin(acc*5+i*.8)));}else{m.emissive.copy(e[2]);m.emissiveIntensity=e[1]*(.85+.15*Math.sin(acc*1.3+i));}});
  Object.keys(CH).forEach(function(k){var C=CH[k],o=C.D.o(),L=C.L,st=o.state;C.t+=dt;
    if(st==="silent"){if(C.mode!=="dead"){C.path=[];C.mode="dead";}}
    else if(st==="working"){var w=L.workMark;if(C.mode!=="work")chGo(C,w[0],w[1],w[2],"work");}
    else if(st==="asleep"){var p=L.podMark;if(C.mode!=="sleep")chGo(C,p[0],p[1],p[2],"sleep");}
    else if(C.mode!=="spot"||C.arrived&&C.wait<=0){var sp=L.spots[Math.floor(Math.random()*L.spots.length)];chGo(C,sp[1],sp[2],sp[3],"spot");C.wait=sp[5][0]+Math.random()*(sp[5][1]-sp[5][0]);}
    var p=C.root.position,run=C.mode==="work"&&C.path.length>0;
    if(C.path.length){var q=C.path[0],dx=q[0]-p.x,dz=q[1]-p.z,d=Math.hypot(dx,dz),v=(run&&C.actions.Run?C.D.run:C.D.walk)*dt;
      if(d<=v){p.x=q[0];p.z=q[1];C.path.shift();}else{p.x+=dx/d*v;p.z+=dz/d*v;var tr=Math.atan2(dx,dz),dr=Math.atan2(Math.sin(tr-C.root.rotation.y),Math.cos(tr-C.root.rotation.y));C.root.rotation.y+=dr*Math.min(1,dt*6);}
      chClip(C,run&&C.actions.Run?"Run":"Walk");}
    else{C.arrived=true;var dr=Math.atan2(Math.sin(C.goalRot-C.root.rotation.y),Math.cos(C.goalRot-C.root.rotation.y));C.root.rotation.y+=dr*Math.min(1,dt*5);
      chClip(C,C.mode==="dead"?"Death":C.mode==="work"?"Working":C.mode==="sleep"?"Sleep":"Idle");if(C.mode==="spot")C.wait-=dt;}
    C.mixer.update(dt);
    var tk=C.mode==="sleep"&&!C.path.length?.05:C.mode==="dead"?.03:st==="working"?1.4:1;C.emk+=(tk-C.emk)*Math.min(1,dt*2);C.em.forEach(function(e){e[0].emissiveIntensity=e[1]*C.emk;});
    var on=st==="working"&&!C.path.length;C.halo.material.opacity=on?.45+.2*Math.sin(C.t*3.2):0;});}
window.__CHDBG=function(){var o={};Object.keys(CH).forEach(function(k){var C=CH[k];o[k]={mode:C.mode,pos:[+C.root.position.x.toFixed(2),+C.root.position.z.toFixed(2)],clip:C.cur,state:C.D.o().state,path:C.path.length};});o.inst=INST.length;return o;};
function ldGo(x,z,rot,mode){''')
R('  if(!LD)return;LD.t+=dt;ldPlan();', '  chTick(dt);\n  if(!LD)return;LD.t+=dt;ldPlan();')
open("index.html", "w").write(s)
print("stage16 ok")
