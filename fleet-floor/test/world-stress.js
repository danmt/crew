/* fleet-floor/test/world-stress.js — the world's navigation stress test (#932,
 * doc 07 §6), the prototype's stress.cjs as a walk.
 *
 *   node world-stress.js <world-url> [<user> <pass>] [--sim 240] [--wall 900]
 *
 * Opens the world's demo host with ?stress=1: every room filled to 10 (builder
 * and reviewer alternating, a triage at a free desk), every 15 simulated seconds each non-silent droid
 * reshuffled (working 0.4, idle 0.35, asleep 0.25), the demo's silent reviewer
 * lying in its seat as the obstacle, Math.random on a fixed seed, and 200
 * sub-steps of 33 ms per frame. Reads FLEETWORLD.stress() every 5 s of wall
 * time until 240 simulated seconds, then holds the three numbers to doc 07's
 * bar (B10):
 *
 *   worst gap ratio   >= 1.00   two bodies never overlap
 *   bay steps         0         no droid ever stands in another's cubicle
 *   stalls            <= 7      3 s windows walking without getting anywhere
 *                               (the v5 baseline, about 7 per 210 s)
 *
 * It measures navigation, not rendering: software GL runs at 1–2 fps and the
 * sub-steps carry the simulation. Any change to the room layout, the nav or
 * the collision runs it. */
const { chromium } = require('playwright-core');

const CHROME = process.env.PW_CHROME
  || process.env.HOME + '/.cache/ms-playwright/chromium-1234/chrome-linux64/chrome';
const args = process.argv.slice(2);
const opt = (k, d) => { const i = args.indexOf(k); return i >= 0 ? +args[i + 1] : d; };
const pos = args.filter((a, i) => !a.startsWith('--') && !(i > 0 && args[i - 1].startsWith('--')));
const [url, USER, PASS] = pos;
const SIM = opt('--sim', 240), WALL = opt('--wall', 900);
const STALLS = 7;

let failed = 0;
const ok = (name, cond, detail = '') => {
  console.log(`  ${cond ? 'ok  ' : 'FAIL'} ${name}${!cond && detail ? '  — ' + String(detail).slice(0, 200) : ''}`);
  if (!cond) failed++;
};

(async () => {
  const browser = await chromium.launch({
    executablePath: CHROME,
    args: ['--no-sandbox', '--disable-dev-shm-usage', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'],
  });
  const ctx = await browser.newContext({
    viewport: { width: 1600, height: 1000 },
    httpCredentials: USER ? { username: USER, password: PASS } : undefined,
  });
  const page = await ctx.newPage();
  const pageErrors = [];
  page.on('pageerror', (e) => pageErrors.push(e.message));
  const sep = url.includes('?') ? '&' : '?';
  await page.goto(url + sep + 'demo=1&stress=1&sub=200&dt=.033', { waitUntil: 'domcontentloaded', timeout: 120000 });
  const t0 = Date.now();
  let s = null;
  while (Date.now() - t0 < WALL * 1000) {
    await page.waitForTimeout(5000);
    s = await page.evaluate(() => window.FLEETWORLD && FLEETWORLD.stress && FLEETWORLD.stress()).catch(() => null);
    if (s) console.log(`  … ${Math.round((Date.now() - t0) / 1000)}s wall · sim ${s.sim}s · ${s.droids} droids · gap ${s.worst} · bay ${s.bay} · stalls ${s.stalls}`);
    if (s && s.sim >= SIM) break;
  }
  ok('stress: the page ran without an error', pageErrors.length === 0, pageErrors.join(' | '));
  ok(`stress: ${SIM} simulated seconds within ${WALL}s of wall time`, !!s && s.sim >= SIM, s ? 'sim ' + s.sim : 'no stress meter');
  if (s) {
    ok('stress: every room full (4 rooms × 10)', s.droids >= 40, s.droids + ' droids');
    ok('stress: worst gap ratio >= 1.00', s.worst >= 0.995, s.worst + ' ' + s.who);
    ok('stress: no step in another droid\'s bay', s.bay === 0, s.bay + ' ' + s.bayFirst);
    ok(`stress: stalls <= ${STALLS}`, s.stalls <= STALLS, s.stalls + ' ' + s.stallLog.join(' | '));
    ok('stress: the idle spots are used', Object.keys(s.acts).length > 0, JSON.stringify(s.acts));
    console.log('  stress: ' + JSON.stringify({ sim: s.sim, worst: s.worst, bay: s.bay, stalls: s.stalls, acts: s.acts }));
  }
  await browser.close();
  console.log(failed ? `world-stress: ${failed} failed` : 'world-stress: all ok');
  process.exit(failed ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(2); });
