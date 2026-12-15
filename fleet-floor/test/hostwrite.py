#!/usr/bin/env python3
"""The bus types `push` and the write tools (#1024 PR 2), offline: gh is a
Python stand-in that records every argv and answers from a table, and the
box's door for the bundle is a local command.

Covered: the registry (box types, the roles, no payload kept); the push's
form at the judge (branch names git would read as anything but a branch, a
head that is not a full id, fields it does not take, the switch); the fork,
resolved on the host as the member and never the box's word (its own
`<login>/<name>`, else the one fork the login owns, never two, never
another's); the push's own refusals before any exec (the fork's default
branch, no copy, the switch, a member not on the roster); the bundle taken
over the door, capped in size and time, a missing bundle refused; the
write tools' forms; each write checked against GitHub as the member (its
own PR, its repository, the labels the doctrine lets it touch, a claim only
from the state claim-issue.sh makes it in); the argv the host builds (every
box value attached to a flag the template names or after `--`, never a
file field); the replies within the bus's cap.
"""

import json
import os
import shutil
import sys
import tempfile

TMP = tempfile.mkdtemp(prefix="crew-hostwrite-test.")
CONF = os.path.join(TMP, "config")
os.environ["CREW_CONFIG_DIR"] = CONF
os.environ["CREW_FLEETS_DIR"] = os.path.join(TMP, "no-fleets")
os.environ["CREW_ETC_DIR"] = os.path.join(TMP, "etc")
os.environ["CREW_FLOOR_STORE"] = os.path.join(TMP, "fleet.sqlite")
os.environ.pop("CREW_CREDENTIALS_DIR", None)
os.makedirs(CONF)
with open(os.path.join(CONF, "fleet.roster"), "w") as f:
    f.write("b1 claude builder creds=gh:bot-one\nb2 claude builder\nr1 claude reviewer creds=gh:rev-one\n")
with open(os.path.join(CONF, "fleet.conf"), "w") as f:
    f.write("HOST_MIRROR=1\nFLEET_REPO=acme/app\n")
for name in ("bot-one", "rev-one"):
    d = os.path.join(CONF, "credentials", "entries", "gh--%s" % name)
    os.makedirs(d)
    with open(os.path.join(d, "secret"), "w") as f:
        f.write("ghp_%s_TOKEN\n" % name.upper().replace("-", "_"))
    with open(os.path.join(d, "meta"), "w") as f:
        f.write("svc=gh\nkind=token\nlogin=%s\n" % name)

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "server"))
from floor import bus, ghread, ghwrite, hostpush  # noqa: E402

failures = []
passed = 0


def t(name, want, got):
    global passed
    if want == got:
        passed += 1
        print("ok   hostwrite: " + name)
    else:
        failures.append(name)
        print("FAIL hostwrite: %s  — expected [%r] got [%r]" % (name, want, got))


def refused(fn, *a, **k):
    try:
        fn(*a, **k)
    except ghread.Refused as e:
        return "refused: " + str(e)
    return "accepted"


def is_refused(fn, *a, **k):
    return refused(fn, *a, **k).startswith("refused")


class GH:
    """gh, as a table: (argv prefix) -> (rc, out); every call recorded."""

    def __init__(self, table=None):
        self.calls, self.table = [], dict(table or {})

    def __call__(self, argv, token, timeout=None):
        self.calls.append((list(argv), token))
        key = " ".join(argv)
        for k in sorted(self.table, key=len, reverse=True):
            if key.startswith(k):
                rc, out = self.table[k]
                if not isinstance(out, str):
                    out = json.dumps(out)
                return rc, out.encode(), b"" if rc == 0 else b"HTTP 422: no\n"
        return 1, b"", b"HTTP 404: Not Found\n"


SHA = "a" * 40
SHA2 = "b" * 40
NONCE = "0123456789abcdef0123456789abcdef"


def push_msg(**k):
    body = {"branch": "fix-1", "head": SHA, "force": False, "nonce": NONCE}
    body.update(k)
    return {"type": "push", "body": json.dumps(body)}


# --- the registry -------------------------------------------------------------
hostpush.register()
ghwrite.register()
spec = bus.TYPES["push"]
t("push-is-a-box-type", ("box",), bus.vias_of(spec))
t("push-is-a-builder-s", {"builder"}, spec["roles"])
t("push-keeps-no-payload", False, spec["payload"])
t("tools-registered", sorted(ghwrite.TOOLS), sorted(k for k in bus.TYPES if k in ghwrite.TOOLS))
t("tools-keep-no-payload", [False] * len(ghwrite.TOOLS), [bus.TYPES[k]["payload"] for k in sorted(ghwrite.TOOLS)])
t("tools-are-box-types", [("box",)] * len(ghwrite.TOOLS), [bus.vias_of(bus.TYPES[k]) for k in sorted(ghwrite.TOOLS)])
v, verdict, why = bus.judge(json.dumps(push_msg()).encode(), ["reviewer"])
t("push-from-a-reviewer-rejected", "rejected", verdict)
v, verdict, why = bus.judge(json.dumps(push_msg()).encode(), ["builder"])
t("push-from-a-builder-accepted", ("accepted", ""), (verdict, why))
v, verdict, why = bus.judge(json.dumps(push_msg()).encode(), ["builder"], via="service")
t("push-from-a-service-rejected", "rejected", verdict)

# --- the push's form, at the judge ---------------------------------------------
for name, kw in (("dotdot", {"branch": "a..b"}), ("flag", {"branch": "-f"}), ("lock", {"branch": "a.lock"}),
                 ("trailing-slash", {"branch": "a/"}), ("at-brace", {"branch": "a@{1}"}),
                 ("dot-component", {"branch": "a/.b"}), ("double-slash", {"branch": "a//b"}),
                 ("HEAD", {"branch": "HEAD"}), ("space", {"branch": "a b"}), ("colon", {"branch": "a:b"}),
                 ("star", {"branch": "a*"}), ("empty", {"branch": ""}), ("not-str", {"branch": 3}),
                 ("short-head", {"head": "abc1234"}), ("upper-head", {"head": "A" * 40}),
                 ("head-expr", {"head": "HEAD~1"}), ("bad-base", {"base": "main"}),
                 ("force-str", {"force": "true"}), ("bad-nonce", {"nonce": "../x"}),
                 ("extra", {"url": "https://evil"}), ("sender", {"sender": "b2"}),
                 ("repo-path", {"repo": "../x"})):
    t("push-form-refuses-" + name, True, isinstance(hostpush.check(push_msg(**kw)), str))
t("push-form-takes-a-plain-ask", None, hostpush.check(push_msg()))
t("push-form-takes-base-and-force", None, hostpush.check(push_msg(base=SHA2, force=True, branch="feat/12-x")))
t("push-form-not-json", True, isinstance(hostpush.check({"body": "[1]"}), str))
with open(os.path.join(CONF, "fleet.conf"), "w") as f:
    f.write("FLEET_REPO=acme/app\n")
t("push-form-switch-off", "this fleet does not push through the host (HOST_MIRROR is off)",
  hostpush.check(push_msg()))
t("tool-form-switch-off", True, "HOST_MIRROR is off" in (ghwrite.make_check("comment")(
    {"body": json.dumps({"number": 1, "body": "x"})}) or ""))
with open(os.path.join(CONF, "fleet.conf"), "w") as f:
    f.write("HOST_MIRROR=1\nFLEET_REPO=acme/app\n")

# --- the fork, resolved on the host ---------------------------------------------
FORK = {"fork": True, "full_name": "bot-one/app", "default_branch": "main", "owner": {"login": "bot-one"},
        "parent": {"full_name": "acme/app"}}
gh = GH({"api --method=GET -- repos/bot-one/app": (0, FORK)})
t("fork-own-name", ("bot-one/app", "main"), hostpush.fork_of("b1", "acme/app", "tok", "bot-one", gh))
t("fork-read-as-the-member", "tok", gh.calls[0][1])
t("fork-cached", 1, (hostpush.fork_of("b1", "acme/app", "tok", "bot-one", gh), len(gh.calls))[1])
hostpush._forks.clear()
renamed = dict(FORK, full_name="bot-one/app-1")
gh = GH({"api --method=GET -- repos/bot-one/app": (0, dict(FORK, parent={"full_name": "other/app"},
                                                                 source={"full_name": "other/app"})),
         "api --method=GET --paginate -- repos/acme/app/forks": (0, json.dumps([renamed, dict(
             FORK, full_name="eve/app", owner={"login": "eve"})]))})
t("fork-the-one-the-login-owns", ("bot-one/app-1", "main"), hostpush.fork_of("b1", "acme/app", "tok", "bot-one", gh))
hostpush._forks.clear()
gh = GH({"api --method=GET --paginate -- repos/acme/app/forks": (0, json.dumps([renamed]) + json.dumps(
    [dict(FORK, full_name="bot-one/app-2")]))})
t("fork-two-refused", True, is_refused(hostpush.fork_of, "b1", "acme/app", "tok", "bot-one", gh))
hostpush._forks.clear()
gh = GH({"api --method=GET --paginate -- repos/acme/app/forks": (0, [dict(FORK, full_name="eve/app",
                                                                          owner={"login": "eve"})])})
t("fork-none-of-the-member-s", True, is_refused(hostpush.fork_of, "b1", "acme/app", "tok", "bot-one", gh))
hostpush._forks.clear()
gh = GH({"api --method=GET -- repos/bot-one/app": (0, dict(FORK, owner={"login": "eve"}))})
t("fork-owned-by-another-refused", True, is_refused(hostpush.fork_of, "b1", "acme/app", "tok", "bot-one", gh))
hostpush._forks.clear()
gh = GH({"api --method=GET -- repos/bot-one/app": (0, dict(FORK, default_branch="-x"))})
t("fork-bad-default-branch-refused", True, is_refused(hostpush.fork_of, "b1", "acme/app", "tok", "bot-one", gh))
hostpush._forks.clear()


# --- the push's own refusals, before any exec into the box ------------------------
def no_exec(box, nonce):
    raise AssertionError("no exec into the box was expected")


def reply_of(res):
    t_, rc, out, err = res
    return json.loads(out.decode())


STATE = os.path.join(TMP, "state")
M = os.path.join(STATE, "mirrors", "f1", "acme", "app.git")
gh = GH({"api --method=GET -- repos/bot-one/app": (0, FORK)})
r = reply_of(hostpush.answer("b1", "m1", push_msg(), gh=gh, command=no_exec, mirror_base=STATE, fleet="f1"))
t("push-no-copy-refused", ("refused", "host", True), (r["outcome"], r["gate"], "no copy" in r["reason"]))
os.makedirs(M)
open(os.path.join(M, "HEAD"), "w").write("ref: refs/heads/main\n")
r = reply_of(hostpush.answer("b1", "m1", push_msg(branch="main"), gh=gh, command=no_exec, mirror_base=STATE,
                             fleet="f1"))
t("push-default-branch-refused", ("refused", True), (r["outcome"], "default branch" in r["reason"]))
r = reply_of(hostpush.answer("b2", "m1", push_msg(), gh=gh, command=no_exec, mirror_base=STATE, fleet="f1"))
t("push-no-pool-entry-refused", ("refused", True), (r["outcome"], "no gh entry" in r["reason"]))
r = reply_of(hostpush.answer("zz", "m1", push_msg(), gh=gh, command=no_exec, mirror_base=STATE, fleet="f1"))
t("push-not-on-roster-refused", ("refused", True), (r["outcome"], "not on this fleet" in r["reason"]))
r = reply_of(hostpush.answer("b1", "m1", push_msg(repo="other/app"), gh=gh, command=no_exec, mirror_base=STATE,
                             fleet="f1"))
t("push-another-repo-refused", ("refused", True), (r["outcome"], "not one of this member's" in r["reason"]))
r = reply_of(hostpush.answer("../b1", "m1", push_msg(), gh=gh, command=no_exec, mirror_base=STATE, fleet="f1"))
t("push-box-name-never-a-path", "refused", r["outcome"])
t("fleet-default-never-guessed", True, is_refused(lambda: hostpush.fleet_of(CONF)))
t("push-reply-fits", True, bus.reply_fits(hostpush.reply_body("m" * 120, "refused", gate="x", reason="é" * 5000)))


# --- the bundle, over the door -----------------------------------------------------
def cmd(script):
    return lambda box, nonce: ["bash", "-c", script, nonce]


dest = os.path.join(TMP, "b.bundle")
t("bundle-taken", 5, hostpush.take_bundle("b1", NONCE, dest, cmd("printf hello")))
t("bundle-size-capped", True, "past" in refused(hostpush.take_bundle, "b1", NONCE, dest,
                                                 cmd("head -c 300000 /dev/zero"), cap=100000))
t("bundle-time-capped", True, "within" in refused(hostpush.take_bundle, "b1", NONCE, dest,
                                                   cmd("printf x; exec sleep 30"), timeout=1))
t("bundle-missing-refused", True, "no bundle" in refused(hostpush.take_bundle, "b1", NONCE, dest, cmd("exit 3")))
t("bundle-failed-refused", True, "rc 4" in refused(hostpush.take_bundle, "b1", NONCE, dest, cmd("exit 4")))
os.environ["CREW_BOX_ENTRY_MODE"] = "stamp"
argv = hostpush.emit_command("b1", NONCE)
t("emit-nonce-an-argument-never-script", (NONCE, hostpush.EMIT_SCRIPT), (argv[-1], argv[-2]))
t("emit-no-login-shell", True, "--noprofile" in argv and "--norc" in argv and "-lc" not in argv)

# --- the write tools' forms ---------------------------------------------------------
def tool(mtype, **body):
    return {"type": mtype, "body": json.dumps(body)}


def form(mtype, **body):
    return ghwrite.make_check(mtype)(tool(mtype, **body))


t("create-takes-a-plain-ask", None, form("pr-create", branch="fix-1", title="Fix it", body="x"))
t("create-title-one-line", True, isinstance(form("pr-create", branch="fix-1", title="a\nb"), str))
t("create-title-required", True, isinstance(form("pr-create", branch="fix-1"), str))
t("create-bad-branch", True, isinstance(form("pr-create", branch="a..b", title="x"), str))
t("create-no-draft-field", True, isinstance(form("pr-create", branch="a", title="x", draft=False), str))
t("create-body-capped", True, isinstance(form("pr-create", branch="a", title="x", body="x" * (49 * 1024)), str))
t("edit-changes-something", True, isinstance(form("pr-edit", pr=3), str))
t("edit-takes-a-body", None, form("pr-edit", pr=3, body="new"))
t("edit-no-base", True, isinstance(form("pr-edit", pr=3, base="main"), str))
t("ready-head-a-full-id", True, isinstance(form("pr-ready", pr=3, head="abc"), str))
t("comment-needs-a-body", True, isinstance(form("comment", number=3, body="  "), str))
t("comment-number-a-number", True, isinstance(form("comment", number="3; rm", body="x"), str))
t("label-names-plain", True, isinstance(form("label-add", number=3, labels=["-x"]), str))
t("label-at-most-ten", True, isinstance(form("label-add", number=3, labels=["a%d" % i for i in range(11)]), str))
t("reviewers-logins", True, isinstance(form("review-request", pr=3, reviewers=["a/b"]), str))
t("claim-action-known", True, isinstance(form("issue-claim", number=3, action="assign"), str))
t("unknown-repo-shape", True, isinstance(form("comment", repo="a/b/c", number=1, body="x"), str))

# --- each write, as the member, against GitHub ------------------------------------------
OWN = {"user": {"login": "bot-one"}, "state": "open", "draft": True, "head": {"sha": SHA},
       "html_url": "https://github.com/acme/app/pull/3"}


def ans(box, mtype, gh, roles=("builder",), **body):
    res = ghwrite.answer(box, "m1", tool(mtype, **body), gh=gh, roles=list(roles))
    return json.loads(res[2].decode())


def flagless(calls):
    """Every argv the host built: the box's values only attached to a flag
    the template names or after `--`, never a bare word gh would parse."""
    for argv, _ in calls:
        if "--" not in argv:
            return False
        for a in argv[:argv.index("--")]:
            if not a.startswith("--") and a not in ("api", "pr", "issue", "ready", "edit"):
                return False
            if a.startswith("--field=") and not a.endswith("=true"):
                return False
    return True


hostpush._forks.clear()
gh = GH({"api --method=GET -- repos/bot-one/app": (0, FORK), "api --method=GET -- repos/acme/app": (
    0, {"default_branch": "main"}), "api --method=POST": (0, {"html_url": "https://x/pull/9", "number": 9})})
r = ans("b1", "pr-create", gh, branch="fix-1", title="-t evil", body="@/etc/passwd")
t("create-done", ("done", "https://x/pull/9", 9), (r["outcome"], r.get("url"), r.get("number")))
post = [a for a, _ in gh.calls if a[:2] == ["api", "--method=POST"]][0]
t("create-is-a-draft", True, "--field=draft=true" in post)
t("create-head-the-host-s-fork", True, "--raw-field=head=bot-one:fix-1" in post)
t("create-base-the-default", True, "--raw-field=base=main" in post)
t("create-body-never-a-file", True, "--raw-field=body=@/etc/passwd" in post)
t("create-title-a-value", True, "--raw-field=title=-t evil" in post)
t("create-as-the-member", "ghp_BOT_ONE_TOKEN", gh.calls[-1][1])
t("create-argv-flagless", True, flagless(gh.calls))

gh = GH({"api --method=GET -- repos/acme/app/pulls/3": (0, dict(OWN, user={"login": "eve"}))})
r = ans("b1", "pr-edit", gh, pr=3, title="x")
t("edit-another-s-pr-refused", ("refused", True), (r["outcome"], "not bot-one's" in r["reason"]))
t("edit-another-s-pr-writes-nothing", 1, len(gh.calls))
gh = GH({"api --method=GET -- repos/acme/app/pulls/3": (0, OWN), "api --method=PATCH": (0, {"html_url": "u"})})
r = ans("b1", "pr-edit", gh, pr=3, body="new body")
t("edit-own-done", "done", r["outcome"])
t("edit-argv", ["api", "--method=PATCH", "--raw-field=body=new body", "--", "repos/acme/app/pulls/3"], gh.calls[-1][0])
gh = GH({"api --method=GET -- repos/acme/app/pulls/3": (0, dict(OWN, state="closed"))})
t("edit-closed-refused", "refused", ans("b1", "pr-edit", gh, pr=3, body="x")["outcome"])
r = ans("b1", "pr-edit", GH(), repo="other/app", pr=3, body="x")
t("edit-other-repo-refused", ("refused", True), (r["outcome"], "not one of this member's" in r["reason"]))

gh = GH({"api --method=GET -- repos/acme/app/pulls/3": (0, OWN), "pr ready": (0, "")})
t("ready-own-draft-done", "done", ans("b1", "pr-ready", gh, pr=3, head=SHA)["outcome"])
t("ready-argv", ["pr", "ready", "--repo=acme/app", "--", "3"], gh.calls[-1][0])
gh = GH({"api --method=GET -- repos/acme/app/pulls/3": (0, OWN)})
r = ans("b1", "pr-ready", gh, pr=3, head=SHA2)
t("ready-moved-head-refused", ("refused", True), (r["outcome"], "it moved" in r["reason"]))
gh = GH({"api --method=GET -- repos/acme/app/pulls/3": (0, dict(OWN, draft=False)), "pr ready": (0, "")})
t("draft-own-ready-done", "done", ans("b1", "pr-draft", gh, pr=3)["outcome"])
t("draft-argv", ["pr", "ready", "--repo=acme/app", "--undo", "--", "3"], gh.calls[-1][0])
gh = GH({"api --method=GET -- repos/acme/app/pulls/3": (0, dict(OWN, draft=False))})
t("ready-already-ready-no-write", ("done", 1), (ans("b1", "pr-ready", gh, pr=3)["outcome"], len(gh.calls)))
gh = GH({"api --method=GET -- repos/acme/app/pulls/3": (0, dict(OWN, user={"login": "eve"}, draft=False))})
t("draft-another-s-refused", "refused", ans("b1", "pr-draft", gh, pr=3)["outcome"])

gh = GH({"api --method=POST": (0, {"html_url": "https://x/c/1"})})
r = ans("b1", "comment", gh, number=7, body="--body=@/etc/shadow\nhi")
t("comment-done", ("done", "https://x/c/1"), (r["outcome"], r.get("url")))
t("comment-argv", ["api", "--method=POST", "--raw-field=body=--body=@/etc/shadow\nhi", "--",
                   "repos/acme/app/issues/7/comments"], gh.calls[-1][0])
gh = GH({"api --method=POST": (1, "")})
r = ans("b1", "comment", gh, number=7, body="x")
t("comment-gh-failure-said", ("failed", "HTTP 422: no"), (r["outcome"], r["reason"]))

PRI = {"pull_request": {}, "user": {"login": "bot-one"}, "labels": [{"name": "rerun-owed"}], "html_url": "u"}
gh = GH({"api --method=GET -- repos/acme/app/issues/3": (0, PRI), "api --method=POST": (0, [])})
t("label-add-own-pr", "done", ans("b1", "label-add", gh, number=3, labels=["state:needs-human"])["outcome"])
t("label-add-argv", ["api", "--method=POST", "--raw-field=labels[]=state:needs-human", "--",
                     "repos/acme/app/issues/3/labels"], gh.calls[-1][0])
r = ans("b1", "label-add", gh, number=3, labels=["ready"])
t("label-issue-label-refused", ("refused", True), (r["outcome"], "not one this member may" in r["reason"]))
r = ans("b1", "label-add", gh, number=3, labels=["state:addressing"])
t("label-addressing-builder-refused", "refused", r["outcome"])
gh = GH({"api --method=GET -- repos/acme/app/issues/3": (0, dict(PRI, user={"login": "eve"})),
         "api --method=POST": (0, [])})
t("label-own-label-on-another-s-pr-refused", "refused",
  ans("b1", "label-add", gh, number=3, labels=["state:needs-human"])["outcome"])
gh = GH({"api --method=GET -- repos/acme/app/issues/3": (0, dict(PRI, user={"login": "eve"})),
         "api --method=POST": (0, [])})
t("label-addressing-by-a-reviewer", "done",
  ans("r1", "label-add", gh, roles=("reviewer",), number=3, labels=["state:addressing"])["outcome"])
gh = GH({"api --method=GET -- repos/acme/app/issues/3": (0, PRI), "api --method=DELETE": (0, "")})
t("label-rm-own", "done", ans("b1", "label-rm", gh, number=3, labels=["rerun-owed", "state:bots-reviewing"])["outcome"])
t("label-rm-only-what-is-there", [["api", "--method=DELETE", "--", "repos/acme/app/issues/3/labels/rerun-owed"]],
  [a for a, _ in gh.calls if "--method=DELETE" in a])
r = ans("b1", "label-rm", gh, number=3, labels=["state:needs-human"])
t("label-rm-needs-human-refused", "refused", r["outcome"])
gh = GH({"api --method=GET -- repos/acme/app/issues/3": (0, {"user": {"login": "bot-one"}, "labels": []})})
t("label-on-an-issue-refused", "refused", ans("b1", "label-add", gh, number=3, labels=["rerun-owed"])["outcome"])

gh = GH({"api --method=GET -- repos/acme/app/pulls/3": (0, OWN), "api --method=POST": (0, {})})
t("review-request-own", "done", ans("b1", "review-request", gh, pr=3, reviewers=["human"])["outcome"])
t("review-request-argv", ["api", "--method=POST", "--raw-field=reviewers[]=human", "--",
                          "repos/acme/app/pulls/3/requested_reviewers"], gh.calls[-1][0])
t("review-request-self-refused", "refused", ans("b1", "review-request", gh, pr=3, reviewers=["Bot-One"])["outcome"])

ISSUE = {"state": "open", "labels": [{"name": "ready"}], "assignees": [], "html_url": "u"}
gh = GH({"api --method=GET -- repos/acme/app/issues/5": (0, ISSUE), "issue edit": (0, "")})
t("claim-ready-issue", "done", ans("b1", "issue-claim", gh, number=5, action="claim")["outcome"])
t("claim-argv", ["issue", "edit", "--repo=acme/app", "--add-assignee=bot-one", "--remove-label=ready",
                 "--add-label=claimed", "--", "5"], gh.calls[-1][0])
gh = GH({"api --method=GET -- repos/acme/app/issues/5": (0, dict(ISSUE, labels=[]))})
t("claim-not-ready-refused", "refused", ans("b1", "issue-claim", gh, number=5, action="claim")["outcome"])
gh = GH({"api --method=GET -- repos/acme/app/issues/5": (0, dict(ISSUE, assignees=[{"login": "eve"}]))})
t("claim-assigned-refused", "refused", ans("b1", "issue-claim", gh, number=5, action="claim")["outcome"])
gh = GH({"api --method=GET -- repos/acme/app/issues/5": (0, dict(ISSUE, pull_request={}))})
t("claim-a-pr-refused", "refused", ans("b1", "issue-claim", gh, number=5, action="claim")["outcome"])
t("claim-by-a-reviewer-refused", "refused",
  ans("r1", "issue-claim", GH({"api": (0, ISSUE)}), roles=("reviewer",), number=5, action="claim")["outcome"])
gh = GH({"api --method=GET -- repos/acme/app/issues/5": (0, dict(ISSUE, assignees=[{"login": "bot-one"}],
                                                                  labels=[{"name": "claimed"}])),
         "issue edit": (0, "")})
t("withdraw-self", "done", ans("b1", "issue-claim", gh, number=5, action="withdraw")["outcome"])
t("withdraw-argv-self-only", ["issue", "edit", "--repo=acme/app", "--remove-assignee=bot-one", "--", "5"],
  gh.calls[-1][0])
gh = GH({"api --method=GET -- repos/acme/app/issues/5": (0, dict(ISSUE, labels=[{"name": "claimed"}])),
         "issue edit": (0, "")})
t("restore-lost-claim", "done", ans("b1", "issue-claim", gh, number=5, action="restore")["outcome"])
t("restore-argv", ["issue", "edit", "--repo=acme/app", "--remove-label=claimed", "--add-label=ready", "--", "5"],
  gh.calls[-1][0])
EVENTS = "api --method=GET --paginate -- repos/acme/app/issues/5/events?per_page=100"


def unlabeled(by, also=()):
    return [{"event": "labeled", "label": {"name": "ready"}, "actor": {"login": "triager"}},
            {"event": "unlabeled", "label": {"name": "ready"}, "actor": {"login": by}}] + list(also)


gh = GH({"api --method=GET -- repos/acme/app/issues/5": (0, dict(ISSUE, labels=[])),
         EVENTS: (0, unlabeled("someone-else"))})
t("restore-never-mints-ready", "refused", ans("b1", "issue-claim", gh, number=5, action="restore")["outcome"])
t("restore-never-mints-ready-no-edit", [], [c for c, _ in gh.calls if c[:2] == ["issue", "edit"]])
gh = GH({"api --method=GET -- repos/acme/app/issues/5": (0, dict(ISSUE, labels=[])),
         EVENTS: (0, unlabeled("someone-else", [{"event": "unlabeled", "label": {"name": "x"},
                                                 "actor": {"login": "bot-one"}}]))})
t("restore-another-label-not-provenance", "refused",
  ans("b1", "issue-claim", gh, number=5, action="restore")["outcome"])
# claim-issue.sh's restore_ready_if_unowned: `--add-label ready` alone, when
# the member's own claim took it off and nobody owns the issue.
gh = GH({"api --method=GET -- repos/acme/app/issues/5": (0, dict(ISSUE, labels=[])),
         EVENTS: (0, unlabeled("bot-one")), "issue edit": (0, "")})
t("restore-ready-alone-own-unready", "done", ans("b1", "issue-claim", gh, number=5, action="restore")["outcome"])
t("restore-ready-alone-argv", ["issue", "edit", "--repo=acme/app", "--add-label=ready", "--", "5"], gh.calls[-1][0])
gh = GH({"api --method=GET -- repos/acme/app/issues/5": (0, dict(ISSUE, labels=[],
                                                                  assignees=[{"login": "eve"}])),
         EVENTS: (0, unlabeled("bot-one"))})
t("restore-ready-alone-owned-refused", "refused",
  ans("b1", "issue-claim", gh, number=5, action="restore")["outcome"])
gh = GH({"api --method=GET -- repos/acme/app/issues/5": (0, dict(ISSUE, labels=[], state="closed")),
         EVENTS: (0, unlabeled("bot-one"))})
t("restore-ready-alone-closed-refused", "refused",
  ans("b1", "issue-claim", gh, number=5, action="restore")["outcome"])
# A withdraw of a member not assigned changes nothing.
gh = GH({"api --method=GET -- repos/acme/app/issues/5": (0, dict(ISSUE, assignees=[{"login": "eve"}])),
         "issue edit": (0, "")})
t("withdraw-not-assigned-done", "done", ans("b1", "issue-claim", gh, number=5, action="withdraw")["outcome"])
t("withdraw-not-assigned-no-edit", [], [c for c, _ in gh.calls if c[:2] == ["issue", "edit"]])
# The assignee the shim names: only the member itself.
gh = GH({"api --method=GET -- repos/acme/app/issues/5": (0, ISSUE), "issue edit": (0, "")})
t("claim-for-another-refused", "refused",
  ans("b1", "issue-claim", gh, number=5, action="claim", assignee="eve")["outcome"])
t("claim-for-another-no-edit", [], [c for c, _ in gh.calls if c[:2] == ["issue", "edit"]])
t("claim-for-me", "done", ans("b1", "issue-claim", gh, number=5, action="claim", assignee="@me")["outcome"])
t("claim-for-own-login", "done", ans("b1", "issue-claim", gh, number=5, action="claim", assignee="Bot-One")["outcome"])
gh = GH({"api --method=GET -- repos/acme/app/issues/5": (0, dict(ISSUE, assignees=[{"login": "bob"}])),
         "issue edit": (0, "")})
t("withdraw-another-refused", "refused",
  ans("b1", "issue-claim", gh, number=5, action="withdraw", assignee="bob")["outcome"])
t("assignee-form", True, is_refused(ghwrite.parse, "issue-claim", tool("issue-claim", number=5, action="claim",
                                                                         assignee="--x")))

# --- push-recv.sh's verdict, read by the host -------------------------------------
def recv_of(script, **k):
    w = tempfile.mkdtemp(dir=TMP)
    try:
        return hostpush.run_recv(["bash", "-c", script], {"HOME": w, "PATH": "/usr/bin:/bin"}, **k)
    finally:
        shutil.rmtree(w, ignore_errors=True)


t("verdict-pushed", ("pushed", SHA, ""), recv_of("printf 'pushed %s\\n' " + SHA))
# Split on newlines alone: a carriage return, a form feed, U+2028 in a
# refusal's reason never make a `pushed` line of it.
for name, sep in (("cr", "\\r"), ("vt", "\\v"), ("ff", "\\f"), ("fs", "\\x1c"), ("nel", "\\xc2\\x85"),
                  ("u2028", "\\xe2\\x80\\xa8")):
    got = recv_of("printf 'refused secrets: .env%spushed %s\\n'" % (sep, SHA))
    t("verdict-forged-%s-refused" % name, ("refused", "secrets"), got[:2])
got = recv_of("printf 'refused secrets: a\\rpushed %s\\n'" % SHA)
t("verdict-reason-printable", True, all(" " <= c <= "~" for c in got[2]))
t("verdict-nonzero-exit-refused", ("refused", "host"), recv_of("printf 'pushed %s\\n'; exit 3" % SHA)[:2])
t("verdict-killed-is-size", ("refused", "size"), recv_of("printf 'pushed %s\\n'; kill -9 $$" % SHA)[:2])
t("verdict-oom-is-size", ("refused", "size"),
  recv_of("echo 'fatal: Out of memory, malloc failed' >>\"$HOME/recv.err\"; exit 1")[:2])
t("verdict-time", ("refused", "time"), recv_of("sleep 30", timeout=1)[:2])
t("reply-reason-printable", "a?b?c", json.loads(hostpush.reply_body("m1", "refused", gate="x",
                                                                    reason="a\rb\u2028c"))["reason"])
t("run-deadline-small-bundle", hostpush.RUN_BASE_S, hostpush.run_deadline(16 * 1024))
t("run-deadline-capped", hostpush.RUN_TIMEOUT_S, hostpush.run_deadline(10 ** 12))
t("box-waits-past-the-host", True, hostpush.HOST_DEADLINE_S < 1500)
os.environ["CREW_PUSH_MEM_SCOPE"] = "0"
hostpush._scope = None
t("mem-scope-off", [], hostpush.scope_prefix())
hostpush._scope = True
t("mem-scope-cap", True, "MemoryMax=%dM" % hostpush.MEM_MB in hostpush.scope_prefix())
hostpush._scope = None

# A secrets refusal, recorded by the host as the sentinel reads it.
from floor import sentinel, store  # noqa: E402
line = hostpush.record_refusal("b1", "secrets: .env\rpushed x", store_path=os.path.join(TMP, "rec.sqlite"))
t("recorded-line-is-the-gate-s", True, bool(sentinel.PUSH_REFUSED_RE.match(line)))
t("recorded-line-printable", True, all(" " <= c <= "~" for c in line))
conn = store.connect(path=os.path.join(TMP, "rec.sqlite"), readonly=True)
t("recorded-in-duty-log", [line], [r[0] for r in conn.execute("SELECT line FROM duty_log WHERE box='b1'")])
conn.close()

# The queue: an ask that waited past QUEUE_MAX_S is dropped before any exec;
# the stamp is the host's, over anything the box put under its key.
old = dict(push_msg(), **{hostpush.ACCEPTED: 1.0})
r = reply_of(hostpush.answer("b1", "m1", old, gh=GH(), command=no_exec, mirror_base=STATE, fleet="f1"))
t("push-queued-too-long-refused", ("refused", True), (r["outcome"], "nothing was pushed" in r["reason"]))


class Box:
    def __init__(self):
        self.got = []

    def submit(self, box, mid, msg):
        self.got.append(msg)


q = Box()
hostpush.on_message("b1", "push", dict(push_msg(), **{hostpush.ACCEPTED: 1.0}), "m1", pushes=q)
t("push-stamped-by-the-host", True, q.got[0][hostpush.ACCEPTED] > 1e9)

# The bundle over the door: a box that trickles is cut off.
t("bundle-trickle-refused", True, "slower" in refused(hostpush.take_bundle, "b1", NONCE, dest,
                                                       cmd("while :; do printf x; sleep 0.2; done"),
                                                       timeout=30, min_rate=1024, grace=1))

# Turns: two boxes whose pushes hang never hold every worker.
import threading  # noqa: E402
import time  # noqa: E402

release, ran = threading.Event(), []


def slow_or_fast(box, mid, msg):
    if box in ("hog1", "hog2"):
        release.wait(20)
    ran.append(box)
    return ("answer", 0, b"", b"")


pool = ghread.Reads(run=slow_or_fast, deliver_fn=lambda *a: True, refuse=lambda *a: None, workers=3,
                    deliverers=1, max_queued=4, rate_max=30, name="t", what="pushes", reserve=1, heavy_s=60.0)
pool.charge("hog1", 500)
pool.charge("hog2", 500)
for b in ("hog1", "hog2", "light"):
    pool.submit(b, "m-" + b, {})
deadline = time.time() + 10
while "light" not in ran and time.time() < deadline:
    time.sleep(0.05)
t("light-box-runs-while-two-hang", ["light"], ran)
pool.submit("hog3", "m-hog3", {})
pool.charge("hog3", 500)
time.sleep(0.5)
t("heavy-box-never-takes-the-reserve", ["light"], ran)
with pool._cv:
    t("reserve-rule", (False, True), (pool._may_take("hog3"), pool._may_take("new")))
release.set()
deadline = time.time() + 10
while len(ran) < 4 and time.time() < deadline:
    time.sleep(0.05)
t("all-ran-in-the-end", ["hog1", "hog2", "hog3", "light"], sorted(ran))

# --- review round 2 ------------------------------------------------------------------
import struct  # noqa: E402
import fcntl  # noqa: E402
import subprocess  # noqa: E402
import hashlib  # noqa: E402
import zlib  # noqa: E402

# L-B: a `ready`-alone restore never overrides a human who touched the issue since.
def restore_with(events, labels=()):
    g = GH({"api --method=GET -- repos/acme/app/issues/5": (0, dict(ISSUE, labels=list(labels))),
            EVENTS: (0, events), "issue edit": (0, "")})
    return ans("b1", "issue-claim", g, number=5, action="restore")["outcome"]


mine = [{"event": "unlabeled", "label": {"name": "ready"}, "actor": {"login": "bot-one"}},
        {"event": "labeled", "label": {"name": "claimed"}, "actor": {"login": "bot-one"}},
        {"event": "assigned", "actor": {"login": "bot-one"}}]
t("restore-after-own-claim-events", "done",
  restore_with(mine + [{"event": "unassigned", "actor": {"login": "bot-one"}},
                       {"event": "unlabeled", "label": {"name": "claimed"}, "actor": {"login": "bot-one"}}]))
t("restore-a-human-parked-it-refused", "refused",
  restore_with(mine + [{"event": "unassigned", "actor": {"login": "maintainer"}},
                       {"event": "unlabeled", "label": {"name": "claimed"}, "actor": {"login": "maintainer"}}]))
t("restore-a-human-unclaimed-it-refused", "refused",
  restore_with(mine + [{"event": "unlabeled", "label": {"name": "claimed"}, "actor": {"login": "maintainer"}}]))
t("restore-a-human-assigned-it-refused", "refused",
  restore_with(mine + [{"event": "assigned", "actor": {"login": "maintainer"}}]))
# `ready` back on since the member's unlabel resets who took it off.
t("restore-ready-relabeled-since-refused", "refused",
  restore_with([{"event": "unlabeled", "label": {"name": "ready"}, "actor": {"login": "bot-one"}},
                {"event": "labeled", "label": {"name": "ready"}, "actor": {"login": "triager"}}]))

# The pool: the run under way counts in a box's load, and goes when it ends.
clock = [1000.0]
rp = ghread.Reads(run=None, deliver_fn=None, refuse=lambda *a: None, workers=3, deliverers=0, clock=lambda: clock[0],
                  start=False, max_queued=4, rate_max=30, reserve=1, heavy_s=60.0)
rp.submit("a", "m1", {})
with rp._cv:
    job = rp.take()
clock[0] += 100
with rp._cv:
    t("pool-load-counts-the-run", True, rp.load("a") >= 100)
rp.done("a", "m1", None)
with rp._cv:
    t("pool-load-after-the-run", 0.0, rp.load("a"))
# A box with a penalty lately goes behind one without, whatever their use.
rp.submit("a", "m2", {})
rp.charge("b", 50)
rp.submit("b", "m3", {})
rp.penalize("a", 1)
clock[0] += 2
with rp._cv:
    t("pool-struck-box-goes-last", "b", rp.take()[0])
rp.done("b", "m3", None)
with rp._cv:
    rp.take()
rp.done("a", "m2", None)
clock[0] += 20 * ghread.STRIKE_HALF_LIFE_S + 1
rp.penalize("a", 900)
with rp._cv:
    t("pool-penalized-heavy", True, rp.load("a") > 1e9)
clock[0] += 901
with rp._cv:
    t("pool-penalty-ends", 0.0, rp.load("a"))


class FakePool:
    def __init__(self, reserve):
        self.reserve, self.penalized = reserve, []

    def on_reserve(self, box):
        return self.reserve

    def penalize(self, box, s):
        self.penalized.append((box, s))


def fake_answer(gate):
    def f(box, mid, msg, cap_s=None, cut=None):
        f.cap = cap_s
        return ("answer", 0, hostpush.reply_body(mid, "refused" if gate else "pushed", sha="" if gate else SHA,
                                                 gate=gate, reason="x" if gate else "").encode(), b"")
    return f


fp, fa = FakePool(True), fake_answer("time")
hostpush.run_pooled("h", "m", {}, pushes=fp, answer_fn=fa)
t("reserve-run-capped", hostpush.RESERVE_RUN_S, fa.cap)
t("time-penalized", [("h", hostpush.PENALTY_S)], fp.penalized)
fp, fa = FakePool(False), fake_answer("")
hostpush.run_pooled("h", "m", {}, pushes=fp, answer_fn=fa)
t("normal-run-uncapped-not-penalized", (None, []), (fa.cap, fp.penalized))
ticks = iter([0.0, hostpush.LONG_S + 1.0])
fp = FakePool(False)
hostpush.run_pooled("h", "m", {}, pushes=fp, answer_fn=fake_answer("bundle"), clock=lambda: next(ticks))
t("long-refused-run-penalized", [("h", hostpush.PENALTY_S)], fp.penalized)
# A push that landed is never struck for its length (round 4, M1).
ticks = iter([0.0, hostpush.LONG_S + 1.0])
fp = FakePool(False)
hostpush.run_pooled("h", "m", {}, pushes=fp, answer_fn=fake_answer(""), clock=lambda: next(ticks))
t("long-pushed-run-not-penalized", [], fp.penalized)
for g in ("size", "unscanned", "unknown"):
    t("penalized-" + g, True, hostpush.should_penalize(g, 1))
t("not-penalized-secrets", False, hostpush.should_penalize("secrets", 1))


# M-B: paced hostile boxes (each asking the moment it is light again, each
# push holding its worker as long as it may) never starve an honest box's
# push past the queue's drop (the review's fair_smart.py, on the real pool
# and the real policy).
def paced(nh, hold=720.0, hours=6):
    now = [0.0]
    p = ghread.Reads(run=None, deliver_fn=None, refuse=lambda *a: None, workers=hostpush.WORKERS, deliverers=0,
                     clock=lambda: now[0], start=False, max_queued=hostpush.MAX_QUEUED, rate_max=10 ** 9,
                     reserve=hostpush.RESERVE, heavy_s=hostpush.HEAVY_S)
    running, idle, asked, waits, n = [], {"h%d" % i for i in range(nh)}, {}, [], 0
    # The first hour is the cold start: boxes the pool has never seen are
    # alike, and each takes its turn; what is counted is every hour after.
    for t_ in range(0, hours * 3600):
        now[0] = float(t_)
        if t_ % 450 == 7:
            n += t_ >= 3600
            asked["d%d" % t_] = t_
            p.submit("honest", "d%d" % t_, {})
        for job in [j for j in running if j[0] <= t_]:
            running.remove(job)
            _, box, mid, st, capped = job
            p.charge(box, t_ - st)
            p.done(box, mid, None)
            if box != "honest":
                if hostpush.should_penalize("time" if capped else "", t_ - st):
                    p.penalize(box, hostpush.PENALTY_S)
                idle.add(box)
        for h in sorted(idle):
            with p._cv:
                light = p.load(h) < hostpush.HEAVY_S - 1
            if light:
                idle.discard(h)
                p.submit(h, "m", {})
        while len(running) < hostpush.WORKERS:
            with p._cv:
                job = p.take()
            if job is None:
                break
            box, mid, _ = job
            if box == "honest":
                if asked[mid] >= 3600:
                    waits.append(t_ - asked[mid])
                running.append((t_ + 10, box, mid, t_, False))
                continue
            cap = hostpush.RESERVE_RUN_S if p._reserved.get(box) else None
            d = hold if cap is None else min(hold, cap)
            running.append((t_ + d, box, mid, t_, cap is not None and hold > cap))
    return sum(w > hostpush.QUEUE_MAX_S for w in waits) + (n - len(waits)), n


for nh in (3, 6):
    dropped, asks = paced(nh)
    t("paced-%d-hostile-honest-never-dropped" % nh, (0, True), (dropped, asks > 30))


# The bundle scanner, against crafted packs: every refusal it owes.
SCAN = os.path.join(os.path.dirname(os.path.dirname(HERE)), "shared", "lib", "host", "bundle-scan.py")


def ohdr(typ, size):
    b, size, o = (typ << 4) | (size & 15), size >> 4, bytearray()
    while size:
        o.append(b | 0x80)
        b, size = size & 0x7F, size >> 7
    o.append(b)
    return bytes(o)


def vint(n):
    o = bytearray()
    while True:
        b, n = n & 0x7F, n >> 7
        if n:
            o.append(b | 0x80)
        else:
            o.append(b)
            return bytes(o)


def scan(objs, count=None, version=2, trailer=None, tail=b"", caps=(1 << 20, 4 << 20, 100), first=b"# v2 git bundle\n"):
    body = bytearray(b"PACK" + struct.pack(">II", version, len(objs) if count is None else count))
    for o in objs:
        body += o
    body += trailer if trailer is not None else hashlib.sha1(body).digest()
    path = os.path.join(TMP, "s.bundle")
    with open(path, "wb") as f:
        f.write(first + b"%s refs/crew-push/%s\n\n" % (b"a" * 40, b"0" * 32) + bytes(body) + tail)
    p = subprocess.run([sys.executable, "-I", SCAN, path] + [str(c) for c in caps], capture_output=True, text=True)
    return p.returncode, p.stdout.strip()


blob = ohdr(3, 6) + zlib.compress(b"hello\n")
t("scan-ok", (0, ""), scan([blob]))
t("scan-v3-ok", 0, scan([blob], first=b"# v3 git bundle\n@object-format=sha1\n")[0])
rc, why = scan([ohdr(7, 9000) + b"\x01" * 20 + zlib.compress(vint(6) + vint(100) + bytes(8000))], caps=(1000, 1 << 20, 100))
t("scan-delta-itself-past-the-cap", (1, True), (rc, why.startswith("a delta is")))
rc, why = scan([blob, blob], caps=(1 << 20, 1 << 20, 1))
t("scan-object-count", (1, True), (rc, "objects, past" in why))
rc, why = scan([ohdr(3, 4) + zlib.compress(bytes(1 << 16))])
t("scan-inflates-past-header", (2, True), (rc, "past the size its header" in why))
rc, why = scan([ohdr(3, 1 << 16) + zlib.compress(b"tiny")])
t("scan-inflates-short-of-header", (2, True), (rc, "less than the size" in why))
rc, why = scan([blob], trailer=b"\0" * 20)
t("scan-checksum", (2, True), (rc, "checksum" in why))
rc, why = scan([blob], tail=b"junk")
t("scan-trailing-bytes", (2, True), (rc, "bytes after the pack" in why))
rc, why = scan([ohdr(5, 6) + zlib.compress(b"hello\n")])
t("scan-object-type", (2, True), (rc, "type 5" in why))
rc, why = scan([blob], version=4)
t("scan-pack-version", (2, True), (rc, "pack version 4" in why))
rc, why = scan([blob], count=2)
t("scan-count-lie-truncated", (2, True), (rc, "truncated" in why))

# M-A: the floor kills a run's every process (a step that `timeout` put in a
# group of its own too), and a run killed once its push began is "unknown".
# The step's own marker (this run's pid in it): another suite's run of this
# test, in parallel, is never counted as this one's leftover (round 4, L5).
MARK = "39.%07d" % os.getpid()
got = recv_of("touch \"$HOME/pushing\"; ( exec timeout 40 sleep %s ) </dev/null; echo never" % MARK, timeout=1)
t("killed-after-push-began-unknown", ("refused", "unknown"), got[:2])
t("killed-after-push-began-says-check", True, "Check the fork" in got[2])
time.sleep(0.3)
left = subprocess.run(["pgrep", "-fx", "sleep " + MARK], capture_output=True, text=True).stdout.split()
t("killed-run-leaves-no-step", [], left)
# A marker of its own, this run's pid in it too (round 5, L7).
MARK2 = "38.%07d" % os.getpid()
got = recv_of("( exec timeout 40 sleep %s ) & printf 'pushed %%s\\n' %s" % (MARK2, SHA))
time.sleep(0.3)
left = subprocess.run(["pgrep", "-fx", "sleep " + MARK2], capture_output=True, text=True).stdout.split()
t("ended-run-leaves-no-step", ("pushed", []), (got[0], left))
t("time-before-push-began", ("refused", "time"), recv_of("sleep 30", timeout=1)[:2])
t("no-verdict-after-push-began-unknown", ("refused", "unknown"), recv_of("touch \"$HOME/pushing\"; exit 1")[:2])

# The disk: no bundle is taken onto a host short of it.
keep_free = hostpush.MIN_FREE
hostpush.MIN_FREE = 1 << 62
gh = GH({"api --method=GET -- repos/bot-one/app": (0, FORK)})
r = reply_of(hostpush.answer("b1", "m1", push_msg(), gh=gh, command=no_exec, mirror_base=STATE, fleet="f1"))
t("push-short-of-disk-refused", ("refused", "host", True), (r["outcome"], r["gate"], "short of disk" in r["reason"]))
hostpush.MIN_FREE = keep_free
# The bundle's caps are gates of their own.
def gate_raised(*a, **k):
    try:
        hostpush.take_bundle(*a, **k)
    except hostpush.Gated as e:
        return e.gate
    except Exception as e:                                  # noqa: BLE001
        return type(e).__name__
    return "none"


t("bundle-past-cap-is-size", "size", gate_raised("b1", NONCE, dest, cmd("head -c 300000 /dev/zero"), cap=100000))
t("bundle-late-is-time", "time", gate_raised("b1", NONCE, dest, cmd("printf x; exec sleep 30"), timeout=1))
t("bundle-trickle-is-time", "time", gate_raised("b1", NONCE, dest, cmd("while :; do printf x; sleep 0.2; done"),
                                                timeout=30, min_rate=1024, grace=1))
t("host-deadline-counts-gh", True, hostpush.HOST_DEADLINE_S >= hostpush.QUEUE_MAX_S + hostpush.REQUEUE_S
  + hostpush.GH_CALLS_S + hostpush.EMIT_TIMEOUT_S + hostpush.RUN_TIMEOUT_S)
t("host-deadline-under-box-wait", True, hostpush.HOST_DEADLINE_S < hostpush.BOX_WAIT_S)

# L-A: a future-stamped line, dismissed, never hides the host's later refusals.
FL = os.path.join(TMP, "sfleet")
SS = os.path.join(TMP, "sstate")
os.makedirs(os.path.join(FL, "store"))
os.makedirs(os.path.join(SS, "sentinel"))
with open(os.path.join(FL, "fleet.roster"), "w") as f:
    f.write("b1 claude builder\n")
SP = os.path.join(FL, "store", "fleet.sqlite")
c = store.connect(path=SP)
with c:
    store._ingest_lines(c, "b1", ["2099-01-01T00:00:00Z PUSH REFUSED check=host-secrets remote=fork url=crew: x"])
c.close()
out, _, _ = sentinel.run({"f": FL}, SS, {})
if "push-refused:b1" in out:   # a sentinel that counts it: the operator dismisses it
    json.dump({"push-refused:b1": out["push-refused:b1"]["since"]},
              open(os.path.join(SS, "sentinel", "acks.json"), "w"))
    sentinel.run({"f": FL}, SS, {})
t("future-line-not-counted", False, "push-refused:b1" in out)
hostpush.record_refusal("b1", "secrets: .env", store_path=SP)
out, _, _ = sentinel.run({"f": FL}, SS, {})
t("host-refusal-after-future-line-raised", True, "push-refused:b1" in out)
# An acknowledgement already stored in the future (written before this
# check) is held to now: the host's next refusal still opens the finding.
SS2 = os.path.join(TMP, "sstate2")
os.makedirs(os.path.join(SS2, "sentinel"))
json.dump({"b1": "2099-01-01T00:00:00Z"}, open(os.path.join(SS2, "sentinel", "push-refused-acked.json"), "w"))
out, _, _ = sentinel.run({"f": FL}, SS2, {})
t("future-ack-held-to-now", True, "push-refused:b1" in out)

# --- review round 3 ------------------------------------------------------------------
# L-A: a dismissal never sets the acknowledgement past now, so a box's line
# stamped minutes ahead hides none of the host's refusals after it.
FL3 = os.path.join(TMP, "sfleet3")
SS3 = os.path.join(TMP, "sstate3")
os.makedirs(os.path.join(FL3, "store"))
os.makedirs(os.path.join(SS3, "sentinel"))
with open(os.path.join(FL3, "fleet.roster"), "w") as f:
    f.write("b1 claude builder\n")
SP3 = os.path.join(FL3, "store", "fleet.sqlite")
c = store.connect(path=SP3)
with c:
    store._ingest_lines(c, "b1", [time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 300))
                                  + " PUSH REFUSED check=host-secrets remote=fork url=crew: x"])
c.close()
out, _, _ = sentinel.run({"f": FL3}, SS3, {})
t("near-future-line-counted", True, "push-refused:b1" in out)
json.dump({"push-refused:b1": out["push-refused:b1"]["since"]} if "push-refused:b1" in out else {},
          open(os.path.join(SS3, "sentinel", "acks.json"), "w"))
sentinel.run({"f": FL3}, SS3, {})
acked3 = json.load(open(os.path.join(SS3, "sentinel", "push-refused-acked.json"))).get("b1", "")
t("ack-never-past-now", True, "" < acked3 <= time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 1)))
hostpush.record_refusal("b1", "secrets: .env", store_path=SP3, now=time.time() + 2)
out, _, _ = sentinel.run({"f": FL3}, SS3, {})
t("host-refusal-after-near-future-line-raised", True,
  any("source=host" in ln for ln in out.get("push-refused:b1", {}).get("evidence", {}).get("lines", [])))

# M3: the reserved worker's cut-off is no penalty: queued again, for a
# regular worker only; a cut-off after the push began is answered, unpenalised.
class FakePool3(FakePool):
    def __init__(self, reserve):
        FakePool.__init__(self, reserve)
        self.requeued = []

    def requeue(self, box, mid, msg):
        self.requeued.append((box, mid, msg))


fp = FakePool3(True)
got = hostpush.run_pooled("h", "m", {"x": 1}, pushes=fp, answer_fn=lambda *a, **k: ("requeue", "cut"))
t("reserve-cut-requeued", (None, [("h", "m", {"x": 1, hostpush.REQUEUED: True})], []),
  (got, fp.requeued, fp.penalized))


def cut_unknown(box, mid, msg, cap_s=None, cut=None):
    cut.append(True)
    return ("answer", 0, hostpush.reply_body(mid, "refused", gate="unknown", reason="x").encode(), b"")


fp = FakePool3(True)
got = hostpush.run_pooled("h", "m", {}, pushes=fp, answer_fn=cut_unknown)
t("reserve-cut-after-push-began-unpenalised", ("unknown", []), (hostpush.gate_of(got), fp.penalized))
q = Box()
hostpush.on_message("b1", "push", dict(push_msg(), **{hostpush.REQUEUED: True}), "m1", pushes=q)
t("requeued-never-the-box-s-word", False, hostpush.REQUEUED in q.got[0])
# A requeued ask waits up to REQUEUE_S longer than a fresh one.
old = dict(push_msg(), **{hostpush.ACCEPTED: time.time() - hostpush.QUEUE_MAX_S - 10, hostpush.REQUEUED: True})
r = reply_of(hostpush.answer("b1", "m1", old, gh=GH({"api --method=GET -- repos/bot-one/app": (0, FORK)}),
                             command=cmd("exit 3"), mirror_base=STATE, fleet="f1"))
t("requeued-waits-longer", (True, False), ("no bundle" in r["reason"], "waited" in r["reason"]))

# The pool: a requeued id never takes a reserved worker; strikes count as use.
clock = [5000.0]
rq = ghread.Reads(run=None, deliver_fn=None, refuse=lambda *a: None, workers=3, deliverers=0, clock=lambda: clock[0],
                  start=False, max_queued=4, rate_max=30, reserve=1, heavy_s=60.0)
for b in ("x", "y"):
    rq.submit(b, "m-" + b, {})
    with rq._cv:
        rq.take()
rq.requeue("z", "m-z", {})
with rq._cv:
    t("requeued-skips-the-reserve", None, rq.take())
rq.done("x", "m-x", None)
with rq._cv:
    t("requeued-takes-a-regular-worker", ("z", False), (rq.take()[0], rq._reserved.get("z")))
rq.done("y", "m-y", None)
rq.done("z", "m-z", None)
# A run on the reserved worker holds that one, not a regular one: a regular
# worker that frees while it runs is still regular, and a requeued id takes
# it (r6: counted by runs alone, two busy runs, one on the reserve, kept the
# third worker "the reserve", and a requeued push never ran).
for b in ("p", "q", "r"):
    rq.submit(b, "m-" + b, {})
    with rq._cv:
        rq.take()
t("reserve-held-by-its-run", (False, False, True), (rq._reserved.get("p"), rq._reserved.get("q"), rq._reserved.get("r")))
rq.done("p", "m-p", None)
rq.requeue("z", "m-z2", {})
with rq._cv:
    t("freed-regular-worker-is-regular", ("z", False), (rq.take() or ("none",))[0:1] + (rq._reserved.get("z"),))
for b in ("q", "r", "z"):
    rq.done(b, "m-" + b, None)
rq.penalize("s", 1)
rq.charge("u", ghread.STRIKE_USAGE_S + 100)
clock[0] += 2
rq.submit("u", "m-u", {})
rq.submit("s", "m-s", {})
with rq._cv:
    t("struck-once-before-a-heavier-box", "s", rq.take()[0])
    t("strike-counts-as-use", True, abs(rq.strikes("s") - 1.0) < 0.01)
clock[0] += 10 * ghread.STRIKE_HALF_LIFE_S
with rq._cv:
    t("strike-decays", True, rq.strikes("s") < 0.002)

# A hand-over that fails after holding the worker is the box's `time`.
keep_held = hostpush.EMIT_HELD_S
hostpush.EMIT_HELD_S = 1
t("bundle-held-then-failed-is-time", "time",
  gate_raised("b1", NONCE, dest, cmd("printf x; sleep 2; exit 1"), min_rate=1, grace=1))
t("bundle-failed-at-once-is-host", "Refused", gate_raised("b1", NONCE, dest, cmd("exit 1")))
hostpush.EMIT_HELD_S = keep_held

# The reserve's cap reaches the hand-over and the run (answer itself).
GH3 = GH({"api --method=GET -- repos/bot-one/app": (0, FORK)})
keep = (hostpush.EMIT_TIMEOUT_S, hostpush.RUN_BASE_S)
hostpush.EMIT_TIMEOUT_S, hostpush.RUN_BASE_S = 20, 9
# A hand-over the reserve's cap cuts off is the box's own pace: `time`,
# answered and penalised, never requeued (round 5, L4: a box that stalls it
# would buy a regular worker ahead of every other box).
t0 = time.time()
fp = FakePool3(True)
got = hostpush.settle(fp, "b1", "m1", push_msg(), hostpush.answer(
    "b1", "m1", push_msg(), gh=GH3, command=cmd("exec sleep 30"), mirror_base=STATE, fleet="f1", cap_s=1), 1)
t("reserve-cap-cuts-the-hand-over", ("time", [], [("b1", hostpush.PENALTY_S)], True),
  (hostpush.gate_of(got), fp.requeued, fp.penalized, time.time() - t0 < 15))
slow = os.path.join(TMP, "slow-recv.sh")
open(slow, "w").write("sleep 30\n")
t0 = time.time()
got = hostpush.answer("b1", "m1", push_msg(), gh=GH3, command=cmd("true"), mirror_base=STATE, fleet="f1",
                      script=slow, cap_s=6)
t("reserve-cap-cuts-the-run", ("requeue", True), (got[0], time.time() - t0 < 15))
open(slow, "w").write('touch "$HOME/pushing"; sleep 30\n')
fp, keep_cap = FakePool3(True), hostpush.RESERVE_RUN_S
hostpush.RESERVE_RUN_S = 6
got = hostpush.run_pooled("b1", "m1", push_msg(), pushes=fp, answer_fn=lambda *a, **k: hostpush.answer(
    *a, gh=GH3, command=cmd("true"), mirror_base=STATE, fleet="f1", script=slow, **k))
hostpush.RESERVE_RUN_S = keep_cap
t("reserve-cap-after-push-began", ("unknown", [], []), (hostpush.gate_of(got), fp.penalized, fp.requeued))
got = hostpush.answer("b1", "m1", push_msg(), gh=GH3, command=cmd("true"), mirror_base=STATE, fleet="f1",
                      script=slow, cap_s=None)
t("uncapped-run-own-deadline-unknown", "unknown", hostpush.gate_of(got))
# push-recv.sh is told the run's own deadline, never the reserve's cap: its
# secrets gate's time is what is left of it (#1070 r3, C3), so the cap never
# makes the gate refuse a push it would have read (#1070 r4, N1); under the
# cap it is told so (CREW_PUSH_CAPPED), and only then.
open(slow, "w").write('echo "refused host: deadline=$CREW_PUSH_DEADLINE_S capped=${CREW_PUSH_CAPPED:-}"\n')
said = []
for cap in (None, 5, 10 ** 6):
    got = hostpush.answer("b1", "m1", push_msg(), gh=GH3, command=cmd("true"), mirror_base=STATE, fleet="f1",
                          script=slow, cap_s=cap)
    said.append(json.loads(got[2].decode("utf-8")).get("reason", ""))
full = hostpush.run_deadline(0)
t("recv-told-its-deadline", ["deadline=%d capped=" % full, "deadline=%d capped=1" % full,
                             "deadline=%d capped=" % full], said)
# push-recv.sh's own `refused time` (its gate out of time under the cap) is
# the cap's: requeued with no penalty, never answered. Not under a cap (a
# regular worker, or a cap the run's own deadline is within), it is the
# box's `time`, answered and penalised.
open(slow, "w").write("echo 'refused time: the reserved worker ran out'\n")
for name, cap, want in (("reserve", 5, ("", ["m1"], [])),
                        ("regular", None, ("time", [], [("b1", hostpush.PENALTY_S)])),
                        ("cap-past-deadline", 10 ** 6, ("time", [], [("b1", hostpush.PENALTY_S)]))):
    fp = FakePool3(cap is not None)
    got = hostpush.settle(fp, "b1", "m1", push_msg(), hostpush.answer(
        "b1", "m1", push_msg(), gh=GH3, command=cmd("true"), mirror_base=STATE, fleet="f1", script=slow, cap_s=cap), 1)
    t("recv-own-time-%s" % name, want, (hostpush.gate_of(got), [m for _, m, _ in fp.requeued], fp.penalized))
# Requeued with no penalty is the reserve's cap alone (round 4): on a
# regular worker, or on the reserve when its cap is not what stopped it, a
# hand-over or a run cut off by its own deadline is the box's `time`,
# answered and penalised; push-recv.sh's own `refused unknown` is no cut.
hostpush.EMIT_TIMEOUT_S, hostpush.RUN_BASE_S = 2, 2
for name, cap in (("regular", None), ("reserve-own-deadline", 100)):
    fp = FakePool3(cap is not None)
    got = hostpush.settle(fp, "b1", "m1", push_msg(), hostpush.answer(
        "b1", "m1", push_msg(), gh=GH3, command=cmd("exec sleep 30"), mirror_base=STATE, fleet="f1", cap_s=cap), 3)
    t("hand-over-late-%s-is-time" % name, ("time", [], [("b1", hostpush.PENALTY_S)]),
      (hostpush.gate_of(got), fp.requeued, fp.penalized))
    open(slow, "w").write("sleep 30\n")
    fp = FakePool3(cap is not None)
    got = hostpush.settle(fp, "b1", "m1", push_msg(), hostpush.answer(
        "b1", "m1", push_msg(), gh=GH3, command=cmd("true"), mirror_base=STATE, fleet="f1", script=slow, cap_s=cap), 3)
    t("run-late-%s-is-time" % name, ("time", [], [("b1", hostpush.PENALTY_S)]),
      (hostpush.gate_of(got), fp.requeued, fp.penalized))
open(slow, "w").write("echo 'refused unknown: the push did not finish'\n")
# The reserve's cap well under the run's own deadline (run_s < full_s), as a
# cut would need: push-recv.sh's own verdict, at once, is still no cut.
hostpush.RUN_BASE_S = 100
cut = []
got = hostpush.answer("b1", "m1", push_msg(), gh=GH3, command=cmd("true"), mirror_base=STATE, fleet="f1",
                      script=slow, cap_s=6, cut=cut)
t("reserve-recv-own-unknown-no-cut", ("unknown", []), (hostpush.gate_of(got), cut))
hostpush.EMIT_TIMEOUT_S, hostpush.RUN_BASE_S = keep
fired = []
recv_of("sleep 30", timeout=1, fired=fired)
t("run-recv-says-its-timeout-fired", [True], fired)
fired = []
recv_of("echo 'refused unknown: x'", timeout=5, fired=fired)
t("run-recv-own-unknown-not-fired", [], fired)

# The disk: every push under way holds its share: the bundle, its fetch into
# the scratch, the fork's fetch, and the gate's two files (round 5, L3): 2 GiB.
t("push-disk-counts-every-write", 2 * hostpush.MAX_BUNDLE + hostpush.MAX_FETCH + 2 * hostpush.GATE_DISK,
  hostpush.PUSH_DISK)
t("push-disk-defaults", (512 << 20, 512 << 20, 256 << 20, 1 << 30, 2 << 30),
  (hostpush.MAX_BUNDLE, hostpush.MAX_FETCH, hostpush.GATE_DISK, hostpush.GATE_BYTES, hostpush.PUSH_DISK))
renv = hostpush.recv_env("tok", tempfile.mkdtemp(dir=TMP))
t("recv-env-carries-the-disk-caps", (str(hostpush.MAX_BUNDLE), str(hostpush.GATE_DISK), str(hostpush.GATE_BYTES)),
  (renv["CREW_PUSH_MAX_BYTES"], renv["CREW_PUSH_GATE_DISK"], renv["CREW_PUSH_GATE_BYTES"]))
keep = (hostpush.PUSH_DISK, hostpush.MIN_FREE)
hostpush.PUSH_DISK, hostpush.MIN_FREE = 100, 50
hostpush.hold_disk(TMP, "w1", free=240)
t("disk-held-second-refused", True, is_refused(hostpush.hold_disk, TMP, "w2", free=240))
hostpush.free_disk("w1")
t("disk-freed", False, is_refused(hostpush.hold_disk, TMP, "w2", free=240))
hostpush.free_disk("w2")
hostpush.PUSH_DISK, hostpush.MIN_FREE = keep

# The scope probe: a limit it cannot read back is no scope.
keep_run = hostpush.subprocess.run
hostpush.subprocess.run = lambda *a, **k: subprocess.CompletedProcess(a, 0, b"max\n", b"")
t("probe-unread-limit-no-scope", False, hostpush._probe_scope()[0])
hostpush.subprocess.run = lambda *a, **k: subprocess.CompletedProcess(a, 0, b"67108864\n", b"")
t("probe-limit-read-back", True, hostpush._probe_scope()[0])
hostpush.subprocess.run = keep_run

# A zombie of the session is no process to kill (it never goes away).
z = subprocess.Popen(["sh", "-c", "sleep 0 & exec sleep 30"], start_new_session=True)
time.sleep(0.5)
t("session-zombie-not-counted", [z.pid], hostpush._session_pids(z.pid))
z.kill()
z.wait()


# M3: two or three hostile boxes (each hand-over trickled 119 s, then rc 1)
# never stop an honest push that needs more than the reserve's cap (the
# review's bigstarve.py, on the real pool and the real settle()).
def bigstarve(nh, need, hold=119.0, hours=6):
    now = [0.0]
    p = ghread.Reads(run=None, deliver_fn=None, refuse=lambda *a: None, workers=hostpush.WORKERS, deliverers=0,
                     clock=lambda: now[0], start=False, max_queued=hostpush.MAX_QUEUED, rate_max=10 ** 9,
                     reserve=hostpush.RESERVE, heavy_s=hostpush.HEAVY_S)
    running, hostile, asked, out, k, pending = [], ["h%d" % i for i in range(nh)], {}, [0, 0], 0, False
    for t_ in range(0, hours * 3600):
        now[0] = float(t_)
        for job in [j for j in running if j[0] <= t_]:
            running.remove(job)
            _, box, mid, st, res = job
            p.charge(box, t_ - st)
            r = hostpush.settle(p, box, mid, {}, res, t_ - st)
            p.done(box, mid, None)
            if box == "honest" and r is not None:
                pending = False
                out[0 if hostpush.gate_of(r) == "" else 1] += 1
        for h in hostile:
            with p._cv:
                queued = len(p._queues.get(h, ())) + p._running.get(h, 0)
            if queued < 2:
                p.submit(h, "m%d" % t_, {})
        if t_ >= 600 and not pending:
            k += 1
            asked["d%d" % k] = t_
            p.submit("honest", "d%d" % k, {})
            pending = True
        while len(running) < hostpush.WORKERS:
            with p._cv:
                job = p.take()
                regular_only = job is not None and job[1] in asked and job[2].get(hostpush.REQUEUED)
                cap = hostpush.RESERVE_RUN_S if job is not None and p._reserved.get(job[0]) else None
            if job is None:
                break
            box, mid, msg = job
            if box == "honest":
                may = hostpush.QUEUE_MAX_S + (hostpush.REQUEUE_S if regular_only else 0)
                if t_ - asked[mid] > may:
                    running.append((t_, box, mid, t_, ("answer", 0, hostpush.reply_body(
                        mid, "refused", gate="host", reason="waited").encode(), b"")))
                elif cap is not None and need > cap:
                    running.append((t_ + cap, box, mid, t_, ("requeue", "cut")))
                else:
                    running.append((t_ + need, box, mid, t_, ("answer", 0, hostpush.reply_body(
                        mid, "pushed", sha=SHA).encode(), b"")))
            else:
                d = hold if cap is None else min(hold, cap - 1)
                running.append((t_ + d, box, mid, t_, ("answer", 0, hostpush.reply_body(
                    mid, "refused", gate="time" if d > hostpush.EMIT_HELD_S else "host", reason="x").encode(), b"")))
    return out[0], k


for nh in (2, 3):
    landed, asks = bigstarve(nh, 300)
    t("bigstarve-%d-hostile-honest-lands" % nh, (True, True), (landed >= asks - 2, asks > 20))

# A requeued ask is first in its box's queue, and first for a regular
# worker; no id it took is kept (round 4).
clock = [9000.0]
rq = ghread.Reads(run=None, deliver_fn=None, refuse=lambda *a: None, workers=3, deliverers=0, clock=lambda: clock[0],
                  start=False, max_queued=4, rate_max=30, reserve=1, heavy_s=60.0)
rq.submit("z", "m-z2", {})
rq.requeue("z", "m-z1", {})
t("requeued-first-in-its-box", ["m-z1", "m-z2"], [m for m, _ in rq._queues["z"]])
rq.charge("z", 500)
rq.submit("light", "m-l", {})
with rq._cv:
    t("requeued-first-for-a-regular-worker", ("z", "m-z1"), rq.take()[:2])
    t("taken-id-not-kept", set(), rq._regular_only)
rq.requeue("y", "m-y", {})
rq.forget("y")
t("forgotten-id-not-kept", set(), rq._regular_only)

# L3: a scratch a stopped floor left, and the run still writing in it, go at
# the floor's start; this floor's own session is never killed.
SW = os.path.join(TMP, "sweep", "pushes", "f1")
left = os.path.join(SW, "push.dead1")
os.makedirs(os.path.join(left, "r.git"))
os.makedirs(os.path.join(SW, "other"))
orphan = subprocess.Popen(["sh", "-c", "cd r.git && exec sleep 37.%07d" % os.getpid()], cwd=left,
                          start_new_session=True)
time.sleep(0.3)
t("sweep-removes-left-scratch", 1, hostpush.sweep(SW))
try:
    orphan.wait(10)
except subprocess.TimeoutExpired:
    pass
t("sweep-kills-the-run-in-it", (False, True, -9), (os.path.exists(left), os.path.isdir(os.path.join(SW, "other")),
                                                  orphan.returncode))
t("sweep-nothing-left", 0, hostpush.sweep(SW))
t("sweep-no-dir", 0, hostpush.sweep(os.path.join(TMP, "sweep", "none")))
# Round 5, L2: a scratch a live floor holds (its .owner locked) is never
# swept, nor the run in it: a second floor started for the same fleet
# leaves the first one's pushes be. Once its floor is gone (the lock let
# go), it is swept.
live, owner = hostpush.own_scratch(SW)
t("scratch-owner-locked", True, os.path.isfile(os.path.join(live, hostpush.OWNER)))
run = subprocess.Popen(["sh", "-c", "exec sleep 36.%07d" % os.getpid()], cwd=live, start_new_session=True)
dead = os.path.join(SW, "push.dead2")
os.makedirs(dead)
open(os.path.join(dead, hostpush.OWNER), "w").close()
time.sleep(0.3)
t("sweep-skips-a-held-scratch", (1, True, None, False), (hostpush.sweep(SW), os.path.isdir(live), run.poll(),
                                                        os.path.exists(dead)))
os.close(owner)
t("sweep-takes-it-once-let-go", 1, hostpush.sweep(SW))
try:
    run.wait(10)
except subprocess.TimeoutExpired:
    run.kill()
t("sweep-let-go-run-killed", (False, -9), (os.path.exists(live), run.returncode))
# ...and end to end: a live push, its push-recv.sh still running, while a
# second floor for the same fleet starts (register(), whose sweep runs on
# the configured state dir): the push lands; a dead floor's scratch beside
# it goes (the register() call is what runs the sweep: py-sweep-not-registered).
slow2 = os.path.join(TMP, "slow-recv2.sh")
open(slow2, "w").write("sleep 3; printf 'pushed %s\\n' " + SHA + "\n")
keep_sd, keep_fo = hostpush.state_dir, hostpush.fleet_of
hostpush.state_dir, hostpush.fleet_of = (lambda: STATE), (lambda *a: "f1")
lp = os.path.join(STATE, "pushes", "f1")
os.makedirs(os.path.join(lp, "push.deadfloor"), exist_ok=True)
box = {}
th = threading.Thread(target=lambda: box.setdefault("r", hostpush.answer(
    "b1", "m1", push_msg(), gh=GH3, command=cmd("true"), mirror_base=STATE, fleet="f1", script=slow2)))
th.start()
deadline = time.time() + 10
while time.time() < deadline and len([d for d in os.listdir(lp) if d.startswith("push.")]) < 2:
    time.sleep(0.05)
time.sleep(0.5)
hostpush.register()
th.join(30)
hostpush.state_dir, hostpush.fleet_of = keep_sd, keep_fo
t("second-floor-start-live-push-lands", ("pushed", False), (reply_of(box.get("r"))["outcome"],
                                                           os.path.exists(os.path.join(lp, "push.deadfloor"))))
t("second-floor-start-nothing-left", [], [d for d in os.listdir(lp) if d.startswith("push.")])

# r6, L3: each push's .owner fd is closed when its answer ends; one leaked a
# push leaves every push refused `host` once the floor is out of fds. A kept
# scratch's lock is let go too (a sweep can take it).
fast = os.path.join(TMP, "fast-recv.sh")
open(fast, "w").write("printf 'pushed %s\\n' " + SHA + "\n")


def fast_push(**k):
    return hostpush.answer("b1", "m1", push_msg(), gh=GH3, command=cmd("true"), mirror_base=STATE, fleet="f1",
                           script=fast, **k)


def open_fds():
    return len(os.listdir("/proc/self/fd"))


fast_push()
fds0 = open_fds()
outs = [reply_of(fast_push())["outcome"] for _ in range(30)]
t("push-owner-fd-closed", (["pushed"] * 30, True), (outs, open_fds() - fds0 < 10))
before = set(os.listdir(lp))
t("kept-scratch-pushed", "pushed", reply_of(fast_push(keep=True))["outcome"])
kept = [os.path.join(lp, d) for d in set(os.listdir(lp)) - before if d.startswith("push.")]
kfd = os.open(os.path.join(kept[0], hostpush.OWNER), os.O_RDWR) if len(kept) == 1 else None
try:
    if kfd is not None:
        fcntl.flock(kfd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    let_go = kfd is not None
except OSError:
    let_go = False
finally:
    if kfd is not None:
        os.close(kfd)
t("kept-scratch-owner-let-go", (1, True), (len(kept), let_go))
for d in kept:
    shutil.rmtree(d, ignore_errors=True)

# r6, L4: the sweep lock, on both sides. A sweep that runs while a push is
# between making its scratch and locking .owner waits for it: the new scratch
# is never taken for a dead floor's (l2-own-no-parent-lock).
SL = os.path.join(TMP, "sweeplock", "pushes", "f1")
os.makedirs(SL)
race = {}
real_mkdtemp = hostpush.tempfile.mkdtemp


def mkdtemp_then_sweep(*a, **k):
    d = real_mkdtemp(*a, **k)
    race["th"] = threading.Thread(target=lambda: race.setdefault("swept", hostpush.sweep(SL)))
    race["th"].start()
    time.sleep(0.5)
    return d


hostpush.tempfile.mkdtemp = mkdtemp_then_sweep
try:
    try:
        rw, rfd = hostpush.own_scratch(SL)
    except hostpush.Refused as e:
        rw, rfd = None, str(e)
finally:
    hostpush.tempfile.mkdtemp = real_mkdtemp
race["th"].join(10)
t("sweep-waits-for-a-scratch-being-made", (True, True, 0),
  (isinstance(rfd, int), bool(rw) and os.path.isdir(rw), race.get("swept")))
if isinstance(rfd, int):
    os.close(rfd)
if rw:
    shutil.rmtree(rw, ignore_errors=True)
# ...and a sweep never reads the scratches while another holds the lock
# (l2-sweep-no-parent-lock): it waits, then sweeps.
gone = os.path.join(SL, "push.deadL4")
os.makedirs(gone)
hold = hostpush._lock_parent(SL)
res = {}
th = threading.Thread(target=lambda: res.setdefault("n", hostpush.sweep(SL)))
th.start()
time.sleep(0.5)
waited = (os.path.isdir(gone), "n" not in res)
os.close(hold)
th.join(10)
t("sweep-waits-for-the-sweep-lock", ((True, True), 1, False), (waited, res.get("n"), os.path.isdir(gone)))
# A stuck holder never holds a push worker past SWEEP_LOCK_WAIT_S: the push
# is refused `busy`, not penalised; the sweep leaves its scratches be.
keep_wait = hostpush.SWEEP_LOCK_WAIT_S
hostpush.SWEEP_LOCK_WAIT_S = 1
os.makedirs(gone)
hold, lhold = hostpush._lock_parent(SL), hostpush._lock_parent(lp)
t0 = time.time()
busy = fast_push()
busy_s = time.time() - t0
t0 = time.time()
swept_busy = hostpush.sweep(SL)
sweep_s = time.time() - t0
os.close(hold)
os.close(lhold)
hostpush.SWEEP_LOCK_WAIT_S = keep_wait
t("stuck-sweep-lock-push-busy", ("busy", False, True),
  (hostpush.gate_of(busy), hostpush.should_penalize("busy", busy_s), 0.9 < busy_s < 5))
t("stuck-sweep-lock-sweep-gives-up", (0, True, True), (swept_busy, os.path.isdir(gone), 0.9 < sweep_s < 5))
t("sweep-lock-free-again", 1, hostpush.sweep(SL))


# Round 4, M1: boxes that are NEVER penalised (a regular run held up to
# 239 s, then `refused bundle`; on the reserve, cut and queued again) keep a
# push queued at all times; an honest box's pushes need more than the
# reserve's cap. The review's smartstarve.py, on the real pool, the real
# settle() and should_penalize(): every honest push lands but the rare one.
def smartstarve(nh, need, hold, gap, hours=4):
    now = [0.0]
    p = ghread.Reads(run=None, deliver_fn=None, refuse=lambda *a: None, workers=hostpush.WORKERS, deliverers=0,
                     clock=lambda: now[0], start=False, max_queued=hostpush.MAX_QUEUED, rate_max=10 ** 9,
                     reserve=hostpush.RESERVE, heavy_s=hostpush.HEAVY_S)

    def res(mid, gate):
        return ("answer", 0, hostpush.reply_body(mid, "refused" if gate else "pushed", sha="" if gate else SHA,
                                                 gate=gate, reason="x" if gate else "").encode(), b"")

    running, hostile, st = [], ["h%d" % i for i in range(nh)], {"asks": 0, "landed": 0, "pen": 0}
    pending, next_ask, k = False, 600, 0
    for t_ in range(0, hours * 3600):
        now[0] = float(t_)
        for job in sorted([j for j in running if j[0] <= t_], key=lambda j: j[0]):
            running.remove(job)
            _, box, mid, s0, r, msg = job
            p.charge(box, t_ - s0)
            before = p._penalty.get(box, 0)
            r = hostpush.settle(p, box, mid, msg, r, t_ - s0)
            st["pen"] += box in hostile and p._penalty.get(box, 0) != before
            p.done(box, mid, None)
            if box == "honest" and r is not None:
                pending, next_ask = False, t_ + gap
                st["landed"] += hostpush.gate_of(r) == ""
        for h in hostile:
            with p._cv:
                queued = len(p._queues.get(h, ())) + p._running.get(h, 0)
            if queued < 2:
                p.submit(h, "%s-%d" % (h, t_), {hostpush.ACCEPTED: t_})
        if not pending and t_ >= next_ask:
            k += 1
            p.submit("honest", "d%d" % k, {hostpush.ACCEPTED: t_})
            pending = True
            st["asks"] += 1
        while len(running) < hostpush.WORKERS:
            with p._cv:
                job = p.take()
                cap = hostpush.RESERVE_RUN_S if job is not None and p._reserved.get(job[0]) else None
            if job is None:
                break
            box, mid, msg = job
            # answer()'s drop: past QUEUE_MAX_S, and REQUEUE_S more once requeued.
            may = hostpush.QUEUE_MAX_S + (hostpush.REQUEUE_S if msg.get(hostpush.REQUEUED) is True else 0)
            if t_ - msg[hostpush.ACCEPTED] > may:
                running.append((t_, box, mid, t_, res(mid, "host"), msg))
            elif box != "honest":
                # On the reserve, the cap on a hand-over is `time`, penalised
                # (round 5, L4): a box that is never penalised ends its run
                # before it, `refused bundle`.
                running.append((t_ + (hold if cap is None else min(hold, cap - 1)), box, mid, t_,
                                res(mid, "bundle"), msg))
            elif cap is not None and need > cap:
                running.append((t_ + cap, box, mid, t_, ("requeue", "cut"), msg))
            else:
                running.append((t_ + need, box, mid, t_, res(mid, ""), msg))
    return st


keep_log, bus._log = bus._log, lambda *a: None
for nh, need, gap, most in ((2, 300, 0, 2), (3, 300, 0, 2), (3, 160, 0, 6), (4, 300, 1200, 1), (6, 300, 1200, 1)):
    st = smartstarve(nh, need, 239, gap)
    t("smartstarve-%d-hostile-%ds-gap-%d-honest-lands" % (nh, need, gap), (True, True, 0),
      (st["asks"] - st["landed"] <= most, st["asks"] >= 8, st["pen"]))
bus._log = keep_log

t("tool-reply-fits", True, bus.reply_fits(ghwrite.reply_body("m" * 120, "comment",
                                                             {"outcome": "failed", "reason": "é" * 4000})))
with open(os.path.join(CONF, "fleet.conf"), "w") as f:
    f.write("FLEET_REPO=acme/app\n")
t("tool-switch-off-refused", "refused", ans("b1", "comment", GH(), number=1, body="x")["outcome"])

shutil.rmtree(TMP, ignore_errors=True)
print("hostwrite: passed %d, failed %d" % (passed, len(failures)))
sys.exit(1 if failures else 0)
