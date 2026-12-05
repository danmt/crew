/* rooms.js: a crew building's interior, the v6 crew room: its kit, sign, console screen, the ten seats
   (seat 1 the triage's front desk, seats 2-10 the cubicles) with their benches, and the empty-seat markers. */
function buildZone(Z,rise){
  var g=new THREE.Group();Z.group=g;bldZone(Z,g);Z.rise=rise?0.02:1;
  var tt=tileTex(Z.color);tt.repeat.set(Z.w/4,Z.d/4);
  var floor=new THREE.Mesh(new THREE.BoxGeometry(Z.w,0.2,Z.d),new THREE.MeshStandardMaterial({map:tt,roughness:.85,metalness:.2}));
  floor.position.y=0.1;floor.receiveShadow=true;floor.userData.pick={type:"zone",Z:Z};g.add(floor);PICK.push(floor);Z.floor=floor;
  var walls=new THREE.Group();g.add(walls);Z.walls=walls;
  Z.trim=new THREE.MeshStandardMaterial({color:0x050505,emissive:Z.color,emissiveIntensity:.55});
  var hw=Z.w/2,hd=Z.d/2;
  /* the console sits against the back wall; its live screen faces the room */
  var core=new THREE.Group();core.position.set(0,0,0);g.add(core);Z.core=core;
  var base=new THREE.Mesh(new THREE.BoxGeometry(3.4,1.2,1.5),new THREE.MeshBasicMaterial({visible:false}));base.position.set(LAYOUT.consoleX,.8,-LAYOUT.D+.75);base.userData.pick={type:"zone",Z:Z};core.add(base);PICK.push(base);
  Z.scr=new THREE.Mesh(new THREE.PlaneGeometry(3.0,1.12),new THREE.MeshBasicMaterial());Z.scr.position.set(LAYOUT.consoleX,1.88,-LAYOUT.D+.455);core.add(Z.scr);
  /* the sign over the console: the room's name in its colour */
  Z.sign=new THREE.Mesh(new THREE.PlaneGeometry(6.2,.9),new THREE.MeshBasicMaterial({map:textTex([{t:Z.id.toUpperCase(),f:"700 118px 'Chakra Petch', sans-serif",c:hex(Z.color),y:84},{t:Z.repo,f:"500 34px 'IBM Plex Mono', monospace",c:"#b5c5d8",y:150}],1240,180,{bg:"#04070c"})}));
  Z.sign.position.set(LAYOUT.consoleX,3.55,-LAYOUT.D+.26);core.add(Z.sign);
  var tip=new THREE.Mesh(new THREE.SphereGeometry(.12,12,8),new THREE.MeshBasicMaterial({color:Z.color}));tip.position.set(LAYOUT.consoleX+3.05,4.3,-LAYOUT.D+.1);core.add(tip);Z.tip=tip;
  var ant=box(.05,.32,.05,mat(0x33465e));ant.position.set(LAYOUT.consoleX+3.05,4.1,-LAYOUT.D+.1);core.add(ant);
  var lab=new THREE.Sprite(new THREE.SpriteMaterial({map:textTex([{t:Z.id.toUpperCase(),f:"700 64px 'Chakra Petch', sans-serif",c:hex(Z.color),y:44},{t:Z.repo,f:"500 30px 'IBM Plex Mono', monospace",c:"#b5c5d8",y:96}],512,128),depthWrite:false,transparent:true}));
  lab.scale.set(6,1.5,1);lab.position.set(0,5.6,-LAYOUT.D+2.4);Z.label=lab;  /* the sign on the back wall carries the name; a floating label would sit over the room behind */
  fitRoom(Z);
  var light=new THREE.PointLight(Z.color,1.0,40,1.4);light.position.set(0,7,-5);g.add(light);
  var fill=new THREE.PointLight(0xdfe8ff,.6,36,1.4);fill.position.set(0,8,8);g.add(fill);
  /* the seats: seat 1 is the manager's office (the room's one triage), seats 2-10 the cubicles; an empty one shows a green ring and a + */
  Z.stations=LAYOUT.seats.map(function(q){return {i:q.i,kind:q.kind,cube:q.cube,cx:q.cx,cz:q.cz,x:q.bench[0],z:q.bench[1],bench:q.bench,n:q.n,pod:q.pod,podFace:q.podFace,door:q.door,used:null,reserved:false};});
  Z.stations.forEach(function(st){deskFor(Z,st);});
  Z.pads=[];   /* sleeping is in each cubicle's pod now */

  var decal=new THREE.Mesh(new THREE.PlaneGeometry(4.2,.7),new THREE.MeshBasicMaterial({map:textTex([{t:Z.repo.toUpperCase(),f:"700 60px 'Chakra Petch', sans-serif",c:hex(Z.color),y:50}],1024,100),transparent:true,opacity:.35,depthWrite:false}));
  decal.rotation.x=-Math.PI/2;decal.position.set(LAYOUT.doorX,.212,LAYOUT.doorZ-1.3);g.add(decal);
  if(rise){walls.scale.y=.02;core.scale.y=.02;lab.visible=false;}
  Z.members.forEach(function(u){addDroid(Z,u,false);});
  paintScreen(Z);
}
function hsh(t){var h=2166136261;for(var i=0;i<t.length;i++){h^=t.charCodeAt(i);h=Math.imul(h,16777619)>>>0;}return h;}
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
    o.material=[].concat(o.material).map(function(m){var sm=/^Seat(\d)$/.exec(m.name);return m.name==="RoomTint"?Z.trim:sm?Z.seatMats[+sm[1]]:m.name==="Holo"?Z.holoMat:m;});
    if(o.material.length===1)o.material=o.material[0];});
  Z.trim.color.set(0x050505);Z.trim.emissiveIntensity=1.0;Z.trimBase=1.0;
  /* things on the floor a droid must walk around, in room coordinates */
  Z.obs=[];   /* fixed obstacles are in the navigation field (navFor) */
  Z.walls.add(k);Z.kit=k;Z.floor.material.visible=false;}
function paintScreen(Z){Z.scr.material.map=textTex([{t:Z.repo,f:"600 44px 'IBM Plex Mono', monospace",c:"#dbe6f2",y:52},{t:(Z.members.length+"/"+Z.seats+" seats · "+Z.members.filter(function(u){return u.state==="working";}).length+" working"),f:"500 30px 'IBM Plex Mono', monospace",c:hex(Z.color),y:104}],720,150,{bg:"#050b14"});Z.scr.material.needsUpdate=true;}
function deskFor(Z,st){
  /* cubicles: the standard workbench, its origin the centre of its front edge, backed onto the cubicle's left wall. The front desk is part of the room kit */
  var desk=st.kind!=="desk",n=st.n,app=desk?1.25:.37;
  var d=new THREE.Group();d.position.set(st.bench[0],.2,st.bench[1]);d.rotation.y=Math.atan2(-n[0],-n[1]);Z.group.add(d);
  var mon={material:{emissiveIntensity:0}};
  var sc=slotHex(st),num=new THREE.Mesh(new THREE.PlaneGeometry(.55,.55),new THREE.MeshBasicMaterial({map:textTex([{t:String(st.i+1),f:"700 92px 'Chakra Petch', sans-serif",c:sc,y:64}],128,128),transparent:true,depthWrite:false,opacity:.85}));
  num.rotation.x=-Math.PI/2;num.position.set(desk?st.cx-1.95:LAYOUT.officeNum[0],.212,desk?st.cz+1.75:LAYOUT.officeNum[1]);Z.group.add(num);
  st.desk=desk?d:null;st.mon=mon;if(desk)fitBench(st);
  var m=new THREE.Group();m.position.set(st.bench[0]+n[0]*app,.22,st.bench[1]+n[1]*app);Z.group.add(m);
  var ring=new THREE.Mesh(new THREE.RingGeometry(.42,.52,32),new THREE.MeshBasicMaterial({color:0x5fce9b,transparent:true,opacity:.7,depthWrite:false}));ring.rotation.x=-Math.PI/2;m.add(ring);
  var beam=new THREE.Mesh(new THREE.CylinderGeometry(.45,.45,1.4,20,1,true),new THREE.MeshBasicMaterial({color:0x5fce9b,transparent:true,opacity:.07,depthWrite:false,side:THREE.DoubleSide}));beam.position.y=.7;m.add(beam);
  var plus=new THREE.Sprite(new THREE.SpriteMaterial({map:plusTex,transparent:true,depthWrite:false}));plus.scale.set(.7,.7,1);plus.position.y=1.25;m.add(plus);
  var hit=new THREE.Mesh(new THREE.CylinderGeometry(.55,.55,1.6,10),new THREE.MeshBasicMaterial({visible:false}));hit.position.y=.8;hit.userData.pick={type:"seat",Z:Z,st:st};m.add(hit);PICK.push(hit);
  st.marker=m;st.plus=plus;st.ring=ring;
}
function fitBench(st){
  if(!st.desk||(st.desk.children.length&&!st.desk.children[0].userData.ph))return;
  if(!BENCH){var ph=box(.6,.7,1.2,mat(0x162130,{m:.5,r:.5}));ph.position.set(0,.35,.3);ph.rotation.y=Math.PI/2;ph.userData.ph=true;st.desk.add(ph);return;}
  st.desk.clear();var b=THREE.SkeletonUtils.clone(BENCH.scene);
  b.traverse(function(o){if(!o.isMesh)return;o.castShadow=true;o.receiveShadow=true;
    o.material=[].concat(o.material).map(function(m){if(m.name==="Screen"){m=m.clone();st.mon={material:m};}
      else if(m.name==="Lamp"){m=m.clone();m.color.set(slotHex(st));m.emissive.set(slotHex(st));m.emissiveIntensity=3;}return m;});if(o.material.length===1)o.material=o.material[0];});
  st.desk.add(b);}
function syncSeat(st){st.marker.visible=!st.used;st.plus.visible=!st.reserved;st.ring.material.color.set(st.reserved?0xf7bd4e:0x5fce9b);}

