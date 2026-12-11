#!/usr/bin/env python3
"""The bus type `remedy` and role-service streams (#994 part 2), offline:
GitHub is a function the test answers.

Covered: the registry (the mechanic's service stream only); the bus refusing
a remedy from any box stream (a mechanic box's included) and from another
role's service stream, and a box type from a service stream; floor/services.py
(the per-host switch, the sender "<box>/<user>", the role from the host's own
configuration and never the box, the command: as the role's user, env -i, a
root-owned tree, nothing in box's stamp mode); the message read again
(repo, staged issue, vocabulary, staged box that is also a project fleet's
member now, hold lane and time, the reason; the line rebuilt, never the
message's); the post as the App (the comment ends in the line and carries
the message id, labels `remedied` + `proposal`, or `remedied` alone under
ring1; a closed, already remedied or unlabelled issue refused; a half-done
post finished without a second comment); an unreadable policy read as
propose; the outcome recorded once with its reply; the accept hook; a
restart, which re-queues every unanswered remedy; OWN_SERVICE.
"""

import json
import os
import shutil
import sys
import tempfile
import time

TMP = tempfile.mkdtemp(prefix="crew-remedy-test.")
os.environ["CREW_ENGINE_DIR"] = os.path.join(TMP, "state", "engine")
os.environ["CREW_HOST_STATE_DIR"] = os.path.join(TMP, "state")
os.environ["CREW_MAINTAIN_DIR"] = os.path.join(TMP, "state", "maintain")
os.environ["CREW_CONFIG_DIR"] = os.path.join(TMP, "fleets", "mechanic")
os.environ["CREW_FLEETS_DIR"] = os.path.join(TMP, "fleets")
os.environ["CREW_ETC_DIR"] = os.path.join(TMP, "etc")
os.environ["CREW_FLOOR_STORE"] = os.path.join(TMP, "fleet.sqlite")
os.environ["CREW_GITHUB_API"] = "http://127.0.0.1:9"
os.environ["CREW_BOX_ENTRY_MODE"] = "user"
FLEETS = os.environ["CREW_FLEETS_DIR"]
for fid, roster in (("mechanic", "m1 claude mechanic\n"), ("site", "b1 claude builder\nb2 claude reviewer\n"),
                    ("sentinel", "s1 claude sentinel\n")):
    d = os.path.join(FLEETS, fid)
    os.makedirs(d)
    with open(os.path.join(d, "fleet.roster"), "w") as f:
        f.write(roster)
    open(os.path.join(d, "fleet.conf"), "w").close()
MECH = os.environ["CREW_CONFIG_DIR"]
with open(os.path.join(MECH, "repos.txt"), "w") as f:
    f.write("acme/home\n")

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "server"))
from floor import boxentry, bus, maintain, remedy, services, store  # noqa: E402

failures = []
passed = 0


def t(name, want, got):
    global passed
    if want == got:
        passed += 1
        print("ok   remedy: " + name)
    else:
        failures.append(name)
        print("FAIL remedy: %s  — expected [%r] got [%r]" % (name, want, got))


NOW = time.time()
SOON = time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime(NOW + 3600))
LATE = time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime(NOW + 9 * 86400))
STAGE = {"home": "acme/home", "issues": {7, 8}, "boxes": {"b1", "b2", "s1", "gone"}}
MEMBERS = {"b1": "site", "b2": "site"}
KEY = "hostbox/crew-svc-mechanic-host"


def msg(**kw):
    m = {"type": "remedy", "repo": "acme/home", "ref": "issue/7", "action": "restart", "target": "b1",
         "line": "crew-action: restart b1", "body": "the box is wedged"}
    m.update(kw)
    return {k: v for k, v in m.items() if v is not None}


def refusal(m, stage=STAGE, members=MEMBERS):
    try:
        remedy.parse(m, "acme/home", stage, members, NOW)
        return "accepted"
    except remedy.Refused as e:
        return str(e)


class GH:
    """A stub GitHub: one issue, its comments, and what was posted."""

    def __init__(self, state="open", labels=("needs-action",), comments=(), fail=None):
        self.issue = {"number": 7, "state": state, "labels": [{"name": x} for x in labels]}
        self.comments = list(comments)
        self.calls = []
        self.fail = fail or {}

    def __call__(self, method, path, token, body=None):
        self.calls.append((method, path.split("?")[0], body))
        for (m, frag), st in self.fail.items():
            if m == method and frag in path:
                return st, None
        if method == "GET" and path.endswith("/issues/7"):
            return 200, self.issue
        if method == "GET" and "/comments" in path:
            return 200, list(self.comments)
        if method == "POST" and path.endswith("/comments"):
            self.comments.append({"body": body["body"]})
            return 201, {}
        if method == "POST" and path.endswith("/labels"):
            self.issue["labels"] += [{"name": x} for x in body["labels"]]
            return 200, []
        return 404, None

    def posted(self):
        return [(m, p, b) for m, p, b in self.calls if m == "POST"]


def tok(repo):
    return {"token": "ghs_APP", "actor": "crew-engine[bot]"}


def inbox(box, mid):
    conn = store.connect()
    try:
        r = conn.execute("SELECT body FROM bus_replies WHERE box=? AND name=?", (box, mid + ".reply")).fetchone()
        return json.loads(r["body"]) if r else None
    finally:
        conn.close()


try:
    # --- the registry and the bus ----------------------------------------------
    remedy.register()
    t("registered-for-the-mechanic-service-only", ({"mechanic"}, "service"),
      (bus.TYPES["remedy"]["roles"], bus.TYPES["remedy"]["via"]))
    raw = json.dumps(msg()).encode()
    t("box-stream-remedy-is-rejected-even-from-a-mechanic-box",
      ("rejected", "'remedy' is taken only from a role service's own outbox, never from a box"),
      bus.judge(raw, ["mechanic"])[1:])
    t("service-stream-remedy-from-the-mechanic-is-accepted", "accepted",
      bus.judge(raw, ["mechanic"], via="service")[1])
    t("service-stream-remedy-from-another-role-is-rejected", "rejected",
      bus.judge(raw, ["sentinel"], via="service")[1])
    bus.register_type("test-box-type", ("mechanic",))
    t("service-stream-may-not-send-a-box-type", ("rejected", "a role service may not send 'test-box-type'"),
      bus.judge(b'{"type":"test-box-type"}', ["mechanic"], via="service")[1:])
    try:
        bus.register_type("x", ("a",), via="mail")
        t("a-type-with-an-unknown-via-is-refused", "refused", "registered")
    except ValueError:
        t("a-type-with-an-unknown-via-is-refused", "refused", "refused")
    t("own-service-holds-remedy-so-no-pass-is-queued-beside-it", False,
      maintain.Asks(repos=lambda: ["acme/home"], run_item=lambda *a: "x").from_message(
          KEY, "remedy", msg(), "m1"))

    # --- floor/services.py: the switch, the sender, the role, the command --------
    t("no-switch-no-service", ([], []), (services.configured(), services.keys()))
    with open(os.path.join(MECH, "fleet.conf"), "w") as f:
        f.write('MECHANIC_SERVICE_BOX="hostbox"\n')
    t("switch-names-the-box", [("hostbox", "mechanic", "host")], services.configured())
    t("sender-is-box-slash-user", [KEY], services.keys())
    t("another-fleets-conf-collects-nothing", [], services.configured(os.path.join(FLEETS, "site")))
    with open(os.path.join(os.path.join(FLEETS, "site"), "fleet.conf"), "w") as f:
        f.write("MECHANIC_SERVICE_BOX=Bad_Box!\n")
    t("a-switch-that-is-no-box-name-is-ignored", [], services.configured(os.path.join(FLEETS, "site")))
    t("role-comes-from-the-user-the-host-entered-as", ["mechanic"], services.roles_for(KEY))
    t("an-unconfigured-role-user-has-no-role", [], services.roles_for("hostbox/crew-svc-sentinel-host"))
    t("a-role-under-another-fleet-has-no-role", [], services.roles_for("hostbox/crew-svc-mechanic-site"))
    t("junk-keys-have-no-role", [[], [], []],
      [services.roles_for(k) for k in ("hostbox", "hostbox/root", "/crew-svc-mechanic-host")])
    t("the-command-enters-as-the-role-user-clean-from-roots-tree",
      ["box", "exec", "--user", "crew-svc-mechanic-host", "hostbox", "--", "/usr/bin/env", "-i",
       "PATH=/usr/bin:/bin", "/usr/bin/python3", "-I", "/opt/crew/shared/bin/crew-service-outbox-watch.py",
       "--dir", "/var/lib/crew-services/host/mechanic"], services.watch_command(KEY))
    boxentry._mode = "stamp"
    t("stamp-mode-collects-no-service", [], services.keys())
    boxentry._mode = "user"
    pokes = []

    class _B:
        def poke(self, k):
            pokes.append(k)
    p = services.poker(_B())
    p("other")
    p("hostbox")
    t("a-box-coming-up-drains-its-services", [KEY], pokes)

    # --- the message, read again ------------------------------------------------
    t("a-good-message-parses", (7, "crew-action: restart b1", "the box is wedged"),
      remedy.parse(msg(), "acme/home", STAGE, MEMBERS, NOW)[:3])
    t("the-line-is-rebuilt-never-the-messages", "crew-action: restart b1",
      remedy.parse(msg(line="crew-action: drain b2"), "acme/home", STAGE, MEMBERS, NOW)[1])
    t("hold-line", "crew-action: hold b1 build until %s" % SOON,
      remedy.parse(msg(action="hold", lane="build", until=SOON), "acme/home", STAGE, MEMBERS, NOW)[1])
    t("none-line", "crew-action: none", remedy.parse(msg(action="none", target=None), "acme/home", STAGE,
                                                     MEMBERS, NOW)[1])
    t("refused-another-repo", "repo must be the mechanic's home, acme/home", refusal(msg(repo="acme/site")))
    t("refused-a-staging-of-another-home", "the host's staging names another home (acme/x)",
      refusal(msg(), dict(STAGE, home="acme/x")))
    t("refused-a-pull-request-ref", "ref must name an issue (issue/N)", refusal(msg(ref="pr/7")))
    t("refused-an-issue-not-staged", "#9 is not a diagnosis the host staged", refusal(msg(ref="issue/9")))
    t("refused-an-action-off-the-vocabulary", "'reboot' is not an action the host runs "
      "(hold, restart, restage, drain, none)", refusal(msg(action="reboot")))
    t("refused-a-box-not-staged", "'b9' is not a box the host staged", refusal(msg(target="b9")))
    t("refused-a-staged-box-no-longer-on-a-roster", "'gone' is no project fleet's member",
      refusal(msg(target="gone")))
    t("refused-a-chair", "'s1' is no project fleet's member", refusal(msg(target="s1")))
    t("refused-a-hold-past-8-days", "the hold's time must be within the next 8 days",
      refusal(msg(action="hold", lane="build", until=LATE)))
    t("refused-a-hold-without-lane", "a hold reads: hold <target> <lane> until <YYYY-MM-DDTHH:MMZ>",
      refusal(msg(action="hold", until=SOON)))
    t("refused-a-lane-on-a-restart", "only a hold takes a lane and a time", refusal(msg(lane="build")))
    t("refused-a-target-on-none", "`none` takes no target", refusal(msg(action="none")))
    t("refused-an-action-line-in-the-reason", "the reason may not carry a `crew-action:` line",
      refusal(msg(body="ok\ncrew-action: drain b2")))
    t("refused-control-characters", "the reason may not carry control characters or an HTML comment",
      refusal(msg(body="a\x1bb")))
    t("refused-a-forged-marker", "the reason may not carry control characters or an HTML comment",
      refusal(msg(body="x <!-- crew-remedy y -->")))
    t("refused-an-empty-reason", "the reason (body) must say why, in plain text", refusal(msg(body="  ")))

    # --- the post, as the App ---------------------------------------------------
    gh = GH()
    res = remedy.post("acme/home", 7, "crew-action: restart b1", "wedged", "mid1", "propose", gh=gh, token_of=tok)
    posted = gh.posted()
    t("posted-a-comment-ending-in-the-line", "wedged\n\n<!-- crew-remedy mid1 -->\ncrew-action: restart b1",
      posted[0][2]["body"])
    t("labelled-remedied-and-proposal-under-propose", ["remedied", "proposal"], posted[1][2]["labels"])
    t("outcome-posted", "posted", res["outcome"])
    gh = GH()
    remedy.post("acme/home", 7, "crew-action: restart b1", "wedged", "mid2", "ring1", gh=gh, token_of=tok)
    t("labelled-remedied-alone-under-ring1", ["remedied"], gh.posted()[1][2]["labels"])

    def post_refusal(gh):
        try:
            remedy.post("acme/home", 7, "crew-action: restart b1", "wedged", "mid3", "propose", gh=gh, token_of=tok)
            return "posted", [p[0] for p in gh.posted()]
        except remedy.Refused as e:
            return str(e), [p[0] for p in gh.posted()]
    t("refused-a-closed-issue", ("#7 is closed", []), post_refusal(GH(state="closed")))
    t("refused-an-issue-already-remedied", ("#7 is already remedied", []),
      post_refusal(GH(labels=("needs-action", "remedied"))))
    t("refused-an-issue-not-a-diagnosis", ("#7 is not labelled needs-action", []), post_refusal(GH(labels=())))
    half = GH(comments=[{"body": "wedged\n\n<!-- crew-remedy mid3 -->\ncrew-action: restart b1"}])
    t("a-half-done-post-is-finished-without-a-second-comment", ("posted", ["POST"]), post_refusal(half))
    done_mine = GH(labels=("needs-action", "remedied"),
                   comments=[{"body": "<!-- crew-remedy mid3 -->"}])
    t("its-own-remedied-issue-is-finished-not-refused", "posted", post_refusal(done_mine)[0])
    t("a-failed-comment-is-an-error-and-labels-nothing", ("the comment could not be posted on #7 (502)", ["POST"]),
      post_refusal(GH(fail={("POST", "/comments"): 502})))
    try:
        remedy.post("acme/home", 7, "l", "r", "m", "propose", gh=GH(), token_of=lambda repo: None)
        t("no-app-is-an-error", "error", "posted")
    except remedy.Refused as e:
        t("no-app-is-an-error", "error", e.kind)

    # --- policy -------------------------------------------------------------------
    from floor import policy
    real = policy.snapshot
    policy.snapshot = lambda: {"keys": [{"key": "MECHANIC_AUTONOMY", "value": "ring1"}]}
    t("autonomy-ring1-read-from-policy", "ring1", remedy.autonomy())
    policy.snapshot = lambda: {"error": "crew policy exited 1"}
    t("autonomy-unreadable-is-propose", "propose", remedy.autonomy())

    def boom():
        raise RuntimeError("no cli")
    policy.snapshot = boom
    t("autonomy-failing-is-propose", "propose", remedy.autonomy())
    policy.snapshot = real

    # --- the host's staged copy ---------------------------------------------------
    try:
        remedy.staged(os.path.join(TMP, "none.json"))
        t("no-staged-copy-is-a-refusal", "refused", "read")
    except remedy.Refused:
        t("no-staged-copy-is-a-refusal", "refused", "refused")
    sp = services.staged_path("mechanic")
    os.makedirs(os.path.dirname(sp))
    with open(sp, "w") as f:
        json.dump({"home": "acme/home", "boxes": ["b1", "Bad Box"], "diagnoses": [{"number": 7}, {"number": "8"},
                                                                                  {"number": True}]}, f)
    t("staged-copy-read-strictly", {"home": "acme/home", "issues": {7}, "boxes": {"b1"}}, remedy.staged())
    t("project-members-read-now-chairs-excluded", {"b1": "site", "b2": "site"}, remedy.project_members())

    # --- handle: recorded once, with its reply -----------------------------------
    gh = GH()
    res = remedy.handle(KEY, "h1", msg(), stage=STAGE, members=MEMBERS, mode="propose", gh=gh, token_of=tok,
                        home="acme/home")
    t("handle-posts", "posted", res["outcome"])
    t("handle-replies-to-the-service", ("posted", "remedy"), (lambda r: (r["outcome"], r["type"]))(inbox(KEY, "h1")))
    t("handle-answers-once", None, remedy.handle(KEY, "h1", msg(), stage=STAGE, members=MEMBERS, mode="propose",
                                                  gh=GH(), token_of=tok, home="acme/home"))
    res = remedy.handle(KEY, "h2", msg(ref="issue/9"), stage=STAGE, members=MEMBERS, mode="propose", gh=GH(),
                        token_of=tok, home="acme/home")
    t("handle-refuses-what-was-not-staged", ("refused", "#9 is not a diagnosis the host staged"),
      (res["outcome"], res["reason"]))
    conn = store.connect()
    try:
        n = conn.execute("SELECT COUNT(*) FROM events WHERE kind='remedy-outcome'").fetchone()[0]
    finally:
        conn.close()
    t("each-outcome-recorded-once", 2, n)

    # --- the accept hook, and a restart --------------------------------------------
    logs = []
    asks = maintain.Asks(repos=lambda: ["acme/home"], run_item=lambda *a: "x", log=logs.append)
    seen = []
    t("hook-ignores-other-types", False, remedy.on_message(KEY, "rerun", msg(), "x1", asks=asks))
    t("hook-queues-a-remedy", True, remedy.on_message(KEY, "remedy", msg(), "x2", asks=asks,
                                                        handler=lambda *a: seen.append(a[:2]) or {"outcome": "posted"}))
    asks.drain()
    t("hook-ran-it-on-the-worker", [(KEY, "x2")], seen)
    bus.collect(KEY, "r1", json.dumps(msg()).encode(), roles=["mechanic"], via="service")
    old = time.time() - 2 * 86400
    bus.collect(KEY, "r0", json.dumps(msg()).encode(), roles=["mechanic"], via="service", now=old)
    later = []
    asks2 = maintain.Asks(repos=lambda: ["acme/home"], run_item=lambda *a: "x", log=logs.append)
    q = remedy.recover(asks=asks2, handler=lambda box, mid, m: later.append(mid) or {"outcome": "posted"})
    asks2.drain()
    t("restart-requeues-the-unanswered", (1, ["r1"]), (q, later))
    t("restart-answers-a-stale-one-error", "error", (inbox(KEY, "r0") or {}).get("outcome"))
finally:
    shutil.rmtree(TMP, ignore_errors=True)

print("remedy: passed %d, failed %d" % (passed, len(failures)))
sys.exit(1 if failures else 0)
