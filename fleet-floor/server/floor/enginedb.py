"""The engine database: one SQLite file for the whole host (#1085, L0).

WHAT L0 SHIPS. A shape, not a store. This module declares the engine
database's path, its schema v1 and a `connect` that refuses any file that is
not an engine database before it writes a byte. Nothing in production calls
it yet: every reader and writer keeps its own file (`<CONFIG_DIR>/store/
fleet.sqlite`, `<host state dir>/feed/events.sqlite`, `<host state dir>/sched/
history.sqlite`) until lane L2c moves it, in order:

  C1  the fleet registry (`register_fleet`, `fleet_uid`, `retire_fleet`,
      `next_id`: stubs here) and the home-fleet rule;
  C2  store.py's ingest and readers, and the multi-store callers;
  C3  `events` and `bus_replies` with every user of them, in one PR;
  C4  the feed log (`feed_*`);
  C5  the scheduler history (`sched_*`);
  C6  backup, verify, restore, reset, drills; the old files and their env
      vars (CREW_FLOOR_STORE, CREW_EVENTS_DB) are deleted.

fleet-floor/test/contract.py pins this schema (S1), its key rule (S2), and
every ported table against the source it ports (S6), so the cutover is a
pure repoint against a shape nobody has to design again.

WHERE. `CREW_ENGINE_DB` when set (fixtures), otherwise
`<host state dir>/db/engine.sqlite`: the host state dir is the one the CLI and
the floor already share (floor.jobs.host_state_dir). Not under CONFIG_DIR
(that is one fleet's definition directory) and not under `state/engine/`
(backup excludes it: it holds the App key). The directory is 0700 and the
file 0600, set by the writer that creates them.

KEYS. Every per-fleet table (K1) leads every PRIMARY KEY, UNIQUE and index
with `fleet_uid TEXT NOT NULL REFERENCES fleets(fleet_uid)`; the one
exception is an INTEGER PRIMARY KEY AUTOINCREMENT (`events.seq`), whose
UNIQUE keys still lead with it. Host tables (K2) are listed in HOST_TABLES.
A fleet's uid is `fl-<n>`, never its name, so a fleet removed and added
again under the same name never inherits its old append-only events; the
reserved row `host` is the host scope, so no key is ever NULL. A ported
table (Rule P) keeps exactly its source's columns: per-fleet ports add
`fleet_uid`, host ports take a prefix (`feed_`, `sched_`).

WHAT IT IS NOT. Boxes keep no persistent data: once the cutover lands, a
box's ledgers and markers are drained here and this database is their source,
not a copy. Making that true changes the box, so it belongs to the duty lane
(L3), not to L0. Text in memory, findings and the trail comes from models and
boxes: it is untrusted, it is backed up with this file, and no secret goes in.

READERS. A GET path opens `connect(readonly=True)`: it never creates, never
migrates, never takes the write lock.

Stdlib only. Run as a script: `enginedb.py path` prints the resolved path,
`enginedb.py schema` prints the schema.
"""

import os
import sqlite3
import sys
import time

SCHEMA_VERSION = 1
DB_NAME = "crew-engine"


class Refused(SystemExit):
    """The file is not an engine database this code may open."""


# --------------------------------------------------------------------------
# where
# --------------------------------------------------------------------------

def _here_on_path():
    server = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if server not in sys.path:
        sys.path.insert(0, server)


def db_path():
    """CREW_ENGINE_DB, else `<host state dir>/db/engine.sqlite`."""
    explicit = os.environ.get("CREW_ENGINE_DB")
    if explicit:
        return explicit
    _here_on_path()
    from floor.jobs import host_state_dir  # noqa: E402
    return os.path.join(host_state_dir(), "db", "engine.sqlite")


# --------------------------------------------------------------------------
# schema v1
# --------------------------------------------------------------------------

# Until the first release tag a contract PR may amend v1 in place (no
# engine.sqlite exists anywhere yet); from then on every change is a step in
# _migrate.

HOST_TABLES = (
    "meta", "fleets", "rates", "strategies", "master_plans", "capacity",
    "feed_events", "feed_meta", "feed_seen",
    "sched_passes", "sched_holds", "sched_wakes", "sched_boots",
)

# I1: GitHub values are mirror attributes, never keys, on this allowlist.
MIRROR_COLUMNS = frozenset({
    ("board_items", "mirror_issue"),
    ("jobs", "mirror_pr"),
    ("jobs", "pr_repo"),
    ("jobs", "head"),
    ("jobs", "branch"),
})

# K1 shorthand: the leading scope column of every per-fleet table.
_FU = "fleet_uid TEXT NOT NULL REFERENCES fleets(fleet_uid)"

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
-- The fleet registry. `name` is the fleet index id ('' for a home fleet);
-- the reserved row 'host' is the host scope and takes no live name.
CREATE TABLE IF NOT EXISTS fleets (
  fleet_uid TEXT PRIMARY KEY NOT NULL
    CHECK (fleet_uid = 'host' OR (fleet_uid GLOB 'fl-[0-9]*'
           AND substr(fleet_uid, 4) NOT GLOB '*[^0-9]*')),
  name TEXT NOT NULL, config_dir TEXT NOT NULL,
  created_at TEXT NOT NULL, retired_at TEXT);
CREATE UNIQUE INDEX IF NOT EXISTS fleets_live_name ON fleets(name)
  WHERE retired_at IS NULL AND fleet_uid <> 'host';
CREATE UNIQUE INDEX IF NOT EXISTS fleets_live_config_dir ON fleets(config_dir)
  WHERE retired_at IS NULL AND fleet_uid <> 'host';
INSERT OR IGNORE INTO fleets(fleet_uid, name, config_dir, created_at, retired_at)
  VALUES ('host', '', '', strftime('%Y-%m-%dT%H:%M:%SZ', 'now'), NULL);

-- Host tables (K2).
CREATE TABLE IF NOT EXISTS rates (
  vendor TEXT NOT NULL, model TEXT NOT NULL, in_rate REAL, out_rate REAL,
  cache_write_rate REAL, cache_read_rate REAL,
  PRIMARY KEY(vendor, model));
CREATE TABLE IF NOT EXISTS strategies (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, version INTEGER NOT NULL,
  params_json TEXT NOT NULL, created_at TEXT NOT NULL,
  UNIQUE(name, version));
CREATE TABLE IF NOT EXISTS master_plans (
  id TEXT NOT NULL, version INTEGER NOT NULL, body TEXT NOT NULL,
  created_by TEXT NOT NULL, created_at TEXT NOT NULL, event_seq INTEGER,
  PRIMARY KEY(id, version));
CREATE TABLE IF NOT EXISTS capacity (
  set_at TEXT PRIMARY KEY, fleet_uid TEXT REFERENCES fleets(fleet_uid),
  active_slots INTEGER, reserve INTEGER, set_by TEXT NOT NULL, event_seq INTEGER);
-- Ports of feed.py's log (C4).
CREATE TABLE IF NOT EXISTS feed_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, at_epoch REAL NOT NULL,
  kind TEXT NOT NULL, fleet TEXT NOT NULL DEFAULT '', box TEXT NOT NULL DEFAULT '',
  sev TEXT NOT NULL DEFAULT 'info', subject TEXT, repeat TEXT NOT NULL DEFAULT '',
  payload TEXT);
CREATE INDEX IF NOT EXISTS feed_events_by_at ON feed_events(at_epoch);
CREATE TABLE IF NOT EXISTS feed_meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS feed_seen (name TEXT PRIMARY KEY, value TEXT);
-- Ports of pressure.py's history (C5). `fleet` stays the fleet's name: a
-- label of history, not a key.
CREATE TABLE IF NOT EXISTS sched_passes (
  at INTEGER PRIMARY KEY, dt INTEGER NOT NULL,
  awake_bytes INTEGER, budget_bytes INTEGER, idle_bytes INTEGER,
  cpu_awake INTEGER, cpu_budget INTEGER,
  awake INTEGER, held INTEGER, admitted INTEGER, evicted INTEGER,
  longest_wait INTEGER);
CREATE TABLE IF NOT EXISTS sched_holds (
  at INTEGER, box TEXT, fleet TEXT, login TEXT, cause TEXT, class INTEGER, dt INTEGER);
CREATE INDEX IF NOT EXISTS sched_holds_at ON sched_holds(at);
CREATE TABLE IF NOT EXISTS sched_wakes (
  at INTEGER, box TEXT, fleet TEXT, class INTEGER, wait_s INTEGER);
CREATE INDEX IF NOT EXISTS sched_wakes_at ON sched_wakes(at);
CREATE TABLE IF NOT EXISTS sched_boots (at INTEGER, box TEXT, seconds INTEGER);

-- Per-fleet ports of store.py (K1; C2, C3).
CREATE TABLE IF NOT EXISTS boxes (
  @FU, name TEXT, agent TEXT, roles TEXT, pool TEXT, engine TEXT,
  integrity TEXT, last_seen TEXT, last_pull_ok TEXT, source_state TEXT,
  log_lines INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY(fleet_uid, name));
CREATE TABLE IF NOT EXISTS sessions (
  @FU, box TEXT NOT NULL, ts_end TEXT NOT NULL, kind TEXT NOT NULL, key TEXT NOT NULL,
  rc INTEGER, dur_s INTEGER, outcome TEXT, acted TEXT, reply_tail TEXT,
  tier TEXT, peak_rss_kib INTEGER, oom INTEGER, log_bytes INTEGER, left INTEGER,
  started TEXT, sid TEXT, why TEXT,
  input_tokens INTEGER, output_tokens INTEGER,
  cache_creation_input_tokens INTEGER, cache_read_input_tokens INTEGER,
  model TEXT, pool TEXT, extra_json TEXT,
  UNIQUE(fleet_uid, box, ts_end, kind, key));
CREATE TABLE IF NOT EXISTS ticks (
  @FU, box TEXT NOT NULL, ts TEXT NOT NULL, event TEXT NOT NULL, line TEXT NOT NULL,
  UNIQUE(fleet_uid, box, ts, line));
CREATE TABLE IF NOT EXISTS vitals (
  @FU, box TEXT NOT NULL, ts TEXT NOT NULL, fields_json TEXT NOT NULL,
  UNIQUE(fleet_uid, box, ts));
CREATE TABLE IF NOT EXISTS limit_events (
  @FU, box TEXT NOT NULL, ts TEXT, line TEXT NOT NULL,
  UNIQUE(fleet_uid, box, line));
CREATE TABLE IF NOT EXISTS duty_log (
  @FU, box TEXT NOT NULL, ts TEXT NOT NULL, line TEXT NOT NULL, n INTEGER,
  UNIQUE(fleet_uid, box, ts, line));
CREATE TABLE IF NOT EXISTS ledger (
  @FU, box TEXT NOT NULL, name TEXT NOT NULL, id TEXT NOT NULL, ts TEXT NOT NULL,
  rest TEXT,
  PRIMARY KEY(fleet_uid, box, name, id));
CREATE TABLE IF NOT EXISTS state_files (
  @FU, box TEXT NOT NULL, name TEXT NOT NULL, content TEXT NOT NULL,
  PRIMARY KEY(fleet_uid, box, name));
CREATE TABLE IF NOT EXISTS pulls (
  @FU, box TEXT NOT NULL, at TEXT NOT NULL, ok INTEGER NOT NULL, note TEXT);
CREATE TABLE IF NOT EXISTS status_log (
  @FU, box TEXT NOT NULL, ts INTEGER NOT NULL, status TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS status_log_by_box ON status_log(fleet_uid, box, ts);
-- The event log: append-only by trigger. Every engine-written row carries a
-- deterministic non-NULL msg_id (a NULL would defeat the UNIQUE key).
CREATE TABLE IF NOT EXISTS events (
  @FU, seq INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, kind TEXT NOT NULL,
  box TEXT, roles TEXT, msg_id TEXT, type TEXT, verdict TEXT, reason TEXT,
  payload TEXT,
  UNIQUE(fleet_uid, kind, box, msg_id));
CREATE TRIGGER IF NOT EXISTS events_append_only_update BEFORE UPDATE ON events
  BEGIN SELECT RAISE(ABORT, 'events is append-only'); END;
CREATE TRIGGER IF NOT EXISTS events_append_only_delete BEFORE DELETE ON events
  BEGIN SELECT RAISE(ABORT, 'events is append-only'); END;
CREATE INDEX IF NOT EXISTS events_by_kind ON events(fleet_uid, kind, seq);
CREATE TABLE IF NOT EXISTS bus_replies (
  @FU, box TEXT NOT NULL, name TEXT NOT NULL, body TEXT NOT NULL,
  created_at TEXT NOT NULL, delivered_at TEXT,
  PRIMARY KEY(fleet_uid, box, name));
CREATE INDEX IF NOT EXISTS sessions_by_end ON sessions(fleet_uid, ts_end);
CREATE INDEX IF NOT EXISTS duty_log_by_box ON duty_log(fleet_uid, box, n);
CREATE INDEX IF NOT EXISTS pulls_by_box ON pulls(fleet_uid, box, at);
CREATE VIEW IF NOT EXISTS session_costs AS
  SELECT s.fleet_uid, s.rowid AS session_rowid, s.box, s.ts_end, s.kind, s.key, s.pool,
         s.model, b.agent AS vendor, s.dur_s,
         CASE
           WHEN r.model IS NULL THEN NULL
           WHEN r.in_rate IS NULL OR r.out_rate IS NULL THEN NULL
           WHEN s.input_tokens IS NULL OR s.output_tokens IS NULL THEN NULL
           WHEN s.cache_creation_input_tokens IS NOT NULL
                AND r.cache_write_rate IS NULL THEN NULL
           WHEN s.cache_read_input_tokens IS NOT NULL
                AND r.cache_read_rate IS NULL THEN NULL
           ELSE (s.input_tokens * r.in_rate + s.output_tokens * r.out_rate
                 + COALESCE(s.cache_creation_input_tokens, 0)
                   * COALESCE(r.cache_write_rate, 0)
                 + COALESCE(s.cache_read_input_tokens, 0)
                   * COALESCE(r.cache_read_rate, 0)) / 1000000.0
         END AS cost_usd
  FROM sessions s
  LEFT JOIN boxes b ON b.fleet_uid = s.fleet_uid AND b.name = s.box
  LEFT JOIN rates r ON r.vendor = b.agent AND r.model = s.model;

-- The day-one tables (K1; #1085). Ids are `<prefix>-<n>` from `counters`;
-- host-scope rows (goals, a host role's proposal or escalation) are keyed
-- 'host'. CHECK only on closed sets.
CREATE TABLE IF NOT EXISTS counters (
  @FU, prefix TEXT NOT NULL, n INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY(fleet_uid, prefix));
CREATE TABLE IF NOT EXISTS goals (
  @FU, id TEXT NOT NULL, title TEXT NOT NULL, body TEXT, state TEXT NOT NULL,
  priority TEXT, placed_in TEXT REFERENCES fleets(fleet_uid),
  created_by TEXT NOT NULL, created_at TEXT NOT NULL, closed_at TEXT, event_seq INTEGER,
  PRIMARY KEY(fleet_uid, id));
CREATE TABLE IF NOT EXISTS board_items (
  @FU, id TEXT NOT NULL, goal_id TEXT, parent_id TEXT, title TEXT NOT NULL, body TEXT,
  acceptance TEXT, out_of_scope TEXT, state TEXT NOT NULL, priority TEXT NOT NULL,
  ord INTEGER, frame_id TEXT, created_by TEXT NOT NULL, created_at TEXT NOT NULL,
  updated_at TEXT, closed_at TEXT, close_reason TEXT, mirror_issue INTEGER,
  event_seq INTEGER,
  PRIMARY KEY(fleet_uid, id));
CREATE INDEX IF NOT EXISTS board_items_by_state ON board_items(fleet_uid, state, priority, ord);
CREATE TABLE IF NOT EXISTS frames (
  @FU, id TEXT NOT NULL, item_id TEXT NOT NULL, version INTEGER NOT NULL,
  body_json TEXT NOT NULL, created_by TEXT NOT NULL, created_at TEXT NOT NULL,
  event_seq INTEGER,
  PRIMARY KEY(fleet_uid, id), UNIQUE(fleet_uid, item_id, version));
CREATE TABLE IF NOT EXISTS leases (
  @FU, id TEXT NOT NULL, subject_kind TEXT NOT NULL, subject_id TEXT NOT NULL,
  holder TEXT NOT NULL, mode TEXT NOT NULL CHECK (mode IN ('ttl', 'pr')),
  granted_at TEXT NOT NULL, expires_at TEXT, renewed_at TEXT, released_at TEXT,
  release_reason TEXT, event_seq INTEGER,
  PRIMARY KEY(fleet_uid, id));
CREATE INDEX IF NOT EXISTS leases_live_by_holder ON leases(fleet_uid, holder)
  WHERE released_at IS NULL;
-- I3: one live lease per subject, by index, never by a read then a write.
CREATE UNIQUE INDEX IF NOT EXISTS leases_one_live ON leases(fleet_uid, subject_kind, subject_id)
  WHERE released_at IS NULL;
CREATE TABLE IF NOT EXISTS work_orders (
  @FU, id TEXT NOT NULL, role TEXT NOT NULL, kind TEXT NOT NULL, item_id TEXT,
  job_id TEXT, lease_id TEXT, holder TEXT, pack_sha256 TEXT, pack_bytes INTEGER,
  issued_at TEXT NOT NULL, delivered_at TEXT, done_at TEXT, event_seq INTEGER,
  PRIMARY KEY(fleet_uid, id));
CREATE TABLE IF NOT EXISTS fleet_strategy (
  @FU, set_at TEXT NOT NULL, strategy_id TEXT NOT NULL, overrides_json TEXT,
  set_by TEXT NOT NULL, event_seq INTEGER,
  PRIMARY KEY(fleet_uid, set_at));
CREATE TABLE IF NOT EXISTS jobs (
  @FU, id TEXT NOT NULL, item_id TEXT NOT NULL, lease_id TEXT,
  strategy_json TEXT NOT NULL, stage TEXT NOT NULL, branch TEXT, head TEXT,
  pr_repo TEXT, mirror_pr INTEGER, opened_at TEXT NOT NULL, closed_at TEXT,
  outcome TEXT, event_seq INTEGER,
  PRIMARY KEY(fleet_uid, id));
CREATE TABLE IF NOT EXISTS job_stages (
  @FU, job_id TEXT NOT NULL, seq INTEGER NOT NULL, stage TEXT NOT NULL,
  started_at TEXT NOT NULL, ended_at TEXT, outcome TEXT,
  PRIMARY KEY(fleet_uid, job_id, seq));
CREATE TABLE IF NOT EXISTS job_rounds (
  @FU, id TEXT NOT NULL, job_id TEXT NOT NULL, kind TEXT NOT NULL, n INTEGER NOT NULL,
  head TEXT, opened_at TEXT NOT NULL, closed_at TEXT, result TEXT, event_seq INTEGER,
  PRIMARY KEY(fleet_uid, id), UNIQUE(fleet_uid, job_id, kind, n));
CREATE TABLE IF NOT EXISTS findings (
  @FU, id TEXT NOT NULL, job_id TEXT NOT NULL, round_id TEXT, pass TEXT NOT NULL,
  n INTEGER NOT NULL, angle TEXT, severity TEXT, path TEXT, line INTEGER,
  scenario TEXT, rule_id TEXT, state TEXT NOT NULL, back_count INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL, event_seq INTEGER,
  PRIMARY KEY(fleet_uid, id), UNIQUE(fleet_uid, job_id, pass, n));
CREATE INDEX IF NOT EXISTS findings_by_job ON findings(fleet_uid, job_id, state);
CREATE TABLE IF NOT EXISTS verdicts (
  @FU, id TEXT NOT NULL, finding_id TEXT NOT NULL, round_id TEXT NOT NULL,
  holder TEXT NOT NULL, head TEXT,
  outcome TEXT NOT NULL CHECK (outcome IN ('confirmed', 'refuted', 'unproven')),
  severity TEXT, evidence TEXT, evidence_ref TEXT, at TEXT NOT NULL, event_seq INTEGER,
  PRIMARY KEY(fleet_uid, id), UNIQUE(fleet_uid, finding_id, round_id));
CREATE TABLE IF NOT EXISTS proposals (
  @FU, id TEXT NOT NULL, target_kind TEXT NOT NULL, target TEXT, diff TEXT,
  evidence TEXT, cases_json TEXT, state TEXT NOT NULL, proposed_by TEXT NOT NULL,
  proposed_at TEXT NOT NULL, decided_by TEXT, decided_at TEXT, reason TEXT,
  event_seq INTEGER,
  PRIMARY KEY(fleet_uid, id));
CREATE TABLE IF NOT EXISTS memory_entries (
  @FU, id TEXT NOT NULL, version INTEGER NOT NULL, kind TEXT NOT NULL,
  title TEXT NOT NULL, body TEXT NOT NULL, summary TEXT, source_kind TEXT,
  source_ref TEXT, state TEXT NOT NULL, created_by TEXT NOT NULL,
  verified_at TEXT, verified_head TEXT, event_seq INTEGER,
  PRIMARY KEY(fleet_uid, id, version));
CREATE TABLE IF NOT EXISTS memory_refs (
  @FU, entry_id TEXT NOT NULL, version INTEGER NOT NULL, path TEXT NOT NULL, blob TEXT,
  PRIMARY KEY(fleet_uid, entry_id, version, path));
CREATE INDEX IF NOT EXISTS memory_refs_by_path ON memory_refs(fleet_uid, path);
CREATE TABLE IF NOT EXISTS escalations (
  @FU, id TEXT NOT NULL, subject_kind TEXT NOT NULL, subject_id TEXT NOT NULL,
  reason TEXT NOT NULL, level TEXT NOT NULL, state TEXT NOT NULL,
  positions_json TEXT, opened_by TEXT NOT NULL, opened_at TEXT NOT NULL,
  event_seq INTEGER,
  PRIMARY KEY(fleet_uid, id));
CREATE INDEX IF NOT EXISTS escalations_by_state ON escalations(fleet_uid, state);
-- I9: a ruling is never deleted, and what it decided never changes.
CREATE TABLE IF NOT EXISTS rulings (
  @FU, id TEXT NOT NULL, escalation_id TEXT NOT NULL, decision TEXT NOT NULL,
  why TEXT NOT NULL, by TEXT NOT NULL, at TEXT NOT NULL, memory_entry_id TEXT,
  event_seq INTEGER,
  PRIMARY KEY(fleet_uid, id));
CREATE TRIGGER IF NOT EXISTS rulings_keep_decision BEFORE UPDATE OF decision, why ON rulings
  BEGIN SELECT RAISE(ABORT, 'a ruling''s decision is never changed'); END;
CREATE TRIGGER IF NOT EXISTS rulings_never_deleted BEFORE DELETE ON rulings
  BEGIN SELECT RAISE(ABORT, 'a ruling is never deleted'); END;
""".replace("@FU", _FU)

# The stamp, in the same transaction as the schema: OR IGNORE, so a second
# first writer racing this one is a no-op, then re-read by connect().
_STAMP = """
INSERT OR IGNORE INTO meta(key, value) VALUES('db', '%s');
INSERT OR IGNORE INTO meta(key, value) VALUES('schema_version', '%d');
""" % (DB_NAME, SCHEMA_VERSION)


# --------------------------------------------------------------------------
# connect
# --------------------------------------------------------------------------

def _identity(conn):
    """(objects, db, version) of an open database, read only. `objects` is
    how many schema objects it has; db/version are None when absent."""
    objects = conn.execute("SELECT count(*) FROM sqlite_master").fetchall()[0][0]
    db = version = None
    has_meta = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='meta'").fetchall()
    if has_meta:
        try:
            rows = dict(conn.execute(
                "SELECT key, value FROM meta WHERE key IN ('db', 'schema_version')").fetchall())
        except sqlite3.Error:
            rows = {}
        db = rows.get("db")
        v = rows.get("schema_version")
        version = int(v) if v is not None and str(v).isdigit() else None
    return objects, db, version


def _refuse_unless_ours(path, objects, db, version, readonly=False):
    if readonly and objects == 0:
        raise Refused("enginedb: %s is empty, not an engine database" % path)
    if objects and db != DB_NAME:
        raise Refused("enginedb: %s is not an engine database (meta db=%r); refused, nothing written"
                      % (path, db))
    if objects and version is None:
        raise Refused("enginedb: %s has no schema version; refused" % path)
    if version is not None and version > SCHEMA_VERSION:
        raise Refused("enginedb: %s is schema %d; this crew reads up to %d (upgrade crew)"
                      % (path, version, SCHEMA_VERSION))


def _migrate(conn, have):
    """v1 is the first version: L0 only refuses a newer database."""
    if have > SCHEMA_VERSION:
        raise Refused("enginedb: the database is schema %d; this crew reads up to %d (upgrade crew)"
                      % (have, SCHEMA_VERSION))


def _open(path, ro):
    if ro:
        conn = sqlite3.connect("file:%s?mode=ro" % path, uri=True, timeout=30,
                               isolation_level=None)
    else:
        conn = sqlite3.connect(path, timeout=30, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=30000")
    return conn


def _inspect(path):
    """Read a file's identity without writing to it (mode=ro)."""
    try:
        conn = _open(path, True)
    except sqlite3.Error as e:
        raise Refused("enginedb: cannot open %s read-only: %s" % (path, e))
    try:
        return _identity(conn)
    except sqlite3.DatabaseError as e:
        raise Refused("enginedb: %s is not a SQLite database: %s" % (path, e))
    finally:
        conn.close()


WAL_WAIT_S = 30


def _wal(conn):
    """Switch to WAL. The switch reads before it writes, so against a second
    first writer holding the write lock sqlite answers "locked" at once
    rather than wait (its deadlock rule): wait for that writer's commit."""
    deadline = time.monotonic() + WAL_WAIT_S
    while True:
        try:
            conn.execute("PRAGMA journal_mode=WAL").fetchall()
            return
        except sqlite3.OperationalError as e:
            if "locked" not in str(e).lower() or time.monotonic() >= deadline:
                raise
            time.sleep(0.05)


def connect(path=None, readonly=False):
    """Open the engine database.

    A WRITER refuses, before it writes anything, any file that already has a
    schema but is not an engine database (a fleet.sqlite named by mistake),
    and any newer version. Only an empty or new file gets the schema, and it
    gets it in one transaction with its meta stamp. A READER opens mode=ro,
    never creates, and refuses a missing file, a missing or wrong `db` row and
    a newer version."""
    path = path or db_path()
    if readonly:
        if not os.path.exists(path):
            raise Refused("enginedb: no engine database at %s" % path)
        conn = _open(path, True)
        try:
            _refuse_unless_ours(path, *_identity(conn), readonly=True)
        except BaseException:
            conn.close()
            raise
        return conn

    fresh = not os.path.exists(path)
    if fresh:
        d = os.path.dirname(path) or "."
        if not os.path.isdir(d):
            os.makedirs(d, mode=0o700, exist_ok=True)
            os.chmod(d, 0o700)
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(fd)
            os.chmod(path, 0o600)
        except FileExistsError:
            pass                    # another first writer made it: inspect it
    objects, db, version = (0, None, None) if os.path.getsize(path) == 0 else _inspect(path)
    _refuse_unless_ours(path, objects, db, version, False)

    conn = _open(path, False)
    try:
        if objects == 0:
            # One transaction: the schema and its stamp land together or not
            # at all (executescript commits an open transaction first, so the
            # BEGIN is inside the script).
            conn.executescript("BEGIN IMMEDIATE;\n" + SCHEMA + _STAMP + "COMMIT;\n")
        objects, db, version = _identity(conn)
        _refuse_unless_ours(path, objects, db, version, False)
        if version != SCHEMA_VERSION:
            conn.execute("BEGIN IMMEDIATE")
            try:
                _migrate(conn, version)
                conn.execute("COMMIT")
            except BaseException:
                conn.execute("ROLLBACK")
                raise
        _wal(conn)
        conn.execute("PRAGMA foreign_keys=ON")
    except BaseException:
        conn.close()
        raise
    return conn


# --------------------------------------------------------------------------
# the registry and ids: stubs the lanes code against (L2c C1 implements them)
# --------------------------------------------------------------------------

def register_fleet(conn, name, config_dir):
    """Register a fleet; returns its new `fl-<n>` uid."""
    raise NotImplementedError("enginedb.register_fleet lands in L2c C1")


def fleet_uid(conn, name_or_config_dir):
    """The live fleet's uid by index name or config dir, or None.

    `conn=None` means: open its own reader (`connect(readonly=True)`) and
    close it, as the front's v1 router calls it. C1 implements both forms."""
    raise NotImplementedError("enginedb.fleet_uid lands in L2c C1")


def retire_fleet(conn, fleet_uid, at):
    """Retire a fleet: its rows stay, its name is free again."""
    raise NotImplementedError("enginedb.retire_fleet lands in L2c C1")


def next_id(conn, fleet_uid, prefix):
    """`<prefix>-<n>` from counters, inside the caller's transaction."""
    raise NotImplementedError("enginedb.next_id lands in L2c C1")


def main(argv):
    if argv[:1] == ["path"]:
        print(db_path())
        return 0
    if argv[:1] == ["schema"]:
        sys.stdout.write(SCHEMA)
        return 0
    sys.stderr.write("usage: enginedb.py path|schema\n")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
