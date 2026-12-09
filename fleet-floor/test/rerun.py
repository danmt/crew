#!/usr/bin/env python3
"""The bus type `rerun` (#985), offline: GitHub is a function the test
answers, and the pinned ceremony's actions/ci-rerun/ci-rerun.sh is a stub
that records how it was run and prints ceremony 0.8.0's own outcome lines.

Covered: the registry (builders only, every field); reading the ask; the
limits (one answered ask a head, a box's hour, a pull request's day; a
malformed or limited ask spends none); the engine's own refusals (not
driver=crew, not the sender's pull request, the head moved, the run at
another head); the label set when the builder has not, and taken off when
nothing answered it; ci-rerun.sh's environment (the App's token, the
sender's login as ACTOR, no Actions variables); its outcome read (started,
refused with the gate, error, a started rerun whose bookkeeping failed, a
script killed at its timeout); the repository's maintain lock; the outcome
recorded once with its reply in the sender's inbox; the accept hook (a rerun
ask queued on the engine's one worker, never also a ceremony-maintain pass);
and the message id the bus hands its hooks.
"""

import base64
import fcntl
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

TMP = tempfile.mkdtemp(prefix="crew-rerun-test.")
os.environ["CREW_ENGINE_DIR"] = os.path.join(TMP, "state", "engine")
os.environ["CREW_HOST_STATE_DIR"] = os.path.join(TMP, "state")
os.environ["CREW_MAINTAIN_DIR"] = os.path.join(TMP, "state", "maintain")
os.environ["CREW_CONFIG_DIR"] = os.path.join(TMP, "config")
os.environ["CREW_FLEETS_DIR"] = os.path.join(TMP, "no-fleets")
os.environ["CREW_ETC_DIR"] = os.path.join(TMP, "etc")
os.environ["CREW_FLOOR_STORE"] = os.path.join(TMP, "fleet.sqlite")
os.environ["CREW_GITHUB_API"] = "http://127.0.0.1:9"
# An Actions step's variables: ci-rerun.sh must never see them.
os.environ["GITHUB_WORKFLOW"] = "ci"
os.environ["GITHUB_RUN_ID"] = "999"
os.environ["GITHUB_TOKEN"] = "ghp_AMBIENT"
os.makedirs(os.environ["CREW_CONFIG_DIR"])
for name in ("fleet.roster", "fleet.conf"):
    open(os.path.join(os.environ["CREW_CONFIG_DIR"], name), "w").close()
with open(os.path.join(os.environ["CREW_CONFIG_DIR"], "repos.txt"), "w") as f:
    f.write("acme/site\n")

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "server"))
from floor import bus, maintain, rerun, store  # noqa: E402

failures = []
passed = 0


def t(name, want, got):
    global passed
    if want == got:
        passed += 1
        print("ok   rerun: " + name)
    else:
        failures.append(name)
        print("FAIL rerun: %s  — expected [%r] got [%r]" % (name, want, got))


HEAD = "a" * 40
OTHER = "b" * 40
REPOS = ["acme/site"]
CER = os.path.join(TMP, "ceremony")
TREE = os.path.join(TMP, "tree")
LOG = os.path.join(TMP, "ci-rerun.log")
CTL = os.path.join(TMP, "ci-rerun.ctl")
os.makedirs(os.path.join(CER, "actions", "ci-rerun"))
os.makedirs(os.path.join(TREE, ".github"))
with open(os.path.join(TREE, ".github", "labels.conf"), "w") as f:
    f.write("driver=crew\npanel[builder-1]=rev-1\n")
with open(os.path.join(CER, "actions", "ci-rerun", "ci-rerun.sh"), "w") as f:
    f.write(r'''#!/usr/bin/env bash
{ echo "PWD $PWD"; env | grep -E '^(REPO|PR_NUMBER|ACTOR|EVENT_LABEL|LABELS_CONF|SELF_WORKFLOW|GH_TOKEN|GITHUB_[A-Z_]*)=' | sort; } >>"$CI_RERUN_LOG"
case "$(cat "$CI_RERUN_CTL")" in
  started) echo "ci-rerun: started attempt 2 of ci (run 555) at $(printf a%.0s {1..40}); rerun-owed removed" ;;
  other)   echo "ci-rerun: started attempt 2 of ci (run 556) at $(printf a%.0s {1..40}); rerun-owed removed" ;;
  verdict) echo "ci-rerun: refused at $(printf a%.0s {1..40}): gate verdict (actor=builder-1 evidence=aaaa run=555 conclusion=cancelled attempt=1)"
           echo "::warning::ci-rerun: refused" ;;
  actor)   echo "ci-rerun: refused at $(printf a%.0s {1..40}): gate actor (actor=builder-1)" ;;
  nolabel) echo "ci-rerun: rerun-owed could not be removed" >&2; exit 1 ;;
  apifail) echo "ci-rerun: the rerun of 555 could not be started" >&2; exit 1 ;;
  sleep)   exec sleep 30 ;;
  *)       echo "ci-rerun: missing config" >&2; exit 2 ;;
esac
''')
os.environ["CI_RERUN_LOG"] = LOG
os.environ["CI_RERUN_CTL"] = CTL
TOK = {"token": "ghs_APP", "actor": "crew-engine[bot]"}


def fake_prepare(repo):
    return TOK, {"driver": "crew", "pin": "0.8.0"}, CER, TREE


class GH:
    """GitHub, answered: the pull request, the run, the label writes."""

    def __init__(self, head=HEAD, author="builder-1", labels=(), run_head=HEAD, pr_status=200, run_status=200,
                 label_status=200, comments=(), comments_status=200):
        self.calls = []
        self.comments, self.comments_status = list(comments), comments_status
        self.head, self.author, self.labels, self.run_head = head, author, list(labels), run_head
        self.pr_status, self.run_status, self.label_status = pr_status, run_status, label_status

    def __call__(self, method, path, token, body=None):
        self.calls.append((method, path, token, body))
        if method == "GET" and "/comments?" in path:
            return self.comments_status, [{"body": b} for b in self.comments]
        if method == "GET" and "/pulls/" in path:
            return self.pr_status, {"head": {"sha": self.head}, "user": {"login": self.author},
                                    "labels": [{"name": n} for n in self.labels]}
        if method == "GET" and "/actions/runs/" in path:
            return self.run_status, {"id": 555, "head_sha": self.run_head}
        if method == "POST" and path.endswith("/labels"):
            return self.label_status, []
        if method == "DELETE":
            return 200, None
        return 404, None

    def writes(self):
        return [(m, p) for m, p, _t, _b in self.calls if m != "GET"]


def ctl(mode):
    with open(CTL, "w") as f:
        f.write(mode)
    open(LOG, "w").close()


def logged():
    with open(LOG) as f:
        return dict(ln.rstrip("\n").split("=", 1) if "=" in ln else ln.rstrip("\n").split(" ", 1) for ln in f if ln.strip())


def svc(gh=None, **kw):
    return rerun.service("acme/site", 12, HEAD, 555, "builder-1", prepare_fn=fake_prepare, gh=gh or GH(), **kw)


def raised(fn):
    try:
        fn()
    except rerun.Refused as e:
        return (e.kind, str(e), e.gate)
    return None


try:
    store.init()

    # --- the registry ----------------------------------------------------------------------
    rerun.register()
    ok = json.dumps({"type": "rerun", "repo": "acme/site", "ref": "pr/12", "head": HEAD, "run": "555"}).encode()
    t("registry-a-builder-may-ask", "accepted", bus.judge(ok, ["builder"])[1])
    t("registry-a-reviewer-may-not", "rejected", bus.judge(ok, ["reviewer"])[1])
    t("registry-every-field-is-required", ("rejected", True),
      (lambda v: (v[1], "head" in v[2]))(bus.judge(json.dumps({"type": "rerun", "repo": "acme/site", "ref": "pr/12",
                                                                "run": "5"}).encode(), ["builder"])))

    # --- reading the ask -------------------------------------------------------------------
    good = {"repo": "acme/site", "ref": "pr/12", "head": HEAD.upper(), "run": "555"}
    t("parse-a-whole-ask", ("acme/site", 12, HEAD, 555), rerun.parse(good, REPOS))
    t("parse-a-bare-number-is-a-pr", 12, rerun.parse(dict(good, ref="#12"), REPOS)[1])
    for name, bad in (("foreign-repo", {"repo": "else/where"}), ("an-issue", {"ref": "issue/12"}),
                      ("no-item", {"ref": "main"}), ("short-head", {"head": "abc"}), ("hex-only", {"head": "z" * 40}),
                      ("run-not-digits", {"run": "55a"}), ("run-zero", {"run": "0"}), ("repo-shape", {"repo": "nope"})):
        t("parse-refuses-%s" % name, "invalid", (raised(lambda: rerun.parse(dict(good, **bad), REPOS)) or [None])[0])

    # --- the limits --------------------------------------------------------------------------
    now = time.time()

    def row(box="b1", outcome="started", pr=12, head=HEAD, ago=60, repo="acme/site"):
        return {"at": store.now_iso(now - ago), "box": box, "outcome": outcome, "repo": repo, "pr": pr, "head": head}

    t("limit-none-when-fresh", None, rerun.limited([], "b1", "acme/site", 12, HEAD, now))
    t("limit-one-answered-ask-a-head", True,
      "already answered" in (rerun.limited([row(outcome="refused")], "b2", "acme/site", 12, HEAD[:9], now) or ""))
    t("limit-an-error-may-be-asked-again", None, rerun.limited([row(outcome="error")], "b1", "acme/site", 12, HEAD, now))
    t("limit-a-new-head-may-ask", None, rerun.limited([row()], "b1", "acme/site", 12, OTHER, now))
    t("limit-same-head-other-repo-is-not-it", None,
      rerun.limited([row(repo="acme/else")], "b1", "acme/site", 12, HEAD, now))
    hour = [row(pr=20 + i, head=str(i) * 40) for i in range(rerun.BOX_PER_HOUR)]
    t("limit-a-box-an-hour", True, "in the last hour" in (rerun.limited(hour, "b1", "acme/site", 12, HEAD, now) or ""))
    t("limit-the-hour-is-the-box's", None, rerun.limited(hour, "b2", "acme/site", 12, HEAD, now))
    t("limit-the-hour-passes", None,
      rerun.limited([dict(r, at=store.now_iso(now - 3700)) for r in hour], "b1", "acme/site", 12, HEAD, now))
    day = [row(outcome="error", ago=4000 + i, head=str(i) * 40) for i in range(rerun.PR_PER_DAY)]
    t("limit-a-pr-a-day", True, "in the last day" in (rerun.limited(day, "b9", "acme/site", 12, HEAD, now) or ""))
    junk = [row(outcome=o, head=str(i) * 40) for i, o in enumerate(["invalid", "limited"] * 5)]
    t("limit-refused-before-work-spends-nothing", None, rerun.limited(junk, "b1", "acme/site", 12, HEAD, now))

    # --- the service -------------------------------------------------------------------------
    ctl("started")
    g = GH()
    res = svc(g)
    env = logged()
    t("service-started", ("started", None, 2, 555), (res["outcome"], res["gate"], res["attempt"], res["rerun"]))
    t("service-runs-in-the-tree", TREE, env.get("PWD"))
    t("service-env", {"REPO": "acme/site", "PR_NUMBER": "12", "ACTOR": "builder-1", "EVENT_LABEL": "rerun-owed",
                      "LABELS_CONF": os.path.join(TREE, ".github", "labels.conf"), "SELF_WORKFLOW": "housekeeping",
                      "GH_TOKEN": "ghs_APP"},
      {k: v for k, v in env.items() if k != "PWD"})
    t("service-sets-the-label-the-builder-did-not", [("POST", "/repos/acme/site/issues/12/labels")], g.writes())
    t("service-with-the-app-token", {"ghs_APP"}, {c[2] for c in g.calls})
    ctl("started")
    g = GH(labels=["rerun-owed"])
    svc(g)
    t("service-a-label-already-there-is-left", [], g.writes())
    ctl("other")
    t("service-says-another-run-was-chosen", True, "not the 555 you named" in svc()["reason"])

    ctl("verdict")
    res = svc()
    t("service-refused-names-the-gate", ("refused", 3, True), (res["outcome"], res["gate"], "verdict" in res["reason"]))
    ctl("actor")
    t("service-refused-gate-1", 1, svc()["gate"])
    ctl("missing")
    g = GH()
    res = svc(g)
    t("service-error-says-the-exit", ("error", True), (res["outcome"], "exited 2" in res["reason"]))
    t("service-an-unanswered-label-of-its-own-is-taken-off",
      [("POST", "/repos/acme/site/issues/12/labels"), ("DELETE", "/repos/acme/site/issues/12/labels/rerun-owed")],
      g.writes())
    ctl("missing")
    g = GH(labels=["rerun-owed"])
    svc(g)
    t("service-the-builder's-label-is-never-taken-off", [], g.writes())
    ctl("nolabel")
    t("service-started-though-bookkeeping-failed", ("started", True),
      (lambda r: (r["outcome"], "label was not removed" in r["reason"]))(svc()))
    ctl("apifail")
    t("service-the-api-refusing-is-an-error", "error", svc()["outcome"])
    ctl("sleep")
    began = time.time()
    res = svc(timeout=1)
    t("service-killed-at-its-timeout", ("error", True, True),
      (res["outcome"], "killed after 1s" in res["reason"], time.time() - began < 10))

    ctl("started")
    t("service-not-the-senders-pr", "engine", (raised(lambda: svc(GH(author="someone"))) or [None])[0])
    t("service-head-moved-is-gate-2", ("engine", 2), (lambda r: (r[0], r[2]))(raised(lambda: svc(GH(head=OTHER)))))
    t("service-run-at-another-head", True, "not at the head you named" in raised(lambda: svc(GH(run_head=OTHER)))[1])
    t("service-run-unknown", "engine", raised(lambda: svc(GH(run_status=404)))[0])
    t("service-github-down-is-an-error", "error", raised(lambda: svc(GH(pr_status=0)))[0])
    t("service-label-write-refused", "error", raised(lambda: svc(GH(label_status=403)))[0])
    t("service-comments-unread-is-an-error", "error", raised(lambda: svc(GH(comments_status=502)))[0])
    t("service-refusals-run-nothing", "", open(LOG).read())
    started = "\U0001f501 rerun started at head `%s`\n\nattempt 2" % HEAD
    t("service-a-rerun-a-pass-started-is-not-asked-twice", True,
      "already started" in raised(lambda: svc(GH(comments=["\U0001f501 rerun owed at head " + HEAD, started])))[1])
    t("service-a-start-at-another-head-is-not-it", "started", svc(GH(comments=[started.replace(HEAD, OTHER)]))["outcome"])

    # The repository's maintain lock: a pass holding it holds the ask off.
    lock = maintain._path("locks", maintain.repo_key("acme/site") + ".lock")
    os.makedirs(os.path.dirname(lock), exist_ok=True)
    fd = os.open(lock, os.O_RDWR | os.O_CREAT)
    fcntl.flock(fd, fcntl.LOCK_EX)
    rerun.LOCK_WAIT_S = 0.5
    t("service-waits-for-the-maintain-lock", "error", (raised(lambda: svc()) or [None])[0])
    fcntl.flock(fd, fcntl.LOCK_UN)
    os.close(fd)
    t("service-after-the-lock", "started", svc()["outcome"])

    # prepare: what the engine will not run.
    saved = (rerun.engine.repo_token, maintain.settings, maintain.ensure_ceremony)
    rerun.engine.repo_token = lambda repo, deadline=None: None
    t("prepare-no-app", True, "no GitHub App" in raised(lambda: rerun.prepare("acme/site"))[1])
    rerun.engine.repo_token = lambda repo, deadline=None: TOK
    maintain.settings = lambda repo, token, deadline=None: {"driver": "actions", "conf": "x", "pin": None}
    t("prepare-not-driver-crew", True, "driver=actions" in raised(lambda: rerun.prepare("acme/site"))[1])
    maintain.settings = lambda repo, token, deadline=None: {"driver": "crew", "conf": "driver=crew\n", "pin": "0.8.0"}
    maintain.ensure_ceremony = lambda tag, log=None, deadline=None: CER
    p = rerun.prepare("acme/site")
    t("prepare-writes-the-tree", "driver=crew\n", open(os.path.join(p[3], ".github", "labels.conf")).read())
    rerun.engine.repo_token, maintain.settings, maintain.ensure_ceremony = saved

    # --- the handler: recorded once, replied ------------------------------------------------
    def handle(box, mid, msg, outcome="started", login="builder-1", boom=None):
        def fake(repo, pr, head, run, actor):
            if boom:
                raise boom
            seen.append((repo, pr, head, run, actor))
            return {"outcome": outcome, "gate": 3 if outcome == "refused" else None, "attempt": None,
                    "rerun": None, "reason": "said"}
        return rerun.handle(box, mid, msg, repos=REPOS, login_of=lambda b: login, service_fn=fake)

    def inbox(box, mid):
        conn = store.connect()
        try:
            r = conn.execute("SELECT body FROM bus_replies WHERE box=? AND name=?", (box, mid + ".reply")).fetchone()
            return json.loads(r["body"]) if r else None
        finally:
            conn.close()

    seen = []
    ask = {"type": "rerun", "repo": "acme/site", "ref": "pr/12", "head": HEAD, "run": "555"}
    res = handle("b1", "m1", ask)
    rep = inbox("b1", "m1")
    t("handle-runs-the-service-as-the-sender", [("acme/site", 12, HEAD, 555, "builder-1")], seen)
    t("handle-replies-to-the-sender", ("m1", "rerun", "started", "acme/site", 12, HEAD, 555),
      (rep["re"], rep["type"], rep["outcome"], rep["repo"], rep["pr"], rep["head"], rep["run"]))
    res = handle("b1", "m2", ask)
    t("handle-the-same-head-twice-is-limited", ("refused", True),
      (res["outcome"], inbox("b1", "m2")["reason"].startswith("limited: this head was already answered")))
    t("handle-a-limited-ask-runs-nothing", 1, len(seen))
    res = handle("b1", "m3", dict(ask, head="nothex"))
    t("handle-a-malformed-ask-is-refused", ("refused", True), (res["outcome"], res["reason"].startswith("invalid: ")))
    res = handle("b1", "m4", dict(ask, ref="pr/13"), login="")
    t("handle-an-unknown-login-is-refused", ("refused", True), (res["outcome"], "GitHub login" in res["reason"]))
    res = handle("b1", "m5", dict(ask, ref="pr/14"), boom=RuntimeError("kaput"))
    t("handle-a-crash-is-an-error", ("error", "RuntimeError: kaput"), (res["outcome"], inbox("b1", "m5")["reason"]))
    res = handle("b1", "m6", dict(ask, ref="pr/15"), outcome="refused")
    t("handle-a-gate-refusal-carries-the-gate", 3, inbox("b1", "m6")["gate"])
    rerun.record("b1", "m1", {"outcome": "error", "reason": "again"}, {})
    t("handle-recorded-once", "started", inbox("b1", "m1")["outcome"])
    conn = store.connect()
    rows = conn.execute("SELECT msg_id, verdict FROM events WHERE kind='rerun-outcome' ORDER BY seq").fetchall()
    conn.close()
    t("handle-the-event-log", [("m1", "started"), ("m2", "limited"), ("m3", "invalid"), ("m4", "refused"),
                               ("m5", "error"), ("m6", "refused")], [(r[0], r[1]) for r in rows])
    t("handle-limits-read-the-log", True,
      "already answered" in (rerun.limited(rerun.recent(store.connect(), time.time()), "b2", "acme/site", 12, HEAD,
                                           time.time()) or ""))
    t("reply-fits-the-bus", True, bus.reply_fits(rerun.reply_body("m", {"outcome": "error", "reason": "\u00e9" * 5000},
                                                                  {"repo": "acme/site"})))

    # --- the accept hook ------------------------------------------------------------------------
    logs = []
    asks = maintain.Asks(repos=lambda: REPOS, run_item=lambda *a: "a pass ran", log=logs.append)
    got = []
    t("hook-not-a-rerun-is-not-ours", False, rerun.on_message("b1", "note", ask, "m9", asks=asks))
    t("hook-a-rerun-is-queued", True, rerun.on_message(
        "b1", "rerun", ask, "m9", asks=asks,
        handler=lambda box, mid, msg: got.append((box, mid)) or {"outcome": "started", "reason": "ok"}))
    asks.drain()
    t("hook-runs-the-handler-with-the-id", [("b1", "m9")], got)
    t("hook-logs-the-outcome", True, any("rerun from b1 started" in m for m in logs))
    t("hook-a-rerun-is-never-also-a-pass", False, asks.from_message("b1", "rerun", ask, "m9"))
    t("hook-a-crash-is-logged", True, rerun.on_message(
        "b1", "rerun", ask, "m10", asks=asks, handler=lambda *a: 1 / 0) and asks.drain()
      and any("failed — ZeroDivisionError" in m for m in logs))

    # The bus hands each hook the message id, the name its reply goes under.
    hooked = []
    line = "MSG m11 %s\n" % base64.b64encode(json.dumps(ask).encode()).decode()
    proc = subprocess.Popen(["bash", "-c", "printf '%s'; sleep 0.3" % line], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE)
    bus.serve_stream("b1", proc, roles_for=lambda b: ["builder"], deadline_s=5,
                     on_accept=[lambda box, mtype, m, mid: hooked.append((box, mtype, mid))])
    proc.wait()
    t("bus-hands-the-hook-the-message-id", [("b1", "rerun", "m11")], hooked)
finally:
    shutil.rmtree(TMP, ignore_errors=True)

print("rerun: passed %d, failed %d" % (passed, len(failures)))
sys.exit(1 if failures else 0)
