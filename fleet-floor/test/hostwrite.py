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
import time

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
from floor import bus, ghread, ghwrite, hostpush, pushsched  # noqa: E402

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


def refusal_of(fn, *a, **k):
    try:
        fn(*a, **k)
    except ghread.Refused as e:
        return e
    return None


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
    body = {"branch": "fix-1", "head": SHA, "force": False, "nonce": NONCE, "wait_s": 1800, "size": 0}
    body.update(k)
    return {"type": "push", "body": json.dumps(body)}


# --- the registry -------------------------------------------------------------
hostpush.register()
ghwrite.register()
spec = bus.TYPES["push"]
t("push-is-a-box-type", ("box",), bus.vias_of(spec))
# N1 (#1024 PR 3a): every member role has a fork remote, so every role pushes
# through the host, and a small push from any role starts fast (P-A).
t("push-is-every-member-role-s", set(ghread.ROLES), spec["roles"])
t("push-keeps-no-payload", False, spec["payload"])
t("tools-registered", sorted(ghwrite.TOOLS), sorted(k for k in bus.TYPES if k in ghwrite.TOOLS))
t("tools-keep-no-payload", [False] * len(ghwrite.TOOLS), [bus.TYPES[k]["payload"] for k in sorted(ghwrite.TOOLS)])
t("tools-are-box-types", [("box",)] * len(ghwrite.TOOLS), [bus.vias_of(bus.TYPES[k]) for k in sorted(ghwrite.TOOLS)])
v, verdict, why = bus.judge(json.dumps(push_msg()).encode(), ["reviewer"])
t("push-from-a-reviewer-accepted-n1", "accepted", verdict)
v, verdict, why = bus.judge(json.dumps(push_msg()).encode(), ["service"])
t("push-from-no-member-role-rejected", "rejected", verdict)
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
                 ("repo-path", {"repo": "../x"}), ("size-negative", {"size": -1}), ("size-str", {"size": "1"}),
                 ("size-bool", {"size": True}), ("size-past-the-cap", {"size": hostpush.MAX_BUNDLE + 1}),
                 ("long-str", {"long": "yes"})):
    t("push-form-refuses-" + name, True, isinstance(hostpush.check(push_msg(**kw)), str))
t("push-form-takes-a-plain-ask", None, hostpush.check(push_msg()))
t("push-form-takes-long", None, hostpush.check(push_msg(long=True, size=hostpush.MAX_BUNDLE)))
# No transition: a box that names no wait or no size is refused.
for k in ("wait_s", "size"):
    b = json.loads(push_msg()["body"])
    del b[k]
    t("push-form-needs-" + k, True, isinstance(hostpush.check({"type": "push", "body": json.dumps(b)}), str))
t("push-size-past-the-cap-is-size", "size", getattr(refusal_of(hostpush.parse, push_msg(
    size=hostpush.MAX_BUNDLE + 1)), "gate", None))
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

# The scheduler's client, faked: what answer() asked it, and what it says.
class FakeSched:
    def __init__(self, grants=(), refuse=None):
        self.grants, self.refuse_with, self.said = list(grants), refuse, []

    def want(self, box, wait_s, size=0, long=False):
        self.said.append(("want", box, wait_s))
        self.asked = (size, long)
        if self.refuse_with:
            raise pushsched.Refuse(*self.refuse_with)

    def scratch(self, path):
        self.scratches = getattr(self, "scratches", []) + [path]

    def grant(self, timeout):
        self.timeouts = getattr(self, "timeouts", []) + [timeout]
        if not self.grants:
            raise pushsched.Refuse("host", "no grant")
        return self.grants.pop(0)

    def done(self, cut=False, penalize=False):
        self.said.append(("done", cut, penalize))

    def orphan(self):
        self.said.append(("orphan",))


# N5: no ask is dropped for its wait once admitted; one that reaches the
# scheduler after the box's wait is over is refused before it asks, nothing
# pushed; the stamp is the host's.
old = dict(push_msg(), **{hostpush.ACCEPTED: 1.0})
fs = FakeSched()
r = reply_of(hostpush.answer("b1", "m1", old, gh=GH(), command=no_exec, mirror_base=STATE, fleet="f1", sched=fs))
t("push-no-wait-left-refused", ("refused", True, []), (r["outcome"], "nothing was pushed" in r["reason"], fs.said))
fs = FakeSched(refuse=("busy", "3 pushes are ahead of yours"))
r = reply_of(hostpush.answer("b1", "m1", dict(push_msg(wait_s=900, size=77, long=True),
                                              **{hostpush.ACCEPTED: time.monotonic()}), gh=GH(),
                             command=no_exec, mirror_base=STATE, fleet="f1", sched=fs))
t("push-admission-refused-busy-at-once", ("busy", "want", True), (r["gate"], fs.said[0][0],
                                                               880 <= fs.said[0][2] <= 900))
t("push-size-and-long-reach-the-scheduler", (77, True), fs.asked)
for bad in (59, 7201, "900", True, 1.5):
    t("push-wait-s-bad-%r" % (bad,), True, is_refused(hostpush.parse, push_msg(wait_s=bad)))


class Box:
    def __init__(self):
        self.got = []

    def submit(self, box, mid, msg):
        self.got.append(msg)


q = Box()
hostpush.on_message("b1", "push", dict(push_msg(), **{hostpush.ACCEPTED: 1.0}), "m1", pushes=q)
t("push-stamped-by-the-host", True, abs(q.got[0][hostpush.ACCEPTED] - time.monotonic()) < 5)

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


def fake_answer(gate, seconds=1.0):
    def f(box, mid, msg, sched=None):
        f.sched = sched
        return ("answer", 0, hostpush.reply_body(mid, "refused" if gate else "pushed", sha="" if gate else SHA,
                                                 gate=gate, reason="x" if gate else "").encode(), b"")
    return f


class Closing:
    closed = False

    def close(self):
        self.closed = True


c = Closing()
fa = fake_answer("time")
hostpush.run_pooled("h", "m", {}, answer_fn=fa, client=c)
t("run-pooled-through-the-scheduler", (c, True), (fa.sched, c.closed))
t("long-refused-run-penalized", True, hostpush.should_penalize("bundle", hostpush.LONG_S + 1))
# A push that landed is never struck for its length (round 4, M1).
t("long-pushed-run-not-penalized", False, hostpush.should_penalize("", hostpush.LONG_S + 1))
for g in ("time", "size", "unscanned", "unknown"):
    t("penalized-" + g, True, hostpush.should_penalize(g, 1))
t("not-penalized-secrets", False, hostpush.should_penalize("secrets", 1))
t("not-penalized-busy", False, hostpush.should_penalize("busy", 1))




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

# The fast lane's caps reach the hand-over and the run (answer itself).
GH3 = GH({"api --method=GET -- repos/bot-one/app": (0, FORK)})
keep = (hostpush.EMIT_TIMEOUT_S, hostpush.RUN_BASE_S)
hostpush.EMIT_TIMEOUT_S, hostpush.RUN_BASE_S = 20, 9
# A hand-over the fast lane's FAST_S cuts off is the box's own pace: `time`,
# answered (and a strike), never moved (round 5, L4: a box that stalls it
# would buy the long lane).
t0 = time.time()
got = hostpush.answer("b1", "m1", push_msg(), gh=GH3, command=cmd("exec sleep 30"), mirror_base=STATE, fleet="f1",
                      cap_s=10, fast_s=1)
t("fast-cap-cuts-the-hand-over", ("time", True), (hostpush.gate_of(got), time.time() - t0 < 15))
slow = os.path.join(TMP, "slow-recv.sh")
open(slow, "w").write("sleep 30\n")
t0 = time.time()
got = hostpush.answer("b1", "m1", push_msg(), gh=GH3, command=cmd("true"), mirror_base=STATE, fleet="f1",
                      script=slow, cap_s=20, fast_s=3)
t("fast-cut-before-the-push-moves", ("move", True), (got[0], time.time() - t0 < 15))
# A bundle past the fast lane's bytes moves too, before push-recv.sh runs.
got = hostpush.answer("b1", "m1", push_msg(), gh=GH3, command=cmd("head -c 5000 /dev/zero"), mirror_base=STATE,
                      fleet="f1", script=slow, cap_s=20, fast_s=10, fast_bytes=100)
t("fast-big-bundle-moves", "move", got[0])
# The fast hand-over stops reading at the fast lane's bytes: a slow stream
# past them moves at once, not at FAST_S (where it would be the box's `time`).
t0 = time.time()
got = hostpush.answer("b1", "m1", push_msg(), gh=GH3,
                      command=cmd("while :; do head -c 1000 /dev/zero; sleep 0.05; done"), mirror_base=STATE,
                      fleet="f1", script=slow, cap_s=20, fast_s=10, fast_bytes=100)
t("fast-hand-over-capped-at-the-fast-bytes", ("move", True), (got[0], time.time() - t0 < 5))
# C2: past the push's start, the total cap answers `unknown`, cut (no strike).
open(slow, "w").write('touch "$HOME/pushing"; sleep 30\n')
cut = []
got = hostpush.answer("b1", "m1", push_msg(), gh=GH3, command=cmd("true"), mirror_base=STATE, fleet="f1",
                      script=slow, cap_s=4, fast_s=2, cut=cut)
t("fast-cap-after-push-began-unknown-no-strike", ("unknown", [True]), (hostpush.gate_of(got), cut))
got = hostpush.answer("b1", "m1", push_msg(), gh=GH3, command=cmd("true"), mirror_base=STATE, fleet="f1",
                      script=slow, cap_s=None)
t("uncapped-run-own-deadline-unknown", "unknown", hostpush.gate_of(got))
# A hand-over or a run cut off by its own deadline is the box's `time`;
# push-recv.sh's own `refused unknown` is no cut.
hostpush.EMIT_TIMEOUT_S, hostpush.RUN_BASE_S = 2, 2
got = hostpush.answer("b1", "m1", push_msg(), gh=GH3, command=cmd("exec sleep 30"), mirror_base=STATE, fleet="f1")
t("hand-over-late-is-time", "time", hostpush.gate_of(got))
open(slow, "w").write("sleep 30\n")
got = hostpush.answer("b1", "m1", push_msg(), gh=GH3, command=cmd("true"), mirror_base=STATE, fleet="f1", script=slow)
t("run-late-is-time", "time", hostpush.gate_of(got))
open(slow, "w").write("echo 'refused unknown: the push did not finish'\n")
hostpush.RUN_BASE_S = 100
cut = []
got = hostpush.answer("b1", "m1", push_msg(), gh=GH3, command=cmd("true"), mirror_base=STATE, fleet="f1",
                      script=slow, cap_s=6, cut=cut)
t("recv-own-unknown-no-cut", ("unknown", []), (hostpush.gate_of(got), cut))


# The wall clock steps (NTP) while a push runs: the hand-over and the run are
# timed on time.monotonic(), so a step forward neither refuses an honest
# push `time` (a strike) nor cuts it, and a step back never holds a slot
# past its bound (round 2, N-1).
class SteppedClock:
    """The time module, but time() jumps by STEP once AFTER_S real seconds
    have passed since it was made."""

    def __init__(self, step, after_s=0.5):
        self.step, self.at = step, time.monotonic() + after_s

    def time(self):
        return time.time() + (self.step if time.monotonic() >= self.at else 0)

    def __getattr__(self, name):
        return getattr(time, name)


try:
    hostpush.time = SteppedClock(3600)
    got = gate_raised("b1", NONCE, dest, cmd("sleep 2; head -c 4096 /dev/zero"), timeout=150)
    t("clock-step-forward-hand-over-taken", ("none", 4096), (got, os.path.getsize(dest)))
    hostpush.time, t0 = SteppedClock(-3600), time.monotonic()
    got = gate_raised("b1", NONCE, dest, cmd("exec sleep 30"), timeout=2)
    t("clock-step-back-hand-over-still-cut", ("time", True), (got, time.monotonic() - t0 < 10))
    hostpush.EMIT_TIMEOUT_S, hostpush.RUN_BASE_S = 20, 9
    open(slow, "w").write("sleep 2; printf 'pushed %s\\n'\n" % SHA)
    hostpush.time = SteppedClock(3600)
    got = hostpush.answer("b1", "m1", push_msg(), gh=GH3, command=cmd("sleep 1"), mirror_base=STATE, fleet="f1",
                          script=slow, cap_s=20, fast_s=10)
    t("clock-step-forward-run-not-cut", ("answer", ""), (got[0], hostpush.gate_of(got)))
    open(slow, "w").write("sleep 30\n")
    hostpush.time, t0 = SteppedClock(-3600), time.monotonic()
    got = hostpush.answer("b1", "m1", push_msg(), gh=GH3, command=cmd("sleep 1"), mirror_base=STATE, fleet="f1",
                          script=slow, cap_s=4, fast_s=2)
    t("clock-step-back-fast-slot-still-cut", ("move", True), (got[0], time.monotonic() - t0 < 15))
finally:
    hostpush.time = time
hostpush.EMIT_TIMEOUT_S, hostpush.RUN_BASE_S = keep

# Through the scheduler: a moved run is said `done cut` and granted again on
# the same connection; a granted slot whose lock is held is said `orphan`;
# the slot's lock is passed to push-recv.sh and held while it runs.
SLOTS = os.path.join(TMP, "slots")
os.makedirs(SLOTS)
held = os.path.join(SLOTS, "F0")
free_slot = os.path.join(SLOTS, "L0")
holder = pushsched.take_slot(held)
looks = os.path.join(TMP, "looks.sh")
# Held by the run itself: push-recv.sh has the slot's file open (pass_fds),
# so the lock lasts as long as the run even if the floor's thread is gone.
open(looks, "w").write('flock -n %s true && seen=free || seen=held\n'
                       'for f in /proc/$$/fd/*; do [ "$(readlink "$f")" = %s ] && seen="$seen inherited"; done\n'
                       'echo "$seen" >"$HOME/../slot-seen"\n'
                       "printf 'pushed %%s\\n' %s\n" % (free_slot, free_slot, SHA))
fs = FakeSched(grants=[{"slot": "F0", "slot_path": held, "lane": "F", "cap_s": 20, "fast_s": 10, "fast_bytes": 100},
                       {"slot": "L0", "slot_path": free_slot, "lane": "L", "cap_s": 30, "fast_s": 0,
                        "fast_bytes": 0}])
fresh = dict(push_msg(size=5000), **{hostpush.ACCEPTED: time.monotonic()})
got = hostpush.answer("b1", "m1", fresh, gh=GH3, command=cmd("head -c 5000 /dev/zero"), mirror_base=STATE,
                      fleet="f1", script=looks, sched=fs)
t("sched-held-slot-said-orphan", ("orphan",), fs.said[1])
os.close(holder)
fs = FakeSched(grants=[{"slot": "F0", "slot_path": held, "lane": "F", "cap_s": 20, "fast_s": 10, "fast_bytes": 100},
                       {"slot": "L0", "slot_path": free_slot, "lane": "L", "cap_s": 30, "fast_s": 0,
                        "fast_bytes": 0}])
got = hostpush.answer("b1", "m1", fresh, gh=GH3, command=cmd("head -c 5000 /dev/zero"), mirror_base=STATE,
                      fleet="f1", script=looks, sched=fs)
seen = open(os.path.join(STATE, "pushes", "f1", "slot-seen")).read().strip() if os.path.exists(
    os.path.join(STATE, "pushes", "f1", "slot-seen")) else "?"
t("sched-moved-then-granted-long", (["want", "done", "done"], (True, False), (False, False), ""),
  ([x[0] for x in fs.said], fs.said[1][1:], fs.said[2][1:], hostpush.gate_of(got)))
t("sched-slot-lock-held-by-the-run", "held inherited", seen)
t("sched-slot-let-go-after", True, pushsched.probe_slot(free_slot))
# I-6: the floor waits for a grant no longer than the box waits (the
# scheduler grants nothing past the ask's last start).
t("sched-grant-wait-is-the-box-wait", True, 1790 <= fs.timeouts[0] <= 1800)
# I-11: the run's scratch is told to the scheduler (its disk check charges
# only what the run may still write).
t("sched-scratch-said", True, bool(fs.scratches) and fs.scratches[0].startswith(
    os.path.join(STATE, "pushes", "f1", "push.")))
# A bundle bigger than the ask said: moved, and a strike.
fs = FakeSched(grants=[{"slot": "F0", "slot_path": held, "lane": "F", "cap_s": 20, "fast_s": 10, "fast_bytes": 100},
                       {"slot": "L0", "slot_path": free_slot, "lane": "L", "cap_s": 30, "fast_s": 0,
                        "fast_bytes": 0}])
hostpush.answer("b1", "m1", dict(push_msg(size=10), **{hostpush.ACCEPTED: time.monotonic()}), gh=GH3,
                command=cmd("head -c 5000 /dev/zero"), mirror_base=STATE, fleet="f1", script=looks, sched=fs)
t("sched-lied-size-moved-with-a-strike", ("done", True, True), fs.said[1])


# I-9: the floor's strike reaches the scheduler: a run that ends in a cap
# (here `size`) is said `done penalize`; one refused for a reason that is no
# cap, quickly, is not. I-10: a long-lane run is struck for its length only
# past the long lane's run (RUN_MAX), not the fast lane's.
def said_after(script_text, lane):
    open(looks, "w").write(script_text)
    f_ = FakeSched(grants=[{"slot": lane + "0", "slot_path": free_slot, "lane": lane, "cap_s": 30,
                            "fast_s": 10 if lane == "F" else 0, "fast_bytes": 0}])
    hostpush.answer("b1", "m1", dict(push_msg(size=10), **{hostpush.ACCEPTED: time.monotonic()}), gh=GH3,
                    command=cmd("true"), mirror_base=STATE, fleet="f1", script=looks, sched=f_)
    return f_.said[-1]


t("sched-cap-refusal-struck", ("done", False, True), said_after("echo 'refused size: too big'\n", "F"))
t("sched-quick-refusal-not-struck", ("done", False, False), said_after("echo 'refused ready: no'\n", "F"))
keep_long = hostpush.LONG_S
hostpush.LONG_S = 0
t("sched-fast-refusal-past-long-s-struck", ("done", False, True),
  said_after("sleep 1; echo 'refused ready: no'\n", "F"))
t("sched-long-lane-refusal-before-run-max-not-struck", ("done", False, False),
  said_after("sleep 1; echo 'refused ready: no'\n", "L"))
hostpush.LONG_S = keep_long
t("long-lane-threshold", (True, False), (hostpush.should_penalize("ready", 400),
                                         hostpush.should_penalize("ready", 400, pushsched.RUN_MAX)))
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
# I-11: a push under way is charged only what it may still write; what it
# wrote is out of the free disk already.
MiB = 1 << 20
hostpush.PUSH_DISK, hostpush.MIN_FREE = 4 * MiB, 50
wrote = os.path.join(TMP, "wrote-3m")
os.makedirs(wrote)
with open(os.path.join(wrote, "pack"), "wb") as f:
    f.write(os.urandom(3 * MiB))
    f.flush()
    os.fsync(f.fileno())
hostpush.hold_disk(TMP, wrote, free=10 * MiB)
t("disk-charges-what-is-left-to-write", False, is_refused(hostpush.hold_disk, TMP, "w3", free=6 * MiB + 50))
hostpush.free_disk("w3")
t("disk-charges-what-is-left-to-write-only", True, is_refused(hostpush.hold_disk, TMP, "w3", free=4 * MiB + 50))
hostpush.free_disk("w3")
hostpush.free_disk(wrote)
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



t("tool-reply-fits", True, bus.reply_fits(ghwrite.reply_body("m" * 120, "comment",
                                                             {"outcome": "failed", "reason": "é" * 4000})))
with open(os.path.join(CONF, "fleet.conf"), "w") as f:
    f.write("FLEET_REPO=acme/app\n")
t("tool-switch-off-refused", "refused", ans("b1", "comment", GH(), number=1, body="x")["outcome"])

shutil.rmtree(TMP, ignore_errors=True)
print("hostwrite: passed %d, failed %d" % (passed, len(failures)))
sys.exit(1 if failures else 0)
