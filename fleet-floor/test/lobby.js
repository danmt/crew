/* fleet-floor/test/lobby.js — the floor on a host with no fleets (#831, #932),
 * driven for real.
 *
 *   node lobby.js <base-url> <user> <pass>
 *
 * Run by test/floor/workspaces.sh against a collector whose fleet index is
 * empty. The lobby page is gone (#932): `/` is the world, which on an empty
 * host opens on its start screen, and Build your own opens the builder with
 * the host buildings to place and no crew building to offer. The first fleet
 * is then made the way the page's New fleet makes it (POST /api/fleets), and
 * the world picks it up on its next read. Prints `walk: N ok, M failed` last;
 * the caller holds N to its recorded count.
 */
const W = require('./worldpage');

const [, , BASE, USER, PASS] = process.argv;
let pass = 0; const fails = [];
const ok = (name, cond, detail = '') => {
  if (cond) { pass++; console.log(`  ok   ${name}`); }
  else { fails.push(name); console.log(`  FAIL ${name}${detail ? '  — ' + String(detail).slice(0, 160) : ''}`); }
};

(async () => {
  const browser = await W.launch();
  const ctx = await browser.newContext({ httpCredentials: { username: USER, password: PASS }, viewport: { width: 1600, height: 1000 } });
  const errors = [];
  const p = await ctx.newPage();
  p.on('pageerror', (e) => errors.push(e.message));
  const resp = await p.goto(BASE + '/', { waitUntil: 'domcontentloaded', timeout: 180000 });
  ok('empty host: / is the world, under its CSP', resp.status() === 200
     && /default-src 'self'/.test(resp.headers()['content-security-policy'] || '') && (await p.title()) === 'Fleet World',
     resp.status() + ' ' + (await p.title()));
  ok('empty host: the world loads', await W.loaded(p));
  const s = await p.evaluate(() => FLEETWORLD.stats());
  ok('empty host: it opens on the start screen, nothing placed', s.start && s.placed === 0, JSON.stringify(s));
  ok('empty host: the HUD is on the host, no fleet', await W.until(p, () => window.FLOORAPP && FLOORAPP.state().fleet === '', null, 10000));

  await p.click('#wsown');
  ok('empty host: Build your own opens the builder', await W.until(p, () => FLEETWORLD.stats().wb, null, 10000));
  const keys = await p.$$eval('#wb [data-wbc^="place:"]', (b) => b.map((x) => x.dataset.wbc));
  ok('empty host: the builder offers the Planner HQ and no crew building', keys.includes('place:planner')
     && !keys.some((k) => /^place:crew:/.test(k)), keys.join(' '));

  // The first fleet, as the page's New fleet asks for it.
  const made = await p.evaluate(() => fetch('/api/fleets', { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ id: 'first' }) }).then(async (r) => ({ status: r.status, body: await r.json().catch(() => null) })));
  ok('first fleet: New fleet makes it, at its own address', made.status === 200 && made.body && made.body.url === '/f/first/', JSON.stringify(made));
  await p.reload({ waitUntil: 'domcontentloaded' });
  await W.loaded(p);
  ok('first fleet: the world has it, its building yet to place', await W.until(p, () => (FLEETWORLD.fleets() || []).some((f) => f.id === 'first' && !f.placed), null, 60000),
     JSON.stringify(await p.evaluate(() => FLEETWORLD.fleets())));
  ok('walk: no page error', errors.length === 0, errors.join(' | '));

  await browser.close();
  console.log(`walk: ${pass} ok, ${fails.length} failed`);
  process.exit(fails.length ? 1 : 0);
})().catch((e) => { console.log('  FAIL walk crashed — ' + e.message); console.log(`walk: ${pass} ok, ${fails.length + 1} failed`); process.exit(1); });
