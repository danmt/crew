#!/usr/bin/env python3
"""The push channel (#1046, A16 A13 A17 A19), in-process: the event log's ids,
retention and resume; the streams' bounds (how many, how far behind, the
reset); the collector's diffs over what crew records; a fleet's traffic and
its lanes; and the /api/v1 routes through the floor's own handler, behind
its auth. floor/world.sh reads the same routes off a running front."""

import base64
import http.client
import json
import os
import shutil
import socket
import sys
import tempfile
import threading
import time
from http.server import ThreadingHTTPServer

TMP = tempfile.mkdtemp(prefix="crew-events-")
os.environ["CREW_HOST_STATE_DIR"] = os.path.join(TMP, "state")
os.environ["CREW_ENGINE_DIR"] = os.path.join(TMP, "state", "engine")
os.environ["CREW_CONFIG_DIR"] = os.path.join(TMP, "config")
os.environ["CREW_FLEETS_DIR"] = os.path.join(TMP, "fleets")
os.environ["CREW_ETC_DIR"] = os.path.join(TMP, "etc")
os.environ["CREW_DATA_DIR"] = os.path.join(TMP, "data")
os.environ["CREW_EVENTS_HEARTBEAT_S"] = "1"
for _k in ("FLOOR_FIXTURE", "FLOOR_TEST_FIXTURE", "CREW_FLOOR_ROSTER", "CREW_FLOOR_STORE", "CREW_EVENTS_DB"):
    os.environ.pop(_k, None)
os.makedirs(os.environ["CREW_CONFIG_DIR"])
with open(os.path.join(os.environ["CREW_CONFIG_DIR"], "fleet.roster"), "w") as f:
    f.write("a-build claude builder\n")
with open(os.path.join(os.environ["CREW_CONFIG_DIR"], "fleet.conf"), "w") as f:
    f.write("FLEET_HUMAN=fixture\nFLEET_REPO=acme/site\n")

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "server"))
from floor import engine, feed, traffic, world  # noqa: E402

passed, failures = 0, []


def t(name, want, got):
    global passed
    if want == got:
        passed += 1
        print("ok   %s" % name)
    else:
        failures.append(name)
        print("FAIL %s  — expected [%r] got [%r]" % (name, want, got))


def ev(kind="unit", **kw):
    return dict({"kind": kind, "fleet": "alpha", "box": "a-build", "sev": "info",
                 "subject": {"kind": "unit", "id": "alpha/a-build"}, "repeat": "r", "payload": {"n": 1}}, **kw)


class Clock:
    def __init__(self, t0=1_765_000_000.0):
        self.t = t0

    def __call__(self):
        return self.t


try:
    # --- the log: ids, persistence, the envelope --------------------------------------
    db = os.path.join(TMP, "feed", "events.sqlite")
    clk = Clock()
    lg = feed.Log(db, retain_s=3600, retain_max=1000, clock=clk)
    t("log: made on disk", (True, True), (lg.persisted, os.path.exists(db)))
    first = lg.append([ev(), ev(kind="queue")])
    t("log: ids start at the creation time in ms and rise by one",
      [int(clk.t * 1000) + 1, int(clk.t * 1000) + 2], [e["id"] for e in first])
    t("log: every event carries the envelope",
      ["at", "box", "fleet", "id", "kind", "payload", "repeat", "sev", "subject"], sorted(first[0]))
    t("log: a severity outside the three is info", "info", lg.append([ev(sev="loud")])[0]["sev"])
    last = first[-1]["id"] + 1
    lg.conn.close()
    lg = feed.Log(db, retain_s=3600, retain_max=1000, clock=clk)
    t("log: ids are stable across a restart (the next follows the last)", last + 1, lg.append([ev()])[0]["id"])
    evs, why = lg.since(first[0]["id"])
    t("log: resume answers every event after the id, in order", ([first[1]["id"], last, last + 1], ""),
      ([e["id"] for e in evs], why))
    t("log: resume from the last id answers nothing, no reset", ([], ""), lg.since(last + 1))
    t("log: what was stored reads back whole", (first[1]["kind"], first[1]["payload"], first[1]["subject"]),
      (evs[0]["kind"], evs[0]["payload"], evs[0]["subject"]))

    # --- the reset: an id the log cannot resume from --------------------------------------
    t("reset: an id past the last (another log) is a reset", True, "made again" in lg.since(last + 50)[1])
    t("reset: an id that is not a number is a reset", True, "not an id" in lg.since("abc")[1])
    t("reset: an id older than the log is a reset", True, "no longer kept" in lg.since(first[0]["id"] - 10)[1])
    many = lg.append([ev() for _ in range(30)])
    t("reset: more than REPLAY_MAX behind is a reset, never an unbounded replay", True,
      "more than 10 events" in lg.since(first[0]["id"], limit=10)[1])
    t("reset: exactly REPLAY_MAX behind still replays", (10, ""),
      (len(lg.since(many[-11]["id"], limit=10)[0]), lg.since(many[-11]["id"], limit=10)[1]))

    # --- retention: by age and by count; the pruned range resets ------------------------
    small = feed.Log(os.path.join(TMP, "small.sqlite"), retain_s=100, retain_max=5, clock=clk)
    got = small.append([ev() for _ in range(8)])
    oldest, lastid, pruned = small.bounds()
    t("retention: at most RETAIN_MAX rows are kept", (got[3]["id"], got[-1]["id"]), (oldest, lastid))
    t("retention: the pruned range is remembered", got[2]["id"], pruned)
    t("retention: a resume from inside the pruned range is a reset", True, "no longer kept" in small.since(got[1]["id"])[1])
    t("retention: a resume from the last pruned id replays the rest", ([e["id"] for e in got[3:]], ""),
      ([e["id"] for e in small.since(got[2]["id"])[0]], small.since(got[2]["id"])[1]))
    clk.t += 101
    later = small.append([ev()])
    t("retention: events older than RETAIN_S are pruned", (later[0]["id"], later[0]["id"]), small.bounds()[:2])
    t("retention: so a resume from inside them is a reset", True, "no longer kept" in small.since(got[-2]["id"])[1])
    t("retention: a resume from the last one pruned misses nothing, so replays", ([later[0]["id"]], ""),
      ([e["id"] for e in small.since(got[-1]["id"])[0]], small.since(got[-1]["id"])[1]))

    unwritable = os.path.join(TMP, "ro")
    os.makedirs(unwritable)
    with open(os.path.join(unwritable, "feed"), "w") as fh:
        fh.write("a file, not a directory")
    mem = feed.Log(os.path.join(unwritable, "feed", "events.sqlite"), clock=clk)
    t("log: an unwritable state dir keeps the log in memory and says so", (False, True),
      (mem.persisted, mem.append([ev()])[0]["id"] > int(clk.t * 1000) - 1))

    # --- the hub: how many streams, how far behind ---------------------------------------
    hub = feed.Hub(max_streams=2, buffer=3)
    a, b = hub.open(), hub.open()
    t("streams: MAX_STREAMS are opened", (True, True), (a is not None, b is not None))
    t("streams: one more is refused", None, hub.open())
    hub.close(a)
    c = hub.open()
    t("streams: a closed stream frees its place", True, c is not None)
    hub.close(c)
    hub.publish([{"id": 1}, {"id": 2}])
    t("buffer: a stream within its buffer takes what was published", ([1, 2], False),
      ([e["id"] for e in hub.take(b, 0.01)[0]], b.dropped))
    hub.publish([{"id": 3}, {"id": 4}])
    hub.publish([{"id": 5}, {"id": 6}])
    t("buffer: a stream past its buffer is dropped, its buffer freed", (True, 0, 1), (b.dropped, len(b.q), hub.drops))
    t("buffer: take says it was dropped", True, hub.take(b, 0.01)[1])
    d = feed.Hub(max_streams=2, buffer=3)
    s1, s2 = d.open(), d.open()
    d.publish([{"id": 1}, {"id": 2}])
    d.take(s1, 0.01)
    d.publish([{"id": 3}, {"id": 4}])
    t("buffer: only the slow one is dropped", (False, True), (s1.dropped, s2.dropped))

    # --- the collector's diffs ---------------------------------------------------------
    u0 = [{"box": "a-build", "status": "idle", "hired": "yes", "behaviour": "idle", "plate": "", "role": "builder"}]
    evs, seen = feed.diff_units("alpha", None, u0)
    t("units: the first sight records and says nothing", ([], ["a-build"]), (evs, sorted(seen)))
    t("units: no change, no event", [], feed.diff_units("alpha", seen, u0)[0])
    u1 = [dict(u0[0], behaviour="working", status="working", cur={"kind": "build", "key": "acme/site#7", "start": 1})]
    evs, seen2 = feed.diff_units("alpha", seen, u1)
    t("units: a change is one unit event, naming what changed",
      ("unit", "alpha", "a-build", "changed", ["behaviour", "session", "status"], "build acme/site#7"),
      (evs[0]["kind"], evs[0]["fleet"], evs[0]["box"], evs[0]["payload"]["op"], evs[0]["payload"]["changed"],
       evs[0]["payload"]["session"]))
    t("units: a stuck plate is a warning", "warning",
      feed.diff_units("alpha", seen, [dict(u0[0], plate="STUCK")])[0][0]["sev"])
    evs, _ = feed.diff_units("alpha", seen2, [])
    t("units: a member gone is removed", ("removed", "info"), (evs[0]["payload"]["op"], evs[0]["sev"]))

    q0 = [{"source": "planner", "kind": "proposal", "ref": 12, "title": "x"}]
    _, qs = feed.diff_queue(None, q0)
    evs, qs2 = feed.diff_queue(qs, q0 + [{"source": "sentinel", "kind": "critical", "ref": "silent:b", "title": "y"}])
    t("queue: an item added is one event, its id source:ref", ("queue", "add", "sentinel:silent:b", "critical"),
      (evs[0]["kind"], evs[0]["payload"]["op"], evs[0]["subject"]["id"], evs[0]["sev"]))
    evs, _ = feed.diff_queue(qs2, [])
    t("queue: items resolved are events too", ["planner:12", "sentinel:silent:b"],
      sorted(e["payload"]["id"] for e in evs if e["payload"]["op"] == "resolve"))

    rec = {"id": "j1", "fleet": "alpha", "verb": "up", "box": "a-build", "state": "running", "step": "starting",
           "rc": None, "started": 1, "ended": None, "actor": "op", "plan": False, "argv": ["up"], "floor_pid": 1}
    _, js = feed.diff_job(None, rec)
    evs, js = feed.diff_job({"id": "j0", "state": "done", "step": ""}, rec)
    t("job: a job starting is a job event", ("job", "started", "j1"), (evs[0]["kind"], evs[0]["payload"]["op"], evs[0]["subject"]["id"]))
    t("job: no floor pid leaves the host", False, "floor_pid" in evs[0]["payload"])
    evs, _ = feed.diff_job(js, dict(rec, state="failed", rc=1, step="finished: exit 1"))
    t("job: a failed end is a warning", ("ended", "warning"), (evs[0]["payload"]["op"], evs[0]["sev"]))

    slog = os.path.join(TMP, "log.jsonl")
    with open(slog, "w") as fh:
        fh.write(json.dumps({"at": "2026-12-14T09:00:00Z", "event": "opened", "id": "silent:old", "what": "old"}) + "\n")
    evs, ss = feed.read_sentinel_log(None, slog)
    t("alerts: the first sight starts at the end of the log", [], evs)
    with open(slog, "a") as fh:
        fh.write(json.dumps({"at": "2026-12-14T10:00:00Z", "event": "opened", "id": "silent:b", "what": "b is silent"}) + "\n")
        fh.write(json.dumps({"at": "2026-12-14T10:05:00Z", "event": "cleared", "id": "silent:old", "what": "old"}) + "\n")
        fh.write('{"at": "2026-12-14T10:06:00Z", "event": "op')   # a line still being written
    evs, ss = feed.read_sentinel_log(ss, slog, {"silent:b": {"severity": "critical", "fleet": "alpha", "kind": "silent"}})
    t("alerts: opened and cleared, with the finding's severity and fleet",
      [("alert", "opened", "critical", "alpha", "silent:b", "2026-12-14T10:00:00Z"),
       ("alert", "cleared", "info", "", "silent:old", "2026-12-14T10:05:00Z")],
      [(e["kind"], e["payload"]["event"], e["sev"], e["fleet"], e["repeat"], e["at"]) for e in evs])
    with open(slog, "a") as fh:
        fh.write('en", "id": "silent:c"}\n')
    evs, ss = feed.read_sentinel_log(ss, slog)
    t("alerts: a half-written line is read whole on the next pass", ["silent:c"], [e["subject"]["id"] for e in evs])

    a0 = [{"at": "2026-12-14T10:00:00Z", "source": "job", "fleet": "alpha", "box": "", "text": "one", "level": "info"}]
    _, acur = feed.diff_activity(None, a0)
    a1 = a0 + [{"at": "2026-12-14T10:00:00Z", "source": "roster", "fleet": "alpha", "box": "", "text": "two", "level": "bad"},
               {"at": "2026-12-14T10:00:01Z", "source": "session", "fleet": "alpha", "box": "b", "text": "s", "level": "info"}]
    evs, acur = feed.diff_activity(acur, a1)
    t("activity: a line in the cursor's own second is new once, sessions are the units'", [("two", "warning")],
      [(e["payload"]["text"], e["sev"]) for e in evs])
    t("activity: and not again", [], feed.diff_activity(acur, a1)[0])

    from floor import store as fleet_store
    sp = os.path.join(TMP, "fleets", "alpha", "store", "fleet.sqlite")
    conn = fleet_store.connect(sp)
    conn.execute("INSERT INTO events(at, kind, box, msg_id, type, verdict) VALUES('2026-12-14T10:00:00Z','bus-message','a-build','m1','rerun','accepted')")
    _, cur = feed.read_store("alpha", sp, None)
    conn.execute("INSERT INTO events(at, kind, box, msg_id, type, verdict, reason) VALUES('2026-12-14T10:01:00Z','bus-message','a-build','m2','ask','rejected','too many')")
    conn.execute("INSERT INTO events(at, kind, box, msg_id, type, verdict) VALUES('2026-12-14T10:02:00Z','ask-answer','a-build','m0','ask','answered')")
    conn.execute("INSERT INTO events(at, kind, box, msg_id, type, verdict) VALUES('2026-12-14T10:03:00Z','bus-message','a-build','m3','rerun','accepted')")
    conn.close()
    evs, cur2 = feed.read_store("alpha", sp, cur)
    t("bus: the store's rows past the cursor, an ask's as ask, the rest as bus",
      [("ask", "warning"), ("ask", "info"), ("bus", "info")], [(e["kind"], e["sev"]) for e in evs])
    t("bus: the cursor moves to the last row read", cur + 3, cur2)
    t("bus: the first sight starts at the end", [], feed.read_store("alpha", sp, None)[0])

    # --- traffic: the lane, the reads, the budget --------------------------------------
    R = {"full_name": "acme/site"}
    lanes = [
        ({"path": "dynamic/pages/pages-build-deployment", "event": "dynamic", "repository": R}, "hosted"),
        ({"path": ".github/workflows/ci.yml", "event": "pull_request", "repository": R}, "untrusted"),
        ({"path": ".github/workflows/deploy.yml", "event": "pull_request_target", "repository": R}, "untrusted"),
        ({"path": ".github/workflows/ci.yml", "event": "push", "repository": R,
          "head_repository": {"full_name": "fork/site"}}, "untrusted"),
        ({"path": ".github/workflows/deploy-prod.yml", "event": "push", "repository": R}, "deploy"),
        ({"path": ".github/workflows/x.yml", "name": "Deploy site", "event": "workflow_dispatch", "repository": R}, "deploy"),
        ({"path": ".github/workflows/x.yml", "event": "deployment", "repository": R}, "deploy"),
        ({"path": ".github/workflows/release.yml", "event": "push", "repository": R}, "release"),
        ({"path": ".github/workflows/ci.yml", "event": "release", "repository": R}, "release"),
        ({"path": ".github/workflows/ci.yml", "event": "push", "head_branch": "v1.2.3", "repository": R}, "release"),
        ({"path": ".github/workflows/ci.yml", "event": "push", "head_branch": "main", "repository": R}, "trusted"),
        ({"path": ".github/workflows/nightly.yml", "event": "schedule", "repository": R}, "trusted"),
    ]
    t("lanes: each run's lane from its own facts", [w for _r, w in lanes], [traffic.lane(r)[0] for r, _w in lanes])
    t("lanes: every lane is one the contract names", True, all(traffic.lane(r)[0] in traffic.LANES for r, _w in lanes))

    pulls = [{"number": 7, "head": {"sha": "abc", "ref": "feat"}, "base": {"ref": "main"}, "draft": False,
              "labels": [{"name": "release"}], "created_at": "c", "updated_at": "u", "html_url": "h"},
             {"number": 8, "head": {"sha": "def", "ref": "wip"}, "base": {"ref": "main"}, "draft": True, "labels": []}]
    runs = {"workflow_runs": [
        {"id": 101, "name": "ci", "path": ".github/workflows/ci.yml", "event": "pull_request", "status": "completed",
         "conclusion": "failure", "head_sha": "abc", "head_branch": "feat", "created_at": "q", "run_started_at": "s",
         "updated_at": "e", "pull_requests": [], "repository": R},
        {"id": 102, "name": "deploy", "path": ".github/workflows/deploy.yml", "event": "push", "status": "in_progress",
         "conclusion": None, "head_sha": "zzz", "head_branch": "main", "created_at": "q2", "run_started_at": "s2",
         "updated_at": "u2", "pull_requests": [], "repository": R}]}
    rels = [{"id": 9, "tag_name": "v1.0.0", "draft": False, "prerelease": False, "created_at": "c", "published_at": "p"}]
    calls = []
    answers = {"runs": (200, runs, "e-runs"), "pulls": (200, pulls, "e-pulls"), "releases": (200, rels, "e-rel")}

    def fake_get(path, tok, etag, timeout):
        what = "runs" if "/actions/runs" in path else "pulls" if "/pulls" in path else "releases"
        calls.append((what, etag))
        if etag and etag == answers[what][2]:
            return 304, None, etag
        return answers[what]

    tclk = Clock()
    tr = traffic.Traffic("alpha", repos=lambda: ["acme/site"], token=lambda repo: "tok", get=fake_get,
                         clock=tclk, per_hour=5, releases_every=3)
    tr.round()
    snap = tr.snapshot()
    t("traffic: one read each of runs, pull requests and releases", ["runs", "pulls", "releases"], [c[0] for c in calls])
    r101 = [r for r in snap["runs"] if r["id"] == 101][0]
    t("traffic: a run's fields", ("alpha", "acme/site", 7, "untrusted", "done", False, "q", "s", "e"),
      (r101["fleet"], r101["repo"], r101["pr"], r101["lane"], r101["state"], r101["ok"], r101["queued"],
       r101["started"], r101["ended"]))
    r102 = [r for r in snap["runs"] if r["id"] == 102][0]
    t("traffic: a running run has no end and no verdict", ("running", None, None), (r102["state"], r102["ok"], r102["ended"]))
    t("traffic: pull requests in flight, a draft as such", [(7, "abc", "open", True), (8, "def", "draft", False)],
      [(p["number"], p["head"], p["state"], p["release"]) for p in snap["prs"]])
    t("traffic: deploys are the deploy lane's runs", [102], [r["id"] for r in snap["deploys"]])
    t("traffic: releases with their times", [("v1.0.0", "c", "p")], [(r["tag"], r["created"], r["published"]) for r in snap["releases"]])
    calls.clear()
    tr.round()
    t("traffic: the next round asks with the ETags, and a 304 keeps the cache",
      ([("runs", "e-runs"), ("pulls", "e-pulls")], 2, 304), (calls, len(tr.snapshot()["prs"]), tr.snapshot()["reads"]["runs"]["status"]))
    t("traffic: a 304 is not counted against the budget", 3, tr.snapshot()["budget"]["used"])
    answers["runs"] = (200, runs, "e-runs-2")
    answers["pulls"] = (200, pulls, "e-pulls-2")
    calls.clear()
    tr.round()
    tr.round()
    b_ = tr.snapshot()["budget"]
    t("traffic: past READS_PER_HOUR the lists are not read, and that is said", (5, True), (b_["used"], b_["held"] > 0))
    t("traffic: what was cached is still served", 2, len(tr.snapshot()["runs"]))
    tclk.t += 3601
    calls.clear()
    tr.round()
    t("traffic: an hour later the budget has room again", True, len(calls) >= 2)
    none = traffic.Traffic("alpha", repos=lambda: ["acme/site"], token=lambda repo: None, get=fake_get)
    calls.clear()
    none.round()
    t("traffic: no App, no read, and the answer says why", ("none", [], True),
      (none.snapshot()["source"], calls, "engine App" in none.snapshot()["error"]))
    fail = traffic.Traffic("alpha", repos=lambda: ["acme/site"], token=lambda repo: "tok",
                           get=lambda *a: (_ for _ in ()).throw(engine.EngineError("unreachable")))
    fail.round()
    t("traffic: GitHub unreachable keeps the cache and names the failure", "unreachable",
      fail.snapshot()["reads"]["runs"]["error"])

    s0 = tr.snapshot()
    _, tw = feed.diff_traffic("alpha", None, s0)
    s1 = json.loads(json.dumps(s0))
    s1["runs"][1].update(state="done", conclusion="success", ok=True)
    s1["prs"] = [dict(s1["prs"][0], head="new")]
    evs, _ = feed.diff_traffic("alpha", tw, s1)
    t("ci: a run's state, a pull request's head, a pull request gone",
      [("run", "102", "run"), ("pr", "7", "head"), ("pr", "8", "gone")],
      [(e["subject"]["kind"], e["subject"]["id"], e["payload"]["op"]) for e in evs])
    t("ci: every one is kind ci", {"ci"}, {e["kind"] for e in evs})
    t("ci: traffic that was not read is no change", ([], tw), feed.diff_traffic("alpha", tw, {"source": "none"}))

    # --- the routes, through the floor's own handler ----------------------------------
    from floor import server as floor_server  # noqa: E402
    H = floor_server.Handler
    H.auth_token = base64.b64encode(b"operator:pw").decode()
    H.auth_user = "operator"
    H.children = object()           # the front
    world.Ctx.children = None
    feed.FEED = feed.Feed(feed.Log(os.path.join(TMP, "live.sqlite")), feed.Hub(max_streams=2, buffer=4))
    F = feed.FEED
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    srv.daemon_threads = True
    # A client the test drops mid-request is the point, not a fault to print.
    _herr = srv.handle_error
    srv.handle_error = lambda req, addr: None if isinstance(sys.exc_info()[1], ConnectionError) else _herr(req, addr)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    AUTH = {"Authorization": "Basic " + H.auth_token}

    def get(path, headers=None, auth=True):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        c.request("GET", path, headers=dict(AUTH if auth else {}, **(headers or {})))
        r = c.getresponse()
        body = r.read()
        c.close()
        return r.status, dict(r.getheaders()), body

    def stream(headers=None, path="/api/v1/events"):
        s = socket.create_connection(("127.0.0.1", port), timeout=5)
        h = "".join("%s: %s\r\n" % kv for kv in dict(AUTH, **(headers or {})).items())
        s.sendall(("GET %s HTTP/1.1\r\nHost: x\r\n%s\r\n" % (path, h)).encode())
        return s, s.makefile("rb")

    def frames(f, n, timeout=5):
        """The next N data frames (parsed), skipping comments and retry."""
        out, cur, end = [], {}, time.time() + timeout
        while len(out) < n and time.time() < end:
            line = f.readline()
            if not line:
                break
            line = line.decode().rstrip("\r\n")
            if line == "" and cur:
                out.append(cur)
                cur = {}
            elif line.startswith("id: "):
                cur["sse_id"] = line[4:]
            elif line.startswith("data: "):
                cur.update(json.loads(line[6:]))
        return out

    def headers_of(f):
        st = f.readline().decode()
        hs = {}
        while True:
            line = f.readline().decode().rstrip("\r\n")
            if not line:
                break
            k, _, v = line.partition(": ")
            hs[k.lower()] = v
        return st.split()[1], hs

    t("routes: every /api/v1 route is behind auth", [401, 401, 401, 401, 401],
      [get(p, auth=False)[0] for p in ("/api/v1/events", "/api/v1/events/log", "/api/v1/heartbeat",
                                       "/api/v1/traffic", "/api/v1/version")])
    st, _h, body = get("/api/v1/version")
    v = json.loads(body)
    t("version: v1, the floor's version, the routes and kinds", (200, "v1", True, True),
      (st, v["api"], "/api/v1/events" in v["routes"], "ci" in v["kinds"]))
    st, _h, body = get("/api/v1/heartbeat")
    hb = json.loads(body)
    t("heartbeat: the envelope, kind heartbeat, with server time, host up and the last id",
      (200, "heartbeat", True, True, F.last_id()),
      (st, hb["kind"], hb["payload"]["host"]["up"], isinstance(hb["payload"]["now"], float), hb["payload"]["last_id"]))
    t("routes: an unknown v1 path is 404, a write 405", (404, 405),
      (get("/api/v1/nope")[0], (lambda c: (c.request("POST", "/api/v1/version", body=b"{}", headers=AUTH),
                                           c.getresponse().status)[1])(http.client.HTTPConnection("127.0.0.1", port, timeout=5))))
    t("routes: an unknown kind is refused", 400, get("/api/v1/events?kinds=weather")[0])

    base = F.emit([ev(), ev(kind="queue", fleet="beta")])
    s1, f1 = stream({"Last-Event-ID": str(base[0]["id"])})
    code, hs = headers_of(f1)
    t("stream: 200, text/event-stream, never cached, closed after", ("200", "text/event-stream; charset=utf-8", "no-store", "close"),
      (code, hs.get("content-type"), hs.get("cache-control"), hs.get("connection")))
    fr = frames(f1, 2)
    t("stream: a resume replays what came after Last-Event-ID, then a heartbeat",
      [("queue", str(base[1]["id"])), ("heartbeat", None)], [(x["kind"], x.get("sse_id")) for x in fr])
    live = F.emit([ev(kind="alert", sev="critical")])
    fr = frames(f1, 1)
    t("stream: a new event arrives live, with its id", [("alert", str(live[0]["id"]), "critical")],
      [(x["kind"], x.get("sse_id"), x["sev"]) for x in fr])
    fr = frames(f1, 1, timeout=3)
    t("stream: a heartbeat every HEARTBEAT_S, with no id (it moves no resume)", [("heartbeat", None, live[0]["id"])],
      [(x["kind"], x.get("sse_id"), x["payload"]["last_id"]) for x in fr])

    s2, f2 = stream({"Last-Event-ID": "1"}, path="/api/v1/events?kinds=queue")
    headers_of(f2)
    fr = frames(f2, 1)
    t("stream: an id the log never gave is a reset carrying the last id",
      [("reset", str(F.last_id()), F.last_id())], [(x["kind"], x.get("sse_id"), x["payload"]["last_id"]) for x in fr])
    s3, f3 = stream()
    code3, hs3 = headers_of(f3)
    t("cap: past MAX_STREAMS a stream is 503 with Retry-After", ("503", "5"), (code3, hs3.get("retry-after")))
    f3.close()
    s3.close()
    F.emit([ev(fleet="beta")])
    fr = frames(f2, 2, timeout=3)
    t("stream: ?kinds= filters (a unit is not sent to a queue stream)", ["heartbeat"], [x["kind"] for x in fr][:1])

    # The file makefile() returned holds the socket open too: close both,
    # or the server never sees the client go.
    f2.close()
    s2.close()
    deadline = time.time() + 5
    while time.time() < deadline and F.hub.count() != 1:
        time.sleep(0.05)
    t("threads: a client that goes away is let go within a heartbeat", 1, F.hub.count())

    # The slow one: a client that stops reading, with a small receive buffer,
    # so the server's write blocks and its buffer fills. It is dropped; the
    # stream that reads is not held back.
    threads0 = threading.active_count()
    slow = socket.socket()
    slow.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
    slow.settimeout(5)
    slow.connect(("127.0.0.1", port))
    slow.sendall(("GET /api/v1/events HTTP/1.1\r\nHost: x\r\nAuthorization: %s\r\n\r\n"
                  % AUTH["Authorization"]).encode())
    deadline = time.time() + 5
    while time.time() < deadline and F.hub.count() != 2:
        time.sleep(0.05)
    got1 = []

    def reader():
        while True:
            fr_ = frames(f1, 1, timeout=10)
            if not fr_:
                return
            if fr_[0]["kind"] == "unit" and "big" in (fr_[0]["payload"] or {}):
                got1.append(fr_[0]["id"])
                if len(got1) == 150:
                    return
    rt = threading.Thread(target=reader, daemon=True)
    rt.start()
    burst = []
    for i in range(150):
        burst += F.emit([ev(payload={"big": i, "pad": "x" * 65536})])
        time.sleep(0.01)
    rt.join(30)
    t("drop: the stream that reads takes every event", 150, len(got1))
    t("drop: the stream that does not read is dropped", 1, F.hub.drops)
    slow.close()
    deadline = time.time() + 20
    while time.time() < deadline and F.hub.count() != 1:
        time.sleep(0.05)
    t("drop: its thread ends once its client is gone, the reader's stream kept", 1, F.hub.count())
    s4, f4 = stream({"Last-Event-ID": str(burst[-4]["id"])})
    headers_of(f4)
    fr = frames(f4, 4)
    t("drop: a resume from its last id replays what it missed", [e["id"] for e in burst[-3:]],
      [x["id"] for x in fr if x["kind"] == "unit"])

    # Nothing leaks: every stream's thread ends with its client.
    for x in (f1, s1, f4, s4):
        x.close()
    deadline = time.time() + 5
    while time.time() < deadline and (F.hub.count() or threading.active_count() > threads0 - 1):
        time.sleep(0.05)
    t("threads: no stream and no stream thread is left", (0, True), (F.hub.count(), threading.active_count() <= threads0 - 1))
    st, _h, body = get("/api/v1/events/log?after=%d&kinds=alert" % base[0]["id"])
    lg_ = json.loads(body)
    t("log route: one page after an id, filtered", (200, ["alert"], None), (st, [e["kind"] for e in lg_["events"]], lg_["reset"]))
    st, _h, body = get("/api/v1/events/log?after=5")
    t("log route: a reset for an id it cannot resume from", "reset", json.loads(body)["reset"]["kind"])
    srv.shutdown()
    srv.server_close()
finally:
    shutil.rmtree(TMP, ignore_errors=True)

print("events: passed %d, failed %d" % (passed, len(failures)))
sys.exit(1 if failures else 0)
