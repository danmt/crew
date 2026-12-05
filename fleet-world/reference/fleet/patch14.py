# stage 14: landscape. The world is laid out from the room's size (no hard-coded positions), and the camera frames
# a room (or the centre cluster, or the whole host) to fill the usable part of a landscape viewport, between the side panels.
import re
s = open("index.html").read()
def R(a, b, n=1):
    global s
    c = s.count(a)
    assert c == n, (c, a[:90])
    s = s.replace(a, b)

# one gap between rooms; every room (and the centre) is the same footprint, so the plus and the corner lots follow from it
m = re.search(r"var ROOM=\{w:[\d.]+,d:[\d.]+,seats:10\};", s); assert m
s = s[:m.end()] + "\nvar GAP=2.6,RX=ROOM.w+GAP,RZ=ROOM.d+GAP;" + s[m.end():]
for a, b in [('x:0,z:-46.3', 'x:0,z:-RZ'), ('x:-31.2,z:0', 'x:-RX,z:0'), ('x:31.2,z:0', 'x:RX,z:0'), ('x:0,z:46.3', 'x:0,z:RZ')]:
    R(a, b)
s = s.replace('x:-31.2,z:-46.3,w:29.5,d:43.9', 'x:-RX,z:-RZ,w:ROOM.w+.8,d:ROOM.d+.6').replace('x:31.2,z:-46.3,w:29.5,d:43.9', 'x:RX,z:-RZ,w:ROOM.w+.8,d:ROOM.d+.6')
s = s.replace('x:-31.2,z:46.3,w:29.5,d:43.9', 'x:-RX,z:RZ,w:ROOM.w+.8,d:ROOM.d+.6').replace('x:31.2,z:46.3,w:29.5,d:43.9', 'x:RX,z:RZ,w:ROOM.w+.8,d:ROOM.d+.6')
assert s.count('w:ROOM.w+.8') == 4, s.count('w:ROOM.w+.8')
R('MB={x0:-48,x1:48,z0:-72,z1:72}', 'MB={x0:-(RX+ROOM.w/2+1),x1:RX+ROOM.w/2+1,z0:-(RZ+ROOM.d/2+1),z1:RZ+ROOM.d/2+1}')
R('CAM.target.x=Math.max(-52,Math.min(52,CAM.target.x));CAM.target.z=Math.max(-78,Math.min(78,CAM.target.z));',
  'CAM.target.x=Math.max(-RX-4,Math.min(RX+4,CAM.target.x));CAM.target.z=Math.max(-RZ-6,Math.min(RZ+6,CAM.target.z));')
R('sc.left=-60;sc.right=60;sc.top=80;sc.bottom=-80;sc.near=1;sc.far=200;', 'sc.left=-(RX+ROOM.w/2+4);sc.right=RX+ROOM.w/2+4;sc.top=RZ+ROOM.d/2+4;sc.bottom=-(RZ+ROOM.d/2+4);sc.near=1;sc.far=220;')
# frame w x d (metres) in the open part of the screen: the camera looks down at 53 deg (y .8, z .6 per unit of dist)
R('function focusZone(Z){CAM.goal=new THREE.Vector3(Z.x,0,Z.z+1);CAM.follow=null;CAM.dist=Math.min(CAM.dist,30);}',
  '''function fitDist(w,d){var vf=cam.fov*Math.PI/360,asp=innerWidth/innerHeight,hf=Math.atan(Math.tan(vf)*asp),ux=Math.max(.45,(innerWidth-680)/innerWidth),uy=Math.max(.5,(innerHeight-260)/innerHeight);
  return 1.04*Math.max(w/(2*Math.tan(hf)*ux),.8*d/(2*Math.tan(vf)*uy))+.3*d;}
function frameBox(x,z,w,d){CAM.goal=new THREE.Vector3(x,0,z+.5);CAM.follow=null;CAM.dist=fitDist(w,d);}
function focusZone(Z){frameBox(Z.x,Z.z,ROOM.w,ROOM.d);}
window.__FZ=function(i){focusZone(ZONES[i]);};window.__CAMX=function(){return {sel:SEL.kind,d:CAM.dist,g:CAM.goal&&CAM.goal.toArray(),t:CAM.target.toArray(),fit:fitDist(ROOM.w,ROOM.d),f:!!CAM.follow};};''')
R('var CAM={target:new THREE.Vector3(0,0,6),dist:190,goal:null,follow:null};', 'var CAM={target:new THREE.Vector3(0,0,2),dist:190,goal:null,follow:null};')
# the first frame frames the whole host; the wheel can pull back a little further
R('  if(!BRIDGE.group){buildBridge();', '  if(!BRIDGE.group){if(!location.hash&&CAM.dist===190&&!CAM.goal){CAM.dist=fitDist(3*ROOM.w+2*GAP,3*ROOM.d+2*GAP);CAM.target.set(0,0,.5);}buildBridge();')
R('CAM.dist=Math.max(9,Math.min(260,CAM.dist*(1+Math.sign(e.deltaY)*0.1)));', 'CAM.dist=Math.max(9,Math.min(1.35*fitDist(3*ROOM.w+2*GAP,3*ROOM.d+2*GAP),CAM.dist*(1+Math.sign(e.deltaY)*0.1)));')
open("index.html", "w").write(s)
print("stage14 ok")
# opening the centre frames the whole command cluster (planner, mechanic, sentinel); F still follows the planner
s = open("index.html").read()
a = 'function openLead(){select("lead");if(LD){CAM.follow=LD;}CAM.dist=Math.min(CAM.dist,22);paintCard();}'
assert s.count(a) == 1, s.count(a)
s = s.replace(a, 'function openLead(){select("lead");frameBox(BRIDGE.x,BRIDGE.z,2*BRIDGE.W*BRIDGE.S,2*BRIDGE.D*BRIDGE.S);paintCard();}\nwindow.__FZB=function(){openLead();};')
open("index.html", "w").write(s)
