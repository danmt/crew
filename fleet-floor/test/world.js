/* fleet-floor/test/world.js — walk Fleet World (#932) on a live collector and
 * assert what it renders and what it sends.
 *
 *   node world.js <world-url> <user> <pass>       # http://127.0.0.1:<port>/
 *
 * The collector is the stub fleet's, with a fresh data dir: an empty layout,
 * one project fleet ("default") of more members than a room seats, no chairs.
 * The walk builds the world the way an operator does (Build your own, the
 * Planner HQ by hand, Arrange for the rest), opens the crew building, selects
 * a member, and walks back out; then it opens the demo sandbox and proves
 * nothing it does reaches the collector. Screenshots go to $SHOT_DIR when set.
 *
 * Software GL draws a frame in a few hundred milliseconds, so every wait is a
 * poll on the page's own state (FLEETWORLD.stats()), never a fixed sleep that
 * happens to be long enough on one machine. */
const { chromium } = require('playwright-core');
const path = require('path');

const CHROME = process.env.PW_CHROME
  || process.env.HOME + '/.cache/ms-playwright/chromium-1234/chrome-linux64/chrome';
const [, , URL_ARG, USER, PASS] = process.argv;
const SHOTS = process.env.SHOT_DIR || '';
const ORIGIN = new URL(URL_ARG).origin;

let failed = 0, passed = 0;
const ok = (name, cond, detail = '') => {
  console.log(`  ${cond ? 'ok  ' : 'FAIL'} ${name}${!cond && detail ? '  — ' + String(detail).slice(0, 220) : ''}`);
  if (cond) passed++; else failed++;
};

(async () => {
  const browser = await chromium.launch({
    executablePath: CHROME,
    args: ['--no-sandbox', '--disable-dev-shm-usage', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'],
  });
  const ctx = await browser.newContext({ viewport: { width: 1600, height: 1000 }, httpCredentials: { username: USER, password: PASS } });
  const page = await ctx.newPage();
  const pageErrors = [], consoleErrors = [], foreign = [], writes = [];
  page.on('pageerror', (e) => pageErrors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error' && !/status of 4\d\d/.test(m.text())) consoleErrors.push(m.text()); });
  page.on('request', (r) => {
    const u = r.url();
    if (!u.startsWith(ORIGIN) && !u.startsWith('data:') && !u.startsWith('blob:')) foreign.push(u);
    if (r.method() !== 'GET' && r.method() !== 'HEAD') writes.push(r.method() + ' ' + u.slice(ORIGIN.length) + ' ' + (r.postData() || ''));
  });
  const shot = async (n) => { if (SHOTS) await page.screenshot({ path: path.join(SHOTS, 'world-' + n + '.png') }).catch(() => {}); };
  const S = () => page.evaluate(() => FLEETWORLD.stats());
  const until = async (fn, arg, ms = 120000) => {
    try { await page.waitForFunction(fn, arg, { timeout: ms, polling: 500 }); return true; } catch (e) { return false; }
  };
  const api = (p, o) => page.evaluate(([p2, o2]) => fetch(p2, o2).then(async (r) => ({ status: r.status, body: await r.json().catch(() => null) })), [p, o || {}]);

  /* ---- the page and its door ---- */
  const resp = await page.goto(URL_ARG, { waitUntil: 'domcontentloaded', timeout: 120000 });
  const csp = resp.headers()['content-security-policy'] || '';
  ok('world: / answers 200 under a Content-Security-Policy', resp.status() === 200 && /default-src 'self'/.test(csp), resp.status() + ' ' + csp);
  ok('world: loads, warms up and lifts the loader', await until(() => window.FLEETWORLD && FLEETWORLD.stats && FLEETWORLD.stats().loaded, null, 240000));
  let s = await S();
  ok('world: every asset in the manifest arrived', s.assetsFailed === 0, 'failed ' + s.assetsFailed);
  ok('world: an empty layout opens the start screen', s.start && s.placed === 0, JSON.stringify(s));
  await shot('start');

  /* ---- build: the Planner HQ by hand ---- */
  await page.click('#wsown');
  ok('world: Build your own opens the builder', await until(() => FLEETWORLD.stats().wb, null, 10000));
  await page.click('[data-wbc="place:planner"]');
  await page.mouse.move(800, 450, { steps: 4 });
  await page.waitForTimeout(1500);
  await page.mouse.click(800, 450);
  ok('world: the Planner HQ goes up', await until(() => FLEETWORLD.stats().placed === 1, null, 15000));
  await shot('construct');
  ok('world: the placement is written to the host\'s layout', await until(() => fetch('/api/world').then((r) => r.json()).then((a) => a.world.buildings.some((b) => b.type === 'planner')), null, 20000));
  const put = writes.find((w) => w.startsWith('PUT /api/world '));
  ok('world: the layout write carries the floor\'s header and the etag', !!put && /"etag":"[0-9a-f]{8,}/.test(put), put);

  /* ---- the rest by Arrange; the collector's build order holds ---- */
  await page.click('#wbtn'); await page.click('[data-wm="arrange"]');
  ok('world: Arrange places the sentinel, the mechanic and the crew building', await until(() => FLEETWORLD.stats().placed === 4, null, 15000));
  ok('world: the host stores all four, in build order', await until(() => fetch('/api/world').then((r) => r.json())
    .then((a) => a.world.buildings.map((b) => b.type).join(',') === 'planner,sentinel,mechanic,crew'), null, 30000));
  ok('world: construction finishes (8 s of wall time)', await until(() => FLEETWORLD.stats().building === 0, null, 90000));
  const lay = await api('/api/world');
  ok('world: a finished building drops `build`', await until(() => fetch('/api/world').then((r) => r.json()).then((a) => a.world.buildings.every((b) => b.build == null)), null, 30000),
    JSON.stringify(lay.body && lay.body.world.buildings));
  const seatWrites = writes.filter((w) => w.startsWith('PUT /api/world ')).map((w) => JSON.parse(w.slice(w.indexOf('{'))).world.seats);
  const served = lay.body.world.seats;
  ok('world: the page never writes a seat (the collector assigns them)', seatWrites.every((x) => JSON.stringify(x) === JSON.stringify(served)) || seatWrites.length === 0,
    JSON.stringify(seatWrites[seatWrites.length - 1]).slice(0, 120));
  await page.click('[data-wbc="done"]').catch(() => {});
  await page.keyboard.press('0');
  await page.waitForTimeout(3000);
  await shot('home');

  /* ---- the building level: the HUD on its fleet, its droids on the collector's seats ---- */
  const st = (await api('/api/world/state?fresh=1')).body;
  const fleet = st.fleets.find((f) => !f.chair);
  const seated = fleet.units.filter((u) => u.seat !== null && u.hired !== 'no');
  let xy = await page.evaluate((id) => FLEETWORLD.screenOf('building', id), fleet.id);
  ok('world: the crew building is on screen', !!xy, String(xy));
  if (xy) await page.mouse.click(xy[0], xy[1] + 20);
  ok('world: a click opens the building (locked view)', await until((id) => FLEETWORLD.stats().open === id, fleet.id, 20000));
  ok('world: the HUD follows to the building\'s fleet', await until((id) => window.FLOORAPP.state().fleet === id, fleet.id, 10000),
    JSON.stringify(await page.evaluate(() => window.FLOORAPP.state())));
  await page.waitForTimeout(3000);
  await shot('building');
  const droids = await page.evaluate(() => FLEETWORLD.droids());
  ok('world: one droid per seated member, at most ten', droids.length === Math.min(10, seated.length), droids.length + ' vs ' + seated.length);
  const bySeat = Object.fromEntries(seated.map((u) => [u.box, u.seat === 'desk' ? 0 : u.seat]));
  const wrong = droids.filter((d) => bySeat[d.box] !== d.seat);
  ok('world: every droid sits where the collector seated it', wrong.length === 0, JSON.stringify(wrong.slice(0, 3)));
  const want = Object.fromEntries(seated.map((u) => [u.box, u.behaviour]));
  const off = droids.filter((d) => want[d.box] && want[d.box] !== d.state);
  ok('world: every droid shows the collector\'s behaviour', off.length === 0, JSON.stringify(off.slice(0, 3)));
  ok('world: the overflow is named, not drawn', (fleet.overflow || []).every((b) => !droids.some((d) => d.box === b)));

  /* ---- the member level: the Cell console with the live portrait ---- */
  const p0 = (await S()).programs;
  const target = droids.find((d) => d.state === 'working') || droids[0];
  xy = await page.evaluate((b) => FLEETWORLD.screenOf('droid', b), target.box);
  if (xy) await page.mouse.click(xy[0], xy[1]);
  ok('world: a droid click opens its member (#/m/<box>)', await until((b) => location.hash === '#/m/' + encodeURIComponent(b), target.box, 15000),
    await page.evaluate(() => location.hash));
  ok('world: the Cell console names it', await until((b) => (document.getElementById('cellframe') || {}).textContent.includes(b), target.box, 10000));
  ok('world: the live portrait draws in the console frame', await until(() => !!document.querySelector('#cellframe #portrait #pcv'), null, 10000));
  await page.waitForTimeout(3000);
  await shot('member');
  ok('world: selecting compiles no shader (doc 07: warmed up front)', (await S()).programs === p0, p0 + ' → ' + (await S()).programs);
  await page.keyboard.press('Escape');
  ok('world: Esc goes back to the building', await until(() => FLEETWORLD.stats().sel === 'zone' && !location.hash.startsWith('#/m/'), null, 10000));

  /* A console opened while the world has drawn no frame since (a state poll lands first: every 15 s; a slow
     software-GL frame; a tab that draws nothing) stays open, even right after an overflow member's console. The
     world kept the overflow member as its level past that console's close, and the poll's paint read the new
     console's box as "back to the building" and closed it (CI's #ac-repo timeouts, about one walk in six). */
  const gen = () => page.evaluate(() => (FLEETWORLD.hostSnapshot() || {}).generated || '');
  const nextPoll = async () => { const g = await gen(); return until((g0) => ((FLEETWORLD.hostSnapshot() || {}).generated || '') !== g0, g, 40000); };
  const ov = (fleet.overflow || [])[0], seatedBox = (droids.find((d) => d.box !== target.box) || droids[0]).box;
  if (!ov) ok('world: a console opened before the world draws a frame stays open (after an overflow member\'s)', false, 'the fixture has no overflow member');
  else {
    await page.click(`#wover [data-wover="${ov}"]`);
    await until((b) => document.body.classList.contains('room') && window.FLOORAPP.state().box === b, ov, 15000);
    await nextPoll();                                     // a state poll paints while the overflow member's console is open
    await page.evaluate(() => FLEETWORLD.hold(true));     // and from here no frame: the world cannot follow the HUD
    await page.keyboard.press('Escape');
    await until(() => !document.body.classList.contains('room'), null, 10000);
    await page.evaluate((b) => window.FLOORAPP.nav('#/m/' + encodeURIComponent(b)), seatedBox);
    await nextPoll();                                     // a state poll lands before the world's next frame
    const st = await page.evaluate(() => ({ room: document.body.classList.contains('room'), box: window.FLOORAPP.state().box, hash: location.hash }));
    await page.evaluate(() => FLEETWORLD.hold(false));
    ok('world: a console opened before the world draws a frame stays open (after an overflow member\'s)',
      st.room && st.box === seatedBox, JSON.stringify(st));
    ok('world: ...and the world follows it once it draws', await until((b) => FLEETWORLD.stats().sel === 'droids' && window.FLOORAPP.state().box === b, seatedBox, 15000));
    await page.keyboard.press('Escape');
    await until(() => FLEETWORLD.stats().sel === 'zone' && !location.hash.startsWith('#/m/'), null, 10000);
  }
  await page.keyboard.press('Escape');
  ok('world: Esc again goes back to the world, the HUD on every fleet', await until(() => FLEETWORLD.stats().sel === 'none' && window.FLOORAPP.state().fleet === '', null, 10000));

  /* ---- the demo sandbox: nothing reaches crew ---- */
  const before = (await api('/api/world')).body.etag;
  const nWrites = writes.length;
  await page.click('#wbtn'); await page.click('[data-wm="demo"]');
  ok('world: Load demo host opens the sandbox', await until(() => FLEETWORLD.stats().mode === 'demo' && FLEETWORLD.stats().placed >= 7, null, 20000));
  ok('world: the sandbox says DEMO DATA', await until(() => [...document.querySelectorAll('.demo-badge')].some((b) => /DEMO/.test(b.textContent)), null, 10000));
  const r = await api('/api/world/command', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Crew-Floor': '1' }, body: '{"action":"stop-all"}' });
  ok('world: a write in the sandbox is refused in the page (403, nothing sent)', r.status === 403 && /demo/.test(r.body && r.body.error), JSON.stringify(r));
  await page.waitForTimeout(3000);
  await shot('demo');
  ok('world: no request left the page while in the sandbox', writes.length === nWrites, writes.slice(nWrites).join(' | '));
  await page.click('#wleave');
  ok('world: Leave demo returns to the live world', await until(() => FLEETWORLD.stats().mode === 'live' && FLEETWORLD.stats().placed === 4, null, 30000));
  await page.waitForTimeout(2000);
  ok('world: the host\'s layout is untouched by the sandbox', (await api('/api/world')).body.etag === before);

  ok('world: no request leaves the origin (no CDN, no network at runtime)', foreign.length === 0, foreign.join(' '));
  ok('world: no page error', pageErrors.length === 0, pageErrors.join(' | '));
  ok('world: no console error', consoleErrors.length === 0, consoleErrors.join(' | '));
  await browser.close();
  console.log(`world: ${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(2); });
