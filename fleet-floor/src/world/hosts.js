/* hosts.js: the three host buildings' interiors and their chair droids (the planner, the sentinel, the mechanic).
   HL: the host building layouts (footprint, interior polygon, marks, walls) exported with the kits. One registry,
   CHC, drives all three chairs: their floor circle, hover glow, labels, portrait framing and walking about. Their
   state comes from the chair fleets' members (data.js), never from a simulation in LIVE. */
var HL={"planner":{"W":10.0,"D":7.0,"F":0.2,"footprint":[[-10.35,-7.35],[10.35,-7.35],[10.35,0.35],[5.85,0.35],[5.85,7.35],[-5.85,7.35],[-5.85,0.35],[-10.35,0.35]],"interior":[[-10.0,-7.0],[10.0,-7.0],[10.0,0.0],[5.5,0.0],[5.5,7.0],[-5.5,7.0],[-5.5,0.0],[-10.0,0.0]],"door":[0.0,7.0],"doorIn":[0.0,5.8],"radius":0.42,"bench":{"x":7.3,"z":-1.8,"n":[-1.0,0.0],"topY":1.1,"size":[1.2,0.6]},"workMark":[6.93,-1.8,1.5708],"pod":[-7.2,-2.0],"podMark":[-7.2,-2.0,0.0],"mast":[-7.2,-0.3],"spots":[["window",1.4,-5.9,3.1416,"Idle",[8,16]],["helm",-1.6,-3.55,3.1416,"Idle",[6,12]],["telegraph",4.0,-3.6,3.1416,"Idle",[5,10]],["fleetStatus",-4.8,-5.8,3.1416,"Idle",[6,12]],["tableE",2.9,1.0,-0.967,"Idle",[6,12]],["tableSW",-2.5,5.7,2.3946,"Idle",[6,12]],["comms",-8.3,-2.4,-1.5708,"Idle",[5,10]],["liaison",1.9,0.0,3.1416,"Idle",[5,10]]],"walls":[[-10.0,10.0,-7.35,-6.75],[9.75,10.35,-7.0,0.0],[5.5,10.0,-0.25,0.35],[5.25,5.85,0.0,7.0],[1.45,5.5,6.75,7.35],[-5.5,-1.45,6.75,7.35],[-5.85,-5.25,0.0,7.0],[-10.0,-5.5,-0.25,0.35],[-10.35,-9.75,-7.0,0.0],[-3.5,3.5,-7.0,-6.5],[-9.2,-6.6,-7.0,-6.55],[-6.3,-3.7,-7.0,-6.55],[3.7,6.3,-7.0,-6.55],[6.6,9.2,-7.0,-6.55],[-2.45,-0.75,-4.95,-4.3],[-4.35,-3.5,-4.95,-4.25],[3.65,4.5,-4.95,-4.25],[-2.2,2.2,0.8,5.2],[7.3,8.15,-2.4,-1.2],[-7.4,-7.0,-0.5,-0.1],[-2.65,-1.15,-1.2,-0.6],[-4.2,-3.6,2.25,3.75],[3.6,4.2,2.25,3.75],[1.15,2.65,-1.2,-0.6],[-9.2,-8.0,-5.2,-4.0],[8.0,9.2,-5.2,-4.0],[8.95,10.0,-3.45,-1.35],[-10.0,-9.2,-3.8,-1.0],[-5.5,-4.85,4.4,6.4],[4.9,5.5,4.4,6.0],[-3.4,-3.0,6.2,6.6],[3.0,3.4,6.2,6.6]],"sweepAxis":[0.0,3.0],"tableR":2.2,"fleetPanels":[[-7.9,1.75,-6.67,0.0,1.0],[-5.0,1.75,-6.67,0.0,1.0],[5.0,1.75,-6.67,0.0,1.0],[7.9,1.75,-6.67,0.0,1.0]]},"sentinel":{"W":6.351,"D":5.5,"F":0.2,"footprint":[[-3.377,-5.85],[3.377,-5.85],[6.755,0.0],[3.377,5.85],[-3.377,5.85],[-6.755,0.0]],"interior":[[-3.175,-5.5],[3.175,-5.5],[6.351,0.0],[3.175,5.5],[-3.175,5.5],[-6.351,0.0]],"door":[0.0,5.5],"doorIn":[0.0,3.7],"workMark":[0.0,-3.7,3.1416],"podMark":[3.3,-0.9,1.5708],"dockR":1.3,"radius":1.3,"clearR":1.4,"trail":1.3,"hoverY":[1.4,1.7],"spots":[["survey",0.0,3.2,0.0,"Idle",[6,12]],["logs",-1.891,2.925,-1.0472,"Idle",[5,10]],["sensors",1.761,2.85,1.0472,"Idle",[5,10]]],"walls":[[-3.175,3.175,-5.85,-5.25],[2.959,3.604,-5.675,-5.158],[3.084,3.729,-5.458,-4.942],[3.209,3.854,-5.242,-4.725],[3.334,3.979,-5.025,-4.509],[3.459,4.104,-4.809,-4.292],[3.584,4.229,-4.592,-4.076],[3.709,4.354,-4.376,-3.859],[3.834,4.479,-4.159,-3.643],[3.959,4.604,-3.943,-3.426],[4.084,4.729,-3.726,-3.21],[4.209,4.854,-3.51,-2.993],[4.334,4.979,-3.293,-2.777],[4.459,5.104,-3.077,-2.56],[4.584,5.229,-2.86,-2.344],[4.709,5.354,-2.644,-2.127],[4.834,5.479,-2.427,-1.911],[4.959,5.604,-2.211,-1.694],[5.084,5.729,-1.994,-1.478],[5.209,5.854,-1.778,-1.261],[5.334,5.979,-1.561,-1.045],[5.459,6.104,-1.345,-0.828],[5.584,6.229,-1.128,-0.612],[5.709,6.354,-0.912,-0.395],[5.834,6.479,-0.695,-0.179],[5.959,6.604,-0.479,0.038],[6.084,6.654,-0.262,0.125],[6.009,6.654,-0.125,0.392],[5.884,6.529,0.092,0.608],[5.759,6.404,0.308,0.825],[5.634,6.279,0.525,1.041],[5.509,6.154,0.741,1.258],[5.384,6.029,0.958,1.474],[5.259,5.904,1.174,1.691],[5.134,5.779,1.391,1.907],[5.009,5.654,1.607,2.124],[4.884,5.529,1.824,2.34],[4.759,5.404,2.04,2.557],[4.634,5.279,2.257,2.773],[4.509,5.154,2.473,2.99],[4.384,5.029,2.69,3.206],[4.259,4.904,2.906,3.423],[4.134,4.779,3.123,3.639],[4.009,4.654,3.339,3.856],[3.884,4.529,3.556,4.072],[3.759,4.404,3.772,4.289],[3.634,4.279,3.989,4.505],[3.509,4.154,4.205,4.722],[3.384,4.029,4.422,4.938],[3.259,3.904,4.638,5.155],[3.134,3.779,4.855,5.371],[3.009,3.654,5.071,5.588],[2.959,3.529,5.288,5.675],[1.45,3.175,5.25,5.85],[-3.175,-1.45,5.25,5.85],[-3.604,-2.959,5.158,5.675],[-3.729,-3.084,4.942,5.458],[-3.854,-3.209,4.725,5.242],[-3.979,-3.334,4.509,5.025],[-4.104,-3.459,4.292,4.809],[-4.229,-3.584,4.076,4.592],[-4.354,-3.709,3.859,4.376],[-4.479,-3.834,3.643,4.159],[-4.604,-3.959,3.426,3.943],[-4.729,-4.084,3.21,3.726],[-4.854,-4.209,2.993,3.51],[-4.979,-4.334,2.777,3.293],[-5.104,-4.459,2.56,3.077],[-5.229,-4.584,2.344,2.86],[-5.354,-4.709,2.127,2.644],[-5.479,-4.834,1.911,2.427],[-5.604,-4.959,1.694,2.211],[-5.729,-5.084,1.478,1.994],[-5.854,-5.209,1.261,1.778],[-5.979,-5.334,1.045,1.561],[-6.104,-5.459,0.828,1.345],[-6.229,-5.584,0.612,1.128],[-6.354,-5.709,0.395,0.912],[-6.479,-5.834,0.179,0.695],[-6.604,-5.959,-0.038,0.479],[-6.654,-6.084,-0.125,0.262],[-6.654,-6.009,-0.392,0.125],[-6.529,-5.884,-0.608,-0.092],[-6.404,-5.759,-0.825,-0.308],[-6.279,-5.634,-1.041,-0.525],[-6.154,-5.509,-1.258,-0.741],[-6.029,-5.384,-1.474,-0.958],[-5.904,-5.259,-1.691,-1.174],[-5.779,-5.134,-1.907,-1.391],[-5.654,-5.009,-2.124,-1.607],[-5.529,-4.884,-2.34,-1.824],[-5.404,-4.759,-2.557,-2.04],[-5.279,-4.634,-2.773,-2.257],[-5.154,-4.509,-2.99,-2.473],[-5.029,-4.384,-3.206,-2.69],[-4.904,-4.259,-3.423,-2.906],[-4.779,-4.134,-3.639,-3.123],[-4.654,-4.009,-3.856,-3.339],[-4.529,-3.884,-4.072,-3.556],[-4.404,-3.759,-4.289,-3.772],[-4.279,-3.634,-4.505,-3.989],[-4.154,-3.509,-4.722,-4.205],[-4.029,-3.384,-4.938,-4.422],[-3.904,-3.259,-5.155,-4.638],[-3.779,-3.134,-5.371,-4.855],[-3.654,-3.009,-5.588,-5.071],[-3.529,-2.959,-5.675,-5.288],[-6.226,-5.711,-0.433,0.008],[-6.101,-5.586,-0.65,-0.208],[-5.976,-5.461,-0.866,-0.425],[-5.851,-5.336,-1.083,-0.641],[-5.726,-5.211,-1.299,-0.858],[-5.601,-5.086,-1.516,-1.074],[-5.476,-4.961,-1.732,-1.291],[-5.351,-4.836,-1.949,-1.507],[-5.226,-4.711,-2.165,-1.724],[-5.101,-4.586,-2.382,-1.94],[-4.976,-4.461,-2.598,-2.157],[-4.851,-4.336,-2.815,-2.373],[-4.726,-4.211,-3.031,-2.59],[-4.601,-4.086,-3.248,-2.806],[-4.476,-3.961,-3.464,-3.023],[-4.351,-3.836,-3.681,-3.239],[-4.226,-3.711,-3.897,-3.456],[-4.101,-3.586,-4.114,-3.672],[-3.976,-3.461,-4.33,-3.889],[-3.851,-3.336,-4.547,-4.105],[-3.726,-3.211,-4.763,-4.322],[-3.601,-3.086,-4.98,-4.538],[-3.476,-2.961,-5.196,-4.755],[-3.351,-2.911,-5.283,-4.971],[-2.925,2.925,-5.5,-5.05],[2.911,3.425,-5.283,-4.842],[3.036,3.55,-5.067,-4.625],[3.161,3.675,-4.85,-4.409],[3.286,3.8,-4.634,-4.192],[3.411,3.925,-4.417,-3.976],[3.536,4.05,-4.201,-3.759],[3.661,4.175,-3.984,-3.543],[3.786,4.3,-3.768,-3.326],[3.911,4.425,-3.551,-3.11],[4.036,4.55,-3.335,-2.893],[4.161,4.675,-3.118,-2.677],[4.286,4.8,-2.902,-2.46],[4.411,4.925,-2.685,-2.244],[4.536,5.05,-2.469,-2.027],[4.661,5.175,-2.252,-1.811],[4.786,5.3,-2.036,-1.594],[4.911,5.425,-1.819,-1.378],[5.036,5.55,-1.603,-1.161],[5.161,5.675,-1.386,-0.945],[5.286,5.8,-1.17,-0.728],[5.411,5.925,-0.953,-0.512],[5.536,6.05,-0.737,-0.295],[5.661,6.175,-0.52,-0.079],[5.786,6.226,-0.304,0.008],[4.061,4.922,2.05,2.692],[3.936,4.797,2.267,2.908],[3.811,4.672,2.483,3.125],[3.686,4.547,2.7,3.341],[3.561,4.422,2.916,3.558],[3.436,4.297,3.133,3.774],[3.311,4.172,3.349,3.991],[3.186,4.047,3.566,4.207],[3.061,3.922,3.782,4.424],[2.936,3.797,3.999,4.64],[2.811,3.672,4.215,4.857],[2.686,3.547,4.432,5.073],[2.598,3.422,4.648,5.225],[-3.459,-2.728,4.658,5.225],[-3.584,-2.853,4.442,5.008],[-3.709,-2.978,4.225,4.792],[-3.834,-3.103,4.009,4.575],[-3.959,-3.228,3.792,4.359],[-4.084,-3.353,3.576,4.142],[-4.209,-3.478,3.359,3.926],[-4.334,-3.603,3.143,3.709],[-4.459,-3.728,2.926,3.493],[-4.584,-3.853,2.71,3.276],[-4.709,-3.978,2.493,3.06],[-4.834,-4.103,2.277,2.843],[-4.922,-4.228,2.125,2.627],[-5.269,-4.711,1.623,2.09],[-5.394,-4.836,1.407,1.873],[-5.519,-4.961,1.19,1.657],[-5.644,-5.086,0.974,1.44],[-5.769,-5.211,0.757,1.224],[-5.894,-5.336,0.541,1.007],[-5.906,-5.461,0.52,0.791],[5.807,6.192,0.125,0.492],[5.682,6.067,0.342,0.708],[5.557,5.942,0.558,0.925],[5.432,5.817,0.775,1.141],[5.307,5.692,0.991,1.358],[5.182,5.567,1.208,1.574],[5.057,5.442,1.424,1.791],[4.932,5.317,1.641,2.007],[4.884,5.192,1.857,2.09],[1.778,2.921,5.2,5.5],[-2.921,-1.778,5.2,5.5],[2.0,4.6,-2.2,0.4],[-5.901,-5.301,-0.3,0.3],[5.301,5.901,-0.3,0.3]],"instruments":[[-4.361,2.0,-2.518,0.866,0.5],[-1.35,2.0,-5.036,-0.0,1.0],[1.35,2.0,-5.036,-0.0,1.0],[4.361,2.0,-2.518,-0.866,0.5],[-4.317,1.35,-2.493,0.866,0.5],[-1.35,1.35,-4.985,-0.0,1.0],[1.35,1.35,-4.985,-0.0,1.0],[4.317,1.35,-2.493,-0.866,0.5]]},"mechanic":{"W":7.0,"D":6.0,"F":0.2,"footprint":[[-7.35,-6.35],[7.35,-6.35],[7.35,6.35],[0.15,6.35],[0.15,2.35],[-7.35,2.35]],"interior":[[-7.0,-6.0],[7.0,-6.0],[7.0,6.0],[0.5,6.0],[0.5,2.0],[-7.0,2.0]],"door":[-3.75,2.0],"doorIn":[-3.75,0.8],"radius":0.55,"bench":{"x":0.0,"z":-5.4,"n":[0.0,1.0],"topY":1.1,"size":[1.2,0.6],"workIn":0.14},"workMark":[0.0,-4.98,3.1416],"podMark":[-5.2,-0.3,0.0],"mast":[-6.45,0.95],"spots":[["orders",-3.0,-4.9,3.1416,"Idle",[5,10]],["toolWall",3.0,-4.9,3.1416,"Idle",[4,8]],["parts",-5.3,-2.15,3.1416,"Idle",[4,8]],["layoutTable",-2.4,-1.0,3.1416,"Idle",[5,10]],["lift",3.3,-0.4,3.1416,"Idle",[5,10]],["gantry",3.75,2.2,0.0,"Idle",[5,10]]],"walls":[[-7.0,7.0,-6.35,-5.75],[6.75,7.35,-6.0,6.0],[0.5,7.0,5.75,6.35],[0.15,0.75,2.0,6.0],[-2.3,0.5,1.75,2.35],[-7.0,-5.2,1.75,2.35],[-7.35,-6.75,-6.0,2.0],[-0.6,0.6,-6.0,-5.4],[-4.6,-1.4,-6.0,-5.6],[1.4,4.6,-6.0,-5.55],[-6.6,-4.0,-3.45,-2.95],[-3.5,-1.3,-2.85,-1.75],[2.3,4.3,-2.8,-1.2],[2.1,2.6,3.0,4.2],[4.9,5.4,3.0,4.2],[3.2,4.3,3.15,4.05],[5.6,6.75,-4.6,-2.6],[5.9,6.75,-2.4,-1.2],[0.85,1.55,4.85,5.55],[0.85,1.55,4.05,4.75],[-1.7,-0.7,0.25,0.95],[-6.65,-6.25,0.75,1.15]],"bayDoor":{"x0":1.5,"x1":6.0,"z":6.0}}};var BRIDGE=HL.planner;BRIDGE.x=0;BRIDGE.z=0;BRIDGE.S=1;BRIDGE.sentinel=HL.sentinel;BRIDGE.mechanic=HL.mechanic;
/* ---------------- the planner's bridge and the planner droid ---------------- */
function buildBridge(){
  var g=HB.planner.inner;BRIDGE.group=g;
  glbLoad("assets/planner_hq.glb").then(function(K){var k=K.scene;
    BRIDGE.trim=new THREE.MeshStandardMaterial({color:0x050505,emissive:BRASS,emissiveIntensity:.8});
    BRIDGE.seat=new THREE.MeshStandardMaterial({color:0x050505,emissive:BRASS,emissiveIntensity:1.2});
    BRIDGE.holo=new THREE.MeshBasicMaterial({color:BRASS,transparent:true,opacity:.25,blending:THREE.AdditiveBlending,depthWrite:false,side:THREE.DoubleSide});
    k.traverse(function(o){if(o.name==="Sweep")BRIDGE.sweep=o;if(!o.isMesh)return;o.receiveShadow=true;o.castShadow=true;
      o.material=[].concat(o.material).map(function(m){return m.name==="RoomTint"?BRIDGE.trim:/^Seat\d$/.test(m.name)?BRIDGE.seat:m.name==="Holo"?BRIDGE.holo:/^FleetPanel\d$/.test(m.name)?fleetPanelMat(+m.name.slice(10),m):m;});if(o.material.length===1)o.material=o.material[0];});
    g.add(k);BRIDGE.kit=k;HB.planner.kit=k;}).catch(function(e){console.error(e);});
  glbLoad("assets/planner.glb").then(function(M){
    var c=THREE.SkeletonUtils.clone(M.scene),EM=[];
    var EMB=[];
    c.traverse(function(o){if(!o.isMesh)return;o.castShadow=true;o.frustumCulled=false;o.userData.pick={type:"chair",w:"lead"};PICK.push(o);
      o.material=[].concat(o.material).map(function(m){if(m.name==="CigarEmber"){m=m.clone();EMB.push([m,m.emissiveIntensity||1]);return m;}var em=m.emissiveMap||m.emissive&&m.emissive.getHex();if(!m.userData.slotTint&&!em)return m;m=m.clone();if(m.userData.slotTint)m.emissive.set(BRASS);EM.push([m,m.emissiveIntensity]);return m;});if(o.material.length===1)o.material=o.material[0];});
    var root=new THREE.Group();root.add(c);g.add(root);
    LD={tip:c.getObjectByName("CigarTip"),ember:EMB,root:root,em:EM,emk:1,mixer:new THREE.AnimationMixer(c),actions:{},cur:null,path:[],mode:null,t:0,wait:0,fy:0};
    M.animations.forEach(function(cl){LD.actions[cl.name]=LD.mixer.clipAction(cl);});
    if(LD.actions.Death){LD.actions.Death.setLoop(THREE.LoopOnce,1);LD.actions.Death.clampWhenFinished=true;}
    LD.cig=c.getObjectByName("Cigar");if(LD.cig){LD.cigP=LD.cig.parent;LD.cigPos=LD.cig.position.clone();LD.cigQ=LD.cig.quaternion.clone();}LD.cv=new THREE.Vector3();LD.cw=new THREE.Vector3();LD.cout=1;
    var h=new THREE.Mesh(new THREE.PlaneGeometry(1.7,1.7),new THREE.MeshBasicMaterial({map:haloTex(),color:BRASS,transparent:true,opacity:.5,depthWrite:false,blending:THREE.AdditiveBlending}));
    h.rotation.x=-Math.PI/2;h.position.y=.215;h.renderOrder=2;root.add(h);LD.halo=h;
    LD.ring=new THREE.Mesh(new THREE.RingGeometry(.62,.74,40),new THREE.MeshBasicMaterial({color:0xf7bd4e,transparent:true,opacity:.95,depthWrite:false}));LD.ring.rotation.x=-Math.PI/2;LD.ring.position.y=.23;LD.ring.visible=false;root.add(LD.ring);
    var pm=BRIDGE.podMark;root.position.set(pm[0],.2,pm[1]);root.rotation.y=pm[2];
    LD.lab=document.createElement("div");LD.lab.className="lab name on";LD.lab.style.setProperty("--sc","#ffb050");$("labels").appendChild(LD.lab);
    LD.say=document.createElement("div");LD.say.className="lab say";$("labels").appendChild(LD.say);
  }).catch(function(e){console.error(e);toast("The planner model did not load","bad");});}
/* the four fleet status panels (and the table's liaison screens) glow in the colours of the fleets around the bridge: N, W, E, S */
BRIDGE.panels=[];function fleetPanelMat(i,m){var Z=ZONES[i];if(!Z)return m;var k=BRIDGE.panels[i];if(k)return k;k=m.clone();k.emissive=new THREE.Color(Z.color);k.emissiveIntensity=Math.max(1,m.emissiveIntensity||1);BRIDGE.panels[i]=k;return k;}
function ldClip(n,f){if(!LD||!LD.actions[n])return;var a=LD.actions[n];if(a===LD.cur)return;a.reset().fadeIn(f||.3).play();if(LD.cur)LD.cur.fadeOut(f||.3);LD.cur=a;}
/* ---------------- the mechanic and the sentinel ---------------- */
var CH={},INST=[];
function instMats(k){k.traverse(function(o){if(!o.isMesh)return;o.material=[].concat(o.material).map(function(m){if(!/^Instrument\d$/.test(m.name))return m;m=m.clone();INST.push([m,m.emissiveIntensity||1,m.emissive.clone()]);return m;});if(o.material.length===1)o.material=o.material[0];});}
var CHDEF={mechanic:{file:"assets/mechanic.glb",o:function(){return MECH;},glow:0x3cff64,walk:.6,run:2.44},sentinel:{file:"assets/sentinel.glb",o:function(){return SENT;},glow:0xff3030,walk:1.0,run:3.0}};
function chLoad(g,only){Object.keys(CHDEF).forEach(function(k){if(only&&k!==only)return;var D=CHDEF[k],L=BRIDGE[k];if(!L)return;
  glbLoad(D.file).then(function(M){var c=THREE.SkeletonUtils.clone(M.scene),EM=[];
    c.traverse(function(o){if(!o.isMesh)return;o.castShadow=true;o.frustumCulled=false;o.userData.pick={type:"chair",w:k};PICK.push(o);
      o.material=[].concat(o.material).map(function(m){var em=m.emissiveMap||m.emissive&&m.emissive.getHex();if(!m.userData.slotTint&&!em)return m;m=m.clone();if(m.userData.slotTint)m.emissive.set(D.glow);EM.push([m,m.emissiveIntensity]);return m;});if(o.material.length===1)o.material=o.material[0];});
    var root=new THREE.Group();root.add(c);g.add(root);var p0=L.podMark;root.position.set(p0[0],L.F||0,p0[1]);root.rotation.y=p0[2];
    var h=new THREE.Mesh(new THREE.PlaneGeometry(2.4,2.4),new THREE.MeshBasicMaterial({map:haloTex(),color:D.glow,transparent:true,opacity:0,depthWrite:false,blending:THREE.AdditiveBlending}));h.rotation.x=-Math.PI/2;h.position.y=.03;root.add(h);
    var C={k:k,D:D,L:L,root:root,em:EM,emk:1,halo:h,mixer:new THREE.AnimationMixer(c),actions:{},cur:null,path:[],mode:null,wait:0,t:0};
    M.animations.forEach(function(cl){C.actions[cl.name]=C.mixer.clipAction(cl);});
    if(C.actions.Death){C.actions.Death.setLoop(THREE.LoopOnce,1);C.actions.Death.clampWhenFinished=true;}
    CH[k]=C;}).catch(function(e){console.error(e);});});}
function chClip(C,n){if(C.cur===n||!C.actions[n])return;var a=C.actions[n];a.reset().play();if(C.cur&&C.actions[C.cur])C.actions[C.cur].crossFadeTo(a,.3,false);C.cur=n;}
function chGo(C,x,z,rot,mode){C.path=bridgePath([C.root.position.x,C.root.position.z],[x,z],C.L);C.goalRot=rot;C.mode=mode;C.arrived=false;}
function chTick(dt){var crit=SUST.findings.some(function(f){return f.severity==="critical";});
  INST.forEach(function(e,i){var m=e[0];if(crit){m.emissive.setRGB(1,.12,.1);m.emissiveIntensity=e[1]*(1.1+.9*Math.max(0,Math.sin(acc*5+i*.8)));}else{m.emissive.copy(e[2]);m.emissiveIntensity=e[1]*(.85+.15*Math.sin(acc*1.3+i));}});
  Object.keys(CH).forEach(function(k){var C=CH[k],o=C.D.o(),L=C.L,st=o.state;C.t+=dt;
    if(st==="silent"){if(C.mode!=="dead"){C.path=[];C.mode="dead";}}
    else if(st==="working"){var w=L.workMark;if(C.mode!=="work")chGo(C,w[0],w[1],w[2],"work");}
    else if(st==="asleep"){var p=L.podMark;if(C.mode!=="sleep")chGo(C,p[0],p[1],p[2],"sleep");}
    else if(C.mode!=="spot"||C.arrived&&C.wait<=0){var sp=L.spots[Math.floor(Math.random()*L.spots.length)];chGo(C,sp[1],sp[2],sp[3],"spot");C.wait=sp[5][0]+Math.random()*(sp[5][1]-sp[5][0]);}
    var p=C.root.position,run=C.mode==="work"&&C.path.length>0;
    if(C.path.length){var q=C.path[0],dx=q[0]-p.x,dz=q[1]-p.z,d=Math.hypot(dx,dz),v=(run&&C.actions.Run?C.D.run:C.D.walk)*dt;
      if(d<=v){p.x=q[0];p.z=q[1];C.path.shift();}else{p.x+=dx/d*v;p.z+=dz/d*v;var tr=Math.atan2(dx,dz),dr=Math.atan2(Math.sin(tr-C.root.rotation.y),Math.cos(tr-C.root.rotation.y));C.root.rotation.y+=dr*Math.min(1,dt*6);}
      chClip(C,run&&C.actions.Run?"Run":"Walk");}
    else{C.arrived=true;var dr=Math.atan2(Math.sin(C.goalRot-C.root.rotation.y),Math.cos(C.goalRot-C.root.rotation.y));C.root.rotation.y+=dr*Math.min(1,dt*5);
      chClip(C,C.mode==="dead"?"Death":C.mode==="work"?"Working":C.mode==="sleep"?"Sleep":"Idle");if(C.mode==="spot")C.wait-=dt;}
    var cmt=mixDt(C.root,C,dt);if(cmt)C.mixer.update(cmt);
    var tk=C.mode==="sleep"&&!C.path.length?.05:C.mode==="dead"?.03:st==="working"?1.4:1;C.emk+=(tk-C.emk)*Math.min(1,dt*2);C.em.forEach(function(e){e[0].emissiveIntensity=e[1]*C.emk;});
    var on=st==="working"&&!C.path.length;C.halo.material.opacity=on?.45+.2*Math.sin(C.t*3.2):0;});}
/* ---------------- the host chairs as droids: one registry for the planner, the mechanic and the sentinel ---------------- */
var CHWHITE=0xeef3fa,HOVERC=null;
var CHC={lead:{o:function(){return LEAD;},b:function(){return LD;},name:"planner",tag:"ADMIRAL LD-01",col:"#ffb050",top:"mixamorigHeadTop_End",hr:.85,ha:1.7,hk:1,pc:[2.8,1,.8,.6]},
  mechanic:{o:function(){return MECH;},b:function(){return CH.mechanic;},name:"mechanic",tag:"",col:"#6fe08a",top:"Head",hr:.9,ha:1.8,hk:1,pc:[2.7,.9,.62,.55]},
  sentinel:{o:function(){return SENT;},b:function(){return CH.sentinel;},name:"sentinel",tag:"SN-100",col:"#ff6b5e",top:"MainEye",hr:.9,ha:1.6,hk:.55,lo:1.15,pc:[3.4,1.08,1.04,.15]}};
function chairSel(k){return k==="lead"?SEL.kind==="lead":SEL.kind==="chair"&&SEL.chair===k;}
function chairKey(){return SEL.kind==="lead"?"lead":SEL.kind==="chair"?SEL.chair:null;}
function chairU(){var k=chairKey();return k?CHC[k].o():null;}
var CHV=new THREE.Vector3();
/* the head's height: the sentinel hovers and bobs, the label and the portrait follow it */
function chairTop(b,v){if(b.topN){b.topN.getWorldPosition(v);}else{b.root.getWorldPosition(v);v.y+=2;}return v;}
function chairDecor(k,b){if(b.decor)return;b.decor=true;var D=CHC[k],c=b.root.children[0],S=BRIDGE.S||1;
  b.topN=c.getObjectByName(D.top)||null;b.body=c;
  /* the floor circle: the crew's halo, in one static white for all three chairs */
  if(!b.halo){var h=new THREE.Mesh(new THREE.PlaneGeometry(2,2),new THREE.MeshBasicMaterial({map:haloTex(),transparent:true,opacity:0,depthWrite:false,blending:THREE.AdditiveBlending}));h.rotation.x=-Math.PI/2;b.root.add(h);b.halo=h;}
  b.halo.material.color.set(CHWHITE);b.halo.geometry=new THREE.PlaneGeometry(D.ha,D.ha);b.halo.renderOrder=2;
  /* the selection ring: the crew's amber, a touch wider than the circle */
  if(!b.ring){b.ring=new THREE.Mesh(new THREE.RingGeometry(1,1.18,48),new THREE.MeshBasicMaterial({color:0xf7bd4e,transparent:true,opacity:.95,depthWrite:false}));b.ring.rotation.x=-Math.PI/2;b.ring.visible=false;b.root.add(b.ring);}
  else b.ring.geometry=new THREE.RingGeometry(1,1.18,48);
  b.ring.scale.set(D.ha*.44,D.ha*.44,1);b.ring.renderOrder=3;
  /* the circle sits on the floor under the droid, whatever height its root (or its hover) is at */
  b.fy=(HL[CHT[k]].F||0);b.halo.userData.nopick=b.ring.userData.nopick=true;
  /* a pick proxy, like a crew member's: the skinned mesh is raycast in its bind pose */
  var px=new THREE.Mesh(new THREE.CylinderGeometry(1,1,1,12),new THREE.MeshBasicMaterial({visible:false}));px.scale.set(D.hr*.8,2,D.hr*.8);px.position.y=1;px.userData.pick={type:"chair",w:k};b.root.add(px);PICK.push(px);b.proxy=px;
  /* the label and the speech line: the crew's own */
  if(!b.lab){b.lab=document.createElement("div");$("labels").appendChild(b.lab);}
  b.lab.className="lab name";b.lab.style.display="";b.lab.style.setProperty("--sc",D.col);b.lab._t="";
  if(!b.say){b.say=document.createElement("div");b.say.className="lab say";$("labels").appendChild(b.say);}b.say.style.display="";}
/* the hover glow: the crew's shell (glowMats), white like the circle */
function chairGlow(b,on){if(!on&&!b.glow)return;
  if(!b.glow){var ms=glowMats(CHWHITE),list=[];b.body.traverse(function(o){if(!o.isMesh||o.userData.glow||!o.isSkinnedMesh)return;list.push(o);});
    b.glow=[];list.forEach(function(o){ms.forEach(function(gm){var g=new THREE.SkinnedMesh(o.geometry,gm);g.bind(o.skeleton,o.bindMatrix);g.position.copy(o.position);g.quaternion.copy(o.quaternion);g.scale.copy(o.scale);o.parent.add(g);
      g.userData.glow=true;g.frustumCulled=false;g.renderOrder=5;b.glow.push(g);});});}
  if(b.glowOn===on)return;b.glowOn=on;b.glow.forEach(function(g){g.visible=on;});}
var CHRC=new THREE.Raycaster(),CHDN=new THREE.Vector3(0,-1,0);
function chairTick(dt){Object.keys(CHC).forEach(function(k){var b=CHC[k].b();if(!b||!b.root)return;chairDecor(k,b);
  var o=CHC[k].o(),sel=chairSel(k);chairGlow(b,HOVERC===k);
  b.ring.visible=sel;if(sel){var pul=1+Math.sin(acc*3)*.03;b.ring.scale.set(CHC[k].ha*.44*pul,CHC[k].ha*.44*pul,1);}
  if(k!=="lead"){var on=o.state==="working"&&!b.path.length,lv=on?1:o.state==="asleep"?.32:o.state==="silent"?.25:.45;b.hk=(b.hk==null?lv:b.hk)+(lv-(b.hk==null?lv:b.hk))*Math.min(1,dt*3);
    var p=on?.5+.5*Math.sin(b.t*3.2):.5;b.halo.material.opacity=b.hk*(.55+.35*p)*(on?CHC[k].hk:1);var sc=1+(on?.06*p:0);b.halo.scale.set(sc,sc,1);}
  /* the circle sits on whatever floor is under it (the pod pads, the sentinel's dock), not at the root's height */
  b.fyT=(b.fyT||0)-dt;var rp=new THREE.Vector3();b.root.getWorldPosition(rp);
  var KT=HB[CHT[k]]&&HB[CHT[k]].kit;if(b.fyT<=0&&KT){b.fyT=.3;CHRC.set(new THREE.Vector3(rp.x,rp.y+3,rp.z),CHDN);var hs=CHRC.intersectObject(KT,true);for(var i=0;i<hs.length;i++){var m=hs[i].object.material;if(hs[i].point.y<rp.y+.8&&!(m&&m.visible===false)){b.fy=hs[i].point.y;break;}}}
  var ly=(b.fy+.015-rp.y)/(BRIDGE.S||1);b.halo.position.y=ly;b.ring.position.y=ly+.004;
  /* dead: the circle lies under the body, wherever the Death clip left it */
  if(b.midN===undefined)b.midN=b.body.getObjectByName({lead:"mixamorigSpine",mechanic:"Spine",sentinel:"Body"}[k])||null;
  if(b.mode==="dead"&&b.midN){b.midN.getWorldPosition(CHV);b.root.worldToLocal(CHV);b.halo.position.x=b.ring.position.x=CHV.x;b.halo.position.z=b.ring.position.z=CHV.z;}
  else{b.halo.position.x=b.ring.position.x=0;b.halo.position.z=b.ring.position.z=0;}
  /* the proxy reaches the head, however high the sentinel floats */
  chairTop(b,CHV);var hh=Math.max(1.2,(CHV.y-rp.y)/(BRIDGE.S||1)+.35);b.proxy.scale.y=hh;b.proxy.position.y=hh/2;});}
function centreFramed(){var B=HB.planner;if(!B||!B.placed)return false;var bb=bBox(B);return Math.abs(CAM.target.x-B.x)<(bb[1]-bb[0])*.25&&Math.abs(CAM.target.z-B.z)<(bb[3]-bb[2])*.25&&CAM.dist<=fitDist(bb[1]-bb[0],bb[3]-bb[2])*1.1;}
function chairLabels(){var near=CAM.dist<40,nearL=near||centreFramed();Object.keys(CHC).forEach(function(k){var D=CHC[k],b=D.b();if(!b||!b.lab||!b.decor)return;if(!bOpen(HB[CHT[k]],.5)||!HST[CHT[k]].has){b.lab.classList.remove("on");b.say.classList.remove("on");return;}var o=D.o(),sel=chairSel(k);
  chairTop(b,CHV);CHV.y+=D.lo||.42;CHV.project(cam);var vis=CHV.z<1,x=(CHV.x+1)/2*innerWidth,y=(1-CHV.y)/2*innerHeight;
  var showN=vis&&(sel||HOVERC===k||KEYS.alt||nearL);b.lab.classList.toggle("on",showN);b.lab.classList.toggle("sel",sel);
  if(showN){var nt='<i></i>'+D.name+' <small>· '+(D.tag?D.tag+" · ":"")+SWORD[o.state]+'</small>';if(b.lab._t!==nt){b.lab.innerHTML=nt;b.lab._t=nt;}b.lab.style.left=x+"px";b.lab.style.top=y+"px";}
  var sy="";
  /* what it says: its work while working, else what waits for you from it (the Needs you queue) */
  var src=k==="lead"?"planner":k,nw=NEEDS.filter(function(q){return q.source===src;}).length,cr=k==="sentinel"?SUST.findings.filter(function(f){return f.severity==="critical";}).length:0;
  sy=o.state==="working"&&near?esc(o.doing):cr?'<b style="color:var(--bad)">'+cr+' critical</b> finding'+(cr===1?"":"s")+' open':nw&&near?'<b style="color:'+D.col+'">'+nw+(k==="lead"?" proposal":k==="mechanic"?" remed"+(nw===1?"y":"ie"):" finding")+(nw===1?"":"s")+'</b> wait'+(nw===1?"s":"")+' for you':"";
  if(o.state==="silent")sy='<b style="color:var(--bad)">no signal</b>';
  var showS=vis&&!!sy;b.say.classList.toggle("on",showS);if(showS){if(b.say._t!==sy){b.say.innerHTML=sy;b.say._t=sy;}b.say.style.left=x+"px";b.say.style.top=(y-(showN?22:0))+"px";}});}
/* the portrait: the crew's live miniature, framed on the chair droid's head */
function chairPD(){var k=chairKey();if(!k||!HST[CHT[k]].has)return null;var D=CHC[k],b=D.b();if(!b||!b.root)return null;
  return {root:b.root,ck:k,keep:k==="sentinel"?.9:.6,geo:function(t,ux,uz,C,L){chairTop(b,CHV);var h=Math.max(.8,CHV.y-t.y),q=D.pc;L.set(CHV.x,t.y+h*q[2],CHV.z);C.set(L.x+ux*q[0],t.y+h*q[1]+q[3],L.z+uz*q[0]);}};}
function selChair(k,ease){if(k==="lead")select("lead");else select("chair",k);
  var b=CHC[k].b();if(ease&&b&&b.root){var v=new THREE.Vector3();b.root.getWorldPosition(v);CAM.goal=v;CAM.follow=null;CAM.dist=Math.min(CAM.dist,26);}}
function ldGo(x,z,rot,mode){LD.path=bridgePath([LD.root.position.x,LD.root.position.z],[x,z]);LD.goalRot=rot;LD.mode=mode;LD.arrived=false;}
/* what the planner does: working at its chart bench, idle around the bridge, offline asleep at attention in its pod */
function ldPlan(){var st=LEAD.state;
  if(st==="silent"){if(LD.mode!=="dead"){LD.path=[];LD.mode="dead";LD.deadT=0;}return;}
  if(LD.mode==="dead"){cigHome();LD.mode=null;}
  if(st==="working"){var w=BRIDGE.workMark;if(LD.mode!=="work")ldGo(w[0],w[1],w[2],"work");}
  else if(st==="asleep"){var p=BRIDGE.podMark;if(LD.mode!=="sleep")ldGo(p[0],p[1],p[2],"sleep");}
  else if(LD.mode!=="spot"||LD.arrived&&LD.wait<=0){var sp=BRIDGE.spots[Math.floor(Math.random()*BRIDGE.spots.length)];ldGo(sp[1],sp[2],sp[3],"spot");LD.wait=sp[5][0]+Math.random()*(sp[5][1]-sp[5][0]);}}
/* the cigar as a loose rigid body: 0.14 m long on its local +y, radius 1.2 cm; the bridge deck is at y .2 */
var _ca=new THREE.Vector3(),_cq=new THREE.Quaternion(),_ch=new THREE.Vector3(),_cc=new THREE.Vector3();
function cigDrop(){if(!LD.cig||LD.cigFree)return;scene.attach(LD.cig);LD.cigFree=true;LD.cigRest=false;LD.cout=1;
  var f=new THREE.Vector3(Math.sin(LD.root.rotation.y),0,Math.cos(LD.root.rotation.y));LD.cv.set(f.x*.5+(Math.random()-.5)*.2,.6,f.z*.5+(Math.random()-.5)*.2);LD.cw.set(6+Math.random()*4,Math.random()*3,3+Math.random()*3);}
function cigHome(){if(!LD.cig||!LD.cigFree)return;LD.cigP.add(LD.cig);LD.cig.position.copy(LD.cigPos);LD.cig.quaternion.copy(LD.cigQ);LD.cigFree=false;LD.cout=1;}
function cigStep(dt){if(!LD.cigFree)return;var n=LD.cig,L=.07,r=.012,fy=.2;LD.cout=Math.max(0,LD.cout-dt/4);if(LD.cigRest)return;
  LD.cv.y-=9.8*dt;n.position.addScaledVector(LD.cv,dt);var wl=LD.cw.length();if(wl>1e-4){_cq.setFromAxisAngle(_cc.copy(LD.cw).divideScalar(wl),wl*dt);n.quaternion.premultiply(_cq);}
  _ca.set(0,1,0).applyQuaternion(n.quaternion);var low=n.position.y-Math.abs(_ca.y)*L-r-fy;
  if(low<0){n.position.y-=low;if(LD.cv.y<0)LD.cv.y*=-.28;LD.cv.x*=.82;LD.cv.z*=.82;LD.cw.multiplyScalar(.7);
    _ch.set(_ca.x,0,_ca.z);if(_ch.lengthSq()<1e-6)_ch.set(1,0,0);_ch.normalize();var ang=_ca.angleTo(_ch);
    if(ang>1e-3){_cc.crossVectors(_ca,_ch).normalize();_cq.setFromAxisAngle(_cc,Math.min(ang,ang*dt*8));n.quaternion.premultiply(_cq);}
    if(Math.abs(LD.cv.y)<.05&&LD.cv.length()<.05&&ang<.02){LD.cigRest=true;LD.cv.set(0,0,0);LD.cw.set(0,0,0);n.position.y=fy+r;}}}
function leadTick(dt){
  if(!BRIDGE.inited){BRIDGE.inited=1;if(!location.hash&&CAM.dist===190&&!CAM.goal)homeView(true);}
  if(BRIDGE.sweep)BRIDGE.sweep.rotation.y-=dt*.9;
  if(BRIDGE.trim)BRIDGE.trim.emissiveIntensity=(.8+(HOVERB&&HOVERB===HB.planner?.5+.25*Math.sin(acc*4):0))*(LEAD.state==="asleep"?.45:1);
  chTick(dt);chairTick(dt);
  if(!LD)return;LD.t+=dt;ldPlan();LD.ring.visible=SEL.kind==="lead";if(LD.lab)LD.lab.classList.toggle("sel",SEL.kind==="lead");
  var p=LD.root.position;LD.run=LD.mode==="work"&&LD.path.length>0;
  if(LD.path.length){var q=LD.path[0],dx=q[0]-p.x,dz=q[1]-p.z,d=Math.hypot(dx,dz),v=(LD.run?(LD.actions.Run?2.68:1.15*2.2):1.15)*dt;
    if(d<=v){p.x=q[0];p.z=q[1];LD.path.shift();}else{p.x+=dx/d*v;p.z+=dz/d*v;var tr=Math.atan2(dx,dz),dr=Math.atan2(Math.sin(tr-LD.root.rotation.y),Math.cos(tr-LD.root.rotation.y));LD.root.rotation.y+=dr*Math.min(1,dt*7);}
    ldClip(LD.run&&LD.actions.Run?"Run":"Walk");}
  else{if(!LD.arrived){LD.arrived=true;}var dr=Math.atan2(Math.sin(LD.goalRot-LD.root.rotation.y),Math.cos(LD.goalRot-LD.root.rotation.y));LD.root.rotation.y+=dr*Math.min(1,dt*5);
    ldClip(LD.mode==="dead"?"Death":LD.mode==="work"?"Working":LD.mode==="sleep"?"Sleep":"Idle");if(LD.mode==="dead"){LD.deadT+=dt;if(LD.deadT>1.1)cigDrop();}if(LD.mode==="spot")LD.wait-=dt;}
  var lf=LD.run&&!LD.actions.Run;if(LD.root.rotation.order!=="YXZ")LD.root.rotation.order="YXZ";LD.lean=(LD.lean||0)+((lf?.12:0)-(LD.lean||0))*Math.min(1,dt*6);LD.root.rotation.x=LD.lean;LD.mixer.timeScale=lf?1.9:1;var lmt=mixDt(LD.root,LD,dt);if(lmt)LD.mixer.update(lmt);cigStep(dt);
  /* asleep: the crest dies and the optics go dark */
  var tk=LD.mode==="sleep"&&!LD.path.length?.04:LEAD.state==="working"?1.5+.3*Math.sin(LD.t*3):1;LD.emk+=(tk-LD.emk)*Math.min(1,dt*2);LD.em.forEach(function(e){e[0].emissiveIntensity=e[1]*LD.emk;});
  smokeTick(dt);
  var on=LEAD.state==="working"&&!LD.path.length,lv=on?1:LEAD.state==="asleep"?.3:.5,pp=on?.5+.5*Math.sin(LD.t*3.2):.5;LD.halo.material.opacity=lv*(.55+.35*pp);}
function leadLabels(){bldLabels();chairLabels();}
/* cigar smoke: soft sprites from the CigarTip node, rising and spreading; a bigger puff now and then; a thin thread while it sleeps */
var SMOKE=[],SMOKETX=null,SMV=new THREE.Vector3();
function smokeTex(){if(SMOKETX)return SMOKETX;var c=document.createElement("canvas");c.width=c.height=64;var g=c.getContext("2d"),gr=g.createRadialGradient(32,32,2,32,32,31);
  gr.addColorStop(0,"rgba(255,255,255,.9)");gr.addColorStop(.45,"rgba(255,255,255,.35)");gr.addColorStop(1,"rgba(255,255,255,0)");g.fillStyle=gr;g.fillRect(0,0,64,64);SMOKETX=new THREE.CanvasTexture(c);return SMOKETX;}
function smokeEmit(k){var s=null;for(var i=0;i<SMOKE.length;i++)if(!SMOKE[i].alive){s=SMOKE[i];break;}
  if(!s){if(SMOKE.length>=70)return;s=new THREE.Sprite(new THREE.SpriteMaterial({map:smokeTex(),color:0xc4c8d0,transparent:true,depthWrite:false,opacity:0}));s.renderOrder=3;scene.add(s);SMOKE.push(s);}
  LD.tip.getWorldPosition(s.position);s.alive=true;s.age=0;s.seed=Math.random()*6;s.life=2.6+Math.random()*1.6;s.k=k;s.s0=.1*k;
  s.v=new THREE.Vector3((Math.random()-.5)*.08*k,.28+Math.random()*.12,(Math.random()-.5)*.08*k);s.visible=true;}
function smokeTick(dt){if(!LD||!LD.tip){return;}var asleep=LD.mode==="sleep"&&!LD.path.length,dead=LD.mode==="dead";
  LD.puff=(LD.puff==null?3:LD.puff)-dt;LD.drag=Math.max(0,(LD.drag||0)-dt);
  if(LD.puff<=0&&!asleep&&!dead){LD.puff=7+Math.random()*7;LD.drag=1.2;}
  /* a drag: the ember brightens, then the puff comes out */
  if(LD.drag>0&&LD.drag<.5&&!LD.puffed){LD.puffed=true;for(var i=0;i<12;i++)smokeEmit(1.7);}if(LD.drag<=0)LD.puffed=false;
  LD.sacc=(LD.sacc||0)+dt*(asleep?0:dead?(LD.cigFree?2*LD.cout:0):4.5);while(LD.sacc>1){LD.sacc--;smokeEmit(1);}
  var fl=(asleep?.35:.85)+.18*Math.sin(acc*11)+.1*Math.sin(acc*23.7)+(LD.drag>.5?1.4:0);LD.ek=(LD.ek==null?1:LD.ek)+((asleep?0:1)-(LD.ek==null?1:LD.ek))*Math.min(1,dt*1.5);var ek2=LD.ek*(dead&&LD.cigFree?LD.cout:1);LD.ember.forEach(function(e){e[0].emissiveIntensity=e[1]*Math.max(.15,fl)*2*ek2;});
  var SO=bOpen(HB.planner,.3);SMOKE.forEach(function(s){if(!s.alive)return;s.visible=SO;s.age+=dt;if(s.age>=s.life){s.alive=false;s.visible=false;return;}var t=s.age/s.life;
    s.v.x+=Math.sin(acc*.7+s.seed)*.02*dt;s.position.addScaledVector(s.v,dt);s.v.y*=1-.35*dt;s.v.x+=.05*dt;
    var sz=s.s0+t*.8*s.k;s.scale.set(sz,sz,1);s.material.opacity=Math.min(1,s.age*5)*(1-t)*(s.k>1?.6:.45);});}
function openLead(){if(HB.planner&&HB.planner.placed)openBld(HB.planner);else toast("Place the Planner HQ first: World › Builder","warn");}
