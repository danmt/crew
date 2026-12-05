# stage 28: a bit of an alien planet, seeded per world. Restrained: the dirt stays the base and the buildings stay the stars.
#   seed: made when a world starts (a new world gets a random one, the demo a fixed one), saved with the world and the
#         export; old saves derive one; World > New planet seed rolls another.
#   biome: one, "dust" (ochre soil with a faint violet-grey shift, teal crystals), in a BIOMES table: the seed varies placement
#          only. A world stores {seed, biome}; a new biome is a new table entry (an admin picks one at bootstrap, later).
#   ground: the same soil, multiplied by a macro map: the biome's gentle tint, low-frequency mottling, a few darker crater
#           rings and dry cracks. Fog and background follow the biome.
#   scatter: instanced and sparse, mostly at the edges and in clusters: faceted rocks in three sizes and pebbles, a few
#           softly glowing crystal outcrops, stalks, bulb pods, fronds, puffballs and moss patches (swaying gently in the
#           vertex shader), and two landmarks far out (a mesa, a coral spire). About ten draw calls.
#   clear zones: every building (footprint + its road band), the plaza between them and the construction ghost; instances
#           inside are hidden (never regenerated) when buildings are placed, moved or demolished. Hidden in a locked building.
s = open("index.html").read()
def R(a, b, n=1):
    global s
    c = s.count(a)
    assert c == n, (c, a[:90])
    s = s.replace(a, b)

# the ground: a macro map on its own uv (the whole 640 m plane), multiplied in after the soil map
R('var ground=new THREE.Mesh(ggeo,new THREE.MeshStandardMaterial({map:gtx,vertexColors:true,roughness:1,metalness:0}));',
  'var GMAC={value:null},gmat=new THREE.MeshStandardMaterial({map:gtx,vertexColors:true,roughness:1,metalness:0});\n'
  'gmat.onBeforeCompile=function(sh){sh.uniforms.uMac=GMAC;sh.vertexShader=sh.vertexShader.replace("#include <common>","#include <common>\\nvarying vec2 vMac;").replace("#include <begin_vertex>","#include <begin_vertex>\\nvMac=uv;");\n'
  '  sh.fragmentShader=sh.fragmentShader.replace("#include <common>","#include <common>\\nvarying vec2 vMac;uniform sampler2D uMac;").replace("#include <map_fragment>","#include <map_fragment>\\ndiffuseColor.rgb*=texture2D(uMac,vMac).rgb*2.0;");};\n'
  'var ground=new THREE.Mesh(ggeo,gmat);')

R('/* ---------------- the world: buildings placed on the terrain ---------------- */', r'''/* ---------------- stage 28: the planet ---------------- */
/* biomes: one entry per biome, data only. A world stores {seed, biome}; the seed varies placement (rocks, plants,
   crystals, crater rings, channels, mottling), the biome everything else. A new biome is a new entry here. */
var BIOMES={dust:{name:"dust",tint:[1.04,.97,1.02],bg:0x06050b,fog:0x08070d,acc:0x6fdccb,flora:[0x6f8a70,0x8a6f7e,0x9a8f66],rock:0x635550,moss:0x434a3c,
  craters:9,channels:12,scatter:{rockFields:18,rocks:30,crystals:6,flora:26}}};
var BIOME0="dust";
var PLANET={seed:-1,biome:null,pal:null,g:new THREE.Group(),inst:[],land:[],u:{uST:{value:0}},clr:0};PLANET.g.name="Planet";scene.add(PLANET.g);
var PLANET_DEMO=bldSeed("fleet-world-demo")>>>0;
function planetRandom(){return (Math.floor(Math.random()*4294967295))>>>0;}
/* the macro map: palette tint, mottling, crater rings, dry cracks; 128 is neutral (the shader doubles it) */
function planetMacro(seed,pal){var N=1024,c=document.createElement("canvas");c.width=c.height=N;var g=c.getContext("2d"),im=g.createImageData(N,N),d=im.data,rnd=bldRand(seed^0x5bd1e995),
    n1=vnoise(8,(seed%9973)+3),n2=vnoise(16,(seed%7919)+5),n3=vnoise(8,(seed%6007)+11),cr=[],M=N/GSZ;
  for(var i=0;i<(pal.craters||9);i++){var a=rnd()*6.283,r=45+rnd()*230;cr.push([N/2+Math.cos(a)*r*M,N/2+Math.sin(a)*r*M,(4+rnd()*11)*M,.7+rnd()*.6]);}
  for(var y=0;y<N;y++)for(var x=0;x<N;x++){var u=x/N*8,v=y/N*8,m=1+.11*(n1(u,v)-.5)*2+.05*(n2(u*2,v*2)-.5)*2,w=n3(u*.7+2,v*.7+5),k=.55+.45*w;
    for(var q=0;q<cr.length;q++){var C=cr[q],dd=Math.hypot(x-C[0],y-C[1]),e=(dd-C[2])/(C[2]*.16);if(dd<C[2]*1.6){m*=1-.15*C[3]*Math.exp(-e*e)-(dd<C[2]?.05*C[3]:0)+(dd>C[2]?.04*C[3]*Math.exp(-((dd-C[2]*1.25)/(C[2]*.18))*((dd-C[2]*1.25)/(C[2]*.18))):0);}}
    var j=(y*N+x)*4;for(var ch=0;ch<3;ch++)d[j+ch]=Math.max(0,Math.min(255,128*m*(1+(pal.tint[ch]-1)*k)));d[j+3]=255;}
  g.putImageData(im,0,0);
  /* dry channels: a few meandering dark lines, thin and soft */
  g.lineCap="round";for(var cI=0;cI<(pal.channels||12);cI++){var a2=rnd()*6.283,r2=40+rnd()*240,px=N/2+Math.cos(a2)*r2*M,py=N/2+Math.sin(a2)*r2*M,h=rnd()*6.283;g.beginPath();g.moveTo(px,py);
    for(var st=0,ns=14+Math.floor(rnd()*26);st<ns;st++){h+=(rnd()-.5)*.9;px+=Math.cos(h)*2.2*M;py+=Math.sin(h)*2.2*M;g.lineTo(px,py);}g.strokeStyle="rgba(40,30,24,.28)";g.lineWidth=1+rnd()*1.4;g.stroke();}
  var t=new THREE.CanvasTexture(c);t.anisotropy=4;return t;}
/* the scatter's geometry and materials: made once, shared by every seed (no recompiles when the seed changes) */
var PG=null;
/* non-indexed geometries with the same attributes, joined */
function pMerge(gs){var out=new THREE.BufferGeometry();['position','normal','uv'].forEach(function(k){var n=0;gs.forEach(function(g){n+=g.attributes[k].array.length;});var a=new Float32Array(n),o=0;gs.forEach(function(g){a.set(g.attributes[k].array,o);o+=g.attributes[k].array.length;});out.setAttribute(k,new THREE.BufferAttribute(a,k==='uv'?2:3));});return out;}
function planetGeo(){if(PG)return PG;var sway=function(m,amp){m.onBeforeCompile=function(sh){sh.uniforms.uST=PLANET.u.uST;sh.vertexShader=sh.vertexShader.replace("#include <common>","#include <common>\nuniform float uST;").replace("#include <begin_vertex>",
      "#include <begin_vertex>\n#ifdef USE_INSTANCING\nfloat ph=instanceMatrix[3].x*.37+instanceMatrix[3].z*.21;\n#else\nfloat ph=0.;\n#endif\nfloat sw=max(position.y,0.);transformed.x+=sin(uST*1.1+ph)*"+amp+"*sw;transformed.z+=cos(uST*.8+ph*1.3)*"+amp+"*.7*sw;");};m.customProgramCacheKey=function(){return "sway"+amp;};return m;};
  /* a faceted boulder: the indexed icosahedron jittered per corner (faces stay closed), then split for flat shading */
  var rr=bldRand(77),rock=new THREE.IcosahedronGeometry(1,0);var rq=rock.attributes.position;for(var i3=0;i3<rq.count;i3++){var kk=.78+rr()*.4;rq.setXYZ(i3,rq.getX(i3)*kk,rq.getY(i3)*kk*.7,rq.getZ(i3)*kk);}rock=rock.toNonIndexed();rock.computeVertexNormals();rock.translate(0,.25,0);
  var cry=new THREE.OctahedronGeometry(.5,0);cry.scale(.55,2.6,.55);cry.translate(0,1.1,0);
  var stalk=new THREE.CylinderGeometry(.05,.11,1,5,3);stalk.translate(0,.5,0);
  var bulb=new THREE.SphereGeometry(.5,9,6);bulb.scale(1,.8,1);bulb.translate(0,.38,0);
  var bl=[];for(var f=0;f<3;f++){var b1=new THREE.CircleGeometry(1,7,Math.PI*.38,Math.PI*.24);b1.translate(0,-.05,0);var bp=b1.attributes.position;for(var v=0;v<bp.count;v++){var yy=bp.getY(v);bp.setZ(v,yy*yy*.35);}b1.rotateY((f-1)*.75);bl.push(b1.toNonIndexed());}
  var frond=pMerge(bl);frond.computeVertexNormals();
  var puff=new THREE.IcosahedronGeometry(.55,1);puff.translate(0,.45,0);
  var moss=new THREE.CircleGeometry(1,14),mpp=moss.attributes.position;for(var mv=1;mv<mpp.count;mv++){var kk2=.7+rr()*.45;mpp.setXY(mv,mpp.getX(mv)*kk2,mpp.getY(mv)*kk2);}moss.rotateX(-Math.PI/2);moss.translate(0,.03,0);
  PG={rock:rock,cry:cry,stalk:stalk,bulb:bulb,frond:frond,puff:puff,moss:moss,
    mRock:new THREE.MeshStandardMaterial({color:0xffffff,roughness:.92,metalness:.02,flatShading:true}),
    mCry:new THREE.MeshStandardMaterial({color:0xffffff,roughness:.25,metalness:.1,emissive:0xffffff,emissiveIntensity:.45,flatShading:true}),
    mFlora:sway(new THREE.MeshStandardMaterial({color:0xffffff,roughness:.85,metalness:0,side:THREE.DoubleSide}),".07"),
    mPuff:sway(new THREE.MeshStandardMaterial({color:0xffffff,roughness:1,metalness:0,flatShading:true}),".03"),
    mMoss:new THREE.MeshStandardMaterial({color:0xffffff,roughness:1,metalness:0,polygonOffset:true,polygonOffsetFactor:-1,polygonOffsetUnits:-1}),
    mLand:new THREE.MeshStandardMaterial({color:0xffffff,roughness:.95,metalness:0,flatShading:true})};return PG;}
/* scatter one seed: sparse, clustered, denser toward the edges, nothing near the middle */
function pc(h){return new THREE.Color(h).convertSRGBToLinear();}
function planetScatter(seed,pal){var rnd=bldRand(seed^0x9e3779b9),G=planetGeo(),lists={rock:[],cry:[],stalk:[],bulb:[],frond:[],puff:[],moss:[]},C=new THREE.Color(),RMAX=290;
  function dens(x,z){var r=Math.hypot(x,z*1.15);return r<44?0:Math.min(1,Math.pow((r-44)/140,1.25));}
  /* near ring (just outside the buildings, what the home view shows) or the far field; the clear zones still apply */
  function spot(minR){for(var t=0;t<40;t++){var near=rnd()<.45,r=near?Math.max(minR,52)+rnd()*(115-Math.max(minR,52)):115+rnd()*(RMAX-115),a=rnd()*6.283,x=Math.cos(a)*r,z=Math.sin(a)*r/1.15;if(near||rnd()<dens(x,z))return [x,z];}return null;}
  function put(k,x,z,s,sy,col,rad){lists[k].push({x:x,z:z,s:s,sy:sy||s,ry:rnd()*6.283,tx:(rnd()-.5)*.25,tz:(rnd()-.5)*.25,c:col,r:rad||s});}
  var rc=pc(pal.rock),SC=pal.scatter||{};
  /* rock fields: clusters of a big boulder, a few medium ones and pebbles */
  for(var i=0;i<(SC.rockFields||0);i++){var p=spot(60);if(!p)continue;var n=1+Math.floor(rnd()*3);
    put("rock",p[0],p[1],1.6+rnd()*1.6,null,C.copy(rc).multiplyScalar(.85+rnd()*.3).getHex(),3);
    for(var j=0;j<n+2;j++)put("rock",p[0]+(rnd()-.5)*9,p[1]+(rnd()-.5)*9,.5+rnd()*.7,null,C.copy(rc).multiplyScalar(.85+rnd()*.35).getHex());
    for(var j2=0;j2<6;j2++)put("rock",p[0]+(rnd()-.5)*12,p[1]+(rnd()-.5)*12,.12+rnd()*.18,null,C.copy(rc).multiplyScalar(.9+rnd()*.4).getHex());}
  for(var i1=0;i1<(SC.rocks||0);i1++){var p1=spot(55);if(p1)put("rock",p1[0],p1[1],.35+rnd()*.6,null,C.copy(rc).multiplyScalar(.85+rnd()*.3).getHex());}
  /* crystal outcrops: few, small, softly glowing */
  for(var i2=0;i2<(SC.crystals||0);i2++){var p2=spot(80);if(!p2)continue;for(var j3=0,m3=3+Math.floor(rnd()*3);j3<m3;j3++){var s3=.5+rnd()*.7;lists.cry.push({x:p2[0]+(rnd()-.5)*2.4,z:p2[1]+(rnd()-.5)*2.4,s:s3,sy:s3*(.8+rnd()*.7),ry:rnd()*6.283,tx:(rnd()-.5)*.7,tz:(rnd()-.5)*.7,c:C.copy(pc(pal.acc)).multiplyScalar(.7+rnd()*.3).getHex(),r:1.5});}}
  /* flora patches: a few kinds together, moss under them */
  for(var i4=0;i4<(SC.flora||0);i4++){var p4=spot(58);if(!p4)continue;var fc=pc(pal.flora[Math.floor(rnd()*3)]);
    put("moss",p4[0],p4[1],1.2+rnd()*1.4,1,C.copy(pc(pal.moss)).multiplyScalar(.85+rnd()*.25).getHex(),2);
    for(var j4=0,m4=3+Math.floor(rnd()*5);j4<m4;j4++){var kind=["stalk","bulb","frond","puff"][Math.floor(rnd()*4)],x4=p4[0]+(rnd()-.5)*6,z4=p4[1]+(rnd()-.5)*6,col=C.copy(fc).multiplyScalar(.8+rnd()*.35).getHex();
      if(kind==="stalk"){for(var q=0;q<3;q++)put("stalk",x4+(rnd()-.5)*.8,z4+(rnd()-.5)*.8,.8+rnd()*.5,1.2+rnd()*1.6,col,.6);put("bulb",x4,z4,.35+rnd()*.25,null,C.copy(pc(pal.acc)).lerp(fc,.55).getHex(),.5);}
      else put(kind,x4,z4,kind==="frond"?.9+rnd()*.7:.6+rnd()*.6,null,col,1);}}
  var M=new THREE.Matrix4(),Q=new THREE.Quaternion(),E=new THREE.Euler(),S=new THREE.Vector3(),V=new THREE.Vector3();
  var defs={rock:[G.rock,G.mRock,true],cry:[G.cry,G.mCry,false],stalk:[G.stalk,G.mFlora,false],bulb:[G.bulb,G.mPuff,false],frond:[G.frond,G.mFlora,false],puff:[G.puff,G.mPuff,false],moss:[G.moss,G.mMoss,false]};
  Object.keys(lists).forEach(function(k){var L=lists[k];if(!L.length)return;var im=new THREE.InstancedMesh(defs[k][0],defs[k][1],L.length);im.castShadow=defs[k][2];im.receiveShadow=k!=="cry";im.name="scatter-"+k;
    L.forEach(function(o,i){E.set(o.tx,o.ry,o.tz);Q.setFromEuler(E);S.set(o.s,o.sy,o.s);V.set(o.x,0,o.z);M.compose(V,Q,S);im.setMatrixAt(i,M);o.m=M.clone();o.h=false;im.setColorAt(i,C.setHex(o.c));});
    im.instanceMatrix.needsUpdate=true;if(im.instanceColor)im.instanceColor.needsUpdate=true;im.frustumCulled=false;PLANET.g.add(im);PLANET.inst.push({im:im,L:L});});
  /* landmarks far out, north of the plaza: a mesa and a coral spire */
  var lc=pc(pal.rock).multiplyScalar(.8),a=-Math.PI/2+(rnd()-.5)*1.2,r=235+rnd()*30;
  var mesa=new THREE.CylinderGeometry(20+rnd()*6,28+rnd()*6,12+rnd()*6,7,1);mesa.translate(0,7,0);var me=new THREE.Mesh(mesa,G.mLand.clone());me.material.color.copy(lc);me.position.set(Math.cos(a)*r,0,Math.sin(a)*r);me.rotation.y=rnd()*6;PLANET.g.add(me);PLANET.land.push(me);
  var b=a+(rnd()<.5?-1:1)*(.55+rnd()*.3),r2=215+rnd()*30,sp=new THREE.Group();for(var c2=0;c2<5;c2++){var h=10-c2*1.4,cg=new THREE.ConeGeometry(2.4-c2*.35,h,6,1);cg.translate(0,h/2,0);var cm=new THREE.Mesh(cg,G.mLand.clone());cm.material.color.copy(pc(pal.flora[1]).multiplyScalar(.7));
    cm.position.set((rnd()-.5)*5,c2*3.2,(rnd()-.5)*5);cm.rotation.set((rnd()-.5)*.5,rnd()*6,(rnd()-.5)*.5);sp.add(cm);}sp.position.set(Math.cos(b)*r2,0,Math.sin(b)*r2);PLANET.g.add(sp);PLANET.land.push(sp);}
/* a seed: palette, ground, sky, scatter (the old scatter's instances and landmark geometry are disposed) */
function planetSet(seed,biome){seed=seed>>>0;biome=BIOMES[biome]?biome:BIOME0;if(seed===PLANET.seed&&biome===PLANET.biome)return;PLANET.seed=seed;PLANET.biome=biome;var pal=BIOMES[biome];PLANET.pal=pal;
  PLANET.inst.forEach(function(o){PLANET.g.remove(o.im);o.im.dispose();});PLANET.inst=[];PLANET.land.forEach(function(m){PLANET.g.remove(m);m.traverse(function(q){if(q.isMesh){q.geometry.dispose();q.material.dispose();}});});PLANET.land=[];
  if(GMAC.value)GMAC.value.dispose();GMAC.value=planetMacro(seed,pal);
  scene.background.set(pal.bg);scene.fog.color.set(pal.fog);planetGeo().mCry.emissive.copy(pc(pal.acc));planetScatter(seed,pal);planetClear(true);}
/* the clear zones: every placed building with its road band, the plaza inside the buildings' hull, the construction ghost */
function planetClear(force,extra){var polys=extra?[extra]:[],B0=BLDS.filter(function(B){return B.placed;});B0.forEach(function(B){polys.push(polyOff(wPoly(B),7.5));});
  if(PLACE&&PLACE.poly)polys.push(polyOff(PLACE.poly,3));var bx=B0.length>1?worldBox():null;
  PLANET.inst.forEach(function(o){var ch=false;o.L.forEach(function(it,i){var h=false;if(bx&&it.x>bx[0]-2&&it.x<bx[1]+2&&it.z>bx[2]-2&&it.z<bx[3]+2)h=true;
      for(var k=0;!h&&k<polys.length;k++){var b=polyBox(polys[k]);if(it.x<b[0]-it.r||it.x>b[1]+it.r||it.z<b[2]-it.r||it.z>b[3]+it.r)continue;if(pinPoly(it.x,it.z,polys[k])||polyDist([[it.x-it.r,it.z-it.r],[it.x+it.r,it.z-it.r],[it.x+it.r,it.z+it.r],[it.x-it.r,it.z+it.r]],polys[k])===0)h=true;}
      if(h!==it.h||force){it.h=h;o.im.setMatrixAt(i,h?PZERO:it.m);ch=true;}});if(ch)o.im.instanceMatrix.needsUpdate=true;});}
var PZERO=new THREE.Matrix4().makeScale(0,0,0);
function planetTick(dt){PLANET.u.uST.value=acc;PLANET.g.visible=!LOCK.B;if(PLACE){PLANET.clr+=dt;if(PLANET.clr>.15){PLANET.clr=0;planetClear();}}}
planetSet(PLANET_DEMO,BIOME0);
/* ---------------- the world: buildings placed on the terrain ---------------- */''')

# a world carries its seed: new worlds get a random one, the demo its own, old saves one derived from them
R('BLDS.forEach(function(B){if(B.cons||B.demo)consClear(B);});o.buildings.forEach(', 'planetSet(o.seed!=null?+o.seed:o===DEMO?PLANET_DEMO:bldSeed("world:"+(o.id||JSON.stringify(o.buildings))),o.biome);BLDS.forEach(function(B){if(B.cons||B.demo)consClear(B);});o.buildings.forEach(')
R('  else{wLoad({version:1,buildings:[]},true);wStart(true);', '  else{wLoad({version:1,buildings:[],seed:sv&&sv.seed!=null?sv.seed:planetRandom(),biome:sv&&sv.biome},true);wStart(true);')
R('wLoad({version:1,buildings:[]}', 'wLoad({version:1,buildings:[],seed:planetRandom()}', 3)
R('o.staff={};', 'o.seed=PLANET.seed;o.biome=PLANET.biome;o.staff={};')
R('["demo","Load demo host"],null,', '["demo","Load demo host"],["seed","New planet seed"],null,')
R('else if(c==="demo"){wLoad(DEMO);}', 'else if(c==="demo"){wLoad(DEMO);}else if(c==="seed"){planetSet(planetRandom(),PLANET.biome);wSave();toast("A new planet seed · the "+PLANET.pal.name+" biome, new places for its rocks and plants","ok");}')
R('function wRefresh(){wDeco();', 'function wRefresh(){wDeco();planetClear();')
R('consTick(dt);stTick(dt);', 'consTick(dt);stTick(dt);planetTick(dt);')
R('pre:function(){', 'planet:function(v){if(v!=null)planetSet(v,PLANET.biome);var n=0,h=0;PLANET.inst.forEach(function(o){o.L.forEach(function(it){n++;if(it.h)h++;});});return JSON.stringify({seed:PLANET.seed,biome:PLANET.biome,inst:n,hidden:h,calls:PLANET.inst.length+PLANET.land.length});},pre:function(){')
open("index.html", "w").write(s)
print("stage28 ok")
s = open("index.html").read()
R('pre:function(){', 'pclr:function(x,z,r){var P=r?[[x-r,z-r],[x+r,z-r],[x+r,z+r],[x-r,z+r]]:null;planetClear(false,P);var h=0;PLANET.inst.forEach(function(o){o.L.forEach(function(it){if(it.h)h++;});});return h;},pspots:function(){var o={};PLANET.inst.forEach(function(q){var it=q.L.filter(function(x){return !x.h;});it.sort(function(a,b){return Math.hypot(a.x,a.z)-Math.hypot(b.x,b.z);});if(it[0])o[q.im.name]=[+it[0].x.toFixed(1),+it[0].z.toFixed(1)];});return JSON.stringify(o);},pvis:function(v){PLANET.g.visible=v;PLANET.force=!v;},pre:function(){')
R('PLANET.g.visible=!LOCK.B;', 'PLANET.g.visible=!LOCK.B&&!PLANET.force;')
open("index.html", "w").write(s)
s = open("index.html").read()
R('pre:function(){', 'plate:function(n,dz){var B=n in HB?HB[n]:zoneById(n).B,pl=B.sfx.plate;if(dz!=null){pl.translateZ(dz);}var V=new THREE.Vector3();pl.getWorldPosition(V);var d=new THREE.Vector3();pl.getWorldDirection(d);return JSON.stringify({p:V.toArray().map(function(x){return +x.toFixed(2);}),dir:d.toArray().map(function(x){return +x.toFixed(2);}),vis:pl.visible,par:pl.parent&&pl.parent.visible,lay:pl.layers.mask,mat:pl.material.type,map:!!pl.material.map});},pre:function(){')
open("index.html", "w").write(s)
