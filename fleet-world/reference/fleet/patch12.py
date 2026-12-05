# stage 12: the crew roles brief (crew#940). Three host chairs (planner, sentinel, mechanic) in the reserved "host" fleet;
# instruments flag findings -> the sentinel diagnoses -> the mechanic proposes a remedy -> you approve in Needs you -> the host runs it.
# Spend on the floor (Host -> Spend, a member's card, a fleet's plate). New policy keys. The escalation label is cross-repo.
import re
s = open("index.html").read()
def R(a, b, n=1):
    global s
    c = s.count(a)
    assert c == n, (c, a[:110])
    s = s.replace(a, b)

# ---------------- the chairs
R('var BOXMEM={builder:8,reviewer:4,triage:4,planner:4},BOXCPU={builder:4,reviewer:2,triage:2,planner:2};',
  'var BOXMEM={builder:8,reviewer:4,triage:4,planner:4,sentinel:4,mechanic:2},BOXCPU={builder:4,reviewer:2,triage:2,planner:2,sentinel:2,mechanic:1};')
R('fleet:"planner",since', 'fleet:"host",since')
R('var POLICY={file:', '''var SENT={box:"sentinel",agent:"claude",role:"sentinel",state:"idle",doing:"watching: no open finding waits for a diagnosis",q:[],ab:0,fleet:"host",since:-400};
var MECH={box:"mechanic",agent:"codex",role:"mechanic",state:"idle",doing:"no needs-action diagnosis waits",q:[],ab:0,fleet:"host",since:-400};
var CHAIRS=[LEAD,SENT,MECH];function chair(u){return CHAIRS.indexOf(u)>=0;}
var POLICY={file:''')
R('function fleetOf(u){if(u===LEAD)return "planner";', 'function fleetOf(u){if(chair(u))return "host";')
R('function allMembers(){var a=[LEAD];', 'function allMembers(){var a=CHAIRS.slice();')
R('function keptFor(u){if(u===LEAD)return {cls:1,pri:0,why:"planner"};', 'function keptFor(u){if(chair(u))return {cls:1,pri:0,why:"host chair · "+u.role};')
R('var order=["planner"]', 'var order=["host"]')
R('function fleetColor(f){if(f==="planner")return "#ffb050";', 'function fleetColor(f){if(f==="host")return "#ffb050";')
s = s.replace('a.fleet==="planner"', 'a.fleet==="host"').replace('o===LEAD||', 'chair(o)||')
s = s.replace("the planner: always admitted, never stopp", "a host chair: always admitted, never stopp")
s = s.replace('"the planner\'s always among them"', '"the three host chairs are always among them"')

# ---------------- policy keys from the brief
R('{key:"TRUSTED_MINTERS",value:"none",def:"none",source:"default",hint:"logins every triage treats as its own"}]};',
  '{key:"TRUSTED_MINTERS",value:"none",def:"none",source:"default",hint:"logins every triage treats as its own"},\n'
  '  {key:"MECHANIC_AUTONOMY",value:"propose",def:"propose",source:"default",hint:"propose, or ring1: the host runs fixed-list remedies without approval"},\n'
  '  {key:"FLEET_DAILY_TOKENS",value:"off",def:"off",source:"default",hint:"off, or fleet=tokens … a daily token cap per fleet"}]};')
R('  return "unknown key";}', '''  if(k==="MECHANIC_AUTONOMY")return v==="propose"||v==="ring1"?"":"propose or ring1";
  if(k==="FLEET_DAILY_TOKENS")return v==="off"||/^([a-z0-9-]+=\\d+(\\.\\d+)?[kM]?)(\\s+[a-z0-9-]+=\\d+(\\.\\d+)?[kM]?)*$/.test(v)?"":"off, or fleet=tokens pairs, e.g. crew=40M site=20M";
  return "unknown key";}''')
R('["Triage","Whose issues every triage treats as its own",["TRUSTED_MINTERS"]]];',
  '["Triage","Whose issues every triage treats as its own",["TRUSTED_MINTERS"]],["Sustainment","Whether the host runs the mechanic\'s remedies without asking",["MECHANIC_AUTONOMY"]],["Spend","A daily token cap per fleet",["FLEET_DAILY_TOKENS"]]];')

# ---------------- the escalation label is cross-repo
s = s.replace("planner label", "cross-repo label")
R('escalations:{t:"Escalations",', 'escalations:{t:"Cross-repo",')
R('ic:"⚑",label:"Escalate"}', 'ic:"⚑",label:"Cross-repo"}')
R('"win:escalations":["Escalations",', '"win:escalations":["Cross-repo",')

# ---------------- sustainment: findings, diagnoses, remedies
R('/* ---------------- host windows ---------------- */', r'''/* ---------------- sustainment: instruments flag, the sentinel diagnoses, the mechanic proposes, the host runs what you approve ---------------- */
var FK={"limited":"an account hit its usage limit","budget-spent":"a lane spent its session budget","dying-at-launch":"sessions dying within seconds","silent":"an awake box stopped ticking","held-long":"held for about two hours","unreachable":"a box hasn't answered for 30 min","board-unreadable":"a repo's board can't be read","over-budget":"the host is over its memory budget","spend-spike":"far above its 7-day median","account-near-limit":"near the volume it last hit its limit at"};
var SUST={n:100,findings:[],cleared:[]};
function finding(o){o.id="F-"+(++SUST.n);o.opened=o.opened||new Date().toTimeString().slice(0,5);o.state="open";o.diag=o.diag||null;o.t=0;SUST.findings.unshift(o);return o;}
function diagFor(f){var k=f.kind,b=f.subj;
  if(k==="silent")return {what:b+" stopped ticking: its last session ended and no tick came after it",checked:["the box answers a ping","its engine process is not running","disk 46% free · memory fits","its login is valid"],ruled:["a usage limit (not limited)","the host's memory budget"],verdict:"needs-action",remedy:"restart "+b};
  if(k==="limited")return {what:"claude-max-b hit its weekly usage limit; lane claude resets at 13:00",checked:["the reset time in the limit reply","no other lane on the account"],ruled:["a bad login"],verdict:"no-action",note:"limited until 13:00, nothing to do"};
  if(k==="spend-spike")return {what:"box-codex used 3.4× its 7-day median: one long session on the box#88 refactor",checked:["one session, 2 h 10 m","diff size 2.1k lines"],ruled:["a retry loop","dying sessions"],verdict:"no-action",note:"one big refactor, expected"};
  if(k==="held-long")return {what:"site-builder-2 has waited about two hours: site sits over its share while crew weighs 2:1",checked:["its place in line (2nd)","HOST_SHARES crew=2 site=1","memory awake 74 of 77 GiB"],ruled:["a stuck box","a limit"],verdict:"needs-human",note:"raise site's share in Policy, or let it wait for crew's next idle stop"};
  if(k==="account-near-limit")return {what:"codex-pro-1 is at 88% of the volume it last hit its limit at (Tue 14:20)",checked:["rolling-week tokens 36.3M of 41.2M","box-codex holds the account's lane"],ruled:["a spend spike elsewhere"],verdict:"needs-action",remedy:"hold box-codex codex until Mon 09:00"};
  return {what:FK[k],checked:[],ruled:[],verdict:"no-action",note:"nothing to do"};}
function seedSust(){
  finding({kind:"limited",sev:"warn",subj:"claude-max-b",fleet:"host",ev:"lane claude · resets 13:00",opened:"09:40"}).diag=diagFor({kind:"limited"});
  finding({kind:"spend-spike",sev:"warn",subj:"box-codex",fleet:"box",ev:"3.4× its 7-day median of 4.1M tokens",opened:"10:05"}).diag=diagFor({kind:"spend-spike"});
  finding({kind:"held-long",sev:"warn",subj:"site-builder-2",fleet:"site",ev:"held 1 h 58 m · 2nd in line",opened:"10:51"}).diag=diagFor({kind:"held-long"});
  var f=finding({kind:"account-near-limit",sev:"warn",subj:"codex-pro-1",fleet:"box",ev:"36.3M of 41.2M tokens this week",opened:"11:12"});f.diag=diagFor(f);f.rem={action:f.diag.remedy,state:"proposed",at:"11:14"};}
seedSust();
function openSilent(d){var f=finding({kind:"silent",sev:"critical",subj:d.u.box,fleet:d.Z.id,ev:"awake, no tick for 6 min · last session ended "+new Date().toTimeString().slice(0,5)});f.d=d;
  toast("sentinel · silent opened · "+d.u.box,"bad");log(d.Z,"sentinel","finding opened: "+d.u.box+" is silent");return f;}
function clearFinding(f,why){f.state="cleared";f.closed=new Date().toTimeString().slice(0,5);f.why=why;SUST.findings.splice(SUST.findings.indexOf(f),1);SUST.cleared.unshift(f);SUST.cleared.length=Math.min(SUST.cleared.length,8);
  toast("sentinel · "+f.kind+" cleared · "+f.subj,"ok");if(f.d)log(f.d.Z,"sentinel","finding cleared: "+f.subj+(why?" · "+why:""));}
function runRemedy(f,by){var r=f.rem,a=r.action.split(" ");r.state="running";r.by=by;
  toast("host runs: "+r.action+(by==="ring1"?" · ring1, no approval needed":""),"warn");
  if(a[0]==="restart"){var d=DROIDS.filter(function(x){return x.u.box===a[1];})[0];if(d){d.u.state="asleep";setTimeout(function(){d.u.state="idle";spawnFx(d.Z,d.root.position.clone());log(d.Z,d.u.box,"restarted by the host · remedy "+f.id);r.state="done";done("alert");paintAll(true);},2600);}else r.state="done";}
  else setTimeout(function(){r.state="done";clearFinding(f,"remedy ran: "+r.action);paintAll(true);},2200);
  paintAll(true);}
function sustTick(dt){
  /* the instruments: every tick, open a finding for each awake box that stopped ticking; clear it when it ticks again */
  DROIDS.forEach(function(d){var f=SUST.findings.filter(function(x){return x.kind==="silent"&&x.subj===d.u.box;})[0];
    if(d.u.state==="silent"&&!f)openSilent(d);else if(f&&d.u.state!=="silent"&&d.u.state!=="asleep")clearFinding(f,"ticking again");});
  /* the sentinel: one diagnosis per finding, a session each */
  var w=SUST.findings.filter(function(f){return !f.diag;})[0];
  if(w){w.t+=dt;SENT.state="working";SENT.doing="diagnosing "+w.id+" · "+w.kind+" · "+w.subj;if(w.t>6){w.diag=diagFor(w);w.t=0;SENT.state="idle";SENT.doing="last: "+w.id+" → "+w.diag.verdict;paintAll(true);}}
  /* the mechanic: reads only needs-action diagnoses; one remedy each, as a proposal (critical findings wake it) */
  var m=SUST.findings.filter(function(f){return f.diag&&f.diag.verdict==="needs-action"&&!f.rem;})[0];
  if(m){m.t+=dt;MECH.state="working";MECH.doing="remedy for "+m.id+" · "+m.subj;if(m.t>5){m.rem={action:m.diag.remedy,state:"proposed",at:new Date().toTimeString().slice(0,5)};MECH.state="idle";MECH.doing="last: proposed "+m.rem.action;
    if(pk("MECHANIC_AUTONOMY")==="ring1")runRemedy(m,"ring1");else toast("mechanic proposes: "+m.rem.action+" · Needs you","warn");paintAll(true);}}}
/* Needs you: planner proposals, mechanic remedies awaiting approval, sentinel diagnoses that need a human */
var NDISMISS={};
function needs(){var l=[];
  LEAD.proposals.forEach(function(p,i){if(!p.approved&&!NDISMISS["p"+p.n])l.push({id:"p"+p.n,src:"planner",ask:p.what,ref:"log#"+p.n,act:"approve"});});
  SUST.findings.forEach(function(f){if(f.rem&&f.rem.state==="proposed"&&!NDISMISS[f.id])l.push({id:f.id,src:"mechanic",ask:f.rem.action,ref:f.id+" · "+f.kind,sev:f.sev,act:"approve",go:f.d?DROIDS.indexOf(f.d):null});
    else if(f.diag&&f.diag.verdict==="needs-human"&&!NDISMISS[f.id])l.push({id:f.id,src:"sentinel",ask:f.diag.note,ref:f.id+" · "+f.kind+" · "+f.subj,sev:f.sev,act:"done"});});
  var o={mechanic:0,sentinel:1,planner:2};l.sort(function(a,b){return (b.sev==="critical")-(a.sev==="critical")||o[a.src]-o[b.src];});
  return l;}
var NSRC={planner:["✎","#ffb050"],mechanic:["⚒","#7fe3ff"],sentinel:["◉","#ff4a4a"]};
function needRow(n){var c=NSRC[n.src];return '<div class="need'+(n.sev==="critical"?" crit":"")+'"><span class="nsrc" style="--nc:'+c[1]+'">'+c[0]+' '+n.src+'</span><div class="nask"'+(n.go!=null&&n.go>=0?' data-go="'+n.go+'"':'')+' title="'+esc(n.ask)+'">'+esc(n.ask)+'</div><div class="nbtns"><small>'+esc(n.ref)+'</small><button class="wbtn primary" data-wcmd="need:ok:'+n.id+'">'+(n.act==="done"?"Done":"Approve")+'</button><button class="wbtn" data-wcmd="need:no:'+n.id+'">Dismiss</button></div></div>';}
function needsPanel(){var l=needs();if(!l.length)return '<div class="panel"><div class="qh">Needs you<small>0</small></div><div class="qi done"><i>✓</i><span>nothing waits for you</span></div></div>';
  return '<div class="panel needs"><div class="qh">Needs you<small><a data-cmd="win:needs" style="cursor:pointer;color:inherit">'+l.length+' · open</a></small></div>'+l.slice(0,2).map(needRow).join("")+(l.length>2?'<div class="nmore" data-cmd="win:needs">'+(l.length-2)+' more · open Needs you</div>':'')+'</div>';}
function needAct(ok,id){
  if(id[0]==="p"){var p=LEAD.proposals.filter(function(q){return "p"+q.n===id;})[0];if(!p)return;if(ok){p.approved=true;toast("log#"+p.n+" approved · the planner carries it out on its next wake","ok");}else{NDISMISS[id]=1;toast("log#"+p.n+" dismissed","ok");}}
  else{var f=SUST.findings.filter(function(x){return x.id===id;})[0];if(!f)return;
    if(f.rem&&f.rem.state==="proposed"){if(ok)runRemedy(f,"you");else{f.rem.state="dismissed";NDISMISS[id]=1;toast(f.rem.action+" dismissed · the finding stays open","ok");}}
    else{NDISMISS[id]=1;if(ok)clearFinding(f,"handled by you");}}
  paintAll(true);paintWins();}
/* spend: subscription accounts, so the weekly limit is what stops work; dollars are a secondary read */
var ACCT={claude:["claude-max-a","claude-max-b"],codex:["codex-pro-1"],grok:["grok-team"],kimi:["kimi-api"]};
var ACCTS=[{n:"claude-max-a",week:22.4e6,last:"Wed 16:05",then:38.0e6,lim:null},{n:"claude-max-b",week:39.1e6,last:"today 09:40",then:39.1e6,lim:"13:00"},{n:"codex-pro-1",week:36.3e6,last:"Tue 14:20",then:41.2e6,lim:null},{n:"grok-team",week:9.8e6,last:"never",then:null,lim:null},{n:"kimi-api",week:6.2e6,last:"never",then:null,lim:null}];
function hshf(t){var h=2166136261;for(var i=0;i<t.length;i++){h^=t.charCodeAt(i);h=Math.imul(h,16777619);}return (h>>>0)/4294967296;}
var SPM={builder:[14,11],reviewer:[9,7],triage:[22,2],planner:[4,9],sentinel:[30,1.5],mechanic:[3,2]};
function spendOf(u,p){var r=hshf(u.box),q=SPM[u.role]||[5,5],k=p==="7d"?6.1+r*1.6:1,ses=Math.round(q[0]*(.6+.8*r)*k),min=Math.round(ses*q[1]*(.7+.6*hshf(u.box+"m"))),inp=min*52e3,out=min*5.1e3,cache=min*310e3,unpriced=u.agent==="grok";
  return {ses:ses,min:min,inp:inp,out:out,cache:cache,cost:unpriced?0:(inp*3+out*15+cache*.3)/1e6,unp:unpriced?ses:0,acct:(ACCT[u.agent]||["?"])[Math.floor(r*(ACCT[u.agent]||[1]).length)]};}
function ftok(n){return n>=1e6?(n/1e6).toFixed(1)+"M":n>=1e3?Math.round(n/1e3)+"k":String(Math.round(n));}
function spendLine(u){var a=spendOf(u,"24h"),b=spendOf(u,"7d");return '24h '+ftok(a.inp+a.out+a.cache)+' tok · '+a.ses+' sessions'+(a.unp?' (unpriced)':' · $'+a.cost.toFixed(2))+' — 7d '+ftok(b.inp+b.out+b.cache);}
function fleetSpend(id){var t={ses:0,tok:0,cost:0};allMembers().forEach(function(u){if(fleetOf(u)!==id)return;var a=spendOf(u,"24h");t.ses+=a.ses;t.tok+=a.inp+a.out+a.cache;t.cost+=a.cost;});return t;}
var SPV={p:"24h",g:"fleet"};
function winSpend(){var rows={},all=allMembers(),T={ses:0,min:0,inp:0,out:0,cache:0,cost:0,unp:0};
  all.forEach(function(u){var a=spendOf(u,SPV.p),k=SPV.g==="fleet"?fleetOf(u):SPV.g==="role"?u.role:SPV.g==="account"?a.acct:u.box,r=rows[k]||(rows[k]={k:k,ses:0,min:0,inp:0,out:0,cache:0,cost:0,unp:0});
    ["ses","min","inp","out","cache","cost","unp"].forEach(function(f){r[f]+=a[f];T[f]+=a[f];});});
  var l=Object.keys(rows).map(function(k){return rows[k];}).sort(function(a,b){return (b.inp+b.out+b.cache)-(a.inp+a.out+a.cache);}),mx=l.length?l[0].inp+l[0].out+l[0].cache:1;
  function seg(v,cur,w){return '<span class="seg">'+v.map(function(x){return '<button data-wcmd="sp:'+w+':'+x+'" class="'+(cur===x?"on":"")+'">'+x+'</button>';}).join("")+'</span>';}
  var h='<div class="tiles">'+tileH("Tokens",ftok(T.inp+T.out+T.cache)+'<i> '+SPV.p+'</i>',"in "+ftok(T.inp)+" · out "+ftok(T.out)+" · cache "+ftok(T.cache),null)+tileH("Sessions",T.ses+'<i> · '+Math.round(T.min/60)+' h</i>',T.unp+" unpriced, counted apart",null)+tileH("Cost",'$'+T.cost.toFixed(0)+'<i> list price</i>',"a secondary read: the weekly limit stops work",null)
    +tileH("Limited now",ACCTS.filter(function(a){return a.lim;}).length+'<i> account</i>',ACCTS.filter(function(a){return a.lim;}).map(function(a){return a.n+" until "+a.lim;}).join(" · ")||"none",null)+'</div>'
    +'<div class="spctl">'+seg(["24h","7d"],SPV.p,"p")+seg(["fleet","member","role","account"],SPV.g,"g")+'</div>'
    +'<table class="sptab"><thead><tr><th>'+SPV.g+'</th><th>sessions</th><th>minutes</th><th>in</th><th>out</th><th>cache</th><th>cost</th><th></th></tr></thead><tbody>'+l.map(function(r){var t=r.inp+r.out+r.cache;
      return '<tr><td>'+(SPV.g==="fleet"?fchip(r.k):'<b>'+esc(r.k)+'</b>')+'</td><td>'+r.ses+(r.unp?' <i>('+r.unp+' unpriced)</i>':'')+'</td><td>'+r.min+'</td><td>'+ftok(r.inp)+'</td><td>'+ftok(r.out)+'</td><td>'+ftok(r.cache)+'</td><td>'+(r.cost?'$'+r.cost.toFixed(2):'—')+'</td><td class="spbar"><i style="width:'+Math.round(t/mx*100)+'%"></i></td></tr>';}).join("")+'</tbody></table>'
    +'<h4>Accounts<small>rolling week · what it had used when it last hit its limit</small></h4>'+ACCTS.map(function(a){var f=a.then?a.week/a.then:null,c=a.lim?"#ff6b5e":f>.85?"#f7bd4e":"#5fce9b";
      return '<div class="acrow"><b>'+a.n+'</b><span class="acm"><i style="width:'+Math.min(100,Math.round((f||a.week/40e6)*100))+'%;background:'+c+'"></i></span><span>'+ftok(a.week)+(a.then?' of '+ftok(a.then):'')+'</span><small>last limit '+a.last+'</small><em style="color:'+c+'">'+(a.lim?'limited until '+a.lim:f>.85?'near its limit · '+Math.round(f*100)+'%':'ok')+'</em></div>';}).join("");
  return {sub:'24 h and 7 d · by fleet, member, role and account · tokens in, out and cache',body:h};}
function sevB(f){return '<span class="sev '+f.sev+'">'+f.sev+'</span>';}
function winSentinel(){var o=SUST.findings,crit=o.filter(function(f){return f.sev==="critical";}).length,na=o.filter(function(f){return f.diag&&f.diag.verdict!=="no-action";}).length;
  var h='<div class="tiles">'+tileH("Open findings",o.length+'<i> · '+crit+' critical</i>',"one alert when it opens, one when it clears",null)+tileH("Diagnosed",o.filter(function(f){return f.diag;}).length+'<i> of '+o.length+'</i>',"one session per finding",null)+tileH("Need action",na+'<i> findings</i>',"the rest stop at a diagnosis",null)+tileH("The sentinel",SWORD[SENT.state],esc(SENT.doing),null)+'</div>'
    +o.map(function(f){var d=f.diag;return '<div class="fcard '+f.sev+'"><div class="ftop">'+sevB(f)+'<b>'+f.kind+'</b><code>'+esc(f.subj)+'</code>'+fchip(f.fleet)+'<small>'+f.id+' · opened '+f.opened+'</small></div><div class="qwhy">'+esc(f.ev)+'</div>'
      +(d?'<div class="diag"><div><em>diagnosis</em> '+esc(d.what)+'</div>'+(d.checked.length?'<div class="ck">checked: '+d.checked.map(esc).join(" · ")+'</div><div class="ck">ruled out: '+d.ruled.map(esc).join(" · ")+'</div>':'')
        +'<div class="vd"><span class="verd '+d.verdict+'">'+d.verdict.replace("-"," ")+'</span>'+(d.remedy?' recommends <code>'+esc(d.remedy)+'</code>':' '+esc(d.note||""))+(f.rem?' · remedy '+f.rem.state:'')+'</div></div>':'<div class="diag pend">the sentinel is diagnosing…</div>')+'</div>';}).join("")
    +(SUST.cleared.length?'<h4>Cleared</h4>'+SUST.cleared.map(function(f){return '<div class="qi done"><i>✓</i><span>'+f.id+' · '+f.kind+' · '+esc(f.subj)+'<small>'+f.opened+' → '+f.closed+(f.why?' · '+esc(f.why):'')+'</small></span></div>';}).join(""):'');
  return {sub:'instruments flag · the sentinel diagnoses · it never acts',body:h};}
function winMechanic(){var l=SUST.findings.concat(SUST.cleared).filter(function(f){return f.rem;});
  var h='<div class="tiles" style="grid-template-columns:repeat(3,1fr)">'+tileH("Autonomy",esc(pk("MECHANIC_AUTONOMY")),pk("MECHANIC_AUTONOMY")==="ring1"?"the host runs fixed-list remedies at once":"every remedy waits for your approval",null)+tileH("Waiting",l.filter(function(f){return f.rem.state==="proposed";}).length+'<i> remedies</i>',"in Needs you",null)+tileH("The mechanic",SWORD[MECH.state],esc(MECH.doing),null)+'</div>'
    +'<div class="qwhy" style="margin:4px 0 8px">It reads only diagnoses marked needs-action, and writes one remedy each from a fixed list: <code>hold &lt;box&gt; &lt;lane&gt; until &lt;time&gt;</code> · <code>restart &lt;box&gt;</code> · <code>restage &lt;box&gt;</code> · <code>drain &lt;box&gt;</code>. The host runs it; the mechanic never does.</div>'
    +(l.map(function(f){var r=f.rem;return '<div class="prop'+(r.state!=="proposed"?" ok":"")+'"><span><b>'+f.id+'</b><code>'+esc(r.action)+'</code><small style="display:block;color:#6f86a0">'+esc(f.diag.what)+'</small></span>'+(r.state==="proposed"?'<span class="nbtns"><button class="wbtn primary" data-wcmd="need:ok:'+f.id+'">Approve</button><button class="wbtn" data-wcmd="need:no:'+f.id+'">Dismiss</button></span>':'<em>'+r.state+(r.by?" · "+(r.by==="ring1"?"ring1":"approved by you"):"")+'</em>')+'</div>';}).join("")||'<div class="qi done"><i>✓</i><span>no remedies yet</span></div>');
  return {sub:'sustainment · proposes named actions · the host runs them',body:h};}
function winNeeds(){var l=needs();return {sub:'planner proposals · mechanic remedies · sentinel diagnoses that need a human',body:l.length?l.map(needRow).join(""):'<div class="qi done"><i>✓</i><span>nothing waits for you</span></div>'};}
/* ---------------- host windows ---------------- */''')
R('lead:{t:"The planner",ic:"★",w:580,c:"#ffb050"},', 'lead:{t:"The planner",ic:"★",w:580,c:"#ffb050"},spend:{t:"Spend",ic:"$",w:820},needs:{t:"Needs you",ic:"!",w:640,c:"#f7bd4e"},sentinel:{t:"Sentinel",ic:"◉",w:720,c:"#ff4a4a"},mechanic:{t:"Mechanic",ic:"⚒",w:640,c:"#7fe3ff"},')
R('escalations:winEscalations,digest:winDigest}[id])()', 'escalations:winEscalations,digest:winDigest,spend:winSpend,needs:winNeeds,sentinel:winSentinel,mechanic:winMechanic}[id])()')
R('paintWin("policy",true);paintAll(true);return;}\n  if(c.indexOf("approve:")===0){', '''paintWin("policy",true);paintAll(true);return;}\n  if(c.indexOf("need:")===0)return;
  if(c.indexOf("sp:")===0){var q2=c.split(":");SPV[q2[1]]=q2[2];paintWin("spend",true);return;}
  if(c.indexOf("approve:")===0){''')
R('function leadTick(dt){\n', 'function leadTick(dt){\n  sustTick(dt);\n')

# ---------------- where it shows: Needs you on top of the world's and every fleet's dock; spend on cards and plates
m = re.search(r"var alerts=DROIDS\.filter\(function\(d\)\{return d\.u\.state===\"silent\";\}\);\s*el\.innerHTML=\(alerts\.length\?.*?\.join\(\"\"\)\+'</div>':''\)", s, re.S)
assert m, "alerts block"
s = s[:m.start()] + "el.innerHTML=needsPanel()" + s[m.end():]
R("el.innerHTML=top+'<div class=\"panel\"><div class=\"qh\">Board", "el.innerHTML=top+needsPanel()+'<div class=\"panel\"><div class=\"qh\">Board")
R('+(u.q.length?"next: "+esc(u.q[0])', '+spendLine(u)+\'</div><div class="doing" style="color:var(--muted)">\'+(u.q.length?"next: "+esc(u.q[0])')
R("</small>'+pips(Z)+", "</small>'+pips(Z)+'<div class=\"doing\" style=\"color:var(--muted)\">'+(function(t){return '24h · '+ftok(t.tok)+' tokens · '+t.ses+' sessions · $'+t.cost.toFixed(0);})(fleetSpend(Z.id))+'</div>'+")
# the world's commands: the host's windows and its three chairs
R('{cmd:"win:sched",key:"h",ic:"◷",label:"Scheduler"},{cmd:"win:policy",key:"p",ic:"⚙",label:"Policy"},{cmd:"sellead",key:"l",ic:"★",label:"Planner"},{cmd:"jobs",key:"j",ic:"↻",label:"Jobs"},{cmd:"vault",key:"k",ic:"◇",label:"Vault"},{cmd:"help",ic:"?",label:"Help",cls:"nav"},',
  '{cmd:"win:needs",key:"n",ic:"!",label:"Needs you"+(needs().length?" "+needs().length:""),cls:needs().length?"act":""},{cmd:"win:sched",key:"h",ic:"◷",label:"Scheduler"},{cmd:"win:policy",key:"p",ic:"⚙",label:"Policy"},{cmd:"win:spend",key:"y",ic:"$",label:"Spend"},{cmd:"jobs",key:"j",ic:"↻",label:"Jobs"},'
  '{cmd:"sellead",key:"l",ic:"★",label:"Planner"},{cmd:"win:sentinel",key:"i",ic:"◉",label:"Sentinel"+(SUST.findings.length?" "+SUST.findings.length:"")},{cmd:"win:mechanic",key:"m",ic:"⚒",label:"Mechanic"},{cmd:"vault",key:"k",ic:"◇",label:"Vault"},{cmd:"help",ic:"?",label:"Help",cls:"nav"},')
R('"sellead":["Planner",', '"win:needs":["Needs you","Planner proposals, mechanic remedies and sentinel diagnoses that wait for you. Approve or dismiss each."],"win:spend":["Spend","Tokens, sessions and cost, 24 h and 7 d, by fleet, member, role and account; each account against its weekly limit."],"win:sentinel":["Sentinel","Findings from the instruments and the sentinel\'s diagnosis of each. It never acts."],"win:mechanic":["Mechanic","Remedies it proposed from the fixed list. The host runs what you approve."],"sellead":["Planner",')
R('/* ---------- help overlay ---------- */', '''.panel.needs{flex:none}.needs .need{display:grid;grid-template-columns:auto minmax(0,1fr);gap:4px 8px;padding:7px 0;border-top:1px solid rgba(255,255,255,.05)}.need .nsrc{font:600 9px var(--mono);text-transform:uppercase;letter-spacing:.08em;color:var(--nc);border:1px solid var(--nc);border-radius:9px;padding:1px 6px;height:fit-content;white-space:nowrap}
.need .nask{font:12px/1.35 var(--body);color:var(--ink);cursor:default;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}.win .need .nask{display:block}.need .nask[data-go]{cursor:pointer}.need .nask small{display:block;font:10px var(--mono);color:#6f86a0;margin-top:2px}.need .nbtns{grid-column:2;display:flex;gap:6px;align-items:center}.need .nbtns small{flex:1;min-width:0;font:10px var(--mono);color:#6f86a0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.need .wbtn{padding:3px 9px;font-size:11px}.need.crit .nask{color:#ffb4ad}
.win .need{display:grid;grid-template-columns:auto minmax(0,1fr);gap:4px 8px;border:1px solid #1c2b3f;border-radius:8px;padding:9px 11px;background:#08111d;margin-bottom:6px}.nmore{font:10px var(--mono);color:#f7bd4e;cursor:pointer;padding-top:6px}
.spctl{display:flex;gap:10px;margin:10px 0}.seg{display:inline-flex;border:1px solid #1c2b3f;border-radius:7px;overflow:hidden}.seg button{background:#08111d;color:#9fb3c8;border:0;padding:4px 10px;font:11px var(--mono);cursor:pointer}.seg button.on{background:#14304a;color:#fff}
.sptab{width:100%;border-collapse:collapse;font:11px var(--mono)}.sptab th{text-align:left;color:#6f86a0;font-weight:500;padding:4px 6px;border-bottom:1px solid #1c2b3f}.sptab td{padding:5px 6px;border-bottom:1px solid rgba(255,255,255,.04)}.sptab td i{color:#6f86a0;font-style:normal}
.spbar{width:22%}.spbar i{display:block;height:6px;border-radius:3px;background:#5fd6ff}
.acrow{display:grid;grid-template-columns:120px 1fr 110px 120px 150px;gap:10px;align-items:center;font:11px var(--mono);padding:5px 0;border-bottom:1px solid rgba(255,255,255,.04)}.acm{height:6px;border-radius:3px;background:#0b1624;overflow:hidden}.acm i{display:block;height:100%}.acrow small{color:#6f86a0}.acrow em{font-style:normal}
.fcard{border:1px solid #1c2b3f;border-left:3px solid #f7bd4e;border-radius:8px;padding:9px 12px;background:#08111d;margin-bottom:8px}.fcard.critical{border-left-color:#ff5147}.ftop{display:flex;align-items:center;gap:8px}.ftop b{font:600 12px var(--mono)}.ftop code{font:11px var(--mono);color:#cfe0f0}.ftop small{margin-left:auto;font:10px var(--mono);color:#6f86a0}
.sev{font:600 9px var(--mono);text-transform:uppercase;padding:1px 6px;border-radius:8px;background:rgba(247,189,78,.15);color:#f7bd4e}.sev.critical{background:rgba(255,81,71,.15);color:#ff6b5e}
.diag{margin-top:7px;padding-top:7px;border-top:1px dashed #1c2b3f;font:12px var(--body);color:#cfe0f0}.diag em{font:600 9px var(--mono);text-transform:uppercase;color:#ff4a4a;font-style:normal;margin-right:4px}.diag .ck{font:10px var(--mono);color:#6f86a0;margin-top:3px}.diag.pend{color:#6f86a0;font-style:italic}
.vd{margin-top:6px;font-size:12px}.verd{font:600 9px var(--mono);text-transform:uppercase;padding:2px 7px;border-radius:8px;background:rgba(95,206,155,.14);color:#5fce9b}.verd.needs-action{background:rgba(127,227,255,.14);color:#7fe3ff}.verd.needs-human{background:rgba(247,189,78,.15);color:#f7bd4e}
/* ---------- help overlay ---------- */''')
R('/* ---------------- host windows ---------------- */', 'document.addEventListener("pointerdown",function(e){var t=e.target.closest&&e.target.closest(\'[data-wcmd^="need:"]\');if(!t||e.button)return;e.preventDefault();var q=t.dataset.wcmd.split(":");needAct(q[1]==="ok",q.slice(2).join(":"));});\n/* ---------------- host windows ---------------- */')
s = s.replace('x.fillText("planner"', 'x.fillText("host"')
open("index.html", "w").write(s)
print("stage12 ok")
