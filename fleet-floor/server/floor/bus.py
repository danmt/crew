"""The outbox bus, host half (#984): collect, judge, store, ack, reply.

WHAT IT IS. Every member box has two maildirs under its duty dir, `outbox/`
and `inbox/`, each `tmp/ new/ cur/`. An agent asks the host by posting one
JSON file (`shared/bin/crew-post.sh`: written to outbox/tmp/, renamed into
outbox/new/). This module keeps one long-lived watcher per member,
`shared/bin/crew-outbox-watch.sh`, run through the one door into a box
(boxentry.box_exec, as the agent), and reads its stream:

    box --MSG <id> <b64>-->  host   judge, append to the event log, then ACK
    host --ACK <id>------->  box    the message moves outbox/new/ -> cur/
    host --REPLY <id> <b64>> box    written to inbox/tmp/, renamed into new/
    box --REPLIED <id>---->  host   the reply is marked delivered

The box opens nothing: the connection is the host's exec, as the engine-tools
security model requires.

THE SENDER is the box whose stream the message came up, and nothing else. A
field in the message that names a sender (`sender`, `from`, `box`, …) is
ignored: it is kept in the stored payload, as everything the box sent is, and
never read.

JUDGING. The engine defines every message type: TYPES maps a type to the
roles that may send it and the fields it requires. A message is rejected when
it is not a JSON object, has no type, names a type TYPES does not hold, or
comes from a member none of whose roles may send it. Phase 1 ships TYPES
empty — the bus delivers, nothing acts — so today every message is rejected
as unknown, and that is the correct, logged, replied answer. Phase 2 adds the
first acting types (`rerun`, `merge-approved`).

EXACTLY ONCE. The event row and any reply it owes are written in ONE
transaction, keyed UNIQUE on (kind, box, message id); the ack is sent after
the commit. A host that dies between the two leaves the message in new/; the
watcher sends it again on its next pass (or its restart), the store finds the
row already there, inserts nothing, and the host acks. A rejected message is
acked too — it is stored, with the reason, and the reply says why.

SUPERVISION. `Bus.start()` runs one thread per roster member, each running
the watcher and restarting it whenever it exits (a box asleep fails at once;
the retry backs off to BACKOFF_MAX_S and resets after a stream that lived).
The roster is re-read every ROSTER_EVERY_S, so a hired member gets a watcher
and a retired one loses it. CREW_BUS=0 turns the whole collector off.

Stdlib only, like the rest of the floor.
"""

import base64
import json
import os
import re
import subprocess
import threading
import time

from floor import store as fleet_store

NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
MAX_BYTES = 65536
BACKOFF_MIN_S = 2
BACKOFF_MAX_S = int(os.environ.get("CREW_BUS_BACKOFF_MAX_S", "30") or 30)
ROSTER_EVERY_S = 10
LIVED_S = 60
WATCH_SCRIPT = "exec ${DUTY_DIR:-$HOME/duty}/bin/crew-outbox-watch.sh"

# Fields a message may carry that claim an identity. The sender is the box;
# these are ignored (never read), so a message cannot speak for another member.
SENDER_FIELDS = ("sender", "from", "box", "member", "agent", "role", "roles")

# The message type registry: type -> {"roles": set of roles that may send it,
# "required": tuple of fields it must carry}. Engine-defined; empty in phase 1.
TYPES = {}


def register_type(name, roles, required=()):
    """Add a type to the registry (phase 2's acting types; tests' fixtures)."""
    TYPES[name] = {"roles": set(roles), "required": tuple(required)}


def _log(msg):
    try:
        from floor.ping import log
    except Exception:                                   # noqa: BLE001
        return
    log("bus: %s" % msg)


def roles_of(box):
    """The member's roles off the roster line (its role column, comma-joined)."""
    from floor.roster import read_roster
    for u in read_roster():
        if u.get("box") == box:
            return [r.strip() for r in (u.get("room") or "").split(",") if r.strip()]
    return []


# --------------------------------------------------------------------------
# judging
# --------------------------------------------------------------------------

def judge(raw, roles):
    """(type, verdict, reason) for one message's bytes from a member with
    `roles`. The sender is not an input: it is never read from the message."""
    if len(raw) > MAX_BYTES:
        return None, "rejected", "too large: %d bytes, the bus takes at most %d" % (len(raw), MAX_BYTES)
    try:
        msg = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None, "rejected", "not JSON"
    if not isinstance(msg, dict):
        return None, "rejected", "not a JSON object"
    mtype = msg.get("type")
    if not isinstance(mtype, str) or not mtype:
        return None, "rejected", "no type"
    for f in ("repo", "ref", "body"):
        if f in msg and not isinstance(msg[f], str):
            return mtype, "rejected", "%s must be a string" % f
    spec = TYPES.get(mtype)
    if spec is None:
        return mtype, "rejected", "unknown type %r" % mtype
    if not set(roles) & spec["roles"]:
        return mtype, "rejected", "role %s may not send %r (allowed: %s)" % (
            ",".join(roles) or "(none)", mtype, ",".join(sorted(spec["roles"])) or "nobody")
    missing = [f for f in spec["required"] if f not in msg]
    if missing:
        return mtype, "rejected", "%r requires %s" % (mtype, ", ".join(missing))
    return mtype, "accepted", ""


# --------------------------------------------------------------------------
# the store side: append, owe a reply, deliver
# --------------------------------------------------------------------------

def reply_body(msg_id, mtype, outcome, reason):
    return json.dumps({"re": msg_id, "type": mtype, "outcome": outcome,
                       "reason": reason, "at": fleet_store.now_iso()},
                      sort_keys=True)


class _Conn:
    """The caller's connection when it holds one (a stream keeps one for its
    life), else a fresh one closed on exit — a writer's connect() refreshes
    the rates table, which is not a cost to pay on every line of a stream."""

    def __init__(self, conn, path):
        self.given, self.path, self.conn = conn, path, None

    def __enter__(self):
        self.conn = self.given or fleet_store.connect(self.path)
        return self.conn

    def __exit__(self, *exc):
        if self.given is None and self.conn is not None:
            self.conn.close()


def collect(box, msg_id, raw, roles=None, path=None, now=None, conn=None):
    """Judge one message and append it to the event log, with the reply it
    owes, in one transaction. Returns (verdict, reason, new) — `new` False
    when (box, msg_id) was already stored, which is a duplicate to ack, not
    a second event. Raises on a bad id: nothing is stored or acked for it."""
    if not NAME_RE.match(msg_id or ""):
        raise ValueError("bad message id %r" % (msg_id,))
    roles = roles_of(box) if roles is None else list(roles)
    mtype, verdict, reason = judge(raw, roles)
    at = fleet_store.now_iso(now)
    with _Conn(conn, path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            have = conn.execute(
                "SELECT verdict, reason FROM events WHERE kind='bus-message' AND box=? AND msg_id=?",
                (box, msg_id)).fetchone()
            if have is not None:
                conn.execute("COMMIT")
                return have["verdict"], have["reason"] or "", False
            conn.execute(
                "INSERT INTO events(at, kind, box, roles, msg_id, type, verdict, reason, payload)"
                " VALUES(?, 'bus-message', ?, ?, ?, ?, ?, ?, ?)",
                (at, box, ",".join(roles), msg_id, mtype, verdict, reason or None,
                 raw.decode("utf-8", errors="replace")))
            if verdict == "rejected":
                conn.execute(
                    "INSERT OR IGNORE INTO bus_replies(box, name, body, created_at) VALUES(?,?,?,?)",
                    (box, msg_id + ".reply", reply_body(msg_id, mtype, "rejected", reason), at))
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    return verdict, reason, True


def reply(box, name, body, path=None, now=None, conn=None):
    """Owe `box` a reply: `body` (a str) lands in its inbox/new/<name> the
    next time its watcher is up. Idempotent on (box, name)."""
    if not NAME_RE.match(name or ""):
        raise ValueError("bad reply name %r" % (name,))
    with _Conn(conn, path) as c:
        c.execute("INSERT OR IGNORE INTO bus_replies(box, name, body, created_at) VALUES(?,?,?,?)",
                  (box, name, body, fleet_store.now_iso(now)))


def owed_replies(box, path=None, conn=None):
    with _Conn(conn, path) as c:
        return [(r["name"], r["body"]) for r in c.execute(
            "SELECT name, body FROM bus_replies WHERE box=? AND delivered_at IS NULL ORDER BY created_at, name",
            (box,))]


def mark_delivered(box, name, path=None, now=None, conn=None):
    with _Conn(conn, path) as c:
        c.execute("UPDATE bus_replies SET delivered_at=? WHERE box=? AND name=? AND delivered_at IS NULL",
                  (fleet_store.now_iso(now), box, name))


# --------------------------------------------------------------------------
# one stream
# --------------------------------------------------------------------------

def watch_command(box):
    """The argv that runs the watcher in `box`, through the one door."""
    from floor.boxentry import box_exec
    return box_exec(box, "bash", "-lc", WATCH_SCRIPT)


def serve_stream(box, proc, roles_for=None, path=None):
    """Read one watcher's stream until it ends. Returns the number of
    messages stored. Every line is answered before the next is read, and the
    owed replies are offered after each, so a reply waits at most one TICK."""
    stored = 0
    offered = set()
    conn = fleet_store.connect(path)

    def send(line):
        proc.stdin.write(line + "\n")
        proc.stdin.flush()

    def offer():
        for name, body in owed_replies(box, conn=conn):
            if name in offered:
                continue
            send("REPLY %s %s" % (name, base64.b64encode(body.encode("utf-8")).decode("ascii")))
            offered.add(name)

    try:
        offer()
        for line in proc.stdout:
            line = line.rstrip("\n")
            if line.startswith("MSG "):
                parts = line.split(" ", 2)
                if len(parts) != 3 or not NAME_RE.match(parts[1]):
                    _log("%s: a malformed MSG line was ignored" % box)
                    continue
                msg_id = parts[1]
                try:
                    raw = base64.b64decode(parts[2], validate=True)
                except ValueError:
                    _log("%s: %s did not decode; not acked, it will be sent again" % (box, msg_id))
                    continue
                roles = roles_for(box) if roles_for else None
                verdict, reason, new = collect(box, msg_id, raw, roles=roles, conn=conn)
                if new:
                    stored += 1
                    _log("%s: %s %s%s" % (box, msg_id, verdict, (" — " + reason) if reason else ""))
                send("ACK %s" % msg_id)
            elif line.startswith("REPLIED "):
                name = line[len("REPLIED "):]
                if NAME_RE.match(name):
                    mark_delivered(box, name, conn=conn)
            offer()
    except (BrokenPipeError, OSError, ValueError) as e:
        _log("%s: stream ended: %s" % (box, e))
    finally:
        conn.close()
    return stored


# --------------------------------------------------------------------------
# supervision
# --------------------------------------------------------------------------

class Bus:
    """One watcher per member, each restarted whenever it exits."""

    def __init__(self, members=None, command=None, roles_for=None, path=None):
        self._members = members      # callable -> list of box names; default the roster
        self._command = command or watch_command
        self._roles_for = roles_for
        self._path = path
        self._threads = {}
        self._stop = {}
        self._procs = {}
        self._lock = threading.Lock()
        self._halt = threading.Event()

    def members(self):
        if self._members:
            return list(self._members())
        from floor.roster import read_roster
        return [u["box"] for u in read_roster() if u.get("box")]

    def _run(self, box, stop):
        backoff = BACKOFF_MIN_S
        while not stop.is_set() and not self._halt.is_set():
            t0 = time.time()
            try:
                proc = subprocess.Popen(self._command(box), stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                        text=True, bufsize=1, start_new_session=True)
            except OSError as e:
                _log("%s: watcher did not start: %s" % (box, e))
                proc = None
            if proc is not None:
                with self._lock:
                    self._procs[box] = proc
                try:
                    serve_stream(box, proc, self._roles_for, self._path)
                finally:
                    with self._lock:
                        self._procs.pop(box, None)
                    _kill(proc)
            if time.time() - t0 >= LIVED_S:
                backoff = BACKOFF_MIN_S
            if stop.wait(backoff) or self._halt.is_set():
                break
            backoff = min(backoff * 2, BACKOFF_MAX_S)

    def reconcile(self):
        want = set(self.members())
        with self._lock:
            for box in want - set(self._threads):
                stop = threading.Event()
                t = threading.Thread(target=self._run, args=(box, stop), daemon=True,
                                     name="bus-%s" % box)
                self._threads[box], self._stop[box] = t, stop
                t.start()
            for box in set(self._threads) - want:
                self._stop.pop(box).set()
                self._threads.pop(box)
                proc = self._procs.get(box)
                if proc is not None:
                    _kill(proc)

    def loop(self):
        while not self._halt.is_set():
            try:
                self.reconcile()
            except Exception as e:                      # noqa: BLE001
                _log("roster read failed: %s" % e)
            self._halt.wait(ROSTER_EVERY_S)

    def start(self):
        threading.Thread(target=self.loop, daemon=True, name="bus").start()
        return self

    def stop(self):
        self._halt.set()
        with self._lock:
            for s in self._stop.values():
                s.set()
            for p in list(self._procs.values()):
                _kill(p)


def _kill(proc):
    try:
        if proc.stdin:
            proc.stdin.close()
    except OSError:
        pass
    try:
        proc.wait(5)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, 15)
        except OSError:
            proc.kill()
        try:
            proc.wait(5)
        except subprocess.TimeoutExpired:
            pass


def enabled():
    return os.environ.get("CREW_BUS", "1") != "0"
