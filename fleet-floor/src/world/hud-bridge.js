/* hud-bridge.js: the world's selection and app.js's HUD (the RTS console, the right dock, the tabs) kept as one.

     world level     nothing selected   the Call's HUD over every project fleet at once (the host's roster, its
                                        Needs you, Host tab, Jobs); host-wide Start / Stop / Wake go to
                                        POST /api/world/command
     building level  a building open    the Call's HUD on that fleet (FLEET_ID = the fleet): its crew, board,
                                        activity, Crew / Repos / Vault / Host / Jobs tabs
     member level    one droid          the Cell's HUD on that member (#/m/<box>): its console tabs, with the live
                                        3D portrait in the console's frame instead of the 2D room still

   The world drives the HUD on a selection (paintAll), and follows the HUD (hudTick, four times a second) when the
   HUD moves on its own: a member opened from Crew, [ and ] to the next member, Esc back to the Call. */
var HUDL={key:"",lv:"",fleet:null,box:""};
function paintAll(){hudSync();if(WB.on)wbPaint();}
function paintHint(){}
function hudLevel(){var d=one();
  if(d)return {lv:"member",fleet:d.Z.id,box:d.u.box};
  if(SEL.kind==="lead"||SEL.kind==="chair"){var t=SEL.kind==="lead"?"planner":SEL.chair,o=CHAIR_OBJ[t];return o.box?{lv:"member",fleet:o.fleet,box:o.box}:{lv:"building",fleet:o.fleet||null,t:t};}
  if(SEL.kind==="hostb"){var f=FLEETS_BY_CHAIR[SEL.t];return {lv:"building",fleet:f?f.id:null,t:SEL.t};}
  if(SEL.Z){var A=window.FLOORAPP,st=A&&A.state();if(st&&st.view==="room"&&(SEL.Z.overflow||[]).some(function(o){return o.box===st.box;}))return {lv:"member",fleet:SEL.Z.id,box:st.box};
    return {lv:"building",fleet:SEL.Z.id};}
  return {lv:"world",fleet:""};}
/* a fleet's snapshot as /api/fleet answers it, from the world's state: the HUD changes without a round trip */
function fleetSnap(id){var s=DATA.state;if(!s)return null;var f=s.fleets.filter(function(x){return x.id===id;})[0];if(!f)return null;
  return {live:true,generated:s.generated,version:s.version,interval:s.interval||60,ping_interval:s.ping_interval||10,polling:true,units:f.units};}
/* the host level: every project fleet's members (the chairs have their own buildings) */
window.FLEETWORLD.hostSnapshot=function(){var s=DATA.state;if(!s)return null;var u=[];s.fleets.forEach(function(f){if(!f.chair)f.units.forEach(function(x){u.push(x);});});
  return {live:true,generated:s.generated,version:s.version,interval:s.interval||60,ping_interval:s.ping_interval||10,polling:true,units:u};};
function hudSync(){var A=window.FLOORAPP;if(!A)return;var L=hudLevel(),key=L.lv+"|"+L.fleet+"|"+(L.box||"");
  document.body.classList.toggle("wlv-world",L.lv==="world");document.body.classList.toggle("wlv-building",L.lv==="building");document.body.classList.toggle("wlv-member",L.lv==="member");
  if(key===HUDL.key)return;var prev=HUDL;HUDL={key:key,lv:L.lv,fleet:L.fleet,box:L.box||""};
  if(L.fleet!==null&&L.fleet!==prev.fleet)A.setFleet(L.fleet,L.fleet?fleetSnap(L.fleet):window.FLEETWORLD.hostSnapshot());
  var st=A.state();
  if(L.lv==="member"){if(st.view!=="room"||st.box!==L.box)A.nav("#/m/"+encodeURIComponent(L.box));}
  /* The world left a member, but the console is on ANOTHER box: the HUD moved on its own (an address, Crew, [ and ]),
     and hudTick follows it on the next frame. Closing it here would close a console the world never stood in. The
     world keeps a member level it reached through an overflow member past that console's close (Esc there does not
     select anything), so a state poll landing between a new console and that next frame (every 15 s; a slow
     software-GL frame, a tab that draws nothing) read it as "back to the building" and closed the new console. */
  else if(st.view==="room"&&prev.lv==="member"&&prev.box&&st.box&&st.box!==prev.box){}
  else if(st.view==="room"){
    /* the member stood on left the world's state before the HUD's own poll saw it: hand the HUD that snapshot, so it
       says WHICH box went away and drops it from the board (applyFleet), rather than leaving the console in silence */
    var gs=prev.lv==="member"&&prev.fleet===L.fleet&&L.fleet?fleetSnap(L.fleet):null;
    if(gs&&gs.units.length&&!gs.units.some(function(u){return u.box===st.box;}))A.setFleet(L.fleet,gs);
    if(A.state().view==="room")A.nav("#/");}
  hudChrome();}
/* the HUD moved on its own: follow it */
/* an address that names a building (route.js: /f/<id>/, #/b/<id>, an old Call tab): open it once the world has it, then the
   window it named */
function routeTick(){var R=window.FLEETWORLD_ROUTE;if(!R||!DATA.booted)return;var Z=zoneById(R.fleet),B=Z?Z.B:(HB[R.fleet]||null);
  if(!B||!B.placed){window.FLEETWORLD_ROUTE=null;var known=(DATA.state&&DATA.state.fleets||[]).some(function(f){return f.id===R.fleet;});
    toast(known?R.fleet+" has no building on the map yet: place it from the builder (World ▾)":"There is no fleet "+R.fleet+" on this host","warn");return;}
  if(B.cons)return;window.FLEETWORLD_ROUTE=null;openBld(B);if(R.tab)setTimeout(function(){var A=window.FLOORAPP;if(A)A.nav("#/"+R.tab);},60);}
function hudTick(){var A=window.FLOORAPP;if(!A)return;routeTick();trainBtn();overStrip();var st=A.state();
  if(SANDBOX())demoBadges();
  if(st.view==="room"&&st.box&&st.box!==HUDL.box){var d=droidOf(st.box);
    if(d){HUDL.box=st.box;select("droids",[d],false,{focus:!LOCK.B||LOCK.B!==d.Z.B});if(d.Z.B&&d.Z.placed&&OPENB!==d.Z.B)frameB(d.Z.B);return;}
    var oz=ZONES.filter(function(Z){return (Z.overflow||[]).some(function(o){return o.box===st.box;});})[0];
    if(oz){HUDL.box=st.box;if(SEL.Z!==oz){select("zone",oz);if(oz.B&&oz.placed)frameB(oz.B);}return;}
    var t=HTS.filter(function(x){return CHAIR_OBJ[x].box===st.box;})[0];if(t){HUDL.box=st.box;if(t==="planner")select("lead");else select("chair",t);return;}}
  if(st.view==="floor"&&HUDL.lv==="member"){var o=one();if(o)select("zone",o.Z);else if(SEL.kind==="lead"||SEL.kind==="chair")select("hostb",SEL.kind==="lead"?"planner":SEL.chair);}}
/* the console's frame: the world's name at the host level, the building's at the building level */
/* an empty chair building selected: its one member is trained from the top bar (or T) */
function chairEmpty(){var t=SEL.kind==="hostb"?SEL.t:null;return t&&HTS.indexOf(t)>=0&&!HST[t].has?t:null;}
function trainBtn(){var b=$("wtrain");if(!b)return;var t=chairEmpty(),busy=t&&(HST[t].q||DATA.train[t]);
  b.style.display=t?"":"none";if(t){b.textContent=busy?"Training the "+HNM[t]+"…":"Train the "+HNM[t]+" (T)";b.disabled=!!busy;}}
$("wtrain").addEventListener("click",function(){var t=chairEmpty();if(t)hTrain(t);});
/* the overflow strip: the open building's members past its ten seats, each opening its console */
function overStrip(){var el=$("wover");if(!el)return;var Z=HUDL.lv!=="world"&&SEL.Z?SEL.Z:null,ov=Z&&Z.overflow||[];
  var k=ov.length?Z.id+"|"+HUDL.box+"|"+ov.map(function(o){return o.box;}).join(","):"";if(el._k===k)return;el._k=k;el.style.display=ov.length?"":"none";if(!ov.length){el.innerHTML="";return;}
  el.innerHTML='<b>Overflow</b><span>'+ov.length+' member'+(ov.length===1?'':'s')+' past the ten seats: no droid, no bench</span>'
    +ov.map(function(o){return '<button data-wover="'+esc(o.box)+'" title="'+esc(o.why)+'"'+(o.box===HUDL.box?' class="on"':'')+'>'+esc(o.box)+'</button>';}).join('');}
$("wover").addEventListener("click",function(e){var b=e.target.closest("[data-wover]");if(!b)return;var A=window.FLOORAPP;if(A)A.nav("#/m/"+encodeURIComponent(b.dataset.wover));});
function hudChrome(){trainBtn();overStrip();var rp=document.querySelector("#roomframe .brand .rp"),bn=document.querySelector("#roomframe .brand .bn");
  if(bn)bn.textContent="FLEET WORLD";if(rp)rp.textContent=HUDL.lv==="world"?(DATA.host||"the host")+" · "+ZONES.length+" fleet"+(ZONES.length===1?"":"s"):HUDL.fleet||"";
  var ms=$("mapsub");if(ms)ms.textContent=HUDL.lv==="world"?"world":HUDL.fleet||"";}
function demoBadges(){[].forEach.call(document.querySelectorAll(".demo-badge"),function(b){if(b.textContent!=="◈ DEMO DATA"){b.textContent="◈ DEMO DATA";b.classList.remove("live","stale");b.title="Demo data: a sandbox. Nothing you do here reaches crew.";}});}
window.FLEETWORLD.badges=function(){if(SANDBOX())demoBadges();};
function hudDemo(on){$("wleave").style.display=on&&DATA.sandbox?"":"none";if(on)demoBadges();}
function hudLive(){$("wleave").style.display="none";}
/* the Crew tab of a building: crew's own add-member form trains into the room (roster-set, then the create job) */
/* the host-level Crew and Repos windows: every fleet, from the world's state, and a way into one */
window.FLEETWORLD.fleets=function(){var s=DATA.state;if(!s)return [];return s.fleets.map(function(f){var Z=f.chair?null:zoneById(f.id),B=Z?Z.B:(f.chair?HB[f.chair]:null);
  return {id:f.id,chair:f.chair||"",units:f.units||[],col:Z?hex(Z.color):f.chair?BT[f.chair].col:"",placed:!!(B&&B.placed)};});};
window.FLEETWORLD.openFleet=function(id,tab){window.FLEETWORLD_ROUTE={fleet:id,tab:tab||""};var A=window.FLOORAPP;if(A)A.nav("#/");routeTick();};
function openCrewTab(Z){if(!Z)return;if(SEL.Z!==Z)select("zone",Z);setTimeout(function(){var A=window.FLOORAPP;if(A)A.nav("#/members");},0);}
/* host-wide commands at the world level: one request for every fleet, chairs included (doc 09 §3.6, §4.3) */
document.addEventListener("click",function(e){var b=e.target.closest&&e.target.closest("#g-start,#g-stop,#g-wake,#g-up,#g-down");if(!b||HUDL.lv!=="world")return;
  e.preventDefault();e.stopPropagation();
  /* Up and Down at the host: the up-all / down-all host job, every fleet in turn (the chairs first), behind one plan
     that is shown and then confirmed (the job panel's Run button) */
  if(b.id==="g-up"||b.id==="g-down"){var verb=b.id==="g-up"?"up-all":"down-all";
    if(SANDBOX()){toast("The demo is a sandbox: "+verb+" runs only on a live host","warn");return;}
    var A=window.FLOORAPP;if(A&&A.hostJob)A.hostJob({verb:verb,plan:true,include_chairs:true});return;}
  var action={"g-start":"start-all","g-stop":"stop-all","g-wake":"wake-silent"}[b.id];
  if(action==="stop-all"&&!window.confirm("Stop every box on the host, the planner, the sentinel and the mechanic included?"))return;
  worldFetch("/api/world/command",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({action:action,include_chairs:true})}).then(function(r){
    return r.json().catch(function(){return {};}).then(function(a){if(r.status===404){toast("This collector does not serve /api/world/command yet: open a building to act on its fleet","warn");return;}
      if(!r.ok){toast(action+": "+(a.error||"HTTP "+r.status),"bad");return;}toast(action+" sent to every fleet","ok");pollState();});}).catch(function(e2){toast(action+": "+e2.message,"bad");});},true);
/* the Cell console gets the world's own member command: Discharge (deletes the box, behind its typed name) */
(function(){var bar=$("cellbar");if(bar&&!$("a-discharge")){var b=document.createElement("button");b.className="slot act danger";b.id="a-discharge";b.dataset.key="k";
  b.title="Discharge — delete its box and everything belonging to it (K)";b.innerHTML='<kbd>K</kbd><span class="ic">✕</span>Discharge';var back=$("back");bar.insertBefore(b,back);
  b.addEventListener("click",function(){var A=window.FLOORAPP,st=A&&A.state();if(!st||!st.box)return;worldDischarge(st.fleet,st.box);});}
  /* Back from the Cell: one level up in the world */
  var bk=$("back");if(bk){bk.title="Back to the building (Esc)";var lb=bk.querySelector(".lb");if(lb)lb.textContent="Room";}
  /* the live portrait's frame inside the Cell console */
  var pf=document.querySelector("#cellframe .portrait");if(pf&&!$("portrait")){var d=document.createElement("div");d.id="portrait";pf.insertBefore(d,pf.firstChild);}})();
