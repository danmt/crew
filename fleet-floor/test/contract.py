#!/usr/bin/env python3
"""The day-one contract (#1085, L0), pinned: the role registry, the bus
message types, the event families, the engine database's schema v1, the
/api/v1 routes the area modules declare, and the review-strategy interface.

L0 has no behaviour, so most checks pin a shape or prove that nothing acts:
no declared route answers, no contract type is registered with the bus, no
production path opens the engine database. Each check was shown red on a
seeded drift before it was green (the PR's mutation table).

    contract.py            every check
    contract.py S4 R7      only those ids

Runs in the floor's collector part (suite floor-no-browser)."""

import ast
import hashlib
import json
import multiprocessing
import os
import re
import resource
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time

# Scratch first, before any floor import (sign-off C11): every register()
# this test calls reads its state from here, so hostpush's start-up sweep and
# anything else that writes can touch nothing real.
TMP = tempfile.mkdtemp(prefix="crew-contract-")
os.environ["CREW_HOST_STATE_DIR"] = os.path.join(TMP, "state")
os.environ["CREW_ENGINE_DIR"] = os.path.join(TMP, "state", "engine")
os.environ["CREW_CONFIG_DIR"] = os.path.join(TMP, "config")
os.environ["CREW_FLEETS_DIR"] = os.path.join(TMP, "fleets")
os.environ["CREW_ETC_DIR"] = os.path.join(TMP, "etc")
os.environ["CREW_DATA_DIR"] = os.path.join(TMP, "data")
os.environ["CREW_ENGINE_DB"] = os.path.join(TMP, "state", "db", "engine.sqlite")
for _k in ("FLOOR_FIXTURE", "FLOOR_TEST_FIXTURE", "CREW_FLOOR_ROSTER", "CREW_FLOOR_STORE", "CREW_EVENTS_DB",
           "CREW_FLOOR_CHILD"):
    os.environ.pop(_k, None)
os.makedirs(os.environ["CREW_CONFIG_DIR"])
with open(os.path.join(os.environ["CREW_CONFIG_DIR"], "fleet.roster"), "w") as _f:
    _f.write("a-build claude builder\n")
with open(os.path.join(os.environ["CREW_CONFIG_DIR"], "fleet.conf"), "w") as _f:
    _f.write("FLEET_HUMAN=fixture\nFLEET_REPO=acme/site\n")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SERVER = os.path.join(ROOT, "fleet-floor", "server")
FLOOR = os.path.join(SERVER, "floor")
sys.path.insert(0, SERVER)

from floor.contract import kinds, messages, roles, strategy  # noqa: E402
from floor import enginedb, feed, pressure, store  # noqa: E402

CHECKS = []


def check(cid, doc):
    def deco(fn):
        CHECKS.append((cid, doc, fn))
        return fn
    return deco


class Fail(Exception):
    pass


def need(cond, why):
    if not cond:
        raise Fail(why)


def same(want, got, what):
    if want != got:
        raise Fail("%s: want %r, got %r" % (what, want, got))


expect = need


def scratch(name):
    return tempfile.mkdtemp(prefix=name + "-", dir=TMP)


# ==== roles (R1, R2) ====

# Frame §7.1, as the contract's reader sees it; roles.py must say exactly this.
ROLE_TABLE = {
    "planner": ("strategy", "host", "1", "service"),
    "sentinel": ("strategy", "host", "1", "service"),
    "mechanic": ("strategy", "host", "1", "service"),
    "maintainer": ("operations", "fleet", "1", "service"),
    "triage": ("operations", "fleet", "1", "service"),
    "architect": ("operations", "fleet", "1", "service"),
    "inspector": ("operations", "fleet", "1", "service"),
    "builder": ("tactics", "fleet", "N", "box"),
    "forensics": ("tactics", "fleet", "N", "box"),
}


@check("R1", "the role registry is frame §7.1's nine roles, with their level, scope, count and stream")
def r1_roles():
    same(sorted(ROLE_TABLE), sorted(roles.ROLES), "role names")
    for name, want in ROLE_TABLE.items():
        r = roles.ROLES[name]
        same(want, (r.level, r.scope, r.count, r.via), "role %s" % name)
        need(r.level in roles.LEVELS and r.scope in roles.SCOPES and r.via in roles.VIAS,
             "role %s: a level, scope or stream outside the closed sets" % name)
    need(not (roles.LEGACY & set(roles.ROLES)), "a legacy name is also a role: %s" % (roles.LEGACY & set(roles.ROLES)))


def role_confs(d=None):
    d = d or os.path.join(ROOT, "shared", "conf", "roles")
    return sorted(f[:-5] for f in os.listdir(d) if f.endswith(".conf"))


@check("R2", "every hireable role (shared/conf/roles/*.conf) is a registry role or a legacy one")
def r2_confs():
    names = role_confs()
    need(names, "no role profiles found")
    stray = [n for n in names if n not in roles.ROLES and n not in roles.LEGACY]
    need(not stray, "hireable but not in the registry: %s" % stray)


# ==== engine database (S1–S9, E2) ====

def fresh_engine(name="engine"):
    path = os.path.join(scratch(name), "db", "engine.sqlite")
    return enginedb.connect(path), path


def _norm(sql):
    return re.sub(r"\s+", " ", sql or "").strip()


def _where(sql):
    m = re.search(r"\bWHERE\b(.*)$", _norm(sql), re.I)
    return m.group(1).strip() if m else None


def xinfo(conn, table):
    return [tuple(r)[1:] for r in conn.execute("PRAGMA table_xinfo(%s)" % table)]


def keys_of(conn, table):
    """Every key on TABLE: (origin, unique, partial, cols, where) per index,
    PRIMARY KEY and UNIQUE included (a rowid PRIMARY KEY has no index)."""
    out = []
    for r in conn.execute("PRAGMA index_list(%s)" % table):
        name, unique, origin, partial = r[1], r[2], r[3], r[4]
        cols = tuple(c[2] for c in conn.execute("PRAGMA index_info(%s)" % name))
        sql = conn.execute("SELECT sql FROM sqlite_master WHERE name=?", (name,)).fetchone()
        out.append((name, origin, unique, partial, cols, _where(sql[0]) if sql and sql[0] else None))
    return out


def _col(c):
    """One xinfo tuple as `name TYPE [NN] [PKn] [=default] [HIDDENn]`."""
    name, typ, nn, dflt, pk, hidden = c
    return name + (" " + typ if typ else "") + (" NN" if nn else "") + (" PK%d" % pk if pk else "") + (
        " =%s" % dflt if dflt is not None else "") + (" HIDDEN%d" % hidden if hidden else "")


def describe(conn):
    """The whole shape: tables (their xinfo, one string), keys (each table's
    PRIMARY KEY and UNIQUE autoindexes), views (columns), indexes (table,
    cols, unique, where) and triggers (table)."""
    d = {"tables": {}, "keys": {}, "views": {}, "indexes": {}, "triggers": {}}
    for typ, name, tbl, sql in conn.execute(
            "SELECT type, name, tbl_name, sql FROM sqlite_master ORDER BY name"):
        if name.startswith("sqlite_"):
            continue
        if typ == "table":
            d["tables"][name] = ", ".join(_col(c) for c in xinfo(conn, name))
            d["keys"][name] = sorted("%s%s(%s)" % (k[1], " unique" if k[2] else "", ", ".join(k[4]))
                                     for k in keys_of(conn, name) if k[0].startswith("sqlite_autoindex"))
        elif typ == "view":
            d["views"][name] = [c[0] for c in xinfo(conn, name)]
        elif typ == "index":
            cols = tuple(c[2] for c in conn.execute("PRAGMA index_info(%s)" % name))
            d["indexes"][name] = (tbl, cols, "UNIQUE" in _norm(sql).upper().split(" INDEX")[0],
                                  _where(sql))
        elif typ == "trigger":
            d["triggers"][name] = tbl
    return d


# --- S1's pin: written by hand from the frame's §3 and the plan's §2.5, never
# read back from enginedb. A table is its columns as `_col` prints them.
PINNED = {
    "tables": {
        'board_items': (
            'fleet_uid TEXT NN PK1, id TEXT NN PK2, goal_id TEXT, parent_id TEXT, title TEXT NN, '
            'body TEXT, acceptance TEXT, out_of_scope TEXT, state TEXT NN, priority TEXT NN, '
            'ord INTEGER, frame_id TEXT, created_by TEXT NN, created_at TEXT NN, '
            'updated_at TEXT, closed_at TEXT, close_reason TEXT, mirror_issue INTEGER, '
            'event_seq INTEGER'
        ),
        'boxes': (
            'fleet_uid TEXT NN PK1, name TEXT PK2, agent TEXT, roles TEXT, pool TEXT, '
            'engine TEXT, integrity TEXT, last_seen TEXT, last_pull_ok TEXT, source_state TEXT, '
            'log_lines INTEGER NN =0'
        ),
        'bus_replies': (
            'fleet_uid TEXT NN PK1, box TEXT NN PK2, name TEXT NN PK3, body TEXT NN, '
            'created_at TEXT NN, delivered_at TEXT'
        ),
        'capacity': (
            'set_at TEXT PK1, fleet_uid TEXT, active_slots INTEGER, reserve INTEGER, '
            'set_by TEXT NN, event_seq INTEGER'
        ),
        'counters': (
            'fleet_uid TEXT NN PK1, prefix TEXT NN PK2, n INTEGER NN =0'
        ),
        'duty_log': (
            'fleet_uid TEXT NN, box TEXT NN, ts TEXT NN, line TEXT NN, n INTEGER'
        ),
        'escalations': (
            'fleet_uid TEXT NN PK1, id TEXT NN PK2, subject_kind TEXT NN, subject_id TEXT NN, '
            'reason TEXT NN, level TEXT NN, state TEXT NN, positions_json TEXT, '
            'opened_by TEXT NN, opened_at TEXT NN, event_seq INTEGER'
        ),
        'events': (
            'fleet_uid TEXT NN, seq INTEGER PK1, at TEXT NN, kind TEXT NN, box TEXT, roles TEXT, '
            'msg_id TEXT, type TEXT, verdict TEXT, reason TEXT, payload TEXT'
        ),
        'feed_events': (
            "id INTEGER PK1, at TEXT NN, at_epoch REAL NN, kind TEXT NN, fleet TEXT NN ='', "
            "box TEXT NN ='', sev TEXT NN ='info', subject TEXT, repeat TEXT NN ='', "
            'payload TEXT'
        ),
        'feed_meta': (
            'key TEXT PK1, value TEXT'
        ),
        'feed_seen': (
            'name TEXT PK1, value TEXT'
        ),
        'findings': (
            'fleet_uid TEXT NN PK1, id TEXT NN PK2, job_id TEXT NN, round_id TEXT, pass TEXT NN, '
            'n INTEGER NN, angle TEXT, severity TEXT, path TEXT, line INTEGER, scenario TEXT, '
            'rule_id TEXT, state TEXT NN, back_count INTEGER NN =0, created_at TEXT NN, '
            'event_seq INTEGER'
        ),
        'fleet_strategy': (
            'fleet_uid TEXT NN PK1, set_at TEXT NN PK2, strategy_id TEXT NN, '
            'overrides_json TEXT, set_by TEXT NN, event_seq INTEGER'
        ),
        'fleets': (
            'fleet_uid TEXT NN PK1, name TEXT NN, config_dir TEXT NN, created_at TEXT NN, '
            'retired_at TEXT'
        ),
        'frames': (
            'fleet_uid TEXT NN PK1, id TEXT NN PK2, item_id TEXT NN, version INTEGER NN, '
            'body_json TEXT NN, created_by TEXT NN, created_at TEXT NN, event_seq INTEGER'
        ),
        'goals': (
            'fleet_uid TEXT NN PK1, id TEXT NN PK2, title TEXT NN, body TEXT, state TEXT NN, '
            'priority TEXT, placed_in TEXT, created_by TEXT NN, created_at TEXT NN, '
            'closed_at TEXT, event_seq INTEGER'
        ),
        'job_rounds': (
            'fleet_uid TEXT NN PK1, id TEXT NN PK2, job_id TEXT NN, kind TEXT NN, n INTEGER NN, '
            'head TEXT, opened_at TEXT NN, closed_at TEXT, result TEXT, event_seq INTEGER'
        ),
        'job_stages': (
            'fleet_uid TEXT NN PK1, job_id TEXT NN PK2, seq INTEGER NN PK3, stage TEXT NN, '
            'started_at TEXT NN, ended_at TEXT, outcome TEXT'
        ),
        'jobs': (
            'fleet_uid TEXT NN PK1, id TEXT NN PK2, item_id TEXT NN, lease_id TEXT, '
            'strategy_json TEXT NN, stage TEXT NN, branch TEXT, head TEXT, pr_repo TEXT, '
            'mirror_pr INTEGER, opened_at TEXT NN, closed_at TEXT, outcome TEXT, '
            'event_seq INTEGER'
        ),
        'leases': (
            'fleet_uid TEXT NN PK1, id TEXT NN PK2, subject_kind TEXT NN, subject_id TEXT NN, '
            'holder TEXT NN, mode TEXT NN, granted_at TEXT NN, expires_at TEXT, renewed_at TEXT, '
            'released_at TEXT, release_reason TEXT, event_seq INTEGER'
        ),
        'ledger': (
            'fleet_uid TEXT NN PK1, box TEXT NN PK2, name TEXT NN PK3, id TEXT NN PK4, '
            'ts TEXT NN, rest TEXT'
        ),
        'limit_events': (
            'fleet_uid TEXT NN, box TEXT NN, ts TEXT, line TEXT NN'
        ),
        'master_plans': (
            'id TEXT NN PK1, version INTEGER NN PK2, body TEXT NN, created_by TEXT NN, '
            'created_at TEXT NN, event_seq INTEGER'
        ),
        'memory_entries': (
            'fleet_uid TEXT NN PK1, id TEXT NN PK2, version INTEGER NN PK3, kind TEXT NN, '
            'title TEXT NN, body TEXT NN, summary TEXT, source_kind TEXT, source_ref TEXT, '
            'state TEXT NN, created_by TEXT NN, verified_at TEXT, verified_head TEXT, '
            'event_seq INTEGER'
        ),
        'memory_refs': (
            'fleet_uid TEXT NN PK1, entry_id TEXT NN PK2, version INTEGER NN PK3, '
            'path TEXT NN PK4, blob TEXT'
        ),
        'meta': (
            'key TEXT PK1, value TEXT'
        ),
        'proposals': (
            'fleet_uid TEXT NN PK1, id TEXT NN PK2, target_kind TEXT NN, target TEXT, diff TEXT, '
            'evidence TEXT, cases_json TEXT, state TEXT NN, proposed_by TEXT NN, '
            'proposed_at TEXT NN, decided_by TEXT, decided_at TEXT, reason TEXT, '
            'event_seq INTEGER'
        ),
        'pulls': (
            'fleet_uid TEXT NN, box TEXT NN, at TEXT NN, ok INTEGER NN, note TEXT'
        ),
        'rates': (
            'vendor TEXT NN PK1, model TEXT NN PK2, in_rate REAL, out_rate REAL, '
            'cache_write_rate REAL, cache_read_rate REAL'
        ),
        'rulings': (
            'fleet_uid TEXT NN PK1, id TEXT NN PK2, escalation_id TEXT NN, decision TEXT NN, '
            'why TEXT NN, by TEXT NN, at TEXT NN, memory_entry_id TEXT, event_seq INTEGER'
        ),
        'sched_boots': (
            'at INTEGER, box TEXT, seconds INTEGER'
        ),
        'sched_holds': (
            'at INTEGER, box TEXT, fleet TEXT, login TEXT, cause TEXT, class INTEGER, '
            'dt INTEGER'
        ),
        'sched_passes': (
            'at INTEGER PK1, dt INTEGER NN, awake_bytes INTEGER, budget_bytes INTEGER, '
            'idle_bytes INTEGER, cpu_awake INTEGER, cpu_budget INTEGER, awake INTEGER, '
            'held INTEGER, admitted INTEGER, evicted INTEGER, longest_wait INTEGER'
        ),
        'sched_wakes': (
            'at INTEGER, box TEXT, fleet TEXT, class INTEGER, wait_s INTEGER'
        ),
        'sessions': (
            'fleet_uid TEXT NN, box TEXT NN, ts_end TEXT NN, kind TEXT NN, key TEXT NN, '
            'rc INTEGER, dur_s INTEGER, outcome TEXT, acted TEXT, reply_tail TEXT, tier TEXT, '
            'peak_rss_kib INTEGER, oom INTEGER, log_bytes INTEGER, left INTEGER, started TEXT, '
            'sid TEXT, why TEXT, input_tokens INTEGER, output_tokens INTEGER, '
            'cache_creation_input_tokens INTEGER, cache_read_input_tokens INTEGER, model TEXT, '
            'pool TEXT, extra_json TEXT'
        ),
        'state_files': (
            'fleet_uid TEXT NN PK1, box TEXT NN PK2, name TEXT NN PK3, content TEXT NN'
        ),
        'status_log': (
            'fleet_uid TEXT NN, box TEXT NN, ts INTEGER NN, status TEXT NN'
        ),
        'strategies': (
            'id TEXT PK1, name TEXT NN, version INTEGER NN, params_json TEXT NN, '
            'created_at TEXT NN'
        ),
        'ticks': (
            'fleet_uid TEXT NN, box TEXT NN, ts TEXT NN, event TEXT NN, line TEXT NN'
        ),
        'verdicts': (
            'fleet_uid TEXT NN PK1, id TEXT NN PK2, finding_id TEXT NN, round_id TEXT NN, '
            'holder TEXT NN, head TEXT, outcome TEXT NN, severity TEXT, evidence TEXT, '
            'evidence_ref TEXT, at TEXT NN, event_seq INTEGER'
        ),
        'vitals': (
            'fleet_uid TEXT NN, box TEXT NN, ts TEXT NN, fields_json TEXT NN'
        ),
        'work_orders': (
            'fleet_uid TEXT NN PK1, id TEXT NN PK2, role TEXT NN, kind TEXT NN, item_id TEXT, '
            'job_id TEXT, lease_id TEXT, holder TEXT, pack_sha256 TEXT, pack_bytes INTEGER, '
            'issued_at TEXT NN, delivered_at TEXT, done_at TEXT, event_seq INTEGER'
        ),
    },
    "keys": {
        'board_items': ['pk unique(fleet_uid, id)'],
        'boxes': ['pk unique(fleet_uid, name)'],
        'bus_replies': ['pk unique(fleet_uid, box, name)'],
        'capacity': ['pk unique(set_at)'],
        'counters': ['pk unique(fleet_uid, prefix)'],
        'duty_log': ['u unique(fleet_uid, box, ts, line)'],
        'escalations': ['pk unique(fleet_uid, id)'],
        'events': ['u unique(fleet_uid, kind, box, msg_id)'],
        'feed_events': [],
        'feed_meta': ['pk unique(key)'],
        'feed_seen': ['pk unique(name)'],
        'findings': ['pk unique(fleet_uid, id)', 'u unique(fleet_uid, job_id, pass, n)'],
        'fleet_strategy': ['pk unique(fleet_uid, set_at)'],
        'fleets': ['pk unique(fleet_uid)'],
        'frames': ['pk unique(fleet_uid, id)', 'u unique(fleet_uid, item_id, version)'],
        'goals': ['pk unique(fleet_uid, id)'],
        'job_rounds': ['pk unique(fleet_uid, id)', 'u unique(fleet_uid, job_id, kind, n)'],
        'job_stages': ['pk unique(fleet_uid, job_id, seq)'],
        'jobs': ['pk unique(fleet_uid, id)'],
        'leases': ['pk unique(fleet_uid, id)'],
        'ledger': ['pk unique(fleet_uid, box, name, id)'],
        'limit_events': ['u unique(fleet_uid, box, line)'],
        'master_plans': ['pk unique(id, version)'],
        'memory_entries': ['pk unique(fleet_uid, id, version)'],
        'memory_refs': ['pk unique(fleet_uid, entry_id, version, path)'],
        'meta': ['pk unique(key)'],
        'proposals': ['pk unique(fleet_uid, id)'],
        'pulls': [],
        'rates': ['pk unique(vendor, model)'],
        'rulings': ['pk unique(fleet_uid, id)'],
        'sched_boots': [],
        'sched_holds': [],
        'sched_passes': [],
        'sched_wakes': [],
        'sessions': ['u unique(fleet_uid, box, ts_end, kind, key)'],
        'state_files': ['pk unique(fleet_uid, box, name)'],
        'status_log': [],
        'strategies': ['pk unique(id)', 'u unique(name, version)'],
        'ticks': ['u unique(fleet_uid, box, ts, line)'],
        'verdicts': ['pk unique(fleet_uid, id)', 'u unique(fleet_uid, finding_id, round_id)'],
        'vitals': ['u unique(fleet_uid, box, ts)'],
        'work_orders': ['pk unique(fleet_uid, id)'],
    },
    "views": {
        'session_costs': ['fleet_uid', 'session_rowid', 'box', 'ts_end', 'kind', 'key', 'pool', 'model', 'vendor', 'dur_s', 'cost_usd'],
    },
    "indexes": {
        'board_items_by_state': ('board_items', ('fleet_uid', 'state', 'priority', 'ord'), False, None),
        'duty_log_by_box': ('duty_log', ('fleet_uid', 'box', 'n'), False, None),
        'escalations_by_state': ('escalations', ('fleet_uid', 'state'), False, None),
        'events_by_kind': ('events', ('fleet_uid', 'kind', 'seq'), False, None),
        'feed_events_by_at': ('feed_events', ('at_epoch',), False, None),
        'findings_by_job': ('findings', ('fleet_uid', 'job_id', 'state'), False, None),
        'fleets_live_config_dir': ('fleets', ('config_dir',), True, "retired_at IS NULL AND fleet_uid <> 'host'"),
        'fleets_live_name': ('fleets', ('name',), True, "retired_at IS NULL AND fleet_uid <> 'host'"),
        'leases_live_by_holder': ('leases', ('fleet_uid', 'holder'), False, 'released_at IS NULL'),
        'leases_one_live': ('leases', ('fleet_uid', 'subject_kind', 'subject_id'), True, 'released_at IS NULL'),
        'memory_refs_by_path': ('memory_refs', ('fleet_uid', 'path'), False, None),
        'pulls_by_box': ('pulls', ('fleet_uid', 'box', 'at'), False, None),
        'sched_holds_at': ('sched_holds', ('at',), False, None),
        'sched_wakes_at': ('sched_wakes', ('at',), False, None),
        'sessions_by_end': ('sessions', ('fleet_uid', 'ts_end'), False, None),
        'status_log_by_box': ('status_log', ('fleet_uid', 'box', 'ts'), False, None),
    },
    "triggers": {
        'events_append_only_delete': 'events',
        'events_append_only_update': 'events',
        'rulings_keep_decision': 'rulings',
        'rulings_never_deleted': 'rulings',
    },
}


@check("S1", "a fresh engine database has exactly the pinned tables, columns, view, indexes and triggers")
def s1():
    conn, _ = fresh_engine()
    got = describe(conn)
    for part in ("tables", "keys", "views", "indexes", "triggers"):
        want = PINNED[part]
        have = got[part]
        expect(set(have) == set(want), "%s: extra %s, missing %s" % (
            part, sorted(set(have) - set(want)), sorted(set(want) - set(have))))
        for k in want:
            expect(have[k] == want[k], "%s %s: %r != pinned %r" % (part, k, have[k], want[k]))


# The host tables (K2), pinned here apart from enginedb.HOST_TABLES.
K2_PINNED = {"meta", "fleets", "rates", "strategies", "master_plans", "capacity",
             "feed_events", "feed_meta", "feed_seen",
             "sched_passes", "sched_holds", "sched_wakes", "sched_boots"}


@check("S2", "K1: every per-fleet table leads every key with fleet_uid NOT NULL REFERENCES fleets; K2 is exactly the host set")
def s2():
    conn, _ = fresh_engine()
    expect(set(enginedb.HOST_TABLES) == K2_PINNED, "HOST_TABLES %s != %s" % (
        sorted(enginedb.HOST_TABLES), sorted(K2_PINNED)))
    tables = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    for t in tables:
        cols = {c[0]: c for c in xinfo(conn, t)}
        keys = keys_of(conn, t)
        sql = conn.execute("SELECT sql FROM sqlite_master WHERE name=?", (t,)).fetchone()[0]
        if t in K2_PINNED:
            # A host table is not scoped by fleet: no key leads with
            # fleet_uid, except the registry's own primary key.
            for k in keys if t != "fleets" else ():
                expect(k[4][0] != "fleet_uid", "host table %s keyed by fleet_uid (%s)" % (t, k[0]))
            continue
        fu = cols.get("fleet_uid")
        expect(fu is not None and fu[1] == "TEXT" and fu[2] == 1, "%s: no fleet_uid TEXT NOT NULL" % t)
        fks = [(r[2], r[3], r[4]) for r in conn.execute("PRAGMA foreign_key_list(%s)" % t)]
        expect(("fleets", "fleet_uid", "fleet_uid") in fks, "%s: fleet_uid is not an FK to fleets" % t)
        pk = [c[0] for c in sorted((c for c in cols.values() if c[4]), key=lambda c: c[4])]
        autoinc = len(pk) == 1 and cols[pk[0]][1] == "INTEGER" and "AUTOINCREMENT" in sql.upper()
        expect(not pk or autoinc or pk[0] == "fleet_uid", "%s: PRIMARY KEY %s does not lead with fleet_uid" % (t, pk))
        for k in keys:
            expect(k[4][0] == "fleet_uid", "%s: key %s %s does not lead with fleet_uid" % (t, k[0], k[4]))


def _ins_fleet(conn, uid, name, cdir, retired=None):
    conn.execute("INSERT INTO fleets VALUES (?, ?, ?, '2026-12-15T00:00:00Z', ?)", (uid, name, cdir, retired))


def _refused(fn, exc=sqlite3.IntegrityError):
    try:
        fn()
    except exc:
        return True
    return False


@check("S3", "the fleet registry: the reserved host row, the uid CHECK, one live name and config dir (host row excluded)")
def s3():
    conn, _ = fresh_engine()
    rows = [tuple(r) for r in conn.execute("SELECT fleet_uid, name, config_dir, retired_at FROM fleets")]
    expect(rows == [("host", "", "", None)], "fleets rows %r" % rows)
    expect(_refused(lambda: _ins_fleet(conn, "x-1", "x", "/c/x")), "uid x-1 accepted")
    expect(_refused(lambda: _ins_fleet(conn, "fl-3x", "x", "/c/x")), "uid fl-3x accepted")
    _ins_fleet(conn, "fl-3", "site", "/c/site")
    expect(_refused(lambda: _ins_fleet(conn, "fl-4", "site", "/c/site2")), "a second live 'site' accepted")
    expect(_refused(lambda: _ins_fleet(conn, "fl-4", "other", "/c/site")), "a second live config dir accepted")
    conn.execute("UPDATE fleets SET retired_at='2026-12-15T01:00:00Z' WHERE fleet_uid='fl-3'")
    _ins_fleet(conn, "fl-4", "site", "/c/site")
    # C2: a home fleet (name '') registers beside the host row; a second
    # live home fleet does not.
    _ins_fleet(conn, "fl-5", "", "/c/home")
    expect(_refused(lambda: _ins_fleet(conn, "fl-6", "", "/c/home2")), "a second live home fleet accepted")


def _snapshot(path):
    c = sqlite3.connect("file:%s?mode=ro" % path, uri=True)
    try:
        master = c.execute("SELECT type, name, tbl_name, sql FROM sqlite_master ORDER BY name").fetchall()
        meta = c.execute("SELECT * FROM meta ORDER BY 1").fetchall() if any(
            m[1] == "meta" for m in master) else None
    finally:
        c.close()
    with open(path, "rb") as fh:
        digest = hashlib.sha256(fh.read()).hexdigest()
    return master, meta, digest


def _foreign_files(d):
    """A real fleet.sqlite, a real feed events.sqlite, a one-table file."""
    fleet = os.path.join(d, "fleet.sqlite")
    store.connect(fleet).close()
    events = os.path.join(d, "events.sqlite")
    feed.Log(path=events).close()
    one = os.path.join(d, "one.sqlite")
    c = sqlite3.connect(one)
    c.execute("CREATE TABLE t (a)")
    c.commit()
    c.close()
    return {"fleet.sqlite": fleet, "events.sqlite": events, "one-table": one}


@check("S4", "the writer and the reader refuse a newer version and a foreign file; the reader refuses a missing db row and a missing file, which it never creates")
def s4():
    d = scratch("s4")
    conn, newer = fresh_engine("s4-newer")
    conn.execute("UPDATE meta SET value='2' WHERE key='schema_version'")
    conn.close()
    for ro in (False, True):
        expect(_refused(lambda: enginedb.connect(newer, readonly=ro), enginedb.Refused),
               "a version-2 database opened (readonly=%s)" % ro)
    fleet = os.path.join(d, "fleet.sqlite")
    store.connect(fleet).close()
    for ro in (False, True):
        expect(_refused(lambda: enginedb.connect(fleet, readonly=ro), enginedb.Refused),
               "a fleet.sqlite opened as the engine database (readonly=%s)" % ro)
    # A v1 fleet.sqlite (store.py's own version 1) has a schema_version that
    # would pass: only the db row tells it apart.
    old1 = os.path.join(d, "fleet-v1.sqlite")
    c = store.connect(old1)
    c.execute("UPDATE meta SET value='1' WHERE key='schema_version'")
    c.close()
    for ro in (False, True):
        expect(_refused(lambda: enginedb.connect(old1, readonly=ro), enginedb.Refused),
               "a version-1 fleet.sqlite opened as the engine database (readonly=%s)" % ro)
    conn, nodb = fresh_engine("s4-nodb")
    conn.execute("DELETE FROM meta WHERE key='db'")
    conn.close()
    expect(_refused(lambda: enginedb.connect(nodb, readonly=True), enginedb.Refused),
           "the reader opened a database with no db row")
    missing = os.path.join(d, "nowhere", "engine.sqlite")
    expect(_refused(lambda: enginedb.connect(missing, readonly=True), enginedb.Refused),
           "the reader opened a missing file")
    expect(not os.path.exists(os.path.dirname(missing)), "the reader created a directory")
    okp = os.path.join(scratch("s4-ok"), "e.sqlite")
    enginedb.connect(okp).close()
    r = enginedb.connect(okp, readonly=True)
    expect(_refused(lambda: r.execute("INSERT INTO meta VALUES ('x', 'y')"), sqlite3.OperationalError),
           "the reader could write")
    r.close()


@check("S4b", "a refused writer leaves a foreign file untouched: sqlite_master, meta and bytes (C1)")
def s4b():
    for label, path in _foreign_files(scratch("s4b")).items():
        before = _snapshot(path)
        expect(_refused(lambda: enginedb.connect(path), enginedb.Refused), "%s was opened" % label)
        after = _snapshot(path)
        expect(before == after, "%s changed under a refused writer" % label)


@check("S5", "one live lease per subject per fleet; events and rulings refuse what they must; foreign keys hold")
def s5():
    conn, _ = fresh_engine()
    _ins_fleet(conn, "fl-1", "a", "/c/a")
    _ins_fleet(conn, "fl-2", "b", "/c/b")
    lease = ("INSERT INTO leases(fleet_uid, id, subject_kind, subject_id, holder, mode, granted_at)"
             " VALUES (?, ?, 'item', 'i-1', 'a-build', 'ttl', 't')")
    conn.execute(lease, ("fl-1", "l-1"))
    expect(_refused(lambda: conn.execute(lease, ("fl-1", "l-2"))), "two live leases on one subject")
    conn.execute(lease, ("fl-2", "l-1"))
    conn.execute("UPDATE leases SET released_at='t2' WHERE fleet_uid='fl-1' AND id='l-1'")
    conn.execute(lease, ("fl-1", "l-2"))
    expect(_refused(lambda: conn.execute(
        "INSERT INTO leases(fleet_uid, id, subject_kind, subject_id, holder, mode, granted_at)"
        " VALUES ('fl-1', 'l-3', 'item', 'i-9', 'h', 'forever', 't')")), "a lease mode outside (ttl, pr)")
    expect(_refused(lambda: conn.execute(lease, ("fl-9", "l-1"))), "a row for an unregistered fleet")
    expect(_refused(lambda: conn.execute(
        "INSERT INTO verdicts(fleet_uid, id, finding_id, round_id, holder, outcome, at)"
        " VALUES ('fl-1', 'v-1', 'f-1', 'r-1', 'h', 'maybe', 't')")), "a verdict outcome outside the closed set")
    conn.execute("INSERT INTO events(fleet_uid, at, kind, box, msg_id) VALUES ('fl-1', 't', 'lease', 'a', 'm-1')")
    expect(_refused(lambda: conn.execute("UPDATE events SET kind='x'")), "an events UPDATE")
    expect(_refused(lambda: conn.execute("DELETE FROM events")), "an events DELETE")
    conn.execute("INSERT INTO rulings(fleet_uid, id, escalation_id, decision, why, by, at)"
                 " VALUES ('fl-1', 'u-1', 'e-1', 'keep', 'because', 'op:x', 't')")
    expect(_refused(lambda: conn.execute("UPDATE rulings SET decision='drop'")), "a rulings decision UPDATE")
    expect(_refused(lambda: conn.execute("UPDATE rulings SET why='no'")), "a rulings why UPDATE")
    expect(_refused(lambda: conn.execute("DELETE FROM rulings")), "a rulings DELETE")
    conn.execute("UPDATE rulings SET memory_entry_id='m-1'")


# --- S6's port table (C3a): every object of every source schema, mapped to
# its engine twin, or excluded with the reason. Read both ways: a source
# object missing here, or a key here the source no longer has, is red.
SOURCES = {"store": lambda: store.SCHEMA, "feed": lambda: feed.SCHEMA, "pressure": lambda: pressure.SCHEMA}
PORTS = {
    "store": {
        "meta": None,                     # the engine's own meta (db, schema_version)
        "boxes": "boxes", "sessions": "sessions", "ticks": "ticks", "vitals": "vitals",
        "limit_events": "limit_events", "duty_log": "duty_log", "ledger": "ledger",
        "state_files": "state_files", "pulls": "pulls", "status_log": "status_log",
        "events": "events", "bus_replies": "bus_replies",
        "rates": "rates",                 # host: one prices conf for every fleet
        "status_log_by_box": "status_log_by_box", "sessions_by_end": "sessions_by_end",
        "duty_log_by_box": "duty_log_by_box", "pulls_by_box": "pulls_by_box",
        "events_append_only_update": "events_append_only_update",
        "events_append_only_delete": "events_append_only_delete",
        "session_costs": "session_costs",
    },
    "feed": {                             # renamed: feed's meta collides with the engine's
        "feed": "feed_events", "feed_by_at": "feed_events_by_at",
        "meta": "feed_meta", "seen": "feed_seen",
    },
    "pressure": {
        "passes": "sched_passes", "holds": "sched_holds", "holds_at": "sched_holds_at",
        "wakes": "sched_wakes", "wakes_at": "sched_wakes_at", "boots": "sched_boots",
    },
}
# Per-fleet ports gain fleet_uid; host ports (rates, feed_*, sched_*) do not.
K2_PORTS = {"rates", "feed_events", "feed_meta", "feed_seen",
            "sched_passes", "sched_holds", "sched_wakes", "sched_boots"}
# Keys the engine adds on a ported table beyond its source's (pinned index).
ENGINE_KEYS_ON_PORTS = {"events_by_kind"}
# The engine's own objects, no source.
ENGINE_ONLY = {
    "meta", "fleets", "fleets_live_name", "fleets_live_config_dir",
    "strategies", "master_plans", "capacity",
    "counters", "goals", "board_items", "board_items_by_state", "frames", "leases",
    "leases_live_by_holder", "leases_one_live", "work_orders", "fleet_strategy", "jobs",
    "job_stages", "job_rounds", "findings", "findings_by_job", "verdicts", "proposals",
    "memory_entries", "memory_refs", "memory_refs_by_path", "escalations",
    "escalations_by_state", "rulings", "rulings_keep_decision", "rulings_never_deleted",
    "events_by_kind",
}


def _objects(conn):
    return {r[1]: (r[0], r[2], r[3]) for r in conn.execute(
        "SELECT type, name, tbl_name, sql FROM sqlite_master") if not r[1].startswith("sqlite_")}


def _rowid_pk(conn, table):
    pk = [c for c in xinfo(conn, table) if c[4]]
    return len(pk) == 1 and pk[0][1] == "INTEGER"


@check("S6", "port drift (C3): every source object maps 1:1 onto its port; xinfo tuples, keys and triggers match both ways")
def s6():
    eng, _ = fresh_engine()
    eobj = _objects(eng)
    targets = set()
    for src, schema in SOURCES.items():
        s = sqlite3.connect(":memory:")
        s.executescript(schema())
        sobj = _objects(s)
        ports = PORTS[src]
        # (a) the object sets, both ways
        expect(set(sobj) == set(ports), "%s: unmapped %s, stale map %s" % (
            src, sorted(set(sobj) - set(ports)), sorted(set(ports) - set(sobj))))
        tmap = {k: v for k, v in ports.items() if sobj[k][0] == "table"}
        for name, eng_name in ports.items():
            if eng_name is None:
                continue
            targets.add(eng_name)
            styp, stbl, ssql = sobj[name]
            expect(eng_name in eobj and eobj[eng_name][0] == styp,
                   "%s.%s: no engine %s %s" % (src, name, styp, eng_name))
            k1 = (styp in ("table", "view") and eng_name not in K2_PORTS) or (
                styp in ("index", "trigger") and tmap.get(stbl) not in K2_PORTS)
            if styp in ("table", "view"):
                # (b) xinfo tuples, fleet_uid inserted first for K1
                want = xinfo(s, name)
                if k1:
                    if styp == "view":
                        want = [("fleet_uid", "TEXT", 0, None, 0, 0)] + want
                    else:
                        rowid = _rowid_pk(s, name)
                        haspk = any(c[4] for c in want)
                        want = [("fleet_uid", "TEXT", 1, None, 1 if haspk and not rowid else 0, 0)] + [
                            c[:4] + ((c[4] + 1) if c[4] and not rowid else c[4],) + c[5:] for c in want]
                got = xinfo(eng, eng_name)
                expect(got == want, "%s.%s -> %s columns: %r != %r" % (src, name, eng_name, got, want))
            if styp == "table":
                # (c) every key has its twin, and the port has no other key
                def shape(k, lead):
                    return (k[1], k[2], k[3], (("fleet_uid",) if lead else ()) + k[4], k[5])
                want = sorted(shape(k, k1) for k in keys_of(s, name))
                got = sorted(shape(k, False) for k in keys_of(eng, eng_name) if k[0] not in ENGINE_KEYS_ON_PORTS)
                expect(got == want, "%s.%s -> %s keys: %r != %r" % (src, name, eng_name, got, want))
            if styp == "trigger":
                # (d) bodies equal, the table name aside
                a = _norm(ssql).replace(" ON %s " % stbl, " ON @ ").replace(name, "@T")
                b = _norm(eobj[eng_name][2]).replace(" ON %s " % eobj[eng_name][1], " ON @ ").replace(eng_name, "@T")
                expect(a == b, "%s trigger %s body drifted: %s != %s" % (src, name, a, b))
        s.close()
    rest = set(eobj) - targets
    expect(rest == ENGINE_ONLY, "engine objects with no source and not engine-only: %s; listed but absent: %s" % (
        sorted(rest - ENGINE_ONLY), sorted(ENGINE_ONLY - rest)))


@check("S7", "the writer creates the directory 0700 and the file 0600 whatever the umask")
def s7():
    old = os.umask(0o022)
    try:
        path = os.path.join(scratch("s7"), "db", "engine.sqlite")
        enginedb.connect(path).close()
    finally:
        os.umask(old)
    dm, fm = os.stat(os.path.dirname(path)).st_mode & 0o777, os.stat(path).st_mode & 0o777
    expect((dm, fm) == (0o700, 0o600), "modes dir %o file %o" % (dm, fm))


def _race_writer(path, barrier, q):
    try:
        barrier.wait(10)
        enginedb.connect(path).close()
        q.put("ok")
    except BaseException as e:  # noqa: BLE001 — the result is the report
        q.put("%s: %s" % (type(e).__name__, e))


S8_ROUNDS = 8


@check("S8", "two first writers at once both succeed and stamp one schema_version")
def s8():
    ctx = multiprocessing.get_context("fork")
    for i in range(S8_ROUNDS):
        path = os.path.join(scratch("s8"), "db", "engine.sqlite")
        barrier, q = ctx.Barrier(2), ctx.Queue()
        ps = [ctx.Process(target=_race_writer, args=(path, barrier, q)) for _ in range(2)]
        for p in ps:
            p.start()
        for p in ps:
            p.join(60)
        res = sorted(q.get(timeout=5) for _ in ps)
        expect(res == ["ok", "ok"], "round %d: %r" % (i, res))
        c = enginedb.connect(path, readonly=True)
        n = c.execute("SELECT count(*) FROM meta WHERE key='schema_version'").fetchone()[0]
        c.close()
        expect(n == 1, "round %d: %d schema_version rows" % (i, n))


@check("S9", "I1/I2: MIRROR_COLUMNS is every mirror column; no other day-one column names a GitHub issue, PR, login, label or URL")
def s9():
    conn, _ = fresh_engine()
    tables = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    cols = {(t, c[0]) for t in tables for c in xinfo(conn, t)}
    want = {(t, c) for t, c in cols if c.startswith("mirror_")} | {
        ("jobs", "pr_repo"), ("jobs", "head"), ("jobs", "branch")}
    expect(set(enginedb.MIRROR_COLUMNS) == want, "MIRROR_COLUMNS %s != %s" % (
        sorted(enginedb.MIRROR_COLUMNS), sorted(want)))
    ported = {v for m in PORTS.values() for v in m.values() if v}
    # Ports keep their source's columns (S6); sched_holds.login is a label of
    # history there, not a key.
    bad = sorted((t, c) for t, c in cols - want if t not in ported and (
        "pr_number" in c or set(c.split("_")) & {"issue", "login", "label", "url"}))
    expect(not bad, "GitHub-named columns outside the mirror allowlist: %s" % bad)


@check("E2", "the enginedb registry and id stubs raise NotImplementedError (no behaviour in L0)")
def e2():
    for fn, args in ((enginedb.register_fleet, (None, "a", "/c")), (enginedb.fleet_uid, (None, "a")),
                     (enginedb.retire_fleet, (None, "fl-1", "t")), (enginedb.next_id, (None, "fl-1", "i"))):
        expect(_refused(lambda: fn(*args), NotImplementedError), "%s did not raise" % fn.__name__)


ENGINE_MAX_BYTES = 512 * 1024
ENGINE_MAX_S = 2.0


@check("B1", "bounds: the empty v1 engine database is small and quick to create")
def b1():
    path = os.path.join(scratch("b1"), "db", "engine.sqlite")
    t = time.time()
    enginedb.connect(path).close()
    dt = time.time() - t
    size = os.path.getsize(path)
    print("  engine db: %d bytes, created in %.0f ms" % (size, dt * 1000))
    expect(size <= ENGINE_MAX_BYTES and dt <= ENGINE_MAX_S, "%d bytes in %.2f s" % (size, dt))


# ==== bus message types (M1-M6) ====

def all_registered():
    """bus.TYPES after every module that registers a type today has, in
    scratch state (C11: hostpush's sweep is patched to a recorder too)."""
    from floor import ask, bus, diagnosis, ghread, ghwrite, hostpush, merge, remedy, rerun
    swept = []
    real_sweep = hostpush.sweep
    hostpush.sweep = lambda *a, **k: swept.append(a) or 0
    try:
        for mod in (rerun, merge, ask, ghread, hostpush, ghwrite, remedy, diagnosis):
            mod.register()
    finally:
        hostpush.sweep = real_sweep
    need(os.path.realpath(hostpush.state_dir()).startswith(os.path.realpath(TMP)),
         "hostpush's state dir is outside the test's scratch: %s" % hostpush.state_dir())
    return bus


@check("M1", "every contract type name is [a-z0-9-] (crew-post.sh refuses anything else)")
def m1_names():
    names = list(messages.MESSAGES) + list(messages.NOTICES) + sorted(messages.KEPT | messages.LEGACY)
    bad = [n for n in names if not re.match(messages.NAME_RE, n)]
    need(not bad, "names a box cannot post: %s" % bad)
    need(not (set(messages.MESSAGES) & (messages.KEPT | messages.LEGACY)), "a contract type is also a kept one")


@check("M2", "no contract field claims an identity: the sender is the stream (I4)")
def m2_sender_fields():
    from floor import bus
    for name, spec in list(messages.MESSAGES.items()) + [(n, None) for n in messages.NOTICES]:
        fields = set(spec.bounds) | set(spec.required) | set(spec.optional) if spec else set(messages.NOTICES[name])
        hit = fields & set(bus.SENDER_FIELDS)
        need(not hit, "%s carries %s" % (name, sorted(hit)))
        need("fleet_uid" not in fields, "%s carries a fleet_uid: roles name a fleet, the engine resolves it" % name)


@check("M3", "a role sends only its own types: roles.sends and messages.senders are one relation (I5)")
def m3_relation():
    by_roles = {(r, t) for r, role in roles.ROLES.items() for t in role.sends if t in messages.MESSAGES}
    by_msgs = {(r, t) for t, spec in messages.MESSAGES.items() for r in spec.senders}
    same(sorted(by_msgs), sorted(by_roles), "(role, type) pairs")
    for r, role in roles.ROLES.items():
        stray = role.sends - set(messages.MESSAGES) - messages.KEPT
        need(not stray, "role %s sends types the contract does not hold: %s" % (r, sorted(stray)))
    for t, spec in messages.MESSAGES.items():
        need(spec.senders, "%s has no sender" % t)
        vias = tuple(sorted({roles.ROLES[r].via for r in spec.senders}))
        same(vias, tuple(sorted(spec.via)), "%s's streams" % t)
        need(spec.reply in ("standard", "outcome"), "%s: reply %r" % (t, spec.reply))
        need(spec.reply == "outcome" or not re.search(r"-(request|renew)\Z", t),
             "%s is a request and must get an outcome reply" % t)


@check("M4", "every field is bounded, required is declared, a message fits the bus and a notice its reply")
def m4_bounds():
    from floor import bus
    same(bus.MAX_BYTES, messages.MAX_BYTES, "messages.MAX_BYTES")
    same(bus.REPLY_MAX_BYTES, messages.REPLY_MAX_BYTES, "messages.REPLY_MAX_BYTES")
    for t, spec in messages.MESSAGES.items():
        declared = set(spec.required) | set(spec.optional)
        same(sorted(declared), sorted(spec.bounds), "%s: declared fields vs bounded fields" % t)
        need(len(declared) == len(spec.required) + len(spec.optional), "%s: a field both required and optional" % t)
        size = messages.message_max_bytes(t)
        need(size <= messages.MAX_BYTES, "%s: %d bytes at its bounds, over the bus's %d" % (t, size, messages.MAX_BYTES))
    for n, bounds in messages.NOTICES.items():
        size = messages.notice_max_bytes(n)
        need(size <= messages.REPLY_MAX_BYTES, "notice %s: %d bytes at its bounds, over %d"
             % (n, size, messages.REPLY_MAX_BYTES))
    need(messages.PACK_MAX_BYTES > messages.MAX_BYTES, "a pack this small could ride the bus")
    need(messages.NOTICES["work-order"]["pack_bytes"][1] == messages.PACK_MAX_BYTES, "the notice's pack bound")


@check("M5", "no contract type is an operator's act: goals, approvals, rulings, merges, strategy, capacity (I6)")
def m5_operator_only():
    hit = set(messages.MESSAGES) & messages.OPERATOR_ACTS
    need(not hit, "operator acts as bus types: %s" % sorted(hit))
    for t in messages.MESSAGES:
        need(not re.match(r"\A(goal-(?!place\Z)|merge|strategy|capacity-(?!plan\Z)|rul(e|ing)-(?!recommend\Z))", t),
             "%s reads as an operator's act" % t)


@check("M6a", "today's registered types are the kept and legacy ones, sent by registry roles, and no contract type")
def m6a_registered():
    bus = all_registered()
    names = set(bus.TYPES)
    same(sorted(messages.KEPT | messages.LEGACY), sorted(names), "registered bus types")
    for t, spec in bus.TYPES.items():
        stray = set(spec["roles"]) - set(roles.ROLES) - roles.LEGACY
        need(not stray, "%s is sent by roles outside the registry: %s" % (t, sorted(stray)))


# ==== event families (K1-K3) ====

FIXTURES = os.path.join(HERE, "fixtures", "api-v1")


def area_fixtures():
    """{area: its fixtures/api-v1/<area>.json}. fixtures/api-v1.json, the
    feed's own, stays where it is and is read by events.py and world.sh only
    (decision 13, sign-off C10)."""
    return {f[:-5]: json.load(open(os.path.join(FIXTURES, f), encoding="utf-8"))
            for f in sorted(os.listdir(FIXTURES)) if f.endswith(".json")}


@check("K1", "no family takes a feed kind the floor emits today, and RESERVED_FEED is feed.KINDS")
def k1_disjoint():
    from floor import feed
    same(tuple(feed.KINDS), tuple(kinds.RESERVED_FEED), "kinds.RESERVED_FEED")
    hit = set(kinds.FAMILIES) & set(feed.KINDS)
    need(not hit, "families that are already feed kinds: %s" % sorted(hit))
    for fam, (ops, subj) in kinds.FAMILIES.items():
        need(re.match(r"\A[a-z]+\Z", fam), "family %r is not one lowercase word" % fam)
        need(ops and len(set(ops)) == len(ops), "family %s: empty or repeated ops" % fam)
        need(all(re.match(r"\A[a-z][a-z-]*\Z", o) for o in ops), "family %s: an op outside [a-z-]" % fam)
        need(re.match(r"\A[a-z]+\Z", subj), "family %s: subject kind %r" % (fam, subj))


@check("K2", "every family x op has one sample in fixtures/api-v1/<area>.json, in feed.envelope's exact shape")
def k2_samples():
    from floor import feed
    keys = set(feed.envelope({}))
    seen, homes = {}, {}
    for area, fx in area_fixtures().items():
        same(["_comment", "events", "routes"], sorted(fx), "fixtures/api-v1/%s.json's keys" % area)
        for e in fx["events"]:
            same(sorted(keys), sorted(e), "%s: a sample's envelope keys" % area)
            same(e, feed.envelope(e), "%s: a sample through feed.envelope" % area)
            fam, op = e["kind"], (e.get("payload") or {}).get("op")
            need(fam in kinds.FAMILIES, "%s: sample of kind %r, not a family" % (area, fam))
            need(op in kinds.ops(fam), "%s: %s sample with op %r, not one of its ops" % (area, fam, op))
            need(isinstance(e["subject"], dict) and sorted(e["subject"]) == ["id", "kind"],
                 "%s: %s/%s's subject" % (area, fam, op))
            want_subj = "item" if (fam, op) == ("lease", "refused") else kinds.subject_kind(fam)
            same(want_subj, e["subject"]["kind"], "%s/%s's subject kind" % (fam, op))
            need((fam, op) not in seen, "%s/%s has two samples (%s, %s)" % (fam, op, seen.get((fam, op)), area))
            seen[(fam, op)] = area
            need(homes.setdefault(fam, area) == area, "family %s has samples in two areas" % fam)
    want = {(f, o) for f, (ops, _s) in kinds.FAMILIES.items() for o in ops}
    same(sorted(want), sorted(seen), "family x op samples")


@check("K3", "feed_kind reads a family row as its family, and every row today's store holds as feed.read_store does")
def k3_feed_kind():
    from floor import feed, store
    for fam, (ops, _s) in kinds.FAMILIES.items():
        for op in ops + ("ask",):
            same(fam, kinds.feed_kind(fam, op), "feed_kind(%r, %r)" % (fam, op))
    # Today's rows, through today's reader: a v2 fleet store made by
    # store.connect, each legacy (kind, type) pair once.
    path = os.path.join(TMP, "k3", "fleet.sqlite")
    os.makedirs(os.path.dirname(path))
    conn = store.connect(path)
    pairs = [(k, t) for k in kinds.LEGACY_STORE_KINDS for t in ("ask", "rerun", "push", "gh-read", "merge-approved",
                                                                  "remedy", "lease-request", "", None)]
    with conn:
        for i, (k, t) in enumerate(pairs):
            conn.execute("INSERT INTO events(at, kind, box, roles, msg_id, type, verdict) VALUES (?,?,?,?,?,?,?)",
                         ("2026-12-15T09:00:00Z", k, "a-build", "builder", "m%d" % i, t, "accepted"))
    conn.close()
    got, _top = feed.read_store("alpha", path, 0)
    same(len(pairs), len(got), "rows read back")
    for (k, t), ev in zip(pairs, got):
        same(ev["kind"], kinds.feed_kind(k, t), "feed_kind(%r, %r) against read_store" % (k, t))


# ==== areas and /api/v1 routes (R3-R7, M6b) ====

FEED_ROUTES = ("/api/v1/events", "/api/v1/events/log", "/api/v1/heartbeat", "/api/v1/traffic", "/api/v1/version")


def fresh_registry():
    from floor import areas
    return areas.build()


@check("R3", "after areas.load(), no route is live, no (method, path) repeats, and each area's fixture names its routes")
def r3_routes():
    from floor import areas
    reg = fresh_registry()
    live = [r.key for r in reg.routes if r.live]
    need(not live, "live in L0: %s" % live)
    keys = [r.key for r in reg.routes]
    dup = sorted({k for k in keys if keys.count(k) > 1})
    need(not dup, "declared twice: %s" % dup)
    shapes = [(r.method, re.sub(r"\{[a-z_]+\}", "{}", r.pattern)) for r in reg.routes]
    need(len(set(shapes)) == len(shapes), "two routes match the same requests")
    fx = area_fixtures()
    same(sorted(areas.AREAS), sorted(fx), "fixture files vs AREAS")
    for area in areas.AREAS:
        same(sorted(r.key for r in reg.routes if r.area == area), sorted(fx[area]["routes"]),
             "%s's declared routes vs fixtures/api-v1/%s.json's" % (area, area))
    # Each family's samples are in the file of the area that emits it.
    homes = {e["kind"]: a for a, f in fx.items() for e in f["events"]}
    same(sorted(kinds.FAMILIES), sorted(reg.families), "families some area emits")
    for fam, area in reg.families.items():
        same(area, homes.get(fam), "family %s's samples: in its emitting area's file" % fam)
    # Every contract type is declared by exactly one area.
    same(sorted(messages.MESSAGES), sorted(reg.bus_types), "contract types an area declares")
    need(not [t for t, (_a, _c, lv) in reg.bus_types.items() if lv], "a bus type is live in L0")
    for kind, fns in reg.hooks.items():
        need(not fns, "an area hooks %s in L0" % kind)


@check("R4", "a mutating route declares the cross-site guard; a fleet route lives under fleets/{fid}/")
def r4_guard():
    from floor import areas
    for r in fresh_registry().routes:
        same(r.method in areas.MUTATING, r.mutating, "%s: mutating" % r.key)
        if r.mutating:
            same("csrf", r.guard, "%s: its guard" % r.key)
        if r.scope == "fleet":
            need(r.pattern.startswith("fleets/{fid}/"), "%s is fleet-scoped outside fleets/{fid}/" % r.key)
        else:
            need(not r.pattern.startswith("fleets/"), "%s is host-scoped under fleets/" % r.key)
        need(r.pattern == r.pattern.strip("/") and "//" not in r.pattern, "%s: its pattern" % r.key)


def server_ast():
    path = os.path.join(FLOOR, "server.py")
    return ast.parse(open(path, encoding="utf-8").read(), path)


def _docstrings(tree):
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(getattr(first, "value", None), ast.Constant):
                out.add(id(first.value))
    return out


def _calls(tree, owner, name):
    return [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
            and n.func.attr == name and isinstance(n.func.value, ast.Name) and n.func.value.id == owner]


def _inside(node, outer):
    return any(n is node for n in ast.walk(outer))


def _is_bus_enabled(test):
    return (isinstance(test, ast.Call) and isinstance(test.func, ast.Attribute) and test.func.attr == "enabled"
            and getattr(test.func.value, "id", "") == "bus")


@check("R5", "server.py's one L0 edit: no v1 literal, no area import, one Bus each, every hook kind where it belongs (I11, I13)")
def r5_server():
    from floor import areas
    tree = server_ast()
    docs = _docstrings(tree)
    lits = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)
            and "/api/v1" in n.value and id(n) not in docs]
    need(not lits, "a /api/v1 literal in server.py's code: %s" % lits)
    imported = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            imported |= {a.name.split(".")[-1] for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            imported |= {a.name for a in n.names} | {(n.module or "").split(".")[-1]}
    hit = imported & (set(areas.AREAS) | {"enginedb", "contract"})
    need(not hit, "server.py imports an area module or the engine database: %s" % sorted(hit))
    same(1, len(_calls(tree, "bus", "Bus")), "bus.Bus( calls")
    same(1, len(_calls(tree, "services", "bus")), "services.bus( calls")
    serve = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "serve")
    loads = _calls(tree, "areas", "load")
    same(1, len(loads), "areas.load() calls")
    top = [st for st in serve.body if _inside(loads[0], st)]
    need(len(top) == 1 and isinstance(top[0], ast.Expr) and top[0].value is loads[0],
         "areas.load() is not a statement of its own at serve()'s top level")
    fleet_if = [i for i, st in enumerate(serve.body) if isinstance(st, ast.If)
                and "fleet is not None" == ast.unparse(st.test)]
    need(fleet_if and serve.body.index(top[0]) < fleet_if[0], "areas.load() is not before `if fleet is not None`")
    bus_if = [n for n in ast.walk(serve) if isinstance(n, ast.If) and _is_bus_enabled(n.test)]
    same(1, len(bus_if), "the `if bus.enabled()` block")
    bus_if = bus_if[0]
    for fn, owner, name in (("accept_hooks", "bus", "Bus"), ("service_hooks", "services", "bus")):
        calls = _calls(tree, "areas", fn)
        same(1, len(calls), "areas.%s() calls" % fn)
        need(any(_inside(calls[0], a) for c in _calls(tree, owner, name)
                 for a in list(c.args) + [k.value for k in c.keywords]),
             "areas.%s() is not in %s.%s(...)'s list" % (fn, owner, name))
    for fn in ("box_down_hooks", "recoveries", "starts"):
        calls = _calls(tree, "areas", fn)
        same(1, len(calls), "areas.%s() calls" % fn)
        need(_inside(calls[0], bus_if), "areas.%s() is outside the bus block" % fn)
    ext = [c for c in _calls(tree, "on_box_down", "extend")] + [
        n for n in ast.walk(bus_if) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
        and n.func.attr == "extend" and ast.unparse(n.func.value) == "fleet.on_box_down"]
    need(any(_inside(_calls(tree, "areas", "box_down_hooks")[0], c) for c in ext),
         "areas.box_down_hooks() is not joined to fleet.on_box_down")
    # The area recoveries run after rerun's and merge's, the starts after them.
    order = [ast.unparse(n) for n in ast.walk(bus_if) if isinstance(n, ast.For)]
    rec = next((i for i, t in enumerate(order) if "areas.recoveries()" in t.split("\n")[0]), None)
    kept = next((i for i, t in enumerate(order) if t.startswith("for kind in (rerun, merge)")), None)
    st = next((i for i, t in enumerate(order) if "areas.starts()" in t.split("\n")[0]), None)
    need(None not in (rec, kept, st) and kept < rec < st, "the recoveries' order: rerun/merge, areas, starts")
    v1 = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "v1_route")
    calls = _calls(v1, "areas", "route")
    need(len(calls) == 1 and len(calls[0].args) == 4, "v1_route does not hand areas.route the query")


@check("R6", "version()'s routes are today's five plus the live ones (none in L0)")
def r6_version():
    from floor import feed
    reg = fresh_registry()
    want = sorted(set(FEED_ROUTES) | {"/api/v1/" + r.pattern for r in reg.routes if r.live})
    same(want, sorted(feed.version()["routes"]), "version()['routes']")
    same(list(FEED_ROUTES), list(feed.ROUTES), "feed.ROUTES")


class FakeHandler:
    """Enough of server.Handler for a route to answer into."""

    def __init__(self, children, headers=None):
        self.children = children
        self.headers = headers or {}
        self.sent = []

    def send_json(self, status, obj):
        self.sent.append((status, "application/json", json.dumps(obj, sort_keys=True)))

    def send_bytes(self, status, ctype, payload, cache=False):
        self.sent.append((status, ctype, payload))

    def actor(self):
        return "op:fixture"


class Tripped(Exception):
    pass


@check("R7", "a declared route that is not live answers exactly as feed.route does, and reaches nothing")
def r7_parity():
    from floor import areas, enginedb, feed
    reg = fresh_registry()
    patched = {}

    def trip(*_a, **_k):
        raise Tripped("reached")
    for name in ("fleet_uid", "register_fleet", "retire_fleet", "next_id", "connect"):
        patched[name] = getattr(enginedb, name)
        setattr(enginedb, name, trip)
    real_not_live = areas.not_live
    areas.not_live = trip
    for r in reg.routes:
        object.__setattr__(r, "handler", trip)
    try:
        paths = {"/api/v1/" + r.pattern.replace("{fid}", "alpha").replace("{id}", "i-1") for r in reg.routes}
        paths |= {"/api/v1/fleets/alpha/nope", "/api/v1/goals/", "/api/v1"}
        for path in sorted(paths):
            for method in areas.METHODS:
                for children in ({}, None):
                    for headers in ({}, {"Content-Type": "application/json", "X-Crew-Floor": "1"},
                                    {"Sec-Fetch-Site": "cross-site"}):
                        a, b = FakeHandler(children, dict(headers)), FakeHandler(children, dict(headers))
                        got_a = areas.route(a, method, path, "x=1", reg=reg)
                        got_b = feed.route(b, method, path, "x=1")
                        same((got_b, b.sent), (got_a, a.sent), "%s %s (%s)" % (method, path,
                                                                               "child" if children is None else "front"))
    finally:
        for name, fn in patched.items():
            setattr(enginedb, name, fn)
        areas.not_live = real_not_live


@check("M6b", "areas.load() registers nothing with the bus: bus.TYPES is the same before and after (I14)")
def m6b_inert():
    from floor import areas
    bus = all_registered()
    before = {t: dict(s, roles=sorted(s["roles"])) for t, s in bus.TYPES.items()}
    areas.REG = None
    areas.load()
    after = {t: dict(s, roles=sorted(s["roles"])) for t, s in bus.TYPES.items()}
    same(sorted(before), sorted(after), "bus.TYPES after areas.load()")
    same(before, after, "bus.TYPES's specs after areas.load()")
    areas.build()
    hit = sorted(set(bus.TYPES) & set(messages.MESSAGES))
    need(not hit, "contract types registered with the bus (by this or any earlier build): %s" % hit)


# ==== the engine database is inert in L0 (E1a, E1b) ====

# Where the name `enginedb` may appear outside the tests and enginedb.py
# itself: the router (which reaches it only for a live route), the docs, and
# store.py's docstring pointer (sign-off C4a), and CI's map of which suites
# a change to it runs.
ENGINEDB_NAMED_IN = {"fleet-floor/server/floor/areas.py", "fleet-floor/server/floor/store.py",
                     ".github/ci/suites.map", ".github/ci/plan.test.sh"}


def enginedb_mentions():
    out = subprocess.run(["git", "-C", ROOT, "grep", "-l", "--untracked", "-e", "enginedb"],
                         capture_output=True, text=True, timeout=60)
    need(out.returncode in (0, 1), "git grep: %s" % out.stderr.strip())
    return [p for p in out.stdout.split() if not p.startswith("fleet-floor/test/") and not p.endswith(".md")
            and p != "fleet-floor/server/floor/enginedb.py" and not p.startswith("changelog.d/")]


@check("E1a", "no production caller of the engine database: no module, shell, CLI, drill or dist file names it")
def e1a_no_caller():
    stray = sorted(set(enginedb_mentions()) - ENGINEDB_NAMED_IN)
    need(not stray, "names enginedb outside areas.py: %s" % stray)
    src = open(os.path.join(FLOOR, "areas.py"), encoding="utf-8").read()
    calls = sorted(set(re.findall(r"\benginedb\.([a-z_]+)\s*\(", src)))
    same(["fleet_uid"], calls, "what areas.py reaches of enginedb")
    store_src = open(os.path.join(FLOOR, "store.py"), encoding="utf-8").read()
    need(not re.search(r"^\s*(import|from)\s.*enginedb", store_src, re.M), "store.py imports enginedb")


def files_under(d):
    return sorted(os.path.relpath(os.path.join(dp, f), d) for dp, _dn, fn in os.walk(d) for f in fn)


@check("E1b", "importing the floor's server and loading the areas opens no engine database and makes no file")
def e1b_no_file():
    from floor import areas
    before = files_under(TMP)
    import floor.server  # noqa: F401
    areas.REG = None
    areas.load()
    after = files_under(TMP)
    same(before, after, "files under the scratch state after areas.load()")
    need(not os.path.exists(os.environ["CREW_ENGINE_DB"]), "the engine database was created")


# ==== the review strategy (ST1) ====

# Frame §7.2's caps, as its reader sees them.
SPLIT_FINAL_CAPS = {"plan_rounds": 2, "fix_rounds": 3, "final_passes": 1, "final_extra_rounds": 1,
                    "same_finding_back": 2, "dispute_exchanges": 1, "lows_block": False, "unproven_blocks": False,
                    "inspector_final_pass": True}


@check("ST1", "one default strategy, split-final v1, with frame §7.2's caps; next() is L4's and raises")
def st1_strategy():
    same(("split-final", 1), strategy.DEFAULT, "the default")
    s = strategy.default()
    same(("split-final", 1), (s.name, s.version), "default()")
    same(SPLIT_FINAL_CAPS, s.caps, "split-final's caps")
    need("AUTO_MERGE" not in s.caps and "auto_merge" not in s.caps, "AUTO_MERGE is fleet.conf's (D3), not a param")
    same(("frame", "plan", "signoff", "build", "pr", "ci", "inspect", "verify", "fix", "final-inspect", "gate",
          "merge-card", "auto-merge"), s.stages, "split-final's stages")
    for key, st in strategy.STRATEGIES.items():
        same(key, (st.name, st.version), "STRATEGIES key")
        try:
            st.next({})
        except NotImplementedError:
            pass
        else:
            raise Fail("%s v%d: next() acts in L0" % key)


# ==== package purity (E1c) ====

# What contract/* may import: data and pure functions only (sign-off C4c).
# No I/O module (os, subprocess, sqlite3, socket, …) and nothing of the floor's.
CONTRACT_IMPORTS = {"__future__", "dataclasses", "typing", "re", "enum", "collections", "functools", "json"}


def contract_imports(d=None):
    d = d or os.path.join(FLOOR, "contract")
    bad = []
    for f in sorted(os.listdir(d)):
        if not f.endswith(".py"):
            continue
        tree = ast.parse(open(os.path.join(d, f), encoding="utf-8").read(), f)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                mods = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                if node.level:          # within the package (from . import roles)
                    continue
                mods = [node.module or ""]
            elif isinstance(node, ast.Call) and getattr(node.func, "id", "") in ("__import__", "exec", "eval",
                                                                                  "open"):
                bad.append("%s: %s()" % (f, node.func.id))
                continue
            else:
                continue
            for m in mods:
                if m.split(".")[0] not in CONTRACT_IMPORTS:
                    bad.append("%s: %s" % (f, m))
    return bad


@check("E1c", "contract/* imports only the allowlisted standard modules, and opens nothing")
def e1c_purity():
    bad = contract_imports()
    need(not bad, "not allowed in the contract package: %s" % bad)
    # The floor's text guards (cli-host's verb roster, box-entry's exec rule,
    # builder-flow's FLOOR_PY, cli.sh's VERSION rule, ci.yml's py_compile)
    # read floor/*.py and floor/*/*.py: a package one level deeper would
    # escape every one of them.
    deep = [os.path.relpath(dp, FLOOR) for dp, _dn, fn in os.walk(FLOOR)
            if os.path.relpath(dp, FLOOR).count(os.sep) >= 1 and any(f.endswith(".py") for f in fn)]
    need(not deep, "a floor package deeper than floor/<pkg>/ escapes the text guards: %s" % deep)


# ==== main ====

def main(argv):
    want = set(argv[1:])
    unknown = want - {c[0] for c in CHECKS}
    if unknown:
        print("contract: no such check: %s" % " ".join(sorted(unknown)), file=sys.stderr)
        return 2
    t0 = time.time()
    failures = 0
    for cid, doc, fn in CHECKS:
        if want and cid not in want:
            continue
        try:
            fn()
        except Fail as e:
            failures += 1
            print("FAIL %s: %s: %s" % (cid, doc, e))
            continue
        except Exception as e:                              # noqa: BLE001
            failures += 1
            print("FAIL %s: %s: %s: %s" % (cid, doc, type(e).__name__, e))
            continue
        print("ok %s: %s" % (cid, doc))
    rss = max(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)
    shutil.rmtree(TMP, ignore_errors=True)
    print("contract: %d failed; %.2f s, peak %d KiB" % (failures, time.time() - t0, rss))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
