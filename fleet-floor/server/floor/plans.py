"""The planner's records in the host store, and the engine's half of the
planner service (#1042).

THE RECORDS. The planner keeps no repository (the operator's ruling, #1042):
its plans, the digest, its proposals, the decisions it records, the operator's
requests to it and the per-class autonomy all live in the planner chair
fleet's store (`<fleets>/planner/store/fleet.sqlite`, store.py schema v3). The
event log is the truth; the tables (plans, plan_items, proposals, decisions,
planner_requests, planner_autonomy) are its projections, each row written in
the same transaction as the event that changes it, and this module is their
only writer:

    planner-outcome   the engine's answer to one of the service's messages
                      (box: the service's stream, msg_id: the message's)
    planner-approve   an operator approved P-<n>  (box: operator:<login>)
    planner-dismiss   an operator dismissed P-<n> (box: operator:<login>)
    planner-applied   the engine applied P-<n> as the App   (box: engine)
    planner-failed    applying P-<n> failed, and why       (box: engine)
    planner-request   an operator's request to the planner (box: operator:<login>)
    planner-autonomy  an operator set a class's level      (box: operator:<login>)

THE SERVICE. The planner runs as a role service (shared/docs/role-services.md,
shared/lib/host/plannersvc.sh): its MCP server (shared/bin/crew-mcp-planner.py)
writes one bus message per accepted call, and the bus takes these types from
the planner's SERVICE stream only (bus.py `via`):

    planner-plan      the daily plan, or the weekly one (the digest)
    planner-act       one action of a class: priority (a p0-p3 label move),
                      comment (on an issue), block (a `Blocked by` comment)
    planner-route     its answer to a cross-repo escalation
    planner-decision  a decision record (an act on nothing: "left as is, because")
    planner-answer    its answer to an operator's request

The engine (`handle`, on the floor's one worker) trusts none of the server's
checks: every ref, repository, period, request and escalation must be in the
host's own copy of THE WAKE the message names (service/staged.d/<wake>.json),
and every repository a project fleet's, read now. Then:

  - a plan is stored (a new version supersedes that period's last), with the
    engine's own spend reading beside a weekly one (never the model's
    numbers), and its plan:<date> or digest:<week> item marked handed;
  - an act is ALWAYS a proposal row (P-<n>), recording its class. Its
    class's level (planner_autonomy, read now; unreadable is `propose`,
    every class's default) decides: `propose` makes it a Needs-you card and
    nothing more; `direct` applies it at once as the App;
  - a route is a proposal of the class `escalation`, which is always a
    card: filing cross-repo children waits for the maintainer (#986), so
    approving one only comments the planner's routing on the escalation,
    as the App. Its escalation is marked handed;
  - a decision is stored (one naming a staged escalation answers it, "left
    as is", marked handed, and is shown with its why in `crew planner` and
    Needs you for LEFT_SHOWN_S: left_as_is); an answer closes its request,
    marked handed.

The same change is proposed once (store_proposal): while one waits, is
being applied or failed, and once applied it is `duplicate` (a route's
escalation still marked handed): a route of an escalation to the same owner
while the escalation's item key is the one that route answered; a priority
within DUP_APPLIED_S while its issue still holds it (one an operator moved
back by hand is a card again, _undone); any other act within DUP_APPLIED_S.
An escalation's item key moves only with what a person says, never with the
App's own routing comment, and with a comment at most once in
ESC_COOLDOWN_S (_esc_key); its comments are read only when it moved
(_esc_cache).

APPROVE (Needs you: queue.approve, `crew queue approve planner P-<n>`) moves a
proposed or failed proposal to approved, as one event, then applies what was
WRITTEN (change_json), never what the planner thinks later, as the App, and
records applied or failed. The target is read again first: a closed issue,
or a repository no project fleet owns now, fails, and goes back to the
operator; it is never re-planned silently. Every App write is exactly once:
a comment carries `<!-- crew-planner <store> P-<n> -->` (the store's own
identity, store_ident) and is looked for, among the App's own comments since
the proposal was made, before it is posted; a label move is a no-op once it
holds. One apply runs at a time (the store's apply lock). A proposal left
`approved` by a floor that stopped mid-apply is applied again when the floor
starts (recover); one left by a CLI that stopped is a card again after
STUCK_S, while no apply holds the lock, and approve or dismiss of it takes
the lock first (one held says so, and nothing changes). DISMISS (queue.reject) moves it to dismissed, with the operator's
reason. The next wake is staged
the recent outcomes, so the planner sees what became of what it proposed.

What the planner wrote is data: Needs you carries it with `untrusted: true`,
and the App posts it as a fenced block longer than any run of backticks in
it, so nothing in it renders.

Stdlib only, like the rest of the floor. Run as a script for the host's half
(shared/lib/host/plannersvc.sh) and the CLI (`crew planner request`,
`crew planner autonomy`):

  plans.py items    --store P [--repo R=FLEET]... [--cross-label L] [--plan-hour H] [--now EPOCH]
  plans.py stage    --store P --wake W [--repo R=FLEET]... [--now EPOCH]  < items
  plans.py request  --store P --by LOGIN --text TEXT
  plans.py autonomy --store P [--set CLASS=LEVEL --by LOGIN] [--json]
  plans.py show     --store P
"""

import calendar
import fcntl
import hashlib
import json
import os
import re
import secrets
import sys
import tempfile
import time
import unicodedata
import urllib.parse

if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from floor import store as fleet_store                      # noqa: E402

# The action classes, each `propose` or `direct` (planner_autonomy), every one
# `propose` until an operator says otherwise (#1042, ruling 4).
CLASSES = ("priority", "comment", "block")
# What text_problem refuses and printable() escapes, what a terminal or a page does not show as it is: every control character
# (Unicode category Cc: C0, DEL, C1) and every format character (Cf: the bidi
# marks, embeddings, overrides and isolates, the zero-width characters, U+FEFF,
# the soft hyphen, the tags), and the line and paragraph separators.
UNSHOWN_CATEGORIES = ("Cc", "Cf")
UNSHOWN = "\u2028\u2029"


def unshown(c):
    """C is a character the text rule refuses and printable() escapes."""
    return c in UNSHOWN or unicodedata.category(c) in UNSHOWN_CATEGORIES


LEVELS = ("propose", "direct")
# A route is always a Needs-you card: the cross-repo filing waits for the
# maintainer (#986). It is a proposal of this class, never a level.
ESCALATION = "escalation"
PROPOSAL_CLASSES = CLASSES + (ESCALATION,)
PRIORITIES = ("p0", "p1", "p2", "p3")
STATUSES = ("active", "blocked", "done", "parked")
PLAN_KINDS = ("daily", "weekly")

T_PLAN, T_ACT, T_ROUTE, T_DECISION, T_ANSWER = (
    "planner-plan", "planner-act", "planner-route", "planner-decision", "planner-answer")
TYPES = {T_PLAN: ("wake", "kind", "period", "summary", "body"),
         T_ACT: ("wake", "class", "change", "summary", "why"),
         T_ROUTE: ("wake", "escalation", "owner", "summary", "why"),
         T_DECISION: ("wake", "question", "options", "choice", "why"),
         T_ANSWER: ("wake", "request", "body")}
ROLES = ("planner",)
OUTCOME = "planner-outcome"
ROLE = "planner"
PLANNER_FLEET = "planner"

REPO_RE = re.compile(r"\A[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]{1,100}\Z")
REF_RE = re.compile(r"\A([A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]{1,100})#([1-9][0-9]{0,9})\Z")
KEY_RE = re.compile(r"\A[a-z0-9][a-z0-9-]{0,39}\Z")
WAKE_RE = re.compile(r"\A[0-9]{8}T[0-9]{6}Z-[0-9]{1,12}\Z")
DATE_RE = re.compile(r"\A[0-9]{4}-[0-9]{2}-[0-9]{2}\Z")
WEEK_RE = re.compile(r"\A[0-9]{4}-W[0-9]{2}\Z")
PID_RE = re.compile(r"\AP-([1-9][0-9]{0,9})\Z")
# The server's message id: its time to the microsecond first (crew-mcp-planner.py _post).
ORDER_RE = re.compile(r"\A([0-9]{8}T[0-9]{6}\.[0-9]{6})\.")
ACTION_LINE_RE = re.compile(r"^\s*crew-action\s*:", re.I | re.M)
MARKER_RE = re.compile(r"<!--\s*crew-", re.I)
FUTURE_S = 600
RECOVER_S = 86400
MAX_PAGES = 10
# An `approved` proposal whose apply has not finished this long after its
# approve is stuck (the process applying it died): a card again, and approve
# or reject act on it. No apply takes this long (each GitHub call is bounded).
STUCK_S = 900
# An act applied this recently is a duplicate when proposed again; a priority
# only while its issue still holds it (an operator who moved it back by hand
# sees the planner disagree). A route of an escalation to the same owner is
# one while the escalation's item key is the applied route's: a person who
# spoke since (a new key) gets a card again.
DUP_APPLIED_S = 7 * 86400
# An escalation left as is (a decision naming it) is shown this long: in
# `crew planner` and in the floor's Needs you, with the planner's why.
LEFT_SHOWN_S = 7 * 86400
# An escalation's key moves with a comment at most once in this long (the
# newest comment then): a run of comments buys one wake, not one each. An
# edit of its title or body moves it at once.
ESC_COOLDOWN_S = 3600
# The App's own comments are looked for since the proposal was made, less this.
SINCE_SLACK_S = 600
# A cross-repo label's open issues, at most this many pages of 100.
ESC_LIST_PAGES = 3

# Bounds, the MCP server's too (a test holds them in agreement).
SUMMARY_MAX = 300
WHY_MAX = 300
PLAN_BODY_MAX = 12000
COMMENT_MAX = 4000
ANSWER_MAX = 6000
TITLE_MAX = 200
READ_MAX = 10
READ_ITEM_MAX = 200
PLAN_ITEMS_MAX = 40
ITEM_REFS_MAX = 20
OPTIONS_MIN, OPTIONS_MAX = 2, 4
OPTION_MAX = 200
REQUEST_MAX = 2000
REASON_MAX = 500

# What the host stages (plans.py stage): its caps.
STAGE_MAX_BYTES = 512 * 1024
STAGE_ISSUES = 150
STAGE_ACTIVITY = 40
STAGE_RELEASES = 10
STAGE_PROPOSALS = 30
STAGE_DECISIONS = 20
ESCALATION_BODY = 4000
ESCALATION_COMMENTS = 10
COMMENT_CUT = 500


class Refused(Exception):
    """The engine will not act; the reason is the answer. KIND is the outcome."""

    def __init__(self, reason, kind="refused"):
        Exception.__init__(self, reason)
        self.kind = kind


class Retry(Refused):
    """GitHub did not answer (no status, 5xx, a rate limit)."""

    def __init__(self, reason):
        Refused.__init__(self, reason, "retry")


def _res(outcome, reason, **kw):
    out = {"outcome": outcome, "reason": reason, "spends": "none"}
    out.update(kw)
    return out


def now_iso(now=None):
    return fleet_store.now_iso(now)


# --------------------------------------------------------------------------
# where
# --------------------------------------------------------------------------

def store_path():
    """The planner chair fleet's store: CREW_FLOOR_STORE when a suite names
    one, else `<planner fleet>/store/fleet.sqlite`, or None when the host
    has no planner fleet."""
    explicit = os.environ.get("CREW_FLOOR_STORE")
    if explicit:
        return explicit
    from floor.fleets import list_fleets
    for fid, d in list_fleets():
        if fid == PLANNER_FLEET:
            return os.path.join(d, "store", "fleet.sqlite")
    return None


def _connect(path=None):
    path = path or store_path()
    if not path:
        raise Refused("no planner on this host (crew planner init)", "error")
    return fleet_store.connect(path)


def _txn(conn, fn):
    """FN(conn) inside BEGIN IMMEDIATE: whole or not at all."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        out = fn(conn)
        conn.execute("COMMIT")
        return out
    except Exception:
        conn.execute("ROLLBACK")
        raise


def _event(conn, kind, box, msg_id, verdict, reason=None, payload=None, mtype=None):
    """One event row; False when (kind, box, msg_id) was already there."""
    cur = conn.execute("INSERT OR IGNORE INTO events(at, kind, box, roles, msg_id, type, verdict, reason, payload)"
                       " VALUES(?, ?, ?, NULL, ?, ?, ?, ?, ?)",
                       (now_iso(), kind, box, msg_id, mtype, verdict, reason,
                        None if payload is None else json.dumps(payload, sort_keys=True)))
    return cur.rowcount == 1


def _operator(actor):
    a = " ".join(str(actor or "").split())[:64]
    return "operator:%s" % (a or "-")


def _epoch(iso):
    """An ISO time the store wrote, as an epoch; 0 when it does not read."""
    try:
        return calendar.timegm(time.strptime(str(iso or ""), "%Y-%m-%dT%H:%M:%SZ"))
    except ValueError:
        return 0


def store_ident(conn):
    """This store's own identity (meta planner_ident, made once): part of the
    App's marker, so a P-<n> of a store made again never finds the comment
    an earlier store's P-<n> left."""
    row = conn.execute("SELECT value FROM meta WHERE key='planner_ident'").fetchone()
    if row and row[0]:
        return row[0]
    conn.execute("INSERT OR IGNORE INTO meta(key, value) VALUES('planner_ident', ?)", (secrets.token_hex(6),))
    return conn.execute("SELECT value FROM meta WHERE key='planner_ident'").fetchone()[0]


def marker(pid, ident=""):
    """The App's marker on its comment for P-<pid> of the store IDENT."""
    return "<!-- crew-planner %sP-%d -->" % (ident + " " if ident else "", pid)


# --------------------------------------------------------------------------
# text, as the MCP server checks it
# --------------------------------------------------------------------------

def text_problem(s, what, limit, one_line=False):
    """Why S may not be stored or posted (None: it may). crew-mcp-planner.py's
    own rule, so the two never disagree."""
    if not isinstance(s, str) or not s.strip():
        return "%s must say it, in plain text" % what
    if len(s) > limit:
        return "%s is %d characters; at most %d" % (what, len(s), limit)
    if one_line and "\n" in s.strip():
        return "%s is one line" % what
    if ACTION_LINE_RE.search(s):
        return "%s may not carry a `crew-action:` line" % what
    if MARKER_RE.search(s):
        return "%s may not carry a `<!-- crew-` marker: those are the engine's" % what
    if any(ord(c) < 32 and c not in "\n\t" for c in s) or "\x7f" in s:
        return "%s may not carry control characters" % what
    # C1 (a terminal may read U+009B as CSI), the line separators, and every
    # format character: the bidi marks, overrides and isolates (a line that
    # reads other than it is), the zero-width ones (P-\u200b1 shown as P-1).
    if any(c not in "\n\t" and unshown(c) for c in s):
        return "%s may not carry control characters or invisible format characters" % what
    if any(0xD800 <= ord(c) <= 0xDFFF for c in s):
        return "%s may not carry a lone surrogate" % what
    return None


def printable(s, limit=None):
    """S as one line a terminal shows as it is: whitespace runs as one space,
    and every character the text rule refuses (unshown: control and format
    characters) written as an escape (\\u009b), never sent raw. For what
    the planner wrote and the CLI prints, rows stored before text_problem
    refused them included."""
    s = " ".join(str(s or "").split())
    s = "".join(("\\u%04x" if ord(c) < 0x10000 else "\\U%08x") % ord(c) if unshown(c) else c for c in s)
    return s[:limit] if limit else s


def _text(msg, field, what, limit, one_line=False):
    why = text_problem(msg.get(field), what, limit, one_line)
    if why:
        raise Refused(why, "invalid")
    return msg[field].strip()


def fence(text):
    """TEXT as a fenced code block longer than any run of backticks in it."""
    run = max([len(m) for m in re.findall(r"`+", text)] or [0])
    f = "`" * max(3, run + 1)
    return "%stext\n%s\n%s" % (f, text, f)


# --------------------------------------------------------------------------
# autonomy
# --------------------------------------------------------------------------

def autonomy(conn=None, path=None):
    """{class: level} for every class: `propose` unless set `direct`. A store
    that cannot be read reads as `propose` for every class."""
    out = {c: "propose" for c in CLASSES}
    own = conn is None
    try:
        if own:
            conn = _connect(path)
        for r in conn.execute("SELECT class, level FROM planner_autonomy"):
            if r["class"] in out and r["level"] in LEVELS:
                out[r["class"]] = r["level"]
    except (Exception, SystemExit):                         # noqa: BLE001 — unreadable: propose
        return {c: "propose" for c in CLASSES}
    finally:
        if own and conn is not None:
            conn.close()
    return out


def set_autonomy(cls, level, actor, path=None):
    """(status, body): CLASS's level set, as an event and its projection."""
    if cls not in CLASSES:
        return 400, {"ok": False, "error": "a class is one of %s (an escalation is always a card: it waits for "
                                           "the maintainer, #986)" % ", ".join(CLASSES)}
    if level not in LEVELS:
        return 400, {"ok": False, "error": "a level is propose or direct"}
    conn = _connect(path)
    try:
        def put(c):
            n = c.execute("SELECT COUNT(*) FROM events WHERE kind='planner-autonomy'").fetchone()[0]
            _event(c, "planner-autonomy", _operator(actor), "%s:%d" % (cls, n + 1), level,
                   payload={"class": cls, "level": level})
            c.execute("INSERT OR REPLACE INTO planner_autonomy(class, level, set_by, set_at) VALUES(?,?,?,?)",
                      (cls, level, actor or "-", now_iso()))
        _txn(conn, put)
    finally:
        conn.close()
    return 200, {"ok": True, "class": cls, "level": level}


# --------------------------------------------------------------------------
# requests to the planner (crew planner request, POST /api/planner/request)
# --------------------------------------------------------------------------

def request(text, actor, path=None):
    """(status, body): the operator's request stored, open, as an event and
    its row. The planner is staged it on its next wake."""
    t = str(text or "").replace("\r", "").strip()
    if not t:
        return 400, {"ok": False, "error": "a request says what to look at"}
    if len(t) > REQUEST_MAX:
        return 400, {"ok": False, "error": "a request is at most %d characters" % REQUEST_MAX}
    if any(ord(c) < 32 and c not in "\n\t" for c in t) or "\x7f" in t:
        return 400, {"ok": False, "error": "a request may not carry control characters"}
    try:
        conn = _connect(path)
    except Refused as e:
        return 404, {"ok": False, "error": str(e)}
    try:
        def put(c):
            cur = c.execute("INSERT INTO planner_requests(at, by, text, state) VALUES(?,?,?, 'open')",
                            (now_iso(), actor or "-", t))
            rid = cur.lastrowid
            _event(c, "planner-request", _operator(actor), "R-%d" % rid, "open", payload={"id": rid, "text": t})
            return rid
        rid = _txn(conn, put)
    finally:
        conn.close()
    return 200, {"ok": True, "id": rid, "ref": "R-%d" % rid}


# --------------------------------------------------------------------------
# the host's facts: what a wake was handed
# --------------------------------------------------------------------------

def staged(wake, sdir=None):
    """The host's copy of what it staged for WAKE (service/staged.d/), as
    facts: {"plans": {daily: set of dates, weekly: set of weeks}, "items":
    {key}, "escalations": {ref: key}, "requests": {id: key}, "repos":
    {repo: fleet}, "issues": set of refs}. Refused when there is none."""
    if not isinstance(wake, str) or not WAKE_RE.match(wake):
        raise Refused("the message names no wake the host staged", "invalid")
    path = os.path.join(_sdir(sdir), "staged.d", wake + ".json")
    try:
        with open(path, encoding="utf-8") as f:
            js = json.load(f)
    except (OSError, ValueError):
        raise Refused("the host has no record of what it staged for that wake: never staged, or past the "
                      "wakes it keeps", "invalid")
    if not isinstance(js, dict):
        raise Refused("the host's record of the staging is not an object", "invalid")
    return facts(js)


def _sdir(sdir=None):
    if sdir is None:
        from floor import services
        sdir = os.path.dirname(services.staged_path(ROLE))
    return sdir


def newer_period(kind, period, sdir=None):
    """A period of KIND newer than PERIOD that a kept staging owes, or None: a
    plan for a period the host has moved past is not stored over the one it
    owes now."""
    key = {"daily": "plan", "weekly": "digest"}[kind]
    best = None
    try:
        names = os.listdir(os.path.join(_sdir(sdir), "staged.d"))
    except OSError:
        return None
    for name in names:
        if not name.endswith(".json"):
            continue
        try:
            with open(os.path.join(_sdir(sdir), "staged.d", name), encoding="utf-8") as f:
                js = json.load(f)
        except (OSError, ValueError):
            continue
        for it in (js.get("items") or []) if isinstance(js, dict) else []:
            p = it.get("period") if isinstance(it, dict) and it.get("kind") == key else None
            if isinstance(p, str) and p > period and (best is None or p > best):
                best = p
    return best


def facts(js):
    """The checkable facts of a staging (staged)."""
    out = {"plans": {"daily": set(), "weekly": set()}, "items": set(), "escalations": {}, "requests": {},
           "repos": {}, "issues": set()}
    for it in js.get("items") or []:
        if not isinstance(it, dict) or not isinstance(it.get("key"), str):
            continue
        k, kind = it["key"], it.get("kind")
        out["items"].add(k)
        if kind == "plan" and isinstance(it.get("period"), str):
            out["plans"]["daily"].add(it["period"])
        elif kind == "digest" and isinstance(it.get("period"), str):
            out["plans"]["weekly"].add(it["period"])
        elif kind == "escalation" and isinstance(it.get("ref"), str) and REF_RE.match(it["ref"]):
            out["escalations"][it["ref"]] = k
            out["issues"].add(it["ref"])
        elif kind == "request" and isinstance(it.get("id"), int):
            out["requests"][it["id"]] = k
    for r in js.get("repos") or []:
        if not isinstance(r, dict) or not isinstance(r.get("repo"), str) or not REPO_RE.match(r["repo"]):
            continue
        out["repos"][r["repo"]] = r.get("fleet") if isinstance(r.get("fleet"), str) else ""
        for i in r.get("issues") or []:
            n = i.get("n") if isinstance(i, dict) else None
            if isinstance(n, int) and not isinstance(n, bool) and n > 0:
                out["issues"].add("%s#%d" % (r["repo"], n))
    return out


def project_repos():
    """{repo: fleet id} of every project fleet (the chairs excluded), read now."""
    from floor import fleetrepo
    from floor.fleets import list_fleets
    out = {}
    for fid, d in list_fleets():
        if fid in ("planner", "sentinel", "mechanic"):
            continue
        r = fleetrepo.of(d)
        if r:
            out.setdefault(r, fid)
    return out


# --------------------------------------------------------------------------
# reading a message again
# --------------------------------------------------------------------------

def _ref(v, stage, what):
    if not isinstance(v, str) or not REF_RE.match(v):
        raise Refused("%s must be an issue, owner/repo#n" % what, "invalid")
    if v not in stage["issues"]:
        raise Refused("%s %s is not an issue the host staged for that wake" % (what, v), "invalid")
    return v


def _repo(v, stage, repos, what):
    if not isinstance(v, str) or not REPO_RE.match(v):
        raise Refused("%s must be owner/repo" % what, "invalid")
    if v not in stage["repos"]:
        raise Refused("%s %s is not a repository the host staged" % (what, v), "invalid")
    if v not in repos:
        raise Refused("%s %s is no project fleet's repository now" % (what, v), "invalid")
    return v


def _read(msg):
    rd = msg.get("read", [])
    if not isinstance(rd, list) or len(rd) > READ_MAX:
        raise Refused("read lists at most %d things you read" % READ_MAX, "invalid")
    out = []
    for x in rd:
        why = text_problem(x, "a read entry", READ_ITEM_MAX, one_line=True)
        if why:
            raise Refused(why, "invalid")
        out.append(x.strip())
    return out


def _fields(msg, allowed):
    extra = sorted(set(msg) - set(allowed) - {"type", "id", "posted_at", "wake"} - set(_sender_fields()))
    if extra:
        raise Refused("unexpected field(s): %s" % ", ".join(extra), "invalid")


def _sender_fields():
    from floor import bus
    return bus.SENDER_FIELDS


def parse(mtype, msg, stage, repos):
    """The ask, read again against the host's own facts, or Refused(invalid)."""
    if mtype == T_PLAN:
        _fields(msg, ("kind", "period", "summary", "body", "items"))
        kind = msg.get("kind")
        if kind not in PLAN_KINDS:
            raise Refused("a plan's kind is daily or weekly", "invalid")
        period = msg.get("period")
        if not isinstance(period, str) or period not in stage["plans"][kind]:
            raise Refused("the host staged no %s plan for %r in that wake" % (kind, period), "invalid")
        items = msg.get("items", [])
        if not isinstance(items, list) or len(items) > PLAN_ITEMS_MAX:
            raise Refused("a plan has at most %d items" % PLAN_ITEMS_MAX, "invalid")
        seen, out = set(), []
        for i, it in enumerate(items):
            if not isinstance(it, dict):
                raise Refused("item %d is not an object" % i, "invalid")
            extra = sorted(set(it) - {"key", "title", "repos", "refs", "status", "blocked_by", "order"})
            if extra:
                raise Refused("item %d: unexpected field(s): %s" % (i, ", ".join(extra)), "invalid")
            key = it.get("key")
            if not isinstance(key, str) or not KEY_RE.match(key) or key in seen:
                raise Refused("item %d's key is a short distinct slug (a-z, 0-9, -)" % i, "invalid")
            seen.add(key)
            why = text_problem(it.get("title"), "item %s's title" % key, TITLE_MAX, one_line=True)
            if why:
                raise Refused(why, "invalid")
            rs = it.get("repos", [])
            if not isinstance(rs, list) or len(rs) > ITEM_REFS_MAX:
                raise Refused("item %s's repos is a list" % key, "invalid")
            rs = [_repo(r, stage, repos, "item %s's repo" % key) for r in rs]
            refs = it.get("refs", [])
            if not isinstance(refs, list) or len(refs) > ITEM_REFS_MAX:
                raise Refused("item %s's refs is a list of at most %d" % (key, ITEM_REFS_MAX), "invalid")
            refs = [_ref(r, stage, "item %s's ref" % key) for r in refs]
            status = it.get("status", "active")
            if status not in STATUSES:
                raise Refused("item %s's status is one of %s" % (key, ", ".join(STATUSES)), "invalid")
            bb = it.get("blocked_by", [])
            if not isinstance(bb, list) or len(bb) > ITEM_REFS_MAX or \
                    not all(isinstance(b, str) and (KEY_RE.match(b) or REF_RE.match(b)) for b in bb):
                raise Refused("item %s's blocked_by lists item keys or owner/repo#n" % key, "invalid")
            order = it.get("order", i)
            if not isinstance(order, int) or isinstance(order, bool) or not 0 <= order <= 999:
                raise Refused("item %s's order is 0-999" % key, "invalid")
            out.append({"key": key, "title": it["title"].strip(), "repos": rs, "refs": refs, "status": status,
                        "blocked_by": bb, "order": order,
                        "fleets": sorted({repos.get(r, "") for r in rs} - {""})})
        return {"kind": kind, "period": period, "summary": _text(msg, "summary", "the summary", SUMMARY_MAX, True),
                "body": _text(msg, "body", "the plan's body", PLAN_BODY_MAX), "items": out}
    if mtype == T_ACT:
        _fields(msg, ("class", "change", "summary", "why", "read"))
        cls = msg.get("class")
        if cls not in CLASSES:
            raise Refused("an act's class is one of %s" % ", ".join(CLASSES), "invalid")
        ch = msg.get("change")
        if not isinstance(ch, dict):
            raise Refused("an act's change is an object", "invalid")
        if cls == "priority":
            if set(ch) != {"issue", "priority"}:
                raise Refused("a priority change is {issue, priority}", "invalid")
            if ch["priority"] not in PRIORITIES:
                raise Refused("a priority is one of %s" % ", ".join(PRIORITIES), "invalid")
            change = {"issue": _ref(ch["issue"], stage, "the issue"), "priority": ch["priority"]}
        elif cls == "comment":
            if set(ch) != {"issue", "body"}:
                raise Refused("a comment is {issue, body}", "invalid")
            why = text_problem(ch["body"], "the comment", COMMENT_MAX)
            if why:
                raise Refused(why, "invalid")
            change = {"issue": _ref(ch["issue"], stage, "the issue"), "body": ch["body"].strip()}
        else:
            if set(ch) != {"issue", "blocked_by"}:
                raise Refused("a block is {issue, blocked_by}", "invalid")
            issue = _ref(ch["issue"], stage, "the issue")
            if not isinstance(ch["blocked_by"], str) or not REF_RE.match(ch["blocked_by"]):
                raise Refused("blocked_by is an issue, owner/repo#n", "invalid")
            if ch["blocked_by"] == issue:
                raise Refused("an issue never blocks itself", "invalid")
            change = {"issue": issue, "blocked_by": _ref(ch["blocked_by"], stage, "blocked_by")}
        _repo(REF_RE.match(change["issue"]).group(1), stage, repos, "the issue's repository")
        return {"class": cls, "change": change, "target": change["issue"],
                "summary": _text(msg, "summary", "the summary", SUMMARY_MAX, True),
                "why": _text(msg, "why", "why", WHY_MAX, True), "read": _read(msg)}
    if mtype == T_ROUTE:
        _fields(msg, ("escalation", "owner", "summary", "why", "read"))
        esc = msg.get("escalation")
        if not isinstance(esc, str) or esc not in stage["escalations"]:
            raise Refused("the escalation is one the host staged for that wake (owner/repo#n)", "invalid")
        _repo(REF_RE.match(esc).group(1), stage, repos, "the escalation's repository")
        owner = _repo(msg.get("owner"), stage, repos, "the owner")
        return {"class": ESCALATION, "change": {"escalation": esc, "owner": owner}, "target": esc,
                "key": stage["escalations"][esc],
                "summary": _text(msg, "summary", "the summary", SUMMARY_MAX, True),
                "why": _text(msg, "why", "why", WHY_MAX, True), "read": _read(msg)}
    if mtype == T_DECISION:
        _fields(msg, ("question", "options", "choice", "why", "refs", "escalation"))
        opts = msg.get("options")
        if not isinstance(opts, list) or not OPTIONS_MIN <= len(opts) <= OPTIONS_MAX:
            raise Refused("a decision weighs %d to %d options" % (OPTIONS_MIN, OPTIONS_MAX), "invalid")
        for o in opts:
            why = text_problem(o, "an option", OPTION_MAX, one_line=True)
            if why:
                raise Refused(why, "invalid")
        choice = msg.get("choice")
        if not isinstance(choice, str) or choice.strip() not in [o.strip() for o in opts]:
            raise Refused("the choice is one of the options, as written", "invalid")
        refs = msg.get("refs", [])
        if not isinstance(refs, list) or len(refs) > ITEM_REFS_MAX:
            raise Refused("refs is a list of at most %d issues" % ITEM_REFS_MAX, "invalid")
        # An escalation left as it is: the decision answers it (its item
        # marked handed), as a route would.
        esc = msg.get("escalation")
        if esc is not None and (not isinstance(esc, str) or esc not in stage["escalations"]):
            raise Refused("the escalation is one the host staged for that wake (owner/repo#n)", "invalid")
        refs = [_ref(r, stage, "a ref") for r in refs]
        if esc and esc not in refs:
            refs.append(esc)
        return {"question": _text(msg, "question", "the question", SUMMARY_MAX, True),
                "options": [o.strip() for o in opts], "choice": choice.strip(),
                "why": _text(msg, "why", "why", WHY_MAX, True), "refs": refs,
                "escalation": esc, "key": stage["escalations"][esc] if esc else None}
    if mtype == T_ANSWER:
        _fields(msg, ("request", "body"))
        rid = msg.get("request")
        if not isinstance(rid, int) or isinstance(rid, bool) or rid not in stage["requests"]:
            raise Refused("the request is one the host staged for that wake", "invalid")
        return {"request": rid, "key": stage["requests"][rid],
                "body": _text(msg, "body", "the answer", ANSWER_MAX)}
    raise Refused("%r is not a planner type" % (mtype,), "invalid")


# --------------------------------------------------------------------------
# the store's half: each accepted message, with its outcome, in one transaction
# --------------------------------------------------------------------------

def _reply(conn, box, msg_id, mtype, res):
    from floor import rerun
    text = rerun.reply_body(msg_id, res, {}, mtype, fields=("proposal",) if res.get("proposal") else ())
    conn.execute("INSERT OR IGNORE INTO bus_replies(box, name, body, created_at) VALUES(?,?,?,?)",
                 (box, msg_id + ".reply", text, now_iso()))


def _outcome(conn, box, msg_id, mtype, res, rec):
    """The outcome event and its reply; False when it was already recorded."""
    if not _event(conn, OUTCOME, box, msg_id, res["outcome"], res.get("reason"),
                  payload=dict(rec, spends="none"), mtype=mtype):
        return False
    _reply(conn, box, msg_id, mtype, res)
    return True


def _spend():
    """The engine's own reading of the week's spend, for a weekly plan: the
    totals and each fleet's, never the model's numbers. None when unread."""
    try:
        from floor import ask
        snap = fleet_store.spend(dict(ask.stores()))
        return {"7d": snap.get("total", {}).get("7d"),
                "by_fleet": {k: v.get("7d") for k, v in (snap.get("fleet") or {}).items()}}
    except (Exception, SystemExit):                          # noqa: BLE001
        return None


def store_plan(conn, box, msg_id, wake, ask, spend=None):
    """A plan's new version, superseding that period's last. Inside a txn."""
    pid = "%s:%s" % (ask["kind"], ask["period"])
    row = conn.execute("SELECT MAX(version) FROM plans WHERE id=?", (pid,)).fetchone()
    version = (row[0] or 0) + 1
    at = now_iso()
    conn.execute("UPDATE plans SET superseded_at=? WHERE id=? AND superseded_at IS NULL", (at, pid))
    conn.execute("INSERT INTO plans(id, version, kind, period, summary, body, spend_json, wake, msg_id, created_at)"
                 " VALUES(?,?,?,?,?,?,?,?,?,?)",
                 (pid, version, ask["kind"], ask["period"], ask["summary"], ask["body"],
                  None if spend is None else json.dumps(spend, sort_keys=True), wake, msg_id, at))
    for it in ask["items"]:
        conn.execute("INSERT INTO plan_items(plan_id, version, key, title, repos_json, fleets_json, refs_json, status,"
                     " blocked_by_json, ord) VALUES(?,?,?,?,?,?,?,?,?,?)",
                     (pid, version, it["key"], it["title"], json.dumps(it["repos"]), json.dumps(it["fleets"]),
                      json.dumps(it["refs"]), it["status"], json.dumps(it["blocked_by"]), it["order"]))
    return pid, version


def store_proposal(conn, box, msg_id, wake, ask, level, undone=False, dup_of=None, follow=None):
    """A proposal row: `proposed`. Returns (id, duplicate id or None). DUP_OF
    (_undone: the operator's standing no, or what was applied) is a
    duplicate as it is. Else the same change is a duplicate while one waits
    (proposed), is being applied (approved) or failed; and once applied or
    dismissed: a route of that escalation to that owner while the
    escalation's item key is the one that route answered (the App's own
    comment never moves it; a person's does, and the new route is a card
    again); any other once applied within DUP_APPLIED_S (so `direct` never
    posts one comment again and again), unless UNDONE (the target no longer
    holds what was applied: _undone).

    A route that duplicates a waiting one on ANOTHER item key is a person's
    follow-up: never absorbed unseen (_followup; FOLLOW, a list, gets
    (that row's id, held)). A card (proposed, failed) takes its summary and
    why (the newest), and the key is recorded on it (a planner-followup
    event); dismissing that card un-hands it (dismiss), so the escalation is
    staged again and the planner says what it makes of the follow-up: a
    route again is a card of its own. An APPROVED row is never rewritten:
    the App posts its words as the operator's, so they are what the
    operator approved; the key is held on it, and un-handed once its apply
    ends (_release)."""
    if dup_of:
        return None, dup_of
    change = json.dumps(ask["change"], sort_keys=True)
    if ask["class"] == ESCALATION:
        dup = conn.execute("SELECT id, state, item_key FROM proposals WHERE class=? AND change_json=? AND state IN"
                           " ('proposed','approved','failed') ORDER BY id DESC LIMIT 1",
                           (ask["class"], change)).fetchone()
        if dup and dup["item_key"] != ask.get("key"):
            held = _followup(conn, box, msg_id, dup, ask)
            if follow is not None:
                follow.append((dup["id"], held))
        if not dup:
            dup = conn.execute("SELECT id FROM proposals WHERE class=? AND change_json=? AND state IN ('applied',"
                               "'dismissed') AND item_key IS ? ORDER BY id DESC LIMIT 1",
                               (ask["class"], change, ask.get("key"))).fetchone()
    else:
        if undone:
            applied, args = "0", ()
        else:
            applied, args = "(state='applied' AND acted_at >= ?)", (now_iso(time.time() - DUP_APPLIED_S),)
        dup = conn.execute("SELECT id FROM proposals WHERE class=? AND change_json=? AND (state IN ('proposed',"
                           "'approved','failed') OR %s) ORDER BY id DESC LIMIT 1" % applied,
                           (ask["class"], change) + args).fetchone()
    if dup:
        return None, dup[0]
    cur = conn.execute("INSERT INTO proposals(class, change_json, target, summary, why, read_json, state, level,"
                       " proposed_by, proposed_at, wake, msg_id, item_key) VALUES(?,?,?,?,?,?, 'proposed', ?,?,?,?,?,?)",
                       (ask["class"], change, ask["target"], ask["summary"], ask["why"], json.dumps(ask["read"]),
                        level, box, now_iso(), wake, msg_id, ask.get("key")))
    return cur.lastrowid, None


def _followup(conn, box, msg_id, row, ask):
    """ROW, a waiting route, takes ASK's (the same route, on the escalation's
    newer item key), the key on record (planner-followup), for dismiss (or
    the end of its apply) to un-hand. A card (proposed, failed: the operator
    reads it before acting) takes its summary and why, the newest:
    `absorbed`. An approved row keeps its words, exactly what the operator
    approved: the key is `held`, and True returned. Inside a txn."""
    held = row["state"] == "approved"
    _event(conn, "planner-followup", box, "P-%d:%s" % (row["id"], msg_id), "held" if held else "absorbed",
           payload={"key": ask.get("key"), "from": row["item_key"]})
    if not held:
        conn.execute("UPDATE proposals SET summary=?, why=? WHERE id=? AND state IN ('proposed','failed')",
                     (ask["summary"], ask["why"], row["id"]))
    return held


def _held(conn, pid):
    """[(event seq, item key)]: the follow-ups held on P-PID while it was
    approved (_followup), each held event not released since (_release): a
    key held again after its release (a second apply of the same row) is
    held anew."""
    gone = set()
    for (pl,) in conn.execute("SELECT payload FROM events WHERE kind='planner-followup-released' AND msg_id LIKE ?",
                              ("P-%d:%%" % pid,)):
        try:
            seqs = json.loads(pl or "{}").get("held")
        except (ValueError, AttributeError):
            continue
        gone.update(x for x in (seqs if isinstance(seqs, list) else []) if isinstance(x, int))
    out = []
    for seq, pl in conn.execute("SELECT seq, payload FROM events WHERE kind='planner-followup' AND verdict='held'"
                                " AND msg_id LIKE ? ORDER BY seq", ("P-%d:%%" % pid,)):
        try:
            k = json.loads(pl or "{}").get("key")
        except (ValueError, AttributeError):
            continue
        if isinstance(k, str) and seq not in gone:
            out.append((seq, k))
    return out


def followups(conn, pid, held=False):
    """The item keys of the follow-ups P-PID took while it waited (_followup);
    HELD: only those held on it while approved, and not released since
    (_held)."""
    if held:
        rows = [k for _seq, k in _held(conn, pid)]
    else:
        rows = []
        for (pl,) in conn.execute("SELECT payload FROM events WHERE kind='planner-followup' AND msg_id LIKE ?"
                                  " ORDER BY seq", ("P-%d:%%" % pid,)):
            try:
                rows.append(json.loads(pl or "{}").get("key"))
            except ValueError:
                continue
    out = []
    for k in rows:
        if isinstance(k, str) and k not in out:
            out.append(k)
    return out


def _release(path, pid, unmark=None):
    """The follow-ups held on P-PID while it was approved (_held), once its
    apply has ended (applied, or failed back to a card): un-handed, so the
    escalation is staged again and the planner says what it makes of them
    (a route card of its own, or the failed card's newest words). Each held
    event is recorded released once the ledger has it, and only then, so a
    later end of an apply never un-hands it again, while one held anew (a
    retry of the same row) is. Best effort: never raises; what it could not
    release, recover() releases at the floor's next start."""
    try:
        conn = _connect(path)
        try:
            held = _held(conn, pid)
        finally:
            conn.close()
        if not held:
            return True
        keys = []
        for _seq, k in held:
            if k not in keys:
                keys.append(k)
        from floor import services
        if not (unmark or services.unmark_handed)(ROLE, keys):
            sys.stderr.write("planner: P-%d's held follow-ups could not be un-handed (%s): run `crew planner service"
                             " restart` to put them before the planner again\n" % (pid, " ".join(keys)))
            return False
        conn = _connect(path)
        try:
            _txn(conn, lambda c: _event(c, "planner-followup-released", "engine", "P-%d:%s" % (pid, secrets.token_hex(6)),
                                        "released", payload={"keys": keys, "held": [seq for seq, _k in held]}))
        finally:
            conn.close()
        return True
    except Exception as e:                                  # noqa: BLE001
        sys.stderr.write("planner: P-%d's held follow-ups were not un-handed (%s)\n" % (pid, type(e).__name__))
        return False


# Who may lift the operator's no (_said_since): a comment by the repo's
# owner, org members and collaborators (its author_association, as GitHub
# says it with the comment, at no extra read; a collaborator of any
# permission, triage included, is a person), or by the fleet's human
# (FLEET_HUMAN); never the App, a bot, or a fleet's own login (a member box,
# FLEET_BENCH, the FLEET_TRIAGE account), whatever GitHub calls them, nor
# anyone while who the fleets are is unread (fleet_logins). Only their word
# counts: a comment written after the dismissal, or one edited after it BY
# ITS AUTHOR (GraphQL lastEditedAt, editor == author). Hiding a comment, a
# reaction, or someone else's edit is never their word (a hide and another's
# edit move updated_at too). An issue's events carry no such word, and its
# author may rename, close and reopen it without any access: no event
# lifts it.
WRITERS = ("OWNER", "MEMBER", "COLLABORATOR")


def _fleet_dirs():
    """[fleet definition dir] for every fleet on this host (as ask.stores
    finds their stores)."""
    from floor.fleets import list_fleets
    from floor.roster import CONFIG_DIR
    return [d for _fid, d in list_fleets()] or ([CONFIG_DIR] if CONFIG_DIR else [])


LOGIN_RE = re.compile(r"\A[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})\Z")


def _conf_logins(*keys, strict=False):
    """The GitHub logins KEYS (fleet.conf: FLEET_BENCH, FLEET_TRIAGE,
    FLEET_HUMAN; space-separated) name in every fleet's fleet.conf, read and
    never run (ghread._conf_value), lowercased. STRICT: None when a
    fleet.conf that exists cannot be read (what it names is unknown);
    otherwise that fleet.conf adds none."""
    from floor import ghread
    out = set()
    for d in _fleet_dirs():
        if strict:
            try:
                with open(os.path.join(d, "fleet.conf"), encoding="utf-8") as f:
                    f.read()
            except FileNotFoundError:
                pass
            except (OSError, ValueError):
                return None
        for k in keys:
            try:
                v = ghread._conf_value(k, d)
            except Exception:                               # noqa: BLE001 — unread
                if strict:
                    return None
                continue
            out.update(x.lower() for x in v.split() if LOGIN_RE.match(x))
    return out


def fleet_logins():
    """The fleets' own GitHub logins: every box's .identity in every fleet
    store on this host (as diagnosis.box_logins reads the sentinel's), and
    the bench and triage accounts each fleet.conf declares (FLEET_BENCH,
    FLEET_TRIAGE: a box before its first duty run, or triage that is no
    box). Never FLEET_HUMAN: the maintainer is a person. None when a
    store or a fleet.conf that exists cannot be read: who the fleets are
    is then unknown, and the no stands (_undone), never a box's login
    taken for a person's."""
    from floor import ask
    out = _conf_logins("FLEET_BENCH", "FLEET_TRIAGE", strict=True)
    if out is None:
        return None
    for _fid, p in ask.stores():
        try:
            conn = fleet_store.connect(p, readonly=True)
        except (Exception, SystemExit):                     # noqa: BLE001 — unread: the no stands
            return None
        try:
            for (v,) in conn.execute("SELECT content FROM state_files WHERE name='.identity'"):
                v = (v or "").strip().splitlines()
                if v and LOGIN_RE.match(v[0].strip()):
                    out.add(v[0].strip().lower())
        except Exception:                                   # noqa: BLE001 — unread: the no stands
            return None
        finally:
            conn.close()
    return out


def fleet_humans():
    """The fleets' humans (FLEET_HUMAN of every fleet.conf), lowercased."""
    return _conf_logins("FLEET_HUMAN")


def _writer(c, app, fleet, humans):
    """C (an issue comment) is by someone who may lift the operator's no: a
    GitHub User, neither the App nor one of the fleets' own logins (FLEET:
    these never lift it, even as a MEMBER, even when also a fleet's human),
    who is a fleet's human (HUMANS) or the repo's owner, an org member or a
    collaborator (its author_association: WRITERS). Never a bot, nor a
    stranger, nor a contributor."""
    user = c.get("user")
    if not isinstance(user, dict) or user.get("type") != "User":
        return False
    login = (user.get("login") or "").lower()
    if not login or login == (app or "").lower() or login in fleet:
        return False
    return login in humans or c.get("author_association") in WRITERS


EDITS_Q = ("query($ids:[ID!]!){nodes(ids:$ids){... on IssueComment{id lastEditedAt"
           " author{login} editor{login}}}}")


def _edited_by_author(gh, token, cands, t0):
    """True when one of CANDS ([(node id, author login)]: comments written
    before T0 whose updated_at moved since) was last edited after T0 by its
    own author (GraphQL: lastEditedAt, editor); False when none was (a hide,
    or another's edit: lastEditedAt null, or before T0, or another editor);
    None when that cannot be told. At most MAX_PAGES reads of 100."""
    for i in range(0, len(cands), 100):
        part = dict(cands[i:i + 100])
        st, js = gh("POST", "/graphql", token, {"query": EDITS_Q, "variables": {"ids": list(part)}})
        if st != 200 or not isinstance(js, dict) or js.get("errors") or \
                not isinstance(js.get("data"), dict) or not isinstance(js["data"].get("nodes"), list):
            return None
        for nd in js["data"]["nodes"]:
            if not isinstance(nd, dict) or nd.get("id") not in part:
                continue
            who = part[nd["id"]]
            ed, au = nd.get("editor"), nd.get("author")
            if isinstance(ed, dict) and isinstance(au, dict) and \
                    (ed.get("login") or "").lower() == who == (au.get("login") or "").lower() and \
                    _epoch(nd.get("lastEditedAt") or "") > t0:
                return True
    return False


def _said_since(gh, repo, n, token, since, app, fleet, humans=()):
    """True when someone who may lift the operator's no (_writer) said more
    on REPO#N after SINCE (an ISO time): a comment written since, or one
    written before and edited since by its own author (_edited_by_author;
    never a hide, nor another's edit, which move updated_at too). False
    when none did; None when that cannot be told (unread, or more than
    MAX_PAGES of comments since): their no stands. Reads: the comments
    since SINCE, each with its author's association; and only when a
    writer's older comment changed since, one GraphQL read of its edit."""
    t0 = _epoch(since)
    if not t0:
        return None
    humans = {h.lower() for h in humans}
    cands = []
    q = "per_page=100&since=%s" % urllib.parse.quote(since, safe="")
    for page in range(1, MAX_PAGES + 1):
        st, js = gh("GET", "/repos/%s/issues/%s/comments?%s&page=%d" % (repo, n, q, page), token)
        if st != 200 or not isinstance(js, list):
            return None
        for c in js:
            if not isinstance(c, dict) or not _writer(c, app, fleet, humans):
                continue
            if _epoch(c.get("created_at") or "") > t0:
                return True
            if _epoch(c.get("updated_at") or "") > t0 and isinstance(c.get("node_id"), str) and c["node_id"]:
                cands.append((c["node_id"], c["user"]["login"].lower()))
        if len(js) < 100:
            return _edited_by_author(gh, token, cands, t0) if cands else False
    return None


def _undone(ask, path=None, gh=None, token_of=None, prefix=None, fleet=None, humans=None):
    """(undone, duplicate of) for ASK, an act on an issue, read now as the App.

    UNDONE: it sets a priority that was applied once (whenever: no window),
    on an issue that no longer holds it (an operator moved it back by hand):
    a card, never applied over them, whatever its class's level.

    DUPLICATE OF (a proposal id, or None): the operator's standing no, the
    same change they dismissed, until the repo's owner, an org member or a
    collaborator, or a fleet's human (HUMANS), comments on its issue after
    that dismissal, or edits their own comment since (_said_since: never the
    App, a bot or a fleet's own login, FLEET; never a stranger; never a hide,
    a reaction or another's edit; never an issue event, nor its updated_at
    alone, which the App and the fleets move all day): their word stands, at any
    age, until one who may overrule it has said more. Or a priority applied
    once that its issue still holds. Unread, or no token: a duplicate of the
    last such row, never a card per wake nor an apply over the operator.
    Lifted, it is at most a card again (accept: never direct over a no)."""
    if ask.get("class") not in CLASSES or not REF_RE.match(str((ask.get("change") or {}).get("issue") or "")):
        return False, None
    change = json.dumps(ask["change"], sort_keys=True)
    conn = _connect(path)
    try:
        app = conn.execute("SELECT id FROM proposals WHERE class=? AND change_json=? AND state='applied' ORDER BY id"
                           " DESC LIMIT 1", (ask["class"], change)).fetchone() if ask["class"] == "priority" else None
        no = conn.execute("SELECT id, acted_at FROM proposals WHERE class=? AND change_json=? AND state='dismissed'"
                          " ORDER BY acted_at DESC, id DESC LIMIT 1", (ask["class"], change)).fetchone()
    finally:
        conn.close()
    if not app and not no:
        return False, None
    unread = (False, (no or app)["id"])
    from floor import engine
    repo, n = REF_RE.match(ask["change"]["issue"]).groups()
    gh = gh or _gh
    try:
        tok = (token_of or engine.repo_token)(repo)
        if not tok:
            return unread
        st, js = gh("GET", "/repos/%s/issues/%s" % (repo, n), tok["token"])
    except Exception:                                       # noqa: BLE001 — unread: a duplicate
        return unread
    if st != 200 or not isinstance(js, dict):
        return unread
    undone = False
    if app:
        want = (prefix if prefix is not None else priority_prefix()) + ask["change"]["priority"]
        if want in _labels(js):
            return False, app["id"]
        undone = True
    if no:
        changed = js.get("updated_at")
        if not changed or _epoch(changed) <= _epoch(no["acted_at"]):
            return undone, no["id"]
        try:
            fl = fleet_logins() if fleet is None else fleet
            said = None if fl is None else \
                _said_since(gh, repo, n, tok["token"], no["acted_at"], tok.get("actor") or "", fl,
                            fleet_humans() if humans is None else humans)
        except Exception:                                   # noqa: BLE001 — unread: their no stands
            said = None
        if said is not True:
            return undone, no["id"]
    return undone, None


def accept(box, msg_id, mtype, wake, ask, path=None, mark=None, level=None, undone=False, dup_of=None, unmark=None):
    """The message's effect in the store, with its outcome, in ONE
    transaction. Returns (res, proposal id to apply now or None). Marks the
    staged item it answered handed once committed (the host's ledger).
    UNDONE, DUP_OF: _undone's word on the act (store_proposal).

    A follow-up (_followup) is marked handed after its commit, and a dismiss
    of its row (or the end of the apply it is held on) may land between the
    two: that one's un-hand then finds nothing, and the mark would lose the
    follow-up. So the row is read again after the mark, and a row dismissed
    (or, for a held one, no longer approved) meanwhile un-hands it here
    (UNMARK, services.unmark_handed): either that un-hand ran after the
    mark, or this one does."""
    # A weekly plan's spend reads every fleet's store: read before the write
    # lock is taken, never under it.
    spend = _spend() if mtype == T_PLAN and ask["kind"] == "weekly" else None
    conn = _connect(path)
    to_apply, key, follow = None, None, []
    try:
        def put(c):
            nonlocal to_apply, key
            del follow[:]
            if c.execute("SELECT 1 FROM events WHERE kind=? AND box=? AND msg_id=?", (OUTCOME, box, msg_id)).fetchone():
                return None
            rec = {"type": mtype}
            if mtype == T_PLAN:
                pid, version = store_plan(c, box, msg_id, wake, ask, spend)
                key = "%s:%s" % ("plan" if ask["kind"] == "daily" else "digest", ask["period"])
                res = _res("stored", "the %s plan %s is version %d" % (ask["kind"], ask["period"], version),
                           plan=pid, version=version)
                rec.update(plan=pid, version=version)
            elif mtype in (T_ACT, T_ROUTE):
                # An act the operator undid by hand, or one they dismissed
                # before (their no lifted by a writer's comment since: _undone), comes
                # back as a card, whatever its class's level: theirs is the
                # last word, never acted on over it.
                refused = ask["class"] != ESCALATION and c.execute(
                    "SELECT id FROM proposals WHERE class=? AND change_json=? AND state='dismissed' ORDER BY id DESC"
                    " LIMIT 1", (ask["class"], json.dumps(ask["change"], sort_keys=True))).fetchone()
                lv = "propose" if ask["class"] == ESCALATION or undone or refused else \
                    (level or autonomy(c)[ask["class"]])
                pid, dup = store_proposal(c, box, msg_id, wake, ask, lv, undone, dup_of, follow)
                if mtype == T_ROUTE:
                    key = ask["key"]
                st = c.execute("SELECT state FROM proposals WHERE id=?", (dup,)).fetchone() if dup else None
                if dup and st and st[0] == "dismissed":
                    res = _res("duplicate", "the operator dismissed P-%d, exactly this, and it has not changed since:"
                               " their no stands" % dup, proposal="P-%d" % dup)
                elif dup and follow and follow[0][1]:
                    res = _res("duplicate", "P-%d already proposes exactly this, and the operator approved it as it"
                               " was: its words stay theirs; this follow-up is put before the planner again once its"
                               " apply ends" % dup, proposal="P-%d" % dup)
                elif dup:
                    res = _res("duplicate", "P-%d already proposes exactly this" % dup, proposal="P-%d" % dup)
                else:
                    if lv == "direct":
                        c.execute("UPDATE proposals SET state='approved', acted_by=?, acted_at=? WHERE id=?",
                                  ("autonomy:%s" % ask["class"], now_iso(), pid))
                        to_apply = pid
                        res = _res("accepted", "P-%d (%s) is applied directly: its class is direct"
                                   % (pid, ask["class"]), proposal="P-%d" % pid)
                    else:
                        res = _res("proposed", "P-%d (%s) waits for the operator in Needs you%s"
                                   % (pid, ask["class"], " (a card: the operator dismissed P-%d, exactly this, before;"
                                      " the repo's owner, an org member, a collaborator or the fleet's human has"
                                      " said more on its issue since)" % refused[0] if refused else ""),
                                   proposal="P-%d" % pid)
                rec.update({"class": ask["class"], "target": ask["target"], "level": lv,
                            "proposal": "P-%d" % (pid or dup)})
            elif mtype == T_DECISION:
                cur = c.execute("INSERT OR IGNORE INTO decisions(at, by, question, options_json, choice, why, refs_json,"
                                " wake, msg_id, escalation, item_key) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                                (now_iso(), box, ask["question"], json.dumps(ask["options"]), ask["choice"],
                                 ask["why"], json.dumps(ask["refs"]), wake, msg_id, ask.get("escalation"),
                                 ask.get("key")))
                key = ask.get("key")
                if ask.get("escalation"):
                    # Left as is: never silent. Its why is in the outcome
                    # (the log), in `crew planner` and in Needs you
                    # (left_as_is) for LEFT_SHOWN_S.
                    res = _res("stored", "decision D-%d recorded: %s left as is, shown to the operator with its why: %s"
                               % (cur.lastrowid, ask["escalation"], ask["why"]), decision=cur.lastrowid)
                    rec.update(escalation=ask["escalation"], left_as_is=ask["why"], key=key)
                else:
                    res = _res("stored", "decision D-%d recorded" % cur.lastrowid, decision=cur.lastrowid)
            else:
                row = c.execute("SELECT state FROM planner_requests WHERE id=?", (ask["request"],)).fetchone()
                if row is None:
                    raise Refused("request R-%d is not in the store" % ask["request"], "invalid")
                key = ask["key"]
                if row["state"] != "open":
                    res = _res("stored", "R-%d was already %s; this answer is kept in the log only"
                               % (ask["request"], row["state"]))
                else:
                    c.execute("UPDATE planner_requests SET state='answered', answer=?, answered_at=?, answer_msg=?"
                              " WHERE id=?", (ask["body"], now_iso(), msg_id, ask["request"]))
                    res = _res("stored", "R-%d answered" % ask["request"])
                rec.update(request=ask["request"])
            _outcome(c, box, msg_id, mtype, res, rec)
            return res
        res = _txn(conn, put)
    finally:
        conn.close()
    if res is not None and key:
        try:
            from floor import services
            if not (mark or services.mark_handed)(ROLE, key):
                res["reason"] += "; its item could not be marked handed (the host stages it again)"
            elif follow:
                _recheck(path, follow[0], key, unmark)
        except Exception as e:                              # noqa: BLE001
            res["reason"] += "; its item could not be marked handed (%s; the host stages it again)" % type(e).__name__
    return res, to_apply


def _recheck(path, follow, key, unmark=None):
    """After a follow-up's mark (accept): its row (FOLLOW: (id, held)) read
    again; dismissed meanwhile, or (held) its apply ended meanwhile, KEY is
    un-handed, so the follow-up is staged again, never lost to the race."""
    pid, held = follow
    conn = _connect(path)
    try:
        row = conn.execute("SELECT state FROM proposals WHERE id=?", (pid,)).fetchone()
    finally:
        conn.close()
    st = row["state"] if row else "dismissed"
    if st == "dismissed" or (held and st != "approved"):
        from floor import services
        if not (unmark or services.unmark_handed)(ROLE, [key]):
            sys.stderr.write("planner: P-%d was %s while its follow-up %s was marked handed, and the ledger could not"
                             " be told: run `crew planner service restart`\n" % (pid, st, key))


def refuse(box, msg_id, mtype, res, path=None):
    conn = _connect(path)
    try:
        _txn(conn, lambda c: _outcome(c, box, msg_id, mtype, res, {"type": mtype}))
    finally:
        conn.close()


def answered(box, msg_id, path=None):
    conn = _connect(path)
    try:
        return conn.execute("SELECT 1 FROM events WHERE kind=? AND box=? AND msg_id=?",
                            (OUTCOME, box, msg_id)).fetchone() is not None
    finally:
        conn.close()


# --------------------------------------------------------------------------
# applying a proposal, as the App
# --------------------------------------------------------------------------

def _gh(method, path, token, body=None):
    from floor import engine
    try:
        return engine._request(method, path, bearer=token, body=body)
    except engine.EngineError:
        return 0, None


def _transient(st, js=None):
    if st == 0 or st >= 500:
        return True
    msg = (js or {}).get("message") if isinstance(js, dict) else ""
    return st in (403, 429) and "rate limit" in (msg or "").lower()


def _check(st, what, ok, js=None):
    if st in ok:
        return
    if _transient(st, js):
        raise Retry("%s (%s): GitHub did not answer" % (what, st))
    raise Refused("%s (%s)" % (what, st))


def _is_app(item, app, app_id=None):
    """ITEM (a comment) is the engine's App's own: a Bot, by the App's login
    or made through the App (performed_via_github_app). Never a person's: a
    marker a human wrote does not count."""
    item = item if isinstance(item, dict) else {}
    user = item.get("user") or {}
    if not isinstance(user, dict) or user.get("type") != "Bot":
        return False
    if app and (user.get("login") or "").lower() == app.lower():
        return True
    via = item.get("performed_via_github_app")
    return bool(app_id) and isinstance(via, dict) and str(via.get("id") or "") == str(app_id)


def _app_id():
    """The configured App's id, or None."""
    try:
        from floor import engine
        return (engine.load() or {}).get("id")
    except Exception:                                       # noqa: BLE001
        return None


def _open_issue(gh, repo, n, token):
    st, js = gh("GET", "/repos/%s/issues/%d" % (repo, n), token)
    if st == 404:
        raise Refused("%s#%d is gone" % (repo, n))
    _check(st, "%s#%d could not be read" % (repo, n), (200,), js)
    if not isinstance(js, dict) or js.get("state") != "open":
        raise Refused("%s#%d is closed now" % (repo, n))
    return js


def _comment_once(gh, repo, n, token, app, app_id, mark, body, since=None):
    """Post BODY on REPO#N as the App unless its comment ending MARK is there
    (read since SINCE: the App never posted for a proposal before it was
    made). Past MAX_PAGES of comments it cannot tell, and posts nothing."""
    q = "per_page=100" + ("&since=%s" % urllib.parse.quote(since, safe="") if since else "")
    for page in range(1, MAX_PAGES + 1):
        st, js = gh("GET", "/repos/%s/issues/%d/comments?%s&page=%d" % (repo, n, q, page), token)
        _check(st, "%s#%d's comments could not be read" % (repo, n), (200,), js)
        if not isinstance(js, list):
            raise Retry("%s#%d's comments did not read as a list" % (repo, n))
        for c in js:
            if isinstance(c, dict) and _is_app(c, app, app_id) and (c.get("body") or "").rstrip().endswith(mark):
                return "already commented on %s#%d" % (repo, n)
        if len(js) < 100:
            break
    else:
        raise Refused("%s#%d has more than %d comments since this was proposed: the engine cannot tell it never "
                      "posted it, so it posts nothing (post it by hand, then reject this)"
                      % (repo, n, MAX_PAGES * 100))
    st, js = gh("POST", "/repos/%s/issues/%d/comments" % (repo, n), token, {"body": body + "\n\n" + mark})
    _check(st, "the comment could not be posted on %s#%d" % (repo, n), (201,), js)
    return "commented on %s#%d" % (repo, n)


def render(cls, change, row, by):
    """The App's comment for a proposal: the engine's words first, the
    planner's fenced."""
    head = "**The planner** (P-%d, %s)" % (row["id"], by)
    if cls == "comment":
        return "%s, in its words (shown as written, never rendered):\n\n%s" % (head, fence(change["body"]))
    if cls == "block":
        return ("%s: **Blocked by** %s\n\nWhy, in its words (shown as written, never rendered):\n\n%s"
                % (head, change["blocked_by"], fence(row["why"] or "")))
    return ("%s routes this escalation to **%s**. Filing it there waits for that fleet's maintainer (#986); "
            "until then the operator carries it.\n\nWhy, in its words (shown as written, never rendered):\n\n%s"
            % (head, change["owner"], fence("%s\n%s" % (row["summary"] or "", row["why"] or ""))))


def _row(row, key):
    try:
        return row[key]
    except (KeyError, IndexError):
        return None


def apply_change(row, gh=None, token_of=None, repos=None, prefix="priority:", ident=""):
    """Apply one proposal ROW's change_json as the App. Returns what it did;
    raises Refused (the target moved, or GitHub refused) or Retry. IDENT is
    the store's (store_ident), in the comment's marker."""
    from floor import engine
    gh = gh or _gh
    cls = row["class"]
    change = json.loads(row["change_json"])
    ref = change.get("escalation") if cls == ESCALATION else change.get("issue")
    m = REF_RE.match(ref or "")
    if not m:
        raise Refused("the proposal names no issue")
    repo, n = m.group(1), int(m.group(2))
    repos = project_repos() if repos is None else repos
    if repo not in repos:
        raise Refused("%s is no project fleet's repository now" % repo)
    if cls == ESCALATION and change.get("owner") not in repos:
        raise Refused("%s is no project fleet's repository now" % change.get("owner"))
    try:
        tok = (token_of or engine.repo_token)(repo)
    except engine.EngineError as e:
        raise Refused(str(e))
    if not tok:
        raise Refused("the engine has no GitHub App to act as")
    token, app = tok["token"], tok.get("actor") or ""
    app_id = tok.get("app_id") or _app_id()
    issue = _open_issue(gh, repo, n, token)
    by = "approved by %s" % row["acted_by"] if not str(row["acted_by"] or "").startswith("autonomy:") \
        else "applied directly: its class is direct"
    if cls == "priority":
        want = prefix + change["priority"]
        have = [(lb or {}).get("name") for lb in issue.get("labels") or [] if isinstance(lb, dict)]
        others = [h for h in have if isinstance(h, str) and h.startswith(prefix) and h != want]
        if want not in have:
            st, js = gh("POST", "/repos/%s/issues/%d/labels" % (repo, n), token, {"labels": [want]})
            _check(st, "%s#%d could not be labelled %s" % (repo, n, want), (200,), js)
        for o in others:
            st, js = gh("DELETE", "/repos/%s/issues/%d/labels/%s" % (repo, n, urllib.parse.quote(o, safe="")), token)
            _check(st, "%s#%d's %s could not be taken off" % (repo, n, o), (200, 404), js)
        return "%s#%d is %s" % (repo, n, want)
    if cls == "block":
        m2 = REF_RE.match(change.get("blocked_by") or "")
        if not m2 or m2.group(1) not in repos:
            raise Refused("%s is no project fleet's issue now" % change.get("blocked_by"))
    if not app and not app_id:
        raise Refused("the engine's App has no login or id to know its own comments by — nothing posted")
    since = _epoch(_row(row, "proposed_at"))
    since = now_iso(since - SINCE_SLACK_S) if since else None
    return _comment_once(gh, repo, n, token, app, app_id, marker(row["id"], ident), render(cls, change, row, by),
                         since)


def _finish(path, pid, ok, why, attempt):
    """applied | failed, as an event and the row, in one transaction. Only an
    `approved` row moves: one dismissed meanwhile stays dismissed. Then the
    follow-ups held on it while it was approved are un-handed (_release)."""
    conn = _connect(path)
    try:
        def put(c):
            kind = "planner-applied" if ok else "planner-failed"
            _event(c, kind, "engine", "P-%d:%d" % (pid, attempt), "applied" if ok else "failed", why[:REASON_MAX])
            if ok:
                c.execute("UPDATE proposals SET state='applied', applied_ref=?, reason=NULL WHERE id=? AND state='approved'",
                          (why[:REASON_MAX], pid))
            else:
                c.execute("UPDATE proposals SET state='failed', reason=? WHERE id=? AND state='approved'",
                          (why[:REASON_MAX], pid))
        _txn(conn, put)
    finally:
        conn.close()
    _release(path, pid)


def _apply_lock(path):
    """The store's apply lock (beside it): one apply at a time on this host,
    the floor's and the CLI's alike, so a retry never runs beside the apply
    it retries. Raises OSError when it cannot be opened."""
    p = path or store_path()
    if not p:
        raise OSError("no planner store on this host")
    return open(os.path.join(os.path.dirname(p) or ".", "planner-apply.lock"), "a")


def _hold(path):
    """(the apply lock, held, None) when it was free; (None, why) when an
    apply holds it now, or it cannot be opened."""
    try:
        lk = _apply_lock(path)
    except OSError as e:
        return None, "the apply lock cannot be opened (%s)" % e
    try:
        fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return lk, None
    except OSError:
        lk.close()
        return None, "an apply runs now"


def _lock_id(st):
    """A file's id as /proc/locks names it, from its stat ST: the kernel
    prints the superblock's device as "%02x:%02x" (major, minor, HEX: an
    NVMe disk's major 259 is "103", device-mapper's 253 is "fd") and the
    inode in decimal."""
    return "%02x:%02x:%d" % (os.major(st.st_dev), os.minor(st.st_dev), st.st_ino)


def _write_flocked(me, locks="/proc/locks"):
    """True when LOCKS (the kernel's table) lists a WRITE flock on the file
    whose _lock_id is ME; None when it cannot be read."""
    try:
        with open(locks, encoding="ascii", errors="replace") as f:
            for line in f:
                w = line.split()
                # "1: FLOCK  ADVISORY  WRITE 1234 fd:01:5678 0 EOF"; a waiter's line has "->".
                if len(w) >= 6 and w[1] == "FLOCK" and w[3] == "WRITE" and w[5] == me:
                    return True
    except OSError:
        return None
    return False


def _apply_busy(path, locks="/proc/locks"):
    """Without taking it: "an apply runs now" when a process holds the apply
    lock (the kernel's table of locks, LOCKS, names its inode); "this
    user cannot open the apply lock" when it cannot be opened here (no act
    on a stuck row can be taken from here: approve and dismiss need it);
    None when it is free or that cannot be told. A reader never holds it, so
    Needs you polling never makes an approve or a dismiss refuse.

    The fallback is "free" wherever stat() and the kernel disagree: on ext4
    and xfs (the host's store) they agree; on btrfs a subvolume's stat()
    gives an anonymous device, not the superblock's; on overlayfs with
    layers on other filesystems and no xino, st_ino is not the kernel's
    i_ino; a holder in another pid namespace is not listed; off Linux there
    is no /proc/locks. Each reads as free: the stuck card shows, and approve
    or dismiss then takes the lock itself (_hold), refusing while an apply
    holds it ("may be being applied now"). Never a double apply, and never a
    card hidden for good."""
    try:
        p = path or store_path()
        lp = os.path.join(os.path.dirname(p) or ".", "planner-apply.lock")
    except Exception:                                       # noqa: BLE001
        return None
    if os.path.exists(lp) and not (os.path.isfile(lp) and os.access(lp, os.R_OK | os.W_OK)) or \
            not os.path.exists(lp) and not os.access(os.path.dirname(lp) or ".", os.W_OK | os.X_OK):
        return "this user cannot open the apply lock"
    try:
        st = os.stat(lp)
    except OSError:
        return None                                         # never made: no apply ran, none runs
    return "an apply runs now" if _write_flocked(_lock_id(st), locks) else None


def _attempt(conn, pid):
    return conn.execute("SELECT COUNT(*) FROM events WHERE kind IN ('planner-applied','planner-failed')"
                        " AND msg_id LIKE ?", ("P-%d:%%" % pid,)).fetchone()[0] + 1


def apply_proposal(pid, path=None, gh=None, token_of=None, repos=None, prefix=None, lock=None):
    """Apply an `approved` proposal and record how it went, under the apply
    lock (LOCK: already held by the caller, else taken here, waiting): the
    row is read again once it is held, so a proposal another apply finished
    meanwhile is not applied twice. Returns (ok, why); never raises for the
    lock: one that cannot be opened is a failed apply (a card at once)."""
    lk = lock
    if lk is None:
        try:
            lk = _apply_lock(path)
        except OSError as e:
            why = "the apply lock cannot be opened (%s): nothing was applied" % e
            conn = _connect(path)
            try:
                attempt = _attempt(conn, pid)
            finally:
                conn.close()
            _finish(path, pid, False, why, attempt)
            return False, why
    try:
        if lock is None:
            fcntl.flock(lk, fcntl.LOCK_EX)
        conn = _connect(path)
        try:
            row = conn.execute("SELECT * FROM proposals WHERE id=?", (pid,)).fetchone()
            attempt = _attempt(conn, pid)
            ident = store_ident(conn)
        finally:
            conn.close()
        if row is not None and row["state"] == "applied":
            return True, "P-%d was already applied: %s" % (pid, row["applied_ref"] or "")
        if row is None or row["state"] != "approved":
            return False, "P-%d is not approved" % pid
        try:
            what = apply_change(row, gh=gh, token_of=token_of, repos=repos,
                                prefix=prefix if prefix is not None else priority_prefix(), ident=ident)
            ok, why = True, what
        except Retry as e:
            ok, why = False, "%s — approve it again to retry" % e
        except Refused as e:
            ok, why = False, str(e)
        except Exception as e:                              # noqa: BLE001
            ok, why = False, "%s: %s" % (type(e).__name__, e)
        _finish(path, pid, ok, why, attempt)
        return ok, why
    finally:
        if lock is None:
            lk.close()


def priority_prefix():
    """LABEL_PRIORITY_PREFIX, as the fleets read it (the shipped default)."""
    from floor import roster
    try:
        with open(os.path.join(roster.CREW_ROOT, "shared", "conf", "fleet.defaults.conf"), encoding="utf-8") as f:
            for line in f:
                if line.startswith("LABEL_PRIORITY_PREFIX="):
                    return line.split("=", 1)[1].strip().strip("\"'") or "priority:"
    except OSError:
        pass
    return "priority:"


# --------------------------------------------------------------------------
# the operator's word: approve, dismiss (Needs you)
# --------------------------------------------------------------------------

def _pid(ref):
    m = PID_RE.match(str(ref or ""))
    return int(m.group(1)) if m else None


def _actionable(row, now=None, busy=None):
    """None when the operator may act on ROW (proposed, failed, or approved
    and stuck: its apply never finished, STUCK_S on, and no apply holds the
    apply lock: BUSY says why one may); else why not."""
    if row["state"] in ("proposed", "failed"):
        return None
    if row["state"] == "approved" and (now or time.time()) - _epoch(row["acted_at"]) >= STUCK_S:
        if busy:
            return "P-%d may be being applied now (%s): wait for it, then look again" % (row["id"], busy)
        return None
    return "P-%d is already %s" % (row["id"], row["state"])


def approve(ref, actor, path=None, gh=None, token_of=None, repos=None, prefix=None):
    """(status, body): P-<n> approved, as one event, then applied as the App."""
    pid = _pid(ref)
    if pid is None:
        return 400, {"ok": False, "error": "a planner proposal is P-<n>"}
    try:
        conn = _connect(path)
    except Refused as e:
        return 404, {"ok": False, "error": str(e)}
    # The apply lock, held from the approve to the end of its apply when it
    # is free: a stuck row is acted on only while no apply holds it, and no
    # other apply can slip in between.
    lk, busy = _hold(path)
    try:
        try:
            def put(c):
                row = c.execute("SELECT id, state, acted_at FROM proposals WHERE id=?", (pid,)).fetchone()
                if row is None:
                    return "no P-%d" % pid
                why = _actionable(row, busy=busy)
                if why:
                    return why
                n = c.execute("SELECT COUNT(*) FROM events WHERE kind='planner-approve' AND msg_id LIKE ?",
                              ("P-%d:%%" % pid,)).fetchone()[0]
                _event(c, "planner-approve", _operator(actor), "P-%d:%d" % (pid, n + 1), "approved",
                       payload={"from": row["state"]})
                c.execute("UPDATE proposals SET state='approved', acted_by=?, acted_at=? WHERE id=?",
                          (actor or "-", now_iso(), pid))
                return None
            err = _txn(conn, put)
        finally:
            conn.close()
        if err:
            return (404 if err.startswith("no ") else 400), {"ok": False, "error": err}
        ok, why = apply_proposal(pid, path=path, gh=gh, token_of=token_of, repos=repos, prefix=prefix, lock=lk)
    finally:
        if lk is not None:
            lk.close()
    if not ok:
        return 400, {"ok": False, "ref": "P-%d" % pid, "state": "failed",
                     "error": "approved, but applying it failed: %s (it waits in Needs you: approve retries, "
                              "reject dismisses)" % why}
    return 200, {"ok": True, "ref": "P-%d" % pid, "state": "applied", "message": why}


def dismiss(ref, actor, reason="", path=None, unmark=None):
    """(status, body): P-<n> dismissed, with the operator's reason. A route
    that took a person's follow-up while it waited (_followup) un-hands its
    key (UNMARK, services.unmark_handed): the dismissal may answer the card
    as it was first seen, so the escalation is staged again and the planner
    looks at the follow-up once more, never lost to it."""
    pid = _pid(ref)
    if pid is None:
        return 400, {"ok": False, "error": "a planner proposal is P-<n>"}
    reason = " ".join(str(reason or "").split())[:REASON_MAX]
    try:
        conn = _connect(path)
    except Refused as e:
        return 404, {"ok": False, "error": str(e)}
    # A stuck row is dismissed only under the apply lock: never while an
    # apply that may still post runs, and none starts on it meanwhile.
    lk, busy = _hold(path)
    try:
        def put(c):
            row = c.execute("SELECT id, state, acted_at FROM proposals WHERE id=?", (pid,)).fetchone()
            if row is None:
                return "no P-%d" % pid
            why = _actionable(row, busy=busy)
            if why:
                return why
            _event(c, "planner-dismiss", _operator(actor), "P-%d" % pid, "dismissed", reason or None,
                   payload={"from": row["state"]})
            c.execute("UPDATE proposals SET state='dismissed', acted_by=?, acted_at=?, reason=? WHERE id=?",
                      (actor or "-", now_iso(), reason or None, pid))
            again.extend(followups(c, pid))
            return None
        again = []
        err = _txn(conn, put)
    finally:
        conn.close()
        if lk is not None:
            lk.close()
    if err:
        return (404 if err.startswith("no ") else 400), {"ok": False, "error": err}
    body = {"ok": True, "ref": "P-%d" % pid, "state": "dismissed"}
    if again:
        try:
            from floor import services
            ok = (unmark or services.unmark_handed)(ROLE, again)
        except Exception:                                   # noqa: BLE001
            ok = False
        body["message"] = ("it had taken a follow-up while it waited: the escalation is put before the planner again"
                           if ok else "it had taken a follow-up while it waited, but the host's ledger could not be"
                           " told: run `crew planner service restart` to put it before the planner again")
    return 200, body


def describe(row):
    """One line for a proposal's change, the engine's words."""
    ch = json.loads(row["change_json"])
    if row["class"] == "priority":
        return "set %s to %s" % (ch.get("issue"), ch.get("priority"))
    if row["class"] == "comment":
        return "comment on %s" % ch.get("issue")
    if row["class"] == "block":
        return "mark %s blocked by %s" % (ch.get("issue"), ch.get("blocked_by"))
    return "route escalation %s to %s" % (ch.get("escalation"), ch.get("owner"))


def needs_items(path=None):
    """Needs you's planner cards: every proposal proposed or failed, or
    approved and stuck (STUCK_S), with its class. The planner's words are
    untrusted, for whatever draws them."""
    try:
        p = path or store_path()
    except Exception:                                       # noqa: BLE001
        return []
    if not p or not os.path.exists(p):
        return []
    conn = fleet_store.connect(p)
    try:
        rows = conn.execute("SELECT * FROM proposals WHERE state IN ('proposed','failed') OR (state='approved' AND"
                            " acted_at <= ?) ORDER BY id", (now_iso(time.time() - STUCK_S),)).fetchall()
    finally:
        conn.close()
    # A stuck row is no card while an apply runs (it may be that row's), nor
    # where the apply lock cannot be opened (approve and dismiss of it would
    # be refused here: the floor's start applies it, or fails it, a card).
    # Told without taking the lock (_apply_busy): a poll never holds it.
    busy = any(r["state"] == "approved" for r in rows) and _apply_busy(p) is not None
    out = []
    for r in rows:
        if busy and r["state"] == "approved":
            continue
        ch = json.loads(r["change_json"])
        target = ch.get("escalation") or ch.get("issue") or ""
        m = REF_RE.match(target)
        url = "https://github.com/%s/issues/%s" % (m.group(1), m.group(2)) if m else ""
        failed, stuck = r["state"] == "failed", r["state"] == "approved"
        detail = "%s.\nWhy: %s" % (describe(r), r["why"] or "")
        if r["class"] == "comment":
            detail += "\nThe comment:\n" + fence(ch.get("body") or "")
        if failed:
            detail += "\nApplying it failed: %s" % (r["reason"] or "")
        if stuck:
            detail += "\nApproved at %s, its apply never finished (the floor or the CLI stopped meanwhile)" % r["acted_at"]
        out.append({"source": "planner", "kind": r["class"], "class": r["class"], "ref": "P-%d" % r["id"],
                    "repo": m.group(1) if m else "", "state": r["state"],
                    "title": ("failed — approve retries: " if failed else "stuck — approve retries: " if stuck else "")
                             + (r["summary"] or describe(r)),
                    "change": describe(r), "detail": detail, "url": url,
                    "at": (r["acted_at"] if failed or stuck else r["proposed_at"]) or "",
                    "actions": ["approve", "reject"], "untrusted": True,
                    "untrusted_fields": ["title", "detail"]})
    return out


def left_as_is(path=None, now=None, conn=None):
    """The escalations the planner left as is (a decision naming one) in the
    last LEFT_SHOWN_S, newest first: what `crew planner` and Needs you show,
    so a person's follow-up is never absorbed unseen. The planner's words
    (why) are untrusted, for whatever draws them."""
    now = time.time() if now is None else now
    own = conn is None
    if own:
        try:
            p = path or store_path()
        except Exception:                                   # noqa: BLE001
            return []
        if not p or not os.path.exists(p):
            return []
        conn = fleet_store.connect(p)
    try:
        rows = conn.execute("SELECT id, at, escalation, choice, why FROM decisions WHERE escalation IS NOT NULL AND"
                            " at >= ? ORDER BY id DESC LIMIT 20", (now_iso(now - LEFT_SHOWN_S),)).fetchall()
    finally:
        if own:
            conn.close()
    out = []
    for r in rows:
        m = REF_RE.match(r["escalation"] or "")
        out.append({"ref": "D-%d" % r["id"], "escalation": r["escalation"], "at": r["at"], "choice": r["choice"] or "",
                    "why": r["why"] or "", "url": "https://github.com/%s/issues/%s" % m.groups() if m else "",
                    "untrusted": True, "untrusted_fields": ["choice", "why"]})
    return out


# --------------------------------------------------------------------------
# the service (on the floor's one worker)
# --------------------------------------------------------------------------

def register():
    """The planner's types in the bus's registry: its service stream only."""
    from floor import bus
    for t, req in TYPES.items():
        bus.register_type(t, ROLES, req, via="service")


def order_of(msg_id):
    m = ORDER_RE.match(msg_id or "")
    return m.group(1) if m else None


def handle(box, mtype, msg_id, msg, path=None, sdir=None, repos=None, gh=None, token_of=None, mark=None,
           prefix=None, unmark=None):
    """One message, end to end. Returns the outcome dict, or None when it was
    already answered. Never raises for what the message or GitHub did."""
    if answered(box, msg_id, path):
        return None
    m = msg if isinstance(msg, dict) else {}
    try:
        o = order_of(msg_id)
        if o is None:
            raise Refused("the message id is not one the planner's server writes", "invalid")
        if time.strftime("%Y%m%dT%H%M%S", time.gmtime(time.time() + FUTURE_S)) < o[:15]:
            raise Refused("the message says it was written in the future (%s)" % msg_id, "invalid")
        stage = staged(m.get("wake"), sdir)
        ask = parse(mtype, m, stage, project_repos() if repos is None else repos)
        if mtype == T_PLAN:
            newer = newer_period(ask["kind"], ask["period"], sdir)
            if newer:
                raise Refused("the host has moved past %s: a later staging owes the %s plan for %s"
                              % (ask["period"], ask["kind"], newer), "invalid")
        undone, dup_of = _undone(ask, path, gh, token_of, prefix) if mtype == T_ACT else (False, None)
        res, to_apply = accept(box, msg_id, mtype, m["wake"], ask, path=path, mark=mark, undone=undone, dup_of=dup_of,
                               unmark=unmark)
        if res is None:
            return None
        if undone and res["outcome"] != "duplicate":
            res["reason"] += " (proposed again: its issue no longer holds what was applied before)"
    except Refused as e:
        res = _res("refused" if e.kind == "invalid" else "error", str(e))
        refuse(box, msg_id, mtype, res, path)
        return res
    except Exception as e:                                  # noqa: BLE001
        res = _res("error", "%s: %s" % (type(e).__name__, e))
        refuse(box, msg_id, mtype, res, path)
        return res
    # Accepted and recorded: nothing after this reports over that outcome.
    if to_apply:
        try:
            ok, why = apply_proposal(to_apply, path=path, gh=gh, token_of=token_of, repos=repos, prefix=prefix)
        except Exception as e:                              # noqa: BLE001
            ok, why = False, ("%s: %s (it stays approved: a stuck card in %ds, or applied again when the floor "
                              "starts)" % (type(e).__name__, e, STUCK_S))
        res = dict(res, applied=ok, reason=res["reason"] + ("; applied: %s" % why if ok else
                                                             "; applying it FAILED (Needs you): %s" % why))
    return res


def _job(box, mtype, msg_id, msg, handler):
    def job():
        res = handler(box, mtype, msg_id, msg)
        if res is None:
            return "%s's %s %s was already answered" % (box, mtype, msg_id)
        return "%s %s from %s: %s — %s" % (mtype, msg_id, box, res["outcome"], res.get("reason") or "")
    return job


def on_message(box, mtype, msg, msg_id=None, asks=None, handler=None):
    """The bus's accept hook: a planner type is queued on the engine's one
    worker (maintain.Asks), answered there. Anything else is not ours."""
    if mtype not in TYPES or not isinstance(msg, dict) or not msg_id:
        return False
    from floor import maintain
    asks = asks or maintain.asks()
    return asks.submit((mtype, box, msg_id, 0), _job(box, mtype, msg_id, msg, handler or handle),
                       "%s's %s %s" % (box, mtype, msg_id))


def recover(asks=None, handler=None, path=None, now=None, applier=None):
    """At the floor's start: every accepted planner message with no outcome
    is queued again; one older than RECOVER_S is answered `error`; every
    proposal still `approved` is applied again; and the follow-ups still held
    on an applied or failed one are released (_release). Returns how many
    were queued."""
    now = time.time() if now is None else now
    conn = _connect(path)
    try:
        rows = conn.execute(
            "SELECT e.at, e.box, e.msg_id, e.type, e.payload FROM events e WHERE e.kind='bus-message'"
            " AND e.type IN (%s) AND e.verdict='accepted' AND NOT EXISTS (SELECT 1 FROM events o WHERE"
            " o.kind=? AND o.box=e.box AND o.msg_id=e.msg_id) ORDER BY e.seq" % ",".join("?" * len(TYPES)),
            tuple(TYPES) + (OUTCOME,)).fetchall()
    finally:
        conn.close()
    oldest = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - RECOVER_S))
    from floor import maintain
    asks = asks or maintain.asks()
    queued = 0
    for r in rows:
        try:
            msg = json.loads(r["payload"] or "{}")
        except ValueError:
            msg = None
        if r["at"] < oldest or not isinstance(msg, dict):
            refuse(r["box"], r["msg_id"], r["type"], _res("error", "not answered before the floor restarted, and "
                                                                   "older than a day: its wake's staging is gone"),
                   path)
            continue
        asks.submit((r["type"], r["box"], r["msg_id"], 0), _job(r["box"], r["type"], r["msg_id"], msg,
                                                                handler or handle),
                    "%s's %s %s" % (r["box"], r["type"], r["msg_id"]))
        queued += 1
    # Every proposal left `approved` (the floor stopped between an approve,
    # or a direct accept, and its apply's outcome) is applied again: a label
    # move holds once made, and a comment is found by its marker, so nothing
    # is done twice; the apply lock keeps it from running beside a CLI's.
    conn = _connect(path)
    try:
        stuck = [r[0] for r in conn.execute("SELECT id FROM proposals WHERE state='approved' ORDER BY id")]
        ended = _unreleased(conn)
    finally:
        conn.close()
    for pid in stuck:
        asks.submit(("planner-apply", "engine", "P-%d" % pid, 0), _apply_job(pid, applier, path),
                    "P-%d's apply, again" % pid)
        queued += 1
    # Every follow-up still held on a row whose apply has ended (the floor
    # stopped between _finish and _release, or the ledger could not be told
    # then) is released now: never handed and unseen for good.
    for pid in ended:
        _release(path, pid)
    return queued


def _unreleased(conn):
    """[P-id]: the applied or failed rows with a follow-up held on them and
    not released since (_held, for every row at once, and as it reads them:
    a held event without a key holds nothing, so no start calls _release
    for it again and again): reads linear in the events, so a start with
    thousands of settled rows releases (and writes) nothing, at once."""
    gone = set()
    for (pl,) in conn.execute("SELECT payload FROM events WHERE kind='planner-followup-released'"):
        try:
            seqs = json.loads(pl or "{}").get("held")
        except (ValueError, AttributeError):
            continue
        gone.update(x for x in (seqs if isinstance(seqs, list) else []) if isinstance(x, int))
    pids = set()
    for seq, mid, pl in conn.execute("SELECT seq, msg_id, payload FROM events WHERE kind='planner-followup'"
                                     " AND verdict='held'"):
        m = HELD_ID_RE.match(mid or "")
        if not m or seq in gone:
            continue
        try:                                        # as _held reads it: one without a key holds nothing
            k = json.loads(pl or "{}").get("key")
        except (ValueError, AttributeError):
            continue
        if isinstance(k, str):
            pids.add(int(m.group(1)))
    ids = sorted(pids)
    out = []
    for i in range(0, len(ids), 500):
        part = ids[i:i + 500]
        out += [r[0] for r in conn.execute("SELECT id FROM proposals WHERE state IN ('applied','failed') AND id IN (%s)"
                                           % ",".join("?" * len(part)), part)]
    return sorted(out)


HELD_ID_RE = re.compile(r"\AP-([0-9]+):")


def _apply_job(pid, applier=None, path=None):
    def job():
        ok, why = (applier or apply_proposal)(pid, path=path)
        return "P-%d applied again after a restart: %s — %s" % (pid, "applied" if ok else "failed", why)
    return job


# --------------------------------------------------------------------------
# the host's half: what waits, and what a wake is staged
# --------------------------------------------------------------------------

def _period(now):
    lt = time.localtime(now)
    iso = time.strftime("%G-W%V", lt)
    return time.strftime("%Y-%m-%d", lt), iso, lt.tm_hour, lt.tm_wday


def _reader(token_of=None):
    """repo -> (token, None) or (None, why): the App's token per repository.
    tok.app(repo): (the App's login, its id), to know its own comments by."""
    from floor import engine
    cache, apps = {}, {}

    def tok(repo):
        if repo not in cache:
            try:
                t = (token_of or engine.repo_token)(repo)
                cache[repo] = (t["token"], None) if t else (None, "the engine has no GitHub App")
                apps[repo] = ((t or {}).get("actor") or "", (t or {}).get("app_id") or _app_id())
            except engine.EngineError as e:
                cache[repo] = (None, str(e)[:200])
        return cache[repo]
    tok.app = lambda repo: apps.get(repo, ("", None))
    return tok


def _cut(s, n):
    return s[:n] if isinstance(s, str) else ""


def _labels(i):
    return [(lb or {}).get("name") for lb in i.get("labels") or [] if isinstance(lb, dict)]


def _esc_hash(i):
    """An escalation's title and body, hashed: the first half of its stamp."""
    h = hashlib.sha256(("%s\n%s" % (i.get("title") or "", i.get("body") or "")).encode("utf-8", "replace")).hexdigest()
    return h[:12]


def _esc_count(i):
    n = i.get("comments")
    return n if isinstance(n, int) and not isinstance(n, bool) else 0


def _esc_cid(gh, repo, i, token, app, app_id):
    """The id of an escalation's newest comment that is not the App's own (0:
    none), the second half of its stamp: never its updated_at, which the App's
    routing comment moves (that would hand the planner the same escalation
    again, and again). None when its comments cannot be read."""
    n = _esc_count(i)
    cid, last = 0, (max(n, 0) + 99) // 100
    for page in (last, last - 1):
        if page < 1:
            break
        st, js = gh("GET", "/repos/%s/issues/%d/comments?per_page=100&page=%d" % (repo, i["number"], page), token)
        if st != 200 or not isinstance(js, list):
            return None
        theirs = [c.get("id") for c in js if isinstance(c, dict) and not _is_app(c, app, app_id)
                  and isinstance(c.get("id"), int)]
        if theirs:
            cid = max(theirs)
            break
    return cid


def _esc_cache_path(path):
    """The escalations' stamps of the last pass, beside the store."""
    return os.path.splitext(path)[0] + ".planner-esc.json"


def _esc_cache(path):
    try:
        with open(_esc_cache_path(path), encoding="utf-8") as f:
            js = json.load(f)
        return js if isinstance(js, dict) else {}
    except (OSError, ValueError):
        return {}


def _esc_cache_write(path, cache):
    """Best effort: a cache that cannot be written costs reads, never a key.
    Written whole to a temporary file of its own (a tick and a dry run may
    both write) and renamed over it: a reader sees one pass's or another's."""
    p = _esc_cache_path(path)
    tmp = None
    try:
        fd, tmp = tempfile.mkstemp(prefix=os.path.basename(p) + ".", suffix=".tmp", dir=os.path.dirname(p) or ".")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(cache, f, sort_keys=True)
        os.replace(tmp, p)
        tmp = None
    except OSError as e:
        sys.stderr.write("planner: the escalations' stamps could not be kept (%s); read again next pass\n" % e)
    finally:
        if tmp is not None:
            try:
                os.unlink(tmp)
            except OSError:
                pass


def _esc_key(ent, h, cid, now):
    """(the key's stamp, when it last moved) for an escalation now at title
    and body hash H, newest comment not the App's CID, last pass ENT. It
    moves at most once in ESC_COOLDOWN_S, whatever moved it (a comment, an
    edit of its title or body, anyone's): then to what the escalation says
    now. So no one, an outsider included, buys more than a wake (and a card)
    an hour per escalation; and nothing is lost, only held. The first move
    after a first sight is at once. A SINCE in the future (a hand edit, the
    clock stepped back) is taken as now: never a key held past its hour."""
    fresh = "%s.%d" % (h, cid)
    old = ent.get("key") if isinstance(ent, dict) and isinstance(ent.get("key"), str) else None
    since = ent.get("since") if isinstance(ent, dict) and isinstance(ent.get("since"), (int, float)) else 0
    since = min(since, now)
    if old is None or old == fresh:
        return fresh, (since if old else 0)
    if now - since >= ESC_COOLDOWN_S:
        return fresh, now
    return old, since


def items(path, repos, cross="cross-repo", hour=6, now=None, gh=None, token_of=None):
    """Every OPEN item the planner answers, as the layer's ledger wants them
    ({key, label, kind, …}): today's plan from the host's hour until the
    store holds it; the week's digest from Monday's hour until it holds
    that; each open request; each open escalation (`<repo>#<n> <stamp>`:
    a new key when a person, never the App, says more, _esc_key). Its
    comments are read only when its updated_at or comment count moved since
    the last pass (_esc_cache): a pass costs the list reads, not two reads
    per escalation. Unreadable repositories are left out, said on stderr."""
    now = time.time() if now is None else now
    day, week, h, wday = _period(now)
    gh = gh or _gh
    out = []
    conn = fleet_store.connect(path)
    try:
        have = {r[0] for r in conn.execute("SELECT DISTINCT id FROM plans")}
        reqs = conn.execute("SELECT id, at, by, text FROM planner_requests WHERE state='open' ORDER BY id").fetchall()
    finally:
        conn.close()
    # The week's digest is owed from Monday's hour on, all that week.
    if "weekly:%s" % week not in have and (wday > 0 or h >= hour):
        out.append({"key": "digest:%s" % week, "label": "digest:%s" % week, "kind": "digest", "period": week})
    if h >= hour and "daily:%s" % day not in have:
        out.append({"key": "plan:%s" % day, "label": "plan:%s" % day, "kind": "plan", "period": day})
    for r in reqs:
        out.append({"key": "request:%d" % r["id"], "label": "R-%d" % r["id"], "kind": "request", "id": r["id"],
                    "text": _cut(r["text"], REQUEST_MAX), "by": r["by"] or "", "at": r["at"]})
    tok = _reader(token_of)
    cache = _esc_cache(path)
    kept = {}
    for repo in sorted(repos):
        token, why = tok(repo)
        # What this pass does not read keeps its last stamps.
        mine = {k: v for k, v in cache.items() if k.rsplit("#", 1)[0] == repo}
        if not token:
            sys.stderr.write("planner: %s's escalations unread (%s)\n" % (repo, why))
            kept.update(mine)
            continue
        esc, st = [], 200
        for page in range(1, ESC_LIST_PAGES + 1):
            st, js = gh("GET", "/repos/%s/issues?labels=%s&state=open&per_page=100&page=%d"
                        % (repo, urllib.parse.quote(cross, safe=""), page), token)
            if st != 200 or not isinstance(js, list):
                break
            esc.extend(js)
            if len(js) < 100:
                break
        if st != 200 or not isinstance(js, list):
            sys.stderr.write("planner: %s's escalations unread (%s)\n" % (repo, st))
            kept.update(mine)
            continue
        app, app_id = tok.app(repo)
        for i in esc:
            if not isinstance(i, dict) or i.get("pull_request") or not isinstance(i.get("number"), int):
                continue
            ref = "%s#%d" % (repo, i["number"])
            ent = mine.get(ref) if isinstance(mine.get(ref), dict) else {}
            h, u, nc = _esc_hash(i), i.get("updated_at"), _esc_count(i)
            if u and ent.get("u") == u and ent.get("n") == nc and ent.get("h") == h and isinstance(ent.get("cid"), int):
                cid = ent["cid"]
            else:
                cid = _esc_cid(gh, repo, i, token, app, app_id)
            if cid is None:
                sys.stderr.write("planner: %s's comments unread; left out this pass\n" % ref)
                if ent:
                    kept[ref] = ent
                continue
            stamp, since = _esc_key(ent, h, cid, now)
            kept[ref] = {"u": u, "n": nc, "h": h, "cid": cid, "key": stamp, "since": since}
            out.append({"key": "esc:%s %s" % (ref, stamp), "label": ref, "kind": "escalation",
                        "ref": ref, "title": _cut(i.get("title"), TITLE_MAX),
                        "body": _cut(i.get("body"), ESCALATION_BODY), "labels": _labels(i)})
    if kept != cache:
        _esc_cache_write(path, kept)
    return out


def _picture(repo, fleet, token, gh, full, now, why=None):
    out = {"repo": repo, "fleet": fleet}
    if not token:
        out["unreadable"] = why or "unread"
        return out
    issues = []
    for page in (1, 2):
        st, js = gh("GET", "/repos/%s/issues?state=open&per_page=100&page=%d" % (repo, page), token)
        if st != 200 or not isinstance(js, list):
            out["unreadable"] = "its open issues could not be read (%s)" % st
            return out
        for i in js:
            if isinstance(i, dict) and not i.get("pull_request") and isinstance(i.get("number"), int):
                issues.append({"n": i["number"], "title": _cut(i.get("title"), TITLE_MAX), "labels": _labels(i),
                               "updated": i.get("updated_at") or ""})
        if len(js) < 100:
            break
    out["issues"] = issues[:STAGE_ISSUES]
    if full:
        since = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - (8 if full == "weekly" else 7) * 86400))
        st, js = gh("GET", "/repos/%s/pulls?state=closed&sort=updated&direction=desc&per_page=50" % repo, token)
        out["merged"] = [{"n": p["number"], "title": _cut(p.get("title"), TITLE_MAX), "merged": p["merged_at"]}
                         for p in (js if st == 200 and isinstance(js, list) else [])
                         if isinstance(p, dict) and (p.get("merged_at") or "") >= since][:STAGE_ACTIVITY]
        st, js = gh("GET", "/repos/%s/issues?state=closed&since=%s&per_page=50" % (repo, since), token)
        out["closed"] = [{"n": i["number"], "title": _cut(i.get("title"), TITLE_MAX), "closed": i.get("closed_at")}
                         for i in (js if st == 200 and isinstance(js, list) else [])
                         if isinstance(i, dict) and not i.get("pull_request")
                         and (i.get("closed_at") or "") >= since][:STAGE_ACTIVITY]
        st, js = gh("GET", "/repos/%s/releases?per_page=%d" % (repo, STAGE_RELEASES), token)
        out["releases"] = [{"tag": _cut(r.get("tag_name"), 100), "at": r.get("published_at")}
                           for r in (js if st == 200 and isinstance(js, list) else [])
                           if isinstance(r, dict) and (r.get("published_at") or "") >= since][:STAGE_RELEASES]
    return out


def store_view(path):
    """What the store holds that the planner reads: the current daily plan,
    the last weekly one (the digest), open and failed proposals and the most
    recent outcomes, the latest decisions, and open requests."""
    conn = fleet_store.connect(path)
    try:
        def plan(kind):
            r = conn.execute("SELECT * FROM plans WHERE kind=? AND superseded_at IS NULL ORDER BY period DESC LIMIT 1",
                             (kind,)).fetchone()
            if not r:
                return None
            its = conn.execute("SELECT key, title, refs_json, status, blocked_by_json, ord FROM plan_items WHERE"
                               " plan_id=? AND version=? ORDER BY ord", (r["id"], r["version"])).fetchall()
            return {"id": r["id"], "version": r["version"], "summary": r["summary"], "body": r["body"],
                    "items": [{"key": i["key"], "title": i["title"], "refs": json.loads(i["refs_json"] or "[]"),
                               "status": i["status"], "blocked_by": json.loads(i["blocked_by_json"] or "[]")}
                              for i in its]}
        props = conn.execute("SELECT id, class, change_json, summary, state, acted_by, reason FROM proposals"
                             " ORDER BY (state IN ('proposed','failed')) DESC, id DESC LIMIT ?",
                             (STAGE_PROPOSALS,)).fetchall()
        decs = conn.execute("SELECT id, at, question, choice, escalation FROM decisions ORDER BY id DESC LIMIT ?",
                            (STAGE_DECISIONS,)).fetchall()
        return {"plan": plan("daily"), "digest": plan("weekly"),
                "proposals": [{"ref": "P-%d" % p["id"], "class": p["class"], "change": json.loads(p["change_json"]),
                               "summary": p["summary"], "state": p["state"], "by": p["acted_by"],
                               "reason": _cut(p["reason"], REASON_MAX)} for p in props],
                "decisions": [dict({"ref": "D-%d" % d["id"], "at": d["at"], "question": d["question"],
                                    "choice": d["choice"]}, **({"escalation": d["escalation"]} if d["escalation"] else {}))
                              for d in decs]}
    finally:
        conn.close()


def stage(path, wake, its, repos, now=None, gh=None, token_of=None):
    """The planner.json a wake reads: the header (wake, mode, date, week,
    autonomy), its items (escalations with their last comments), the
    picture (each project repository's open issues; activity on a plan or
    digest wake), and the store. At most STAGE_MAX_BYTES: past it the
    oldest activity goes first, and `truncated` says so."""
    now = time.time() if now is None else now
    day, week, _h, _w = _period(now)
    gh = gh or _gh
    kinds = {i.get("kind") for i in its}
    mode = "digest" if "digest" in kinds else "plan" if "plan" in kinds else "events"
    tok = _reader(token_of)
    staged_items = []
    for it in its:
        it = dict(it)
        if it.get("kind") == "escalation":
            repo, n = REF_RE.match(it["ref"]).groups()
            token, _why = tok(repo)
            cs = []
            if token:
                st, js = gh("GET", "/repos/%s/issues/%s/comments?per_page=100" % (repo, n), token)
                if st == 200 and isinstance(js, list):
                    cs = [{"by": ((c.get("user") or {}).get("login") or ""), "body": _cut(c.get("body"), COMMENT_CUT)}
                          for c in js if isinstance(c, dict)][-ESCALATION_COMMENTS:]
            it["comments"] = cs
        staged_items.append(it)
    full = {"digest": "weekly", "plan": "daily"}.get(mode)
    pic = []
    for repo in sorted(repos):
        token, why = tok(repo)
        pic.append(_picture(repo, repos[repo], token, gh, full, now, why))
    js = {"wake": wake, "mode": mode, "now": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)),
          "date": day, "week": week, "autonomy": autonomy(path=path), "items": staged_items, "repos": pic,
          "store": store_view(path), "truncated": False}
    for cut in ("releases", "closed", "merged", "body", "issues"):
        if len(json.dumps(js)) <= STAGE_MAX_BYTES:
            break
        js["truncated"] = True
        for r in js["repos"]:
            if cut == "issues":
                r["issues"] = r.get("issues", [])[:40]
            else:
                r.pop(cut, None)
        if cut == "body":
            for p in ("plan", "digest"):
                if js["store"].get(p) and js["store"][p].get("body"):
                    js["store"][p]["body"] = js["store"][p]["body"][:2000]
    return js


def show(path):
    """Lines for `crew planner`: the store's planner records at a glance."""
    conn = fleet_store.connect(path)
    try:
        cnt = {r[0]: r[1] for r in conn.execute("SELECT state, COUNT(*) FROM proposals GROUP BY state")}
        plan = conn.execute("SELECT id, version, summary FROM plans WHERE kind='daily' AND superseded_at IS NULL"
                            " ORDER BY period DESC LIMIT 1").fetchone()
        dig = conn.execute("SELECT id, version FROM plans WHERE kind='weekly' AND superseded_at IS NULL"
                           " ORDER BY period DESC LIMIT 1").fetchone()
        reqs = conn.execute("SELECT COUNT(*) FROM planner_requests WHERE state='open'").fetchone()[0]
        left = left_as_is(conn=conn)
    finally:
        conn.close()
    yield "plan: %s" % ("%s v%d — %s" % (plan["id"], plan["version"], printable(plan["summary"])) if plan else "none yet")
    yield "digest: %s" % ("%s v%d" % (dig["id"], dig["version"]) if dig else "none yet")
    yield "proposals: %d waiting, %d failed, %d applied, %d dismissed" % (
        cnt.get("proposed", 0), cnt.get("failed", 0), cnt.get("applied", 0), cnt.get("dismissed", 0))
    yield "requests: %d open" % reqs
    yield "escalations left as is (%d days): %d" % (LEFT_SHOWN_S // 86400, len(left))
    for d in left:
        # The planner's why, on one line: it wrote it, so it is shown as data,
        # its control characters and direction overrides escaped (printable).
        yield "  %s %s — %s: %s" % (d["at"], d["escalation"], d["ref"], printable(d["why"], WHY_MAX))
    yield "autonomy: %s" % " ".join("%s=%s" % kv for kv in sorted(autonomy(path=path).items()))


def _opts(argv, multi=("--repo",)):
    out, i = {k: [] for k in multi}, 0
    while i < len(argv):
        a = argv[i]
        if a in ("--json",):
            out[a] = True
            i += 1
            continue
        if not a.startswith("--") or i + 1 >= len(argv):
            raise ValueError(a)
        if a in multi:
            out[a].append(argv[i + 1])
        else:
            out[a] = argv[i + 1]
        i += 2
    return out


def _repos(pairs):
    out = {}
    for p in pairs:
        r, _sep, f = p.partition("=")
        if REPO_RE.match(r):
            out[r] = f
    return out


USAGE = ("usage: plans.py items --store P [--repo R=FLEET]... [--cross-label L] [--plan-hour H] [--now E]\n"
         "       plans.py stage --store P --wake W [--repo R=FLEET]... [--now E] < items\n"
         "       plans.py request --store P --by LOGIN --text TEXT\n"
         "       plans.py autonomy --store P [--set CLASS=LEVEL --by LOGIN] [--json]\n"
         "       plans.py show --store P\n")


def main(argv):
    if not argv or argv[0] not in ("items", "stage", "request", "autonomy", "show"):
        sys.stderr.write(USAGE)
        return 2
    try:
        o = _opts(argv[1:])
    except ValueError:
        sys.stderr.write(USAGE)
        return 2
    path = o.get("--store")
    if not path:
        sys.stderr.write(USAGE)
        return 2
    now = float(o["--now"]) if o.get("--now") else None
    if argv[0] == "items":
        hour = o.get("--plan-hour", "06")
        out = items(path, _repos(o["--repo"]), cross=o.get("--cross-label") or "cross-repo",
                    hour=int(hour) if hour.isdigit() else 6, now=now)
        print(json.dumps(out, separators=(",", ":")))
        return 0
    if argv[0] == "stage":
        wake = o.get("--wake") or ""
        if not WAKE_RE.match(wake):
            sys.stderr.write("plans.py stage: --wake is the wake's id\n")
            return 2
        try:
            its = json.load(sys.stdin)
        except ValueError:
            sys.stderr.write("plans.py stage: the items on stdin are not JSON\n")
            return 1
        print(json.dumps(stage(path, wake, its if isinstance(its, list) else [], _repos(o["--repo"]), now=now),
                         separators=(",", ":")))
        return 0
    if argv[0] == "request":
        status, body = request(o.get("--text"), o.get("--by") or "cli", path=path)
        if status != 200:
            sys.stderr.write("crew planner request: %s\n" % body["error"])
            return 2 if status == 400 else 1
        print("planner: request %s stored — the planner reads it on its next wake" % body["ref"])
        return 0
    if argv[0] == "autonomy":
        if o.get("--set"):
            cls, _sep, level = o["--set"].partition("=")
            status, body = set_autonomy(cls, level, o.get("--by") or "cli", path=path)
            if status != 200:
                sys.stderr.write("crew planner autonomy: %s\n" % body["error"])
                return 2
        a = autonomy(path=path)
        if o.get("--json"):
            print(json.dumps(a, sort_keys=True))
        else:
            for k in CLASSES:
                print("  %-9s %s" % (k, a[k]))
            print("  %-9s propose (always: filing waits for the maintainer, #986)" % ESCALATION)
        return 0
    for line in show(path):
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
