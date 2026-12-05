# stage 23: buildings are built and demolished, host droids are trained.
# 1. Placing a building starts construction (8 s): the foundation slab and its outline, scaffolding rising ahead of the
#    work with blinking lamps on top, the shell assembling bottom-up (Base, FacadeLower, FacadeUpper/Upper, then the Roof
#    dropping in), dust puffs. A progress bar in the builder row and over the site, styled like member training. Until
#    it is done the building cannot be opened and its crew cannot be trained; it can be cancelled. Loaded worlds (the
#    demo) appear built at once; a save made mid-construction resumes where it was.
# 2. Demolish asks how many it discharges, stops them (crew members are held, a host droid leaves), then the roof
#    caves in, the walls sink into a dust cloud, the rubble fades and the outline goes last (4 s).
#    Host buildings stay protected while buildings that depend on them stand.
# 3. Host buildings come empty. The planner, the sentinel and the mechanic are trained in their building with the
#    member-training look (one per building; the Train command is disabled once it is staffed, like a room's triage).
#    The build order is gated on the previous building being finished, not on its droid being trained.
#    The demo and old saves come fully staffed; saves record staff and training progress.
s = open("index.html").read()
def R(a, b, n=1):
    global s
    c = s.count(a)
    assert c == n, (c, a[:90])
    s = s.replace(a, b)
def RF(name, new):
    global s
    a = s.index("\nfunction " + name + "(") + 1
    ends = [s.find(t, a + 10) for t in ("\nfunction ", "\n/*", "\nvar ", "\nwindow.")]; b = min(e for e in ends if e > 0) + 1
    s = s[:a] + new.strip("\n") + "\n" + s[b:]

# ---------- css ----------
s=s.replace('</style>', '''.lab.room.bl .prog{display:block;width:120px;height:6px;margin:4px auto 0}
.wbi .wbp{display:block;height:5px;margin-top:4px;width:150px}
.wbi .st.cons{color:#ffb43a}.wbi .st.demo{color:var(--bad)}
.qslot .hic{font:700 15px var(--display);color:var(--ok)}
</style>''', 1)

# ---------- gating and labels ----------
R('function hostOk(t){return HB[t]&&HB[t].placed;}', 'function hostOk(t){return !!(HB[t]&&HB[t].placed&&!HB[t].cons&&!HB[t].demo);}')
R('function wbProt(B){if(B.t==="planner"&&hostOk("sentinel"))', 'function wbProt(B){if(B.t==="planner"&&HB.sentinel&&HB.sentinel.placed)')
R('if(B.t==="sentinel"&&hostOk("mechanic"))', 'if(B.t==="sentinel"&&HB.mechanic&&HB.mechanic.placed)')
R('else sub=t==="sentinel"?"place the Planner HQ first":t==="mechanic"?"place the Sentinel watch first":"place the Mechanic shop first";',
  'else sub=t==="sentinel"?"build the Planner HQ first":t==="mechanic"?"build the Sentinel watch first":"build the Mechanic shop first";')
R('lbl={placed:"placed",next:"next",avail:"ready",locked:"locked"}[st];if(cur&&PLACE.mv)lbl="moving";',
  'lbl={placed:"placed",next:"next",avail:"ready",locked:"locked"}[st];if(cur&&PLACE.mv)lbl="moving";var lc="";if(B&&B.cons){lbl="building "+Math.round(B.cons.p*100)+"%";lc=" cons";}else if(B&&B.demo){lbl="demolishing";lc=" demo";}')
R('''  else if(st==="placed"){var pr=wbProt(B);btn=WB.conf===B?'<button class="bad" data-wbc="demo:'+key+'">Demolish?</button>''',
  '''  else if(st==="placed"&&B.cons)btn='<button class="bad" data-wbc="ccancel:'+key+'" title="Stop building it and clear the site">Cancel</button>';
  else if(st==="placed"&&B.demo)btn='';
  else if(st==="placed"){var pr=wbProt(B);btn=WB.conf===B?'<button class="bad" data-wbc="demo:'+key+'">'+demoAsk(B)+'</button>''')
R('''<span class="st">'+lbl+'</span></b><small>'+esc(sub)+'</small></span>''',
  '''<span class="st'+lc+'">'+lbl+'</span></b><small>'+esc(sub)+'</small>'+(B&&B.cons?'<span class="prog wbp"><i style="width:'+Math.round(B.cons.p*100)+'%"></i></span>':'')+'</span>''')
R('  if(a[0]==="demo"&&B){var pr=wbProt(B);WB.conf=null;if(pr){toast("Can\'t demolish "+B.name+": "+pr,"warn");return wbPaint();}unplaceB(B);if(WB.sel===B)WB.sel=null;wSave();wbPaint();toast(B.name+" demolished"+(B.Z?" · its crew waits for a new building":""),"ok");}}',
  '  if(a[0]==="ccancel"&&B)return consCancel(B);\n'
  '  if(a[0]==="demo"&&B){var pr=wbProt(B);WB.conf=null;if(pr){toast("Can\'t demolish "+B.name+": "+pr,"warn");return wbPaint();}demoStart(B);}}')
R('''  var B=P.mv||bFor(P.t,P.zid),first=!P.mv;wbEnd();placeB(B,P.x,P.z,P.r);wSave();WB.sel=B;wbPaint();''',
  '''  var B=P.mv||bFor(P.t,P.zid),first=!P.mv;wbEnd();placeB(B,P.x,P.z,P.r);if(first)consStart(B,0);wSave();WB.sel=B;wbPaint();''')
R('''  if(first){if(B.t==="planner")toast("Planner HQ placed · the planner moves in. Next: the Sentinel watch","ok");else if(B.t==="sentinel")toast("Sentinel watch placed · the sentinel takes its post. Next: the Mechanic shop","ok");
    else if(B.t==="mechanic")toast("Mechanic shop placed · the mechanic moves in. Next: the crew buildings","ok");else{toast(B.Z.id+"'s building placed · its crew is at work","ok");done("found");}}''',
  '''  if(first)toast("Building "+(B.Z?B.Z.id+"'s building":"the "+B.name)+" · about "+CONS_S+" s","ok");''')
R('function openBld(B){if(!B||!B.placed)return;tipOff();', 'function openBld(B){if(!B||!B.placed)return;tipOff();if(B.cons||B.demo){toast(B.name+(B.cons?" is still being built · "+Math.round(B.cons.p*100)+"%":" is being demolished"),"warn");return;}')
R('BLDS.forEach(function(B){if(!B.placed)return;var tg=B===OPENB?1:0;', 'BLDS.forEach(function(B){if(!B.placed)return;var tg=B===OPENB&&!B.cons&&!B.demo?1:0;')
R('function bStatus(B){', 'function bStatus(B){if(B.cons)return "under construction · "+Math.round(B.cons.p*100)+"% · "+Math.ceil((1-B.cons.p)*CONS_S)+" s";if(B.demo)return "being demolished";if(!B.Z&&!HST[B.t].has)return HST[B.t].q?"training its "+BT[B.t].chair.replace("lead","planner")+" · "+Math.ceil(HST[B.t].q.left)+" s":"empty · open it to train its "+BT[B.t].chair.replace("lead","planner");')
R('return BT[B.t].chair==="lead"?"planner · "+SWORD[LEAD.state]', 'if(!HST[B.t].has)return HST[B.t].q?"training · "+Math.ceil(HST[B.t].q.left)+" s":"empty";return BT[B.t].chair==="lead"?"planner · "+SWORD[LEAD.state]')
R("var t='<b>'+esc(B.Z?B.Z.id:BT[B.t].name)+'</b><small>'+esc(bShort(B))+'</small>';",
  "var t=B.cons?'<b>'+esc(B.Z?B.Z.id:BT[B.t].name)+'</b><small>under construction · '+Math.round(B.cons.p*100)+'%</small><span class=\"prog\"><i style=\"width:'+Math.round(B.cons.p*100)+'%\"></i></span>':B.demo?'<b>'+esc(B.Z?B.Z.id:BT[B.t].name)+'</b><small>demolishing</small>':'<b>'+esc(B.Z?B.Z.id:BT[B.t].name)+'</b><small>'+esc(bShort(B))+'</small>';")
R('if(Z.rise<1)return "The room is still being built";', 'if(Z.rise<1||!Z.placed||Z.B.cons||Z.B.demo)return Z.placed?"The room is still being built":"Place "+Z.id+"\'s building first: World › Builder";')
R('  bldTick(dt);hoverTick(dt);', '  bldTick(dt);hoverTick(dt);consTick(dt);')

# ---------- host droids: staffed or empty ----------
R('function chairPD(){var k=chairKey();if(!k)return null;', 'function chairPD(){var k=chairKey();if(!k||!HST[CHT[k]].has)return null;')
R('if(!bOpen(HB[CHT[k]],.5)){b.lab.classList.remove("on");', 'if(!bOpen(HB[CHT[k]],.5)||!HST[CHT[k]].has){b.lab.classList.remove("on");')
R('Object.keys(CHC).forEach(function(k){var b=CHC[k].b(),B=HB[CHT[k]];if(!b||!b.root||!B||!B.placed)return;', 'Object.keys(CHC).forEach(function(k){var b=CHC[k].b(),B=HB[CHT[k]];if(!b||!b.root||!B||!B.placed||!HST[CHT[k]].has)return;')
R('  var el=$("info"),h="",k="",nm="";if(SEL.kind==="chair")return chairInfo();', '  var el=$("info"),h="",k="",nm="";if(hostSel()&&!HST[hostSel()].has)return hostInfo(hostSel());if(SEL.kind==="chair")return chairInfo();')
R('function paintCard(){\n  if(SEL.kind==="chair")return chairCard();', 'function paintCard(){\n  if(hostSel()&&!HST[hostSel()].has)return hostCard(hostSel());\n  if(SEL.kind==="chair")return chairCard();')
R('var el=$("side"),d=one(),h="";if(SEL.kind==="chair")return chairSide(keep);', 'var el=$("side"),d=one(),h="";if(hostSel()&&!HST[hostSel()].has){el.innerHTML=hostSide(hostSel());return;}if(SEL.kind==="chair")return chairSide(keep);')
R('    msg,ov,fo,rs,null,null,null,null,null,{cmd:"back",key:"escape",ic:"◀",label:"World",cls:"nav"}];', '    msg,ov,fo,rs,null,htb(k),null,null,null,null,{cmd:"back",key:"escape",ic:"◀",label:"World",cls:"nav"}];', 2)
R('LEAD.state==="silent"?{cmd:"restartlead",key:"r",ic:"↻",label:"Restart",cls:"act"}:null,\n      null,null,null,null,{cmd:"back"', 'LEAD.state==="silent"?{cmd:"restartlead",key:"r",ic:"↻",label:"Restart",cls:"act"}:null,\n      htb("lead"),null,null,null,{cmd:"back"')
R('  if(c2==="back")return back();', '  if(c2==="back")return back();if(c2.indexOf("htrain:")===0)return hTrain(c2.slice(7));')

# ---------- persistence ----------
RF("wData", r'''
function wData(){var o={version:1,buildings:BLDS.filter(function(B){return B.placed&&!B.demo;}).sort(function(a,b){return BORDER[a.t]-BORDER[b.t];}).map(function(B){var o={type:B.t};if(B.Z)o.zone=B.Z.id;o.x=B.x;o.z=B.z;o.rot=B.r*90;if(B.cons)o.build=+B.cons.p.toFixed(3);return o;})};
  o.staff={};HTS.forEach(function(t){var h=HST[t];o.staff[t]=h.has?1:h.q?Math.max(.001,+(1-h.q.left/h.q.dur).toFixed(3)):0;});return o;}
''')
R('  select("none");homeView(true);wSave();if(typeof wbPaint==="function")wbPaint();if(!quiet)toast(o.buildings.length?"World loaded',
  '  BLDS.forEach(function(B){if(B.cons||B.demo)consClear(B);});o.buildings.forEach(function(b){if(b.build!=null&&b.build<1){var B=bFor(b.type,b.zone);if(B&&B.placed)consStart(B,Math.max(0,+b.build));}});hstLoad(o);\n'
  '  select("none");homeView(true);wSave();if(typeof wbPaint==="function")wbPaint();if(!quiet)toast(o.buildings.length?"World loaded')

# ---------- the new functions ----------
R('/* ---------------- the world: buildings placed on the terrain ---------------- */', r'''/* ---------------- stage 23: construction, demolition, host training ---------------- */
var CONS_S=8,DEMO_S=4,HTS=["planner","sentinel","mechanic"],HST={planner:{has:true,q:null},sentinel:{has:true,q:null},mechanic:{has:true,q:null}},HNM={planner:"planner",sentinel:"sentinel",mechanic:"mechanic"},HIC={planner:"★",sentinel:"◉",mechanic:"⚒"};
function hostSel(){return SEL.kind==="lead"?"planner":SEL.kind==="chair"?CHT[SEL.chair]:null;}
function hstLoad(o){HTS.forEach(function(t){var v=o.staff&&o.staff[t]!=null?+o.staff[t]:o.buildings.some(function(b){return b.type===t;})?1:0;HST[t].has=v>=1;HST[t].q=v>0&&v<1?{left:TRAIN_S*(1-v),dur:TRAIN_S}:null;});}
/* --- host training: one droid per host building, the crew training look --- */
function hWhy(t){var B=HB[t];if(!B||!B.placed)return "Build the "+BT[t].name+" first";if(B.cons)return "The "+BT[t].name+" is still being built";if(B.demo)return "The "+BT[t].name+" is being demolished";
  if(HST[t].has)return "The "+BT[t].name+" already has its "+HNM[t]+": one per building";if(HST[t].q)return "Its "+HNM[t]+" is in training";return "";}
function htb(k){var t=CHT[k];return {cmd:"htrain:"+t,key:"t",ic:"+",label:"Train",cls:"train",why:hWhy(t)};}
function hTrain(t){var w=hWhy(t);if(w){toast(w,"warn");return;}HST[t].q={left:TRAIN_S,dur:TRAIN_S};toast("Training the "+HNM[t]+" in the "+BT[t].name,"ok");wSave();paintAll();}
function hCancel(t){if(!HST[t].q)return;HST[t].q=null;toast("Cancelled: the "+BT[t].name+" stays empty","ok");wSave();paintAll();}
function hostInfo(t){var q=HST[t].q,B=HB[t],nm=HNM[t],pct=q?Math.round((1-q.left/q.dur)*100):0;
  var h='<div class="col who" style="width:240px"><b style="color:'+BT[t].col+'">'+BT[t].name+'</b><small>'+(q?"training its "+nm+" · one per building":"empty · its "+nm+" is trained here, one per building")+'</small></div>'
    +'<div class="col" style="flex:1"><div class="doing" style="white-space:normal;color:var(--soft)">'+(B&&B.cons?"Still being built: the "+nm+" can be trained once it is finished.":q?"The "+nm+" is being minted and started. It takes its post when the bar is full.":"No "+nm+" yet. Train one with <kbd>T</kbd>: it arrives here and takes its post. A host building holds one.")+'</div></div>'
    +'<div class="col rtrain"><div class="engr"><span>training</span><b>'+(q?Math.ceil(q.left)+"s · "+nm:"idle")+'</b></div><div class="queue">'+(q?'<div class="qslot" data-hcancel="'+t+'" title="training the '+nm+' · click to cancel"><span class="hic">'+HIC[t]+'</span></div>':'<div class="qslot empty">·</div>')+'</div><div class="prog"><i style="width:'+pct+'%"></i></div></div>';
  $("selkind").textContent=nm;$("selname").textContent=q?"in training":"empty";$("info").innerHTML=h;}
function hostCard(t){var ls=[{cmd:"htrain:"+t,key:"t",ic:"+",label:"Train",cls:"train",why:hWhy(t)},null,null,null,null,null,null,null,null,null,null,null,null,null,{cmd:"back",key:"escape",ic:"◀",label:"World",cls:"nav"}];
  $("card").innerHTML=card(ls);$("cardsub").textContent=BT[t].name+" · "+(HST[t].q?"training":"empty");}
function hostSide(t){var q=HST[t].q;return '<div class="panel grow"><div class="qh" style="margin-top:6px">'+esc(BT[t].name)+'<small>'+(q?"training":"empty")+'</small></div><div class="qi done"><i>'+HIC[t]+'</i><span>'+(q?"the "+HNM[t]+" arrives in "+Math.ceil(q.left)+" s":"no "+HNM[t]+" yet · press T to train one")+'</span></div></div>';}
document.addEventListener("click",function(e){var q=e.target.closest&&e.target.closest("[data-hcancel]");if(q)hCancel(q.dataset.hcancel);});
/* ================= BUILDING ANIMATIONS: pure, deterministic functions of t01 =================
   Shared with the Building Gallery (looping clips): the same t01 always gives the same frame, so they scrub and loop.
   parts: [{n:"Base"|"FacadeLower"|"FacadeUpper"|"Upper"|"Roof", o:Object3D, y:rest y, mats:[materials]}] (bldParts(ext))
   ext: the exterior root; its children that are not parts are props (signs, lamps). fx: from bldFxBuild / bldFxDemolish,
   its .g added to the same parent as ext. Footprints are [[x,z],…] in the building's own frame. */
function bldRand(seed){var s=(seed>>>0)||1;return function(){s=(Math.imul(s,1664525)+1013904223)>>>0;return s/4294967296;};}
function bldSeed(str){var h=7;for(var i=0;i<str.length;i++)h=(Math.imul(h,31)+str.charCodeAt(i))>>>0;return h;}
function bldParts(ext){var out=[];["Roof","Upper","FacadeUpper","FacadeLower","Base"].forEach(function(n){var o=ext.getObjectByName(n);if(!o)return;var ms=[];o.traverse(function(q){if(q.isMesh)[].concat(q.material).forEach(function(x){if(ms.indexOf(x)<0)ms.push(x);});});out.push({n:n,o:o,y:o.position.y,s:o.scale.clone(),mats:ms});});return out;}
function bldS(q){return q.s||(q.s=q.o.scale.clone());}
function bldSY(q,f){var b=bldS(q);q.o.scale.set(b.x,b.y*f,b.z);}
function bldFade(q,op){var mid=op<.999;q.mats.forEach(function(m){if(m.transparent!==mid){m.transparent=mid;m.depthWrite=!mid;}m.opacity=mid?op:1;});}
function bldProps(ext,parts,show){var named=parts.map(function(q){return q.o;});ext.children.forEach(function(o){if(named.indexOf(o)<0)o.visible=show;});}
function bldAnimReset(ext,parts){parts.forEach(function(q){q.o.visible=true;bldSY(q,1);q.o.position.y=q.y;q.o.rotation.z=0;bldFade(q,1);});if(ext)bldProps(ext,parts,true);}
/* open: Roof lifts 6 m, Upper 3 m, FacadeUpper fades; Base and FacadeLower stay */
function bldAnimOpen(parts,t01){var k=Math.max(0,Math.min(1,t01)),e=k*k*(3-2*k);
  parts.forEach(function(p){if(p.n==="Base"||p.n==="FacadeLower")return;var f=p.n==="Roof"?Math.min(1,e*1.25):p.n==="Upper"?Math.min(1,e*1.1):Math.min(1,Math.max(0,(e-.15)*1.6));
    if(p.n==="Roof")p.o.position.y=p.y+f*6;else if(p.n==="Upper"&&!(p.o.parent&&p.o.parent.name==="Roof"))p.o.position.y=p.y+f*3;
    p.o.visible=f<.999;bldFade(p,k>0&&k<1?1-f:1);});}
/* dust: a fixed set of puffs, each with its own start time, place and size; their state is a function of t01 */
var BLD_DUSTT=null;
function bldDustTex(){if(BLD_DUSTT)return BLD_DUSTT;var c=document.createElement("canvas");c.width=c.height=64;var g=c.getContext("2d"),r=g.createRadialGradient(32,32,2,32,32,31);
  r.addColorStop(0,"rgba(196,184,162,.9)");r.addColorStop(.5,"rgba(160,150,132,.45)");r.addColorStop(1,"rgba(140,130,115,0)");g.fillStyle=r;g.fillRect(0,0,64,64);BLD_DUSTT=new THREE.CanvasTexture(c);BLD_DUSTT.encoding=THREE.sRGBEncoding;return BLD_DUSTT;}
function bldEdge(P,rnd){var i=Math.floor(rnd()*P.length),a=P[i],b=P[(i+1)%P.length],u=rnd();return [a[0]+(b[0]-a[0])*u,a[1]+(b[1]-a[1])*u];}
function bldDust(P,n,rnd,t0,t1,yMax,s0,s1,life,inward){var g=new THREE.Group(),it=[],cx=0,cz=0;P.forEach(function(p){cx+=p[0];cz+=p[1];});cx/=P.length;cz/=P.length;
  for(var i=0;i<n;i++){var e=bldEdge(P,rnd),k=inward?rnd()*.6:0,sp=new THREE.Sprite(new THREE.SpriteMaterial({map:bldDustTex(),transparent:true,opacity:0,depthWrite:false}));sp.renderOrder=3;sp.visible=false;g.add(sp);
    it.push({s:sp,t:t0+(t1-t0)*i/n,x:e[0]+(cx-e[0])*k,z:e[1]+(cz-e[1])*k,y:.3+rnd()*yMax,sz:s0+rnd()*(s1-s0),life:life,vx:(rnd()-.5)*.6,vz:(rnd()-.5)*.6});}return {g:g,it:it};}
function bldDustSet(d,t01,dur){d.it.forEach(function(p){var age=(t01-p.t)*dur,f=age/p.life;if(f<0||f>=1){p.s.visible=false;return;}p.s.visible=true;
  p.s.position.set(p.x+p.vx*age,p.y+age*.7,p.z+p.vz*age);p.s.scale.setScalar(p.sz*(1+f*1.6));p.s.material.opacity=.85*Math.sin(Math.PI*Math.min(1,f*1.3));});}
function bldFxDispose(fx){if(!fx)return;if(fx.g.parent)fx.g.parent.remove(fx.g);fx.g.traverse(function(o){if(o.isSprite)o.material.dispose();});if(fx.rub)fx.rub.material.dispose();}
/* construction fx: slab, scaffolding with lamps, dust. dur: seconds, for the lamp blink and the dust */
var BLD_SCAFM=new THREE.LineBasicMaterial({color:0xffb43a,transparent:true,opacity:.85}),BLD_SLAB=new THREE.MeshStandardMaterial({color:0x6f6a63,roughness:.95,metalness:0}),BLD_LAMP=new THREE.MeshBasicMaterial({color:0xffa020}),BLD_LAMPG=new THREE.BoxGeometry(.28,.28,.28);
function bldFxBuild(fp,h,seed,dur){var rnd=bldRand(seed),g=new THREE.Group(),P=polyOff(fp,.7),H=h+1.2,v=[],lamps=[];
  var slab=new THREE.Mesh(new THREE.ShapeGeometry(shapeOf(polyOff(fp,.25))).rotateX(-Math.PI/2),BLD_SLAB);slab.position.y=.02;slab.receiveShadow=true;g.add(slab);
  for(var i=0;i<P.length;i++){var a=P[i],b=P[(i+1)%P.length],len=Math.hypot(b[0]-a[0],b[1]-a[1]),n=Math.max(1,Math.round(len/3));
    for(var j=0;j<n;j++){var x=a[0]+(b[0]-a[0])*j/n,z=a[1]+(b[1]-a[1])*j/n;v.push(x,0,z,x,H,z);}for(var y=1.6;y<=H+.01;y+=1.6)v.push(a[0],y,a[1],b[0],y,b[1]);}
  var sg=new THREE.BufferGeometry();sg.setAttribute("position",new THREE.Float32BufferAttribute(v,3));var scaf=new THREE.Group();scaf.add(new THREE.LineSegments(sg,BLD_SCAFM));
  P.forEach(function(a,i){if(i%2)return;var m=new THREE.Mesh(BLD_LAMPG,BLD_LAMP);m.position.set(a[0],H+.2,a[1]);scaf.add(m);lamps.push(m);});g.add(scaf);
  var d=bldDust(fp,34,rnd,0,.88,h*.5,1.2,2.6,1.5,false);g.add(d.g);return {g:g,scaf:scaf,lamps:lamps,slab:slab,dust:d,dur:dur||8};}
/* build: Base, FacadeLower, then FacadeUpper/Upper grow bottom-up; the Roof drops in last; the scaffold rises ahead and goes */
function bldAnimBuild(ext,parts,t01,fx){var p=Math.max(0,Math.min(1,t01));
  parts.forEach(function(q){bldFade(q,1);q.o.rotation.z=0;
    if(q.n==="Roof"){var r=Math.max(0,Math.min(1,(p-.78)/.18));q.o.visible=r>0;q.o.position.y=q.y+(1-r*r)*4;bldSY(q,1);return;}
    var f=q.n==="Base"?p/.14:q.n==="FacadeLower"?(p-.12)/.36:(p-.44)/.32;f=Math.max(0,Math.min(1,f));var e=1-(1-f)*(1-f);q.o.visible=f>0;bldSY(q,Math.max(.001,e));q.o.position.y=q.y;});
  if(ext)bldProps(ext,parts,p>.9);
  if(fx){var so=p<.9?1:Math.max(0,1-(p-.9)/.1);fx.scaf.scale.y=Math.min(1,.05+p*1.5);fx.scaf.visible=so>0;BLD_SCAFM.opacity=.85;
    fx.lamps.forEach(function(m,i){m.visible=so>0&&(Math.floor(p*fx.dur*2.5+i)%2===0);});fx.slab.visible=p<.98;bldDustSet(fx.dust,p,fx.dur);}}
/* demolition fx: rubble (instanced) and a dust cloud */
var BLD_RUBG=new THREE.BoxGeometry(1,1,1),BLD_RUBM=new THREE.MeshStandardMaterial({color:0x5d5852,roughness:1,transparent:true,opacity:1});
function bldFxDemolish(fp,h,seed,dur){var rnd=bldRand(seed),g=new THREE.Group(),bb=polyBox(fp),M=new THREE.Matrix4(),Q=new THREE.Quaternion(),E=new THREE.Euler(),S=new THREE.Vector3(),V=new THREE.Vector3(),rub=new THREE.InstancedMesh(BLD_RUBG,BLD_RUBM.clone(),48),c=0;
  for(var i=0;i<400&&c<48;i++){var x=bb[0]+rnd()*(bb[1]-bb[0]),z=bb[2]+rnd()*(bb[3]-bb[2]);if(!pinPoly(x,z,fp))continue;var s=.4+rnd()*1.3;
    E.set(rnd()*3,rnd()*3,rnd()*3);Q.setFromEuler(E);S.set(s,s*.6,s*.8);V.set(x,s*.25,z);M.compose(V,Q,S);rub.setMatrixAt(c++,M);}
  rub.count=c;rub.castShadow=true;rub.visible=false;g.add(rub);var d=bldDust(fp,40,rnd,.02,.72,h*.5,2.2,4.6,2.2,true);g.add(d.g);return {g:g,rub:rub,dust:d,dur:dur||4};}
/* demolish: the roof caves in and fades, the walls sink, the base goes, rubble stays a moment and settles away */
function bldAnimDemolish(ext,parts,t01,fx){var p=Math.max(0,Math.min(1,t01));
  parts.forEach(function(q){var f;q.o.position.y=q.y;q.o.rotation.z=0;bldSY(q,1);
    if(q.n==="Roof"){f=Math.min(1,p/.32);q.o.position.y=q.y-f*f*6;q.o.rotation.z=f*.12;bldFade(q,p>0?Math.max(.001,1-Math.max(0,(p-.2)/.18)):1);q.o.visible=p<.38;}
    else if(q.n==="Base"){f=Math.max(0,Math.min(1,(p-.5)/.3));bldSY(q,Math.max(.001,1-f));bldFade(q,1);q.o.visible=f<1;}
    else{var a=q.n==="FacadeLower"?.28:.12;f=Math.max(0,Math.min(1,(p-a)/.36));bldSY(q,Math.max(.001,1-f*f));bldFade(q,p>0?Math.max(.001,1-Math.max(0,f-.6)/.4):1);q.o.visible=f<1;}});
  if(ext)bldProps(ext,parts,p<.25);
  if(fx){fx.rub.visible=p>.3&&p<.9;fx.rub.material.opacity=p<.72?1:Math.max(0,1-(p-.72)/.16);fx.rub.position.y=p<.72?0:-(p-.72)*1.2;bldDustSet(fx.dust,p,fx.dur);}}
/* ================= end of the building animations ================= */
/* the world's use of them: one building at a time under construction or coming down, driven by real time */
function consStart(B,p){consClear(B);B.cons={p:p||0,sv:0};B.fx=bldFxBuild(B.L.footprint,B.h,bldSeed(B.name),CONS_S);B.root.add(B.fx.g);if(B.Z)B.Z.rise=Math.max(.02,p);
  if(OPENB===B)OPENB=null;B.k=0;B.ka=-1;consApply(B);}
function consApply(B){if(B.ext)bldAnimBuild(B.ext,B.parts,B.cons.p,B.fx);else bldAnimBuild(null,[],B.cons.p,B.fx);}
function consDone(B){var Z=B.Z;consClear(B);if(Z){Z.rise=1;toast(Z.id+"'s building is finished · its crew moves in","ok");done("found");}
  else toast("The "+B.name+" is finished · open it and train its "+HNM[B.t]+(B.t==="planner"?" · next: the Sentinel watch":B.t==="sentinel"?" · next: the Mechanic shop":" · next: the crew buildings"),"ok");
  wSave();wbPaint();paintAll();}
function consClear(B){bldFxDispose(B.fx);B.fx=null;B.cons=null;B.demo=null;bldAnimReset(B.ext,B.parts);if(B.lip)B.lip.material.opacity=.6;B.ka=-1;}
function consCancel(B){if(!B.cons)return;var nm=B.name;consClear(B);unplaceB(B);if(WB.sel===B)WB.sel=null;wSave();wbPaint();toast("Stopped building "+nm+" · the site is clear","ok");}
function demoN(B){return B.Z?B.Z.members.length:HST[B.t].has?1:0;}
function demoAsk(B){var n=demoN(B);return n?"Demolish · discharge "+n+"?":"Demolish?";}
function demoStart(B){var n=demoN(B);
  if(B.Z){B.Z.members.forEach(function(u){if(u.state!=="silent")u.state="held";u.doing="discharged · its building is coming down";});log(B.Z,"floor","building demolished · "+n+" member"+(n===1?"":"s")+" discharged and stopped");}
  else if(HST[B.t].has||HST[B.t].q){var b=CHC[BT[B.t].chair].b();if(b&&b.root&&HST[B.t].has)floatAt(b.root,"discharged","#ff8a7a");HST[B.t].has=false;HST[B.t].q=null;}
  if(selB()===B)select("none");if(OPENB===B)OPENB=null;if(WB.sel===B)WB.sel=null;B.k=0;B.ka=-1;applyOpen(B);
  B.demo={p:0};B.fx=bldFxDemolish(B.L.footprint,B.h,bldSeed(B.name)+1,DEMO_S);B.root.add(B.fx.g);
  toast("Demolishing the "+(B.Z?B.Z.id+" building":B.name)+(n?" · "+n+" discharged":""),"warn");wSave();wbPaint();paintAll();}
function demoApply(B){var p=B.demo.p;bldAnimDemolish(B.ext,B.parts,p,B.fx);if(B.lip)B.lip.material.opacity=.6*(p<.86?1:Math.max(0,1-(p-.86)/.14));}
function demoDone(B){var nm=B.Z?B.Z.id+" building":B.name;consClear(B);unplaceB(B);wSave();wbPaint();paintAll();toast("The "+nm+" is gone"+(B.Z?" · its crew waits, stopped, for a new building":""),"ok");}
/* --- the tick: construction, demolition, host training, dust --- */
var CTU=0;
function consTick(dt){CTU+=dt;var ui=CTU>.25;if(ui)CTU=0;
  BLDS.forEach(function(B){
    if(B.cons){if(!window.__HOLD)B.cons.p=Math.min(1,B.cons.p+dt/CONS_S);if(B.Z)B.Z.rise=Math.max(.02,Math.min(.999,B.cons.p));consApply(B);
      B.cons.sv+=dt;if(B.cons.sv>2){B.cons.sv=0;wSave();}
      if(ui&&WB.on){var r=document.querySelector('.wbi[data-wbk="'+(B.Z?"crew:"+B.Z.id:B.t)+'"]');if(r){var i=r.querySelector(".wbp i"),st=r.querySelector(".st");if(i)i.style.width=Math.round(B.cons.p*100)+"%";if(st)st.textContent="building "+Math.round(B.cons.p*100)+"%";}}
      if(B.cons.p>=1)consDone(B);}
    else if(B.demo){if(!window.__HOLD)B.demo.p=Math.min(1,B.demo.p+dt/DEMO_S);demoApply(B);if(B.demo.p>=1)demoDone(B);}});
  HTS.forEach(function(t){var h=HST[t],b=CHC[BT[t].chair].b();if(b&&b.root)b.root.visible=h.has;
    if(h.q){h.q.left-=dt;if(h.q.left<=0){h.q=null;h.has=true;if(b&&b.root){b.root.visible=true;floatAt(b.root,"+1 "+HNM[t],"#5fd6ff");}toast("The "+HNM[t]+" is on duty in the "+BT[t].name,"ok");done("train");wSave();paintAll();}
      else if(ui&&hostSel()===t)paintInfo();}});}
/* ---------------- the world: buildings placed on the terrain ---------------- */''')
open("index.html", "w").write(s)
print("stage23 ok")
s = open("index.html").read()
R('pre:function(){', 'unclip:function(t){var B=HB[t];B.ext.traverse(function(o){if(o.isMesh)[].concat(o.material).forEach(function(m){m.clippingPlanes=null;m.needsUpdate=true;});});return [R.localClippingEnabled,PR.localClippingEnabled,(R.clippingPlanes||[]).length].join();},mdump:function(t){var m=null,o=null;HB[t].ext.traverse(function(q){if(q.isMesh&&!m){o=q;m=[].concat(q.material)[0];}});var r={};"type name depthTest depthWrite colorWrite blending side opacity transparent alphaTest visible premultipliedAlpha".split(" ").forEach(function(k){r[k]=m[k];});r.color=m.color&&m.color.getHexString();r.map=!!m.map;r.vis=o.visible;o.geometry.computeBoundingBox();r.gbb=o.geometry.boundingBox.min.toArray().concat(o.geometry.boundingBox.max.toArray()).map(function(x){return +x.toFixed(2);});var wb=new THREE.Box3().setFromObject(HB[t].ext);r.wbb=wb.min.toArray().concat(wb.max.toArray()).map(function(x){return +x.toFixed(1);});r.parentChain=(function(){var a=[];for(var q=o;q;q=q.parent)a.push((q.name||q.type)+":"+q.scale.y.toFixed(2)+":"+q.position.y.toFixed(1));return a.join(">");})();r.scale=o.scale.toArray();r.wscale=o.getWorldScale(new THREE.Vector3()).toArray();return JSON.stringify(r);},red:function(t){var mm=new THREE.MeshBasicMaterial({color:0xff0000});HB[t].ext.traverse(function(o){if(o.isMesh)o.material=mm;});},rinfo:function(){return [R.info.render.calls,R.info.render.triangles].join();},extv:function(t,v){HB[t].ext.visible=v;},nofc:function(t){HB[t].ext.traverse(function(o){o.frustumCulled=false;});},cfast:function(t,v){var B=HB[t]||zoneById(t).B;if(B.cons)B.cons.p=v;if(B.demo)B.demo.p=v;},hold:function(v){window.__HOLD=v;},bdbg:function(t){var B=HB[t]||zoneById(t).B;var o={k:B.k,cons:!!B.cons,ext:!!B.ext,extVis:B.ext&&B.ext.visible,rootVis:B.root.visible,mw:(function(){var m=null;B.ext.traverse(function(o){if(o.isMesh&&!m)m=o;});return {e:m.matrixWorld.elements.map(function(x){return +x.toFixed(2);}),auto:m.matrixAutoUpdate,pauto:m.parent.matrixAutoUpdate,fc:m.frustumCulled,lay:m.layers.mask,ro:m.renderOrder,geo:m.geometry.attributes.position.count,dr:JSON.stringify(m.geometry.drawRange)};})(),kids:B.ext.children.map(function(c){return c.name+":"+c.visible;}),live:(function(){var n=0,t=0;B.ext.traverse(function(o){if(o.isMesh){t++;if(live(o))n++;}});return n+"/"+t;})(),mvis:(function(){var a=[];B.ext.traverse(function(o){if(o.isMesh&&a.length<6)a.push(o.name+":"+o.visible+":"+[].concat(o.material).map(function(m){return m.visible+"/"+m.opacity+"/"+m.side+"/"+(m.clippingPlanes?m.clippingPlanes.length:0);}).join(","));});return a;})(),inScene:!!B.root.parent,parts:B.parts.map(function(q){return q.n+":"+q.o.visible+":"+q.o.scale.y.toFixed(2)+":"+q.o.position.y.toFixed(1)+":"+q.mats.map(function(m){return m.opacity.toFixed(2)+(m.transparent?"t":"")+(m.visible?"":"H");}).join(",");})};return JSON.stringify(o);},pre:function(){')
open("index.html", "w").write(s)
