# stage 16b: v6 crew room navigation fixes.
# 1. A droid that goes silent on the walkway no longer drops wherever it is. The v6 room is a tree of corridors
#    (one 6 m link aisle joins the middle and front rows, and the middle aisle is about 5.4 m), so a fallen reviewer
#    (1.9 m) or a dead builder (2.5 m) in the middle of one cuts off the rest of the room for builders, which are 2.6 m across.
#    deathPlan finds the nearest spot and facing (stumbling up to 2 m) where its body leaves every corridor passable
#    for a builder, judged by a flood fill of the builder-passable floor.
s = open("index.html").read()
def R(a, b, n=1):
    global s
    c = s.count(a)
    assert c == n, (c, a[:90])
    s = s.replace(a, b)

R('function deathFacing(d){', r'''/* where and how a silent droid falls: the nearest spot (it may stumble up to 2 m) and facing whose body still leaves
   a builder a way through every corridor. Cells a builder fits in are flood-filled with and without the body; a spot is
   good if the body cuts nothing off but the floor it lies on. A way through must be three grid cells wide (a builder plus 0.1 m,
   with 0.5-0.75 m to spare), so no squeeze through a strip of the 25 cm grid counts. Its own cubicle doesn't count: no one else needs it */
function deathPlan(d){
  var N=navFor(d.Z),nx=N.nx,nz=N.nz,W=LAYOUT.W,D=LAYOUT.D,p=d.root.position,y0=d.root.rotation.y,own=d.st?d.st.cube:-99,
      hum=d.u.role!=="builder"&&!!ROLEM,rB=1.25+.1,me=droidR(d),n=nx*nz,i,j,k;
  var base=new Uint8Array(n),fm=new Uint8Array(n),others=DROIDS.filter(function(o){return o!==d&&o.Z===d.Z&&o.u.state==="silent";}).map(bodyC);
  for(k=0;k<n;k++){if(N.clr[k]<rB||N.cube[k]===own&&own>0)continue;var x=-W+(k%nx+.5)*NAVC,z=-D+(Math.floor(k/nx)+.5)*NAVC,ok=true;
    for(i=0;i<others.length;i++)if(Math.hypot(x-others[i][0],z-others[i][1])<others[i][2]+1.35)ok=false;if(ok)base[k]=1;}
  /* a 3x3 block of passable cells, the body's footprint (fm) taken out */
  function good(c){var ci=c%nx;if(ci>nx-3||c+2*nx+2>=n)return false;for(var a=0;a<3;a++)for(var b=0;b<3;b++){var e=c+a*nx+b;if(!base[e]||fm[e])return false;}return true;}
  var lab=new Int32Array(n),stack=new Int32Array(n);
  function flood(){lab.fill(0);var best=0,cells=0;
    for(var s0=0;s0<n;s0++){if(lab[s0]||!good(s0))continue;var sp=0,cnt=0;stack[sp++]=s0;lab[s0]=1;
      while(sp){var c=stack[--sp],ci=c%nx;cnt++;
        var nb=[ci>0?c-1:-1,ci<nx-1?c+1:-1,c-nx,c+nx];
        for(var q=0;q<4;q++){var m=nb[q];if(m<0||m>=n||lab[m]||!good(m))continue;lab[m]=1;stack[sp++]=m;}}
      cells+=cnt;if(cnt>best)best=cnt;}
    return [best,cells];}
  var F0=flood(),B0=F0[0],C0=F0[1];
  /* floor cut off from the main floor by a body here, beyond the floor the body itself takes */
  function cut(cx,cz,cr){var rr=cr+1.25+.1,i0=Math.max(0,Math.floor((cx-rr+W)/NAVC)),i1=Math.min(nx-1,Math.floor((cx+rr+W)/NAVC)),j0=Math.max(0,Math.floor((cz-rr+D)/NAVC)),j1=Math.min(nz-1,Math.floor((cz+rr+D)/NAVC)),ii,jj;
    for(jj=j0;jj<=j1;jj++)for(ii=i0;ii<=i1;ii++)if(Math.hypot(-W+(ii+.5)*NAVC-cx,-D+(jj+.5)*NAVC-cz)<rr)fm[jj*nx+ii]=1;
    var f=flood();for(jj=j0;jj<=j1;jj++)for(ii=i0;ii<=i1;ii++)fm[jj*nx+ii]=0;
    return (B0-f[0])-(C0-f[1]);}
  function rayOk(x0,z0,a){for(var t=.45;t<=2.2;t+=.25){var x=x0+Math.sin(a)*t,z=z0+Math.cos(a)*t,c=navCell(N,x,z);
      if(c<0||N.clr[c]<.35||N.cube[c]!==0&&N.cube[c]!==own)return false;
      for(var q=0;q<DROIDS.length;q++){var o=DROIDS[q];if(o!==d&&o.Z===d.Z){var b=bodyC(o);if(Math.hypot(x-b[0],z-b[1])<b[2]+.3)return false;}}}
    return true;}
  function stepOk(x,z){  /* can it stumble here in a straight line: open floor, not into someone else's cubicle */
    var L=Math.hypot(x-p.x,z-p.z),m=Math.max(1,Math.ceil(L/.12));
    for(var t=1;t<=m;t++){var xx=p.x+(x-p.x)*t/m,zz=p.z+(z-p.z)*t/m,c=navCell(N,xx,zz);if(c<0||N.clr[c]<me-.02||N.cube[c]!==0&&N.cube[c]!==own)return false;}
    for(var q=0;q<DROIDS.length;q++){var o=DROIDS[q];if(o!==d&&o.Z===d.Z&&anchored(o)){var b=bodyC(o);if(Math.hypot(x-b[0],z-b[1])<b[2]+me)return false;}}
    return true;}
  var cand=[];
  [0,.5,1,1.5,2].forEach(function(rad){var nd=rad?16:1;for(var q=0;q<nd;q++){var t=q/nd*Math.PI*2,x=p.x+Math.sin(t)*rad,z=p.z+Math.cos(t)*rad;
    if(rad&&!stepOk(x,z))continue;
    if(!hum){cand.push([x,z,y0,rad*2]);continue;}
    for(var a=0;a<24;a++){var ang=y0+Math.ceil(a/2)*(a%2?1:-1)*Math.PI/12;cand.push([x,z,ang,rad*2+Math.ceil(a/2)*.04]);}}});
  cand.sort(function(a,b){return a[3]-b[3];});
  var best=null,bc=1e9,tries=0;
  for(i=0;i<cand.length&&tries<2000;i++){var c0=cand[i];if(hum&&!rayOk(c0[0],c0[1],c0[2]))continue;
    if(best&&c0[3]>=bc)break;
    tries++;var bx=hum?c0[0]+Math.sin(c0[2])*.95:c0[0],bz=hum?c0[1]+Math.cos(c0[2])*.95:c0[1],ct=cut(bx,bz,hum?.95:1.25);
    var sc=c0[3]+(ct>6?100+ct*.01:0);if(sc<bc){bc=sc;best=c0;}
    if(ct<=6)break;}
  if(!best)return [p.x,p.z,deathFacing(d)];
  return [best[0],best[1],best[2]];}
function deathFacing(d){''')

R('''    if(u.role==="builder"||!ROLEM)d.deathReady=true;
    else if(!d.deathReady){if(d.deathA==null)d.deathA=deathFacing(d);if(Math.abs(turnTo(r,d.deathA,dt*7))<.05){r.rotation.y=d.deathA;d.deathReady=true;}}}
  else if(u.state!=="silent"){d.deathA=null;d.deathReady=false;}''',
'''    d.stumble=false;
    if(!ROLEM)d.deathReady=true;
    else if(!d.deathReady){if(d.deathA==null){var dp=deathPlan(d);d.deathA=dp[2];d.deathP=[dp[0],dp[1]];}
      var sx=d.deathP[0]-r.position.x,sz=d.deathP[1]-r.position.z,sl=Math.hypot(sx,sz);
      if(sl>.03){var sv=Math.min(sl,.7*dt);r.position.x+=sx/sl*sv;r.position.z+=sz/sl*sv;turnTo(r,Math.atan2(sx,sz),dt*8);d.stumble=true;}   /* stumbles clear of the walkway */
      else if(u.role==="builder")d.deathReady=true;
      else if(Math.abs(turnTo(r,d.deathA,dt*7))<.05){r.rotation.y=d.deathA;d.deathReady=true;}}}
  else if(u.state!=="silent"){d.deathA=null;d.deathP=null;d.deathReady=false;d.stumble=false;}''')
R('  var moving=false;\n  if(d.acting){arrive=true;', '  var moving=!!(u.state==="silent"&&d.stumble);\n  if(d.acting){arrive=true;')
R('playClip(d,u.state==="silent"?(d.deathReady?"death":"idle"):moving?', 'playClip(d,u.state==="silent"&&!moving?(d.deathReady?"death":"idle"):moving?')

# 2. Walkers stay out of other droids' cubicles. The path never enters one, but steer() swerves round droids with no notion of
#    cubicles, and in v6 the middle aisle is lined with five open cubicle mouths: a builder hugging the aisle's south edge swerves
#    into a mouth and slides along inside until the cubicle's front partial wall pins it (the "own N in N-2" bay steps at z -9.0).
#    A step, a yield sidestep or a collision push that would put a droid's centre in someone else's cubicle is refused.
#    Once inside one (an anchored droid's push can still put it there), a droid may only move out of it, never deeper.
R('function wallHit(d,x,z){', """function cubeDepth(c,x,z){var b=c===-1?LAYOUT.deskZone:LAYOUT.cubes[c-1];return Math.min(x-b[0],b[1]-x,z-b[2],b[3]-z);}
function offCube(d,x,z){var c=cubeAt(x,z);if(c===0||c===(d.st?d.st.cube:-99))return false;var p=d.root.position;
  return c!==cubeAt(p.x,p.z)||cubeDepth(c,x,z)>cubeDepth(c,p.x,p.z)+1e-4;}
function pushOk(d,x,z){return !wallHit(d,x,z)&&!offCube(d,x,z);}
function inForeign(d){var p=d.root.position,c=cubeAt(p.x,p.z);return c!==0&&c!==(d.st?d.st.cube:-99);}
function wallHit(d,x,z){""")
R("""        r.position.x+=av[0]*spd;r.position.z+=av[1]*spd;moving=spd>1e-4;d.dir=[av[0],av[1]];""",
  """        if(offCube(d,r.position.x+av[0]*spd,r.position.z+av[1]*spd)){av=[dx/dist,dz/dist,av[2]];if(!inForeign(d)&&offCube(d,r.position.x+av[0]*spd,r.position.z+av[1]*spd))spd=0;}   /* no swerving into someone else's cubicle; inside one, it follows its path out */
        r.position.x+=av[0]*spd;r.position.z+=av[1]*spd;moving=spd>1e-4;d.dir=[av[0],av[1]];""")
R("if(!wallHit(d,nx,nz)){r.position.x=nx;r.position.z=nz;moving=true;}", "if(!wallHit(d,nx,nz)&&!offCube(d,nx,nz)){r.position.x=nx;r.position.z=nz;moving=true;}")
R("""    if(fa>0&&fb>0){if(wallHit(a,pa.x-dx*pen*fa,pa.z-dz*pen*fa)){fa=0;fb=1;}else if(wallHit(b,pb.x+dx*pen*fb,pb.z+dz*pen*fb)){fa=1;fb=0;}}
    pa.x-=dx*pen*fa;pa.z-=dz*pen*fa;pb.x+=dx*pen*fb;pb.z+=dz*pen*fb;}""",
  """    if(fa>0&&fb>0){if(!pushOk(a,pa.x-dx*pen*fa,pa.z-dz*pen*fa)){fa=0;fb=1;}else if(!pushOk(b,pb.x+dx*pen*fb,pb.z+dz*pen*fb)){fa=1;fb=0;}}
    /* the one giving way all alone can't go straight back (a wall, someone else's cubicle): it slides along the contact instead */
    var mv=fa===0?b:fb===0?a:null,sg=mv===b?1:-1;
    if(mv){var mp=mv.root.position;if(!pushOk(mv,mp.x+sg*dx*pen,mp.z+sg*dz*pen)){var done=false;
      [[1,1],[1,-1],[0,1.5],[0,-1.5]].forEach(function(o){if(done)return;var x=mp.x+sg*(dx*o[0]-dz*o[1])*pen,z=mp.z+sg*(dz*o[0]+dx*o[1])*pen;if(pushOk(mv,x,z)){mp.x=x;mp.z=z;done=true;}});
      if(done)continue;}}
    pa.x-=dx*pen*fa;pa.z-=dz*pen*fa;pb.x+=dx*pen*fb;pb.z+=dz*pen*fb;}""")

# 3. Idle spots a droid doesn't fit are not for it. v6 puts the console spots 0.6 m from the console and several look spots
#    0.75-0.95 m from a wall or prop: fine for a humanoid, out of reach for a builder (2.6 m across), which walked at them
#    until the stall logic gave up (most of the remaining stalls). v5 had the same flaw (14 of its 21 spots), so it is not
#    new in v6, only more frequent. The test is the wall push's own radius.
R('function pickSpot(d){\n  var Z=d.Z,', 'function fitsAt(d,x,z){var N=navFor(d.Z),k=navCell(N,x,z);return k>=0&&N.clr[k]>=droidR(d)-.08;}\nfunction pickSpot(d){\n  var Z=d.Z,')
R('roomSpots(Z).forEach(function(sp){if(sp.by||sp===d.avoid||', 'roomSpots(Z).forEach(function(sp){if(sp.by||sp===d.avoid||!fitsAt(d,sp.x,sp.z)||')

# 4. Collisions settle: up to 6 relaxation passes instead of a fixed 3, stopping once the deepest overlap is under 2 mm.
#    The narrower v6 corridors put more pairs against a wall corner at once, where 3 passes left ~1 cm (gap ratio 0.99).
R('function collide(){for(var it=0;it<3;it++)collide1();}', 'var COLPEN=0;\nfunction collide(){for(var it=0;it<6;it++){COLPEN=0;collide1();if(it>=2&&COLPEN<.002)break;}}')
R('    if(q>=rr)continue;if(q<1e-4){dx=Math.random()-.5', '    if(q>=rr)continue;if(!(anchored(a)&&anchored(b))&&rr-q>COLPEN)COLPEN=rr-q;if(q<1e-4){dx=Math.random()-.5')

open("index.html", "w").write(s)
print("stage16b ok")
