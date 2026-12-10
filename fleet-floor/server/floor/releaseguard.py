"""The release guard between ticks (#985): a push or a `release` label change
on a pull request of a repository on `driver=crew` runs its `--pr` pass at once.

WHY. Ceremony's release guard (the `release-label` App check run, required
by branch protection) is judged per head and per `release` label state.
`ceremony-maintain` evaluates it for every pull request that moved, but the
`--repo` pass runs only every five minutes (floor/maintain.py's tick). A
label taken off a release PR at an unchanged head would leave that head's
green verdict, judged with the label on, standing until then. The design
("The release guard"): the engine evaluates the guard whenever it sees the
PR change, a push or a label.

HOW IT SEES. The engine host takes no webhooks, so the floor polls. Every
WATCH_S seconds, for each repository of this fleet's registry on
driver=crew, one conditional GET of its open pull requests (newest update
first, one page) with the ETag of the last answer. Unchanged, GitHub
answers 304, which costs no rate limit. Changed, the list is compared with
the last one, PR by PR, on what the guard judges:

  - the head SHA (a push, a force-push);
  - whether it carries the `release` label (the guard's own label name);
  - its base branch (a retarget changes which version it releases from);
  - a pull request not on the last list (opened, or reopened).

Each difference queues `ceremony-maintain --pr N` on the floor's one Asks
worker, behind every outbox ask (a box waits on those; these are the
engine's own), which runs the guard and posts the check run (and whatever else
that item's pass does). Other label changes are not the guard's business,
and the engine's own label writes would otherwise ask for a pass after
every pass. The first list a floor reads is only remembered: what changed
before it is the tick's.

WHICH REPOSITORIES. This fleet's registry, as the floor's Asks reads it.
Whether one is on `driver=crew` is read through maintain.settings (labels.conf
and the ceremony pin at the default branch) at most every DRIVER_TTL_S, so
a repository moving on or off `driver=crew` is seen within that. One with no
App, not on driver=crew, or refused (an old pin) is not polled and its list
is dropped. A read GitHub would not answer just now (unreachable, a 5xx, a
rate limit: maintain.Unread, engine.EngineError, a token not minted) is
not cached and drops nothing, so a change made meanwhile is still seen on
the next good list. Reasons are logged once, when they change.

Nothing is written here and nothing is kept on disk: a restarted floor
starts from a fresh list, and the tick covers the gap. Stdlib only.
"""

import threading
import time

from floor import engine
from floor import maintain

WATCH_S = maintain._env_int("CREW_MAINTAIN_WATCH_S", 30)   # 0 turns the watch off
DRIVER_TTL_S = maintain._env_int("CREW_MAINTAIN_WATCH_DRIVER_S", 300)
RELEASE_LABEL = "release"
LIST_TIMEOUT_S = 15
PULLS = "/repos/%s/pulls?state=open&sort=updated&direction=desc&per_page=100"


def snapshot(pulls):
    """{number: (head sha, base ref, carries `release`)} from a pulls list."""
    out = {}
    for p in pulls if isinstance(pulls, list) else []:
        if not isinstance(p, dict) or not isinstance(p.get("number"), int):
            continue
        labels = [lb.get("name") for lb in p.get("labels") or [] if isinstance(lb, dict)]
        out[p["number"]] = ((p.get("head") or {}).get("sha") or "", (p.get("base") or {}).get("ref") or "",
                            RELEASE_LABEL in labels)
    return out


def changes(old, new):
    """[(number, why)] for each pull request of NEW whose guard facts differ
    from OLD's, in number order."""
    out = []
    for n in sorted(new):
        head, base, rel = new[n]
        if n not in old:
            out.append((n, "opened or reopened"))
            continue
        was_head, was_base, was_rel = old[n]
        why = []
        if head != was_head:
            why.append("head moved to %s" % head[:12])
        if rel != was_rel:
            why.append("release label %s" % ("added" if rel else "removed"))
        if base != was_base:
            why.append("retargeted to %s" % base)
        if why:
            out.append((n, ", ".join(why)))
    return out


class Watch:
    """One fleet's watch. Every collaborator is replaceable in tests."""

    def __init__(self, repos=None, ask=None, token=None, get=None, settings=None, clock=None, log=None):
        self._repos = repos or maintain.fleet_repos
        self._ask = ask or (lambda repo, n, why: maintain.asks().ask(repo, "pr", n, why, low=True))
        self._token = token or engine.repo_token
        self._get = get or engine.get_if_changed
        self._settings = settings or maintain.settings
        self._clock = clock or time.time
        self._log = log or maintain._floor_log
        self._seen = {}      # repo (lower) -> snapshot
        self._etag = {}      # repo (lower) -> the ETag of that list (set and dropped with it)
        self._driver = {}    # repo (lower) -> (why not watched, or None; read at)
        self._said = {}      # repo (lower) -> the last reason logged

    def _say(self, key, why):
        if self._said.get(key) != why:
            self._said[key] = why
            if why:
                self._log("release guard: %s" % why)

    def _forget(self, key):
        self._seen.pop(key, None)
        self._etag.pop(key, None)

    def _why_not(self, repo, key, tok):
        """(why, transient): why None when REPO is driver=crew, else why it
        is not watched. A verdict about the repository (its driver, a pin
        refused) is cached for DRIVER_TTL_S; a read GitHub would not answer
        just now is transient: not cached, and the list held is kept."""
        now = self._clock()
        hit = self._driver.get(key)
        if hit and now - hit[1] < DRIVER_TTL_S:
            return hit[0], False
        try:
            s = self._settings(repo, tok["token"])
            why = None if s["driver"] == "crew" else "%s is driver=%s — not watched" % (repo, s["driver"])
        except (maintain.Unread, engine.EngineError) as e:
            return "%s not read this round — %s" % (repo, e), True
        except maintain.Refused as e:
            why = "%s not watched — %s" % (repo, e)
        self._driver[key] = (why, now)
        return why, False

    def poll(self, repo):
        """One look at REPO. Returns the [(number, why)] it asked passes for."""
        key = repo.lower()
        try:
            tok = self._token(repo)
        except engine.EngineError as e:
            # A token GitHub would not mint just now (or an installation
            # missing, which polls nothing either way): the list held stays,
            # so a change made meanwhile is still seen when it comes back.
            self._say(key, "%s not read this round — %s" % (repo, e))
            return []
        if tok is None:
            self._forget(key)
            self._say(key, None)
            return []
        why, transient = self._why_not(repo, key, tok)
        if why:
            if not transient:
                self._forget(key)
            self._say(key, why)
            return []
        try:
            st, js, etag = self._get(PULLS % repo, tok["token"], self._etag.get(key), LIST_TIMEOUT_S)
        except engine.EngineError as e:
            self._say(key, "%s's pull requests not read — %s" % (repo, e))
            return []
        if st == 304:
            self._say(key, None)
            return []
        if st != 200 or not isinstance(js, list):
            self._say(key, "%s's pull requests not read (%s: %s)" % (repo, st, engine._gh_message(js)))
            return []
        self._say(key, None)
        new = snapshot(js)
        old = self._seen.get(key)
        self._seen[key], self._etag[key] = new, etag
        if old is None:
            return []
        asked = changes(old, new)
        for n, why in asked:
            self._ask(repo, n, "release guard: %s" % why)
        return asked

    def round(self):
        """One look at every repository of the fleet."""
        try:
            repos = [r.strip() for r in self._repos() if r.strip()]
        except Exception as e:                              # noqa: BLE001
            self._say("", "the fleet's registry could not be read — %s: %s" % (type(e).__name__, e))
            return
        live = set()
        for repo in repos:
            if not maintain.RE_REPO.match(repo):
                continue
            live.add(repo.lower())
            try:
                self.poll(repo)
            except Exception as e:                          # noqa: BLE001
                self._say(repo.lower(), "%s: the watch failed — %s: %s" % (repo, type(e).__name__, e))
        for key in list(self._seen):
            if key not in live:
                self._forget(key)

    def loop(self, interval=None, stop=None):
        interval = WATCH_S if interval is None else interval
        stop = stop or threading.Event()
        while not stop.is_set():
            try:
                self.round()
            except Exception as e:                          # noqa: BLE001 — the thread outlives any round
                try:
                    self._log("release guard: a round failed — %s: %s" % (type(e).__name__, e))
                except Exception:                           # noqa: BLE001
                    pass
            stop.wait(interval)

    def start(self):
        """The watch's own daemon thread; nothing when WATCH_S is 0."""
        if WATCH_S <= 0:
            return None
        t = threading.Thread(target=self.loop, daemon=True, name="release-guard-watch")
        t.start()
        return t
