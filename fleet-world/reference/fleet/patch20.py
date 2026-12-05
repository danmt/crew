# stage 20: two portrait / circle fixes.
# 1. A dead chair droid's floor circle and selection ring follow its body: while it lies in its Death pose they sit under
#    the body's mid bone (the sentinel's Body, the mechanic's Spine, the planner's Spine), not under the root it fell from.
# 2. Crew miniatures are always face-on. The portrait camera stands in front of the droid's face whatever furniture is in
#    between, and its near plane is pushed just past the nearest obstruction (bench, monitor, partition), so the face is
#    never hidden and the view never swings round to a cluttered 3/4 angle.
s = open("index.html").read()
def R(a, b, n=1):
    global s
    c = s.count(a)
    assert c == n, (c, a[:90])
    s = s.replace(a, b)

R('  var ly=(b.fy+.015-rp.y)/(BRIDGE.S||1);b.halo.position.y=ly;b.ring.position.y=ly+.004;',
  '''  var ly=(b.fy+.015-rp.y)/(BRIDGE.S||1);b.halo.position.y=ly;b.ring.position.y=ly+.004;
  /* dead: the circle lies under the body, wherever the Death clip left it */
  if(b.midN===undefined)b.midN=b.body.getObjectByName({lead:"mixamorigSpine",mechanic:"Spine",sentinel:"Body"}[k])||null;
  if(b.mode==="dead"&&b.midN){b.midN.getWorldPosition(CHV);b.root.worldToLocal(CHV);b.halo.position.x=b.ring.position.x=CHV.x;b.halo.position.z=b.ring.position.z=CHV.z;}
  else{b.halo.position.x=b.ring.position.x=0;b.halo.position.z=b.ring.position.z=0;}''')

R('function pView(d,t,dt){', r'''/* how far in front of the camera the nearest obstruction ends: rays from the camera to the face and the chest, on and either side of the axis */
var PNV=new THREE.Vector3(),PNS=new THREE.Vector3();
function pNear(C,L,root,keep){var len=C.distanceTo(L),far=.1;PNS.set(L.z-C.z,0,C.x-L.x).normalize();
  [[0,0],[.3,0],[-.3,0],[0,-.45],[.25,-.7],[-.25,-.7]].forEach(function(o){PNV.copy(L).addScaledVector(PNS,o[0]);PNV.y+=o[1];PD.subVectors(PNV,C);var l=PD.length();PD.divideScalar(l);
    PRC.set(C,PD);PRC.near=0;PRC.far=Math.max(.1,l-keep);PRC.camera=portraitCam;var hs=PRC.intersectObject(scene,true);
    for(var i=0;i<hs.length;i++){var ob=hs[i].object,m=ob.material,ok=true;if(Array.isArray(m))m=m[0];if(!m||m.visible===false||ob.isSprite||ob.isLine||ob.isPoints||ob.userData.glow)continue;
      if(m.transparent&&(m.opacity<.3||m.blending===THREE.AdditiveBlending))continue;for(var q=ob;q;q=q.parent){if(q===root||!q.visible){ok=false;break;}}if(!ok)continue;far=Math.max(far,hs[i].distance+.06);}});
  return Math.min(far,Math.max(.1,len-keep));}
function pView(d,t,dt){
  if(!d.geo){var P0=d.root.userData.pv||(d.root.userData.pv={});d.root.getWorldDirection(PD);var b0=Math.atan2(PD.x,PD.z);pGeo(d,t,Math.sin(b0),Math.cos(b0),PC,PL);
    var keep=d.u.role==="builder"&&ROLEM?.85:.5;P0.t=(P0.t||0)-dt;if(P0.t<=0||P0.key!==d.root.id){P0.t=.25;P0.n=pNear(PC,PL,d.root,keep);if(P0.key!==d.root.id)P0.nc=P0.n;P0.key=d.root.id;}
    P0.nc+=(P0.n-P0.nc)*Math.min(1,dt*8);portraitCam.near=P0.nc;portraitCam.updateProjectionMatrix();portraitCam.position.copy(PC);portraitCam.lookAt(PL);return;}
  if(portraitCam.near!==.1){portraitCam.near=.1;portraitCam.updateProjectionMatrix();}''')
open("index.html", "w").write(s)
print("stage20 ok")
