# stage 29: the sentinel watch turns its own radar dish (split out of the roof mesh at load, no added dish), its red
# tip light goes dark when closed; the CLOSED plates are larger and sit on the shutter face below any canopy.
s = open("index.html").read()
def R(a, b, n=1):
    global s
    c = s.count(a)
    assert c == n, (c, a[:90])
    s = s.replace(a, b)
R('pre:function(){', 'geodump:function(n,ymin){var B=n in HB?HB[n]:zoneById(n).B,o=[],V=new THREE.Vector3();B.root.updateMatrixWorld(true);B.ext.traverse(function(m){if(!m.isMesh)return;var p=m.geometry.attributes.position,mn=[1e9,1e9,1e9],mx=[-1e9,-1e9,-1e9],top=[];for(var i=0;i<p.count;i++){V.fromBufferAttribute(p,i);m.localToWorld(V);B.root.worldToLocal(V);[V.x,V.y,V.z].forEach(function(c,k){mn[k]=Math.min(mn[k],c);mx[k]=Math.max(mx[k],c);});if(V.y>ymin)top.push([+V.x.toFixed(2),+V.y.toFixed(2),+V.z.toFixed(2)]);}var mm=[].concat(m.material).map(function(q){return q.name;}).join("/");o.push(mm+" "+m.parent.name+" idx:"+!!m.geometry.index+" n"+p.count+" min"+mn.map(function(x){return x.toFixed(1);})+" max"+mx.map(function(x){return x.toFixed(1);})+(top.length?" TOP"+top.length+":"+JSON.stringify(top.slice(0,400)):""));});return o.join("\\n");},pre:function(){')

# 1. the sentinel's own dish: its triangles (above the tower cap, around the mast) are cut out of the roof mesh at load into
#    a group under the same node, which turns; the added dish stays only as a fallback for a model without one
R('/* the status props: shutters', r"""/* a model's own radar dish: the triangles above y0 (in the exterior's parent frame) within 3.5 m of the footprint's centre
   move from their meshes into a "StatusDish" group under the same node, pivoting on that centre. Returns the group or null */
function bldDishSplit(ext,fp,y0){var par=ext.parent||ext;par.updateMatrixWorld(true);var inv=new THREE.Matrix4().copy(par.matrixWorld).invert(),cx=0,cz=0,V=new THREE.Vector3(),W=new THREE.Matrix4(),hits=[];
  fp.forEach(function(p){cx+=p[0];cz+=p[1];});cx/=fp.length;cz/=fp.length;
  ext.traverse(function(m){if(!m.isMesh||!m.geometry.index||!m.parent||m.parent.name==="StatusDish")return;W.multiplyMatrices(inv,m.matrixWorld);var p=m.geometry.attributes.position,ix=m.geometry.index.array,up=new Uint8Array(p.count),take=[],keep=[];
    for(var i=0;i<p.count;i++){V.fromBufferAttribute(p,i).applyMatrix4(W);up[i]=V.y>y0&&Math.hypot(V.x-cx,V.z-cz)<3.5?1:0;}
    for(var t=0;t<ix.length;t+=3){if(up[ix[t]]&&up[ix[t+1]]&&up[ix[t+2]])take.push(ix[t],ix[t+1],ix[t+2]);else keep.push(ix[t],ix[t+1],ix[t+2]);}
    if(take.length)hits.push({m:m,take:take,keep:keep});});
  if(!hits.length)return null;var P=hits[0].m.parent;hits=hits.filter(function(h){return h.m.parent===P;});
  var piv=new THREE.Vector3(cx,0,cz).applyMatrix4(new THREE.Matrix4().copy(P.matrixWorld).invert().multiply(par.matrixWorld)),grp=new THREE.Group();grp.name="StatusDish";grp.position.copy(piv);P.add(grp);
  hits.forEach(function(h){var src=h.m.geometry,ng=new THREE.BufferGeometry(),nm=new THREE.Matrix3().getNormalMatrix(h.m.matrix),n=h.take.length;
    var pa=new Float32Array(n*3),na=src.attributes.normal?new Float32Array(n*3):null,ua=src.attributes.uv?new Float32Array(n*2):null;
    for(var j=0;j<n;j++){var k=h.take[j];V.fromBufferAttribute(src.attributes.position,k).applyMatrix4(h.m.matrix).sub(piv);pa[j*3]=V.x;pa[j*3+1]=V.y;pa[j*3+2]=V.z;
      if(na){V.fromBufferAttribute(src.attributes.normal,k).applyMatrix3(nm).normalize();na[j*3]=V.x;na[j*3+1]=V.y;na[j*3+2]=V.z;}if(ua){ua[j*2]=src.attributes.uv.getX(k);ua[j*2+1]=src.attributes.uv.getY(k);}}
    ng.setAttribute("position",new THREE.BufferAttribute(pa,3));if(na)ng.setAttribute("normal",new THREE.BufferAttribute(na,3));else ng.computeVertexNormals();if(ua)ng.setAttribute("uv",new THREE.BufferAttribute(ua,2));
    var dm=new THREE.Mesh(ng,h.m.material);dm.castShadow=h.m.castShadow;dm.receiveShadow=h.m.receiveShadow;grp.add(dm);
    var kg=src.clone();kg.setIndex(h.keep);h.m.geometry=kg;});
  return grp;}
/* the status props: shutters""")
R('  if(o.dish){var cx=0,cz=0;', '  if(o.dish&&(fx.dsp=bldDishSplit(ext,fp,o.dish.y||10.5)))fx.dish={g:fx.dsp,head:fx.dsp,tip:null};\n  else if(o.dish){var cx=0,cz=0;')
R('fx.dish.tip.visible=lit>.5&&(act<.5||Math.sin(t*5)>0);', 'if(fx.dish.tip)fx.dish.tip.visible=lit>.5&&(act<.5||Math.sin(t*5)>0);')
R('dish:kind==="sentinel",seed:seed||7};}', 'dish:kind==="sentinel"?{y:10.55}:null,seed:seed||7};}')
# the red tip (and every status lamp) goes dark when closed: its colour too, not just its glow
R('m.emissiveIntensity=b.e*lit*((1-act)+act*(.15+1.7*bl));}', 'm.emissiveIntensity=b.e*lit*((1-act)+act*(.15+1.7*bl));m.color.copy(b.k).multiplyScalar(.25+.75*lit);}')
# 2. CLOSED plates: larger, on the shutter face and below a canopy (a ray down just outside the door finds its underside)
R('if(i===0){var pl=new THREE.Mesh(new THREE.PlaneGeometry(Math.min(2.2,w*.7),Math.min(2.2,w*.7)*.34),bldPlateMat());pl.position.set(e.x+e.nx*.25,hh*.62,e.z+e.nz*.25);pl.rotation.y=a;g.add(pl);fx.plate=pl;}',
  'if(i===0){var pw=Math.min(2.7,w*.85),ph=pw*.36,py=hh*.5,cy=bldRoofY(ext,e.x+e.nx*.55,e.z+e.nz*.55);if(cy!=null&&cy>1.2&&cy<hh+.6)py=Math.min(py,cy-.45-ph/2);py=Math.max(ph/2+.35,py);'
  + 'var pl=new THREE.Mesh(new THREE.PlaneGeometry(pw,ph),bldPlateMat());pl.position.set(e.x+e.nx*.26,py,e.z+e.nz*.26);pl.rotation.y=a;g.add(pl);fx.plate=pl;}')
open("index.html", "w").write(s)

# bldanim.js again, from the page (patch27 wrote it before these changes): rerun its generator on the final page
import runpy, io, contextlib
src = open("patch27.py").read()
gen = src[src.index("# ---------- bldanim.js, regenerated"):src.index('print("stage27 ok")')]
gen = gen.replace("by patch27.py; do not edit", "by patch27.py and patch29.py; do not edit")
exec(compile("import json, re\n" + gen, "gen", "exec"), {"s": s})
print("stage29 ok")
