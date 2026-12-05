# stage 13: a duty starts -> run to the workstation. An idle droid strolls; a droid whose state just turned
# "working" and is still away from its bench runs there: 2.2x speed, the Walk cycle sped up, a slight forward lean.
# Same for the planner heading for its chart bench. (No Run clips yet: this is the page-side version.)
s = open("index.html").read()
def R(a, b, n=1):
    global s
    c = s.count(a)
    assert c == n, (c, a[:90])
    s = s.replace(a, b)

RUN = "2.2"
R('else if(goal&&dist>.02){var av=steer(d,dx/dist,dz/dist),spd=Math.min(dist,(u.role==="builder"?1.25:1.4)*dt*av[2]);',
  'else if(goal&&dist>.02){d.run=u.state==="working"&&!!SP&&!(d.yieldT>0);var av=steer(d,dx/dist,dz/dist),spd=Math.min(dist,(u.role==="builder"?1.25:1.4)*(d.run?(d.actions&&d.actions.Run?(u.role==="builder"?2.2:3.0/1.4):' + RUN + '):1)*dt*av[2]);')
R('if(!onBench){d.mixer.timeScale=u.state==="held"?0:1;',
  'if(!onBench){var rn=d.run&&moving,fake=rn&&!(d.actions&&d.actions.Run);d.mixer.timeScale=u.state==="held"?0:fake?1.9:1;'
  'if(r.rotation.order!=="YXZ")r.rotation.order="YXZ";d.lean=(d.lean||0)+((fake?(u.role==="builder"?.05:.12):0)-(d.lean||0))*Math.min(1,dt*6);r.rotation.x=d.lean;')
# a real Run clip when the model has one; the sped-up walk above is only the fallback
R('var CLIPOF={walk:"Walk",', 'var CLIPOF={run:"Run",walk:"Walk",')
R(':moving?"walk":u.state==="idle"&&d.acting', ':moving?(d.run&&d.actions&&d.actions.Run?"run":"walk"):u.state==="idle"&&d.acting')
R('function finishDroid(d,dt,moving,arrive){\n', 'function finishDroid(d,dt,moving,arrive){\n  if(!moving||arrive)d.run=false;\n')
# the planner, too, when it wakes for work
R('var p=LD.root.position;\n  if(LD.path.length){var q=LD.path[0],dx=q[0]-p.x,dz=q[1]-p.z,d=Math.hypot(dx,dz),v=1.15*dt;',
  'var p=LD.root.position;LD.run=LD.mode==="work"&&LD.path.length>0;\n  if(LD.path.length){var q=LD.path[0],dx=q[0]-p.x,dz=q[1]-p.z,d=Math.hypot(dx,dz),v=(LD.run?(LD.actions.Run?2.68:1.15*' + RUN + '):1.15)*dt;')
R('LD.mixer.update(dt);', 'var lf=LD.run&&!LD.actions.Run;if(LD.root.rotation.order!=="YXZ")LD.root.rotation.order="YXZ";LD.lean=(LD.lean||0)+((lf?.12:0)-(LD.lean||0))*Math.min(1,dt*6);LD.root.rotation.x=LD.lean;LD.mixer.timeScale=lf?1.9:1;LD.mixer.update(dt);')
R('    ldClip("Walk");}', '    ldClip(LD.run&&LD.actions.Run?"Run":"Walk");}')
open("index.html", "w").write(s)
print("stage13 ok")
