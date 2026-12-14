"""A fleet's traffic (#1046, A17): its CI runs, its pull requests in flight,
its releases and deploys, as GitHub reports them, cached.

WHAT IT SERVES. `GET /api/traffic` on a fleet's floor (its own repository,
FLEET_REPO), and through the front `GET /api/v1/traffic?fleet=<id>`
(floor/feed.py), whose collector also turns each change into a `ci` event on
the push channel. Only real state: a run, a pull request, a release. What
the world draws them as is the world's.

HOW IT READS. The engine's GitHub App, through `engine.token_for` (the
board-read token, read-only: actions, pull requests, contents). No App, no
read: the answer says `source: "none"` and why, and no person's login is ever
borrowed. One thread per fleet's floor, every TRAFFIC_S seconds (60; 0 turns it
off), one conditional GET each (the ETag of the last answer, so an unchanged
list is a 304, which costs no rate limit):

  - `/repos/<repo>/actions/runs?per_page=30`  the newest runs;
  - `/repos/<repo>/pulls?state=open…&per_page=100`  the open pull requests;
  - `/repos/<repo>/releases?per_page=10`  every RELEASES_EVERY-th round.

THE BUDGET. Every answer that is not a 304 is counted; past READS_PER_HOUR
counted reads in the last hour a list is not read again until the hour frees
room (`budget.held` says so), and what was cached is served. So the worst
case is READS_PER_HOUR (default 150) per repository per hour, beside the
5000 an installation has. A request never reads GitHub: every route answers
from this cache.

THE LANE of a run is crew's classification of its trust, from the run's own
facts (its workflow file, its name, the event that started it, whether its
head lives in a fork, whether it ran), first match wins. Untrusted means a
fork's code or a pull request's: a run a fork started, or one that runs what
has not landed, or one nobody vouched for.

  untrusted  its head is in a fork, or a pull request it names is a fork's;
             or its head repository is not known and it was started by a
             pull request event, `issue_comment` or `workflow_run` (a deleted
             fork); or `pull_request_target`, `pull_request_review…` (a fork
             starts them on the base's own head);
  deploy     a deploy workflow started by `pull_request` or `issue_comment` on
             the repository's own head that finished having run (a conclusion
             other than skipped, cancelled, neutral, action_required, stale):
             the workflow's own gate let it deploy, as a maintainer's ChatOps
             `/deploy` or a deploy on merge does;
  untrusted  any other run started by `pull_request` or `issue_comment`: an
             outsider's comment the gate skipped, a comment's ok-to-test, a
             run not finished yet (a comment can run a pull request's code);
  hosted     a GitHub-run dynamic workflow (its path is `dynamic/…`: Pages,
             CodeQL default setup, Dependabot), not a file of the repository;
  deploy     a deploy workflow (see DEPLOY below);
  release    the event is `release`, or a word of the file name or name
             starts with `release`, or its head branch is a tag-like
             `v1.2.3` / `1.2.3`;
  trusted    anything else: a push, a schedule, a dispatch, a merge group,
             on the repository's own refs.

DEPLOY, a run's own key beside its lane, says the run is a deploy workflow's,
whatever its trust: the event is `deployment` / `deployment_status`, or a
word of the workflow's file name or name starts with `deploy`. `deploys`
lists only the runs that are a deploy workflow's, are not untrusted, and ran
or are running: never a skipped, cancelled, neutral, action_required or
stale one. A comment on a fork's pull request that a deploy-preview workflow
ran on is not told apart from a maintainer's `/deploy` by the run's facts
(both run on the default branch); the workflow's gate decides both.

`lane_why` says which fact decided. The runs list carries no runner labels
(those are one read per run), so a self-hosted runner is not a lane here.

Stdlib only.
"""

import os
import re
import threading
import time
from collections import deque

from floor import engine

TRAFFIC_S = int(os.environ.get("CREW_TRAFFIC_S", "") or 60)
READS_PER_HOUR = int(os.environ.get("CREW_TRAFFIC_READS_PER_HOUR", "") or 150)
RELEASES_EVERY = 5
RUNS_PAGE = 30
TIMEOUT_S = 15
RUNS = "/repos/%s/actions/runs?per_page=" + str(RUNS_PAGE)
PULLS = "/repos/%s/pulls?state=open&sort=updated&direction=desc&per_page=100"
RELEASES = "/repos/%s/releases?per_page=10"
LANES = ("untrusted", "trusted", "release", "deploy", "hosted")
PR_EVENTS = ("pull_request", "pull_request_target", "pull_request_review", "pull_request_review_comment")
# A comment starts these on a pull request's thread (the ok-to-test pattern
# checks out its head): the run may hold code that has not landed.
COMMENT_EVENTS = ("issue_comment",)
# A fork's pull request starts these on the base repository's own head, so
# the head says nothing of where they came from: never anything but untrusted.
FORK_ON_BASE_EVENTS = ("pull_request_target", "pull_request_review", "pull_request_review_comment")
# A deploy workflow started by these on the repository's own head is a
# deploy only once it ran: the deploy on merge (`pull_request` closed) or
# ChatOps (`issue_comment`, which GitHub runs on the default branch), whose
# gate let it through. Until then, or when the gate skipped it, untrusted.
DEPLOY_BY_EVENTS = ("pull_request", "issue_comment")
OK_CONCLUSIONS = ("success", "neutral", "skipped")
# A finished run with one of these did not do its work: never a deploy.
NOT_RAN = ("skipped", "cancelled", "neutral", "action_required", "stale")
RE_TAG = re.compile(r"^v?\d+\.\d+\.\d+([.-].*)?$")
RE_REPO = engine.RE_REPO


def _words(*texts):
    out = []
    for t in texts:
        out.extend(w for w in re.split(r"[^a-z0-9]+", (t or "").lower()) if w)
    return out


def is_deploy(run):
    """Whether RUN is a deploy workflow's, whatever its trust."""
    run = run if isinstance(run, dict) else {}
    if str(run.get("event") or "") in ("deployment", "deployment_status"):
        return True
    words = _words(os.path.basename(str(run.get("path") or "")).rsplit(".", 1)[0], str(run.get("name") or ""))
    return any(w.startswith("deploy") for w in words)


def ran(run):
    """Whether RUN finished having done its work (not skipped, cancelled…)."""
    return str(run.get("status") or "") == "completed" and run.get("conclusion") not in NOT_RAN + (None,)


def lane(run):
    """(lane, why) for one workflow run as GitHub lists it: its trust."""
    run = run if isinstance(run, dict) else {}
    path = str(run.get("path") or "")
    name = str(run.get("name") or "")
    event = str(run.get("event") or "")
    head_repo = ((run.get("head_repository") or {}).get("full_name") or "").lower()
    repo = ((run.get("repository") or {}).get("full_name") or "").lower()
    words = _words(os.path.basename(path).rsplit(".", 1)[0], name)
    deploy = is_deploy(run)
    # A fork's code, or a pull request's, is untrusted before anything else,
    # a GitHub-run dynamic workflow on a fork's pull request too.
    if head_repo and repo and head_repo != repo:
        return "untrusted", "its head is in a fork (%s)" % head_repo
    fork_pr = _fork_pr(run)
    if fork_pr:
        return "untrusted", "it is for a fork's pull request (%s)" % fork_pr
    if event in PR_EVENTS + COMMENT_EVENTS + ("workflow_run",) and not (head_repo and repo):
        return "untrusted", "%s whose head repository is not known (a deleted fork)" % event
    if event in FORK_ON_BASE_EVENTS:
        return "untrusted", "started by %s, which a fork's pull request starts too" % event
    if event in DEPLOY_BY_EVENTS:
        if deploy and ran(run):
            return "deploy", "a deploy workflow started by %s on the repository's own head that ran" % event
        if deploy:
            return "untrusted", "a deploy workflow started by %s that has not run (%s)" % (
                event, run.get("conclusion") or run.get("status") or "not finished")
        if event in COMMENT_EVENTS:
            return "untrusted", "started by %s: a comment can run it on a pull request's code" % event
        return "untrusted", "started by %s" % event
    if path.startswith("dynamic/"):
        return "hosted", "a GitHub-run dynamic workflow (%s)" % path
    if event in ("deployment", "deployment_status"):
        return "deploy", "started by %s" % event
    if deploy:
        return "deploy", "its workflow is named for a deploy"
    if event == "release":
        return "release", "started by release"
    if any(w.startswith("release") for w in words):
        return "release", "its workflow is named for a release"
    if RE_TAG.match(str(run.get("head_branch") or "")):
        return "release", "its head is a version tag"
    return "trusted", "%s on the repository's own refs" % (event or "a run")


def in_deploys(rec):
    """Whether a run record belongs in `deploys`: a deploy workflow's, not
    untrusted, and running, queued, or finished having run."""
    if not rec.get("deploy") or rec.get("lane") == "untrusted":
        return False
    return rec.get("status") != "completed" or rec.get("conclusion") not in NOT_RAN + (None,)


def _fork_pr(run):
    """The head repository of a pull request RUN lists whose head is not its
    base's (a fork's), or "". GitHub seldom lists a fork's pull request on a
    run, but one it lists is a fact."""
    for p in run.get("pull_requests") or []:
        if not isinstance(p, dict):
            continue
        h = ((p.get("head") or {}).get("repo") or {}) if isinstance(p.get("head"), dict) else {}
        b = ((p.get("base") or {}).get("repo") or {}) if isinstance(p.get("base"), dict) else {}
        if h.get("id") is not None and b.get("id") is not None and h.get("id") != b.get("id"):
            return str(h.get("url") or h.get("name") or h.get("id")).rsplit("/repos/", 1)[-1]
        hu, bu = str(h.get("url") or "").lower(), str(b.get("url") or "").lower()
        if hu and bu and hu != bu:
            return hu.rsplit("/repos/", 1)[-1]
    return ""


def _state(status):
    if status == "completed":
        return "done"
    if status == "in_progress":
        return "running"
    return "queued"


def run_record(run, fleet, repo, pr_by_head=None):
    ln, why = lane(run)
    status = str(run.get("status") or "")
    conclusion = run.get("conclusion")
    done = status == "completed"
    pr = None
    for p in run.get("pull_requests") or []:
        if isinstance(p, dict) and isinstance(p.get("number"), int):
            pr = p["number"]
            break
    if pr is None and pr_by_head:
        pr = pr_by_head.get(str(run.get("head_sha") or ""))
    return {"id": run.get("id"), "fleet": fleet, "repo": repo,
            "workflow": str(run.get("name") or ""), "path": str(run.get("path") or ""),
            "event": str(run.get("event") or ""), "lane": ln, "lane_why": why, "deploy": is_deploy(run), "pr": pr,
            "head_sha": str(run.get("head_sha") or ""), "head_branch": str(run.get("head_branch") or ""),
            "attempt": run.get("run_attempt") or 1,
            "state": _state(status), "status": status, "conclusion": conclusion,
            "ok": (conclusion in OK_CONCLUSIONS) if done else None,
            "queued": run.get("created_at"), "started": run.get("run_started_at"),
            "ended": run.get("updated_at") if done else None,
            "url": str(run.get("html_url") or "")}


def pr_record(p, fleet, repo):
    labels = [lb.get("name") for lb in p.get("labels") or [] if isinstance(lb, dict)]
    return {"number": p.get("number"), "fleet": fleet, "repo": repo,
            "head": str((p.get("head") or {}).get("sha") or ""),
            "head_ref": str((p.get("head") or {}).get("ref") or ""),
            "base": str((p.get("base") or {}).get("ref") or ""),
            "state": "draft" if p.get("draft") else "open",
            "release": "release" in labels,
            "opened": p.get("created_at"), "updated": p.get("updated_at"),
            "url": str(p.get("html_url") or "")}


def release_record(r, fleet, repo):
    return {"id": r.get("id"), "fleet": fleet, "repo": repo, "tag": str(r.get("tag_name") or ""),
            "draft": bool(r.get("draft")), "prerelease": bool(r.get("prerelease")),
            "created": r.get("created_at"), "published": r.get("published_at"),
            "url": str(r.get("html_url") or "")}


def _iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


class Traffic:
    """One fleet's traffic. Every collaborator is replaceable in tests."""

    def __init__(self, fleet, repos=None, token=None, get=None, clock=None, log=None,
                 per_hour=None, releases_every=RELEASES_EVERY):
        self.fleet = fleet or ""
        self._repos = repos or _fleet_repos
        self._token = token or (lambda repo: engine.token_for(repo.split("/", 1)[0]))
        self._get = get or engine.get_if_changed
        self._clock = clock or time.time
        self._log = log or (lambda msg: None)
        self.per_hour = READS_PER_HOUR if per_hour is None else per_hour
        self.releases_every = max(1, releases_every)
        self.lock = threading.Lock()
        self._rounds = 0
        self._reads = deque()           # epochs of counted (non-304) reads, the last hour
        self._lists = {}                # (repo, what) -> {"data", "etag", "at", "status", "error"}
        self._repo, self._source, self._error, self._held = "", "off", "", 0

    # -- the budget ------------------------------------------------------------
    def _room(self):
        now = self._clock()
        while self._reads and now - self._reads[0] > 3600:
            self._reads.popleft()
        return len(self._reads) < self.per_hour

    def _read(self, repo, what, path, tok):
        """One conditional GET, outside the lock (a slow GitHub never holds a
        snapshot up); what it answered lands under the lock."""
        key = (repo.lower(), what)
        with self.lock:
            have = dict(self._lists.get(key) or {})
            if not self._room():
                self._held += 1
                return
        try:
            st, js, etag = self._get(path % repo, tok, have.get("etag"), TIMEOUT_S)
        except engine.EngineError as e:
            with self.lock:
                self._lists[key] = dict(have, error=str(e))
            return
        now = self._clock()
        with self.lock:
            if st != 304:
                self._reads.append(now)
            if st == 304:
                self._lists[key] = dict(have, at=now, status=304, error="")
            elif st == 200 and js is not None:
                self._lists[key] = {"data": js, "etag": etag, "at": now, "status": 200, "error": ""}
            else:
                msg = (js or {}).get("message") if isinstance(js, dict) else ""
                self._lists[key] = dict(have, status=st,
                                        error="GitHub answered %s%s" % (st, (": " + msg) if msg else ""))

    # -- a round -----------------------------------------------------------------
    def round(self):
        try:
            repos = [r.strip() for r in self._repos() if r and r.strip()]
        except Exception as e:                              # noqa: BLE001
            with self.lock:
                self._error = "the fleet's repository could not be read: %s" % e
            return
        repo = next((r for r in repos if RE_REPO.match(r)), "")
        with self.lock:
            if repo.lower() != self._repo.lower():
                self._lists.clear()
            self._repo = repo
        if not repo:
            with self.lock:
                self._source, self._error = "none", "this fleet names no repository (FLEET_REPO)"
            return
        try:
            tok = self._token(repo)
        except engine.EngineError as e:
            with self.lock:
                self._source, self._error = "app", str(e)
            return
        if not tok:
            with self.lock:
                self._source, self._error = "none", "no engine App on this host: traffic is read only through it (crew engine set)"
            return
        self._rounds += 1
        with self.lock:
            self._source, self._error = "app", ""
            want_releases = (self._rounds % self.releases_every == 1 or self.releases_every == 1
                             or (repo.lower(), "releases") not in self._lists)
        self._read(repo, "runs", RUNS, tok)
        self._read(repo, "pulls", PULLS, tok)
        if want_releases:
            self._read(repo, "releases", RELEASES, tok)

    def snapshot(self):
        with self.lock:
            repo = self._repo
            k = repo.lower()
            runs_js = (self._lists.get((k, "runs")) or {}).get("data") or {}
            pulls_js = (self._lists.get((k, "pulls")) or {}).get("data") or []
            rel_js = (self._lists.get((k, "releases")) or {}).get("data") or []
            reads = {}
            for what in ("runs", "pulls", "releases"):
                r = self._lists.get((k, what)) or {}
                reads[what] = {"at": _iso(r["at"]) if r.get("at") else "", "status": r.get("status"),
                               "error": r.get("error", "")}
            self._room()
            budget = {"per_hour": self.per_hour, "used": len(self._reads), "held": self._held}
            source, error = self._source, self._error
        prs = [pr_record(p, self.fleet, repo) for p in pulls_js
               if isinstance(p, dict) and isinstance(p.get("number"), int)]
        by_head = {p["head"]: p["number"] for p in prs if p["head"]}
        runs = [run_record(r, self.fleet, repo, by_head)
                for r in (runs_js.get("workflow_runs") or [] if isinstance(runs_js, dict) else [])
                if isinstance(r, dict) and r.get("id") is not None]
        releases = [release_record(r, self.fleet, repo) for r in rel_js
                    if isinstance(r, dict) and r.get("id") is not None]
        ats = [v["at"] for v in reads.values() if v["at"]]
        return {"fleet": self.fleet, "repo": repo, "source": source, "error": error,
                "at": max(ats) if ats else "", "runs": runs, "prs": prs, "releases": releases,
                "deploys": [r for r in runs if in_deploys(r)],
                "reads": reads, "budget": budget, "interval": TRAFFIC_S}

    def loop(self, interval=None, stop=None):
        interval = TRAFFIC_S if interval is None else interval
        stop = stop or threading.Event()
        while not stop.is_set():
            try:
                self.round()
            except Exception as e:                          # noqa: BLE001 — the thread outlives any round
                with self.lock:
                    self._error = "a round failed: %s: %s" % (type(e).__name__, e)
            stop.wait(interval)


def _fleet_repos():
    from floor import maintain
    return maintain.fleet_repos()


TRAFFIC = None


def start(fleet_id):
    """This fleet's traffic, read on its own daemon thread; nothing read when
    TRAFFIC_S is 0 (the answer then says `source: "off"`)."""
    global TRAFFIC
    TRAFFIC = Traffic(fleet_id)
    if TRAFFIC_S > 0:
        threading.Thread(target=TRAFFIC.loop, daemon=True, name="traffic").start()
    return TRAFFIC


def snapshot():
    if TRAFFIC is None:
        return {"fleet": "", "repo": "", "source": "off", "error": "traffic is not read by this floor",
                "at": "", "runs": [], "prs": [], "releases": [], "deploys": [], "reads": {},
                "budget": {"per_hour": READS_PER_HOUR, "used": 0, "held": 0}, "interval": TRAFFIC_S}
    snap = TRAFFIC.snapshot()
    if TRAFFIC_S <= 0:
        snap["source"], snap["error"] = "off", "traffic reading is off (CREW_TRAFFIC_S=0)"
    return snap
