/* builder.js: the start screen, the World menu and the builder: the palette (host buildings in their unlock
   order, then one crew building per project fleet), the ghost with its 1 m grid snap and 1 m gap, Move, and
   Demolish (host buildings in reverse build order). In LIVE a placement writes the layout (PUT /api/world) and a
   demolition asks the server first; in the demo sandbox both stay on the page. */
function wStart(on){$("wstart").classList.toggle("on",!!on);$("wsdemo").querySelector("small").textContent=SANDBOX()&&DATA.mode==="demo"?"every building placed, every crew at work":"a sandbox: nothing you do reaches crew";}
function wbShow(on){WB.on=!!on;document.body.classList.toggle("wbon",WB.on);grid.visible=WB.on;paintHint();if(!WB.on){if(PLACE)wbCancel();WB.sel=null;WB.conf=null;}wbPaint();}
function hostOk(t){return !!(HB[t]&&HB[t].placed&&!HB[t].cons&&!HB[t].demo);}
function wbState(t,Z){var B=Z?Z.B:HB[t];if(B&&B.placed)return "placed";
  var need=t==="sentinel"?"planner":t==="mechanic"?"sentinel":t==="crew"?"mechanic":null;if(need&&!hostOk(need))return "locked";
  if(t!=="crew")return "next";var first=ZONES.filter(function(z){return !z.placed;})[0];return first===Z?"next":"avail";}
function wbProt(B){if(B.t==="planner"&&HB.sentinel&&HB.sentinel.placed)return "the Sentinel watch depends on it: demolish that first";
  if(B.t==="sentinel"&&HB.mechanic&&HB.mechanic.placed)return "the Mechanic shop depends on it: demolish that first";
  if(B.t==="mechanic"&&ZONES.some(function(z){return z.placed;}))return "crew buildings stand: demolish them first";return "";}
function sizeOf(L){return (2*L.W+.7).toFixed(1)+" × "+(2*L.D+.7).toFixed(1)+" m";}
function wbRow(t,Z){var st=wbState(t,Z),B=Z?Z.B:HB[t],key=Z?"crew:"+Z.id:t,L=Z?LAYOUT:HL[t],col=Z?hex(Z.color):BT[t].col,cur=PLACE&&(PLACE.mv?PLACE.mv===B:PLACE.t===t&&PLACE.zid===(Z&&Z.id));
  var nm=Z?Z.id:BT[t].name,sub=Z?Z.repo+" · "+Z.members.length+"/10":sizeOf(L)+" · "+BT[t].who,btn="",lbl={placed:"placed",next:"next",avail:"ready",locked:"locked"}[st];if(cur&&PLACE.mv)lbl="moving";var lc="";if(B&&B.cons){lbl="building "+Math.round(B.cons.p*100)+"%";lc=" cons";}else if(B&&B.demo){lbl="demolishing";lc=" demo";}
  if(cur)btn='<button data-wbc="cancel">Cancel</button>';
  else if(st==="placed"&&B.cons)btn='<button class="bad" data-wbc="ccancel:'+key+'" title="Stop building it and clear the site">Cancel</button>';
  else if(st==="placed"&&B.demo)btn='';
  else if(st==="placed"){var pr=wbProt(B);btn=WB.conf===B?'<button class="bad" data-wbc="demo:'+key+'">'+demoAsk(B)+'</button><button data-wbc="keep">Keep</button>':'<button data-wbc="move:'+key+'" title="Pick it up and place it again (R turns it)">Move</button><button data-wbc="ask:'+key+'"'+(pr?' disabled title="'+esc(pr)+'"':' title="Remove it from the terrain'+(Z?": its crew waits, unhoused, until you place it again":"")+'"')+'>Demolish</button>';}
  else if(st!=="locked")btn='<button class="'+(st==="next"?"pri":"")+'" data-wbc="place:'+key+'">Place</button>';
  else sub=t==="sentinel"?"build the Planner HQ first":t==="mechanic"?"build the Sentinel watch first":"build the Mechanic shop first";
  return '<div class="wbi '+st+(cur?" cur":"")+(B&&WB.sel===B?" sel":"")+'" style="--c:'+col+'" data-wbk="'+key+'"><i></i><span><b>'+esc(nm)+'<span class="st'+lc+'">'+lbl+'</span></b><small>'+esc(sub)+'</small>'+(B&&B.cons?'<span class="prog wbp"><i style="width:'+Math.round(B.cons.p*100)+'%"></i></span>':'')+'</span><span class="bb">'+btn+'</span></div>';}
function wbPaint(){var el=$("wb");if(!el)return;if(!WB.on){el.innerHTML="";return;}
  var nz=ZONES.filter(function(z){return z.placed;}).length,nb=BLDS.filter(function(B){return B.placed;}).length;
  el.innerHTML='<h2>World builder<small>'+nb+' placed</small><button data-wbc="done" title="Close the builder">Done</button></h2>'
    +'<div class="sec">Host</div>'+["planner","sentinel","mechanic"].map(function(t){return wbRow(t,null);}).join("")
    +'<div class="sec">Crew buildings<small>'+nz+' / '+ZONES.length+'</small></div>'+ZONES.map(function(Z){return wbRow("crew",Z);}).join("")
    +'<div class="wbh">'+(PLACE?'Placing <b style="color:var(--ink)">'+esc(PLACE.Z?PLACE.Z.id:BT[PLACE.t].name)+'</b>: click to place · <kbd>R</kbd> turns it 90° · <kbd>Esc</kbd> cancels · right-drag pans, the wheel zooms':'Buildings snap to a 1 m grid and keep 1 m apart. Click a building to open it; Move picks it up again.')+'</div>';}
function wbStartPlace(t,zid,mv){if(PLACE)wbCancel();$("btip").style.display="none";HOVERB=null;var Z=t==="crew"?zoneById(zid):null,L=t==="crew"?LAYOUT:HL[t],hx=Z?Z.color:BT[t].hex;
  PLACE={t:t,zid:zid||null,Z:Z,L:L,r:mv?mv.r:0,x:mv?mv.x:Math.round(CAM.target.x),z:mv?mv.z:Math.round(CAM.target.z),mv:mv||null,ok:false,poly:[],why:"",hx:hx};
  if(mv){PLACE.orig=[mv.x,mv.z,mv.r];WB.sel=null;unplaceB(mv);}
  var g=new THREE.Group(),gm=new THREE.MeshStandardMaterial({color:hx,emissive:hx,emissiveIntensity:.25,transparent:true,opacity:.5,depthWrite:false,roughness:.6});PLACE.gm=gm;
  var fill=new THREE.Mesh(new THREE.ShapeGeometry(shapeOf(L.footprint)).rotateX(-Math.PI/2),new THREE.MeshBasicMaterial({color:hx,transparent:true,opacity:.18,depthWrite:false}));fill.position.y=.05;g.add(fill);PLACE.fill=fill;
  var band=new THREE.Mesh(bandGeo(L.footprint,0,WGAP),new THREE.MeshBasicMaterial({color:hx,transparent:true,opacity:.22,depthWrite:false}));band.position.y=.045;g.add(band);PLACE.band=band;
  extLoad(t).then(function(G){if(!G||!PLACE||PLACE.g!==g)return;var e=G.scene.clone(true);e.traverse(function(o){if(o.isMesh){o.material=gm;o.castShadow=false;}});g.add(e);});
  scene.add(g);PLACE.g=g;wbUpdate();wbPaint();}
function wbUpdate(){var P=PLACE;if(!P)return;P.poly=tPoly(P.L.footprint,P.x,P.z,P.r);var b=polyBox(P.poly),why="";
  if(b[0]<-TER||b[1]>TER||b[2]<-TER||b[3]>TER)why="off the edge of the terrain";
  else BLDS.forEach(function(B){if(why||!B.placed)return;var dd=polyDist(P.poly,wPoly(B));if(dd<WGAP-.01)why=dd===0?"overlaps "+B.name:"too close to "+B.name+": keep "+WGAP+" m";});
  P.ok=!why;P.why=why;P.g.position.set(P.x,0,P.z);P.g.rotation.y=P.r*Math.PI/2;
  var c=P.ok?P.hx:0xff3b30;P.gm.color.set(c);P.gm.emissive.set(c);P.gm.opacity=P.ok?.5:.55;P.fill.material.color.set(c);P.band.material.color.set(P.ok?0x5fce9b:0xff3b30);P.band.material.opacity=P.ok?.16:.3;
  grid.material.uniforms.uC.value.set(P.x,P.z);}
function wbGhost(e){var p=groundAt(e.clientX,e.clientY);if(!p||!PLACE)return;PLACE.x=Math.round(p.x);PLACE.z=Math.round(p.z);PLACE.sx=e.clientX;PLACE.sy=e.clientY;wbUpdate();}
function wbEnd(){if(PLACE&&PLACE.g)scene.remove(PLACE.g);PLACE=null;$("gtag").classList.remove("on");}
function wbCancel(){var P=PLACE;if(!P)return;wbEnd();if(P.mv)placeB(P.mv,P.orig[0],P.orig[1],P.orig[2]);wbPaint();}
function wbPlace(){var P=PLACE;if(!P)return;wbUpdate();if(!P.ok){toast("Can't place it here: "+P.why,"warn");return;}
  var B=P.mv||bFor(P.t,P.zid),first=!P.mv;wbEnd();placeB(B,P.x,P.z,P.r);if(first){B.builtAt=isoNow();consStart(B,0);}wSave();WB.sel=B;wbPaint();
  if(first)toast("Building "+(B.Z?B.Z.id+"'s building":"the "+B.name)+" · about "+CONS_S+" s","ok");
  else toast(B.name+" moved","ok");}
function wbKey(k,e){if(PLACE){if(k==="r"){PLACE.r=(PLACE.r+(e.shiftKey?3:1))%4;wbUpdate();return true;}if(k==="escape"){wbCancel();return true;}}
  if(k==="escape"&&$("wmenu").classList.contains("on")){$("wmenu").classList.remove("on");return true;}return false;}
function wbDo(c){var a=c.split(":"),key=a.slice(1).join(":"),B=key?(key.indexOf("crew:")===0?zoneById(key.slice(5)).B:HB[key]||null):null;
  if(a[0]==="done")return wbShow(false);if(a[0]==="cancel")return wbCancel();if(a[0]==="keep"){WB.conf=null;return wbPaint();}
  if(a[0]==="place"){if(key.indexOf("crew:")===0)wbStartPlace("crew",key.slice(5));else wbStartPlace(key);return;}
  if(a[0]==="move"&&B)return wbStartPlace(B.t,B.Z&&B.Z.id,B);
  if(a[0]==="ask"&&B){WB.conf=B;return wbPaint();}
  if(a[0]==="ccancel"&&B)return consCancel(B);
  if(a[0]==="demo"&&B){var pr=wbProt(B);WB.conf=null;if(pr){toast("Can't demolish "+B.name+": "+pr,"warn");return wbPaint();}demoStart(B);}}
function wExport(){var j=JSON.stringify(wData(),null,2);var a=document.createElement("a");a.href=URL.createObjectURL(new Blob([j],{type:"application/json"}));a.download="fleet-world.json";document.body.appendChild(a);a.click();setTimeout(function(){URL.revokeObjectURL(a.href);a.remove();},500);toast("World exported · fleet-world.json","ok");}
function wImport(f){if(!f)return;var r=new FileReader();r.onload=function(){var o=null;try{o=JSON.parse(r.result);}catch(e){toast("That file is not JSON","bad");return;}if(wLoad(o)){wStart(false);}};r.readAsText(f);}
function wMenu(){var n=BLDS.filter(function(B){return B.placed;}).length,live=!SANDBOX(),items=[["builder",(WB.on?"Close the builder":"Open the builder")],["home","Home view","0"]];
  if(live)items.push(["arrange","Arrange automatically"]);
  items.push(null);
  if(DATA.sandbox)items.push(["leave","Leave demo"]);else items.push(["demo",live?"Load demo host (sandbox)":"Load demo host"]);
  if(!live)items.push(["empty",WB.clr?"Clear all "+n+" buildings? Click again":"New empty terrain",null,WB.clr?"warn":""]);
  items.push(["seed","New planet seed"],null,["export","Export JSON"]);if(!live)items.push(["import","Import JSON…"]);
  $("wlist").innerHTML=items.map(function(i){return i?'<button data-wm="'+i[0]+'" class="'+(i[3]||"")+'">'+i[1]+(i[2]?'<kbd>'+i[2]+'</kbd>':'')+'</button>':'<hr>';}).join("");}
document.addEventListener("click",function(e){var t=e.target;
  if(t.id==="wleave"||t.closest&&t.closest("#wleave")){leaveDemo();return;}
  var wb=t.closest&&t.closest("[data-wbc]");if(wb){e.stopPropagation();wbDo(wb.dataset.wbc);return;}
  var row=t.closest&&t.closest(".wbi.placed[data-wbk]");if(row){var k=row.dataset.wbk,B=k.indexOf("crew:")===0?zoneById(k.slice(5)).B:HB[k];if(B)openBld(B);return;}
  if(t.id==="wbtn"){WB.clr=false;wMenu();$("wmenu").classList.toggle("on");return;}
  var wm=t.closest&&t.closest("[data-wm]");
  if(wm){var c=wm.dataset.wm;if(c==="empty"&&!WB.clr&&BLDS.some(function(B){return B.placed;})){WB.clr=true;wMenu();return;}$("wmenu").classList.remove("on");WB.clr=false;
    if(c==="builder")wbShow(!WB.on);else if(c==="home")homeView();else if(c==="empty"){wLoad({version:1,buildings:[],seed:planetRandom()});wbShow(true);}else if(c==="demo"){if(DATA.mode==="demo")wLoad(DATA.store.world);else openDemo(false);}else if(c==="leave"){leaveDemo();}else if(c==="arrange"){wArrange();}else if(c==="seed"){planetSet(planetRandom(),PLANET.biome);wSave();toast("A new planet seed · the "+PLANET.pal.name+" biome, new places for its rocks and plants","ok");}else if(c==="export")wExport();else if(c==="import")$("wimport").click();return;}
  if(!(t.closest&&t.closest("#wmenu")))$("wmenu").classList.remove("on");
  if(t.id==="wsdemo"||t.closest&&t.closest("#wsdemo")){if(DATA.mode==="demo")wLoad(DATA.store.world);else openDemo(false);wStart(false);return;}
  if(t.id==="wsown"||t.closest&&t.closest("#wsown")){wLoad({version:1,buildings:[],seed:planetRandom()},true);wStart(false);wbShow(true);toast("Place the Planner HQ first: the planner comes with it","ok");return;}
  if(t.id==="wsimp"){$("wimport").click();return;}},true);
document.addEventListener("mousemove",function(e){if(e.target!==canvas){var t=$("btip");if(t.style.display!=="none"){t.style.display="none";HOVERB=null;}}});
$("wimport").addEventListener("change",function(){wImport(this.files[0]);this.value="";});
$("whelpclose").addEventListener("click",function(){$("whelp").classList.remove("on");});
/* the ghost's tag: what it is, or why it can't go there */
function gtagTick(){var g=$("gtag");if(!PLACE){return;}var v=new THREE.Vector3(PLACE.x,8,PLACE.z);v.project(cam);g.classList.add("on");g.classList.toggle("bad",!PLACE.ok);g.style.setProperty("--c",hex(PLACE.hx));
  var t=PLACE.ok?'<b>'+esc(PLACE.Z?PLACE.Z.id:BT[PLACE.t].name)+'</b> · click to place · <kbd>R</kbd> turn · <kbd>Esc</kbd> cancel':'✕ '+esc(PLACE.why);if(g._t!==t){g.innerHTML=t;g._t=t;}
  g.style.left=((v.x+1)/2*innerWidth)+"px";g.style.top=((1-v.y)/2*innerHeight)+"px";}
