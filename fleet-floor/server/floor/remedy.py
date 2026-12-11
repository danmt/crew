"""The bus type `remedy` (#994 part 2): the mechanic service's answer to a
diagnosis, posted on the issue by the engine as its App.

THE ASK. The mechanic runs as a service (shared/docs/role-services.md): its
MCP server (shared/bin/crew-mcp-mechanic.py) writes one message per answered
diagnosis to the mechanic user's own outbox:

    {"type": "remedy", "repo": "<home>", "ref": "issue/<n>",
     "action": "hold|restart|restage|drain|none", "target": "<box>",
     "lane": "<hold only>", "until": "<YYYY-MM-DDTHH:MMZ, hold only>",
     "line": "crew-action: ...", "body": "<the reason>", ...}

The bus accepts it only from the mechanic's SERVICE stream (bus.py `via`,
floor/services.py): the sender is the unix user whose own outbox it was read
from, never a box, so no box's agent and no other role sharing the host box
can post one.

WHAT THE ENGINE DOES, on the floor's one worker (maintain.Asks):

  1. Reads the message again, trusting none of the server's checks: the repo
     is the mechanic's home (the first entry of this chair fleet's
     repos.txt); the issue is one the host staged for the wake (its own copy,
     services.staged_path, never the box's); the action is in the
     vocabulary; the target is a box the host staged AND, read now, a member
     of a project fleet's roster (never a chair); a hold's lane and time
     (within the next 8 days) are well formed; the reason is plain text with
     no `crew-action:` line. The `crew-action:` line is rebuilt from those
     fields; the message's own `line` is never posted.
  2. Reads the issue with the App's token: open, labelled `needs-action`,
     not yet `remedied`. Anything else is refused (already answered, closed,
     not a diagnosis).
  3. Comments the reason ending in the rebuilt `crew-action:` line, marked
     with the message id (a restart that finds its own comment never posts
     a second), then labels the issue `remedied`, and `proposal` unless the
     host's MECHANIC_AUTONOMY is ring1: exactly what the mechanic box does
     today, so remedy_pass (shared/lib/host/sched.sh) runs it unchanged.
     An unreadable policy is read as propose: the remedy then waits for a
     person.
  4. Records the outcome (`remedy-outcome`) and the reply it owes in one
     transaction: `posted`, `refused` or `error`.

A floor restart drops nothing: accepted messages with no outcome are queued
again at start (`recover`); one older than RECOVER_S is answered `error`.
"""

import datetime
import json
import os
import re
import time

from floor import bus
from floor import engine
from floor import maintain
from floor import rerun
from floor import services

TYPE = "remedy"
ROLES = ("mechanic",)
REQUIRED = ("repo", "ref", "action", "body")
OUTCOME = "remedy-outcome"
ACTIONS = ("hold", "restart", "restage", "drain", "none")
LANE_RE = re.compile(r"\A[a-z][a-z-]{0,19}\Z")
WHEN_RE = re.compile(r"\A[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}Z\Z")
BOX_RE = re.compile(r"\A[a-z0-9][a-z0-9-]{0,62}\Z")
ACTION_LINE_RE = re.compile(r"^\s*crew-action\s*:", re.I | re.M)
REASON_MAX = 4000
HOLD_MAX_S = 8 * 86400
RECOVER_S = 86400
CHAIRS = ("planner", "sentinel", "mechanic")
LABEL_NEEDS = "needs-action"
LABEL_DONE = "remedied"
LABEL_PROPOSAL = "proposal"
MARKER = "<!-- crew-remedy %s -->"


def register():
    """The type in the bus's registry: the mechanic's service stream only."""
    bus.register_type(TYPE, ROLES, REQUIRED, via="service")


Refused = rerun.Refused


def _res(outcome, reason, **kw):
    out = {"outcome": outcome, "reason": reason, "spends": "none"}
    out.update(kw)
    return out


# --------------------------------------------------------------------------
# the host's own facts
# --------------------------------------------------------------------------

def home_repo():
    """The mechanic's home: the first entry of this chair fleet's repos.txt."""
    repos = maintain.fleet_repos()
    return repos[0] if repos else None


def staged(path=None):
    """The host's copy of the last staging: {"home", "issues": set, "boxes":
    set}, or Refused."""
    path = path or services.staged_path("mechanic")
    try:
        with open(path, encoding="utf-8") as f:
            js = json.load(f)
    except (OSError, ValueError):
        raise Refused("the host has no record of what it staged for the mechanic (%s)" % path)
    if not isinstance(js, dict):
        raise Refused("the host's record of the staging is not an object")
    issues = set()
    for d in js.get("diagnoses") or []:
        n = d.get("number") if isinstance(d, dict) else None
        if isinstance(n, int) and not isinstance(n, bool) and n > 0:
            issues.add(n)
    boxes = js.get("boxes")
    boxes = set(b for b in boxes if isinstance(b, str) and BOX_RE.match(b)) if isinstance(boxes, list) else set()
    return {"home": js.get("home") if isinstance(js.get("home"), str) else None, "issues": issues, "boxes": boxes}


def project_members():
    """{box: fleet id} for every project fleet's roster on this host (chairs
    excluded), read now."""
    from floor.fleets import list_fleets, roster_names
    out = {}
    for fid, d in list_fleets():
        if fid in CHAIRS:
            continue
        for b in roster_names(d):
            out.setdefault(b, fid)
    return out


def autonomy():
    """The host's MECHANIC_AUTONOMY: "ring1" or "propose" (also whenever the
    policy cannot be read: the remedy then waits for a person)."""
    try:
        from floor import policy
        snap = policy.snapshot()
        for k in snap.get("keys") or []:
            if isinstance(k, dict) and k.get("key") == "MECHANIC_AUTONOMY":
                return "ring1" if k.get("value") == "ring1" else "propose"
    except Exception:                                       # noqa: BLE001
        pass
    return "propose"


# --------------------------------------------------------------------------
# reading the message again
# --------------------------------------------------------------------------

def parse(msg, home, stage, members, now):
    """(issue, action line, reason, ask) from an accepted message, or
    Refused(kind=invalid). Every check the MCP server made is made again
    here, against the host's own facts."""
    if not home:
        raise Refused("the mechanic has no home repository (its repos.txt is empty)", "invalid")
    repo = msg.get("repo")
    if not isinstance(repo, str) or repo.lower() != home.lower():
        raise Refused("repo must be the mechanic's home, %s" % home, "invalid")
    if stage["home"] is None or stage["home"].lower() != home.lower():
        raise Refused("the host's staging names another home (%s)" % stage["home"], "invalid")
    item = maintain.parse_ref(msg.get("ref") if isinstance(msg.get("ref"), str) else "")
    if item is None or item[0] != "issue":
        raise Refused("ref must name an issue (issue/N)", "invalid")
    n = item[1]
    if n not in stage["issues"]:
        raise Refused("#%d is not a diagnosis the host staged" % n, "invalid")
    act = msg.get("action")
    if act not in ACTIONS:
        raise Refused("'%s' is not an action the host runs (%s)" % (act, ", ".join(ACTIONS)), "invalid")
    ask = {"repo": home, "issue": n, "action": act}
    if act == "none":
        for f in ("target", "lane", "until"):
            if f in msg:
                raise Refused("`none` takes no %s" % f, "invalid")
        line = "crew-action: none"
    else:
        target = msg.get("target")
        if not isinstance(target, str) or not BOX_RE.match(target):
            raise Refused("target must be a box name", "invalid")
        if target not in stage["boxes"]:
            raise Refused("'%s' is not a box the host staged" % target, "invalid")
        if target not in members:
            raise Refused("'%s' is no project fleet's member" % target, "invalid")
        ask["target"] = target
        if act == "hold":
            lane, when = msg.get("lane"), msg.get("until")
            if not isinstance(lane, str) or not LANE_RE.match(lane) or not isinstance(when, str) \
                    or not WHEN_RE.match(when):
                raise Refused("a hold reads: hold <target> <lane> until <YYYY-MM-DDTHH:MMZ>", "invalid")
            try:
                t = datetime.datetime.strptime(when, "%Y-%m-%dT%H:%MZ").replace(tzinfo=datetime.timezone.utc)
            except ValueError:
                raise Refused("'%s' is not a time" % when, "invalid")
            if not now < t.timestamp() < now + HOLD_MAX_S:
                raise Refused("the hold's time must be within the next 8 days", "invalid")
            line = "crew-action: hold %s %s until %s" % (target, lane, when)
            ask.update({"lane": lane, "until": when})
        else:
            if "lane" in msg or "until" in msg:
                raise Refused("only a hold takes a lane and a time", "invalid")
            line = "crew-action: %s %s" % (act, target)
    reason = msg.get("body")
    if not isinstance(reason, str) or not reason.strip():
        raise Refused("the reason (body) must say why, in plain text", "invalid")
    if len(reason) > REASON_MAX:
        raise Refused("the reason is %d characters; at most %d" % (len(reason), REASON_MAX), "invalid")
    if ACTION_LINE_RE.search(reason):
        raise Refused("the reason may not carry a `crew-action:` line", "invalid")
    if any(ord(c) < 32 and c not in "\n\t" for c in reason) or "<!--" in reason:
        raise Refused("the reason may not carry control characters or an HTML comment", "invalid")
    ask["line"] = line
    return n, line, reason.strip(), ask


# --------------------------------------------------------------------------
# the post, as the App
# --------------------------------------------------------------------------

def _gh(method, path, token, body=None):
    try:
        return engine._request(method, path, bearer=token, body=body)
    except engine.EngineError:
        return 0, None


def _failed(st):
    return "error" if st == 0 or st >= 500 else "refused"


def post(repo, n, line, reason, msg_id, mode, gh=None, token_of=None):
    """Comment and label REPO#N as the App. Returns the outcome dict."""
    gh = gh or _gh
    try:
        tok = (token_of or engine.repo_token)(repo)
    except engine.EngineError as e:
        raise Refused(str(e), "error")
    if not tok:
        raise Refused("the engine has no GitHub App, so it cannot post the remedy", "error")
    token = tok["token"]
    st, issue = gh("GET", "/repos/%s/issues/%d" % (repo, n), token)
    if st != 200 or not isinstance(issue, dict):
        raise Refused("#%d could not be read (%s)" % (n, st), _failed(st))
    if issue.get("pull_request"):
        raise Refused("#%d is a pull request, not a diagnosis" % n)
    labels = [(lb or {}).get("name") for lb in issue.get("labels") or [] if isinstance(lb, dict)]
    if issue.get("state") != "open":
        raise Refused("#%d is closed" % n)
    marker = MARKER % msg_id
    mine = False
    if LABEL_DONE in labels or LABEL_NEEDS not in labels:
        # Our own comment already there (a restart between the comment and
        # the label) is this remedy, half done: finish it. Anything else is
        # someone else's answer.
        mine = _has_marker(gh, repo, n, token, marker)
        if not mine:
            raise Refused("#%d is %s" % (n, "already remedied" if LABEL_DONE in labels else "not labelled %s" % LABEL_NEEDS))
    if not mine and not _has_marker(gh, repo, n, token, marker):
        body = "%s\n\n%s\n%s" % (reason, marker, line)
        st, _js = gh("POST", "/repos/%s/issues/%d/comments" % (repo, n), token, {"body": body})
        if st != 201:
            raise Refused("the comment could not be posted on #%d (%s)" % (n, st), _failed(st))
    want = [LABEL_DONE] + ([] if mode == "ring1" else [LABEL_PROPOSAL])
    st, _js = gh("POST", "/repos/%s/issues/%d/labels" % (repo, n), token, {"labels": want})
    if st != 200:
        raise Refused("the comment is on #%d, but %s could not be labelled (%s)" % (n, ", ".join(want), st), "error")
    return _res("posted", "commented `%s` on #%d and labelled it %s" % (line, n, ", ".join(want)), labels=want)


def _has_marker(gh, repo, n, token, marker):
    for page in range(1, 11):
        st, js = gh("GET", "/repos/%s/issues/%d/comments?per_page=100&page=%d" % (repo, n, page), token)
        if st != 200 or not isinstance(js, list):
            raise Refused("#%d's comments could not be read (%s)" % (n, st), _failed(st))
        if any(marker in ((c or {}).get("body") or "") for c in js):
            return True
        if len(js) < 100:
            return False
    return False


# --------------------------------------------------------------------------
# the service
# --------------------------------------------------------------------------

def handle(box, msg_id, msg, path=None, now=None, home=None, stage=None, members=None, mode=None, gh=None,
           token_of=None):
    """One remedy, end to end. Returns the outcome dict (also recorded and
    replied), or None when it was already answered. Never raises for what
    the message or GitHub did."""
    if rerun.answered(box, msg_id, path, kind=OUTCOME):
        return None
    now = time.time() if now is None else now
    ask = {}
    try:
        n, line, reason, ask = parse(msg if isinstance(msg, dict) else {},
                                     home_repo() if home is None else home,
                                     staged() if stage is None else stage,
                                     project_members() if members is None else members, now)
        res = post(ask["repo"], n, line, reason, msg_id, autonomy() if mode is None else mode, gh=gh,
                   token_of=token_of)
    except Refused as e:
        res = _res("refused" if e.kind == "invalid" else e.kind, str(e))
    except Exception as e:                                  # noqa: BLE001
        res = _res("error", "%s: %s" % (type(e).__name__, e))
    rerun.record(box, msg_id, res, ask, path=path, kind=OUTCOME, mtype=TYPE, fields=(), keep=())
    return res


def _job(box, msg_id, msg, handler):
    def job():
        res = handler(box, msg_id, msg)
        if res is None:
            return "%s's remedy %s was already answered" % (box, msg_id)
        return "remedy %s from %s: %s — %s" % (msg_id, box, res["outcome"], res.get("reason") or "")
    return job


def on_message(box, mtype, msg, msg_id=None, asks=None, handler=None):
    """The bus's accept hook: a `remedy` is queued on the engine's one worker
    (maintain.Asks), answered there. Anything else is not ours."""
    if mtype != TYPE or not isinstance(msg, dict) or not msg_id:
        return False
    asks = asks or maintain.asks()
    return asks.submit(("remedy", box, msg_id), _job(box, msg_id, msg, handler or handle),
                       "%s's remedy %s" % (box, msg_id))


def recover(asks=None, handler=None, path=None, now=None):
    """At the floor's start: every accepted remedy with no outcome yet is
    queued again; one older than RECOVER_S is answered `error` (the staging
    it answered is long gone). Returns the number queued."""
    from floor import store as fleet_store
    now = time.time() if now is None else now
    conn = fleet_store.connect(path)
    try:
        rows = conn.execute(
            "SELECT e.at, e.box, e.msg_id, e.payload FROM events e WHERE e.kind='bus-message' AND e.type=?"
            " AND e.verdict='accepted' AND NOT EXISTS (SELECT 1 FROM events o WHERE o.kind=?"
            " AND o.box=e.box AND o.msg_id=e.msg_id) ORDER BY e.seq", (TYPE, OUTCOME)).fetchall()
    finally:
        conn.close()
    oldest = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - RECOVER_S))
    asks = asks or maintain.asks()
    handler = handler or handle
    queued = 0
    for r in rows:
        try:
            msg = json.loads(r["payload"] or "{}")
        except ValueError:
            msg = None
        if r["at"] < oldest or not isinstance(msg, dict):
            rerun.record(r["box"], r["msg_id"], _res("error", "not answered before the floor restarted, and "
                                                              "older than a day: the wake's staging is gone"),
                         {}, path=path, kind=OUTCOME, mtype=TYPE, fields=(), keep=())
            continue
        asks.submit(("remedy", r["box"], r["msg_id"]), _job(r["box"], r["msg_id"], msg, handler),
                    "%s's remedy %s" % (r["box"], r["msg_id"]))
        queued += 1
    return queued


# The host's switch: whether this floor collects the mechanic service at all.
def enabled(config_dir=None):
    return bool(services.configured(config_dir))
