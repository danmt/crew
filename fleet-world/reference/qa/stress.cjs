const { chromium } = require('playwright');
(async()=>{const [port,out,secs]=[process.argv[2],process.argv[3],+process.argv[4]||600];
const b=await chromium.launch({args:['--use-angle=swiftshader','--enable-unsafe-swiftshader','--no-sandbox']});const p=await b.newPage({viewport:{width:1600,height:1000}});
p.on('pageerror',e=>console.log('PAGEERR',e.message));
await p.goto(`http://127.0.0.1:${port}/test.html?sub=200&dt=.033&stress=1#room-1`);
const t0=Date.now();let last='';
while(Date.now()-t0<secs*1000){await p.waitForTimeout(20000);last=await p.evaluate(()=>{const e=document.getElementById('dbg');return e?e.textContent:'(no dbg)';});console.log('---',Math.round((Date.now()-t0)/1000)+'s\n'+last);const m=last.match(/sim (\d+)s/);if(m&&+m[1]>=240)break;}
await p.screenshot({path:out,timeout:180000});await b.close();})();
