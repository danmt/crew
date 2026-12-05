/* minimap.js: the map plate of the Call console (#callmap) shows the world: every building in its colour (grey when
   closed), the droids as dots in their state colour, the chairs, the alert pings and the view's footprint. A click
   on a building opens it; a drag elsewhere moves the view. It replaces the Call's grid navigation. */
var mini=$("callmap"),MB={x0:-(RX+ROOM.w/2+1),x1:RX+ROOM.w/2+1,z0:-(RZ+ROOM.d/2+1),z1:RZ+ROOM.d/2+1},MINI=null,mdrag=false;
function drawMini(){
  var W=mini.clientWidth,H=mini.clientHeight;if(!W)return;var dpr=Math.min(2,devicePixelRatio||1);
  if(mini.width!==Math.round(W*dpr)||mini.height!==Math.round(H*dpr)){mini.width=Math.round(W*dpr);mini.height=Math.round(H*dpr);}
  var x=mini.getContext("2d");x.setTransform(dpr,0,0,dpr,0,0);x.clearRect(0,0,W,H);
  var bb=worldBox(),m=12;if(PLACE){var gb=polyBox(PLACE.poly);bb=[Math.min(bb[0],gb[0]),Math.max(bb[1],gb[1]),Math.min(bb[2],gb[2]),Math.max(bb[3],gb[3])];}
  MB={x0:bb[0]-m,x1:bb[1]+m,z0:bb[2]-m,z1:bb[3]+m};
  var s=Math.min(W/(MB.x1-MB.x0),H/(MB.z1-MB.z0)),ox=(W-(MB.x1-MB.x0)*s)/2,oz=(H-(MB.z1-MB.z0)*s)/2,X=function(v){return ox+(v-MB.x0)*s;},Z=function(v){return oz+(v-MB.z0)*s;};
  function poly(P){x.beginPath();P.forEach(function(p,i){i?x.lineTo(X(p[0]),Z(p[1])):x.moveTo(X(p[0]),Z(p[1]));});x.closePath();}
  if(WB.on){x.strokeStyle="rgba(200,184,154,.08)";x.lineWidth=1;var st=10;for(var gx=Math.ceil(MB.x0/st)*st;gx<MB.x1;gx+=st){x.beginPath();x.moveTo(X(gx),0);x.lineTo(X(gx),H);x.stroke();}for(var gz=Math.ceil(MB.z0/st)*st;gz<MB.z1;gz+=st){x.beginPath();x.moveTo(0,Z(gz));x.lineTo(W,Z(gz));x.stroke();}}
  var sb=selB();
  BLDS.forEach(function(B){if(!B.placed)return;var on=B===sb||B===OPENB,hv=B===HOVERB||B===WB.sel,c=B.st==="closed"?"#6b7380":B.col,P=wPoly(B);
    poly(P);x.fillStyle=c+(on?"44":hv?"33":"22");x.fill();x.strokeStyle=on?"#f7bd4e":hv?c:c+"bb";x.lineWidth=on?2:hv?1.6:1;x.stroke();
    var q=polyBox(P);x.fillStyle=c;x.font="600 8px 'IBM Plex Mono', monospace";x.textAlign="center";var cx=X((q[0]+q[1])/2),cz=Z((q[2]+q[3])/2);if(B.Z){x.font="700 9px 'IBM Plex Mono', monospace";if(x.measureText(B.Z.id).width<(q[1]-q[0])*s-2)x.fillText(B.Z.id,cx,cz+3);else miniBadge(x,cx,cz,c,B.Z.id[0].toUpperCase());}else miniBadge(x,cx,cz,c,{planner:"P",sentinel:"S",mechanic:"M"}[B.t]);if(B.st==="operating"){var pz=.5+.5*Math.sin(performance.now()/260);x.beginPath();x.arc(X(q[1])-4,Z(q[2])+4,2.6+pz*1.6,0,7);x.fillStyle="rgba(125,255,184,"+(.6+.4*pz).toFixed(2)+")";x.fill();x.lineWidth=1;x.strokeStyle="#03060c";x.stroke();}x.textAlign="start";});
  if(PLACE){poly(PLACE.poly);x.fillStyle=PLACE.ok?"rgba(95,206,155,.25)":"rgba(255,81,71,.3)";x.fill();x.setLineDash([3,2]);x.strokeStyle=PLACE.ok?"#5fce9b":"#ff5147";x.lineWidth=1.2;x.stroke();x.setLineDash([]);}
  var v=new THREE.Vector3();
  DROIDS.forEach(function(d){if(!d.Z.placed)return;d.root.getWorldPosition(v);var sel=SEL.ds.indexOf(d)>=0;x.fillStyle=sel?"#ffffff":SC[d.u.state];x.fillRect(X(v.x)-(sel?2:1.5),Z(v.z)-(sel?2:1.5),sel?4:3,sel?4:3);});
  Object.keys(CHC).forEach(function(k){var b=CHC[k].b(),B=HB[CHT[k]];if(!b||!b.root||!B||!B.placed||!HST[CHT[k]].has)return;b.root.getWorldPosition(v);x.fillStyle=CHC[k].col;x.beginPath();x.arc(X(v.x),Z(v.z),2.4,0,7);x.fill();x.strokeStyle="#03060c";x.lineWidth=.8;x.stroke();});
  PINGS.forEach(function(p){var r=4+(p.t%1)*14;x.strokeStyle="rgba(255,81,71,"+(1-(p.t%1))+")";x.lineWidth=1.5;x.beginPath();x.arc(X(p.x),Z(p.z),r,0,7);x.stroke();});
  var cs=[[0,42],[innerWidth,42],[innerWidth,innerHeight-190],[0,innerHeight-190]].map(function(c){return groundAt(c[0],c[1]);});
  if(cs.every(Boolean)){x.strokeStyle="rgba(219,230,242,.75)";x.lineWidth=1;x.beginPath();cs.forEach(function(p,i){i?x.lineTo(X(p.x),Z(p.z)):x.moveTo(X(p.x),Z(p.z));});x.closePath();x.stroke();}
  if(!BLDS.some(function(B){return B.placed;})){x.fillStyle="#6f8299";x.font="500 10px 'IBM Plex Sans', sans-serif";x.textAlign="center";x.fillText("empty terrain",W/2,H/2);x.textAlign="start";}
  MINI={s:s,ox:ox,oz:oz};
}
function miniAt(e){var r=mini.getBoundingClientRect();return [MB.x0+(e.clientX-r.left-MINI.ox)/MINI.s,MB.z0+(e.clientY-r.top-MINI.oz)/MINI.s];}
function miniGo(e){if(!MINI)return;var p=miniAt(e);CAM.target.set(p[0],0,p[1]);CAM.goal=null;CAM.follow=null;}
mini.addEventListener("pointerdown",function(e){if(!MINI)return;var p=miniAt(e),B=bAt(p[0],p[1]);if(B&&!PLACE){openBld(B);return;}mdrag=true;mini.setPointerCapture(e.pointerId);miniGo(e);});
mini.addEventListener("pointermove",function(e){if(mdrag)miniGo(e);});
mini.addEventListener("pointerup",function(){mdrag=false;});

