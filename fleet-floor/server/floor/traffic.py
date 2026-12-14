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

THE LANE of a run is crew's classification, from the run's own facts (its
workflow file, its name, the event that started it, whether its head lives
in a fork), first match wins:

  untrusted  started by a pull request event (`pull_request`,
             `pull_request_target`, `pull_request_review…`) or by
             `issue_comment` (a comment can run a pull request's code), or
             from a fork's head, or a `workflow_run` whose head repository is
             gone (a deleted fork): it runs code that has not landed;
  hosted     a GitHub-run dynamic workflow (its path is `dynamic/…`: Pages,
             CodeQL default setup, Dependabot), not a file of the repository;
  deploy     the event is `deployment` / `deployment_status`, or a word of the
             workflow's file name or name starts with `deploy`;
  release    the event is `release`, or a word of the file name or name
             starts with `release`, or its head branch is a tag-like
             `v1.2.3` / `1.2.3`;
  trusted    anything else: a push, a schedule, a dispatch, a merge group,
             on the repository's own refs.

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
OK_CONCLUSIONS = ("success", "neutral", "skipped")
RE_TAG = re.compile(r"^v?\d+\.\d+\.\d+([.-].*)?$")
RE_REPO = engine.RE_REPO


def _words(*texts):
    out = []
    for t in texts:
        out.extend(w for w in re.split(r"[^a-z0-9]+", (t or "").lower()) if w)
    return out


def lane(run):
    """(lane, why) for one workflow run as GitHub lists it."""
    run = run if isinstance(run, dict) else {}
    path = str(run.get("path") or "")
    name = str(run.get("name") or "")
    event = str(run.get("event") or "")
    head_repo = ((run.get("head_repository") or {}).get("full_name") or "").lower()
    repo = ((run.get("repository") or {}).get("full_name") or "").lower()
    # What runs code that has not landed is untrusted before anything else,
    # a GitHub-run dynamic workflow on a fork's pull request too.
    if event in PR_EVENTS:
        return "untrusted", "started by %s" % event
    if event in COMMENT_EVENTS:
        return "untrusted", "started by %s: a comment can run it on a pull request's code" % event
    if head_repo and repo and head_repo != repo:
        return "untrusted", "its head is in a fork (%s)" % head_repo
    if event == "workflow_run" and not head_repo:
        return "untrusted", "workflow_run whose head repository is gone (a deleted fork)"
    if path.startswith("dynamic/"):
        return "hosted", "a GitHub-run dynamic workflow (%s)" % path
    words = _words(os.path.basename(path).rsplit(".", 1)[0], name)
    if event in ("deployment", "deployment_status"):
        return "deploy", "started by %s" % event
    if any(w.startswith("deploy") for w in words):
        return "deploy", "its workflow is named for a deploy"
    if event == "release":
        return "release", "started by release"
    if any(w.startswith("release") for w in words):
        return "release", "its workflow is named for a release"
    if RE_TAG.match(str(run.get("head_branch") or "")):
        return "release", "its head is a version tag"
    return "trusted", "%s on the repository's own refs" % (event or "a run")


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
            "event": str(run.get("event") or ""), "lane": ln, "lane_why": why, "pr": pr,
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
                "deploys": [r for r in runs if r["lane"] == "deploy"],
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
