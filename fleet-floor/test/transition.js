/* fleet-floor/test/transition.js — a box CHANGES STATE while its console is open.
 *
 *   node transition.js <url> <user> <pass>
 *
 * Every other page test enters a console, reads it, and leaves within a single
 * poll — so the console has only ever been tested as a snapshot. The thing an
 * operator actually does is stand in one and watch, which means the live-update
 * path (applyFleet -> populateDash while VIEW==="room") is the least-tested
 * code in the page and the place the pinned-focus logic now lives.
 *
 * The specific failure this looks for: a box goes down under an open console
 * and the console keeps its running-session timer, its queue and its green
 * vitals. That is the phantom-box bug's sibling — the box still exists, but
 * what is on screen stopped being true about it.
 *
 * The page is the world (#932): the console is the working member's, reached
 * from what its building offers — its droid when it has a seat, its overflow
 * chip when not — by a real click.
 */
const W = require('./worldpage');
const [, , url, USER, PASS] = process.argv;

let failed = 0;
const ok = (name, cond, detail = '') => {
  console.log(`  ${cond ? 'ok  ' : 'FAIL'} ${name}${!cond && detail ? '  — ' + String(detail).slice(0, 170) : ''}`);
  if (!cond) failed++;
};

(async () => {
  const browser = await W.launch();
  const ctx = await browser.newContext({
    viewport: { width: 1600, height: 1000 },
    httpCredentials: { username: USER, password: PASS },
  });
  const page = await ctx.newPage();
  page.on('dialog', (d) => d.accept());
  const pageErrors = [];
  page.on('pageerror', (e) => pageErrors.push(e.message));

  const base = new URL(url).origin;
  await W.seed(base, USER, PASS);
  await W.openFleet(page, base, 'default');
  ok('transition: page starts LIVE', (await page.locator('.demo-badge.live').count()) > 0);

  // Find a box the collector currently calls "working" — it will have an open
  // session, so there is a running timer to go stale.
  const target = await page.evaluate(async () => {
    const r = await fetch(location.origin + '/api/fleet');
    const u = (await r.json()).units.filter((x) => x.state === 'working');
    return u.length ? u[0].box : null;
  });
  ok('transition: found a working box to watch', !!target, target || 'none working');
  if (!target) { await browser.close(); process.exit(failed ? 1 : 0); }

  /* What the building offers for it: a droid at a seat, or a chip on the
     overflow strip past the ten seats. Wait for the page's own snapshot to
     hold the target (the collector polls every few seconds here), then click
     where the page put it. */
  const offerOf = () => page.evaluate((b) => {
    if (FLEETWORLD.droids().some((d) => d.box === b)) return { droid: FLEETWORLD.screenOf('droid', b) };
    return document.querySelector('#wover [data-wover="' + b + '"]') ? { chip: true } : null;
  }, target);
  let offer = null;
  for (let i = 0; i < 60 && !offer; i++) { offer = await offerOf(); if (!offer) await page.waitForTimeout(500); }
  ok('transition: the building offers the target box', !!offer, target);
  if (offer && offer.chip) await page.click(`#wover [data-wover="${target}"]`);
  else if (offer && offer.droid) await page.mouse.click(offer.droid[0], offer.droid[1]);
  ok('transition: target console is reachable', await W.until(page, (b) => document.body.classList.contains('room')
     && document.getElementById('c-target').textContent.includes(b), target, 10000), JSON.stringify(offer));

  const before = await page.evaluate(() => ({
    box: document.getElementById('c-target').textContent.replace('▸ MESSAGE ', '').trim(),
    state: document.getElementById('modelabel').textContent.trim(),
    current: document.getElementById('w-current').textContent.replace(/\s+/g, ' '),
    pause: document.getElementById('a-pause').textContent.trim(),
    hasTimer: !!document.getElementById('cur-el'),
  }));
  ok('transition: console is open on the working box', before.box === target, `${before.box} vs ${target}`);
  ok('transition: it shows a running session', before.hasTimer && before.state === 'WORKING',
     `state=${before.state} timer=${before.hasTimer}`);

  // Take the box down THROUGH THE APP, which is how an operator would, and
  // then just keep standing there.
  const offReply = await page.evaluate(async (name) => {
    const r = await fetch(location.origin + '/api/command', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action: 'power-off', box: name }),
    });
    return r.status + ' ' + (await r.text()).slice(0, 400);
  }, target);
  console.log(`  (powered off ${target}; staying in its console) — ${offReply}`);

  // Wait for the page to poll and re-render the room it is standing in.
  let updated = false;
  for (let i = 0; i < 24; i++) {
    await page.waitForTimeout(2500);
    /* past WORKING, and past the graceful stop's own interim word (#898:
       "stopping by operator — finishing its run"), to where it lands */
    const st = await page.evaluate(() => [document.getElementById('modelabel').textContent.trim(),
      document.getElementById('w-current').textContent]);
    if (st[0] !== 'WORKING' && !/STOPPING/.test(st[1])) { updated = true; break; }
  }
  ok('transition: the open console notices the box went down', updated,
     'still WORKING after 60s');

  const after = await page.evaluate(() => ({
    view: document.body.classList.contains('room') ? 'room' : 'building',
    box: document.getElementById('c-target').textContent.replace('▸ MESSAGE ', '').trim(),
    state: document.getElementById('modelabel').textContent.trim(),
    current: document.getElementById('w-current').textContent.replace(/\s+/g, ' '),
    vitals: document.getElementById('w-vitals').textContent.replace(/\s+/g, ' '),
    pause: document.getElementById('a-pause').textContent.trim(),
    hasTimer: !!document.getElementById('cur-el'),
  }));

  ok('transition: stays on the same box', after.box === target, `${after.box} vs ${target}`);
  // The running-session timer must be GONE: a counter still ticking up for a
  // box that is off is the most convincing wrong thing the console can show.
  ok('transition: the running-session timer is gone', !after.hasTimer, after.current);
  /* #898: a box taken down from the console is STOPPED by the operator —
     held, and the host tick does not start it until Start — so the calm
     state the console shows is the hold's own word, never the SILENT alarm
     and never ASLEEP (the tick's own sleep, which it would wake). A box that
     stops ANSWERING while it should be up is still offline/SILENT. */
  ok('transition: it says STOPPED, the operator\'s hold', /STOPPED/.test(after.current + ' ' + after.state) && !/SILENT/.test(after.current + ' ' + after.state),
     `state=${after.state} current=${after.current}`);
  ok('transition: it says WHY', /stopped|unreachable|crew up|paused|cron|host tick wakes|Start lifts it/i.test(after.current + ' ' + after.vitals),
     after.current);
  /* The Pause label names the ACTION the click will send, not the box's
     liveness: a powered-off box is not paused, so the click still sends
     `pause` and the label stays "Pause". Asserting "Resume" here was encoding
     the very bug the review panel flagged. */
  const isPaused = await page.evaluate(async (name) => {
    const r = await fetch(location.origin + '/api/fleet');
    const u = (await r.json()).units.find((x) => x.box === name);
    return u ? !!u.paused : null;
  }, target);
  ok('transition: the Pause label still names its action',
     /Resume/.test(after.pause) === !!isPaused,
     `paused=${isPaused} label=${after.pause}`);
  ok('transition: no page errors during the transition', pageErrors.length === 0,
     pageErrors.slice(0, 2).join(' | '));

  await page.screenshot({ path: (process.env.SHOT_DIR || '/tmp') + '/transition-after.png' });

  // Put it back, so a re-run starts from the same fleet.
  await page.evaluate(async (name) => {
    await fetch(location.origin + '/api/command', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action: 'power-on', box: name }),
    });
  }, target);

  await browser.close();
  console.log(`  -- transition: ${failed ? failed + ' failed' : 'all ok'}`);
  process.exit(failed ? 1 : 0);
})().catch((e) => { console.error('TRANSITION HARNESS ERROR:', e.message); process.exit(2); });
