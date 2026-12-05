# stage 11: (a) the planner (ex-lead) can go silent: it plays Death, its cigar drops to the deck, rolls and goes out;
# Restart (or 90 s) brings it back. (b) the role is called "planner" everywhere a person reads it.
import re
s = open("index.html").read()
def R(a, b, n=1):
    global s
    c = s.count(a)
    assert c == n, (c, a[:90])
    s = s.replace(a, b)

# ---------------- (a) silent, Death and the falling cigar
R('function ldPlan(){var st=LEAD.state;\n', 'function ldPlan(){var st=LEAD.state;\n'
  '  if(st==="silent"){if(LD.mode!=="dead"){LD.path=[];LD.mode="dead";LD.deadT=0;}return;}\n'
  '  if(LD.mode==="dead"){cigHome();LD.mode=null;}\n')
R('ldClip(LD.mode==="work"?"Working":LD.mode==="sleep"?"Sleep":"Idle");',
  'ldClip(LD.mode==="dead"?"Death":LD.mode==="work"?"Working":LD.mode==="sleep"?"Sleep":"Idle");if(LD.mode==="dead"){LD.deadT+=dt;if(LD.deadT>1.1)cigDrop();}')
R('  LD.mixer.update(dt);\n', '  LD.mixer.update(dt);cigStep(dt);\n')
R('    M.animations.forEach(function(cl){LD.actions[cl.name]=LD.mixer.clipAction(cl);});',
  '    M.animations.forEach(function(cl){LD.actions[cl.name]=LD.mixer.clipAction(cl);});\n'
  '    if(LD.actions.Death){LD.actions.Death.setLoop(THREE.LoopOnce,1);LD.actions.Death.clampWhenFinished=true;}\n'
  '    LD.cig=c.getObjectByName("Cigar");if(LD.cig){LD.cigP=LD.cig.parent;LD.cigPos=LD.cig.position.clone();LD.cigQ=LD.cig.quaternion.clone();}LD.cv=new THREE.Vector3();LD.cw=new THREE.Vector3();LD.cout=1;')
R('var LEADT=0;', '''var LEADT=0;
/* the cigar as a loose rigid body: 0.14 m long on its local +y, radius 1.2 cm; the bridge deck is at y .2 */
var _ca=new THREE.Vector3(),_cq=new THREE.Quaternion(),_ch=new THREE.Vector3(),_cc=new THREE.Vector3();
function cigDrop(){if(!LD.cig||LD.cigFree)return;scene.attach(LD.cig);LD.cigFree=true;LD.cigRest=false;LD.cout=1;
  var f=new THREE.Vector3(Math.sin(LD.root.rotation.y),0,Math.cos(LD.root.rotation.y));LD.cv.set(f.x*.5+(Math.random()-.5)*.2,.6,f.z*.5+(Math.random()-.5)*.2);LD.cw.set(6+Math.random()*4,Math.random()*3,3+Math.random()*3);}
function cigHome(){if(!LD.cig||!LD.cigFree)return;LD.cigP.add(LD.cig);LD.cig.position.copy(LD.cigPos);LD.cig.quaternion.copy(LD.cigQ);LD.cigFree=false;LD.cout=1;}
function cigStep(dt){if(!LD.cigFree)return;var n=LD.cig,L=.07,r=.012,fy=.2;LD.cout=Math.max(0,LD.cout-dt/4);if(LD.cigRest)return;
  LD.cv.y-=9.8*dt;n.position.addScaledVector(LD.cv,dt);var wl=LD.cw.length();if(wl>1e-4){_cq.setFromAxisAngle(_cc.copy(LD.cw).divideScalar(wl),wl*dt);n.quaternion.premultiply(_cq);}
  _ca.set(0,1,0).applyQuaternion(n.quaternion);var low=n.position.y-Math.abs(_ca.y)*L-r-fy;
  if(low<0){n.position.y-=low;if(LD.cv.y<0)LD.cv.y*=-.28;LD.cv.x*=.82;LD.cv.z*=.82;LD.cw.multiplyScalar(.7);
    _ch.set(_ca.x,0,_ca.z);if(_ch.lengthSq()<1e-6)_ch.set(1,0,0);_ch.normalize();var ang=_ca.angleTo(_ch);
    if(ang>1e-3){_cc.crossVectors(_ca,_ch).normalize();_cq.setFromAxisAngle(_cc,Math.min(ang,ang*dt*8));n.quaternion.premultiply(_cq);}
    if(Math.abs(LD.cv.y)<.05&&LD.cv.length()<.05&&ang<.02){LD.cigRest=true;LD.cv.set(0,0,0);LD.cw.set(0,0,0);n.position.y=fy+r;}}}
function leadRestart(){if(LEAD.state!=="silent")return;LEAD.state="idle";LEAD.doing="restarted by you · back at its post";LEADT=30;floatAt(LD.root,"↻ restarted","#5fce9b");paintAll(true);}
window.__CIGDBG=function(){var v=new THREE.Vector3();if(LD.cig)LD.cig.getWorldPosition(v);return {has:!!LD.cig,free:!!LD.cigFree,rest:!!LD.cigRest,pos:v.toArray().map(function(x){return +x.toFixed(2);}),root:LD.root.position.toArray().map(function(x){return +x.toFixed(2);}),out:LD.cout};};
window.__LDSTEP=function(n,dt){for(var i=0;i<n;i++)leadTick(dt||.033);};
window.__LEADDIE=function(d){if(d)CAM.dist=d;LEAD.state="silent";LEAD.doing="signal lost";LEADT=90;paintAll(true);};''')
R('LEADT-=dt;if(LEADT<=0){var r=Math.random(),was=LEAD.state;LEAD.state=r<.55?"working":r<.85?"idle":"asleep";LEADT=LEAD.state==="asleep"?22:35+Math.random()*20;',
  'LEADT-=dt;if(LEADT<=0){var r=Math.random(),was=LEAD.state;LEAD.state=was==="silent"?"idle":r<.05?"silent":r<.57?"working":r<.86?"idle":"asleep";LEADT=LEAD.state==="silent"?90:LEAD.state==="asleep"?22:35+Math.random()*20;'
  'if(LEAD.state==="silent"){LEAD.doing="signal lost";toast("The planner went silent · restart it","bad");}if(was!==LEAD.state)paintAll(true);')
# its cigar: out while asleep; while silent it lies on the deck, a thin thread of smoke fading over four seconds
R('function smokeTick(dt){if(!LD||!LD.tip){return;}var asleep=LD.mode==="sleep"&&!LD.path.length;',
  'function smokeTick(dt){if(!LD||!LD.tip){return;}var asleep=LD.mode==="sleep"&&!LD.path.length,dead=LD.mode==="dead";')
R('if(LD.puff<=0&&!asleep){', 'if(LD.puff<=0&&!asleep&&!dead){')
R('LD.sacc=(LD.sacc||0)+dt*(asleep?0:4.5);', 'LD.sacc=(LD.sacc||0)+dt*(asleep?0:dead?(LD.cigFree?2*LD.cout:0):4.5);')
R('LD.ember.forEach(function(e){e[0].emissiveIntensity=e[1]*Math.max(.15,fl)*2*LD.ek;});',
  'var ek2=LD.ek*(dead&&LD.cigFree?LD.cout:1);LD.ember.forEach(function(e){e[0].emissiveIntensity=e[1]*Math.max(.15,fl)*2*ek2;});')
# the card, info and tooltips when it is silent
R('{cmd:"followlead",key:"f",ic:"◎",label:CAM.follow===LD?"Unfollow":"Follow",cls:"nav"},null,',
  '{cmd:"followlead",key:"f",ic:"◎",label:CAM.follow===LD?"Unfollow":"Follow",cls:"nav"},LEAD.state==="silent"?{cmd:"restartlead",key:"r",ic:"↻",label:"Restart",cls:"act"}:null,')
R('  if(c2==="sellead")return openLead();', '  if(c2==="sellead")return openLead();\n  if(c2==="restartlead")return leadRestart();')
R('"followlead":["Follow","The camera follows it around the bridge."],',
  '"followlead":["Follow","The camera follows it around the bridge."],"restartlead":["Restart","Restarts the planner\'s box. Nothing else on the host stops."],')
R("""<div class="fxrow"><span class="chip buff">always admitted</span>""",
  """<div class="fxrow">'+(LEAD.state==="silent"?'<span class="chip bad">signal lost</span><span class="chip debuff">restart it</span>':'')+'<span class="chip buff">always admitted</span>""")

# ---------------- (b) the role is "planner": data values, policy keys, and every sentence a person reads
for a, b in [('box:"lead",agent:"lead",role:"lead"', 'box:"planner",agent:"planner",role:"planner"'), ('fleet:"lead",since', 'fleet:"planner",since'),
             ('if(u===LEAD)return "lead";', 'if(u===LEAD)return "planner";'), ('why:"lead"}', 'why:"planner"}'),
             ('a.fleet==="lead"', 'a.fleet==="planner"'), ('if(f==="lead")return "#ffb050"', 'if(f==="planner")return "#ffb050"'),
             ('var order=["lead"]', 'var order=["planner"]'), ('lead:4}', 'planner:4}'), ('lead:2}', 'planner:2}'),
             ('data-box="lead"', 'data-box="planner"'), ('x.fillText("lead"', 'x.fillText("planner"')]:
    assert s.count(a) >= 1, a
    s = s.replace(a, b)
s = s.replace("LEAD_AUTONOMY", "PLANNER_AUTONOMY").replace("LEAD_PLAN_HOUR", "PLANNER_PLAN_HOUR")
# prose: whole words in what people read (internal ids such as type:"lead", SEL.kind, WDEF keys stay)
for a, b in [("the lead's", "the planner's"), ("The lead's", "The planner's"), ("the lead", "the planner"), ("The lead", "The planner"), ("one lead", "one planner"),
             ("lead label", "planner label"), ("fleet lead", "fleet planner"), ("Lead plans", "Planner plans"), ('label:"Lead"', 'label:"Planner"'),
             ('["Lead",', '["Planner",'), ('["lead","Lead"]', '["lead","Planner"]'), ('>lead</b>', '>planner</b>'), ('>lead</span>', '>planner</span>'),
             ('<i></i>lead <small>', '<i></i>planner <small>'), ('textContent="lead · ADMIRAL LD-01"', 'textContent="planner · ADMIRAL LD-01"'),
             ('$("selkind").textContent="lead"', '$("selkind").textContent="planner"'), ('message the lead', 'message the planner'),
             ('lead · cross', 'planner · cross'), ('reserved fleet lead', 'reserved fleet planner'), ("· the lead ·", "· the planner ·")]:
    s = s.replace(a, b)
s = s.replace('location.hash.match(/^#lead(?:@(\\d+))?$/)', 'location.hash.match(/^#(?:lead|planner)(?:@(\\d+))?$/)')
open("index.html", "w").write(s)
print("stage11 ok")
