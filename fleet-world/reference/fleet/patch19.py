# stage 19: the world builder, part 2 - the terrain, the start screen, the World menu and the builder palette.
# A procedural dusty ground (tileable value-noise detail, low-frequency colour variation, fog at the rim); a faint
# 1 m / 10 m build grid only while building. Start: "Load demo host" or "Build your own". Build order is gated:
# Planner HQ, Sentinel watch, Mechanic shop, then one crew building per crew. A ghost follows the cursor on a 1 m grid,
# R turns it 90 degrees, it goes red when it comes within 2 m of another footprint; click places, Esc cancels.
# Placed buildings can be moved and demolished (host buildings are protected while their dependants stand).
s = open("index.html").read()
def R(a, b, n=1):
    global s
    c = s.count(a)
    assert c == n, (c, a[:90])
    s = s.replace(a, b)

# ---- the terrain
R('''var ground=new THREE.Mesh(new THREE.PlaneGeometry(420,420),new THREE.MeshStandardMaterial({color:0x060b13,roughness:1}));
ground.rotation.x=-Math.PI/2;ground.receiveShadow=true;scene.add(ground);
var grid=new THREE.GridHelper(420,210,0x0f1c2c,0x0a1520);grid.position.y=0.01;scene.add(grid);''', r'''/* the ground: dusty, low-contrast soil. A tileable value-noise detail map (12 m tile) times a low-frequency colour wash in the vertices */
function vnoise(n,seed){var a=new Float32Array(n*n),r=seed;for(var i=0;i<n*n;i++){r=(r*16807)%2147483647;a[i]=r/2147483647;}
  return function(x,y){var x0=Math.floor(x),y0=Math.floor(y),fx=x-x0,fy=y-y0;fx=fx*fx*(3-2*fx);fy=fy*fy*(3-2*fy);var X0=((x0%n)+n)%n,Y0=((y0%n)+n)%n,X1=(X0+1)%n,Y1=(Y0+1)%n;
    return (a[Y0*n+X0]*(1-fx)+a[Y0*n+X1]*fx)*(1-fy)+(a[Y1*n+X0]*(1-fx)+a[Y1*n+X1]*fx)*fy;};}
function groundTex(){var N=512,c=document.createElement("canvas");c.width=c.height=N;var g=c.getContext("2d"),im=g.createImageData(N,N),d=im.data;
  var O=[[4,.30],[8,.24],[16,.17],[32,.12],[64,.09],[128,.08]].map(function(q,i){var f=vnoise(q[0],97+i*31);return [f,q[0]/N,q[1]];}),seed=12345;
  for(var y=0;y<N;y++)for(var x=0;x<N;x++){var v=0;for(var i=0;i<O.length;i++)v+=O[i][0](x*O[i][1],y*O[i][1])*O[i][2];
    seed=(seed*16807)%2147483647;var gr=seed/2147483647,k=.74+.5*v+(gr-.5)*.1,j=(y*N+x)*4;
    d[j]=Math.min(255,58*k);d[j+1]=Math.min(255,53*k);d[j+2]=Math.min(255,45*k);d[j+3]=255;}
  g.putImageData(im,0,0);
  /* pebbles and small dark pits, sparse and soft */
  for(var p=0;p<900;p++){var px=Math.random()*N,py=Math.random()*N,r=.6+Math.random()*1.6,l=Math.random()<.5;g.fillStyle=l?"rgba(120,112,98,.22)":"rgba(14,13,11,.25)";g.beginPath();g.arc(px,py,r,0,7);g.fill();}
  var t=new THREE.CanvasTexture(c);t.wrapS=t.wrapT=THREE.RepeatWrapping;t.encoding=THREE.sRGBEncoding;t.anisotropy=8;return t;}
TER=150;var GSZ=640,gtx=groundTex();gtx.repeat.set(GSZ/12,GSZ/12);
var ggeo=new THREE.PlaneGeometry(GSZ,GSZ,128,128),gcol=[],gn1=vnoise(16,7),gn2=vnoise(16,11);
for(var gi=0;gi<ggeo.attributes.position.count;gi++){var gx=ggeo.attributes.position.getX(gi),gy=ggeo.attributes.position.getY(gi),u=gx/GSZ*5+8,w=gy/GSZ*5+8,m=.82+.3*gn1(u,w)+.08*gn2(u*3,w*3),wm=gn2(u*.7+3,w*.7)-.5;
  gcol.push(m*(1+wm*.08),m,m*(1-wm*.1));}
ggeo.setAttribute("color",new THREE.Float32BufferAttribute(gcol,3));
var ground=new THREE.Mesh(ggeo,new THREE.MeshStandardMaterial({map:gtx,vertexColors:true,roughness:1,metalness:0}));
ground.rotation.x=-Math.PI/2;ground.receiveShadow=true;scene.add(ground);
scene.fog=new THREE.Fog(0x03060c,240,560);
/* the build grid: 1 m lines near the cursor, 10 m lines across the terrain, only while building */
var grid=new THREE.Mesh(new THREE.PlaneGeometry(2*TER+20,2*TER+20),new THREE.ShaderMaterial({transparent:true,depthWrite:false,extensions:{derivatives:true},
  uniforms:{uC:{value:new THREE.Vector2()},uR:{value:46},uCol:{value:new THREE.Color(0xd8c8a8)}},
  vertexShader:"varying vec2 vW;void main(){vec4 w=modelMatrix*vec4(position,1.);vW=w.xz;gl_Position=projectionMatrix*viewMatrix*w;}",
  fragmentShader:"uniform vec2 uC;uniform float uR;uniform vec3 uCol;varying vec2 vW;float ln(vec2 p,float s){vec2 q=p/s;vec2 g=abs(fract(q-.5)-.5)/fwidth(q);return 1.-min(min(g.x,g.y),1.);}"+
    "void main(){float f=1.-smoothstep(uR*.35,uR,length(vW-uC));float e=step(abs(vW.x),"+TER.toFixed(1)+")*step(abs(vW.y),"+TER.toFixed(1)+");float a=(ln(vW,1.)*.16*f+ln(vW,10.)*(.07+.16*f))*e;gl_FragColor=vec4(uCol,a);}"}));
grid.rotation.x=-Math.PI/2;grid.position.y=.03;grid.renderOrder=1;grid.visible=false;scene.add(grid);''')

# ---- the top bar: the World menu
R('<span class="tag">concept · placeholder data</span>', '<span class="tag">concept · placeholder data</span>\n  <div class="wmenu" id="wmenu"><button class="wbtn" id="wbtn" aria-haspopup="true" title="The world: builder, demo, empty, export, import">World ▾</button><div class="wlist" id="wlist" role="menu"></div></div>')
R('<div id="phone"></div>', '''<div id="phone"></div>
<div class="wb" id="wb" aria-label="world builder"></div>
<div id="btip"></div><div id="gtag" class="lab"></div>
<input type="file" id="wimport" accept=".json,application/json" hidden>
<div id="wstart" role="dialog" aria-label="start"><div class="box">
  <h1>Fleet World</h1><p>Start from an empty terrain and build the host: the <b style="color:#ffb050">Planner HQ</b> first (the planner moves in), then the <b style="color:#ff5a4a">Sentinel watch</b>, the <b style="color:#3cff64">Mechanic shop</b>, then a crew building for each crew, anywhere you like.</p>
  <div class="row"><button class="btn pri" id="wsdemo">Load demo host<small>every building placed, every crew at work</small></button><button class="btn" id="wsown">Build your own<small>an empty terrain and the builder</small></button></div>
  <a id="wsimp">or import a saved world (JSON)</a>
</div></div>''')
R('</style>\n\n<canvas id="world"', r'''.wmenu{position:relative}
.wbtn{font:600 11px var(--display);letter-spacing:.14em;text-transform:uppercase;color:var(--ink);background:rgba(10,18,28,.9);border:1px solid var(--edge);border-radius:6px;padding:4px 10px;cursor:pointer}
.wbtn:hover,.wmenu.on .wbtn{border-color:var(--cyan);color:var(--cyan)}
.wlist{position:absolute;left:0;top:30px;min-width:220px;background:rgba(6,12,20,.97);border:1px solid var(--edge);border-radius:8px;padding:5px;display:none;z-index:30;box-shadow:0 10px 30px rgba(0,0,0,.5)}
.wmenu.on .wlist{display:block}
.wlist button{display:flex;width:100%;align-items:center;gap:8px;background:none;border:0;border-radius:5px;color:var(--soft);font:500 12.5px var(--body);padding:7px 9px;text-align:left;cursor:pointer}
.wlist button:hover{background:rgba(95,214,255,.09);color:var(--ink)}.wlist button kbd{margin-left:auto;font:500 10px var(--mono);color:var(--muted)}
.wlist button.warn{color:var(--bad)}.wlist hr{border:0;border-top:1px solid var(--line);margin:4px 2px}
.wb{position:fixed;left:14px;top:54px;width:300px;max-height:calc(100vh - 262px);overflow:auto;background:rgba(6,12,20,.94);border:1px solid var(--edge);border-radius:10px;padding:10px 12px;z-index:6;display:none;flex-direction:column;gap:6px}
body.wbon .wb{display:flex}body.wbon .steps{display:none}
.wb h2{margin:0;display:flex;align-items:center;gap:8px;font:700 11px var(--display);letter-spacing:.18em;text-transform:uppercase;color:var(--cyan)}
.wb h2 small{font:500 10px var(--mono);letter-spacing:0;color:var(--muted)}.wb h2 button{margin-left:auto}
.wb .sec{font:600 10px var(--display);letter-spacing:.16em;text-transform:uppercase;color:var(--muted);margin-top:4px;display:flex}.wb .sec small{margin-left:auto;font:500 10px var(--mono);letter-spacing:0}
.wbi{display:grid;grid-template-columns:12px 1fr auto;gap:8px;align-items:center;padding:6px 7px;border:1px solid var(--line);border-radius:7px;background:rgba(10,18,28,.7)}
.wbi>i{width:10px;height:10px;border-radius:2px;background:var(--c);box-shadow:0 0 6px var(--c)}
.wbi b{display:block;font:600 12.5px var(--body);color:var(--ink)}.wbi small{display:block;font:500 10.5px var(--mono);color:var(--muted)}
.wbi .st{font:600 9.5px var(--mono);letter-spacing:.04em;text-transform:uppercase;padding:1px 5px;border-radius:3px;margin-left:5px;vertical-align:1px}
.wbi.placed .st{color:#5fce9b;background:rgba(95,206,155,.12)}.wbi.next .st{color:#f7bd4e;background:rgba(247,189,78,.14)}.wbi.avail .st{color:var(--cyan);background:rgba(95,214,255,.1)}.wbi.locked .st{color:var(--dim);background:rgba(70,86,106,.15)}
.wbi.locked{opacity:.55}.wbi.locked>i{box-shadow:none;opacity:.5}
.wbi.next{border-color:rgba(247,189,78,.55)}.wbi.cur{border-color:var(--cyan);background:rgba(95,214,255,.07)}.wbi.sel{border-color:var(--c)}
.wbi .bb{display:flex;gap:4px}
.wbi button,.wb h2 button{font:600 10.5px var(--body);color:var(--soft);background:rgba(20,34,50,.9);border:1px solid var(--edge);border-radius:5px;padding:3px 7px;cursor:pointer}
.wbi button:hover,.wb h2 button:hover{border-color:var(--cyan);color:var(--ink)}
.wbi button.pri{color:#0b1220;background:var(--amber);border-color:var(--amber)}.wbi button.bad{color:#fff;background:#b8322a;border-color:#ff5147}
.wbi button[disabled]{opacity:.4;cursor:not-allowed}
.wb .wbh{font:500 11px var(--body);color:var(--muted);line-height:1.5;border-top:1px solid var(--line);padding-top:6px}.wb .wbh kbd,#gtag kbd{font:600 10px var(--mono);color:var(--ink);border:1px solid var(--edge);border-radius:3px;padding:0 4px}
.lab.room.bl{text-transform:none;letter-spacing:0;font:600 10px var(--body);text-align:center;transform:translate(-50%,-100%);padding:2px 7px;border-width:1px;background:rgba(3,7,13,.78);pointer-events:none}
.lab.room.bl b{display:block;font:700 10.5px var(--display);letter-spacing:.12em;text-transform:uppercase}.lab.room.bl small{display:block;color:var(--soft);font:500 9px var(--mono)}
#btip{position:fixed;z-index:20;display:none;pointer-events:none;background:rgba(4,9,16,.95);border:1px solid var(--edge);border-radius:7px;padding:6px 9px;max-width:250px;font:500 11.5px var(--body);color:var(--soft)}
#btip b{display:block;font:700 12px var(--display);letter-spacing:.12em;text-transform:uppercase}#btip span{display:block;font:500 10.5px var(--mono)}#btip small{display:block;color:var(--muted);margin-top:2px}
#gtag{transform:translate(-50%,-100%);font:600 11px var(--body);border-left:3px solid var(--c,#5fce9b);padding:3px 8px}#gtag.bad{border-color:var(--bad);color:#ffb3ad}
#wstart{position:fixed;inset:0;z-index:40;display:none;place-items:center;background:radial-gradient(ellipse at center,rgba(3,6,12,.55),rgba(3,6,12,.88))}
#wstart.on{display:grid}
#wstart .box{width:min(640px,92vw);background:rgba(6,12,20,.96);border:1px solid var(--edge);border-radius:14px;padding:26px 30px;box-shadow:0 20px 60px rgba(0,0,0,.6)}
#wstart h1{margin:0 0 8px;font:700 24px var(--display);letter-spacing:.22em;text-transform:uppercase;color:var(--ink)}
#wstart p{margin:0 0 18px;color:var(--soft);font:400 14px/1.55 var(--body)}
#wstart .row{display:flex;gap:12px}#wstart .btn{flex:1;display:flex;flex-direction:column;align-items:flex-start;gap:3px;padding:12px 14px;font:700 14px var(--display);letter-spacing:.08em;text-transform:uppercase;border-radius:9px;cursor:pointer;border:1px solid var(--edge);background:rgba(16,28,42,.9);color:var(--ink)}
#wstart .btn small{font:500 11.5px var(--body);letter-spacing:0;text-transform:none;color:var(--muted)}#wstart .btn.pri{background:var(--cyan);border-color:var(--cyan);color:#04111c}#wstart .btn.pri small{color:#0d3346}
#wstart .btn:hover{filter:brightness(1.12)}#wstart a{display:inline-block;margin-top:14px;font:500 12px var(--body);color:var(--muted);cursor:pointer;text-decoration:underline}
</style>

<canvas id="world"''')

# ---- the builder
R('/* ---------------- selection: none → room → member, Esc goes back up ---------------- */', r'''/* ---------------- the builder: start screen, World menu, palette, ghost ---------------- */
function wStart(on){$("wstart").classList.toggle("on",!!on);}
function wbShow(on){WB.on=!!on;document.body.classList.toggle("wbon",WB.on);grid.visible=WB.on;paintHint();if(!WB.on){if(PLACE)wbCancel();WB.sel=null;WB.conf=null;}wbPaint();}
function hostOk(t){return HB[t]&&HB[t].placed;}
function wbState(t,Z){var B=Z?Z.B:HB[t];if(B&&B.placed)return "placed";
  var need=t==="sentinel"?"planner":t==="mechanic"?"sentinel":t==="crew"?"mechanic":null;if(need&&!hostOk(need))return "locked";
  if(t!=="crew")return "next";var first=ZONES.filter(function(z){return !z.placed;})[0];return first===Z?"next":"avail";}
function wbProt(B){if(B.t==="planner"&&hostOk("sentinel"))return "the Sentinel watch depends on it: demolish that first";
  if(B.t==="sentinel"&&hostOk("mechanic"))return "the Mechanic shop depends on it: demolish that first";
  if(B.t==="mechanic"&&ZONES.some(function(z){return z.placed;}))return "crew buildings stand: demolish them first";return "";}
function sizeOf(L){return (2*L.W+.7).toFixed(1)+" × "+(2*L.D+.7).toFixed(1)+" m";}
function wbRow(t,Z){var st=wbState(t,Z),B=Z?Z.B:HB[t],key=Z?"crew:"+Z.id:t,L=Z?LAYOUT:HL[t],col=Z?hex(Z.color):BT[t].col,cur=PLACE&&(PLACE.mv?PLACE.mv===B:PLACE.t===t&&PLACE.zid===(Z&&Z.id));
  var nm=Z?Z.id:BT[t].name,sub=Z?Z.repo+" · "+Z.members.length+"/10":sizeOf(L)+" · "+BT[t].who,btn="",lbl={placed:"placed",next:"next",avail:"ready",locked:"locked"}[st];
  if(cur)btn='<button data-wbc="cancel">Cancel</button>';
  else if(st==="placed"){var pr=wbProt(B);btn=WB.conf===B?'<button class="bad" data-wbc="demo:'+key+'">Demolish?</button><button data-wbc="keep">Keep</button>':'<button data-wbc="move:'+key+'" title="Pick it up and place it again (R turns it)">Move</button><button data-wbc="ask:'+key+'"'+(pr?' disabled title="'+esc(pr)+'"':' title="Remove it from the terrain'+(Z?": its crew waits, unhoused, until you place it again":"")+'"')+'>Demolish</button>';}
  else if(st!=="locked")btn='<button class="'+(st==="next"?"pri":"")+'" data-wbc="place:'+key+'">Place</button>';
  else sub=t==="sentinel"?"place the Planner HQ first":t==="mechanic"?"place the Sentinel watch first":"place the Mechanic shop first";
  return '<div class="wbi '+st+(cur?" cur":"")+(B&&WB.sel===B?" sel":"")+'" style="--c:'+col+'" data-wbk="'+key+'"><i></i><span><b>'+esc(nm)+'<span class="st">'+lbl+'</span></b><small>'+esc(sub)+'</small></span><span class="bb">'+btn+'</span></div>';}
function wbPaint(){var el=$("wb");if(!el)return;if(!WB.on){el.innerHTML="";return;}
  var nz=ZONES.filter(function(z){return z.placed;}).length,nb=BLDS.filter(function(B){return B.placed;}).length;
  el.innerHTML='<h2>World builder<small>'+nb+' placed</small><button data-wbc="done" title="Close the builder">Done</button></h2>'
    +'<div class="sec">Host</div>'+["planner","sentinel","mechanic"].map(function(t){return wbRow(t,null);}).join("")
    +'<div class="sec">Crew buildings<small>'+nz+' / '+ZONES.length+'</small></div>'+ZONES.map(function(Z){return wbRow("crew",Z);}).join("")
    +'<div class="wbh">'+(PLACE?'Placing <b style="color:var(--ink)">'+esc(PLACE.Z?PLACE.Z.id:BT[PLACE.t].name)+'</b>: click to place · <kbd>R</kbd> turns it 90° · <kbd>Esc</kbd> cancels · right-drag pans, the wheel zooms':'Buildings snap to a 1 m grid and keep 2 m apart. Click a building to open it; Move picks it up again.')+'</div>';}
function wbStartPlace(t,zid,mv){if(PLACE)wbCancel();$("btip").style.display="none";HOVERB=null;var Z=t==="crew"?zoneById(zid):null,L=t==="crew"?LAYOUT:HL[t],hx=Z?Z.color:BT[t].hex;
  PLACE={t:t,zid:zid||null,Z:Z,L:L,r:mv?mv.r:0,x:mv?mv.x:Math.round(CAM.target.x),z:mv?mv.z:Math.round(CAM.target.z),mv:mv||null,ok:false,poly:[],why:"",hx:hx};
  if(mv){PLACE.orig=[mv.x,mv.z,mv.r];WB.sel=null;unplaceB(mv);}
  var g=new THREE.Group(),gm=new THREE.MeshStandardMaterial({color:hx,emissive:hx,emissiveIntensity:.25,transparent:true,opacity:.5,depthWrite:false,roughness:.6});PLACE.gm=gm;
  var fill=new THREE.Mesh(new THREE.ShapeGeometry(shapeOf(L.footprint)).rotateX(-Math.PI/2),new THREE.MeshBasicMaterial({color:hx,transparent:true,opacity:.18,depthWrite:false}));fill.position.y=.05;g.add(fill);PLACE.fill=fill;
  var band=new THREE.Mesh(bandGeo(L.footprint,0,2),new THREE.MeshBasicMaterial({color:hx,transparent:true,opacity:.22,depthWrite:false}));band.position.y=.045;g.add(band);PLACE.band=band;
  extLoad(t).then(function(G){if(!G||!PLACE||PLACE.g!==g)return;var e=G.scene.clone(true);e.traverse(function(o){if(o.isMesh){o.material=gm;o.castShadow=false;}});g.add(e);});
  scene.add(g);PLACE.g=g;wbUpdate();wbPaint();}
function wbUpdate(){var P=PLACE;if(!P)return;P.poly=tPoly(P.L.footprint,P.x,P.z,P.r);var b=polyBox(P.poly),why="";
  if(b[0]<-TER||b[1]>TER||b[2]<-TER||b[3]>TER)why="off the edge of the terrain";
  else BLDS.forEach(function(B){if(why||!B.placed)return;var dd=polyDist(P.poly,wPoly(B));if(dd<2)why=dd===0?"overlaps "+B.name:"too close to "+B.name+": keep 2 m";});
  P.ok=!why;P.why=why;P.g.position.set(P.x,0,P.z);P.g.rotation.y=P.r*Math.PI/2;
  var c=P.ok?P.hx:0xff3b30;P.gm.color.set(c);P.gm.emissive.set(c);P.gm.opacity=P.ok?.5:.55;P.fill.material.color.set(c);P.band.material.color.set(P.ok?0x5fce9b:0xff3b30);P.band.material.opacity=P.ok?.16:.3;
  grid.material.uniforms.uC.value.set(P.x,P.z);}
function wbGhost(e){var p=groundAt(e.clientX,e.clientY);if(!p||!PLACE)return;PLACE.x=Math.round(p.x);PLACE.z=Math.round(p.z);PLACE.sx=e.clientX;PLACE.sy=e.clientY;wbUpdate();}
function wbEnd(){if(PLACE&&PLACE.g)scene.remove(PLACE.g);PLACE=null;$("gtag").classList.remove("on");}
function wbCancel(){var P=PLACE;if(!P)return;wbEnd();if(P.mv)placeB(P.mv,P.orig[0],P.orig[1],P.orig[2]);wbPaint();}
function wbPlace(){var P=PLACE;if(!P)return;wbUpdate();if(!P.ok){toast("Can't place it here: "+P.why,"warn");return;}
  var B=P.mv||bFor(P.t,P.zid),first=!P.mv;wbEnd();placeB(B,P.x,P.z,P.r);wSave();WB.sel=B;wbPaint();
  if(first){if(B.t==="planner")toast("Planner HQ placed · the planner moves in. Next: the Sentinel watch","ok");else if(B.t==="sentinel")toast("Sentinel watch placed · the sentinel takes its post. Next: the Mechanic shop","ok");
    else if(B.t==="mechanic")toast("Mechanic shop placed · the mechanic moves in. Next: the crew buildings","ok");else{toast(B.Z.id+"'s building placed · its crew is at work","ok");done("found");}}
  else toast(B.name+" moved","ok");}
function wbKey(k,e){if(PLACE){if(k==="r"){PLACE.r=(PLACE.r+(e.shiftKey?3:1))%4;wbUpdate();return true;}if(k==="escape"){wbCancel();return true;}}
  if(k==="escape"&&$("wmenu").classList.contains("on")){$("wmenu").classList.remove("on");return true;}return false;}
function wbDo(c){var a=c.split(":"),key=a.slice(1).join(":"),B=key?(key.indexOf("crew:")===0?zoneById(key.slice(5)).B:HB[key]||null):null;
  if(a[0]==="done")return wbShow(false);if(a[0]==="cancel")return wbCancel();if(a[0]==="keep"){WB.conf=null;return wbPaint();}
  if(a[0]==="place"){if(key.indexOf("crew:")===0)wbStartPlace("crew",key.slice(5));else wbStartPlace(key);return;}
  if(a[0]==="move"&&B)return wbStartPlace(B.t,B.Z&&B.Z.id,B);
  if(a[0]==="ask"&&B){WB.conf=B;return wbPaint();}
  if(a[0]==="demo"&&B){var pr=wbProt(B);WB.conf=null;if(pr){toast("Can't demolish "+B.name+": "+pr,"warn");return wbPaint();}unplaceB(B);if(WB.sel===B)WB.sel=null;wSave();wbPaint();toast(B.name+" demolished"+(B.Z?" · its crew waits for a new building":""),"ok");}}
function wExport(){var j=JSON.stringify(wData(),null,2),a=document.createElement("a");a.href=URL.createObjectURL(new Blob([j],{type:"application/json"}));a.download="fleet-world.json";document.body.appendChild(a);a.click();setTimeout(function(){URL.revokeObjectURL(a.href);a.remove();},500);toast("World exported · fleet-world.json","ok");}
function wImport(f){if(!f)return;var r=new FileReader();r.onload=function(){var o=null;try{o=JSON.parse(r.result);}catch(e){toast("That file is not JSON","bad");return;}if(wLoad(o)){wStart(false);}};r.readAsText(f);}
function wMenu(){var n=BLDS.filter(function(B){return B.placed;}).length;
  $("wlist").innerHTML=[["builder",(WB.on?"Close the builder":"Open the builder")],["home","Home view","0"],null,["empty",WB.clr?"Clear all "+n+" buildings? Click again":"New empty terrain",null,WB.clr?"warn":""],["demo","Load demo host"],null,["export","Export JSON"],["import","Import JSON…"]]
    .map(function(i){return i?'<button data-wm="'+i[0]+'" class="'+(i[3]||"")+'">'+i[1]+(i[2]?'<kbd>'+i[2]+'</kbd>':'')+'</button>':'<hr>';}).join("");}
document.addEventListener("click",function(e){var t=e.target;
  var wb=t.closest&&t.closest("[data-wbc]");if(wb){e.stopPropagation();wbDo(wb.dataset.wbc);return;}
  var row=t.closest&&t.closest(".wbi.placed[data-wbk]");if(row){var k=row.dataset.wbk,B=k.indexOf("crew:")===0?zoneById(k.slice(5)).B:HB[k];if(B)openBld(B);return;}
  if(t.id==="wbtn"){WB.clr=false;wMenu();$("wmenu").classList.toggle("on");return;}
  var wm=t.closest&&t.closest("[data-wm]");
  if(wm){var c=wm.dataset.wm;if(c==="empty"&&!WB.clr&&BLDS.some(function(B){return B.placed;})){WB.clr=true;wMenu();return;}$("wmenu").classList.remove("on");WB.clr=false;
    if(c==="builder")wbShow(!WB.on);else if(c==="home")homeView();else if(c==="empty"){wLoad({version:1,buildings:[]});wbShow(true);}else if(c==="demo"){wLoad(DEMO);}else if(c==="export")wExport();else if(c==="import")$("wimport").click();return;}
  if(!(t.closest&&t.closest("#wmenu")))$("wmenu").classList.remove("on");
  if(t.id==="wsdemo"||t.closest&&t.closest("#wsdemo")){wLoad(DEMO);wStart(false);return;}
  if(t.id==="wsown"||t.closest&&t.closest("#wsown")){wLoad({version:1,buildings:[]},true);wStart(false);wbShow(true);toast("Place the Planner HQ first: the planner comes with it","ok");return;}
  if(t.id==="wsimp"){$("wimport").click();return;}},true);
document.addEventListener("mousemove",function(e){if(e.target!==canvas){var t=$("btip");if(t.style.display!=="none"){t.style.display="none";HOVERB=null;}}});
$("wimport").addEventListener("change",function(){wImport(this.files[0]);this.value="";});
/* the ghost's tag: what it is, or why it can't go there */
function gtagTick(){var g=$("gtag");if(!PLACE){return;}var v=new THREE.Vector3(PLACE.x,8,PLACE.z);v.project(cam);g.classList.add("on");g.classList.toggle("bad",!PLACE.ok);g.style.setProperty("--c",hex(PLACE.hx));
  var t=PLACE.ok?'<b>'+esc(PLACE.Z?PLACE.Z.id:BT[PLACE.t].name)+'</b> · click to place · <kbd>R</kbd> turn · <kbd>Esc</kbd> cancel':'✕ '+esc(PLACE.why);if(g._t!==t){g.innerHTML=t;g._t=t;}
  g.style.left=((v.x+1)/2*innerWidth)+"px";g.style.top=((1-v.y)/2*innerHeight)+"px";}
''' + '/* ---------------- selection: none → room → member, Esc goes back up ---------------- */')
R("  else h='Click a <b>room</b> to see its crew · click a <b>droid</b> to open it · <kbd>?</kbd> for every control';", "  else h=WB.on?'<b>World builder</b> · place, move or demolish buildings · <kbd>R</kbd> turns the ghost · <kbd>Esc</kbd> cancels':'Click a <b>building</b> to open it · click a <b>droid</b> to open it · <kbd>0</kbd> home view · <kbd>?</kbd> for every control';")
R('  bldTick(dt);', '  bldTick(dt);gtagTick();if(WB.on&&!PLACE)grid.material.uniforms.uC.value.set(CAM.target.x,CAM.target.z);')
# help: the builder's controls
R('    <li>Right-drag pans, the wheel zooms, the map jumps.</li></ul></div>', '    <li>Right-drag pans, the wheel zooms, the map jumps; click a building on the map to open it.</li>\n    <li>Click a building to open it; far buildings stay closed.</li>\n    <li>World ▾ › Builder: place, move (<kbd>R</kbd> turns, <kbd>Esc</kbd> cancels), demolish.</li></ul></div>')
R('<li><kbd>1</kbd>–<kbd>9</kbd> select a room · <kbd>Esc</kbd> one level up</li>', '<li><kbd>1</kbd>–<kbd>9</kbd> open a crew building · <kbd>0</kbd> home view · <kbd>Esc</kbd> one level up</li>')
open("index.html", "w").write(s)
print("stage19 ok")
