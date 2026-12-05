# stage 9: the world around the lead, and the host's own windows.
# World: the lead's bridge holds the centre; the four rooms stand around it (N, W, E, S), empty lots in the corners.
# The camera can pull back far enough to see every fleet at once.
# Host: Scheduler, Policy and Lead are separate commands, each opening its own window (draggable, several at once, Esc closes the top one).
s = open("index.html").read()
def R(a, b, n=1):
    global s
    c = s.count(a)
    assert c == n, (c, a[:90])
    s = s.replace(a, b)

# ---------- the world around the lead
R('{id:"crew",repo:"heavy-duty/crew",x:-31.2,z:-24.5', '{id:"crew",repo:"heavy-duty/crew",x:0,z:-46.3')
R('{id:"site",repo:"la-familia/site",x:0,z:-24.5', '{id:"site",repo:"la-familia/site",x:-31.2,z:0')
R('{id:"box",repo:"heavy-duty/box",x:-31.2,z:24.5', '{id:"box",repo:"heavy-duty/box",x:31.2,z:0')
R('{id:"ceremony",repo:"heavy-duty/ceremony",x:0,z:24.5', '{id:"ceremony",repo:"heavy-duty/ceremony",x:0,z:46.3')
R('var LOTS=[{x:31.2,z:0,w:29.5,d:46.5,repo:"heavy-duty/rig",seats:10}];',
  'var LOTS=[{x:-31.2,z:-46.3,w:29.5,d:43.9,repo:"heavy-duty/rig",seats:10},{x:31.2,z:-46.3,w:29.5,d:43.9,repo:"heavy-duty/drill",seats:10},{x:-31.2,z:46.3,w:29.5,d:43.9,repo:"heavy-duty/ledger",seats:10},{x:31.2,z:46.3,w:29.5,d:43.9,repo:"heavy-duty/radio",seats:10}];')
R('var CAM={target:new THREE.Vector3(0,0,-2),dist:64,goal:null,follow:null};', 'var CAM={target:new THREE.Vector3(0,0,6),dist:190,goal:null,follow:null};')
R('CAM.dist=Math.max(9,Math.min(100,CAM.dist*(1+Math.sign(e.deltaY)*0.1)));', 'CAM.dist=Math.max(9,Math.min(260,CAM.dist*(1+Math.sign(e.deltaY)*0.1)));')
R('CAM.target.x=Math.max(-50,Math.min(50,CAM.target.x));CAM.target.z=Math.max(-66,Math.min(51,CAM.target.z));',
  'CAM.target.x=Math.max(-52,Math.min(52,CAM.target.x));CAM.target.z=Math.max(-78,Math.min(78,CAM.target.z));')
R('MB={x0:-48,x1:48,z0:-67,z1:49.5}', 'MB={x0:-48,x1:48,z0:-72,z1:72}')
R('var cam=new THREE.PerspectiveCamera(38,innerWidth/innerHeight,0.1,400);', 'var cam=new THREE.PerspectiveCamera(38,innerWidth/innerHeight,0.1,700);')
R('new THREE.PlaneGeometry(220,220),new THREE.MeshStandardMaterial({color:0x060b13,roughness:1})', 'new THREE.PlaneGeometry(420,420),new THREE.MeshStandardMaterial({color:0x060b13,roughness:1})')
R('new THREE.GridHelper(220,110,', 'new THREE.GridHelper(420,210,')
R('sc.left=-34;sc.right=34;sc.top=32;sc.bottom=-32;sc.near=1;sc.far=120;', 'sc.left=-60;sc.right=60;sc.top=80;sc.bottom=-80;sc.near=1;sc.far=200;')

# ---------- the windows
R('/* ---------- help overlay ---------- */', r'''/* ---------- host windows: scheduler, policy, lead ---------- */
.win{position:fixed;display:flex;flex-direction:column;max-height:calc(100vh - 150px);background:linear-gradient(180deg,rgba(13,24,40,.97),rgba(6,11,19,.97));border:1px solid #2a3f57;border-radius:12px;box-shadow:0 18px 50px rgba(0,0,0,.6),inset 0 1px 0 rgba(255,255,255,.05);color:var(--ink);overflow:hidden}
.win>header{display:flex;align-items:center;gap:10px;padding:10px 12px 10px 14px;border-bottom:1px solid #1c2b3f;cursor:move;background:linear-gradient(180deg,rgba(255,255,255,.04),transparent);user-select:none}
.win>header h3{margin:0;font:700 12px var(--display);letter-spacing:.2em;text-transform:uppercase;color:var(--wc,var(--acc))}
.win .wic{width:24px;height:24px;border-radius:6px;display:grid;place-items:center;background:rgba(255,255,255,.06);color:var(--wc,var(--acc));font-size:13px}
.win .wsub{flex:1;min-width:0;font:10.5px var(--mono);color:#6f86a0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.win .wx{background:none;border:1px solid #2a3f57;color:var(--soft);border-radius:6px;width:26px;height:26px;cursor:pointer}
.win .wx:hover{border-color:var(--acc);color:var(--ink)}
.win .wb{overflow:auto;padding:14px 16px 16px;display:flex;flex-direction:column;gap:14px}
.win>footer{display:flex;align-items:center;gap:10px;padding:10px 14px;border-top:1px solid #1c2b3f;background:rgba(3,7,13,.6)}
.win h4{margin:0 0 6px;font:700 10px var(--body);letter-spacing:.14em;text-transform:uppercase;color:#8aa0b8;display:flex;align-items:baseline;gap:8px}
.win h4 small{font:500 10px var(--mono);letter-spacing:0;text-transform:none;color:#56708c}
.wbtn{background:linear-gradient(180deg,#1a2b40,#0c1624);border:1px solid #3b5a7a;color:var(--ink);border-radius:6px;padding:5px 11px;font:600 11px var(--body);cursor:pointer;white-space:nowrap}
.wbtn:hover{border-color:var(--acc)}.wbtn.primary{background:linear-gradient(180deg,#245a8a,#123552);border-color:#4f9bd8}.wbtn:disabled{opacity:.4;cursor:default}
.tiles{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px}
.tile{background:#08111d;border:1px solid #1c2b3f;border-radius:8px;padding:9px 11px;display:flex;flex-direction:column;gap:3px;min-width:0}
.tile small{font:600 9px var(--body);letter-spacing:.12em;text-transform:uppercase;color:#6f86a0}
.tile b{font:600 18px var(--mono);color:var(--ink);white-space:nowrap}.tile b i{font-style:normal;font-size:11px;color:#6f86a0}
.tile em{font:normal 10px var(--mono);color:#6f86a0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.meter{display:block;height:5px;border-radius:3px;background:#132033;overflow:hidden}.meter span{display:block;height:100%;border-radius:3px}
.fchip{display:inline-flex;align-items:center;gap:5px;font:600 10px var(--mono);color:var(--fc);border:1px solid color-mix(in srgb,var(--fc) 45%,transparent);background:color-mix(in srgb,var(--fc) 10%,transparent);border-radius:10px;padding:0 7px;line-height:17px}
.fchip::before{content:"";width:6px;height:6px;border-radius:50%;background:var(--fc)}
.qrow{display:grid;grid-template-columns:26px 1fr auto;gap:10px;align-items:start;padding:9px 10px;border:1px solid #1c2b3f;border-radius:8px;background:#08111d}
.qrow+.qrow{margin-top:6px}.qrow.held{border-color:rgba(247,189,78,.35);background:rgba(247,189,78,.04)}.qrow.admitted{border-color:rgba(95,206,155,.3)}
.qpos{width:24px;height:24px;border-radius:50%;display:grid;place-items:center;font:700 11px var(--mono);background:#132033;color:var(--soft)}
.qtop{display:flex;flex-wrap:wrap;align-items:center;gap:6px}.qtop b{font:600 12px var(--mono)}
.qwhy{font:11.5px var(--body);color:var(--soft);margin-top:3px}.qreason{font:10.5px var(--mono);color:#f7bd4e;margin-top:3px}.qrow.admitted .qreason{color:#5fce9b}
.qside{display:flex;flex-direction:column;align-items:flex-end;gap:4px}.qside small{font:10px var(--mono);color:#6f86a0}
.ccls{font:600 9.5px var(--body);color:#9fb3c8;background:#132033;border-radius:4px;padding:1px 6px}.ccls.c0{color:#ff8f7a}.ccls.c1{color:#5fd6ff}.ccls.c3{color:#6f86a0}
.cpri{font:600 10px var(--mono);color:var(--ink)}.cpri i{font-style:normal;color:#5fce9b}
.dec{font:700 9px var(--body);letter-spacing:.08em;text-transform:uppercase;padding:2px 7px;border-radius:4px;border:1px solid}
.dec.admitted{color:#5fce9b;border-color:#5fce9b66}.dec.held{color:#f7bd4e;border-color:#f7bd4e66}
.fgrp{border:1px solid #1c2b3f;border-radius:8px;overflow:hidden}.fgrp+.fgrp{margin-top:6px}
.fhead{display:flex;align-items:center;gap:8px;padding:6px 10px;background:#0b1624;font:10px var(--mono);color:#6f86a0}
.arow{display:grid;grid-template-columns:150px 1fr 104px 44px 70px;gap:8px;align-items:center;padding:5px 10px;border-top:1px solid #111d2b;font:11px var(--mono);color:var(--soft)}
.arow b{color:var(--ink);font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.arow span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.arow em{font-style:normal;font-size:9.5px;color:#6f86a0;text-align:right}
.arow.lead{background:rgba(255,176,80,.05)}.arow.lead b{color:#ffb050}
.tl{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:4px;font:11px var(--mono);color:var(--soft)}
.tl li{display:flex;gap:8px}.tl li::before{content:"▲";color:#5fce9b;font-size:9px;line-height:16px}.tl li.down::before{content:"▼";color:#ff8f7a}.tl li small{color:#56708c}
.empty{padding:16px;text-align:center;font:11.5px var(--body);color:#6f86a0;border:1px dashed #1c2b3f;border-radius:8px}
.pol{display:grid;grid-template-columns:1fr 230px;gap:16px;align-items:start}
.hpSec{border:1px solid #1c2b3f;border-radius:8px;overflow:hidden}.hpSec+.hpSec{margin-top:10px}
.hpSec>div:first-child{padding:8px 12px;background:#0b1624;font:700 10px var(--body);letter-spacing:.14em;text-transform:uppercase;color:#8aa0b8}.hpSec>div:first-child small{display:block;margin-top:2px;font:500 10.5px var(--body);letter-spacing:0;text-transform:none;color:#6f86a0}
.hpRow{display:grid;grid-template-columns:1fr 196px;gap:10px;padding:8px 12px;border-top:1px solid #111d2b;align-items:start}
.hpRow code{font:600 11px var(--mono);color:var(--ink)}.hpRow .hpK small{display:block;font:10.5px var(--body);color:#6f86a0;margin-top:2px}
.hpV{display:flex;flex-direction:column;gap:3px}.hpV>div{display:flex;gap:6px;align-items:center}
.hpV input{flex:1;min-width:0;background:#050b13;border:1px solid #2a3f57;border-radius:5px;color:var(--ink);font:12px var(--mono);padding:5px 7px}
.hpV input:focus{outline:none;border-color:var(--acc)}.hpRow.dirty input{border-color:#5fd6ff}.hpRow.bad input{border-color:#ff6b5e}
.hpV em{font:normal 10px var(--mono);color:#ff6b5e;min-height:0}
.src{font:700 8.5px var(--body);text-transform:uppercase;letter-spacing:.08em;border-radius:3px;padding:1px 5px;border:1px solid}.src.default{color:#6f86a0;border-color:#2a3f57}.src.file{color:#5fd6ff;border-color:#5fd6ff55}.src.invalid{color:#ff6b5e;border-color:#ff6b5e66}.src.edited{color:#f7bd4e;border-color:#f7bd4e66}
.hpSide{position:sticky;top:0;display:flex;flex-direction:column;gap:8px}.hpSide .tile b{font-size:16px}
.warnbar{border:1px solid rgba(255,107,94,.45);background:rgba(255,107,94,.07);border-radius:8px;padding:8px 11px;font:11.5px var(--body);color:#ffb4aa}
.pstat{flex:1;font:11px var(--mono);color:#6f86a0}.pstat.bad{color:#ff6b5e}.pstat.dirty{color:#f7bd4e}
.lhero{display:flex;gap:14px;align-items:center;padding:12px;border:1px solid rgba(255,176,80,.35);border-radius:10px;background:linear-gradient(135deg,rgba(255,176,80,.1),rgba(255,176,80,.02))}
.lcrest{width:46px;height:46px;border-radius:50%;display:grid;place-items:center;font-size:22px;color:#ffb050;border:2px solid rgba(255,176,80,.6);box-shadow:0 0 18px rgba(255,176,80,.25) inset}
.lname{font:700 14px var(--display);letter-spacing:.12em;color:#ffd7a0}.lname small{font:500 10.5px var(--mono);letter-spacing:0;color:#a08560;margin-left:6px}
.ldo{font:12px var(--body);color:var(--soft);margin-top:4px;display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.lgrid{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.chips{display:flex;flex-wrap:wrap;gap:6px}.chips span{font:11px var(--mono);color:var(--soft);border:1px solid #2a3f57;border-radius:12px;padding:2px 9px;background:#08111d}.chips.muted span{color:#6f86a0;border-style:dashed}
.prop{display:flex;justify-content:space-between;gap:12px;align-items:center;padding:9px 11px;border:1px solid #1c2b3f;border-radius:8px;font:12px var(--body);color:var(--ink);background:#08111d}
.prop+.prop{margin-top:6px}.prop b{font:600 11px var(--mono);color:#ffb050;margin-right:6px}.prop.ok{border-color:#5fce9b66}.prop em{color:#5fce9b;font-size:11px;font-style:normal;white-space:nowrap}
.slot.on{border-color:var(--acc);box-shadow:inset 0 0 12px color-mix(in srgb,var(--acc) 45%,transparent),0 3px 0 #03070c}
@media (max-width:900px){.pol{grid-template-columns:1fr}.tiles{grid-template-columns:repeat(2,1fr)}.arow{grid-template-columns:1fr 1fr}}
/* ---------- help overlay ---------- */''')

R('/* ---------------- selection: none → room → member, Esc goes back up ---------------- */', r'''/* ---------------- host windows ---------------- */
var WINS={},WZ=20,PEND={},WTICK=0;
var WDEF={sched:{t:"Scheduler",ic:"◷",w:780},policy:{t:"Policy",ic:"⚙",w:860},lead:{t:"The lead",ic:"★",w:580,c:"#ffb050"}};
function anyWin(){return Object.keys(WINS).length>0;}
function openWin(id){if(WINS[id]){focusWin(WINS[id]);return;}schedTick(false);
  var d=WDEF[id],el=document.createElement("div"),n=Object.keys(WINS).length,w=Math.min(d.w,innerWidth-40);
  el.className="win win-"+id;el.style.width=w+"px";if(d.c)el.style.setProperty("--wc",d.c);
  el.style.left=Math.max(20,Math.min(innerWidth-w-20,(innerWidth-w)/2+n*34))+"px";el.style.top=(64+n*30)+"px";
  el.innerHTML='<header data-wdrag="'+id+'"><span class="wic">'+d.ic+'</span><h3>'+d.t+'</h3><span class="wsub"></span><span class="wact"></span><button class="wx" data-wclose="'+id+'" aria-label="Close" title="Close (Esc)">✕</button></header><div class="wb"></div><footer></footer>';
  el.addEventListener("pointerdown",function(){focusWin(WINS[id]);});
  document.body.appendChild(el);WINS[id]={el:el,id:id};focusWin(WINS[id]);paintWin(id);paintCard();}
function focusWin(w){if(w)w.el.style.zIndex=++WZ;}
function closeWin(id){var w=WINS[id];if(!w)return;w.el.remove();delete WINS[id];if(id==="policy")PEND={};paintCard();}
function closeTopWin(){var top=null;for(var k in WINS)if(!top||+WINS[k].el.style.zIndex>+top.el.style.zIndex)top=WINS[k];if(!top)return false;closeWin(top.id);return true;}
function paintWins(){for(var k in WINS)paintWin(k);}
function paintWin(id,rebuild){var w=WINS[id];if(!w)return;
  if(id==="policy"&&w.built&&!rebuild){policyLive();return;}
  var r=id==="sched"?winSched():id==="policy"?winPolicy():winLead(),b=w.el.querySelector(".wb"),st=b.scrollTop,f=w.el.querySelector("footer");
  w.el.querySelector(".wsub").innerHTML=r.sub;w.el.querySelector(".wact").innerHTML=r.act||"";b.innerHTML=r.body;b.scrollTop=st;f.innerHTML=r.foot||"";f.style.display=r.foot?"":"none";w.built=true;
  if(id==="policy")policyLive();}
function tileH(l,v,sub,frac,c){return '<div class="tile"><small>'+l+'</small><b>'+v+'</b>'+(frac!=null?'<i class="meter"><span style="width:'+Math.max(0,Math.min(100,frac*100)).toFixed(0)+'%;background:'+(frac>1?"#ff6b5e":c)+'"></span></i>':'')+'<em>'+sub+'</em></div>';}
function fleetColor(f){if(f==="lead")return "#ffb050";for(var i=0;i<ZONES.length;i++)if(ZONES[i].id===f)return hex(ZONES[i].color);return "#6f86a0";}
function fchip(f){return '<span class="fchip" style="--fc:'+fleetColor(f)+'">'+esc(f)+'</span>';}
function schedSub(){return 'tick '+SCHED.tick+' · next in '+Math.max(0,Math.ceil(SCHED.next))+' s · every 5 min on a real host · admission by resources';}
/* the scheduler: four numbers, the line, who is awake by fleet, what it just did */
function winSched(){var B=SCHED.B||budget(),m=SCHED.mem||{awake:0},c=SCHED.cpu||{awake:0},held=SCHED.queue.filter(function(q){return q.decision==="held";}).length,adm=SCHED.queue.length-held;
  var h='<div class="tiles">'+tileH("Memory awake",m.awake.toFixed(0)+'<i> / '+B.memory.toFixed(1)+' GiB</i>',"budget after the host's reserve",m.awake/(B.memory||1),"#5fce9b")
    +tileH("CPU awake",c.awake+'<i> / '+B.cpus+'</i>',pk("HOST_CPU_RATIO_PCT")+"% of "+B.host_cpus+" cpus",c.awake/(B.cpus||1),"#5fd6ff")
    +tileH("Awake boxes",SCHED.awake.length+'<i> '+(B.max===Infinity?"no cap":"of "+B.max)+'</i>',"the lead's always among them",B.max===Infinity?null:SCHED.awake.length/B.max,"#9fb3c8")
    +tileH("Waiting",held+'<i> held</i>',adm+" admitted on tick "+SCHED.tick,null)+'</div>';
  h+='<div><h4>The line<small>class → priority (aging lifts it) → furthest under its share → time waited → roster</small></h4>'+(SCHED.queue.length?SCHED.queue.map(function(q){
    return '<div class="qrow '+q.decision+'"><span class="qpos">'+q.position+'</span><div><div class="qtop"><b>'+esc(q.box)+'</b>'+fchip(q.fleet)+'<span class="ccls c'+q.class+'">'+q.class+' · '+CLASSN[q.class]+'</span><span class="cpri">'+q.priority+(q.effective!==q.priority?' <i>→ '+q.effective+'</i>':'')+'</span></div><div class="qwhy">'+esc(q.why)+'</div><div class="qreason">'+esc(q.reason)+'</div></div><div class="qside"><span class="dec '+q.decision+'">'+q.decision+'</span><small>waited '+q.waited+'</small><small>'+q.memory+' GiB</small></div></div>';}).join(""):'<div class="empty">Nobody is waiting to wake.</div>')+'</div>';
  var by={};SCHED.awake.forEach(function(a){(by[a.fleet]=by[a.fleet]||[]).push(a);});var order=["lead"].concat(ZONES.map(function(Z){return Z.id;})).filter(function(f){return by[f];});
  h+='<div><h4>Awake<small>each box kept for a class and a priority · idle boxes ranked clearly below a waiting one are drained and stopped</small></h4>'+order.map(function(f){var l=by[f],mm=0;l.forEach(function(a){mm+=a.memory;});
    return '<div class="fgrp"><div class="fhead">'+fchip(f)+'<span>'+l.length+' box'+(l.length>1?"es":"")+' · '+mm+' GiB</span></div>'+l.map(function(a){var lead=a.fleet==="lead";
      return '<div class="arow'+(lead?" lead":"")+'"><b>'+esc(a.box)+'</b><span>'+(lead?"always admitted first · never stopped":a.class+' · '+CLASSN[a.class]+' · '+a.priority+' · '+esc(a.why))+'</span><span>'+a.memory+' GiB · '+a.cpu+' cpu</span><span>'+a.since+'</span><em>'+(a.byHand?"by hand":a.by_tick?"by tick":"")+'</em></div>';}).join("")+'</div>';}).join("")+'</div>';
  h+='<div><h4>Recent decisions</h4>'+(SCHED.log.length?'<ol class="tl">'+SCHED.log.slice(0,8).map(function(l){return '<li class="'+(/stopped/.test(l)?"down":"")+'">'+esc(l)+'</li>';}).join("")+'</ol>':'<div class="empty">No starts or stops yet.</div>')+'</div>';
  return {sub:schedSub(),act:'<button class="wbtn" data-wcmd="tick">Run a tick now</button>',body:h};}
/* policy: the keys in four groups, checked as you type; the budget they yield, live, beside them */
var PGROUPS=[["Memory and CPU","What the host keeps for itself, and how far its CPUs are shared",["HOST_MEMORY_RESERVE","HOST_MEMORY_RESERVE_PCT","HOST_CPU_RATIO_PCT","HOST_DISK_RESERVE"]],
  ["Admission","Who wakes, and how fairly",["HOST_MAX_RUNNING","HOST_SHARES","HOST_AGING_TICKS","HOST_MIN_STAY_TICKS","HOST_LIMITED_RETRY_S"]],
  ["The lead","How far it may act on its own, and when it plans",["LEAD_AUTONOMY","LEAD_PLAN_HOUR"]],["Triage","Whose issues every triage treats as its own",["TRUSTED_MINTERS"]]];
function pkey(k){return POLICY.keys.filter(function(q){return q.key===k;})[0];}
function winPolicy(){var bad=POLICY.keys.filter(function(q){return q.source==="invalid";});
  var h=(bad.length?'<div class="warnbar">host.conf has '+bad.length+' value'+(bad.length>1?"s":"")+' it can\'t read: '+bad.map(function(q){return '<b>'+q.key+'="'+esc(q.bad)+'"</b>';}).join(", ")+' — read as the default. Saving writes the value shown.</div>':'');
  h+='<div class="pol"><div>'+PGROUPS.map(function(g){return '<div class="hpSec"><div>'+g[0]+'<small>'+g[1]+'</small></div>'+g[2].map(function(k){var q=pkey(k);
    return '<div class="hpRow" data-prow="'+k+'"><div class="hpK"><code>'+k+'</code><small>'+esc(q.hint)+' · default '+esc(q.def)+'</small></div><div class="hpV"><div><input data-pkey="'+k+'" value="'+esc(PEND[k]!=null?PEND[k]:q.value)+'" spellcheck="false" autocomplete="off"><span class="src '+q.source+'" data-psrc="'+k+'">'+q.source+'</span></div><em data-perr="'+k+'"></em></div></div>';}).join("")+'</div>';}).join("")+'</div>';
  h+='<div class="hpSide"><h4>The budget it yields</h4><div id="pbud"></div></div></div>';
  return {sub:esc(POLICY.file)+' · every pair checked before any is written',body:h,foot:'<span class="pstat" id="pstat"></span><button class="wbtn" data-wcmd="revert">Revert</button><button class="wbtn primary" data-wcmd="save" id="psave">Save to host.conf</button>'};}
function pendVal(k){var q=pkey(k);return PEND[k]!=null?PEND[k]:q.value;}
function policyLive(){var w=WINS.policy;if(!w)return;var nd=0,nb=0;
  POLICY.keys.forEach(function(q){var row=w.el.querySelector('[data-prow="'+q.key+'"]');if(!row)return;var v=pendVal(q.key),e=checkKey(q.key,v),dirty=String(v).trim()!==q.value;
    row.classList.toggle("bad",!!e);row.classList.toggle("dirty",dirty&&!e);w.el.querySelector('[data-perr="'+q.key+'"]').textContent=e?"needs "+e:"";
    var sp=w.el.querySelector('[data-psrc="'+q.key+'"]');sp.className="src "+(dirty?"edited":q.source);sp.textContent=dirty?"edited":q.source;if(dirty)nd++;if(e)nb++;});
  var ok=function(k){return !checkKey(k,pendVal(k));},get=function(k){return ok(k)?pendVal(k):pkey(k).def;};
  var hm=HOST.mem.total,res=parseSize(get("HOST_MEMORY_RESERVE"))+hm*(+get("HOST_MEMORY_RESERVE_PCT"))/100,mem=Math.max(0,hm-res),cpus=HOST.cpu.total*(+get("HOST_CPU_RATIO_PCT"))/100,mx=get("HOST_MAX_RUNNING"),aw=SCHED.mem?SCHED.mem.awake:0;
  var pb=w.el.querySelector("#pbud");if(pb)pb.innerHTML=tileH("Memory for awake boxes",mem.toFixed(1)+'<i> GiB</i>',"of "+hm+" GiB · "+aw+" GiB awake now",aw/(mem||1),"#5fce9b")+tileH("CPUs shared",cpus+'<i> cpus</i>',get("HOST_CPU_RATIO_PCT")+"% of "+HOST.cpu.total,null)
    +tileH("Ceiling",mx==="none"?"none":mx+'<i> boxes</i>',"awake at once",null)+tileH("Shares",esc(get("HOST_SHARES")),"weight 1 for any fleet not named",null)+tileH("Lead plans",get("LEAD_PLAN_HOUR")+':00',"autonomy "+esc(get("LEAD_AUTONOMY")),null);
  var st=w.el.querySelector("#pstat");st.className="pstat"+(nb?" bad":nd?" dirty":"");st.textContent=nb?nb+" value"+(nb>1?"s":"")+" to fix before saving":nd?nd+" change"+(nd>1?"s":"")+" not saved":"No changes";
  w.el.querySelector("#psave").disabled=!!nb||!nd&&!POLICY.keys.some(function(q){return q.source==="invalid";});}
document.addEventListener("input",function(e){var k=e.target&&e.target.dataset&&e.target.dataset.pkey;if(!k||!WINS.policy)return;PEND[k]=e.target.value;policyLive();});
/* the lead: who it is, what it's doing, what wakes it, what waits for you, what it never does */
function winLead(){var open=LEAD.proposals.filter(function(p){return !p.approved;}).length;
  var h='<div class="lhero"><div class="lcrest">★</div><div style="flex:1;min-width:0"><div class="lname">ADMIRAL LD-01<small>the lead · one per host · fleet lead</small></div><div class="ldo">'+pill(LEAD.state)+'<span>'+esc(LEAD.doing)+'</span></div></div></div>';
  h+='<div class="lgrid">'+tileH("Last decision",'<span style="font:600 12px/1.35 var(--body);white-space:normal;display:block">'+esc(LEAD.lastDecision)+'</span>',"recorded in heavy-duty/log, label decision",null)
    +tileH("Autonomy",esc(pk("LEAD_AUTONOMY")),pk("LEAD_AUTONOMY")==="propose"?"moves one step itself · bigger ones come to you":"acts directly, records each decision",null)+'</div>';
  h+='<div><h4>Wakes on</h4><div class="chips"><span>escalation#&lt;repo&gt;#&lt;n&gt;</span><span>log#&lt;n&gt;</span><span>plan#daily · '+esc(pk("LEAD_PLAN_HOUR"))+':00</span><span>a Message from you</span><span>Monday digest</span></div></div>';
  h+='<div><h4>Proposals<small>'+(open?open+' wait for you · ':'')+'heavy-duty/log · Approve adds the approved label; its next wake carries it out</small></h4>'+LEAD.proposals.map(function(p,i){
    return '<div class="prop'+(p.approved?' ok':'')+'"><span><b>log#'+p.n+'</b>'+esc(p.what)+'</span>'+(p.approved?'<em>✓ approved</em>':'<button class="wbtn primary" data-wcmd="approve:'+i+'">Approve</button>')+'</div>';}).join("")+'</div>';
  h+='<div><h4>Never</h4><div class="chips muted"><span>makes items ready</span><span>assigns</span><span>reviews</span><span>merges</span><span>cuts releases</span><span>starts, stops or sizes boxes</span><span>changes policy or credentials</span></div></div>';
  return {sub:'always admitted first · never stopped for room · its memory comes off the budget first',act:'<button class="wbtn" data-wcmd="findlead">Find on the map</button>',body:h};}
document.addEventListener("click",function(e){var t=e.target.closest&&e.target.closest("[data-wclose],[data-wcmd]");if(!t)return;
  if(t.dataset.wclose)return closeWin(t.dataset.wclose);
  var c=t.dataset.wcmd;
  if(c==="tick"){schedTick();SCHED.next=20;paintAll(true);return;}
  if(c==="findlead"){if(LD){CAM.follow=LD;}else{CAM.goal=new THREE.Vector3(BRIDGE.x,0,BRIDGE.z+1);CAM.follow=null;}CAM.dist=Math.min(CAM.dist,16);return;}
  if(c==="revert"){PEND={};paintWin("policy",true);return;}
  if(c==="save"){var set={};POLICY.keys.forEach(function(q){var v=pendVal(q.key);if(String(v).trim()!==q.value||q.source==="invalid")set[q.key]=v;});
    var r=postPolicy(set);if(!r.ok){toast(r.error,"bad");return;}PEND={};toast("host.conf: "+Object.keys(set).join(", ")+" written","ok");schedTick();paintWin("policy",true);paintAll(true);return;}
  if(c.indexOf("approve:")===0){var p=LEAD.proposals[+c.slice(8)];p.approved=true;toast("log#"+p.n+" approved · the lead carries it out on its next wake","ok");paintWin("lead");return;}});
/* drag a window by its header */
var WDRAG=null;
document.addEventListener("pointerdown",function(e){var h=e.target.closest&&e.target.closest("[data-wdrag]");if(!h||e.target.closest("button"))return;var w=WINS[h.dataset.wdrag];if(!w)return;
  WDRAG={w:w,x:e.clientX,y:e.clientY,l:w.el.offsetLeft,t:w.el.offsetTop};e.preventDefault();});
document.addEventListener("pointermove",function(e){if(!WDRAG)return;var el=WDRAG.w.el;el.style.left=Math.max(-el.offsetWidth+120,Math.min(innerWidth-120,WDRAG.l+e.clientX-WDRAG.x))+"px";el.style.top=Math.max(44,Math.min(innerHeight-60,WDRAG.t+e.clientY-WDRAG.y))+"px";});
document.addEventListener("pointerup",function(){WDRAG=null;});
''' + '/* ---------------- selection: none → room → member, Esc goes back up ---------------- */')

# ---------- commands: three buttons instead of one Host
R('s=[{cmd:"host",key:"h",ic:"▣",label:"Host"},', 's=[{cmd:"win:sched",key:"h",ic:"◷",label:"Scheduler"},{cmd:"win:policy",key:"p",ic:"⚙",label:"Policy"},{cmd:"win:lead",key:"l",ic:"★",label:"Lead"},')
R('"vault":["Vault","The engine\'s App, the pool, the radio."],',
  '"vault":["Vault","The engine\'s App, the pool, the radio."],"win:sched":["Scheduler","Who is awake, who waits and why. The host ticks every 5 minutes."],"win:policy":["Policy","host.conf: reserves, sharing, caps, the lead\'s autonomy."],"win:lead":["Lead","The host\'s one lead: what it does, what waits for your approval."],')
R("""return '<button class="slot '+(s.cls||"")+'" data-cmd""", """return '<button class="slot '+(s.cls||"")+(s.cmd.indexOf("win:")===0&&WINS[s.cmd.slice(4)]?" on":"")+'" data-cmd""")
R('  if(c2==="host"){schedTick(false);$("hostp").classList.add("on");paintHostP();return;}', '  if(c2.indexOf("win:")===0){var wi=c2.slice(4);if(WINS[wi])closeWin(wi);else openWin(wi);return;}')
R('function openLead(){HOSTTAB="lead";schedTick(false);$("hostp").classList.add("on");paintHostP();}', 'function openLead(){openWin("lead");}')
R('if(manual!==false&&$("hostp")&&$("hostp").classList.contains("on"))paintHostP();', 'if(manual!==false)paintWins();')
R('if(LEAD.state!==was&&$("hostp")&&$("hostp").classList.contains("on")&&HOSTTAB==="lead")paintHostP();', 'if(LEAD.state!==was&&WINS.lead)paintWin("lead");')
R('  if(!LD)return;LD.t+=dt;ldPlan();', '  WTICK+=dt;if(WTICK>1){WTICK=0;if(WINS.sched)WINS.sched.el.querySelector(".wsub").innerHTML=schedSub();}\n  if(!LD)return;LD.t+=dt;ldPlan();')
# Esc closes the top window first
R('  if(k==="escape"){back();return;}', '  if(k==="escape"){if(closeTopWin())return;back();return;}')
R("requestAnimationFrame(frame);\n})();\n</script>", "(function(){var m=location.hash.match(/^#lead(?:@(\\d+))?$/);if(m){CAM.target.set(BRIDGE.x,0,BRIDGE.z);CAM.dist=m[1]?+m[1]:16;var iv=setInterval(function(){if(LD){CAM.follow=LD;clearInterval(iv);}},300);}})();\nrequestAnimationFrame(frame);\n})();\n</script>")
open("index.html", "w").write(s)
print("stage9 ok")
