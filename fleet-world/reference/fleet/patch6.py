# stage 6: room kit v4 - front desk for the room's one triage, a 3x3 grid of cubicles (bench + charging pod each),
# grid navigation (A* on a wall-clearance field, per-droid radius), Sleep clips, new idle activities.
import json
s = open("index.html").read()
L = json.load(open("../room/out5/layout.json"))
def R(a, b, n=1):
    global s
    assert s.count(a) == n, (s.count(a), a[:90]); s = s.replace(a, b)
def RF(name, new):
    """replace a whole top-level function (up to the next top-level function / comment / var)"""
    global s
    a = s.index("\nfunction " + name + "(") + 1
    ends = [s.find(t, a + 10) for t in ("\nfunction ", "\n/*", "\nvar ")]; b = min(e for e in ends if e > 0) + 1
    s = s[:a] + new.strip("\n") + "\n" + s[b:]

# ---- world placement: rooms are 21.95 x 34.35 now
R('var ROOM={w:18.35,d:24.35,seats:10};', 'var ROOM={w:28.35,d:45.67,seats:10};')
R('inner walls at x ±9.0 and z ±12', 'inner walls at x ±14 and z ±22.7')
R('x:-21.5,z:-14,w:ROOM.w', 'x:-31.2,z:-24.5,w:ROOM.w'); R('x:0,z:-14,w:ROOM.w', 'x:0,z:-24.5,w:ROOM.w')
R('x:-21.5,z:14,w:ROOM.w', 'x:-31.2,z:24.5,w:ROOM.w'); R('x:0,z:14,w:ROOM.w', 'x:0,z:24.5,w:ROOM.w')
R('LOTS=[{x:21.5,z:0,w:19.5,d:25.5,', 'LOTS=[{x:31.2,z:0,w:29.5,d:46.5,')
R('MB={x0:-33,x1:33,z0:-27.5,z1:27.5}', 'MB={x0:-48,x1:48,z0:-49.5,z1:49.5}')
R('CAM.target.x=Math.max(-34,Math.min(34,CAM.target.x));CAM.target.z=Math.max(-32,Math.min(34,CAM.target.z));',
  'CAM.target.x=Math.max(-50,Math.min(50,CAM.target.x));CAM.target.z=Math.max(-51,Math.min(51,CAM.target.z));')
# ---- the console end moved back 5 m; the name decal sits in the lobby
R('base.position.set(0,.8,-11.25)', 'base.position.set(LAYOUT.consoleX,.8,-LAYOUT.D+.75)')
R('Z.scr.position.set(0,1.88,-11.545)', 'Z.scr.position.set(LAYOUT.consoleX,1.88,-LAYOUT.D+.455)')
R('Z.sign.position.set(0,3.55,-11.74)', 'Z.sign.position.set(LAYOUT.consoleX,3.55,-LAYOUT.D+.26)')
R('tip.position.set(3.05,4.3,-11.9)', 'tip.position.set(LAYOUT.consoleX+3.05,4.3,-LAYOUT.D+.1)'); R('ant.position.set(3.05,4.1,-11.9)', 'ant.position.set(LAYOUT.consoleX+3.05,4.1,-LAYOUT.D+.1)')
R('lab.position.set(0,5.6,-9.6)', 'lab.position.set(0,5.6,-LAYOUT.D+2.4)')
R('decal.rotation.x=-Math.PI/2;decal.position.set(0,.212,7.4)', 'decal.rotation.x=-Math.PI/2;decal.position.set(0,.212,LAYOUT.D-1.3)')
R('var light=new THREE.PointLight(Z.color,.9,26,1.6);light.position.set(0,6,-2);', 'var light=new THREE.PointLight(Z.color,1.0,40,1.4);light.position.set(0,7,-5);')
R('var fill=new THREE.PointLight(0xdfe8ff,.55,24,1.6);fill.position.set(0,7,5);', 'var fill=new THREE.PointLight(0xdfe8ff,.6,36,1.4);fill.position.set(0,8,8);')
# ---- seats from the layout
R('''  /* the seats: one desk each, on the side walls; an empty one shows a green ring and a + */
  Z.stations=[];var per=Math.ceil(Z.seats/2);
  for(var i=0;i<Z.seats;i++){var side=i<per?-1:1,k=i<per?i:i-per;Z.stations.push({i:i,x:side*(hw-.8),z:-8+k*3.6,side:side,used:null,reserved:false});}''',
'''  /* the seats: seat 1 is the manager's office (the room's one triage), seats 2-10 the cubicles; an empty one shows a green ring and a + */
  Z.stations=LAYOUT.seats.map(function(q){return {i:q.i,kind:q.kind,cube:q.cube,cx:q.cx,cz:q.cz,x:q.bench[0],z:q.bench[1],bench:q.bench,n:q.n,pod:q.pod,podFace:q.podFace,door:q.door,used:null,reserved:false};});''')
R('Z.obs=Z.variant.mid==="A"?[[0,-8.4,.8]]:[];', 'Z.obs=[];   /* fixed obstacles are in the navigation field (navFor) */')
R('var CLIPOF={walk:"Walk",work:"Working",idle:"Idle",death:"Death",climbup:"ClimbUp",climbdown:"ClimbDown"};',
  'var CLIPOF={walk:"Walk",work:"Working",idle:"Idle",death:"Death",climbup:"ClimbUp",climbdown:"ClimbDown",sleep:"Sleep"};')
R('    if(!onBench){d.mixer.timeScale=u.state==="held"?0:u.state==="asleep"?.35:1;\n      playClip(d,u.state==="silent"?(d.deathReady?"death":"idle"):moving?"walk":',
  '    if(!onBench){d.mixer.timeScale=u.state==="held"?0:1;\n      if(u.state==="asleep"&&arrive&&!moving&&d.actions&&d.actions.Sleep)playClip(d,"sleep",.9);else playClip(d,u.state==="silent"?(d.deathReady?"death":"idle"):moving?"walk":')
# ---- seat choice by role
R('  st=st||Z.stations.filter(function(s){return !s.used&&!s.reserved;})[0]||null;if(st){st.used=u;st.reserved=false;}',
  '  st=st||pickSeat(Z,u.role);if(st){st.used=u;st.reserved=false;}')
R('''  else if(u.state==="working"&&st)root.position.set(st.x-st.side*.95,.2,st.z);
  else if(u.state==="asleep"&&st){root.position.set(st.side*POD_X,.2,st.z);root.rotation.y=st.side>0?-Math.PI/2:Math.PI/2;}
  else root.position.set(rnd(-2.2,2.2),.2,rnd(-6,7.5));''',
'''  else if(u.state==="working"&&st){var e0=(ROLEM?ROLES[u.role].edge+(ROLES[u.role].approach||0):.95);root.position.set(st.bench[0]+st.n[0]*e0,.2,st.bench[1]+st.n[1]*e0);root.rotation.y=Math.atan2(-st.n[0],-st.n[1]);}
  else if(u.state==="asleep"&&st){root.position.set(st.pod[0],.2,st.pod[1]);root.rotation.y=st.podFace;}
  else{var az=LAYOUT.aisleZ[Math.floor(Math.random()*LAYOUT.aisleZ.length)];root.position.set(rnd(-6,6),.2,az);}''')
R('function freeSeats(Z){', '''function hasTriage(Z){return Z.members.some(function(u){return u.role==="triage";})||Z.queue.some(function(q){return q.role==="triage";});}
function pickSeat(Z,role){return Z.stations.filter(function(s){return !s.used&&!s.reserved&&(role==="triage")===(s.kind==="desk");})[0]||null;}
function freeSeats(Z){''')
R('function trainWhy(Z){if(!Z)return "";if(Z.rise<1)return "The room is still being built";if(!freeSeats(Z).length)return Z.id+" has no free seat: all "+Z.seats+" are taken";',
  '''function trainWhy(Z,role,st){if(!Z)return "";if(Z.rise<1)return "The room is still being built";if(!freeSeats(Z).length)return Z.id+" has no free seat: all "+Z.seats+" are taken";
  if(role==="triage"&&hasTriage(Z))return Z.id+" already has its triage in the manager's office: one per room";
  if(role&&st&&!st.used&&!st.reserved&&(role==="triage")!==(st.kind==="desk"))return st.kind==="desk"?"The manager's office is for the room's triage":"A triage works in the manager's office, not in a cubicle";
  if(role&&!(st&&!st.used&&!st.reserved)&&!pickSeat(Z,role))return role==="triage"?"The manager's office is taken":"Every cubicle is taken";''')
R('  var why=trainWhy(Z);if(why){toast(why,"warn");return;}\n  st=st&&!st.used&&!st.reserved?st:freeSeats(Z)[0];',
  '  var why=trainWhy(Z,role,st);if(why){toast(why,"warn");return;}\n  st=st&&!st.used&&!st.reserved?st:pickSeat(Z,role);')
R('var Z=SEL.Z,why=trainWhy(Z);sub=', 'var Z=SEL.Z,SST=SEL.kind==="seat"?SEL.st:null,why=trainWhy(Z);sub=')
R('label:"Builder",cls:"train",cost:"2⬡4▦",why:why}', 'label:"Builder",cls:"train",cost:"2⬡4▦",why:trainWhy(Z,"builder",SST)}')
R('label:"Reviewer",cls:"train",cost:"2⬡4▦",why:why}', 'label:"Reviewer",cls:"train",cost:"2⬡4▦",why:trainWhy(Z,"reviewer",SST)}')
R('label:"Triage",cls:"train",cost:"2⬡4▦",why:why}', 'label:"Triage",cls:"train",cost:"2⬡4▦",why:trainWhy(Z,"triage",SST)}')

# ---- the layout and the navigation field
R('var ROOM={w:28.35,d:45.67,seats:10};', 'var ROOM={w:'+str(round(2*(L["W"]+.35),2))+',d:'+str(round(2*(L["D"]+.35),2))+',seats:10};\nvar LAYOUT=' + json.dumps(L, separators=(",", ":")) + ''';
function pairR(a,ca,b,cb){return ca[2]+cb[2];}
function cubeAt(x,z){var c=LAYOUT.cubes;for(var i=0;i<c.length;i++){var b=c[i];if(x>b[0]&&x<b[1]&&z>b[2]&&z<b[3])return i+1;}var q=LAYOUT.deskZone;return x>q[0]&&x<q[1]&&z>q[2]&&z<q[3]?-1:0;}
/* a field over the room floor: each 25 cm cell knows how far it is from the nearest wall, and whose cubicle it is in */
var NAVC=.25,NAVS={};
function navFor(Z){var key=Z.variant&&Z.variant.mid==="A"?"A":"B";if(NAVS[key])return NAVS[key];
  var W=LAYOUT.W,D=LAYOUT.D,nx=Math.round(2*W/NAVC),nz=Math.round(2*D/NAVC),clr=new Float32Array(nx*nz),cube=new Int8Array(nx*nz),rects=LAYOUT.walls.slice();if(key==="A")rects.push(LAYOUT.holoWall);
  for(var j=0;j<nz;j++)for(var i=0;i<nx;i++){var x=-W+(i+.5)*NAVC,z=-D+(j+.5)*NAVC,m=Math.min(x+W,W-x,z+D,D-z);
    for(var k=0;k<rects.length;k++){var r=rects[k],q=Math.hypot(Math.max(r[0]-x,0,x-r[1]),Math.max(r[2]-z,0,z-r[3]));if(q<m)m=q;}
    clr[j*nx+i]=m;cube[j*nx+i]=cubeAt(x,z);}
  return NAVS[key]={nx:nx,nz:nz,clr:clr,cube:cube,rects:rects};}
function navCell(N,x,z){var i=Math.floor((x+LAYOUT.W)/NAVC),j=Math.floor((z+LAYOUT.D)/NAVC);if(i<0||j<0||i>=N.nx||j>=N.nz)return -1;return j*N.nx+i;}
/* A*: cells a droid of this radius fits in; parked droids block; other droids' cubicles cost 8x; then the path is pulled straight */
function navPlan(d,goal,hard){
  var N=navFor(d.Z),W=LAYOUT.W,D=LAYOUT.D,nx=N.nx,nz=N.nz,r=droidR(d)+.04,p=d.root.position,own=d.st?d.st.cube:-99;
  var S=navCell(N,p.x,p.z),G=navCell(N,goal[0],goal[1]);if(S<0||G<0)return null;
  var blk=new Uint8Array(nx*nz);
  if(hard!==2)DROIDS.forEach(function(o){if(o===d||o.Z!==d.Z)return;var c=bodyC(o),rr=pairR(o,c,d,[0,0,r])-.05;if(!(anchored(o)||o.acting||!o.mv||hard&&Math.hypot(c[0]-p.x,c[1]-p.z)<3))return;
    if(Math.hypot(c[0]-goal[0],c[1]-goal[1])<rr)return;          /* someone on the goal: plan anyway, the stall logic deals with it */
    for(var z=c[1]-rr;z<=c[1]+rr;z+=NAVC)for(var x=c[0]-rr;x<=c[0]+rr;x+=NAVC){var k=navCell(N,x,z);if(k>=0&&Math.hypot(x-c[0],z-c[1])<rr&&Math.hypot(x-p.x,z-p.z)>.7)blk[k]=1;}});
  function ok(k){if(blk[k])return false;if(N.clr[k]>=r)return true;var i=k%nx,j=(k-i)/nx,x=-W+(i+.5)*NAVC,z=-D+(j+.5)*NAVC;
    return N.clr[k]>.12&&(Math.hypot(x-p.x,z-p.z)<.9||Math.hypot(x-goal[0],z-goal[1])<.9);}
  function cost(k){var c=N.cube[k];return c!==0&&c!==own&&c!==N.cube[S]?1e5:1;}   /* another droid's cubicle (or the manager's office) is off limits: only a way out if we are already in it */
  var g=new Float32Array(nx*nz).fill(1e9),from=new Int32Array(nx*nz).fill(-1),closed=new Uint8Array(nx*nz),heap=[],gi=G%nx,gj=(G-gi)/nx;
  function h(k){var i=k%nx,j=(k-i)/nx,dx=Math.abs(i-gi),dz=Math.abs(j-gj);return Math.max(dx,dz)+.414*Math.min(dx,dz);}
  function push(k,f){heap.push([f,k]);var c=heap.length-1;while(c>0){var pp=(c-1)>>1;if(heap[pp][0]<=heap[c][0])break;var t=heap[pp];heap[pp]=heap[c];heap[c]=t;c=pp;}}
  function pop(){var top=heap[0],last=heap.pop();if(heap.length){heap[0]=last;var c=0;for(;;){var a=2*c+1,b=a+1,m=c;if(a<heap.length&&heap[a][0]<heap[m][0])m=a;if(b<heap.length&&heap[b][0]<heap[m][0])m=b;if(m===c)break;var t=heap[m];heap[m]=heap[c];heap[c]=t;c=m;}}return top;}
  g[S]=0;push(S,h(S));var found=false,n=0;
  while(heap.length&&n<20000){var k=pop()[1];if(closed[k])continue;closed[k]=1;n++;if(k===G){found=true;break;}
    var i=k%nx,j=(k-i)/nx;
    for(var dj=-1;dj<=1;dj++)for(var di=-1;di<=1;di++){if(!di&&!dj)continue;var ii=i+di,jj=j+dj;if(ii<0||jj<0||ii>=nx||jj>=nz)continue;var kk=jj*nx+ii;
      if(closed[kk]||!ok(kk))continue;if(di&&dj&&(!ok(j*nx+ii)||!ok(jj*nx+i)))continue;
      var ng=g[k]+(di&&dj?1.414:1)*cost(kk);if(ng<g[kk]){g[kk]=ng;from[kk]=k;push(kk,ng+h(kk));}}}
  if(!found)return hard===2?null:navPlan(d,goal,2);   /* no way round the parked droids: plan through them, the stall logic sorts it out */
  var cells=[];for(var k=G;k>=0;k=from[k])cells.push(k);cells.reverse();
  function pt(k){var i=k%nx,j=(k-i)/nx;return [-W+(i+.5)*NAVC,-D+(j+.5)*NAVC];}
  function clear(a,b){var L=Math.hypot(b[0]-a[0],b[1]-a[1]),n=Math.ceil(L/.12);for(var t=1;t<n;t++){var x=a[0]+(b[0]-a[0])*t/n,z=a[1]+(b[1]-a[1])*t/n,k=navCell(N,x,z);if(k<0||!ok(k)||cost(k)>1&&N.cube[k]!==N.cube[G])return false;}return true;}
  var out=[],cur=[p.x,p.z],i0=0;
  while(i0<cells.length-1){var best=i0+1;for(var q=cells.length-1;q>i0+1;q--){if(clear(cur,pt(cells[q]))){best=q;break;}}cur=pt(cells[best]);out.push(cur);i0=best;}
  if(out.length)out[out.length-1]=[goal[0],goal[1]];else out.push([goal[0],goal[1]]);
  return out;}
function wallHit(d,x,z){var N=navFor(d.Z),k=navCell(N,x,z);return k<0||N.clr[k]<droidR(d)-.1;}''')

R('var oc=bodyC(o);ox=oc[0]-p.x;oz=oc[1]-p.z;q=Math.hypot(ox,oz);rr=me+oc[2];', 'var oc=bodyC(o);ox=oc[0]-p.x;oz=oc[1]-p.z;q=Math.hypot(ox,oz);rr=pairR(d,[0,0,me],o,oc);')
R('if(q<rr+.15&&ah>.7){slow=Math.min(slow,.3);if(o.mv)d.follow=1;}', 'if(q<rr+.15&&ah>.7){slow=Math.min(slow,.3);if(o.mv&&o.dir&&o.dir[0]*vx+o.dir[1]*vz>.3)d.follow=1;}')   # following = the one ahead is going our way
RF("route", 'function route(p,g,d){return g;}   /* superseded by navPlan */')
RF("legalX", 'function legalX(d,x,z){return x;}')
RF("inBay", 'function inBay(x,z){return cubeAt(x,z)!==0;}')
RF("deathFacing", '''function deathFacing(d){
  /* the facing closest to the current one with 2.2 m of open floor ahead: no walls, no one else's cubicle, no props or droids */
  var N=navFor(d.Z),p=d.root.position,y0=d.root.rotation.y,own=d.st?d.st.cube:-99,k,a,t,x,z,ok;
  for(k=0;k<24;k++){a=y0+Math.ceil(k/2)*(k%2?1:-1)*Math.PI/12;ok=true;
    for(t=.45;t<=2.2&&ok;t+=.25){x=p.x+Math.sin(a)*t;z=p.z+Math.cos(a)*t;var c=navCell(N,x,z);
      if(c<0||N.clr[c]<.35)ok=false;else if(N.cube[c]!==0&&N.cube[c]!==own)ok=false;
      if(ok)DROIDS.forEach(function(o){if(o!==d&&o.Z===d.Z){var b=bodyC(o);if(Math.hypot(x-b[0],z-b[1])<b[2]+.3)ok=false;}});}
    if(ok)return a;}
  return y0;}''')
RF("collide1", '''function collide1(){
  for(var i=0;i<DROIDS.length;i++)for(var j=i+1;j<DROIDS.length;j++){
    var a=DROIDS[i],b=DROIDS[j];if(a.Z!==b.Z)continue;
    var pa=a.root.position,pb=b.root.position,ca=bodyC(a),cb=bodyC(b),dx=cb[0]-ca[0],dz=cb[1]-ca[1],q=Math.hypot(dx,dz),rr=pairR(a,ca,b,cb);
    if(q>=rr)continue;if(q<1e-4){dx=Math.random()-.5;dz=Math.random()-.5;q=Math.hypot(dx,dz);}
    var aa=anchored(a),ab=anchored(b);if(aa&&ab)continue;
    var ia=a.u.state==="idle",ib=b.u.state==="idle",fa=aa?0:ab?1:ia&&!ib?.85:ib&&!ia?.15:.5,fb=1-fa,pen=rr-q;dx/=q;dz/=q;
    /* one pinned against a wall can't take its share: the other moves */
    if(fa>0&&fb>0){if(wallHit(a,pa.x-dx*pen*fa,pa.z-dz*pen*fa)){fa=0;fb=1;}else if(wallHit(b,pb.x+dx*pen*fb,pb.z+dz*pen*fb)){fa=1;fb=0;}}
    pa.x-=dx*pen*fa;pa.z-=dz*pen*fa;pb.x+=dx*pen*fb;pb.z+=dz*pen*fb;}
  /* walls: push each droid's circle out of the wall rectangles */
  DROIDS.forEach(function(d){if(anchored(d))return;var p=d.root.position,r=droidR(d)-.08,N=navFor(d.Z);
    for(var k=0;k<N.rects.length;k++){var w=N.rects[k],cx=Math.max(w[0],Math.min(w[1],p.x)),cz=Math.max(w[2],Math.min(w[3],p.z)),dx=p.x-cx,dz=p.z-cz,q=Math.hypot(dx,dz);
      if(q>=r)continue;
      if(q<1e-4){var l=p.x-w[0],rt=w[1]-p.x,f=p.z-w[2],bk=w[3]-p.z,m=Math.min(l,rt,f,bk);if(m===l)p.x=w[0]-r;else if(m===rt)p.x=w[1]+r;else if(m===f)p.z=w[2]-r;else p.z=w[3]+r;}
      else{p.x=cx+dx/q*r;p.z=cz+dz/q*r;}}
    p.x=Math.max(-LAYOUT.W+r,Math.min(LAYOUT.W-r,p.x));p.z=Math.max(-LAYOUT.D+r,Math.min(LAYOUT.D-r,p.z));});}''')
RF("roomSpots", '''function roomSpots(Z){
  if(Z.spots)return Z.spots;var holo=Z.variant&&Z.variant.mid==="A";
  return Z.spots=LAYOUT.spots.filter(function(q){return q[0]!=="holo"||holo;}).map(function(q){return {kind:q[0],x:q[1],z:q[2],face:q[3],clip:q[4],w:q[5],t:q[6],by:null};});}''')
RF("pickSpot", '''function pickSpot(d){
  var Z=d.Z,role=d.u.role in {triage:1,reviewer:1,builder:1}?d.u.role:"reviewer",c=[],tot=0;
  var deskBusy=Z.stations[0]&&Z.stations[0].used&&Z.stations[0].used.state!=="asleep"&&Z.stations[0].used.state!=="silent";
  roomSpots(Z).forEach(function(sp){if(sp.by||sp===d.avoid||(sp.kind==="desk"&&!deskBusy))return;var w=sp.w[role]||0;if(w>0){c.push([sp,w]);tot+=w;}});
  /* look in on a working teammate from the aisle, just outside its cubicle's opening (never inside it): reviewers watch builders, triage hands work over */
  DROIDS.forEach(function(o){if(o===d||o.Z!==Z||o.u.state!=="working"||!o.st||o.st.kind!=="cube"||o.watchBy)return;
    var w=role==="reviewer"?(o.u.role==="builder"?5:2):role==="triage"?4:1,x=o.st.cx-.6,z=LAYOUT.cubes[o.st.cube-1][3]+LAYOUT.kerb+(d.u.role==="builder"?1.45:.75),wk=o.st.bench;
    c.push([{kind:"watch",x:x,z:z,face:Math.atan2(wk[0]+1-x,wk[1]-z),clip:"idle",t:[5,9],mate:o},w]);tot+=w;});
  /* or wait at its own desk */
  if(d.st&&d.avoid!=="own"){var e=ROLEM?ROLES[role].edge+(ROLES[role].approach||0):.95,w2=role==="builder"?5:role==="triage"?4:2;
    c.push([{kind:"own",x:d.st.bench[0]+d.st.n[0]*e,z:d.st.bench[1]+d.st.n[1]*e,face:Math.atan2(-d.st.n[0],-d.st.n[1]),clip:"idle",t:[6,12],own:true},w2]);tot+=w2;}
  if(!c.length)return null;
  var r=Math.random()*tot;for(var i=0;i<c.length;i++){r-=c[i][1];if(r<=0)break;}
  var sp=c[Math.min(i,c.length-1)][0];sp.by=d;if(sp.mate)sp.mate.watchBy=d;return sp;}''')
R('{o.avoid=o.spot&&o.spot.kind==="pod"?"pod":o.spot;releaseSpot(o);', '{o.avoid=o.spot&&o.spot.kind==="own"?"own":o.spot;releaseSpot(o);')
RF("updateDroid", '''function prio(d){return d.u.state==='working'?2:d.u.state==='asleep'?1:0;}
function seatPts(d){var st=d.st;if(!st)return null;var RO=ROLEM?ROLES[d.u.role]:null,e=RO?RO.edge:.95,a=RO&&RO.approach&&d.actions&&d.actions.ClimbUp?RO.approach:0,b=st.bench,n=st.n;
  return {work:[b[0]+n[0]*e,b[1]+n[1]*e],app:[b[0]+n[0]*(e+a),b[1]+n[1]*(e+a)],face:Math.atan2(-n[0],-n[1]),climb:a>0};}
function turnTo(r,want,k){var dr=((want-r.rotation.y+Math.PI*3)%(Math.PI*2))-Math.PI;r.rotation.y+=dr*Math.min(1,k);return dr;}
function updateDroid(d,dt){
  d.t+=dt;var u=d.u,r=d.root,goal=null,face=null,arrive=false,SP=seatPts(d);
  if(u.state==="silent"&&!(d.ph&&d.ph!=="floor")){
    if(u.role==="builder"||!ROLEM)d.deathReady=true;
    else if(!d.deathReady){if(d.deathA==null)d.deathA=deathFacing(d);if(Math.abs(turnTo(r,d.deathA,dt*7))<.05){r.rotation.y=d.deathA;d.deathReady=true;}}}
  else if(u.state!=="silent"){d.deathA=null;d.deathReady=false;}
  if(d.ph&&d.ph!=="floor"){benchPhase(d,dt,SP);return finishDroid(d,dt,false,true);}
  if(u.state!=="idle"&&d.spot)releaseSpot(d);
  if(u.state==="working"&&SP){goal=SP.app;face=SP.face;}
  else if(u.state==="asleep"&&d.st){goal=d.st.pod;face=d.st.podFace;}
  else if(u.state==="idle"){
    if(d.acting){var sp0=d.spot;d.actT-=dt;
      if(d.actT<=0||(sp0.mate&&sp0.mate.u.state!=="working")){d.avoid=sp0.kind==="own"?"own":sp0;releaseSpot(d);d.wait=rnd(.8,2.5);}
      else if(Math.hypot(r.position.x-sp0.x,r.position.z-sp0.z)>.6)d.acting=false;}
    if(!d.spot){d.wait-=dt;if(d.wait<=0){d.spot=pickSpot(d);d.acting=false;if(!d.spot)d.wait=2;}}
    if(d.spot){face=d.spot.face;goal=d.acting?null:[d.spot.x,d.spot.z];}}
  var moving=false;
  if(d.acting){arrive=true;if(face!=null)turnTo(r,face,dt*6);}
  if(goal&&u.state!=="silent"&&u.state!=="held"){
    var gk=goal[0].toFixed(2)+","+goal[1].toFixed(2);
    if(d.gk!==gk){d.gk=gk;d.path=null;d.tries=0;d.stall=0;d.tk="";}
    var dG=Math.hypot(goal[0]-r.position.x,goal[1]-r.position.z);
    if(dG<=.08){arrive=true;d.path=null;if(u.state==="idle"&&d.spot){d.acting=true;d.avoid=null;d.actT=rnd(d.spot.t[0],d.spot.t[1]);}}
    else{
      if(!d.path)d.path=navPlan(d,goal)||[goal];
      var tg=d.path[0],dx=tg[0]-r.position.x,dz=tg[1]-r.position.z,dist=Math.hypot(dx,dz);
      while(d.path.length>1&&dist<.4){d.path.shift();tg=d.path[0];dx=tg[0]-r.position.x;dz=tg[1]-r.position.z;dist=Math.hypot(dx,dz);}
      /* stall watch: no progress toward the current waypoint for 1.6 s (following a moving droid doesn't count) */
      var tk=tg[0].toFixed(2)+","+tg[1].toFixed(2);if(d.tk!==tk){d.tk=tk;d.best=dist;d.stall=0;}
      if(dist<d.best-.1){d.best=dist;d.stall=0;}else if(!d.follow)d.stall+=dt;
      if(d.stall>1.6){d.stall=0;d.best=dist;d.tries++;
        if(u.state==="idle"&&d.tries>=2){d.avoid=d.spot&&d.spot.kind==="own"?"own":d.spot;releaseSpot(d);d.wait=rnd(.4,1.2);goal=null;}
        else{shoo(d,[dx/(dist||1),dz/(dist||1)]);
          /* face-off with another stalled droid: the less urgent one (idle < sleep < work) backs off and waits */
          var me=prio(d),rival=null;DROIDS.forEach(function(o){if(o!==d&&o.Z===d.Z&&!anchored(o)&&o.stall>.4&&Math.hypot(o.root.position.x-r.position.x,o.root.position.z-r.position.z)<droidR(o)+droidR(d)+.8)rival=o;});
          if(rival&&(prio(rival)>me||prio(rival)===me&&DROIDS.indexOf(rival)<DROIDS.indexOf(d))){var bx=r.position.x-rival.root.position.x,bz=r.position.z-rival.root.position.z,bl=Math.hypot(bx,bz)||1;bx/=bl;bz/=bl;var best=null,bs=-1;[[-bz,bx],[bz,-bx]].forEach(function(pp){var cx=pp[0]+bx*.35,cz=pp[1]+bz*.35,ok=0;for(var k=1;k<=6;k++)if(!wallHit(d,r.position.x+cx*k*.3,r.position.z+cz*k*.3))ok++;else break;if(ok>bs){bs=ok;best=[cx,cz];}});d.yieldT=1.6;d.yieldDir=best;}
          d.path=navPlan(d,goal,1)||[goal];d.tk="";}}
      if(d.yieldT>0){d.yieldT-=dt;d.stall=0;var yl=Math.hypot(d.yieldDir[0],d.yieldDir[1])||1;if(d.yieldT>.6){var ys=.8*dt,nx=r.position.x+d.yieldDir[0]/yl*ys,nz=r.position.z+d.yieldDir[1]/yl*ys;if(!wallHit(d,nx,nz)){r.position.x=nx;r.position.z=nz;moving=true;}}if(d.yieldT<=0)d.path=null;}
      else if(goal&&dist>.02){var av=steer(d,dx/dist,dz/dist),spd=Math.min(dist,(u.role==="builder"?1.25:1.4)*dt*av[2]);
        r.position.x+=av[0]*spd;r.position.z+=av[1]*spd;moving=spd>1e-4;d.dir=[av[0],av[1]];turnTo(r,Math.atan2(av[0],av[1]),dt*8);}}
  }
  d.atMark=arrive;
  if(arrive&&face!=null&&(u.state==="working"||u.state==="asleep")){var dr=turnTo(r,face,dt*6);
    /* the builder: facing its bench on the approach mark, it climbs on. ClimbUp starts 0.8 m behind its root, so the root jumps to the work mark */
    if(SP&&SP.climb&&u.state==="working"&&Math.abs(dr)<.04){r.rotation.y=face;r.position.x=SP.work[0];r.position.z=SP.work[1];d.ph="up";playClip(d,"climbup",0);}}
  return finishDroid(d,dt,moving,arrive);
}''')
RF("benchPhase", '''function benchPhase(d,dt,SP){
  var u=d.u,a=d.cur,done=a&&a.time>=a.getClip().duration-1e-3,frozen=u.state==="silent"||u.state==="held";
  d.mixer.timeScale=frozen?0:1;
  if(d.ph==="up"&&done)d.ph="bench";
  if(d.ph==="bench"){if(u.state==="working")playClip(d,"work",.2);else if(!frozen){d.ph="down";playClip(d,"climbdown",.2);}}
  else if(d.ph==="down"&&done){d.ph="floor";if(SP){d.root.position.x=SP.app[0];d.root.position.z=SP.app[1];}playClip(d,"idle",0);}
}''')
RF("podAt", 'function podAt(st){return st.pod;}')
RF("podFx", '''function podFx(d){
  var st=d.st;if(!st)return;
  if(!st.podfx){var col=new THREE.Color(SLOTS[st.i%10][1]),g=new THREE.Group(),mk=function(geo){return new THREE.Mesh(geo,new THREE.MeshBasicMaterial({color:col,transparent:true,opacity:0,blending:THREE.AdditiveBlending,depthWrite:false,side:THREE.DoubleSide}));};
    var ring=mk(new THREE.RingGeometry(.5,.98,48));ring.rotation.x=-Math.PI/2;ring.position.y=.255;
    var beam=mk(new THREE.CylinderGeometry(.18,.8,2.1,32,1,true));beam.position.y=1.27;
    g.add(ring,beam);g.position.set(st.pod[0],0,st.pod[1]);d.Z.group.add(g);st.podfx={g:g,ring:ring,beam:beam};}
  var on=d.u.state==="asleep"&&d.atMark&&Math.hypot(d.root.position.x-st.pod[0],d.root.position.z-st.pod[1])<.3,k=on?.5+.5*Math.sin(d.t*1.6):0;
  st.podfx.g.visible=on;if(on){st.podfx.ring.material.opacity=.3+.3*k;st.podfx.beam.material.opacity=.06+.06*k;}}''')
RF("deskFor", '''function deskFor(Z,st){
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
}''')

# sleeping droids dim their eyes and core, with a slow breathing pulse
R('o.material=[].concat(o.material).map(function(m){if(!m.userData.slotTint)return m;m=m.clone();m.emissive.set(sc);return m;});if(o.material.length===1)o.material=o.material[0];});\n  g.add(c);',
  'o.material=[].concat(o.material).map(function(m){var em=m.emissiveMap||m.emissive&&m.emissive.getHex();if(!m.userData.slotTint&&!em)return m;m=m.clone();if(m.userData.slotTint)m.emissive.set(sc);EM.push([m,m.emissiveIntensity]);return m;});if(o.material.length===1)o.material=o.material[0];});\n  d.em=EM;d.emk=1;g.add(c);')
R('var M=ROLEM[d.u.role]||ROLEM.reviewer,c=THREE.SkeletonUtils.clone(M.scene),sc=slotHex(d.st),g=new THREE.Group();',
  'var M=ROLEM[d.u.role]||ROLEM.reviewer,c=THREE.SkeletonUtils.clone(M.scene),sc=slotHex(d.st),g=new THREE.Group(),EM=[];')
R('    d.mixer.update(dt);}',
  '    if(d.em){var zz=d.cur&&d.cur===d.actions.Sleep,tg=zz?.14+.08*Math.sin(d.t*1.57):1;d.emk+=(tg-d.emk)*Math.min(1,dt*(zz?1.2:3));for(var ei=0;ei<d.em.length;ei++)d.em[ei][0].emissiveIntensity=d.em[ei][1]*d.emk;}\n    d.mixer.update(dt);}')

# working at a glance: a pulsing halo in the seat colour on the floor under the droid, and brighter eyes/core
R('function prio(d){', """var HALOTX=null;function haloTex(){if(HALOTX)return HALOTX;var c=document.createElement("canvas");c.width=c.height=128;var g=c.getContext("2d"),gr=g.createRadialGradient(64,64,0,64,64,64);
  gr.addColorStop(0,"rgba(255,255,255,.55)");gr.addColorStop(.55,"rgba(255,255,255,.28)");gr.addColorStop(.78,"rgba(255,255,255,.9)");gr.addColorStop(.86,"rgba(255,255,255,.35)");gr.addColorStop(1,"rgba(255,255,255,0)");
  g.fillStyle=gr;g.fillRect(0,0,128,128);HALOTX=new THREE.CanvasTexture(c);return HALOTX;}
function workHalo(d,on,dt){
  if(!d.halo){var R0=droidR(d)+.35;d.halo=new THREE.Mesh(new THREE.PlaneGeometry(R0*2,R0*2),new THREE.MeshBasicMaterial({map:haloTex(),color:slotHex(d.st),transparent:true,opacity:0,depthWrite:false,blending:THREE.AdditiveBlending}));
    d.halo.rotation.x=-Math.PI/2;d.halo.renderOrder=2;d.root.add(d.halo);d.hk=0;}
  var lv=on?1:d.u.state==="asleep"?.32:d.u.state==="silent"?.25:.45;d.hk+=(lv-d.hk)*Math.min(1,dt*3);d.halo.visible=d.ph!=="bench"||on;
  var p=on?.5+.5*Math.sin(d.t*3.2):.5;d.halo.material.opacity=d.hk*(.55+.35*p);var sc=1+(on?.06*p:0);d.halo.scale.set(sc,sc,1);
  if(d.ph==="floor"||!d.ph)d.fy=d.root.position.y;d.halo.position.y=(d.fy!=null?d.fy:d.root.position.y)-d.root.position.y+.02;}
function prio(d){""")
R('if(d.em){var zz=d.cur&&d.cur===d.actions.Sleep,tg=zz?.14+.08*Math.sin(d.t*1.57):1;',
  'var wk=u.state==="working"&&(arrive||onBench)&&!moving;if(ROLEM)workHalo(d,wk,dt);\n    if(d.em){var zz=d.cur&&d.cur===d.actions.Sleep,tg=zz?.14+.08*Math.sin(d.t*1.57):wk?1.7+.35*Math.sin(d.t*3.2):1;')

# cubicles light up while their droid works: the seat-coloured trim brightens and pulses, and a soft wash covers the cubicle floor
R("function prio(d){", """var WASHTX=null;function washTex(){if(WASHTX)return WASHTX;var c=document.createElement("canvas");c.width=c.height=64;var g=c.getContext("2d");
  for(var y=0;y<64;y++)for(var x=0;x<64;x++){var ex=Math.min(x,63-x)/5,ez=Math.min(y,63-y)/5,a=Math.min(1,ex)*Math.min(1,ez);g.fillStyle="rgba(255,255,255,"+(a*(.8+.2*(1-y/63))).toFixed(3)+")";g.fillRect(x,y,1,1);}
  WASHTX=new THREE.CanvasTexture(c);return WASHTX;}
function seatLight(Z,dt){
  if(!Z.kit||!Z.stations)return;
  Z.stations.forEach(function(st){
    var d=null;for(var k=0;k<DROIDS.length;k++)if(DROIDS[k].st===st&&DROIDS[k].Z===Z){d=DROIDS[k];break;}
    var w=!!d&&d.u.state==="working",m=Z.seatMats[st.i];
    var tg=w?3.2+.5*Math.sin(acc*3.2+st.i):d?.22:0;m.emissiveIntensity+=(tg-m.emissiveIntensity)*Math.min(1,dt*2.5);
    if(!st.wash){var r=st.kind==="desk"?LAYOUT.deskZone:LAYOUT.cubes[st.cube-1];if(!r)return;
      st.wash=new THREE.Mesh(new THREE.PlaneGeometry(r[1]-r[0],r[3]-r[2]),new THREE.MeshBasicMaterial({map:washTex(),color:SLOTS[st.i][1],transparent:true,opacity:0,depthWrite:false}));
      st.wash.rotation.x=-Math.PI/2;st.wash.position.set((r[0]+r[1])/2,LAYOUT.F+.012,(r[2]+r[3])/2);st.wash.renderOrder=1;Z.kit.add(st.wash);st.wk=0;}
    st.wk+=((w?1:0)-st.wk)*Math.min(1,dt*2.5);st.wash.visible=st.wk>.01;st.wash.material.opacity=st.wk*(.5+.08*Math.sin(acc*3.2+st.i));});}
function prio(d){""")
R("    var tb=Z.trimBase||.55;","    seatLight(Z,dt);var tb=Z.trimBase||.55;")

R("scene.fog=new THREE.Fog(0x03060c,70,140);","")   # no distance darkening: far rooms must stay readable
open("index.html", "w").write(s)
print("stage6 ok")
