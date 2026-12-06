/* stress.js: the navigation stress test (doc 07 §6), off unless the page is opened with ?stress=1 (and the demo host).
   An accelerated simulation (?sub=N sub-steps of ?dt=s each per frame), every room filled to 10 (builder and reviewer
   alternating), every 15 simulated seconds each non-silent droid reshuffled (working 0.4, idle 0.35, asleep 0.25),
   the demo's silent reviewer lying in its seat as the obstacle. Math.random is a fixed-seed generator (?seed=, 932)
   so two runs are the same run. The three metrics and the walk's pass bar (test/world-stress.js):
     worst gap ratio   min over same-room pairs of distance / (ra + rb), reset in the first 5 s      >= 1.00
     bay steps         sub-steps a droid stands wholly in a cubicle that is not its own              0
     stalls            3 s windows a moving droid covers under 0.4 m                                 low
   FLEETWORLD.stress() reads them. */
var STRESS=null;
(function(){var q=new URLSearchParams(location.search);if(!q.get("stress"))return;
  var seed=+(q.get("seed")||932)>>>0;Math.random=function(){seed=(seed+0x6D2B79F5)>>>0;var t=seed;t=Math.imul(t^(t>>>15),t|1);t^=t+Math.imul(t^(t>>>7),t|61);return ((t^(t>>>14))>>>0)/4294967296;};
  STRESS={sub:+(q.get("sub")||200),dt:+(q.get("dt")||.033),n:0,t:0,worst:9,who:"",bay:0,bayW:"",bays:{},stalls:0,slog:[],last:{},acts:{},shuf:0,filled:false,settle:+(q.get("settle")||5)};})();
function stressFill(){if(STRESS.filled)return;STRESS.filled=true;var R=["builder","reviewer"];
  /* a room with no triage takes one at its desk (only a triage sits there), so every room holds ten */
  ZONES.forEach(function(Z){if(!Z.placed)return;for(var n=Z.members.length;n<MAXSEATS;n++){var desk=!Z.stations[0].used&&!Z.stations[0].reserved;var m={box:Z.id+"-x"+n,agent:"",role:desk?"triage":R[n%2],state:"idle",badge:"",doing:"stress",fleet:Z.id,unit:null};
    var st=seatFor(Z,m);if(!st)break;Z.members.push(m);addDroid(Z,m,false,st);}});}
function stressStep(dt){var S=STRESS;S.n++;S.t+=dt;if(S.t<S.settle)S.worst=9;
  if(S.t>=S.shuf){S.shuf+=15;DROIDS.forEach(function(d){if(d.u.state==="silent")return;var r=Math.random();d.u.state=r<.4?"working":r<.75?"idle":"asleep";});}
  for(var i=0;i<DROIDS.length;i++)for(var j=i+1;j<DROIDS.length;j++){var a=DROIDS[i],b=DROIDS[j];if(a.Z!==b.Z)continue;var ca=bodyC(a),cb=bodyC(b),q=Math.hypot(ca[0]-cb[0],ca[1]-cb[1])/pairR(a,ca,b,cb);
    if(q<S.worst){S.worst=q;S.who="t"+S.t.toFixed(0)+" "+a.u.box+" "+a.u.role+" "+a.u.state+(anchored(a)?"*":"")+" / "+b.u.box+" "+b.u.role+" "+b.u.state+(anchored(b)?"*":"")+" @"+ca[0].toFixed(1)+","+ca[1].toFixed(1)+" "+cb[0].toFixed(1)+","+cb[1].toFixed(1);}}
  DROIDS.forEach(function(d){var p=d.root.position,c0=cubeAt(p.x,p.z);
    var cb=[[.5,0],[-.5,0],[0,.5],[0,-.5]].every(function(o){return cubeAt(p.x+o[0],p.z+o[1])===c0;})?c0:0;
    if(cb!==0&&(!d.st||cb!==d.st.cube)){S.bay++;S.bays[d.u.box]=(S.bays[d.u.box]||0)+1;if(!S.bayW)S.bayW=S.t.toFixed(0)+"s "+d.u.box+" "+d.u.state+" in "+cb+" own "+(d.st?d.st.cube:"-");}
    if(d.acting&&d.spot)S.acts[d.spot.kind]=(S.acts[d.spot.kind]||0)+dt;
    var o=S.last[d.u.box]||(S.last[d.u.box]={x:p.x,z:p.z,t:0});
    if(d.mv){o.t+=dt;if(o.t>=3){if(Math.hypot(p.x-o.x,p.z-o.z)<.4){S.stalls++;if(S.slog.length<10)S.slog.push(S.t.toFixed(0)+"s "+d.Z.id+" "+d.u.box+" "+d.u.state+" at "+p.x.toFixed(1)+","+p.z.toFixed(1));}o.x=p.x;o.z=p.z;o.t=0;}}
    else{o.x=p.x;o.z=p.z;o.t=0;}});}
window.FLEETWORLD.stress=function(){var S=STRESS;if(!S)return null;return {sim:+S.t.toFixed(1),steps:S.n,worst:+S.worst.toFixed(3),who:S.who,bay:S.bay,bayFirst:S.bayW,bays:S.bays,stalls:S.stalls,stallLog:S.slog,
  droids:DROIDS.length,acts:Object.keys(S.acts).reduce(function(o,k){o[k]=Math.round(S.acts[k]);return o;},{})};};
