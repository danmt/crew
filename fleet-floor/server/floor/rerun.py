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
  2. Rate limits, from the event log (see SPENDS below).
  3. Refuses what is not the engine's to do: a sender whose GitHub login the
     host's credential pool does not name (a box's own word is never taken),
     a repository not on `driver=crew`, a pull request the sender did not
     open, a head that moved, and a named run that is not a first-attempt
     `failure` of a pull-request workflow at that head, or is a release,
     deploy or housekeeping workflow.
  4. Under the repository's maintain lock (the one ceremony-maintain takes),
     reads the PR again: a rerun ceremony already started at this head (its
     marker, from a Bot or the App only), the author's evidence comment, and
     the run ceremony's gates would pick (the same rule as ci-rerun.sh's
     pick_run). Unless that run is the named one, nothing runs. Then it puts
     `rerun-owed` on the PR if the builder has not, and runs the pinned
     ceremony's own `actions/ci-rerun/ci-rerun.sh` with the App's token.
     ACTOR is the sender's login: gate 1 holds by construction, and the
     script still measures it. A label the engine set is taken off again
     whatever the script did, unless the script started the rerun and took
     it off itself, so the timer's pass never services it as the App's ask.
  5. Records the outcome in the event log (`rerun-outcome`) and replies to
     the sender's inbox in the same transaction: `started`, `refused` (with
     the gate, 1-4, when a gate refused) or `error`.

SPENDS. What an outcome costs, recorded with it:
  - `head`: a rerun started, or gate 4 (the run is past its first attempt).
    Only these count toward one answered ask per head and PR_PER_DAY asks a
    pull request a day. Both are reached only after the pull request was
    shown to be the sender's, so no builder can spend another's allowance.
  - `box`: everything else the engine did work for (its own refusals, the
    retryable gates 2 and 3 — no evidence yet, a run still in flight — and
    errors). These count only toward the sender's BOX_PER_HOUR.
  - `none`: a malformed or limited ask.

An engine rerun posts no `ci-rerun / service` check run: the stale
housekeeping evidence #982 taught head-checks to drop never arises from it,
and the rerun's newer attempt supersedes the failure under head-checks'
latest-generation rule.

A floor restart drops nothing: asks accepted and not yet answered are read
back from the event log at start (`recover`).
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
RECOVER_S = 86400
MAX_PAGES = 30
SELF_WORKFLOW = "housekeeping"
HEAD_RE = re.compile(r"\A[0-9a-f]{7,40}\Z")
RUN_RE = re.compile(r"\A[1-9][0-9]{0,19}\Z")
# The events a pull request's own checks run on.
PR_EVENTS = ("pull_request", "pull_request_target")
# Workflows the engine never reruns for a builder, by name or file: what
# ships, deploys or keeps the board is not a pull request's check. The stems
# match anywhere, in any case: a false refusal ("membership-tests" holds
# "ship") costs a builder one rerun by hand, a false accept reruns a release.
DENIED_WORKFLOW_RE = re.compile(r"release|deploy|publish|pages|housekeeping|ship|\bcd\b", re.I)
# ceremony's names for its gates (ci-rerun.sh service_decision), and their
# numbers in its doctrine.
GATES = {"actor": 1, "head": 2, "verdict": 3, "allowance": 4}
GATE_WORDS = {1: "the asker is not a fleet identity in labels.conf",
              2: "the head moved since the evidence, or no evidence comment names it",
              3: "the run did not conclude failure",
              4: "the run is past its first attempt"}
# ci-rerun.sh's markers: the evidence a builder posts, and the comment it
# posts for a rerun it started.
OWED_MARKER = "\U0001f501 rerun owed at head "
STARTED_MARKER = "\U0001f501 rerun started at head "
# What ci-rerun.sh logs (its `log` lines): the outcome is read from these.
STARTED_RE = re.compile(r"^ci-rerun: started attempt (\d+) of (.*) \(run (\d+)\) at ([0-9a-f]+)", re.M)
REFUSED_RE = re.compile(r"^ci-rerun: refused at ([0-9a-f]*): gate (\w+)", re.M)
NOT_REMOVED = "%s could not be removed" % LABEL
NO_START_COMMENT = "the start comment could not be posted"


def register():
    """The type in the bus's registry: builders only, every field required."""
    bus.register_type(TYPE, ROLES, REQUIRED)


class Refused(Exception):
    """The engine will not act; the reason is the reply. KIND is the outcome
    (refused | error | invalid | limited); SPENDS what it costs."""

    def __init__(self, reason, kind="refused", gate=None, spends=None):
        Exception.__init__(self, reason)
        self.kind = kind
        self.gate = gate
        self.spends = spends or ("none" if kind in ("invalid", "limited") else "box")


def _res(outcome, reason, gate=None, spends="box", attempt=None, rerun=None):
    return {"outcome": outcome, "gate": gate, "reason": reason, "spends": spends, "attempt": attempt,
            "rerun": rerun}


# --------------------------------------------------------------------------
# the ask, and the limits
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
                    "pr": p.get("pr"), "head": p.get("head"), "spends": p.get("spends") or "none"})
    return out


def limited(rows, box, repo, pr, head, now):
    """Why this ask is over a limit, or None. Only `head` outcomes count for
    the pull request and its head; `head` and `box` outcomes count for the
    sender's hour."""
    hour = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - 3600))
    same_pr = [r for r in rows if r["spends"] == "head"
               and (r["repo"] or "").lower() == repo.lower() and r["pr"] == pr]
    for r in same_pr:
        if _same_head(r["head"], head):
            return "this head was already answered (%s at %s): one rerun a head" % (r["outcome"], r["at"])
    if len([r for r in rows if r["box"] == box and r["spends"] in ("head", "box") and r["at"] >= hour]) >= BOX_PER_HOUR:
        return "this box asked %d reruns in the last hour, the most it may" % BOX_PER_HOUR
    if len(same_pr) >= PR_PER_DAY:
        return "#%d had %d reruns in the last day, the most it may" % (pr, PR_PER_DAY)
    return None


# --------------------------------------------------------------------------
# GitHub reads
# --------------------------------------------------------------------------

def _gh(method, path, token, body=None):
    """(status, json); status 0 when GitHub could not be reached."""
    try:
        return engine._request(method, path, bearer=token, body=body)
    except engine.EngineError:
        return 0, None


def _failed(st):
    return "error" if st == 0 or st >= 500 else "refused"


def _pages(gh, path, token, what):
    """Every item of a list endpoint, 100 a page, at most MAX_PAGES."""
    out = []
    for page in range(1, MAX_PAGES + 1):
        st, js = gh("GET", "%s%sper_page=100&page=%d" % (path, "&" if "?" in path else "?", page), token)
        if st != 200 or not isinstance(js, list):
            raise Refused("%s could not be read (%s)" % (what, st), "error")
        out.extend(js)
        if len(js) < 100:
            return out
    return out


def _marker_head(first, marker):
    """The SHA a marker line names (ceremony's parse: backtick, case, the hex
    run, 7-40 long), or ""."""
    if not first.startswith(marker):
        return ""
    rest = first[len(marker):].lstrip("`").lower()
    m = re.match(r"[0-9a-f]*", rest)
    sha = m.group(0) if m else ""
    return sha if 7 <= len(sha) <= 40 else ""


def started_here(comments, head, app_login):
    """A rerun-started marker naming HEAD from a Bot or the App (ceremony's
    rerun_ask rule: no commenter can make one), or None."""
    me = (app_login or "").lower()
    for c in comments:
        user = (c or {}).get("user") or {}
        by = (user.get("login") or "").lower()
        if not (user.get("type") == "Bot" or (me and (by == me or by == me + "[bot]"))):
            continue
        sha = _marker_head(((c or {}).get("body") or "").split("\n", 1)[0].rstrip("\r"), STARTED_MARKER)
        if sha and _same_head(sha, head):
            return c
    return None


def evidence(comments, author):
    """(named head, cutoff) from the PR author's comments, newest marker
    wins, as ci-rerun.sh's evidence_named_head and evidence_marker_time read
    them."""
    named, cutoff = "", ""
    for c in comments:
        if ((c or {}).get("user") or {}).get("login") != author:
            continue
        first = ((c or {}).get("body") or "").split("\n", 1)[0].rstrip("\r")
        if first.startswith(OWED_MARKER):
            named, cutoff = _marker_head(first, OWED_MARKER), c.get("created_at") or ""
    return named, cutoff


def pick_run(runs, cutoff, self_name=SELF_WORKFLOW):
    """The run ci-rerun.sh's pick_run chooses: the newest (by start) run at
    the head, not this service's own workflow, created before the evidence,
    that did not succeed (an unconcluded run included); or None."""
    cands = []
    for r in runs:
        if self_name and r.get("name") == self_name:
            continue
        made = r.get("created_at") or r.get("run_started_at") or ""
        if cutoff and not (made and made < cutoff):
            continue
        if r.get("conclusion") == "success":
            continue
        cands.append(r)
    # jq's `sort_by(...) | reverse`, exactly: a stable ascending sort, then
    # reversed, so among runs started in the same second the one LAST in the
    # API's order wins (sort(reverse=True) would keep the first).
    cands.sort(key=lambda r: r.get("run_started_at") or r.get("created_at") or "")
    cands.reverse()
    return cands[0] if cands else None


def check_run(wr, head, run):
    """Refused unless the named run is one the engine reruns for a builder."""
    if not _same_head(wr.get("head_sha"), head):
        raise Refused("run %d is at %s, not at the head you named (%s)"
                      % (run, (wr.get("head_sha") or "?")[:12], head[:12]))
    if wr.get("event") not in PR_EVENTS:
        raise Refused("run %d was triggered by %s, not by the pull request: only its own checks are rerun"
                      % (run, wr.get("event") or "an unknown event"))
    name = wr.get("name") or ""
    path = os.path.basename(wr.get("path") or "")
    if DENIED_WORKFLOW_RE.search(name) or DENIED_WORKFLOW_RE.search(path):
        raise Refused("run %d is the %s workflow (%s): release, deploy and housekeeping runs are never "
                      "rerun for a builder" % (run, wr.get("name") or "?", wr.get("path") or "?"))
    if wr.get("status") != "completed" or wr.get("conclusion") != "failure":
        raise Refused("run %d is %s, not a concluded failure: ask again once it fails"
                      % (run, wr.get("conclusion") or wr.get("status") or "in flight"), gate=3)
    if wr.get("run_attempt") != 1:
        raise Refused("run %d is on attempt %s: one rerun a head, and it was spent"
                      % (run, wr.get("run_attempt")), gate=4, spends="head")


# --------------------------------------------------------------------------
# the service
# --------------------------------------------------------------------------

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
                    raise Refused("the repository's maintain lock was held for %ss; ask again" % self.wait, "error")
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
        raise Refused(str(e), "error")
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


def outcome_of(rc, out, run):
    """The outcome dict from ci-rerun.sh's exit and output, for the named RUN."""
    m = STARTED_RE.search(out)
    if m:
        chosen = int(m.group(3))
        if chosen != run:
            # Checked against pick_run before the script ran; a run that
            # appeared between that read and the script's is said, never
            # called the rerun that was asked for.
            return _res("error", "ceremony started run %d (%s), not the run %d you named: read both before "
                                 "asking again" % (chosen, m.group(2), run), spends="head", rerun=chosen)
        return _res("started", "attempt %s of %s (run %s) started" % (m.group(1), m.group(2), m.group(3)),
                    spends="head", attempt=int(m.group(1)), rerun=chosen)
    if rc != 0 and (NOT_REMOVED in out or NO_START_COMMENT in out):
        # The rerun-failed-jobs POST came first and succeeded; only the
        # bookkeeping after it failed.
        # Which run it reran is not in the output: `verify` has the service
        # read the runs again before anything is called started.
        res = _res("error", "a rerun started, but ceremony's bookkeeping after it failed (%s), and which run it "
                            "reran is not known" % ("the label was not removed" if NOT_REMOVED in out
                                                    else "no start comment was posted"), spends="head")
        res["verify"] = True
        return res
    m = REFUSED_RE.search(out)
    if m:
        gate = GATES.get(m.group(2))
        return _res("refused", "gate %s (%s): %s%s" % (gate or m.group(2), m.group(2), GATE_WORDS.get(gate, "refused"),
                                                      "; ceremony's comment on the PR says more" if rc == 0
                                                      else "; ceremony could not post its comment"),
                    gate=gate, spends="head" if gate == 4 else "box")
    last = [ln for ln in out.splitlines() if ln.strip()][-1:] or ["no output"]
    return _res("error", "ci-rerun.sh exited %s: %s" % (rc, last[0][:300]))


def rerun_seen(gh, repo, head, run, token, res, before):
    """After a start whose log line is missing: the run whose attempt rose
    at HEAD since BEFORE (the runs read under the lock, before the script).
    The named run is `started`; another, or none readable, stays `error`
    (spends the head either way). A run already past attempt 1 before the
    script ran (a human's rerun) is not one ceremony touched."""
    st, js = gh("GET", "/repos/%s/actions/runs?head_sha=%s&per_page=100" % (repo, head), token)
    runs = (js or {}).get("workflow_runs") if st == 200 and isinstance(js, dict) else None
    if not isinstance(runs, list):
        return res
    was = {r.get("id"): r.get("run_attempt") for r in before if isinstance(r.get("run_attempt"), int)}
    again = [r for r in runs if isinstance(r.get("run_attempt"), int) and r.get("id") in was
             and r["run_attempt"] > was[r.get("id")]]
    if any(r.get("id") == run for r in again):
        return _res("started", "run %d is on attempt 2 (ceremony's bookkeeping after the start failed: %s)"
                    % (run, res["reason"].split("(", 1)[1].split(")", 1)[0]), spends="head", rerun=run)
    if again:
        other = again[0]
        return _res("error", "ceremony reran run %s (%s), not the run %d you named"
                    % (other.get("id"), other.get("name") or "?", run), spends="head", rerun=other.get("id"))
    return res


def _run_script(script, env, tree, timeout):
    proc = subprocess.Popen(["bash", script], env=env, cwd=tree, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, start_new_session=True)
    try:
        out, _ = proc.communicate(timeout=timeout)
        return proc.returncode, out or ""
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, 9)
        except OSError:
            proc.kill()
        out, _ = proc.communicate()
        return 124, (out or "") + "\nci-rerun.sh killed after %ds\n" % timeout


def service(repo, pr, head, run, actor, prepare_fn=None, gh=None, timeout=None, mark=None):
    """Run the pinned ceremony's ci-rerun.sh for one ask. Returns the
    outcome dict; raises Refused for what the engine will not try. MARK,
    when given, is called before the engine sets the label: the record a
    restart reads to take a label off that a crash left."""
    gh = gh or _gh
    tok, s, cdir, tree = (prepare_fn or prepare)(repo)
    token = tok["token"]
    script = os.path.join(cdir, "actions", "ci-rerun", "ci-rerun.sh")
    if not os.path.isfile(script):
        raise Refused("ceremony %s has no actions/ci-rerun/ci-rerun.sh" % s.get("pin"))

    def read_pull():
        st, pull = gh("GET", "/repos/%s/pulls/%d" % (repo, pr), token)
        if st != 200 or not isinstance(pull, dict):
            raise Refused("#%d could not be read (%s)" % (pr, st), _failed(st))
        author = ((pull.get("user") or {}).get("login") or "")
        if author.lower() != actor.lower():
            raise Refused("#%d is %s's, not yours (%s): a builder asks reruns for its own pull requests"
                          % (pr, author or "someone else", actor))
        now_head = ((pull.get("head") or {}).get("sha") or "")
        if not _same_head(now_head, head):
            raise Refused("#%d's head is %s, not %s: the head moved, so the evidence no longer holds"
                          % (pr, now_head[:12] or "?", head[:12]), gate=2)
        return pull, author, now_head

    _pull, author, now_head = read_pull()
    st, wr = gh("GET", "/repos/%s/actions/runs/%d" % (repo, run), token)
    if st != 200 or not isinstance(wr, dict):
        raise Refused("run %d could not be read in %s (%s)" % (run, repo, st), _failed(st))
    check_run(wr, now_head, run)

    with _RepoLock(repo):
        # Read again under the lock: a pass that held it may have serviced a
        # label the builder set itself (ceremony-maintain's step_rerun).
        comments = _pages(gh, "/repos/%s/issues/%d/comments" % (repo, pr), token, "#%d's comments" % pr)
        if started_here(comments, now_head, tok.get("actor")):
            raise Refused("a rerun already started at this head (ceremony's comment on #%d)" % pr)
        named, cutoff = evidence(comments, author)
        if not named or not _same_head(named, now_head):
            raise Refused("no comment of yours opens with `%s<full-sha>` naming %s: post the evidence, then ask "
                          "again" % (OWED_MARKER, now_head[:12]) if not named else
                          "your newest evidence names %s, not the head %s: evidence this head, then ask again"
                          % (named[:12], now_head[:12]), gate=2)
        st, runs = gh("GET", "/repos/%s/actions/runs?head_sha=%s&per_page=100" % (repo, now_head), token)
        if st != 200 or not isinstance(runs, dict):
            raise Refused("the runs at %s could not be read (%s)" % (now_head[:12], st), "error")
        chosen = pick_run(runs.get("workflow_runs") or [], cutoff)
        if chosen is None:
            raise Refused("no run at %s before your evidence failed: nothing to rerun" % now_head[:12], gate=3)
        if chosen.get("id") != run:
            raise Refused("ceremony's gates would pick run %s (%s, %s), the newest unsuccessful run before your "
                          "evidence, not run %d: ask for that run, or wait for it to conclude"
                          % (chosen.get("id"), chosen.get("name") or "?", chosen.get("conclusion") or "in flight",
                             run), gate=3 if chosen.get("conclusion") is None else None)
        pull, _a, now_head = read_pull()
        names = [(lb or {}).get("name") for lb in (pull.get("labels") or [])]
        added = LABEL not in names
        if added:
            if mark:
                mark(repo, pr)
            st, _js = gh("POST", "/repos/%s/issues/%d/labels" % (repo, pr), token, {"labels": [LABEL]})
            if st not in (200, 201):
                raise Refused("`%s` could not be set on #%d (%s)" % (LABEL, pr, st), "error")
        res, out = None, ""
        try:
            env = maintain.child_env(tok)
            env.update({"REPO": repo, "PR_NUMBER": str(pr), "ACTOR": actor, "EVENT_LABEL": LABEL,
                        "LABELS_CONF": os.path.join(tree, ".github", "labels.conf"),
                        "SELF_WORKFLOW": SELF_WORKFLOW})
            rc, out = _run_script(script, env, tree, RUN_TIMEOUT_S if timeout is None else timeout)
            res = outcome_of(rc, out, run)
            if res.pop("verify", False):
                res = rerun_seen(gh, repo, now_head, run, token, res, runs.get("workflow_runs") or [])
        finally:
            # The label goes when the script did not take it off itself: one
            # the engine set and nothing serviced, or one a started rerun's
            # bookkeeping failed to remove. Never a label the builder set and
            # a refusal left standing (ceremony's D4).
            clean_start = res is not None and res["outcome"] == "started"
            if (added and not clean_start) or (NOT_REMOVED in out):
                gh("DELETE", "/repos/%s/issues/%d/labels/%s" % (repo, pr, LABEL), token)
    return res


# --------------------------------------------------------------------------
# the handler: an accepted message in, an outcome recorded and replied
# --------------------------------------------------------------------------

def _login_of(box):
    """The sender's GitHub login from the host's credential pool (its gh
    entry's members), never from anything the box wrote; "" when unknown."""
    try:
        from floor.pool import pool_snapshot
        snap = pool_snapshot()
    except Exception:                                       # noqa: BLE001
        return ""
    return logins_from_pool(snap).get(box, "")


def logins_from_pool(snap):
    out = {}
    if not isinstance(snap, dict) or snap.get("error"):
        return out
    for e in snap.get("entries") or []:
        if e.get("service") != "gh" or not e.get("login"):
            continue
        for m in e.get("members") or []:
            if m.get("box"):
                out[m["box"]] = e["login"]
    return out


def reply_body(msg_id, res, ask, mtype=TYPE, fields=("gate",)):
    """The reply's JSON: the outcome, its reason, FIELDS of the outcome and
    the ask's own facts, clipped to the bus's reply cap. Shared by every
    acting type (floor/merge.py too)."""
    body = {"re": msg_id, "type": mtype, "outcome": res["outcome"],
            "reason": (res.get("reason") or "")[:600], "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    for f in fields:
        body[f] = res.get(f)
    for k in ("repo", "pr", "head", "run"):
        if ask.get(k) is not None:
            body[k] = ask[k]
    text = json.dumps(body, sort_keys=True)
    while not bus.reply_fits(text):
        body["reason"] = body["reason"][: len(body["reason"]) // 2]
        text = json.dumps(body, sort_keys=True)
    return text


def mark_label(box, msg_id, repo, pr, path=None):
    """The engine is about to set `rerun-owed` for this ask (event log,
    `rerun-label`): until the ask's outcome is recorded, a restart takes it
    off again (`recover`)."""
    from floor import store as fleet_store
    conn = fleet_store.connect(path)
    try:
        conn.execute("INSERT OR IGNORE INTO events(at, kind, box, roles, msg_id, type, verdict, reason, payload)"
                     " VALUES(?, 'rerun-label', ?, NULL, ?, ?, 'set', NULL, ?)",
                     (fleet_store.now_iso(), box, msg_id, TYPE, json.dumps({"repo": repo, "pr": pr})))
    finally:
        conn.close()


def clear_label(repo, pr, gh=None):
    """Take `rerun-owed` off REPO#PR as the App (404 is fine: it is off)."""
    tok = engine.repo_token(repo)
    if not tok:
        raise Refused("the engine has no GitHub App", "error")
    st, _js = (gh or _gh)("DELETE", "/repos/%s/issues/%d/labels/%s" % (repo, pr, LABEL), tok["token"])
    if st not in (200, 204, 404):
        raise Refused("`%s` could not be removed from #%d (%s)" % (LABEL, pr, st), "error")


def answered(box, msg_id, path=None, kind="rerun-outcome"):
    from floor import store as fleet_store
    conn = fleet_store.connect(path)
    try:
        return conn.execute("SELECT 1 FROM events WHERE kind=? AND box=? AND msg_id=?",
                            (kind, box, msg_id)).fetchone() is not None
    finally:
        conn.close()


def record(box, msg_id, res, ask, path=None, kind="rerun-outcome", mtype=TYPE, fields=("gate",),
           keep=("gate", "attempt", "rerun")):
    """The outcome in the event log and the reply it owes, in one
    transaction: exactly once on (KIND, box, message id). KEEP: the outcome's
    fields the log keeps beside the ask and what it spends."""
    from floor import store as fleet_store
    text = reply_body(msg_id, res, ask, mtype, fields)
    payload = json.dumps(dict(ask, spends=res.get("spends") or "none", **{k: res.get(k) for k in keep}),
                         sort_keys=True)
    conn = fleet_store.connect(path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        try:
            conn.execute("INSERT OR IGNORE INTO events(at, kind, box, roles, msg_id, type, verdict, reason, payload)"
                         " VALUES(?, ?, ?, NULL, ?, ?, ?, ?, ?)",
                         (fleet_store.now_iso(), kind, box, msg_id, mtype, res["outcome"], res.get("reason"), payload))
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
    replied), or None when this ask was already answered. Never raises for
    what the ask or GitHub did."""
    from floor import store as fleet_store
    if answered(box, msg_id, path):
        return None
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
            raise Refused("the host doesn't know %s's GitHub login: no gh entry of the credential pool names "
                          "this box" % box)
        res = (service_fn or service)(repo, pr, head, run, actor,
                                      mark=lambda r, n: mark_label(box, msg_id, r, n, path))
    except Refused as e:
        res = _res(e.kind, str(e), gate=e.gate, spends=e.spends)
    except Exception as e:                                  # noqa: BLE001
        res = _res("error", "%s: %s" % (type(e).__name__, e))
    stored = dict(res)
    if stored["outcome"] in ("invalid", "limited"):
        # Said as refused; recorded apart, so it counts toward no limit.
        stored["reason"] = "%s: %s" % (stored["outcome"], stored["reason"])
    record(box, msg_id, stored, ask, path=path)
    shown = dict(stored)
    if shown["outcome"] in ("invalid", "limited"):
        shown["outcome"] = "refused"
    return shown


def _job(box, msg_id, msg, handler):
    ask = {k: msg.get(k) for k in ("repo", "ref") if isinstance(msg.get(k), str)}

    def job():
        res = handler(box, msg_id, msg)
        if res is None:
            return "%s's rerun %s was already answered" % (box, msg_id)
        return "%s %s: rerun from %s %s — %s" % (ask.get("repo", "?"), ask.get("ref", "?"), box,
                                                  res["outcome"], res.get("reason") or "")
    return job


def on_message(box, mtype, msg, msg_id=None, asks=None, handler=None):
    """The bus's accept hook: a `rerun` ask is queued on the engine's one
    worker (maintain.Asks), answered there. Anything else is not ours."""
    if mtype != TYPE or not isinstance(msg, dict) or not msg_id:
        return False
    asks = asks or maintain.asks()
    return asks.submit(("rerun", box, msg_id), _job(box, msg_id, msg, handler or handle),
                       "%s's rerun %s" % (box, msg_id))


def recover(asks=None, handler=None, path=None, now=None, clear=None):
    """At the floor's start: every accepted rerun ask with no outcome yet is
    queued again (the worker's queue is memory, and a restart empties it).
    One older than RECOVER_S is answered `error` instead: its evidence is
    stale. An ask the engine had set the label for (a `rerun-label` event)
    has the label taken off first, on the worker: a crash between setting it
    and its cleanup must not leave it up. Returns the number queued."""
    from floor import store as fleet_store
    now = time.time() if now is None else now
    conn = fleet_store.connect(path)
    try:
        rows = conn.execute(
            "SELECT e.at, e.box, e.msg_id, e.payload FROM events e WHERE e.kind='bus-message' AND e.type=?"
            " AND e.verdict='accepted' AND NOT EXISTS (SELECT 1 FROM events o WHERE o.kind='rerun-outcome'"
            " AND o.box=e.box AND o.msg_id=e.msg_id) ORDER BY e.seq", (TYPE,)).fetchall()
        marks = {}
        for m in conn.execute("SELECT box, msg_id, payload FROM events WHERE kind='rerun-label'"):
            try:
                p = json.loads(m["payload"] or "{}")
                marks[(m["box"], m["msg_id"])] = (p["repo"], int(p["pr"]))
            except (ValueError, KeyError, TypeError):
                continue
    finally:
        conn.close()
    oldest = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - RECOVER_S))
    clear = clear or clear_label
    handler = handler or handle
    queued = 0
    for r in rows:
        box, msg_id = r["box"], r["msg_id"]
        try:
            msg = json.loads(r["payload"] or "{}")
        except ValueError:
            msg = {}
        stale = r["at"] < oldest or not isinstance(msg, dict)
        mark = marks.get((box, msg_id))

        def recovered(b, mid, m, mark=mark, stale=stale):
            if mark:
                try:
                    clear(*mark)
                except Exception as e:                      # noqa: BLE001
                    record(b, mid, _res("error", "the floor restarted mid-ask, and the `%s` it had set on %s#%d "
                                                 "could not be removed (%s): ask again"
                                        % (LABEL, mark[0], mark[1], e), spends="none"), {}, path=path)
                    return None
            if stale:
                record(b, mid, _res("error", "the floor restarted before this ask was answered, and it is now "
                                             "too old to act on: ask again", spends="none"), {}, path=path)
                return None
            return handler(b, mid, m)
        if on_message(box, TYPE, msg if isinstance(msg, dict) else {}, msg_id, asks=asks, handler=recovered):
            queued += 1
    return queued
