"""The push channel (#1046, A16, A13, A19): one stream of what the floor records,
the heartbeat, and the API's version. The front's alone, behind the same
Basic auth as every route. The contract is fleet-floor/server/floor/API.md.

  GET /api/v1/events          Server-Sent Events, resumable with Last-Event-ID
  GET /api/v1/events/log      the same events as one JSON page (?after=<id>)
  GET /api/v1/heartbeat       the heartbeat the stream sends every 5 s
  GET /api/v1/traffic         each fleet's CI runs, pull requests, releases
  GET /api/v1/version         which API this floor serves

THE LOG. `<host state dir>/feed/events.sqlite`: one row per event, the id an
AUTOINCREMENT that starts at the creation time in milliseconds, so ids rise
for ever, across restarts and across a log that was lost and made again (a
client's id from the old log is then below the new log's first, and it is
told to re-read). Kept RETAIN_S (24 h) and at most RETAIN_MAX rows; what is
pruned is remembered (`pruned_through`), so a resume from inside the pruned
range is a `reset`, never a silent gap. A host state dir that cannot be
written keeps the log in memory (`persisted: false` on the heartbeat).

THE COLLECTOR. One thread in the front, every COLLECT_S seconds while a
stream is open and every IDLE_S otherwise. It compares what the floor already
records with what it saw last (kept in the log's `seen` table, so a restart
compares with the last pass, not with nothing) and appends one event per
change. It invents nothing:

  unit      a member's status, behaviour, plate, role, hire or session
            changed (each fleet's /api/fleet, as the world reads it)
  queue     a Needs you item was added or resolved (GET /api/queue)
  alert     a sentinel finding opened, cleared or was dismissed (its log)
  job       the host's one job slot: a job started, moved a step, ended
  activity  a line of the activity feed (GET /api/world/activity)
  ask, bus  a row of a fleet store's event log (#984): an ask's message or
            answer is `ask`, every other row `bus`
  ci        a fleet's traffic moved: a run's state, a pull request's head or
            state, a release (floor/traffic.py)
  reset     a source gave more than one pass reads (200 activity lines or
            more, or a journal past the 64 KiB activity reads of it):
            re-read the state

The first sight of a source records it and says nothing: a client reads the
state first and the stream after. A fleet whose floor has not polled yet is
no data (never every unit removed, then added). A pass writes its events and
its new baseline in one transaction.

THE BOUNDS. At most MAX_STREAMS streams at once (one more is a 503 with
Retry-After); each its own thread, ended by the client going away (seen on
the next write, within HEARTBEAT_S), by a write that blocks WRITE_TIMEOUT_S,
or at MAX_AGE_S (the client reconnects with its Last-Event-ID). Each stream
holds at most BUFFER events not yet written: past that it is dropped (the
connection closes) and resumes; a batch larger than BUFFER is handed over a
buffer at a time, so only a stream that does not drain is dropped. Its age
is checked before every write, a replay's too. A resume replays at most REPLAY_MAX events;
past that, or from an id the log no longer holds, the stream says `reset`.

Stdlib only.
"""

import calendar
import json
import os
import socket
import sqlite3
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import parse_qs

from floor.ping import log


def _env_int(name, default):
    try:
        return int(os.environ.get(name, "") or default)
    except ValueError:
        return default


API = "v1"
KINDS = ("unit", "queue", "alert", "job", "activity", "ask", "bus", "ci", "heartbeat", "reset")
SEVS = ("critical", "warning", "info")
MAX_STREAMS = _env_int("CREW_EVENTS_MAX_STREAMS", 16)
BUFFER = _env_int("CREW_EVENTS_BUFFER", 512)
RETAIN_S = _env_int("CREW_EVENTS_RETAIN_S", 86400)
RETAIN_MAX = _env_int("CREW_EVENTS_RETAIN_MAX", 20000)
REPLAY_MAX = _env_int("CREW_EVENTS_REPLAY_MAX", 2000)
HEARTBEAT_S = _env_int("CREW_EVENTS_HEARTBEAT_S", 5)
WRITE_TIMEOUT_S = _env_int("CREW_EVENTS_WRITE_TIMEOUT_S", 15)
MAX_AGE_S = _env_int("CREW_EVENTS_MAX_AGE_S", 3600)
COLLECT_S = _env_int("CREW_EVENTS_COLLECT_S", 5)
IDLE_S = _env_int("CREW_EVENTS_IDLE_S", 30)
RETRY_MS = 3000
# How long a publish waits for a stream to make room for the next chunk of a
# batch larger than its buffer before it calls that stream slow.
PUBLISH_WAIT_S = 2
# world.activity() answers at most this many lines: a pass that gets them all
# may have missed older ones, and says so with a reset.
ACTIVITY_LIMIT = 200
# world.activity() reads at most this much of each journal's end (world._tail):
# a journal that grew more between two passes may have lost lines, and the
# pass says so with a reset too.
TAIL_BYTES = 65536
# The sentinel log's start is fingerprinted over this many bytes: the same
# inode with another start is a log replaced in place (a restore).
HEAD_BYTES = 4096
# How long a write waits for another writer of the log (sqlite's busy timeout).
BUSY_S = _env_int("CREW_EVENTS_BUSY_S", 10)
STARTED = time.time()


def _iso(t=None):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() if t is None else t))


# --------------------------------------------------------------------------
# The log
# --------------------------------------------------------------------------

SCHEMA = """
CREATE TABLE IF NOT EXISTS feed (
  id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, at_epoch REAL NOT NULL,
  kind TEXT NOT NULL, fleet TEXT NOT NULL DEFAULT '', box TEXT NOT NULL DEFAULT '',
  sev TEXT NOT NULL DEFAULT 'info', subject TEXT, repeat TEXT NOT NULL DEFAULT '',
  payload TEXT);
CREATE INDEX IF NOT EXISTS feed_by_at ON feed(at_epoch);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS seen (name TEXT PRIMARY KEY, value TEXT);
"""


def _busy(e):
    """Whether E is sqlite's "another connection holds the lock" (a wait, not
    a log that cannot be written)."""
    m = str(e).lower()
    return isinstance(e, sqlite3.OperationalError) and ("locked" in m or "busy" in m)


def feed_path():
    explicit = os.environ.get("CREW_EVENTS_DB")
    if explicit:
        return explicit
    from floor.jobs import host_state_dir
    return os.path.join(host_state_dir(), "feed", "events.sqlite")


class Log:
    """The append-only event log: append, read since an id, prune."""

    def __init__(self, path=None, retain_s=None, retain_max=None, clock=None, busy_s=None, tries=3):
        self.clock = clock or time.time
        self.retain_s = RETAIN_S if retain_s is None else retain_s
        self.retain_max = RETAIN_MAX if retain_max is None else retain_max
        self.lock = threading.Lock()
        self.path, self.persisted, self.error = path or feed_path(), True, ""
        busy_s = BUSY_S if busy_s is None else busy_s
        for attempt in range(max(1, tries)):
            conn = None
            try:
                os.makedirs(os.path.dirname(self.path) or ".", mode=0o700, exist_ok=True)
                conn = sqlite3.connect(self.path, timeout=busy_s, isolation_level=None, check_same_thread=False)
                conn.execute("PRAGMA journal_mode=WAL")
                conn.executescript(SCHEMA)
                # A file that opens but cannot be written (its owner changed in a
                # restore, a sudo run) would fail every append while the heartbeat
                # said `persisted: true`: write once, undone, to know.
                try:
                    conn.execute("BEGIN IMMEDIATE")
                except sqlite3.OperationalError as e:
                    if not _busy(e):
                        raise
                    # Another writer holds it (a front still draining, a
                    # backup): a log that can be written, only busy now. It
                    # stays on disk; each append waits its turn, as a pass does.
                    log("events: the event log is busy at start, kept on disk: %s: %s" % (self.path, e))
                else:
                    try:
                        conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES('write_probe', '1')")
                    finally:
                        conn.execute("ROLLBACK")
                self.conn = conn
                break
            except (OSError, sqlite3.Error) as e:
                if conn is not None:
                    conn.close()
                if _busy(e) and attempt + 1 < max(1, tries):
                    continue                # busy while it was being set up: again
                # The stream still works, from memory: its ids still rise (they
                # start at the clock), and a resume across a restart is a reset.
                self.persisted, self.error = False, "the event log is in memory: %s: %s" % (self.path, e)
                log("events: %s" % self.error)
                self.conn = sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False)
                self.conn.executescript(SCHEMA)
                break
        if self.conn.execute("SELECT seq FROM sqlite_sequence WHERE name='feed'").fetchone() is None:
            try:
                self._seed()
            except sqlite3.OperationalError as e:
                # A log never seeded that another writer holds: its ids could
                # not start at the clock, so it is not used (memory, as above).
                if not _busy(e):
                    raise
                self.conn.close()
                self.persisted, self.error = False, "the event log is in memory: %s: %s" % (self.path, e)
                log("events: %s" % self.error)
                self.conn = sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False)
                self.conn.executescript(SCHEMA)
                self._seed()
        # Reads take their own connection and lock (a WAL reader never waits
        # on a writer): a heartbeat, a new stream's last id, a replay are
        # never held behind an append waiting out another writer's lock.
        self.rconn, self.rlock = self.conn, self.lock
        if self.persisted:
            try:
                self.rconn = sqlite3.connect(self.path, timeout=busy_s, isolation_level=None, check_same_thread=False)
                self.rlock = threading.Lock()
            except (OSError, sqlite3.Error) as e:
                log("events: reads share the writer's connection: %s: %s" % (self.path, e))

    def close(self):
        """Both connections, the reader's too."""
        if self.rconn is not self.conn:
            self.rconn.close()
        self.conn.close()

    def _seed(self):
        """Ids start at the creation time in ms, and nothing before is held."""
        base = int(self.clock() * 1000)
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            self.conn.execute("INSERT INTO sqlite_sequence(name, seq) VALUES('feed', ?)", (base,))
            self.conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES('pruned_through', ?)", (str(base),))
            self.conn.execute("COMMIT")
        except Exception:
            self.conn.execute("ROLLBACK")
            raise

    # -- reading -----------------------------------------------------------------
    def _meta(self, key, default=0, conn=None):
        row = (conn or self.conn).execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        try:
            return int(row[0]) if row else default
        except ValueError:
            return default

    def bounds(self):
        """(oldest id held or None, last id given, pruned through)."""
        with self.rlock:
            return self._read(self._bounds)

    def _read(self, fn):
        """FN(conn) on the reader, in one read transaction (one snapshot)."""
        c = self.rconn
        if c is self.conn:
            return fn(c)
        c.execute("BEGIN")
        try:
            return fn(c)
        finally:
            c.execute("COMMIT")

    def _bounds(self, conn=None):
        conn = conn or self.conn
        last = conn.execute("SELECT seq FROM sqlite_sequence WHERE name='feed'").fetchone()
        oldest = conn.execute("SELECT MIN(id) FROM feed").fetchone()[0]
        return oldest, int(last[0]) if last else 0, self._meta("pruned_through", conn=conn)

    def since(self, after, limit=None):
        """(events after AFTER, reset reason or ""). A reset when AFTER is not
        an id this log can resume from: unreadable, in the pruned range, past
        the last id, or more than LIMIT events behind."""
        limit = REPLAY_MAX if limit is None else limit
        try:
            after = int(str(after).strip())
        except (TypeError, ValueError):
            return [], "the last event id %r is not an id this log gave" % (str(after)[:40],)
        def read(conn):
            _oldest, last_, pruned_ = self._bounds(conn)
            if after > last_ or after < pruned_:
                return last_, pruned_, []
            return last_, pruned_, conn.execute("SELECT * FROM feed WHERE id > ? ORDER BY id LIMIT ?",
                                                (after, limit + 1)).fetchall()
        with self.rlock:
            last, pruned, rows = self._read(read)
        if after > last:
            return [], "the last event id %d is past this log's last (%d): the log was made again" % (after, last)
        if after < pruned:
            return [], "events after %d are no longer kept (the log keeps %ds, %d events)" % (
                after, self.retain_s, self.retain_max)
        if len(rows) > limit:
            return [], "more than %d events since %d: re-read the state" % (limit, after)
        return [_row(r) for r in rows], ""

    # -- writing -----------------------------------------------------------------
    def append(self, events, seen=None):
        """Append EVENTS (dicts: kind, fleet, box, sev, subject, repeat,
        payload); returns them with their id and at, in order. SEEN, a
        (name, value), is the collector's new baseline: it is written in the
        same transaction, so a baseline never moves past events that were
        not written (a failed append leaves both as they were)."""
        out = []
        if not events and seen is None:
            return out
        now = self.clock()
        with self.lock:
            self.conn.execute("BEGIN IMMEDIATE")
            try:
                if seen is not None:
                    self.conn.execute("INSERT OR REPLACE INTO seen(name, value) VALUES(?, ?)",
                                      (seen[0], json.dumps(seen[1])))
                for e in events or []:
                    ev = envelope(e, now)
                    cur = self.conn.execute(
                        "INSERT INTO feed(at, at_epoch, kind, fleet, box, sev, subject, repeat, payload)"
                        " VALUES(?,?,?,?,?,?,?,?,?)",
                        (ev["at"], now, ev["kind"], ev["fleet"], ev["box"], ev["sev"],
                         json.dumps(ev["subject"]), ev["repeat"], json.dumps(ev["payload"])))
                    ev["id"] = cur.lastrowid
                    out.append(ev)
                if out:
                    self._prune(now)
                self.conn.execute("COMMIT")
            except Exception:
                self.conn.execute("ROLLBACK")
                raise
        return out

    def _prune(self, now):
        cut = self.conn.execute(
            "SELECT MAX(id) FROM feed WHERE at_epoch < ? OR id <= (SELECT MAX(id) FROM feed) - ?",
            (now - self.retain_s, self.retain_max)).fetchone()[0]
        if cut is not None:
            self.conn.execute("DELETE FROM feed WHERE id <= ?", (cut,))
            if cut > self._meta("pruned_through"):
                self.conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES('pruned_through', ?)", (str(cut),))

    # -- what the collector saw last ---------------------------------------------
    def seen_get(self, name):
        with self.lock:
            row = self.conn.execute("SELECT value FROM seen WHERE name=?", (name,)).fetchone()
        if not row:
            return None
        try:
            return json.loads(row[0])
        except ValueError:
            return None

    def seen_set(self, name, value):
        with self.lock:
            self.conn.execute("INSERT OR REPLACE INTO seen(name, value) VALUES(?, ?)", (name, json.dumps(value)))


def _row(r):
    def js(v):
        try:
            return json.loads(v) if v is not None else None
        except ValueError:
            return None
    return {"id": r[0], "at": r[1], "kind": r[3], "fleet": r[4], "box": r[5], "sev": r[6],
            "subject": js(r[7]), "repeat": r[8], "payload": js(r[9])}


def envelope(e, now=None):
    """Every event's shape, whatever made it (API.md, "The event")."""
    sev = e.get("sev") or "info"
    return {"id": e.get("id"), "at": e.get("at") or _iso(now), "kind": str(e.get("kind") or ""),
            "fleet": str(e.get("fleet") or ""), "box": str(e.get("box") or ""),
            "sev": sev if sev in SEVS else "info", "subject": e.get("subject"),
            "repeat": str(e.get("repeat") or ""), "payload": e.get("payload")}


# --------------------------------------------------------------------------
# The streams
# --------------------------------------------------------------------------

class Stream:
    def __init__(self, buffer):
        self.buffer = buffer
        self.q = deque()
        self.dropped = False
        self.opened = time.time()


class Hub:
    """The open streams: at most MAX open, each with its own bounded buffer."""

    def __init__(self, max_streams=None, buffer=None, wait_s=None):
        self.max = MAX_STREAMS if max_streams is None else max_streams
        self.buffer = BUFFER if buffer is None else buffer
        self.wait_s = PUBLISH_WAIT_S if wait_s is None else wait_s
        self.cond = threading.Condition()
        self.streams = set()
        self.refused = 0
        self.drops = 0

    def open(self):
        with self.cond:
            if len(self.streams) >= self.max:
                self.refused += 1
                return None
            s = Stream(self.buffer)
            self.streams.add(s)
            return s

    def close(self, s):
        with self.cond:
            self.streams.discard(s)

    def count(self):
        with self.cond:
            return len(self.streams)

    def publish(self, events):
        """Hand EVENTS to every open stream, at most a buffer's worth at a
        time. A batch larger than the buffer (a burst of sentinel lines) goes
        in chunks: before each, the streams get up to WAIT_S to make room, so
        only a stream that does not drain (a slow client) is dropped, never
        one that merely had a big batch to take."""
        if not events:
            return
        size = max(1, self.buffer)
        with self.cond:
            for i in range(0, len(events), size):
                chunk = events[i:i + size]
                end = time.time() + self.wait_s
                while True:
                    full = [s for s in self.streams if not s.dropped and len(s.q) + len(chunk) > s.buffer]
                    left = end - time.time()
                    if not full or left <= 0:
                        break
                    self.cond.wait(left)
                for s in self.streams:
                    if s.dropped:
                        continue
                    if len(s.q) + len(chunk) > s.buffer:
                        # A client this far behind is dropped, not waited for
                        # longer: it resumes from the last id it read.
                        s.dropped = True
                        s.q.clear()
                        self.drops += 1
                        continue
                    s.q.extend(chunk)
                self.cond.notify_all()

    def take(self, s, timeout):
        """What S holds (and whether it was dropped), waiting up to TIMEOUT."""
        with self.cond:
            if not s.q and not s.dropped:
                self.cond.wait(timeout)
            out = list(s.q)
            s.q.clear()
            if out:
                # Room again: a publish waiting on this stream goes on.
                self.cond.notify_all()
            return out, s.dropped


class Feed:
    """The log, the hub and the collector's last pass, together."""

    def __init__(self, log_=None, hub=None):
        self.log = log_ or Log()
        self.hub = hub or Hub()
        self.collected_at, self.collect_error = 0.0, ""

    def emit(self, events, seen=None):
        """Write EVENTS (and the collector's baseline SEEN with them, in one
        transaction), then hand them to the streams: never the other way."""
        out = self.log.append(events, seen=seen)
        self.hub.publish(out)
        return out

    def last_id(self):
        return self.log.bounds()[1]

    def heartbeat(self):
        oldest, last, _pruned = self.log.bounds()
        return envelope({"kind": "heartbeat", "repeat": "heartbeat", "payload": {
            "now": round(time.time(), 3), "last_id": last, "oldest_id": oldest,
            "host": {"name": socket.gethostname(), "up": True, "uptime_s": _host_uptime()},
            "floor": {"uptime_s": int(time.time() - STARTED), "version": _version()},
            "persisted": self.log.persisted,
            "streams": {"open": self.hub.count(), "max": self.hub.max},
            "collector": {"at": _iso(self.collected_at) if self.collected_at else "",
                          "error": self.collect_error}}})


def _host_uptime():
    try:
        with open("/proc/uptime", encoding="ascii") as f:
            return int(float(f.read().split()[0]))
    except (OSError, ValueError, IndexError):
        return None


def _version():
    from floor.roster import FLOOR_VERSION
    return FLOOR_VERSION


FEED = None
_feed_lock = threading.Lock()


def feed():
    global FEED
    with _feed_lock:
        if FEED is None:
            FEED = Feed()
        return FEED


# --------------------------------------------------------------------------
# Serving
# --------------------------------------------------------------------------

def _sse(ev):
    data = json.dumps(ev, separators=(",", ":"))
    head = ("id: %d\n" % ev["id"]) if isinstance(ev.get("id"), int) else ""
    return (head + "data: " + data + "\n\n").encode("utf-8")


def _filters(qs):
    kinds = set()
    for v in qs.get("kinds") or []:
        kinds.update(k for k in v.split(",") if k)
    fleets = set()
    for v in qs.get("fleet") or []:
        fleets.update(f for f in v.split(",") if f)
    return kinds, fleets


def _wanted(ev, kinds, fleets):
    if ev["kind"] in ("heartbeat", "reset"):
        return True
    if kinds and ev["kind"] not in kinds:
        return False
    return not fleets or ev["fleet"] in fleets


def reset_event(f, reason, asked):
    oldest, last, _ = f.log.bounds()
    return envelope({"id": last, "kind": "reset", "repeat": "reset",
                     "payload": {"reason": reason, "asked": str(asked)[:40], "last_id": last, "oldest_id": oldest}})


class _Aged(Exception):
    """A stream reached MAX_AGE_S in the middle of a write loop."""


def serve_events(handler, query, f=None):
    """GET /api/v1/events: hold the connection and write events as they come.
    Runs on the request's own thread, which it ends whatever happens."""
    f = f or feed()
    qs = parse_qs(query)
    kinds, fleets = _filters(qs)
    bad = sorted(k for k in kinds if k not in KINDS)
    if bad:
        return handler.send_json(400, {"ok": False, "error": "unknown kind %s (one of: %s)" % (bad[0], ", ".join(KINDS))})
    last = (handler.headers.get("Last-Event-ID") or (qs.get("last_event_id") or [""])[0]).strip()
    # The log's last id BEFORE the stream is open: an event written after it
    # is either in the log past it (replayed below) or handed to the open
    # stream (sent live), never neither.
    start = f.last_id()
    s = f.hub.open()
    if s is None:
        body = json.dumps({"ok": False, "error": "%d event streams are open, the most this floor holds: retry later"
                                                 % f.hub.max, "retry_after": 5}).encode("utf-8")
        handler.send_response(503)
        handler.send_header("Content-Type", "application/json; charset=utf-8")
        handler.send_header("Content-Length", str(len(body)))
        handler.send_header("Retry-After", "5")
        handler.send_header("Cache-Control", "no-store")
        handler.end_headers()
        handler.wfile.write(body)
        return None
    handler.close_connection = True
    try:
        handler.send_response(200)
        handler.send_header("Content-Type", "text/event-stream; charset=utf-8")
        handler.send_header("Cache-Control", "no-store")
        handler.send_header("Connection", "close")
        handler.send_header("X-Accel-Buffering", "no")
        handler.send_header("X-Frame-Options", "DENY")
        handler.send_header("Referrer-Policy", "no-referrer")
        handler.end_headers()
        try:
            handler.connection.settimeout(WRITE_TIMEOUT_S)
        except (AttributeError, OSError):
            pass
        w = handler.wfile
        # The stream's life is checked before every write, a replay's and a
        # batch's too: a client that reads slowly enough never to block a
        # write still cannot hold its thread past MAX_AGE_S.
        end = s.opened + MAX_AGE_S

        def put(ev):
            if time.time() >= end:
                raise _Aged()
            w.write(_sse(ev))
        w.write(("retry: %d\n: crew floor events %s\n\n" % (RETRY_MS, API)).encode("ascii"))
        sent = start
        evs, why = f.log.since(last or start)
        if why:
            r = reset_event(f, why, last or start)
            put(r)
            sent = r["id"]
        else:
            for ev in evs:
                if _wanted(ev, kinds, fleets):
                    put(ev)
                sent = ev["id"]
        put(f.heartbeat())
        beat = time.time()
        while True:
            now = time.time()
            if now >= end:
                break
            evs, dropped = f.hub.take(s, max(0.05, min(beat + HEARTBEAT_S, end) - now))
            if dropped:
                break
            for ev in evs:
                # What the replay above already sent (it may also have been
                # handed to the stream while the replay ran) is not sent twice.
                if not isinstance(ev.get("id"), int) or ev["id"] <= sent:
                    continue
                if _wanted(ev, kinds, fleets):
                    put(ev)
                sent = ev["id"]
            if time.time() - beat >= HEARTBEAT_S:
                put(f.heartbeat())
                beat = time.time()
    except (OSError, ValueError, _Aged):
        # The client went away, stopped reading for WRITE_TIMEOUT_S, or the
        # stream reached its age (the client resumes with its last id).
        pass
    finally:
        f.hub.close(s)
    return None


def serve_log(handler, query, f=None):
    """GET /api/v1/events/log?after=<id>[&kinds=…][&fleet=…]: one page."""
    f = f or feed()
    qs = parse_qs(query)
    kinds, fleets = _filters(qs)
    after = (qs.get("after") or [""])[0]
    oldest, last, _ = f.log.bounds()
    if not after:
        return handler.send_json(200, {"api": API, "events": [], "reset": None, "last_id": last, "oldest_id": oldest})
    evs, why = f.log.since(after)
    return handler.send_json(200, {"api": API, "events": [e for e in evs if _wanted(e, kinds, fleets)],
                                   "reset": reset_event(f, why, after) if why else None,
                                   "last_id": last, "oldest_id": oldest})


ROUTES = ("/api/v1/events", "/api/v1/events/log", "/api/v1/heartbeat", "/api/v1/traffic", "/api/v1/version")


def version():
    return {"api": API, "version": _version(), "floor": "floor@%s" % _version(),
            "routes": list(ROUTES), "kinds": list(KINDS), "sevs": list(SEVS),
            "limits": {"streams": MAX_STREAMS, "buffer": BUFFER, "retain_s": RETAIN_S, "retain_max": RETAIN_MAX,
                       "replay_max": REPLAY_MAX, "heartbeat_s": HEARTBEAT_S, "max_age_s": MAX_AGE_S}}


def traffic(fleet=""):
    """(status, body) for GET /api/v1/traffic: each fleet's cached traffic,
    from its own floor; never a GitHub read."""
    from floor import world
    fl = world.fleet_list()
    if fleet:
        fl = [x for x in fl if x["id"] == fleet]
        if not fl:
            return 404, {"ok": False, "error": "no fleet %r on this host" % fleet}
    with ThreadPoolExecutor(max_workers=max(1, min(8, len(fl)))) as ex:
        got = list(ex.map(lambda x: fleet_traffic(x["id"]), fl))
    return 200, {"api": API, "at": _iso(), "fleets": got}


def fleet_traffic(fid):
    from floor import traffic as tr, world
    if world._is_home(fid):
        snap = tr.snapshot()
        snap["fleet"] = fid
        return snap
    st, js = world._kid_call(fid, "GET", "/api/traffic")
    if st == 200 and isinstance(js, dict):
        js["fleet"] = fid
        return js
    err = (js or {}).get("error") if isinstance(js, dict) else "status %s" % st
    return {"fleet": fid, "repo": "", "source": "unread", "error": err or "status %s" % st, "at": "",
            "runs": [], "prs": [], "releases": [], "deploys": [], "reads": {}, "budget": {}, "interval": tr.TRAFFIC_S}


def cross_site_refusal(handler, path):
    """The v1 routes' guard against another site's page (A16): the same
    `Sec-Fetch-Site: cross-site` refusal as the world's mutating routes
    (world.csrf_refusal), so a page the operator has open cannot spend the
    stream slots with the browser's cached login. The stream is also read
    only as EventSource or fetch reads it (`Sec-Fetch-Dest: empty`), never
    as an image, a frame or a script. A client that sends no Sec-Fetch
    header (curl, a native app) is not a browser page and passes. "" when
    the request passes."""
    if (handler.headers.get("Sec-Fetch-Site") or "").strip().lower() == "cross-site":
        return "a cross-site request is refused"
    dest = (handler.headers.get("Sec-Fetch-Dest") or "").strip().lower()
    if path == "/api/v1/events" and dest and dest != "empty":
        return "the event stream is read with EventSource or fetch, not loaded as %s" % dest[:20]
    return ""


def accept_refusal(handler, path):
    """The stream answers only a client that asks for it: `Accept:
    text/event-stream`, which EventSource always sends and an <img>, a
    <script>, a frame or a form never does. One more hurdle for a page that
    sends no Sec-Fetch header (an older browser), beside cross_site_refusal.
    "" when the request passes."""
    if path != "/api/v1/events":
        return ""
    if "text/event-stream" in (handler.headers.get("Accept") or "").lower():
        return ""
    return "the event stream answers a request that accepts text/event-stream (send Accept: text/event-stream)"


def route(handler, method, path, query):
    """Answer a /api/v1/… request; False when the path is not one."""
    if not path.startswith("/api/v1/") and path != "/api/v1":
        return False
    if handler.children is None:
        handler.send_json(404, {"ok": False, "error": "the API is the host's: ask the floor's front, not a fleet's child"})
        return True
    if path not in ROUTES:
        handler.send_bytes(404, "text/plain; charset=utf-8", b"not found\n")
        return True
    if method != "GET":
        handler.send_bytes(405, "text/plain; charset=utf-8", b"method not allowed\n")
        return True
    why = cross_site_refusal(handler, path)
    if why:
        handler.send_json(403, {"ok": False, "error": why})
        return True
    why = accept_refusal(handler, path)
    if why:
        handler.send_json(406, {"ok": False, "error": why})
        return True
    try:
        if path == "/api/v1/events":
            serve_events(handler, query)
        elif path == "/api/v1/events/log":
            serve_log(handler, query)
        elif path == "/api/v1/heartbeat":
            handler.send_json(200, feed().heartbeat())
        elif path == "/api/v1/version":
            handler.send_json(200, version())
        else:
            st, body = traffic((parse_qs(query).get("fleet") or [""])[0])
            handler.send_json(st, body)
    except Exception as e:                                  # noqa: BLE001
        log("events: GET %s failed: %r" % (path, e))
        try:
            handler.send_json(500, {"ok": False, "error": "the floor could not answer: %s" % e})
        except OSError:
            pass
    return True


# --------------------------------------------------------------------------
# The collector: what changed since the last pass
# --------------------------------------------------------------------------

WARN_PLATES = ("STUCK", "LIMITED", "LOGIN NEEDED", "SILENT", "UNREACHABLE", "WAITING ON A HUMAN")


def _unit_sig(u):
    cur = u.get("cur") if isinstance(u.get("cur"), dict) else None
    return {"status": u.get("status") or "", "hired": u.get("hired") or "", "behaviour": u.get("behaviour") or "",
            "plate": u.get("plate") or "", "role": u.get("role") or "",
            "session": ("%s %s" % (cur.get("kind", ""), cur.get("key", ""))).strip() if cur else ""}


def diff_units(fid, was, units):
    """(events, now) for fleet FID's units against WAS ({box: sig})."""
    now = {}
    for u in units or []:
        if isinstance(u, dict) and u.get("box"):
            now[str(u["box"])] = _unit_sig(u)
    if was is None:
        return [], now
    out = []
    for box, sig in now.items():
        old = was.get(box)
        if old == sig:
            continue
        changed = sorted(k for k in sig if (old or {}).get(k) != sig[k]) if old else ["added"]
        sev = "warning" if any(sig["plate"].startswith(p) for p in WARN_PLATES) else "info"
        out.append({"kind": "unit", "fleet": fid, "box": box, "sev": sev,
                    "subject": {"kind": "unit", "id": "%s/%s" % (fid, box)}, "repeat": "unit:%s/%s" % (fid, box),
                    "payload": dict(sig, op="added" if not old else "changed", changed=changed, was=old)})
    for box, old in was.items():
        if box not in now:
            out.append({"kind": "unit", "fleet": fid, "box": box, "sev": "info",
                        "subject": {"kind": "unit", "id": "%s/%s" % (fid, box)}, "repeat": "unit:%s/%s" % (fid, box),
                        "payload": {"op": "removed", "was": old}})
    return out, now


def polled(snap):
    """Whether a fleet snapshot holds a poll's answer. A floor that has just
    started serves a placeholder (`generated: null`, no units) until its
    first poll lands; that is no data, not a fleet whose members all left."""
    return isinstance(snap, dict) and bool(snap.get("generated"))


def diff_fleet(fid, was, snap):
    """(events, now) for fleet FID's snapshot SNAP: diff_units over a polled
    snapshot; an unpolled one changes nothing and keeps the baseline, so a
    restart is not every unit removed and then added again."""
    if not polled(snap):
        return [], was
    return diff_units(fid, was, snap.get("units"))


def _item_id(it):
    return "%s:%s" % (it.get("source", ""), it.get("ref", ""))


def diff_queue(was, items):
    """(events, now) for Needs you against WAS ({id: [source, kind, fleet]})."""
    now = {}
    full = {}
    for it in items or []:
        if isinstance(it, dict):
            i = _item_id(it)
            now[i] = [it.get("source", ""), it.get("kind", ""), it.get("fleet", "") or ""]
            full[i] = it
    if was is None:
        return [], now
    out = []
    for i in sorted(set(now) - set(was)):
        it = full[i]
        sev = {"critical": "critical", "warn": "warning"}.get(str(it.get("kind")), "info")
        out.append({"kind": "queue", "fleet": now[i][2], "box": str(it.get("from") or ""), "sev": sev,
                    "subject": {"kind": "need", "id": i}, "repeat": "queue:%s" % i,
                    "payload": {"op": "add", "id": i, "item": it}})
    for i in sorted(set(was) - set(now)):
        out.append({"kind": "queue", "fleet": (was[i] + ["", "", ""])[2], "box": "", "sev": "info",
                    "subject": {"kind": "need", "id": i}, "repeat": "queue:%s" % i,
                    "payload": {"op": "resolve", "id": i, "source": (was[i] + [""])[0]}})
    return out, now


def diff_job(was, rec):
    """(events, now) for the host's job record against WAS."""
    if not isinstance(rec, dict) or not rec.get("id"):
        return [], was
    sig = {"id": rec.get("id"), "state": rec.get("state"), "step": rec.get("step") or ""}
    if was is None or was == sig:
        return [], sig
    pub = {k: rec.get(k) for k in ("id", "fleet", "verb", "box", "plan", "argv", "state", "rc", "started",
                                   "ended", "actor", "step")}
    op = "started" if was.get("id") != sig["id"] and sig["state"] == "running" else \
        "ended" if sig["state"] != "running" else "step"
    fleet = rec.get("fleet") or ""
    return [{"kind": "job", "fleet": "" if fleet == "host" else fleet, "box": rec.get("box") or "",
             "sev": "warning" if sig["state"] == "failed" else "info",
             "subject": {"kind": "job", "id": sig["id"]}, "repeat": "job:%s" % sig["id"],
             "payload": dict(pub, op=op)}], sig


def _line_key(line):
    import hashlib
    return hashlib.sha1(line.strip().encode("utf-8", "replace")).hexdigest()[:16]


def _last_stamp(path, nbytes=65536):
    """(at, keys): the `at` of the last line of the JSON-lines log PATH that
    has one, and the keys of the lines stamped in that same second."""
    try:
        with open(path, "rb") as fh:
            fh.seek(0, os.SEEK_END)
            fh.seek(max(0, fh.tell() - nbytes))
            lines = fh.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return "", []
    at, keys = "", []
    for line in reversed(lines):
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if not isinstance(ev, dict) or not ev.get("at"):
            continue
        if at and str(ev["at"]) != at:
            break
        at = str(ev["at"])
        keys.append(_line_key(line))
    return at, keys[:SAME_SECOND_MAX]


def _head(path, n):
    """[fingerprint, bytes] of the first N bytes of PATH (fewer if shorter)."""
    import hashlib
    try:
        with open(path, "rb") as fh:
            data = fh.read(max(0, n))
    except OSError:
        return None
    return [hashlib.sha1(data).hexdigest()[:16], len(data)]


FINDING_META = ("fleet", "severity", "subject", "kind", "what", "needs_human")
KNOWN_MAX = 2000
# The lines of the newest second read, kept to tell them from a new line of
# that same second when the log is read again from its start.
SAME_SECOND_MAX = 500


def read_sentinel_log(was, path, findings=None):
    """(events, now) for the sentinel's log.jsonl past the offset in WAS
    ({"size", "ino", "head", "at", "keys", "known"}). The first sight starts
    at the end.

    A line holds only at, event, id and what: the finding's fleet, severity
    and subject come from findings.json, which the sentinel rewrites WITHOUT
    a finding before it logs that finding `cleared`. So what each finding
    was is kept in `known` while it is open, and its clear carries it.

    A log that was replaced is read from its start, but only its lines
    stamped after the newest line already read (`at`), or in that same second
    and not one of the lines already read then (`keys`), are new: the same
    lines are never sent twice as fresh alerts, and a new one is not lost.
    Replaced means a new inode (a restore, an editor), a log that shrank, or
    one whose first HEAD_BYTES (`head`, as many as it had) are not what they
    were: a copy over it in place, or a new file that was handed the old
    inode, which may also be longer.
    """
    try:
        st = os.stat(path)
    except OSError:
        return [], was
    findings = findings if isinstance(findings, dict) else {}
    known = dict((was or {}).get("known") or {})
    for i, f in findings.items():
        if isinstance(f, dict):
            known[str(i)] = {k: f.get(k) for k in FINDING_META}
    if len(known) > KNOWN_MAX:
        # Before any return: a pass that reads no line still keeps it bounded.
        known = dict(list(known.items())[-KNOWN_MAX:])
    now = {"size": st.st_size, "ino": st.st_ino, "head": _head(path, min(HEAD_BYTES, st.st_size)),
           "at": (was or {}).get("at") or "", "keys": list((was or {}).get("keys") or []), "known": known}
    if was is None:
        now["at"], now["keys"] = _last_stamp(path)
        return [], now
    same = was.get("ino") == st.st_ino and was.get("size", 0) <= st.st_size
    head = was.get("head")
    if same and isinstance(head, list) and len(head) == 2:
        same = _head(path, head[1]) == head
    if not same and not now["at"]:
        # Replaced, and no line was ever read with a time to tell old from
        # new: start at its end, as on a first sight.
        now["at"], now["keys"] = _last_stamp(path)
        return [], now
    start = was.get("size", 0) if same else 0
    after, after_keys = ("", set()) if same else (now["at"], set(now["keys"]))
    if start == st.st_size:
        return [], now
    out = []
    try:
        with open(path, "rb") as fh:
            fh.seek(start)
            data = fh.read(1024 * 1024)
    except OSError:
        return [], was
    # Only whole lines: a line being written is read next pass.
    cut = data.rfind(b"\n") + 1
    now["size"] = start + cut
    for line in data[:cut].decode("utf-8", "replace").splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if not isinstance(ev, dict) or not ev.get("id"):
            continue
        at = str(ev.get("at") or "")
        key = _line_key(line)
        if after and (at < after or (at == after and key in after_keys)):
            continue
        if at > now["at"]:
            now["at"], now["keys"] = at, [key]
        elif at and at == now["at"] and key not in now["keys"]:
            now["keys"] = (now["keys"] + [key])[-SAME_SECOND_MAX:]
        fid = str(ev["id"])
        f = findings.get(fid) if isinstance(findings.get(fid), dict) else known.get(fid) or {}
        event = str(ev.get("event") or "")
        if event == "cleared":
            known.pop(fid, None)
        sev = "info"
        if event == "opened":
            sev = "critical" if f.get("severity") == "critical" else "warning"
        out.append({"at": str(ev.get("at") or "") or None, "kind": "alert",
                    "fleet": str(ev.get("fleet") or f.get("fleet") or ""), "box": "",
                    "sev": sev, "subject": {"kind": "finding", "id": fid}, "repeat": fid,
                    "payload": {"event": event, "id": fid, "what": ev.get("what") or f.get("what") or "",
                                "by": ev.get("by") or "", "finding_subject": f.get("subject") or "",
                                "finding_kind": f.get("kind") or fid.split(":", 1)[0],
                                "severity": f.get("severity") or "", "needs_human": bool(f.get("needs_human"))}})
    return out, now


def _activity_key(i):
    import hashlib
    return hashlib.sha1(json.dumps(i, sort_keys=True).encode()).hexdigest()[:16]


def diff_activity(was, items, limit=None, cut=None, count_at=None):
    """(events, now) for activity items newer than WAS ({"cursor", "keys"}).
    The member-session lines are the unit events' (their times are
    estimated from minutes ago, so they would repeat).

    ITEMS is world.activity()'s answer, which holds at most LIMIT lines (the
    newest). An answer that full may have left older new lines out, and so
    may a journal that grew more than world.activity() reads of it (CUT, the
    journals activity_cut() names): those are not silently lost, the pass
    opens with a `reset` (re-read the activity), then sends the lines it has.
    A full answer is a reset only when what it left out could be new: its
    oldest line is past the cursor, or a line of the cursor's own second is
    one not read yet. So 200 lines or more in one second are a reset once,
    not on every pass after.

    COUNT_AT(at), when given, is how many lines the sources hold stamped AT
    (activity_count): kept as `n` for the cursor's second, it tells a full
    answer that holds only seen lines of that second from one that left a
    line written in it after the last pass out (a reset, once)."""
    raw = [i for i in items or [] if isinstance(i, dict) and i.get("at")]
    items = [i for i in raw if i.get("source") != "session"]
    cursor = max([i["at"] for i in items] or [""])
    if was is None:
        keys = [_activity_key(i) for i in items if i["at"] == cursor]
        capped = bool(limit) and len(raw) >= limit and count_at is not None
        return [], {"cursor": cursor, "keys": keys, "n": count_at(cursor) if capped else len(keys)}
    prev, seen = was.get("cursor", ""), set(was.get("keys") or [])
    capped = bool(limit) and len(raw) >= limit
    full = capped and (
        min(i["at"] for i in raw) > prev or any(i["at"] == prev and _activity_key(i) not in seen for i in items))
    # A full answer whose oldest line is the cursor's second, every line of it
    # seen: a line written in that second since may be the one cut. The count
    # of that second's lines says whether one was.
    n_prev = None
    late = False
    if capped and not full and count_at is not None and min(i["at"] for i in raw) == prev:
        n_prev = count_at(prev)
        late = isinstance(was.get("n"), int) and n_prev > was["n"]
    out = []
    if full or late or cut:
        why = []
        if full:
            why.append("%d activity lines or more since the last pass" % limit)
        if late:
            why.append("a line stamped %s, past the %d lines of that second the last pass read" % (prev, was["n"]))
        if cut:
            why.append("more than %d KiB of %s since the last pass" % (TAIL_BYTES // 1024, ", ".join(cut)))
        out.append({"kind": "reset", "sev": "warning", "subject": None, "repeat": "reset",
                    "payload": {"reason": "%s: older ones may not have been read; re-read the activity"
                                          % "; ".join(why), "source": "activity"}})
    for i in sorted(items, key=lambda x: x["at"]):
        if i["at"] < prev:
            continue
        if i["at"] == prev and _activity_key(i) in seen:
            continue
        out.append({"at": i["at"], "kind": "activity", "fleet": i.get("fleet", ""), "box": i.get("box", ""),
                    "sev": "warning" if i.get("level") == "bad" else "info",
                    "subject": {"kind": i.get("source", ""), "id": ""}, "repeat": "activity:%s" % i.get("source", ""),
                    "payload": {"source": i.get("source", ""), "text": i.get("text", ""), "level": i.get("level", "")}})
    newest = max([prev] + [i["at"] for i in items])
    keys = [_activity_key(i) for i in items if i["at"] == newest]
    # How many lines the newest second holds: all in this answer unless it
    # was capped, then counted from the sources.
    n = len(keys)
    if capped and count_at is not None:
        n = n_prev if (newest == prev and n_prev is not None) else count_at(newest)
    if newest == prev:
        # What this answer holds of the cursor's second first, so a line it
        # will hold again is never the one let go.
        keys = (keys + sorted(seen.difference(keys)))[:2 * ACTIVITY_LIMIT]
    return out, {"cursor": newest, "keys": keys, "n": n}


def _activity_sources():
    """[(label, path, json)]: every file world.activity() reads with its
    64 KiB tail, in its order (events.py holds the two lists together)."""
    from floor import world
    from floor.jobs import host_state_dir
    out = [("the host's jobs journal", os.path.join(host_state_dir(), ".host-jobs-journal.log"), False),
           ("the world's journal", world._journal_path(), False)]
    for f in world.fleet_list():
        for name in (".jobs-journal.log", ".roster-journal.log", ".registry-journal.log",
                     ".credentials-journal.log", ".config-journal.log"):
            out.append(("%s's %s" % (f["id"], name.strip(".")), os.path.join(f["dir"], name), False))
    try:
        sd = os.path.dirname(((world.SECTIONS["policy"].value or {}).get("sched_dir") or ""))
    except (AttributeError, KeyError, TypeError):
        sd = ""
    if sd:
        out.append(("the sentinel's log", os.path.join(sd, "sentinel", "log.jsonl"), True))
    return out


def _line_at(line, is_json):
    """The stamp world.activity() reads off one tail LINE ("" for none)."""
    from floor import world
    if is_json:
        try:
            ev = json.loads(line)
        except ValueError:
            return ""
        return str(ev.get("at") or "") if isinstance(ev, dict) else ""
    m = world.RE_TS.match(line)
    return m.group(1) if m else ""


def activity_count(at):
    """How many lines the activity sources' tails hold stamped AT."""
    from floor import world
    n = 0
    for _label, path, is_json in _activity_sources():
        n += sum(1 for line in world._tail(path, TAIL_BYTES) if _line_at(line, is_json) == at)
    return n


def activity_sizes():
    """{path: [inode, size]} of every activity source there is, taken before
    a pass reads them (so never past what it read)."""
    out = {}
    for _label, path, _is_json in _activity_sources():
        try:
            st = os.stat(path)
        except OSError:
            continue
        out[path] = [st.st_ino, st.st_size]
    return out


def _first_line_end(path, size):
    """The offset where the first line world._tail keeps of PATH (SIZE bytes,
    more than TAIL_BYTES) starts: it drops the window's first line."""
    try:
        with open(path, "rb") as fh:
            fh.seek(size - TAIL_BYTES)
            k = fh.read(TAIL_BYTES).find(b"\n")
    except OSError:
        return 0
    return size if k < 0 else size - TAIL_BYTES + k + 1


def activity_cut(cursor, sizes=None):
    """The activity sources (labels) that lost lines to world.activity()'s
    TAIL_BYTES read since the last pass. SIZES, activity_sizes() of the last
    pass, when there is one:
      - the same file, grown: lost when the window now starts past where the
        last pass's read ended, whatever the lines' stamps (a write of 64 KiB
        or more in the cursor's own second, or on a first sight with nothing
        in it, is a cut too); or when the window starts with a line stamped
        after CURSOR (the file was truncated in place and regrew past its old
        size: what plain growth keeps there is a line already read);
      - a file new since then, or replaced (another inode, or shorter): lost
        when the window starts with a line stamped at or after CURSOR (a
        line of the cursor's second before it may not have been read), or,
        with no cursor yet, whenever it is past TAIL_BYTES."""
    out = []
    for label, path, is_json in _activity_sources():
        try:
            st = os.stat(path)
        except OSError:
            continue
        if st.st_size <= TAIL_BYTES:
            continue
        prev = (sizes or {}).get(path) if isinstance(sizes, dict) else None
        if isinstance(prev, list) and len(prev) == 2 and prev[0] == st.st_ino and prev[1] <= st.st_size:
            if _first_line_end(path, st.st_size) > prev[1]:
                out.append(label)
            elif cursor and _first_at(path, is_json) > cursor:
                out.append(label)
            continue
        if not cursor:
            if isinstance(sizes, dict):
                out.append(label)
            continue
        at = _first_at(path, is_json)
        if at and at >= cursor:
            out.append(label)
    return out


def _first_at(path, is_json):
    """The stamp of the first stamped line world.activity() reads of PATH."""
    return next((a for a in (_line_at(line, is_json) for line in _tail(path)) if a), "")


def _tail(path):
    from floor import world
    return world._tail(path, TAIL_BYTES)


def activity_pass(was):
    """(events, now) for one pass over the activity: the sources' sizes, then
    world.activity() past the cursor, then what was cut since WAS."""
    from floor import world
    was = was if isinstance(was, dict) else None
    cursor = (was or {}).get("cursor", "")
    sizes = activity_sizes()
    items = world.activity(since=_before(cursor), limit=ACTIVITY_LIMIT)["items"]
    cut = activity_cut(cursor, was.get("sizes")) if was is not None else []
    out, now = diff_activity(was, items, ACTIVITY_LIMIT, cut, count_at=activity_count)
    now["sizes"] = sizes
    return out, now


def _before(iso):
    """ISO one second before ISO ("" stays ""): activity's `since` is strict,
    and a line stamped in the cursor's own second may land after the pass."""
    try:
        t = calendar.timegm(time.strptime(iso, "%Y-%m-%dT%H:%M:%SZ"))
    except (ValueError, OverflowError):
        return ""
    return _iso(t - 1)


def read_store(fid, path, was, limit=500):
    """(events, now) for a fleet store's event log past seq WAS."""
    from floor import store as fleet_store
    try:
        conn = fleet_store.connect(path, readonly=True)
    except (Exception, SystemExit):                         # noqa: BLE001
        return [], was
    try:
        top = conn.execute("SELECT COALESCE(MAX(seq), 0) FROM events").fetchone()[0]
        if was is None or was > top:
            return [], top
        rows = conn.execute("SELECT seq, at, kind, box, type, verdict, reason, msg_id FROM events"
                            " WHERE seq > ? ORDER BY seq LIMIT ?", (was, limit)).fetchall()
    except sqlite3.Error:
        return [], was
    finally:
        conn.close()
    out = []
    for r in rows:
        seq, at, kind, box, typ, verdict, reason, mid = (r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7])
        is_ask = typ == "ask" or kind == "ask-answer"
        out.append({"at": at or None, "kind": "ask" if is_ask else "bus", "fleet": fid, "box": box or "",
                    "sev": "warning" if verdict == "rejected" else "info",
                    "subject": {"kind": "message", "id": "%s:%s" % (box or "", mid or "")},
                    "repeat": "%s:%s:%s" % ("ask" if is_ask else "bus", box or "", typ or kind),
                    "payload": {"store_kind": kind, "type": typ, "verdict": verdict, "reason": reason,
                                "msg_id": mid, "seq": seq}})
    return out, (rows[-1][0] if rows else was)


def diff_traffic(fid, was, snap):
    """(events, now) for a fleet's traffic against WAS."""
    if not isinstance(snap, dict) or snap.get("source") not in ("app",) or not snap.get("at"):
        return [], was
    # A run's lane is in its key: a lane that changes once the open pull
    # requests or the default branch are read re-emits the run, so the last
    # `ci` event a client saw carries its final lane.
    now = {"runs": {str(r["id"]): [r["state"], r.get("conclusion"), r.get("lane")] for r in snap.get("runs") or []},
           "prs": {str(p["number"]): [p["head"], p["state"]] for p in snap.get("prs") or []},
           "releases": {str(r["id"]): [r["draft"], r.get("published")] for r in snap.get("releases") or []}}
    if was is None:
        return [], now
    out = []
    repo = snap.get("repo", "")
    for r in snap.get("runs") or []:
        i = str(r["id"])
        if (was.get("runs") or {}).get(i) == now["runs"][i]:
            continue
        sev = "warning" if r.get("ok") is False else "info"
        out.append({"kind": "ci", "fleet": fid, "box": "", "sev": sev, "subject": {"kind": "run", "id": i},
                    "repeat": "ci:%s:%s:%s" % (repo, r.get("path", ""), r.get("pr") or r.get("head_branch", "")),
                    "payload": dict(r, op="run")})
    for p in snap.get("prs") or []:
        i = str(p["number"])
        if (was.get("prs") or {}).get(i) == now["prs"][i]:
            continue
        old = (was.get("prs") or {}).get(i)
        op = "opened" if old is None else "head" if old[0] != p["head"] else "state"
        out.append({"kind": "ci", "fleet": fid, "box": "", "sev": "info", "subject": {"kind": "pr", "id": i},
                    "repeat": "pr:%s#%s" % (repo, i), "payload": dict(p, op=op)})
    for i in sorted(set(was.get("prs") or {}) - set(now["prs"])):
        out.append({"kind": "ci", "fleet": fid, "box": "", "sev": "info", "subject": {"kind": "pr", "id": i},
                    "repeat": "pr:%s#%s" % (repo, i),
                    "payload": {"op": "gone", "number": int(i) if i.isdigit() else i, "repo": repo,
                                "state": "closed", "head": (was["prs"][i] + [""])[0]}})
    for r in snap.get("releases") or []:
        i = str(r["id"])
        if (was.get("releases") or {}).get(i) == now["releases"][i]:
            continue
        out.append({"kind": "ci", "fleet": fid, "box": "", "sev": "info", "subject": {"kind": "release", "id": i},
                    "repeat": "release:%s" % repo, "payload": dict(r, op="release")})
    return out, now


class Collector:
    """One pass over every source; run() is the front's thread."""

    def __init__(self, f=None):
        self.f = f or feed()
        self.stop = threading.Event()

    def _swap(self, name, fn):
        """Run FN(was) -> (events, now); write the events and the new
        baseline in one transaction, then publish. A write that fails moves
        neither, so the next pass finds the same change again."""
        was = self.f.log.seen_get(name)
        events, now = fn(was)
        seen = (name, now) if now is not None and now != was else None
        if events or seen:
            self.f.emit(events, seen=seen)
        return events

    def pass_once(self, active=True):
        from floor import ask, world
        from floor.jobs import _paths, _read_json
        errors = []

        def guard(what, fn):
            try:
                fn()
            except Exception as e:                          # noqa: BLE001 — one source never stops the rest
                errors.append("%s: %s: %s" % (what, type(e).__name__, e))
        fl = world.fleet_list()
        names = [x["id"] for x in fl]
        with ThreadPoolExecutor(max_workers=max(1, min(8, len(fl) or 1))) as ex:
            snaps = dict(zip(names, ex.map(world._fetch, names)))
            traffics = dict(zip(names, ex.map(fleet_traffic, names)))
        for fid in names:
            snap, err = snaps.get(fid, (None, "not read"))
            if snap is not None:
                guard("units", lambda: self._swap("units:%s" % fid, lambda was: diff_fleet(fid, was, snap)))
            guard("traffic", lambda: self._swap("traffic:%s" % fid, lambda was: diff_traffic(fid, was, traffics.get(fid))))
        # A fleet that is gone: its units leave the world.
        for name in self._names("units:"):
            fid = name[len("units:"):]
            if fid not in names:
                guard("units", lambda: self._swap(name, lambda was: diff_units(fid, was, [])))
        needs = world.SECTIONS["needs"].get() if active else world.SECTIONS["needs"].value
        if isinstance(needs, dict) and isinstance(needs.get("items"), list):
            guard("queue", lambda: self._swap("queue", lambda was: diff_queue(was, needs["items"])))
        guard("job", lambda: self._swap("job", lambda was: diff_job(was, _read_json(_paths()[2]))))
        policy = world.SECTIONS["policy"].get() if active else world.SECTIONS["policy"].value
        sd = os.path.dirname(((policy or {}).get("sched_dir") or "")) if isinstance(policy, dict) else ""
        if sd:
            d = os.path.join(sd, "sentinel")
            findings = {}
            try:
                with open(os.path.join(d, "findings.json"), encoding="utf-8") as fh:
                    findings = json.load(fh)
            except (OSError, ValueError):
                findings = {}
            guard("alert", lambda: self._swap("sentinel", lambda was: read_sentinel_log(
                was, os.path.join(d, "log.jsonl"), findings if isinstance(findings, dict) else {})))
        guard("activity", lambda: self._swap("activity", activity_pass))
        try:
            stores = ask.stores()
        except (Exception, SystemExit) as e:                # noqa: BLE001
            stores = []
            errors.append("bus: %s" % e)
        for fid, p in stores:
            guard("bus", lambda: self._swap("store:%s" % p, lambda was: read_store(fid, p, was)))
        self.f.collected_at = time.time()
        self.f.collect_error = "; ".join(errors)[:500]

    def _names(self, prefix):
        with self.f.log.lock:
            rows = self.f.log.conn.execute("SELECT name FROM seen WHERE name LIKE ?", (prefix + "%",)).fetchall()
        return [r[0] for r in rows]

    def run(self):
        while not self.stop.is_set():
            active = self.f.hub.count() > 0
            try:
                self.pass_once(active=active)
            except Exception as e:                          # noqa: BLE001 — the thread outlives any pass
                self.f.collect_error = "%s: %s" % (type(e).__name__, e)
            self.stop.wait(COLLECT_S if active else IDLE_S)

    def start(self):
        threading.Thread(target=self.run, daemon=True, name="events-collector").start()
        return self
