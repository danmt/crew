/* fleet-floor/test/phone.js — the phone app (#932), driven for real.
 *
 *   node phone.js <base-url> <user> <pass>
 *
 * Run by test/run.sh beside the world walk, against its collector. The phone
 * app is app.js's HUD in phone mode at /phone/: every fleet on the host, then
 * a fleet's members, then one member's console. A desktop page opened on a
 * phone goes there by itself. Prints `walk: N ok, M failed` last; the caller
 * holds N to its recorded count.
 */
const W = require('./worldpage');

const [, , BASE0, USER, PASS] = process.argv;
const BASE = BASE0.replace(/\/$/, '');
let pass = 0; const fails = [];
const ok = (name, cond, detail = '') => {
  if (cond) { pass++; console.log(`  ok   ${name}`); }
  else { fails.push(name); console.log(`  FAIL ${name}${detail ? '  — ' + String(detail).slice(0, 200) : ''}`); }
};

(async () => {
  const browser = await W.launch();
  const ctx = await browser.newContext({
    httpCredentials: { username: USER, password: PASS },
    viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true,
    userAgent: 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148',
  });
  const errors = [];
  const p = await ctx.newPage();
  p.on('pageerror', (e) => errors.push(e.message));

  const want = (await (await ctx.request.get(BASE + '/api/fleets')).json()).fleets.map((f) => f.id).sort();
  await p.goto(BASE + '/phone/', { waitUntil: 'domcontentloaded', timeout: 120000 });
  const listed = await W.until(p, (n) => document.querySelectorAll('#phone a.prow[data-fleet]').length === n
    && document.querySelector('#phone .demo-badge.live'), want.length, 60000);
  const ids = await p.$$eval('#phone a.prow[data-fleet]', (a) => a.map((x) => x.dataset.fleet).sort());
  ok('phone: every fleet on the host, live', listed && ids.join(' ') === want.join(' '), ids.join(' ') + ' vs ' + want.join(' '));

  const fid = want.includes('default') ? 'default' : want[0];
  await p.tap(`#phone a.prow[data-fleet="${fid}"]`);
  const floor = await W.until(p, () => document.getElementById('phone').dataset.view === 'floor'
    && document.querySelectorAll('#phone button.prow[data-i]').length > 0, null, 60000);
  ok('phone: a fleet opens as its own page, its members listed', floor && new URL(p.url()).searchParams.get('f') === fid, p.url());

  const box = await p.$eval('#phone button.prow[data-i] b', (b) => b.textContent.trim()).catch(() => '');
  await p.tap('#phone button.prow[data-i]');
  const member = await W.until(p, (b) => document.getElementById('phone').dataset.box === b, box, 30000);
  ok('phone: a member opens its console', member && !!box, box + ' ' + await p.$eval('#phone', (e) => e.dataset.view + '/' + e.dataset.box));

  await p.tap('#phone [data-ph="back"]');
  ok('phone: back returns to the fleet', await W.until(p, () => document.getElementById('phone').dataset.view === 'floor', null, 15000));

  const d = await ctx.newPage();
  d.on('pageerror', (e) => errors.push('desktop: ' + e.message));
  await d.goto(BASE + '/', { waitUntil: 'domcontentloaded', timeout: 120000 });
  ok('phone: the desktop page on a phone goes to /phone/', await W.until(d, () => location.pathname === '/phone/', null, 30000), d.url());

  ok('phone: no page error', errors.length === 0, errors.join(' | '));
  await browser.close();
  console.log(`walk: ${pass} ok, ${fails.length} failed`);
  process.exit(fails.length ? 1 : 0);
})().catch((e) => { console.log('  FAIL walk crashed — ' + e.message); console.log(`walk: ${pass} ok, ${fails.length + 1} failed`); process.exit(1); });
