# stage 21: the artifact platform. The world is kept per person through the `db` capability (data/users/<id>/world),
# localStorage stays as a fast local copy; Export goes through the `downloads` capability. Both degrade to the old
# behaviour when the page runs outside the artifact viewer (claude.use missing or resolving null).
s = open("index.html").read()
def R(a, b, n=1):
    global s
    c = s.count(a)
    assert c == n, (c, a[:90])
    s = s.replace(a, b)

R('function wSave(){var j=JSON.stringify(wData());WMEM=j;try{localStorage.setItem(WKEY,j);}catch(e){}}',
  r'''var WDB=null,WUID=null,WDBT=0,WDBJ=null;
function wSave(){var j=JSON.stringify(wData());WMEM=j;try{localStorage.setItem(WKEY,j);}catch(e){}
  if(WDB&&WUID&&j!==WDBJ){clearTimeout(WDBT);WDBT=setTimeout(function(){var jj=WMEM;WDB.doc("data/users/"+WUID+"/world").set({json:jj,at:Date.now()}).then(function(){WDBJ=jj;}).catch(function(e){console.warn("world save",e);});},1500);}}
function wPlatform(){if(!window.claude||typeof window.claude.use!=="function")return;
  Promise.all([window.claude.use("db"),window.claude.use("user")]).then(function(r){var db=r[0],us=r[1];if(!db||!us)return;
    return Promise.resolve(us.id()).then(function(id){if(!id)return;WDB=db;WUID=id;
      
      return db.doc("data/users/"+id+"/world").get().then(function(d){var v=d&&(typeof d.data==="function"?d.data():d.data||d);
        var j=v&&v.json;if(!j){wSave();return;}WDBJ=j;if(j===WMEM)return;var o=null;try{o=JSON.parse(j);}catch(e){return;}
        if(!wCheck(o)&&!(new URLSearchParams(location.search).get("world"))){wLoad(o,true);wStart(false);}});});}).catch(function(e){console.warn("platform",e);});}''')
R('function wExport(){var j=JSON.stringify(wData(),null,2),a=document.createElement("a");',
  r'''var WDL=null;if(window.claude&&typeof window.claude.use==="function")window.claude.use("downloads").then(function(d){WDL=d;}).catch(function(){});
function wExport(){var j=JSON.stringify(wData(),null,2);if(WDL){WDL.save({filename:"fleet-world.json",data:j}).then(function(){toast("World exported");}).catch(function(){toast("Export cancelled","bad");});return;}
  var a=document.createElement("a");''')
R('worldBoot();\nlog(ZONES[0],"claude-builder","claimed crew#931");', 'worldBoot();wPlatform();\nlog(ZONES[0],"claude-builder","claimed crew#931");')
R('<title>Fleet World</title>', '<title>Fleet World</title>\n<link rel="artifact-thumbnail" href="thumb.jpg">')
open("index.html", "w").write(s)
print("stage21 ok")
