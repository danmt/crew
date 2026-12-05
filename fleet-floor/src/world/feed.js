/* feed.js: the floating "+1" texts, toasts, the alert pings, and training into a seat.
   Training in LIVE is the host's: the empty seat opens the Crew tab, whose add-member form runs roster-set and the
   create job (doc 09 §3.6), and the seat shows the job's phase. In the demo sandbox it is simulated, as the
   prototype did, on a 12 s timer: nothing is sent. */
var FEED=[];
function log(Z,box,what){var t=new Date().toTimeString().slice(0,5),e={t:t,z:Z.id,box:box,what:what};FEED.unshift(e);Z.feed.unshift(e);FEED.length=Math.min(FEED.length,60);Z.feed.length=Math.min(Z.feed.length,30);}
function floatAt(obj,text,col){var v=new THREE.Vector3();obj.getWorldPosition(v);v.y+=2;v.project(cam);if(v.z>1)return;
  var f=document.createElement("div");f.className="float";f.textContent=text;if(col)f.style.color=col;f.style.left=((v.x+1)/2*innerWidth)+"px";f.style.top=((1-v.y)/2*innerHeight)+"px";$("labels").appendChild(f);setTimeout(function(){f.remove();},1900);}
function toast(msg,kind){var t=document.createElement("div");t.className="toast "+(kind||"");t.textContent=msg;$("toasts").appendChild(t);setTimeout(function(){t.remove();},4100);}
var PINGS=[],LASTALERT=null;
/* training: crew hire, as a unit queue, into a free seat */
function hasTriage(Z){return Z.members.some(function(u){return u.role==="triage";})||Z.queue.some(function(q){return q.role==="triage";});}
/* a seat for a role: the front desk is the room's first triage's; everyone else (a second triage too) takes a cubicle */
function pickSeat(Z,role){var free=Z.stations.filter(function(s){return !s.used&&!s.reserved;});
  if(role==="triage"){var dk=free.filter(function(s){return s.kind==="desk";})[0];if(dk)return dk;}
  return free.filter(function(s){return s.kind!=="desk";})[0]||null;}
function freeSeats(Z){return Z.stations.filter(function(s){return !s.used&&!s.reserved;});}
function trainWhy(Z,role,st){if(!Z)return "";if(Z.rise<1||!Z.placed||Z.B.cons||Z.B.demo)return Z.placed?"The room is still being built":"Place "+Z.id+"'s building first: World › Builder";if(!freeSeats(Z).length)return Z.id+" has no free seat: all "+Z.seats+" are taken";
  if(role==="triage"&&hasTriage(Z))return Z.id+" already has its triage in the manager's office: one per room";
  if(role&&st&&!st.used&&!st.reserved&&(role==="triage")!==(st.kind==="desk"))return st.kind==="desk"?"The manager's office is for the room's triage":"A triage works in the manager's office, not in a cubicle";
  if(role&&!(st&&!st.used&&!st.reserved)&&!pickSeat(Z,role))return role==="triage"?"The manager's office is taken":"Every cubicle is taken";
  return "";}
function train(Z,role,st){
  if(!SANDBOX()){openCrewTab(Z);return;}
  var why=trainWhy(Z,role,st);if(why){toast(why,"warn");return;}
  st=st&&!st.used&&!st.reserved?st:pickSeat(Z,role);st.reserved=true;syncSeat(st);
  var agent="claude";
  Z.queue.push({role:role,agent:agent,left:12,dur:12,st:st});toast("Training a "+role+" in "+Z.id+" · seat "+(st.i+1)+" · demo: nothing was sent","ok");
  if(SEL.kind==="seat")select("zone",Z);else paintAll();
}
function cancelTrain(Z,i){var q=Z.queue.splice(i,1)[0];if(!q)return;q.st.reserved=false;syncSeat(q.st);toast("Cancelled: the seat is free again","ok");paintAll();}
function trainTick(dt){ZONES.forEach(function(Z){var q=Z.queue[0];if(!q||Z.rise<1)return;q.left-=dt;if(q.left<=0){Z.queue.shift();
  var n=Z.members.filter(function(m){return m.role===q.role;}).length+1,box=Z.id+"-"+q.role+(n>1?"-"+n:"");
  q.st.reserved=false;demoHire(Z,box,q.role,q.agent,q.st);toast(box+" is on duty in "+Z.id+" · demo","ok");}});}
