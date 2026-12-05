/* input.js: the pointer and keys on the world. A click picks a droid (the member), a building (it opens: the
   locked view), an empty seat (training) or a chair droid; right-drag pans, the wheel zooms, a drag box selects
   several droids, a double-click selects every droid of that role in its room. */
var ray=new THREE.Raycaster(),ndc=new THREE.Vector2(),drag=null;
function live(o){for(var q=o;q;q=q.parent){if(!q.visible)return false;if(q===scene)return true;}return false;}
function hit(x,y){if(PLACE)return null;ndc.set(x/innerWidth*2-1,-(y/innerHeight)*2+1);ray.setFromCamera(ndc,cam);var h=ray.intersectObjects(PICK,false).filter(function(q){return live(q.object);}),i,p;
  /* an open building's shell stops the pointer: only its own interior, or what stands in front of it, can be hovered */
  var ob=null,od=0;for(i=0;i<h.length;i++){p=h[i].object.userData.pick;if(p&&p.type==="bld"&&bOpen(p.B,.5)){ob=p.B;od=h[i].distance;break;}}
  if(ob)h=h.filter(function(q){var pp=q.object.userData.pick;if(pp&&pp.type==="bld"&&pp.B===ob)return false;return q.distance<=od||bOfPick(pp)===ob;});
  for(i=0;i<h.length;i++){p=h[i].object.userData.pick;if(p&&(p.type==="droid"||p.type==="chair"))return p;}
  for(i=0;i<h.length;i++){p=h[i].object.userData.pick;if(p&&p.type==="seat"&&!p.st.used)return p;}
  for(i=0;i<h.length;i++){p=h[i].object.userData.pick;if(p&&p.type!=="seat")return p;}return null;}
function groundAt(x,y){ndc.set(x/innerWidth*2-1,-(y/innerHeight)*2+1);ray.setFromCamera(ndc,cam);var p=new THREE.Vector3();return ray.ray.intersectPlane(new THREE.Plane(new THREE.Vector3(0,1,0),0),p)?p:null;}
canvas.addEventListener("contextmenu",function(e){e.preventDefault();});
canvas.addEventListener("pointerdown",function(e){canvas.focus();$("btip").style.display="none";drag={b:e.button,x:e.clientX,y:e.clientY,moved:false,t:CAM.target.clone()};canvas.setPointerCapture(e.pointerId);});
canvas.addEventListener("pointermove",function(e){
  if(!drag){if(PLACE){wbGhost(e);return;}var p=hit(e.clientX,e.clientY);bHover(p,e);HOVER=p&&p.type==="droid"?p.d:null;HOVERC=p&&p.type==="chair"?p.w:null;HOVERZ=p&&(p.type==="zone"||p.type==="seat")?p.Z:p&&p.type==="droid"?p.d.Z:p&&p.type==="bld"&&p.B.Z?p.B.Z:null;canvas.style.cursor=p?"pointer":"default";
    canvas.title=p?(p.type==="droid"||p.type==="bld"?"":p.type==="seat"?"Empty seat: click to train a member into it":p.type==="zone"?p.Z.id+": click to see its crew":p.type==="chair"?(p.w==="lead"?"planner · ADMIRAL LD-01 · click to open it":p.w==="mechanic"?"mechanic · click to open its remedies and commands":"sentinel · SN-100 · click to open its findings and commands"):p.type==="lead"?"FLAG-1: the planner · click for its state, last decision and proposals":"Empty lot: click to found a room"):"";return;}
  var dx=e.clientX-drag.x,dy=e.clientY-drag.y;if(Math.abs(dx)+Math.abs(dy)>5)drag.moved=true;
  if(drag.b===2||drag.b===1){var k=CAM.dist*0.0018;CAM.target.set(drag.t.x-dx*k,0,drag.t.z-dy*k*1.25);CAM.follow=null;CAM.goal=null;}
  else if(drag.moved&&!PLACE){var bs=$("boxsel");bs.style.display="block";bs.style.left=Math.min(e.clientX,drag.x)+"px";bs.style.top=Math.min(e.clientY,drag.y)+"px";bs.style.width=Math.abs(dx)+"px";bs.style.height=Math.abs(dy)+"px";}
});
canvas.addEventListener("pointerup",function(e){
  if(!drag)return;var dd=drag;drag=null;$("boxsel").style.display="none";
  if(dd.b!==0)return;
  if(PLACE){if(!dd.moved)wbPlace();return;}
  if(dd.moved){var x0=Math.min(e.clientX,dd.x),x1=Math.max(e.clientX,dd.x),y0=Math.min(e.clientY,dd.y),y1=Math.max(e.clientY,dd.y),v=new THREE.Vector3(),got=[];
    DROIDS.forEach(function(d){if(!dOpen(d))return;d.root.getWorldPosition(v);v.y+=.8;v.project(cam);var sx=(v.x+1)/2*innerWidth,sy=(1-v.y)/2*innerHeight;if(sx>=x0&&sx<=x1&&sy>=y0&&sy<=y1)got.push(d);});
    if(got.length)select("droids",got.length===1?got:got,e.shiftKey);else if(!e.shiftKey&&!LOCK.B)select("none");return;}
  var p=hit(e.clientX,e.clientY);
  if(!p){if(!e.shiftKey&&!LOCK.B)select("none");return;}
  if(p.type==="droid")select("droids",[p.d],e.shiftKey);else if(p.type==="zone")select("zone",p.Z);else if(p.type==="seat"){select("seat",p);if(!SANDBOX())openCrewTab(p.Z);else toast("Seat "+(p.st.i+1)+": press B, V or T to train a builder, reviewer or triage into it","ok");}else if(p.type==="chair")selChair(p.w,true);else if(p.type==="bld")openBld(p.B);
});
canvas.addEventListener("dblclick",function(e){var p=hit(e.clientX,e.clientY);if(!p)return;
  if(p.type==="droid"){var d=p.d;select("droids",DROIDS.filter(function(x){return x.Z===d.Z&&x.u.role===d.u.role;}));toast("Every "+d.u.role+" in "+d.Z.id,"ok");}
  else if(p.type==="zone")focusZone(p.Z);
  else if(p.type==="chair"){selChair(p.w);var cb=CHC[p.w].b();if(cb)CAM.follow=cb;CAM.dist=Math.min(CAM.dist,16);}
});
canvas.addEventListener("wheel",function(e){e.preventDefault();var WB0=LOCK.B?bBox(LOCK.B):worldBox();CAM.dist=Math.max(9,Math.min(LOCK.B?Math.max(30,1.3*fitDist(WB0[1]-WB0[0],WB0[3]-WB0[2])):Math.max(120,1.45*fitDist(WB0[1]-WB0[0],WB0[3]-WB0[2])),CAM.dist*(1+Math.sign(e.deltaY)*0.1)));},{passive:false});
var KEYS={};
/* keys: the world's own, taken before app.js's (capture on window) only where they are the world's; the HUD's keys
   (tabs 1-7, S X N U D, P R M, [ ]) and its Esc layers (a log, a job, a message, a panel) stay app.js's */
window.addEventListener("keydown",function(e){
  if(e.metaKey||e.ctrlKey)return;
  var a=document.activeElement,typing=a&&/^(TEXTAREA|INPUT|SELECT)$/.test(a.tagName);if(typing)return;
  var k=e.key.toLowerCase(),stop=function(){e.preventDefault();e.stopPropagation();};
  if(wbKey(k,e))return stop();
  if($("whelp").classList.contains("on")){if(k==="escape"||k==="?"){$("whelp").classList.remove("on");stop();}return;}
  if(k==="?"){$("whelp").classList.add("on");return stop();}
  var hudLayer=document.body.classList.contains("paged")||document.body.classList.contains("msgopen")||document.querySelector(".askbg")||
    ["logov","jobov"].some(function(id){var o=$(id);return o&&o.style.display==="flex";});
  if(k==="escape"){if(hudLayer)return;if($("wstart").classList.contains("on"))return;stop();back();return;}
  if(hudLayer)return;
  if(/^arrow/.test(k)){KEYS[k]=true;return stop();}
  if(k===" "){stop();goAlert();return;}
  if(k==="."){stop();cycle("idle");return;}if(k===","){stop();cycle("silent");return;}
  if(k==="alt"){KEYS.alt=true;e.preventDefault();return;}
  if(k==="0"||k==="home"){stop();homeView();return;}
  if(k==="t"&&chairEmpty()){stop();hTrain(chairEmpty());return;}
  if(SEL.Z&&(SEL.kind==="zone"||SEL.kind==="seat")&&(k==="b"||k==="v"||k==="t")){stop();train(SEL.Z,{b:"builder",v:"reviewer",t:"triage"}[k],SEL.st);return;}
},true);
document.addEventListener("keyup",function(e){KEYS[e.key.toLowerCase()]=false;});
window.addEventListener("blur",function(){KEYS={};});
var CYC={idle:-1,silent:-1};
function cycle(st){var list=DROIDS.filter(function(d){return d.u.state===st&&d.Z.placed;});
  if(!list.length){toast(st==="idle"?"Nobody is idle: every member has work":"Nobody is silent","ok");return;}
  CYC[st]=(CYC[st]+1)%list.length;var d=list[CYC[st]];select("droids",[d]);focusDroid(d);}
function goAlert(){if(!LASTALERT||(LASTALERT.Z&&!LASTALERT.Z.placed)){toast("No alerts","ok");return;}CAM.goal=LASTALERT.clone();CAM.follow=null;CAM.dist=Math.min(CAM.dist,30);
  var s=DROIDS.filter(function(d){return d.u.state==="silent"&&d.Z.placed;})[0];if(s)select("droids",[s]);}

