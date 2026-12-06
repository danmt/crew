/* proto.js 37-83 */
var LAYOUT={"W":18.85,"D":14.9,"F":0.2,"aisle":5.4,"seats":[{"i":0,"kind":"desk","bench":[-16.65,-1.14],"n":[0.0,-1.0],"pod":[-15.95,2.9],"podFace":0.0,"door":[-15.45,-3.1],"mast":[-15.95,4.1],"cube":-1},{"bench":[-9.89,-10.45],"n":[1.0,0.0],"pod":[-6.75,-11.75],"podFace":0.0,"door":[-8.35,-5.5],"mast":[-5.75,-12.75],"i":1,"kind":"cube","cube":1,"cx":-7.95,"cz":-10.8},{"bench":[-3.89,-10.45],"n":[1.0,0.0],"pod":[-0.75,-11.75],"podFace":0.0,"door":[-2.35,-5.5],"mast":[0.25,-12.75],"i":2,"kind":"cube","cube":2,"cx":-1.95,"cz":-10.8},{"bench":[2.11,-10.45],"n":[1.0,0.0],"pod":[5.25,-11.75],"podFace":0.0,"door":[3.65,-5.5],"mast":[6.25,-12.75],"i":3,"kind":"cube","cube":3,"cx":4.05,"cz":-10.8},{"bench":[8.11,-10.45],"n":[1.0,0.0],"pod":[11.25,-11.75],"podFace":0.0,"door":[9.65,-5.5],"mast":[12.25,-12.75],"i":4,"kind":"cube","cube":4,"cx":10.05,"cz":-10.8},{"bench":[14.11,-10.45],"n":[1.0,0.0],"pod":[17.25,-11.75],"podFace":0.0,"door":[15.65,-5.5],"mast":[18.25,-12.75],"i":5,"kind":"cube","cube":5,"cx":16.05,"cz":-10.8},{"bench":[-9.89,0.45],"n":[1.0,0.0],"pod":[-6.75,-0.85],"podFace":0.0,"door":[-8.35,5.4],"mast":[-5.75,-1.85],"i":6,"kind":"cube","cube":6,"cx":-7.95,"cz":0.1},{"bench":[-3.89,0.45],"n":[1.0,0.0],"pod":[-0.75,-0.85],"podFace":0.0,"door":[-2.35,5.4],"mast":[0.25,-1.85],"i":7,"kind":"cube","cube":7,"cx":-1.95,"cz":0.1},{"bench":[8.11,0.45],"n":[1.0,0.0],"pod":[11.25,-0.85],"podFace":0.0,"door":[9.65,5.4],"mast":[12.25,-1.85],"i":8,"kind":"cube","cube":8,"cx":10.05,"cz":0.1},{"bench":[14.11,0.45],"n":[1.0,0.0],"pod":[17.25,-0.85],"podFace":0.0,"door":[15.65,5.4],"mast":[18.25,-1.85],"i":9,"kind":"cube","cube":9,"cx":16.05,"cz":0.1}],"walls":[[-10.85,18.85,-14.9,-13.3],[-18.85,-14.05,4.4,14.9],[-14.05,-2.95,9.3,14.9],[11.05,18.85,9.3,14.9],[-10.85,-5.05,-13.44,-13.06],[-10.89,-10.51,-13.1,-8.2],[-5.39,-5.01,-13.1,-8.2],[-6.45,-5.05,-8.54,-8.16],[-4.85,0.95,-13.44,-13.06],[-4.89,-4.51,-13.1,-8.2],[0.61,0.99,-13.1,-8.2],[-0.45,0.95,-8.54,-8.16],[1.15,6.95,-13.44,-13.06],[1.11,1.49,-13.1,-8.2],[6.61,6.99,-13.1,-8.2],[5.55,6.95,-8.54,-8.16],[7.15,12.95,-13.44,-13.06],[7.11,7.49,-13.1,-8.2],[12.61,12.99,-13.1,-8.2],[11.55,12.95,-8.54,-8.16],[13.15,18.95,-13.44,-13.06],[13.11,13.49,-13.1,-8.2],[18.61,18.99,-13.1,-8.2],[17.55,18.95,-8.54,-8.16],[-10.85,-5.05,-2.54,-2.16],[-10.89,-10.51,-2.2,2.7],[-5.39,-5.01,-2.2,2.7],[-6.45,-5.05,2.36,2.74],[-4.85,0.95,-2.54,-2.16],[-4.89,-4.51,-2.2,2.7],[0.61,0.99,-2.2,2.7],[-0.45,0.95,2.36,2.74],[7.15,12.95,-2.54,-2.16],[7.11,7.49,-2.2,2.7],[12.61,12.99,-2.2,2.7],[11.55,12.95,2.36,2.74],[13.15,18.95,-2.54,-2.16],[13.11,13.49,-2.2,2.7],[18.61,18.99,-2.2,2.7],[17.55,18.95,2.36,2.74],[-5.15,-4.75,-8.65,-8.25],[0.85,1.25,-8.65,-8.25],[6.85,7.25,-8.65,-8.25],[12.85,13.25,-8.65,-8.25],[-5.15,-4.75,2.25,2.65],[12.85,13.25,2.25,2.65],[-3.23,-2.67,9.02,9.58],[10.77,11.33,9.02,9.58],[-17.35,-13.05,-14.9,-13.4],[-18.85,-17.35,-14.9,-14.0],[-18.85,-17.75,-8.8,-6.7],[17.4,18.85,7.9,9.3],[9.6,11.05,13.5,14.9],[-18.85,-16.15,-2.24,-2.16],[-14.75,-14.01,-2.24,-2.16],[-14.09,-14.01,-2.2,4.4],[-17.75,-15.55,-0.24,0.54],[-17.65,-15.65,0.94,1.54],[-18.45,-16.35,-2.2,-2.04],[-18.85,-18.3,1.5,4.1],[-17.75,-17.05,3.5,4.2],[1.53,1.77,14.6,14.9],[6.33,6.57,14.6,14.9],[-9.75,-8.65,-2.79,-2.24],[-7.2,-6.3,-2.79,-2.24],[-3.85,-2.55,-2.64,-2.24],[-1.45,-0.05,-2.74,-2.24],[8.2,9.4,-2.79,-2.24],[11.025,11.475,-2.69,-2.24],[14.5,15.1,-2.74,-2.24],[16.45,18.05,-2.74,-2.24],[0.69,0.99,-0.95,-0.05],[7.11,7.41,0.29,0.71],[18.05,18.85,-6.65,-4.05],[18.05,18.85,4.55,7.15],[-14.05,-13.55,8.0,9.4],[-5.15,-4.35,8.85,9.3],[13.55,14.95,8.8,9.3],[-2.95,-2.15,10.8,13.4],[10.25,11.05,10.8,13.4],[-0.15,1.45,14.4,14.9],[-2.95,-1.55,14.4,14.9],[5.45,7.05,13.95,14.45]],"holoWall":[5.3,7.2,11.15,13.049999999999999],"holo":[6.25,12.1],"spots":[["console",-16.5,-12.15,3.141592653589793,"work",{"triage":6,"reviewer":2,"builder":1},[5,10]],["console",-15.2,-12.15,3.141592653589793,"work",{"triage":6,"reviewer":2,"builder":1},[5,10]],["console",-13.9,-12.15,3.141592653589793,"work",{"triage":6,"reviewer":2,"builder":1},[5,10]],["desk",-17.55,-3.5,0.0,"idle",{"triage":0,"reviewer":3,"builder":2},[4,8]],["desk",-17.55,-5.3,0.0,"idle",{"triage":0,"reviewer":3,"builder":2},[4,8]],["holo",8.5,12.1,-1.5707963267948966,"idle",{"triage":2,"reviewer":3,"builder":2},[5,9]],["holo",6.25,9.85,0.0,"idle",{"triage":2,"reviewer":3,"builder":2},[5,9]],["look",-6.75,-4.09,0.0,"idle",{"triage":1,"reviewer":2,"builder":1},[3,6]],["look",11.25,-3.99,0.0,"idle",{"triage":1,"reviewer":2,"builder":1},[3,6]],["look",14.8,-4.04,0.0,"idle",{"triage":1,"reviewer":2,"builder":1},[3,6]],["look",-0.85,12.1,-1.5707963267948966,"idle",{"triage":1,"reviewer":2,"builder":1},[3,6]],["look",8.95,12.1,1.5707963267948966,"idle",{"triage":1,"reviewer":2,"builder":1},[3,6]],["look",-14.85,-7.75,null,"idle",{"triage":1,"reviewer":1,"builder":1},[2,4]],["look",-4.75,7.3,null,"idle",{"triage":1,"reviewer":1,"builder":1},[2,4]],["look",0.65,10.7,null,"idle",{"triage":1,"reviewer":1,"builder":1},[2,4]],["look",15.45,6.7,null,"idle",{"triage":1,"reviewer":1,"builder":1},[2,4]]],"cubes":[[-10.55,-5.35,-13.100000000000001,-8.5],[-4.55,0.6500000000000001,-13.100000000000001,-8.5],[1.4499999999999997,6.65,-13.100000000000001,-8.5],[7.450000000000001,12.65,-13.100000000000001,-8.5],[13.450000000000001,18.650000000000002,-13.100000000000001,-8.5],[-10.55,-5.35,-2.1999999999999997,2.4],[-4.55,0.6500000000000001,-2.1999999999999997,2.4],[7.450000000000001,12.65,-2.1999999999999997,2.4],[13.450000000000001,18.650000000000002,-2.1999999999999997,2.4]],"deskZone":[-18.85,-14.05,-2.2,4.4],"consoleZ":-13.4,"deskZ":-0.26,"officeNum":[-15.45,3.5],"consoleX":-15.2,"bandZ":4.4,"aisleZ":[-5.35,5.85],"aisleX":[4.05],"kerb":0.3,"doorX":4.05,"doorZ":14.9,"doorW":3.2,"colX":-10.85,"backZ":-13.3,"frontZ":9.3,"officeDoor":[-15.45,-2.2,1.4],"footprint":[[-19.2,-15.25],[-10.5,-15.25],[-10.5,-13.65],[19.2,-13.65],[19.2,9.65],[11.4,9.65],[11.4,15.25],[-3.3,15.25],[-3.3,9.65],[-14.4,9.65],[-14.4,4.75],[-19.2,4.75]],"inner":[[-18.85,-14.9],[-10.85,-14.9],[-10.85,-13.3],[18.85,-13.3],[18.85,9.3],[11.05,9.3],[11.05,14.9],[-2.95,14.9],[-2.95,9.3],[-14.05,9.3],[-14.05,4.4],[-18.85,4.4]],"floorArea":919.7,"columns":[[-4.95,-8.45,0.2],[1.05,-8.45,0.2],[7.05,-8.45,0.2],[13.05,-8.45,0.2],[-4.95,2.45,0.2],[13.05,2.45,0.2],[-2.95,9.3,0.28],[11.05,9.3,0.28]],"roofSign":[-17.035,13.4,-10.87,1.5,6.4]};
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
function cubeDepth(c,x,z){var b=c===-1?LAYOUT.deskZone:LAYOUT.cubes[c-1];return Math.min(x-b[0],b[1]-x,z-b[2],b[3]-z);}
function offCube(d,x,z){var c=cubeAt(x,z);if(c===0||c===(d.st?d.st.cube:-99))return false;var p=d.root.position;
  return c!==cubeAt(p.x,p.z)||cubeDepth(c,x,z)>cubeDepth(c,p.x,p.z)+1e-4;}
function pushOk(d,x,z){return !wallHit(d,x,z)&&!offCube(d,x,z);}
function inForeign(d){var p=d.root.position,c=cubeAt(p.x,p.z);return c!==0&&c!==(d.st?d.st.cube:-99);}
function wallHit(d,x,z){var N=navFor(d.Z),k=navCell(N,x,z);return k<0||N.clr[k]<droidR(d)-.1;}
/* proto.js 531-559 */
var LD=null,BRASS=0xffb050;
function pinPoly(x,z,P){var c=false;for(var i=0,j=P.length-1;i<P.length;j=i++){var a=P[i],b=P[j];if((a[1]>z)!==(b[1]>z)&&x<(b[0]-a[0])*(z-a[1])/(b[1]-a[1])+a[0])c=!c;}return c;}
function segD(px,pz,a,b){var dx=b[0]-a[0],dz=b[1]-a[1],L=dx*dx+dz*dz,t=L?Math.max(0,Math.min(1,((px-a[0])*dx+(pz-a[1])*dz)/L)):0;return Math.hypot(px-a[0]-t*dx,pz-a[1]-t*dz);}
function bridgeNav(L){L=L||BRIDGE;var W=L.W,D=L.D,c=.25,nx=Math.round(2*W/c),nz=Math.round(2*D/c),clr=new Float32Array(nx*nz),P=L.interior;
  for(var j=0;j<nz;j++)for(var i=0;i<nx;i++){var x=-W+(i+.5)*c,z=-D+(j+.5)*c,m;
    if(P){if(!pinPoly(x,z,P)){clr[j*nx+i]=0;continue;}m=1e9;for(var e=0,f=P.length-1;e<P.length;f=e++)m=Math.min(m,segD(x,z,P[e],P[f]));}else m=Math.min(x+W,W-x,z+D,D-z);
    for(var k=0;k<L.walls.length;k++){var q=L.walls[k],d=Math.hypot(Math.max(q[0]-x,0,x-q[1]),Math.max(q[2]-z,0,z-q[3]));if(d<m)m=d;}
    clr[j*nx+i]=m;}
  return {nx:nx,nz:nz,c:c,clr:clr};}
function bridgePath(a,b,L){L=L||BRIDGE;var N=L.nav||(L.nav=bridgeNav(L)),W=L.W,D=L.D,c=N.c,nx=N.nx,nz=N.nz,r=L.radius||.42;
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
  if(out.length)out[out.length-1]=[b[0],b[1]];else out.push([b[0],b[1]]);return out;}
