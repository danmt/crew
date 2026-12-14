"""The bus type `push` (#1024 PR 2): a member's push, done by the HOST.

The member keeps its checkout and commits as it always has. A push is a
request on the bus and a git bundle handed over on the host's own exec; the
host checks it and pushes it with the member's own pool credential. The bus
carries no payload, and the box opens nothing.

THE ASK, posted by shared/bin/crew-push.sh (which `git push fork <branch>`
reaches through the fork's `crew::` push URL, git-remote-crew):

    crew-post.sh push --body '{"branch":"fix-1","head":"<sha>","base":"<sha>","force":false,"nonce":"<hex>"}'

with the bundle already written in the box at $DUTY_DIR/push/<nonce>.bundle:
`refs/crew-push/<nonce>` at <head>, less everything the box's
`refs/remotes/origin/*` and `refs/remotes/fork/*` hold (the bytes git push
would send). An empty file says "nothing to send: the head is already in the
host's copy or the fork".

WHAT THE ENGINE DOES, nothing taken on the box's word:

  0. At the bus's judge (check=): the switch, and the request's form.
  1. On its pool (ghread.Reads: per box at most MAX_QUEUED waiting, one
     running, RATE_MAX a RATE_WINDOW_S; past either a refusal through the
     bus's reply): the member's credential (its own pool entry, the roster's
     creds=gh:<name>), its repository (the fleet's, member_repos), the host's
     copy of it (mirrors/<this fleet>/<owner>/<name>.git), and its FORK,
     resolved here with that credential — `<login>/<name>` when it is a fork
     of the repository, else the one fork of it the login owns — never the
     box's crew.fork-repository.
  2. Takes the bundle over the one door into the box (`crew-push.sh --emit
     <nonce>`, as the agent, no login shell), into a file of the host's, at
     most MAX_BUNDLE bytes and EMIT_TIMEOUT_S seconds; the box's stderr is
     never read.
  3. Runs shared/lib/host/push-recv.sh under RUN_TIMEOUT_S, its stdout cut at
     64 KiB: a scratch clone of the host's copy (never the copy itself), the
     bundle verified and fetched into a quarantine ref of this member and this
     ask, the secrets gate (#1006's _wt_push_gate_hits) on exactly the commits
     the fork and the host's copy lack, the ready-PR rule (#981's
     ready-push-check.sh, reading GitHub as the member), the force rule (a
     non-fast-forward only when asked, never to the fork's default branch,
     with a lease on what the host read), then the push to the fork.
  4. Replies on the bus: {"outcome": "pushed", "sha": …} or {"outcome":
     "refused", "gate": …, "reason": …}. A refusal leaves the box's commits
     where they are.

The bus keeps no payload for this type: the event log says a member pushed.
Disabled with the switch: a fleet without HOST_MIRROR=1 refuses every push.
"""

import json
import os
import re
import selectors
import shutil
import subprocess
import tempfile
import threading
import time

from floor import bus, ghread

TYPE = "push"
# Builders push (#1024 rolls out to the builder first); a member of another
# role still pushes from the box until PR 3.
ROLES = ("builder",)
REQUIRED = ("body",)


def _env_int(name, default):
    try:
        return int(os.environ.get(name, "") or default)
    except ValueError:
        return default


MAX_BUNDLE = _env_int("CREW_PUSH_MAX_BYTES", 512 * 1024 * 1024)
EMIT_TIMEOUT_S = _env_int("CREW_PUSH_EMIT_S", 300)
RUN_TIMEOUT_S = _env_int("CREW_PUSH_RUN_S", 600)
MAX_OUT = 64 * 1024
MAX_ERR = 16 * 1024
WORKERS = 2
DELIVERERS = 2
MAX_QUEUED = 4
RATE_MAX = _env_int("CREW_PUSH_RATE_MAX", 30)
FORK_TTL_S = 600
REASON_MAX = 1200

RE_SHA40 = re.compile(r"\A[0-9a-f]{40}\Z")
RE_NONCE = re.compile(r"\A[0-9a-f]{32}\Z")
RE_BOX = re.compile(r"\A[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z")
RE_FLEET = re.compile(r"\A[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")
RE_GATE = re.compile(r"\A[a-z][a-z-]{0,31}\Z")
KEYS = ("branch", "head", "base", "force", "nonce", "repo")

Refused = ghread.Refused


def branch_ok(b):
    """A branch name git takes (check-ref-format's rules) that can never be
    read as a flag, a ref expression or a path outside refs/heads/."""
    if not isinstance(b, str) or not ghread.RE_BRANCH.match(b):
        return False
    if ".." in b or "//" in b or "@{" in b or b.endswith("/") or b.endswith(".") or b == "HEAD":
        return False
    return not any(c.startswith(".") or c.endswith(".lock") or c == "" for c in b.split("/"))


def parse(msg):
    """The ask's typed fields, or Refused."""
    try:
        req = json.loads(msg.get("body") or "")
    except (ValueError, TypeError, RecursionError):
        raise Refused("body must be a JSON object")
    if not isinstance(req, dict):
        raise Refused("body must be a JSON object")
    extra = sorted(set(req) - set(KEYS))
    if extra:
        raise Refused("a push takes no %s" % ", ".join(extra))
    if not branch_ok(req.get("branch")):
        raise Refused("branch is not a branch name this host pushes")
    if not isinstance(req.get("head"), str) or not RE_SHA40.match(req["head"]):
        raise Refused("head must be a full commit id")
    base = req.get("base")
    if base not in (None, "") and not (isinstance(base, str) and RE_SHA40.match(base)):
        raise Refused("base must be a full commit id")
    force = req.get("force", False)
    if not isinstance(force, bool):
        raise Refused("force must be true or false")
    if not isinstance(req.get("nonce"), str) or not RE_NONCE.match(req["nonce"]):
        raise Refused("nonce must be 32 hex digits")
    repo = req.get("repo")
    if repo is not None and not (isinstance(repo, str) and ghread.RE_REPO.match(repo)):
        raise Refused("repo must be OWNER/NAME")
    return {"branch": req["branch"], "head": req["head"], "base": base or "", "force": force,
            "nonce": req["nonce"], "repo": repo}


def check(msg):
    """The bus's judge-time check: the switch and the ask's form."""
    try:
        if not ghread.enabled():
            return "this fleet does not push through the host (HOST_MIRROR is off)"
        parse(msg)
    except Refused as e:
        return str(e)
    return None


# --------------------------------------------------------------------------
# what the host resolves itself
# --------------------------------------------------------------------------

def upstream_of(box, req, config_dir=None):
    repos = ghread.member_repos(box, config_dir)
    if not repos:
        raise Refused("this member works no repository")
    want = req.get("repo")
    if want is None:
        if len(repos) != 1:
            raise Refused("which repository? this member works several")
        return repos[0]
    match = [r for r in repos if r.lower() == want.lower()]
    if not match:
        raise Refused("repository %s is not one of this member's" % want)
    return match[0]


def login_of(token, login, gh=None):
    if login and ghread.RE_LOGIN.match(login):
        return login
    rc, out, _ = (gh or ghread.run_gh)(["api", "--method=GET", "--", "user"], token)
    try:
        got = json.loads(out.decode("utf-8")).get("login") if rc == 0 else None
    except (ValueError, UnicodeDecodeError, AttributeError):
        got = None
    if not isinstance(got, str) or not ghread.RE_LOGIN.match(got):
        raise Refused("the member's pool credential names no GitHub login the host could read")
    return got


def _json_values(raw):
    """Every JSON value in RAW (gh --paginate prints one array a page)."""
    dec, text, pos, out = json.JSONDecoder(), raw.decode("utf-8", "replace"), 0, []
    while True:
        while pos < len(text) and text[pos].isspace():
            pos += 1
        if pos >= len(text):
            return out
        v, pos = dec.raw_decode(text, pos)
        out.append(v)


def _fork_fields(r):
    if not isinstance(r, dict):
        return None
    full = r.get("full_name")
    default = r.get("default_branch")
    if not (isinstance(full, str) and ghread.RE_REPO.match(full) and isinstance(default, str)
            and branch_ok(default)):
        return None
    return full, default


_forks = {}
_forks_lock = threading.Lock()


def fork_of(box, upstream, token, login, gh=None, now=None):
    """(fork, its default branch): the member's fork of UPSTREAM, read from
    GitHub with the member's credential — `<login>/<name>` when it is a fork
    of UPSTREAM, else the only fork of UPSTREAM the login owns. Refused when
    there is none, or more than one. Cached FORK_TTL_S."""
    now = now or time.time()
    key = (box, upstream.lower(), login.lower())
    with _forks_lock:
        hit = _forks.get(key)
        if hit and now - hit[0] < FORK_TTL_S:
            return hit[1]
    run = gh or ghread.run_gh
    name = upstream.split("/", 1)[1]
    found = None
    rc, out, _ = run(["api", "--method=GET", "--", "repos/%s/%s" % (login, name)], token)
    if rc == 0:
        try:
            r = json.loads(out.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            r = None
        if isinstance(r, dict) and r.get("fork") and isinstance(r.get("owner"), dict):
            parents = [(r.get(k) or {}).get("full_name") for k in ("parent", "source")]
            if (str(r["owner"].get("login", "")).lower() == login.lower()
                    and any(isinstance(p, str) and p.lower() == upstream.lower() for p in parents)):
                found = _fork_fields(r)
    if found is None:
        rc, out, _ = run(["api", "--method=GET", "--paginate", "--",
                          "repos/%s/forks?per_page=100" % upstream], token)
        if rc != 0:
            raise Refused("the host could not list the forks of %s as %s" % (upstream, login))
        try:
            pages = _json_values(out)
        except ValueError:
            raise Refused("the host could not read the forks of %s" % upstream)
        mine = [_fork_fields(f) for p in pages if isinstance(p, list) for f in p
                if isinstance(f, dict) and str((f.get("owner") or {}).get("login", "")).lower() == login.lower()]
        mine = [m for m in mine if m]
        if not mine:
            raise Refused("%s owns no fork of %s" % (login, upstream))
        if len(mine) > 1:
            raise Refused("%s owns %d forks of %s; the host will not guess which" % (login, len(mine), upstream))
        found = mine[0]
    if found[0].split("/", 1)[0].lower() != login.lower():
        raise Refused("the fork the host found is not %s's" % login)
    with _forks_lock:
        _forks[key] = (now, found)
    return found


def state_dir():
    from floor import engine
    return engine.host_state_dir()


def fleet_of(config_dir=None):
    from floor.fleets import fleet_id_of
    fid = fleet_id_of(config_dir or ghread._config_dir())
    if not fid or fid == "default" or not RE_FLEET.match(fid):
        raise Refused("this configuration is none of the host's named fleets; the host keeps no copy for it")
    return fid


def mirror_of(upstream, fleet, base=None):
    m = os.path.join(base or state_dir(), "mirrors", fleet, upstream + ".git")
    if not os.path.isfile(os.path.join(m, "HEAD")):
        raise Refused("the host has no copy of %s yet (crew mirror fetch)" % upstream)
    return m


# --------------------------------------------------------------------------
# the bundle, over the one door
# --------------------------------------------------------------------------

EMIT_SCRIPT = 'exec "${DUTY_DIR:-$HOME/duty}/bin/crew-push.sh" --emit "$0"'


def emit_command(box, nonce):
    from floor.boxentry import box_exec
    return box_exec(box, "bash", "--noprofile", "--norc", "-c", EMIT_SCRIPT, nonce)


def _killpg(p):
    try:
        os.killpg(p.pid, 9)
    except OSError:
        pass
    try:
        p.wait(5)
    except subprocess.TimeoutExpired:
        pass


def take_bundle(box, nonce, dest, command=None, cap=None, timeout=None):
    """The box's bundle into DEST (a host path): its size, or Refused. At most
    CAP bytes and TIMEOUT seconds; past either the exec is killed. Only its
    stdout is read, into the file; its stderr is never read."""
    cap = MAX_BUNDLE if cap is None else cap
    timeout = EMIT_TIMEOUT_S if timeout is None else timeout
    argv = (command or emit_command)(box, nonce)
    try:
        p = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError as e:
        raise Refused("the host could not reach the box for the bundle: %s" % type(e).__name__)
    end, size = time.time() + timeout, 0
    try:
        with open(dest, "wb") as f, selectors.DefaultSelector() as sel:
            sel.register(p.stdout, selectors.EVENT_READ)
            while True:
                left = end - time.time()
                if left <= 0:
                    raise Refused("the box did not hand over its bundle within %ds" % timeout)
                if not sel.select(min(left, 5)):
                    continue
                chunk = p.stdout.read1(1 << 20)
                if not chunk:
                    break
                size += len(chunk)
                if size > cap:
                    raise Refused("the bundle is past %d MiB, the most a push may send" % max(1, cap >> 20))
                f.write(chunk)
        try:
            rc = p.wait(max(1, end - time.time()))
        except subprocess.TimeoutExpired:
            raise Refused("the box did not hand over its bundle within %ds" % timeout)
    finally:
        if p.poll() is None:
            _killpg(p)
    if rc == 3:
        raise Refused("the box has no bundle for this push (posted by hand, or already taken)")
    if rc != 0:
        raise Refused("the box could not hand over its bundle (rc %d)" % rc)
    return size


# --------------------------------------------------------------------------
# the host's half: push-recv.sh
# --------------------------------------------------------------------------

def recv_script():
    from floor import CREW_ROOT
    return os.path.join(CREW_ROOT, "shared", "lib", "host", "push-recv.sh")


def recv_env(token, work, config_dir=None):
    gh_config = os.path.join(work, "gh-config")
    os.makedirs(gh_config, exist_ok=True)
    return {"PATH": os.environ.get("CREW_PUSH_PATH") or "/usr/local/bin:/usr/bin:/bin",
            "HOME": work, "TMPDIR": work, "LANG": "C.UTF-8", "LC_ALL": "C",
            "CREW_PUSH_TOKEN": token, "GH_TOKEN": token, "GH_HOST": "github.com",
            "GH_CONFIG_DIR": gh_config, "GH_PROMPT_DISABLED": "1", "GH_NO_UPDATE_NOTIFIER": "1",
            "GH_PAGER": "cat", "NO_COLOR": "1", "GIT_TERMINAL_PROMPT": "0",
            "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null",
            "CREW_PUSH_GITHUB": os.environ.get("CREW_PUSH_GITHUB") or "https://github.com",
            "PUSH_GATE_ALLOW_NAMES": ghread._conf_value("PUSH_GATE_ALLOW_NAMES", config_dir),
            "READY_PUSH_RECHECK_SECONDS": os.environ.get("CREW_PUSH_READY_RECHECK_S", "3")}


RE_PUSHED = re.compile(r"\Apushed ([0-9a-f]{40})\Z")
RE_REFUSED = re.compile(r"\Arefused ([a-z][a-z-]{0,31}): (.{1,4000})\Z")


def run_recv(argv, env, timeout=None):
    """(outcome, sha-or-gate, reason) of push-recv.sh ARGV: its last line."""
    timeout = RUN_TIMEOUT_S if timeout is None else timeout
    try:
        p = subprocess.Popen(argv, cwd=env["HOME"], env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, start_new_session=True)
    except OSError as e:
        return "refused", "host", "the host's push could not start: %s" % type(e).__name__
    out, err, over = [], [], threading.Event()
    readers = [threading.Thread(target=ghread._read_capped, args=(p.stdout, MAX_OUT, out, over, p), daemon=True),
               threading.Thread(target=ghread._read_head, args=(p.stderr, MAX_ERR, err), daemon=True)]
    for r in readers:
        r.start()
    try:
        p.wait(timeout)
    except subprocess.TimeoutExpired:
        _killpg(p)
        return "refused", "time", "the host's push did not finish within %ds" % timeout
    for r in readers:
        r.join(5)
    lines = [ln for ln in b"".join(out).decode("utf-8", "replace").splitlines() if ln.strip()]
    last = lines[-1] if lines else ""
    m = RE_PUSHED.match(last)
    if m and p.returncode == 0:
        return "pushed", m.group(1), ""
    m = RE_REFUSED.match(last)
    if m:
        return "refused", m.group(1), m.group(2)
    tail = b"".join(err).decode("utf-8", "replace").strip().splitlines()[-1:] or [""]
    bus._log("push: push-recv.sh ended rc %s without a verdict: %s" % (p.returncode, tail[0][:200]))
    return "refused", "host", "the host's push failed without a verdict (rc %s)" % p.returncode


def reply_body(msg_id, outcome, sha="", gate="", reason=""):
    body = {"re": msg_id, "type": TYPE, "outcome": outcome, "at": bus.fleet_store.now_iso()}
    if sha:
        body["sha"] = sha
    if gate:
        body["gate"] = gate
    if reason:
        body["reason"] = reason[:REASON_MAX]
    text = json.dumps(body, sort_keys=True)
    while not bus.reply_fits(text) and body.get("reason"):
        body["reason"] = body["reason"][:len(body["reason"]) // 2]
        text = json.dumps(body, sort_keys=True)
    return text


def answer(box, msg_id, msg, config_dir=None, roster=None, gh=None, command=None, mirror_base=None,
           fleet=None, script=None, keep=None):
    """("answer", 0, reply-json bytes, b"") whatever the outcome, or
    ("refuse", why) for an ask the host would not take up. Never raises."""
    work = None
    try:
        if not ghread.enabled(config_dir):
            raise Refused("this fleet does not push through the host (HOST_MIRROR is off)")
        if not RE_BOX.match(box or "") or not bus.MSG_ID_RE.match(msg_id or ""):
            raise Refused("the host will not name a scratch for this box or id")
        req = parse(msg)
        token, login = ghread.credential_of(box, config_dir, roster)
        login = login_of(token, login, gh)
        upstream = upstream_of(box, req, config_dir)
        fid = fleet or fleet_of(config_dir)
        mirror = mirror_of(upstream, fid, mirror_base)
        fork, default = fork_of(box, upstream, token, login, gh)
        if req["branch"] == default:
            raise Refused("%s is the fork's default branch; push a branch of your own" % default)
        parent = os.path.join(mirror_base or state_dir(), "pushes", fid)
        os.makedirs(parent, exist_ok=True)
        work = tempfile.mkdtemp(prefix="push.", dir=parent)
        bundle = os.path.join(work, "in.bundle")
        size = take_bundle(box, req["nonce"], bundle, command)
        argv = ["bash", script or recv_script(), mirror, work, bundle, box, msg_id, upstream, fork, default,
                req["branch"], req["head"], req["base"] or "-", "1" if req["force"] else "0", str(size)]
        t0 = time.time()
        outcome, what, reason = run_recv(argv, recv_env(token, work, config_dir))
        bus._log("%s: push %s %s:%s %s %s (%d bytes, %.1fs)" % (
            box, msg_id, fork, req["branch"], outcome, what, size, time.time() - t0))
        if outcome == "pushed":
            return ("answer", 0, reply_body(msg_id, "pushed", sha=what).encode(), b"")
        return ("answer", 0, reply_body(msg_id, "refused", gate=what, reason=reason).encode(), b"")
    except Refused as e:
        return ("answer", 0, reply_body(msg_id, "refused", gate="host", reason=str(e)).encode(), b"")
    except Exception as e:                                  # noqa: BLE001
        return ("answer", 0, reply_body(msg_id, "refused", gate="host",
                                        reason="the host could not push: %s" % type(e).__name__).encode(), b"")
    finally:
        if work and not keep:
            shutil.rmtree(work, ignore_errors=True)


def deliver(box, msg_id, rc, out, err):
    """The answer is a bus reply: no exec into the box."""
    bus.reply(box, msg_id + ".reply", out.decode("utf-8"))
    return True


def refuse(box, msg_id, why):
    bus.reply(box, msg_id + ".reply", reply_body(msg_id, "refused", gate="host", reason=why))


_pool = None
_pool_lock = threading.Lock()


def register():
    bus.register_type(TYPE, ROLES, REQUIRED, check=check, payload=False)


def pool():
    global _pool
    with _pool_lock:
        if _pool is None:
            _pool = ghread.Reads(run=lambda box, mid, msg: answer(box, mid, msg), deliver_fn=deliver,
                                 refuse=refuse, workers=WORKERS, deliverers=DELIVERERS,
                                 max_queued=MAX_QUEUED, rate_max=RATE_MAX, name="push", what="pushes")
    return _pool


def on_box_down(box):
    if _pool is not None:
        _pool.forget(box)


def on_message(box, mtype, msg, msg_id=None, pushes=None):
    if mtype != TYPE or not msg_id:
        return
    (pushes or pool()).submit(box, msg_id, msg)
