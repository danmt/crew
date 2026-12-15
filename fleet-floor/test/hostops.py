#!/usr/bin/env python3
"""#1024 PR 3b, part 1: the host operations a box needs once it holds no
GitHub token, offline. gh is a Python stand-in that records every argv and
answers from a table; the host's task records are files in a scratch
config dir.

Covered, by the PR's threat and state tables:
  H2a  graphql_pr's `$me` groups: the host fills `me` from the pool login, a
       box-sent `me` is refused, a `$me` group needs the `$me` prefix, the
       login is read as the member when its pool entry names none;
  H2b  notifications: only threads of the member's repositories, page by
       page, capped, the cut said;
  H3a  review-submit: the reviewer role, never its own PR, the live head,
       a requested or prior reviewer only, the round rule, one a minute;
  H3b  pr-close: the member's own open PR, its comment first;
  H3c  branch-delete: the member's own fork, never its default branch, the
       newest PR with that head the member's, closed, unmerged; gone is done;
       ten an hour;
  H3d  label-rm `attention`: only its assignee, any role; never added;
  H3f  notification-read: a thread of the member's repositories only;
  H3g  issue-claim aside-on / aside-off / hand-back: the builder, the host's
       own record (S8), the claim the member's, the hand-back's order and its
       retries;
and, for every tool, the argv the host builds: box values attached to a
flag the template names or after `--`, never a file field.
"""

import json
import os
import shutil
import sys
import tempfile

TMP = tempfile.mkdtemp(prefix="crew-hostops-test.")
CONF = os.path.join(TMP, "config")
os.environ["CREW_CONFIG_DIR"] = CONF
os.environ["CREW_FLEETS_DIR"] = os.path.join(TMP, "no-fleets")
os.environ["CREW_ETC_DIR"] = os.path.join(TMP, "etc")
os.environ["CREW_FLOOR_STORE"] = os.path.join(TMP, "fleet.sqlite")
os.environ.pop("CREW_CREDENTIALS_DIR", None)
os.makedirs(CONF)
with open(os.path.join(CONF, "fleet.roster"), "w") as f:
    f.write("b1 claude builder creds=gh:bot-one\nr1 claude reviewer creds=gh:rev-one\n"
            "t1 claude triage creds=gh:tri-one\nn1 claude reviewer creds=gh:nologin\n")
with open(os.path.join(CONF, "fleet.conf"), "w") as f:
    f.write("HOST_MIRROR=1\nFLEET_REPO=acme/app\n")
for name in ("bot-one", "rev-one", "tri-one", "nologin"):
    d = os.path.join(CONF, "credentials", "entries", "gh--%s" % name)
    os.makedirs(d)
    with open(os.path.join(d, "secret"), "w") as f:
        f.write("ghp_%s_TOKEN\n" % name.upper().replace("-", "_"))
    with open(os.path.join(d, "meta"), "w") as f:
        f.write("svc=gh\nkind=token\n" + ("" if name == "nologin" else "login=%s\n" % name))
TASKS = os.path.join(CONF, "store", "tasks")
os.makedirs(TASKS)

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "server"))
from floor import bus, ghread, ghwrite, hostpush  # noqa: E402

failures = []
passed = 0


def t(name, want, got):
    global passed
    if want == got:
        passed += 1
        print("ok   hostops: " + name)
    else:
        failures.append(name)
        print("FAIL hostops: %s  — expected [%r] got [%r]" % (name, want, got))


class GH:
    """gh, as a table: (argv prefix) -> (rc, out) or [(rc, out), ...] used in
    turn; every call recorded."""

    def __init__(self, table=None):
        self.calls, self.table = [], dict(table or {})

    def __call__(self, argv, token, timeout=None):
        self.calls.append((list(argv), token))
        key = " ".join(argv)
        for k in sorted(self.table, key=len, reverse=True):
            if key.startswith(k):
                v = self.table[k]
                if isinstance(v, list):
                    v = v.pop(0) if len(v) > 1 else v[0]
                rc, out = v
                if not isinstance(out, str):
                    out = json.dumps(out)
                err = b"" if rc == 0 else (out.encode() if out.startswith("gh:") else b"HTTP 422: no\n")
                return rc, (out.encode() if rc == 0 else b""), err
        return 1, b"", b"gh: Not Found (HTTP 404)\n"

    def argvs(self, prefix):
        return [a for a, _ in self.calls if a[:len(prefix)] == prefix]


def tool(mtype, **body):
    return {"type": mtype, "body": json.dumps(body)}


def form(mtype, **body):
    return ghwrite.make_check(mtype)(tool(mtype, **body))


def ans(box, mtype, gh, roles=("builder",), **body):
    res = ghwrite.answer(box, "m1", tool(mtype, **body), gh=gh, roles=list(roles))
    return json.loads(res[2].decode())


def flagless(calls):
    """Every argv the host built: the box's values only attached to a flag
    the template names or after `--`, never a bare word gh would parse, never
    a typed field but a boolean."""
    for argv, _ in calls:
        if "--" not in argv:
            return False
        for a in argv[:argv.index("--")]:
            if not a.startswith("--") and a not in ("api", "pr", "issue", "ready", "edit"):
                return False
            if a.startswith("--field=") and not a.endswith("=true"):
                return False
    return True


def records(box, **files):
    for kind in ("order", "parked", "unboard"):
        p = os.path.join(TASKS, "%s.%s" % (box, kind))
        if os.path.exists(p):
            os.remove(p)
    for kind, text in files.items():
        with open(os.path.join(TASKS, "%s.%s" % (box, kind)), "w") as f:
            f.write(text)


SHA = "a" * 40
SHA2 = "b" * 40

# --- the registry and the forms ---------------------------------------------------
ghwrite.register()
NEW = ("review-submit", "pr-close", "branch-delete", "notification-read")
t("new-tools-registered", True, all(k in bus.TYPES for k in NEW))
t("new-tools-keep-no-payload", [False] * len(NEW), [bus.TYPES[k]["payload"] for k in NEW])
t("new-tools-are-box-types", [("box",)] * len(NEW), [bus.vias_of(bus.TYPES[k]) for k in NEW])
t("review-form-ok", None, form("review-submit", pr=3, head=SHA, event="APPROVE", body="ok"))
t("review-form-head-full", True, isinstance(form("review-submit", pr=3, head="abc", event="APPROVE", body="x"), str))
t("review-form-event-known", True, isinstance(form("review-submit", pr=3, head=SHA, event="DISMISS", body="x"), str))
t("review-form-body-required", True, isinstance(form("review-submit", pr=3, head=SHA, event="APPROVE"), str))
t("review-form-body-capped", True, isinstance(form("review-submit", pr=3, head=SHA, event="APPROVE",
                                                   body="x" * (ghwrite.BODY_MAX + 1)), str))
t("review-form-no-commit-id", True, isinstance(form("review-submit", pr=3, head=SHA, event="APPROVE", body="x",
                                                    commit_id=SHA), str))
t("close-form-ok", None, form("pr-close", pr=3, comment="bye"))
t("close-form-no-delete", True, isinstance(form("pr-close", pr=3, delete_branch=True), str))
t("branch-form-ok", None, form("branch-delete", fork="bot-one/app", branch="release/v1"))
t("branch-form-dots", True, isinstance(form("branch-delete", branch="a..b"), str))
t("branch-form-fork-shape", True, isinstance(form("branch-delete", fork="a/b/c", branch="x"), str))
t("notif-form-digits", True, isinstance(form("notification-read", thread="9; rm"), str))
t("notif-form-int-ok", None, form("notification-read", thread=9))
t("notif-form-no-repo", True, isinstance(form("notification-read", thread="9", repo="acme/app"), str))
t("claim-form-new-actions", [None, None, None], [form("issue-claim", number=5, action=a)
                                                   for a in ("aside-on", "aside-off", "hand-back")])

# --- H2a: graphql_pr's $me groups -------------------------------------------------
QME = ("query($owner:String!,$name:String!,$num:Int!,$me:String!){ repository(owner:$owner,name:$name){"
       " pullRequest(number:$num){ headRefOid"
       " reviews(author:$me,last:1,states:[APPROVED,CHANGES_REQUESTED,DISMISSED]){nodes{commit{oid} submittedAt state}}"
       " timelineItems(itemTypes:[REVIEW_REQUESTED_EVENT],last:20){"
       " nodes{... on ReviewRequestedEvent{createdAt requestedReviewer{... on User{login}}}}} } } }")
QSV = ("query($owner:String!,$name:String!,$num:Int!,$me:String!){ repository(owner:$owner,name:$name){"
       " pullRequest(number:$num){"
       " reviews(author:$me,last:20,states:[APPROVED,CHANGES_REQUESTED]){nodes{commit{oid} submittedAt}}"
       " timelineItems(itemTypes:[REVIEW_REQUESTED_EVENT],last:20){"
       " nodes{... on ReviewRequestedEvent{createdAt requestedReviewer{... on User{login}}}}} } } }")


def read(box, gh, **req):
    return ghread.answer(box, {"body": json.dumps(req)}, gh=gh)


t("me-review-query-groups", ["headRefOid", "my_verdicts", "requested_events"],
  [g["g"] for g in ghread.gql_select(QME)])
t("me-submit-verdict-groups", ["my_verdicts_ac", "requested_events"], [g["g"] for g in ghread.gql_select(QSV)])
gh = GH({"api graphql": (0, {"data": {}})})
res = read("r1", gh, op="graphql_pr", repo="acme/app", number=3, query=QME)
t("me-answered", "answer", res[0])
t("me-host-filled", ["--raw-field=me=rev-one"], [a for a in gh.calls[-1][0] if a.startswith("--raw-field=me=")])
t("me-query-rebuilt-with-me", True, gh.calls[-1][0][2].startswith("--raw-field=query=" + ghread.GQL_PREFIX_ME))
t("me-as-the-member", "ghp_REV_ONE_TOKEN", gh.calls[-1][1])
gh = GH({"api graphql": (0, {"data": {}})})
res = read("r1", gh, op="graphql_pr", repo="acme/app", number=3, query=QME, me="someone-else")
t("me-box-sent-refused", ("refuse", True), (res[0], "takes no me" in res[1]))
t("me-box-sent-no-gh", [], gh.calls)
QBAD = QME.replace(",$me:String!", "")
res = read("r1", GH(), op="graphql_pr", repo="acme/app", number=3, query=QBAD)
t("me-group-needs-me-prefix", ("refuse", True), (res[0], "without declaring" in res[1]))
QPLAIN = QME.replace(" reviews(author:$me,last:1,states:[APPROVED,CHANGES_REQUESTED,DISMISSED]){nodes{commit{oid}"
                     " submittedAt state}}", "")
gh = GH({"api graphql": (0, {"data": {}})})
read("r1", gh, op="graphql_pr", repo="acme/app", number=3, query=QPLAIN)
t("me-prefix-without-me-group-plain", (True, []),
  (gh.calls[-1][0][2].startswith("--raw-field=query=" + ghread.GQL_PREFIX + "headRefOid"),
   [a for a in gh.calls[-1][0] if a.startswith("--raw-field=me=")]))
gh = GH({"api graphql": (0, {"data": {}})})
read("r1", gh, op="graphql_pr", repo="acme/app", number=3,
     select=[{"g": "my_verdicts", "n": 101}])
t("me-count-capped", [], gh.calls)
gh = GH({"api --method=GET -- user": (0, {"login": "no-login-bot"}), "api graphql": (0, {"data": {}})})
res = read("n1", gh, op="graphql_pr", repo="acme/app", number=3, query=QSV)
t("me-login-read-as-member", ["--raw-field=me=no-login-bot"],
  [a for a in gh.calls[-1][0] if a.startswith("--raw-field=me=")])
gh = GH({"api --method=GET -- user": (1, "")})
res = read("n1", gh, op="graphql_pr", repo="acme/app", number=3, query=QSV)
t("me-login-unreadable-refused", "refuse", res[0])
t("me-judge-form-ok", None, ghread.check({"body": json.dumps({"op": "graphql_pr", "repo": "acme/app", "number": 3,
                                                             "query": QME})}))

# --- H2b: notifications --------------------------------------------------------------
def thread(i, repo="acme/app"):
    return {"id": str(i), "repository": {"full_name": repo}, "reason": "mention"}


page1 = [thread(1), thread(2, "evil/elsewhere"), thread(3, "ACME/App")] + [thread(100 + i, "x/y") for i in range(47)]
gh = GH({"api --method=GET -- notifications?per_page=50&page=1": (0, page1),
         "api --method=GET -- notifications?per_page=50&page=2": (0, [thread(4)])})
res = read("t1", gh, op="notifications")
t("notif-answered", ("answer", 0), res[:2])
t("notif-own-repos-only", ["1", "3", "4"], [x["id"] for x in json.loads(res[2])])
t("notif-not-cut", b"", res[3])
t("notif-pages-read", 2, len(gh.calls))
t("notif-argv-flagless", True, flagless(gh.calls))
full = [thread(i) for i in range(50)]
gh = GH({"api --method=GET -- notifications": (0, full)})
res = read("t1", gh, op="notifications")
t("notif-page-cap", ghread.NOTIF_PAGES, len(gh.calls))
t("notif-truncated-flag", True, b"truncated" in res[3])
t("notif-truncated-still-answered", (0, 500), (res[1], len(json.loads(res[2]))))
gh = GH({"api --method=GET -- notifications": (0, {"message": "x"})})
t("notif-not-a-list", 1, read("t1", gh, op="notifications")[1])
gh = GH({"api --method=GET -- notifications": (1, "")})
t("notif-gh-failure-said", 1, read("t1", gh, op="notifications")[1])
clock = iter([0, 0, ghread.RUN_TIMEOUT_S + 1])
gh = GH({"api --method=GET -- notifications": (0, full)})
rc, out, err = ghread.notifications("tok", ["acme/app"], gh, clock=lambda: next(clock))
t("notif-one-budget", (1, 1, True), (rc, len(gh.calls), b"within" in err))
res = read("t1", GH(), op="notifications", all=True)
t("notif-takes-no-fields", ("refuse", True), (res[0], "takes no all" in res[1]))

# --- H3a: review-submit ------------------------------------------------------------------
PR = {"state": "open", "user": {"login": "bot-one"}, "head": {"sha": SHA}, "requested_reviewers": [{"login": "rev-one"}],
      "html_url": "https://github.com/acme/app/pull/3"}
REVIEWS = "api --method=GET --paginate -- repos/acme/app/pulls/3/reviews?per_page=100"
EVENTS = "api --method=GET --paginate -- repos/acme/app/issues/3/events?per_page=100"
POSTED = {"html_url": "https://github.com/acme/app/pull/3#pullrequestreview-1"}


def rgh(pr=None, reviews=(), events=(), post=(0, POSTED)):
    return GH({"api --method=GET -- repos/acme/app/pulls/3": (0, pr or PR), REVIEWS: (0, list(reviews)),
               EVENTS: (0, list(events)), "api --method=POST": post})


def review(box="r1", gh=None, roles=("reviewer",), **k):
    body = dict(pr=3, head=SHA, event="APPROVE", body="LGTM\n@/etc/passwd")
    body.update(k)
    return ans(box, "review-submit", gh, roles=roles, **body)


def mine(state, at, sha=SHA, who="rev-one"):
    return {"user": {"login": who}, "state": state, "commit_id": sha, "submitted_at": at}


def asked(at, who="rev-one"):
    return {"event": "review_requested", "requested_reviewer": {"login": who}, "created_at": at}


ghwrite._reviewed.clear()
gh = rgh()
r = review(gh=gh)
t("review-requested-done", ("done", POSTED["html_url"]), (r["outcome"], r.get("url")))
post = gh.argvs(["api", "--method=POST"])[0]
t("review-argv", ["api", "--method=POST", "--raw-field=commit_id=" + SHA, "--raw-field=event=APPROVE",
                  "--raw-field=body=LGTM\n@/etc/passwd", "--", "repos/acme/app/pulls/3/reviews"], post)
t("review-argv-flagless", True, flagless(gh.calls))
t("review-as-the-member", "ghp_REV_ONE_TOKEN", gh.calls[-1][1])
gh = rgh()
r = review(gh=gh)
t("review-one-a-minute", ("refused", True, []), (r["outcome"], "one review a minute" in r.get("reason", ""), gh.calls))
ghwrite._reviewed.clear()
r = review(gh=rgh(post=(1, "")))
t("review-failed-post-said", "failed", r["outcome"])
r = review(gh=rgh())
t("review-failed-post-not-charged", "done", r["outcome"])
ghwrite._reviewed.clear()
gh = rgh()
r = review("b1", gh, roles=("builder",))
t("review-role-refused", ("refused", True, []), (r["outcome"], "only a reviewer" in r.get("reason", ""), gh.calls))
r = review(gh=rgh(pr=dict(PR, user={"login": "Rev-One"})))
t("review-own-pr-refused", ("refused", True), (r["outcome"], "own pull request" in r.get("reason", "")))
gh = rgh(pr=dict(PR, head={"sha": SHA2}))
r = review(gh=gh)
t("review-head-moved", ("refused", True), (r["outcome"], "it moved" in r.get("reason", "")))
t("review-head-moved-no-post", [], gh.argvs(["api", "--method=POST"]))
r = review(gh=rgh(pr=dict(PR, state="closed")))
t("review-closed-refused", "refused", r["outcome"])
gh = rgh(pr=dict(PR, requested_reviewers=[{"login": "someone"}]))
r = review(gh=gh)
t("review-not-requested", ("refused", True), (r["outcome"], "not a requested reviewer" in r.get("reason", "")))
t("review-not-requested-no-post", [], gh.argvs(["api", "--method=POST"]))
r = review(gh=rgh(pr=dict(PR, requested_reviewers=[]), reviews=[mine("COMMENTED", "2026-01-01T00:00:00Z")]))
t("review-a-comment-is-no-prior-review", "refused", r["outcome"])
r = review(gh=rgh(pr=dict(PR, requested_reviewers=[]), reviews=[mine("CHANGES_REQUESTED", "2026-01-01T00:00:00Z", SHA2)]))
t("review-prior-reviewer-ok", "done", r["outcome"])
ghwrite._reviewed.clear()
r = review(gh=rgh(pr=dict(PR, requested_reviewers=[]), reviews=[mine("APPROVED", "2026-01-01T00:00:00Z", SHA2,
                                                                       who="other")]))
t("review-another-s-review-no-standing", "refused", r["outcome"])
# The round rule: a second verdict at this head needs a newer request.
gh = rgh(reviews=[mine("APPROVED", "2026-01-02T00:00:00Z")], events=[asked("2026-01-01T00:00:00Z")])
r = review(gh=gh)
t("review-double-refused", ("refused", True), (r["outcome"], "round is covered" in r.get("reason", "")))
t("review-double-no-post", [], gh.argvs(["api", "--method=POST"]))
r = review(gh=rgh(reviews=[mine("APPROVED", "2026-01-02T00:00:00Z")],
                  events=[asked("2026-01-03T00:00:00Z", who="other")]))
t("review-another-s-request-no-round", "refused", r["outcome"])
r = review(gh=rgh(reviews=[mine("APPROVED", "2026-01-02T00:00:00Z")], events=[asked("2026-01-03T00:00:00Z")]))
t("review-new-round-ok", "done", r["outcome"])
ghwrite._reviewed.clear()
r = review(gh=rgh(reviews=[mine("APPROVED", "2026-01-02T00:00:00Z")]), event="COMMENT")
t("review-comment-no-round-rule", "done", r["outcome"])
ghwrite._reviewed.clear()
r = review(gh=rgh(reviews=[mine("APPROVED", "2026-01-02T00:00:00Z", SHA2)]))
t("review-verdict-at-another-head-no-round", "done", r["outcome"])
ghwrite._reviewed.clear()
r = review(repo="other/app", gh=rgh())
t("review-other-repo-refused", ("refused", True), (r["outcome"], "not one of this member's" in r.get("reason", "")))

# --- H3b: pr-close --------------------------------------------------------------------
OWN = {"user": {"login": "bot-one"}, "state": "open", "html_url": "https://github.com/acme/app/pull/7"}
gh = GH({"api --method=GET -- repos/acme/app/pulls/7": (0, OWN), "api --method=POST": (0, {}),
         "api --method=PATCH": (0, {})})
r = ans("t1", "pr-close", gh, roles=("triage",), pr=7, comment="--x @/etc/passwd")
t("close-other-s-pr-refused", "refused", r["outcome"])
gh = GH({"api --method=GET -- repos/acme/app/pulls/7": (0, OWN), "api --method=POST": (0, {}),
         "api --method=PATCH": (0, {})})
r = ans("b1", "pr-close", gh, pr=7, comment="--x @/etc/passwd")
t("close-own-done", ("done", 7), (r["outcome"], r.get("number")))
t("close-comment-then-close", [
    ["api", "--method=POST", "--raw-field=body=--x @/etc/passwd", "--", "repos/acme/app/issues/7/comments"],
    ["api", "--method=PATCH", "--raw-field=state=closed", "--", "repos/acme/app/pulls/7"]], [a for a, _ in gh.calls[1:]])
t("close-argv-flagless", True, flagless(gh.calls))
gh = GH({"api --method=GET -- repos/acme/app/pulls/7": (0, OWN), "api --method=PATCH": (0, {})})
ans("b1", "pr-close", gh, pr=7)
t("close-no-comment-no-post", [], gh.argvs(["api", "--method=POST"]))
gh = GH({"api --method=GET -- repos/acme/app/pulls/7": (0, dict(OWN, state="closed"))})
t("close-closed-refused", ("refused", 1), (ans("b1", "pr-close", gh, pr=7)["outcome"], len(gh.calls)))
gh = GH({"api --method=GET -- repos/acme/app/pulls/7": (0, dict(OWN, user={"login": "eve"}))})
t("close-another-s-refused", "refused", ans("b1", "pr-close", gh, pr=7)["outcome"])

# --- H3c: branch-delete ------------------------------------------------------------------
FORK = {"fork": True, "owner": {"login": "bot-one"}, "full_name": "bot-one/app", "default_branch": "main",
        "parent": {"full_name": "acme/app"}}
PULLS = "api --method=GET --paginate -- repos/acme/app/pulls?state=all&head=bot-one%3Arel%2Fv1&per_page=100"


def bpr(n, state="closed", merged=None, who="bot-one", ref="rel/v1", repo="bot-one/app"):
    return {"number": n, "state": state, "merged_at": merged, "user": {"login": who},
            "head": {"ref": ref, "repo": {"full_name": repo}}}


def bgh(prs, delete=(0, "")):
    hostpush._forks.clear()
    return GH({"api --method=GET -- repos/bot-one/app": (0, FORK), PULLS: (0, prs), "api --method=DELETE": delete})


def bdel(gh, box="b1", **k):
    body = {"fork": "bot-one/app", "branch": "rel/v1"}
    body.update(k)
    return ans(box, "branch-delete", gh, **body)


ghwrite._branch_dels.clear()
gh = bgh([bpr(4), bpr(9)])
r = bdel(gh)
t("branch-del-done", ("done", 9), (r["outcome"], r.get("number")))
t("branch-del-argv", [["api", "--method=DELETE", "--", "repos/bot-one/app/git/refs/heads/rel/v1"]],
  gh.argvs(["api", "--method=DELETE"]))
t("branch-del-argv-flagless", True, flagless(gh.calls))
gh = bgh([bpr(9, state="open")])
r = bdel(gh)
t("branch-del-open-refused", ("refused", True, []), (r["outcome"], "open pull request" in r.get("reason", ""),
                                                     gh.argvs(["api", "--method=DELETE"])))
r = bdel(bgh([bpr(9, merged="2026-01-01T00:00:00Z")]))
t("branch-del-merged-refused", "refused", r["outcome"])
r = bdel(bgh([bpr(9, who="eve")]))
t("branch-del-another-s-pr-refused", "refused", r["outcome"])
r = bdel(bgh([bpr(4, who="eve"), bpr(9)]))
t("branch-del-newest-decides", "done", r["outcome"])
r = bdel(bgh([bpr(9), bpr(11, who="eve")]))
t("branch-del-newest-another-s-refused", "refused", r["outcome"])
r = bdel(bgh([]))
t("branch-del-no-pr-refused", "refused", r["outcome"])
r = bdel(bgh([bpr(9, repo="eve/app")]))
t("branch-del-pr-from-another-fork-refused", "refused", r["outcome"])
gh = bgh([bpr(9)])
r = bdel(gh, fork="eve/app")
t("branch-del-other-fork-refused", ("refused", True, []), (r["outcome"], "is not bot-one's fork" in r.get("reason", ""),
                                                           gh.argvs(["api", "--method=DELETE"])))
r = bdel(bgh([bpr(9, ref="main")]), branch="main")
t("branch-del-default-refused", ("refused", True), (r["outcome"], "default branch" in r.get("reason", "")))
r = bdel(bgh([bpr(9)], delete=(1, "gh: Reference does not exist (HTTP 422)")))
t("branch-del-gone-is-done", "done", r["outcome"])
r = bdel(bgh([bpr(9)], delete=(1, "gh: Not Found (HTTP 404)")))
t("branch-del-404-is-done", "done", r["outcome"])
r = bdel(bgh([bpr(9)], delete=(1, "gh: Server Error (HTTP 500)")))
t("branch-del-other-failure-said", "failed", r["outcome"])
ghwrite._branch_dels.clear()
for _ in range(ghwrite.BRANCH_DEL_MAX):
    bdel(bgh([bpr(9)]))
gh = bgh([bpr(9)])
r = bdel(gh)
t("branch-del-ten-an-hour", ("refused", True, []), (r["outcome"], "this hour" in r.get("reason", ""),
                                                    gh.argvs(["api", "--method=DELETE"])))
ghwrite._branch_dels.clear()

# --- H3d: label-rm `attention` -----------------------------------------------------
ISS = {"state": "open", "labels": [{"name": "attention"}, {"name": "bug"}], "assignees": [{"login": "rev-one"}],
       "user": {"login": "someone"}, "html_url": "u"}
gh = GH({"api --method=GET -- repos/acme/app/issues/4": (0, ISS), "api --method=DELETE": (0, "")})
r = ans("r1", "label-rm", gh, roles=("reviewer",), number=4, labels=["attention"])
t("att-assignee-done", "done", r["outcome"])
t("att-argv", [["api", "--method=DELETE", "--", "repos/acme/app/issues/4/labels/attention"]],
  gh.argvs(["api", "--method=DELETE"]))
gh = GH({"api --method=GET -- repos/acme/app/issues/4": (0, ISS), "api --method=DELETE": (0, "")})
r = ans("b1", "label-rm", gh, number=4, labels=["attention"])
t("att-not-assigned-refused", ("refused", True, []), (r["outcome"], "not assigned to bot-one" in r.get("reason", ""),
                                                      gh.argvs(["api", "--method=DELETE"])))
gh = GH({"api --method=GET -- repos/acme/app/issues/4": (0, ISS), "api --method=DELETE": (0, "")})
r = ans("r1", "label-rm", gh, roles=("reviewer",), number=4, labels=["attention", "bug"])
t("att-with-another-issue-label-refused", ("refused", []), (r["outcome"], gh.argvs(["api", "--method=DELETE"])))
# Even a label the member could take off its OWN pull request (`rerun`): on an
# issue, every label but `attention` stays issue-claim's.
MYISS = dict(ISS, labels=[{"name": "attention"}, {"name": "rerun"}], user={"login": "rev-one"})
gh = GH({"api --method=GET -- repos/acme/app/issues/4": (0, MYISS), "api --method=DELETE": (0, "")})
r = ans("r1", "label-rm", gh, roles=("reviewer",), number=4, labels=["attention", "rerun"])
t("att-with-an-own-label-on-an-issue-refused", ("refused", True, []),
  (r["outcome"], "issue-claim's" in r.get("reason", ""), gh.argvs(["api", "--method=DELETE"])))
gh = GH({"api --method=GET -- repos/acme/app/issues/4": (0, ISS), "api --method=POST": (0, [])})
r = ans("r1", "label-add", gh, roles=("reviewer",), number=4, labels=["attention"])
t("att-never-added", ("refused", []), (r["outcome"], gh.argvs(["api", "--method=POST"])))
gh = GH({"api --method=GET -- repos/acme/app/issues/4": (0, dict(ISS, pull_request={})), "api --method=DELETE": (0, "")})
t("att-on-an-assigned-pr", "done", ans("r1", "label-rm", gh, roles=("reviewer",), number=4,
                                       labels=["attention"])["outcome"])
gh = GH({"api --method=GET -- repos/acme/app/issues/4": (0, dict(ISS, labels=[])), "api --method=DELETE": (0, "")})
r = ans("r1", "label-rm", gh, roles=("reviewer",), number=4, labels=["attention"])
t("att-already-off-no-write", ("done", []), (r["outcome"], gh.argvs(["api", "--method=DELETE"])))

# --- H3f: notification-read -----------------------------------------------------------
gh = GH({"api --method=GET -- notifications/threads/9": (0, {"repository": {"full_name": "Acme/App"}}),
         "api --method=PATCH": (0, "")})
r = ans("t1", "notification-read", gh, roles=("triage",), thread="9")
t("notif-read-done", "done", r["outcome"])
t("notif-read-argv", [["api", "--method=PATCH", "--", "notifications/threads/9"]], gh.argvs(["api", "--method=PATCH"]))
t("notif-read-as-the-member", "ghp_TRI_ONE_TOKEN", gh.calls[-1][1])
gh = GH({"api --method=GET -- notifications/threads/9": (0, {"repository": {"full_name": "evil/elsewhere"}}),
         "api --method=PATCH": (0, "")})
r = ans("t1", "notification-read", gh, roles=("triage",), thread="9")
t("notif-read-foreign-refused", ("refused", []), (r["outcome"], gh.argvs(["api", "--method=PATCH"])))
gh = GH({"api --method=GET -- notifications/threads/9": (1, "")})
t("notif-read-unreadable", ("failed", []), (ans("t1", "notification-read", gh, roles=("triage",),
                                                 thread="9")["outcome"], gh.argvs(["api", "--method=PATCH"])))

# --- H3g: the operator's task orders, against the host's own record (S8) ----------
CL = {"state": "open", "labels": [{"name": "claimed"}], "assignees": [{"login": "bot-one"}], "html_url": "u"}
I5 = "api --method=GET -- repos/acme/app/issues/5"


def cgh(issue=None, events=()):
    return GH({I5: (0, issue or CL), "issue edit": (0, ""),
               "api --method=GET --paginate -- repos/acme/app/issues/5/events?per_page=100": (0, list(events))})


def order(action, gh, box="b1", roles=("builder",), **k):
    return ans(box, "issue-claim", gh, roles=roles, number=5, action=action, **k)


edits = lambda gh: [a for a, _ in gh.calls if a[:2] == ["issue", "edit"]]  # noqa: E731
records("b1")
gh = cgh()
r = order("aside-on", gh)
t("aside-no-order-refused", ("refused", True, []), (r["outcome"], "no order" in r.get("reason", ""), gh.calls))
records("b1", order="park acme/app#5 2026-01-01T00:00:00Z op 0\n")
gh = cgh()
t("aside-on-park-order", "done", order("aside-on", gh)["outcome"])
t("aside-on-argv", [["issue", "edit", "--repo=acme/app", "--add-label=set-aside", "--", "5"]], edits(gh))
records("b1", order="park ACME/app#5 2026-01-01T00:00:00Z op 0\n")
t("aside-on-repo-case", "done", order("aside-on", cgh())["outcome"])
records("b1", order="park acme/app#55 2026-01-01T00:00:00Z op 0\n")
t("aside-on-other-issue-refused", "refused", order("aside-on", cgh())["outcome"])
records("b1", parked="acme/app#5 2026-01-01T00:00:00Z op pr=9\n")
t("aside-on-parked", "done", order("aside-on", cgh())["outcome"])
records("b1", order="park acme/app#5 2026-01-01T00:00:00Z op 0\n")
gh = cgh(dict(CL, labels=[{"name": "claimed"}, {"name": "set-aside"}]))
t("aside-on-already-no-write", ("done", []), (order("aside-on", gh)["outcome"], edits(gh)))
gh = cgh(dict(CL, assignees=[{"login": "eve"}]))
t("aside-on-not-mine-refused", ("refused", []), (order("aside-on", gh)["outcome"], edits(gh)))
gh = cgh(dict(CL, labels=[]))
t("aside-on-not-claimed-refused", "refused", order("aside-on", gh)["outcome"])
records("r1", order="park acme/app#5 2026-01-01T00:00:00Z op 0\n")
t("issue-claim-role-refused", "refused", order("aside-on", cgh(), box="r1", roles=("reviewer",))["outcome"])
records("r1")
# Another box's record names nothing for this one.
records("b1")
with open(os.path.join(TASKS, "b2.order"), "w") as f:
    f.write("park acme/app#5 2026-01-01T00:00:00Z op 0\n")
t("aside-another-box-s-order-refused", "refused", order("aside-on", cgh())["outcome"])
ASIDE = dict(CL, labels=[{"name": "claimed"}, {"name": "set-aside"}])
records("b1", unboard="acme/app#5 1700000000 op 0\n")
gh = cgh(ASIDE)
t("aside-off-unboard-ok", "done", order("aside-off", gh)["outcome"])
t("aside-off-argv", [["issue", "edit", "--repo=acme/app", "--remove-label=set-aside", "--", "5"]], edits(gh))
records("b1", order="cancel acme/app#5 2026-01-01T00:00:00Z op 0\n")
t("aside-off-cancel-ok", "done", order("aside-off", cgh(ASIDE))["outcome"])
# cmd_park supersedes an unpark owed: the unboard record goes, the park's order stands.
records("b1", order="park acme/app#5 2026-01-01T00:00:00Z op 0\n", parked="acme/app#5 x op\n")
gh = cgh(ASIDE)
t("aside-unboard-superseded", ("refused", []), (order("aside-off", gh)["outcome"], edits(gh)))
records("b1", parked="acme/app#5 x op\n")
t("aside-off-parked-alone-refused", "refused", order("aside-off", cgh(ASIDE))["outcome"])
# hand-back: the cancel's three writes, in order, each skipped when so.
records("b1", order="cancel acme/app#5 2026-01-01T00:00:00Z op 0\n")
gh = cgh()
t("handback-done", "done", order("hand-back", gh, assignee="bot-one")["outcome"])
t("handback-order", [["issue", "edit", "--repo=acme/app", "--remove-label=claimed", "--", "5"],
                     ["issue", "edit", "--repo=acme/app", "--remove-assignee=bot-one", "--", "5"],
                     ["issue", "edit", "--repo=acme/app", "--add-label=ready", "--", "5"]], edits(gh))
gh = cgh(dict(CL, labels=[]))
order("hand-back", gh)
t("handback-retry-claimed-off", ["--remove-assignee=bot-one", "--add-label=ready"], [e[3] for e in edits(gh)])
records("b1", order="park acme/app#5 2026-01-01T00:00:00Z op 0\n")
gh = cgh()
t("handback-no-order-refused", ("refused", []), (order("hand-back", gh)["outcome"], edits(gh)))
records("b1", order="cancel acme/app#5 2026-01-01T00:00:00Z op 0\n")
gh = cgh(dict(CL, assignees=[{"login": "bot-one"}, {"login": "eve"}]))
t("handback-other-assignee-refused", ("refused", []), (order("hand-back", gh)["outcome"], edits(gh)))
gh = cgh(ASIDE)
r = order("hand-back", gh)
t("handback-set-aside-first", ("refused", True, []), (r["outcome"], "aside-off" in r.get("reason", ""), edits(gh)))
gh = cgh(dict(CL, state="closed"))
t("handback-closed-refused", "refused", order("hand-back", gh)["outcome"])
t("handback-for-another-refused", "refused", order("hand-back", cgh(), assignee="eve")["outcome"])
UNASSIGNED = dict(CL, labels=[], assignees=[])
own = [{"event": "unlabeled", "label": {"name": "claimed"}, "actor": {"login": "bot-one"}},
       {"event": "unassigned", "assignee": {"login": "bot-one"}, "actor": {"login": "bot-one"}}]
gh = cgh(UNASSIGNED, own)
t("handback-retry-after-unassign", ("done", [["issue", "edit", "--repo=acme/app", "--add-label=ready", "--", "5"]]),
  (order("hand-back", gh)["outcome"], edits(gh)))
gh = cgh(UNASSIGNED, own[:1] + [{"event": "unassigned", "assignee": {"login": "bot-one"}, "actor": {"login": "human"}}])
t("handback-unassigned-by-another-refused", ("refused", []), (order("hand-back", gh)["outcome"], edits(gh)))
gh = cgh(UNASSIGNED, own + [{"event": "labeled", "label": {"name": "claimed"}, "actor": {"login": "human"}},
                            {"event": "unlabeled", "label": {"name": "claimed"}, "actor": {"login": "human"}}])
t("handback-touched-since-refused", ("refused", []), (order("hand-back", gh)["outcome"], edits(gh)))
gh = cgh(dict(UNASSIGNED, labels=[{"name": "ready"}]))
t("handback-already-done-no-write", ("done", []), (order("hand-back", gh)["outcome"], edits(gh)))
gh = cgh(dict(UNASSIGNED, labels=[{"name": "claimed"}]))
t("handback-claimed-unassigned-refused", ("refused", []), (order("hand-back", gh)["outcome"], edits(gh)))
records("b1")
# A record line past the host's read cap, or a box name that is not one,
# names nothing.
with open(os.path.join(CONF, "store", "x.order"), "w") as f:
    f.write("cancel acme/app#5 2026-01-01T00:00:00Z op 0\n")
t("task-record-box-name-checked", False, ghwrite.task_names(CONF, "../x", "hand-back", "acme/app#5"))
os.remove(os.path.join(CONF, "store", "x.order"))
records("b1", order=" " * ghwrite.TASK_RECORD_MAX + "\ncancel acme/app#5 2026-01-01T00:00:00Z op 0\n")
t("task-record-read-capped", False, ghwrite.task_names(CONF, "b1", "hand-back", "acme/app#5"))
# A cancel's order is no park: it never sets aside.
records("b1", order="cancel acme/app#5 2026-01-01T00:00:00Z op 0\n")
gh = cgh()
t("aside-on-cancel-order-refused", ("refused", []), (order("aside-on", gh)["outcome"], edits(gh)))
# Unassigned, its own unassign the last, but `claimed` still on: not a retry.
gh = cgh(dict(UNASSIGNED, labels=[{"name": "claimed"}]), own)
t("handback-claimed-after-own-unassign-refused", ("refused", []), (order("hand-back", gh)["outcome"], edits(gh)))
# Assigned to another since, and that one unassigned again: not the member's
# hand-back to finish.
gh = cgh(UNASSIGNED, own + [{"event": "assigned", "assignee": {"login": "eve"}, "actor": {"login": "human"}},
                            {"event": "unassigned", "assignee": {"login": "eve"}, "actor": {"login": "human"}}])
t("handback-reassigned-since-refused", ("refused", []), (order("hand-back", gh)["outcome"], edits(gh)))
records("b1")
# build itself refuses `$me` without a login the host knows (answer reads it
# first; this is build's own check).
try:
    ghread.build({"op": "graphql_pr", "repo": "acme/app", "number": 3, "query": QME}, ["acme/app"], login="")
    r = "built"
except ghread.Refused as e:
    r = str(e)
t("me-build-needs-a-login", True, "does not know this member's login" in r)
# A count in the query text is 1 to 100, as the select form's is.
gh = GH({"api graphql": (0, {"data": {}})})
res = read("r1", gh, op="graphql_pr", repo="acme/app", number=3, query=QME.replace("last:1,", "last:101,"))
t("me-query-count-capped", ("refuse", []), (res[0], gh.calls))
t("every-argv-flagless", True, flagless([c for c in gh.calls]))

shutil.rmtree(TMP, ignore_errors=True)
print("hostops: passed %d, failed %d" % (passed, len(failures)))
sys.exit(1 if failures else 0)
