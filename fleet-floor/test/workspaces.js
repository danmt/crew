/* fleet-floor/test/workspaces.js — the page over several fleets (#814) and its
 * jobs (#815), driven for real.
 *
 *   node workspaces.js <base-url> <user> <pass> <stub-log> <sleep-file>
 *
 * Run by test/floor/workspaces.sh against ITS collector: a host with the
 * fixture fleet (`default`), `second` (one member, ws-two, not created) and
 * `third` (empty), and a stub CLI that logs every invocation to <stub-log> and
 * sleeps as many seconds as <sleep-file> says. Prints `walk: N ok, M failed`
 * last; the caller holds N to its recorded count.
 *
 * The page is the world (#932): a fleet is its building, the switcher is the
 * world itself (a building per fleet), and a fleet's old address /f/<id>/
 * opens its building. Each fleet gets its building first (W.seed).
 */
const fs = require('fs');
const W = require('./worldpage');

const [, , BASE, USER, PASS, STUB_LOG, SLEEP_FILE] = process.argv;
let pass = 0; const fails = [];
const ok = (name, cond, detail = '') => {
  if (cond) { pass++; console.log(`  ok   ${name}`); }
  else { fails.push(name); console.log(`  FAIL ${name}${detail ? '  — ' + String(detail).slice(0, 160) : ''}`); }
};
const stubLines = () => (fs.existsSync(STUB_LOG) ? fs.readFileSync(STUB_LOG, 'utf8').split('\n').filter(Boolean) : []);

(async () => {
  const browser = await W.launch();
  const ctx = await browser.newContext({ httpCredentials: { username: USER, password: PASS }, viewport: { width: 1600, height: 1000 } });
  const errors = [];
  const watch = (p) => {
    p.requested = [];
    p.on('request', (r) => p.requested.push(r.url()));
    p.on('pageerror', (e) => errors.push(e.message));
    p.on('dialog', (d) => d.accept());
    return p;
  };
  const open = async (fid, path) => {
    const p = watch(await ctx.newPage());
    await W.openFleet(p, BASE, fid, { path });
    return p;
  };

  // Every fleet's first poll, before any page reads a standing off it.
  for (const f of ['/api/fleet', '/f/second/api/fleet']) {
    for (let i = 0; i < 120; i++) {
      const snap = await (await ctx.request.get(BASE + f)).json();
      if (snap.generated) break;
      await new Promise((r) => setTimeout(r, 500));
    }
  }
  await W.seed(BASE, USER, PASS);

  // The world is the switcher: a building per fleet, at /.
  const home = watch(await ctx.newPage());
  await home.goto(BASE + '/', { waitUntil: 'domcontentloaded', timeout: 180000 });
  await W.loaded(home);
  await W.until(home, () => (FLEETWORLD.fleets() || []).filter((f) => !f.chair).length >= 3, null, 60000);
  const ids = await home.evaluate(() => FLEETWORLD.fleets().filter((f) => !f.chair).map((f) => f.id).sort());
  ok('world: a building for every fleet on the host', ids.join(' ') === 'default second third', ids.join(' '));
  ok('world: / is the host, every fleet at once', await W.until(home, () => FLOORAPP.state().fleet === '', null, 10000));
  await home.close();

  const a = await open('second', '/f/second/');
  ok('page: /f/second/ opens its building in the world', new URL(a.url()).pathname === '/' && (await a.evaluate(() => FLOORAPP.state().fleet)) === 'second', a.url());
  ok('page: the HUD\'s frame names its fleet', /^second\b/.test((await a.textContent('#roomframe .brand .rp')).trim()), await a.textContent('#roomframe .brand .rp'));
  const n0 = a.requested.length;
  await a.evaluate(() => FLOORAPP.poll());
  await a.waitForTimeout(3000);
  const apiCalls = a.requested.slice(n0).filter((u) => /\/api\//.test(u) && !/\/api\/(fleets|world|engine|queue|sentinel)(\/|\?|$)/.test(u));
  ok('page: its API calls are its fleet\'s', apiCalls.length > 0 && apiCalls.every((u) => u.startsWith(BASE + '/f/second/api/')), apiCalls.join(' '));

  // Another building switches the HUD; the old address with a tab reopens it.
  await a.evaluate(() => FLEETWORLD.openFleet('default'));
  ok('world: opening another building switches the HUD to it', await W.until(a, () => FLOORAPP.state().fleet === 'default', null, 30000));
  await a.goto(BASE + '/f/second/#/members', { waitUntil: 'domcontentloaded' });
  await W.loaded(a);
  ok('page: an old bookmark (/f/second/#/members) reopens the fleet and the tab',
     await W.until(a, () => FLOORAPP.state().fleet === 'second' && /#\/members$/.test(location.hash), null, 60000),
     JSON.stringify(await a.evaluate(() => FLOORAPP.state())));
  await a.keyboard.press('Escape');
  await W.until(a, () => !document.body.classList.contains('paged'), null, 5000);

  // Two tabs on two fleets share nothing.
  const b = await open('default');
  await a.click('#g-roster'); await a.waitForSelector('#pagebody .mcard [data-job]', { state: 'visible' });
  await b.click('#g-roster'); await b.waitForSelector('#pagebody .mcard [data-job]', { state: 'visible' });
  ok('pages: Members is its own address (#870)', /#\/members$/.test(a.url()), a.url());
  const boxesA = await a.$$eval('#pagebody .mcard', (i) => i.map((x) => x.dataset.box));
  const boxesB = await b.$$eval('#pagebody .mcard', (i) => i.map((x) => x.dataset.box));
  ok('tabs: the second fleet\'s roster is its own', boxesA.join(' ') === 'ws-two', boxesA.join(' '));
  ok('tabs: the other tab\'s roster is the default fleet\'s', boxesB.length > 1 && boxesB.includes('ff-idle') && !boxesB.includes('ws-two'), boxesB.join(' '));

  // A member's buttons follow its standing.
  const btnA = await a.$$eval('#pagebody .mcard [data-job]', (o) => o.map((x) => `${x.dataset.job}:${x.dataset.box}`));
  ok('roster: a member with no box offers Create', btnA.join(' ') === 'create:ws-two', btnA.join(' '));
  const btnB = await b.$$eval('#pagebody .mcard [data-job]', (o) => o.map((x) => x.dataset.job));
  ok('roster: a hired member offers Upgrade', btnB.includes('upgrade'), btnB.join(' '));
  // A member's own page, and the back button walks back to the list.
  await b.click('#pagebody .mcard[data-box="ff-idle"] .mhead a');
  await b.waitForSelector('#pagebody [data-pg="remove"]', { state: 'visible' });
  ok('pages: a member has its own page', /#\/member\/ff-idle$/.test(b.url()), b.url());
  await b.goBack();
  await b.waitForSelector('#pagebody .mcard', { state: 'visible' });
  ok('pages: the back button returns to Members', /#\/members$/.test(b.url()), b.url());
  await b.click('#pgx');
  await b.waitForSelector('#page', { state: 'hidden' });

  // Create shows its plan first; nothing but the dry run has run.
  const before = stubLines().length;
  fs.writeFileSync(SLEEP_FILE, '0');
  await a.click('#pagebody .mcard [data-job="create"]');
  await a.waitForSelector('#jobov', { state: 'visible' });
  await a.waitForFunction(() => /finished|FAILED/.test(document.getElementById('jobstate').textContent), null, { timeout: 30000 });
  /* What ran, not what was read: the world's host panels (Needs you, the
     sentinel, usage) poll the CLI's `<verb> --json` reads on their own clock. */
  const ran = stubLines().slice(before).filter((l) => !/^[a-z-]+ --json\|/.test(l));
  ok('plan: Create runs the dry run first, and only it', ran.length === 1 && /^up ws-two --dry-run\|/.test(ran[0]), ran.join(' / '));
  ok('plan: the panel says it is a plan', /PLAN/.test(await a.textContent('#jobttl')));
  ok('plan: the panel shows the plan\'s output', /ws-two: WOULD create/.test(await a.textContent('#jobout')));
  ok('plan: confirming is a button on the plan', /Run crew up ws-two/.test(await a.textContent('#jobacts')));

  // The confirmed run: a spinner and the step while it runs, in every tab.
  // HELD until both tabs have seen it: a job of fixed length ended before the
  // other tab's poll on a slow runner, and the walk read that as no job bar.
  fs.writeFileSync(SLEEP_FILE, 'hold');
  // A loaded runner took 14s from this click to the job starting: the waits allow for it.
  await a.click('[data-jobconfirm]');
  await a.waitForFunction(() => document.querySelector('#jobbar.run .spin'), null, { timeout: 45000 }).catch(async (e) => {
    throw new Error(e.message + ' :: ' + JSON.stringify(await a.evaluate(async () => ({
      bar: (document.getElementById('jobbar') || {}).outerHTML, jobs: await (await fetch('/api/jobs')).text(),
      panel: (document.getElementById('jobstate') || {}).textContent, hash: location.hash }))) + ' stub: ' + stubLines().slice(-3).join(' / '));
  });
  ok('job bar: a running job shows a spinner', true);
  ok('job bar: it names the verb and the fleet', /crew up ws-two/.test(await a.textContent('#jobbar')) && /fleet second/.test(await a.textContent('#jobbar')));
  await b.waitForFunction(() => document.querySelector('#jobbar.run'), null, { timeout: 45000 });
  ok('job bar: another fleet\'s tab shows the host\'s running job', /fleet second/.test(await b.textContent('#jobbar')));
  ok('job bar: every job button there is held', await b.$eval('#g-up', (e) => e.disabled && e.classList.contains('jheld')));
  ok('job panel: a spinner while it runs', !!(await a.$('#jobstate .spin')));
  fs.writeFileSync(SLEEP_FILE, '1');            // release it: one step, then done
  await a.waitForFunction(() => document.querySelector('#jobbar.ok'), null, { timeout: 30000 });
  ok('job bar: a finished job shows its exit status', /exit 0/.test(await a.textContent('#jobbar')));
  ok('job panel: the output is the run\'s', /stub: crew up ws-two$/m.test(await a.textContent('#jobout')));
  await b.waitForFunction(() => document.querySelector('#jobbar.ok'), null, { timeout: 15000 }).catch(() => {});
  ok('job bar: the held buttons are released', !(await b.$eval('#g-up', (e) => e.disabled)));
  ok('page: no script error on any tab', errors.length === 0, errors.join(' | '));

  await browser.close();
  console.log(`walk: ${pass} ok, ${fails.length} failed`);
  process.exit(fails.length ? 1 : 0);
})().catch((e) => { console.error(e); console.log(`walk: ${pass} ok, ${fails.length + 1} failed`); process.exit(1); });
