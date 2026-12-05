/* fleet-floor/test/worldpage.js — the floor's page is the world (#932); this is
 * how the page walks reach the HUD on it.
 *
 *   const W = require('./worldpage');
 *   const browser = await W.launch();                       // software GL
 *   await W.seed(base, user, pass);                          // a building per fleet
 *   const page = await W.openFleet(ctx, base, 'default');   // its building, HUD live
 *
 * The 2D Call and Cell renderer is retired; the HUD (app.js) is the same one,
 * over the world. A walk that used to load `/` and read the Call now opens the
 * fleet's building (`/?fleet=<id>`, the address /f/<id>/ redirects to), where
 * FLEET_ID is that fleet's, and a member's console by its address (#/m/<box>).
 * Every wait is a poll on the page's own state: software GL draws a frame in a
 * few hundred milliseconds. */
const { chromium } = require('playwright-core');

const CHROME = process.env.PW_CHROME
  || process.env.HOME + '/.cache/ms-playwright/chromium-1234/chrome-linux64/chrome';
const GL_ARGS = ['--no-sandbox', '--disable-dev-shm-usage', '--use-angle=swiftshader',
  '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'];

const launch = (opts = {}) => chromium.launch(Object.assign({ executablePath: CHROME, args: GL_ARGS }, opts));

const auth = (user, pass) => 'Basic ' + Buffer.from(user + ':' + pass).toString('base64');

/* A building for every project fleet the host has, finished (no `build`), in a
   row: the world opens on them, never on its start screen. The layout is the
   host's (PUT /api/world, the floor's header and the etag read); a fleet that
   already has its building keeps it. */
async function seed(base, user, pass) {
  const H = { Authorization: auth(user, pass) };
  let fl = null;
  for (let i = 0; i < 120 && !fl; i++) {
    const r = await fetch(base + '/api/world/state', { headers: H }).catch(() => null);
    const s = r && r.ok ? await r.json() : null;
    if (s && s.fleets && s.fleets.length) fl = s.fleets.filter((f) => !f.chair).map((f) => f.id);
    else await new Promise((res) => setTimeout(res, 500));
  }
  if (!fl) throw new Error('seed: the collector has no /api/world/state with a fleet');
  const rw = await fetch(base + '/api/world', { headers: H });
  const cur = await rw.json().catch(() => ({}));
  if (!rw.ok || !cur.world) throw new Error('seed: GET /api/world: ' + rw.status + ' ' + JSON.stringify(cur).slice(0, 200));
  const w = cur.world;
  const have = new Set(w.buildings.map((b) => b.type === 'crew' ? b.fleet : b.type));
  const want = fl.filter((id) => !have.has(id));
  const host = [['planner', 0, 32], ['sentinel', -33, 32], ['mechanic', 34, 32]].filter(([t]) => !have.has(t));
  if (!want.length && !host.length) return w;
  /* the collector's build order: the three host buildings, then the crews */
  const at = '2026-12-05T10:00:00Z';
  w.buildings = host.map(([t, x, z]) => ({ type: t, fleet: t, x, z, rot: 0, built_at: at })).concat(w.buildings);
  want.forEach((id, i) => {
    const n = w.buildings.filter((b) => b.type === 'crew').length;
    w.buildings.push({ type: 'crew', fleet: id, x: -26 + 52 * (n % 2), z: -8 - 49 * Math.floor(n / 2), rot: 0,
      built_at: at });
    void i;
  });
  const r = await fetch(base + '/api/world', {
    method: 'PUT', headers: Object.assign({ 'Content-Type': 'application/json', 'X-Crew-Floor': '1' }, H),
    body: JSON.stringify({ etag: cur.etag, world: w }),
  });
  const a = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error('seed: PUT /api/world refused: ' + r.status + ' ' + JSON.stringify(a));
  return a.world;
}

const until = async (page, fn, arg, ms = 120000) => {
  try { await page.waitForFunction(fn, arg, { timeout: ms, polling: 250 }); return true; } catch (e) { return false; }
};

/* The world loaded and warmed up (its loader lifted). */
const loaded = (page, ms = 240000) => until(page,
  () => window.FLEETWORLD && FLEETWORLD.stats && FLEETWORLD.stats().loaded, null, ms);

/* Open `fid`'s building on `page` (a new page from ctx when page is a context):
   resolves when the HUD is on that fleet. `live` waits for the LIVE badge too. */
async function openFleet(pageOrCtx, base, fid, { live = true, path = null } = {}) {
  const page = pageOrCtx.newPage ? await pageOrCtx.newPage() : pageOrCtx;
  await front(page);
  await openIn(page, base, fid, live, path);
  return page;
}

/* Software GL has one GPU process for every tab: a world drawing in one tab
   starves every other's (its WebGL calls wait behind that tab's frames: a tab
   that opens in 7 s alone took 60 s to never beside one, and its timers fell
   as far behind). A browser draws the tab in front and stops drawing the rest;
   so does a walk: the page it drives is in front, every other page of its
   context is held (FLEETWORLD.hold: no frames; its HUD, its polls and its DOM
   go on). openFleet puts the page it opens in front. */
async function front(page) {
  await Promise.all(page.context().pages().map((p) => p.evaluate((v) => window.FLEETWORLD && FLEETWORLD.hold
    && FLEETWORLD.hold(v), p !== page).catch(() => {})));
}

async function openIn(page, base, fid, live, path) {
  await page.goto(base + (path || '/?fleet=' + encodeURIComponent(fid)), { waitUntil: 'domcontentloaded', timeout: 180000 });
  if (!(await loaded(page))) {
    throw new Error('openFleet: the world never finished loading: ' + JSON.stringify(await page.evaluate(() => ({
      url: location.href, hidden: document.hidden, world: !!window.FLEETWORLD,
      s: window.FLEETWORLD && FLEETWORLD.stats ? FLEETWORLD.stats() : null,
      loader: (document.getElementById('wload') || {}).textContent || '' })).catch((e) => e.message)));
  }
  if (!(await until(page, (id) => window.FLOORAPP && FLOORAPP.state().fleet === id
      && FLEETWORLD.stats().open === id, fid, 60000))) {
    throw new Error('openFleet: the building never opened: ' + JSON.stringify(await page.evaluate(() =>
      ({ s: FLEETWORLD.stats(), a: window.FLOORAPP && FLOORAPP.state() }))));
  }
  if (live) await until(page, () => document.querySelectorAll('.demo-badge.live').length > 0, null, 30000);
}

/* A member's console by its address, the way a droid click, an overflow chip or
   the Crew window's Open opens it: resolves to the box the console names. */
async function openMember(page, box, ms = 15000) {
  await page.evaluate((b) => window.FLOORAPP.nav('#/m/' + encodeURIComponent(b)), box);
  const ok = await until(page, (b) => document.body.classList.contains('room')
    && ((document.getElementById('c-target') || {}).textContent || '').includes('MESSAGE')
    && (document.getElementById('c-target').textContent || '').replace('▸ MESSAGE ', '').trim() === b, box, ms);
  if (!ok) return null;
  return (await page.locator('#c-target').textContent()).replace('▸ MESSAGE ', '').trim();
}

/* Back out of a console to the building: Esc peels a tab's panel, then the member. */
async function toBuilding(page) {
  for (let k = 0; k < 4 && (await page.locator('body.room, body.paged').count()) > 0; k++) {
    await page.keyboard.press('Escape');
    await until(page, () => !document.body.classList.contains('room') && !document.body.classList.contains('paged'), null, 2500);
  }
  return (await page.locator('body.room, body.paged').count()) === 0;
}

module.exports = { CHROME, GL_ARGS, launch, seed, until, loaded, openFleet, front, openMember, toBuilding, auth };
