#!/usr/bin/env node
/* fleet-floor/test/world-fixture.js — build (or check) the world's API fixture.
 *
 *   node fleet-floor/test/world-fixture.js          rewrite test/fixtures/world-state.json
 *   node fleet-floor/test/world-fixture.js --check  exit 1 when the committed file is stale
 *
 * The fixture is a bundle keyed by route: every answer the world page reads,
 * shaped exactly as the collector serves it (doc 09 §4.1 plus the HUD's own
 * endpoints from main: the queue for Needs you, the policy with the
 * scheduler's queue, spend, pressure, the planner, the sentinel, the host).
 * It is the in-app demo's dataset (src/world/demo.js, built at a fixed clock)
 * plus the edge cases a live host can serve and a demo never shows: a fleet
 * with two repositories, a multi-role and an unknown-role roster line, a box
 * not hired yet, a stale child floor, a layout building whose fleet is gone.
 * Generated, never hand-edited: the demo and the fixture cannot drift. */
"use strict";
const fs = require("fs"), path = require("path"), vm = require("vm");
const HERE = __dirname, OUT = path.join(HERE, "fixtures", "world-state.json");
const ctx = {Math, Date, JSON, Object, Array, String, Number};
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(path.join(HERE, "..", "src", "world", "demo.js"), "utf8"), ctx);
const NOW = 1796464800; /* 2026-12-05T10:00:00Z, fixed so the file is deterministic */
const D = ctx.demoData(NOW);
const iso = (s) => new Date(s * 1000).toISOString().replace(/\.\d+Z$/, "Z");

/* the edge cases */
const st = D.state;
const crew = st.fleets.find((f) => f.id === "crew");
const fresh = ctx.demoUnit("crew", "heavy-duty/crew", ["crew-builder-2", "claude", "builder", "idle"], NOW);
Object.assign(fresh, {hired: "no", note: "not hired — crew hire crew-builder-2", sessions: [], logs: []});
crew.units.push(fresh);
const legacy = {id: "legacy", chair: "", repos: ["heavy-duty/rig", "heavy-duty/cast"], schedule: "on", url: "/f/legacy/",
  stale: true, error: "child floor did not answer in 5s", units: [
    Object.assign(ctx.demoUnit("legacy", "heavy-duty/rig", ["legacy-multi", "claude", "builder", "idle"], NOW),
      {role: null, roles: ["builder", "reviewer"], role_error: "multi-role", room: "builder,reviewer"}),
    Object.assign(ctx.demoUnit("legacy", "heavy-duty/rig", ["legacy-odd", "kimi", "builder", "idle"], NOW),
      {role: null, roles: ["foreman"], role_error: "unknown-role", room: "foreman"})]};
st.fleets.splice(4, 0, legacy);
/* the job slot as the collector serves it (WORLD_API.md): started in epoch seconds, its step, last line, running */
st.job = {current: {id: "job-0193", verb: "create", fleet: "crew", box: "crew-builder-2", plan: "", argv: ["crew", "--fleet", "crew", "up", "crew-builder-2"],
  started: NOW - 95, step: "creating the box", actor: "op", elapsed: 95, last: "creating the box: incus launch crew-builder-2", running: true}};
const world = D.world;
world.buildings.push({type: "crew", fleet: "gone", x: 80, z: -8, rot: 0, color: "#ff2457", built_at: iso(NOW - 86400 * 9)});
world.seats = {crew: {"claude-triage": "desk", "claude-builder": 1, "claude-reviewer": 2, "codex-builder": 3,
  "codex-reviewer": 4, "grok-reviewer": 5, "kimi-reviewer": 6, "crew-builder-2": 7}};
const train = D.train = {queue: [{id: "t-0007", fleet: "crew", role: "builder", agent: "claude", model: "opus", size: "m", pool: "",
  box: "crew-builder-2", seat: 7, actor: "op", at: iso(NOW - 120), phase: "creating", place: 0,
  job: "job-0193", last: "creating the box: incus launch crew-builder-2", elapsed: 95, error: ""}],
  stopped: null, done: [{id: "t-0006", fleet: "site", role: "builder", agent: "codex", model: "", size: "m", pool: "",
  box: "site-builder-2", seat: 4, actor: "op", at: iso(NOW - 7200), phase: "trained", place: 0,
  job: "job-0188", last: "trained", elapsed: 412, error: ""}]};
/* derive again (behaviour, plate, hp, seat, the fleets' and the host's keys) over the edge cases */
ctx.demoDecorate(D);
/* world.sh compares this state's keys and types with a live answer on a test host with other fleets: it reads the
   maps keyed by fleet or box (seats, spend.daily[].by_fleet, by_role…) as maps, not as schemas, and a seat as its
   "desk" | 1..9 union, so the state carries every section as the demo serves it. The fleet with no triage comes
   first, so the unit the check samples has a cubicle number. */
const fxState = Object.assign({}, st);
fxState.fleets = st.fleets.filter((f) => f.id === "box").concat(st.fleets.filter((f) => f.id !== "box"));

const fleetRoutes = {};
for (const f of st.fleets) {
  fleetRoutes["/f/" + f.id + "/api/fleet"] = {live: true, generated: st.generated, version: st.version,
    interval: 60, ping_interval: 10, polling: true, units: f.units};
}
const bundle = Object.assign({
  "_": "fleet-floor/test/world-fixture.js writes this file; regenerate it rather than editing it",
  "/api/world/state": fxState,
  "/api/world": {world: world, etag: "3f7c1e0b9a2d4c61", note: ""},
  "/api/world/activity": {items: D.activity, cursor: D.activity[0].at},
  "/api/world/train": train,
  "/api/queue": D.queue,
  "/api/sentinel": D.sentinel,
  "/api/planner": D.planner,
  "/api/policy": D.policy,
  "/api/spend": D.spend,
  "/api/pressure": D.pressure,
  "/api/host": D.host,
  "/api/jobs": Object.assign({}, D.jobs, {current: st.job.current}),
  "/api/flow": D.flow
}, fleetRoutes);
const text = JSON.stringify(bundle, null, 1) + "\n";
if (process.argv.includes("--check")) {
  const have = fs.existsSync(OUT) ? fs.readFileSync(OUT, "utf8") : "";
  if (have !== text) { console.error("world-state.json is stale: run node fleet-floor/test/world-fixture.js"); process.exit(1); }
  console.log("world-state.json is fresh");
} else {
  fs.writeFileSync(OUT, text);
  console.log("wrote " + path.relative(process.cwd(), OUT) + " (" + text.length + " bytes)");
}
