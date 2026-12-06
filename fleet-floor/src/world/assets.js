/* assets.js: every model and texture under world/assets/, fetched once at startup with a byte count for the
   loader, kept in memory, and stored in Cache Storage under "fleetworld-<ver>" for the next visit. <ver> is a hash
   of the manifest build.sh writes into the page (WORLD_MANIFEST: [path, bytes] per file), so a new asset set is a
   new cache and the old ones are deleted. GLTFLoader's own requests for those files are answered from memory. */
var ASSET={ver:WORLD_MANIFEST.ver,files:WORLD_MANIFEST.files,total:WORLD_MANIFEST.files.reduce(function(a,f){return a+f[1];},0)||1,got:0,hits:0,mem:{},done:false,t0:performance.now(),what:""};
var FETCH0=window.fetch.bind(window);
function assetUrl(u){try{return new URL(u,location.href).href;}catch(e){return String(u);}}
function assetGet(f){var u=assetUrl(f[0]);if(ASSET.mem[u])return ASSET.mem[u];
  ASSET.mem[u]=(async function(){var r=null,cache=null,hit=false;
    try{if(window.caches&&ASSET.cache!==false){cache=await (ASSET.cp||(ASSET.cp=caches.open("fleetworld-"+ASSET.ver).catch(function(){return null;})));}}catch(e){cache=null;}
    try{if(cache){r=await cache.match(u);if(r)hit=true;}}catch(e){r=null;}
    if(!r){r=await FETCH0(u);if(!r.ok)throw new Error(f[0]+" "+r.status);if(cache){try{await cache.put(u,r.clone());}catch(e){}}}
    if(hit)ASSET.hits++;ASSET.what=f[0].split("/").pop()+(hit?" · from cache":"");
    var n=0,parts=[];if(r.body&&r.body.getReader){var rd=r.body.getReader();for(;;){var c=await rd.read();if(c.done)break;parts.push(c.value);n+=c.value.length;ASSET.got+=c.value.length;}}
    else{var b=new Uint8Array(await r.arrayBuffer());parts.push(b);n=b.length;ASSET.got+=n;}
    var out=new Uint8Array(n),o=0;parts.forEach(function(p){out.set(p,o);o+=p.length;});return {buf:out.buffer,type:r.headers.get("content-type")||""};})();
  return ASSET.mem[u];}
window.fetch=function(input,init){var u=assetUrl(typeof input==="string"?input:input&&input.url);if(ASSET.mem[u])return ASSET.mem[u].then(function(a){return new Response(a.buf.slice(0),{status:200,headers:{"content-type":a.type}});});return FETCH0(input,init);};
/* old caches go */
try{if(window.caches)caches.keys().then(function(ks){ks.forEach(function(k){if(k.indexOf("fleetworld-")===0&&k!=="fleetworld-"+ASSET.ver)caches.delete(k);});}).catch(function(){});}catch(e){}
ASSET.all=Promise.all(ASSET.files.map(function(f){return assetGet(f).catch(function(e){console.warn("asset",f[0],e);ASSET.failed=(ASSET.failed||0)+1;});})).then(function(){ASSET.done=true;ASSET.ms=Math.round(performance.now()-ASSET.t0);});
