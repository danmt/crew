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
    lg.close()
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
    # A resume reads its bounds and its rows in one snapshot (review round 4,
    # L-4): an append that prunes between the two never hands it rows past a
    # gap with no reset.
    snap_log = feed.Log(os.path.join(TMP, "snap.sqlite"), retain_s=3600, retain_max=4, clock=clk)
    first4 = snap_log.append([ev() for _ in range(4)])
    real_bounds, raced = snap_log._bounds, []

    def bounds_racing(conn=None):
        got_ = real_bounds(conn)
        if not raced:
            raced.extend(snap_log.append([ev() for _ in range(4)]))    # prunes all of first4
        return got_
    snap_log._bounds = bounds_racing
    sr_ = snap_log.since(first4[0]["id"])
    snap_log._bounds = real_bounds
    t("retention: a prune between a resume's bounds and its rows: the rows its bounds saw, or a reset; "
      "never a gap", ([e["id"] for e in first4[1:]], ""), ([e["id"] for e in sr_[0]], sr_[1]) if not sr_[1] else 0)
    t("retention: (the race did prune them)", True, "no longer kept" in snap_log.since(first4[0]["id"])[1])
    snap_log.close()

    unwritable = os.path.join(TMP, "ro")
    os.makedirs(unwritable)
    with open(os.path.join(unwritable, "feed"), "w") as fh:
        fh.write("a file, not a directory")
    try:
        mem = feed.Log(os.path.join(unwritable, "feed", "events.sqlite"), clock=clk)
        got_mem = (mem.persisted, mem.append([ev()])[0]["id"] > int(clk.t * 1000) - 1)
    except (OSError, feed.sqlite3.Error) as e:
        got_mem = "it raised %s" % type(e).__name__
    t("log: an unwritable state dir keeps the log in memory and says so", (False, True), got_mem)
    if os.geteuid() != 0:          # root writes a 0444 file all the same
        rodb = os.path.join(TMP, "rofile", "events.sqlite")
        feed.Log(rodb, clock=clk).close()
        os.chmod(rodb, 0o444)
        rolog = feed.Log(rodb, clock=clk)
        try:
            got_ro = (rolog.persisted, "in memory" in rolog.error, len(rolog.append([ev()])))
        except feed.sqlite3.Error as e:
            got_ro = "it raised %s" % type(e).__name__
        t("log: a log file that opens but cannot be written is in memory, and says so (persisted false)",
          (False, True, 1), got_ro)
        if os.path.isdir("/proc/self/fd"):
            def fds_on(path):
                out = []
                for fd in os.listdir("/proc/self/fd"):
                    try:
                        out.append(os.readlink(os.path.join("/proc/self/fd", fd)))
                    except OSError:
                        pass
                return [x for x in out if x.startswith(path)]
            t("log: the file it could not write is closed, not held open beside the memory log", [], fds_on(rodb))
        os.chmod(rodb, 0o644)

    # Another writer holds the log as a front starts (the last front still
    # draining): busy is a wait, not a log that cannot be written.
    bdb = os.path.join(TMP, "busy.sqlite")
    feed.Log(bdb, clock=clk).close()
    holder = feed.sqlite3.connect(bdb, isolation_level=None)
    holder.execute("BEGIN IMMEDIATE")
    try:
        busy = feed.Log(bdb, clock=clk, busy_s=0.2)
        got_busy = (busy.persisted, busy.error)
    finally:
        holder.execute("ROLLBACK")
        holder.close()
    busy.append([ev()])
    check = feed.sqlite3.connect(bdb)
    t("log: a log another writer holds at start stays on disk (busy, not read-only), its next append lands there",
      (True, "", 1), got_busy + (check.execute("SELECT COUNT(*) FROM feed").fetchone()[0],))
    check.close()
    # Busy while it is set up (a holder with an exclusive lock on a log not
    # in WAL yet, longer than one busy wait): tried again, not memory.
    sdb = os.path.join(TMP, "setup-busy.sqlite")
    holder = feed.sqlite3.connect(sdb, isolation_level=None, check_same_thread=False)
    holder.execute("PRAGMA locking_mode=EXCLUSIVE")
    holder.execute("BEGIN EXCLUSIVE")
    holder.execute("CREATE TABLE IF NOT EXISTS other (a)")

    def release():
        time.sleep(1.5)
        holder.execute("COMMIT")
        holder.close()
    rel = threading.Thread(target=release)
    rel.start()
    t0_ = time.time()
    sl = feed.Log(sdb, clock=clk, busy_s=1, tries=4)
    took = time.time() - t0_
    rel.join()
    t("log: busy while it is set up past one busy wait is tried again, and stays on disk",
      (True, "", True), (sl.persisted, sl.error, took >= 1.0))
    # An append waiting out another writer never holds a reader up: a
    # heartbeat's bounds, a new stream's last id, a replay (review round 3, L-e).
    wl = feed.Log(os.path.join(TMP, "readers.sqlite"), clock=clk, busy_s=2)
    first_ = wl.append([ev()])[0]["id"]
    holder = feed.sqlite3.connect(wl.path, isolation_level=None)
    holder.execute("BEGIN IMMEDIATE")
    waited = {}

    def stuck():
        t1_ = time.time()
        try:
            wl.append([ev()])
        except feed.sqlite3.OperationalError as e:
            waited["err"] = str(e)
        waited["s"] = time.time() - t1_
    ap = threading.Thread(target=stuck)
    ap.start()
    time.sleep(0.3)
    t2_ = time.time()
    rb = (wl.bounds()[1], len(wl.since(first_ - 1)[0]))
    read_s = time.time() - t2_
    ap.join()
    holder.execute("ROLLBACK")
    holder.close()
    t("log: reads do not wait behind an append waiting on another writer", (True, 1, True, True),
      (rb[0] > 0, rb[1], read_s < 1.0, waited.get("s", 0) >= 1.5))
    # One never seeded (its ids could not start at the clock) is not used.
    ndb = os.path.join(TMP, "unseeded.sqlite")
    holder = feed.sqlite3.connect(ndb, isolation_level=None)
    holder.execute("PRAGMA journal_mode=WAL")
    holder.executescript(feed.SCHEMA)
    holder.execute("BEGIN IMMEDIATE")
    try:
        try:
            nl = feed.Log(ndb, clock=clk, busy_s=0.2)
            got_new = (nl.persisted, nl.append([ev()])[0]["id"] >= int(clk.t * 1000))
        except feed.sqlite3.Error as e:
            got_new = "it raised %s" % type(e).__name__
    finally:
        holder.execute("ROLLBACK")
        holder.close()
    t("log: a new log another writer holds before its ids are seeded is in memory, its ids still the clock's",
      (False, True), got_new)

    # The collector's baseline and its events land together, or neither.
    atom = feed.Log(os.path.join(TMP, "atom.sqlite"), clock=clk)
    try:
        atom.append([ev(), ev(payload={"bad": object()})], seen=("queue", {"x": 1}))
        raised = False
    except TypeError:
        raised = True
    t("log: an append that fails writes no event and no baseline", (True, None, 0),
      (raised, atom.seen_get("queue"), atom.conn.execute("SELECT COUNT(*) FROM feed").fetchone()[0]))
    atom.append([ev()], seen=("queue", {"x": 1}))
    t("log: an append that succeeds writes both", ({"x": 1}, 1),
      (atom.seen_get("queue"), atom.conn.execute("SELECT COUNT(*) FROM feed").fetchone()[0]))
    af = feed.Feed(atom, feed.Hub(max_streams=1, buffer=8, wait_s=0))
    col = feed.Collector(af)
    col._swap("q2", lambda was: feed.diff_queue(was, []))
    need = [{"source": "planner", "ref": "7", "kind": "warn"}]
    real_append = atom.append

    def locked(events, seen=None):
        raise feed.sqlite3.OperationalError("database is locked")
    atom.append = locked
    try:
        col._swap("q2", lambda was: feed.diff_queue(was, need))
    except feed.sqlite3.OperationalError:
        pass
    atom.append = real_append
    again = col._swap("q2", lambda was: feed.diff_queue(was, need))
    t("collector: a pass whose write failed is found again by the next (the baseline did not move)",
      [("queue", "add", "planner:7")], [(e["kind"], e["payload"]["op"], e["payload"]["id"]) for e in again])
    t("collector: and is in the log once", 1,
      atom.conn.execute("SELECT COUNT(*) FROM feed WHERE kind='queue'").fetchone()[0])

    # --- the hub: how many streams, how far behind ---------------------------------------
    hub = feed.Hub(max_streams=2, buffer=3, wait_s=0)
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
    d = feed.Hub(max_streams=2, buffer=3, wait_s=0)
    s1, s2 = d.open(), d.open()
    d.publish([{"id": 1}, {"id": 2}])
    d.take(s1, 0.01)
    d.publish([{"id": 3}, {"id": 4}])
    t("buffer: only the slow one is dropped", (False, True), (s1.dropped, s2.dropped))

    # One batch larger than the buffer (a sentinel burst): the streams that
    # take keep up and are kept; only the one that does not is dropped.
    big = feed.Hub(max_streams=3, buffer=4, wait_s=2)
    r1, r2, idle = big.open(), big.open(), big.open()
    took = {id(r1): [], id(r2): []}

    def drain(s_):
        end_ = time.time() + 10
        while time.time() < end_ and len(took[id(s_)]) < 10 and not s_.dropped:
            took[id(s_)] += [e["id"] for e in big.take(s_, 0.05)[0]]
    drains = [threading.Thread(target=drain, args=(x,), daemon=True) for x in (r1, r2)]
    for x in drains:
        x.start()
    big.publish([{"id": i} for i in range(10)])
    for x in drains:
        x.join(10)
    t("buffer: a batch past the buffer drops only the stream that does not drain",
      (False, False, True, list(range(10)), list(range(10))),
      (r1.dropped, r2.dropped, idle.dropped, took[id(r1)], took[id(r2)]))

    # A publish waiting for room goes on when the stream takes, not after its wait.
    nh = feed.Hub(max_streams=1, buffer=2, wait_s=5)
    ns = nh.open()
    ngot = []

    def ndrain():
        end_ = time.time() + 15
        while len(ngot) < 6 and time.time() < end_:
            ngot.extend(e["id"] for e in nh.take(ns, 0.2)[0])
    nth = threading.Thread(target=ndrain, daemon=True)
    nth.start()
    nt0 = time.time()
    nh.publish([{"id": i} for i in range(6)])
    ntook = time.time() - nt0
    nth.join(15)
    t("buffer: a batch in chunks goes on as each is taken, not after the wait", (list(range(6)), True),
      (ngot, ntook < 2.5))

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
    # A restart: the floor serves its placeholder until the first poll lands.
    placeholder = {"live": True, "generated": None, "units": [], "polling": True}
    t("units: a floor not yet polled is no data: no event, the baseline kept", ([], seen2),
      feed.diff_fleet("alpha", seen2, placeholder))
    t("units: then its first poll, unchanged, is no event either", [],
      feed.diff_fleet("alpha", seen2, {"generated": "2026-12-14T10:00:00Z", "units": u1})[0])
    t("units: a polled fleet whose member left still says so", ["removed"],
      [e["payload"]["op"] for e in feed.diff_fleet("alpha", seen2, {"generated": "2026-12-14T10:00:00Z", "units": []})[0]])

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

    # The sentinel writes findings.json without a finding before it logs
    # that finding cleared: its clear still carries the fleet it had.
    with open(slog, "a") as fh:
        fh.write(json.dumps({"at": "2026-12-14T11:00:00Z", "event": "opened", "id": "stuck:a-build", "what": "x"}) + "\n")
    found = {"stuck:a-build": {"fleet": "alpha", "severity": "critical", "subject": "a-build", "kind": "stuck"}}
    evs, ss = feed.read_sentinel_log(ss, slog, found)
    with open(slog, "a") as fh:
        fh.write(json.dumps({"at": "2026-12-14T11:05:00Z", "event": "cleared", "id": "stuck:a-build", "what": "x"}) + "\n")
    evs2, ss = feed.read_sentinel_log(ss, slog, {})
    t("alerts: a clear carries the fleet, severity and subject the finding had open",
      [("opened", "alpha", "critical"), ("cleared", "alpha", "critical", "a-build")],
      [(evs[0]["payload"]["event"], evs[0]["fleet"], evs[0]["sev"]),
       (evs2[0]["payload"]["event"], evs2[0]["fleet"], evs2[0]["payload"]["severity"], evs2[0]["payload"]["finding_subject"])])
    t("alerts: so a ?fleet= stream sees it open and clear", [True, True],
      [feed._wanted(feed.envelope(x), set(), {"alpha"}) for x in (evs[0], evs2[0])])
    t("alerts: what a cleared finding was is let go", False, "stuck:a-build" in ss["known"])

    # A log with a new inode (a restore) or that shrank: read again from the
    # start, but only lines after the newest already read are new.
    with open(slog) as fh:
        body = fh.read()
    # (Each replaced file stays linked, so its inode is not handed out again.)
    os.link(slog, slog + ".old1")
    with open(slog + ".new", "w") as fh:
        fh.write(body)
    os.replace(slog + ".new", slog)
    evs, ss = feed.read_sentinel_log(ss, slog)
    t("alerts: the same log restored (a new inode) sends nothing again", [], evs)
    os.link(slog, slog + ".old2")
    long_line = json.dumps({"at": "2026-12-14T12:00:00Z", "event": "opened", "id": "silent:d", "what": "d" * len(body)}) + "\n"
    with open(slog + ".new", "w") as fh:
        fh.write(long_line)
    os.replace(slog + ".new", slog)
    evs, ss = feed.read_sentinel_log(ss, slog)
    t("alerts: a new log (a new inode) is read from its start", ["silent:d"], [e["subject"]["id"] for e in evs])
    with open(slog, "w") as fh:            # the same inode, shorter
        fh.write(json.dumps({"at": "2026-12-14T11:59:00Z", "event": "opened", "id": "silent:old2"}) + "\n")
        fh.write(json.dumps({"at": "2026-12-14T12:01:00Z", "event": "opened", "id": "silent:e"}) + "\n")
    evs, ss = feed.read_sentinel_log(ss, slog)
    t("alerts: a log that shrank is read from its start, its old lines not sent again", ["silent:e"],
      [e["subject"]["id"] for e in evs])
    # Replaced before any new line was read: what is new is told from the
    # first sight's last line, not lost and not sent again.
    rlog = os.path.join(TMP, "replaced.jsonl")
    old_line = json.dumps({"at": "2026-12-14T09:00:00Z", "event": "opened", "id": "silent:r0"}) + "\n"
    with open(rlog, "w") as fh:
        fh.write(old_line)
    _, rs = feed.read_sentinel_log(None, rlog)
    os.link(rlog, rlog + ".old")
    with open(rlog + ".new", "w") as fh:
        fh.write(old_line + json.dumps({"at": "2026-12-14T09:01:00Z", "event": "opened", "id": "silent:r1"}) + "\n")
    os.replace(rlog + ".new", rlog)
    t("alerts: a log replaced before its next line sends only what is new", ["silent:r1"],
      [e["subject"]["id"] for e in feed.read_sentinel_log(rs, rlog)[0]])

    def sline(at, fid):
        return json.dumps({"at": at, "event": "opened", "id": fid, "what": "x"}) + "\n"
    now20 = [sline("2026-12-14T09:%02d:00Z" % i, "now:%d" % i) for i in range(20)]
    older40 = [sline("2026-12-13T09:%02d:00Z" % i, "bak:%d" % i) for i in range(40)]
    # A copy over it in place (the same inode, truncated), longer than it was.
    plog = os.path.join(TMP, "inplace.jsonl")
    with open(plog, "w") as fh:
        fh.write("".join(now20))
    _, ps = feed.read_sentinel_log(None, plog)
    with open(plog, "w") as fh:
        fh.write("".join(older40))
    evs, ps = feed.read_sentinel_log(ps, plog)
    t("alerts: an older, longer log copied over it in place (its start is not what it was) sends nothing", [], evs)
    with open(plog, "a") as fh:
        fh.write(sline("2026-12-14T13:00:00Z", "silent:p"))
    t("alerts: and its next line is sent", ["silent:p"], [e["subject"]["id"] for e in feed.read_sentinel_log(ps, plog)[0]])
    # Cut back to a prefix in place (its start the same, shorter), then a new line.
    # (Longer than the 4 KiB fingerprinted, so only its size tells.)
    long60 = [json.dumps({"at": "2026-12-14T09:%02d:00Z" % i, "event": "opened", "id": "now:%d" % i,
                          "what": "w" * 200}) + "\n" for i in range(60)]
    tlog = os.path.join(TMP, "cut.jsonl")
    with open(tlog, "w") as fh:
        fh.write("".join(long60))
    _, ts_ = feed.read_sentinel_log(None, tlog)
    with open(tlog, "r+") as fh:
        fh.truncate(len("".join(long60[:30])))
    with open(tlog, "a") as fh:
        fh.write(sline("2026-12-14T13:30:00Z", "silent:t"))
    t("alerts: a log cut back to its first lines, then written, sends its new line, not the old ones",
      ["silent:t"], [e["subject"]["id"] for e in feed.read_sentinel_log(ts_, tlog)[0]])
    # A new line stamped in the second of the last one read, then the log replaced.
    qlog = os.path.join(TMP, "second.jsonl")
    with open(qlog, "w") as fh:
        fh.write(now20[0])
    _, qs_ = feed.read_sentinel_log(None, qlog)
    with open(qlog, "a") as fh:
        fh.write(sline("2026-12-14T10:00:00Z", "silent:A"))
    _, qs_ = feed.read_sentinel_log(qs_, qlog)
    with open(qlog) as fh:
        qbody = fh.read()
    os.link(qlog, qlog + ".old")
    with open(qlog + ".new", "w") as fh:
        fh.write(qbody + sline("2026-12-14T10:00:00Z", "silent:B"))
    os.replace(qlog + ".new", qlog)
    t("alerts: a replaced log's new line in the second of the last one read is sent, that one not again",
      ["silent:B"], [e["subject"]["id"] for e in feed.read_sentinel_log(qs_, qlog)[0]])
    # Replaced before any stamped line was read: start at its end.
    elog = os.path.join(TMP, "empty.jsonl")
    open(elog, "w").close()
    _, es = feed.read_sentinel_log(None, elog)
    os.link(elog, elog + ".old")
    with open(elog + ".new", "w") as fh:
        fh.write(now20[0] + now20[1])
    os.replace(elog + ".new", elog)
    evs, es = feed.read_sentinel_log(es, elog)
    t("alerts: a log replaced before any stamped line was read starts at its end, as a first sight", [], evs)
    with open(elog, "a") as fh:
        fh.write(sline("2026-12-14T13:00:00Z", "silent:q"))
    t("alerts: and its next line is sent", ["silent:q"], [e["subject"]["id"] for e in feed.read_sentinel_log(es, elog)[0]])
    km = feed.KNOWN_MAX
    feed.KNOWN_MAX = 3
    try:
        kn = feed.read_sentinel_log(es, elog, {"k:%d" % i: {"fleet": "alpha"} for i in range(5)})[1]["known"]
    finally:
        feed.KNOWN_MAX = km
    t("alerts: what open findings were is kept for KNOWN_MAX of them, the newest", ["k:2", "k:3", "k:4"], sorted(kn))

    a0 = [{"at": "2026-12-14T10:00:00Z", "source": "job", "fleet": "alpha", "box": "", "text": "one", "level": "info"}]
    _, acur = feed.diff_activity(None, a0)
    a1 = a0 + [{"at": "2026-12-14T10:00:00Z", "source": "roster", "fleet": "alpha", "box": "", "text": "two", "level": "bad"},
               {"at": "2026-12-14T10:00:01Z", "source": "session", "fleet": "alpha", "box": "b", "text": "s", "level": "info"}]
    evs, acur = feed.diff_activity(acur, a1)
    t("activity: a line in the cursor's own second is new once, sessions are the units'", [("two", "warning")],
      [(e["payload"]["text"], e["sev"]) for e in evs])
    t("activity: and not again", [], feed.diff_activity(acur, a1)[0])
    aburst = [{"at": "2026-12-14T10:01:%02dZ" % (i % 60), "source": "job", "fleet": "alpha", "box": "",
              "text": "n%d" % i, "level": "info"} for i in range(5)]
    evs, _ = feed.diff_activity(acur, aburst, limit=5)
    t("activity: an answer as full as the limit opens with a reset (older lines may be missed), then its lines",
      ("reset", "activity", "warning", 5), (evs[0]["kind"], evs[0]["payload"]["source"], evs[0]["sev"], len(evs) - 1))
    t("activity: one under the limit is no reset", ["activity"] * 4,
      [e["kind"] for e in feed.diff_activity(acur, aburst[:4], limit=5)[0]])
    storm = [{"at": "2026-12-14T10:02:00Z", "source": "job", "fleet": "", "box": "", "text": "s%d" % i,
              "level": "info"} for i in range(5)]
    evs, scur = feed.diff_activity(acur, storm, limit=5)
    evs2, scur = feed.diff_activity(scur, storm, limit=5)
    t("activity: a full answer all in one second already read is no reset again (a reset once, not every pass)",
      ((1, 5), []), ((sum(e["kind"] == "reset" for e in evs), sum(e["kind"] == "activity" for e in evs)), evs2))
    t("activity: but one holding a line of that second not read yet is", ["reset", "activity"],
      [e["kind"] for e in feed.diff_activity(scur, storm[1:] + [dict(storm[0], text="s-new")], limit=5)[0]])
    # A line written in the storm's second after its pass: the answer holds
    # only seen lines of it, so only the count of that second's lines can
    # tell (review round 3, L-b).
    held = {"n": 5}
    _e, lcur = feed.diff_activity(acur, storm, limit=5, count_at=lambda at: held["n"])
    _e, lcur = feed.diff_activity(lcur, storm, limit=5, count_at=lambda at: held["n"])
    held["n"] = 6
    late_ = feed.diff_activity(lcur, storm, limit=5, count_at=lambda at: held["n"])
    t("activity: a line of the storm's second written after its pass, not in a full answer, is a reset, once",
      (["reset"], True, []), ([e["kind"] for e in late_[0]], any("2026-12-14T10:02:00Z" in e["payload"]["reason"] for e in late_[0][:1]),
                              feed.diff_activity(late_[1], storm, limit=5, count_at=lambda at: held["n"])[0]))
    t("activity: an answer under the limit never counts (it holds the whole second)", [],
      feed.diff_activity(lcur, storm[:4], limit=5, count_at=lambda at: 1 / 0)[0])
    t("activity: a journal cut by the 64 KiB tail is a reset, naming it", ("reset", True),
      (lambda x: (x["kind"], "the host's jobs journal" in x["payload"]["reason"]))(
          feed.diff_activity(scur, [], limit=5, cut=["the host's jobs journal"])[0][0]))
    # The count a capped answer keeps (review round 4, L-4): a first sight
    # keeps the sources' count of its second, not the lines it holds; a
    # cursor that moved keeps the new second's.
    counts = {"2026-12-14T10:02:00Z": 7, "2026-12-14T10:02:01Z": 1}
    _e, fcur = feed.diff_activity(None, storm, limit=5, count_at=counts.get)
    t("activity: a capped first sight keeps the sources' count of its second (7), not its lines (5), so "
      "the next pass holding only those is no reset", (7, []),
      (fcur["n"], feed.diff_activity(fcur, storm, limit=5, count_at=counts.get)[0]))
    moved_ = storm[1:] + [dict(storm[0], at="2026-12-14T10:02:01Z", text="next")]
    mev, mcur = feed.diff_activity(fcur, moved_, limit=5, count_at=counts.get)
    t("activity: a capped answer whose cursor moved keeps the new second's count, not the old one's",
      (["activity"], "2026-12-14T10:02:01Z", 1), ([e["kind"] for e in mev], mcur["cursor"], mcur["n"]))

    # The cut rules on journals of their own (review round 4, L-3 and L-4).
    cdir = os.path.join(TMP, "cut4")
    os.makedirs(cdir)
    CA, CS = os.path.join(cdir, "a.log"), os.path.join(cdir, "log.jsonl")
    real_sources = feed._activity_sources
    feed._activity_sources = lambda: [("A", CA, False), ("S", CS, True)]

    def wl(path, sec, n, mode="a", size=600):
        with open(path, mode) as fh:
            for i in range(n):
                s_ = "2026-12-14T10:00:%02dZ box=x line %d " % (sec, i)
                fh.write(s_ + "x" * (size - len(s_)) + "\n")
    cur4 = "2026-12-14T10:00:01Z"
    try:
        wl(CA, 1, 170, "w")
        sz4 = feed.activity_sizes()
        ino4 = os.stat(CA).st_ino
        with open(CA, "r+") as fh:
            fh.truncate(0)
        wl(CA, 2, 220)
        t("cut: a journal truncated in place and regrown past its old size (copytruncate) is a cut",
          (True, True, ["A"]), (os.stat(CA).st_ino == ino4, os.stat(CA).st_size > sz4[CA][1],
                                feed.activity_cut(cur4, sz4)))
        wl(CA, 1, 170, "w")
        sz4 = feed.activity_sizes()
        wl(CA, 1, 60)
        t("cut: one grown under 64 KiB whose window starts in the cursor's second is not", [],
          feed.activity_cut(cur4, sz4))
        wl(CA, 0, 170, "w")
        sz4 = feed.activity_sizes()
        os.rename(CA, CA + ".1")
        wl(CA, 1, 170, "w")
        t("cut: one replaced by another file of the same size whose window starts in the cursor's second is a "
          "cut (another inode is not growth)", (True, ["A"]),
          (os.stat(CA).st_size == sz4[CA][1], feed.activity_cut(cur4, sz4)))
        wl(CA, 1, 170, "w")
        sz4 = feed.activity_sizes()
        with open(CA, "a") as fh:
            fh.write("y" * (feed.TAIL_BYTES + 100))
        t("cut: 64 KiB or more of one line written (no line starts in the window) is a cut", ["A"],
          feed.activity_cut(cur4, sz4))
        wl(CA, 5, 2, "w")
        with open(CS, "w") as fh:
            for i in range(3):
                fh.write(json.dumps({"at": "2026-12-14T10:00:05Z", "event": "opened", "id": "c:%d" % i}) + "\n")
        t("count: the sentinel log's lines (JSON) are counted beside the journals'", 5,
          feed.activity_count("2026-12-14T10:00:05Z"))
    finally:
        feed._activity_sources = real_sources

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
    os.remove(sp)                          # the store made again: its seq starts over
    conn = fleet_store.connect(sp)
    conn.execute("INSERT INTO events(at, kind, box, msg_id, type, verdict) VALUES('2026-12-14T11:00:00Z','bus-message','a-build','n1','rerun','accepted')")
    evs, cur3 = feed.read_store("alpha", sp, cur2)
    t("bus: a store made again (its seq below the cursor) rebases, saying nothing", ([], 1), (evs, cur3))
    conn.execute("INSERT INTO events(at, kind, box, msg_id, type, verdict) VALUES('2026-12-14T11:01:00Z','bus-message','a-build','n2','rerun','accepted')")
    conn.close()
    t("bus: and its next row is sent", ["a-build:n2"], [e["subject"]["id"] for e in feed.read_store("alpha", sp, cur3)[0]])

    # --- traffic: the lane, the reads, the budget --------------------------------------
    # The lane is display only, and trust is by the event alone (#1046 review
    # round 5): an allowlist of the events only the repository's writers
    # cause; every other event is untrusted, with no read of who caused it.
    R = {"full_name": "acme/site"}
    lanes = [
        ({"path": "dynamic/pages/pages-build-deployment", "event": "dynamic", "repository": R}, "hosted"),
        ({"path": ".github/workflows/ci.yml", "event": "pull_request", "repository": R}, "untrusted"),
        ({"path": ".github/workflows/deploy.yml", "event": "pull_request_target", "repository": R}, "untrusted"),
        ({"path": ".github/workflows/ci.yml", "event": "push", "repository": R,
          "head_repository": {"full_name": "fork/site"}}, "untrusted"),
        ({"path": ".github/workflows/deploy-prod.yml", "event": "push", "head_branch": "main", "repository": R},
         "deploy"),
        ({"path": ".github/workflows/x.yml", "name": "Deploy site", "event": "workflow_dispatch", "repository": R}, "deploy"),
        # A deployment of the default branch whose commit no push run shows.
        ({"path": ".github/workflows/x.yml", "event": "deployment", "head_branch": "main", "repository": R},
         "untrusted"),
        ({"path": ".github/workflows/x.yml", "event": "deployment", "repository": R}, "untrusted"),
        ({"path": ".github/workflows/release.yml", "event": "push", "repository": R}, "release"),
        ({"path": ".github/workflows/ci.yml", "event": "release", "repository": R}, "release"),
        ({"path": ".github/workflows/ci.yml", "event": "push", "head_branch": "v1.2.3", "repository": R}, "release"),
        ({"path": ".github/workflows/ci.yml", "event": "push", "head_branch": "main", "repository": R}, "trusted"),
        ({"path": ".github/workflows/nightly.yml", "event": "schedule", "repository": R}, "trusted"),
        ({"path": "dynamic/github-code-scanning/codeql", "event": "pull_request", "repository": R,
          "head_repository": {"full_name": "evil/site"}}, "untrusted"),
        ({"path": "dynamic/github-code-scanning/codeql", "event": "push", "repository": R,
          "head_repository": {"full_name": "evil/site"}}, "untrusted"),
        ({"path": "dynamic/github-code-scanning/codeql", "event": "pull_request", "repository": R,
          "head_repository": R}, "untrusted"),
        ({"path": "dynamic/github-code-scanning/codeql", "event": "push", "repository": R,
          "head_repository": R}, "hosted"),
        ({"path": ".github/workflows/report.yml", "event": "workflow_run", "repository": R,
          "head_repository": R}, "untrusted"),
        ({"path": ".github/workflows/ok-to-test.yml", "event": "issue_comment", "repository": R,
          "head_repository": R}, "untrusted"),
        # A maintainer's ChatOps /deploy that ran, and a workflow_run deploy
        # chained after push CI: untrusted by design, the run cannot show who
        # caused it.
        ({"path": ".github/workflows/deploy.yml", "name": "Deploy", "event": "issue_comment", "repository": R,
          "head_repository": R, "head_branch": "main", "status": "completed", "conclusion": "success",
          "triggering_actor": {"login": "maint"}}, "untrusted"),
        ({"path": ".github/workflows/deploy.yml", "event": "workflow_run", "repository": R,
          "head_repository": R, "head_branch": "main", "status": "completed", "conclusion": "success"}, "untrusted"),
        ({"path": ".github/workflows/deploy.yml", "name": "Deploy", "event": "pull_request", "repository": R,
          "head_repository": R, "status": "completed", "conclusion": "success"}, "untrusted"),
        ({"path": ".github/workflows/deploy.yml", "event": "pull_request", "repository": R, "head_repository": R,
          "pull_requests": [{"number": 3, "head": {"repo": {"id": 2, "url": "https://api.github.com/repos/fork/site"}},
                             "base": {"repo": {"id": 1, "url": "https://api.github.com/repos/acme/site"}}}]},
         "untrusted"),
        ({"path": ".github/workflows/release.yml", "event": "pull_request", "repository": R,
          "head_repository": R}, "untrusted"),
    ]
    t("lanes: each run's lane from its own facts", [w for _r, w in lanes],
      [traffic.lane(r, "main")[0] for r, _w in lanes])
    t("lanes: a deployment's run is a deploy workflow's whatever its name; a deployment_status run (it watches "
      "a deploy) and a ci run are not", (True, False, False, False),
      (traffic.is_deploy({"event": "deployment", "path": ".github/workflows/x.yml", "name": "x"}),
       traffic.is_deploy({"event": "deployment_status", "path": ".github/workflows/x.yml"}),
       traffic.is_deploy({"event": "deployment_status", "path": ".github/workflows/deploy-e2e.yml"}),
       traffic.is_deploy({"event": "push", "path": ".github/workflows/ci.yml", "name": "ci"})))
    t("lanes: every lane is one the contract names", True,
      all(traffic.lane(r, "main")[0] in traffic.LANES for r, _w in lanes))

    # Every event, both lists: a deploy workflow's run that ran on the default
    # branch, on the repository's own head, at no open pull request's head.
    def ev_run(event, path=".github/workflows/deploy.yml", name="Deploy", **kw):
        return dict({"id": 1, "name": name, "path": path, "event": event, "status": "completed",
                     "conclusion": "success", "head_sha": "tip", "head_branch": "main", "pull_requests": [],
                     "repository": R, "head_repository": R}, **kw)
    t("events: the trusted list is the seven an outsider cannot cause (either dispatch needs a write token)", (
        "push", "workflow_dispatch", "repository_dispatch", "release", "schedule", "merge_group", "deployment"),
      traffic.TRUSTED_EVENTS)
    t("events: the outsider list names every event an outsider can cause, none of them trusted", (
        ["check_run", "check_suite", "deployment_status", "discussion", "discussion_comment", "fork", "gollum",
         "issue_comment", "issues", "pull_request", "pull_request_review", "pull_request_review_comment",
         "pull_request_target", "status", "watch", "workflow_run"], set()),
      (sorted(traffic.OUTSIDER_EVENTS), set(traffic.OUTSIDER_EVENTS) & set(traffic.TRUSTED_EVENTS)))
    t("events: a deploy workflow's run that ran, started by each trusted event, is a deploy and in deploys",
      [(e, "deploy", True) for e in traffic.TRUSTED_EVENTS],
      [(e, traffic.lane(ev_run(e), "main", {"tip"})[0],
        traffic.in_deploys(traffic.run_record(ev_run(e), "alpha", "acme/site", {}, "main", {"tip"})))
       for e in traffic.TRUSTED_EVENTS])
    t("events: a deploy workflow's run that ran, started by each outsider event, is untrusted, says why, and is "
      "never in deploys; its deploy key is still the workflow's (deployment_status: never one)",
      [(e, "untrusted", "which someone who cannot write to the repository can cause", e != "deployment_status",
        False) for e in traffic.OUTSIDER_EVENTS],
      [(e, rec["lane"], rec["lane_why"].split(", ", 1)[-1], rec["deploy"], traffic.in_deploys(rec))
       for e in traffic.OUTSIDER_EVENTS
       for rec in [traffic.run_record(ev_run(e), "alpha", "acme/site", {}, "main")]])
    unknown_events = ("create", "delete", "label", "page_build", "registry_package", "workflow_call", "")
    t("events: an event in neither list is untrusted too (an allowlist: fail closed)",
      [("untrusted", True)] * len(unknown_events),
      [(traffic.lane(ev_run(e), "main")[0], "not an event only the repository's writers cause"
        in traffic.lane(ev_run(e), "main")[1]) for e in unknown_events])
    t("events: a ci run is untrusted for every outsider event and every event not known, trusted for the "
      "trusted ones (a release's is release, a deployment's a deploy)",
      ([("untrusted", False)] * (len(traffic.OUTSIDER_EVENTS) + len(unknown_events)),
       ["trusted", "trusted", "trusted", "release", "trusted", "trusted", "deploy"]),
      ([(traffic.lane(ev_run(e, ".github/workflows/ci.yml", "ci"), "main")[0],
         traffic.is_deploy(ev_run(e, ".github/workflows/ci.yml", "ci")) and e != "deployment")
        for e in traffic.OUTSIDER_EVENTS + unknown_events],
       [traffic.lane(ev_run(e, ".github/workflows/ci.yml", "ci"), "main", {"tip"})[0]
        for e in traffic.TRUSTED_EVENTS]))
    t("events: a GitHub-run dynamic workflow (Pages) is hosted: a deploy workflow's, never in deploys",
      ("hosted", True, False),
      (lambda rec: (rec["lane"], rec["deploy"], traffic.in_deploys(rec)))(traffic.run_record(
          ev_run("dynamic", "dynamic/pages/pages-build-deployment", "pages-build-deployment"),
          "alpha", "acme/site", {}, "main")))

    # A deploy workflow's push is a deploy on any branch or tag of the
    # repository itself: a push needs write (review round 6, M-2). Not a
    # Dependabot branch's: GitHub runs those without write.
    pushes = ("main", "production", "prod", "live", "stable", "release/2026-12", "staging", "gh-pages",
              "feature/x", "v1.2.3", "prod-2026-12-15", "1.2")
    t("push: a deploy workflow's push to any branch or tag is a deploy, the default branch known or not, and "
      "in deploys; a tag's is a deploy, not a release",
      [(b, "deploy", "a deploy workflow started by a push to %s" % b, True) for b in pushes] * 2,
      [(b, rec["lane"], rec["lane_why"], traffic.in_deploys(rec)) for d in ("main", "") for b in pushes
       for rec in [traffic.run_record(ev_run("push", head_branch=b), "alpha", "acme/site", {}, d)]])
    t("push: a deploy workflow's push to a Dependabot branch is trusted, not a deploy; a ci workflow's tag push "
      "is still a release; a deploy push from a fork's head is untrusted",
      [("trusted", "a deploy workflow's push by Dependabot (dependabot/npm_and_yarn/x-1.2), not a deploy"),
       ("release", "its head is a version tag"),
       ("untrusted", "its head is in a fork (evil/site)"),
       ("deploy", "a deploy workflow started by a push to a ref not named")],
      [traffic.lane(ev_run("push", head_branch="dependabot/npm_and_yarn/x-1.2"), "main"),
       traffic.lane(ev_run("push", ".github/workflows/ci.yml", "ci", head_branch="v2.0.0"), "main"),
       traffic.lane(ev_run("push", head_repository={"full_name": "evil/site"}), "main"),
       traffic.lane(ev_run("push", head_branch=None), "")])
    t("dispatch: a ChatOps relay's workflow_dispatch and repository_dispatch are both a deploy (each needs a "
      "write token); the comment's own run is untrusted",
      [("workflow_dispatch", "deploy"), ("repository_dispatch", "deploy"), ("issue_comment", "untrusted")],
      [(e, traffic.lane(ev_run(e, actor={"login": "github-actions[bot]"},
                               triggering_actor={"login": "github-actions[bot]"}), "main")[0])
       for e in ("workflow_dispatch", "repository_dispatch", "issue_comment")])
    # A deployment is a deploy only of a tag, or of the default branch at a
    # commit its push runs show: an integration makes one per pull request
    # push, so a branch's is a preview whatever its pull request's state
    # (review round 6, M-1); one made with a commit SHA is listed on the
    # default branch, so its commit decides (review round 7, M-1); a
    # version-shaped name is no tag unless a release says so (L-3).
    t("deployment: of a tag (refs/tags/ or a release's) a deploy; of the default branch a deploy only at a "
      "commit its push runs show; of any other branch, a version-shaped one included, untrusted, whatever its "
      "pull request's state (open, superseded, closed unmerged, merged); with the default branch not known only "
      "a tag's",
      [("deploy", "started by deployment of the default branch (main)"),
       ("deploy", "started by deployment of the default branch (main)"),
       ("untrusted", "started by deployment of the default branch (main) of a commit not seen on the default "
                     "branch: possibly a commit SHA's (a pull request's preview)"),
       ("untrusted", "started by deployment of the default branch (main) of a commit not seen on the default "
                     "branch: possibly a commit SHA's (a pull request's preview)"),
       ("deploy", "started by deployment of tag v1.2.3, a release's"),
       ("deploy", "started by deployment of tag prod-2026-12-15"),
       ("deploy", "started by deployment of tag v1.2.3"),
       ("untrusted", "started by deployment of v1.2.3, not the default branch (main) or a release's tag: "
                     "possibly a pull request's preview"),
       ("untrusted", "started by deployment of v2.0.0-preview, not the default branch (main) or a release's tag: "
                     "possibly a pull request's preview"),
       ("untrusted", "started by deployment of v1.2.3, not the default branch (main) or a release's tag: "
                     "possibly a pull request's preview"),
       ("untrusted", "started by deployment of visual-fix, not the default branch (main) or a release's tag: "
                     "possibly a pull request's preview"),
       ("untrusted", "started by deployment of main-preview, not the default branch (main) or a release's tag: "
                     "possibly a pull request's preview"),
       ("untrusted", "started by deployment of mainline, not the default branch (main) or a release's tag: "
                     "possibly a pull request's preview"),
       ("untrusted", "started by deployment of feat, not the default branch (main) or a release's tag: possibly "
                     "a pull request's preview"),
       ("untrusted", "started by deployment of production, not the default branch (main) or a release's tag: "
                     "possibly a pull request's preview"),
       ("untrusted", "started by deployment of a ref not named, not the default branch (main) or a release's "
                     "tag: possibly a pull request's preview"),
       ("untrusted", "started by deployment of main, the default branch not known"),
       ("deploy", "started by deployment of tag v1.2.3, a release's"),
       ("untrusted", "started by deployment of v1.2.3, the default branch not known")],
      [traffic.lane(ev_run("deployment"), "main", {"tip"}),
       traffic.lane(ev_run("deployment", head_branch="refs/heads/main"), "main", {"tip"}),
       traffic.lane(ev_run("deployment", head_sha="fork-pr-head"), "main", {"tip"}),
       traffic.lane(ev_run("deployment"), "main"),
       traffic.lane(ev_run("deployment", head_branch="v1.2.3"), "main", (), {"v1.2.3"}),
       traffic.lane(ev_run("deployment", head_branch="refs/tags/prod-2026-12-15"), "main"),
       traffic.lane(ev_run("deployment", head_branch="refs/tags/v1.2.3"), "main"),
       traffic.lane(ev_run("deployment", head_branch="v1.2.3"), "main", {"tip"}),
       traffic.lane(ev_run("deployment", head_branch="v2.0.0-preview"), "main", {"tip"}, {"v2.0.0"}),
       traffic.lane(ev_run("deployment", head_branch="refs/heads/v1.2.3"), "main", {"tip"}, {"v1.2.3"}),
       traffic.lane(ev_run("deployment", head_branch="visual-fix"), "main", {"tip"}),
       traffic.lane(ev_run("deployment", head_branch="main-preview"), "main", {"tip"}),
       traffic.lane(ev_run("deployment", head_branch="mainline"), "main", {"tip"}),
       traffic.lane(ev_run("deployment", head_branch="feat"), "main", {"tip"}),
       traffic.lane(ev_run("deployment", head_branch="production"), "main", {"tip"}),
       traffic.lane(ev_run("deployment", head_branch=None, head_sha="c1"), "main", {"c1"}),
       traffic.lane(ev_run("deployment"), "", {"tip"}),
       traffic.lane(ev_run("deployment", head_branch="v1.2.3"), "", (), {"v1.2.3"}),
       traffic.lane(ev_run("deployment", head_branch="v1.2.3"), "", {"tip"})])
    t("deployment: the commits proven on the default branch are its own push runs' heads, not a fork's, another "
      "branch's or another event's; none with the default branch not known",
      ({"tip", "t2"}, set()),
      (traffic.landed([ev_run("push", path=".github/workflows/ci.yml"),
                       ev_run("push", head_branch="refs/heads/main", head_sha="t2"),
                       ev_run("push", head_branch="feat", head_sha="b1"),
                       ev_run("push", head_sha="f1", head_repository={"full_name": "evil/site"}),
                       ev_run("pull_request", head_sha="p1"), ev_run("deployment", head_sha="d1"),
                       ev_run("push", head_sha=None), "junk"], "main"),
       traffic.landed([ev_run("push")], "")))
    t("deployment: a release's tag proves a tag; a draft's does not (its tag may not exist yet)",
      {"v1.0.0", "prod-1"},
      traffic.release_tags([{"tag_name": "v1.0.0"}, {"tag_name": "prod-1", "draft": False},
                            {"tag_name": "v2.0.0", "draft": True}, {"tag_name": ""}, {"tag_name": None}, "junk"]))
    # Dependabot's pushes, by its actor or its branch whatever its separator
    # (review round 7, L-1); a branch that only mentions it is anyone's.
    dep_cases = [
        ({"head_branch": "dependabot/npm_and_yarn/x-1.2"}, "trusted"),
        ({"head_branch": "dependabot-npm_and_yarn-x-1.2"}, "trusted"),
        ({"head_branch": "dependabot_npm_and_yarn_x-1.2"}, "trusted"),
        ({"head_branch": "deps/x", "actor": {"login": "dependabot[bot]"}}, "trusted"),
        ({"head_branch": "deps/x", "actor": {"login": "maint"}, "triggering_actor": {"login": "dependabot[bot]"}},
         "trusted"),
        ({"head_branch": "fix-dependabot-config", "actor": {"login": "maint"}}, "deploy"),
        ({"head_branch": "dependabotics", "actor": {"login": "maint"}}, "deploy"),
        ({"head_branch": "main", "actor": {"login": "dependabot"}}, "deploy"),
    ]
    t("push: Dependabot's deploy push is trusted, by its actor or a dependabot/, dependabot- or dependabot_ "
      "branch; a branch that only mentions it is a deploy",
      [w for _k, w in dep_cases], [traffic.lane(ev_run("push", **k), "main")[0] for k, _w in dep_cases])
    # The reviewer's cases, as run records: a fork pull request #40 pushed
    # twice (c1 then c2), #41 closed unmerged, #42 squash-merged. Only #40's
    # current head is an open one; none of them is ever in deploys.
    heads_now = {"c2": 40}
    t("deployment: a preview of a superseded head, of a pull request closed unmerged or merged, or of an open "
      "one's head is never in deploys",
      [("untrusted", False)] * 4,
      [(rec["lane"], traffic.in_deploys(rec))
       for b, sha in (("feat", "c2"), ("feat", "c1"), ("feat2", "c9"), ("feat3", "c7"))
       for rec in [traffic.run_record(ev_run("deployment", head_branch=b, head_sha=sha), "alpha", "acme/site",
                                      heads_now, "main")]])

    # A run lists every open pull request whose head is its branch, in any
    # repository: a fork's "sync upstream" one (head this repository, base the
    # fork) is not this repository's (review round 5, M-1). The shape is
    # vercel/next.js's build-and-deploy push on canary, as GitHub listed it.
    NX = {"id": 70107786, "url": "https://api.github.com/repos/vercel/next.js", "full_name": "vercel/next.js"}

    def sync_pr(n, rid, owner):
        return {"url": "https://api.github.com/repos/%s/next.js/pulls/%d" % (owner, n), "id": 4020683299 + n,
                "number": n, "head": {"ref": "canary", "sha": "d6ae890", "repo": {
                    "id": 70107786, "url": "https://api.github.com/repos/vercel/next.js", "name": "next.js"}},
                "base": {"ref": "canary", "sha": "9286844", "repo": {
                    "id": rid, "url": "https://api.github.com/repos/%s/next.js" % owner, "name": "next.js"}}}
    nx_run = {"id": 49423439609, "name": "build-and-deploy", "path": ".github/workflows/build_and_deploy.yml",
              "event": "push", "status": "in_progress", "conclusion": None, "head_branch": "canary",
              "head_sha": "d6ae890", "repository": NX, "head_repository": NX,
              "actor": {"login": "icyJoseph"}, "triggering_actor": {"login": "icyJoseph"},
              "pull_requests": [sync_pr(1056, 651235242, "mosgarage-agent"), sync_pr(12, 512000001, "ChasLui"),
                                sync_pr(7, 600000002, "Arunkumar-MS")]}
    nx_rec = traffic.run_record(nx_run, "alpha", "vercel/next.js", {}, "canary")
    t("fork pr: a default-branch push deploy listing forks' sync pull requests (base: the fork) is a deploy",
      ("deploy", True, None), (nx_rec["lane"], traffic.in_deploys(nx_rec), traffic._fork_pr(nx_run) or None))
    nx_fork = dict(nx_run, pull_requests=nx_run["pull_requests"] + [{
        "number": 99, "head": {"repo": {"id": 5, "url": "https://api.github.com/repos/evil/next.js"}},
        "base": {"repo": {"id": 70107786, "url": "https://api.github.com/repos/vercel/next.js"}}}])
    t("fork pr: one whose base is this repository and head a fork's still makes the run untrusted",
      ("untrusted", "it is for a fork's pull request (evil/next.js)"), traffic.lane(nx_fork, "canary"))
    t("fork pr: with no ids, the base is matched by its url, else by the run's full name",
      ("evil/next.js", "", "evil/site", ""),
      (traffic._fork_pr({"repository": {"url": "https://api.github.com/repos/vercel/next.js"}, "pull_requests": [
          {"head": {"repo": {"url": "https://api.github.com/repos/evil/next.js"}},
           "base": {"repo": {"url": "https://api.github.com/repos/vercel/next.js"}}}]}),
       traffic._fork_pr({"repository": {"url": "https://api.github.com/repos/vercel/next.js"}, "pull_requests": [
           {"head": {"repo": {"url": "https://api.github.com/repos/vercel/next.js"}},
            "base": {"repo": {"url": "https://api.github.com/repos/someone/next.js"}}}]}),
       traffic._fork_pr({"repository": R, "pull_requests": [
           {"head": {"repo": {"url": "https://api.github.com/repos/evil/site"}},
            "base": {"repo": {"url": "https://api.github.com/repos/ACME/site"}}}]}),
       traffic._fork_pr({"repository": R, "pull_requests": [
           {"head": {"repo": {"url": "https://api.github.com/repos/acme/site"}},
            "base": {"repo": {"url": "https://api.github.com/repos/other/site"}}}]})))
    t("actor: a re-run's is who re-ran it (triggering_actor), else the run's actor, else none",
      ("maint", "pusher", ""),
      (traffic.actor({"actor": {"login": "outsider"}, "triggering_actor": {"login": "maint"}}),
       traffic.actor({"actor": {"login": "pusher"}}), traffic.actor({"actor": {"login": ""}})))

    pulls = [{"number": 7, "head": {"sha": "abc", "ref": "feat"},
              "base": {"ref": "main", "repo": {"full_name": "acme/site", "default_branch": "main"}}, "draft": False,
              "labels": [{"name": "release"}], "created_at": "c", "updated_at": "u", "html_url": "h"},
             {"number": 8, "head": {"sha": "def", "ref": "wip"}, "base": {"ref": "main"}, "draft": True, "labels": []}]
    runs = {"workflow_runs": [
        {"id": 101, "name": "ci", "path": ".github/workflows/ci.yml", "event": "pull_request", "status": "completed",
         "conclusion": "failure", "head_sha": "abc", "head_branch": "feat", "created_at": "q", "run_started_at": "s",
         "updated_at": "e", "pull_requests": [], "repository": R},
        {"id": 102, "name": "deploy", "path": ".github/workflows/deploy.yml", "event": "push", "status": "in_progress",
         "conclusion": None, "head_sha": "zzz", "head_branch": "main", "created_at": "q2", "run_started_at": "s2",
         "updated_at": "u2", "pull_requests": [], "repository": R},
        {"id": 103, "name": "Deploy", "path": ".github/workflows/deploy.yml", "event": "issue_comment",
         "status": "completed", "conclusion": "success", "head_sha": "zzz", "head_branch": "main", "created_at": "q3",
         "run_started_at": "s3", "updated_at": "u3", "pull_requests": [], "repository": R, "head_repository": R,
         "triggering_actor": {"login": "maint"}}]}
    rels = [{"id": 9, "tag_name": "v1.0.0", "draft": False, "prerelease": False, "created_at": "c", "published_at": "p"}]
    calls = []
    answers = {"runs": (200, runs, "e-runs"), "pulls": (200, pulls, "e-pulls"), "releases": (200, rels, "e-rel")}

    def what_of(path):
        return ("runs" if "/actions/runs" in path else "pulls" if "/pulls" in path
                else "releases" if "/releases" in path else "repo" if path.count("/") == 3 else "other")

    def fake_get(path, tok, etag, timeout):
        what = what_of(path)
        calls.append((what, etag))
        if etag and etag == answers[what][2]:
            return 304, None, etag
        return answers[what]

    tclk = Clock()
    tr = traffic.Traffic("alpha", repos=lambda: ["acme/site"], token=lambda repo: "tok", get=fake_get,
                         clock=tclk, per_hour=5, releases_every=3)
    tr.round()
    snap = tr.snapshot()
    t("traffic: one read each of the pull requests (first: they carry the default branch), runs and releases; "
      "nothing else, never the repository itself", ["pulls", "runs", "releases"], [c[0] for c in calls])
    t("traffic: the default branch is said, from a pull request's base repository", "main", snap["default_branch"])
    r101 = [r for r in snap["runs"] if r["id"] == 101][0]
    t("traffic: a run's fields", ("alpha", "acme/site", 7, "untrusted", "done", False, "q", "s", "e"),
      (r101["fleet"], r101["repo"], r101["pr"], r101["lane"], r101["state"], r101["ok"], r101["queued"],
       r101["started"], r101["ended"]))
    r102 = [r for r in snap["runs"] if r["id"] == 102][0]
    t("traffic: a running run has no end and no verdict", ("running", None, None), (r102["state"], r102["ok"], r102["ended"]))
    t("traffic: pull requests in flight, a draft as such", [(7, "abc", "open", True), (8, "def", "draft", False)],
      [(p["number"], p["head"], p["state"], p["release"]) for p in snap["prs"]])
    t("traffic: deploys are the runs whose lane is deploy; a maintainer's ChatOps run is not one",
      ([102], "untrusted", True), ([r["id"] for r in snap["deploys"]],
                                   [r["lane"] for r in snap["runs"] if r["id"] == 103][0],
                                   [r["deploy"] for r in snap["runs"] if r["id"] == 103][0]))
    t("traffic: every run says whether it is a deploy workflow's, beside its lane",
      [(101, False), (102, True), (103, True)], [(r["id"], r["deploy"]) for r in snap["runs"]])

    # Who fills `deploys`: a deploy workflow's run on a trusted event that ran
    # or is on its way, never one that did not run.
    def dr(i, event, conclusion, status="completed", path=".github/workflows/deploy.yml", **kw):
        return dict({"id": i, "name": "Deploy", "path": path, "event": event, "status": status,
                     "conclusion": conclusion, "head_sha": "s%d" % i, "head_branch": "main", "pull_requests": [],
                     "repository": R, "head_repository": R}, **kw)
    m_runs = [dr(210, "push", "success"), dr(211, "push", "cancelled"), dr(212, "push", "neutral"),
              dr(213, "push", "action_required"), dr(214, "push", "skipped"), dr(215, "push", "failure"),
              dr(216, "push", None, status="in_progress"), dr(217, "workflow_dispatch", None, status="queued"),
              dr(218, "push", "success", path=".github/workflows/ci.yml", name="ci"),
              dr(228, "push", "startup_failure"), dr(229, "push", "stale"),
              dr(230, "push", "success", path=".github/workflows/undeployed-report.yml", name="Undeployed sites report"),
              dr(231, "deployment", "success", head_sha="s210"), dr(232, "deployment", "success", head_branch="b"),
              dr(233, "issue_comment", "success", triggering_actor={"login": "maint"}),
              dr(234, "push", "success", head_branch="production"),
              dr(235, "push", "success", head_branch="dependabot/pip/x-2")]
    m_base = {"ref": "main", "repo": {"id": 1, "full_name": "acme/site", "default_branch": "main"}}
    m_pulls = [{"number": 50, "head": {"sha": "s232", "ref": "b"}, "base": m_base}]
    m_calls = []

    def m_get(path, tok, etag, timeout):
        m_calls.append(path)
        what = what_of(path)
        if what == "runs":
            return 200, {"workflow_runs": m_runs}, "e"
        if what == "pulls":
            return 200, list(m_pulls), "e"
        return 200, [], "e"
    mt = traffic.Traffic("alpha", repos=lambda: ["acme/site"], token=lambda repo: "tok", get=m_get,
                         clock=Clock(), per_hour=50)
    mt.round()
    msnap = mt.snapshot()
    t("deploys: a trusted deploy workflow's run that ran or is on its way; never skipped, cancelled, neutral, "
      "action_required, stale, startup_failure, a branch's deployment, a comment's, a Dependabot branch's push",
      [210, 215, 216, 217, 231, 234], [r["id"] for r in msnap["deploys"]])
    t("deploys: each lane is the run's trust, apart from its deploy key",
      [("deploy", True)] * 8 + [("trusted", False)] + [("deploy", True)] * 2 + [("trusted", False)]
      + [("deploy", True), ("untrusted", True), ("untrusted", True), ("deploy", True), ("trusted", True)],
      [(r["lane"], r["deploy"]) for r in msnap["runs"]])
    t("reads: never who caused a run, nor the repository: only the runs, the pull requests and the releases",
      ["/repos/acme/site/actions/runs?per_page=30",
       "/repos/acme/site/pulls?state=open&sort=updated&direction=desc&per_page=100",
       "/repos/acme/site/releases?per_page=10"], sorted(m_calls))
    t("reads: each counted against the budget, and no read of the repository is said", (3, ["pulls", "releases", "runs"]),
      (msnap["budget"]["used"], sorted(msnap["reads"])))
    # No open pull request: the default branch is the last one seen, else a
    # run's own repository's, else not known (a deployment is then untrusted,
    # fail closed; a push needs no default branch).
    m_pulls[:] = []
    nr_t = traffic.Traffic("alpha", repos=lambda: ["acme/site"], token=lambda repo: "tok", get=m_get,
                           clock=Clock(), per_hour=50)
    nr_t.round()
    nr_s = nr_t.snapshot()
    t("reads: no pull request ever seen: the default branch is not known, a deployment is untrusted, every "
      "push's deploy still counts",
      ([210, 215, 216, 217, 234], "", "untrusted"),
      ([r["id"] for r in nr_s["deploys"]], nr_s["default_branch"],
       [r["lane"] for r in nr_s["runs"] if r["id"] == 231][0]))
    m_runs.append(dr(236, "push", "success", repository=dict(R, default_branch="main")))
    nr_t.round()
    nr_s = nr_t.snapshot()
    t("reads: no pull request, a run whose repository carries its default branch: that one",
      ("main", "deploy"), (nr_s["default_branch"], [r["lane"] for r in nr_s["runs"] if r["id"] == 231][0]))
    m_runs.pop()
    m_pulls[:] = [{"number": 50, "head": {"sha": "s232", "ref": "b"}, "base": m_base}]
    kept = traffic.Traffic("alpha", repos=lambda: ["acme/site"], token=lambda repo: "tok", get=m_get,
                           clock=Clock(), per_hour=50)
    kept.round()
    m_pulls[:] = []
    kept.round()
    k_s = kept.snapshot()
    t("reads: the last pull request closed, the default branch seen is kept", ("main", "deploy"),
      (k_s["default_branch"], [r["lane"] for r in k_s["runs"] if r["id"] == 231][0]))
    m_pulls[:] = [{"number": 51, "head": {"sha": "x", "ref": "c"},
                   "base": dict(m_base, repo=dict(m_base["repo"], default_branch="trunk"))}]
    kept.round()
    k_s = kept.snapshot()
    t("reads: a renamed default branch is seen on the next round's pull requests", ("trunk", "untrusted"),
      (k_s["default_branch"], [r["lane"] for r in k_s["runs"] if r["id"] == 231][0]))
    m_pulls[:] = [{"number": 50, "head": {"sha": "s232", "ref": "b"}, "base": m_base}]
    which = ["acme/site"]
    moved_d = traffic.Traffic("alpha", repos=lambda: list(which), token=lambda repo: "tok", get=m_get,
                              clock=Clock(), per_hour=50)
    moved_d.round()
    was_d = moved_d.snapshot()["default_branch"]
    which[0], m_pulls[:] = "acme/other", []
    moved_d.round()
    t("reads: a fleet whose repository changed forgets the old one's default branch", ("main", ""),
      (was_d, moved_d.snapshot()["default_branch"]))
    m_pulls[:] = [{"number": 50, "head": {"sha": "s232", "ref": "b"}, "base": m_base}]

    def no_pulls(path, tok, etag, timeout):
        if "/pulls" in path:
            raise engine.EngineError("GitHub could not be reached (pulls)")
        return m_get(path, tok, etag, timeout)
    np_t = traffic.Traffic("alpha", repos=lambda: ["acme/site"], token=lambda repo: "tok", get=no_pulls,
                           clock=Clock(), per_hour=50)
    np_t.round()
    np_s = np_t.snapshot()
    t("deploys: with the open pull requests not read (the default branch not known), a deployment is "
      "untrusted, a push's deploy is not",
      ("untrusted", [210, 215, 216, 217, 234]), ([r["lane"] for r in np_s["runs"] if r["id"] == 231][0],
                                            [r["id"] for r in np_s["deploys"]]))
    # A failed read of the pull requests keeps the default branch seen: one
    # GitHub error must not flip every deployment to untrusted (and re-push
    # each as a `ci` event).
    pulls_ok = [True]

    def flaky_pulls(path, tok, etag, timeout):
        if "/pulls" in path and not pulls_ok[0]:
            return 500, {"message": "Server Error"}, ""
        return m_get(path, tok, etag, timeout)
    fl_t = traffic.Traffic("alpha", repos=lambda: ["acme/site"], token=lambda repo: "tok", get=flaky_pulls,
                           clock=Clock(), per_hour=50)
    fl_t.round()
    pulls_ok[0] = False
    fl_t.round()
    fl_s = fl_t.snapshot()
    t("reads: a pull requests read that fails after one that answered keeps the default branch, and a "
      "deployment's lane", ("main", "deploy", 500),
      (fl_s["default_branch"], [r["lane"] for r in fl_s["runs"] if r["id"] == 231][0], fl_s["reads"]["pulls"]["status"]))
    # The snapshot hands lane() the page's own facts: the default branch's
    # push runs' commits, and the releases' tags.
    sd_runs = [dr(240, "push", "success", path=".github/workflows/ci.yml", name="ci", head_sha="m1"),
               dr(241, "deployment", "success", head_sha="m1"),
               dr(242, "deployment", "success", head_sha="fork-head"),
               dr(243, "push", "success", path=".github/workflows/ci.yml", name="ci", head_sha="b1",
                  head_branch="feat"),
               dr(244, "deployment", "success", head_sha="b1"),
               dr(245, "deployment", "success", head_sha="t1", head_branch="v3.0.0"),
               dr(246, "deployment", "success", head_sha="t2", head_branch="v4.0.0")]

    def sd_get(path, tok, etag, timeout):
        what = what_of(path)
        if what == "runs":
            return 200, {"workflow_runs": sd_runs}, "e"
        if what == "pulls":
            return 200, list(m_pulls), "e"
        return 200, [{"id": 1, "tag_name": "v3.0.0"}, {"id": 2, "tag_name": "v4.0.0", "draft": True}], "e"
    sd_t = traffic.Traffic("alpha", repos=lambda: ["acme/site"], token=lambda repo: "tok", get=sd_get,
                           clock=Clock(), per_hour=50)
    sd_t.round()
    sd_s = sd_t.snapshot()
    t("deploys: a deployment of the default branch is one only at a commit the page's default-branch push runs "
      "show (a SHA-made preview, or a branch's commit, is not); a version-shaped ref only when a published "
      "release names it",
      ([241, 245], [("untrusted", 242), ("untrusted", 244), ("untrusted", 246)]),
      ([r["id"] for r in sd_s["deploys"]],
       [(r["lane"], r["id"]) for r in sd_s["runs"] if r["id"] in (242, 244, 246)]))
    # A deployment run outlives its push run on the page: the default
    # branch's commits seen are kept (the newest LANDED_KEEP), and forgotten
    # with the repository.
    sd_runs_240 = sd_runs[0]
    sd_runs[:] = [r for r in sd_runs if r["id"] != 240]
    sd_t.round()
    sd_s = sd_t.snapshot()
    t("deploys: the push run of a deployment's commit gone from the page, the deployment is still one",
      [241, 245], [r["id"] for r in sd_s["deploys"]])
    unread = traffic.Traffic("alpha", repos=lambda: ["acme/site"], token=lambda repo: "tok", get=sd_get,
                             clock=Clock(), per_hour=50)
    sd_runs.insert(0, dict(sd_runs_240))
    unread.round()
    sd_runs[:] = [r for r in sd_runs if r["id"] != 240]
    unread.round()
    t("deploys: each runs read keeps the commits seen, though no snapshot was asked for in between", "deploy",
      [r["lane"] for r in unread.snapshot()["runs"] if r["id"] == 241][0])
    fresh = traffic.Traffic("alpha", repos=lambda: ["acme/site"], token=lambda repo: "tok", get=sd_get,
                            clock=Clock(), per_hour=50)
    fresh.round()
    t("deploys: a floor that never saw that push run: untrusted (fail closed)", "untrusted",
      [r["lane"] for r in fresh.snapshot()["runs"] if r["id"] == 241][0])
    sd_which = ["acme/site"]
    sd_moved = traffic.Traffic("alpha", repos=lambda: list(sd_which), token=lambda repo: "tok", get=sd_get,
                               clock=Clock(), per_hour=50)
    sd_moved._note_landed({"m1"})
    sd_which[0] = "acme/other"
    sd_moved.round()
    t("deploys: a fleet whose repository changed forgets the commits seen", set(), set(sd_moved._landed))
    sd_moved._note_landed(["old"] + ["x%d" % i for i in range(traffic.LANDED_KEEP)])
    sd_moved._note_landed(["x0"])
    t("deploys: the newest LANDED_KEEP commits are kept, one seen again the newest",
      (traffic.LANDED_KEEP, False, "x0"),
      (len(sd_moved._landed), "old" in sd_moved._landed, list(sd_moved._landed)[-1]))
    t("deploys: an untrusted deploy workflow's run is never there", [],
      [r["id"] for r in msnap["deploys"] if r["lane"] != "deploy"])
    t("traffic: releases with their times", [("v1.0.0", "c", "p")], [(r["tag"], r["created"], r["published"]) for r in snap["releases"]])
    calls.clear()
    tr.round()
    t("traffic: the next round asks with the ETags, and a 304 keeps the cache",
      ([("pulls", "e-pulls"), ("runs", "e-runs")], 2, 304), (calls, len(tr.snapshot()["prs"]), tr.snapshot()["reads"]["runs"]["status"]))
    t("traffic: a 304 is not counted against the budget", 3, tr.snapshot()["budget"]["used"])
    answers["runs"] = (200, runs, "e-runs-2")
    answers["pulls"] = (200, pulls, "e-pulls-2")
    calls.clear()
    tr.round()
    tr.round()
    b_ = tr.snapshot()["budget"]
    t("traffic: past READS_PER_HOUR the lists are not read, and that is said", (5, True), (b_["used"], b_["held"] > 0))
    t("traffic: what was cached is still served", 3, len(tr.snapshot()["runs"]))
    tclk.t += 120
    calls.clear()
    tr.round()
    t("traffic: the budget is an hour's: two minutes later the lists are still not read", [], calls)
    tclk.t += 3601
    calls.clear()
    tr.round()
    t("traffic: an hour later the budget has room again", True, len(calls) >= 2)
    repo_now = ["acme/site"]
    moved = traffic.Traffic("alpha", repos=lambda: list(repo_now), token=lambda repo: "tok", get=fake_get,
                            clock=Clock(), per_hour=100, releases_every=1)
    moved.round()
    repo_now[0] = "acme/other"
    moved.round()
    repo_now[0] = "acme/site"
    calls.clear()
    moved.round()
    t("traffic: a fleet whose repository changed reads afresh, never the old one's cache",
      [("pulls", None), ("runs", None), ("releases", None)], calls)
    every2 = traffic.Traffic("alpha", repos=lambda: ["acme/site"], token=lambda repo: "tok", get=fake_get,
                             clock=Clock(), per_hour=100, releases_every=2)
    seen_rel = []
    for _i in range(3):
        calls.clear()
        every2.round()
        seen_rel.append("releases" in [c[0] for c in calls])
    t("traffic: the releases are read on the first round and again every releases_every-th, not between",
      [True, False, True], seen_rel)
    none = traffic.Traffic("alpha", repos=lambda: ["acme/site"], token=lambda repo: None, get=fake_get)
    calls.clear()
    none.round()
    t("traffic: no App, no read, and the answer says why", ("none", [], True),
      (none.snapshot()["source"], calls, "engine App" in none.snapshot()["error"]))
    saved = traffic.TRAFFIC
    try:
        traffic.TRAFFIC = None
        off = traffic.snapshot()
    finally:
        traffic.TRAFFIC = saved
    t("traffic: the answer when traffic is not read has every key a read one has", (sorted(snap), "off", ""),
      (sorted(off), off.get("source"), off.get("default_branch")))
    fail = traffic.Traffic("alpha", repos=lambda: ["acme/site"], token=lambda repo: "tok",
                           get=lambda *a: (_ for _ in ()).throw(engine.EngineError("unreachable")))
    fail.round()
    t("traffic: GitHub unreachable keeps the cache and names the failure", "unreachable",
      fail.snapshot()["reads"]["runs"]["error"])

    s0 = tr.snapshot()
    evs, tw = feed.diff_traffic("alpha", None, s0)
    t("ci: the first sight records and says nothing", ([], ["101", "102", "103"]), (evs, sorted(tw["runs"])))
    s1 = json.loads(json.dumps(s0))
    s1["runs"][1].update(state="done", conclusion="success", ok=True)
    s1["prs"] = [dict(s1["prs"][0], head="new")]
    evs, _ = feed.diff_traffic("alpha", tw, s1)
    t("ci: a run's state, a pull request's head, a pull request gone",
      [("run", "102", "run"), ("pr", "7", "head"), ("pr", "8", "gone")],
      [(e["subject"]["kind"], e["subject"]["id"], e["payload"]["op"]) for e in evs])
    t("ci: every one is kind ci", {"ci"}, {e["kind"] for e in evs})
    # A run's lane can change with its state unchanged (the default branch or
    # the open pull requests read after the runs): the change is pushed, so
    # the last ci event a client saw carries the final lane (review round 5, L-1).
    _, tw1 = feed.diff_traffic("alpha", tw, s1)
    s1l = json.loads(json.dumps(s1))
    s1l["runs"][1].update(lane="trusted", lane_why="a deploy workflow's push to main, the default branch not known")
    _, tw2 = feed.diff_traffic("alpha", tw1, s1l)
    evs, _ = feed.diff_traffic("alpha", tw2, s1)
    t("ci: a lane that changes alone pushes the run again, carrying its final lane",
      [("102", "run", "deploy")], [(e["subject"]["id"], e["payload"]["op"], e["payload"]["lane"]) for e in evs])
    t("ci: an unchanged run is not pushed again", [], feed.diff_traffic("alpha", tw1, s1)[0])
    t("ci: traffic that was not read is no change", ([], tw), feed.diff_traffic("alpha", tw, {"source": "none"}))

    # --- the contract: every kind's event as the collector makes it is the
    # fixture's sample of that kind (and op), key for key -------------------------------
    made = []
    uw = {"a-build": feed._unit_sig(dict(u0[0], cur=None))}
    made += feed.diff_units("alpha", uw, [dict(u0[0], plate="STUCK")])[0]
    made += feed.diff_units("alpha", {}, u0)[0] + feed.diff_units("alpha", uw, [])[0]
    made += feed.diff_queue({}, q0)[0] + feed.diff_queue({"planner:12": ["planner", "proposal", ""]}, [])[0]
    flog = os.path.join(TMP, "fx-log.jsonl")
    open(flog, "w").close()
    fnd = {"stuck:a-build": {"fleet": "alpha", "severity": "critical", "subject": "a-build", "kind": "stuck",
                             "what": "w", "needs_human": True}}
    _, fs = feed.read_sentinel_log(None, flog, fnd)
    for i, what in enumerate(("opened", "cleared")):
        with open(flog, "a") as fh:
            fh.write(json.dumps({"at": "2026-12-14T13:0%dZ" % i, "event": what, "id": "stuck:a-build", "what": "w"}) + "\n")
        got, fs = feed.read_sentinel_log(fs, flog, fnd if what == "opened" else {})
        made += got
    made += feed.diff_job({"id": "j0", "state": "done", "step": ""}, rec)[0]
    made += feed.diff_activity(acur, aburst, limit=5)[0][:2]
    fxsp = os.path.join(TMP, "fx-store", "fleet.sqlite")
    conn = fleet_store.connect(fxsp)
    conn.execute("INSERT INTO events(at, kind, box, msg_id, type, verdict) VALUES('2026-12-14T13:00:00Z','bus-message','a-build','m1','rerun','accepted')")
    conn.execute("INSERT INTO events(at, kind, box, msg_id, type, verdict) VALUES('2026-12-14T13:01:00Z','bus-message','a-build','m2','ask','accepted')")
    conn.close()
    made += feed.read_store("alpha", fxsp, 0)[0]
    s2_ = json.loads(json.dumps(s1))
    s2_["releases"][0]["draft"] = True
    s2_["prs"].append(dict(s2_["prs"][0], number=99))
    made += feed.diff_traffic("alpha", tw, s2_)[0]
    with open(os.path.join(os.path.dirname(HERE), "test", "fixtures", "api-v1.json")) as fh:
        fx_events = json.load(fh)["/api/v1/events/log"]["events"]

    def fkey(e):
        p_ = e.get("payload") if isinstance(e.get("payload"), dict) else {}
        return (e["kind"], (e.get("subject") or {}).get("kind", ""), str(p_.get("op") or p_.get("event") or ""))
    samples = {fkey(e): e for e in fx_events}
    made = [feed.envelope(e) for e in made]
    t("contract: the fixture has a sample of every kind but the heartbeat",
      sorted(k for k in feed.KINDS if k != "heartbeat"), sorted({k[0] for k in samples}))
    t("contract: every event made has its sample, and every sample is made", (set(), set()),
      ({fkey(e) for e in made} - set(samples), set(samples) - {fkey(e) for e in made}))
    t("contract: each event's envelope and payload keys are its sample's", [],
      ["%s: %s" % ("/".join(fkey(e)), sorted(set(e["payload"]) ^ set(samples[fkey(e)]["payload"])))
       for e in made if fkey(e) in samples and (sorted(e) != sorted(samples[fkey(e)])
                                                or set(e["payload"]) != set(samples[fkey(e)]["payload"]))])

    # --- the collector's own pass, over world.Ctx as a front sets it -----------------
    # What the diffs above hold is only kept if pass_once calls them so: an
    # unpolled floor through diff_fleet, activity with its limit and its cut
    # journals, and a fleet that left swept.
    from floor import fleet as fleetmod

    class Kids:
        listed = [("home", os.environ["CREW_CONFIG_DIR"])]

        def fleets(self):
            return list(self.listed)

        def get(self, fid):
            return None
    kids = Kids()
    world.Ctx.children, world.Ctx.home_fid = kids, "home"
    world.Ctx.fleet = fleetmod.Fleet(60)
    placeholder_snap = dict(world.Ctx.fleet.snapshot)
    pol0 = world.SECTIONS["policy"].value
    world.SECTIONS["policy"].value = None
    UNITS = [{"box": "a-build", "status": "up", "role": "builder"}, {"box": "a-rev", "status": "up", "role": "reviewer"}]

    def polled_(units):
        return {"live": True, "generated": "2026-12-14T10:00:00Z", "units": [dict(u) for u in units]}
    jr = os.path.join(os.environ["CREW_HOST_STATE_DIR"], ".host-jobs-journal.log")
    os.makedirs(os.path.dirname(jr), exist_ok=True)
    jt0 = int(time.time()) - 5000
    with open(jr, "w") as fh:
        fh.write("%s job=base rc=0\n" % feed._iso(jt0))
    cdb = os.path.join(TMP, "collect.sqlite")
    world.Ctx.fleet.snapshot = polled_(UNITS)
    feed.Collector(feed.Feed(feed.Log(cdb), feed.Hub(wait_s=0))).pass_once(active=False)

    def kinds_since(f_, mark, kind):
        return [e for e in f_.log.since(mark)[0] if e["kind"] == kind]
    # A restart: the same log, the home floor serving its placeholder.
    world.Ctx.fleet.snapshot = dict(placeholder_snap)
    cf = feed.Feed(feed.Log(cdb), feed.Hub(wait_s=0))
    col = feed.Collector(cf)
    mark = cf.last_id()
    col.pass_once(active=False)
    t("collector: a pass over a floor not polled yet (a restart) sends no unit event", [], kinds_since(cf, mark, "unit"))
    world.Ctx.fleet.snapshot = polled_(UNITS)
    col.pass_once(active=False)
    t("collector: nor its first poll, the units the same", [], kinds_since(cf, mark, "unit"))
    world.Ctx.fleet.snapshot = polled_([dict(UNITS[0], status="down"), UNITS[1]])
    col.pass_once(active=False)
    t("collector: one change is one unit event", [("a-build", "changed")],
      [(e["box"], e["payload"]["op"]) for e in kinds_since(cf, mark, "unit")])

    def pass_kinds():
        m_ = cf.last_id()
        col.pass_once(active=False)
        got_ = cf.log.since(m_)[0]
        return (sum(e["kind"] == "reset" for e in got_), sum(e["kind"] == "activity" for e in got_))
    with open(jr, "a") as fh:
        for i in range(1, 251):
            fh.write("%s job=n%d rc=0\n" % (feed._iso(jt0 + i), i))
    t("collector: more new activity lines than one pass reads open with a reset", (1, feed.ACTIVITY_LIMIT), pass_kinds())
    t("collector: and the next pass is quiet", (0, 0), pass_kinds())
    with open(jr, "a") as fh:
        for i in range(250):
            fh.write("%s job=same%d rc=0\n" % (feed._iso(jt0 + 400), i))
    t("collector: 250 lines in one second: one reset, then none on the passes after",
      [(1, feed.ACTIVITY_LIMIT), (0, 0), (0, 0)], [pass_kinds() for _ in range(3)])
    with open(jr, "a") as fh:
        fh.write("%s job=late rc=0\n" % feed._iso(jt0 + 400))
    t("collector: a line written in that second after its passes, cut from every answer, is a reset once, not lost",
      [(1, 0), (0, 0)], [pass_kinds() for _ in range(2)])
    with open(jr, "a") as fh:
        for i in range(150):
            fh.write("%s job=long%d rc=0 note=%s\n" % (feed._iso(jt0 + 500 + i), i, "y" * 600))
    m_ = cf.last_id()
    col.pass_once(active=False)
    got_ = cf.log.since(m_)[0]
    resets_ = [e for e in got_ if e["kind"] == "reset"]
    t("collector: a journal grown past the 64 KiB read in fewer lines than the limit is a reset, naming it",
      (1, True, True), (len(resets_), any("the host's jobs journal" in e["payload"]["reason"] for e in resets_),
                        0 < sum(e["kind"] == "activity" for e in got_) < 150))
    t("collector: and the next pass is quiet", (0, 0), pass_kinds())
    # The same, stamped in the cursor's own second (review round 3, L-c): the
    # lines are not newer than the cursor, the bytes are.
    cur_s = jt0 + 649
    with open(jr, "a") as fh:
        for i in range(150):
            fh.write("%s job=same-second%d rc=0 note=%s\n" % (feed._iso(cur_s), i, "z" * 600))
    k_ = pass_kinds()
    t("collector: a journal grown past the 64 KiB read in the cursor's own second is a reset too",
      (1, True), (k_[0], 0 < k_[1] < 150))
    t("collector: and the next pass is quiet, though its kept lines start in the cursor's second", (0, 0), pass_kinds())
    # Grown by just under 64 KiB: the read's window starts inside the last
    # line the pass before read, so every new line is kept, and none is lost.
    with open(jr, "a") as fh:
        for i in range(102):
            line = "%s job=fill%03d rc=0 note=" % (feed._iso(cur_s), i)
            fh.write(line + "f" * (639 - len(line)) + "\n")
    t("collector: a journal grown by just under 64 KiB loses nothing: no reset, every line", (0, 102), pass_kinds())
    # A journal replaced (another inode) by one past 64 KiB: its kept lines
    # start in the cursor's second, so one of that second before them may
    # never have been read.
    os.rename(jr, jr + ".old")
    with open(jr, "w") as fh:
        for i in range(150):
            fh.write("%s job=rotated%d rc=0 note=%s\n" % (feed._iso(cur_s), i, "r" * 600))
    k_ = pass_kinds()
    t("collector: a journal replaced by one past 64 KiB whose kept lines start in the cursor's second is a reset",
      (1, True), (k_[0], 0 < k_[1] < 150))
    t("collector: and the next pass is quiet", (0, 0), pass_kinds())
    with open(jr, "w") as fh:
        for i in range(150):
            fh.write("%s job=older%d rc=0 note=%s\n" % (feed._iso(cur_s - 60), i, "o" * 600))
    t("collector: one replaced by older lines than the cursor is no reset", (0, 0), pass_kinds())
    with open(jr, "a") as fh:
        fh.write("%s job=after-older rc=0\n" % feed._iso(cur_s + 1))
    t("collector: and its next line is sent", (0, 1), pass_kinds())
    # A journal under 64 KiB is read whole: never a cut, though it is new and
    # its first line newer than the cursor.
    small = os.path.join(os.environ["CREW_CONFIG_DIR"], ".registry-journal.log")
    t("collector: (the small journal is new)", False, os.path.exists(small))
    with open(small, "w") as fh:
        fh.write("%s registry=new rc=0\n" % feed._iso(cur_s + 2))
    t("collector: a new journal under 64 KiB is read whole, no reset", (0, 1), pass_kinds())
    # With no cursor yet (a first sight with no activity), a journal first
    # seen past 64 KiB, or grown past it, is a cut; one that did not grow is not.
    host_label = "the host's jobs journal"
    t("cut: with no cursor yet, a journal past 64 KiB not seen before is a cut", (True, False),
      (host_label in feed.activity_cut("", {}), host_label in feed.activity_cut("", None)))
    st_ = os.stat(jr)
    t("cut: with no cursor yet, a journal grown past 64 KiB is a cut; one that did not grow is not", (True, False),
      (host_label in feed.activity_cut("", {jr: [st_.st_ino, 10]}),
       host_label in feed.activity_cut("", {jr: [st_.st_ino, st_.st_size]})))
    # Every file world.activity() reads, at the size it reads it, is one the
    # collector checks for a cut.
    tailed, real_tail = [], world._tail
    world.SECTIONS["policy"].value = {"sched_dir": os.path.join(TMP, "sched", "x")}
    try:
        world._tail = lambda path, nbytes=65536: (tailed.append(path), real_tail(path, nbytes))[1]
        world.activity()
        sources = [x[1] for x in feed._activity_sources()]
    finally:
        world._tail = real_tail
        world.SECTIONS["policy"].value = None
    t("collector: it checks every journal world.activity() reads, at the size it reads",
      (tailed, real_tail.__defaults__[0]), (sources, feed.TAIL_BYTES))
    kids.listed = []
    m_ = cf.last_id()
    col.pass_once(active=False)
    t("collector: a fleet that is gone has each of its units removed", [("a-build", "removed"), ("a-rev", "removed")],
      sorted((e["box"], e["payload"]["op"]) for e in kinds_since(cf, m_, "unit")))
    world.Ctx.children, world.Ctx.home_fid, world.Ctx.fleet = None, None, None
    world.SECTIONS["policy"].value = pol0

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
        h = "".join("%s: %s\r\n" % kv for kv in dict(AUTH, **dict({"Accept": "text/event-stream"}, **(headers or {}))).items())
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

    def status(path, headers=None):
        """The status of a GET that may be a stream: read the head, close."""
        s_, f_ = stream(headers, path=path)
        code_, _hs = headers_of(f_)
        f_.close()
        s_.close()
        return int(code_)

    t("routes: every /api/v1 route is behind auth", [401, 401, 401, 401, 401],
      [get(p, auth=False)[0] for p in ("/api/v1/events", "/api/v1/events/log", "/api/v1/heartbeat",
                                       "/api/v1/traffic", "/api/v1/version")])
    st, _h, body = get("/api/v1/version")
    v = json.loads(body)
    t("version: v1, the floor's version, the routes and kinds", (200, "v1", True, True),
      (st, v.get("api"), "/api/v1/events" in v.get("routes", []), "ci" in v.get("kinds", [])))
    st, _h, body = get("/api/v1/heartbeat")
    hb = json.loads(body)
    t("heartbeat: the envelope, kind heartbeat, with server time, host up and the last id",
      (200, "heartbeat", True, True, F.last_id()),
      (st, hb["kind"], hb["payload"]["host"]["up"], isinstance(hb["payload"]["now"], float), hb["payload"]["last_id"]))
    t("routes: an unknown v1 path is 404, a write 405", (404, 405),
      (get("/api/v1/nope")[0], (lambda c: (c.request("POST", "/api/v1/version", body=b"{}", headers=AUTH),
                                           c.getresponse().status)[1])(http.client.HTTPConnection("127.0.0.1", port, timeout=5))))
    t("routes: an unknown kind is refused", 400, status("/api/v1/events?kinds=weather"))

    class Child:
        children = None
        headers = {}

        def send_json(self, code, body):
            self.sent = code
    kid = Child()
    feed.route(kid, "GET", "/api/v1/version", "")
    t("routes: a fleet's child floor answers the API 404 (the front's alone)", 404, kid.sent)
    t("cross-site: a page of another site is refused, the stream and a route", (403, 403),
      (status("/api/v1/events", {"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Dest": "empty"}),
       get("/api/v1/version", {"Sec-Fetch-Site": "cross-site"})[0]))
    t("cross-site: the stream loaded as an image or a frame is refused", (403, 403),
      (status("/api/v1/events", {"Sec-Fetch-Site": "same-origin", "Sec-Fetch-Dest": "image"}),
       status("/api/v1/events", {"Sec-Fetch-Dest": "iframe"})))
    t("cross-site: the floor's own page and a client with no Sec-Fetch header pass", (200, 200, 200),
      (get("/api/v1/version", {"Sec-Fetch-Site": "same-origin", "Sec-Fetch-Dest": "empty"})[0],
       get("/api/v1/events/log")[0], status("/api/v1/events")))
    t("cross-site: a route that is not the stream may be opened in a tab", 200,
      get("/api/v1/version", {"Sec-Fetch-Site": "none", "Sec-Fetch-Dest": "document"})[0])
    t("accept: the stream answers only a request that accepts text/event-stream (406 else)", (406, 406, 406, 200),
      (status("/api/v1/events", {"Accept": "*/*"}), status("/api/v1/events", {"Accept": "image/avif,image/*,*/*"}),
       status("/api/v1/events", {"Accept": ""}), status("/api/v1/events", {"Accept": "text/html, Text/Event-Stream;q=0.9"})))
    t("accept: the other routes do not ask for it", 200, get("/api/v1/version", {"Accept": "text/html"})[0])
    # The streams status() opened and dropped hold their slot until the
    # server's next write finds them gone (a heartbeat, 1 s): wait them out,
    # bounded, so a loaded box does not answer the next one 503.
    gone_by = time.time() + 15
    while F.hub.count() and time.time() < gone_by:
        time.sleep(0.05)
    t("stream: every stream status() opened and dropped has freed its slot (none leaks)", 0, F.hub.count())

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
    f2.close()
    s2.close()
    deadline = time.time() + 5
    while time.time() < deadline and F.hub.count() != 1:
        time.sleep(0.05)
    s2, f2 = stream(path="/api/v1/events?fleet=alpha")
    headers_of(f2)
    frames(f2, 1)                          # its first heartbeat
    flt = F.emit([ev(kind="queue", fleet="beta"), ev(kind="queue", fleet=""), ev(kind="queue", fleet="alpha")])
    fr = [x for x in frames(f2, 2, timeout=3) if x["kind"] != "heartbeat"]
    t("stream: ?fleet= sends only that fleet's events (not another's, not the host's)", [flt[2]["id"]],
      [x["id"] for x in fr])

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
    slow.sendall(("GET /api/v1/events HTTP/1.1\r\nHost: x\r\nAccept: text/event-stream\r\nAuthorization: %s\r\n\r\n"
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
    mark = F.last_id()
    logged = F.emit([ev(kind="unit", fleet="beta"),
                     dict(feed.diff_activity({"cursor": "", "keys": []}, aburst, limit=5)[0][0]),
                     ev(kind="unit", fleet="alpha")])
    st, _h, body = get("/api/v1/events/log?after=%d&kinds=unit&fleet=alpha" % mark)
    t("log route: ?fleet= filters, and a reset in the log passes every filter",
      [("reset", logged[1]["id"]), ("unit", logged[2]["id"])], [(e["kind"], e["id"]) for e in json.loads(body)["events"]])
    srv.shutdown()
    srv.server_close()

    # --- a stream's own guards, on a socket pair -----------------------------------------
    class Pipe:
        """A request handler's surface over one end of a socket pair."""

        def __init__(self, sock, headers=None):
            self.headers, self.connection, self.close_connection = headers or {}, sock, False
            self.wfile = self

        def write(self, b):
            self.connection.sendall(b)

        def send_response(self, code):
            self.write(b"HTTP/1.1 %d X\r\n" % code)

        def send_header(self, k, v):
            self.write(("%s: %s\r\n" % (k, v)).encode())

        def end_headers(self):
            self.write(b"\r\n")

    def open_pipe(f, headers=None, query=""):
        srv_end, cli_end = socket.socketpair()
        th = threading.Thread(target=feed.serve_events, args=(Pipe(srv_end, headers), query, f), daemon=True)
        th.start()
        return th, srv_end, cli_end

    def read_for(sock, secs, drip=0.0):
        sock.settimeout(0.2)
        buf, end_ = b"", time.time() + secs
        while time.time() < end_:
            try:
                x = sock.recv(65536)
            except socket.timeout:
                continue
            if not x:
                break
            buf += x
            if drip:
                time.sleep(drip)
        return buf

    def ids_in(buf):
        return [int(ln[4:]) for ln in buf.decode("utf-8", "replace").splitlines() if ln.startswith("id: ")]

    def shut(th, se, ce):
        ce.close()
        th.join(10)
        se.close()

    pf = feed.Feed(feed.Log(os.path.join(TMP, "pipe.sqlite")), feed.Hub(max_streams=4, buffer=64, wait_s=0))
    b0 = pf.emit([ev()])[0]["id"]
    real_since, mid = pf.log.since, []

    def since_racing(after, limit=None):
        if not mid:                        # handed to the open stream AND in the replay
            mid.extend(pf.emit([ev(kind="queue")]))
        return real_since(after, limit)
    pf.log.since = since_racing
    th, se, ce = open_pipe(pf, {"Last-Event-ID": str(b0)})
    buf = read_for(ce, 1.2)
    later = pf.emit([ev(kind="job")])
    buf += read_for(ce, 1.2)
    t("stream: an event both replayed and handed to the stream is sent once, in order",
      [mid[0]["id"], later[0]["id"]], ids_in(buf))
    pf.log.since = real_since
    shut(th, se, ce)

    real_open, race = pf.hub.open, []

    def open_racing():
        race.extend(pf.emit([ev(kind="alert")]))        # logged as the stream opens
        s_ = real_open()
        race.extend(pf.emit([ev(kind="alert")]))        # logged just after
        return s_
    pf.hub.open = open_racing
    th, se, ce = open_pipe(pf)
    buf = read_for(ce, 1.2)
    pf.hub.open = real_open
    t("stream: a fresh stream loses no event written while it opens", [e["id"] for e in race], ids_in(buf))
    shut(th, se, ce)
    before = pf.emit([ev(kind="bus")])

    def open_late():
        s_ = real_open()
        pf.hub.publish(before)                          # an emit that raced the open, handed over late
        return s_
    pf.hub.open = open_late
    th, se, ce = open_pipe(pf)
    buf = read_for(ce, 1.2)
    pf.hub.open = real_open
    t("stream: a fresh stream sends nothing from before it opened (that is the state the client reads)",
      [], ids_in(buf))
    shut(th, se, ce)

    life, wto, beat_s = feed.MAX_AGE_S, feed.WRITE_TIMEOUT_S, feed.HEARTBEAT_S
    try:
        feed.MAX_AGE_S, feed.HEARTBEAT_S = 1, 30
        th, se, ce = open_pipe(pf)
        th.join(4)
        t("lifetime: a quiet stream ends at MAX_AGE_S, not at its next heartbeat", False, th.is_alive())
        shut(th, se, ce)
        feed.MAX_AGE_S, feed.HEARTBEAT_S = life, beat_s
        th, se, ce = open_pipe(pf)
        read_for(ce, 0.5)
        with pf.hub.cond:
            for s_ in pf.hub.streams:
                s_.dropped = True
            pf.hub.cond.notify_all()
        th.join(3)
        t("drop: a dropped stream ends at once (its client resumes), though its client still reads", False, th.is_alive())
        shut(th, se, ce)

        lf = feed.Feed(feed.Log(os.path.join(TMP, "life.sqlite")), feed.Hub(max_streams=4, buffer=64, wait_s=0))
        first = lf.emit([ev(payload={"pad": "x" * 65536})])[0]["id"]
        lf.emit([ev(payload={"pad": "x" * 65536}) for _ in range(200)])
        feed.MAX_AGE_S, feed.WRITE_TIMEOUT_S = 1, 6
        th, se, ce = open_pipe(lf)
        th.join(4)
        t("lifetime: a stream ends at MAX_AGE_S", False, th.is_alive())
        shut(th, se, ce)
        # A slow reader never blocks a write past WRITE_TIMEOUT_S, but its
        # replay (13 MB) would take far longer than the stream may live.
        th, se, ce = open_pipe(lf, {"Last-Event-ID": str(first)})
        t0 = time.time()
        while th.is_alive() and time.time() - t0 < 15:
            read_for(ce, 0.3, drip=0.1)
        t("lifetime: a replay to a slow reader still ends at MAX_AGE_S", (False, True),
          (th.is_alive(), time.time() - t0 < 8))
        shut(th, se, ce)
        feed.MAX_AGE_S, feed.WRITE_TIMEOUT_S = 3600, 1
        th, se, ce = open_pipe(lf, {"Last-Event-ID": str(first)})
        th.join(6)
        t("write timeout: a client that stops reading is let go after WRITE_TIMEOUT_S", False, th.is_alive())
        shut(th, se, ce)
    finally:
        feed.MAX_AGE_S, feed.WRITE_TIMEOUT_S, feed.HEARTBEAT_S = life, wto, beat_s
finally:
    shutil.rmtree(TMP, ignore_errors=True)

print("events: passed %d, failed %d" % (passed, len(failures)))
sys.exit(1 if failures else 0)
