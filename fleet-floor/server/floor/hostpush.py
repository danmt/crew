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
     Then it asks the HOST's push scheduler (floor/pushsched.py, #1024 PR
     3a) for a slot, with what is left of the box's own wait (the ask's
     wait_s, CREW_PUSH_WAIT_S in the box): the scheduler admits it with a
     bound fixed now, or refuses it at once ("busy": nothing was pushed). No
     ask is dropped for its wait once admitted (N5). It holds the slot's lock
     (pushes/.slots/<slot>) for the push's whole life and hands it to
     push-recv.sh, which runs under `timeout -k`.
  2. Takes the bundle over the one door into the box (`crew-push.sh --emit
     <nonce>`, as the agent, no login shell), into a file of the host's, at
     most MAX_BUNDLE bytes and EMIT_TIMEOUT_S seconds, and at EMIT_MIN_RATE
     bytes a second after EMIT_GRACE_S (a box that trickles is cut off); the
     box's stderr is never read.
  3. Runs shared/lib/host/push-recv.sh under a deadline that grows with the
     bundle (RUN_BASE_S, plus a second a MiB, at most RUN_TIMEOUT_S) and a
     memory cap (MEM_MB: a systemd scope's MemoryMax where the host has one,
     and `ulimit -v` on every git step in any case; killed for it is
     `refused size`), its stdout cut at 64 KiB: a scratch clone of the
     host's copy (never the copy itself), every object's expanded size read
     before git reads the pack (bundle-scan.py: one past MAX_OBJECT, or all
     past MAX_EXPANDED, is `refused size`), the bundle verified and fetched
     into a quarantine ref of this member and this ask, the secrets gate
     (#1006's _wt_push_gate_hits) on exactly the commits
     the fork and the host's copy lack, the ready-PR rule (#981's
     ready-push-check.sh, reading GitHub as the member), the force rule (a
     non-fast-forward only when asked, never to the fork's default branch,
     with a lease on what the host read), then the push to the fork.
  4. Replies on the bus: {"outcome": "pushed", "sha": …} or {"outcome":
     "refused", "gate": …, "reason": …}. A refusal leaves the box's commits
     where they are. A `secrets` refusal is recorded by the HOST too, as the
     box's `PUSH REFUSED check=host-secrets` duty_log line in the floor's
     store (the sentinel's push-refused), so a box cannot hide one.

Turns are the host's (floor/pushsched.py): FAST fast slots and LONG long
slots, host-wide, SC3 with a guaranteed fast slot per fleet. The lane is the
size the ask says (the box made its bundle before it asked): up to
FAST_BYTES starts fast, from any role (P-A); past it, long. A fast run has
FAST_S for its host work before its push to GitHub begins and RUN_FAST in
all; one cut at FAST_S before that, or whose bundle is past FAST_BYTES (a
size the ask did not say: a strike), is moved to the long lane by the
scheduler, on the same connection, or answered `long` when the long lane
cannot start it within the box's wait (the box asks again as a long push).
A hand-over cut short is the box's own pace, its `time`, penalised (round
5, L4). A fast run whose push to GitHub passes the total cap is killed
mid-push and answered `unknown`, with no penalty; the box's re-run
re-attaches (crew-push.sh's pending record). A push that landed is never
penalised for its length. Every member role pushes through the host (N1).

DISK: each push under way holds PUSH_DISK of the host's state disk (the
bundle, its fetch into the scratch, the fork's fetch, the gate's two
scratch files): 2 GiB with the default caps. A push is taken only while
MIN_FREE (512 MiB) is left beside every hold, so one push needs 2.5 GiB
free and WORKERS at once 6.5 GiB; short of it the push is refused `host`
("push again later"), with no penalty. The secrets gate's scratch caps
what one push may add: about 250 MiB of new text; an honest push past it is
refused `size` (penalised as any cap) and is split, or the operator raises
CREW_PUSH_GATE_DISK (r6, L5). Each push's scratch is
<state>/pushes/<fleet>/push.*, locked by its floor for its life
(work/.owner, flock): a floor's start removes only the scratches no live
floor holds (round 5, L2). Both take the fleet's sweep lock
(pushes/<fleet>/.sweep.lock) for at most SWEEP_LOCK_WAIT_S: a push past it
is refused `busy`, with no penalty (r6, L4).

The bus keeps no payload for this type: the event log says a member pushed.
Disabled with the switch: a fleet without HOST_MIRROR=1 refuses every push.
"""

import fcntl
import json
import os
import re
import selectors
import shutil
import subprocess
import tempfile
import threading
import time

from floor import bus, ghread, pushsched

TYPE = "push"
# Every member role has a fork remote, so every role pushes through the host
# (#1024 PR 3a, N1), and a small push from any role starts fast (P-A).
ROLES = ghread.ROLES
REQUIRED = ("body",)


def _env_int(name, default):
    try:
        return int(os.environ.get(name, "") or default)
    except ValueError:
        return default


MAX_BUNDLE = _env_int("CREW_PUSH_MAX_BYTES", 512 * 1024 * 1024)
# One object, expanded (GitHub's own file limit), and all of them.
MAX_OBJECT = _env_int("CREW_PUSH_MAX_OBJECT", 100 * 1024 * 1024)
MAX_EXPANDED = _env_int("CREW_PUSH_MAX_EXPANDED", MAX_BUNDLE)
MEM_MB = _env_int("CREW_PUSH_MEM_MB", 2048)
EMIT_TIMEOUT_S = _env_int("CREW_PUSH_EMIT_S", 120)
EMIT_GRACE_S = 5
# A hand-over that fails after holding the worker this long is the box's
# `time`, penalised like a trickle cut off (round 3, M3).
EMIT_HELD_S = 30
EMIT_MIN_RATE = _env_int("CREW_PUSH_EMIT_MIN_RATE", 1024 * 1024)
RUN_BASE_S = 120
RUN_TIMEOUT_S = _env_int("CREW_PUSH_RUN_S", 600)
# What push-recv.sh may fetch from the fork (its branch, the commits the
# bundle builds on), at most, on the host's disk (round 3, M2).
MAX_FETCH = _env_int("CREW_PUSH_MAX_FETCH", MAX_BUNDLE)
# What the secrets gate may read (push-recv.sh's budget), and what each file
# of its own scratch may hold (`ulimit -f`; past it, `refused size`: round 4,
# H1). The gate writes out each added line once (none too short to hold a
# token) and each file's name once, so a push of up to about 250 MiB of new
# text passes; past it, `refused size`, penalised as any cap is (r6, L5): an
# honest push that large is split, or the operator raises
# CREW_PUSH_GATE_DISK in the floor's environment (PUSH_DISK grows by twice
# the raise). Its scratch is at most two such
# files at once: what it reads out of the commits, and its stderr (the
# upstream's fetch goes to the copy; no line goes through a temporary file:
# round 5, L3).
GATE_BYTES = _env_int("CREW_PUSH_GATE_BYTES", 1024 * 1024 * 1024)
GATE_DISK = _env_int("CREW_PUSH_GATE_DISK", 256 * 1024 * 1024)
# What one push may write: the bundle, the scratch's fetch of it (`ulimit
# -f` at MAX_BUNDLE: round 4, L2), the fetch from the fork, and the gate's
# scratch. Each push under way holds that much of the disk (reserved, not
# only checked: round 3); a push is taken only while the free disk, less
# every reservation, still leaves MIN_FREE once it holds its own; a push
# under way is charged only what it may still write (what it wrote is out of
# the free disk already). With the defaults that is 2 GiB a push, so the
# host's state disk needs 2.5 GiB free for one push at a time and 8.5 GiB
# for the host's four slots (pushsched: FAST + LONG); short of it, the
# scheduler leaves the slot idle (an exception to its bound, logged) until
# the disk frees, never penalised.
PUSH_DISK = 2 * MAX_BUNDLE + MAX_FETCH + 2 * GATE_DISK
MIN_FREE = _env_int("CREW_PUSH_MIN_FREE", MAX_BUNDLE)
MAX_OUT = 64 * 1024
MAX_ERR = 16 * 1024
# Pool threads: each holds one box's ask while it waits for the host's
# scheduler, one per box at once (ghread.MAX_RUNNING).
WORKERS = 32
# A push that ends in a cap (time, size, the gate's budget, unknown), or that
# ran past LONG_S and was refused, is a strike for its box in the
# scheduler's over order (round 2, M-B) — never a cut the scheduler moved
# (round 3, M3), nor a push that landed (round 4, M1).
LONG_S = pushsched.RUN_FAST
PENALIZED = ("time", "size", "unscanned", "unknown")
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
RE_NOT_PRINTABLE = re.compile(r"[^ -~]")
KEYS = ("branch", "head", "base", "force", "nonce", "repo", "wait_s", "size", "long")

Refused = ghread.Refused


class Gated(Refused):
    """A refusal with a gate of its own (time, size, host) for the reply."""

    def __init__(self, gate, why):
        Refused.__init__(self, why)
        self.gate = gate


_disk_lock = threading.Lock()
_disk_held = {}                      # scratch -> bytes it holds of the disk


def hold_disk(parent, key, need=None, free=None):
    """Hold NEED bytes (PUSH_DISK) of PARENT's disk for KEY, or Gated host:
    the free disk, less every push's hold, must leave MIN_FREE."""
    need = PUSH_DISK if need is None else need
    with _disk_lock:
        free = shutil.disk_usage(parent).free if free is None else free
        # What each push under way may still write: what it wrote is out of
        # the free disk already (I-11).
        held = sum(pushsched.unwritten(v, [k], 1) for k, v in _disk_held.items())
        if free - held - need < MIN_FREE:
            bus._log("push refused: %d MiB free under %s, %d MiB held by pushes under way, under the %d MiB"
                     " a push needs and the %d MiB the host keeps" % (
                         free >> 20, parent, held >> 20, need >> 20, MIN_FREE >> 20))
            raise Gated("host", "the host is short of disk for a push just now; push again later")
        _disk_held[key] = need


def free_disk(key):
    with _disk_lock:
        _disk_held.pop(key, None)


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
    # What the box waits for its answer, and its bundle's size: both its own
    # to say (the lane is the size's, P-A; a size it understates is moved
    # at the hand-over, with a strike), both required.
    wait_s = req.get("wait_s")
    if not isinstance(wait_s, int) or isinstance(wait_s, bool) or not (
            pushsched.WAIT_MIN_S <= wait_s <= pushsched.WAIT_MAX_S):
        raise Refused("wait_s must be seconds from %d to %d" % (pushsched.WAIT_MIN_S, pushsched.WAIT_MAX_S))
    size = req.get("size")
    if not isinstance(size, int) or isinstance(size, bool) or size < 0:
        raise Refused("size must be the bundle's bytes")
    if size > MAX_BUNDLE:
        raise Gated("size", "the bundle is %d MiB, past the %d MiB a push may send; nothing was pushed: split it" % (
            size >> 20, MAX_BUNDLE >> 20))
    long = req.get("long", False)
    if not isinstance(long, bool):
        raise Refused("long must be true or false")
    return {"branch": req["branch"], "head": req["head"], "base": base or "", "force": force,
            "nonce": req["nonce"], "repo": repo, "wait_s": wait_s, "size": size, "long": long}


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


def _session_pids(sid):
    """Every process of session SID (start_new_session made the child its
    leader): `timeout` puts each step in a process group of its own, so a
    group kill misses them; a session holds them all (round 2, M-A)."""
    pids = []
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        try:
            with open("/proc/%s/stat" % d, "rb") as f:
                st = f.read()
        except OSError:
            continue
        # pid (comm) state ppid pgrp session …: comm may hold spaces and parens.
        rest = st[st.rfind(b")") + 2:].split()
        if len(rest) > 3 and rest[3] == str(sid).encode() and rest[0] != b"Z":
            pids.append(int(d))
    return pids


def _kill_session(sid, wait_s=10):
    """Kill every process of session SID, until none is left (at most
    WAIT_S); True when none is."""
    end = time.monotonic() + wait_s
    while True:
        pids = _session_pids(sid)
        if not pids:
            return True
        for pid in pids:
            try:
                os.kill(pid, 9)
            except OSError:
                pass
        if time.monotonic() > end:
            return False
        time.sleep(0.05)


def _killpg(p):
    try:
        os.killpg(p.pid, 9)
    except OSError:
        pass
    try:
        p.wait(5)
    except subprocess.TimeoutExpired:
        pass
    _kill_session(p.pid)


def take_bundle(box, nonce, dest, command=None, cap=None, timeout=None, min_rate=None, grace=None):
    """The box's bundle into DEST (a host path): its size, or Refused. At most
    CAP bytes and TIMEOUT seconds, and MIN_RATE bytes a second on average
    after GRACE seconds; past any, the exec is killed. Only its stdout is
    read, into the file; its stderr is never read. Timed on
    time.monotonic(): a wall-clock step neither cuts an honest hand-over
    short (a `time` strike) nor stretches it (round 2, N-1)."""
    cap = MAX_BUNDLE if cap is None else cap
    timeout = EMIT_TIMEOUT_S if timeout is None else timeout
    min_rate = EMIT_MIN_RATE if min_rate is None else min_rate
    grace = EMIT_GRACE_S if grace is None else grace
    argv = (command or emit_command)(box, nonce)
    try:
        p = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError as e:
        raise Refused("the host could not reach the box for the bundle: %s" % type(e).__name__)
    start = time.monotonic()
    end, size = start + timeout, 0
    try:
        with open(dest, "wb") as f, selectors.DefaultSelector() as sel:
            sel.register(p.stdout, selectors.EVENT_READ)
            while True:
                now = time.monotonic()
                left = end - now
                if left <= 0:
                    raise Gated("time", "the box did not hand over its bundle within %ds" % timeout)
                # A box that trickles holds a worker: past the grace, at least
                # MIN_RATE a second on average, or it is cut off.
                if now - start > grace and size < (now - start - grace) * min_rate:
                    raise Gated("time", "the box handed over its bundle slower than %d KiB/s" % max(1, min_rate >> 10))
                if not sel.select(min(left, 1)):
                    continue
                chunk = p.stdout.read1(1 << 20)
                if not chunk:
                    break
                size += len(chunk)
                if size > cap:
                    raise Gated("size", "the bundle is past %d MiB, the most a push may send" % max(1, cap >> 20))
                f.write(chunk)
        try:
            rc = p.wait(max(1, end - time.monotonic()))
        except subprocess.TimeoutExpired:
            raise Gated("time", "the box did not hand over its bundle within %ds" % timeout)
    finally:
        if p.poll() is None:
            _killpg(p)
    held = time.monotonic() - start
    if rc != 0 and held > EMIT_HELD_S:
        # It held the worker, then handed over nothing: the box's pace.
        raise Gated("time", "the box held the host's worker %ds, then handed over no bundle (rc %d)" % (held, rc))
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
            "READY_PUSH_RECHECK_SECONDS": os.environ.get("CREW_PUSH_READY_RECHECK_S", "3"),
            "CREW_PUSH_MAX_OBJECT": str(MAX_OBJECT), "CREW_PUSH_MAX_EXPANDED": str(MAX_EXPANDED),
            "CREW_PUSH_MAX_FETCH": str(MAX_FETCH), "CREW_PUSH_MEM_MB": str(MEM_MB),
            "CREW_PUSH_MAX_BYTES": str(MAX_BUNDLE), "CREW_PUSH_GATE_BYTES": str(GATE_BYTES),
            "CREW_PUSH_GATE_DISK": str(GATE_DISK)}


# The memory cap over the whole of push-recv.sh, where the host can give one:
# a transient systemd scope with MemoryMax (gh, a Go program, does not run
# under `ulimit -v`; push-recv.sh caps every git step that way itself).
_scope = None
_scope_lock = threading.Lock()


def scope_prefix(mem_mb=None):
    """systemd-run's argv for a memory-capped scope, or [] where there is none
    (probed once; CREW_PUSH_MEM_SCOPE=0 turns it off)."""
    global _scope
    with _scope_lock:
        if _scope is None:
            _scope = False
            why = "turned off (CREW_PUSH_MEM_SCOPE=0)"
            if os.environ.get("CREW_PUSH_MEM_SCOPE", "1") != "0":
                why = "no systemd-run"
                if shutil.which("systemd-run"):
                    _scope, why = _probe_scope()
            if not _scope:
                bus._log("push: no memory-capped scope for pushes (%s); every git step is still under"
                         " `ulimit -v` %d MiB" % (why, MEM_MB))
        if not _scope:
            return []
    return ["systemd-run", "--user", "--scope", "--quiet", "--collect",
            "-p", "MemoryMax=%dM" % (mem_mb or MEM_MB), "-p", "MemorySwapMax=0", "--"]


# The probe: a scope whose MemoryMax the kernel holds it to, read back from
# its own cgroup (the memory controller delegated to the user manager).
PROBE_SCRIPT = 'cat "/sys/fs/cgroup$(sed -n "s/^0:://p" /proc/self/cgroup)/memory.max"'


def _probe_scope():
    """(usable, why not): a user scope with MemoryMax, held by the kernel."""
    probe = ["systemd-run", "--user", "--scope", "--quiet", "--collect", "-p", "MemoryMax=64M",
             "-p", "MemorySwapMax=0", "--", "sh", "-c", PROBE_SCRIPT]
    try:
        p = subprocess.run(probe, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                           timeout=10)
    except (OSError, subprocess.SubprocessError) as e:
        return False, "systemd-run failed: %s" % type(e).__name__
    if p.returncode != 0:
        return False, "no user manager to run a scope (rc %d)" % p.returncode
    if p.stdout.strip() != str(64 * 1024 * 1024).encode():
        return False, "the scope's memory controller does not hold MemoryMax"
    return True, ""


def scope_env():
    """What systemd-run needs to reach the user manager."""
    return {k: os.environ[k] for k in ("XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS") if os.environ.get(k)}


def run_deadline(size):
    """push-recv.sh's deadline for a bundle of SIZE bytes: the work grows with
    it, and a small bundle (a bomb is one) gets no more than RUN_BASE_S."""
    return min(RUN_TIMEOUT_S, RUN_BASE_S + size // (1024 * 1024))


RE_PUSHED = re.compile(r"\Apushed ([0-9a-f]{40})\Z")
RE_REFUSED = re.compile(r"\Arefused ([a-z][a-z-]{0,31}): ([ -~]{1,4000})\Z")
RE_OOM = re.compile(rb"out of memory|cannot allocate memory|malloc failed|xmalloc|memoryerror", re.I)


UNKNOWN = ("the host's push to GitHub had started when it was stopped (%ds): whether it landed is unknown."
           " Check the fork (git fetch fork; git log fork/<branch>) before pushing again")


def printable(text):
    """TEXT as one line of printable ASCII: nothing in a reason can make a
    line of its own, here or in the box."""
    return RE_NOT_PRINTABLE.sub("?", text)


def _err_log(work):
    """push-recv.sh's own stderr log (WORK/recv.err): its last 64 KiB."""
    try:
        with open(os.path.join(work, "recv.err"), "rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - 65536))
            return f.read()
    except OSError:
        return b""


def run_recv(argv, env, timeout=None, fired=None, pre_s=None, pass_fds=()):
    """(outcome, sha-or-gate, reason) of push-recv.sh ARGV: its last line,
    split on newlines alone (never str.splitlines, which splits on \\r,
    \\x0b, \\x1c-\\x1e, \\x85 and U+2028 too), and only with exit 0. Killed
    (a memory cap's kill) or out of memory is `refused size`. When TIMEOUT
    stopped it, True is appended to the list FIRED. PRE_S: when the run has
    not begun its push to GitHub ($WORK/pushing) by then, it is stopped and
    ("cut", "", "") answered: the scheduler moves it to the long lane.
    PASS_FDS (the slot's lock) are inherited by the run, and held as long
    as any of it runs."""
    timeout = RUN_TIMEOUT_S if timeout is None else timeout
    try:
        p = subprocess.Popen(argv, cwd=env["HOME"], env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, start_new_session=True, pass_fds=tuple(pass_fds))
    except OSError as e:
        return "refused", "host", "the host's push could not start: %s" % type(e).__name__
    out, err, over = [], [], threading.Event()
    readers = [threading.Thread(target=ghread._read_capped, args=(p.stdout, MAX_OUT, out, over, p), daemon=True),
               threading.Thread(target=ghread._read_head, args=(p.stderr, MAX_ERR, err), daemon=True)]
    for r in readers:
        r.start()
    pushing = os.path.join(env.get("HOME", ""), "pushing")
    end = time.monotonic() + timeout
    try:
        if pre_s is not None and pre_s < timeout:
            try:
                p.wait(pre_s)
            except subprocess.TimeoutExpired:
                if not os.path.exists(pushing):
                    _killpg(p)
                    # It may have begun its push between the look and the kill.
                    if os.path.exists(pushing):
                        if fired is not None:
                            fired.append(True)
                        return "refused", "unknown", UNKNOWN % int(pre_s)
                    return "cut", "", ""
        p.wait(max(0, end - time.monotonic()))
    except subprocess.TimeoutExpired:
        _killpg(p)
        if fired is not None:
            fired.append(True)
        if os.path.exists(pushing):
            return "refused", "unknown", UNKNOWN % timeout
        return "refused", "time", "the host's push did not finish within %ds" % timeout
    # Whatever the script left running (a step it did not wait for) goes now,
    # before the floor removes the scratch under it.
    _kill_session(p.pid)
    for r in readers:
        r.join(5)
    lines = [ln for ln in b"".join(out).split(b"\n") if ln.strip()]
    last = printable(lines[-1].decode("utf-8", "replace")) if lines else ""
    if p.returncode == 0:
        m = RE_PUSHED.match(last)
        if m:
            return "pushed", m.group(1), ""
        m = RE_REFUSED.match(last)
        if m:
            return "refused", m.group(1), m.group(2)
    errs = b"".join(err) + _err_log(env.get("HOME", ""))
    if os.path.exists(pushing):
        return "refused", "unknown", UNKNOWN % timeout
    if p.returncode in (-9, 137) or RE_OOM.search(errs):
        return "refused", "size", "the push ran out of the memory the host gives it (%d MiB)" % MEM_MB
    tail = errs.decode("utf-8", "replace").strip().split("\n")[-1:] or [""]
    bus._log("push: push-recv.sh ended rc %s without a verdict: %s" % (p.returncode, printable(tail[0][:200])))
    return "refused", "host", "the host's push failed without a verdict (rc %s)" % p.returncode


def reply_body(msg_id, outcome, sha="", gate="", reason=""):
    body = {"re": msg_id, "type": TYPE, "outcome": outcome, "at": bus.fleet_store.now_iso()}
    if sha:
        body["sha"] = sha
    if gate:
        body["gate"] = gate
    if reason:
        body["reason"] = printable(reason)[:REASON_MAX]
    text = json.dumps(body, sort_keys=True)
    while not bus.reply_fits(text) and body.get("reason"):
        body["reason"] = body["reason"][:len(body["reason"]) // 2]
        text = json.dumps(body, sort_keys=True)
    return text


def _refused(msg_id, gate, reason):
    return ("answer", 0, reply_body(msg_id, "refused", gate=gate, reason=reason).encode(), b"")


def answer(box, msg_id, msg, config_dir=None, roster=None, gh=None, command=None, mirror_base=None,
           fleet=None, script=None, keep=None, cap_s=None, cut=None, fast_s=None, fast_bytes=None, sched=None):
    """("answer", 0, reply-json bytes, b"") whatever the outcome. Never
    raises.

    SCHED (a pushsched.Client: the floor's own run, run_pooled): the push
    waits for the host scheduler's grant, with what is left of the box's
    wait and the size it says, and runs in the lane it is granted; a run the
    fast lane cuts is moved by the scheduler and granted again on the same
    connection, or answered `long` (the box asks again as a long push). It
    waits no longer than the box does: the scheduler grants nothing past
    the ask's last start (I-6).
    Without SCHED (the suites), one run: CAP_S the most the bundle and the
    checks may take together; FAST_S the most before the push to GitHub
    begins, past which ("move", why) is answered; FAST_BYTES the most a
    bundle may be. When CAP_S stopped push-recv.sh after its push to GitHub
    began, True is appended to the list CUT (no penalty)."""
    t_in = time.monotonic()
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
        ctx = {"box": box, "msg_id": msg_id, "req": req, "token": token, "upstream": upstream, "fork": fork,
               "default": default, "mirror": mirror, "parent": parent, "command": command, "script": script,
               "keep": keep, "config_dir": config_dir}
        if sched is None:
            kind, res, flags = _attempt(ctx, cap_s=cap_s, fast_s=fast_s, fast_bytes=fast_bytes)
            if flags["cut"] and cut is not None:
                cut.append(True)
            return ("move", res) if kind == "move" else res
        # What is left of the box's own wait, from the bus's accepting the ask.
        waited = max(0.0, t_in - (msg.get(ACCEPTED) or t_in))
        left = int(req["wait_s"] - waited - (time.monotonic() - t_in))
        # Nothing left of it: the box has stopped waiting. Anything left is the
        # scheduler's to admit or refuse (its bound, the hold, the margin).
        if left <= 0:
            raise Refused("the push reached the host's scheduler after the box's wait was over; nothing was"
                          " pushed: push again")
        sched.want(box, left, size=req["size"], long=req["long"])
        end = time.monotonic() + left
        while True:
            g = sched.grant(max(1, end - time.monotonic()))
            fd = pushsched.take_slot(g.get("slot_path") or pushsched.slot_path(g["slot"]))
            if fd is None:
                sched.orphan()
                continue
            try:
                kind, res, flags = _attempt(ctx, cap_s=g.get("cap_s") or None, fast_s=g.get("fast_s") or None,
                                            fast_bytes=g.get("fast_bytes") or None, slot_fd=fd,
                                            on_scratch=sched.scratch)
            finally:
                os.close(fd)
            if kind == "move":
                bus._log("%s: push %s moved to the long lane: %s" % (box, msg_id, res))
                # A bundle bigger than the box said is its own doing: a strike.
                sched.done(cut=True, penalize=flags["lied"])
                continue
            long_s = LONG_S if g.get("lane") == "F" else pushsched.RUN_MAX
            sched.done(penalize=not flags["cut"] and should_penalize(gate_of(res), flags["seconds"], long_s))
            return res
    except pushsched.Refuse as e:
        return _refused(msg_id, e.gate, e.reason)
    except Refused as e:
        return _refused(msg_id, getattr(e, "gate", "host"), str(e))
    except Exception as e:                                  # noqa: BLE001
        return _refused(msg_id, "host", "the host could not push: %s" % type(e).__name__)


def _attempt(ctx, cap_s=None, fast_s=None, fast_bytes=None, slot_fd=None, on_scratch=None):
    """One run of a push in a slot: ("answer", result, flags) or ("move",
    why, flags) when the fast lane cut it before its push to GitHub began.
    flags: cut (the cap stopped it after its push began: no penalty),
    lied (its bundle was bigger than the ask said), seconds (the run's
    length). ON_SCRATCH(path): told the run's scratch once it is made.
    Timed on time.monotonic(), as the scheduler is: a wall-clock step
    never holds a slot past its cap, nor cuts a run short (N-1)."""
    box, msg_id, req = ctx["box"], ctx["msg_id"], ctx["req"]
    work = owner = None
    t_start = time.monotonic()
    flags = {"cut": False, "lied": False, "seconds": 0.0}
    try:
        work, owner = own_scratch(ctx["parent"])
        if on_scratch is not None:
            on_scratch(work)
        hold_disk(ctx["parent"], work)
        bundle = os.path.join(work, "in.bundle")
        lim = fast_s or cap_s
        emit_s = EMIT_TIMEOUT_S if lim is None else max(5, min(EMIT_TIMEOUT_S, lim - (time.monotonic() - t_start)))
        # A hand-over late in a slot is the box's `time`, penalised: never
        # moved, or a box that stalls it buys the long lane (round 5, L4).
        # In the fast lane it stops past FAST_BYTES: the rest is the long
        # lane's to take.
        fast_cap = fast_bytes if fast_bytes and fast_bytes < MAX_BUNDLE else None
        try:
            size = take_bundle(box, req["nonce"], bundle, ctx["command"], timeout=emit_s, cap=fast_cap)
        except Gated as e:
            if fast_cap is None or e.gate != "size":
                raise
            size = fast_cap + 1
        if fast_bytes and size > fast_bytes:
            flags["lied"] = size > req.get("size", size)
            return ("move", "its bundle is past the fast lane's %d MiB%s" % (
                fast_bytes >> 20, " (the ask said %d bytes)" % req["size"] if flags["lied"] else ""), flags)
        full_s = run_s = run_deadline(size)
        if cap_s is not None:
            run_s = max(5, min(run_s, int(cap_s - (time.monotonic() - t_start))))
        pre_s = None if fast_s is None else max(1, int(fast_s - (time.monotonic() - t_start)))
        argv = ["bash", ctx["script"] or recv_script(), ctx["mirror"], work, bundle, box, msg_id, ctx["upstream"],
                ctx["fork"], ctx["default"], req["branch"], req["head"], req["base"] or "-",
                "1" if req["force"] else "0", str(size)]
        if slot_fd is not None:
            # Self-bounded whatever happens to the floor: the slot's lock
            # lives exactly as long as the run (N3, C2).
            argv = ["timeout", "-k", str(pushsched.KILL_GRACE_S), str(run_s + pushsched.TIMEOUT_SLACK_S)] + argv
        t0 = time.monotonic()
        env = recv_env(ctx["token"], work, ctx["config_dir"])
        prefix = scope_prefix()
        if prefix:
            env.update(scope_env())
        fired = []
        outcome, what, reason = run_recv(prefix + argv, env, run_s, fired=fired, pre_s=pre_s,
                                         pass_fds=() if slot_fd is None else (slot_fd,))
        if outcome == "cut":
            return ("move", "the host's work took past %ds before its push to GitHub began" % fast_s, flags)
        # The slot's cap, when it is what fired (never the run's own
        # deadline, never push-recv.sh's own `refused unknown`: round 4, L1):
        # the host's, never the box's fault, so no strike (C2).
        if fired and run_s < full_s:
            flags["cut"] = True
        bus._log("%s: push %s %s:%s %s %s (%d bytes, %.1fs)" % (
            box, msg_id, ctx["fork"], req["branch"], outcome, what, size, time.monotonic() - t0))
        if outcome == "refused" and what == "secrets":
            record_refusal(box, reason)
        if outcome == "pushed":
            return ("answer", ("answer", 0, reply_body(msg_id, "pushed", sha=what).encode(), b""), flags)
        return ("answer", _refused(msg_id, what, reason), flags)
    except Refused as e:
        return ("answer", _refused(msg_id, getattr(e, "gate", "host"), str(e)), flags)
    finally:
        flags["seconds"] = time.monotonic() - t_start
        if work:
            free_disk(work)
            if not ctx["keep"]:
                shutil.rmtree(work, ignore_errors=True)
        if owner is not None:
            os.close(owner)


def record_refusal(box, reason, store_path=None, now=None):
    """A secrets refusal, recorded by the host: the `PUSH REFUSED
    check=host-secrets` line the box's own gate writes (#1006), into the
    floor's duty_log for BOX, which the sentinel's push-refused reads. The
    box no longer writes this line itself (it writes PUSH BLOCKED), so a box
    can neither hide a refusal nor count it twice. The reason names files,
    never a secret; printable ASCII only."""
    from floor import store
    ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now))
    line = "%s PUSH REFUSED check=host-secrets source=host remote=fork url=crew: %s" % (
        ts, printable(reason)[:600])
    bus._log("%s: %s" % (box, line))
    try:
        conn = store.connect(path=store_path)
        try:
            with conn:
                store._ingest_lines(conn, box, [line])
        finally:
            conn.close()
    except Exception as e:                                  # noqa: BLE001
        bus._log("%s: the push refusal could not be recorded: %s" % (box, type(e).__name__))
    return line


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
    sweep()


def _sessions_in(dirs):
    """The sessions of every process whose working directory is in one of
    DIRS (push-recv.sh runs in its scratch; each git step is `-C` in it)."""
    sids, own = set(), os.getsid(0)
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        try:
            cwd = os.readlink("/proc/%s/cwd" % d)
            sid = os.getsid(int(d))
        except OSError:
            continue
        if sid != own and any(cwd == w or cwd.startswith(w + "/") for w in dirs):
            sids.add(sid)
    return sids


OWNER = ".owner"
SWEEP_LOCK = ".sweep.lock"


# How long a push, or a floor's sweep, waits for PARENT's sweep lock. A
# second floor stopped (or stuck) while it holds it never holds every push
# worker with it: past this, the push is refused `busy` ("push again
# later"), with no penalty, and the sweep is left for the next start (r6, L4).
SWEEP_LOCK_WAIT_S = 30
LOCK_BUSY = -1


def _lock_parent(parent, wait_s=None):
    """PARENT's sweep lock, held (an fd to close); LOCK_BUSY when another
    holder kept it past WAIT_S (SWEEP_LOCK_WAIT_S); None when it could not
    be taken at all."""
    wait_s = SWEEP_LOCK_WAIT_S if wait_s is None else wait_s
    try:
        fd = os.open(os.path.join(parent, SWEEP_LOCK), os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
    except OSError:
        return None
    deadline = time.monotonic() + wait_s
    while True:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return fd
        except BlockingIOError:
            if time.monotonic() >= deadline:
                os.close(fd)
                return LOCK_BUSY
            time.sleep(0.05)
        except OSError:
            os.close(fd)
            return None


def own_scratch(parent):
    """A new push scratch in PARENT, and the fd of its lock (WORK/.owner,
    flock'd for the scratch's whole life: the caller closes it after the
    scratch is gone). Made under PARENT's sweep lock, so a sweep never sees
    a scratch whose lock is not yet held (round 5, L2). The fd is never
    inherited (O_CLOEXEC): a floor that dies lets its lock go, though its
    push-recv.sh lives on."""
    plock = _lock_parent(parent)
    if plock == LOCK_BUSY:
        bus._log("push refused: the sweep lock under %s was held past %ds" % (parent, SWEEP_LOCK_WAIT_S))
        raise Gated("busy", "another floor of this fleet holds the host's push scratch just now; push again later")
    if plock is None:
        raise Gated("host", "the host could not lock its push scratch; push again later")
    work = fd = None
    try:
        work = tempfile.mkdtemp(prefix="push.", dir=parent)
        fd = os.open(os.path.join(work, OWNER), os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        if fd is not None:
            os.close(fd)
        if work:
            shutil.rmtree(work, ignore_errors=True)
        raise Gated("host", "the host could not make its push scratch; push again later")
    finally:
        os.close(plock)
    return work, fd


def _orphaned(d):
    """An fd holding D's owner lock when no live floor holds it (D is a dead
    floor's), else None. A scratch with no lock file is a dead floor's too:
    own_scratch() makes and locks it under the sweep lock the caller holds."""
    try:
        fd = os.open(os.path.join(d, OWNER), os.O_RDWR | os.O_CLOEXEC)
    except FileNotFoundError:
        return -1
    except OSError:
        return None
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        return None
    return fd


def sweep(parent=None):
    """At the floor's start: every push scratch of this fleet's (PARENT,
    pushes/<fleet>) that no live floor holds goes, and every run still in
    one is killed first. answer() removes its own when it ends, so one left
    unheld is a dead floor's, and its push-recv.sh, in a session of its own,
    outlives it, writing where no hold of this floor's counts it (round 4,
    L3). One whose lock (WORK/.owner) a live floor holds — a second floor
    started for the same fleet — is never touched (round 5, L2). The number
    of scratches removed; never raises."""
    try:
        if parent is None:
            parent = os.path.join(state_dir(), "pushes", fleet_of())
        dirs = [os.path.join(parent, d) for d in os.listdir(parent) if d.startswith("push.")]
    except Exception:                                       # noqa: BLE001
        return 0
    if not dirs:
        return 0
    plock = _lock_parent(parent)
    if plock == LOCK_BUSY:
        bus._log("push: the sweep lock under %s was held past %ds; its scratches are left for the next start" % (
            parent, SWEEP_LOCK_WAIT_S))
        return 0
    if plock is None:
        return 0
    held = {}
    try:
        for d in dirs:
            fd = _orphaned(d)
            if fd is not None:
                held[d] = fd
        if not held:
            return 0
        killed = _sessions_in([os.path.realpath(d) for d in held])
        for sid in killed:
            _kill_session(sid)
        for d in held:
            shutil.rmtree(d, ignore_errors=True)
        bus._log("push: %d scratch(es) a stopped floor left under %s removed, %d run(s) in them killed%s" % (
            len(held), parent, len(killed),
            "; %d a live floor holds kept" % (len(dirs) - len(held)) if len(held) < len(dirs) else ""))
        return len(held)
    finally:
        for fd in held.values():
            if fd >= 0:
                os.close(fd)
        os.close(plock)


def pool():
    global _pool
    with _pool_lock:
        if _pool is None:
            _pool = ghread.Reads(run=run_pooled, deliver_fn=deliver,
                                 refuse=refuse, workers=WORKERS, deliverers=DELIVERERS,
                                 max_queued=MAX_QUEUED, rate_max=RATE_MAX, name="push", what="pushes")
    return _pool


def gate_of(result):
    """The gate of an answer's reply ("" when it pushed, or is no answer)."""
    try:
        return json.loads(result[2].decode("utf-8")).get("gate") or ""
    except (TypeError, ValueError, IndexError, AttributeError, UnicodeDecodeError):
        return ""


# Boxes that stopped (fleet.on_box_down), and when: an ask of theirs still
# waiting for the scheduler stops waiting (its connection closes, so the
# scheduler drops it: eligible asks only, N2); a run under way ends on its own.
_down = {}
_down_lock = threading.Lock()


def run_pooled(box, mid, msg, answer_fn=None, client=None):
    """One push on the pool: through the host's push scheduler."""
    t0 = time.monotonic()

    def stopped():
        with _down_lock:
            return _down.get(box, 0) >= t0

    c = client or pushsched.Client(stop=stopped)
    try:
        return (answer_fn or answer)(box, mid, msg, sched=c)
    finally:
        c.close()


def should_penalize(gate, seconds, long_s=LONG_S):
    """A push that ended in a cap, or that held its slot past its lane's
    run (LONG_S fast, pushsched.RUN_MAX long: I-10) and was refused. One that
    PUSHED is never struck for its length: its time is charged as use
    already, and a strike for it let boxes that are never penalised starve a
    long honest push (round 4, M1)."""
    return gate in PENALIZED or (seconds > long_s and gate != "")


def on_box_down(box):
    with _down_lock:
        _down[box] = time.monotonic()
        if len(_down) > 4096:
            for b, _ in sorted(_down.items(), key=lambda kv: kv[1])[:2048]:
                _down.pop(b, None)
    if _pool is not None:
        _pool.forget(box)


# When the bus accepted the ask (time.monotonic(): this floor's own clock,
# never stepped), stamped by the HOST over anything the box put in its
# message under that key.
ACCEPTED = "_crew_accepted"


def on_message(box, mtype, msg, msg_id=None, pushes=None):
    if mtype != TYPE or not msg_id:
        return
    msg = dict(msg) if isinstance(msg, dict) else {}
    msg[ACCEPTED] = time.monotonic()
    (pushes or pool()).submit(box, msg_id, msg)
