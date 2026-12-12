"""The bus type `ask` (#1016): a judgment role asks the operator to decide.

THE ASK. A member with a judgment role (ROLES: planner, sentinel, mechanic,
maintainer, triage, quarantine; builders keep needs-human) posts:

    crew-post.sh ask --ref issue/12 \\
      --set context='Two slices both claim the auth refactor.' \\
      --set question='Which slice keeps it?' \\
      --json options='[{"id":"a","label":"Slice 3","consequence":"slice 5 waits a week"},
                       {"id":"b","label":"Slice 5","consequence":"slice 3 is re-drafted"}]' \\
      --set recommended=a --set why='Slice 3 is already half built.' \\
      [--set expires=2026-12-14T09:00Z --set default=a]

The bus takes it from a box stream or a role service's own stream (bus.py
`via`), from those roles only, and checks it whole (`check`, run inside the
bus's judge): every field bounded and one line (the context two), no control
or format character, 2-3 options with distinct ids, `recommended` and
`default` among them, `expires` a time at least MIN_WINDOW_S after the host reads it and within
MAX_EXPIRY_S of the member's `posted_at`, a
`default` only with an `expires`, and no field the type does not name. A
refusal is stored and replied as every bus refusal is. An accepted ask is
answered at once (`admit`, one transaction) with `<id>.reply` `{"outcome":
"open"}`, so a member that waits for its reply learns the ask stands, or
`refused` when that member already holds OPEN_MAX open asks. A host that died
before admitting one admits it at the floor's next start (`recover`).

THE STORE. The event log is the store: an open ask is a `bus-message` row of
type `ask`, accepted, with no `ask-answer` row for the same (box, id). Needs
you (floor/queue.py) lists every open ask of every fleet's store
(`needs_items`).

THE ANSWER. `answer()` (the floor's POST /api/queue/answer, `crew queue
answer`) takes `{option: id}` or `{text: ...}` (the operator's own words, at
most TEXT_MAX characters) and, in ONE transaction of the ask's store, appends
the `ask-answer` event (who, when, what, how) and owes the member
`inbox/new/<id>.answer`. The bus delivers it the next time the member's
watcher is up, so a member that is asleep gets it when it wakes.

EXPIRY. The host tick (`ask_pass`, shared/lib/host/sched.sh, `ask.py
expire`) answers every open ask whose `expires` has passed and that names a
`default` with that default, by "default"; one with no default stays open
(the needs-ruling rule, #967). EXACTLY ONCE, and race-safe against a person
answering at the same moment: both paths take the store's write lock (BEGIN
IMMEDIATE), look for an answer, and append one under UNIQUE(kind, box,
msg_id). Whoever commits first is the answer; the other finds it and
appends nothing.

TRUST. The operator's words are trusted: they go to the member as written.
What the member wrote (context, question, labels, consequences, why) is
data: it never reaches a terminal or a log raw (no control or format
character passes the check), Needs you carries it under `ask` with
`untrusted: true` for whatever renders it, and `fence()` renders it for a
comment or a log as remedy.py fences a reason: a code block longer than any
run of backticks in it, so nothing in it renders.

Stdlib only, like the rest of the floor.
"""

import datetime
import json
import os
import re
import sys
import time
import unicodedata

if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from floor import bus                                       # noqa: E402
from floor import store as fleet_store                      # noqa: E402

TYPE = "ask"
ROLES = ("planner", "sentinel", "mechanic", "maintainer", "triage", "quarantine")
REQUIRED = ("context", "question", "options", "recommended", "why")
ANSWER = "ask-answer"
OPTION_ID_RE = re.compile(r"\A[a-z0-9][a-z0-9_-]{0,23}\Z")
WHEN_RE = re.compile(r"\A[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}Z\Z")
REPO_RE = re.compile(r"\A[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]{1,100}\Z")
# Each member-written field: (most characters, most lines).
LIMITS = {"context": (400, 2), "question": (200, 1), "why": (200, 1), "ref": (120, 1),
          "label": (60, 1), "consequence": (160, 1)}
OPTIONS_MIN, OPTIONS_MAX = 2, 3
MAX_EXPIRY_S = 30 * 86400
# The least time an ask leaves the operator, on the host's clock when it
# reads the ask.
MIN_WINDOW_S = 15 * 60
# How far a box's clock may run ahead of the host's: a `posted_at` further
# in the future than this is not believed.
SKEW_S = 600
POSTED_RE = re.compile(r"\A[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z\Z")
# The operator's words: at most this many characters, and the whole answer
# must fit the bus's reply cap (bus.REPLY_MAX_BYTES, UTF-8 bytes).
TEXT_MAX = 1000
# Open asks one member may hold at once; one past it is refused with a reply.
OPEN_MAX = 5
# What a message may carry: the ask's own fields, crew-post.sh's stamps, the
# bus's repo, and the sender-like fields the bus ignores (never read here).
ALLOWED = set(REQUIRED) | {"type", "id", "posted_at", "repo", "ref", "expires", "default"} | set(bus.SENDER_FIELDS)
OPTION_KEYS = {"id", "label", "consequence"}


def register():
    """The type in the bus's registry: the judgment roles, from a box or a
    role service's own stream, checked whole."""
    bus.register_type(TYPE, ROLES, REQUIRED, via=("box", "service"), check=check)


# --------------------------------------------------------------------------
# the check, inside the bus's judge
# --------------------------------------------------------------------------

def _text(name, v):
    """A reason the member-written field NAME (value V) is refused, or ""."""
    most, lines = LIMITS[name]
    if not isinstance(v, str) or not v.strip():
        return "%s must be non-empty text" % name
    if len(v) > most:
        return "%s is %d characters; at most %d" % (name, len(v), most)
    if v.count("\n") >= lines:
        return "%s is at most %d line%s" % (name, lines, "" if lines == 1 else "s")
    for c in v:
        if c != "\n" and unicodedata.category(c) in ("Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp"):
            return "%s may not carry a control or format character (U+%04X)" % (name, ord(c))
    return ""


def _when(v):
    """The epoch of a YYYY-MM-DDTHH:MMZ, or None."""
    if not isinstance(v, str) or not WHEN_RE.match(v):
        return None
    try:
        return datetime.datetime.strptime(v, "%Y-%m-%dT%H:%MZ").replace(tzinfo=datetime.timezone.utc).timestamp()
    except ValueError:
        return None


def _posted(v, now):
    """The epoch the member posted at: its `posted_at`, or NOW when it
    carries none; None when it is malformed or past NOW + SKEW_S."""
    if v is None:
        return now
    if not isinstance(v, str) or not POSTED_RE.match(v):
        return None
    try:
        at = datetime.datetime.strptime(v, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc).timestamp()
    except ValueError:
        return None
    return at if at <= now + SKEW_S else None


def check(msg, now=None):
    """None when MSG is a well-formed ask, else the reason it is refused."""
    now = time.time() if now is None else now
    extra = sorted(k for k in msg if k not in ALLOWED)
    if extra:
        return "ask takes no %s" % ", ".join("%a" % k for k in extra[:5])
    for f in ("context", "question", "why"):
        why = _text(f, msg.get(f))
        if why:
            return why
    if "ref" in msg:
        why = _text("ref", msg["ref"])
        if why:
            return why
    if "repo" in msg and not REPO_RE.match(msg["repo"] or ""):
        return "repo must be owner/name"
    opts = msg.get("options")
    if not isinstance(opts, list) or not OPTIONS_MIN <= len(opts) <= OPTIONS_MAX:
        return "options must be a list of %d to %d entries" % (OPTIONS_MIN, OPTIONS_MAX)
    ids = []
    for i, o in enumerate(opts):
        if not isinstance(o, dict) or set(o) != OPTION_KEYS:
            return "option %d must be exactly {id, label, consequence}" % (i + 1)
        if not isinstance(o["id"], str) or not OPTION_ID_RE.match(o["id"]):
            return "option %d's id must be lowercase letters, digits, '-' or '_' (at most 24)" % (i + 1)
        if o["id"] in ids:
            return "option ids must be distinct ('%s' twice)" % o["id"]
        ids.append(o["id"])
        for f in ("label", "consequence"):
            why = _text(f, o[f])
            if why:
                return "option %s: %s" % (o["id"], why)
    if msg.get("recommended") not in ids:
        return "recommended must be one of the option ids (%s)" % ", ".join(ids)
    if "expires" in msg:
        at = _when(msg["expires"])
        if at is None:
            return "expires must be a time, YYYY-MM-DDTHH:MMZ"
        # The upper bound is measured from when the member posted it (crew
        # post's posted_at), so a box that slept with the ask in its outbox
        # cannot stretch it past MAX_EXPIRY_S.
        base = _posted(msg.get("posted_at"), now)
        if base is None:
            return "posted_at must be a time, YYYY-MM-DDTHH:MM:SSZ, not ahead of the host's clock"
        if not base < at <= base + MAX_EXPIRY_S:
            return "expires must be within %d days after the ask was posted" % (MAX_EXPIRY_S // 86400)
        # And a real window on the host's own clock: a posted_at the box
        # backdated (or an ask that slept past its time) never lands as an
        # ask the operator let lapse.
        if at < now + MIN_WINDOW_S:
            return "expires must be at least %d minutes after the host reads the ask" % (MIN_WINDOW_S // 60)
    if "default" in msg:
        if "expires" not in msg:
            return "a default needs an expires: it is what happens when the ask expires"
        if msg["default"] not in ids:
            return "default must be one of the option ids (%s)" % ", ".join(ids)
    return None


# --------------------------------------------------------------------------
# rendering member text safely
# --------------------------------------------------------------------------

def fence(text):
    """TEXT as a fenced code block longer than any run of backticks in it,
    so nothing in it renders (remedy.render's rule)."""
    text = str(text)
    run = max([len(m) for m in re.findall(r"`+", text)] or [0])
    f = "`" * max(3, run + 1)
    return "%stext\n%s\n%s" % (f, text, f)


def render(ask, answer=None):
    """An ask, and its answer when there is one, as markdown for a comment or
    a thread: the member's words fenced whole, the operator's as written."""
    lines = ["**Ask** from `%s` (%s), in the member's words (shown as written, never rendered):" %
             (ask.get("box", "?"), ask.get("id", "?")), "", fence(json.dumps(ask.get("ask") or {}, indent=1,
                                                                             ensure_ascii=False))]
    if answer:
        lines += ["", "**Answer** by %s at %s (%s): %s" % (answer.get("by") or "?", answer.get("at") or "?",
                                                         answer.get("how") or "?",
                                                         ("option `%s`" % answer["option"]) if answer.get("option")
                                                         else answer.get("text") or "")]
    return "\n".join(lines)


# --------------------------------------------------------------------------
# the store
# --------------------------------------------------------------------------

def stores():
    """[(fleet id, store path)] for every fleet store on this host that
    exists: CREW_FLOOR_STORE alone when a suite names one."""
    explicit = os.environ.get("CREW_FLOOR_STORE")
    if explicit:
        return [("", explicit)] if os.path.exists(explicit) else []
    from floor.fleets import list_fleets
    from floor.roster import CONFIG_DIR
    dirs = list_fleets() or ([("", CONFIG_DIR)] if CONFIG_DIR else [])
    out = []
    for fid, d in dirs:
        p = os.path.join(d, "store", "fleet.sqlite")
        if os.path.exists(p):
            out.append((fid, p))
    return out


# An ask is OPEN once admitted (its `.reply` says `open`) and until it has an
# answer. One stored and not yet admitted is nobody's to see, answer or
# default: admit() may still refuse it.
ADMITTED_SQL = ("EXISTS (SELECT 1 FROM bus_replies r WHERE r.box=e.box AND r.name=e.msg_id || '.reply'"
                " AND json_extract(r.body, '$.outcome')='open')")
OPEN_SQL = ("SELECT e.at, e.box, e.roles, e.msg_id, e.payload FROM events e WHERE e.kind='bus-message'"
            " AND e.type=? AND e.verdict='accepted' AND " + ADMITTED_SQL + " AND NOT EXISTS (SELECT 1 FROM"
            " events a WHERE a.kind=? AND a.box=e.box AND a.msg_id=e.msg_id)")


def _row(fid, r):
    try:
        msg = json.loads(r["payload"] or "{}")
    except ValueError:
        msg = {}
    msg = msg if isinstance(msg, dict) else {}
    ask = {k: msg[k] for k in ("context", "question", "options", "recommended", "why", "ref", "repo", "expires",
                               "default") if k in msg}
    return {"fleet": fid, "box": r["box"], "roles": r["roles"] or "", "id": r["msg_id"], "at": r["at"], "ask": ask}


def open_asks(paths=None):
    """Every open ask, oldest first: [{fleet, box, roles, id, at, ask}]."""
    out = []
    for fid, p in (paths if paths is not None else stores()):
        conn = fleet_store.connect(p, readonly=True)
        try:
            for r in conn.execute(OPEN_SQL + " ORDER BY e.seq", (TYPE, ANSWER)):
                out.append(_row(fid, r))
        finally:
            conn.close()
    return out


def needs_items(paths=None, now=None):
    """Needs you's open asks (floor/queue.py). The member's words ride under
    `ask`, marked untrusted: whatever draws them escapes them."""
    now = time.time() if now is None else now
    items = []
    for a in open_asks(paths):
        q = a["ask"]
        exp = _when(q.get("expires"))
        items.append({"source": "ask", "kind": "ask", "ref": "%s:%s" % (a["box"], a["id"]), "repo": q.get("repo", ""),
                      "title": q.get("question", ""), "url": "", "at": a["at"], "actions": ["answer"],
                      "from": a["box"], "fleet": a["fleet"], "roles": a["roles"], "ask": q, "untrusted": True,
                      "untrusted_fields": ["title", "ask", "markdown"],
                      "expired": exp is not None and exp <= now, "markdown": render(a)})
    return items


def state(ref, paths=None):
    """"open", "answered" (or refused), "pending" (stored, not yet
    admitted), or None: what REF (`<box>:<id>`) names among the asks."""
    parsed = parse_ref(ref)
    if parsed is None:
        return None
    box, mid = parsed
    for _fid, p in (paths if paths is not None else stores()):
        conn = fleet_store.connect(p, readonly=True)
        try:
            if not conn.execute("SELECT 1 FROM events WHERE kind='bus-message' AND type=? AND verdict='accepted'"
                                " AND box=? AND msg_id=?", (TYPE, box, mid)).fetchone():
                continue
            if conn.execute("SELECT 1 FROM events WHERE kind=? AND box=? AND msg_id=?", (ANSWER, box, mid)).fetchone():
                return "answered"
            if conn.execute("SELECT 1 FROM events e WHERE e.kind='bus-message' AND e.box=? AND e.msg_id=? AND "
                            + ADMITTED_SQL, (box, mid)).fetchone():
                return "open"
            return "pending"
        finally:
            conn.close()
    return None


def parse_ref(ref):
    """(box, msg id) from a Needs-you ref `<box>:<id>`, or None."""
    box, sep, mid = str(ref or "").rpartition(":")
    if not sep or not box or not bus.MSG_ID_RE.match(mid):
        return None
    return box, mid


def answer_body(mid, choice, text, by, at, how, label=None):
    body = {"re": mid, "type": ANSWER, "option": choice, "text": text, "by": by, "at": at, "how": how}
    if label is not None:
        body["label"] = label
    return json.dumps(body, sort_keys=True, ensure_ascii=False)


class Answered(Exception):
    pass


def _resolve(path, box, mid, choice, text, by, how, now=None):
    """Append the answer and owe the member its `.answer`, in one
    transaction under the store's write lock. Returns the answer dict.
    Raises KeyError (no such open ask), Answered (answered first by someone
    else), ValueError (an option the ask does not offer; a reply too long)."""
    at = fleet_store.now_iso(now)
    conn = fleet_store.connect(path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        try:
            r = conn.execute("SELECT e.payload, " + ADMITTED_SQL + " AS admitted FROM events e"
                             " WHERE e.kind='bus-message' AND e.type=? AND e.verdict='accepted' AND e.box=?"
                             " AND e.msg_id=?", (TYPE, box, mid)).fetchone()
            if r is None:
                raise KeyError(mid)
            have = conn.execute("SELECT verdict, payload FROM events WHERE kind=? AND box=? AND msg_id=?",
                                (ANSWER, box, mid)).fetchone()
            if have is not None:
                raise Answered(have["payload"] or "")
            if not r["admitted"]:
                # Stored, not yet admitted: admit() may still refuse it.
                raise KeyError(mid)
            msg = json.loads(r["payload"] or "{}")
            label = None
            if choice is not None:
                labels = {o.get("id"): o.get("label") for o in msg.get("options") or [] if isinstance(o, dict)}
                if choice not in labels:
                    raise ValueError("'%s' is not one of this ask's options (%s)" % (choice, ", ".join(labels)))
                label = labels[choice]
            body = answer_body(mid, choice, text, by, at, how, label)
            if not bus.reply_fits(body):
                raise ValueError("the answer is too long for the member's inbox: %d bytes of UTF-8 with its "
                                 "envelope, at most %d" % (len(body.encode("utf-8")), bus.REPLY_MAX_BYTES))
            ans = {"option": choice, "text": text, "by": by, "at": at, "how": how}
            cur = conn.execute("INSERT OR IGNORE INTO events(at, kind, box, roles, msg_id, type, verdict, reason,"
                               " payload) VALUES(?, ?, ?, NULL, ?, ?, ?, NULL, ?)",
                               (at, ANSWER, box, mid, TYPE, "defaulted" if how == "expired" else "answered",
                                json.dumps(ans, sort_keys=True)))
            if cur.rowcount != 1:
                raise Answered("")
            conn.execute("INSERT OR IGNORE INTO bus_replies(box, name, body, created_at) VALUES(?,?,?,?)",
                         (box, mid + ".answer", body, at))
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    finally:
        conn.close()
    return ans


def _find(box, mid, paths):
    for fid, p in paths:
        conn = fleet_store.connect(p, readonly=True)
        try:
            if conn.execute("SELECT 1 FROM events WHERE kind='bus-message' AND type=? AND verdict='accepted'"
                            " AND box=? AND msg_id=?", (TYPE, box, mid)).fetchone():
                return p
        finally:
            conn.close()
    return None


def answer(ref, actor, option=None, text=None, paths=None, now=None, fleet=None):
    """(status, body): the operator's answer to the open ask REF
    (`<box>:<id>`), `option` (an id it offers) or `text` (their own words,
    at most TEXT_MAX characters and the bus's reply cap in UTF-8 bytes),
    never both. FLEET (the Needs-you item's `fleet`) names the store it is
    in; without it, the first store holding that box's ask."""
    parsed = parse_ref(ref)
    if parsed is None:
        return 400, {"ok": False, "error": "an ask's ref is <box>:<message id>"}
    if (option is None) == (text is None):
        return 400, {"ok": False, "error": "answer with exactly one of option or text"}
    if option is not None and (not isinstance(option, str) or not OPTION_ID_RE.match(option)):
        return 400, {"ok": False, "error": "option is an option id"}
    if text is not None:
        if not isinstance(text, str) or not text.strip():
            return 400, {"ok": False, "error": "text must be non-empty"}
        text = text.strip()
        if len(text) > TEXT_MAX:
            return 400, {"ok": False, "error": "text is %d characters; at most %d" % (len(text), TEXT_MAX)}
    box, mid = parsed
    paths = paths if paths is not None else stores()
    if fleet:
        paths = [(f, p) for f, p in paths if f == fleet]
    path = _find(box, mid, paths)
    if path is None:
        return 404, {"ok": False, "error": "no ask %s" % ref}
    try:
        ans = _resolve(path, box, mid, option, text, actor or "an operator", "operator", now)
    except KeyError:
        return 404, {"ok": False, "error": "no ask %s" % ref}
    except Answered as e:
        return 409, {"ok": False, "error": "ask %s was already answered" % ref, "answer": _load(str(e))}
    except ValueError as e:
        return 400, {"ok": False, "error": str(e)}
    return 200, {"ok": True, "ref": ref, "answer": ans}


def _load(s):
    try:
        return json.loads(s)
    except ValueError:
        return None


def expire(paths=None, now=None, dry=False):
    """The host tick's pass: every open ask past its `expires` that names a
    `default` is answered with it, by "default". One without a default stays
    open. Returns [(ref, outcome)]: "defaulted", "already answered", or
    "would default" (DRY)."""
    now = time.time() if now is None else now
    out = []
    for fid, p in (paths if paths is not None else stores()):
        for a in open_asks([(fid, p)]):
            q = a["ask"]
            exp = _when(q.get("expires"))
            if exp is None or exp > now or not q.get("default"):
                continue
            ref = "%s:%s" % (a["box"], a["id"])
            if dry:
                out.append((ref, "would default to %s" % q["default"]))
                continue
            try:
                _resolve(p, a["box"], a["id"], q["default"], None, "default", "expired", now)
                out.append((ref, "defaulted to %s" % q["default"]))
            except Answered:
                out.append((ref, "already answered"))
            except (KeyError, ValueError) as e:
                out.append((ref, "not defaulted: %s" % e))
    return out


# --------------------------------------------------------------------------
# the bus's accept hook
# --------------------------------------------------------------------------

def admit(box, msg_id, path=None, now=None):
    """An accepted ask's first answer, once, in one transaction: `open`
    (`<id>.reply`), or `refused` when its member already holds OPEN_MAX open
    asks (recorded as its `ask-answer`, so it is never listed or defaulted).
    Returns the outcome, or None when it was already given."""
    at = fleet_store.now_iso(now)
    conn = fleet_store.connect(path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        try:
            # Already admitted, or already answered (it stands as it is: no
            # second, contradicting reply).
            if conn.execute("SELECT 1 FROM bus_replies WHERE box=? AND name=?", (box, msg_id + ".reply")).fetchone() \
                    or conn.execute("SELECT 1 FROM events WHERE kind=? AND box=? AND msg_id=?",
                                    (ANSWER, box, msg_id)).fetchone():
                conn.execute("COMMIT")
                return None
            held = conn.execute(OPEN_SQL.replace("SELECT e.at, e.box, e.roles, e.msg_id, e.payload", "SELECT COUNT(*)")
                                + " AND e.box=? AND e.msg_id<>?", (TYPE, ANSWER, box, msg_id)).fetchone()[0]
            if held >= OPEN_MAX:
                outcome, reason = "refused", "you already hold %d open asks; wait for an answer first" % held
                conn.execute("INSERT OR IGNORE INTO events(at, kind, box, roles, msg_id, type, verdict, reason, payload)"
                             " VALUES(?, ?, ?, NULL, ?, ?, 'refused', ?, NULL)", (at, ANSWER, box, msg_id, TYPE, reason))
            else:
                outcome, reason = "open", ""
            body = {"re": msg_id, "type": TYPE, "outcome": outcome, "at": at}
            if reason:
                body["reason"] = reason
            conn.execute("INSERT OR IGNORE INTO bus_replies(box, name, body, created_at) VALUES(?,?,?,?)",
                         (box, msg_id + ".reply", json.dumps(body, sort_keys=True), at))
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    finally:
        conn.close()
    return outcome


def on_message(box, mtype, msg, msg_id=None, path=None):
    """The bus's accept hook: an accepted ask is admitted (`admit`).
    Anything else is not ours."""
    if mtype != TYPE or not msg_id:
        return False
    admit(box, msg_id, path=path)
    return True


def recover(paths=None):
    """At the floor's start: every accepted ask the host stored but never
    admitted (it died between the commit and the hook) is admitted now.
    Returns how many."""
    n = 0
    for _fid, p in (paths if paths is not None else stores()):
        if not os.path.exists(p):
            continue
        conn = fleet_store.connect(p, readonly=True)
        try:
            rows = conn.execute("SELECT e.box, e.msg_id FROM events e WHERE e.kind='bus-message' AND e.type=?"
                                " AND e.verdict='accepted' AND NOT EXISTS (SELECT 1 FROM bus_replies r WHERE"
                                " r.box=e.box AND r.name=e.msg_id || '.reply') ORDER BY e.seq", (TYPE,)).fetchall()
        finally:
            conn.close()
        for r in rows:
            if admit(r["box"], r["msg_id"], path=p):
                n += 1
    return n


def main(argv):
    """`ask.py expire [--dry] [--store ID=PATH]...`: the host tick's pass
    (ask_pass), one line per ask it touched."""
    if argv[:1] != ["expire"]:
        sys.stderr.write("usage: ask.py expire [--dry] [--store ID=PATH]...\n")
        return 2
    dry, paths, named, args = False, [], False, argv[1:]
    while args:
        if args[0] == "--dry":
            dry, args = True, args[1:]
        elif args[0] == "--store" and len(args) > 1 and "=" in args[1]:
            fid, p = args[1].split("=", 1)
            named = True
            if os.path.exists(p):
                paths.append((fid, p))
            args = args[2:]
        else:
            sys.stderr.write("usage: ask.py expire [--dry] [--store ID=PATH]...\n")
            return 2
    for ref, what in expire(paths if named else None, dry=dry):
        print("ask %s: %s" % (ref, what))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
