"""The bus type `gh-read` (#1024 PR 1): a member's GitHub reads, answered by
the engine.

THE ASK. A member box whose fleet reads through the host (HOST_MIRROR=1 in
its fleet.conf) has `gh` on its PATH as shared/bin/crew-gh.sh. An allow-listed
read is posted, never run in the box:

    crew-post.sh gh-read --body '["pr","view","12","--json","headRefOid"]' \
        --set cwd_repo=acme/app --set branch=bot:feat/12-x

WHAT THE ENGINE DOES, off the stream's thread (a small pool):

  1. Reads the ask: `body` is gh's argv, a JSON array of strings.
  2. Checks it against the allow-list again (`check`), never trusting the
     box's sorting: issue view|list, pr view|list|diff|checks, run view|list,
     repo view, release view|list, label list, workflow view|list,
     search issues|prs|commits with --repo, and `api` that reads — GET only,
     no field or input, except a graphql query that is not a mutation. No
     argument may read a host file (`@file`, --input), name another host
     (--hostname, a URL that is not github.com), open a browser or wait.
  3. Scopes it (`scope`): every repository it names — -R/--repo, a
     github.com URL, `repos/<owner>/<name>/…`, graphql owner/name — is one of
     the member's (FLEET_REPO, #1014; else its per-box selection within
     repos.txt; else repos.txt) or the member's own fork of one. A command
     that takes -R and names none gets the checkout's (`cwd_repo`) or the
     member's only one; `{owner}`/`{repo}` in an api path are filled the
     same way; `pr view|checks|diff` with no pull request named gets the
     branch the shim sent, as gh would have read it from the working copy.
  4. Runs gh on the HOST with the member's OWN GitHub entry from the host's
     credential pool (#774, the `creds=gh:<name>` on its roster line) — so
     `@me`, `--author $ME` and `api user` mean what they meant in the box, and
     no member reads more than its own token could. Never the engine's App,
     never the host's login: a member with no gh entry is refused by name.
     gh runs in an empty directory (no host repository is ever its context)
     with an empty GH_CONFIG_DIR, no pager, a deadline and a size cap.
  5. Writes the answer back through the one door into the box
     (boxentry.box_exec, as the agent): `crew-gh.sh --deliver <id>` puts
     stdout, stderr and gh's status in $DUTY_DIR/ghread/<id>/, whole or not
     at all. A refusal is an answer too: status 1 and the reason on stderr.

The bus has already stored the ask (its event log); the answer is not stored.
Disabled with the switch: a fleet without HOST_MIRROR=1 refuses every ask.
"""

import concurrent.futures
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading

from floor import bus

TYPE = "gh-read"
# Every role a member box may hold: a read is the member's own, as itself.
ROLES = ("builder", "forensics", "reviewer", "triage", "planner", "sentinel", "mechanic", "maintainer")
REQUIRED = ("body",)
RUN_TIMEOUT_S = float(os.environ.get("CREW_GHREAD_TIMEOUT_S", "") or 60)
DELIVER_TIMEOUT_S = 60
MAX_OUT = 16 * 1024 * 1024
MAX_ARGS = 64
MAX_ARG = 16384
WORKERS = 4

RE_REPO = re.compile(r"\A[A-Za-z0-9][A-Za-z0-9_.-]{0,99}/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}\Z")
RE_BRANCH = re.compile(r"\A([A-Za-z0-9][A-Za-z0-9-]{0,38}:)?[A-Za-z0-9._/-]{1,200}\Z")
RE_GH_URL = re.compile(r"https?://(?:www\.)?github\.com/([^/\s]+)/([^/\s#?]+)", re.I)
RE_URL = re.compile(r"[a-z][a-z0-9+.-]*://", re.I)
RE_MUTATION = re.compile(r"\A\s*(mutation|subscription)\b")
RE_GQL_REPO = re.compile(r"""repository\s*\(\s*owner\s*:\s*"([^"]*)"\s*,\s*name\s*:\s*"([^"]*)"\s*\)""")
RE_GQL_LITERAL_OWNER = re.compile(r"""\b(owner|name|nameWithOwner)\s*:\s*"[^"]*\"""")

READS = {("issue", "view"), ("issue", "list"), ("pr", "view"), ("pr", "list"), ("pr", "diff"),
         ("pr", "checks"), ("run", "view"), ("run", "list"), ("repo", "view"), ("release", "view"),
         ("release", "list"), ("label", "list"), ("workflow", "view"), ("workflow", "list"),
         ("search", "issues"), ("search", "prs"), ("search", "commits")}
# The commands that take -R, and the one whose repository is positional.
TAKES_R = {"issue", "pr", "run", "release", "label", "workflow", "search"}
PR_BY_BRANCH = {("pr", "view"), ("pr", "checks"), ("pr", "diff")}
# Never, in any read: a browser, a wait, another host, a prompt.
DENIED_FLAGS = {"--web", "-w", "--watch", "--interactive", "-i", "--hostname"}
# gh api flags that take a value; the value is checked where it matters.
API_VALUE_FLAGS = {"-X", "--method", "-f", "-F", "--field", "--raw-field", "--input", "-H", "--header",
                   "-q", "--jq", "-t", "--template", "--cache", "-p", "--preview", "--hostname"}
# Endpoints outside repos/… a member may read: its own.
API_OWN = re.compile(r"\A(user|rate_limit|notifications(/threads/\d+)?|issues)\Z")


# Flags of the allow-listed commands that take a value: what is NOT a
# positional argument (the pull request, the repository).
CMD_VALUE_FLAGS = {"-R", "--repo", "--json", "-q", "--jq", "-t", "--template", "--color", "-b", "--branch",
                   "-L", "--limit", "-s", "--state", "-A", "--author", "-l", "--label", "-a", "--assignee",
                   "-B", "--base", "-H", "--head", "-S", "--search", "--app", "-j", "--job", "-u", "--user",
                   "-w", "--workflow", "-c", "--commit", "-e", "--event", "-O", "--order", "--sort",
                   "--mention", "--milestone", "--interval", "--created", "--status"}


def _positionals(args):
    pos, skip = [], False
    for a in args:
        if skip:
            skip = False
            continue
        if a in CMD_VALUE_FLAGS:
            skip = True
            continue
        if not a.startswith("-"):
            pos.append(a)
    return pos


class Refused(Exception):
    pass


# --------------------------------------------------------------------------
# the fleet and the member, as the host knows them
# --------------------------------------------------------------------------

def _config_dir():
    from floor.roster import CONFIG_DIR
    return CONFIG_DIR


def _conf_value(key, config_dir=None):
    """KEY from the fleet's fleet.conf over the shipped defaults; read, never run."""
    here = os.path.dirname(os.path.abspath(__file__))
    defaults = os.path.join(here, "..", "..", "..", "shared", "conf", "fleet.defaults.conf")
    val = ""
    for path in (defaults, os.path.join(config_dir or _config_dir(), "fleet.conf")):
        try:
            with open(path, encoding="utf-8") as f:
                for line in f:
                    if line.startswith(key + "="):
                        val = line.split("=", 1)[1].strip().strip("\"'")
        except OSError:
            pass
    return val


def enabled(config_dir=None):
    return _conf_value("HOST_MIRROR", config_dir) == "1"


def _entries(path):
    out = []
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    out.append(line.split()[0])
    except OSError:
        pass
    return out


def member_repos(box, config_dir=None):
    """The repositories the member works, as the host's pool reads them."""
    cd = config_dir or _config_dir()
    one = _conf_value("FLEET_REPO", cd)
    if one:
        return [one] if RE_REPO.match(one) else []
    fleet = [r for r in _entries(os.path.join(cd, "repos.txt")) if RE_REPO.match(r)]
    own = os.path.join(cd, "repos.d", "%s.txt" % box)
    if os.path.isfile(own):
        lower = {r.lower() for r in fleet}
        return [r for r in _entries(own) if r.lower() in lower]
    return fleet


def _pool_dir(config_dir=None):
    return os.environ.get("CREW_CREDENTIALS_DIR") or os.path.join(config_dir or _config_dir(), "credentials")


def credential_of(box, config_dir=None, roster=None):
    """(token, login) of the member's gh entry in the host's pool; Refused
    when it has none. Read from the roster's `creds=` and the pool's files,
    never from anything the box sent."""
    if roster is None:
        from floor.roster import read_roster
        roster = read_roster()
    line = next((u for u in roster if u.get("box") == box), None)
    if line is None:
        raise Refused("%s is not on this fleet's roster" % box)
    name = next((c.split(":", 1)[1] for c in (line.get("creds") or "").split(",") if c.startswith("gh:")), "")
    if not name or not re.match(r"\A[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z", name):
        raise Refused("no gh entry of the host's credential pool is assigned to %s"
                      " (crew creds assign %s gh:<name>)" % (box, box))
    d = os.path.join(_pool_dir(config_dir), "entries", "gh--%s" % name)
    try:
        with open(os.path.join(d, "secret"), encoding="utf-8") as f:
            token = f.read().strip()
    except OSError:
        raise Refused("the pool's gh entry %s, assigned to %s, holds no token" % (name, box))
    login = ""
    try:
        with open(os.path.join(d, "meta"), encoding="utf-8") as f:
            for line in f:
                if line.startswith("login="):
                    login = line.split("=", 1)[1].strip()
    except OSError:
        pass
    if not token:
        raise Refused("the pool's gh entry %s, assigned to %s, holds no token" % (name, box))
    return token, login


# --------------------------------------------------------------------------
# the allow-list and the scope
# --------------------------------------------------------------------------

def parse_body(msg):
    try:
        argv = json.loads(msg.get("body") or "")
    except (ValueError, TypeError):
        raise Refused("body must be gh's arguments as a JSON array of strings")
    if not isinstance(argv, list) or not argv or not all(isinstance(a, str) for a in argv):
        raise Refused("body must be gh's arguments as a JSON array of strings")
    if len(argv) > MAX_ARGS or any(len(a) > MAX_ARG or "\x00" in a for a in argv):
        raise Refused("too many or too long arguments")
    return argv


def _api_parts(args):
    """(endpoint, method, fields [(flag, value)], headers, inputs) of `gh api ARGS`."""
    endpoint, method, fields, headers, inputs = None, None, [], [], 0
    i = 0
    while i < len(args):
        a = args[i]
        flag, val = a, None
        if a.startswith("--") and "=" in a:
            flag, val = a.split("=", 1)
        elif a.startswith("-X") and len(a) > 2 and not a.startswith("--"):
            flag, val = "-X", a[2:]
        if flag in API_VALUE_FLAGS:
            if val is None:
                if i + 1 >= len(args):
                    raise Refused("%s needs a value" % flag)
                val = args[i + 1]
                i += 1
            if flag in ("-X", "--method"):
                method = val.upper()
            elif flag in ("-f", "-F", "--field", "--raw-field"):
                fields.append((flag, val))
            elif flag in ("-H", "--header"):
                headers.append(val)
            elif flag == "--input":
                inputs += 1
            elif flag == "--hostname":
                raise Refused("--hostname is not a read this host answers")
        elif a.startswith("-"):
            pass
        elif endpoint is None:
            endpoint = a
        i += 1
    return endpoint, method, fields, headers, inputs


def check(argv):
    """Refused unless ARGV is an allow-listed read. Returns the kind:
    ("cmd", (cmd, sub)) or ("api", parts)."""
    for a in argv:
        flag = a.split("=", 1)[0] if a.startswith("--") else a
        if flag in DENIED_FLAGS:
            raise Refused("%s is not a read this host answers" % flag)
    if argv[0] != "api":
        pair = (argv[0], argv[1] if len(argv) > 1 else "")
        if pair not in READS:
            raise Refused("gh %s is not on the read allow-list" % " ".join(pair).strip())
        if pair[0] == "search" and not any(a in ("--repo", "-R") or a.startswith("--repo=") for a in argv):
            raise Refused("gh search is answered only within the member's repository (--repo)")
        for a in argv:
            if RE_URL.match(a) and not RE_GH_URL.match(a):
                raise Refused("a URL that is not github.com")
        return "cmd", pair
    endpoint, method, fields, headers, inputs = _api_parts(argv[1:])
    if not endpoint:
        raise Refused("gh api needs an endpoint")
    if RE_URL.match(endpoint):
        raise Refused("gh api takes a path here, never a URL")
    if inputs:
        raise Refused("--input sends a body: not a read")
    for _flag, val in fields:
        if "=" in val and val.split("=", 1)[1].startswith("@"):
            raise Refused("a field read from a file (@…) is not answered")
    for h in headers:
        if h.split(":", 1)[0].strip().lower() in ("authorization", "host"):
            raise Refused("that header is not the box's to set")
    path = endpoint.lstrip("/").split("?", 1)[0]
    if method is not None:
        if method != "GET":
            raise Refused("gh api -X %s is not a read" % method)
    elif fields:
        query = next((v.split("=", 1)[1] for _f, v in fields if v.startswith("query=")), None)
        if path != "graphql" or query is None:
            raise Refused("fields without -X GET are a write")
        if RE_MUTATION.match(query):
            raise Refused("a graphql mutation is not a read")
    return "api", (endpoint, method, fields)


def _in(repo, allowed):
    return repo.lower() in {r.lower() for r in allowed}


def scope(argv, repos, login="", cwd_repo="", branch=""):
    """ARGV made to read only the member's repositories (REPOS, and LOGIN's
    fork of one of them); Refused when it names any other."""
    if not repos:
        raise Refused("the member works no repository on this fleet")
    forks = ["%s/%s" % (login, r.split("/", 1)[1]) for r in repos] if login else []
    mine = list(repos) + forks
    default = cwd_repo if cwd_repo and _in(cwd_repo, repos) else (repos[0] if len(repos) == 1 else "")
    out = list(argv)
    kind, what = check(out)

    def need(repo, what="repository"):
        if not RE_REPO.match(repo or "") or not _in(repo, mine):
            raise Refused("%s %s is not one of this member's" % (what, repo or "(none)"))

    for a in out:
        for m in RE_GH_URL.finditer(a):
            need("%s/%s" % (m.group(1), re.sub(r"\.git\Z", "", m.group(2))), "the URL's repository")
    if kind == "cmd":
        cmd, sub = what
        named = []
        for i, a in enumerate(out):
            if a in ("-R", "--repo") and i + 1 < len(out):
                named.append(out[i + 1])
            elif a.startswith("--repo="):
                named.append(a.split("=", 1)[1])
            elif a.startswith("-R") and len(a) > 2:
                named.append(a[2:])
        for r in named:
            need(r)
        if cmd == "repo":
            pos = _positionals(out[2:])
            if pos:
                need(pos[0])
            elif default:
                out.insert(2, default)
            else:
                raise Refused("gh repo view names no repository, and the member works several")
        elif cmd in TAKES_R and not named:
            if not default:
                raise Refused("which repository? the member works several; name one with -R")
            out[2:2] = ["-R", default]
        if (cmd, sub) in PR_BY_BRANCH:
            # gh would read the pull request off the working copy's branch.
            if not _positionals(out[2:]):
                if not branch or not RE_BRANCH.match(branch):
                    raise Refused("which pull request? none was named and the checkout is on no branch")
                out.insert(2, branch)
        return out
    endpoint, _method, fields = what
    filled = endpoint
    if "{owner}" in filled or "{repo}" in filled:
        if not default:
            raise Refused("{owner}/{repo} needs the checkout's repository")
        filled = filled.replace("{owner}", default.split("/")[0]).replace("{repo}", default.split("/")[1])
    out[out.index(endpoint)] = filled
    path = filled.lstrip("/").split("?", 1)[0]
    if path == "graphql":
        variables = {}
        for _f, v in fields:
            k, _, val = v.partition("=")
            variables[k] = val
        query = variables.get("query", "")
        if re.search(r"\bsearch\s*\(", query):
            raise Refused("a graphql search is not answered here")
        if "owner" in variables or "name" in variables or "repo" in variables:
            repo = variables.get("repo") or "%s/%s" % (variables.get("owner", ""), variables.get("name", ""))
            need(repo)
        for o, n in RE_GQL_REPO.findall(query):
            need("%s/%s" % (o, n))
        stripped = RE_GQL_REPO.sub("", query)
        if RE_GQL_LITERAL_OWNER.search(stripped):
            raise Refused("a graphql query naming a repository other than by repository(owner:, name:)")
        return out
    if path.startswith("repos/"):
        parts = path.split("/")
        if len(parts) < 3:
            raise Refused("gh api repos/ needs OWNER/NAME")
        need("%s/%s" % (parts[1], parts[2]))
        return out
    if API_OWN.match(path):
        return out
    raise Refused("gh api %s is outside the member's repositories" % path)


# --------------------------------------------------------------------------
# running gh, and the answer back into the box
# --------------------------------------------------------------------------

def _read_capped(stream, cap, sink, over):
    while True:
        chunk = stream.read(65536)
        if not chunk:
            return
        if sum(len(c) for c in sink) + len(chunk) > cap:
            over.set()
            return
        sink.append(chunk)


def run_gh(argv, token, timeout=None):
    """(rc, stdout bytes, stderr bytes) of gh ARGV, as TOKEN, in an empty
    directory with an empty gh config; never the host's own login."""
    gh = os.environ.get("CREW_GHREAD_GH") or shutil.which("gh") or "gh"
    work = tempfile.mkdtemp(prefix="crew-ghread.")
    try:
        os.makedirs(os.path.join(work, "config"))
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": work, "LANG": "C.UTF-8",
               "GH_TOKEN": token, "GH_HOST": "github.com", "GH_CONFIG_DIR": os.path.join(work, "config"),
               "GH_PROMPT_DISABLED": "1", "GH_NO_UPDATE_NOTIFIER": "1", "GH_PAGER": "cat", "PAGER": "cat",
               "NO_COLOR": "1", "TMPDIR": work}
        if os.environ.get("CREW_GITHUB_API"):
            env["CREW_GITHUB_API"] = os.environ["CREW_GITHUB_API"]
        try:
            p = subprocess.Popen([gh] + list(argv), cwd=work, env=env, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
        except OSError as e:
            return 127, b"", ("crew-gh: gh could not run on the host: %s\n" % e).encode()
        out, err, over = [], [], threading.Event()
        readers = [threading.Thread(target=_read_capped, args=(p.stdout, MAX_OUT, out, over), daemon=True),
                   threading.Thread(target=_read_capped, args=(p.stderr, MAX_OUT, err, over), daemon=True)]
        for r in readers:
            r.start()
        try:
            rc = p.wait(timeout or RUN_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            _killpg(p)
            return 1, b"", ("crew-gh: gh did not answer within %ds on the host\n" % (timeout or RUN_TIMEOUT_S)).encode()
        for r in readers:
            r.join(5)
        if over.is_set():
            _killpg(p)
            return 1, b"", ("crew-gh: the answer is past %d MiB; narrow the read (--jq, --limit)\n" % (MAX_OUT >> 20)).encode()
        return rc, b"".join(out), b"".join(err)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _killpg(p):
    try:
        os.killpg(p.pid, 9)
    except OSError:
        pass
    try:
        p.wait(5)
    except subprocess.TimeoutExpired:
        pass


DELIVER_SCRIPT = 'exec "${DUTY_DIR:-$HOME/duty}/bin/crew-gh.sh" --deliver "$0"'


def deliver_command(box, msg_id):
    from floor.boxentry import box_exec
    return box_exec(box, "bash", "-lc", DELIVER_SCRIPT, msg_id)


def frame(rc, out, err):
    rc = rc if isinstance(rc, int) and 0 <= rc <= 255 else 1
    return b"CREW-GH 1 %d %d %d\n" % (rc, len(out), len(err)) + out + err


def deliver(box, msg_id, rc, out, err, command=None):
    """Write the answer into BOX through its door; True when it landed."""
    argv = (command or deliver_command)(box, msg_id)
    try:
        p = subprocess.run(argv, input=frame(rc, out, err), stdout=subprocess.DEVNULL,
                           stderr=subprocess.PIPE, timeout=DELIVER_TIMEOUT_S, start_new_session=True)
    except (OSError, subprocess.TimeoutExpired) as e:
        bus._log("%s: the answer to %s could not be delivered: %s" % (box, msg_id, e))
        return False
    if p.returncode != 0:
        bus._log("%s: the answer to %s was refused: %s" % (
            box, msg_id, p.stderr.decode("utf-8", "replace").strip()[-200:]))
        return False
    return True


def answer(box, msg, config_dir=None, roster=None, gh=None):
    """(rc, stdout, stderr) for one ask: gh's own, or a refusal's."""
    try:
        if not enabled(config_dir):
            raise Refused("this fleet does not read through the host (HOST_MIRROR is off)")
        argv = parse_body(msg)
        check(argv)
        token, login = credential_of(box, config_dir, roster)
        cwd_repo = msg.get("cwd_repo") if isinstance(msg.get("cwd_repo"), str) else ""
        branch = msg.get("branch") if isinstance(msg.get("branch"), str) else ""
        argv = scope(argv, member_repos(box, config_dir), login, cwd_repo, branch)
    except Refused as e:
        return 1, b"", ("crew-gh: the host refused this read: %s\n" % e).encode()
    return (gh or run_gh)(argv, token)


def handle(box, msg_id, msg, config_dir=None, roster=None, gh=None, command=None):
    rc, out, err = answer(box, msg, config_dir, roster, gh)
    return deliver(box, msg_id, rc, out, err, command)


# --------------------------------------------------------------------------
# the bus
# --------------------------------------------------------------------------

_pool = None
_pool_lock = threading.Lock()


def register():
    bus.register_type(TYPE, ROLES, REQUIRED)


def on_message(box, mtype, msg, msg_id=None, submit=None):
    """The bus's accept hook: answered on the pool, never on the stream's
    thread (a read can take seconds; the stream keeps acking)."""
    global _pool
    if mtype != TYPE or not msg_id:
        return
    if submit is None:
        with _pool_lock:
            if _pool is None:
                _pool = concurrent.futures.ThreadPoolExecutor(max_workers=WORKERS, thread_name_prefix="ghread")
        submit = _pool.submit

    def job():
        try:
            handle(box, msg_id, msg)
        except Exception as e:                              # noqa: BLE001
            bus._log("%s: gh-read %s failed: %s: %s" % (box, msg_id, type(e).__name__, e))
    submit(job)
