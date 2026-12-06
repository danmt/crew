/* drill/rehearsal-page-read.js — read the 0.1.2 page surfaces off a rendered
   floor, once, and print them as JSON for rehearsal-app.sh to assert on.
 *
 * IN-TREE ON PURPOSE. This was a heredoc written into `mktemp -d` and run from
 * there, and it could never work: CommonJS resolves `require` from the
 * SCRIPT's directory upward, never from the cwd, so `require('playwright-core')`
 * from /tmp had no path to $ROOT/node_modules — where .gitignore:11,
 * fleet-floor/README.md:247 and shared/docs/rehearsal.md's `browser` leg all
 * say the module is installed — named by section rather than by line, because
 * that runbook was reorganised and a line number does not survive it (#497).
 * The drill's own precondition probe could not catch it either,
 * because `node -e` DOES resolve from the cwd, which on a drill run is $ROOT.
 * The result was two hard FAILs on every host that installs the module where
 * this repo says to (claude-bot, #428). Living beside fleet-floor/test/
 * browser.js — the other node script the drill runs — makes resolution the
 * ordinary chain and needs no NODE_PATH.
 *
 * READ-ONLY on the fleet. The page is the world (#932): it opens the host's
 * home fleet's building (/?fleet=<home>), placing it first in the layout when
 * the layout has none. That layout is the drill's SCRATCH one: rehearsal-app.sh
 * points the collector's CREW_DATA_DIR at its own temp dir, never the host's.
 * The disarmed and silent groups are read from the page's own state split
 * (FLOORDEV.states, the split the HUD's tiles count); the 2D floor's filter
 * chips are retired. It issues no /api/command request. Its calls appear in the
 * receipt slice rehearsal-app.sh checks after the walk.
 *
 * usage: node drill/rehearsal-page-read.js <url> [user] [pass]
 */
const W = require('../fleet-floor/test/worldpage');
const [, , url, user, pass] = process.argv;
(async () => {
  const browser = await W.launch({ headless: true });
  const ctx = await browser.newContext({
    viewport: { width: 1600, height: 1000 },
    httpCredentials: user ? { username: user, password: pass } : undefined,
  });
  const page = await ctx.newPage();
  const base = new URL(url).origin;
  const H = user ? { Authorization: W.auth(user, pass) } : {};
  const fl = await (await fetch(base + '/api/fleets', { headers: H })).json();
  const fid = fl.home || ((fl.fleets || [])[0] || {}).id || '';
  await W.seed(base, user, pass);
  // Poll for the LIVE flip rather than guessing how long the first poll takes,
  // the same way the walk does: a page read before it describes the demo
  // payload and every comparison below is then about the wrong fleet.
  await W.openFleet(page, base, fid, { live: true });
  const live = (await page.locator('.demo-badge.live').count()) > 0;
  const tiles = (await page.locator('#tiles').textContent()).replace(/\s+/g, '');
  // #204's empty floor: `on` is the class syncEmptyFloor toggles.
  const empty = await page.evaluate(() => {
    const el = document.getElementById('emptyfloor');
    if (!el) return { present: false, shown: false, text: '' };
    return {
      present: true,
      shown: el.classList.contains('on'),
      text: (el.textContent || '').replace(/\s+/g, ' ').trim(),
    };
  });
  // The state split (#312): each drawn member's state as the HUD's tiles count
  // it, from the page's own fleetState. The two groups the retired chips named.
  const states = await page.evaluate(() => window.FLOORDEV.states());
  const group = (v) => Object.keys(states).filter((b) => states[b] === v).sort();
  const disarmed = group('disarmed');
  const silent = group('silent');
  // The pages (#874), on the real floor: each route renders its body from the
  // collector's real answers, with no script or console error on the way. A
  // page that could not read says so in its body ("could not read this page").
  const errors = [];
  page.on('pageerror', (e) => errors.push('pageerror: ' + String((e && e.message) || e)));
  page.on('console', (m) => { if (m.type() === 'error') errors.push('console: ' + m.text()); });
  const visit = async (hash, ready) => {
    await page.evaluate((h) => { location.hash = h; }, hash);
    for (let w = 0; w < 15000; w += 250) {
      const done = await page.evaluate((sel) => {
        const b = document.getElementById('pagebody');
        return !!b && (/could not read this page/.test(b.textContent || '') || !!b.querySelector(sel));
      }, ready);
      if (done) break;
      await page.waitForTimeout(250);
    }
    return page.evaluate((sel) => {
      const b = document.getElementById('pagebody');
      const text = ((b && b.textContent) || '').replace(/\s+/g, ' ').trim();
      return { ok: !!b && !!b.querySelector(sel) && !/could not read this page/.test(text), text: text.slice(0, 200) };
    }, ready);
  };
  const members = await visit('#/members', '.mgrid');
  const cards = await page.locator('#pagebody .mcard').count();
  const first = await page.evaluate(() => { const a = document.querySelector('#pagebody .mcard a[href^="#/member/"]'); return a ? a.getAttribute('href') : ''; });
  const member = first ? await visit(first, '.pgsec') : { ok: false, text: 'no member card to open' };
  const repositories = await visit('#/repositories', '#panelsec');
  const credentials = await visit('#/credentials', '#engsec');
  await page.evaluate(() => { location.hash = ''; });
  const pages = { members, cards, member, repositories, credentials, errors };
  console.log(JSON.stringify({ live, tiles, disarmed, silent, empty, pages }));
  await browser.close();
})().catch((e) => { console.error(String((e && e.message) || e)); process.exit(1); });
