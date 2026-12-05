# Fleet World: role droids (builder = spider, reviewer = C7 body, triage = Grok body), the standard workbench per seat,
# crew-slot glow per seat, a name label in the slot colour. Reads orig.html, writes index.html.
import sys
s = open("orig.html").read()
def R(old, new, count=1):
    global s
    n = s.count(old)
    if n != count: sys.exit(f"expected {count}x, found {n}: {old[:90]!r}")
    s = s.replace(old, new)

# ---------- scripts: meshopt decoder for the shipped models
R('<script src="https://cdn.jsdelivr.net/npm/three@0.146.0/examples/js/utils/SkeletonUtils.js"></script>',
  '<script src="https://cdn.jsdelivr.net/npm/three@0.146.0/examples/js/utils/SkeletonUtils.js"></script>\n'
  '<script src="https://cdn.jsdelivr.net/npm/three@0.146.0/examples/js/libs/meshopt_decoder.js"></script>')

# ---------- labels: name + crew-slot colour, shown whenever the camera is near
R('.lab.on{display:block}.lab.sel{border-color:var(--amber);color:var(--amber)}',
  '.lab.on{display:block}.lab.sel{border-color:var(--amber);color:var(--amber)}\n'
  '.lab.name{border-left:3px solid var(--sc,#5fd6ff);padding-left:5px}.lab.name i{display:inline-block;width:7px;height:7px;border-radius:50%;background:var(--sc);box-shadow:0 0 6px var(--sc);margin-right:5px;vertical-align:0}\n'
  '.lab.name small{color:var(--muted)}')

# ---------- seats: 10 crew slots, each with a predefined glow colour; seats 2.8 m apart (the builder spans 2.6 m)
R('var COST={cpu:2,mem:4},TRAIN_S=12,MAXSEATS=10;',
  'var COST={cpu:2,mem:4},TRAIN_S=12,MAXSEATS=10;\n'
  'var SLOTS=[["Red","#ff4646"],["Orange","#ff8f1f"],["Yellow","#ffd400"],["Lime","#95f53a"],["Mint","#2cf5a6"],["Cyan","#27d4ff"],["Blue","#3e6bff"],["Violet","#9a5cff"],["Magenta","#ff40c8"],["White","#f2f4ff"]];\n'
  '/* droids by role: the model, and how far ahead of its work mark the bench edge sits */\n'
  'var ROLES={builder:{file:"m/builder.json",edge:.45,approach:.8,name:"Builder",lab:.95},reviewer:{file:"m/reviewer.json",edge:.37,name:"Reviewer",lab:2.05},triage:{file:"m/triage.json",edge:.37,name:"Triage",lab:1.95}};\n'
  'var SEATGAP=2.8,BENCH=null,ROLEM=null;\n'
  'function slotHex(st){return st?SLOTS[st.i%10][1]:"#8aa0b8";}')
R('function roomDepth(seats){var per=Math.ceil(seats/2);return 7.2+(per-1)*2.3;}',
  'function roomDepth(seats){var per=Math.ceil(seats/2);return 7.2+(per-1)*SEATGAP;}')
# the crew room holds the full ten
R('{id:"crew",repo:"heavy-duty/crew",x:-14,z:-8,w:20,seats:8,', '{id:"crew",repo:"heavy-duty/crew",x:-14,z:-8,w:20,seats:10,')
R('Z.stations.push({i:i,x:side*(hw-1.0),z:-hd+3.6+k*2.3,side:side,used:null,reserved:false});',
  'Z.stations.push({i:i,x:side*(hw-.8),z:-hd+3.6+k*SEATGAP,side:side,used:null,reserved:false});')

# ---------- the bench per seat: x is the bench's front edge; it backs onto the side wall
a = s.index("function deskFor(Z,st){"); b = s.index("  st.desk=d;st.mon=mon;", a)
s = s[:a] + '''function deskFor(Z,st){
  /* the standard workbench: its origin is the centre of its front edge on the floor; it backs onto the side wall */
  var d=new THREE.Group();d.position.set(st.x,.2,st.z);d.rotation.y=st.side*Math.PI/2;Z.group.add(d);
  var mon={material:{emissiveIntensity:0}};
  /* the seat's floor mark: a ring and its number in the crew-slot colour */
  var sc=slotHex(st),mk=new THREE.Group();mk.position.set(st.x-st.side*1.25,.215,st.z);Z.group.add(mk);
  var sring=new THREE.Mesh(new THREE.RingGeometry(.62,.68,40),new THREE.MeshBasicMaterial({color:sc,transparent:true,opacity:.55,depthWrite:false}));sring.rotation.x=-Math.PI/2;mk.add(sring);
  var num=new THREE.Mesh(new THREE.PlaneGeometry(.5,.5),new THREE.MeshBasicMaterial({map:textTex([{t:String(st.i+1),f:"700 92px 'Chakra Petch', sans-serif",c:sc,y:64}],128,128),transparent:true,depthWrite:false,opacity:.8}));
  num.rotation.x=-Math.PI/2;num.rotation.z=st.side*Math.PI/2;num.position.set(-st.side*1.0,.002,0);mk.add(num);
''' + s[b:]
R('  st.desk=d;st.mon=mon;', '  st.desk=d;st.mon=mon;fitBench(st);')
R('  var m=new THREE.Group();m.position.set(st.x-st.side*.95,.22,st.z);Z.group.add(m);',
  '  var m=new THREE.Group();m.position.set(st.x-st.side*1.3,.22,st.z);Z.group.add(m);')
R('function syncSeat(st){',
  '''function fitBench(st){
  if(!st.desk||(st.desk.children.length&&!st.desk.children[0].userData.ph))return;
  if(!BENCH){var ph=box(.6,.7,1.2,mat(0x162130,{m:.5,r:.5}));ph.position.set(0,.35,.3);ph.rotation.y=Math.PI/2;ph.userData.ph=true;st.desk.add(ph);return;}
  st.desk.clear();var b=THREE.SkeletonUtils.clone(BENCH.scene);
  b.traverse(function(o){if(!o.isMesh)return;o.castShadow=true;o.receiveShadow=true;
    o.material=[].concat(o.material).map(function(m){if(m.name==="Screen"){m=m.clone();st.mon={material:m};}return m;});if(o.material.length===1)o.material=o.material[0];});
  st.desk.add(b);}
function syncSeat(st){''')

# ---------- loading the role models and the bench
R("var DROIDS=[],MODEL=null;", '''var DROIDS=[],MODEL=null;
function glbFromJson(url){return fetch(url).then(function(r){if(!r.ok)throw new Error(url+" "+r.status);return r.json();}).then(function(o){
  var bin=Uint8Array.from(atob(o.bin64),function(c){return c.charCodeAt(0);}),js=new TextEncoder().encode(JSON.stringify(o.gltf));
  var jl=js.length+((4-js.length%4)%4),bl=bin.length+((4-bin.length%4)%4),tot=28+jl+bl,buf=new ArrayBuffer(tot),dv=new DataView(buf),u8=new Uint8Array(buf);
  dv.setUint32(0,0x46546C67,true);dv.setUint32(4,2,true);dv.setUint32(8,tot,true);dv.setUint32(12,jl,true);dv.setUint32(16,0x4E4F534A,true);u8.set(js,20);u8.fill(0x20,20+js.length,20+jl);
  dv.setUint32(20+jl,bl,true);dv.setUint32(24+jl,0x004E4942,true);u8.set(bin,28+jl);
  var l=new THREE.GLTFLoader();l.setMeshoptDecoder(MeshoptDecoder);
  return new Promise(function(ok,fail){l.parse(buf,new URL("m/",location.href).href,ok,fail);});});}
function loadCrew(){
  var keys=Object.keys(ROLES);
  Promise.all(keys.map(function(k){return glbFromJson(ROLES[k].file);}).concat([glbFromJson("m/workbench.json")])).then(function(gs){
    BENCH=gs.pop();ROLEM={};keys.forEach(function(k,i){ROLEM[k]=gs[i];});SNAP={};
    ZONES.forEach(function(Z){Z.stations.forEach(fitBench);});
    if(!MODEL)DROIDS.forEach(swapBody);paintAll();
  }).catch(function(e){console.error(e);toast("The droid models did not load: the placeholders stay","bad");});}''')

R('function swapBody(d){\n  d.root.remove(d.body);',
  '''function roleBody(d){
  var M=ROLEM[d.u.role]||ROLEM.reviewer,c=THREE.SkeletonUtils.clone(M.scene),sc=slotHex(d.st),g=new THREE.Group();
  c.traverse(function(o){if(!o.isMesh)return;o.castShadow=true;o.receiveShadow=true;o.frustumCulled=false;
    o.material=[].concat(o.material).map(function(m){if(!m.userData.slotTint)return m;m=m.clone();m.emissive.set(sc);return m;});if(o.material.length===1)o.material=o.material[0];});
  g.add(c);d.root.remove(d.body);d.body=g;d.root.add(g);d.mixer=new THREE.AnimationMixer(c);d.actions={};d.cur=null;d.ph="floor";
  M.animations.forEach(function(cl){d.actions[cl.name]=d.mixer.clipAction(cl);});
  ["Death","ClimbUp","ClimbDown"].forEach(function(n){var a=d.actions[n];if(a){a.setLoop(THREE.LoopOnce);a.clampWhenFinished=true;}});}
function swapBody(d){
  if(!MODEL&&ROLEM)return roleBody(d);
  d.root.remove(d.body);''')
R('  if(MODEL)swapBody(d);', '  if(MODEL||ROLEM)swapBody(d);')
R('function playClip(d,want){\n  if(!d.mixer)return;',
  '''var CLIPOF={walk:"Walk",work:"Working",idle:"Idle",death:"Death",climbup:"ClimbUp",climbdown:"ClimbDown"};
function playClip(d,want,fade){
  if(!d.mixer)return;
  if(d.actions[CLIPOF[want]]){var b=d.actions[CLIPOF[want]];if(b===d.cur)return;b.reset();if(fade===0){if(d.cur)d.cur.stop();b.play();}else{b.fadeIn(fade||.25).play();if(d.cur)d.cur.fadeOut(fade||.25);}d.cur=b;return;}''')

# ---------- snapshots for the cards: the role model, posed on a clip frame
R('''function snap(agent,state){
  var key=agent+"|"+state+"|"+(MODEL?"glb":"base");if(SNAP[key])return SNAP[key];''',
  '''function snap(role,state){
  var agent=role,key=role+"|"+state+"|"+(MODEL?"glb":ROLEM?"roles":"base");if(SNAP[key])return SNAP[key];''')
R('''  if(MODEL){var c=THREE.SkeletonUtils.clone(MODEL.scene);c.scale.setScalar(MODEL.scale);c.position.y=-MODEL.minY*MODEL.scale;g=new THREE.Group();g.add(c);}''',
  '''  if(MODEL){var c=THREE.SkeletonUtils.clone(MODEL.scene);c.scale.setScalar(MODEL.scale);c.position.y=-MODEL.minY*MODEL.scale;g=new THREE.Group();g.add(c);}
  else if(ROLEM&&ROLEM[role]){var M=ROLEM[role],c2=THREE.SkeletonUtils.clone(M.scene),mx=new THREE.AnimationMixer(c2),cn=state==="silent"?"Death":state==="working"?"Working":"Idle",cl=M.animations.filter(function(a){return a.name===cn;})[0];
    if(cl){var ac=mx.clipAction(cl);ac.play();mx.setTime(state==="silent"?cl.duration-.01:.4);}
    g=new THREE.Group();g.add(c2);if(role==="builder"){g.scale.setScalar(.62);g.position.set(0,.1,-.15);}else g.scale.setScalar(.9);}''')
R('''  if(!MODEL)g.traverse(function(o){if(o.geometry)o.geometry.dispose();if(o.material)o.material.dispose();});''',
  '''  if(!MODEL&&!ROLEM)g.traverse(function(o){if(o.geometry)o.geometry.dispose();if(o.material)o.material.dispose();});''')
R("snap(u.agent,u.state)", "snap(u.role,u.state)")
R('snap(e.agent,"idle")', 'snap(e.role,"idle")')

# ---------- movement and clips: humanoids stand at their mark; the builder walks to its approach mark and climbs
R('''  if(u.state==="working"&&d.st)goal=[d.st.x-d.st.side*.95,d.st.z];''',
  '''  var RO=ROLEM?ROLES[u.role]:null,climber=!!(RO&&RO.approach&&d.actions&&d.actions.ClimbUp),bx=d.st?d.st.x:0;
  var workX=d.st?bx-d.st.side*(RO?RO.edge:.95):0,appX=climber?workX-d.st.side*RO.approach:workX;
  if(d.ph&&d.ph!=="floor"){benchPhase(d,dt,workX,appX);return finishDroid(d,dt,false,true);}
  if(u.state==="working"&&d.st)goal=[appX,d.st.z];''')
R('''    if(dist>.08){var sp=Math.min(dist,1.7*dt);''', '''    if(dist>.08){var sp=Math.min(dist,(u.role==="builder"?1.25:1.4)*dt);''')
R('''  DROIDS.forEach(function(o){if(o===d||o.Z!==Z)return;''',
  '''  var atDesk=u.state==="working"&&arrive;
  if(!atDesk)DROIDS.forEach(function(o){if(o===d||o.Z!==Z||(o.ph&&o.ph!=="floor"))return;''')
R('''  if(arrive&&u.state==="working"&&d.st){var want2=d.st.side>0?Math.PI/2:-Math.PI/2;r.rotation.y+=(want2-r.rotation.y)*Math.min(1,dt*6);}''',
  '''  if(arrive&&u.state==="working"&&d.st){var want2=d.st.side>0?Math.PI/2:-Math.PI/2,dr=((want2-r.rotation.y+Math.PI*3)%(Math.PI*2))-Math.PI;r.rotation.y+=dr*Math.min(1,dt*6);
    /* the builder: facing its bench on the approach mark, it climbs on. ClimbUp starts 0.8 m behind its root, so the root jumps to the work mark */
    if(climber&&Math.abs(dr)<.04){r.rotation.y=want2;r.position.x=workX;r.position.z=d.st.z;d.ph="up";playClip(d,"climbup",0);}}
  return finishDroid(d,dt,moving,arrive);
}
function benchPhase(d,dt,workX,appX){
  var u=d.u,a=d.cur,done=a&&a.time>=a.getClip().duration-1e-3,frozen=u.state==="silent"||u.state==="held";
  d.mixer.timeScale=frozen?0:1;
  if(d.ph==="up"&&done)d.ph="bench";
  if(d.ph==="bench"){if(u.state==="working")playClip(d,"work",.2);else if(!frozen){d.ph="down";playClip(d,"climbdown",.2);}}
  else if(d.ph==="down"&&done){d.ph="floor";d.root.position.x=appX;playClip(d,"idle",0);}
}
function finishDroid(d,dt,moving,arrive){
  var u=d.u,r=d.root,P=d.body.userData.parts||null,onBench=d.ph&&d.ph!=="floor";''')
R('''  if(d.mixer){d.mixer.update(dt);playClip(d,moving?"walk":u.state==="working"&&arrive?"work":"idle");}''',
  '''  if(d.mixer){
    if(!onBench){d.mixer.timeScale=u.state==="held"?0:u.state==="asleep"?.35:1;
      playClip(d,u.state==="silent"?"death":moving?"walk":u.state==="working"&&arrive&&!(ROLEM&&ROLES[u.role].approach)?"work":"idle");}
    d.mixer.update(dt);}''')
R('''  if(d.st&&d.st.mon)d.st.mon.material.emissiveIntensity=u.state==="working"&&arrive?''',
  '''  if(d.st&&d.st.mon)d.st.mon.material.emissiveIntensity=u.state==="working"&&(arrive||onBench)?''')
R('''  }else d.body.position.y=u.state==="asleep"?-.1:0;
}''', '''  }else d.body.position.y=u.state==="asleep"&&!d.mixer?-.1:0;
}''')

# ---------- name labels: always on when near, in the seat's slot colour
R('''    var showN=vis&&(sel||d===HOVER||d===HILITE||KEYS.alt);d.label.classList.toggle("on",showN);d.label.classList.toggle("sel",sel);
    if(showN){var nt=esc(u.box)+' <small>· '+SWORD[u.state]+'</small>';''',
  '''    var showN=vis&&(sel||d===HOVER||d===HILITE||KEYS.alt||near);d.label.classList.toggle("on",showN);d.label.classList.toggle("sel",sel);d.label.classList.add("name");d.label.style.setProperty("--sc",slotHex(d.st));
    if(showN){var nt='<i></i>'+esc(u.box)+' <small>· '+(d.st?"seat "+(d.st.i+1)+" · ":"")+SWORD[u.state]+'</small>';''')
R('''  DROIDS.forEach(function(d){var u=d.u,sel=SEL.ds.indexOf(d)>=0;d.root.getWorldPosition(labPos);labPos.y+=1.9;''',
  '''  DROIDS.forEach(function(d){var u=d.u,sel=SEL.ds.indexOf(d)>=0;d.root.getWorldPosition(labPos);labPos.y+=ROLEM?ROLES[u.role].lab+(d.ph&&d.ph!=="floor"?.55:0):1.9;''')

# ---------- the console: the selected droid's colour is its seat's slot colour; its role leads
R('''function accent(){var d=one();return d?VCS[d.u.agent]:''', '''function accent(){var d=one();return d?slotHex(d.st):''')
R('''<b style="color:'+VCS[u.agent]+'">'+esc(u.box)+'</b><small>'+u.agent+' · '+u.role+' · '+d.Z.repo+' · seat '+(d.st?d.st.i+1:"—")+'</small>''',
  '''<b style="color:'+slotHex(d.st)+'">'+esc(u.box)+'</b><small>'+ROLES[u.role].name+' droid · '+u.agent+' · '+d.Z.repo+' · seat '+(d.st?(d.st.i+1)+' '+SLOTS[d.st.i%10][0].toLowerCase():"—")+'</small>''')
R('''<span class="av" style="color:'+VCS[u.agent]+'">'+u.agent[0].toUpperCase()+'</span>''',
  '''<span class="av" style="color:'+slotHex(d.st)+'">'+u.role[0].toUpperCase()+'</span>''')
R('''+'<b>'+esc(u.box)+'</b><small>'+esc(doingText(u))+'</small></button>';}''',
  '''+'<b style="color:'+slotHex(d.st)+'">'+esc(u.box)+'</b><small>'+esc(doingText(u))+'</small></button>';}''')
# the portrait: the builder is low and wide
R('''portraitCam.position.set(tmp.x+vx/vl*2.3,tmp.y+1.55,tmp.z+vz/vl*2.3);portraitCam.lookAt(tmp.x,tmp.y+0.95,tmp.z);''',
  '''var bld=d.u.role==="builder"&&ROLEM,up=d.ph&&d.ph!=="floor"?.4:0;portraitCam.position.set(tmp.x+vx/vl*(bld?3.6:2.6),tmp.y+(bld?2.1:1.75)+up,tmp.z+vz/vl*(bld?3.6:2.6));portraitCam.lookAt(tmp.x,tmp.y+(bld?.45:1.05)+up,tmp.z);''')
# room light: a little more fill so dark hulls read
R('scene.add(new THREE.HemisphereLight(0x6f8fb0,0x03060c,0.38));', 'scene.add(new THREE.HemisphereLight(0x8fa8c8,0x0a0f18,0.7));')
# help text
R('<li><span class="dot" style="background:#f7bd4e"></span>Working: at its desk, typing.</li>',
  '<li><span class="dot" style="background:#f7bd4e"></span>Working: at its bench. The builder climbs onto it.</li>')
R("paintSteps();paintAll();\nrequestAnimationFrame(frame);", "paintSteps();paintAll();loadCrew();\nrequestAnimationFrame(frame);")
open("index.html", "w").write(s)
print("patched", len(s))
# a link can open on a room: #room-1 … #room-9, optionally with a zoom: #room-1@18
s = open("index.html").read()
R("paintSteps();paintAll();loadCrew();", '''paintSteps();paintAll();loadCrew();
(function(){var m=location.hash.match(/^#room-(\\d)(?:@(\\d+))?(?::(-?[\\d.]+),(-?[\\d.]+))?$/);if(m&&ZONES[+m[1]-1]){var Z=ZONES[+m[1]-1];CAM.target.set(Z.x+(+m[3]||0),0,Z.z+1+(+m[4]||0));CAM.dist=m[2]?+m[2]:30;select("zone",Z);}})();''')
open("index.html", "w").write(s)
print("hash ok")
