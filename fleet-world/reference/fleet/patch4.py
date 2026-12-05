# stage 4: purposeful idling (reserved activity spots), sleep at own desk, stall detection + detours, an aisle lane
s = open("index.html").read()
def R(a, b, n=1):
    global s
    assert s.count(a) == n, (s.count(a), a[:80]); s = s.replace(a, b)

R("Idle: wandering, nothing claimed.", "Idle: nothing claimed; checks the console, charges, watches a teammate.")
R("Asleep: on its pad, wakes on work.", "Asleep: powered down at its own desk, wakes on work.")
R('  else if(u.state==="asleep")root.position.set(d.pad[0],.2,d.pad[1]);',
  '  else if(u.state==="asleep"&&st)root.position.set(st.x-st.side*(ROLEM?ROLES[u.role].edge+(ROLES[u.role].approach||0):.95),.2,st.z);')

# the lane: droids walking the aisle keep their whole body (builders: legs) off the cubicles
R('function route(p,g){\n  var pb=inBay(p.x,p.z),gb=inBay(g[0],g[1]);\n  if(pb&&gb&&(p.x>0)===(g[0]>0)&&Math.abs(p.z-g[1])<1.3)return g;\n  if(pb)return [(p.x>0?1:-1)*3.0,p.z];\n  if(gb){var ex=(g[0]>0?1:-1)*3.0;if(Math.abs(p.z-g[1])<.15&&Math.abs(p.x-ex)<.2)return g;return [ex,g[1]];}\n  return g;}',
'''function laneX(d){return 3.4-droidR(d)-.02;}
function frontZ(d){return 8.0+droidR(d)+.1;}
function sgn(v){return v>0?1:-1;}
function route(p,g,d){
  var L=laneX(d),F=frontZ(d),pb=inBay(p.x,p.z),gb=inBay(g[0],g[1]);
  if(gb&&(p.x>0)===(g[0]>0)&&Math.abs(p.z-g[1])<(pb?1.3:.3)&&Math.abs(p.x)>=L-.25)return g;   /* lined up with its own cubicle: straight in */
  if(pb||(Math.abs(p.x)>L+.05&&p.z<F-.05&&p.z>-9.8))return [sgn(p.x)*L,p.z];           /* out of a cubicle onto the lane */
  if(gb){var ex=sgn(g[0])*L;if(Math.abs(p.z-g[1])<.15&&Math.abs(p.x-ex)<.2)return g;return [ex,g[1]];}
  if(Math.abs(p.x)>L+.05&&p.z>=F-.05&&g[1]<F-.05)return [sgn(p.x)*L,F];               /* off a pad, back to the lane */
  if(Math.abs(g[0])>L+.05&&g[1]>=F-.05&&p.z<F-.05){var wx=sgn(g[0])*L;if(Math.abs(p.x-wx)<.2&&Math.abs(p.z-F)<.2)return g;return [wx,F];}
  return g;}
/* may this droid stand here? the lane, the open front, or the row of its own cubicle */
function legalX(d,x,z){if(z>=frontZ(d)-.05||z<-9.8)return x;var own=d.st&&(x>0)===(d.st.side>0)&&Math.abs(z-d.st.z)<.4&&(d.u.state==="working"||d.u.state==="asleep"||(d.ph&&d.ph!=="floor")||(d.spot&&d.spot.kind==="pod"));
  return own?x:Math.max(-laneX(d),Math.min(laneX(d),x));}''')

# idle droids yield to droids with somewhere to be; everyone stays in legal floor
R('    var fa=aa?0:ab?1:.5,fb=1-fa,pen=rr-q;',
  '    var ia=a.u.state==="idle",ib=b.u.state==="idle",fa=aa?0:ab?1:ia&&!ib?.85:ib&&!ia?.15:.5,fb=1-fa,pen=rr-q;')
R('    p.x=Math.max(-7.5+r,Math.min(7.5-r,p.x));p.z=Math.max(-10.4+r,Math.min(12-r,p.z));});}',
  '    p.x=Math.max(-7.5+r,Math.min(7.5-r,p.x));p.z=Math.max(-10.4+r,Math.min(12-r,p.z));p.x=legalX(d,p.x,p.z);});}')

# activity spots
R('function anchored(d){', '''/* idle activities: spots a droid reserves, walks to, faces and stays at a while */
function roomSpots(Z){
  if(Z.spots)return Z.spots;var S=[],holo=Z.variant&&Z.variant.mid==="A",W=function(t,r,b){return {triage:t,reviewer:r,builder:b};};
  function add(kind,x,z,face,clip,w,t){S.push({kind:kind,x:x,z:z,face:face,clip:clip,w:w,t:t,by:null});}
  (holo?[-1.75,1.75]:[-1.3,0,1.3]).forEach(function(x){add("console",x,-9.75,Math.PI,"work",W(6,2,1),[5,10]);});
  if(holo){add("holo",0,-6.95,Math.PI,"idle",W(3,4,3),[5,9]);}
  Z.pads.forEach(function(p){add("charge",p[0],p[1],Math.PI,"idle",W(1,1,3),[8,14]);});
  [[-.5,-4.5],[.5,-1.2],[-.5,2.4],[.5,5.8]].forEach(function(p){add("look",p[0],p[1],null,"idle",W(1,1,1),[2,4]);});
  return Z.spots=S;}
function releaseSpot(d){if(d.spot){if(d.spot.by===d)d.spot.by=null;if(d.spot.mate)d.spot.mate.watchBy=null;}d.spot=null;d.acting=false;}
function pickSpot(d){
  var Z=d.Z,role=d.u.role in {triage:1,reviewer:1,builder:1}?d.u.role:"reviewer",c=[],tot=0;
  roomSpots(Z).forEach(function(sp){if(sp.by||sp===d.avoid||(role==="builder"&&sp.kind==="charge"&&Math.abs(sp.x)>4))return;var w=sp.w[role]||1;c.push([sp,w]);tot+=w;});
  /* stand at the mouth of a working teammate's cubicle: reviewers watch builders, triage hands work over */
  DROIDS.forEach(function(o){if(o===d||o.Z!==Z||o.u.state!=="working"||!o.st||o.watchBy)return;
    var w=role==="reviewer"?(o.u.role==="builder"?6:2):role==="triage"?4:1,L=.75;   /* parked in the aisle centre, clear of the lanes */
    var sp={kind:"watch",x:o.st.side*L,z:o.st.z,face:o.st.side>0?Math.PI/2:-Math.PI/2,clip:"idle",t:[5,9],mate:o};c.push([sp,w]);tot+=w;});
  /* top up in its own pod: builders mostly do this, so they're out of the aisle */
  if(d.st&&d.avoid!=="pod"){var w2=role==="builder"?8:1.5;c.push([{kind:"pod",x:d.st.side*5.4,z:d.st.z,face:d.st.side>0?-Math.PI/2:Math.PI/2,clip:"idle",t:[8,16],own:true},w2]);tot+=w2;}
  var r=Math.random()*tot;for(var i=0;i<c.length;i++){r-=c[i][1];if(r<=0)break;}
  var sp=c[Math.min(i,c.length-1)];if(!sp)return null;sp=sp[0];sp.by=d;if(sp.mate)sp.mate.watchBy=d;return sp;}
/* blocked by idle droids? ask them to move along */
function shoo(d,dir){var p=d.root.position;DROIDS.forEach(function(o){if(o===d||o.Z!==d.Z||o.u.state!=="idle")return;var q=o.root.position,dx=q.x-p.x,dz=q.z-p.z;
  if(Math.hypot(dx,dz)<droidR(d)+droidR(o)+.9&&dx*dir[0]+dz*dir[1]>0){o.avoid=o.spot&&o.spot.kind==="pod"?"pod":o.spot;releaseSpot(o);o.goal=null;o.wait=0;}});}
function anchored(d){''')

# the goal block of updateDroid
a = s.index('  if(u.state==="working"&&d.st)goal=[appX,d.st.z];')
b = s.index('  d.atMark=arrive;')
s = s[:a] + '''  if(u.state!=="idle"&&d.spot)releaseSpot(d);
  if(u.state==="working"&&d.st)goal=[appX,d.st.z];
  else if(u.state==="asleep")goal=d.st?[appX,d.st.z]:[d.pad[0],d.pad[1]];
  else if(u.state==="idle"){
    if(d.acting){var sp0=d.spot;d.actT-=dt;
      if(d.actT<=0||(sp0.mate&&sp0.mate.u.state!=="working")){releaseSpot(d);d.wait=rnd(.8,2.5);}
      else if(Math.hypot(r.position.x-sp0.x,r.position.z-sp0.z)>.6)d.acting=false;}
    if(!d.spot){d.wait-=dt;if(d.wait<=0){d.spot=pickSpot(d);d.acting=false;}}
    goal=d.spot&&!d.acting?[d.spot.x,d.spot.z]:null;}
  var moving=false;
  if(d.acting){arrive=true;if(d.spot.face!=null){var fd=((d.spot.face-r.rotation.y+Math.PI*3)%(Math.PI*2))-Math.PI;r.rotation.y+=fd*Math.min(1,dt*6);}}
  if(goal&&u.state!=="silent"&&u.state!=="held"){
    /* stall watch: no real progress toward the goal for 1.6 s */
    var gk=goal[0].toFixed(2)+","+goal[1].toFixed(2);
    if(d.gk!==gk){d.gk=gk;d.detour=null;d.tries=0;d.tk="";}
    var tg=d.detour&&d.detourT>0?d.detour:route(r.position,goal,d);if(d.detour){d.detourT-=dt;if(d.detourT<=0)d.detour=null;}
    /* progress is measured toward the current waypoint, not the final goal */
    var tk=tg[0].toFixed(2)+","+tg[1].toFixed(2),dg=Math.hypot(tg[0]-r.position.x,tg[1]-r.position.z);
    if(d.tk!==tk){d.tk=tk;d.best=dg;d.stall=0;}
    if(dg<d.best-.1){d.best=dg;d.stall=0;}else if(!d.detour)d.stall+=dt;
    var dG=Math.hypot(goal[0]-r.position.x,goal[1]-r.position.z);if(d.gk2!==gk){d.gk2=gk;d.gbest=dG;d.gstall=0;}
    if(dG<d.gbest-.25){d.gbest=dG;d.gstall=0;}else{d.gstall+=dt;if(d.gstall>6){d.gstall=0;d.gbest=dG;d.stall=9;}}   /* slow safety net */
    var fin=tg===goal,dx=tg[0]-r.position.x,dz=tg[1]-r.position.z,dist=Math.hypot(dx,dz);
    if(d.stall>1.6&&dist>.08){d.stall=0;d.best=dg;d.tries++;
      if(u.state==="idle"&&d.tries>=1){releaseSpot(d);d.wait=rnd(.4,1.2);goal=null;}
      else{var ux=dx/(dist||1),uz=dz/(dist||1),sd=(d.tries%2?1:-1)*(r.position.x>0?-1:1);shoo(d,[ux,uz]);
        d.detour=[legalX(d,r.position.x-uz*sd*1.1+ux*.4,r.position.z+ux*sd*1.1+uz*.4),r.position.z+ux*sd*1.1+uz*.4];d.detourT=1.1;}}
    if(goal&&dist>.08){var av=steer(d,dx/dist,dz/dist),sp=Math.min(dist,(u.role==="builder"?1.25:1.4)*dt*av[2]);
      r.position.x+=av[0]*sp;r.position.z+=av[1]*sp;moving=sp>1e-4;
      var want=Math.atan2(av[0],av[1]),cur=r.rotation.y,dd=((want-cur+Math.PI*3)%(Math.PI*2))-Math.PI;r.rotation.y=cur+dd*Math.min(1,dt*8);}
    else if(goal&&fin){arrive=true;if(u.state==="idle"){d.acting=true;d.actT=rnd(d.spot.t[0],d.spot.t[1]);}}
    else if(goal&&tg===d.detour)d.detour=null;
  }
''' + s[b:]
R('  if(arrive&&u.state==="working"&&d.st){', '  if(arrive&&(u.state==="working"||u.state==="asleep")&&d.st){')
R('    if(climber&&Math.abs(dr)<.04){', '    if(climber&&u.state==="working"&&Math.abs(dr)<.04){')
# clip while acting: humanoids type at the console
R('playClip(d,u.state==="silent"?(d.deathReady?"death":"idle"):moving?"walk":',
  'playClip(d,u.state==="silent"?(d.deathReady?"death":"idle"):moving?"walk":u.state==="idle"&&d.acting&&d.spot&&d.spot.clip==="work"&&u.role!=="builder"?"work":')
open("index.html", "w").write(s)
print("stage4 ok")
s = open("index.html").read()
R('    pa.x-=dx*pen*fa;pa.z-=dz*pen*fa;pb.x+=dx*pen*fb;pb.z+=dz*pen*fb;}',
  '''    /* a droid pinned against its lane edge or a wall can't take its share: the other one moves */
    if(fa>0&&fb>0){var r1=droidR(a),r2=droidR(b),nxa=pa.x-dx*pen*fa,nxb=pb.x+dx*pen*fb;
      if(legalX(a,nxa,pa.z)!==nxa||Math.abs(nxa)>7.5-r1){fa=0;fb=1;}else if(legalX(b,nxb,pb.z)!==nxb||Math.abs(nxb)>7.5-r2){fa=1;fb=0;}}
    pa.x-=dx*pen*fa;pa.z-=dz*pen*fa;pb.x+=dx*pen*fb;pb.z+=dz*pen*fb;}''')
R('function collide(){', 'function collide(){for(var it=0;it<3;it++)collide1();}\nfunction collide1(){')
open("index.html", "w").write(s)
print("pin ok")
s = open("index.html").read()
R('    if(q<rr+.15&&ah>.7)slow=Math.min(slow,.3);});', '    if(q<rr+.15&&ah>.7){slow=Math.min(slow,.3);if(o.mv)d.follow=1;}});')
R('function steer(d,vx,vz){\n', 'function steer(d,vx,vz){\n  d.follow=0;\n')
R('else if(!d.detour)d.stall+=dt;', 'else if(!d.detour&&!d.follow)d.stall+=dt;')
open("index.html", "w").write(s)
print("follow ok")
