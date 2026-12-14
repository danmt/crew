/* data.js: where the world's facts come from, and how a unit becomes a droid.

   LIVE: polls GET /api/world/state every 15 s (doc 09 §5.1) and applies it: one crew building per project fleet,
   one droid per staffed member (hired != "no") with a droid role, the three chairs from the chair fleets. A
   collector without /api/world/state yet is read the old way: /api/fleets, then each fleet's /api/fleet.
   Two missed polls: STALE, every droid frozen in its last pose. 401: "unauthorized", never the demo.

   DEMO: the bundled dataset (demo.js), shaped exactly like the API answers and applied through the same
   functions. Served with no collector at all (a static server), or opened inside LIVE as a sandbox from the
   start screen or the World menu: while the sandbox is open every /api request this page makes, app.js's
   included, is answered from the demo store, and every request that would change something is refused with
   "demo: nothing was sent". The layout is never PUT. Leave demo restores the live world. */
var ZONES=[],NEEDS=[],SUST={findings:[],cleared:[]},FLEETS_BY_CHAIR={};
var LEAD={box:"",agent:"",role:"planner",state:"idle",doing:""},SENT={box:"",agent:"",role:"sentinel",state:"idle",doing:""},MECH={box:"",agent:"",role:"mechanic",state:"idle",doing:""};
var CHAIR_OBJ={planner:LEAD,sentinel:SENT,mechanic:MECH};
var DATA={mode:"",sandbox:false,state:null,stale:false,fails:0,store:null,first:true,booted:false,train:{},job:null,host:"",unauth:false,polls:0};
var ZPAL=[0x2f6bff,0xff7a00,0xa23cff,0x00c46a,0xff2457,0x00a8c6,0xffc400,0xe0349b];
var DROLES={builder:1,reviewer:1,triage:1};
function SANDBOX(){return DATA.sandbox||DATA.mode==="demo";}

/* ---- the fetch every /api request goes through while the demo is open ---- */
var FETCH_NET=window.fetch.bind(window);
function apiPath(u){try{var x=new URL(u,location.href);if(x.origin!==location.origin)return null;var m=/^(\/f\/[a-z][a-z0-9-]{0,29})?(\/api\/.*)$/.exec(x.pathname);return m?{fleet:m[1]?m[1].slice(3):"",path:m[2]}:null;}catch(e){return null;}}
function jsonResponse(o,status){return new Response(JSON.stringify(o),{status:status||200,headers:{"content-type":"application/json"}});}
window.fetch=function(input,init){var url=typeof input==="string"?input:input&&input.url,ap=SANDBOX()?apiPath(url):null;
  if(!ap)return FETCH_NET(input,init);
  var method=((init&&init.method)||(input&&input.method)||"GET").toUpperCase();
  if(method!=="GET"&&method!=="HEAD"){demoRefused(ap.path);return Promise.resolve(jsonResponse({error:"demo: nothing was sent",demo:true},403));}
  var a=demoAnswer(ap.fleet,ap.path);return Promise.resolve(a===undefined?jsonResponse({error:"demo: not in the demo dataset"},404):jsonResponse(a));};
var REFT=0;function demoRefused(p){var n=Date.now();if(n-REFT<800)return;REFT=n;toast("Demo: nothing was sent","warn");}
/* the world's own requests; a write carries the floor's header (the collector refuses one without it, doc 09 §8.2) */
function worldFetch(path,opts){opts=opts||{};if(opts.method&&opts.method!=="GET"){opts.headers=Object.assign({"Content-Type":"application/json","X-Crew-Floor":"1"},opts.headers||{});}
  return window.fetch(location.origin+path,opts);}
function demoAnswer(fleet,path){var S=DATA.store;if(!S)return undefined;path=path.replace(/\?.*$/,"");
  if(fleet){if(path==="/api/fleet")return S.fleet[fleet];if(path==="/api/roster")return S.roster[fleet];}
  var host={"/api/world/state":S.state,"/api/world":{world:S.world,etag:S.etag,note:""},"/api/world/activity":{items:S.activity||[],cursor:(S.activity&&S.activity[0]||{}).at||""},"/api/world/train":S.train,"/api/queue":S.queue,"/api/sentinel":S.sentinel,
    "/api/planner":S.planner,"/api/policy":S.policy,"/api/spend":S.spend,"/api/pressure":S.pressure,"/api/host":S.host,"/api/jobs":S.jobs,"/api/flow":S.flow,
    "/api/fleets":{home:S.state.fleets[0].id,fleets:S.state.fleets.map(function(f,i){return {id:f.id,home:!i,url:f.url,members:f.units.length,schedule:f.schedule,planner:f.chair==="planner",chair:f.chair};})},
    "/api/fleet":S.fleet[S.state.fleets[0].id],"/api/roster":S.roster[S.state.fleets[0].id]};
  if(path in host)return host[path];
  if(/^\/api\/(logs|registries|registry|health|credentials|pool|engine|actions|operators|panel|alerts)/.test(path))return {};
  return undefined;}

/* ---- doc 09 §3.3: a unit's served facts -> the droid's behaviour, first match wins ---- */
function behaviour(u){
  /* the collector derives it (WORLD_API.md: behaviour, plate): its word is the word; the rules below are the fallback
     for a collector without the world's fields */
  if(u.behaviour&&u.behaviour!=="training")return {state:u.behaviour,badge:u.plate||""};
  var st=u.status||u.state,it=u.intent,b;
  if(u.ping&&u.ping.wedged)b={state:"silent",badge:"UNREACHABLE"};
  else if(st==="silent")b={state:"silent",badge:"SILENT"};
  else if(st==="offline"&&(it==="stopped"||it==="off-duty"))b={state:"held",badge:it==="stopped"?"STOPPED":"OFF DUTY"};
  else if(st==="offline"&&(u.paused||u.disarmed))b={state:"held",badge:u.paused?"PAUSED":"DISARMED"};
  else if(st==="offline")b={state:"silent",badge:u.note||"OFFLINE"};
  else if(st==="held"||it==="paused")b={state:"held",badge:it==="paused"?"PAUSED":"HELD"};
  else if(st==="stuck")b={state:"working",badge:"STUCK"};
  else if(st==="working")b={state:"working",badge:""};
  else if(st==="limited")b={state:"asleep",badge:"LIMITED"};
  else if(st==="auth")b={state:"held",badge:"LOGIN NEEDED"};
  else if(st==="asleep")b={state:"asleep",badge:u.reason==="awaiting-review"?"IN REVIEW":""};
  else b={state:"idle",badge:st==="waiting"?"WAITING ON A HUMAN":st==="suppressed"?"SUPPRESSED":""};
  if(u.source==="stored"&&b.state==="working")b={state:"idle",badge:"LAST SEEN "+(u.stored_at||"")};
  if(u.stopping)b.badge=(b.badge?b.badge+" · ":"")+"STOPPING";
  return b;}
function unitRole(u){if(u.role)return u.role;var r=u.roles&&u.roles.length===1?u.roles[0]:u.room;return r&&String(r).indexOf(",")<0?r:null;}
function unitDoing(u){var c=u.cur;return c?((c.kind||"")+" "+(c.key||"")).trim():"";}
/* the training phase of a box not hired yet (doc 09 §5.3): the train queue, or the running create job */
function trainPhase(box){var q=DATA.train[box];if(q)return q;var j=DATA.job;if(j&&j.box===box&&j.running)return {phase:"creating",last:j.last,elapsed:j.elapsed};return null;}

/* ---- applying a snapshot: diff by box, change only what changed, never rebuild materials ---- */
function applyState(s){if(!s||!Array.isArray(s.fleets))return;DATA.state=s;DATA.host=(s.host&&s.host.name)||"";
  /* the collector's state carries what else it can: the training queue, Needs you, the seats it keeps */
  if(s.train&&Array.isArray(s.train.queue))trainSet(s.train);
  if(s.needs&&Array.isArray(s.needs.items))NEEDS=s.needs.items;
  if(s.seats)Object.keys(s.seats).forEach(function(fid){var Z=zoneById(fid);if(Z)Object.keys(s.seats[fid]).forEach(function(b){Z.seatPref[b]=s.seats[fid][b];});});
  var cur=s.job&&s.job.current;DATA.job=cur&&(cur.verb==="create"||cur.verb==="hire")?cur:null;
  var proj=s.fleets.filter(function(f){return !f.chair;}),seen={};FLEETS_BY_CHAIR={};
  s.fleets.forEach(function(f){if(f.chair)FLEETS_BY_CHAIR[f.chair]=f;});
  proj.forEach(function(f){seen[f.id]=1;var Z=zoneById(f.id);if(!Z)Z=newZone(f);syncZone(Z,f);});
  ZONES.slice().forEach(function(Z){if(!seen[Z.id])removeZone(Z);});
  HTS.forEach(function(t){var f=FLEETS_BY_CHAIR[t],u=f&&f.units.filter(function(x){return x.hired!=="no";})[0],o=CHAIR_OBJ[t];
    HST[t].has=!!u;if(u){HST[t].q=null;var b=behaviour(u);o.box=u.box;o.agent=u.agent;o.state=b.state==="training"?"idle":b.state;o.badge=b.badge;o.doing=unitDoing(u);o.unit=u;o.fleet=f.id;}
    else{o.box="";o.state="idle";o.doing="";o.unit=null;o.fleet=f?f.id:"";}});
  if(DATA.first&&DATA.layoutReady)DATA.first=false;
  paintAll(true);}
function zoneColour(id,want){if(want!=null)return want;var used=ZONES.map(function(Z){return Z.color;});
  for(var i=0;i<ZPAL.length;i++)if(used.indexOf(ZPAL[i])<0)return ZPAL[i];return ZPAL[bldSeed(id)%ZPAL.length];}
function newZone(f){var lb=(DATA.layout&&DATA.layout.buildings||[]).filter(function(b){return b.type==="crew"&&bFleet(b)===f.id;})[0];
  var Z={id:f.id,repo:f.repos&&f.repos.length===1?f.repos[0]:f.repos&&f.repos.length?f.repos.length+" repositories":"no repository",repos:f.repos||[],
    x:0,z:0,w:ROOM.w,d:ROOM.d,seats:MAXSEATS,color:zoneColour(f.id,lb&&lb.color?parseInt(String(lb.color).replace("#",""),16):null),members:[],queue:[],feed:[],overflow:[],seatPref:{}};
  if(DATA.layout&&DATA.layout.seats&&DATA.layout.seats[f.id])Z.seatPref=Object.assign({},DATA.layout.seats[f.id]);
  else if(DATA.state&&DATA.state.seats&&DATA.state.seats[f.id])Z.seatPref=Object.assign({},DATA.state.seats[f.id]);
  ZONES.push(Z);buildZone(Z,false);return Z;}
function removeZone(Z){Z.members.slice().forEach(function(u){var d=droidOf(u.box);if(d)removeDroid(d);});
  if(Z.B){if(Z.B.placed)unplaceB(Z.B);var i=BLDS.indexOf(Z.B);if(i>=0)BLDS.splice(i,1);if(Z.B.lab)Z.B.lab.remove();if(Z.B.pick)PICK.splice(PICK.indexOf(Z.B.pick),1);}
  ZONES.splice(ZONES.indexOf(Z),1);if(SEL.Z===Z)select("none");}
function droidOf(box){for(var i=0;i<DROIDS.length;i++)if(DROIDS[i].u.box===box)return DROIDS[i];return null;}
function removeDroid(d){var i=DROIDS.indexOf(d);if(i>=0)DROIDS.splice(i,1);d.root.traverse(function(o){var k=PICK.indexOf(o);if(k>=0)PICK.splice(k,1);});
  if(d.root.parent)d.root.parent.remove(d.root);d.label.remove();d.say.remove();if(d.spot)releaseSpot(d);
  if(d.st){d.st.used=null;syncSeat(d.st);}var m=d.Z.members.indexOf(d.u);if(m>=0)d.Z.members.splice(m,1);
  var k2=SEL.ds.indexOf(d);if(k2>=0){SEL.ds.splice(k2,1);if(!SEL.ds.length)select("zone",d.Z);}}
/* the seat a member had (the layout's seats, then the last one this page gave it), else the next free one */
function seatFor(Z,u){var p=Z.seatPref[u.box],st=null;
  if(p==="desk")st=Z.stations[0];else if(p!=null&&Z.stations[+p])st=Z.stations[+p];
  if(st&&(st.used||st.reserved)&&st.used!==u)st=null;
  if(st&&st.kind==="desk"&&u.role!=="triage")st=null;
  return st||pickSeat(Z,u.role);}
function syncZone(Z,f){Z.stale=!!f.stale;Z.error=f.error||"";Z.repoErr=f.repos&&f.repos.length!==1?(f.repos.length?"one repository, not "+f.repos.length:"a repository"):"";
  var want=[],over=[],first=!DATA.booted;
  f.units.forEach(function(u){var r=unitRole(u),b=behaviour(u);
    if(u.hired==="no"){var tp=trainPhase(u.box);if(tp)want.push({u:u,role:r,b:{state:"training",badge:(tp.phase||"training")},train:tp});return;}
    /* the collector seats members (WORLD_API.md): its seat is the seat; null is past the ninth (its overflow) */
    if("seat" in u){if(u.seat===null){over.push({box:u.box,why:"no free seat: a room holds "+MAXSEATS});return;}Z.seatPref[u.box]=u.seat===0?"desk":u.seat;}
    if(!r||!DROLES[r]){over.push({box:u.box,why:u.role_error||(r?"role "+r+" has no droid":"no single role")});return;}
    want.push({u:u,role:r,b:b});});
  var keep={};want.forEach(function(w){keep[w.u.box]=1;});
  Z.members.slice().forEach(function(m){if(!keep[m.box]){var d=droidOf(m.box);if(d)removeDroid(d);else Z.members.splice(Z.members.indexOf(m),1);}});
  Z.stations.forEach(function(st){if(st.reserved&&st.trainBox&&!keep[st.trainBox]){st.reserved=false;st.trainBox=null;syncSeat(st);}});
  want.forEach(function(w){var u=w.u,box=u.box;
    if(w.b.state==="training"){var st0=Z.stations.filter(function(s){return s.trainBox===box;})[0]||seatFor(Z,{box:box,role:w.role});
      if(st0){st0.reserved=true;st0.trainBox=box;st0.trainInfo=w.train;syncSeat(st0);}else over.push({box:box,why:"training · no free seat"});return;}
    var m=Z.members.filter(function(x){return x.box===box;})[0];
    if(m){var was=m.state;m.state=w.b.state;m.badge=w.b.badge;m.doing=unitDoing(u);m.agent=u.agent;m.unit=u;
      if(was!==m.state&&m.state==="silent"){var d0=droidOf(box);if(d0&&Z.placed){var v=new THREE.Vector3();d0.root.getWorldPosition(v);LASTALERT=v.clone();LASTALERT.Z=Z;PINGS.push({x:v.x,z:v.z,t:0});}}return;}
    var st=null,tr=Z.stations.filter(function(s){return s.trainBox===box;})[0];if(tr){tr.reserved=false;tr.trainBox=null;st=tr;}
    st=st||seatFor(Z,{box:box,role:w.role});
    if(!st){over.push({box:box,why:"no free seat: a room holds "+MAXSEATS});return;}
    m={box:box,agent:u.agent,role:w.role,state:w.b.state,badge:w.b.badge,doing:unitDoing(u),unit:u,fleet:Z.id};
    Z.members.push(m);Z.seatPref[box]=st.kind==="desk"?"desk":st.i;addDroid(Z,m,!first&&Z.placed&&Z.rise>=1,st);});
  Z.overflow=over;if(Z.scr)paintScreen(Z);}
function seatAll(Z){/* the layout's seats arrived after the droids: nothing to move, the next hire uses them */}

/* ---- LIVE: polling ---- */
var POLL={state:15000,queue:30000,sentinel:60000,layout:60000};
function pollState(){if(SANDBOX()||document.hidden)return Promise.resolve();
  return worldFetch("/api/world/state").then(function(r){if(r.status===401)throw new Error("unauthorized");if(r.status===404)return stateFromFleets();if(!r.ok)throw new Error("HTTP "+r.status);return r.json();})
    .then(function(s){if(SANDBOX())return;DATA.fails=0;setWorldStale(false);return (s&&s.train?Promise.resolve():pollTrain()).then(function(){applyState(s);});})
    .catch(function(e){if(String(e.message)==="unauthorized"){DATA.unauth=true;worldStatus("unauthorized — reload and sign in",true);return;}
      if(++DATA.fails>=2)setWorldStale(true,e.message);});}
/* a collector without /api/world/state: the fleets list, then each fleet's own snapshot */
function stateFromFleets(){return worldFetch("/api/fleets").then(function(r){if(!r.ok)throw new Error("HTTP "+r.status);return r.json();}).then(function(fl){
  return Promise.all(fl.fleets.map(function(f){return worldFetch((f.home?"":"/f/"+f.id)+"/api/fleet").then(function(r){return r.ok?r.json():{units:[],error:"HTTP "+r.status};}).catch(function(e){return {units:[],error:e.message};})
    .then(function(a){var units=(a.units||[]).map(function(u){u.fleet=f.id;return u;}),repos={};units.forEach(function(u){(u.repos||(u.repo?[u.repo]:[])).forEach(function(r){repos[r]=1;});});
      return {id:f.id,chair:f.chair||"",repos:Object.keys(repos),schedule:f.schedule,url:f.url,stale:!!a.error,error:a.error||"",units:units};});}))
  .then(function(fleets){return {live:true,generated:new Date().toISOString(),fleets:fleets,job:{current:null},fallback:true};});});}
function pollTrain(){return worldFetch("/api/world/train").then(function(r){return r.ok?r.json():{queue:[]};}).catch(function(){return {queue:[]};})
  .then(trainSet);}
/* the training queue by box; the item a stopped queue stopped on keeps its seat until it is retried or removed */
function trainSet(t){DATA.train={};(t.queue||[]).forEach(function(q){if(q.box)DATA.train[q.box]=q;});
  var sp=t.stopped;if(sp&&sp.box)DATA.train[sp.box]=Object.assign({},sp,{phase:"failed"+(sp.error?": "+sp.error:"")});}
function pollNeeds(){if(document.hidden)return;worldFetch("/api/queue").then(function(r){return r.ok?r.json():null;}).then(function(q){if(q)NEEDS=q.items||[];}).catch(function(){});}
function pollSentinel(){if(document.hidden)return;worldFetch("/api/sentinel").then(function(r){return r.ok?r.json():null;}).then(function(a){if(a){SUST.findings=a.findings||[];SUST.cleared=a.cleared||[];}}).catch(function(){});}
function pollLayout(){if(SANDBOX()||document.hidden||WSRV.busy||PLACE)return;wFetch(false).catch(function(){});}
function setWorldStale(on,why){if(DATA.stale===on)return;DATA.stale=on;document.body.classList.toggle("wstale",on);if(on)worldStatus("collector unreachable — every droid frozen at its last snapshot"+(why?" ("+why+")":""),true);}
function worldStatus(msg,bad){var el=$("wstatus");if(!el)return;el.textContent=msg;el.className="wstatus"+(bad?" bad":"");}

/* ---- boot: LIVE when a collector answers, the demo when nothing does ---- */
function dataBoot(){var q=new URLSearchParams(location.search);
  if(q.get("demo")==="1"||location.protocol==="file:")return openDemo(true);
  worldFetch("/api/world/state").then(function(r){if(r.status===401){DATA.unauth=true;throw new Error("unauthorized");}if(r.status===404)return stateFromFleets();if(!r.ok)throw new Error("HTTP "+r.status);return r.json();})
    .then(function(s){DATA.mode="live";return wFetch(false).catch(function(){return null;}).then(function(w){DATA.layout=w;return pollTrain();}).then(function(){
      applyState(s);DATA.booted=true;DATA.layoutReady=true;
      if(DATA.layout&&!wCheck(DATA.layout)){wLoad(DATA.layout,true);WSRV.json=JSON.stringify(wData());}
      else{wLoad({version:WVER,buildings:[],seed:DATA.layout&&DATA.layout.seed!=null?DATA.layout.seed:planetRandom()},true);}
      var placed=BLDS.some(function(B){return B.placed;});if(!placed){wStart(true);}
      hudLive();pollNeeds();pollSentinel();
      setInterval(pollState,POLL.state);setInterval(pollNeeds,POLL.queue);setInterval(pollSentinel,POLL.sentinel);setInterval(pollLayout,POLL.layout);
      document.addEventListener("visibilitychange",function(){if(!document.hidden){pollState();pollLayout();}});});})
    .catch(function(e){if(DATA.unauth){worldStatus("unauthorized — reload and sign in",true);return;}
      /* nothing answers: a static server, development only. The demo, never pretending to be live. */
      openDemo(true);});}
/* the demo: the bundled dataset through the same apply path. In LIVE it is a sandbox that cannot reach crew. */
var LIVE_SAVE=null;
function openDemo(only){var now=Math.floor(Date.now()/1000);DATA.store=demoData(now);
  if(only)DATA.mode="demo";else{DATA.sandbox=true;LIVE_SAVE={layout:JSON.stringify(wData()),etag:WSRV.etag};}
  document.body.classList.add("wdemo");hudDemo(true);
  ZONES.slice().forEach(removeZone);HTS.forEach(function(t){HST[t].has=false;});
  DATA.train={};applyState(DATA.store.state);DATA.booted=true;NEEDS=DATA.store.queue.items||[];SUST.findings=DATA.store.sentinel.findings||[];
  var saved=null;try{saved=JSON.parse(localStorage.getItem(DEMO_LAYOUT_KEY)||"null");}catch(e){}
  wLoad(saved&&!wCheck(saved)&&saved.buildings.length?saved:DATA.store.world,true);DATA.booted=true;
  if(!DATA.demoT)DATA.demoT=setInterval(demoTick,5000);
  toast(only?"No collector answers here: this is the demo dataset":"Demo host: a sandbox · nothing you do here reaches crew","ok");}
function leaveDemo(){if(!DATA.sandbox)return;DATA.sandbox=false;clearInterval(DATA.demoT);DATA.demoT=0;DATA.store=null;document.body.classList.remove("wdemo");hudDemo(false);
  ZONES.slice().forEach(removeZone);HTS.forEach(function(t){HST[t].has=false;});DATA.booted=false;
  pollState().then(function(){DATA.booted=true;var w=LIVE_SAVE&&JSON.parse(LIVE_SAVE.layout);if(w&&!wCheck(w))wLoad(w,true);WSRV.json=JSON.stringify(wData());pollNeeds();pollSentinel();hudLive();
    toast("Back on the host's world","ok");});}
/* the demo's own life (labelled, demo only): now and then a member finishes, or picks up work */
function demoTick(){if(!SANDBOX()||!DATA.store||document.hidden||STRESS)return;var S=DATA.store,all=[];
  S.state.fleets.forEach(function(f){if(f.chair)return;f.units.forEach(function(u){if(u.status==="working"||u.status==="idle")all.push(u);});});
  var u=all[Math.floor(Math.random()*all.length)];if(!u)return;
  if(u.status==="working"){u.status=u.state="idle";u.cur=null;var d=droidOf(u.box);if(d&&d.Z.placed&&!d.Z.B.cons)floatAt(d.root,u.role==="builder"?"+1 PR":u.role==="reviewer"?"+1 review":"+1 ready");}
  else{u.status=u.state="working";u.cur={kind:u.role==="builder"?"build":u.role==="reviewer"?"review":"triage",key:u.repo+"#"+(900+Math.floor(Math.random()*90)),start:Math.floor(Date.now()/1000),timeout:2400};}
  demoDecorate(S);applyState(S.state);}
/* demo training and chairs: written into the demo store, so app.js's panels see them too */
function demoHire(Z,box,role,agent,st){var S=DATA.store;if(!S)return;var f=S.state.fleets.filter(function(x){return x.id===Z.id;})[0];if(!f)return;
  var u=demoUnit(Z.id,f.repos[0],[box,agent||"claude",role,"idle"],Math.floor(Date.now()/1000));f.units.push(u);S.fleet[Z.id].units=f.units;
  var sv=S.world.seats[Z.id]=S.world.seats[Z.id]||{};sv[box]=st.kind==="desk"?"desk":st.i;Z.seatPref[box]=sv[box];demoDecorate(S);applyState(S.state);var d=droidOf(box);if(d)floatAt(d.root,"+1 "+role,"#5fd6ff");}
function demoChair(t){var S=DATA.store;if(!S)return;var f=S.state.fleets.filter(function(x){return x.id===t;})[0];
  if(!f){f={id:t,chair:t,repos:["heavy-duty/log"],schedule:"on",url:"/f/"+t+"/",stale:false,error:"",units:[]};S.state.fleets.push(f);}
  if(!f.units.length)f.units.push(demoUnit(t,f.repos[0],[t,"claude",t,"idle"],Math.floor(Date.now()/1000)));S.fleet[t]={units:f.units};demoDecorate(S);applyState(S.state);}
function dropZone(Z){if(SANDBOX()&&DATA.store){var S=DATA.store;S.state.fleets=S.state.fleets.filter(function(f){return f.id!==Z.id;});demoDecorate(S);applyState(S.state);}}
/* demolish in LIVE: the server first (discharge, fleet rm, the layout), the animation after it answers */
function worldDemolish(B){var id=bKey(B),n=demoN(B);
  var typed=window.prompt("Demolish the "+(B.Z?id+" building":B.name)+"? This deletes the fleet "+id+(n?" and discharges "+n+" member"+(n===1?"":"s")+": their boxes are deleted":"")+(B.Z?"":". Until a new chair is trained there will be no "+(B.t==="planner"?"planner proposals":B.t==="sentinel"?"diagnoses":"remedies"))+".\nType "+id+" to confirm.","");
  if(typed!==id){if(typed!==null)toast("Not demolished: the name did not match","warn");return;}
  worldFetch("/api/world/demolish",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({fleet:id,confirm:id})}).then(function(r){
    return r.json().catch(function(){return {};}).then(function(a){
      if(r.status===404){toast("This collector does not serve /api/world/demolish yet: nothing was deleted","warn");return;}
      if(!r.ok){toast("Not demolished: "+(a.error||"HTTP "+r.status),"bad");return;}
      B.gone=true;wFetch(false).then(function(){demoStart(B);B.gone=false;}).catch(function(){demoStart(B);B.gone=false;});});})
    .catch(function(e){toast("Not demolished: "+e.message,"bad");});}
/* discharge one member in LIVE: crew box rm behind the typed name */
function worldDischarge(fleet,box){var typed=window.prompt("Discharge "+box+"? Its box and everything belonging to it are deleted (its sessions and spend stay as history).\nType "+box+" to confirm.","");
  if(typed!==box){if(typed!==null)toast("Not discharged: the name did not match","warn");return;}
  if(SANDBOX()){var S=DATA.store,f=S&&S.state.fleets.filter(function(x){return x.id===fleet;})[0];if(f){f.units=f.units.filter(function(u){return u.box!==box;});S.fleet[fleet].units=f.units;demoDecorate(S);applyState(S.state);}toast(box+" discharged · demo: nothing was sent","ok");return;}
  worldFetch("/api/world/discharge",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({fleet:fleet,box:box,confirm:box})}).then(function(r){
    return r.json().catch(function(){return {};}).then(function(a){if(r.status===404){toast("This collector does not serve /api/world/discharge yet: nothing was deleted","warn");return;}
      if(!r.ok){toast("Not discharged: "+(a.error||"HTTP "+r.status),"bad");return;}toast(box+" discharged","ok");pollState();});}).catch(function(e){toast("Not discharged: "+e.message,"bad");});}
