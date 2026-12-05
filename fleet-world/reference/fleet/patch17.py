# stage 17: the three host chairs (planner, mechanic, sentinel) are first-class droids, like the crew:
# a white floor circle (static colour, same for all three) with a brighter selection ring, the hover glow shell, a name
# label (Alt shows it like a crew label, fixed names), a live miniature in the member card, and for the mechanic and the
# sentinel their own card, side panel, breadcrumb, hint, commands and message thread. Clicking a chair droid selects it.
s = open("index.html").read()
def R(a, b, n=1):
    global s
    c = s.count(a)
    assert c == n, (c, a[:90])
    s = s.replace(a, b)

# ---------------------------------------------------------------- the chair registry, decor, labels, HUD
R('window.__CHDBG=', r'''/* ---------------- the host chairs as droids: one registry for the planner, the mechanic and the sentinel ---------------- */
var CHWHITE=0xeef3fa,HOVERC=null;
var CHC={lead:{o:function(){return LEAD;},b:function(){return LD;},name:"planner",tag:"ADMIRAL LD-01",col:"#ffb050",top:"mixamorigHeadTop_End",hr:.85,ha:1.7,hk:1,pc:[2.8,1,.8,.6]},
  mechanic:{o:function(){return MECH;},b:function(){return CH.mechanic;},name:"mechanic",tag:"",col:"#6fe08a",top:"Head",hr:.9,ha:1.8,hk:1,pc:[2.7,.9,.62,.55]},
  sentinel:{o:function(){return SENT;},b:function(){return CH.sentinel;},name:"sentinel",tag:"SN-100",col:"#ff6b5e",top:"MainEye",hr:.9,ha:1.6,hk:.55,lo:1.15,pc:[3.4,1.08,1.04,.15]}};
function chairSel(k){return k==="lead"?SEL.kind==="lead":SEL.kind==="chair"&&SEL.chair===k;}
function chairKey(){return SEL.kind==="lead"?"lead":SEL.kind==="chair"?SEL.chair:null;}
function chairU(){var k=chairKey();return k?CHC[k].o():null;}
var CHV=new THREE.Vector3();
/* the head's height: the sentinel hovers and bobs, the label and the portrait follow it */
function chairTop(b,v){if(b.topN){b.topN.getWorldPosition(v);}else{b.root.getWorldPosition(v);v.y+=2;}return v;}
function chairDecor(k,b){if(b.decor)return;b.decor=true;var D=CHC[k],c=b.root.children[0],S=BRIDGE.S||1;
  b.topN=c.getObjectByName(D.top)||null;b.body=c;
  /* the floor circle: the crew's halo, in one static white for all three chairs */
  if(!b.halo){var h=new THREE.Mesh(new THREE.PlaneGeometry(2,2),new THREE.MeshBasicMaterial({map:haloTex(),transparent:true,opacity:0,depthWrite:false,blending:THREE.AdditiveBlending}));h.rotation.x=-Math.PI/2;b.root.add(h);b.halo=h;}
  b.halo.material.color.set(CHWHITE);b.halo.geometry=new THREE.PlaneGeometry(D.ha,D.ha);b.halo.renderOrder=2;
  /* the selection ring: the crew's amber, a touch wider than the circle */
  if(!b.ring){b.ring=new THREE.Mesh(new THREE.RingGeometry(1,1.18,48),new THREE.MeshBasicMaterial({color:0xf7bd4e,transparent:true,opacity:.95,depthWrite:false}));b.ring.rotation.x=-Math.PI/2;b.ring.visible=false;b.root.add(b.ring);}
  else b.ring.geometry=new THREE.RingGeometry(1,1.18,48);
  b.ring.scale.set(D.ha*.44,D.ha*.44,1);b.ring.renderOrder=3;
  /* the circle sits on the floor under the droid, whatever height its root (or its hover) is at */
  b.fy=(BRIDGE.F||0);b.halo.userData.nopick=b.ring.userData.nopick=true;
  /* a pick proxy, like a crew member's: the skinned mesh is raycast in its bind pose */
  var px=new THREE.Mesh(new THREE.CylinderGeometry(1,1,1,12),new THREE.MeshBasicMaterial({visible:false}));px.scale.set(D.hr*.8,2,D.hr*.8);px.position.y=1;px.userData.pick={type:"chair",w:k};b.root.add(px);PICK.push(px);b.proxy=px;
  /* the label and the speech line: the crew's own */
  if(!b.lab){b.lab=document.createElement("div");$("labels").appendChild(b.lab);}
  b.lab.className="lab name";b.lab.style.display="";b.lab.style.setProperty("--sc",D.col);b.lab._t="";
  if(!b.say){b.say=document.createElement("div");b.say.className="lab say";$("labels").appendChild(b.say);}b.say.style.display="";}
/* the hover glow: the crew's shell (glowMats), white like the circle */
function chairGlow(b,on){if(!on&&!b.glow)return;
  if(!b.glow){var ms=glowMats(CHWHITE),list=[];b.body.traverse(function(o){if(!o.isMesh||o.userData.glow||!o.isSkinnedMesh)return;list.push(o);});
    b.glow=[];list.forEach(function(o){ms.forEach(function(gm){var g=new THREE.SkinnedMesh(o.geometry,gm);g.bind(o.skeleton,o.bindMatrix);g.position.copy(o.position);g.quaternion.copy(o.quaternion);g.scale.copy(o.scale);o.parent.add(g);
      g.userData.glow=true;g.frustumCulled=false;g.renderOrder=5;b.glow.push(g);});});}
  if(b.glowOn===on)return;b.glowOn=on;b.glow.forEach(function(g){g.visible=on;});}
var CHRC=new THREE.Raycaster(),CHDN=new THREE.Vector3(0,-1,0);
function chairTick(dt){Object.keys(CHC).forEach(function(k){var b=CHC[k].b();if(!b||!b.root)return;chairDecor(k,b);
  var o=CHC[k].o(),sel=chairSel(k);chairGlow(b,HOVERC===k);
  b.ring.visible=sel;if(sel){var pul=1+Math.sin(acc*3)*.03;b.ring.scale.set(CHC[k].ha*.44*pul,CHC[k].ha*.44*pul,1);}
  if(k!=="lead"){var on=o.state==="working"&&!b.path.length,lv=on?1:o.state==="asleep"?.32:o.state==="silent"?.25:.45;b.hk=(b.hk==null?lv:b.hk)+(lv-(b.hk==null?lv:b.hk))*Math.min(1,dt*3);
    var p=on?.5+.5*Math.sin(b.t*3.2):.5;b.halo.material.opacity=b.hk*(.55+.35*p)*(on?CHC[k].hk:1);var sc=1+(on?.06*p:0);b.halo.scale.set(sc,sc,1);}
  /* the circle sits on whatever floor is under it (the pod pads, the sentinel's dock), not at the root's height */
  b.fyT=(b.fyT||0)-dt;var rp=new THREE.Vector3();b.root.getWorldPosition(rp);
  if(b.fyT<=0&&BRIDGE.kit){b.fyT=.3;CHRC.set(new THREE.Vector3(rp.x,rp.y+3,rp.z),CHDN);var hs=CHRC.intersectObject(BRIDGE.kit,true);for(var i=0;i<hs.length;i++){var m=hs[i].object.material;if(hs[i].point.y<rp.y+.8&&!(m&&m.visible===false)){b.fy=hs[i].point.y;break;}}}
  var ly=(b.fy+.015-rp.y)/(BRIDGE.S||1);b.halo.position.y=ly;b.ring.position.y=ly+.004;
  /* the proxy reaches the head, however high the sentinel floats */
  chairTop(b,CHV);var hh=Math.max(1.2,(CHV.y-rp.y)/(BRIDGE.S||1)+.35);b.proxy.scale.y=hh;b.proxy.position.y=hh/2;});}
function centreFramed(){var S=BRIDGE.S||1;return Math.abs(CAM.target.x-BRIDGE.x)<BRIDGE.W*S*.5&&Math.abs(CAM.target.z-BRIDGE.z)<BRIDGE.D*S*.5&&CAM.dist<=fitDist(2*BRIDGE.W*S,2*BRIDGE.D*S)*1.1;}
function chairLabels(){var near=CAM.dist<40,nearL=near||centreFramed();Object.keys(CHC).forEach(function(k){var D=CHC[k],b=D.b();if(!b||!b.lab||!b.decor)return;var o=D.o(),sel=chairSel(k);
  chairTop(b,CHV);CHV.y+=D.lo||.42;CHV.project(cam);var vis=CHV.z<1,x=(CHV.x+1)/2*innerWidth,y=(1-CHV.y)/2*innerHeight;
  var showN=vis&&(sel||HOVERC===k||KEYS.alt||nearL);b.lab.classList.toggle("on",showN);b.lab.classList.toggle("sel",sel);
  if(showN){var nt='<i></i>'+D.name+' <small>· '+(D.tag?D.tag+" · ":"")+SWORD[o.state]+'</small>';if(b.lab._t!==nt){b.lab.innerHTML=nt;b.lab._t=nt;}b.lab.style.left=x+"px";b.lab.style.top=y+"px";}
  var sy="";
  if(k==="lead")sy=LEAD.state==="working"&&near?esc(LEAD.doing):LEAD.proposals.some(function(p){return !p.approved;})&&near?'<b style="color:#ffb050">'+LEAD.proposals.filter(function(p){return !p.approved;}).length+' proposals</b> wait for you':"";
  else if(k==="mechanic"){var mw=mechStats().wait;sy=MECH.state==="working"&&near?esc(MECH.doing):mw&&near?'<b style="color:'+D.col+'">'+mw+' remed'+(mw===1?"y":"ies")+'</b> wait'+(mw===1?"s":"")+' for you':"";}
  else{var cr=sentStats().crit;sy=SENT.state==="working"&&near?esc(SENT.doing):cr?'<b style="color:var(--bad)">'+cr+' critical</b> finding'+(cr===1?"":"s")+' open':"";}
  if(o.state==="silent")sy='<b style="color:var(--bad)">no signal</b>';if(BUSY[o.box])sy='<b>✉</b> answering you';
  var showS=vis&&!!sy;b.say.classList.toggle("on",showS);if(showS){if(b.say._t!==sy){b.say.innerHTML=sy;b.say._t=sy;}b.say.style.left=x+"px";b.say.style.top=(y-(showN?22:0))+"px";}});}
/* the portrait: the crew's live miniature, framed on the chair droid's head */
function chairPD(){var k=chairKey();if(!k)return null;var D=CHC[k],b=D.b();if(!b||!b.root)return null;
  return {root:b.root,geo:function(t,ux,uz,C,L){chairTop(b,CHV);var h=Math.max(.8,CHV.y-t.y),q=D.pc;L.set(CHV.x,t.y+h*q[2],CHV.z);C.set(L.x+ux*q[0],t.y+h*q[1]+q[3],L.z+uz*q[0]);}};}
/* the miniature looks at the droid's face: its own facing, turned only as far as needed to see past a wall, a desk or a bench */
var PRC=new THREE.Raycaster(),PC=new THREE.Vector3(),PL=new THREE.Vector3(),PD=new THREE.Vector3(),POFF=[0,.45,-.45,.9,-.9,1.35,-1.35,1.8,-1.8,2.4,-2.4,Math.PI];
function pGeo(d,t,ux,uz,C,L){if(d.geo)return d.geo(t,ux,uz,C,L);var bld=d.u.role==="builder"&&ROLEM,up=d.ph&&d.ph!=="floor"?.4:0,r=bld?3.6:2.6;L.set(t.x,t.y+(bld?.45:1.05)+up,t.z);C.set(t.x+ux*r,t.y+(bld?2.1:1.75)+up,t.z+uz*r);}
/* how far from the look point toward the camera the view is open (1 = clear); cast both ways, single-sided walls and bay panels face one way only */
function pHit(A,B,root){PD.subVectors(B,A);var len=PD.length()||1;PD.divideScalar(len);PRC.set(A,PD);PRC.near=0;PRC.far=len;PRC.camera=portraitCam;
  var hs=PRC.intersectObject(scene,true);
  for(var i=0;i<hs.length;i++){var o=hs[i].object,m=o.material,ok=true;if(Array.isArray(m))m=m[0];if(!m||m.visible===false||o.isSprite||o.isLine||o.isPoints||o.userData.glow)continue;
    if(m.transparent&&(m.opacity<.5||m.blending===THREE.AdditiveBlending))continue;
    for(var q=o;q;q=q.parent){if(q===root||!q.visible){ok=false;break;}}if(!ok)continue;return hs[i].distance/len;}return 1;}
function pClear(C,L,root){var f=pHit(L,C,root);if(f<.97)return f;var r=pHit(C,L,root);return r<.97?Math.max(0,1-r-.05):1;}
/* three rays, the centre and a hand either side, so a gap between two monitors does not count as a clear view */
var PS=new THREE.Vector3(),PC2=new THREE.Vector3();
function pClear3(C,L,root){PS.set(L.z-C.z,0,C.x-L.x);var n=PS.length()||1;PS.multiplyScalar(.32/n);var f=pClear(C,L,root);if(f<.97)return f;
  PC2.copy(C).add(PS);f=Math.min(f,pClear(PC2,L,root));PC2.copy(C).sub(PS);f=Math.min(f,pClear(PC2,L,root));return f;}
function pView(d,t,dt){var P=d.root.userData.pv||(d.root.userData.pv={off:0,cur:0,fr:1,t:0});d.root.getWorldDirection(PD);var base=Math.atan2(PD.x,PD.z);
  P.t-=dt;if(P.t<=0){P.t=.4;var best=-1,bo=0,bf=0;
    for(var i=0;i<POFF.length;i++){var a=base+POFF[i];pGeo(d,t,Math.sin(a),Math.cos(a),PC,PL);var f=pClear3(PC,PL,d.root);if(f>=.97){best=i;bo=POFF[i];bf=1;break;}if(f>bf){bf=f;bo=POFF[i];}}
    /* boxed in on every side (a crew bay): fall back to the world camera's side, high, as before */
    if(best<0){bo=Math.atan2(cam.position.x-t.x,cam.position.z-t.z)-base;bf=1;}
    if(P.key!==d.root.id){P.cur=bo;P.key=d.root.id;}P.off=bo;P.fr=bf;}
  P.cur+=Math.atan2(Math.sin(P.off-P.cur),Math.cos(P.off-P.cur))*Math.min(1,dt*4);
  var a=base+P.cur;pGeo(d,t,Math.sin(a),Math.cos(a),PC,PL);if(P.fr<.97)PC.lerpVectors(PL,PC,Math.max(.4,P.fr-.06));
  portraitCam.position.copy(PC);portraitCam.lookAt(PL);}
function selChair(k,ease){if(k==="lead")select("lead");else select("chair",k);
  var b=CHC[k].b();if(ease&&b&&b.root){var v=new THREE.Vector3();b.root.getWorldPosition(v);CAM.goal=v;CAM.follow=null;CAM.dist=Math.min(CAM.dist,26);}}
function sentStats(){var o=SUST.findings,c=SUST.cleared;return {open:o.length,crit:o.filter(function(f){return f.sev==="critical";}).length,diag:o.filter(function(f){return f.diag;}).length+c.filter(function(f){return f.diag;}).length,act:o.filter(function(f){return f.diag&&f.diag.verdict!=="no-action";}).length,pend:o.filter(function(f){return !f.diag;}).length};}
function mechStats(){var l=SUST.findings.concat(SUST.cleared).filter(function(f){return f.rem;});return {all:l.length,wait:l.filter(function(f){return f.rem.state==="proposed";}).length,ran:l.filter(function(f){return f.rem.state==="running"||f.rem.state==="done";}).length,queue:SUST.findings.filter(function(f){return f.diag&&f.diag.verdict==="needs-action"&&!f.rem;}).length};}
function chairRestart(k){var o=CHC[k].o(),b=CHC[k].b();if(o.state!=="silent")return;o.state="idle";o.doing="restarted by you · back at its post";if(b&&b.root)floatAt(b.root,"↻ restarted","#5fce9b");paintAll(true);}
function chairReply(u,v){v=v.toLowerCase();var S=sentStats(),M=mechStats();
  if(u===SENT){var f=SUST.findings.filter(function(x){return x.diag;})[0];
    if(/critical|silent|dead|down/.test(v))return S.crit?S.crit+" critical finding"+(S.crit===1?"":"s")+" open. A silent box is a needs-action finding: the mechanic writes the restart, you approve it, the host runs it.":"Nothing critical open. Every awake box ticked on the last pass.";
    if(/why|diagnos|finding|what/.test(v))return f?f.id+" · "+f.kind+" on "+f.subj+": "+f.diag.what+". Verdict: "+f.diag.verdict.replace("-"," ")+".":"No diagnosis yet: the instruments have flagged nothing since the page opened.";
    if(/fix|restart|act|do something/.test(v))return "I don't act. I diagnose each finding in one session and mark it no-action, needs-action or needs-human. The mechanic proposes the remedy; the host runs it.";
    return S.open+" finding"+(S.open===1?"":"s")+" open, "+S.diag+" diagnosed today, "+S.act+" need action. I watch the instruments and never act on what I find.";}
  if(/autonom|ring|approv|policy/.test(v))return "MECHANIC_AUTONOMY is "+pk("MECHANIC_AUTONOMY")+". "+(pk("MECHANIC_AUTONOMY")==="ring1"?"The host runs fixed-list remedies at once.":"Every remedy I write waits in Needs you until you approve it.");
  if(/wait|pending|remed|propos/.test(v)){var w=SUST.findings.filter(function(f){return f.rem&&f.rem.state==="proposed";});return w.length?w.length+" waiting for you: "+w.map(function(f){return f.rem.action+" ("+f.id+")";}).join("; ")+".":"Nothing waits for you. "+M.ran+" remed"+(M.ran===1?"y":"ies")+" ran today.";}
  return "I read only needs-action diagnoses and write one remedy each from the fixed list: hold, restart, restage, drain. "+M.wait+" wait for you, "+M.ran+" ran today. The host runs them; I never do.";}
/* the HUD for the mechanic and the sentinel, built like the planner's */
function chairInfo(){var k=SEL.chair,D=CHC[k],o=D.o(),w=o.state==="working",S=sentStats(),M=mechStats(),bars,chips,role,last;
  if(k==="sentinel"){role='SN-100 · the host\'s sentinel · '+o.agent+' · watches the instruments, diagnoses each finding';
    bars=hbar("open",S.open/6,S.open+" finding"+(S.open===1?"":"s"),S.open?"#f7bd4e":"#5fce9b")+hbar("today",S.diag/Math.max(1,S.open+SUST.cleared.length),S.diag+" diagnosed","#5fd6ff")+hbar("critical",Math.min(1,S.crit/2),S.crit+" critical",S.crit?"#ff5147":"#5fce9b")+hbar("cpu",w?.45:.08,(w?.9:.2).toFixed(1)+" / 2 cpu","#c98bff");
    chips='<span class="chip buff">never acts</span><span class="chip info">one session per finding</span>'+(S.pend?'<span class="chip info">'+S.pend+' to diagnose</span>':'');
    var lf=SUST.findings.filter(function(f){return f.diag;})[0]||SUST.cleared[0];last=lf?"last: "+lf.id+" "+lf.kind+" → "+(lf.diag?lf.diag.verdict:"cleared"):"no diagnosis yet";}
  else{role='the host\'s mechanic · '+o.agent+' · proposes remedies from a fixed list · autonomy '+esc(pk("MECHANIC_AUTONOMY"));
    bars=hbar("written",M.all/5,M.all+" remed"+(M.all===1?"y":"ies"),"#5fd6ff")+hbar("waiting",Math.min(1,M.wait/3),M.wait+" for you",M.wait?"#f7bd4e":"#5fce9b")+hbar("ran",M.ran/Math.max(1,M.all),M.ran+" today","#5fce9b")+hbar("cpu",w?.4:.05,(w?.8:.1).toFixed(1)+" / 2 cpu","#c98bff");
    chips='<span class="chip info">autonomy '+esc(pk("MECHANIC_AUTONOMY"))+'</span><span class="chip buff">the host runs it</span>'+(M.queue?'<span class="chip info">'+M.queue+' to write</span>':'');
    var lr=SUST.findings.concat(SUST.cleared).filter(function(f){return f.rem;})[0];last=lr?"last: "+lr.rem.action+" · "+lr.rem.state:"no remedy yet";}
  if(o.state==="silent")chips='<span class="chip bad">signal lost</span><span class="chip debuff">restart it</span>'+chips;if(BUSY[o.box])chips+='<span class="chip info">answering you</span>';
  var h='<div class="pcol"><div class="pframe"><span class="live">live</span><div id="portrait"></div></div></div>'
    +'<div class="col who" style="flex:0 1 220px"><b style="color:'+D.col+'">'+D.name+'</b><small>'+role+'</small><div>'+pill(o.state)+'</div><div class="doing">'+(w?'<em>▶</em> ':'')+esc(o.state==="asleep"?"asleep · wakes on a finding":o.doing)+'</div></div>'
    +'<div class="col" style="flex:1 1 220px;max-width:380px">'+bars+'</div>'
    +'<div class="col mfx" style="flex:0 1 190px"><div class="fxrow">'+chips+'</div><div class="doing" style="color:var(--muted)">'+spendLine(o)+'</div><div class="doing" style="color:var(--muted)">'+esc(last)+'</div></div>';
  $("selkind").textContent=D.name;$("selname").textContent="host chair";$("info").innerHTML=h;}
function chairCard(){var k=SEL.chair,o=CHC[k].o(),n=needs().length,b=CHC[k].b(),fl=b&&CAM.follow===b,ls,S=sentStats(),M=mechStats();
  var msg={cmd:"tab:msg",key:"m",ic:"✉",label:"Message",cls:"act",why:o.state==="silent"?"the "+k+" is not answering: restart it first":""},ov={cmd:"tab:cov",key:"v",ic:"★",label:"Overview"},
    nd={cmd:"win:needs",key:"n",ic:"!",label:"Needs you"+(n?" "+n:""),cls:n?"act":""},fo={cmd:"followchair",key:"f",ic:"◎",label:fl?"Unfollow":"Follow",cls:"nav"},rs=o.state==="silent"?{cmd:"restartchair",key:"r",ic:"↻",label:"Restart",cls:"act"}:null;
  if(k==="sentinel")ls=[{cmd:"win:sentinel",key:"i",ic:"◉",label:"Findings"+(S.open?" "+S.open:""),cls:S.crit?"act":""},nd,{cmd:"win:policy",key:"p",ic:"⚙",label:"Policy"},{cmd:"win:spend",key:"y",ic:"$",label:"Spend"},null,
    msg,ov,fo,rs,null,null,null,null,null,{cmd:"back",key:"escape",ic:"◀",label:"World",cls:"nav"}];
  else ls=[{cmd:"win:mechanic",key:"e",ic:"⚒",label:"Remedies"+(M.wait?" "+M.wait:""),cls:M.wait?"act":""},nd,{cmd:"win:policy",key:"p",ic:"⚙",label:"Autonomy"},{cmd:"win:spend",key:"y",ic:"$",label:"Spend"},null,
    msg,ov,fo,rs,null,null,null,null,null,{cmd:"back",key:"escape",ic:"◀",label:"World",cls:"nav"}];
  $("card").innerHTML=card(ls);$("cardsub").textContent=k==="sentinel"?"sentinel · SN-100":"mechanic";}
function chairSide(keep){var k=SEL.chair,u=CHC[k].o(),col=CHC[k].col,el=$("side"),h='<div class="panel grow"><div class="tabs">'+[["cov","Overview"],["msg","Message"]].map(function(t){return '<button data-tab="'+t[0]+'" class="'+(TAB===t[0]?"on":"")+'">'+t[1]+'</button>';}).join("")+'</div>';
  if(TAB==="msg"){if(keep&&$("thread")&&$("cin")&&$("thread").dataset.box===u.box){var t0=$("thread");t0.innerHTML=threadHTML(u);t0.scrollTop=t0.scrollHeight;paintComposer(u);return;}
    h+='<div class="thread" id="thread" data-box="'+u.box+'">'+threadHTML(u)+'</div><div class="composer" id="comp"><div class="row"><textarea id="cin" aria-label="message the '+u.box+'"></textarea><button class="send" id="csend">Send</button></div><div class="cnote" id="cnote"></div></div></div>';
    el.innerHTML=h;var th=$("thread");th.scrollTop=th.scrollHeight;paintComposer(u);return;}
  var SC2={critical:"#ff5147",warn:"#f7bd4e",info:"#5fd6ff"};
  h+='<div class="qh" style="margin-top:6px">Now<small>'+SWORD[u.state]+'</small></div><div class="qi'+(u.state==="working"?"":" done")+'"><i>'+(u.state==="working"?"▶":"○")+'</i><span>'+esc(u.doing)+'</span></div>';
  if(k==="sentinel"){var o=SUST.findings;
    h+='<div class="qh" style="margin-top:10px">Diagnoses<small>'+o.length+' open · <a data-cmd="win:sentinel" style="cursor:pointer;color:'+col+'">all findings</a></small></div><div class="scroll">'+(o.map(function(f){var d=f.diag;
      return '<div class="qi"><i style="color:'+(SC2[f.sev]||"#9fb3c8")+'">◉</i><span>'+f.id+' · '+f.kind+' · '+esc(f.subj)+'<small>'+(d?'<b style="color:'+(d.verdict==="no-action"?"#5fce9b":d.verdict==="needs-human"?"#f7bd4e":"#ff8a6a")+'">'+d.verdict.replace("-"," ")+'</b> · '+esc(d.remedy?"recommends "+d.remedy:d.note||d.what):'diagnosing…')+'</small></span><span class="t">'+f.opened+'</span></div>';}).join("")||'<div class="qi done"><i>✓</i><span>no open finding</span></div>')
      +(SUST.cleared.length?'<div class="qh" style="margin-top:10px">Cleared</div>'+SUST.cleared.slice(0,4).map(function(f){return '<div class="qi done"><i>✓</i><span>'+f.id+' · '+f.kind+' · '+esc(f.subj)+'<small>'+(f.why?esc(f.why):"cleared")+'</small></span><span class="t">'+f.closed+'</span></div>';}).join(""):'')+'</div></div>';}
  else{var l=SUST.findings.concat(SUST.cleared).filter(function(f){return f.rem;}),q=SUST.findings.filter(function(f){return f.diag&&f.diag.verdict==="needs-action"&&!f.rem;});
    h+='<div class="qh" style="margin-top:10px">Remedies<small>'+l.length+' · <a data-cmd="win:mechanic" style="cursor:pointer;color:'+col+'">open</a></small></div><div class="scroll">'+(l.map(function(f){var r=f.rem,c=r.state==="proposed"?"#f7bd4e":r.state==="dismissed"?"#6f86a0":"#5fce9b";
      return '<div class="qi'+(r.state==="done"||r.state==="dismissed"?" done":"")+'"><i style="color:'+c+'">⚒</i><span><code>'+esc(r.action)+'</code><small>'+f.id+' · '+f.kind+' · <b style="color:'+c+'">'+r.state+(r.by?" · "+(r.by==="ring1"?"ring1":"by you"):"")+'</b>'+(r.state==="proposed"?' · <a data-wcmd="need:ok:'+f.id+'" style="cursor:pointer;color:#5fce9b">approve</a> · <a data-wcmd="need:no:'+f.id+'" style="cursor:pointer;color:#9fb3c8">dismiss</a>':'')+'</small></span><span class="t">'+r.at+'</span></div>';}).join("")||'<div class="qi done"><i>✓</i><span>no remedies yet</span></div>')
      +'<div class="qh" style="margin-top:10px">To write<small>needs-action diagnoses</small></div>'+(q.map(function(f){return '<div class="qi"><i>◇</i><span>'+f.id+' · '+esc(f.diag.remedy||f.kind)+'</span></div>';}).join("")||'<div class="qi done"><i>✓</i><span>none waits for a remedy</span></div>')+'</div></div>';}
  el.innerHTML=h;}
window.__DBG=(function(){var D={};
D.CHX=function(){var o={};Object.keys(CHC).forEach(function(k){var b=CHC[k].b();if(!b||!b.root)return;var r=new THREE.Vector3(),t=new THREE.Vector3();b.root.getWorldPosition(r);chairTop(b,t);o[k]={root:r.toArray().map(function(x){return +x.toFixed(2);}),top:t.toArray().map(function(x){return +x.toFixed(2);}),decor:!!b.decor,lab:b.lab&&b.lab.className,glow:!!b.glowOn,ring:b.ring&&b.ring.visible,halo:b.halo&&+b.halo.material.opacity.toFixed(2)};});
  o.sel=SEL.kind+(SEL.chair?":"+SEL.chair:"");o.hoverc=HOVERC;o.follow=CAM.follow?Object.keys(CHC).filter(function(k){return CHC[k].b()===CAM.follow;})[0]||"crew":null;return o;};
D.FLOOR=function(x,z){var rc=new THREE.Raycaster(new THREE.Vector3(x,10,z),new THREE.Vector3(0,-1,0));return rc.intersectObject(BRIDGE.group,true).filter(function(h){return h.object.material&&h.object.material.visible!==false&&!h.object.isSkinnedMesh;}).slice(0,4).map(function(h){return [+h.point.y.toFixed(3),h.object.name];});};
D.CHSEL=function(k,e){selChair(k,e);};D.HIT=function(x,y){var p=hit(x,y);return p?p.type+(p.w?":"+p.w:""):null;};D.CHST=function(k,st){var o=CHC[k].o();o.state=st;if(k==="lead")LEADT=900;paintAll(true);};
D.CHBB=function(k){var b=CHC[k].b();if(!b)return null;var bb=new THREE.Box3().setFromObject(b.body),n=0,v=0;b.body.traverse(function(o){if(o.isMesh){n++;if(o.visible)v++;}});return {min:bb.min.toArray().map(function(x){return +x.toFixed(2);}),max:bb.max.toArray().map(function(x){return +x.toFixed(2);}),n:n,v:v,vis:b.root.visible&&b.body.visible,mode:b.mode,clip:b.cur&&(b.cur.getClip?b.cur.getClip().name:b.cur)};};
D.CHHOV=function(k){HOVERC=k||null;};
D.CHSCR=function(k){var b=CHC[k].b();if(!b)return null;chairTop(b,CHV);var v=CHV.clone();v.y-=.5;v.project(cam);return [(v.x+1)/2*innerWidth,(1-v.y)/2*innerHeight];};
D.CHPOD=function(k){var b=CHC[k].b(),P=k==="lead"?BRIDGE.podMark:BRIDGE[k].podMark;b.root.position.set(P[0],b.root.position.y,P[1]);b.path=[];};
D.PV=function(){var d=one()||chairPD();if(!d)return null;var t=new THREE.Vector3();d.root.getWorldPosition(t);d.root.getWorldDirection(PD);var base=Math.atan2(PD.x,PD.z),o={pv:d.root.userData.pv,base:+base.toFixed(2),c:{}};
  POFF.forEach(function(x){var a=base+x;pGeo(d,t,Math.sin(a),Math.cos(a),PC,PL);o.c[x.toFixed(2)]=[+pHit(PL,PC,d.root).toFixed(2),+pHit(PC,PL,d.root).toFixed(2),+pClear3(PC,PL,d.root).toFixed(2)];});return o;};
return D;})();
window.__CHDBG=''')
R('    g.add(k);instMats(k);}', '    g.add(k);instMats(k);BRIDGE.kit=k;}')
R('  chTick(dt);\n  if(!LD)return;', '  chTick(dt);chairTick(dt);\n  if(!LD)return;')

# the planner's label joins the same system (cut its own label code)
a = s.index('  if(!LD||!LD.lab)return;LD.root.getWorldPosition(v);')
b = s.index('LD.say.style.left=x+"px";LD.say.style.top=(y-22)+"px";}}', a) + len('LD.say.style.left=x+"px";LD.say.style.top=(y-22)+"px";}}')
s = s[:a] + '  chairLabels();}' + s[b:]

# ---------------------------------------------------------------- selection
R('  if(kind==="lead"){SEL={kind:"lead",Z:null,ds:[],L:null,st:null};if(TAB!=="msg")TAB="lov";CAM.follow=null;paintAll();return;}',
  '  if(kind==="lead"){SEL={kind:"lead",Z:null,ds:[],L:null,st:null};if(TAB!=="msg")TAB="lov";CAM.follow=null;paintAll();return;}\n'
  '  if(kind==="chair"){SEL={kind:"chair",chair:o,Z:null,ds:[],L:null,st:null};if(TAB!=="msg")TAB="cov";CAM.follow=null;paintAll();return;}')
# the planner droid itself is a chair pick; the bridge floor still opens (and frames) the centre
R('o.userData.pick={type:"lead"};PICK.push(o);', 'o.userData.pick={type:"chair",w:"lead"};PICK.push(o);')
R('if(p&&p.type==="droid")return p;', 'if(p&&(p.type==="droid"||p.type==="chair"))return p;')
R('else if(p.type==="chair")openWin(p.w);else if(p.type==="lead")select("lead");', 'else if(p.type==="chair")selChair(p.w,true);else if(p.type==="lead")openLead();')
R('  else if(p.type==="lead"){select("lead");', '  else if(p.type==="chair"){selChair(p.w);var cb=CHC[p.w].b();if(cb)CAM.follow=cb;CAM.dist=Math.min(CAM.dist,16);paintCard();}\n  else if(p.type==="lead"){select("lead");')
# hover: the glow, the pointer, a tooltip
R('HOVER=p&&p.type==="droid"?p.d:null;', 'HOVER=p&&p.type==="droid"?p.d:null;HOVERC=p&&p.type==="chair"?p.w:null;')
R('p.type==="lead"?"FLAG-1: the planner · click for its state, last decision and proposals":',
  'p.type==="chair"?(p.w==="lead"?"planner · ADMIRAL LD-01 · click to open it":p.w==="mechanic"?"mechanic · click to open its remedies and commands":"sentinel · SN-100 · click to open its findings and commands"):p.type==="lead"?"FLAG-1: the planner · click for its state, last decision and proposals":')

# ---------------------------------------------------------------- the HUD
R('function paintCrumb(){var h=\'<b>dev-server-1</b>\';',
  'function paintCrumb(){var h=\'<b>dev-server-1</b>\';if(SEL.kind==="chair"){$("crumb").innerHTML=h+\' › host › <b class="hl" style="color:\'+CHC[SEL.chair].col+\'">\'+SEL.chair+\'</b> \'+(SEL.chair==="sentinel"?"SN-100 · diagnoses":"remedies");return;}')
R('function paintHint(){var d=one(),h;',
  'function paintHint(){var d=one(),h;if(SEL.kind==="chair"&&$("hint")){var cu=CHC[SEL.chair].o();$("hint").innerHTML=cu.state==="silent"?\'<b>the \'+SEL.chair+\'</b> has no signal · <kbd>R</kbd> restarts it\':SEL.chair==="sentinel"?\'<b>the sentinel</b> · <kbd>I</kbd> findings · <kbd>N</kbd> needs you · <kbd>M</kbd> message · <kbd>F</kbd> follow · <kbd>Esc</kbd> back\':\'<b>the mechanic</b> · <kbd>E</kbd> remedies · <kbd>N</kbd> needs you · <kbd>P</kbd> autonomy · <kbd>M</kbd> message · <kbd>F</kbd> follow · <kbd>Esc</kbd> back\';return;}')
R('function paintInfo(){\n  var el=$("info"),h="",k="",nm="";', 'function paintInfo(){\n  var el=$("info"),h="",k="",nm="";if(SEL.kind==="chair")return chairInfo();')
R('function paintCard(){\n', 'function paintCard(){\n  if(SEL.kind==="chair")return chairCard();\n')
R('function paintSide(keep){\n  var el=$("side"),d=one(),h="";', 'function paintSide(keep){\n  var el=$("side"),d=one(),h="";if(SEL.kind==="chair")return chairSide(keep);')
R('function accent(){var d=one();', 'function accent(){if(SEL.kind==="chair")return CHC[SEL.chair].col;var d=one();')
# the planner's card: the live miniature instead of the star
R('\'<div class="pcol"><div class="pframe" style="display:grid;place-items:center;border-color:rgba(255,176,80,.5)"><span class="live" style="background:#ffb050">planner</span><div class="lcrest" style="width:64px;height:64px;font-size:30px">★</div></div></div>\'',
  '\'<div class="pcol"><div class="pframe"><span class="live">live</span><div id="portrait"></div></div></div>\'')
R('var d=one(),pe=$("portrait");', 'var d=one()||chairPD(),pe=$("portrait");')
a = s.index('    /* from the side the world camera sees it, close in: never from inside a desk */')
b = s.index('    PR.render(scene,portraitCam);', a)
s = s[:a] + '    /* from its front, close in: never from inside a desk */\n    d.root.getWorldPosition(tmp);portraitCam.aspect=w/h;portraitCam.updateProjectionMatrix();pView(d,tmp,dt);\n' + s[b:]

# ---------------------------------------------------------------- commands, messages, keys, hash
R('{cmd:"win:sentinel",key:"i",ic:"◉",label:"Sentinel"', '{cmd:"selchair:sentinel",key:"i",ic:"◉",label:"Sentinel"')
R('{cmd:"win:mechanic",key:"m",ic:"⚒",label:"Mechanic"}', '{cmd:"selchair:mechanic",key:"m",ic:"⚒",label:"Mechanic"}')
R('  if(c2==="restartlead")return leadRestart();\n', '''  if(c2==="restartlead")return leadRestart();
  if(c2.indexOf("selchair:")===0)return selChair(c2.slice(9),true);
  if(c2==="restartchair"&&SEL.kind==="chair")return chairRestart(SEL.chair);
  if(c2==="followchair"&&SEL.kind==="chair"){var fb=CHC[SEL.chair].b();CAM.follow=CAM.follow===fb||!fb?null:fb;if(CAM.follow)CAM.dist=Math.min(CAM.dist,16);return paintCard();}
''')
R('one()?one().u:SEL.kind==="lead"?LEAD:null', 'one()?one().u:chairU()', 2)
R('if((d||SEL.kind==="lead")&&TAB==="msg")', 'if((d||chairKey())&&TAB==="msg")')
R('w.t=u===LEAD?leadReply(v):', 'w.t=u===LEAD?leadReply(v):u===MECH||u===SENT?chairReply(u,v):')
R('"win:mechanic":["Mechanic"', '"selchair:sentinel":["Sentinel","Select the sentinel droid: its diagnoses, findings and commands. The findings window is one key further (I)."],"selchair:mechanic":["Mechanic","Select the mechanic droid: its remedies and their state, and its commands. The remedies window is one key further (E)."],'
  '"tab:cov":["Overview","What it is doing now, and its diagnoses or remedies."],"followchair":["Follow","The camera follows it around its room."],"restartchair":["Restart","Restarts its box. The fix for a silent chair."],"win:mechanic":["Mechanic"')
R('(function(){var m=location.hash.match(/^#(?:lead|planner)', '''function chairHash(){var m=location.hash.match(/^#(mechanic|sentinel)(?:@(\\d+))?$/);if(!m)return false;var k=m[1];
  var iv=setInterval(function(){var b=CHC[k].b();if(!b||!b.root)return;clearInterval(iv);selChair(k);var v=new THREE.Vector3();b.root.getWorldPosition(v);CAM.target.copy(v);CAM.goal=v;CAM.dist=m[2]?+m[2]:18;},300);return true;}
chairHash();
window.addEventListener("hashchange",function(){if(chairHash())return;if(/^#(lead|planner)/.test(location.hash))openLead();});
(function(){var m=location.hash.match(/^#(?:lead|planner)''')
# ---------------------------------------------------------------- fixes after review
# a silent chair does no work until it is restarted
R('if(w){w.t+=dt;SENT.state="working";', 'if(w&&SENT.state!=="silent"){w.t+=dt;SENT.state="working";')
R('if(m){m.t+=dt;MECH.state="working";', 'if(m&&MECH.state!=="silent"){m.t+=dt;MECH.state="working";')
# plurals in the sentinel and mechanic windows
R("""l.filter(function(f){return f.rem.state==="proposed";}).length+'<i> remedies</i>'""", """(function(n){return n+'<i> remed'+(n===1?'y':'ies')+'</i>';})(l.filter(function(f){return f.rem.state==="proposed";}).length)""")
R("""na+'<i> findings</i>'""", """na+'<i> finding'+(na===1?'':'s')+'</i>'""")
# the map: a dot for each chair, like the planner's
R('if(LD&&LD.root){x.beginPath();x.arc(X(LD.root.position.x),Z(LD.root.position.z),2.2,0,7);x.fill();}',
  'if(LD&&LD.root){x.beginPath();x.arc(X(LD.root.position.x),Z(LD.root.position.z),2.2,0,7);x.fill();}\n  ["mechanic","sentinel"].forEach(function(k){var C=CH[k];if(!C)return;C.root.getWorldPosition(v);x.fillStyle=CHC[k].col;x.beginPath();x.arc(X(v.x),Z(v.z),2.2,0,7);x.fill();});')
open("index.html", "w").write(s)
print("stage17 ok")
