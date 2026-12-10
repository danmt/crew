"""The bus type `merge-approved` (#985): the repository's maintainer asks the
engine to merge a pull request it judged.

THE ASK. The maintainer (a fleet member whose roles include `maintainer`)
posts, for the head it judged:

    crew-post.sh merge-approved --repo OWNER/NAME --ref pr/N --set head=<full sha>

The bus accepts it only from a member with the `maintainer` role (the sender
is the box the host read it from, never a field), with every field.

CEREMONY STATES THE GATE; THE ENGINE PRESSES. By default this merges
nothing: the operator merges. Two settings in the repository's
.github/labels.conf hand the press to the maintainer, `maintainer_merge`
(ordinary pull requests) and `maintainer_merge_release` (those carrying
`release`), both `off` unless set to a merge method. The gate is the pinned
ceremony's own `bin/ceremony-merge-gate` (0.8.0), never a copy of its rules:
it checks that the sender's GitHub login is a `maintainer=` identity, the
setting for the pull request's kind is on, the pull request is open, not a
draft, at `state:needs-human`, and still at the head the maintainer named.

WHAT THE ENGINE DOES, in the floor's one worker (maintain.Asks):

  1. Reads the ask: a repository of this fleet, a pull request, a full head
     SHA. A malformed ask is refused and costs nothing.
  2. Rate limits the sender: BOX_PER_HOUR asks an hour.
  3. Takes the sender's GitHub login from the host's credential pool (never
     from the box), and refuses a repository whose App token cannot write
     contents.
  4. Under the repository's maintain lock, resolves the default branch to
     one commit and reads labels.conf and the ceremony pin AT that commit,
     refuses a repository not on `driver=crew`, and runs the gate as the
     App on those bytes, in a tree of the call's own (removed afterwards,
     never the shared tree a maintain pass rewrites). On `merge` it presses merge with the
     method the setting names and the judged head as the merge API's `sha`,
     so a push between the gate and the press fails the merge instead of
     landing code nobody judged. Branch protection still applies.
  5. Records the outcome (`merge-outcome`) and replies to the sender's inbox
     in one transaction: `merged`, `refused` (the gate's reason, or GitHub's
     refusal) or `error`. A merged pull request queues a `--pr` pass, so its
     labels settle at once.

Asks accepted and not yet answered survive a floor restart (`recover`).
"""

import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import urllib.parse

from floor import bus
from floor import engine
from floor import maintain
from floor import rerun

TYPE = "merge-approved"
KIND = "merge-outcome"
ROLES = ("maintainer",)
REQUIRED = ("repo", "ref", "head")
BOX_PER_HOUR = 20
GATE_TIMEOUT_S = 60
LOCK_WAIT_S = 120
RECOVER_S = 86400
HEAD_RE = re.compile(r"\A[0-9a-f]{40}\Z")
METHODS = ("merge", "squash", "rebase")
FIELDS = ("setting", "method", "merged_sha")
KEEP = ("setting", "method", "merged_sha")

Refused = rerun.Refused
_gh = rerun._gh
_res = rerun._res


def register():
    """The type in the bus's registry: maintainers only, every field required."""
    bus.register_type(TYPE, ROLES, REQUIRED)


def _out(outcome, reason, spends="box", setting=None, method=None, merged_sha=None):
    r = _res(outcome, reason, spends=spends)
    r.update({"setting": setting, "method": method, "merged_sha": merged_sha})
    return r


# --------------------------------------------------------------------------
# the ask, and the limit
# --------------------------------------------------------------------------

def parse(msg, repos):
    """(repo, pr, head) from an accepted message, or Refused(kind=invalid)."""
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
        raise Refused("head must be the full 40-hex SHA of the head you judged", "invalid")
    return repo, item[1], head


def spent_this_hour(conn, box, now):
    """The sender's answered asks in the last hour that spent its allowance."""
    since = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - 3600))
    n = 0
    for r in conn.execute("SELECT payload FROM events WHERE kind=? AND box=? AND at >= ?", (KIND, box, since)):
        try:
            if (json.loads(r["payload"] or "{}").get("spends") or "none") != "none":
                n += 1
        except ValueError:
            continue
    return n


# --------------------------------------------------------------------------
# the service
# --------------------------------------------------------------------------

def prepare(repo):
    """The App's token record for REPO, or Refused. Read before the lock:
    nothing here is what the gate judges."""
    try:
        tok = engine.repo_token(repo)
    except engine.EngineError as e:
        raise Refused(str(e), "error")
    if tok is None:
        raise Refused("the engine has no GitHub App, so it cannot merge anything")
    if "contents" in (tok.get("lost") or []):
        raise Refused("the engine's App is not granted contents: write on %s, so no merge can land — the operator "
                      "grants it on the App's settings page" % repo)
    return tok


def pinned(repo, tok, gh=None):
    """(commit, ceremony dir, labels.conf text) for REPO, all read at ONE
    commit of its default branch, resolved now. Called under the lock, so the
    gate judges the conf the driver check saw, as it stands when it judges."""
    gh = gh or _gh
    st, js = gh("GET", "/repos/%s" % repo, tok["token"])
    branch = js.get("default_branch") if st == 200 and isinstance(js, dict) else None
    if not branch:
        raise Refused("could not read %s's default branch (%s)" % (repo, st), rerun._failed(st))
    st, js = gh("GET", "/repos/%s/commits/%s" % (repo, urllib.parse.quote(branch, safe="")), tok["token"])
    sha = js.get("sha") if st == 200 and isinstance(js, dict) else None
    if not (isinstance(sha, str) and HEAD_RE.match(sha)):
        raise Refused("could not resolve %s's %s to a commit (%s)" % (repo, branch, st), rerun._failed(st))
    try:
        s = maintain.settings(repo, tok["token"], ref=sha)
    except maintain.Refused as e:
        raise Refused(str(e))
    except engine.EngineError as e:
        raise Refused(str(e), "error")
    if s["driver"] != "crew":
        raise Refused("%s is driver=%s: the engine merges only in repositories on driver=crew" % (repo, s["driver"]))
    try:
        cdir = maintain.ensure_ceremony(s["pin"])
    except maintain.Refused as e:
        raise Refused(str(e))
    return sha, cdir, s["conf"]


def call_tree(conf):
    """A tree of this call's own holding CONF as .github/labels.conf: never
    the shared one a maintain pass rewrites. The caller removes it."""
    base = maintain._path("trees-merge")
    os.makedirs(base, exist_ok=True)
    tree = tempfile.mkdtemp(prefix="merge-", dir=base)
    os.makedirs(os.path.join(tree, ".github"))
    with open(os.path.join(tree, ".github", "labels.conf"), "w") as f:
        f.write(conf)
    return tree


def run_gate(cdir, tree, tok, repo, pr, sender, head, timeout=None):
    """(exit, verdict dict or None, last stderr line) from the pinned
    ceremony's bin/ceremony-merge-gate, as the App."""
    gate = os.path.join(cdir, "bin", "ceremony-merge-gate")
    if not os.path.isfile(gate):
        raise Refused("this repository's ceremony has no bin/ceremony-merge-gate")
    env = maintain.child_env(tok)
    env["LABELS_CONF"] = os.path.join(tree, ".github", "labels.conf")
    try:
        p = subprocess.run(["bash", gate, "--repo", repo, "--pr", str(pr), "--sender", sender, "--head", head,
                            "--format", "json"], env=env, cwd=tree, capture_output=True, text=True,
                           timeout=GATE_TIMEOUT_S if timeout is None else timeout, start_new_session=True)
    except subprocess.TimeoutExpired:
        return 124, None, "ceremony-merge-gate did not finish in %ss" % (GATE_TIMEOUT_S if timeout is None else timeout)
    err = [ln for ln in (p.stderr or "").splitlines() if ln.strip()][-1:] or [""]
    try:
        verdict = json.loads(p.stdout) if p.stdout.strip() else None
    except ValueError:
        verdict = None
    return p.returncode, verdict if isinstance(verdict, dict) else None, err[0][:300]


def service(repo, pr, head, sender, prepare_fn=None, gh=None, gate_fn=None, lock_wait=None, pin_fn=None):
    """Ask ceremony's merge gate for one approval and press merge on its
    word. Returns the outcome dict; raises Refused for what it will not try."""
    gh = gh or _gh
    tok = (prepare_fn or prepare)(repo)
    with rerun._RepoLock(repo, LOCK_WAIT_S if lock_wait is None else lock_wait):
        _sha, cdir, conf = (pin_fn or pinned)(repo, tok)
        tree = call_tree(conf)
        try:
            rc, v, err = (gate_fn or run_gate)(cdir, tree, tok, repo, pr, sender, head)
        finally:
            shutil.rmtree(tree, ignore_errors=True)
        if rc == 1 and v and v.get("verdict") == "refuse":
            return _out("refused", "ceremony's merge gate: %s" % (v.get("reason") or "refused"),
                        setting=v.get("setting"), method=v.get("method"))
        if rc != 0 or not v or v.get("verdict") != "merge":
            return _out("error", "ceremony's merge gate gave no verdict (exit %s)%s" % (rc, ": " + err if err else ""))
        method = v.get("method")
        if method not in METHODS:
            return _out("error", "ceremony's merge gate said merge with method %r" % method, setting=v.get("setting"))
        if v.get("head_sha") != head:
            return _out("refused", "the head is now %s, not the %s you judged" % ((v.get("head_sha") or "?")[:12],
                                                                                  head[:12]),
                        setting=v.get("setting"), method=method)
        st, js = gh("PUT", "/repos/%s/pulls/%d/merge" % (repo, pr), tok["token"],
                    {"merge_method": method, "sha": head})
    msg = (js or {}).get("message") if isinstance(js, dict) else None
    if st == 200 and isinstance(js, dict) and js.get("merged"):
        return _out("merged", "#%d merged (%s, under %s)" % (pr, method, v.get("setting")), spends="box",
                    setting=v.get("setting"), method=method, merged_sha=js.get("sha"))
    if st == 409:
        return _out("refused", "the head moved between the gate and the merge: judge the new head (%s)"
                    % (msg or "409"), setting=v.get("setting"), method=method)
    if st in (403, 405, 422):
        # Not mergeable (a required check, a conflict, branch protection) or
        # the method not allowed by the repository: GitHub's word, said.
        return _out("refused", "GitHub refused the merge (%s): %s" % (st, msg or "no message"),
                    setting=v.get("setting"), method=method)
    why = msg or ("GitHub could not be reached" if st == 0 else "no message")
    return _out("error", "the merge failed (%s): %s" % (st, why), setting=v.get("setting"), method=method)


# --------------------------------------------------------------------------
# the handler: an accepted message in, an outcome recorded and replied
# --------------------------------------------------------------------------

def record(box, msg_id, res, ask, path=None):
    return rerun.record(box, msg_id, res, ask, path=path, kind=KIND, mtype=TYPE, fields=FIELDS, keep=KEEP)


def handle(box, msg_id, msg, repos=None, login_of=None, service_fn=None, path=None, now=None):
    """One merge-approved, end to end. Returns the outcome dict (also
    recorded and replied), or None when it was already answered."""
    from floor import store as fleet_store
    if rerun.answered(box, msg_id, path, kind=KIND):
        return None
    now = time.time() if now is None else now
    ask = {}
    try:
        repo, pr, head = parse(msg, maintain.fleet_repos() if repos is None else repos)
        ask = {"repo": repo, "pr": pr, "head": head}
        conn = fleet_store.connect(path)
        try:
            n = spent_this_hour(conn, box, now)
        finally:
            conn.close()
        if n >= BOX_PER_HOUR:
            raise Refused("this box sent %d merge approvals in the last hour, the most it may" % BOX_PER_HOUR,
                          "limited")
        sender = (login_of or rerun._login_of)(box)
        if not sender:
            raise Refused("the host doesn't know %s's GitHub login: no gh entry of the credential pool names "
                          "this box" % box)
        res = (service_fn or service)(repo, pr, head, sender)
    except Refused as e:
        res = _out(e.kind, str(e), spends=e.spends)
    except Exception as e:                                  # noqa: BLE001
        res = _out("error", "%s: %s" % (type(e).__name__, e))
    stored = dict(res)
    if stored["outcome"] in ("invalid", "limited"):
        stored["reason"] = "%s: %s" % (stored["outcome"], stored["reason"])
    record(box, msg_id, stored, ask, path=path)
    shown = dict(stored)
    if shown["outcome"] in ("invalid", "limited"):
        shown["outcome"] = "refused"
    return shown


def on_message(box, mtype, msg, msg_id=None, asks=None, handler=None):
    """The bus's accept hook: a merge-approved is queued on the engine's one
    worker, answered there; a merge queues the pull request's pass after it."""
    if mtype != TYPE or not isinstance(msg, dict) or not msg_id:
        return False
    asks = asks or maintain.asks()
    handler = handler or handle

    def job():
        res = handler(box, msg_id, msg)
        if res is None:
            return "%s's merge-approved %s was already answered" % (box, msg_id)
        if res["outcome"] == "merged":
            item = maintain.parse_ref(msg.get("ref") or "")
            if item:
                asks.ask(msg["repo"], "pr", item[1], "after a merge from %s" % box)
        return "%s %s: merge-approved from %s %s — %s" % (msg.get("repo", "?"), msg.get("ref", "?"), box,
                                                        res["outcome"], res.get("reason") or "")
    return asks.submit(("merge", box, msg_id), job, "%s's merge-approved %s" % (box, msg_id))


def recover(asks=None, handler=None, path=None, now=None):
    """At the floor's start: accepted merge approvals with no outcome are
    queued again; one older than RECOVER_S is answered `error`. Returns the
    number queued."""
    from floor import store as fleet_store
    now = time.time() if now is None else now
    conn = fleet_store.connect(path)
    try:
        rows = conn.execute(
            "SELECT e.at, e.box, e.msg_id, e.payload FROM events e WHERE e.kind='bus-message' AND e.type=?"
            " AND e.verdict='accepted' AND NOT EXISTS (SELECT 1 FROM events o WHERE o.kind=?"
            " AND o.box=e.box AND o.msg_id=e.msg_id) ORDER BY e.seq", (TYPE, KIND)).fetchall()
    finally:
        conn.close()
    oldest = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - RECOVER_S))
    queued = 0
    for r in rows:
        try:
            msg = json.loads(r["payload"] or "{}")
        except ValueError:
            msg = None
        if r["at"] < oldest or not isinstance(msg, dict):
            record(r["box"], r["msg_id"], _out("error", "the floor restarted before this approval was answered, "
                                                        "and it is now too old to act on: approve again",
                                               spends="none"), {}, path=path)
            continue
        if on_message(r["box"], TYPE, msg, r["msg_id"], asks=asks, handler=handler):
            queued += 1
    return queued
