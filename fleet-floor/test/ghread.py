#!/usr/bin/env python3
"""The bus type `gh-read` (#1024 PR 1), offline: gh is a stub that records
how it was run, and the box's door is a command that runs the REAL
shared/bin/crew-gh.sh --deliver into a scratch duty dir.

Covered: the registry (a box type, every member role, a body); the switch
(off refuses everything); the allow-list (each read form, and the writes,
waits, browsers, other hosts, host files and graphql mutations it refuses);
the scope (a repository named by -R, a URL, an api path or graphql that is not
the member's — or the member's own fork — is refused; the checkout's
repository or the only one is filled in; {owner}/{repo}; a pull request read
off the branch); the credential (the member's own pool entry from the
roster's creds=, never the App, never the box's word; refused by name when
there is none); how gh runs (its argv, the token in its environment only, an
empty working directory and config, no host login); the answer written whole
into the box, refusals included; the hook (off the stream's thread, other
types ignored).
"""

import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile

TMP = tempfile.mkdtemp(prefix="crew-ghread-test.")
CONF = os.path.join(TMP, "config")
os.environ["CREW_CONFIG_DIR"] = CONF
os.environ["CREW_FLEETS_DIR"] = os.path.join(TMP, "no-fleets")
os.environ["CREW_ETC_DIR"] = os.path.join(TMP, "etc")
os.environ["CREW_FLOOR_STORE"] = os.path.join(TMP, "fleet.sqlite")
os.environ.pop("CREW_CREDENTIALS_DIR", None)
os.environ["GH_TOKEN"] = "ghp_AMBIENT_HOST"
os.environ["GITHUB_TOKEN"] = "ghp_AMBIENT_HOST2"
os.makedirs(CONF)
with open(os.path.join(CONF, "fleet.roster"), "w") as f:
    f.write("b1 claude builder creds=gh:bot-one,agent:c1\n"
            "b2 claude builder\n"
            "b3 claude builder creds=gh:empty\n")
with open(os.path.join(CONF, "fleet.conf"), "w") as f:
    f.write("HOST_MIRROR=1\n")
with open(os.path.join(CONF, "repos.txt"), "w") as f:
    f.write("# work\nacme/app\n")
for name, secret, login in (("bot-one", "ghp_MEMBER_ONE\n", "bot-one"), ("empty", "", "x")):
    d = os.path.join(CONF, "credentials", "entries", "gh--%s" % name)
    os.makedirs(d)
    with open(os.path.join(d, "secret"), "w") as f:
        f.write(secret)
    with open(os.path.join(d, "meta"), "w") as f:
        f.write("svc=gh\nkind=token\nagent=\nlogin=%s\n" % login)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "server"))
from floor import bus, ghread  # noqa: E402

failures = []
passed = 0


def t(name, want, got):
    global passed
    if want == got:
        passed += 1
        print("ok   ghread: " + name)
    else:
        failures.append(name)
        print("FAIL ghread: %s  — expected [%r] got [%r]" % (name, want, got))


def refused(fn, *a, **k):
    try:
        fn(*a, **k)
    except ghread.Refused as e:
        return "refused: " + str(e)
    return "accepted"


def is_refused(fn, *a, **k):
    return refused(fn, *a, **k).startswith("refused")


REPOS = ["acme/app"]

# A stub gh: records its argv, cwd, and the environment variables that matter.
GH = os.path.join(TMP, "gh")
GHLOG = os.path.join(TMP, "gh.log")
with open(GH, "w") as f:
    f.write("""#!/usr/bin/env python3
import json, os, sys
keys = ("GH_TOKEN", "GITHUB_TOKEN", "GH_HOST", "GH_CONFIG_DIR", "HOME", "GH_PROMPT_DISABLED")
rec = {"argv": sys.argv[1:], "cwd": os.getcwd(), "cwd_entries": sorted(os.listdir(os.getcwd())),
       "env": {k: os.environ.get(k) for k in keys}}
with open(%r, "a") as f:
    f.write(json.dumps(rec) + "\\n")
ctl = %r
if os.path.exists(ctl + ".big"):
    sys.stdout.write("x" * int(open(ctl + ".big").read()))
    sys.exit(0)
sys.stdout.write('{"number": 12, "headRefOid": "abc"}\\n')
sys.stderr.write("a warning\\n")
sys.exit(int(open(ctl + ".rc").read()) if os.path.exists(ctl + ".rc") else 0)
""" % (GHLOG, os.path.join(TMP, "gh")))
os.chmod(GH, os.stat(GH).st_mode | stat.S_IEXEC)
os.environ["CREW_GHREAD_GH"] = GH


def last_gh():
    with open(GHLOG) as f:
        return json.loads(f.read().splitlines()[-1])


try:
    # --- the registry ---------------------------------------------------------
    ghread.register()
    spec = bus.TYPES[ghread.TYPE]
    t("registry-box-type", "box", spec["via"])
    t("registry-builder-may-send", True, "builder" in spec["roles"])
    t("registry-forensics-may-send", True, "forensics" in spec["roles"])
    t("registry-body-required", ("body",), spec["required"])
    body = json.dumps(["pr", "view", "1"])
    t("bus-accepts-from-builder", "accepted",
      bus.judge(json.dumps({"type": "gh-read", "body": body}).encode(), ["builder"])[1])
    t("bus-refuses-from-service-stream", "rejected",
      bus.judge(json.dumps({"type": "gh-read", "body": body}).encode(), ["builder"], via="service")[1])

    # --- the allow-list -------------------------------------------------------
    reads = [
        ["issue", "view", "3", "--json", "labels"], ["issue", "list", "--label", "ready"],
        ["pr", "view", "12", "--json", "headRefOid"], ["pr", "list", "--author", "@me"],
        ["pr", "diff", "12"], ["pr", "checks", "12"], ["run", "view", "9", "--log-failed"],
        ["run", "list", "--limit", "5"], ["repo", "view"], ["release", "list"], ["release", "view", "1.0"],
        ["label", "list"], ["workflow", "list"], ["workflow", "view", "ci.yml"],
        ["search", "prs", "--repo", "acme/app", "fix"],
        ["api", "repos/acme/app/issues/3/comments", "--paginate"],
        ["api", "/repos/acme/app/pulls?state=open&per_page=100"],
        ["api", "-X", "GET", "repos/acme/app/issues", "-f", "labels=ready"],
        ["api", "--method=get", "repos/acme/app/issues"],
        ["api", "user", "--jq", ".login"],
        ["api", "graphql", "-f", "query=query($owner:String!){ repository(owner:$owner,name:\"app\"){id} }",
         "-F", "owner=acme"],
        ["api", "graphql", "-f", "query={ viewer { login } }"],
    ]
    for argv in reads:
        t("allow-" + "-".join(argv[:2]).replace("/", "_")[:40], "accepted", refused(ghread.check, argv))
    writes = [
        (["pr", "create", "--title", "x"], "pr-create"), (["pr", "comment", "1", "-b", "x"], "pr-comment"),
        (["pr", "merge", "1"], "pr-merge"), (["pr", "ready", "1"], "pr-ready"),
        (["issue", "edit", "1", "--add-label", "x"], "issue-edit"), (["issue", "comment", "1"], "issue-comment"),
        (["run", "rerun", "9"], "run-rerun"), (["run", "watch", "9"], "run-watch"),
        (["auth", "status"], "auth"), (["repo", "clone", "acme/app"], "repo-clone"),
        (["release", "download", "1.0"], "release-download"),
        (["pr", "checks", "12", "--watch"], "watch-flag"), (["pr", "view", "12", "--web"], "web-flag"),
        (["search", "prs", "fix"], "search-unscoped"),
        (["api", "-X", "POST", "repos/acme/app/issues/1/comments", "-f", "body=x"], "api-post"),
        (["api", "repos/acme/app/issues/1/comments", "-f", "body=x"], "api-implicit-post"),
        (["api", "-XDELETE", "repos/acme/app/issues/1/labels/x"], "api-delete-glued"),
        (["api", "--method", "PATCH", "repos/acme/app/pulls/1"], "api-patch"),
        (["api", "repos/acme/app/pulls/1", "--input", "body.json"], "api-input"),
        (["api", "graphql", "-f", "query=mutation { addComment(input:{}) { clientMutationId } }"], "gql-mutation"),
        (["api", "graphql", "-f", "query=  subscription { x }"], "gql-subscription"),
        (["api", "graphql", "-F", "query=@/etc/passwd"], "gql-host-file"),
        (["api", "-X", "GET", "repos/acme/app/issues", "-F", "q=@/etc/shadow"], "field-host-file"),
        (["api", "https://evil.example/x"], "api-url"),
        (["api", "--hostname", "evil.example", "user"], "api-hostname"),
        (["api", "repos/acme/app", "-H", "Authorization: token x"], "api-auth-header"),
        (["pr", "view", "https://evil.example/acme/app/pull/1"], "foreign-url"),
    ]
    for argv, name in writes:
        t("refuse-" + name, True, is_refused(ghread.check, argv))

    # --- the scope --------------------------------------------------------------
    sc = lambda argv, **k: ghread.scope(argv, REPOS, "bot-one", **k)  # noqa: E731
    t("scope-fills-R", ["pr", "list", "-R", "acme/app", "--author", "@me"], sc(["pr", "list", "--author", "@me"]))
    t("scope-keeps-own-R", ["issue", "view", "3", "-R", "acme/app"], sc(["issue", "view", "3", "-R", "acme/app"]))
    t("scope-refuses-other-R", True, is_refused(sc, ["issue", "view", "3", "-R", "other/secret"]))
    t("scope-refuses-other-repo-eq", True, is_refused(sc, ["issue", "list", "--repo=other/secret"]))
    t("scope-refuses-other-R-glued", True, is_refused(sc, ["issue", "list", "-Rother/secret"]))
    t("scope-refuses-other-url", True, is_refused(sc, ["pr", "view", "https://github.com/other/secret/pull/1"]))
    t("scope-own-url", "accepted", refused(sc, ["pr", "view", "https://github.com/acme/app/pull/1"]))
    t("scope-repo-view-filled", ["repo", "view", "acme/app", "--json", "name"], sc(["repo", "view", "--json", "name"]))
    t("scope-repo-view-other", True, is_refused(sc, ["repo", "view", "other/secret"]))
    t("scope-api-own", "accepted", refused(sc, ["api", "repos/acme/app/issues/3"]))
    t("scope-api-own-case", "accepted", refused(sc, ["api", "repos/ACME/App/issues/3"]))
    t("scope-api-fork", "accepted", refused(sc, ["api", "repos/bot-one/app/git/matching-refs/heads/build/3-"]))
    t("scope-api-other-fork", True, is_refused(sc, ["api", "repos/someone/app"]))
    t("scope-api-other", True, is_refused(sc, ["api", "repos/other/secret/contents/x"]))
    t("scope-api-user", "accepted", refused(sc, ["api", "user"]))
    t("scope-api-assigned-issues", "accepted", refused(sc, ["api", "/issues?filter=assigned&state=open"]))
    t("scope-api-orgs-refused", True, is_refused(sc, ["api", "orgs/acme/members"]))
    t("scope-api-search-refused", True, is_refused(sc, ["api", "search/issues?q=x"]))
    t("scope-api-placeholders", ["api", "repos/acme/app/pulls"], sc(["api", "repos/{owner}/{repo}/pulls"], cwd_repo="acme/app"))
    t("scope-gql-vars-own", "accepted", refused(sc, ["api", "graphql", "-f", "query=query{x}", "-F", "owner=acme", "-F", "name=app"]))
    t("scope-gql-vars-other", True, is_refused(sc, ["api", "graphql", "-f", "query=query{x}", "-F", "owner=other", "-F", "name=secret"]))
    t("scope-gql-literal-other", True, is_refused(sc, ["api", "graphql", "-f", 'query=query{ repository(owner:"other", name:"secret"){id} }']))
    t("scope-gql-literal-own", "accepted", refused(sc, ["api", "graphql", "-f", 'query=query{ repository(owner:"acme", name:"app"){id} }']))
    t("scope-gql-search-refused", True, is_refused(sc, ["api", "graphql", "-f", 'query=query{ search(query:"x", type:ISSUE, first:1){issueCount} }']))
    t("scope-pr-by-branch", ["pr", "view", "bot-one:feat/12-x", "-R", "acme/app", "--json", "number"],
      sc(["pr", "view", "--json", "number"], branch="bot-one:feat/12-x"))
    t("scope-pr-numbered-no-branch", ["pr", "checks", "-R", "acme/app", "12"], sc(["pr", "checks", "12"], branch="bot-one:x"))
    t("scope-pr-no-branch-refused", True, is_refused(sc, ["pr", "view"]))
    t("scope-pr-bad-branch-refused", True, is_refused(sc, ["pr", "view"], branch="a b;c"))
    t("scope-several-repos-needs-R", True, is_refused(ghread.scope, ["pr", "list"], ["acme/app", "acme/web"], "bot-one"))
    t("scope-several-repos-cwd", ["pr", "list", "-R", "acme/web"],
      ghread.scope(["pr", "list"], ["acme/app", "acme/web"], "bot-one", cwd_repo="acme/web"))
    t("scope-cwd-not-mine-ignored", True,
      is_refused(ghread.scope, ["pr", "list"], ["acme/app", "acme/web"], "bot-one", cwd_repo="other/secret"))

    # The member's repositories: FLEET_REPO, else its own selection within repos.txt.
    os.makedirs(os.path.join(CONF, "repos.d"))
    with open(os.path.join(CONF, "repos.d", "b1.txt"), "w") as f:
        f.write("acme/app\nother/secret\n")
    t("member-repos-selection-within-fleet", ["acme/app"], ghread.member_repos("b1"))
    with open(os.path.join(CONF, "fleet.conf"), "a") as f:
        f.write("FLEET_REPO=acme/one\n")
    t("member-repos-fleet-repo", ["acme/one"], ghread.member_repos("b1"))
    with open(os.path.join(CONF, "fleet.conf"), "w") as f:
        f.write("HOST_MIRROR=1\n")
    shutil.rmtree(os.path.join(CONF, "repos.d"))

    # --- the credential ---------------------------------------------------------
    t("credential-member-pool-entry", ("ghp_MEMBER_ONE", "bot-one"), ghread.credential_of("b1"))
    t("credential-none-refused-by-name", True,
      "crew creds assign b2" in refused(ghread.credential_of, "b2"))
    t("credential-empty-refused", True, is_refused(ghread.credential_of, "b3"))
    t("credential-off-roster-refused", True, is_refused(ghread.credential_of, "nobody"))

    # --- how gh runs, and the answer back into the box --------------------------
    duty = os.path.join(TMP, "duty-b1")
    os.makedirs(os.path.join(duty, "bin"))
    os.symlink(os.path.join(ROOT, "shared", "bin", "crew-gh.sh"), os.path.join(duty, "bin", "crew-gh.sh"))
    door = lambda box, mid: ["env", "DUTY_DIR=" + duty, "bash", "-c", ghread.DELIVER_SCRIPT, mid]  # noqa: E731

    def landed(mid):
        d = os.path.join(duty, "ghread", mid)
        if not os.path.isdir(d):
            return None
        return tuple(open(os.path.join(d, n), "rb").read() for n in ("out", "err", "rc"))

    msg = {"type": "gh-read", "body": json.dumps(["pr", "view", "--json", "headRefOid"]),
           "cwd_repo": "acme/app", "branch": "bot-one:feat/12-x", "sender": "b2"}
    t("handle-delivered", True, ghread.handle("b1", "m1", msg, command=door))
    rec = last_gh()
    t("gh-argv-scoped", ["pr", "view", "bot-one:feat/12-x", "-R", "acme/app", "--json", "headRefOid"], rec["argv"])
    t("gh-member-token", "ghp_MEMBER_ONE", rec["env"]["GH_TOKEN"])
    t("gh-no-ambient-github-token", None, rec["env"]["GITHUB_TOKEN"])
    t("gh-host-pinned", "github.com", rec["env"]["GH_HOST"])
    t("gh-empty-cwd", [], [e for e in rec["cwd_entries"] if e != "config"])
    t("gh-own-config-dir", True, rec["env"]["GH_CONFIG_DIR"].startswith(rec["cwd"]))
    t("gh-no-prompt", "1", rec["env"]["GH_PROMPT_DISABLED"])
    t("gh-work-dir-removed", False, os.path.exists(rec["cwd"]))
    t("answer-landed-whole", (b'{"number": 12, "headRefOid": "abc"}\n', b"a warning\n", b"0\n"), landed("m1"))
    t("sender-field-never-read", "ghp_MEMBER_ONE", last_gh()["env"]["GH_TOKEN"])

    open(os.path.join(TMP, "gh.rc"), "w").write("4")
    ghread.handle("b1", "m2", {"body": json.dumps(["issue", "view", "3"])}, command=door)
    t("gh-status-carried", b"4\n", landed("m2")[2])
    os.unlink(os.path.join(TMP, "gh.rc"))

    n_before = sum(1 for _ in open(GHLOG))
    ghread.handle("b1", "m3", {"body": json.dumps(["pr", "merge", "1"])}, command=door)
    out, err, rc = landed("m3")
    t("refusal-delivered", (b"", b"1\n"), (out, rc))
    t("refusal-says-why", True, b"the host refused this read" in err and b"allow-list" in err)
    t("refusal-never-runs-gh", n_before, sum(1 for _ in open(GHLOG)))
    ghread.handle("b2", "m4", {"body": json.dumps(["issue", "view", "3"])}, command=door)
    t("no-credential-delivered-as-refusal", True, b"crew creds assign b2" in landed("m4")[1])
    ghread.handle("b1", "m5", {"body": "not json"}, command=door)
    t("bad-body-refused", b"1\n", landed("m5")[2])

    open(os.path.join(TMP, "gh.big"), "w").write("64")
    old_max = ghread.MAX_OUT
    ghread.MAX_OUT = 32
    ghread.handle("b1", "m6", {"body": json.dumps(["pr", "diff", "1"])}, command=door)
    t("answer-past-cap-refused", (b"", b"1\n"), (landed("m6")[0], landed("m6")[2]))
    ghread.MAX_OUT = old_max
    os.unlink(os.path.join(TMP, "gh.big"))

    with open(os.path.join(CONF, "fleet.conf"), "w") as f:
        f.write("HOST_MIRROR=0\n")
    n_before = sum(1 for _ in open(GHLOG))
    ghread.handle("b1", "m7", {"body": json.dumps(["issue", "view", "3"])}, command=door)
    t("switch-off-refused", True, b"HOST_MIRROR is off" in landed("m7")[1])
    t("switch-off-never-runs-gh", n_before, sum(1 for _ in open(GHLOG)))
    with open(os.path.join(CONF, "fleet.conf"), "w") as f:
        f.write("HOST_MIRROR=1\n")

    t("deliver-refuses-bad-id", 2, subprocess.run(door("b1", "../x"), input=ghread.frame(0, b"", b""),
                                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode)
    t("deliver-short-answer-not-landed", (1, None),
      (subprocess.run(door("b1", "m8"), input=b"CREW-GH 1 0 10 0\nabc", stdout=subprocess.DEVNULL,
                      stderr=subprocess.DEVNULL).returncode, landed("m8")))

    # --- the hook -------------------------------------------------------------
    queued = []
    ghread.on_message("b1", "rerun", msg, "x1", submit=queued.append)
    t("hook-ignores-other-types", [], queued)
    ghread.on_message("b1", "gh-read", msg, "x2", submit=queued.append)
    t("hook-queues-off-thread", 1, len(queued))
finally:
    shutil.rmtree(TMP, ignore_errors=True)

print("ghread: passed %d, failed %d" % (passed, len(failures)))
sys.exit(1 if failures else 0)
