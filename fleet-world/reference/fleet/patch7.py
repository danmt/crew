# stage 7: host policy (host.conf) and the scheduler, mirroring GET/POST /api/policy.
# The Host command opens a panel with two tabs: Scheduler (awake boxes, the queue with each decision and reason) and Policy (every key, editable).
# The scheduler ticks (every 5 minutes on a real host; every 20 s here), admits by resources, makes room by draining clearly lower-ranked idle boxes,
# and holds the rest with a reason. The lead (one per host) is always admitted first and never stopped.
import re
s = open("index.html").read()
def R(a, b, n=1):
    global s
    c = s.count(a)
    assert c == n, (c, a[:90])
    s = s.replace(a, b)

# ---------- data: box sizes, wake reasons on stopped members, a few more members so the queue has a story
R('function mem(box,agent,role,state,doing,q){return {box:box,agent:agent,role:role,state:state,doing:doing||"",q:q||[],ab:0};}',
  'function mem(box,agent,role,state,doing,q,want){return {box:box,agent:agent,role:role,state:state,doing:doing||"",q:q||[],ab:0,want:want||null};}')
R('members:[mem("box-builder","codex","builder","asleep",""),mem("box-reviewer","grok","reviewer","idle","")]',
  'members:[mem("box-builder","codex","builder","asleep","",[],{why:"ready box#88",cls:2,pri:1,at:-14}),mem("box-reviewer","grok","reviewer","idle",""),mem("box-codex","codex","reviewer","asleep","",[],{why:"review box#90",cls:1,pri:2,at:-6})]')
R('members:[mem("ceremony-builder","claude","builder","idle","")]',
  'members:[mem("ceremony-builder","claude","builder","idle",""),mem("ceremony-reviewer","codex","reviewer","asleep","",[],{why:"attention ceremony#73 · the operator asked",cls:0,pri:2,at:-2}),mem("ceremony-triage","claude","triage","asleep","",[],{why:"triage ceremony#74",cls:2,pri:3,at:-30})]')
R('members:[mem("site-triage","claude","triage","idle",""),mem("site-builder","claude","builder","working","building site#1212",["site #1214"]),mem("site-reviewer","codex","reviewer","working","reviewing site#1209")]',
  'members:[mem("site-triage","claude","triage","idle",""),mem("site-builder","claude","builder","working","building site#1212",["site #1214"]),mem("site-reviewer","codex","reviewer","working","reviewing site#1209"),mem("site-builder-2","codex","builder","asleep","",[],{why:"ready site#1214",cls:2,pri:0,at:-9})]')

R('/* ---------------- selection: none → room → member, Esc goes back up ---------------- */', r'''/* ---------------- host policy (host.conf) and the scheduler: mirrors GET /api/policy ---------------- */
var GIB=1073741824;
var BOXMEM={builder:8,reviewer:4,triage:4,lead:4},BOXCPU={builder:4,reviewer:2,triage:2,lead:2};
var LEAD={box:"lead",agent:"lead",role:"lead",state:"working",doing:"planning: heavy-duty/log#41 · cross-repo epic for box 0.11",q:[],ab:0,fleet:"lead",since:-180,lastDecision:"log#58 · moved crew#940 p2 → p1 (it blocks site#1214)",
  proposals:[{n:61,what:"Plan: ship box 0.11 — 3 children (crew, site, ceremony), linked Blocked by heavy-duty/box#88",approved:false},{n:63,what:"Move site#1209 p3 → p1 (two steps): the G4 window closes Friday",approved:false}]};
var POLICY={file:"/etc/heavy-duty/host.conf",keys:[
  {key:"HOST_MEMORY_RESERVE",value:"16GiB",def:"2GiB",source:"file",hint:"memory the host keeps for itself"},
  {key:"HOST_MEMORY_RESERVE_PCT",value:"10",def:"10",source:"default",hint:"plus this % of its memory"},
  {key:"HOST_CPU_RATIO_PCT",value:"200",def:"200",source:"default",hint:"CPUs shared in time, up to this %"},
  {key:"HOST_DISK_RESERVE",value:"20GiB",def:"20GiB",source:"default",hint:"kept free on the pool; a hire past it is refused"},
  {key:"HOST_MAX_RUNNING",value:"none",def:"none",source:"invalid",bad:"lots",hint:"optional ceiling on awake boxes"},
  {key:"HOST_SHARES",value:"crew=2 site=1",def:"none",source:"file",hint:"fleet=weight …, default weight 1"},
  {key:"HOST_AGING_TICKS",value:"6",def:"6",source:"default",hint:"held ticks per priority step gained"},
  {key:"HOST_MIN_STAY_TICKS",value:"2",def:"2",source:"default",hint:"a started box isn't stopped for room sooner"},
  {key:"HOST_LIMITED_RETRY_S",value:"3600",def:"3600",source:"default",hint:"how often a rate-limited login with no reset is retried"},
  {key:"LEAD_AUTONOMY",value:"propose",def:"propose",source:"default",hint:"propose or direct"},
  {key:"LEAD_PLAN_HOUR",value:"06",def:"06",source:"default",hint:"the lead's daily planning pass"},
  {key:"TRUSTED_MINTERS",value:"none",def:"none",source:"default",hint:"logins every triage treats as its own"}]};
function pk(k){for(var i=0;i<POLICY.keys.length;i++)if(POLICY.keys[i].key===k)return POLICY.keys[i].value;return null;}
function parseSize(v){var m=/^(\d+(?:\.\d+)?)(GiB|MiB|G|M)$/.exec(String(v).trim());if(!m)return null;return +m[1]*(m[2][0]==="G"?1:1/1024);}
/* the CLI's checks: every pair is validated before any is written */
function checkKey(k,v){v=String(v).trim();
  if(k==="HOST_MEMORY_RESERVE"||k==="HOST_DISK_RESERVE")return parseSize(v)!==null?"":"a size like 2GiB or 512MiB";
  if(k==="HOST_MEMORY_RESERVE_PCT")return /^\d+$/.test(v)&&+v<=90?"":"a whole percent, 0–90";
  if(k==="HOST_CPU_RATIO_PCT")return /^\d+$/.test(v)&&+v>=50&&+v<=1000?"":"a percent from 50 to 1000";
  if(k==="HOST_MAX_RUNNING")return v==="none"||/^[1-9]\d*$/.test(v)?"":"none or a whole number of boxes";
  if(k==="HOST_SHARES")return v==="none"||/^([a-z0-9-]+=[1-9]\d*)(\s+[a-z0-9-]+=[1-9]\d*)*$/.test(v)?"":"none or fleet=weight pairs, e.g. crew=2 site=1";
  if(k==="HOST_AGING_TICKS"||k==="HOST_MIN_STAY_TICKS")return /^[1-9]\d*$/.test(v)?"":"a whole number of ticks, at least 1";
  if(k==="HOST_LIMITED_RETRY_S")return /^\d+$/.test(v)&&+v>=60?"":"seconds, at least 60";
  if(k==="LEAD_AUTONOMY")return v==="propose"||v==="direct"?"":"propose or direct";
  if(k==="LEAD_PLAN_HOUR")return /^([01]\d|2[0-3])$/.test(v)?"":"an hour, 00–23";
  if(k==="TRUSTED_MINTERS")return v==="none"||/^[A-Za-z0-9-]+(\[bot\])?(,[A-Za-z0-9-]+(\[bot\])?)*$/.test(v)?"":"none or logins separated by commas";
  return "unknown key";}
function postPolicy(set){var errs=[];Object.keys(set).forEach(function(k){var e=checkKey(k,set[k]);if(e)errs.push(k+": "+e);});
  if(errs.length)return {ok:false,error:errs.join(" · ")};
  Object.keys(set).forEach(function(k){POLICY.keys.forEach(function(q){if(q.key===k){q.value=String(set[k]).trim();q.source="file";q.bad=null;}});});return {ok:true};}
function budget(){var hm=HOST.mem.total,res=parseSize(pk("HOST_MEMORY_RESERVE"))+hm*(+pk("HOST_MEMORY_RESERVE_PCT"))/100;
  return {memory:Math.max(0,hm-res),cpus:HOST.cpu.total*(+pk("HOST_CPU_RATIO_PCT"))/100,host_memory:hm,host_cpus:HOST.cpu.total,max:pk("HOST_MAX_RUNNING")==="none"?Infinity:+pk("HOST_MAX_RUNNING")};}
function shares(){var o={},v=pk("HOST_SHARES");if(v!=="none")v.split(/\s+/).forEach(function(p){var a=p.split("=");o[a[0]]=+a[1];});return o;}
var SCHED={tick:0,at:0,awake:[],queue:[],next:1.5,log:[]},CLASSN=["a person waits","finishing work","new work","board sweep"];
function fleetOf(u){if(u===LEAD)return "lead";for(var i=0;i<ZONES.length;i++)if(ZONES[i].members.indexOf(u)>=0)return ZONES[i].id;return "?";}
function allMembers(){var a=[LEAD];ZONES.forEach(function(Z){Z.members.forEach(function(u){a.push(u);});});return a;}
function awakeU(u){return u.state!=="asleep";}
/* what an awake box is kept for: a session in progress is finishing work, an idle box is only sweeping the board */
function keptFor(u){if(u===LEAD)return {cls:1,pri:0,why:"lead"};if(u.state==="working"){var m=/(\S+#\d+)/.exec(u.doing||"");return {cls:/review|PR/i.test(u.doing)?1:u.kept?u.kept.cls:1,pri:u.kept?u.kept.pri:2,why:m?m[1]:"session"};}
  return {cls:3,pri:3,why:"board sweep"};}
function ago(t){var s=Math.max(0,Math.round((SIMNOW()-t)));return s<90?s+"s":Math.round(s/60)+"m";}
function SIMNOW(){return (typeof acc!=="undefined"?acc:0);}
function schedTick(manual){
  var B=budget(),sh=shares(),aging=+pk("HOST_AGING_TICKS"),stay=+pk("HOST_MIN_STAY_TICKS"),mem=0,cpu=0,n=0,per={};SCHED.tick++;SCHED.at=SIMNOW();
  var all=allMembers();all.forEach(function(u){if(awakeU(u)){mem+=BOXMEM[u.role];cpu+=BOXCPU[u.role];n++;var f=fleetOf(u);per[f]=(per[f]||0)+BOXMEM[u.role];}});
  var totW=0,fl={};ZONES.forEach(function(Z){fl[Z.id]=sh[Z.id]||1;totW+=fl[Z.id];});
  function under(f){var used=per[f]||0;return used/(mem||1)-(fl[f]||1)/totW;}   /* negative = under its share */
  /* new work keeps arriving: each tick one stopped box gets a reason to wake */
  var idle=all.filter(function(u){return u.state==="asleep"&&!u.want;});if(idle.length&&SCHED.tick>1){var w=idle[Math.floor(Math.random()*idle.length)],f=fleetOf(w),n=900+Math.floor(Math.random()*400),c=Math.random()<.2?0:Math.random()<.5?1:2;
    w.want={why:(c===0?"attention "+f+"#"+n+" · a reply waits":c===1?(w.role==="reviewer"?"review ":"finish ")+f+"#"+n:(w.role==="triage"?"triage ":"ready ")+f+"#"+n),cls:c,pri:Math.floor(Math.random()*4),at:SIMNOW(),held:0};}
  var cands=all.filter(function(u){return !awakeU(u)&&u.want;});
  cands.forEach(function(u){if(u.want.held==null)u.want.held=0;u.eff=Math.max(0,u.want.pri-Math.floor(u.want.held/aging));});
  cands.sort(function(a,b){return a.want.cls-b.want.cls||a.eff-b.eff||under(fleetOf(a))-under(fleetOf(b))||a.want.at-b.want.at||all.indexOf(a)-all.indexOf(b);});
  var queue=[];
  cands.forEach(function(u,ix){var need=BOXMEM[u.role],nc=BOXCPU[u.role],f=fleetOf(u),q={position:ix+1,box:u.box,fleet:f,why:u.want.why,class:u.want.cls,priority:"p"+u.want.pri,effective:"p"+u.eff,waited:ago(u.want.at),memory:need};
    var fits=function(){return mem+need<=B.memory&&cpu+nc<=B.cpus&&n+1<=B.max;};
    if(!fits()){   /* making room: idle boxes ranked clearly below it, never one in a session, the lead's, one just started, or one started by hand */
      var vic=all.filter(function(o){if(!awakeU(o)||o===LEAD||o.state!=="idle"||o.byHand)return false;if(o.startedTick!=null&&SCHED.tick-o.startedTick<stay)return false;var k=keptFor(o);return k.cls>u.want.cls||k.pri>=u.eff+2;})
        .sort(function(a,b){return keptFor(b).cls-keptFor(a).cls||keptFor(b).pri-keptFor(a).pri;});
      var freed=0,pick=[];for(var i=0;i<vic.length&&mem-freed+need>B.memory;i++){pick.push(vic[i]);freed+=BOXMEM[vic[i].role];}
      if(mem-freed+need<=B.memory&&cpu+nc<=B.cpus+pick.length*0+1e9){pick.forEach(function(o){o.state="asleep";o.stoppedFor=u.box;o.want=null;mem-=BOXMEM[o.role];cpu-=BOXCPU[o.role];n--;var oz=ZONES.filter(function(Z){return Z.members.indexOf(o)>=0;})[0];if(oz)log(oz,o.box,"stopped to make room for "+u.box);SCHED.log.unshift("tick "+SCHED.tick+" · stopped "+o.box+" to make room for "+u.box);});}
    }
    if(fits()){q.decision="admitted";q.reason="fits: "+(mem+need).toFixed(0)+" of "+B.memory.toFixed(1)+" GiB";mem+=need;cpu+=nc;n++;
      u.state="working";u.doing=u.want.why.replace(/^ready /,"building ").replace(/^review /,"reviewing ").replace(/^triage /,"triaging ");u.kept={cls:u.want.cls,pri:u.eff};u.startedTick=SCHED.tick;u.since=SIMNOW();u.byTick=true;
      var zz=ZONES.filter(function(Z){return Z.members.indexOf(u)>=0;})[0];if(zz)log(zz,u.box,"started by the host tick · "+CLASSN[u.want.cls]+" · p"+u.eff);SCHED.log.unshift("tick "+SCHED.tick+" · started "+u.box+" ("+u.want.why+")");u.want=null;}
    else{q.decision="held";u.want.held++;
      q.reason=mem+need>B.memory?"memory: "+mem.toFixed(0)+"GiB of "+B.memory.toFixed(1)+"GiB awake, it needs "+need+"GiB":cpu+nc>B.cpus?"cpu: "+cpu+" of "+B.cpus+" awake, it needs "+nc:"host cap: "+n+" of "+B.max+" boxes running";
      u.heldWhy=q.reason;u.heldPos=q.position;}
    queue.push(q);});
  SCHED.awake=all.filter(awakeU).map(function(u){var k=keptFor(u);return {box:u.box,fleet:fleetOf(u),cpu:BOXCPU[u.role],memory:BOXMEM[u.role],class:k.cls,priority:"p"+k.pri,why:k.why,since:u.since!=null?ago(u.since):"—",by_tick:!!u.byTick,byHand:!!u.byHand,u:u};});
  SCHED.queue=queue;SCHED.mem={awake:mem,budget:B.memory};SCHED.cpu={awake:cpu,budget:B.cpus};SCHED.B=B;
  HOST.mem.used=Math.round(mem);HOST.cpu.used=Math.min(HOST.cpu.total,Math.round(cpu/2));
  if(manual!==false&&$("hostp")&&$("hostp").classList.contains("on"))paintHostP();}
/* the operator may start past the budget: allowed, with a warning; the next tick brings the host back under */
function operatorStart(us){var B=budget(),mem=0;allMembers().forEach(function(u){if(awakeU(u))mem+=BOXMEM[u.role];});var need=0;us.forEach(function(u){if(u.state==="asleep")need+=BOXMEM[u.role];});
  us.forEach(function(u){if(u.state==="asleep"){u.byHand=true;u.want=null;u.heldWhy=null;}});
  if(mem+need>B.memory)toast("Past the host's memory budget ("+(mem+need)+" of "+B.memory.toFixed(1)+" GiB awake) · started anyway. The next tick brings the host back under.","warn");}

/* ---------------- the Host panel: Scheduler and Policy ---------------- */
var HOSTTAB="sched";
function hbarS(l,a,b,c,unit){return hbar(l,a/(b||1),a.toFixed(0)+" / "+b.toFixed(unit==="cpu"?0:1)+" "+unit,c);}
function paintHostP(){var el=$("hostpb");if(!el)return;var h='<div class="tabs">'+[["sched","Scheduler"],["policy","Policy"],["lead","Lead"]].map(function(t){return '<button data-htab="'+t[0]+'" class="'+(HOSTTAB===t[0]?"on":"")+'">'+t[1]+'</button>';}).join("")+'</div>';
  var B=SCHED.B||budget();
  if(HOSTTAB==="sched"){
    h+='<div class="hp-sum">'+hbarS("memory",SCHED.mem?SCHED.mem.awake:0,B.memory,"#5fce9b","GiB")+hbarS("cpu",SCHED.cpu?SCHED.cpu.awake:0,B.cpus,"#5fd6ff","cpu")+'<small>tick '+SCHED.tick+' · next in '+Math.max(0,Math.ceil(SCHED.next))+' s (every 5 min on a real host) · admission is by resources, not a count</small></div>';
    h+='<div class="qh">Queue<small>ranked: class · priority (aging lifts it) · furthest under its share · time waited · roster</small></div><table class="ht"><tr><th>#</th><th>box</th><th>fleet</th><th>why</th><th>class</th><th>prio</th><th>waited</th><th>decision</th></tr>'+
      (SCHED.queue.length?SCHED.queue.map(function(q){return '<tr class="'+q.decision+'"><td>'+q.position+'</td><td><b>'+esc(q.box)+'</b></td><td>'+esc(q.fleet)+'</td><td>'+esc(q.why)+'</td><td>'+q.class+' · '+CLASSN[q.class]+'</td><td>'+q.priority+(q.effective!==q.priority?' → '+q.effective:'')+'</td><td>'+q.waited+'</td><td><span class="dec '+q.decision+'">'+q.decision+'</span><small>'+esc(q.reason)+'</small></td></tr>';}).join(""):'<tr><td colspan="8" class="empty">Nobody is waiting to wake.</td></tr>')+'</table>';
    h+='<div class="qh">Awake<small>'+SCHED.awake.length+' boxes · each kept for a class and priority</small></div><table class="ht"><tr><th>box</th><th>fleet</th><th>kept for</th><th>mem</th><th>cpu</th><th>since</th><th></th></tr>'+
      SCHED.awake.map(function(a){return '<tr><td><b>'+esc(a.box)+'</b></td><td>'+esc(a.fleet)+'</td><td>'+(a.fleet==="lead"?'the lead: always admitted, never stopped':a.class+' · '+CLASSN[a.class]+' · '+a.priority+' · '+esc(a.why))+'</td><td>'+a.memory+' GiB</td><td>'+a.cpu+'</td><td>'+a.since+'</td><td>'+(a.byHand?'<small>started by hand</small>':a.by_tick?'<small>by tick</small>':'')+'</td></tr>';}).join("")+'</table>';
    h+='<div class="qh">Recent decisions</div><div class="hlog">'+(SCHED.log.slice(0,6).map(function(l){return '<div>'+esc(l)+'</div>';}).join("")||'<div>—</div>')+'</div>';
    h+='<div class="hrow"><button class="hbtn" data-hcmd="tick">Run a tick now</button></div>';
  }else if(HOSTTAB==="policy"){
    h+='<div class="qh">host.conf<small>'+esc(POLICY.file)+' · every key editable · the CLI validates every pair before writing any</small></div><table class="ht pol"><tr><th>key</th><th>value</th><th>source</th><th>hint</th></tr>'+
      POLICY.keys.map(function(q){return '<tr><td><code>'+q.key+'</code></td><td><input data-pkey="'+q.key+'" value="'+esc(q.value)+'" spellcheck="false"></td><td><span class="src '+q.source+'">'+q.source+'</span>'+(q.source==="invalid"?'<small>file says "'+esc(q.bad)+'", read as the default</small>':'')+'</td><td><small>'+esc(q.hint)+' · default '+esc(q.def)+'</small></td></tr>';}).join("")+'</table>';
    h+='<div class="hrow"><button class="hbtn" data-hcmd="save">Save to host.conf</button><span id="perr" class="perr"></span></div>';
    h+='<div class="qh">The budget it yields</div><div class="hp-sum">'+hbar("memory",B.memory/B.host_memory,B.memory.toFixed(1)+" of "+B.host_memory+" GiB for awake boxes","#5fce9b")+hbar("cpu",Math.min(1,B.cpus/(B.host_cpus*4)),B.cpus+" cpus ("+pk("HOST_CPU_RATIO_PCT")+"% of "+B.host_cpus+")","#5fd6ff")+'<small>ceiling: '+(B.max===Infinity?"none":B.max+" awake boxes")+' · shares: '+esc(pk("HOST_SHARES"))+'</small></div>';
  }else{
    h+='<div class="qh">The lead<small>one per host · reserved fleet lead · wears ADMIRAL LD-01 · autonomy '+esc(pk("LEAD_AUTONOMY"))+'</small></div>';
    h+='<div class="hp-sum"><div>'+pill(LEAD.state)+' <b>'+esc(LEAD.doing)+'</b></div><small>wakes on escalation#&lt;repo&gt;#&lt;n&gt;, log#&lt;n&gt; and plan#daily at '+esc(pk("LEAD_PLAN_HOUR"))+':00, or on a Message · always admitted first, never stopped for room · its memory comes off the budget first</small><div style="margin-top:6px">Last decision: <b>'+esc(LEAD.lastDecision)+'</b></div></div>';
    h+='<div class="qh">Open proposals<small>heavy-duty/log · label proposal · Approve adds the approved label; its next wake carries it out</small></div>'+
      LEAD.proposals.map(function(p,i){return '<div class="prop'+(p.approved?' ok':'')+'"><span>log#'+p.n+' · '+esc(p.what)+'</span>'+(p.approved?'<em>approved · runs on its next wake</em>':'<button class="hbtn" data-hcmd="approve:'+i+'">Approve</button>')+'</div>';}).join("");
    h+='<div class="qh">Never</div><small class="never">makes items ready, assigns, reviews, merges or cuts releases · starts, stops or sizes boxes · changes policy or credentials</small>';
  }
  el.innerHTML=h;}
document.addEventListener("click",function(e){var t=e.target.closest&&e.target.closest("[data-htab],[data-hcmd],#hostp .x");if(!t)return;
  if(t.classList.contains("x")){$("hostp").classList.remove("on");return;}
  if(t.dataset.htab){HOSTTAB=t.dataset.htab;return paintHostP();}
  var c=t.dataset.hcmd;
  if(c==="tick"){schedTick();SCHED.next=20;paintAll(true);return;}
  if(c==="save"){var set={};document.querySelectorAll("#hostp [data-pkey]").forEach(function(i){var q=POLICY.keys.filter(function(k){return k.key===i.dataset.pkey;})[0];if(i.value.trim()!==q.value||q.source==="invalid")set[i.dataset.pkey]=i.value;});
    if(!Object.keys(set).length){$("perr").textContent="Nothing changed";return;}
    var r=postPolicy(set);if(!r.ok){$("perr").textContent=r.error;$("perr").className="perr bad";return;}
    toast("host.conf: "+Object.keys(set).join(", ")+" written","ok");schedTick();paintHostP();paintAll(true);return;}
  if(c.indexOf("approve:")===0){var p=LEAD.proposals[+c.slice(8)];p.approved=true;toast("log#"+p.n+" approved · the lead carries it out on its next wake","ok");paintHostP();return;}
});
''' + '/* ---------------- selection: none → room → member, Esc goes back up ---------------- */')

# ---------- the panel's markup and style (beside the help overlay)
R('/* ---------- help overlay ---------- */', r'''/* ---------- host panel: scheduler, policy, lead ---------- */
#hostp{position:fixed;inset:0;z-index:9;background:rgba(2,4,8,.62);display:none;align-items:center;justify-content:center;padding:20px}
#hostp.on{display:flex}
#hostp .box{position:relative;width:min(980px,100%);max-height:100%;overflow:auto;background:linear-gradient(180deg,#0d1828,#060b13);border:1px solid var(--edge);border-radius:12px;padding:16px 18px;display:flex;flex-direction:column;gap:8px}
#hostp h2{margin:0;font:700 13px var(--display);letter-spacing:.2em;text-transform:uppercase;color:var(--acc)}
#hostp .x{position:absolute;right:12px;top:10px;background:none;border:1px solid #2a3f57;color:var(--soft);border-radius:6px;width:26px;height:26px;cursor:pointer}
#hostp .tabs{display:flex;gap:6px}
#hostp .tabs button{background:#0c1624;border:1px solid #2a3f57;color:var(--soft);border-radius:6px;padding:4px 10px;font:600 11px var(--body);cursor:pointer}
#hostp .tabs button.on{border-color:var(--acc);color:var(--ink)}
.ht{width:100%;border-collapse:collapse;font:11px var(--mono);color:var(--soft)}
.ht th{text-align:left;font:600 9px var(--body);letter-spacing:.08em;text-transform:uppercase;color:#6f86a0;padding:4px 6px;border-bottom:1px solid #1c2b3f}
.ht td{padding:4px 6px;border-bottom:1px solid #111d2b;vertical-align:top}
.ht td b{color:var(--ink)}.ht small{display:block;color:#6f86a0;font-size:10px}
.ht tr.held td{background:rgba(247,189,78,.05)}.ht .empty{color:#6f86a0;text-align:center}
.dec{font:700 9px var(--body);letter-spacing:.08em;text-transform:uppercase;padding:1px 6px;border-radius:4px;border:1px solid}
.dec.admitted{color:#5fce9b;border-color:#5fce9b66}.dec.held{color:#f7bd4e;border-color:#f7bd4e66}
.pol input{width:150px;background:#050b13;border:1px solid #2a3f57;border-radius:4px;color:var(--ink);font:11px var(--mono);padding:3px 5px}
.src{font:700 9px var(--body);text-transform:uppercase;letter-spacing:.08em}.src.default{color:#6f86a0}.src.file{color:#5fd6ff}.src.invalid{color:#ff6b5e}
.hp-sum{display:flex;flex-direction:column;gap:4px;padding:6px 0}.hp-sum small{color:#6f86a0}
.hrow{display:flex;gap:10px;align-items:center}.hbtn{background:linear-gradient(180deg,#1a2b40,#0c1624);border:1px solid #3b5a7a;color:var(--ink);border-radius:5px;padding:4px 10px;font:600 11px var(--body);cursor:pointer}
.perr{font:11px var(--mono);color:#6f86a0}.perr.bad{color:#ff6b5e}
.hlog{font:11px var(--mono);color:var(--soft);display:flex;flex-direction:column;gap:2px}
.prop{display:flex;justify-content:space-between;gap:10px;align-items:center;padding:6px 8px;border:1px solid #1c2b3f;border-radius:6px;font:12px var(--body);color:var(--ink)}
.prop.ok{border-color:#5fce9b66}.prop em{color:#5fce9b;font-size:11px}.never{color:#6f86a0}
/* ---------- help overlay ---------- */''')
R('<div id="help"', '<div id="hostp" role="dialog" aria-label="Host"><div class="box"><button class="x" aria-label="Close">✕</button><h2>dev-server-1 · host</h2><div id="hostpb"></div></div></div>\n<div id="help"')

# ---------- open it from the Host command
R('  if(c2==="help"){$("help").classList.add("on");return;}', '  if(c2==="help"){$("help").classList.add("on");return;}\n  if(c2==="host"){schedTick(false);$("hostp").classList.add("on");paintHostP();return;}')
# operator starts: allowed past the budget, with the warning
R('if(c2==="startz"||c2==="stopz"||c2==="wakez"){', 'if(c2==="startz"||c2==="stopz"||c2==="wakez"){if(c2!=="stopz")operatorStart(Z.members);')
R('if(c2==="pauseall"||c2==="restartall"||c2==="wakeall"){', 'if(c2==="pauseall"||c2==="restartall"||c2==="wakeall"){if(c2==="wakeall")operatorStart(SEL.ds.map(function(x){return x.u;}));')

# ---------- the tick: every 20 s here
R('  simAcc+=dt;if(simAcc>4.5){simAcc=0;simTick();}', '  simAcc+=dt;if(simAcc>4.5){simAcc=0;simTick();}\n  SCHED.next-=dt;if(SCHED.next<=0){SCHED.next=20;schedTick();paintAll(true);}')
# random sim must not wake stopped boxes behind the scheduler's back
R('  var all=DROIDS.filter(function(d){return d.u.state!=="silent"&&d.u.state!=="held";});if(!all.length)return;',
  '  var all=DROIDS.filter(function(d){return d.u.state!=="silent"&&d.u.state!=="held"&&d.u.state!=="asleep";});if(!all.length)return;')

# ---------- labels and member card: show a held box's reason and place in line
R("var sayT=BUSY[u.box]?'<b>✉</b> answering you':",
  "var sayT=BUSY[u.box]?'<b>✉</b> answering you':u.state===\"asleep\"&&u.heldWhy&&near?'<b style=\"color:#f7bd4e\">held · #'+u.heldPos+'</b> '+esc(u.heldWhy.split(\":\")[0]):")
R("var showS=vis&&!!sayT&&(near||u.state===\"silent\"||BUSY[u.box]);", "var showS=vis&&!!sayT&&(near||u.state===\"silent\"||BUSY[u.box]);")
open("index.html", "w").write(s)
print("stage7 ok")
