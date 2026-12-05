# stage 18: the world builder, part 1 - buildings.
# Every crew room is the v6 crew building (room/out6 layout, ship6 models), the three host chairs live in their own
# buildings (Planner HQ, Sentinel watch, Mechanic shop: room/shipH, each with its own layout and nav), and every
# building is a transformed group placed anywhere on the terrain at any quarter turn. Droids keep working in
# building-local coordinates. Far buildings show their closed exterior; near or opened ones lift their roof and
# upper facade (the Building Gallery's fade). Buildings hover and click; the minimap draws their real footprints.
# The world (type, zone, position, rotation) is saved to localStorage and can be exported and imported (patch19 UI).
import json, re, os, shutil, glob
# the building models, copied next to the page (textures resolve next to their json)
for d, src in (("m/v6", "../room/ship6"), ("m/host", "../room/shipH")):
    os.makedirs(d, exist_ok=True)
    for f in glob.glob(src + "/*.json") + glob.glob(src + "/*.webp"):
        shutil.copy2(f, d)
s = open("index.html").read()
def R(a, b, n=1):
    global s
    c = s.count(a)
    assert c == n, (c, a[:90])
    s = s.replace(a, b)
def RF(name, new):
    global s
    a = s.index("\nfunction " + name + "(") + 1
    ends = [s.find(t, a + 10) for t in ("\nfunction ", "\n/*", "\nvar ", "\nwindow.")]; b = min(e for e in ends if e > 0) + 1
    s = s[:a] + new.strip("\n") + "\n" + s[b:]

L6 = json.load(open("../room/out6/layout.json"))
HL = {k: json.load(open("m/host/%s_layout.json" % f)) for k, f in (("planner", "planner_hq"), ("sentinel", "sentinel_watch"), ("mechanic", "mechanic_shop"))}
for k in HL:
    HL[k].pop("name", None)
J = lambda o: json.dumps(o, separators=(",", ":"))

# ---- textures resolve next to their json (m/v6/, m/host/)
R('l.parse(buf,new URL("m/",location.href).href,ok,fail)', 'l.parse(buf,new URL(url.replace(/[^\\/]*$/,""),location.href).href,ok,fail)')

# ---- the v6 crew building: its layout, 38.4 x 30.5 m
m = re.search(r"var ROOM=\{w:[\d.]+,d:[\d.]+,seats:10\};", s); assert m
s = s[:m.start()] + "var ROOM={w:%s,d:%s,seats:10};" % (round(2 * (L6["W"] + .35), 2), round(2 * (L6["D"] + .35), 2)) + s[m.end():]
a = s.index("var LAYOUT={"); b = s.index(";\n", a)
s = s[:a] + "var LAYOUT=" + J(L6) + s[b:]
R('glbFromJson("m/crew_room.json")', 'glbFromJson("m/v6/crew_room.json")')
R('decal.rotation.x=-Math.PI/2;decal.position.set(0,.212,LAYOUT.D-1.3)', 'decal.rotation.x=-Math.PI/2;decal.position.set(LAYOUT.doorX,.212,LAYOUT.doorZ-1.3)')
R('if(spawn){var c=Z.core.position;root.position.set(c.x,.2,c.z+1.6);', 'if(spawn){root.position.set(LAYOUT.doorX,.2,LAYOUT.doorZ-2.6);')
# a crew room's group is the interior of its building; the building root carries position and rotation
R('  var g=new THREE.Group();g.position.set(Z.x,0,Z.z);scene.add(g);Z.group=g;Z.rise=rise?0.02:1;',
  '  var g=new THREE.Group();Z.group=g;bldZone(Z,g);Z.rise=rise?0.02:1;')
# no empty lots: crew buildings go anywhere
a = s.index("var LOTS=["); b = s.index("];\n", a)
s = s[:a] + "var LOTS=[" + s[b:]
R('if(c2==="lot"){var L=LOTS[0];CAM.goal=new THREE.Vector3(L.x,0,L.z);return select("lot",L);}', 'if(c2==="lot"){wbShow(true);return;}')
R('["found","Found a room on the empty lot"]', '["found","Place a crew building (World › Builder)"]')
R('["room","Click a room to see its crew"]', '["room","Click a building to open it and see its crew"]')

# ---- early state (buildZone runs before the rest of the world code)
R('var PICK=[];', 'var PICK=[],BLDS=[],HB={},EXTS={},OPENB=null,HOVERB=null,PLACE=null,WB={on:false,sel:null},TER=150;\n'+r'''var CHT={lead:"planner",mechanic:"mechanic",sentinel:"sentinel"};
var BT={planner:{name:"Planner HQ",file:"m/host/planner_hq",col:"#ffb050",hex:0xffb050,chair:"lead",who:"the planner"},
  sentinel:{name:"Sentinel watch",file:"m/host/sentinel_watch",col:"#ff3030",hex:0xff3030,chair:"sentinel",who:"the sentinel"},
  mechanic:{name:"Mechanic shop",file:"m/host/mechanic_shop",col:"#3cff64",hex:0x3cff64,chair:"mechanic",who:"the mechanic"},
  crew:{name:"Crew building",file:"m/v6/crew_room"}};'''+'\n')

# ---- the host buildings' layouts replace the old bridge: BRIDGE is the planner's, BRIDGE.sentinel / .mechanic their own
a = s.index('var BRIDGE={'); b = s.index('BRIDGE.x=0;BRIDGE.z=0;BRIDGE.S=1;', a) + len('BRIDGE.x=0;BRIDGE.z=0;BRIDGE.S=1;')
s = s[:a] + 'var HL=' + J(HL) + ';var BRIDGE=HL.planner;BRIDGE.x=0;BRIDGE.z=0;BRIDGE.S=1;BRIDGE.sentinel=HL.sentinel;BRIDGE.mechanic=HL.mechanic;' + s[b:]

# nav inside a host building: a clearance field over its interior polygon and wall rects, A* with a binary heap.
RF("bridgeNav", r'''function pinPoly(x,z,P){var c=false;for(var i=0,j=P.length-1;i<P.length;j=i++){var a=P[i],b=P[j];if((a[1]>z)!==(b[1]>z)&&x<(b[0]-a[0])*(z-a[1])/(b[1]-a[1])+a[0])c=!c;}return c;}
function segD(px,pz,a,b){var dx=b[0]-a[0],dz=b[1]-a[1],L=dx*dx+dz*dz,t=L?Math.max(0,Math.min(1,((px-a[0])*dx+(pz-a[1])*dz)/L)):0;return Math.hypot(px-a[0]-t*dx,pz-a[1]-t*dz);}
function bridgeNav(L){L=L||BRIDGE;var W=L.W,D=L.D,c=.25,nx=Math.round(2*W/c),nz=Math.round(2*D/c),clr=new Float32Array(nx*nz),P=L.interior;
  for(var j=0;j<nz;j++)for(var i=0;i<nx;i++){var x=-W+(i+.5)*c,z=-D+(j+.5)*c,m;
    if(P){if(!pinPoly(x,z,P)){clr[j*nx+i]=0;continue;}m=1e9;for(var e=0,f=P.length-1;e<P.length;f=e++)m=Math.min(m,segD(x,z,P[e],P[f]));}else m=Math.min(x+W,W-x,z+D,D-z);
    for(var k=0;k<L.walls.length;k++){var q=L.walls[k],d=Math.hypot(Math.max(q[0]-x,0,x-q[1]),Math.max(q[2]-z,0,z-q[3]));if(d<m)m=d;}
    clr[j*nx+i]=m;}
  return {nx:nx,nz:nz,c:c,clr:clr};}''')
RF("bridgePath", r'''function bridgePath(a,b,L){L=L||BRIDGE;var N=L.nav||(L.nav=bridgeNav(L)),W=L.W,D=L.D,c=N.c,nx=N.nx,nz=N.nz,r=L.radius||.42;
  function ix(p){return Math.max(0,Math.min(nz-1,Math.floor((p[1]+D)/c)))*nx+Math.max(0,Math.min(nx-1,Math.floor((p[0]+W)/c)));}
  function pt(k){return [(k%nx+.5)*c-W,(((k/nx)|0)+.5)*c-D];}
  var s0=ix(a),g=ix(b);
  /* a cell a droid fits costs 1, a tight one 25 (only near its start or goal, by a bench or a pod), a wall stops it */
  function cost(k){var q=N.clr[k];if(q>=r)return 1;if(k===s0||k===g)return 1;var p=pt(k);if(q>.05&&(Math.hypot(p[0]-a[0],p[1]-a[1])<.9||Math.hypot(p[0]-b[0],p[1]-b[1])<.9))return 2;return q>.18?25:0;}
  var dist=new Float32Array(nx*nz).fill(1e9),from=new Int32Array(nx*nz).fill(-1),heap=[],gi=g%nx,gj=(g/nx)|0;
  function h(k){var dx=Math.abs(k%nx-gi),dz=Math.abs(((k/nx)|0)-gj);return Math.max(dx,dz)+.414*Math.min(dx,dz);}
  function push(f,k){heap.push([f,k]);var i=heap.length-1;while(i>0){var p=(i-1)>>1;if(heap[p][0]<=heap[i][0])break;var t=heap[p];heap[p]=heap[i];heap[i]=t;i=p;}}
  function pop(){var top=heap[0],last=heap.pop();if(heap.length){heap[0]=last;var i=0;for(;;){var l=2*i+1,rr=l+1,m=i;if(l<heap.length&&heap[l][0]<heap[m][0])m=l;if(rr<heap.length&&heap[rr][0]<heap[m][0])m=rr;if(m===i)break;var t=heap[m];heap[m]=heap[i];heap[i]=t;i=m;}}return top;}
  dist[s0]=0;push(h(s0),s0);var found=false,n=0;
  while(heap.length&&n<60000){var cur=pop()[1];n++;if(cur===g){found=true;break;}var cx=cur%nx,cz=(cur/nx)|0;
    for(var dz=-1;dz<=1;dz++)for(var dx=-1;dx<=1;dx++){if(!dx&&!dz)continue;var x=cx+dx,z=cz+dz;if(x<0||z<0||x>=nx||z>=nz)continue;var nn=z*nx+x,w=cost(nn);if(!w)continue;
      if(dx&&dz&&(!cost(cz*nx+x)||!cost(z*nx+cx)))continue;var nd=dist[cur]+(dx&&dz?1.414:1)*w;if(nd<dist[nn]){dist[nn]=nd;from[nn]=cur;push(nd+h(nn),nn);}}}
  if(!found)return [[b[0],b[1]]];
  var cells=[];for(var k=g;k>=0;k=from[k]){cells.push(k);if(k===s0)break;}cells.reverse();
  function clear(p,q){var l=Math.hypot(q[0]-p[0],q[1]-p[1]),m=Math.ceil(l/.12);for(var t=1;t<m;t++){var k=ix([p[0]+(q[0]-p[0])*t/m,p[1]+(q[1]-p[1])*t/m]);if(cost(k)!==1&&cost(k)!==2)return false;}return true;}
  var out=[],cp=[a[0],a[1]],i0=0;
  while(i0<cells.length-1){var best=i0+1;for(var q=cells.length-1;q>i0+1;q--)if(clear(cp,pt(cells[q]))){best=q;break;}cp=pt(cells[best]);out.push(cp);i0=best;}
  if(out.length)out[out.length-1]=[b[0],b[1]];else out.push([b[0],b[1]]);return out;}''')
R('function chGo(C,x,z,rot,mode){C.path=bridgePath([C.root.position.x,C.root.position.z],[x,z]);', 'function chGo(C,x,z,rot,mode){C.path=bridgePath([C.root.position.x,C.root.position.z],[x,z],C.L);')

# the planner's droid and kit go into the Planner HQ's interior group
R('  var g=new THREE.Group();g.position.set(BRIDGE.x,0,BRIDGE.z);g.scale.setScalar(BRIDGE.S);scene.add(g);BRIDGE.group=g;\n', '  var g=HB.planner.inner;BRIDGE.group=g;\n')
a = s.index('  var hit=new THREE.Mesh(new THREE.BoxGeometry(2*BRIDGE.W,.3,2*BRIDGE.D)'); b = s.index('\n', s.index('BRIDGE.lab=document.createElement("div")', a)) + 1
s = s[:a] + s[b:]
R('glbFromJson("m/bridge.json").then(function(K){var k=K.scene;', 'glbFromJson("m/host/planner_hq.json").then(function(K){var k=K.scene;')
R('    g.add(k);instMats(k);BRIDGE.kit=k;}).catch(function(e){console.error(e);});\n  chLoad(g);\n', '    g.add(k);BRIDGE.kit=k;HB.planner.kit=k;}).catch(function(e){console.error(e);});\n')
R('function chLoad(g){Object.keys(CHDEF).forEach(function(k){var D=CHDEF[k],L=BRIDGE[k];if(!L)return;', 'function chLoad(g,only){Object.keys(CHDEF).forEach(function(k){if(only&&k!==only)return;var D=CHDEF[k],L=BRIDGE[k];if(!L)return;')
R("var root=new THREE.Group();root.add(c);g.add(root);var p0=L.podMark;root.position.set(p0[0],0,p0[1]);", "var root=new THREE.Group();root.add(c);g.add(root);var p0=L.podMark;root.position.set(p0[0],L.F||0,p0[1]);")
# the start of the day: no bridge to build, the home view frames the world
R('  if(!BRIDGE.group){if(!location.hash&&CAM.dist===190&&!CAM.goal){CAM.dist=fitDist(3*ROOM.w+2*GAP,3*ROOM.d+2*GAP);CAM.target.set(0,0,.5);}buildBridge();schedTick(false);paintAll(true);}',
  '  if(!BRIDGE.inited){BRIDGE.inited=1;if(!location.hash&&CAM.dist===190&&!CAM.goal)homeView(true);schedTick(false);paintAll(true);}')
R('if(BRIDGE.trim)BRIDGE.trim.emissiveIntensity=(.8+(HOVERZ==="lead"?', 'if(BRIDGE.trim)BRIDGE.trim.emissiveIntensity=(.8+(HOVERB&&HOVERB===HB.planner?')
# chairs: the floor under them is their own building's
R('  if(b.fyT<=0&&BRIDGE.kit){b.fyT=.3;CHRC.set(new THREE.Vector3(rp.x,rp.y+3,rp.z),CHDN);var hs=CHRC.intersectObject(BRIDGE.kit,true);',
  '  var KT=HB[CHT[k]]&&HB[CHT[k]].kit;if(b.fyT<=0&&KT){b.fyT=.3;CHRC.set(new THREE.Vector3(rp.x,rp.y+3,rp.z),CHDN);var hs=CHRC.intersectObject(KT,true);')
R('  b.fy=(BRIDGE.F||0);b.halo.userData.nopick', '  b.fy=(HL[CHT[k]].F||0);b.halo.userData.nopick')
RF("centreFramed", '''function centreFramed(){var B=HB.planner;if(!B||!B.placed)return false;var bb=bBox(B);return Math.abs(CAM.target.x-B.x)<(bb[1]-bb[0])*.25&&Math.abs(CAM.target.z-B.z)<(bb[3]-bb[2])*.25&&CAM.dist<=fitDist(bb[1]-bb[0],bb[3]-bb[2])*1.1;}''')
RF("leadLabels", '''function leadLabels(){bldLabels();chairLabels();}''')
R('var D=CHC[k],b=D.b();if(!b||!b.lab||!b.decor)return;var o=D.o(),sel=chairSel(k);', 'var D=CHC[k],b=D.b();if(!b||!b.lab||!b.decor)return;if(!bOpen(HB[CHT[k]],.5)){b.lab.classList.remove("on");b.say.classList.remove("on");return;}var o=D.o(),sel=chairSel(k);')
R('function openLead(){select("lead");frameBox(BRIDGE.x,BRIDGE.z,2*BRIDGE.W*BRIDGE.S,2*BRIDGE.D*BRIDGE.S);paintCard();}',
  'function openLead(){select("lead");if(HB.planner&&HB.planner.placed)frameB(HB.planner);else toast("Place the Planner HQ first: World › Builder","warn");paintCard();}')
R('D.CHPOD=function(k){var b=CHC[k].b(),P=k==="lead"?BRIDGE.podMark:BRIDGE[k].podMark;', 'D.CHPOD=function(k){var b=CHC[k].b(),P=HL[CHT[k]].podMark;')
# smoke is hidden while the Planner HQ is closed
R('  SMOKE.forEach(function(s){if(!s.alive)return;s.age+=dt;', '  var SO=bOpen(HB.planner,.3);SMOKE.forEach(function(s){if(!s.alive)return;s.visible=SO;s.age+=dt;')

# ---- picking: only what is in the scene and visible; buildings are picks of their own
R('function hit(x,y){ndc.set(x/innerWidth*2-1,-(y/innerHeight)*2+1);ray.setFromCamera(ndc,cam);var h=ray.intersectObjects(PICK,false),i,p;',
  'function live(o){for(var q=o;q;q=q.parent){if(!q.visible)return false;if(q===scene)return true;}return false;}\nfunction hit(x,y){if(PLACE)return null;ndc.set(x/innerWidth*2-1,-(y/innerHeight)*2+1);ray.setFromCamera(ndc,cam);var h=ray.intersectObjects(PICK,false).filter(function(q){return live(q.object);}),i,p;')
R('  if(!drag){var p=hit(e.clientX,e.clientY);HOVER=p&&p.type==="droid"?p.d:null;',
  '  if(!drag){if(PLACE){wbGhost(e);return;}var p=hit(e.clientX,e.clientY);bHover(p,e);HOVER=p&&p.type==="droid"?p.d:null;')
R('HOVERZ=p&&(p.type==="zone"||p.type==="seat")?p.Z:p&&p.type==="droid"?p.d.Z:p&&p.type==="lead"?"lead":null;canvas.style.cursor=p?"pointer":"default";',
  'HOVERZ=p&&(p.type==="zone"||p.type==="seat")?p.Z:p&&p.type==="droid"?p.d.Z:p&&p.type==="bld"&&p.B.Z?p.B.Z:null;canvas.style.cursor=p?"pointer":"default";')
R('canvas.title=p?(p.type==="droid"?"":', 'canvas.title=p?(p.type==="droid"||p.type==="bld"?"":')
R('  else if(drag.moved){var bs=$("boxsel");', '  else if(drag.moved&&!PLACE){var bs=$("boxsel");')
R('canvas.addEventListener("pointerdown",function(e){canvas.focus();', 'canvas.addEventListener("pointerdown",function(e){canvas.focus();$("btip").style.display="none";')
R('  if(dd.b!==0)return;\n', '  if(dd.b!==0)return;\n  if(PLACE){if(!dd.moved)wbPlace();return;}\n')
R('DROIDS.forEach(function(d){d.root.getWorldPosition(v);v.y+=.8;v.project(cam);', 'DROIDS.forEach(function(d){if(!dOpen(d))return;d.root.getWorldPosition(v);v.y+=.8;v.project(cam);')
R('else if(p.type==="chair")selChair(p.w,true);else if(p.type==="lead")openLead();\n});', 'else if(p.type==="chair")selChair(p.w,true);else if(p.type==="bld")openBld(p.B);\n});')
R("if(/^[1-9]$/.test(k)&&ZONES[+k-1]){focusZone(ZONES[+k-1]);select(\"zone\",ZONES[+k-1]);return;}",
  "if(/^[1-9]$/.test(k)&&ZONES[+k-1]){if(focusZone(ZONES[+k-1]))select(\"zone\",ZONES[+k-1]);return;}\n  if(k===\"0\"||k===\"home\"){homeView();return;}")
R('var k=e.key.toLowerCase();KEYS[k]=true;', 'var k=e.key.toLowerCase();if(wbKey(k,e))return;KEYS[k]=true;')
R('function cycle(st){var list=DROIDS.filter(function(d){return d.u.state===st;});', 'function cycle(st){var list=DROIDS.filter(function(d){return d.u.state===st&&d.Z.placed;});')
R('function goAlert(){if(!LASTALERT){', 'function goAlert(){if(!LASTALERT||(LASTALERT.Z&&!LASTALERT.Z.placed)){')
R('var v=new THREE.Vector3();k.root.getWorldPosition(v);LASTALERT=v.clone();PINGS.push({x:v.x,z:v.z,t:0});',
  'if(k.Z.placed){var v=new THREE.Vector3();k.root.getWorldPosition(v);LASTALERT=v.clone();LASTALERT.Z=k.Z;PINGS.push({x:v.x,z:v.z,t:0});}')
R('var s=DROIDS.filter(function(d){return d.u.state==="silent";})[0];if(s)select("droids",[s]);}', 'var s=DROIDS.filter(function(d){return d.u.state==="silent"&&d.Z.placed;})[0];if(s)select("droids",[s]);}')
R('canvas.addEventListener("wheel",function(e){e.preventDefault();CAM.dist=Math.max(9,Math.min(1.35*fitDist(3*ROOM.w+2*GAP,3*ROOM.d+2*GAP),',
  'canvas.addEventListener("wheel",function(e){e.preventDefault();var WB0=worldBox();CAM.dist=Math.max(9,Math.min(Math.max(120,1.45*fitDist(WB0[1]-WB0[0],WB0[3]-WB0[2])),')
R('function focusZone(Z){frameBox(Z.x,Z.z,ROOM.w,ROOM.d);}', 'function focusZone(Z){if(!Z.placed){toast(Z.id+" has no building yet: place it from World › Builder","warn");return false;}frameB(Z.B);return true;}')
R('CAM.target.x=Math.max(-RX-4,Math.min(RX+4,CAM.target.x));CAM.target.z=Math.max(-RZ-6,Math.min(RZ+6,CAM.target.z));', 'var cb=WB.on?[-TER,TER,-TER,TER]:worldBox();CAM.target.x=Math.max(cb[0]-10,Math.min(cb[1]+10,CAM.target.x));CAM.target.z=Math.max(cb[2]-10,Math.min(cb[3]+14,CAM.target.z));')
# droids of a building that is not placed stand still; a closed building hides its droids' labels
R('function updateDroid(d,dt){', 'function updateDroid(d,dt){if(!d.Z.placed)return;')
R('  DROIDS.forEach(function(d){var u=d.u,sel=SEL.ds.indexOf(d)>=0;d.root.getWorldPosition(labPos);',
  '  DROIDS.forEach(function(d){var u=d.u,sel=SEL.ds.indexOf(d)>=0;if(!dOpen(d)){d.label.classList.remove("on");d.say.classList.remove("on");return;}d.root.getWorldPosition(labPos);')
R('var hz=HOVERZ&&HOVERZ!=="lead"&&HOVERZ!==SEL.Z?HOVERZ:null;roomLab.classList.toggle("on",!!hz);', 'var hz=null;roomLab.classList.toggle("on",false);')
# selecting nothing closes the clicked building
R('  if(!(SEL.kind==="droids"&&SEL.ds.length===1))CAM.follow=null;\n  paintAll();\n}', '  if(!(SEL.kind==="droids"&&SEL.ds.length===1))CAM.follow=null;\n  if(SEL.kind==="none")OPENB=null;\n  paintAll();\n}')
# the frame: buildings open and close
R('  leadTick(dt);\n  if(PHONE.matches){requestAnimationFrame(frame);return;}', '  leadTick(dt);\n  if(PHONE.matches){requestAnimationFrame(frame);return;}\n  bldTick(dt);')

# ---- the minimap: real footprints in their colours, droid dots, click a building to frame it
a = s.index("function drawMini(){"); b = s.index("\nmini.addEventListener(\"pointerdown\"", a)
s = s[:a] + r'''function drawMini(){
  var W=mini.clientWidth,H=mini.clientHeight;if(!W)return;var dpr=Math.min(2,devicePixelRatio||1);
  if(mini.width!==Math.round(W*dpr)||mini.height!==Math.round(H*dpr)){mini.width=Math.round(W*dpr);mini.height=Math.round(H*dpr);}
  var x=mini.getContext("2d");x.setTransform(dpr,0,0,dpr,0,0);x.clearRect(0,0,W,H);
  var bb=worldBox(),m=12;if(PLACE){var gb=polyBox(PLACE.poly);bb=[Math.min(bb[0],gb[0]),Math.max(bb[1],gb[1]),Math.min(bb[2],gb[2]),Math.max(bb[3],gb[3])];}
  MB={x0:bb[0]-m,x1:bb[1]+m,z0:bb[2]-m,z1:bb[3]+m};
  var s=Math.min(W/(MB.x1-MB.x0),H/(MB.z1-MB.z0)),ox=(W-(MB.x1-MB.x0)*s)/2,oz=(H-(MB.z1-MB.z0)*s)/2,X=function(v){return ox+(v-MB.x0)*s;},Z=function(v){return oz+(v-MB.z0)*s;};
  function poly(P){x.beginPath();P.forEach(function(p,i){i?x.lineTo(X(p[0]),Z(p[1])):x.moveTo(X(p[0]),Z(p[1]));});x.closePath();}
  if(WB.on){x.strokeStyle="rgba(200,184,154,.08)";x.lineWidth=1;var st=10;for(var gx=Math.ceil(MB.x0/st)*st;gx<MB.x1;gx+=st){x.beginPath();x.moveTo(X(gx),0);x.lineTo(X(gx),H);x.stroke();}for(var gz=Math.ceil(MB.z0/st)*st;gz<MB.z1;gz+=st){x.beginPath();x.moveTo(0,Z(gz));x.lineTo(W,Z(gz));x.stroke();}}
  var sb=selB();
  BLDS.forEach(function(B){if(!B.placed)return;var on=B===sb||B===OPENB,hv=B===HOVERB||B===WB.sel,c=B.col,P=wPoly(B);
    poly(P);x.fillStyle=c+(on?"44":hv?"33":"22");x.fill();x.strokeStyle=on?"#f7bd4e":hv?c:c+"bb";x.lineWidth=on?2:hv?1.6:1;x.stroke();
    var q=polyBox(P);x.fillStyle=c;x.font="600 8px 'IBM Plex Mono', monospace";x.textAlign="center";var tx=B.Z?B.Z.id:{planner:"HQ",sentinel:"watch",mechanic:"shop"}[B.t];if(x.measureText(tx).width<(q[1]-q[0])*s-2)x.fillText(tx,X((q[0]+q[1])/2),Z((q[2]+q[3])/2)+3);x.textAlign="start";});
  if(PLACE){poly(PLACE.poly);x.fillStyle=PLACE.ok?"rgba(95,206,155,.25)":"rgba(255,81,71,.3)";x.fill();x.setLineDash([3,2]);x.strokeStyle=PLACE.ok?"#5fce9b":"#ff5147";x.lineWidth=1.2;x.stroke();x.setLineDash([]);}
  var v=new THREE.Vector3();
  DROIDS.forEach(function(d){if(!d.Z.placed)return;d.root.getWorldPosition(v);var sel=SEL.ds.indexOf(d)>=0;x.fillStyle=sel?"#ffffff":SC[d.u.state];x.fillRect(X(v.x)-(sel?2:1.5),Z(v.z)-(sel?2:1.5),sel?4:3,sel?4:3);});
  Object.keys(CHC).forEach(function(k){var b=CHC[k].b(),B=HB[CHT[k]];if(!b||!b.root||!B||!B.placed)return;b.root.getWorldPosition(v);x.fillStyle=CHC[k].col;x.beginPath();x.arc(X(v.x),Z(v.z),2.4,0,7);x.fill();x.strokeStyle="#03060c";x.lineWidth=.8;x.stroke();});
  PINGS.forEach(function(p){var r=4+(p.t%1)*14;x.strokeStyle="rgba(255,81,71,"+(1-(p.t%1))+")";x.lineWidth=1.5;x.beginPath();x.arc(X(p.x),Z(p.z),r,0,7);x.stroke();});
  var cs=[[0,42],[innerWidth,42],[innerWidth,innerHeight-190],[0,innerHeight-190]].map(function(c){return groundAt(c[0],c[1]);});
  if(cs.every(Boolean)){x.strokeStyle="rgba(219,230,242,.75)";x.lineWidth=1;x.beginPath();cs.forEach(function(p,i){i?x.lineTo(X(p.x),Z(p.z)):x.moveTo(X(p.x),Z(p.z));});x.closePath();x.stroke();}
  if(!BLDS.some(function(B){return B.placed;})){x.fillStyle="#6f8299";x.font="500 10px 'IBM Plex Sans', sans-serif";x.textAlign="center";x.fillText("empty terrain",W/2,H/2);x.textAlign="start";}
  MINI={s:s,ox:ox,oz:oz};
}
function miniAt(e){var r=mini.getBoundingClientRect();return [MB.x0+(e.clientX-r.left-MINI.ox)/MINI.s,MB.z0+(e.clientY-r.top-MINI.oz)/MINI.s];}
function miniGo(e){if(!MINI)return;var p=miniAt(e);CAM.target.set(p[0],0,p[1]);CAM.goal=null;CAM.follow=null;}''' + s[b:]
R('mini.addEventListener("pointerdown",function(e){mdrag=true;mini.setPointerCapture(e.pointerId);miniGo(e);});',
  'mini.addEventListener("pointerdown",function(e){if(!MINI)return;var p=miniAt(e),B=bAt(p[0],p[1]);if(B&&!PLACE){openBld(B);return;}mdrag=true;mini.setPointerCapture(e.pointerId);miniGo(e);});')

# ---- the buildings themselves
R('/* ---------------- selection: none → room → member, Esc goes back up ---------------- */', r'''/* ---------------- the world: buildings placed on the terrain ---------------- */
function extLoad(t){var f=BT[t].file+"_ext.json";return EXTS[t]||(EXTS[t]=glbFromJson(f).catch(function(e){console.error(e);return null;}));}
/* polygons: local footprint -> world, boxes, distances */
function bRot(r,p){var a=r*Math.PI/2,c=Math.cos(a),s=Math.sin(a);return [p[0]*c+p[1]*s,-p[0]*s+p[1]*c];}
function tPoly(P,x,z,r){return P.map(function(p){var q=bRot(r,p);return [x+q[0],z+q[1]];});}
function wPoly(B){return tPoly(B.L.footprint,B.x,B.z,B.r);}
function polyBox(P){var b=[1e9,-1e9,1e9,-1e9];P.forEach(function(p){b[0]=Math.min(b[0],p[0]);b[1]=Math.max(b[1],p[0]);b[2]=Math.min(b[2],p[1]);b[3]=Math.max(b[3],p[1]);});return b;}
function bBox(B){return polyBox(wPoly(B));}
function segX(a,b,c,d){function o(p,q,r){return (q[0]-p[0])*(r[1]-p[1])-(q[1]-p[1])*(r[0]-p[0]);}var d1=o(a,b,c),d2=o(a,b,d),d3=o(c,d,a),d4=o(c,d,b);return (d1>0)!==(d2>0)&&(d3>0)!==(d4>0);}
function polyDist(A,B){var i,j,m=1e9;for(i=0;i<A.length;i++)for(j=0;j<B.length;j++)if(segX(A[i],A[(i+1)%A.length],B[j],B[(j+1)%B.length]))return 0;
  if(pinPoly(A[0][0],A[0][1],B)||pinPoly(B[0][0],B[0][1],A))return 0;
  for(i=0;i<A.length;i++)for(j=0;j<B.length;j++){m=Math.min(m,segD(A[i][0],A[i][1],B[j],B[(j+1)%B.length]),segD(B[j][0],B[j][1],A[i],A[(i+1)%A.length]));}return m;}
function bAt(x,z){for(var i=BLDS.length-1;i>=0;i--){var B=BLDS[i];if(B.placed&&pinPoly(x,z,wPoly(B)))return B;}return null;}
/* the polygon pushed out by d (mitred: the footprints are orthogonal or a regular hexagon) */
function polyOff(P,d){var n=P.length,ar=0,i;for(i=0;i<n;i++){var a=P[i],b=P[(i+1)%n];ar+=a[0]*b[1]-b[0]*a[1];}var sg=ar>0?1:-1,out=[];
  for(i=0;i<n;i++){var p=P[(i+n-1)%n],c=P[i],q=P[(i+1)%n],e1=[c[0]-p[0],c[1]-p[1]],e2=[q[0]-c[0],q[1]-c[1]],l1=Math.hypot(e1[0],e1[1]),l2=Math.hypot(e2[0],e2[1]);
    var n1=[sg*e1[1]/l1,-sg*e1[0]/l1],n2=[sg*e2[1]/l2,-sg*e2[0]/l2],k=1+n1[0]*n2[0]+n1[1]*n2[1];out.push([c[0]+(n1[0]+n2[0])/k*d,c[1]+(n1[1]+n2[1])/k*d]);}return out;}
function shapeOf(P){var sh=new THREE.Shape();P.forEach(function(p,i){i?sh.lineTo(p[0],-p[1]):sh.moveTo(p[0],-p[1]);});return sh;}
/* a flat band round a footprint: the hover and selection glow, the ghost's outline */
function bandGeo(P,d0,d1){var sh=shapeOf(polyOff(P,d1)),h=new THREE.Path();polyOff(P,d0).forEach(function(p,i){i?h.lineTo(p[0],-p[1]):h.moveTo(p[0],-p[1]);});sh.holes.push(h);var g=new THREE.ShapeGeometry(sh);g.rotateX(-Math.PI/2);return g;}
function newB(t,L,Z,inner){
  var B={t:t,L:L,Z:Z||null,x:0,z:0,r:0,placed:false,k:0,ka:-1,root:new THREE.Group(),inner:inner||new THREE.Group(),parts:[],tints:[],shell:[],gl:0,h:8,ext:null};
  B.root.add(B.inner);B.span=Math.max(2*L.W,2*L.D)+.7;B.col=Z?hex(Z.color):BT[t].col;B.hex=Z?Z.color:BT[t].hex;B.name=Z?Z.id:BT[t].name;
  var ex=new THREE.ExtrudeGeometry(shapeOf(L.footprint),{depth:1,bevelEnabled:false});ex.rotateX(-Math.PI/2);
  B.pick=new THREE.Mesh(ex,new THREE.MeshBasicMaterial({visible:false}));B.pick.scale.y=B.h;B.pick.userData.pick={type:"bld",B:B};B.root.add(B.pick);PICK.push(B.pick);
  B.glow=new THREE.Mesh(bandGeo(L.footprint,.2,1.6),new THREE.MeshBasicMaterial({color:B.hex,transparent:true,opacity:0,depthWrite:false,blending:THREE.AdditiveBlending}));B.glow.position.y=.04;B.glow.renderOrder=2;B.glow.visible=false;B.root.add(B.glow);
  B.lab=document.createElement("div");B.lab.className="lab room bl";B.lab.style.color=B.col;$("labels").appendChild(B.lab);
  extLoad(t).then(function(G){if(G)extAttach(B,G);});BLDS.push(B);return B;}
/* the exterior: the gallery's tints; Roof, Upper, FacadeUpper lift and fade as the building opens */
function extAttach(B,G){if(B.ext)return;var e=G.scene.clone(true),hx=B.hex;
  e.traverse(function(o){if(!o.isMesh)return;o.castShadow=true;o.receiveShadow=true;o.material=[].concat(o.material).map(function(m){m=m.clone();
    if(m.name==="SignTint"){m.emissive=new THREE.Color(hx).lerp(new THREE.Color(0xffffff),.6);m.emissiveIntensity=.9;B.tints.push([m,.9]);}
    else if(m.name==="BandTint"){m.color.multiply(new THREE.Color(hx));}
    else if(/Tint$/.test(m.name)){m.color=new THREE.Color(hx).multiplyScalar(.35);m.emissive=new THREE.Color(hx);m.emissiveIntensity=.45;B.tints.push([m,.45]);}
    else if(m.emissive&&!m.emissiveMap&&m.emissive.getHex()===0&&m.name!=="TrimLine"){m.emissive=new THREE.Color(hx);m.emissiveIntensity=0;B.shell.push(m);}
    return m;});if(o.material.length===1)o.material=o.material[0];});
  ["Roof","Upper","FacadeUpper","FacadeLower","Base"].forEach(function(n){var o=e.getObjectByName(n);if(!o)return;var ms=[];o.traverse(function(q){if(q.isMesh)[].concat(q.material).forEach(function(x){ms.push(x);});});B.parts.push({n:n,o:o,y:o.position.y,mats:ms});});
  B.root.add(e);B.ext=e;var bb=new THREE.Box3().setFromObject(e);B.h=Math.max(3,bb.max.y-B.root.position.y);B.pick.scale.y=B.h;B.ka=-1;}
function applyOpen(B){var k=B.k;
  B.parts.forEach(function(p){var f=p.n==="Base"||p.n==="FacadeLower"?0:p.n==="Roof"?Math.min(1,k*1.6):p.n==="Upper"?Math.min(1,k*1.3):Math.min(1,Math.max(0,(k-.2)*2));
    if(p.n==="Roof")p.o.position.y=p.y+f*6;else if(p.n==="Upper"&&!(p.o.parent&&p.o.parent.name==="Roof"))p.o.position.y=p.y+f*3;
    p.o.visible=f<.999;p.mats.forEach(function(m){m.opacity=1-f;m.transparent=f>.001;m.depthWrite=f<.05;});});
  B.inner.visible=k>.08||!B.ext;}
function bOpen(B,t){return !!(B&&B.placed&&(B.k>t||!B.ext));}
function dOpen(d){return d.Z.placed&&bOpen(d.Z.B,.5);}
function selB(){if((SEL.kind==="zone"||SEL.kind==="seat"||SEL.kind==="droids")&&SEL.Z)return SEL.Z.B;if(SEL.kind==="lead")return HB.planner||null;if(SEL.kind==="chair")return HB[CHT[SEL.chair]]||null;return null;}
var BCV=new THREE.Vector3();
function bldTick(dt){var sb=selB();
  BLDS.forEach(function(B){if(!B.placed)return;var tg;
    if(B===sb||B===OPENB)tg=1;else{var r=(CAM.dist*.6+Math.hypot(CAM.target.x-B.x,CAM.target.z-B.z))/Math.max(B.span,26);tg=Math.min(1,Math.max(0,(2.5-r)/.8));}
    B.k+=(tg-B.k)*Math.min(1,dt*3.2);if(Math.abs(tg-B.k)<.002)B.k=tg;if(Math.abs(B.k-B.ka)>.001){B.ka=B.k;applyOpen(B);}
    var hv=B===HOVERB&&!PLACE,on=B===sb||B===OPENB||B===WB.sel,pu=.5+.5*Math.sin(acc*4);
    B.glow.visible=hv||on;if(B.glow.visible)B.glow.material.opacity=hv?.6+.3*pu:.45;
    B.tints.forEach(function(e){e[0].emissiveIntensity=e[1]*(hv?1.9+.5*pu:on?1.4:1);});var gl=hv?.1+.06*pu:0;if(gl!==B.gl){B.gl=gl;B.shell.forEach(function(m){m.emissiveIntensity=gl;});}});}
/* the label over a closed building: its name and status */
var BLV=new THREE.Vector3();
function bShort(B){if(B.Z){var c=counts(B.Z.members);return B.Z.members.length+"/"+B.Z.seats+" · "+c.working+" working"+(c.silent?" · "+c.silent+" silent":"");}return BT[B.t].chair==="lead"?"planner · "+SWORD[LEAD.state]:BT[B.t].chair+" · "+SWORD[CHC[BT[B.t].chair].o().state];}
function bStatus(B){if(B.Z){var Z=B.Z,c=counts(Z.members);return Z.repo+" · "+Z.members.length+"/"+Z.seats+" seats · "+c.working+" working"+(c.silent?" · "+c.silent+" silent":"");}
  var o=CHC[BT[B.t].chair].o();return BT[B.t].who+" · "+SWORD[o.state];}
function bldLabels(){BLDS.forEach(function(B){var show=B.placed&&B.k<.55&&!PLACE;if(show){BLV.set(B.x,B.h+1.2,B.z);BLV.project(cam);show=BLV.z<1&&Math.abs(BLV.x)<1.1&&(1-BLV.y)/2*innerHeight>78&&BLV.y>-1;}
  B.lab.classList.toggle("on",show);if(!show)return;var t='<b>'+esc(B.Z?B.Z.id:BT[B.t].name)+'</b><small>'+esc(bShort(B))+'</small>';if(B.lab._t!==t){B.lab.innerHTML=t;B.lab._t=t;}
  B.lab.style.left=((BLV.x+1)/2*innerWidth)+"px";B.lab.style.top=((1-BLV.y)/2*innerHeight)+"px";B.lab.style.opacity=String(Math.min(1,(.55-B.k)*6));});}
/* hover: the building's band glows, its trims brighten, a tooltip says what it is */
function bOfPick(p){if(!p)return null;if(p.type==="bld")return p.B;if((p.type==="zone"||p.type==="seat")&&p.Z.B)return p.Z.B;if(p.type==="droid")return p.d.Z.B;if(p.type==="chair")return HB[CHT[p.w]]||null;return null;}
function bHover(p,e){HOVERB=bOfPick(p);var t=$("btip");if(!t)return;
  if(p&&p.type==="bld"){var B=p.B;t.innerHTML='<b style="color:'+B.col+'">'+esc(B.Z?B.Z.id:BT[B.t].name)+'</b><span>'+esc(bStatus(B))+'</span><small>'+(WB.on?"click to open · Move or Demolish in the builder":B.k>.9&&(B===selB()||B===OPENB)?"open":"click to open it")+'</small>';
    t.style.display="block";t.style.left=Math.min(innerWidth-260,e.clientX+16)+"px";t.style.top=(e.clientY+14)+"px";}else t.style.display="none";}
/* a click on a building opens it and frames it to fit */
function bDims(B){var b=bBox(B);return [(b[0]+b[1])/2,(b[2]+b[3])/2,b[1]-b[0],b[3]-b[2]];}
function frameB(B){if(!B||!B.placed)return;var d=bDims(B);OPENB=B;frameBox(d[0],d[1],d[2],d[3]);}
function openBld(B){if(!B||!B.placed)return;if(WB.on){WB.sel=B;wbPaint();}
  if(B.Z){select("zone",B.Z);frameB(B);}else if(B.t==="planner"){select("lead");frameB(B);paintCard();}else{select("chair",B.t);frameB(B);paintCard();}}
/* the extent of the world: every placed building */
function worldBox(){var b=null;BLDS.forEach(function(B){if(!B.placed)return;var q=bBox(B);b=b?[Math.min(b[0],q[0]),Math.max(b[1],q[1]),Math.min(b[2],q[2]),Math.max(b[3],q[3])]:q;});return b||[-36,36,-30,30];}
function homeView(now){var b=worldBox();frameBox((b[0]+b[1])/2,(b[2]+b[3])/2,b[1]-b[0]+6,b[3]-b[2]+6);OPENB=null;if(now){CAM.target.copy(CAM.goal);CAM.goal=null;}}
function wRefresh(){var b=worldBox(),cx=(b[0]+b[1])/2,cz=(b[2]+b[3])/2,r=Math.hypot(b[1]-b[0],b[3]-b[2])/2+8;
  sun.target.position.set(cx,0,cz);sun.position.set(cx+22,46,cz+18);scene.add(sun.target);var sc=sun.shadow.camera;sc.left=-r;sc.right=r;sc.top=r;sc.bottom=-r;sc.far=260;sc.updateProjectionMatrix();
  BRIDGE.x=HB.planner&&HB.planner.placed?HB.planner.x:0;BRIDGE.z=HB.planner&&HB.planner.placed?HB.planner.z:0;}
/* a crew room's group becomes its building's interior */
function bldZone(Z,g){var B=newB("crew",LAYOUT,Z,g);Z.B=B;Z.placed=false;}
/* a host building: its kit and its droid, made the first time it is placed */
function hostEnsure(t){if(HB[t])return HB[t];var B=newB(t,HL[t]);HB[t]=B;
  if(t==="planner"){buildBridge();return B;}
  glbFromJson(BT[t].file+".json").then(function(K){var k=K.scene,hx=BT[t].hex;
    k.traverse(function(o){if(!o.isMesh)return;o.castShadow=true;o.receiveShadow=true;o.material=[].concat(o.material).map(function(m){if(!/Tint$/.test(m.name))return m;m=m.clone();m.color=new THREE.Color(hx).multiplyScalar(.35);m.emissive=new THREE.Color(hx);m.emissiveIntensity=.45;return m;});if(o.material.length===1)o.material=o.material[0];});
    if(t==="sentinel")instMats(k);B.inner.add(k);B.kit=k;}).catch(function(e){console.error(e);});
  chLoad(B.inner,t);return B;}
function placeB(B,x,z,r){B.x=x;B.z=z;B.r=((r%4)+4)%4;B.root.position.set(x,0,z);B.root.rotation.y=B.r*Math.PI/2;B.root.updateMatrixWorld(true);
  if(!B.placed){scene.add(B.root);B.placed=true;B.k=0;B.ka=-1;}if(B.Z){B.Z.x=x;B.Z.z=z;B.Z.placed=true;}if(B.t==="planner"&&LD&&LD.cigFree)cigHome();wRefresh();}
function unplaceB(B){if(!B.placed)return;scene.remove(B.root);B.placed=false;B.lab.classList.remove("on");if(B.Z)B.Z.placed=false;if(B.t==="planner"&&LD&&LD.cigFree)cigHome();
  if(OPENB===B)OPENB=null;if(HOVERB===B)HOVERB=null;if(selB()===B)select("none");wRefresh();}
/* the world as data: buildings in build order */
var WKEY="fleetworld.v1",WMEM=null;
var DEMO={version:1,buildings:[{type:"planner",x:0,z:0,rot:0},{type:"sentinel",x:-21,z:0,rot:0},{type:"mechanic",x:22,z:0,rot:0},
  {type:"crew",zone:"crew",x:-21,z:-27,rot:0},{type:"crew",zone:"box",x:21,z:-27,rot:0},{type:"crew",zone:"site",x:-21,z:27,rot:180},{type:"crew",zone:"ceremony",x:21,z:27,rot:180}]};
var BORDER={planner:0,sentinel:1,mechanic:2,crew:3};
function wData(){return {version:1,buildings:BLDS.filter(function(B){return B.placed;}).sort(function(a,b){return BORDER[a.t]-BORDER[b.t];}).map(function(B){var o={type:B.t};if(B.Z)o.zone=B.Z.id;o.x=B.x;o.z=B.z;o.rot=B.r*90;return o;})};}
function wSave(){var j=JSON.stringify(wData());WMEM=j;try{localStorage.setItem(WKEY,j);}catch(e){}}
function wSaved(){try{var j=localStorage.getItem(WKEY);if(j)return JSON.parse(j);}catch(e){}return WMEM?JSON.parse(WMEM):null;}
function zoneById(id){for(var i=0;i<ZONES.length;i++)if(ZONES[i].id===id)return ZONES[i];return null;}
function bFor(t,zid){if(t==="crew"){var Z=zoneById(zid);return Z?Z.B:null;}return hostEnsure(t);}
/* check a world before loading it: known types and zones, numbers, the build order, no overlap */
function wCheck(o){if(!o||!Array.isArray(o.buildings))return "no buildings list";var seen={},ps=[],l=o.buildings;
  for(var i=0;i<l.length;i++){var b=l[i];if(!b||!(b.type in BORDER))return "building "+(i+1)+": unknown type "+(b&&b.type);
    if(!isFinite(b.x)||!isFinite(b.z)||Math.abs(b.x)>TER||Math.abs(b.z)>TER)return "building "+(i+1)+": position out of the terrain";
    if(b.type==="crew"&&!zoneById(b.zone))return "building "+(i+1)+": no crew called "+b.zone;
    var key=b.type==="crew"?"crew:"+b.zone:b.type;if(seen[key])return "two buildings for "+key;seen[key]=1;
    var L=b.type==="crew"?LAYOUT:HL[b.type],P=tPoly(L.footprint,+b.x,+b.z,Math.round((+b.rot||0)/90));
    for(var j=0;j<ps.length;j++)if(polyDist(P,ps[j][1])<2)return ps[j][0]+" and "+key+" overlap (2 m apart at least)";ps.push([key,P]);}
  if(seen.sentinel&&!seen.planner||seen.mechanic&&!seen.sentinel||Object.keys(seen).some(function(k){return /^crew:/.test(k);})&&!seen.mechanic)return "the build order is planner, sentinel, mechanic, then crews";
  return "";}
function wLoad(o,quiet){var why=wCheck(o);if(why){toast("That world can't load: "+why,"bad");return false;}
  if(PLACE)wbCancel();BLDS.slice().forEach(unplaceB);
  o.buildings.slice().sort(function(a,b){return BORDER[a.type]-BORDER[b.type];}).forEach(function(b){var B=bFor(b.type,b.zone);if(B)placeB(B,+b.x,+b.z,Math.round((+b.rot||0)/90));});
  select("none");homeView(true);wSave();if(typeof wbPaint==="function")wbPaint();if(!quiet)toast(o.buildings.length?"World loaded · "+o.buildings.length+" buildings":"An empty terrain: open the builder to place the Planner HQ","ok");return true;}
window.__WB=function(){return {scr:function(n){var B=n in HB?HB[n]:zoneById(n).B;var v=new THREE.Vector3(B.x,1,B.z);v.project(cam);return [(v.x+1)/2*innerWidth,(1-v.y)/2*innerHeight];},
  w2s:function(x,z){var v=new THREE.Vector3(x,0,z);v.project(cam);return [(v.x+1)/2*innerWidth,(1-v.y)/2*innerHeight];},k:function(){var o={};BLDS.forEach(function(B){o[B.name]=+B.k.toFixed(2);});return o;},selD:function(n){var d=DROIDS.filter(function(x){return x.u.box===n;})[0];if(d)select("droids",[d],false,{focus:true});return !!d;},st:function(n,v){var d=DROIDS.filter(function(x){return x.u.box===n;})[0];if(d){d.u.state=v;paintAll(true);}},open:function(n){openBld(n in HB?HB[n]:zoneById(n).B);},data:wData,place:PLACE};};
function worldBoot(){var q=new URLSearchParams(location.search),w=q.get("world"),sv=wSaved();["planner","sentinel","mechanic","crew"].forEach(extLoad);
  if(w==="demo"||(!sv||w==="reset")&&(q.get("stress")||q.get("sub")||/^#(room|planner|lead|mechanic|sentinel)/.test(location.hash)))wLoad(DEMO,true);
  else if(w==="empty")wLoad({version:1,buildings:[]},true);
  else if(sv&&!wCheck(sv))wLoad(sv,true);
  else{wLoad({version:1,buildings:[]},true);wStart(true);}}
''' + '/* ---------------- selection: none → room → member, Esc goes back up ---------------- */')
R('log(ZONES[0],"claude-builder","claimed crew#931");', 'worldBoot();\nlog(ZONES[0],"claude-builder","claimed crew#931");')
open("index.html", "w").write(s)
print("stage18 ok")
