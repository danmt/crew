/* fleet-floor/test/stopped.js — a fleet nobody armed must raise no alarm.
 *
 *   node stopped.js <url> <user> <pass>
 *
 * The collector's own log for a disarmed fleet reads `polled 3 units (0 silent,
 * 3 paused/disarmed)`. The page showed SILENT for all three, in alert colour,
 * with the counter tile pulsing (#203). Every OTHER assertion about that split
 * can ride the main walk, because the fixture fleet has one disarmed box among
 * seventeen — but this one cannot: "the alarm counter reads zero" is a claim
 * about a fleet with nothing to alarm about, and the fixture fleet is full of
 * genuinely broken boxes on purpose.
 *
 * So it gets its own roster of two: one disarmed, one paused. Its collector is
 * the fast-polling one test/run.sh already stands up for the churn and
 * transition tests, whose roster file is a scratch copy the tests are allowed
 * to rewrite — a fourth collector for two boxes would cost CI a minute to
 * assert what this asserts in seconds.
 *
 * The 2D floor's canvas stage counts went with the 2D renderer (#932). The
 * world's own alarm is the droid: a silent droid is drawn in alarm, so the
 * check is that the world draws neither of these two as silent, and that the
 * fleet's building is not counting one.
 */
const W = require('./worldpage');
const [, , url, USER, PASS] = process.argv;

let failed = 0;
const ok = (name, cond, detail = '') => {
  console.log(`  ${cond ? 'ok  ' : 'FAIL'} ${name}${!cond && detail ? '  — ' + String(detail).slice(0, 160) : ''}`);
  if (!cond) failed++;
};

(async () => {
  const browser = await W.launch();
  const ctx = await browser.newContext({
    viewport: { width: 1400, height: 900 },
    httpCredentials: { username: USER, password: PASS },
  });
  const page = await ctx.newPage();
  const pageErrors = [];
  page.on('pageerror', (e) => pageErrors.push(e.message));
  const base = new URL(url).origin;
  await W.seed(base, USER, PASS);
  await W.openFleet(page, base, 'default', { live: false });

  /* Wait for the page to go LIVE on the two-box roster rather than sleeping a
     fixed interval: run.sh has already waited for the collector to report two
     units, but the page's own first poll can still be a second away, and DEMO's
     static roster would satisfy every count below for the wrong reason. */
  let live = false;
  for (let i = 0; i < 24; i++) {
    await page.waitForTimeout(1000);
    live = await page.evaluate(async () => {
      const n = document.querySelectorAll('#tiles .tile').length;
      const u = document.querySelector('#tiles .tile .n');
      return n > 0 && u && u.textContent.trim() === '2';
    });
    if (live) break;
  }
  ok('stopped: the page is live on the two-box roster', live,
     'tiles=' + (await page.locator('#tiles').textContent()).replace(/\s+/g, ' '));

  /* The API is read ONCE, and only to prove the fixture is the fixture: if the
     collector is not actually reporting a disarmed box and a paused one, every
     assertion below would pass against a fleet that never tested anything. It
     is not consulted for a single rendering claim — that is the whole point of
     this file. */
  const api = await page.evaluate(async () => {
    const r = await fetch(location.origin + '/api/fleet');
    return (await r.json()).units.map((u) => ({ box: u.box, paused: !!u.paused, disarmed: !!u.disarmed }));
  });
  ok('stopped: the roster really is two deliberately-stopped boxes',
     api.length === 2 && api.every((u) => u.disarmed) && api.some((u) => u.paused)
       && api.some((u) => !u.paused),
     JSON.stringify(api));

  const tiles = await page.evaluate(() =>
    [].map.call(document.querySelectorAll('#tiles .tile'), (t) => ({
      label: t.querySelector('.l').textContent.trim(),
      n: t.querySelector('.n').textContent.trim(),
      alert: t.classList.contains('alert'),
    })));
  const silent = tiles.find((t) => t.label === 'silent');
  const dis = tiles.find((t) => t.label === 'disarmed');
  ok('stopped: the HUD carries a silent tile and a disarmed one', !!silent && !!dis,
     JSON.stringify(tiles));
  if (silent) {
    ok('stopped: the alert-coloured counter reads 0', silent.n === '0', JSON.stringify(tiles));
    /* tl()'s fourth argument. The pulsing red border is the fleet's one
       "look at this now" mark; a fleet the operator disarmed must not be able
       to raise it, which is #189's whole argument about what the alarm costs. */
    ok('stopped: the silent tile does not pulse', silent.alert === false, JSON.stringify(tiles));
  }
  if (dis) {
    ok('stopped: both boxes are counted as disarmed', dis.n === '2', JSON.stringify(tiles));
    ok('stopped: the disarmed tile never pulses', dis.alert === false, JSON.stringify(tiles));
  }

  await W.until(page, () => FLEETWORLD.droids().filter((d) => d.fleet === 'default').length === 2, null, 20000);
  const droids = await page.evaluate(() => FLEETWORLD.droids().filter((d) => d.fleet === 'default'));
  ok('stopped: the world draws both boxes', droids.length === 2, JSON.stringify(droids));
  ok('stopped: neither droid is drawn silent', droids.every((d) => d.state !== 'silent'), JSON.stringify(droids));
  ok('stopped: both are drawn held, the operator\'s calm', droids.every((d) => d.state === 'held'), JSON.stringify(droids));

  ok('stopped: no page errors', pageErrors.length === 0, pageErrors.slice(0, 2).join(' | '));

  await browser.close();
  console.log(`  -- stopped: ${failed ? failed + ' failed' : 'all ok'}`);
  process.exit(failed ? 1 : 0);
})().catch((e) => { console.error('STOPPED HARNESS ERROR:', e.message); process.exit(2); });
