# stage 10: the lead is selectable like any member. Click it (or the World bar's Lead): a brass ring, its card, its side panel
# (overview, message) and its commands: Plans, Proposals, Decisions, Escalations, Digest, Message, Follow. Each opens its own window.
# Its cigar goes out while it sleeps.
s = open("index.html").read()
def R(a, b, n=1):
    global s
    c = s.count(a)
    assert c == n, (c, a[:90])
    s = s.replace(a, b)

# ---------- what the lead keeps: plans (epics across repos), decisions, escalations it routed, the weekly digest
R('var POLICY={file:', r'''LEAD.plans=[
  {n:41,title:"Ship box 0.11",state:"in progress",why:"crew and site both pin box; the nested-stack warning (box#88) blocks the release",blockedBy:"heavy-duty/box#88",updated:"2h ago",
   children:[["box",88,"in review"],["crew",940,"done"],["site",1214,"in progress"],["ceremony",73,"ready"]]},
  {n:52,title:"Messages drill across the fleets",state:"proposed",why:"the drill rows exist in crew; site and box need the same entry point",updated:"yesterday",
   children:[["crew",942,"ready"],["box",90,"in review"],["site",1216,"new"]]},
  {n:57,title:"December release order",state:"in progress",why:"box before crew (crew pins box 0.11), site's G4 window after both",updated:"Mon",
   children:[["box",88,"in review"],["crew",936,"ready"],["site",1209,"in progress"]]}];
LEAD.decisions=[
  {n:58,kind:"priority",what:"moved crew#940 p2 → p1: it blocks site#1214",when:"today 09:12"},
  {n:56,kind:"route",what:"routed site#1211 to crew: the filter needs a crew API; lead label + a comment",when:"yesterday 17:40"},
  {n:54,kind:"release",what:"release order for December: box 0.11, then crew rc30, then site G4",when:"Mon 08:05"},
  {n:51,kind:"digest",what:"weekly digest posted: 23 merged, 4 blocked, 2 proposals waiting",when:"Mon 06:00"},
  {n:49,kind:"plan",what:"opened plan log#41 (ship box 0.11) with 4 children across 4 repos",when:"Fri 11:20"}];
LEAD.escalations=[
  {ref:"site#1214",from:"site-triage",what:"blocked by heavy-duty/crew#940 (cross-repo)",state:"routed",to:"crew · lead label + comment"},
  {ref:"box#91",from:"box-triage",what:"needs a release decision before 0.11",state:"open",to:"the lead decides on its next wake"},
  {ref:"ceremony#75",from:"ceremony-triage",what:"work for site: changelog guard in site's CI",state:"routed",to:"site · lead label + comment"}];
LEAD.digest={week:"week of 30 Nov",lines:[["merged",23],["opened",31],["blocked",4],["escalations routed",6],["proposals waiting",2]],notes:["box 0.11 is the critical path: box#88 is in review","site's G4 window closes Friday: site#1209 should move up (log#63 proposes it)","crew's drill rows are ready to copy to site and box (plan log#52)"]};
''' + 'var POLICY={file:')

# ---------- selection
R('function select(kind,o,add,opt){\n  opt=opt||{};', 'function select(kind,o,add,opt){\n  opt=opt||{};\n  if(kind==="lead"){SEL={kind:"lead",Z:null,ds:[],L:null,st:null};if(TAB!=="msg")TAB="lov";CAM.follow=null;paintAll();return;}')
R('function paintCard(){\n', '''function paintCard(){
  if(SEL.kind==="lead"){var open=LEAD.proposals.filter(function(p){return !p.approved;}).length,ls=[{cmd:"win:plans",key:"a",ic:"◈",label:"Plans"},{cmd:"win:proposals",key:"o",ic:"✎",label:"Proposals"+(open?" "+open:""),cls:open?"act":""},{cmd:"win:decisions",key:"d",ic:"⚖",label:"Decisions"},{cmd:"win:escalations",key:"e",ic:"⚑",label:"Escalate"},{cmd:"win:digest",key:"g",ic:"☰",label:"Digest"},
      {cmd:"tab:msg",key:"m",ic:"✉",label:"Message",cls:"act"},{cmd:"tab:lov",key:"v",ic:"★",label:"Overview"},{cmd:"win:policy",key:"p",ic:"⚙",label:"Autonomy"},{cmd:"followlead",key:"f",ic:"◎",label:CAM.follow===LD?"Unfollow":"Follow",cls:"nav"},null,
      null,null,null,null,{cmd:"back",key:"escape",ic:"◀",label:"World",cls:"nav"}];
    $("card").innerHTML=card(ls);$("cardsub").textContent="lead · ADMIRAL LD-01";return;}
''')
R('function paintSide(keep){\n  var el=$("side"),d=one(),h="";', '''function paintSide(keep){
  var el=$("side"),d=one(),h="";
  if(SEL.kind==="lead"){var u=LEAD;h='<div class="panel grow"><div class="tabs">'+[["lov","Overview"],["msg","Message"]].map(function(t){return '<button data-tab="'+t[0]+'" class="'+(TAB===t[0]?"on":"")+'">'+t[1]+'</button>';}).join("")+'</div>';
    if(TAB==="msg"){if(keep&&$("thread")&&$("cin")&&$("thread").dataset.box===u.box){var t0=$("thread");t0.innerHTML=threadHTML(u);t0.scrollTop=t0.scrollHeight;paintComposer(u);return;}
      h+='<div class="thread" id="thread" data-box="lead">'+threadHTML(u)+'</div><div class="composer" id="comp"><div class="row"><textarea id="cin" aria-label="message the lead"></textarea><button class="send" id="csend">Send</button></div><div class="cnote" id="cnote"></div></div></div>';
      el.innerHTML=h;var th=$("thread");th.scrollTop=th.scrollHeight;paintComposer(u);return;}
    var open=LEAD.proposals.filter(function(p){return !p.approved;});
    h+='<div class="qh" style="margin-top:6px">Now<small>'+SWORD[LEAD.state]+'</small></div><div class="qi'+(LEAD.state==="working"?"":" done")+'"><i>'+(LEAD.state==="working"?"▶":"○")+'</i><span>'+esc(LEAD.state==="asleep"?"offline at attention · wakes on an escalation, a log entry, plan#daily or a Message":LEAD.doing)+'</span></div>'
      +'<div class="qh" style="margin-top:10px">Waiting for you<small>'+open.length+' proposal'+(open.length===1?"":"s")+'</small></div>'+(open.map(function(p){return '<div class="qi"><i style="color:#ffb050">✎</i><span>log#'+p.n+' · '+esc(p.what)+'<small><a data-cmd="win:proposals" style="color:#ffb050;cursor:pointer">review and approve</a></small></span></div>';}).join("")||'<div class="qi done"><i>✓</i><span>nothing waits for your approval</span></div>')
      +'<div class="qh" style="margin-top:10px">Plans<small>'+LEAD.plans.length+' across the fleets</small></div>'+LEAD.plans.map(function(p){var dn=p.children.filter(function(c){return c[2]==="done";}).length;return '<div class="qi"><i>◈</i><span>log#'+p.n+' · '+esc(p.title)+'<small>'+p.state+' · '+dn+'/'+p.children.length+' children done</small></span></div>';}).join("")
      +'<div class="qh" style="margin-top:10px">Last decisions</div><div class="scroll">'+LEAD.decisions.slice(0,4).map(function(x){return '<div class="qi done"><i>⚖</i><span>log#'+x.n+' · '+esc(x.what)+'</span><span class="t">'+esc(x.when.split(" ")[0])+'</span></div>';}).join("")+'</div></div>';
    el.innerHTML=h;return;}''')
R('function paintInfo(){\n  var el=$("info"),h="",k="",nm="";', '''function paintInfo(){
  var el=$("info"),h="",k="",nm="";
  if(SEL.kind==="lead"){var open=LEAD.proposals.filter(function(p){return !p.approved;}).length,w=LEAD.state==="working";
    h='<div class="pcol"><div class="pframe" style="display:grid;place-items:center;border-color:rgba(255,176,80,.5)"><span class="live" style="background:#ffb050">lead</span><div class="lcrest" style="width:64px;height:64px;font-size:30px">★</div></div></div>'
      +'<div class="col who" style="flex:0 1 220px"><b style="color:#ffb050">lead</b><small>ADMIRAL LD-01 · the host\\'s one lead · fleet lead · autonomy '+esc(pk("LEAD_AUTONOMY"))+'</small><div>'+pill(LEAD.state)+'</div><div class="doing">'+(w?'<em>▶</em> ':'')+esc(LEAD.state==="asleep"?"asleep at attention":LEAD.doing)+'</div></div>'
      +'<div class="col" style="flex:1 1 220px;max-width:380px">'+hbar("cpu",w?.5:.08,(w?1:.2).toFixed(1)+" / 2 cpu","#5fd6ff")+hbar("mem",LEAD.state==="asleep"?.1:.45,"1.8 / 4 G","#5fce9b")+hbar("plans",LEAD.plans.length/5,LEAD.plans.length+" open","#ffb050")+hbar("waiting",open/3,open+" proposals",open?"#f7bd4e":"#5fce9b")+'</div>'
      +'<div class="col mfx" style="flex:0 1 190px"><div class="fxrow"><span class="chip buff">always admitted</span><span class="chip buff">never stopped</span><span class="chip info">plans at '+esc(pk("LEAD_PLAN_HOUR"))+':00</span>'+(BUSY.lead?'<span class="chip info">answering you</span>':'')+'</div><div class="doing" style="color:var(--muted)">last: '+esc(LEAD.lastDecision)+'</div></div>';
    $("selkind").textContent="lead";$("selname").textContent="fleet command";el.innerHTML=h;return;}''')
R('function paintCrumb(){var h=\'<b>dev-server-1</b>\';', 'function paintCrumb(){var h=\'<b>dev-server-1</b>\';if(SEL.kind==="lead"){$("crumb").innerHTML=h+\' › <b class="hl" style="color:#ffb050">lead</b> fleet command\';return;}')
R('function paintHint(){var d=one(),h;', 'function paintHint(){var d=one(),h;if(SEL.kind==="lead"){$("hint")&&($("hint").innerHTML=\'<b>the lead</b> · <kbd>A</kbd> plans · <kbd>O</kbd> proposals · <kbd>M</kbd> message · <kbd>F</kbd> follow · <kbd>Esc</kbd> back\');if($("hint"))return;}')
# clicking it selects it; double-click follows it; the World bar's Lead selects it too
R('function openLead(){openWin("lead");}', 'function openLead(){select("lead");if(LD){CAM.follow=LD;}CAM.dist=Math.min(CAM.dist,22);paintCard();}')
R('else if(p.type==="lot")select("lot",p.L);else if(p.type==="lead")openLead();', 'else if(p.type==="lot")select("lot",p.L);else if(p.type==="lead")select("lead");')
R('  else if(p.type==="zone")focusZone(p.Z);});', '  else if(p.type==="zone")focusZone(p.Z);\n  else if(p.type==="lead"){select("lead");if(LD)CAM.follow=LD;CAM.dist=Math.min(CAM.dist,16);}});')
R('{cmd:"win:lead",key:"l",ic:"★",label:"Lead"},', '{cmd:"sellead",key:"l",ic:"★",label:"Lead"},')
R('  if(c2.indexOf("win:")===0){', '  if(c2==="sellead")return openLead();\n  if(c2==="followlead"){CAM.follow=CAM.follow===LD?null:LD;if(CAM.follow)CAM.dist=Math.min(CAM.dist,16);return paintCard();}\n  if(c2.indexOf("win:")===0){')
R('"win:lead":["Lead","The host\'s one lead: what it does, what waits for your approval."],', '''"win:lead":["Lead","The host's one lead: what it does, what waits for your approval."],"sellead":["Lead","Select the host's one lead: its plans, proposals, decisions."],"win:plans":["Plans","Its cross-repo plans in heavy-duty/log and their children in every repo."],"win:proposals":["Proposals","What it wants to do past one step. Approve adds the approved label."],"win:decisions":["Decisions","Every decision it recorded (label decision), newest first."],"win:escalations":["Escalations","What triage sent it (lead label) and where it routed each."],"win:digest":["Digest","Its Monday digest of the whole host."],"tab:lov":["Overview","What it is doing, what waits for you, its plans."],"followlead":["Follow","The camera follows it around the bridge."],''')
# back from the lead goes to the world (the default branch already does)
# messages: the composer and Enter go to the lead when it is selected; a Message wakes it
R('if(t.id==="csend")return send(one()&&one().u,$("cin"));', 'if(t.id==="csend")return send(one()?one().u:SEL.kind==="lead"?LEAD:null,$("cin"));')
R('send(one()&&one().u,e.target);', 'send(one()?one().u:SEL.kind==="lead"?LEAD:null,e.target);')
R('var l=MSGS[u.box]=MSGS[u.box]||[];l.push({me:true,t:v});', 'if(u===LEAD&&LEAD.state!=="working"){LEAD.state="working";LEAD.doing="woke on a Message from you";LEADT=40;}var l=MSGS[u.box]=MSGS[u.box]||[];l.push({me:true,t:v});')
R('setTimeout(function(){w.wait=false;w.t=u.state==="working"?', 'setTimeout(function(){w.wait=false;w.t=u===LEAD?leadReply(v):u.state==="working"?')
R('/* ---------------- host windows ---------------- */', r'''function leadReply(v){v=v.toLowerCase();
  if(/releas|order|ship/.test(v))return "Release order stands: box 0.11 first (crew pins it), then crew rc30, then site's G4. I don't cut releases; I recorded the order in log#54.";
  if(/priorit|p0|p1|urgent|move/.test(v))return "I can move one step myself. Anything bigger becomes a proposal for you: log#63 already asks to move site#1209 p3 → p1.";
  if(/plan|epic/.test(v))return "Three plans open: log#41 (ship box 0.11, 1 of 4 children done), log#52 (messages drill, proposed), log#57 (December release order).";
  return "Noted. I'll fold it into today's plan and record anything I decide in heavy-duty/log. Nothing here needs a box started or stopped, which I never do.";}
/* ---------------- host windows ---------------- */''')

# ---------- the lead's windows
R('var WDEF={sched:{t:"Scheduler",ic:"◷",w:780},policy:{t:"Policy",ic:"⚙",w:860},lead:{t:"The lead",ic:"★",w:580,c:"#ffb050"}};',
  'var WDEF={sched:{t:"Scheduler",ic:"◷",w:780},policy:{t:"Policy",ic:"⚙",w:860},lead:{t:"The lead",ic:"★",w:580,c:"#ffb050"},plans:{t:"Plans",ic:"◈",w:720,c:"#ffb050"},proposals:{t:"Proposals",ic:"✎",w:620,c:"#ffb050"},decisions:{t:"Decisions",ic:"⚖",w:620,c:"#ffb050"},escalations:{t:"Escalations",ic:"⚑",w:640,c:"#ffb050"},digest:{t:"Monday digest",ic:"☰",w:560,c:"#ffb050"}};')
R('var r=id==="sched"?winSched():id==="policy"?winPolicy():winLead(),', 'var r=({sched:winSched,policy:winPolicy,lead:winLead,plans:winPlans,proposals:winProposals,decisions:winDecisions,escalations:winEscalations,digest:winDigest}[id])(),')
R('/* drag a window by its header */', r'''var CST={"done":"#5fce9b","in review":"#5fd6ff","in progress":"#f7bd4e","ready":"#c98bff","new":"#6f86a0","proposed":"#ffb050"};
function stchip(t){var c=CST[t]||"#6f86a0";return '<span class="fchip" style="--fc:'+c+'">'+esc(t)+'</span>';}
function winPlans(){var h=LEAD.plans.map(function(p){var dn=p.children.filter(function(c){return c[2]==="done";}).length;
  return '<div class="plan"><div class="planh"><b>log#'+p.n+'</b><span>'+esc(p.title)+'</span>'+stchip(p.state)+'<small>'+esc(p.updated)+'</small></div><div class="qwhy">'+esc(p.why)+'</div>'
    +(p.blockedBy?'<div class="qreason">blocked by '+esc(p.blockedBy)+'</div>':'')
    +'<i class="meter" style="margin:8px 0 6px"><span style="width:'+Math.round(dn/p.children.length*100)+'%;background:#5fce9b"></span></i>'
    +'<div class="kids">'+p.children.map(function(c){return '<div class="kid">'+fchip(c[0])+'<code>'+c[0]+'#'+c[1]+'</code>'+stchip(c[2])+'</div>';}).join("")+'</div></div>';}).join("");
  return {sub:'heavy-duty/log · cross-repo plans · children linked "Blocked by" across repos',body:h};}
function winProposals(){var open=LEAD.proposals.filter(function(p){return !p.approved;}).length;
  var h='<div class="tiles" style="grid-template-columns:repeat(3,1fr)">'+tileH("Waiting",open+'<i> for you</i>',"Approve adds the approved label",null)+tileH("Autonomy",esc(pk("LEAD_AUTONOMY")),"one step itself, bigger moves come here",null)+tileH("Next wake",LEAD.state==="working"?"now":esc(pk("LEAD_PLAN_HOUR"))+':00',"approved ones run then",null)+'</div>'
    +LEAD.proposals.map(function(p,i){return '<div class="prop'+(p.approved?' ok':'')+'"><span><b>log#'+p.n+'</b>'+esc(p.what)+'</span>'+(p.approved?'<em>✓ approved · runs on its next wake</em>':'<button class="wbtn primary" data-wcmd="approve:'+i+'">Approve</button>')+'</div>';}).join("");
  return {sub:'heavy-duty/log · label proposal',body:h};}
var DKIND={priority:"⇅",route:"↪",release:"⛴",digest:"☰",plan:"◈"};
function winDecisions(){return {sub:'heavy-duty/log · label decision · newest first',body:'<ol class="dlist">'+LEAD.decisions.map(function(x){return '<li><span class="dk">'+(DKIND[x.kind]||"·")+'</span><div><b>log#'+x.n+'</b> <span class="ccls">'+x.kind+'</span><div class="qwhy">'+esc(x.what)+'</div></div><small>'+esc(x.when)+'</small></li>';}).join("")+'</ol>'};}
function winEscalations(){return {sub:'triage sends cross-repo work with the lead label · the lead routes it',body:LEAD.escalations.map(function(x){var f=x.ref.split("#")[0];
  return '<div class="qrow '+(x.state==="open"?"held":"admitted")+'"><span class="qpos">⚑</span><div><div class="qtop"><b>'+esc(x.ref)+'</b>'+fchip(f)+'<small style="color:#6f86a0">from '+esc(x.from)+'</small></div><div class="qwhy">'+esc(x.what)+'</div><div class="qreason">→ '+esc(x.to)+'</div></div><div class="qside"><span class="dec '+(x.state==="open"?"held":"admitted")+'">'+x.state+'</span></div></div>';}).join("")};}
function winDigest(){var d=LEAD.digest;return {sub:'posted every Monday at '+esc(pk("LEAD_PLAN_HOUR"))+':00 · '+d.week,body:'<div class="tiles" style="grid-template-columns:repeat(5,1fr)">'+d.lines.map(function(l){return tileH(l[0],String(l[1]),"",null);}).join("")+'</div><div><h4>Notes</h4><ol class="tl">'+d.notes.map(function(n){return '<li>'+esc(n)+'</li>';}).join("")+'</ol></div>'};}
/* drag a window by its header */''')
R('/* ---------- help overlay ---------- */', '''.plan{border:1px solid #1c2b3f;border-radius:8px;padding:10px 12px;background:#08111d}.plan+.plan{margin-top:8px}
.planh{display:flex;align-items:center;gap:8px}.planh b{font:600 11px var(--mono);color:#ffb050}.planh>span:nth-of-type(1){font:600 13px var(--body);flex:1}.planh small{font:10px var(--mono);color:#6f86a0}
.kids{display:flex;flex-wrap:wrap;gap:6px}.kid{display:flex;align-items:center;gap:6px;border:1px solid #1c2b3f;border-radius:6px;padding:3px 7px;background:#0b1624}.kid code{font:11px var(--mono);color:var(--ink)}
.dlist{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:6px}.dlist li{display:grid;grid-template-columns:28px 1fr auto;gap:10px;align-items:start;padding:8px 10px;border:1px solid #1c2b3f;border-radius:8px;background:#08111d}
.dlist .dk{width:26px;height:26px;border-radius:50%;display:grid;place-items:center;background:rgba(255,176,80,.12);color:#ffb050}.dlist b{font:600 11px var(--mono);color:#ffb050}.dlist small{font:10px var(--mono);color:#6f86a0;white-space:nowrap}
/* ---------- help overlay ---------- */''')

# ---------- in the world: the selection ring, the label, the sleeping cigar
R('    h.rotation.x=-Math.PI/2;h.position.y=.215;h.renderOrder=2;root.add(h);LD.halo=h;',
  '    h.rotation.x=-Math.PI/2;h.position.y=.215;h.renderOrder=2;root.add(h);LD.halo=h;\n    LD.ring=new THREE.Mesh(new THREE.RingGeometry(.62,.74,40),new THREE.MeshBasicMaterial({color:0xf7bd4e,transparent:true,opacity:.95,depthWrite:false}));LD.ring.rotation.x=-Math.PI/2;LD.ring.position.y=.23;LD.ring.visible=false;root.add(LD.ring);')
R('  if(!LD)return;LD.t+=dt;ldPlan();', '  if(!LD)return;LD.t+=dt;ldPlan();LD.ring.visible=SEL.kind==="lead";if(LD.lab)LD.lab.classList.toggle("sel",SEL.kind==="lead");')
R("LD.lab.style.display=vis&&(near||HOVERZ===\"lead\")?\"block\":\"none\";", "LD.lab.style.display=vis&&(near||HOVERZ===\"lead\"||SEL.kind===\"lead\")?\"block\":\"none\";")
# asleep: the cigar is out, no smoke, no ember
R('LD.sacc=(LD.sacc||0)+dt*(asleep?1.3:4.5);', 'LD.sacc=(LD.sacc||0)+dt*(asleep?0:4.5);')
R('LD.ember.forEach(function(e){e[0].emissiveIntensity=e[1]*Math.max(.15,fl)*2;});', 'LD.ek=(LD.ek==null?1:LD.ek)+((asleep?0:1)-(LD.ek==null?1:LD.ek))*Math.min(1,dt*1.5);LD.ember.forEach(function(e){e[0].emissiveIntensity=e[1]*Math.max(.15,fl)*2*LD.ek;});')
R('window.__LDDBG=', 'window.__CAMDBG=function(){var v=new THREE.Vector3();LD.root.getWorldPosition(v);return [v.x,v.z,CAM.target.x,CAM.target.z,CAM.dist,!!CAM.follow,CAM.follow===LD];};window.__LDDBG=')
R('var d=one();if(d&&TAB==="msg")paintSide(true);return;}', 'var d=one();if((d||SEL.kind==="lead")&&TAB==="msg")paintSide(true);return;}')
open("index.html", "w").write(s)
print("stage10 ok")
