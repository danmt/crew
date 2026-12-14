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

t("tool-reply-fits", True, bus.reply_fits(ghwrite.reply_body("m" * 120, "comment",
                                                             {"outcome": "failed", "reason": "é" * 4000})))
with open(os.path.join(CONF, "fleet.conf"), "w") as f:
    f.write("FLEET_REPO=acme/app\n")
t("tool-switch-off-refused", "refused", ans("b1", "comment", GH(), number=1, body="x")["outcome"])

shutil.rmtree(TMP, ignore_errors=True)
print("hostwrite: passed %d, failed %d" % (passed, len(failures)))
sys.exit(1 if failures else 0)
