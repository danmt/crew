# Fleet World, stage 3: room kit v2 (cubicles, 24 m deep, variants), deep room colours, collisions and routing,
# a glow overlay on the droid under the pointer. Runs after patch.py and patch2.py on index.html.
import sys
s = open("index.html").read()
def R(old, new, count=1):
    global s
    n = s.count(old)
    if n != count: sys.exit(f"expected {count}x, found {n}: {old[:110]!r}")
    s = s.replace(old, new)

# ---------- room size, site plan, colours
R('var ROOM={w:15.35,d:20.35,seats:10};', 'var ROOM={w:15.35,d:24.35,seats:10};')
R('/* the standard crew room: inner walls at x ±7.5 and z ±10,', '/* the standard crew room: inner walls at x ±7.5 and z ±12,')
R('seats at z = -6.8 + 2.8 k on both side walls */', 'seats in cubicles at z = -8 + 3.6 k on both side walls */')
for old, new in [('x:-19,z:-12,w:ROOM.w', 'x:-19,z:-14,w:ROOM.w'), ('x:0,z:-12,w:ROOM.w', 'x:0,z:-14,w:ROOM.w'),
                 ('x:-19,z:12,w:ROOM.w', 'x:-19,z:14,w:ROOM.w'), ('x:0,z:12,w:ROOM.w', 'x:0,z:14,w:ROOM.w')]:
    R(old, new)
R('var LOTS=[{x:19,z:0,w:16.5,d:21.5,', 'var LOTS=[{x:19,z:0,w:16.5,d:25.5,')
R('MB={x0:-28,x1:29,z0:-23.5,z1:23.5}', 'MB={x0:-28,x1:29,z0:-27.5,z1:27.5}')
R('CAM.target.z=Math.max(-28,Math.min(30,CAM.target.z));', 'CAM.target.z=Math.max(-32,Math.min(34,CAM.target.z));')
R('sc.top=30;sc.bottom=-30;', 'sc.top=32;sc.bottom=-32;')
R('var CAM={target:new THREE.Vector3(0,0,-2),dist:58,', 'var CAM={target:new THREE.Vector3(0,0,-2),dist:64,')
# deep, saturated room colours (the pastels washed out to white when lit)
for zid, old in [("crew", "0x5fd6ff"), ("site", "0xf7bd4e"), ("box", "0xc98bff"), ("ceremony", "0x5fce9b")]:
    pass
ROOMCOL = {"crew": "0x2f6bff", "site": "0xff7a00", "box": "0xa23cff", "ceremony": "0x00c46a"}
import re
for zid, col in ROOMCOL.items():
    m = re.search(r'\{id:"' + zid + r'",[^\n]*?color:(0x[0-9a-f]{6})', s)
    if not m: sys.exit("no colour for " + zid)
    a, b = m.span(1); s = s[:a] + col + s[b:]
R('color:[0xff6f9c,0x5fd6ff,0xf7bd4e,0xc98bff,0x5fce9b,0xff8a3d]', 'color:[0xff2457,0x00a8c6,0xffc400,0xe0349b,0x2f6bff,0xff7a00,0xa23cff,0x00c46a]')
# ---------- the seats, the pads, the console: positions in the deeper room
R('Z.stations.push({i:i,x:side*(hw-.8),z:-6.8+k*SEATGAP,', 'Z.stations.push({i:i,x:side*(hw-.8),z:-8+k*3.6,')
R('Z.pads=[[-5.9,8.3],[5.9,8.3],[-3.4,8.3],[3.4,8.3]];', 'Z.pads=[[-6.0,9.9],[6.0,9.9],[-3.3,9.9],[3.3,9.9]];')
R('base.position.set(0,.8,-9.25);', 'base.position.set(0,.8,-11.25);')
R('Z.scr.position.set(0,1.88,-9.545);', 'Z.scr.position.set(0,1.88,-11.545);')
R('Z.sign.position.set(0,3.55,-9.74);', 'Z.sign.position.set(0,3.55,-11.74);')
R('tip.position.set(3.05,4.3,-9.9);', 'tip.position.set(3.05,4.3,-11.9);')
R('ant.position.set(3.05,4.1,-9.9);', 'ant.position.set(3.05,4.1,-11.9);')
R('decal.rotation.x=-Math.PI/2;decal.position.set(0,.212,6.4);', 'decal.rotation.x=-Math.PI/2;decal.position.set(0,.212,7.4);')
R('light.position.set(0,6,-1);', 'light.position.set(0,6,-2);')
R('fill.position.set(0,7,4);', 'fill.position.set(0,7,5);')
# the floor ring per seat is replaced by the cubicle's own outline; the number stays
R('sring.rotation.x=-Math.PI/2;mk.add(sring);', 'sring.rotation.x=-Math.PI/2;')

# ---------- the kit: room colour, seat colours, see-through holo, one variant per place, chosen by the room's name
a = s.index('function fitRoom(Z){'); b = s.index('function paintScreen(Z){', a)
s = s[:a] + '''function hsh(t){var h=2166136261;for(var i=0;i<t.length;i++){h^=t.charCodeAt(i);h=Math.imul(h,16777619)>>>0;}return h;}
function fitRoom(Z){
  if(!ROOMKIT||Z.kit)return;
  var k=THREE.SkeletonUtils.clone(ROOMKIT.scene),h=hsh(Z.id);
  Z.seatMats=SLOTS.map(function(sl){return new THREE.MeshStandardMaterial({color:0x050505,emissive:sl[1],emissiveIntensity:1.0});});
  Z.holoMat=new THREE.MeshBasicMaterial({color:Z.color,transparent:true,opacity:.3,blending:THREE.AdditiveBlending,depthWrite:false,side:THREE.DoubleSide});
  /* one variant per place, picked from the room's name: rooms look alike but not identical */
  Z.variant={back:"AB"[h%2],side:"ABC"[(h>>>3)%3],front:"ABC"[(h>>>6)%3],mid:"AB"[(h>>>9)%2]};
  k.traverse(function(o){
    var v=/^v_(back|side|front|mid)_([A-C])/.exec(o.name||"");if(v&&o.parent===k)o.visible=Z.variant[v[1]]===v[2];
    if(o.name==="Holo"&&o.parent===k){Z.holo=o;o.visible=Z.variant.mid==="A";}
    if(!o.isMesh)return;o.castShadow=true;o.receiveShadow=true;
    o.material=[].concat(o.material).map(function(m){var sm=/^Seat(\\d)$/.exec(m.name);return m.name==="RoomTint"?Z.trim:sm?Z.seatMats[+sm[1]]:m.name==="Holo"?Z.holoMat:m;});
    if(o.material.length===1)o.material=o.material[0];});
  Z.trim.color.set(0x050505);Z.trim.emissiveIntensity=1.0;Z.trimBase=1.0;
  /* things on the floor a droid must walk around, in room coordinates */
  Z.obs=Z.variant.mid==="A"?[[0,-8.4,.8]]:[];
  Z.walls.add(k);Z.kit=k;Z.floor.material.visible=false;}
''' + s[b:]
R('Z.trim.emissiveIntensity=.65;Z.trimBase=.65;', '', 0) if s.count('Z.trim.emissiveIntensity=.65;Z.trimBase=.65;') == 0 else None
# the bench lamp takes the seat's colour
R('''o.material=[].concat(o.material).map(function(m){if(m.name==="Screen"){m=m.clone();st.mon={material:m};}return m;});''',
  '''o.material=[].concat(o.material).map(function(m){if(m.name==="Screen"){m=m.clone();st.mon={material:m};}
      else if(m.name==="Lamp"){m=m.clone();m.color.set(slotHex(st));m.emissive.set(slotHex(st));m.emissiveIntensity=3;}return m;});''')
# the holo spins
R('''  ZONES.forEach(function(Z){if(Z.tip)''', '''  ZONES.forEach(function(Z){if(Z.holo)Z.holo.rotation.y+=dt*.7;if(Z.tip)''')

# ---------- walking: through the aisle, around each other; nothing passes through anything
R('if(d.wait<=0)d.goal=[rnd(-2.6,2.6),rnd(-6.5,6.2)];', 'if(d.wait<=0)d.goal=[rnd(-2.2,2.2),rnd(-6.3,7.8)];')
a = s.index('  var moving=false;\n  if(goal&&u.state!=="silent"&&u.state!=="held"){')
b = s.index('  if(arrive&&u.state==="working"&&d.st){', a)
s = s[:a] + '''  var moving=false;
  if(goal&&u.state!=="silent"&&u.state!=="held"){
    var tg=route(r.position,goal),fin=tg===goal,dx=tg[0]-r.position.x,dz=tg[1]-r.position.z,dist=Math.hypot(dx,dz);
    if(dist>.08){var av=steer(d,dx/dist,dz/dist),sp=Math.min(dist,(u.role==="builder"?1.25:1.4)*dt*av[2]);
      r.position.x+=av[0]*sp;r.position.z+=av[1]*sp;moving=sp>1e-4;
      var want=Math.atan2(av[0],av[1]),cur=r.rotation.y,dd=((want-cur+Math.PI*3)%(Math.PI*2))-Math.PI;r.rotation.y=cur+dd*Math.min(1,dt*8);}
    else if(fin){arrive=true;if(u.state==="idle"){d.goal=null;d.wait=rnd(1.5,5);}}
  }
  d.atMark=arrive;
''' + s[b:]
R('function updateDroid(d,dt){', '''/* --- moving about a room: bays are entered and left straight from the aisle; droids steer round each other */
function droidR(d){return d.u.role==="builder"&&ROLEM?1.25:.42;}  /* the builder counts its legs: 2.6 m across */
function inBay(x,z){return Math.abs(x)>3.4&&z>-9.8&&z<8.0;}
function route(p,g){
  var pb=inBay(p.x,p.z),gb=inBay(g[0],g[1]);
  if(pb&&gb&&(p.x>0)===(g[0]>0)&&Math.abs(p.z-g[1])<1.3)return g;
  if(pb)return [(p.x>0?1:-1)*3.0,p.z];
  if(gb){var ex=(g[0]>0?1:-1)*3.0;if(Math.abs(p.z-g[1])<.15&&Math.abs(p.x-ex)<.2)return g;return [ex,g[1]];}
  return g;}
function steer(d,vx,vz){
  var p=d.root.position,me=droidR(d),slow=1,ox,oz,q,rr,ah,cr,w;
  DROIDS.forEach(function(o){if(o===d||o.Z!==d.Z)return;ox=o.root.position.x-p.x;oz=o.root.position.z-p.z;q=Math.hypot(ox,oz);rr=me+droidR(o);
    if(q<1e-4||q>rr+1.4)return;ah=(ox*vx+oz*vz)/q;if(ah<.15)return;
    cr=vx*oz-vz*ox;w=(rr+1.4-q)/1.4*ah;var s=cr>0?1:-1;vx+=vz*s*w*1.2;vz+=-vx*s*w*1.2;
    if(q<rr+.15&&ah>.7)slow=Math.min(slow,.3);});
  (d.Z.obs||[]).forEach(function(c){ox=c[0]-p.x;oz=c[1]-p.z;q=Math.hypot(ox,oz);rr=me+c[2];if(q>rr+1.2||q<1e-4)return;ah=(ox*vx+oz*vz)/q;if(ah<.15)return;
    cr=vx*oz-vz*ox;w=(rr+1.2-q)/1.2*ah;var s=cr>0?1:-1;vx+=vz*s*w*1.2;vz+=-vx*s*w*1.2;});
  var n=Math.hypot(vx,vz)||1;return [vx/n,vz/n,slow];}
function anchored(d){var u=d.u;return (d.ph&&d.ph!=="floor")||u.state==="silent"||u.state==="held"||(d.atMark&&(u.state==="working"||u.state==="asleep"));}
function collide(){
  for(var i=0;i<DROIDS.length;i++)for(var j=i+1;j<DROIDS.length;j++){
    var a=DROIDS[i],b=DROIDS[j];if(a.Z!==b.Z)continue;
    var pa=a.root.position,pb=b.root.position,dx=pb.x-pa.x,dz=pb.z-pa.z,q=Math.hypot(dx,dz),rr=droidR(a)+droidR(b);
    if(q>=rr)continue;if(q<1e-4){dx=Math.random()-.5;dz=Math.random()-.5;q=Math.hypot(dx,dz);}
    var aa=anchored(a),ab=anchored(b);if(aa&&ab)continue;
    var fa=aa?0:ab?1:.5,fb=1-fa,pen=rr-q;dx/=q;dz/=q;
    pa.x-=dx*pen*fa;pa.z-=dz*pen*fa;pb.x+=dx*pen*fb;pb.z+=dz*pen*fb;}
  DROIDS.forEach(function(d){if(anchored(d))return;var p=d.root.position,r=droidR(d);
    (d.Z.obs||[]).forEach(function(c){var dx=p.x-c[0],dz=p.z-c[1],q=Math.hypot(dx,dz),rr=r+c[2];if(q<rr&&q>1e-4){p.x=c[0]+dx/q*rr;p.z=c[1]+dz/q*rr;}});
    p.x=Math.max(-7.5+r,Math.min(7.5-r,p.x));p.z=Math.max(-10.4+r,Math.min(12-r,p.z));});}
function updateDroid(d,dt){''')
R('''  DROIDS.forEach(function(d){updateDroid(d,dt);});\n''', '''  DROIDS.forEach(function(d){updateDroid(d,dt);});collide();\n''')
# the pick target fits the droid
R('''var proxy=new THREE.Mesh(new THREE.CylinderGeometry(.5,.5,1.7,10),new THREE.MeshBasicMaterial({visible:false}));proxy.position.y=.85;''',
  '''var bp=u.role==="builder",proxy=new THREE.Mesh(bp?new THREE.CylinderGeometry(1.05,1.05,1.0,14):new THREE.CylinderGeometry(.5,.5,2.0,10),new THREE.MeshBasicMaterial({visible:false}));proxy.position.y=bp?.5:1.0;''')

# ---------- hover: a glow over the droid in its seat colour, so it is clear what a click will pick
R('function roleBody(d){', '''function glowMats(col){
  function mk(side,grow,op){var m=new THREE.MeshBasicMaterial({color:col,transparent:true,opacity:op,blending:THREE.AdditiveBlending,depthWrite:false,side:side});
    m.onBeforeCompile=function(sh){sh.vertexShader=sh.vertexShader.replace("#include <skinning_vertex>","#include <skinning_vertex>\\n#ifdef USE_SKINNING\\ntransformed+=normalize(objectNormal)*"+grow.toFixed(4)+";\\n#else\\ntransformed+=normalize(normal)*"+grow.toFixed(4)+";\\n#endif");};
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
function roleBody(d){''')
R('''  g.add(c);d.root.remove(d.body);d.body=g;d.root.add(g);d.mixer=new THREE.AnimationMixer(c);''',
  '''  g.add(c);d.root.remove(d.body);d.body=g;d.root.add(g);d.glow=null;d.glowOn=false;d.mixer=new THREE.AnimationMixer(c);''')
R('''  var sel=SEL.ds.indexOf(d)>=0,hl=HILITE===d;d.ring.visible=sel||hl;''',
  '''  var sel=SEL.ds.indexOf(d)>=0,hl=HILITE===d;d.ring.visible=sel||hl;if(ROLEM)setGlow(d,d===HOVER||hl);''')

open("index.html", "w").write(s)
print("patch3 ok", len(s))
s = open("index.html").read()
R('else root.position.set((Math.random()-.5)*(Z.w-5),.2,(Math.random()-.2)*(Z.d-5)*.5);', 'else root.position.set(rnd(-2.2,2.2),.2,rnd(-6,7.5));')
open("index.html", "w").write(s)
print("spawn ok")
# ---------- dying: the humanoids fall 2 m forward, so first turn toward clear floor; the body then blocks others
s = open("index.html").read()
R('function anchored(d){', '''/* where a droid's body is for collisions: a fallen humanoid lies ahead of its feet */
function bodyC(d){var p=d.root.position;if(d.u.state==="silent"&&d.deathReady&&d.u.role!=="builder"){var y=d.root.rotation.y;return [p.x+Math.sin(y)*.95,p.z+Math.cos(y)*.95,.95];}return [p.x,p.z,droidR(d)];}
/* the facing closest to the current one with 2.2 m of free floor ahead: inside the walls, clear of other cubicles, benches, props and droids */
function deathFacing(d){
  var p=d.root.position,y0=d.root.rotation.y,st=d.st,k,a,t,x,z,ok;
  for(k=0;k<24;k++){a=y0+Math.ceil(k/2)*(k%2?1:-1)*Math.PI/12;ok=true;
    for(t=.45;t<=2.2&&ok;t+=.25){x=p.x+Math.sin(a)*t;z=p.z+Math.cos(a)*t;
      if(Math.abs(x)>7.2||z<-10.2||z>11.7)ok=false;
      else if(Math.abs(x)>6.7&&z>-9.8&&z<8)ok=false;   /* the benches along the walls */
      else if(inBay(x,z)&&!(st&&(x>0)===(st.side>0)&&Math.abs(z-st.z)<1.6))ok=false;
      else if(Math.abs(x)>3.9&&inBay(x,z)&&st&&Math.abs(z-st.z)>1.55)ok=false;
      else (d.Z.obs||[]).forEach(function(c){if(Math.hypot(x-c[0],z-c[1])<c[2]+.3)ok=false;});
      if(ok)DROIDS.forEach(function(o){if(o!==d&&o.Z===d.Z){var c=bodyC(o);if(Math.hypot(x-c[0],z-c[1])<c[2]+.3)ok=false;}});}
    if(ok)return a;}
  return Math.atan2(-p.x,-p.z);}
function anchored(d){''')
R('var pa=a.root.position,pb=b.root.position,dx=pb.x-pa.x,dz=pb.z-pa.z,q=Math.hypot(dx,dz),rr=droidR(a)+droidR(b);',
  'var pa=a.root.position,pb=b.root.position,ca=bodyC(a),cb=bodyC(b),dx=cb[0]-ca[0],dz=cb[1]-ca[1],q=Math.hypot(dx,dz),rr=ca[2]+cb[2];')
R('ox=o.root.position.x-p.x;oz=o.root.position.z-p.z;q=Math.hypot(ox,oz);rr=me+droidR(o);',
  'var oc=bodyC(o);ox=oc[0]-p.x;oz=oc[1]-p.z;q=Math.hypot(ox,oz);rr=me+oc[2];')
R('  if(d.ph&&d.ph!=="floor"){benchPhase(', '''  if(u.state==="silent"&&!(d.ph&&d.ph!=="floor")){
    if(u.role==="builder"||!ROLEM)d.deathReady=true;
    else if(!d.deathReady){if(d.deathA==null)d.deathA=deathFacing(d);var ddr=((d.deathA-r.rotation.y+Math.PI*3)%(Math.PI*2))-Math.PI;r.rotation.y+=ddr*Math.min(1,dt*7);if(Math.abs(ddr)<.05){r.rotation.y=d.deathA;d.deathReady=true;}}}
  else if(u.state!=="silent"){d.deathA=null;d.deathReady=false;}
  if(d.ph&&d.ph!=="floor"){benchPhase(''')
R('playClip(d,u.state==="silent"?"death":moving?', 'playClip(d,u.state==="silent"?(d.deathReady?"death":"idle"):moving?')
open("index.html", "w").write(s)
print("death ok")
