const { chromium } = require('playwright');
(async()=>{const b=await chromium.launch({args:['--use-angle=swiftshader','--enable-unsafe-swiftshader','--no-sandbox']});const p=await b.newPage({viewport:{width:1200,height:800}});
await p.goto('http://127.0.0.1:8775/index.html#'+process.argv[3]);await p.waitForTimeout(15000);await p.evaluate(()=>window.__OPEN(1));await p.waitForTimeout(2000);
await (await p.$('#stage')).screenshot({path:process.argv[2],timeout:120000});await b.close();})();
