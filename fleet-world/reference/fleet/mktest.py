# test.html = index.html + accelerated sim (?sub=N&dt=s), forced hover (?hover=name), error box, collision + stuck meters
s=open('index.html').read()
def R(a,b):
    global s
    assert s.count(a)==1,a[:60]; s=s.replace(a,b)
R('<script>\n(function(){','<script>window.addEventListener("error",function(e){var p=document.createElement("pre");p.style.cssText="position:fixed;left:10px;top:200px;z-index:999;background:#300;color:#fff;font:13px monospace";p.textContent="ERR "+e.message+" @"+e.lineno;document.body.appendChild(p);});\n(function(){')
R('  DROIDS.forEach(function(d){updateDroid(d,dt);});collide();\n','''  var QS=new URLSearchParams(location.search),SUB=+(QS.get("sub")||1),DT=+(QS.get("dt")||.05);for(var si=0;si<(ROLEM&&ROOMKIT?SUB:1);si++){DROIDS.forEach(function(d){updateDroid(d,DT);});collide();measure(DT);}
  if(QS.get("hover"))HOVER=DROIDS.filter(function(d){return d.u.box===QS.get("hover");})[0]||null;
''')
R('  d.atMark=arrive;','  d.atMark=arrive;d.mv=moving;')
R('function updateDroid(d,dt){','''var BADS={},WORST=9,WHO="",NSTEP=0,SIMT=0,BAD=0,BADW="",LAST={},STUCKN=0,SLOG=[],ACTS={};
function measure(dt){NSTEP++;SIMT+=dt;if(SIMT<5)WORST=9;for(var i=0;i<DROIDS.length;i++)for(var j=i+1;j<DROIDS.length;j++){var a=DROIDS[i],b=DROIDS[j];if(a.Z!==b.Z)continue;var ca=bodyC(a),cb=bodyC(b),q=Math.hypot(ca[0]-cb[0],ca[1]-cb[1])/pairR(a,ca,b,cb);if(q<WORST){WORST=q;var f=function(x){return x.u.box+" "+x.u.state+(x.ph?" ph:"+x.ph:"")+(anchored(x)?" anch":"")+(x.acting?" act:"+x.spot.kind:"")+" @"+x.root.position.x.toFixed(2)+","+x.root.position.z.toFixed(2)+" st"+(x.st?x.st.z:"-");};WHO="t"+SIMT.toFixed(0)+" "+f(a)+" / "+f(b);}}
 DROIDS.forEach(function(d){var p=d.root.position;var cb=[[.5,0],[-.5,0],[0,.5],[0,-.5]].every(function(o){return cubeAt(p.x+o[0],p.z+o[1])===cubeAt(p.x,p.z);})?cubeAt(p.x,p.z):0;if(cb!==0&&(!d.st||cb!==d.st.cube)){BAD++;BADW=d.u.box+" "+d.u.state+" "+p.x.toFixed(1)+","+p.z.toFixed(1)+" own"+(d.st?d.st.cube:"-")+" in"+cb+" spot "+(d.spot?d.spot.kind:"-")+" yield "+(d.yieldT>0?1:0)+" ph "+d.ph;BADS[d.u.box]=(BADS[d.u.box]||0)+1;if(!BADS["_"+d.u.box])BADS["_"+d.u.box]=SIMT.toFixed(0)+"s "+BADW;}
   if(d.spot&&d.spot.kind==="watch")d.lastWatch=SIMT;if(d.acting&&d.spot)ACTS[d.spot.kind]=(ACTS[d.spot.kind]||0)+dt;
   var k=d.u.box,o=LAST[k]||(LAST[k]={x:p.x,z:p.z,t:0});if(d.mv){o.t+=dt;if(o.t>=3){if(Math.hypot(p.x-o.x,p.z-o.z)<.4){STUCKN++;if(SLOG.length<10)SLOG.push(SIMT.toFixed(0)+"s "+d.Z.id+" "+k+" "+d.u.state+" at "+p.x.toFixed(1)+","+p.z.toFixed(1)+" goal "+d.gk+" | near "+(function(){var b=null,bq=9;DROIDS.forEach(function(o){if(o===d||o.Z!==d.Z)return;var q=Math.hypot(o.root.position.x-p.x,o.root.position.z-p.z);if(q<bq){bq=q;b=o;}});return b?b.u.box+" "+b.u.role[0]+" "+b.u.state+(b.acting?" acting "+b.spot.kind:"")+(anchored(b)?" anch":"")+(b.ph?" ph:"+b.ph:"")+" @"+b.root.position.x.toFixed(1)+","+b.root.position.z.toFixed(1)+" d"+bq.toFixed(2):"";})()+" det "+(d.detour?1:0)+" tries "+d.tries+" L"+laneX(d).toFixed(2)+" ph"+d.ph+" anch"+anchored(d)+" atM"+d.atMark);}o.x=p.x;o.z=p.z;o.t=0;}}else{o.x=p.x;o.z=p.z;o.t=0;}});
 if(NSTEP%50===0){var e=document.getElementById("dbg")||document.body.appendChild(Object.assign(document.createElement("pre"),{id:"dbg"}));e.style.cssText="position:fixed;left:10px;top:100px;z-index:99;background:#000;color:#0f0;font:13px monospace;padding:6px";
 e.textContent="sim "+SIMT.toFixed(0)+"s · worst gap ratio "+WORST.toFixed(2)+" "+WHO+"\\nsteps in another's bay "+BAD+" "+BADW+"\\n3s windows walking without getting anywhere: "+STUCKN+"\\n"+SLOG.join("\\n")+"\\nbays: "+JSON.stringify(BADS)+"\\nseconds spent per activity: "+JSON.stringify(ACTS,function(k,v){return typeof v==="number"?Math.round(v):v;});}}
function updateDroid(d,dt){''')
open('test.html','w').write(s)
# ?stress=1: fill every room to 10 and reshuffle states every 15 simulated seconds
s=open('test.html').read()
s=s.replace('function measure(dt){NSTEP++;SIMT+=dt;','''var STRESS=new URLSearchParams(location.search).get("stress"),SHUF=0;
function measure(dt){NSTEP++;SIMT+=dt;
 if(STRESS&&NSTEP===1)ZONES.forEach(function(Z){var R=["builder","reviewer"],A=["codex","c7"];for(var n=Z.members.length;n<10;n++){var u=mem(Z.id+"-x"+n,A[n%2],R[n%2],"idle","");Z.members.push(u);addDroid(Z,u,false);}});
 if(STRESS&&SIMT>=SHUF){SHUF+=15;DROIDS.forEach(function(d){if(d.u.state==="silent")return;var r=Math.random();d.u.state=r<.4?"working":r<.75?"idle":"asleep";});}''',1)
open('test.html','w').write(s)
s=open('test.html').read()
s=s.replace('if(STRESS&&SIMT>=SHUF){','if(new URLSearchParams(location.search).get("allsleep")&&NSTEP===2)DROIDS.forEach(function(d){if(d.u.state!=="silent")d.u.state="asleep";});\n if(STRESS&&!new URLSearchParams(location.search).get("allsleep")&&SIMT>=SHUF){',1)
open('test.html','w').write(s)
