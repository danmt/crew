#!/usr/bin/env python3
"""The engine runs each driver=crew repository's pinned ceremony (#985),
offline: a stub GitHub on 127.0.0.1 that checks every JWT against a stub App
key (openssl), serves each repository's labels.conf and release caller, and
serves a ceremony tarball whose bin/ceremony-maintain is a stub that records
how it was run and prints the interface's `maintain:` lines.

Covered: the maintainer's token (scoped to one repository, only the
permissions it needs, a missing wanted grant degraded and said, a missing
required one refused, cached until near expiry, a pinned installation); the
pin (read from the release caller, refused below 0.8.0 or off a release tag);
the cached checkout per tag (fetched once, no token to the redirect, links
skipped, pruned when unused, refused on a full disk); a pass (the tree, the
environment, the lock, the cursor kept across passes and held on a failed
one, the API cost logged); the tick; an outbox ask (the item it names, the
fleet's own repositories only, collapsed while queued); the bus's accept
hook; and the CLI doors.
"""

import base64
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TMP = tempfile.mkdtemp(prefix="crew-maintain-")
os.environ["CREW_ENGINE_DIR"] = os.path.join(TMP, "state", "engine")
os.environ["CREW_HOST_STATE_DIR"] = os.path.join(TMP, "state")
os.environ["CREW_CONFIG_DIR"] = os.path.join(TMP, "config")
os.environ["CREW_FLEETS_DIR"] = os.path.join(TMP, "no-fleets")
os.environ["CREW_ETC_DIR"] = os.path.join(TMP, "etc")
os.environ["CREW_FLOOR_STORE"] = os.path.join(TMP, "fleet.sqlite")
os.environ.pop("CREW_MAINTAIN_DIR", None)
# A suite run under Actions carries these; the pass must not hand them on.
os.environ["GITHUB_WORKFLOW"] = "ci"
os.environ["GITHUB_TOKEN"] = "ghp_AMBIENT"
os.makedirs(os.environ["CREW_CONFIG_DIR"])
for name in ("fleet.roster", "fleet.conf"):
    open(os.path.join(os.environ["CREW_CONFIG_DIR"], name), "w").close()
with open(os.path.join(os.environ["CREW_CONFIG_DIR"], "repos.txt"), "w") as f:
    f.write("# the work registry\nacme/site\nacme/old  # still on 0.7\n")

KEY = os.path.join(TMP, "app.pem")
PUB = os.path.join(TMP, "app.pub")
subprocess.run(["openssl", "genrsa", "-out", KEY, "2048"], check=True, capture_output=True)
subprocess.run(["openssl", "rsa", "-in", KEY, "-pubout", "-out", PUB], check=True, capture_output=True)
PEM = open(KEY).read()
APP_ID = "4242"
STUB_LOG = os.path.join(TMP, "stub.log")
STUB_CTL = os.path.join(TMP, "stub.ctl")
os.environ["STUB_LOG"] = STUB_LOG
os.environ["STUB_CTL"] = STUB_CTL

ALL = {"metadata": "read", "contents": "write", "actions": "write", "issues": "write",
       "pull_requests": "write", "checks": "write", "statuses": "read", "discussions": "read"}
NO_STATUSES = {k: v for k, v in ALL.items() if k != "statuses"}
NO_ISSUES = dict(ALL, issues="read")
INSTALLS = {"acme": (77, ALL), "nostat": (88, NO_STATUSES), "noiss": (99, NO_ISSUES)}

CONF_CREW = "panel=a b\ndriver=crew\n"
REL = "jobs:\n  release:\n    uses: heavy-duty/ceremony/.github/workflows/release.yml@%s\n"
FILES = {
    "acme/site": {".github/labels.conf": CONF_CREW, ".github/workflows/release.yml": REL % "0.8.0"},
    "acme/old": {".github/labels.conf": CONF_CREW, ".github/workflows/release.yml": REL % "0.7.14"},
    "acme/branch": {".github/labels.conf": CONF_CREW, ".github/workflows/release.yml": REL % "main"},
    "acme/nopin": {".github/labels.conf": CONF_CREW},
    "acme/actions": {".github/labels.conf": "driver=actions\n"},
    "acme/bare": {},
    "nostat/x": {".github/labels.conf": CONF_CREW, ".github/workflows/release.yml": REL % "0.8.0"},
}

STUB = r'''#!/usr/bin/env bash
# a stub ceremony-maintain: records how it was run, prints the interface
{
  printf 'ARGS %s\n' "$*"
  printf 'PWD %s\n' "$PWD"
  printf 'TOKEN %s\n' "${GH_TOKEN:-}"
  printf 'ACTOR %s\n' "${CEREMONY_ACTOR:-}"
  printf 'WORKFLOW %s\n' "${GITHUB_WORKFLOW-unset}"
  printf 'GHTOKEN %s\n' "${GITHUB_TOKEN-unset}"
  tree=""; prev=""
  for a in "$@"; do [ "$prev" = --tree ] && tree="$a"; prev="$a"; done
  printf 'CONF %s\n' "$(tr '\n' '|' < "$tree/.github/labels.conf")"
} >>"$STUB_LOG"
rc="$(cat "$STUB_CTL" 2>/dev/null || echo 0)"
if [ "$rc" = sleep ]; then echo "maintain: pass full repo=x scope=repo"; sleep 31.4159 & wait; exit 0; fi
case "$*" in *--pr*|*--issue*) scope=item ;; *) scope=repo ;; esac
echo "maintain: pass full repo=x scope=$scope"
echo "labels: something happened"
[ "$rc" = 1 ] && echo "maintain: step labels failed — exit 1" || echo "maintain: step labels ok"
case "$rc" in 0|1) [ "$scope" = repo ] && echo "maintain: cursor v1.$(date +%s%N | cut -c1-12).100" ;; esac
exit "$rc"
'''


def tarball(top):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        def add(name, data, mode=0o644):
            ti = tarfile.TarInfo(top + "/" + name)
            ti.size, ti.mode = len(data), mode
            tar.addfile(ti, io.BytesIO(data))
        d = tarfile.TarInfo(top)
        d.type = tarfile.DIRTYPE
        tar.addfile(d)
        add("bin/ceremony-maintain", STUB.encode(), 0o755)
        add("lib/driver.sh", b"# lib\n")
        ln = tarfile.TarInfo(top + "/escape")
        ln.type, ln.linkname = tarfile.SYMTYPE, "/etc/passwd"
        tar.addfile(ln)
    return buf.getvalue()


TARS = {"0.8.0": tarball("heavy-duty-ceremony-abc1234"), "0.9.1": tarball("heavy-duty-ceremony-def5678")}
HITS = []
MINTS = []
RATE = {"used": 1000}


def b64d(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def jwt_ok(auth):
    if not auth.startswith("Bearer "):
        return False
    try:
        head, body, sig = auth[7:].split(".")
    except ValueError:
        return False
    sigf = os.path.join(TMP, "sig-%d" % threading.get_ident())
    with open(sigf, "wb") as f:
        f.write(b64d(sig))
    p = subprocess.run(["openssl", "dgst", "-sha256", "-verify", PUB, "-signature", sigf],
                       input=("%s.%s" % (head, body)).encode(), capture_output=True)
    return p.returncode == 0 and json.loads(b64d(body)).get("iss") == APP_ID


def token_ok(auth):
    return auth.startswith("Bearer ghs_")


class GitHub(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def reply(self, st, obj, raw=None, ctype="application/json"):
        raw = raw if raw is not None else json.dumps(obj).encode()
        self.send_response(st)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        auth = self.headers.get("Authorization", "")
        HITS.append(("GET", self.path, auth))
        p = self.path
        if p.startswith("/codeload/"):
            tag = p.rsplit("/", 1)[1]
            return self.reply(200, None, raw=TARS[tag], ctype="application/gzip")
        if p.startswith("/repos/heavy-duty/ceremony/tarball/"):
            tag = p.rsplit("/", 1)[1]
            if tag not in TARS:
                return self.reply(404, {"message": "Not Found"})
            self.send_response(302)
            self.send_header("Location", "/codeload/%s" % tag)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if p == "/rate_limit":
            RATE["used"] += 5
            return self.reply(200, {"resources": {"core": {"used": RATE["used"], "reset": 99},
                                                  "graphql": {"used": 7, "reset": 99}}})
        if p.startswith("/repos/") and p.endswith("/installation"):
            if not jwt_ok(auth):
                return self.reply(401, {"message": "bad JWT"})
            owner = p.split("/")[2]
            if owner in INSTALLS:
                iid, perms = INSTALLS[owner]
                return self.reply(200, {"id": iid, "permissions": perms})
            return self.reply(404, {"message": "Not Found"})
        if p.startswith("/app/installations/"):
            if not jwt_ok(auth):
                return self.reply(401, {"message": "bad JWT"})
            iid = int(p.rsplit("/", 1)[1])
            for owner, (i, perms) in INSTALLS.items():
                if i == iid:
                    return self.reply(200, {"id": i, "account": {"login": owner}, "permissions": perms})
            return self.reply(404, {"message": "Not Found"})
        if p == "/app":
            if not jwt_ok(auth):
                return self.reply(401, {"message": "bad JWT"})
            return self.reply(200, {"id": int(APP_ID), "slug": "crew-engine-test", "name": "crew engine test",
                                    "owner": {"login": "acme"}, "html_url": "https://github.example/apps/crew-engine-test"})
        if "/contents/" in p:
            if not token_ok(auth):
                return self.reply(401, {"message": "Bad credentials"})
            repo, path = p[len("/repos/"):].split("/contents/", 1)
            if repo == "acme/broken":
                return self.reply(500, {"message": "boom"})
            text = FILES.get(repo, {}).get(path)
            if text is None:
                return self.reply(404, {"message": "Not Found"})
            return self.reply(200, {"type": "file", "content": base64.b64encode(text.encode()).decode()})
        if p.startswith("/repos/acme/site/issues/"):
            n = int(p.rsplit("/", 1)[1])
            return self.reply(200, {"number": n, "pull_request": {}} if n == 12 else {"number": n})
        return self.reply(404, {"message": "Not Found"})

    def do_POST(self):
        auth = self.headers.get("Authorization", "")
        n = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(n) or b"{}")
        HITS.append(("POST", self.path, auth))
        if not jwt_ok(auth):
            return self.reply(401, {"message": "bad JWT"})
        if self.path.startswith("/app/installations/") and self.path.endswith("/access_tokens"):
            iid = int(self.path.split("/")[3])
            MINTS.append((iid, body))
            return self.reply(201, {"token": "ghs_%s_%d" % ("-".join(body.get("repositories") or ["all"]), len(MINTS)),
                                    "expires_at": "2099-01-01T00:00:00Z"})
        return self.reply(404, {"message": "Not Found"})


gh = ThreadingHTTPServer(("127.0.0.1", 0), GitHub)
threading.Thread(target=gh.serve_forever, daemon=True).start()
os.environ["CREW_GITHUB_API"] = "http://127.0.0.1:%d" % gh.server_address[1]
os.environ["CREW_GITHUB_WEB"] = "https://github.example"

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER_DIR = os.path.join(os.path.dirname(HERE), "server")
sys.path.insert(0, SERVER_DIR)
from floor import engine, maintain, bus, store  # noqa: E402

failures = []
passed = 0


def t(name, want, got):
    global passed
    if want == got:
        passed += 1
        print("ok   maintain: " + name)
    else:
        failures.append(name)
        print("FAIL maintain: %s  — expected [%r] got [%r]" % (name, want, got))


def raises(fn, kind=Exception):
    try:
        fn()
    except kind as e:
        return str(e)
    return ""


def stub_lines(prefix):
    try:
        return [ln[len(prefix) + 1:].rstrip("\n") for ln in open(STUB_LOG) if ln.startswith(prefix + " ")]
    except OSError:
        return []


def reset_stub(rc=0):
    open(STUB_LOG, "w").close()
    with open(STUB_CTL, "w") as f:
        f.write(str(rc))


def passes():
    with open(os.path.join(TMP, "state", "maintain", "passes.log")) as f:
        return [json.loads(ln) for ln in f]


MD = os.path.join(TMP, "state", "maintain")

try:
    # --- no App: nothing runs as a person --------------------------------------
    t("no-app-no-token", None, engine.repo_token("acme/site"))
    err = raises(lambda: maintain.run("acme/site"), maintain.Refused)
    t("no-app-refuses-the-pass", True, "no GitHub App" in err and "never as a person" in err)

    engine.verify_and_save(APP_ID, PEM)

    # --- the maintainer's token ---------------------------------------------------
    MINTS.clear()
    tok = engine.repo_token("acme/site")
    t("token-minted", "ghs_site_1", tok["token"])
    t("token-scoped-to-one-repository", ["site"], MINTS[0][1].get("repositories"))
    t("token-asks-the-write-set-only", {
        "metadata": "read", "contents": "write", "actions": "write", "issues": "write",
        "pull_requests": "write", "checks": "write", "statuses": "read"}, MINTS[0][1].get("permissions"))
    t("token-never-asks-what-it-does-not-need", False, "discussions" in MINTS[0][1].get("permissions"))
    t("token-actor-is-the-bot-login", "crew-engine-test[bot]", tok["actor"])
    t("token-nothing-lost-on-a-full-grant", [], tok["lost"])
    engine.repo_token("ACME/Site")
    t("token-cached-per-repository", 1, len(MINTS))
    engine.repo_token("acme/old")
    t("token-another-repository-another-token", 2, len(MINTS))
    with engine._LOCK:
        tk, _exp, info = engine._REPO_TOKENS["acme/site"]
        engine._REPO_TOKENS["acme/site"] = (tk, time.time() + 60, info)
    engine.repo_token("acme/site")
    t("token-reminted-near-its-expiry", 3, len(MINTS))
    tok = engine.repo_token("nostat/x")
    t("token-statuses-missing-is-degraded-not-refused", ["statuses"], tok["lost"])
    t("token-statuses-missing-not-asked", False, "statuses" in MINTS[-1][1]["permissions"])
    err = raises(lambda: engine.repo_token("noiss/x"), engine.EngineError)
    t("token-required-grant-missing-is-refused-by-name", True,
      "lacks issues: write" in err and "noiss/x" in err)
    err = raises(lambda: engine.repo_token("nobody/x"), engine.EngineError)
    t("token-not-installed-is-named-with-the-link", True,
      "not installed on nobody/x" in err and "installations/new" in err)
    t("token-bad-repo-refused", True, "OWNER/NAME" in raises(lambda: engine.repo_token("a/b/c"), engine.EngineError))
    want, missing, lost = engine.maintain_permissions(dict(ALL, contents="read"))
    t("permissions-contents-read-runs-without-merges", ("read", [], ["contents"]), (want["contents"], missing, lost))
    want, missing, lost = engine.maintain_permissions(dict(ALL, issues="admin"))
    t("permissions-a-higher-grant-satisfies", ("write", []), (want["issues"], missing))

    # --- a pinned installation ------------------------------------------------------
    engine.verify_and_save(APP_ID, PEM, {"acme": 77})
    HITS.clear()
    MINTS.clear()
    engine.repo_token("acme/site")
    t("pinned-installation-is-used", 77, MINTS[0][0])
    t("pinned-installation-skips-the-lookup", False,
      any(p == "/repos/acme/site/installation" for _m, p, _a in HITS))
    engine.verify_and_save(APP_ID, PEM, {"acme": 88})
    err = raises(lambda: engine.repo_token("acme/site"), engine.EngineError)
    t("pinned-installation-of-another-account-is-refused", True, "belongs to nostat" in err)
    t("installation-pin-parse", {"acme": 77}, engine.parse_installations(["ACME=77"]))
    t("installation-pin-bad-is-refused", True,
      "OWNER=ID" in raises(lambda: engine.parse_installations(["acme"]), engine.EngineError))
    engine.verify_and_save(APP_ID, PEM)

    # --- the pin ------------------------------------------------------------------
    t("pin-read-from-the-release-caller", "0.8.0", maintain.pin_of(REL % "0.8.0"))
    t("pin-quoted-and-yaml", "0.9.1",
      maintain.pin_of("    - uses: 'heavy-duty/ceremony/.github/workflows/release.yaml@0.9.1' # pin\n"))
    t("pin-two-tracks-one-tag", "0.8.0", maintain.pin_of((REL % "0.8.0") + (REL % "0.8.0")))
    t("pin-split-is-refused", True, "one pin governs" in raises(
        lambda: maintain.pin_of((REL % "0.8.0") + (REL % "0.8.1")), maintain.Refused))
    t("pin-none-is-refused", True, "no ceremony pin" in raises(lambda: maintain.pin_of("on: push\n"), maintain.Refused))
    t("pin-older-than-0.8.0-is-refused", True, "older than 0.8.0" in (maintain.check_pin("0.7.14") or ""))
    t("pin-a-branch-is-refused", True, "not a release tag" in (maintain.check_pin("main") or ""))
    t("pin-compares-numerically", (None, None, None),
      (maintain.check_pin("0.8.0"), maintain.check_pin("0.10.0"), maintain.check_pin("1.0.0")))
    t("driver-default-is-actions", ("actions", "crew", "actions"),
      (maintain.driver_of("panel=a\n"), maintain.driver_of(CONF_CREW), maintain.driver_of("driver=actions\n")))

    # --- a pass -----------------------------------------------------------------------
    reset_stub(0)
    HITS.clear()
    rec = maintain.run("acme/site")
    t("pass-runs-the-pinned-ceremony", (0, "0.8.0", "repo"), (rec["exit"], rec["ceremony"], rec["scope"]))
    args = stub_lines("ARGS")[0].split()
    t("pass-first-has-no-cursor", False, "--cursor" in args)
    t("pass-names-the-repo", "acme/site", args[args.index("--repo") + 1])
    t("pass-lock-is-crews-own", os.path.join(MD, "locks", "acme.site.lock"), args[args.index("--lock") + 1])
    t("pass-tick-lock-wait", "60", args[args.index("--lock-wait") + 1])
    t("pass-tree-holds-the-default-branchs-labels-conf", "panel=a b|driver=crew|", stub_lines("CONF")[0])
    t("pass-tree-is-crews-own", os.path.join(MD, "trees", "acme.site"), args[args.index("--tree") + 1])
    t("pass-token-is-the-repositorys", True, stub_lines("TOKEN")[0].startswith("ghs_site_"))
    t("pass-actor-is-the-bot", "crew-engine-test[bot]", stub_lines("ACTOR")[0])
    t("pass-says-nothing-of-actions", ("unset", "unset"), (stub_lines("WORKFLOW")[0], stub_lines("GHTOKEN")[0]))
    cur = open(os.path.join(MD, "cursors", "acme.site")).read().strip()
    t("pass-keeps-the-cursor-it-printed", True, cur.startswith("v1.") and rec["cursor_kept"])
    t("pass-logs-its-api-cost", (5, 0), (rec["api_core"], rec["api_graphql"]))
    t("pass-log-line", "acme/site", passes()[-1]["repo"])
    t("pass-last-output-kept", True, "labels: something happened" in open(
        os.path.join(MD, "last", "acme.site.repo.log")).read())
    t("pass-describe-names-the-cost", True,
      "API core 5, graphql 0" in maintain.describe(rec) and "ceremony 0.8.0" in maintain.describe(rec))
    tar_gets = [h for h in HITS if h[1].startswith("/repos/heavy-duty/ceremony/tarball/")]
    code_gets = [h for h in HITS if h[1].startswith("/codeload/")]
    t("ceremony-fetched-once-per-tag", 1, len(tar_gets))
    t("ceremony-token-not-sent-past-the-redirect", [""], [a for _m, _p, a in code_gets])
    cdir = os.path.join(MD, "ceremony", "0.8.0")
    t("ceremony-checkout-complete", True, os.path.isfile(os.path.join(cdir, ".crew-complete"))
      and os.access(os.path.join(cdir, "bin", "ceremony-maintain"), os.X_OK))
    t("ceremony-links-are-not-unpacked", False, os.path.lexists(os.path.join(cdir, "escape")))

    reset_stub(0)
    HITS.clear()
    maintain.run("acme/site")
    args = stub_lines("ARGS")[0].split()
    t("pass-second-resumes-from-the-cursor", cur, args[args.index("--cursor") + 1] if "--cursor" in args else None)
    t("ceremony-cached-not-refetched", 0, len([h for h in HITS if "tarball" in h[1]]))

    cur = open(os.path.join(MD, "cursors", "acme.site")).read().strip()
    for rc in (4, 2):
        reset_stub(rc)
        rec = maintain.run("acme/site")
        t("pass-exit-%d-holds-the-cursor" % rc, (rc, cur, False),
          (rec["exit"], open(os.path.join(MD, "cursors", "acme.site")).read().strip(), rec["cursor_kept"]))
    reset_stub(1)
    rec = maintain.run("acme/site")
    t("pass-exit-1-stores-the-printed-cursor", (1, ["labels"], True), (rec["exit"], rec["failed_steps"], rec["cursor_kept"]))

    reset_stub("sleep")
    saved_timeout = maintain.PASS_TIMEOUT_S
    maintain.PASS_TIMEOUT_S = 1
    held = open(os.path.join(MD, "cursors", "acme.site")).read()
    rec = maintain.run("acme/site")
    maintain.PASS_TIMEOUT_S = saved_timeout
    t("pass-past-its-time-is-killed", (124, "killed", held), (rec["exit"], rec["result"],
                                                              open(os.path.join(MD, "cursors", "acme.site")).read()))
    time.sleep(0.2)
    left = subprocess.run(["pgrep", "-f", "sleep 31.4159"], capture_output=True, text=True).stdout.strip()
    t("pass-killed-with-its-children", "", left)

    # --- one item ---------------------------------------------------------------------
    reset_stub(0)
    before = open(os.path.join(MD, "cursors", "acme.site")).read()
    rec = maintain.run("acme/site", pr=12)
    args = stub_lines("ARGS")[0].split()
    t("item-pass-names-the-pr", ("12", False), (args[args.index("--pr") + 1], "--cursor" in args))
    t("item-pass-waits-longer-for-the-lock", "600", args[args.index("--lock-wait") + 1])
    t("item-pass-leaves-the-cursor", before, open(os.path.join(MD, "cursors", "acme.site")).read())
    rec = maintain.run("acme/site", issue=7)
    t("item-pass-issue", "pr:12 then issue:7", "pr:12 then " + rec["scope"])

    # --- refusals -----------------------------------------------------------------------
    t("refused-below-0.8.0", True, "older than 0.8.0" in raises(lambda: maintain.run("acme/old"), maintain.Refused))
    t("refused-off-a-tag", True, "not a release tag" in raises(lambda: maintain.run("acme/branch"), maintain.Refused))
    t("refused-no-pin", True, "no ceremony pin" in raises(lambda: maintain.run("acme/nopin"), maintain.Refused))
    t("refused-unreadable-conf-is-not-absent", True,
      "could not read .github/labels.conf" in raises(lambda: maintain.run("acme/broken"), maintain.Refused))
    t("driver-actions-is-skipped", "driver=actions", maintain.run("acme/actions").get("skipped"))
    t("no-labels-conf-is-actions", "driver=actions", maintain.run("acme/bare").get("skipped"))
    rec = maintain.run("nostat/x")
    t("degraded-pass-says-what-it-cannot-do", True, "commit statuses are not readable" in maintain.describe(rec))

    # --- the tick, and pruning ------------------------------------------------------------
    old = os.path.join(MD, "ceremony", "0.7.99")
    fresh = os.path.join(MD, "ceremony", "0.8.5")
    for d in (old, fresh):
        os.makedirs(d, exist_ok=True)
        open(os.path.join(d, ".used"), "w").close()
    os.utime(os.path.join(old, ".used"), (time.time() - 3 * 86400,) * 2)
    out = io.StringIO()
    reset_stub(0)
    rc = maintain.tick(["acme/site", "acme/old"], out=out)
    text = out.getvalue()
    t("tick-a-refused-repository-is-said", True, "acme/old: not maintained — ceremony pin 0.7.14 is older than 0.8.0" in text)
    t("tick-a-refusal-fails-the-step", 1, rc)
    t("tick-runs-the-good-one", True, "acme/site: maintain full repo (ceremony 0.8.0) ok" in text)
    t("tick-that-missed-a-repository-prunes-nothing", True, os.path.isdir(old))
    out = io.StringIO()
    rc = maintain.tick(["acme/site", "acme/actions"], out=out)
    t("tick-all-read-is-0", 0, rc)
    t("tick-prunes-an-unused-old-tag", (False, True), (os.path.isdir(old), "pruned ceremony 0.7.99" in out.getvalue()))
    t("tick-keeps-a-recent-unused-tag", True, os.path.isdir(fresh))
    t("tick-keeps-the-pinned-tag", True, os.path.isdir(cdir))
    t("prune-drops-an-old-unpack-leftover", True, (lambda d: (os.makedirs(d), os.utime(d, (time.time() - 7200,) * 2),
                                                               maintain.prune({"0.8.0"}), not os.path.exists(d))[-1])(
        os.path.join(MD, "ceremony", ".tmp-0.9.9-x")))
    out = io.StringIO()
    reset_stub(0)
    maintain.tick(["acme/site"], dry_run=True, out=out)
    t("tick-dry-run-runs-nothing", (True, []), ("would run ceremony 0.8.0" in out.getvalue(), stub_lines("ARGS")))

    # --- disk ---------------------------------------------------------------------------
    saved = maintain.MIN_FREE_BYTES
    maintain.MIN_FREE_BYTES = 1 << 62
    err = raises(lambda: maintain.ensure_ceremony("0.9.1", "ghs_x"), maintain.Refused)
    maintain.MIN_FREE_BYTES = saved
    t("a-full-disk-refuses-a-fetch", True, "MB free" in err and not os.path.isdir(os.path.join(MD, "ceremony", "0.9.1")))
    t("an-unpublished-tag-is-said", True, "published tag" in raises(
        lambda: maintain.ensure_ceremony("0.8.9", "ghs_x"), maintain.Refused))
    t("a-cached-tag-is-refused-below-the-floor-too", True, "older than" in raises(
        lambda: maintain.ensure_ceremony("0.7.14", "ghs_x"), maintain.Refused))

    # --- an outbox ask ---------------------------------------------------------------------
    t("ref-forms", [("pr", 12), ("pr", 12), ("issue", 7), ("pr", 3), (None, 9), (None, 9), None, None],
      [maintain.parse_ref(r) for r in ("pr/12", "pull/12", "issue/7", "pr:3", "#9", "9", "main", "pr/0")])
    ran = []
    gate = threading.Event()

    def fake(repo, kind, n):
        ran.append((repo, kind, n))
        gate.wait(10)
        return "ran"

    logs = []
    a = maintain.Asks(repos=lambda: ["acme/site"], run_item=fake, log=logs.append)
    t("ask-runs-the-named-item", True, a.from_message("b1", "rerun", {"repo": "acme/site", "ref": "pr/12"}))
    time.sleep(0.2)
    a.from_message("b1", "rerun", {"repo": "acme/site", "ref": "pr/12"})
    a.from_message("b1", "rerun", {"repo": "acme/site", "ref": "pr/12"})
    gate.set()
    a.drain()
    t("ask-while-running-queues-once-more-and-collapses", [("acme/site", "pr", 12)] * 2, ran)
    t("ask-foreign-repository-is-not-run", False, a.from_message("b1", "rerun", {"repo": "else/where", "ref": "pr/1"}))
    t("ask-foreign-is-said", True, any("not this fleet's" in m for m in logs))
    t("ask-without-an-item-is-not-a-pass", (False, False, False),
      (a.from_message("b1", "x", {"repo": "acme/site"}), a.from_message("b1", "x", {"repo": "acme/site", "ref": "main"}),
       a.from_message("b1", "x", ["not", "a", "dict"])))
    reset_stub(0)
    real = maintain.Asks(repos=lambda: ["acme/site"], log=logs.append)
    real.ask("acme/site", None, 7, "test")
    real.drain()
    args = stub_lines("ARGS")[0].split() if stub_lines("ARGS") else []
    t("ask-a-bare-number-is-resolved", "7", args[args.index("--issue") + 1] if "--issue" in args else None)
    t("ask-floor-reads-the-fleet-registry", ["acme/site", "acme/old"], maintain.fleet_repos())

    # --- the bus hands an accepted message over, once ---------------------------------------
    store.init()
    bus.register_type("test-ask", ["builder"], ("repo", "ref"))
    seen = []
    msg = json.dumps({"type": "test-ask", "repo": "acme/site", "ref": "pr/12"}).encode()
    bad = json.dumps({"type": "nope"}).encode()
    lines = "MSG m1 %s\nMSG m1 %s\nMSG m2 %s\n" % (base64.b64encode(msg).decode(), base64.b64encode(msg).decode(),
                                                    base64.b64encode(bad).decode())
    proc = subprocess.Popen(["bash", "-c", "printf '%s'; sleep 0.3" % lines.replace("%", "%%")],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE)

    def boom(box, mtype, m):
        raise RuntimeError("a hook that fails")

    n = bus.serve_stream("b1", proc, roles_for=lambda b: ["builder"], deadline_s=5,
                         on_accept=[boom, lambda box, mtype, m: seen.append((box, mtype, m.get("ref")))])
    proc.wait()
    t("bus-hook-runs-once-for-an-accepted-message", [("b1", "test-ask", "pr/12")], seen)
    t("bus-a-failing-hook-costs-nothing", 2, n)
    bus.TYPES.pop("test-ask", None)

    # --- the CLI doors ------------------------------------------------------------------------
    cli = [sys.executable, os.path.join(SERVER_DIR, "floor", "maintain.py")]
    reset_stub(0)
    p = subprocess.run(cli + ["pass", "acme/site", "--pr", "12"], capture_output=True, text=True)
    t("cli-pass", (0, True), (p.returncode, "acme/site: maintain full pr:12 (ceremony 0.8.0) ok" in p.stdout))
    p = subprocess.run(cli + ["tick", "acme/site", "acme/old"], capture_output=True, text=True)
    t("cli-tick-says-each", (1, True, True), (p.returncode, "acme/site: maintain" in p.stdout, "acme/old: not maintained" in p.stdout))
    p = subprocess.run(cli + ["pass", "acme/site", "--bogus"], capture_output=True, text=True)
    t("cli-bad-argument", (1, True), (p.returncode, "unknown argument" in p.stderr))
    p = subprocess.run(cli + ["prune"], capture_output=True, text=True)
    t("cli-prune-says-the-cache", (0, True), (p.returncode, "KB of cached ceremony" in p.stdout))
    eng = [sys.executable, os.path.join(SERVER_DIR, "floor", "engine.py")]
    p = subprocess.run(eng + ["set", APP_ID, "--installation", "acme=77"], input=PEM, capture_output=True, text=True)
    t("engine-cli-set-pins-an-installation", (0, {"acme": 77}), (p.returncode, engine.status()["installations"]))
    p = subprocess.run(eng + ["set", APP_ID, "--installation", "acme"], input=PEM, capture_output=True, text=True)
    t("engine-cli-bad-pin-is-refused", (1, True), (p.returncode, "OWNER=ID" in p.stderr))
    t("no-token-in-any-state-file", False, any(
        "ghs_" in open(os.path.join(r, f), errors="replace").read()
        for r, _d, fs in os.walk(MD) for f in fs if not f.endswith(".sh") and "ceremony" not in r))
finally:
    gh.shutdown()
    shutil.rmtree(TMP, ignore_errors=True)

print("maintain: passed %d, failed %d" % (passed, len(failures)))
sys.exit(1 if failures else 0)
