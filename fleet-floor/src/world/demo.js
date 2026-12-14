/* ===================== world/demo.js — the in-app demo host =====================
   "Load demo host" (doc 09 §9): a fixed dataset shaped EXACTLY like the
   collector's answers — /api/world/state, /api/world, /api/queue,
   /api/sentinel, /api/planner, /api/policy, /api/spend, /api/pressure,
   /api/host, /api/jobs, and each fleet's /f/<id>/api/… — so the page reads it
   through the same functions as a live answer and the two cannot drift.

   It is placeholder data: the box names are demo names (never model
   selectors: the ROLE picks the droid), the numbers are invented, and the
   badge says DEMO DATA. Nothing here touches the DOM, so test/world-fixture.js
   can build the shared fixture (test/fixtures/world-state.json) from it in
   node.

   demoData(nowSec) -> {state, world, queue, sentinel, planner, policy, spend,
   pressure, host, jobs, train, fleet:{<id>:/api/fleet}, roster:{<id>:…}} */
var DEMO_GIB = 1073741824;
/* role -> the box size crew's role confs default to (shared/conf/roles) */
var DEMO_SIZE = {builder: "m", reviewer: "s", triage: "s", planner: "s", sentinel: "s", mechanic: "s"};
var DEMO_PRESET = {s: [2, 4], m: [4, 8], l: [8, 16], xl: [16, 32]};
/* fleet -> [repo, colour, members]; member = [box, agent, role, status, doing/opts] */
var DEMO_FLEETS = [
  ["crew", "heavy-duty/crew", "#2f6bff", [
    ["claude-triage", "claude", "triage", "working", "triage board"],
    ["claude-builder", "claude", "builder", "working", "build heavy-duty/crew#931"],
    ["claude-reviewer", "claude", "reviewer", "idle"],
    ["codex-builder", "codex", "builder", "working", "build heavy-duty/crew#937"],
    ["codex-reviewer", "codex", "reviewer", "working", "review heavy-duty/crew#931"],
    ["grok-reviewer", "grok", "reviewer", "silent"],
    ["kimi-reviewer", "kimi", "reviewer", "working", "review heavy-duty/crew#935"]]],
  ["box", "heavy-duty/box", "#a23cff", [
    ["box-builder", "codex", "builder", "review", "heavy-duty/box#412"],
    ["box-reviewer", "grok", "reviewer", "idle"],
    ["box-codex", "codex", "reviewer", "asleep"]]],
  ["site", "la-familia/site", "#ff7a00", [
    ["site-triage", "claude", "triage", "idle"],
    ["site-builder", "claude", "builder", "working", "build la-familia/site#1212"],
    ["site-reviewer", "codex", "reviewer", "working", "review la-familia/site#1209"],
    ["site-builder-2", "codex", "builder", "held"]]],
  ["ceremony", "heavy-duty/ceremony", "#00c46a", [
    ["ceremony-builder", "claude", "builder", "idle"],
    ["ceremony-reviewer", "codex", "reviewer", "auth"],
    ["ceremony-triage", "claude", "triage", "asleep"]]]
];
var DEMO_CHAIRS = [
  ["planner", "heavy-duty/log", "planner", "claude", "working", "plan heavy-duty/log#41"],
  ["sentinel", "heavy-duty/log", "sentinel", "claude", "idle"],
  ["mechanic", "heavy-duty/log", "mechanic", "codex", "idle"]
];
/* the demo's layout: doc 02 §4.3, spaced 12–14 m apart on the models */
var DEMO_LAYOUT = [
  ["planner", "planner", 0, 32], ["sentinel", "sentinel", -33, 32], ["mechanic", "mechanic", 34, 32],
  ["crew", "crew", -26, -8], ["crew", "box", 26, -8], ["crew", "site", -26, -57], ["crew", "ceremony", 26, -57]
];
function demoHash(t) { var h = 2166136261; for (var i = 0; i < t.length; i++) { h ^= t.charCodeAt(i); h = Math.imul(h, 16777619); } return h >>> 0; }
function demoIso(s) { return new Date(s * 1000).toISOString().replace(/\.\d+Z$/, "Z"); }

/* one unit record, in /api/fleet's shape (fleet-floor/server/floor/units.py),
   plus the world's additions (doc 09 §4.7): role, roles, role_error, fleet. */
function demoUnit(fleet, repo, m, now) {
  var box = m[0], agent = m[1], role = m[2], st = m[3], doing = m[4] || "", h = demoHash(box);
  var sz = DEMO_SIZE[role] || "s";
  var u = {
    box: box, agent: agent, room: role, from: "", creds: "", model: agent === "claude" ? "opus" : "", size: sz,
    state: "idle", status: "idle", engine: "crew@0.1.4 (demo)", integrity: "current", gh: "flowing", vendor: "flowing",
    queue: [], sessions: [], cur: null, spark: [], up: {h: 2 + h % 40, m: h % 60}, repo: repo, repos: [repo], logs: [],
    longest: 0, avg: 0, success: 100, today: 0, paused: false, disarmed: false,
    cron: {ok: true, last: demoIso(now - 30), age: 30}, clock_delta: 0, clock_uncertainty: 1,
    lock: {held: null, stuck: false, ceiling: null, bound: null},
    suppression: {active: false, age: null, kind: "", key: ""}, floor_events: [], limit_dropped: 0, authfail: [],
    ping: {ok: true, ms: 40 + h % 120, age: 4, fails: 0, stale: false, wedged: false, lockheld: null, uptime: 90000 + h % 9000},
    note: "", agent_actual: agent, source: "live", vitals: null, tick_health: null,
    hired: "yes", intent: "on-duty", intent_since: "", stopping: false, logout: [], unstaged: "", waiting: "", reason: "",
    shell: "box shell " + box,
    role: role, roles: [role], role_error: "", fleet: fleet
  };
  /* a few finished sessions, so Logs, Health and the activity feed have rows */
  var kinds = role === "builder" ? "build" : role === "reviewer" ? "review" : role === "triage" ? "triage" : role;
  for (var i = 0; i < 4; i++) {
    var n = 900 + (h >> (i * 3)) % 90, dur = 300 + (h >> i) % 1500, rc = (i === 2 && h % 3 === 0) ? 1 : 0;
    u.sessions.push({ago: 12 + i * 47 + h % 30, kind: kinds, key: repo + "#" + n, rc: rc, dur: dur,
      out: rc ? "FAILED" : "ok", acted: "yes", reply: "", peak: null, log: "demo-" + box + "-" + i + ".log", log_unavailable: null});
    u.logs.push("demo-" + box + "-" + i + ".log");
  }
  u.longest = Math.max.apply(null, u.sessions.map(function (x) { return x.dur; }));
  u.avg = Math.round(u.sessions.reduce(function (a, x) { return a + x.dur; }, 0) / u.sessions.length);
  u.today = 2 + h % 6;
  for (var k = 0; k < 22; k++) u.spark.push(Math.round(((h >> (k % 20)) % 100) / 100 * 100) / 100);
  if (st === "working") {
    var p = doing.split(" ");
    u.state = "working"; u.status = "working";
    u.cur = {key: p[1] || "board", kind: p[0] || kinds, start: now - 60 - h % 900, timeout: 2400};
    u.lock = {held: 60 + h % 900, stuck: false, ceiling: 2400, bound: 2460};
    u.queue = [{repo: repo, key: String(900 + h % 99)}];
  } else if (st === "asleep") {
    u.state = "asleep"; u.status = "asleep"; u.reason = "idle"; u.note = "asleep — the host tick wakes it when its board has work";
  } else if (st === "review") {
    /* asleep awaiting review of its one open PR (#1061) */
    u.state = "asleep"; u.status = "asleep"; u.reason = "awaiting-review"; u.note = "asleep — awaiting review of " + doing;
  } else if (st === "silent") {
    u.state = "offline"; u.status = "silent"; u.note = "SILENT — no tick for 1h 06m";
    u.cron = {ok: false, last: demoIso(now - 3960), age: 3960};
  } else if (st === "held") {
    u.state = "held"; u.status = "held"; u.intent = "paused"; u.paused = true; u.note = "paused by operator — resume from the console";
  } else if (st === "auth") {
    u.state = "idle"; u.status = "auth"; u.authfail = ["agent: login needed"]; u.note = "LOGIN NEEDED — log it in from the Vault or box shell " + box;
  }
  return u;
}

/* what the collector derives (WORLD_API.md, the state): each unit's behaviour, plate, hp and seat; each fleet's
   home, members, seats_used, overflow, placed and building; the host's chairs, orphans, world, seats and sections.
   Seats are the collector's: the first triage at the desk, every other member at the lowest free cubicle, kept in
   the layout's seats; a member past the ninth has none (its fleet's overflow). Run again after the store changes
   (the sandbox's own life), so the derived keys never lie about the units. */
function demoPlate(u) {
  var st = u.status || u.state, it = u.intent;
  if (u.hired === "no") return ["", "NOT CREATED"];
  if (u.ping && u.ping.wedged) return ["silent", "UNREACHABLE"];
  if (st === "silent") return ["silent", "SILENT"];
  if (st === "offline" && (it === "stopped" || it === "off-duty")) return ["held", it === "stopped" ? "STOPPED" : "OFF DUTY"];
  if (st === "offline") return ["silent", "SILENT"];
  if (st === "held" || it === "paused") return ["held", "PAUSED"];
  if (st === "stuck") return ["working", "STUCK"];
  if (st === "working") return ["working", ""];
  if (st === "limited") return ["asleep", "LIMITED"];
  if (st === "auth") return ["held", "LOGIN NEEDED"];
  if (st === "asleep") return ["asleep", u.reason === "awaiting-review" ? "IN REVIEW" : ""];
  return ["idle", st === "waiting" ? "WAITING ON A HUMAN" : st === "suppressed" ? "SUPPRESSED" : ""];
}
var DEMO_HP = {silent: 5, held: 60, asleep: 85, idle: 95, working: 100};
function demoDecorate(D) {
  var st = D.state, w = D.world, seats = w.seats = w.seats || {}, byFleet = {};
  (w.buildings || []).forEach(function (b) { byFleet[b.fleet] = b; });
  var home = st.fleets.filter(function (f) { return !f.chair; })[0];
  st.fleets.forEach(function (f) {
    var taken = {}, mine = seats[f.id] = f.chair ? undefined : (seats[f.id] || {}), over = [];
    if (f.chair) delete seats[f.id];
    var live = f.units.map(function (u) { return u.box; });
    if (mine) Object.keys(mine).forEach(function (b) { if (live.indexOf(b) < 0) delete mine[b]; else taken[mine[b]] = b; });
    f.units.forEach(function (u) {
      var p = demoPlate(u), tq = D.train && (D.train.queue || []).filter(function (q) { return q.box === u.box; })[0];
      u.behaviour = tq ? "training" : p[0]; u.plate = tq ? "TRAINING · " + tq.phase : p[1];
      u.hp = u.behaviour && u.hired !== "no" ? (u.plate === "STUCK" ? 50 : DEMO_HP[u.behaviour] || 95) : null;
      if (f.chair) { u.seat = null; return; }
      if (mine[u.box] == null) {
        var s = u.role === "triage" && !taken.desk ? "desk" : null;
        for (var i = 1; !s && i <= 9; i++) if (!taken[i]) s = i;
        if (s) { mine[u.box] = s; taken[s] = u.box; }
      }
      u.seat = mine[u.box] != null ? mine[u.box] : null;
      if (u.seat === null) over.push(u.box);
    });
    f.repo_error = f.repos.length === 1 ? "" : f.repos.length ? "two or more repositories" : "no repository";
    f.home = f === home; f.generated = st.generated; f.members = f.units.length;
    f.seats_used = f.units.filter(function (u) { return u.seat !== null; }).length; f.overflow = over;
    f.placed = !!byFleet[f.id]; f.building = byFleet[f.id] || null;
  });
  st.chairs = {};
  ["planner", "sentinel", "mechanic"].forEach(function (t) {
    var f = st.fleets.filter(function (x) { return x.chair === t; })[0], u = f && f.units[0];
    st.chairs[t] = {fleet: f ? f.id : "", present: !!f, member: u ? u.box : "", staffed: !!u, behaviour: u ? u.behaviour : "", placed: !!byFleet[t]};
  });
  var ids = st.fleets.map(function (f) { return f.id; });
  st.orphans = (w.buildings || []).filter(function (b) { return b.type === "crew" && ids.indexOf(b.fleet) < 0; });
  st.world = {version: w.version, seed: w.seed, biome: w.biome, etag: D.etag, note: ""};
  st.biome = w.biome; st.seed = w.seed; st.seats = seats;
  st.capacity = D.host; st.pressure = D.pressure; st.spend = D.spend; st.policy = D.policy; st.sched = D.policy.sched;
  st.needs = D.queue; st.train = D.train;
  st.activity = D.activity;
  var sec = {at: st.generated, error: ""};
  st.sections = {needs: sec, pressure: sec, spend: sec, policy: sec, host: sec};
  return D;
}

function demoData(now) {
  now = Math.floor(now || Date.now() / 1000);
  var fleets = [], fleetAnswers = {}, roster = {};
  DEMO_FLEETS.forEach(function (F) {
    var units = F[3].map(function (m) { return demoUnit(F[0], F[1], m, now); });
    fleets.push({id: F[0], chair: "", repos: [F[1]], schedule: "on", url: "/f/" + F[0] + "/", stale: false, error: "", units: units});
  });
  DEMO_CHAIRS.forEach(function (C) {
    var u = demoUnit(C[0], C[1], [C[2], C[3], C[2], C[4], C[5]], now);
    fleets.push({id: C[0], chair: C[0], repos: [C[1]], schedule: "on", url: "/f/" + C[0] + "/", stale: false, error: "", units: [u]});
  });
  fleets.forEach(function (f) {
    fleetAnswers[f.id] = {live: true, generated: demoIso(now), version: "crew 0.1.4 (demo)", interval: 60, ping_interval: 10, polling: true, units: f.units};
    roster[f.id] = {etag: "demo-" + f.id, operator: true, agents: ["claude", "codex", "grok", "kimi"],
      roles: f.chair ? [f.chair] : ["builder", "reviewer", "triage"],
      models: {claude: {models: ["opus", "sonnet", "haiku"], default: "opus"}, codex: {models: [], default: ""}, grok: {models: [], default: ""}, kimi: {models: [], default: ""}},
      members: f.units.map(function (u) { return {box: u.box, agent: u.agent, room: u.role, roles: [u.role], model: u.model, size: u.size, from: "", creds: ""}; })};
  });
  var all = [];
  fleets.forEach(function (f) { f.units.forEach(function (u) { all.push(u); }); });
  var memOf = function (u) { return DEMO_PRESET[u.size || "s"][1] * DEMO_GIB; };
  var awake = all.filter(function (u) { return u.status !== "asleep" && u.status !== "silent"; });
  var budget = 88 * DEMO_GIB, awakeBytes = awake.reduce(function (a, u) { return a + memOf(u); }, 0);
  var sched = {
    at: demoIso(now - 140), tick: 212,
    memory: {awake_bytes: awakeBytes, budget_bytes: budget},
    awake: awake.map(function (u) { return {box: u.box, fleet: u.fleet, memory_bytes: memOf(u), by_tick: u.status === "working", class: u.status === "working" ? 1 : 3, priority: 2}; }),
    queue: [
      {position: 1, box: "ceremony-triage", fleet: "ceremony", class: 2, priority: 1, effective: 0, waited: 7, decision: "held", reason: "memory: the budget is full", why: "ready,ceremony#74"},
      {position: 2, box: "box-builder", fleet: "box", class: 2, priority: 2, effective: 2, waited: 3, decision: "held", reason: "memory: the budget is full", why: "ready,box#88"},
      {position: 3, box: "box-codex", fleet: "box", class: 1, priority: 2, effective: 2, waited: 1, decision: "held", reason: "caps: HOST_MAX_RUNNING", why: "review,box#90"}]
  };
  var policyKeys = [
    ["HOST_MEMORY_RESERVE", "8GiB", "file", "an amount like 2GiB"], ["HOST_MEMORY_RESERVE_PCT", "10", "default", "0 to 99"],
    ["HOST_CPU_RATIO_PCT", "200", "default", "50 to 1000, percent of the host's CPUs"], ["HOST_DISK_RESERVE", "20GiB", "default", "an amount like 2GiB"],
    ["HOST_MAX_RUNNING", "14", "file", "empty, or a whole number"], ["HOST_SHARES", "crew=3 site=2", "file", "'<fleet>=<weight> …', weights 1 to 999"],
    ["HOST_AGING_TICKS", "6", "default", "a whole number of ticks"], ["HOST_MIN_STAY_TICKS", "2", "default", "a whole number of ticks"],
    ["HOST_LIMITED_RETRY_S", "3600", "default", "seconds, 100 or more"], ["PLANNER_AUTONOMY", "propose", "default", "propose or direct"],
    ["PLANNER_PLAN_HOUR", "06", "default", "00 to 23"], ["TRUSTED_MINTERS", "", "default", "GitHub logins, comma-separated"],
    ["MECHANIC_AUTONOMY", "propose", "default", "propose or ring1"], ["FLEET_DAILY_TOKENS", "", "default", "'<fleet>=<tokens> …', empty for none"]];
  var policy = {file: "/etc/crew/host.conf",
    keys: policyKeys.map(function (k) { return {key: k[0], value: k[1], source: k[2], hint: k[3]}; }),
    budget: {memory_bytes: budget, cpus: 64, host_memory_bytes: 96 * DEMO_GIB, host_cpus: 32}, sched_dir: "/var/lib/crew/sched", sched: sched};
  /* Needs you: the planner's proposals, a remedy, a finding that needs a person */
  var silent = all.filter(function (u) { return u.status === "silent"; })[0];
  var findings = silent ? [{id: "silent:" + silent.box, kind: "silent", subject: silent.box, fleet: silent.fleet, severity: "critical",
    what: silent.box + " has not ticked for 1h 06m", evidence: "duty.log: last tick " + demoIso(now - 3960), needs_human: true, since: demoIso(now - 3700)}] : [];
  findings.push({id: "spend-spike:site", kind: "spend-spike", subject: "site", fleet: "site", severity: "warn",
    what: "site spent 2.4× its 7-day daily average in the last 24 h", evidence: "tokens 24h 18.2M vs avg 7.6M", needs_human: false, since: demoIso(now - 5200)});
  var planner = {present: true, member: "planner", home: "heavy-duty/log", fleet_url: "/f/planner/",
    proposals: [
      {number: 61, title: "Plan: ship box 0.11 — 3 children (crew, site, ceremony), blocked by heavy-duty/box#88", url: "https://github.com/heavy-duty/log/issues/61", updated: demoIso(now - 1800), closed: "", labels: ["proposal"]},
      {number: 63, title: "Move site#1209 p3 → p1: the G4 window closes Friday", url: "https://github.com/heavy-duty/log/issues/63", updated: demoIso(now - 5400), closed: "", labels: ["proposal"]}],
    approved: [],
    decisions: [
      {number: 58, title: "moved crew#940 p2 → p1: it blocks site#1214", url: "https://github.com/heavy-duty/log/issues/58", updated: demoIso(now - 9000), closed: demoIso(now - 9000), labels: ["decision"]},
      {number: 56, title: "routed site#1211 to crew: the filter needs a crew API", url: "https://github.com/heavy-duty/log/issues/56", updated: demoIso(now - 90000), closed: demoIso(now - 90000), labels: ["decision"]}]};
  var queue = {items: [], errors: [], at: demoIso(now)};
  planner.proposals.forEach(function (p) { queue.items.push({source: "planner", kind: "proposal", ref: p.number, repo: planner.home, title: p.title, url: p.url, at: p.updated, actions: ["approve", "reject"]}); });
  queue.items.push({source: "mechanic", kind: "remedy", ref: 77, repo: "heavy-duty/log", title: "remedy: restart grok-reviewer (diagnosis: silent:grok-reviewer)", url: "https://github.com/heavy-duty/log/issues/77", at: demoIso(now - 600), actions: ["approve", "reject"]});
  findings.forEach(function (f) { if (f.needs_human) queue.items.push({source: "sentinel", kind: f.severity, ref: f.id, title: f.what, url: "", at: f.since, actions: ["dismiss"]}); });
  queue.items.sort(function (a, b) { return a.at < b.at ? 1 : -1; });
  /* spend: tokens and dollars per fleet, member, kind and account */
  function win(tok, usd, ses) { return {"24h": {cache_read: Math.round(tok * .5), cache_write: Math.round(tok * .1), cost_usd: usd, input: Math.round(tok * .3), minutes: ses * 11, output: Math.round(tok * .1), sessions: ses, tokens: tok, unpriced: 0},
    "7d": {cache_read: Math.round(tok * 3.4), cache_write: Math.round(tok * .7), cost_usd: usd * 6.8, input: Math.round(tok * 2), minutes: ses * 75, output: Math.round(tok * .7), sessions: ses * 7, tokens: tok * 6.8, unpriced: 0}}; }
  var byMember = all.map(function (u) { var h = demoHash(u.box), t = (u.status === "working" ? 3e6 : 6e5) + h % 2e6; var w = win(t, Math.round(t / 1e6 * 4.1 * 100) / 100, 2 + h % 9); w.member = u.fleet + "/" + u.box; return w; });
  var byFleet = fleets.map(function (f) { var t = 0, c = 0, s = 0; byMember.forEach(function (m) { if (m.member.indexOf(f.id + "/") === 0) { t += m["24h"].tokens; c += m["24h"].cost_usd; s += m["24h"].sessions; } }); var w = win(t, Math.round(c * 100) / 100, s); w.fleet = f.id; return w; });
  var tot = byFleet.reduce(function (a, f) { return a + f["24h"].tokens; }, 0), cost = byFleet.reduce(function (a, f) { return a + f["24h"].cost_usd; }, 0);
  var daily = [];
  for (var d = 6; d >= 0; d--) { var bf = {}; fleets.forEach(function (f, i) { bf[f.id] = {tokens: Math.round((2 + ((i * 7 + d * 3) % 9)) * 9e5), cost_usd: Math.round((2 + ((i * 7 + d * 3) % 9)) * 370) / 100}; }); daily.push({day: demoIso(now - d * 86400).slice(0, 10), by_fleet: bf}); }
  var spend = {at: demoIso(now), by_fleet: byFleet, by_member: byMember,
    by_kind: [["build", .55], ["review", .3], ["triage", .1], ["plan", .05]].map(function (k) { var w = win(Math.round(tot * k[1]), Math.round(cost * k[1] * 100) / 100, 9); w.kind = k[0]; return w; }),
    by_account: [["claude-max-a", .5, 1, now - 3 * 86400], ["claude-max-b", .2, 0, null], ["codex-pro", .3, 0, null]].map(function (a) { var w = win(Math.round(tot * a[1]), Math.round(cost * a[1] * 100) / 100, 20); w.account = a[0]; w.limit_hits = a[2]; w.last_limit = a[3] ? demoIso(a[3]) : null; return w; }),
    daily: daily, dying_at_launch: [], total: win(tot, Math.round(cost * 100) / 100, 60)};
  var hourly = [];
  for (var hh = 23; hh >= 0; hh--) { var aw = Math.round((40 + 30 * Math.sin(hh / 3)) * DEMO_GIB); hourly.push({hour: demoIso(Math.floor(now / 3600) * 3600 - hh * 3600), awake_bytes: aw, peak_bytes: aw + 6 * DEMO_GIB, budget_bytes: budget, idle_bytes: 6 * DEMO_GIB, held: hh % 5, wait_s: {memory: hh % 4 * 300, cpu: 0, caps: hh % 7 * 60, spend: 0, limited: hh % 9 ? 0 : 1200}}); }
  var pressure = {at: demoIso(now), hours: 24, passes: 288, now: {awake_bytes: awakeBytes, budget_bytes: budget, held: 3},
    contention: {held_box_hours: 9.4, by_cause_s: {memory: 21600, cpu: 0, caps: 5400, spend: 0, limited: 3600}, wake_p50_s: 410, wake_p90_s: 1820, wakes: 64,
      wake_by_class: [{class: 0, name: "attention", n: 6, p50_s: 120, p90_s: 300}, {class: 1, name: "in flight", n: 18, p50_s: 300, p90_s: 900}, {class: 2, name: "ready", n: 31, p50_s: 600, p90_s: 2400}, {class: 3, name: "board", n: 9, p50_s: 1800, p90_s: 5400}], longest_wait_s: 7200},
    capacity: {utilization_avg: .71, utilization_peak: .97, idle_bytes_avg: 6 * DEMO_GIB, evicted: 4, boot_p50_s: 38, boot_p90_s: 71, boots: 64},
    hourly: hourly,
    accounts: [{account: "claude-max-a", tokens_7d: 1.42e8, limit_hits: 1, last_limit: demoIso(now - 3 * 86400), ceiling_tokens: 1.6e8, headroom: .11, limited_hours_7d: 3.5, wasted_24h: 0},
      {account: "claude-max-b", tokens_7d: 5.1e7, limit_hits: 0, last_limit: null, ceiling_tokens: null, headroom: null, limited_hours_7d: 0, wasted_24h: 0},
      {account: "codex-pro", tokens_7d: 8.8e7, limit_hits: 0, last_limit: null, ceiling_tokens: null, headroom: null, limited_hours_7d: 0, wasted_24h: 0}]};
  var host = {host: {cpus: 32, memory_bytes: 96 * DEMO_GIB, memory_available_bytes: 41 * DEMO_GIB, pool: {name: "default", total_bytes: 500 * DEMO_GIB, used_bytes: 212 * DEMO_GIB},
      grant: {cpu: null, memory_bytes: null, disk_bytes: null}},
    allotted: {running: {cpu: 0, memory_bytes: 0}, all: {cpu: 0, memory_bytes: 0}},
    presets: {s: {cpu: 2, memory: "4GiB", disk: "30GiB"}, m: {cpu: 4, memory: "8GiB", disk: "60GiB"}, l: {cpu: 8, memory: "16GiB", disk: "120GiB"}, xl: {cpu: 16, memory: "32GiB", disk: "240GiB"}},
    boxes: all.map(function (u) { var p = DEMO_PRESET[u.size || "s"], run = u.status !== "asleep" && u.status !== "silent";
      return {box: u.box, state: run ? "running" : "stopped", cpu: p[0], memory: p[1] + "GiB", disk: (p[0] * 15) + "GiB", memory_bytes: p[1] * DEMO_GIB, disk_bytes: p[0] * 15 * DEMO_GIB, member: true, want: {cpu: p[0], memory: p[1] + "GiB", disk: (p[0] * 15) + "GiB", source: "role"}, pending: false}; })};
  host.boxes.forEach(function (b) { host.allotted.all.cpu += b.cpu; host.allotted.all.memory_bytes += b.memory_bytes; if (b.state === "running") { host.allotted.running.cpu += b.cpu; host.allotted.running.memory_bytes += b.memory_bytes; } });
  var world = {version: 1, seed: 4106040100 /* PLANET_DEMO = bldSeed("fleet-world-demo") */, biome: "dust",
    buildings: DEMO_LAYOUT.map(function (b) { var f = DEMO_FLEETS.filter(function (F) { return F[0] === b[1]; })[0];
      var o = {type: b[0], fleet: b[1], x: b[2], z: b[3], rot: 0, built_at: demoIso(now - 30 * 86400)}; if (f) o.color = f[2]; return o; }),
    seats: {}};
  var state = {live: true, generated: demoIso(now), version: "crew 0.1.4 (demo)", host: {name: "demo-host"},
    fleets: fleets, job: {current: null}, interval: 60, ping_interval: 10};
  /* the merged activity feed (/api/world/activity's items): the newest sessions of every member */
  var activity = [];
  all.forEach(function (u) { u.sessions.slice(0, 2).forEach(function (x) {
    activity.push({at: demoIso(now - x.ago * 60), source: "session", fleet: u.fleet, box: u.box,
      text: x.kind + " " + x.key + " · " + x.out, level: x.rc ? "bad" : "info"}); }); });
  activity.sort(function (a, b) { return a.at < b.at ? 1 : a.at > b.at ? -1 : 0; });
  activity = activity.slice(0, 50);
  return demoDecorate({state: state, activity: activity, world: world, etag: "demo", queue: queue, sentinel: {findings: findings, cleared: []}, planner: planner,
    policy: policy, spend: spend, pressure: pressure, host: host,
    jobs: {fleet: "", current: null, recent: [], verbs: ["create", "down", "hire", "resize", "up", "upgrade"]},
    train: {queue: [], stopped: null, done: []}, fleet: fleetAnswers, roster: roster,
    flow: {at: demoIso(now), days: 7, repos: [], total: {merged: 23, lead_p50_s: 41000, lead_p90_s: 180000, open_p50_s: 52000, rounds_avg: 1.6, ci_p50_s: 540, cost_per_merged_usd: 4.2}}});
}
