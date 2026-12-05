/* layout.js: the world as data (doc 06, doc 09 §4.2 and §6). The layout document is
     {version:1, seed, biome, buildings:[{type, fleet, x, z, rot, built_at}], seats:{fleet:{box:slot|"desk"}}}
   in build order. LIVE owns it on the server: GET /api/world reads it with its etag, PUT /api/world writes the
   whole document back with that etag (409: someone else moved it; we reload theirs). The demo sandbox keeps its
   own copy in memory and in localStorage "fleetworld.demo.v1" and never writes to the server. */
var WGAP=1,BORDER={planner:0,sentinel:1,mechanic:2,crew:3},WVER=1;
var DEMO_LAYOUT_KEY="fleetworld.demo.v1";
/* the layout as last read from (or written to) the server: its JSON and etag */
var WSRV={json:"",etag:"",busy:false,t:0,gone:[],seats:{}};
function bKey(B){return B.Z?B.Z.id:B.t;}
function wData(){var o={version:WVER,seed:PLANET.seed,biome:PLANET.biome,
  buildings:BLDS.filter(function(B){return B.placed&&!B.demo;}).sort(function(a,b){return BORDER[a.t]-BORDER[b.t];}).map(function(B){
    var b={type:B.t,fleet:bKey(B),x:B.x,z:B.z,rot:B.r*90};if(B.Z&&B.Z.color!=null)b.color=hex(B.Z.color);b.built_at=B.builtAt||isoNow();
    /* a building still going up says so (the collector's `build`, doc 06); a finished one drops it */
    if(B.cons)b.build=0;return b;})};
  /* seats: the collector assigns them (WORLD_API.md, decision 2), so LIVE writes back exactly the seats it read;
     the sandbox keeps the ones it gave */
  if(!SANDBOX()){o.seats=JSON.parse(JSON.stringify(WSRV.seats||{}));WSRV.gone.forEach(function(b){o.buildings.push(b);});return o;}
  o.seats={};ZONES.forEach(function(Z){if(!Z.placed)return;var m={};Z.stations.forEach(function(st){if(st.used)m[st.used.box]=st.kind==="desk"?"desk":st.i;});if(Object.keys(m).length)o.seats[Z.id]=m;});
  /* buildings the page could not draw (their fleet is gone) are kept as they were: the page never drops them */
  WSRV.gone.forEach(function(b){o.buildings.push(b);});
  return o;}
function isoNow(){return new Date().toISOString().replace(/\.\d+Z$/,"Z");}
function wSave(){var o=wData(),j=JSON.stringify(o);
  if(SANDBOX()){try{localStorage.setItem(DEMO_LAYOUT_KEY,j);}catch(e){}return;}
  /* LIVE: only a change of layout is written, never a construction tick */
  if(j===WSRV.json||!WSRV.loaded)return;clearTimeout(WSRV.t);WSRV.t=setTimeout(wPut,600);}
function wPut(){if(SANDBOX()||WSRV.busy)return;var o=wData(),j=JSON.stringify(o);if(j===WSRV.json)return;WSRV.busy=true;
  worldFetch("/api/world",{method:"PUT",headers:{"Content-Type":"application/json"},body:JSON.stringify({world:o,etag:WSRV.etag})}).then(function(r){
    return r.json().catch(function(){return {};}).then(function(a){WSRV.busy=false;
      if(r.status===409){toast("The world changed elsewhere: loading the host's layout","warn");wFetch(true);return;}
      if(r.status===404){toast("This collector does not serve /api/world yet: the layout is not saved","warn");WSRV.loaded=false;return;}
      if(!r.ok){toast("The layout was not saved: "+(a.error||"HTTP "+r.status)+" · showing the host's layout","bad");wFetch(true);return;}
      WSRV.json=j;WSRV.etag=a.etag||WSRV.etag;if(a.world&&a.world.seats)WSRV.seats=a.world.seats;});
  }).catch(function(e){WSRV.busy=false;toast("The layout was not saved: "+e.message,"bad");});}
/* read the host's layout; apply it when it changed (another tab, another operator) */
function wFetch(apply){return worldFetch("/api/world").then(function(r){if(r.status===404)return null;if(!r.ok)throw new Error("HTTP "+r.status);return r.json();}).then(function(a){
    if(!a){WSRV.loaded=false;return null;}var w=a.world||{version:WVER,buildings:[]};
    if(a.etag===WSRV.etag&&!apply)return w;WSRV.etag=a.etag||"";WSRV.loaded=true;WSRV.seats=w.seats||{};
    if(apply||WSRV.json===""){wLoad(w,true);WSRV.json=JSON.stringify(wData());}
    return w;});}
function zoneById(id){for(var i=0;i<ZONES.length;i++)if(ZONES[i].id===id)return ZONES[i];return null;}
function bFleet(b){return b.fleet||b.zone||b.type;}
function bFor(t,fid){if(t==="crew"){var Z=zoneById(fid);return Z?Z.B:null;}return hostEnsure(t);}
/* check a world before loading it: a known version, known types, numbers within the terrain, one building per
   fleet, the build order, no overlap closer than WGAP. A crew building whose fleet is gone is not an error: it is
   kept aside (WSRV.gone), shown in the builder, and written back unchanged. */
function wCheck(o){if(!o||!Array.isArray(o.buildings))return "no buildings list";if(o.version!=null&&+o.version>WVER)return "version "+o.version+" is newer than this page reads ("+WVER+")";
  var seen={},ps=[],l=o.buildings;
  for(var i=0;i<l.length;i++){var b=l[i];if(!b||!(b.type in BORDER))return "building "+(i+1)+": unknown type "+(b&&b.type);
    if(!isFinite(b.x)||!isFinite(b.z)||Math.abs(b.x)>TER||Math.abs(b.z)>TER)return "building "+(i+1)+": position out of the terrain";
    if(b.type==="crew"&&!zoneById(bFleet(b)))continue;
    var key=b.type==="crew"?"crew:"+bFleet(b):b.type;if(seen[key])return "two buildings for "+key;seen[key]=1;
    var L=b.type==="crew"?LAYOUT:HL[b.type],P=tPoly(L.footprint,+b.x,+b.z,Math.round((+b.rot||0)/90));
    for(var j=0;j<ps.length;j++)if(polyDist(P,ps[j][1])<WGAP-.01)return ps[j][0]+" and "+key+" overlap ("+WGAP+" m apart at least)";ps.push([key,P]);}
  if(seen.sentinel&&!seen.planner||seen.mechanic&&!seen.sentinel||Object.keys(seen).some(function(k){return /^crew:/.test(k);})&&!seen.mechanic)return "the build order is planner, sentinel, mechanic, then crews";
  return "";}
function wLoad(o,quiet){var why=wCheck(o);if(why){toast("That world can't load: "+why,"bad");return false;}
  if(PLACE)wbCancel();BLDS.slice().forEach(unplaceB);
  WSRV.gone=o.buildings.filter(function(b){return b.type==="crew"&&!zoneById(bFleet(b));});
  var seats=o.seats||{};ZONES.forEach(function(Z){Z.seatPref=seats[Z.id]||{};});
  var now=Date.now();
  o.buildings.slice().sort(function(a,b){return BORDER[a.type]-BORDER[b.type];}).forEach(function(b){var B=bFor(b.type,bFleet(b));if(!B)return;placeB(B,+b.x,+b.z,Math.round((+b.rot||0)/90));B.builtAt=b.built_at||null;});
  planetSet(o.seed!=null?+o.seed:bldSeed("world:"+JSON.stringify(o.buildings)),o.biome);
  BLDS.forEach(function(B){if(B.cons||B.demo)consClear(B);});
  /* construction is presentational: a building written less than CONS_S ago is still going up */
  o.buildings.forEach(function(b){var B=bFor(b.type,bFleet(b));if(!B||!B.placed)return;var p=b.build!=null?+b.build:b.built_at?(now-Date.parse(b.built_at))/1000/CONS_S:1;if(p<1)consStart(B,Math.max(0,p));});
  ZONES.forEach(function(Z){if(Z.placed)seatAll(Z);});
  select("none");homeView(true);if(typeof wbPaint==="function")wbPaint();
  if(!quiet)toast(o.buildings.length?"World loaded · "+o.buildings.length+" buildings":"An empty terrain: open the builder to place the Planner HQ","ok");return true;}
/* LIVE: place every fleet and chair that has no building yet on free terrain, in build order (layout only) */
/* Arrange (the builder's, for every fleet not on the map): the demo host's composition, so an arranged host reads like
   the accepted one: the chairs in a row in front, Planner HQ in the middle, the Sentinel watch on its left and the
   Mechanic shop on its right; the crew buildings two abreast behind them, rows 49 m apart, then further out. A lot that
   is taken or off the terrain falls back to the nearest free terrain. Every footprint keeps ARR_GAP clear of the next
   (the demo's own spacing; 12 m packed the chairs against each other). */
var ARR_GAP=13;
function arrOk(L,x,z){var P=tPoly(L.footprint,x,z,0),b=polyBox(P);if(b[0]<-TER||b[1]>TER||b[2]<-TER||b[3]>TER)return false;
  return BLDS.every(function(B){return !B.placed||polyDist(P,wPoly(B))>=ARR_GAP;});}
function arrSpot(t,L){var P=HB.planner&&HB.planner.placed?HB.planner:null,ax=P?P.x:0,az=P?P.z:32,c=[];
  if(t==="planner")c=[[0,32]];else if(t==="sentinel")c=[[ax-33,az],[ax-46,az]];else if(t==="mechanic")c=[[ax+34,az],[ax+47,az]];
  else for(var r=0;r<5;r++)[-26,26,-78,78].forEach(function(dx){c.push([ax+dx,az-40-49*r]);});
  for(var i=0;i<c.length;i++)if(arrOk(L,c[i][0],c[i][1]))return c[i];return wFree(L);}
function wArrange(){var placed=0;["planner","sentinel","mechanic"].concat(ZONES.map(function(Z){return "crew:"+Z.id;})).forEach(function(k){
    var t=k.indexOf("crew:")===0?"crew":k,Z=t==="crew"?zoneById(k.slice(5)):null;if(t==="crew"&&!Z)return;
    var B=Z?Z.B:hostEnsure(t);if(B.placed)return;var L=Z?LAYOUT:HL[t],spot=arrSpot(t,L);if(!spot)return;placeB(B,spot[0],spot[1],0);B.builtAt=isoNow();consStart(B,0);placed++;});
  if(placed){wSave();wbPaint();toast("Placed "+placed+" building"+(placed===1?"":"s")+" on free terrain","ok");}else toast("Nothing to place: every fleet has its building","ok");}
function wFree(L){for(var r=0;r<=TER-20;r+=4){for(var a=0;a<Math.max(1,r*1.5);a++){var t=a/Math.max(1,r*1.5)*Math.PI*2,x=Math.round(Math.cos(t)*r),z=Math.round(Math.sin(t)*r),P=tPoly(L.footprint,x,z,0),b=polyBox(P);
    if(b[0]<-TER||b[1]>TER||b[2]<-TER||b[3]>TER)continue;
    if(BLDS.every(function(B){return !B.placed||polyDist(P,wPoly(B))>=ARR_GAP;}))return [x,z];}}return null;}
