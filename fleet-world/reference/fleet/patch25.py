# stage 25: a wider demo, the dead portrait, the triage portrait, and the building-animation snippet.
s = open("index.html").read()
def R(a, b, n=1):
    global s
    c = s.count(a)
    assert c == n, (c, a[:90])
    s = s.replace(a, b)
R('pre:function(){', 'boxes:function(){return JSON.stringify(BLDS.filter(function(B){return B.placed;}).map(function(B){return [B.Z?B.Z.id:B.t].concat(bBox(B).map(function(x){return +x.toFixed(1);})).concat((function(){var b=new THREE.Box3().setFromObject(B.ext||B.root);return [b.min.x,b.max.x,b.min.z,b.max.z].map(function(x){return +x.toFixed(1);});})());}));},pre:function(){')

# 1. the demo: a clear 12-14 m between every pair of buildings (measured on the models, not the footprints);
#    the crew rows sit further apart in depth, since a tall building hides the street behind it in the oblique view
R('{type:"planner",x:0,z:30,rot:0},{type:"sentinel",x:-30,z:30,rot:0},{type:"mechanic",x:30,z:30,rot:0},\n  {type:"crew",zone:"crew",x:-26,z:-5,rot:0},{type:"crew",zone:"box",x:26,z:-5,rot:0},{type:"crew",zone:"site",x:-26,z:-48,rot:0},{type:"crew",zone:"ceremony",x:26,z:-48,rot:0}',
  '{type:"planner",x:0,z:32,rot:0},{type:"sentinel",x:-33,z:32,rot:0},{type:"mechanic",x:34,z:32,rot:0},\n  {type:"crew",zone:"crew",x:-26,z:-8,rot:0},{type:"crew",zone:"box",x:26,z:-8,rot:0},{type:"crew",zone:"site",x:-26,z:-57,rot:0},{type:"crew",zone:"ceremony",x:26,z:-57,rot:0}')
R('fx.scaf.visible=so>0;', 'fx.scaf.visible=so>.001;')
# 6. the fade runs on the wall clock (0.2 s out, 0.3 s in), so it lasts the same at any frame rate; the time in starts
#    on the first frame after the cut, so the cut frame itself never eats the fade
R('if(LOCK.ph===0&&want!==LOCK.B){LOCK.ph=1;LOCK.t=0;', 'if(LOCK.ph===0&&want!==LOCK.B){LOCK.ph=1;LOCK.t=0;LOCK.w0=window.__FCLK!=null?window.__FCLK:performance.now();')
R('  var op=0;if(LOCK.ph===1){LOCK.t+=dt;op=Math.min(1,LOCK.t/.2);if(LOCK.t>=.2){lockApply(LOCK.to);LOCK.ph=2;LOCK.t=0;op=1;}}',
  '  var op=0,now=window.__FCLK!=null?window.__FCLK:performance.now();if(LOCK.ph===1){LOCK.t=(now-LOCK.w0)/1000;op=Math.min(1,LOCK.t/.2);if(LOCK.t>=.2){lockApply(LOCK.to);LOCK.ph=2;LOCK.t=0;LOCK.w0=0;op=1;}}')
R('  else if(LOCK.ph===2){LOCK.t+=Math.min(dt,.05);op=1-Math.min(1,LOCK.t/.3);if(LOCK.t>=.3)LOCK.ph=0;}',
  '  else if(LOCK.ph===2){if(!LOCK.w0)LOCK.w0=now;LOCK.t=(now-LOCK.w0)/1000;op=1-Math.min(1,LOCK.t/.3);if(LOCK.t>=.3)LOCK.ph=0;}')
# 4. host training saves its progress every 2 s (like construction), so a reload resumes it where it was
R('    if(h.q){h.q.left-=dt;if(h.q.left<=0){', '    if(h.q){h.q.left-=dt;h.q.sv=(h.q.sv||0)+dt;if(h.q.sv>2&&h.q.left>0){h.q.sv=0;wSave();}if(h.q.left<=0){')
# 2. a droid already dead when selected: keep rendering until it has been on screen a moment (its building open, the
#    death clip at its end pose), then freeze that frame; the camera looks down a little at a body on the floor
R('  if(still&&!fresh&&P.frozen)return false;P.frozen=still;return true;}',
  '  if(!still||fresh)P.fz=0;else if(pVis(root))P.fz=(P.fz||0)+dt;\n  if(still&&P.fz>1.2&&P.frozen)return false;P.frozen=still&&P.fz>1.2;return true;}\nfunction pVis(o){for(;o;o=o.parent)if(!o.visible)return false;return true;}')
R('var hu=0;if(P.hd){P.hd.getWorldPosition(PL);if(P.hp){P.hp.getWorldPosition(PC);hu=Math.max(.25,PL.distanceTo(PC));}else hu=.5;f={ly:0,fw:0,d:2.1*hu,cy:.12*hu,fov:28};PL.y+=.14*hu;}',
  'var hu=0;if(P.hd){P.hd.getWorldPosition(PL);if(P.hp){P.hp.getWorldPosition(PC);hu=Math.max(.25,Math.min(1.2,PL.distanceTo(PC)));}else hu=.5;if(st==="silent")hu=P.hu||hu;else P.hu=hu;f={ly:0,fw:0,d:2.1*hu,cy:(st==="silent"?1.1:.12)*hu,fov:28};PL.y+=.14*hu;}')
# 3. the triage droid is dark-skinned: more key, fill and sky on it
R('portraitCam.position.copy(PC);portraitCam.lookAt(PL);pLights(PC,PL,col);', 'portraitCam.position.copy(PC);portraitCam.lookAt(PL);pLights(PC,PL,col,PLG[role]||1);')
R('function pLights(C,L,col){', 'var PLG={triage:1.9,reviewer:1.1};\nfunction pLights(C,L,col,g){g=g||1;')
R('PLR.target.position.copy(L);', 'PLR.target.position.copy(L);PLK.intensity=2.4*g;PLF.intensity=.9*g;PLA.intensity=.75*g;PLR.intensity=1.6*Math.sqrt(g);')
open("index.html", "w").write(s)

# 7. the building animations as a standalone snippet for the Building Gallery, cut from the page so the two never drift
a = s.index("/* ================= BUILDING ANIMATIONS")
b = s.index("/* ================= end of the building animations ================= */")
blk = s[a:b]
helpers = []
import re
for nm in ("polyBox", "polyOff", "shapeOf", "pinPoly"):
    m = re.search(r"\nfunction " + nm + r"\(.*?\n(?=function |/\*|var )", s, re.S)
    helpers.append(m.group(0).strip("\n"))
open("bldanim.js", "w").write(r"""/* bldanim.js: the Fleet World building animations, standalone (generated from fleet/index.html by patch25.py; do not edit).
   Construction, demolition and open as pure, deterministic functions of t01 in [0,1]: the same t01 always gives the same
   frame, so they scrub, loop and run backwards. No world state; the only dependency is the THREE you pass in (r146 tested).

   parts: an array, one entry per named exterior node, as made by BldAnim.parts(THREE, group):
     [{ n: "Base" | "FacadeLower" | "FacadeUpper" | "Upper" | "Roof",   the node name in the exterior model
        o: THREE.Object3D,                                              the node itself
        y: number,                                                      its rest position.y
        s: THREE.Vector3,                                               its rest scale (the nodes may carry a non-unit scale)
        mats: [THREE.Material] }]                                       every material under it (faded via opacity)
   group: the exterior root that holds those nodes; its other children are props (signs, lamps) shown or hidden.
   fx: optional effects (slab, scaffold with blinking lamps, dust; rubble and dust) from BldAnim.fxBuild / fxDemolish:
       footprint fp = [[x,z],...] in the group's own frame, height h in metres, an integer seed, the clip length in seconds.
       Add fx.g to the same parent as group; dispose with BldAnim.fxDispose(THREE, fx).

   API (every call takes THREE first):
     BldAnim.parts(THREE, group)                      -> parts
     BldAnim.build(THREE, group, parts, t01, fx?)     construction: slab, scaffold, bottom-up walls, roof drops in, dust
     BldAnim.demolish(THREE, group, parts, t01, fx?)  roof caves in, walls sink, dust, rubble fades, outline last
     BldAnim.open(THREE, group, parts, t01)           roof lifts 6 m, upper floor 3 m, upper facade fades (the click-open)
     BldAnim.reset(THREE, group, parts)               back to the built, closed rest state
     BldAnim.fxBuild(THREE, fp, h, seed, dur)  /  BldAnim.fxDemolish(THREE, fp, h, seed, dur)  /  BldAnim.fxDispose(THREE, fx)
   The plain names bldAnimBuild(THREE, group, parts, t01, fx), bldAnimDemolish(...), bldAnimOpen(THREE, group, parts, t01)
   are exported too. Works as a classic <script> (window.BldAnim) or as a CommonJS module. */
(function(root){
var KITS=[];
function kit(THREE){for(var i=0;i<KITS.length;i++)if(KITS[i].T===THREE)return KITS[i].k;var k=make(THREE);KITS.push({T:THREE,k:k});return k;}
function make(THREE){
/* footprint helpers */
""" + "\n".join(helpers) + "\n" + blk + r"""return {parts:bldParts,build:bldAnimBuild,demolish:bldAnimDemolish,open:bldAnimOpen,reset:bldAnimReset,fxBuild:bldFxBuild,fxDemolish:bldFxDemolish,fxDispose:bldFxDispose};
}
var api={
  parts:function(T,g){return kit(T).parts(g);},
  build:function(T,g,p,t,fx){kit(T).build(g,p,t,fx);},
  demolish:function(T,g,p,t,fx){kit(T).demolish(g,p,t,fx);},
  open:function(T,g,p,t){kit(T).open(p,t);},
  reset:function(T,g,p){kit(T).reset(g,p);},
  fxBuild:function(T,fp,h,seed,dur){return kit(T).fxBuild(fp,h,seed,dur);},
  fxDemolish:function(T,fp,h,seed,dur){return kit(T).fxDemolish(fp,h,seed,dur);},
  fxDispose:function(T,fx){kit(T).fxDispose(fx);}
};
api.bldAnimBuild=api.build;api.bldAnimDemolish=api.demolish;api.bldAnimOpen=api.open;
if(typeof module!=="undefined"&&module.exports)module.exports=api;else{root.BldAnim=api;root.bldAnimBuild=api.build;root.bldAnimDemolish=api.demolish;root.bldAnimOpen=api.open;}
})(typeof window!=="undefined"?window:this);
""")
print("stage25 ok")
