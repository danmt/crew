# Fleet World, stage 2: every room is the standard crew room (15 x 20 m, 10 seats), built from the room kit and
# identified by its colour and the sign on its back wall. Runs after patch.py on index.html.
import sys
s = open("index.html").read()
def R(old, new, count=1):
    global s
    n = s.count(old)
    if n != count: sys.exit(f"expected {count}x, found {n}: {old[:100]!r}")
    s = s.replace(old, new)

# ---------- one room size; every room holds ten; a 3 x 2 site plan
R('var SEATGAP=2.8,BENCH=null,ROLEM=null;',
  'var SEATGAP=2.8,BENCH=null,ROLEM=null,ROOMKIT=null;\n'
  '/* the standard crew room: inner walls at x ±7.5 and z ±10, walls 0.35 m thick; seats at z = -6.8 + 2.8 k on both side walls */\n'
  'var ROOM={w:15.35,d:20.35,seats:10};')
for zid, old, new in [
    ("crew", '{id:"crew",repo:"heavy-duty/crew",x:-14,z:-8,w:20,seats:10,', '{id:"crew",repo:"heavy-duty/crew",x:-19,z:-12,w:ROOM.w,seats:10,'),
    ("site", '{id:"site",repo:"la-familia/site",x:12,z:-9,w:16,seats:4,', '{id:"site",repo:"la-familia/site",x:0,z:-12,w:ROOM.w,seats:10,'),
    ("box", '{id:"box",repo:"heavy-duty/box",x:-16,z:13,w:15,seats:3,', '{id:"box",repo:"heavy-duty/box",x:-19,z:12,w:ROOM.w,seats:10,'),
    ("ceremony", '{id:"ceremony",repo:"heavy-duty/ceremony",x:5,z:13,w:13,seats:3,', '{id:"ceremony",repo:"heavy-duty/ceremony",x:0,z:12,w:ROOM.w,seats:10,')]:
    R(old, new)
R('var LOTS=[{x:26,z:12,w:17,d:18,repo:"heavy-duty/rig",seats:4}];', 'var LOTS=[{x:19,z:0,w:16.5,d:21.5,repo:"heavy-duty/rig",seats:10}];')
R('function roomDepth(seats){var per=Math.ceil(seats/2);return 7.2+(per-1)*SEATGAP;}', 'function roomDepth(){return ROOM.d;}')
R('var mini=$("mini"),MB={x0:-34,x1:38,z0:-20,z1:24}', 'var mini=$("mini"),MB={x0:-28,x1:29,z0:-23.5,z1:23.5}')
R('CAM.target.x=Math.max(-40,Math.min(46,CAM.target.x));CAM.target.z=Math.max(-26,Math.min(32,CAM.target.z));',
  'CAM.target.x=Math.max(-34,Math.min(34,CAM.target.x));CAM.target.z=Math.max(-28,Math.min(30,CAM.target.z));')
R('var CAM={target:new THREE.Vector3(-1,0,-3),dist:46,goal:null,follow:null};', 'var CAM={target:new THREE.Vector3(0,0,-2),dist:58,goal:null,follow:null};')
R('CAM.dist=Math.max(14,Math.min(95,CAM.dist*', 'CAM.dist=Math.max(9,Math.min(100,CAM.dist*')
R('function focusZone(Z){CAM.goal=new THREE.Vector3(Z.x,0,Z.z+1);CAM.follow=null;CAM.dist=Math.min(CAM.dist,Math.max(30,Z.w*1.9));}',
  'function focusZone(Z){CAM.goal=new THREE.Vector3(Z.x,0,Z.z+1);CAM.follow=null;CAM.dist=Math.min(CAM.dist,30);}')
R('sc.left=-50;sc.right=50;sc.top=40;sc.bottom=-40;', 'sc.left=-34;sc.right=34;sc.top=30;sc.bottom=-30;')
# founding: always ten seats, same footprint
R('var w=seats<=4?13:seats<=6?15:16,dd=roomDepth(seats),Z={id:id,repo:repo,x:L.x,z:L.z-L.d/2+dd/2,w:w,seats:seats,d:dd,',
  'seats=ROOM.seats;var w=ROOM.w,dd=ROOM.d,Z={id:id,repo:repo,x:L.x,z:L.z,w:w,seats:seats,d:dd,')
R('''<span class="cnote">Seats · 1 to 10 · most fleets hold 3–4</span><div class="seatpick" id="seatpick">'+[1,2,3,4,5,6,7,8,9,10].map(function(n){return '<button data-seats="'+n+'" class="'+(n===SEL.L.seats?"on":"")+'">'+n+'</button>';}).join("")+'</div>''',
  '''<span class="cnote">Every room is the standard crew room: ten seats, each with its own bench and crew colour.</span>''')
R("One room per repository. Its seats are fixed: pick how many members it holds.", "One room per repository, ten seats, its own colour.")
R("A room is a fleet working one repository. It has a fixed number of seats, 1 to 10, picked when you found it. Fill them by training members from its core.",
  "A room is a fleet working one repository. Every room is the same crew room with ten seats; it is known by its colour and the sign over its console. Fill the seats by training members from its core.")
R("else if(SEL.kind===\"lot\")h='<b>Empty lot</b> · name the repository, pick 1–10 seats, then Found';",
  "else if(SEL.kind===\"lot\")h='<b>Empty lot</b> · name the repository, then Found: ten seats';")
# a new room gets the next unused colour
R('Z={id:id,repo:repo,x:L.x,z:L.z,w:w,seats:seats,d:dd,color:0x5fd6ff,',
  'Z={id:id,repo:repo,x:L.x,z:L.z,w:w,seats:seats,d:dd,color:[0xff6f9c,0x5fd6ff,0xf7bd4e,0xc98bff,0x5fce9b,0xff8a3d].filter(function(c){return !ZONES.some(function(z){return z.color===c;});})[0]||0x5fd6ff,')

# ---------- seats: five per side wall at fixed spots
R('Z.stations.push({i:i,x:side*(hw-.8),z:-hd+3.6+k*SEATGAP,side:side,used:null,reserved:false});',
  'Z.stations.push({i:i,x:side*(hw-.8),z:-6.8+k*SEATGAP,side:side,used:null,reserved:false});')
R('Z.pads=[[-hw+1.4,hd-1.4],[hw-1.4,hd-1.4],[-hw+2.8,hd-1.4],[hw-2.8,hd-1.4]];',
  'Z.pads=[[-5.9,8.3],[5.9,8.3],[-3.4,8.3],[3.4,8.3]];')
# idle droids wander the aisle and the open floor, not into the benches
R('if(d.wait<=0)d.goal=[rnd(-hw+1.2,hw-1.2),rnd(-hd+2.6,hd)];', 'if(d.wait<=0)d.goal=[rnd(-2.6,2.6),rnd(-6.5,6.2)];')

# ---------- the room itself: the kit, tinted; placeholders until it loads
a = s.index('  var tt=tileTex(Z.color);tt.repeat.set(Z.w/4,Z.d/4);'); b = s.index('  var light=new THREE.PointLight(', a)
s = s[:a] + '''  var tt=tileTex(Z.color);tt.repeat.set(Z.w/4,Z.d/4);
  var floor=new THREE.Mesh(new THREE.BoxGeometry(Z.w,0.2,Z.d),new THREE.MeshStandardMaterial({map:tt,roughness:.85,metalness:.2}));
  floor.position.y=0.1;floor.receiveShadow=true;floor.userData.pick={type:"zone",Z:Z};g.add(floor);PICK.push(floor);Z.floor=floor;
  var walls=new THREE.Group();g.add(walls);Z.walls=walls;
  Z.trim=new THREE.MeshStandardMaterial({color:0x050505,emissive:Z.color,emissiveIntensity:.55});
  var hw=Z.w/2,hd=Z.d/2;
  /* the console sits against the back wall; its live screen faces the room */
  var core=new THREE.Group();core.position.set(0,0,0);g.add(core);Z.core=core;
  var base=new THREE.Mesh(new THREE.BoxGeometry(3.4,1.2,1.5),new THREE.MeshBasicMaterial({visible:false}));base.position.set(0,.8,-9.25);base.userData.pick={type:"zone",Z:Z};core.add(base);PICK.push(base);
  Z.scr=new THREE.Mesh(new THREE.PlaneGeometry(3.0,1.12),new THREE.MeshBasicMaterial());Z.scr.position.set(0,1.88,-9.545);core.add(Z.scr);
  /* the sign over the console: the room's name in its colour */
  Z.sign=new THREE.Mesh(new THREE.PlaneGeometry(6.2,.9),new THREE.MeshBasicMaterial({map:textTex([{t:Z.id.toUpperCase(),f:"700 118px 'Chakra Petch', sans-serif",c:hex(Z.color),y:84},{t:Z.repo,f:"500 34px 'IBM Plex Mono', monospace",c:"#b5c5d8",y:150}],1240,180,{bg:"#04070c"})}));
  Z.sign.position.set(0,3.55,-9.74);core.add(Z.sign);
  var tip=new THREE.Mesh(new THREE.SphereGeometry(.12,12,8),new THREE.MeshBasicMaterial({color:Z.color}));tip.position.set(3.05,4.3,-9.9);core.add(tip);Z.tip=tip;
  var ant=box(.05,.32,.05,mat(0x33465e));ant.position.set(3.05,4.1,-9.9);core.add(ant);
  var lab=new THREE.Sprite(new THREE.SpriteMaterial({map:textTex([{t:Z.id.toUpperCase(),f:"700 64px 'Chakra Petch', sans-serif",c:hex(Z.color),y:44},{t:Z.repo,f:"500 30px 'IBM Plex Mono', monospace",c:"#b5c5d8",y:96}],512,128),depthWrite:false,transparent:true}));
  lab.scale.set(6,1.5,1);lab.position.set(0,5.6,-9.6);Z.label=lab;  /* the sign on the back wall carries the name; a floating label would sit over the room behind */
  fitRoom(Z);
''' + s[b:]
R('  var light=new THREE.PointLight(Z.color,.9,Math.max(Z.w,Z.d)*1.2,1.6);light.position.set(0,5,0);g.add(light);',
  '''  var light=new THREE.PointLight(Z.color,.9,26,1.6);light.position.set(0,6,-1);g.add(light);
  var fill=new THREE.PointLight(0xdfe8ff,.55,24,1.6);fill.position.set(0,7,4);g.add(fill);''')
# pads: the kit draws them
R('''  Z.pads.forEach(function(p){var pad=new THREE.Mesh(new THREE.CylinderGeometry(.55,.55,.05,24),new THREE.MeshStandardMaterial({color:0x0e1a28,emissive:Z.color,emissiveIntensity:.15}));pad.position.set(p[0],.23,p[1]);g.add(pad);});''', '')
# the floor decal: the repository, in the aisle by the door
R('''  var decal=new THREE.Mesh(new THREE.PlaneGeometry(Z.w*.7,Z.w*.7/6),''', '''  var decal=new THREE.Mesh(new THREE.PlaneGeometry(4.2,.7),''')
R('''  decal.rotation.x=-Math.PI/2;decal.position.set(0,.215,hd-2.3);g.add(decal);''', '''  decal.rotation.x=-Math.PI/2;decal.position.set(0,.212,6.4);g.add(decal);''')
R('''function paintScreen(Z){''', '''function fitRoom(Z){
  if(!ROOMKIT||Z.kit)return;
  var k=THREE.SkeletonUtils.clone(ROOMKIT.scene);
  k.traverse(function(o){if(!o.isMesh)return;o.castShadow=true;o.receiveShadow=true;
    o.material=[].concat(o.material).map(function(m){return m.name==="RoomTint"?Z.trim:m;});if(o.material.length===1)o.material=o.material[0];});
  Z.trim.color.set(0x050505);Z.trim.emissiveIntensity=.65;Z.trimBase=.65;
  Z.walls.add(k);Z.kit=k;Z.floor.material.visible=false;}
function paintScreen(Z){''')
# hover glow works around the kit's brighter trim
R('''    Z.trim.emissiveIntensity=(HOVERZ===Z||SEL.Z===Z)?1.2+Math.sin(acc*4)*.2:.55;''',
  '''    var tb=Z.trimBase||.55;Z.trim.emissiveIntensity=(HOVERZ===Z||SEL.Z===Z)?tb*1.6+Math.sin(acc*4)*.25:tb;''')
R('''  if(rise){walls.scale.y=.02;core.scale.y=.02;lab.visible=false;}''', '''  if(rise){walls.scale.y=.02;core.scale.y=.02;lab.visible=false;}''')
# load the kit with the crew
R('''Promise.all(keys.map(function(k){return glbFromJson(ROLES[k].file);}).concat([glbFromJson("m/workbench.json")])).then(function(gs){
    BENCH=gs.pop();''', '''Promise.all(keys.map(function(k){return glbFromJson(ROLES[k].file);}).concat([glbFromJson("m/workbench.json"),glbFromJson("m/crew_room.json")])).then(function(gs){
    ROOMKIT=gs.pop();BENCH=gs.pop();ZONES.forEach(fitRoom);''')
R('ZONES.push(Z);buildZone(Z,true);', 'ZONES.push(Z);buildZone(Z,true);')
# empty lot outline matches a room
open("index.html", "w").write(s)
print("patch2 ok", len(s))
