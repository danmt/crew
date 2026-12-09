"""The bus type `rerun` (#985 PR 2): a builder asks the engine to rerun a red
check its own PR's head cannot rerun alone.

THE ASK. A builder that judges a failed run to be infrastructure, and cannot
start the rerun itself (rerunning a fork PR's run needs `actions: write` in
the base repository, which no fleet identity holds), posts its evidence
comment on the PR, opening `🔁 rerun owed at head <full-sha>` as ceremony's
BUILDER.md asks, then posts the ask through its outbox:

    crew-post.sh rerun --repo OWNER/NAME --ref pr/N --set head=<sha> --set run=<run id>

The bus accepts it only from a member whose roles include `builder` (the
sender is the box the host read it from, never a field), with every field.

WHAT THE ENGINE DOES, in the floor's one worker (maintain.Asks), in order:

  1. Reads the ask: a repository of this fleet, a pull request, a head
     (7-40 hex) and a run id. A malformed ask is refused and costs nothing.
  2. Rate limits, from the event log: at most BOX_PER_HOUR asks a box an
     hour, PR_PER_DAY asks a pull request a day, and one answered ask a head.
     A looping builder spends its own allowance, never Actions minutes.
  3. Refuses what is not the engine's to do: a repository not on
     `driver=crew` (its Actions rerun service answers the label there), a
     pull request the sender did not open, a run that is not at that head,
     a sender whose GitHub login the host does not know.
  4. Under the repository's maintain lock (the one ceremony-maintain takes,
     so the timer's pass never services the same ask beside it), puts
     `rerun-owed` on the pull request if the builder has not, and runs the
     pinned ceremony's own `actions/ci-rerun/ci-rerun.sh` with the App's
     token. ACTOR is the sender's login: gate 1 holds by construction, and
     the script still measures it. The script checks gates 2-4 (head
     unmoved since the evidence, the run's conclusion `failure`, the run on
     its first attempt), reruns the failed jobs, removes the label, and
     posts its marker comment on the PR.
  5. Records the outcome in the event log (`rerun-outcome`) and replies to
     the sender's inbox in the same transaction: `started`, `refused` (with
     the gate, 1-4, when ceremony's gates refused) or `error`.

An engine rerun posts no `ci-rerun / service` check run: the stale
housekeeping evidence #982 taught head-checks to drop never arises from it,
and the rerun's newer attempt supersedes the failure under head-checks'
newest-per-check rule.
"""

import fcntl
import json
import os
import re
import subprocess
import time

from floor import bus
from floor import engine
from floor import maintain

TYPE = "rerun"
LABEL = "rerun-owed"
ROLES = ("builder",)
REQUIRED = ("repo", "ref", "head", "run")
BOX_PER_HOUR = 4
PR_PER_DAY = 3
RUN_TIMEOUT_S = 180
LOCK_WAIT_S = 120
HEAD_RE = re.compile(r"\A[0-9a-f]{7,40}\Z")
RUN_RE = re.compile(r"\A[1-9][0-9]{0,19}\Z")
# ceremony's names for its gates (ci-rerun.sh service_decision), and their
# numbers in its doctrine.
GATES = {"actor": 1, "head": 2, "verdict": 3, "allowance": 4}
GATE_WORDS = {1: "the asker is not a fleet identity in labels.conf",
              2: "the head moved since the evidence, or no evidence comment names it",
              3: "the run did not conclude failure",
              4: "the run is past its first attempt"}
# ci-rerun.sh's comment marker for a rerun it started (its STARTED_MARKER).
STARTED_MARKER = "\U0001f501 rerun started at head "
# What ci-rerun.sh logs (its `log` lines): the outcome is read from these.
STARTED_RE = re.compile(r"^ci-rerun: started attempt (\d+) of (.*) \(run (\d+)\) at ([0-9a-f]+)", re.M)
REFUSED_RE = re.compile(r"^ci-rerun: refused at ([0-9a-f]*): gate (\w+)", re.M)
# Outcomes that count toward the limits: the ones the engine spent work on.
# A refused-before-work ask (malformed, limited) does not, or a looping
# builder would lengthen its own lockout without bound.
SPENT = ("started", "refused", "error")


def register():
    """The type in the bus's registry: builders only, every field required."""
    bus.register_type(TYPE, ROLES, REQUIRED)


class Refused(Exception):
    """The engine will not act; the reason is the reply."""

    def __init__(self, reason, kind="engine", gate=None):
        Exception.__init__(self, reason)
        self.kind = kind
        self.gate = gate


# --------------------------------------------------------------------------
# the ask
# --------------------------------------------------------------------------

def parse(msg, repos):
    """(repo, pr, head, run) from an accepted message, or Refused(kind=invalid)."""
    repo = msg.get("repo")
    if not isinstance(repo, str) or not maintain.RE_REPO.match(repo):
        raise Refused("repo must be OWNER/NAME", "invalid")
    if repo.lower() not in [r.lower() for r in repos]:
        raise Refused("%s is not a repository of this fleet" % repo, "invalid")
    item = maintain.parse_ref(msg.get("ref") if isinstance(msg.get("ref"), str) else "")
    if item is None or item[0] == "issue":
        raise Refused("ref must name a pull request (pr/N)", "invalid")
    head = str(msg.get("head") or "").strip().lower()
    if not HEAD_RE.match(head):
        raise Refused("head must be the commit SHA the evidence names (7-40 hex)", "invalid")
    run = str(msg.get("run") or "").strip()
    if not RUN_RE.match(run):
        raise Refused("run must be the failed run's id (digits)", "invalid")
    return repo, item[1], head, int(run)


def _same_head(a, b):
    a, b = (a or "").lower(), (b or "").lower()
    return bool(a) and bool(b) and (a.startswith(b) or b.startswith(a))


def recent(conn, now):
    """The last day's rerun outcomes from the event log, oldest first."""
    since = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - 86400))
    out = []
    for r in conn.execute("SELECT at, box, verdict, payload FROM events WHERE kind='rerun-outcome' AND at >= ?"
                          " ORDER BY seq", (since,)):
        try:
            p = json.loads(r["payload"] or "{}")
        except ValueError:
            p = {}
        out.append({"at": r["at"], "box": r["box"], "outcome": r["verdict"], "repo": p.get("repo"),
                    "pr": p.get("pr"), "head": p.get("head")})
    return out


def limited(rows, box, repo, pr, head, now):
    """Why this ask is over a limit, or None."""
    hour = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - 3600))
    spent = [r for r in rows if r["outcome"] in SPENT]
    same_pr = [r for r in spent if (r["repo"] or "").lower() == repo.lower() and r["pr"] == pr]
    for r in same_pr:
        if r["outcome"] in ("started", "refused") and _same_head(r["head"], head):
            return "this head was already answered (%s at %s): one rerun ask a head" % (r["outcome"], r["at"])
    if len([r for r in spent if r["box"] == box and r["at"] >= hour]) >= BOX_PER_HOUR:
        return "this box asked %d reruns in the last hour, the most it may" % BOX_PER_HOUR
    if len(same_pr) >= PR_PER_DAY:
        return "#%d had %d rerun asks in the last day, the most it may" % (pr, PR_PER_DAY)
    return None


# --------------------------------------------------------------------------
# the service
# --------------------------------------------------------------------------

def _gh(method, path, token, body=None):
    """(status, json); status 0 when GitHub could not be reached."""
    try:
        return engine._request(method, path, bearer=token, body=body)
    except engine.EngineError:
        return 0, None


class _RepoLock:
    """The repository's maintain lock, flock'd, as ceremony-maintain's
    `--lock` takes it: no pass services the same ask beside this one."""

    def __init__(self, repo, wait=None):
        self.path = maintain._path("locks", maintain.repo_key(repo) + ".lock")
        self.wait = LOCK_WAIT_S if wait is None else wait

    def __enter__(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        self.fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)
        end = time.time() + self.wait
        while True:
            try:
                fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return self
            except OSError:
                if time.time() > end:
                    os.close(self.fd)
                    raise Refused("the repository's maintain lock was held for %ds; ask again" % self.wait, "error")
                time.sleep(0.2)

    def __exit__(self, *exc):
        try:
            fcntl.flock(self.fd, fcntl.LOCK_UN)
        finally:
            os.close(self.fd)


def prepare(repo):
    """(token record, settings, ceremony dir, tree) for REPO, or Refused."""
    try:
        tok = engine.repo_token(repo)
    except engine.EngineError as e:
        raise Refused(str(e))
    if tok is None:
        raise Refused("the engine has no GitHub App, so it cannot rerun anything")
    try:
        s = maintain.settings(repo, tok["token"])
    except maintain.Refused as e:
        raise Refused(str(e))
    except engine.EngineError as e:
        raise Refused(str(e), "error")
    if s["driver"] != "crew":
        raise Refused("%s is driver=%s: its Actions rerun service answers `%s` there — set the label with "
                      "your evidence comment (BUILDER.md)" % (repo, s["driver"], LABEL))
    try:
        cdir = maintain.ensure_ceremony(s["pin"])
    except maintain.Refused as e:
        raise Refused(str(e))
    return tok, s, cdir, maintain.write_tree(repo, s["conf"])


def outcome_of(rc, out):
    """{"outcome", "gate", "reason", "attempt", "rerun"} from ci-rerun.sh's
    exit and output."""
    m = STARTED_RE.search(out)
    if m:
        return {"outcome": "started", "gate": None, "attempt": int(m.group(1)), "rerun": int(m.group(3)),
                "reason": "attempt %s of %s (run %s) started" % (m.group(1), m.group(2), m.group(3))}
    m = REFUSED_RE.search(out)
    if m:
        gate = GATES.get(m.group(2))
        return {"outcome": "refused", "gate": gate, "attempt": None, "rerun": None,
                "reason": "gate %s (%s): %s; ceremony's comment on the PR says what would service it"
                          % (gate or m.group(2), m.group(2), GATE_WORDS.get(gate, "refused"))}
    if rc != 0 and ("%s could not be removed" % LABEL in out or "the start comment could not be posted" in out):
        # The rerun-failed-jobs POST came first and succeeded; only the
        # bookkeeping after it failed.
        return {"outcome": "started", "gate": None, "attempt": None, "rerun": None,
                "reason": "the rerun started, but ceremony's bookkeeping after it failed (%s)"
                          % ("the label was not removed" if "could not be removed" in out
                             else "no start comment was posted")}
    last = [ln for ln in out.splitlines() if ln.strip()][-1:] or ["no output"]
    return {"outcome": "error", "gate": None, "attempt": None, "rerun": None,
            "reason": "ci-rerun.sh exited %s: %s" % (rc, last[0][:300])}


def service(repo, pr, head, run, actor, prepare_fn=None, gh=None, timeout=None):
    """Run the pinned ceremony's ci-rerun.sh for one ask. Returns the
    outcome dict; raises Refused for what the engine will not try."""
    gh = gh or _gh
    tok, _s, cdir, tree = (prepare_fn or prepare)(repo)
    script = os.path.join(cdir, "actions", "ci-rerun", "ci-rerun.sh")
    if not os.path.isfile(script):
        raise Refused("ceremony %s has no actions/ci-rerun/ci-rerun.sh" % _s.get("pin"))
    st, pull = gh("GET", "/repos/%s/pulls/%d" % (repo, pr), tok["token"])
    if st != 200 or not isinstance(pull, dict):
        raise Refused("#%d could not be read (%s)" % (pr, st), "error" if st == 0 or st >= 500 else "engine")
    now_head = ((pull.get("head") or {}).get("sha") or "")
    if not _same_head(now_head, head):
        raise Refused("#%d's head is %s, not %s: the head moved, so the evidence no longer holds (gate 2)"
                      % (pr, now_head[:12] or "?", head[:12]), gate=2)
    author = ((pull.get("user") or {}).get("login") or "")
    if author.lower() != actor.lower():
        raise Refused("#%d is %s's, not yours (%s): a builder asks reruns for its own pull requests"
                      % (pr, author or "someone else", actor))
    st, wr = gh("GET", "/repos/%s/actions/runs/%d" % (repo, run), tok["token"])
    if st != 200 or not isinstance(wr, dict):
        raise Refused("run %d could not be read in %s (%s)" % (run, repo, st), "error" if st == 0 or st >= 500 else "engine")
    if not _same_head(wr.get("head_sha"), head):
        raise Refused("run %d is at %s, not at the head you named (%s)" % (run, (wr.get("head_sha") or "?")[:12], head[:12]))
    with _RepoLock(repo):
        # Read again under the lock: a pass that held it may have serviced a
        # label the builder set itself (ceremony-maintain's step_rerun), and
        # a second service at that head would only be refused at gate 4 with
        # a second comment on the PR.
        st, comments = gh("GET", "/repos/%s/issues/%d/comments?per_page=100&since=%s"
                          % (repo, pr, wr.get("created_at") or "1970-01-01T00:00:00Z"), tok["token"])
        if st != 200 or not isinstance(comments, list):
            raise Refused("#%d's comments could not be read (%s)" % (pr, st), "error")
        for c in comments:
            first = ((c or {}).get("body") or "").split("\n", 1)[0]
            if first.startswith(STARTED_MARKER) and head[:7] in first:
                raise Refused("a rerun already started at this head (ceremony's comment on #%d)" % pr)
        st, pull = gh("GET", "/repos/%s/pulls/%d" % (repo, pr), tok["token"])
        if st != 200 or not isinstance(pull, dict):
            raise Refused("#%d could not be read (%s)" % (pr, st), "error")
        # ci-rerun.sh removes the label once the rerun starts, and fails when
        # it is not there to remove: a builder that posted its evidence but
        # not the label is still served. A label the engine set is taken off
        # again when nothing answered it, so the timer's pass never services
        # it as the App's own ask.
        names = [(lb or {}).get("name") for lb in (pull.get("labels") or [])]
        added = LABEL not in names
        if added:
            st, _js = gh("POST", "/repos/%s/issues/%d/labels" % (repo, pr), tok["token"], {"labels": [LABEL]})
            if st not in (200, 201):
                raise Refused("`%s` could not be set on #%d (%s)" % (LABEL, pr, st), "error")
        env = maintain.child_env(tok)
        env.update({"REPO": repo, "PR_NUMBER": str(pr), "ACTOR": actor, "EVENT_LABEL": LABEL,
                    "LABELS_CONF": os.path.join(tree, ".github", "labels.conf"),
                    "SELF_WORKFLOW": "housekeeping"})
        proc = subprocess.Popen(["bash", script], env=env, cwd=tree, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, start_new_session=True)
        limit = RUN_TIMEOUT_S if timeout is None else timeout
        try:
            out, _ = proc.communicate(timeout=limit)
            rc = proc.returncode
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, 9)
            except OSError:
                proc.kill()
            out, _ = proc.communicate()
            rc = 124
            out = (out or "") + "\nci-rerun.sh killed after %ds\n" % limit
        res = outcome_of(rc, out or "")
        if added and res["outcome"] == "error":
            gh("DELETE", "/repos/%s/issues/%d/labels/%s" % (repo, pr, LABEL), tok["token"])
    if res["outcome"] == "started" and res["rerun"] not in (None, run):
        res["reason"] += "; the run ceremony's gates chose is %d, not the %d you named" % (res["rerun"], run)
    return res


# --------------------------------------------------------------------------
# the handler: an accepted message in, an outcome recorded and replied
# --------------------------------------------------------------------------

def _login_of(box):
    """The sender's GitHub login: the pool's gh entry, then its stored identity."""
    try:
        from floor import panel
        from floor.pool import pool_snapshot
        return panel._logins(pool_snapshot()).get(box) or ""
    except Exception:                                       # noqa: BLE001
        return ""


def reply_body(msg_id, res, ask):
    body = {"re": msg_id, "type": TYPE, "outcome": res["outcome"], "gate": res.get("gate"),
            "reason": (res.get("reason") or "")[:600], "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    for k in ("repo", "pr", "head", "run"):
        if ask.get(k) is not None:
            body[k] = ask[k]
    text = json.dumps(body, sort_keys=True)
    while not bus.reply_fits(text):
        body["reason"] = body["reason"][: len(body["reason"]) // 2]
        text = json.dumps(body, sort_keys=True)
    return text


def record(box, msg_id, res, ask, path=None):
    """The outcome in the event log and the reply it owes, in one
    transaction: exactly once on (rerun-outcome, box, message id)."""
    from floor import store as fleet_store
    text = reply_body(msg_id, res, ask)
    payload = json.dumps(dict(ask, gate=res.get("gate"), attempt=res.get("attempt"), rerun=res.get("rerun")),
                         sort_keys=True)
    conn = fleet_store.connect(path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        try:
            conn.execute("INSERT OR IGNORE INTO events(at, kind, box, roles, msg_id, type, verdict, reason, payload)"
                         " VALUES(?, 'rerun-outcome', ?, NULL, ?, ?, ?, ?, ?)",
                         (fleet_store.now_iso(), box, msg_id, TYPE, res["outcome"], res.get("reason"), payload))
            conn.execute("INSERT OR IGNORE INTO bus_replies(box, name, body, created_at) VALUES(?,?,?,?)",
                         (box, msg_id + ".reply", text, fleet_store.now_iso()))
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    finally:
        conn.close()
    return text


def handle(box, msg_id, msg, repos=None, login_of=None, service_fn=None, path=None, now=None):
    """One rerun ask, end to end. Returns the outcome dict (also recorded and
    replied). Never raises for what the ask or GitHub did."""
    from floor import store as fleet_store
    now = time.time() if now is None else now
    ask = {}
    try:
        repo, pr, head, run = parse(msg, maintain.fleet_repos() if repos is None else repos)
        ask = {"repo": repo, "pr": pr, "head": head, "run": run}
        conn = fleet_store.connect(path)
        try:
            why = limited(recent(conn, now), box, repo, pr, head, now)
        finally:
            conn.close()
        if why:
            raise Refused(why, "limited")
        actor = (login_of or _login_of)(box)
        if not actor:
            raise Refused("the host does not know %s's GitHub login (its gh pool entry or identity)" % box)
        res = (service_fn or service)(repo, pr, head, run, actor)
    except Refused as e:
        # Refused before ceremony's gates ran: `refused` when the engine
        # decided it, `error` when something failed. A malformed or limited
        # ask is said as refused and recorded apart, so it counts toward no
        # limit.
        outcome = {"engine": "refused", "error": "error", "invalid": "invalid", "limited": "limited"}[e.kind]
        res = {"outcome": outcome, "gate": e.gate, "attempt": None, "rerun": None, "reason": str(e)}
    except Exception as e:                                  # noqa: BLE001
        res = {"outcome": "error", "gate": None, "attempt": None, "rerun": None,
               "reason": "%s: %s" % (type(e).__name__, e)}
    shown = dict(res)
    if shown["outcome"] in ("invalid", "limited"):
        shown["reason"] = "%s: %s" % (shown["outcome"], shown["reason"])
        shown["outcome"] = "refused"
    record(box, msg_id, dict(res, reason=shown["reason"]), ask, path=path)
    return shown


def on_message(box, mtype, msg, msg_id=None, asks=None, handler=None):
    """The bus's accept hook: a `rerun` ask is queued on the engine's one
    worker (maintain.Asks), answered there. Anything else is not ours."""
    if mtype != TYPE or not isinstance(msg, dict) or not msg_id:
        return False
    asks = asks or maintain.asks()
    handler = handler or handle
    ask = {k: msg.get(k) for k in ("repo", "ref") if isinstance(msg.get(k), str)}

    def job():
        res = handler(box, msg_id, msg)
        return "%s %s: rerun from %s %s — %s" % (ask.get("repo", "?"), ask.get("ref", "?"), box,
                                                  res["outcome"], res.get("reason") or "")
    return asks.submit(("rerun", box, msg_id), job, "%s's rerun %s" % (box, msg_id))
