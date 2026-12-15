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

The pull requests are read first: each carries its base repository's
default branch (`base.repo.default_branch`), the one fact the lanes need
beyond the run, so no read of the repository itself. With no open pull
request the last one seen is kept, else a run's own `repository` if it
carries one (GitHub's runs list does not), else it is not known.

THE BUDGET. Every answer that is not a 304 is counted; past READS_PER_HOUR
counted reads in the last hour a list is not read again until the hour frees
room (`budget.held` says so), and what was cached is served. So the worst
case is READS_PER_HOUR (default 150) per repository per hour, beside the
5000 an installation has. A request never reads GitHub: every route answers
from this cache.

THE LANE of a run is crew's classification of its trust, from the run's own
facts (its workflow file, its name, the event that started it, its branch,
whether its head lives in a fork) and the default branch, first match
wins. It is display only: nothing gates on it. Trust is by the event alone,
an allowlist: a run started by an event only someone who can write to the
repository can cause may be trusted; every other event, one an outsider can
cause or one not known here, is untrusted, with no read of who caused it.

  untrusted  its head is in a fork, or a pull request it lists into this
             repository has a fork's head;
  untrusted  started by an event not in TRUSTED_EVENTS (OUTSIDER_EVENTS names
             the ones an outsider can cause: a pull request, a comment, an
             issue, a star, a `workflow_run` another run sent, a check or a
             status; anything else not known is too). So a comment's
             ChatOps `/deploy` or a `workflow_run`-chained deploy is
             untrusted: the run cannot show who caused it. A ChatOps relay
             that dispatches (`workflow_dispatch`, `repository_dispatch`)
             is trusted: sending one needs a write token, so the relaying
             workflow's own permission check vouches for it;
  hosted     a GitHub-run dynamic workflow (its path is `dynamic/…`: Pages,
             CodeQL default setup, Dependabot), started by `dynamic` or a
             trusted event;
  untrusted  started by `deployment` of a ref that is neither the default
             branch nor a version tag: a branch's, possibly a pull request's
             preview (whatever that pull request's state), or the default
             branch not known;
  deploy     a deploy workflow (see DEPLOY below) started by `deployment` of
             the default branch or a version tag, or by `workflow_dispatch`,
             `repository_dispatch`, `release`, `schedule`, `merge_group`, or
             by `push` to any branch or tag of the repository itself (a push
             needs write) but a Dependabot one (`dependabot/…`);
  release    the event is `release`, or a word of the file name or name
             starts with `release`, or its head branch is a tag-like
             `v1.2.3` / `1.2.3`;
  trusted    anything else: a push, a schedule, a dispatch, a merge group,
             a deploy workflow's push to a Dependabot branch.

DEPLOY, a run's own key beside its lane, says the run is a deploy workflow's,
whatever its trust: the event is `deployment`, or a word of the workflow's
file name or name starts with `deploy`. A `deployment_status` run is never
one: it watches a deploy (e2e tests against a preview, a notice), it does
not make one. So `deploy: true` with lane `untrusted` reads "a deploy
workflow, an untrusted trigger". `deploys` lists only the runs whose lane is
`deploy` and that ran or are running: never a skipped, cancelled, neutral,
action_required, stale or startup_failure one.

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
# Only someone who can write to the repository causes these (a push needs
# write, either dispatch needs a write token, a release, a schedule and a
# merge queue are the repository's own; a `deployment` needs write, but an
# integration makes one per pull request push, so lane() trusts only one of
# a release's tag, or of a commit the default branch's push runs show). The
# allowlist: every other event is untrusted.
TRUSTED_EVENTS = ("push", "workflow_dispatch", "repository_dispatch", "release", "schedule", "merge_group",
                  "deployment")
# An outsider can cause these (or another run sends them, so the run cannot
# show who caused it). Named for the docs and the tests: lane() needs only
# TRUSTED_EVENTS, so an event in neither list is untrusted too.
OUTSIDER_EVENTS = ("issue_comment", "issues", "discussion", "discussion_comment", "fork", "watch", "gollum",
                   "pull_request", "pull_request_target", "pull_request_review", "pull_request_review_comment",
                   "check_run", "check_suite", "status", "workflow_run", "deployment_status")
# GitHub starts a dynamic workflow (Pages, CodeQL default setup, Dependabot)
# with this event; its path says it.
HOSTED_EVENT = "dynamic"
OK_CONCLUSIONS = ("success", "neutral", "skipped")
# A finished run with one of these did not do its work: never a deploy.
NOT_RAN = ("skipped", "cancelled", "neutral", "action_required", "stale", "startup_failure")
# How many default-branch commits (push runs' heads) a floor remembers.
LANDED_KEEP = 500
RE_TAG = re.compile(r"^v?\d+\.\d+\.\d+([.-].*)?$")
# Dependabot's pushes: GitHub runs them without write (as a fork's). Known by
# the actor, as GitHub knows them, and by the branch whatever its separator
# (`pull-request-branch-name.separator`: `/`, `-` or `_`).
DEPENDABOT = "dependabot[bot]"
RE_DEPENDABOT = re.compile(r"^dependabot[/_-]")
RE_REPO = engine.RE_REPO


def _words(*texts):
    out = []
    for t in texts:
        out.extend(w for w in re.split(r"[^a-z0-9]+", (t or "").lower()) if w)
    return out


def is_deploy(run):
    """Whether RUN is a deploy workflow's, whatever its trust."""
    run = run if isinstance(run, dict) else {}
    if str(run.get("event") or "") == "deployment_status":
        return False
    if str(run.get("event") or "") == "deployment":
        return True
    words = _words(os.path.basename(str(run.get("path") or "")).rsplit(".", 1)[0], str(run.get("name") or ""))
    return any(w.startswith("deploy") for w in words)


def ran(run):
    """Whether RUN finished having done its work (not skipped, cancelled…)."""
    return str(run.get("status") or "") == "completed" and run.get("conclusion") not in NOT_RAN + (None,)


def actor(run):
    """The login that started this attempt of RUN (a re-run's is who re-ran
    it), else who started the run, else ""."""
    for k in ("triggering_actor", "actor"):
        a = run.get(k)
        if isinstance(a, dict) and isinstance(a.get("login"), str) and a["login"]:
            return a["login"]
    return ""


def _dependabot(run, branch):
    """Whether RUN is Dependabot's push: its actor (or this attempt's) is
    Dependabot, or its branch is a Dependabot branch."""
    logins = [(run.get(k) or {}).get("login") for k in ("actor", "triggering_actor") if isinstance(run.get(k), dict)]
    return DEPENDABOT in logins or bool(RE_DEPENDABOT.match(branch))


def lane(run, default_branch="", landed=(), tags=()):
    """(lane, why) for one workflow run as GitHub lists it: its trust.
    DEFAULT_BRANCH is the repository's ("": not known). LANDED holds the head
    SHAs of the default branch's push runs on the same page (landed(): the
    commits proven on it), TAGS the tags of the repository's releases
    (release_tags()): only these make a `deployment` a deploy."""
    run = run if isinstance(run, dict) else {}
    path = str(run.get("path") or "")
    name = str(run.get("name") or "")
    event = str(run.get("event") or "")
    branch = str(run.get("head_branch") or "")
    head_repo = ((run.get("head_repository") or {}).get("full_name") or "").lower()
    repo = ((run.get("repository") or {}).get("full_name") or "").lower()
    words = _words(os.path.basename(path).rsplit(".", 1)[0], name)
    deploy = is_deploy(run)
    # A fork's code is untrusted before anything else, a GitHub-run dynamic
    # workflow on a fork's pull request too.
    if head_repo and repo and head_repo != repo:
        return "untrusted", "its head is in a fork (%s)" % head_repo
    fork_pr = _fork_pr(run)
    if fork_pr:
        return "untrusted", "it is for a fork's pull request (%s)" % fork_pr
    hosted = path.startswith("dynamic/")
    if event not in TRUSTED_EVENTS and not (hosted and event == HOSTED_EVENT):
        if event in OUTSIDER_EVENTS:
            return "untrusted", "started by %s, which someone who cannot write to the repository can cause" % event
        return "untrusted", "started by %s, not an event only the repository's writers cause" % (
            event or "an event not named")
    if hosted:
        return "hosted", "a GitHub-run dynamic workflow (%s)" % path
    if event == "deployment":
        # An integration (a preview host, a bot) makes a deployment per pull
        # request push, a fork's included: only a tag's, or the default
        # branch's of a commit its push runs show, is a deploy; never a
        # branch's, whatever its pull request's state (open, superseded,
        # closed, merged). A deployment made with a commit SHA (a fork's
        # preview) is listed on the default branch: its commit tells them
        # apart. A version-shaped name is no proof of a tag (a branch can
        # have one): a `refs/tags/` ref or a release's tag is.
        if branch.startswith("refs/tags/"):
            return "deploy", "started by deployment of tag %s" % branch[len("refs/tags/"):]
        if branch and branch in tags:
            return "deploy", "started by deployment of tag %s, a release's" % branch
        ref = branch[len("refs/heads/"):] if branch.startswith("refs/heads/") else branch
        if not default_branch:
            return "untrusted", "started by deployment of %s, the default branch not known" % (ref or "a ref not named")
        if ref == default_branch:
            if str(run.get("head_sha") or "") in landed:
                return "deploy", "started by deployment of the default branch (%s)" % ref
            return "untrusted", ("started by deployment of the default branch (%s) of a commit not seen on the "
                                 "default branch: possibly a commit SHA's (a pull request's preview)" % ref)
        return "untrusted", ("started by deployment of %s, not the default branch (%s) or a release's tag: "
                             "possibly a pull request's preview" % (ref or "a ref not named", default_branch))
    if deploy and event == "push":
        if _dependabot(run, branch):
            return "trusted", "a deploy workflow's push by Dependabot (%s), not a deploy" % (branch or "a ref not named")
        return "deploy", "a deploy workflow started by a push to %s" % (branch or "a ref not named")
    if deploy:
        return "deploy", "a deploy workflow started by %s" % event
    if event == "release":
        return "release", "started by release"
    if any(w.startswith("release") for w in words):
        return "release", "its workflow is named for a release"
    if RE_TAG.match(branch):
        return "release", "its head is a version tag"
    return "trusted", "%s on the repository's own refs" % (event or "a run")


def in_deploys(rec):
    """Whether a run record belongs in `deploys`: lane `deploy` (a deploy
    workflow's, a trusted event), and running, queued, or finished having
    run."""
    if not rec.get("deploy") or rec.get("lane") != "deploy":
        return False
    return rec.get("status") != "completed" or rec.get("conclusion") not in NOT_RAN + (None,)


def _own(b, own):
    """Whether B, a pull request's base repository as a run lists it, is OWN,
    the run's repository (by id, else by API url or full name)."""
    if b.get("id") is not None and own.get("id") is not None:
        return b.get("id") == own.get("id")
    bu = str(b.get("url") or "").lower()
    if bu and str(own.get("url") or ""):
        return bu == str(own.get("url")).lower()
    full = str(own.get("full_name") or "").lower()
    return bool(bu and full) and bu.rsplit("/repos/", 1)[-1] == full


def _fork_pr(run):
    """The head repository of a pull request into RUN's own repository whose
    head is a fork's, or "". GitHub lists on a run the open pull requests
    whose head is its branch in any repository: a fork's "sync upstream" one
    (its head this repository, its base the fork) is not this repository's
    and says nothing of the run, so only those whose base is this
    repository count."""
    own = run.get("repository") if isinstance(run.get("repository"), dict) else {}
    for p in run.get("pull_requests") or []:
        if not isinstance(p, dict):
            continue
        h = ((p.get("head") or {}).get("repo") or {}) if isinstance(p.get("head"), dict) else {}
        b = ((p.get("base") or {}).get("repo") or {}) if isinstance(p.get("base"), dict) else {}
        if not isinstance(h, dict) or not isinstance(b, dict) or not _own(b, own):
            continue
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


def landed(runs, default_branch):
    """The head SHAs of DEFAULT_BRANCH's push runs in RUNS, the repository's
    own: commits proven on the default branch (only a writer can push)."""
    out = set()
    for r in runs if default_branch else []:
        if not isinstance(r, dict) or str(r.get("event") or "") != "push":
            continue
        head_repo = ((r.get("head_repository") or {}).get("full_name") or "").lower()
        repo = ((r.get("repository") or {}).get("full_name") or "").lower()
        branch = str(r.get("head_branch") or "")
        branch = branch[len("refs/heads/"):] if branch.startswith("refs/heads/") else branch
        if branch == default_branch and not (head_repo and repo and head_repo != repo) and r.get("head_sha"):
            out.add(str(r["head_sha"]))
    return out


def release_tags(releases):
    """The tags of RELEASES that are published (a draft's tag may not exist
    yet)."""
    return {str(r["tag_name"]) for r in releases if isinstance(r, dict) and not r.get("draft")
            and isinstance(r.get("tag_name"), str) and r["tag_name"]}


def run_record(run, fleet, repo, pr_by_head=None, default_branch="", landed_shas=(), tags=()):
    ln, why = lane(run, default_branch, landed_shas, tags)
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
            "event": str(run.get("event") or ""), "actor": actor(run), "lane": ln, "lane_why": why, "deploy": is_deploy(run), "pr": pr,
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
        self._default = ""              # the default branch last seen (a pull request's base)
        self._landed = {}               # sha -> None: the default branch's push runs' heads seen, oldest first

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
                if what == "pulls":
                    self._default = _default_branch(js, []) or self._default
                if what == "runs" and isinstance(js, dict):
                    self._note_landed(landed(js.get("workflow_runs") or [], self._default))
            else:
                msg = (js or {}).get("message") if isinstance(js, dict) else ""
                self._lists[key] = dict(have, status=st,
                                        error="GitHub answered %s%s" % (st, (": " + msg) if msg else ""))

    def _note_landed(self, shas):
        """Keep SHAS, commits a push run showed on the default branch, past
        the runs page they were on (under the lock): a deployment run
        outlives its push run on the page. The newest LANDED_KEEP."""
        for sha in shas:
            self._landed.pop(sha, None)
            self._landed[sha] = None
        while len(self._landed) > LANDED_KEEP:
            del self._landed[next(iter(self._landed))]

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
                self._default = ""
                self._landed.clear()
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
            due = self._rounds % self.releases_every == 1 or self.releases_every == 1
            want = due or (repo.lower(), "releases") not in self._lists
        # The pull requests first: they carry the default branch, so a
        # snapshot taken between the two reads never lanes the new runs
        # without it.
        self._read(repo, "pulls", PULLS, tok)
        self._read(repo, "runs", RUNS, tok)
        if want:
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
            run_list = [r for r in (runs_js.get("workflow_runs") or [] if isinstance(runs_js, dict) else [])
                        if isinstance(r, dict) and r.get("id") is not None]
            default = self._default or _default_branch([], run_list)
            # The page's own, and those seen on earlier pages.
            self._note_landed(landed(run_list, default))
            shas = set(self._landed)
        prs = [pr_record(p, self.fleet, repo) for p in pulls_js
               if isinstance(p, dict) and isinstance(p.get("number"), int)]
        by_head = _open_heads(pulls_js)
        tags = release_tags(rel_js if isinstance(rel_js, list) else [])
        runs = [run_record(r, self.fleet, repo, by_head, default, shas, tags) for r in run_list]
        releases = [release_record(r, self.fleet, repo) for r in rel_js
                    if isinstance(r, dict) and r.get("id") is not None]
        ats = [v["at"] for v in reads.values() if v["at"]]
        return {"fleet": self.fleet, "repo": repo, "default_branch": default, "source": source, "error": error,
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


def _open_heads(pulls_js):
    """{head sha: number} of the open pull requests, None when not read."""
    if not isinstance(pulls_js, list):
        return None
    out = {}
    for p in pulls_js:
        if isinstance(p, dict) and isinstance(p.get("number"), int):
            sha = str((p.get("head") or {}).get("sha") or "") if isinstance(p.get("head"), dict) else ""
            if sha:
                out[sha] = p["number"]
    return out


def _default_branch(pulls_js, runs):
    """The repository's default branch: an open pull request's base
    repository says it, else a run's own repository if it carries it (the
    runs list's does not), else ""."""
    for p in pulls_js if isinstance(pulls_js, list) else []:
        b = ((p.get("base") or {}).get("repo") or {}) if isinstance(p, dict) and isinstance(p.get("base"), dict) else {}
        if isinstance(b, dict) and isinstance(b.get("default_branch"), str) and b["default_branch"]:
            return b["default_branch"]
    for r in runs:
        rp = r.get("repository")
        if isinstance(rp, dict) and isinstance(rp.get("default_branch"), str) and rp["default_branch"]:
            return rp["default_branch"]
    return ""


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
        return {"fleet": "", "repo": "", "default_branch": "", "source": "off", "error": "traffic is not read by this floor",
                "at": "", "runs": [], "prs": [], "releases": [], "deploys": [], "reads": {},
                "budget": {"per_hour": READS_PER_HOUR, "used": 0, "held": 0}, "interval": TRAFFIC_S}
    snap = TRAFFIC.snapshot()
    if TRAFFIC_S <= 0:
        snap["source"], snap["error"] = "off", "traffic reading is off (CREW_TRAFFIC_S=0)"
    return snap
