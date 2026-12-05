# stage 5: room kit v3 - cubicles 1.5 m deeper (inner walls x ±9.0) with a charging pod per seat; the 4 shared pads are gone
s = open("index.html").read()
def R(a, b, n=1):
    global s
    assert s.count(a) == n, (s.count(a), a[:80]); s = s.replace(a, b)
R('var ROOM={w:15.35,d:24.35,seats:10};', 'var ROOM={w:18.35,d:24.35,seats:10};')
R('inner walls at x ±7.5 and z ±12', 'inner walls at x ±9.0 and z ±12')
R('x:-19,z:-14,w:ROOM.w', 'x:-21.5,z:-14,w:ROOM.w'); R('x:-19,z:14,w:ROOM.w', 'x:-21.5,z:14,w:ROOM.w')
R('LOTS=[{x:19,z:0,w:16.5,d:25.5,', 'LOTS=[{x:21.5,z:0,w:19.5,d:25.5,')
R('MB={x0:-28,x1:29,z0:-27.5,z1:27.5}', 'MB={x0:-33,x1:33,z0:-27.5,z1:27.5}')
R('Z.pads=[[-6.0,9.9],[6.0,9.9],[-3.3,9.9],[3.3,9.9]];', 'Z.pads=[];   /* sleeping is in each cubicle\'s pod now */')
R(',pad:Z.pads[Z.members.indexOf(u)%Z.pads.length]};', '};')
# walls and benches moved out
R('if(legalX(a,nxa,pa.z)!==nxa||Math.abs(nxa)>7.5-r1){fa=0;fb=1;}else if(legalX(b,nxb,pb.z)!==nxb||Math.abs(nxb)>7.5-r2){fa=1;fb=0;}',
  'if(legalX(a,nxa,pa.z)!==nxa||Math.abs(nxa)>9-r1){fa=0;fb=1;}else if(legalX(b,nxb,pb.z)!==nxb||Math.abs(nxb)>9-r2){fa=1;fb=0;}')
R('p.x=Math.max(-7.5+r,Math.min(7.5-r,p.x));', 'p.x=Math.max(-9+r,Math.min(9-r,p.x));')
R('if(Math.abs(x)>7.2||z<-10.2||z>11.7)ok=false;', 'if(Math.abs(x)>8.7||z<-10.2||z>11.7)ok=false;')
R('else if(Math.abs(x)>6.7&&z>-9.8&&z<8)ok=false;', 'else if(Math.abs(x)>7.5&&z>-9.8&&z<8)ok=false;')
# the pod: where a droid sleeps, facing out to the aisle
R('function laneX(d){', 'var POD_X=5.4;\nfunction podAt(st){return [st.side*POD_X,st.z];}\nfunction laneX(d){')
R('  else if(u.state==="asleep"&&st)root.position.set(st.x-st.side*(ROLEM?ROLES[u.role].edge+(ROLES[u.role].approach||0):.95),.2,st.z);',
  '  else if(u.state==="asleep"&&st){root.position.set(st.side*POD_X,.2,st.z);root.rotation.y=st.side>0?-Math.PI/2:Math.PI/2;}')
R('  else if(u.state==="asleep")goal=d.st?[appX,d.st.z]:[d.pad[0],d.pad[1]];', '  else if(u.state==="asleep")goal=d.st?podAt(d.st):null;')
R('var want2=d.st.side>0?Math.PI/2:-Math.PI/2,', 'var want2=(d.st.side>0?1:-1)*(u.state==="asleep"?-1:1)*Math.PI/2,')
# charging glow in the pod while its droid sleeps
R('function finishDroid(d,dt,moving,arrive){\n', '''function podFx(d){
  var st=d.st;if(!st)return;
  if(!st.pod){var col=new THREE.Color(SLOTS[st.i%10][1]),g=new THREE.Group(),mk=function(geo,op){return new THREE.Mesh(geo,new THREE.MeshBasicMaterial({color:col,transparent:true,opacity:0,blending:THREE.AdditiveBlending,depthWrite:false,side:THREE.DoubleSide}));};
    var ring=mk(new THREE.RingGeometry(.5,1.0,48));ring.rotation.x=-Math.PI/2;ring.position.y=.255;
    var beam=mk(new THREE.CylinderGeometry(.2,.85,2.1,32,1,true));beam.position.y=1.27;
    g.add(ring,beam);g.position.set(st.side*POD_X,0,st.z);d.Z.group.add(g);st.pod={g:g,ring:ring,beam:beam};}
  var on=(d.u.state==="asleep"&&d.atMark||d.u.state==="idle"&&d.acting&&d.spot&&d.spot.kind==="pod")&&Math.hypot(d.root.position.x-st.side*POD_X,d.root.position.z-st.z)<.3,k=on?.5+.5*Math.sin(d.t*2.2):0;
  st.pod.g.visible=on;if(on){st.pod.ring.material.opacity=.35+.3*k;st.pod.beam.material.opacity=.07+.07*k;}}
function finishDroid(d,dt,moving,arrive){
  podFx(d);
''')
open("index.html", "w").write(s)
print("stage5 ok")
