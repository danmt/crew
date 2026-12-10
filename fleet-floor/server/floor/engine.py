"""The engine's GitHub App (#864).

The engine is everything that reads GitHub from the HOST rather than from a
member's box: the tick's board reads (shared/lib/host/wake.sh), the
one-repo-one-fleet events check (cli/crew), and the floor's "can this fleet
reach that repository" probe (registry.py). It reads as one GitHub App per
host, never as a person: members keep the credentials they are given from
Credentials, and nothing here touches a member.

What is kept, in the host state dir's `engine/` (0700, the service user's):
  app.json   the App's id, slug, owner and page — no secret
  app.pem    its private key, 0600

What is never kept: an installation token. One is minted per owner from a
short JWT signed with the key (`openssl dgst -sha256 -sign`, so no Python
crypto dependency), held in this process's memory until it nears its expiry,
and handed to `gh` as GH_TOKEN in the child's environment — never argv, a
file, a log line, the journal or a reply.

No App configured means `token_for` answers None and the caller runs `gh`
with its own login, as before #864. An App configured but not installed on an
owner is an EngineError that names the owner and the install link: an
unreadable board is said, never read as a quiet one.

The floor creates an App with GitHub's manifest flow (`manifest`, then
`convert` on the redirect back) or is given one (`verify_and_save`). The CLI
entry at the bottom is what cli/crew and shared/lib/host/engine.sh run.
"""

import base64
import calendar
import json
import os
import re
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

if __name__ == "__main__":  # run as a script by cli/crew: make `floor.` importable
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from floor.fleets import data_dir, service_conf_value  # noqa: E402

API = os.environ.get("CREW_GITHUB_API") or "https://api.github.com"
WEB = os.environ.get("CREW_GITHUB_WEB") or "https://github.com"
HTTP_TIMEOUT_S = 20
# GitHub's account names: letters, digits, single hyphens, at most 39.
RE_OWNER = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")
RE_APP_ID = re.compile(r"^[0-9]{1,12}$")
RE_CODE = re.compile(r"^[A-Za-z0-9_-]{1,200}$")
KEY_MAX = 16 * 1024
# Read-only, and only what the engine's reads touch: the board (issues, pull
# requests with their check rollup, discussions) and the repository itself.
# Read on dev-server-1 (#876): a PR's check rollup hangs off its head COMMIT,
# and a commit object is `contents` — without it GitHub answers "Resource not
# accessible by integration" at pullRequests.nodes.N.commits.nodes.0 and the
# whole PR list fails. `actions` because gh's statusCheckRollup also asks each
# check run for its workflow (checkSuite.workflowRun). Both read-only.
PERMISSIONS = {
    "metadata": "read",
    "contents": "read",
    "actions": "read",
    "issues": "read",
    "pull_requests": "read",
    "checks": "read",
    "statuses": "read",
    "discussions": "read",
}
MANIFEST_TTL_S = 3600          # GitHub's manifest code lives an hour
TOKEN_SLACK_S = 300            # re-mint a token with less than this left

_LOCK = threading.Lock()
_TOKENS = {}                   # owner (lower) -> (token, expires_epoch)
_STATES = {}                   # manifest state -> created epoch


class EngineError(Exception):
    """A reason the engine cannot read as its App, said to the operator."""


# --------------------------------------------------------------------------
# Where the App lives
# --------------------------------------------------------------------------

def host_state_dir():
    """The CLI's HOST_STATE_DIR, resolved the same way (jobs.host_state_dir)."""
    explicit = os.environ.get("CREW_HOST_STATE_DIR")
    if explicit:
        return explicit
    if service_conf_value("CREW_SERVICE_USER") is not None:
        return os.path.join(data_dir(), "state")
    xdg = os.environ.get("XDG_STATE_HOME") or os.path.join(os.path.expanduser("~"), ".local", "state")
    return os.path.join(xdg, "crew")


def engine_dir():
    return os.environ.get("CREW_ENGINE_DIR") or os.path.join(host_state_dir(), "engine")


def _paths():
    d = engine_dir()
    return d, os.path.join(d, "app.json"), os.path.join(d, "app.pem")


def load():
    """The configured App as a dict (id, slug, owner, html_url), or None."""
    _d, meta, key = _paths()
    try:
        with open(meta, encoding="utf-8") as f:
            app = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(app, dict) or not RE_APP_ID.match(str(app.get("id", ""))):
        return None
    if not os.path.isfile(key):
        return None
    return app


def install_url(app):
    slug = (app or {}).get("slug") or ""
    return "%s/apps/%s/installations/new" % (WEB, slug) if slug else ""


def status():
    """What the floor and `crew engine` show. No secret: the key's presence
    is a boolean, and nothing reads it back."""
    app = load()
    if not app:
        return {"configured": False, "permissions": PERMISSIONS}
    return {"configured": True, "id": int(app["id"]), "slug": app.get("slug", ""),
            "name": app.get("name", ""), "owner": app.get("owner", ""),
            "html_url": app.get("html_url", ""), "install_url": install_url(app),
            "installations": app.get("installations") or {},
            "permissions": PERMISSIONS}


def _write_private(path, data, mode):
    d = os.path.dirname(path)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".tmp-")
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(data)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def parse_installations(pins):
    """{owner (lower): id} from `OWNER=ID` strings; raises EngineError."""
    out = {}
    for p in pins or ():
        owner, sep, iid = str(p).partition("=")
        if not sep or not RE_OWNER.match(owner) or not RE_APP_ID.match(iid):
            raise EngineError("--installation takes OWNER=ID (the number in the installation's settings URL), not %r" % p)
        out[owner.lower()] = int(iid)
    return out


def save(app, pem, installations=None):
    """Store the App: the key first (0600), then the metadata that makes it
    live, so a crash between the two leaves the previous App or none.
    INSTALLATIONS pins an installation id per owner (#985); none, and each
    repository's installation is looked up."""
    d, meta, key = _paths()
    os.makedirs(d, mode=0o700, exist_ok=True)
    os.chmod(d, 0o700)
    _write_private(key, pem if pem.endswith("\n") else pem + "\n", 0o600)
    keep = {k: app.get(k) for k in ("id", "slug", "name", "html_url")}
    keep["owner"] = ((app.get("owner") or {}).get("login") if isinstance(app.get("owner"), dict)
                     else app.get("owner")) or ""
    if installations:
        keep["installations"] = dict(installations)
    keep["saved_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    _write_private(meta, json.dumps(keep, indent=2) + "\n", 0o600)
    with _LOCK:
        _TOKENS.clear()
        _REPO_TOKENS.clear()
    return status()


def remove():
    _d, meta, key = _paths()
    removed = False
    for p in (meta, key):
        try:
            os.unlink(p)
            removed = True
        except FileNotFoundError:
            pass
    with _LOCK:
        _TOKENS.clear()
        _REPO_TOKENS.clear()
    return removed


# --------------------------------------------------------------------------
# GitHub
# --------------------------------------------------------------------------

def _b64u(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode("ascii")


def _cap(timeout, default):
    """DEFAULT seconds, or TIMEOUT when the caller has less time left (#985:
    the maintain step's deadline reaches every call it makes)."""
    return default if timeout is None else max(0.5, min(default, timeout))


def jwt(app_id, key_path, timeout=None):
    """A ten-minute JWT for the App, RS256 by openssl. The key stays a path:
    it is never read into this process."""
    now = int(time.time())
    head = _b64u(json.dumps({"alg": "RS256", "typ": "JWT"}, separators=(",", ":")).encode())
    body = _b64u(json.dumps({"iat": now - 60, "exp": now + 540, "iss": str(app_id)},
                            separators=(",", ":")).encode())
    signing = ("%s.%s" % (head, body)).encode("ascii")
    try:
        p = subprocess.run(["openssl", "dgst", "-sha256", "-sign", key_path],
                           input=signing, capture_output=True, timeout=_cap(timeout, 20), check=False)
    except FileNotFoundError:
        raise EngineError("openssl is not installed on this host; the engine signs its App's JWT with it")
    except subprocess.TimeoutExpired:
        raise EngineError("openssl timed out signing the App's JWT")
    if p.returncode != 0 or not p.stdout:
        raise EngineError("the App's private key does not sign (openssl: %s)"
                          % (p.stderr.decode("utf-8", "replace").strip().splitlines() or ["no output"])[-1][:200])
    return "%s.%s" % (signing.decode("ascii"), _b64u(p.stdout))


def _request(method, path, bearer=None, body=None, timeout=None):
    """(status, json-or-None). Never raises on an HTTP status; raises
    EngineError when GitHub could not be reached at all, or not within
    TIMEOUT seconds (at most HTTP_TIMEOUT_S)."""
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(API + path, data=data, method=method)
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("X-GitHub-Api-Version", "2022-11-28")
    req.add_header("User-Agent", "crew-engine")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    if bearer:
        req.add_header("Authorization", "Bearer " + bearer)
    try:
        with urllib.request.urlopen(req, timeout=_cap(timeout, HTTP_TIMEOUT_S)) as r:
            raw = r.read()
            st = r.status
    except urllib.error.HTTPError as e:
        raw = e.read() or b""
        st = e.code
    except (urllib.error.URLError, socket.timeout, OSError) as e:
        raise EngineError("GitHub could not be reached (%s)" % getattr(e, "reason", e))
    try:
        return st, json.loads(raw.decode("utf-8")) if raw else None
    except ValueError:
        return st, None


def get_if_changed(path, bearer, etag=None, timeout=None):
    """(status, json-or-None, etag) for a conditional GET: 304 and no body
    when ETAG still names what GitHub would send. An authorized 304 costs no
    rate limit, so a poll that mostly finds nothing new is free. Raises
    EngineError as _request does."""
    req = urllib.request.Request(API + path, method="GET")
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("X-GitHub-Api-Version", "2022-11-28")
    req.add_header("User-Agent", "crew-engine")
    req.add_header("Authorization", "Bearer " + bearer)
    if etag:
        req.add_header("If-None-Match", etag)
    try:
        with urllib.request.urlopen(req, timeout=_cap(timeout, HTTP_TIMEOUT_S)) as r:
            raw, st, tag = r.read(), r.status, r.headers.get("ETag")
    except urllib.error.HTTPError as e:
        raw, st, tag = e.read() or b"", e.code, e.headers.get("ETag") if e.headers else None
    except (urllib.error.URLError, socket.timeout, OSError) as e:
        raise EngineError("GitHub could not be reached (%s)" % getattr(e, "reason", e))
    if st == 304:
        return st, None, tag or etag
    try:
        return st, json.loads(raw.decode("utf-8")) if raw else None, tag
    except ValueError:
        return st, None, tag


def _gh_message(js):
    return ((js or {}).get("message") if isinstance(js, dict) else "") or "no message"


def _iso_epoch(s):
    try:
        return calendar.timegm(time.strptime(s, "%Y-%m-%dT%H:%M:%SZ"))
    except (TypeError, ValueError):
        return int(time.time()) + 3000


def token_for(owner):
    """An installation token for OWNER's installation of the App, or None
    when no App is configured (the caller falls back to gh's own login)."""
    if not RE_OWNER.match(owner or ""):
        raise EngineError("%r is not a GitHub account name" % owner)
    app = load()
    if not app:
        return None
    k = owner.lower()
    with _LOCK:
        hit = _TOKENS.get(k)
        if hit and hit[1] - TOKEN_SLACK_S > time.time():
            return hit[0]
    _d, _meta, key = _paths()
    signed = jwt(app["id"], key)
    inst = None
    for kind in ("users", "orgs"):
        st, js = _request("GET", "/%s/%s/installation" % (kind, owner), bearer=signed)
        if st == 200 and isinstance(js, dict) and js.get("id"):
            inst = js["id"]
            break
        if st in (401, 403):
            raise EngineError("GitHub refused the App %s (id %s): %s — check its private key"
                              % (app.get("slug") or "?", app["id"], _gh_message(js)))
    if not inst:
        raise EngineError("the engine's App %s is not installed on %s — install it: %s"
                          % (app.get("slug") or app["id"], owner, install_url(app)))
    st, js = _request("POST", "/app/installations/%s/access_tokens" % inst, bearer=signed)
    if st != 201 or not isinstance(js, dict) or not js.get("token"):
        raise EngineError("GitHub would not mint a token for %s's installation (%s: %s)"
                          % (owner, st, _gh_message(js)))
    tok = js["token"]
    with _LOCK:
        _TOKENS[k] = (tok, _iso_epoch(js.get("expires_at")))
    return tok


# --------------------------------------------------------------------------
# The maintainer's token (#985): one repository, the write set ceremony needs
# --------------------------------------------------------------------------
#
# The engine runs the pinned ceremony-maintain of each repository on
# driver=crew, with an installation token of this same App (engine-tools
# design, "Which App").
# That token writes — labels, merges, reruns, the release-label check run —
# so it is narrower than the board reads' token in two ways: it is scoped to
# ONE repository (`repositories: [name]`), and it asks only for the
# permissions below, never the installation's whole grant.
#
# What the installation grants is read first, so a permission the operator
# has not given is said by name instead of GitHub's bare 422:
#   - one in MAINTAIN_REQUIRED missing: no token; the pass is refused, named;
#   - one in MAINTAIN_WANTED missing: the token is minted without it, and the
#     pass runs degraded, saying what it cannot do (MAINTAIN_LOSS).
# `statuses: read` is wanted, not required: the operator's App may lack it,
# and everything but a legacy commit status still reads.
MAINTAIN_REQUIRED = {
    "metadata": "read",
    "contents": "read",        # labels.conf, labeler.yml, a version file
    "actions": "read",         # the check rollup's workflow runs
    "issues": "write",         # labels and comments
    "pull_requests": "write",
    "checks": "write",         # the release-label App check run
}
MAINTAIN_WANTED = {
    "contents": "write",       # an auto-merge, under the repository's own policy
    "actions": "write",        # a gated rerun
    "statuses": "read",        # legacy commit statuses in the check rollup
}
MAINTAIN_LOSS = {
    "contents": "no merge can land (contents: write is not granted)",
    "actions": "no rerun can start (actions: write is not granted)",
    "statuses": "commit statuses are not readable (statuses: read is not granted); a check rollup holding one may not read",
}
_LEVELS = {"read": 1, "write": 2, "admin": 3}
RE_REPO = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})/[A-Za-z0-9._-]{1,100}$")
_REPO_TOKENS = {}              # repo (lower) -> (token, expires_epoch, info)


def _grants(granted, perm, level):
    return _LEVELS.get((granted or {}).get(perm, ""), 0) >= _LEVELS[level]


def maintain_permissions(granted):
    """(permissions to ask for, required ones missing, wanted ones lost) for an
    installation that grants GRANTED ({permission: level})."""
    want, missing, lost = {}, [], []
    for perm, level in sorted(MAINTAIN_REQUIRED.items()):
        if _grants(granted, perm, level):
            want[perm] = level
        else:
            missing.append("%s: %s" % (perm, level))
    for perm, level in sorted(MAINTAIN_WANTED.items()):
        if _grants(granted, perm, level):
            want[perm] = level
        elif perm not in [m.split(":")[0] for m in missing]:
            lost.append(perm)
    return want, missing, lost


def pinned_installation(app, owner):
    """The installation id the operator pinned for OWNER (`crew engine set
    APP_ID --installation OWNER=ID`), or None: then it is looked up."""
    pins = (app or {}).get("installations") or {}
    v = pins.get(owner.lower()) if isinstance(pins, dict) else None
    return int(v) if v is not None and RE_APP_ID.match(str(v)) else None


def _installation_of_repo(app, repo, signed, timeout=None):
    """(installation id, its granted permissions) for REPO."""
    owner = repo.split("/")[0]
    pinned = pinned_installation(app, owner)
    if pinned:
        st, js = _request("GET", "/app/installations/%d" % pinned, bearer=signed, timeout=timeout)
        if st in (401, 403):
            raise EngineError("GitHub refused the App %s (id %s): %s — check its private key"
                              % (app.get("slug") or "?", app["id"], _gh_message(js)))
        if st != 200 or not isinstance(js, dict):
            raise EngineError("installation %d, pinned for %s, is not one of the App's (%s: %s) — "
                              "fix it with crew engine set" % (pinned, owner, st, _gh_message(js)))
        login = ((js.get("account") or {}).get("login") or "")
        if login.lower() != owner.lower():
            raise EngineError("installation %d, pinned for %s, belongs to %s — fix it with crew engine set"
                              % (pinned, owner, login or "another account"))
        return pinned, js.get("permissions") or {}
    st, js = _request("GET", "/repos/%s/installation" % repo, bearer=signed, timeout=timeout)
    if st == 200 and isinstance(js, dict) and js.get("id"):
        return int(js["id"]), js.get("permissions") or {}
    if st in (401, 403):
        raise EngineError("GitHub refused the App %s (id %s): %s — check its private key"
                          % (app.get("slug") or "?", app["id"], _gh_message(js)))
    raise EngineError("the engine's App %s is not installed on %s — install it: %s"
                      % (app.get("slug") or app["id"], repo, install_url(app)))


def bot_login(app):
    """The login an installation token writes as: `<slug>[bot]`."""
    slug = (app or {}).get("slug") or ""
    return "%s[bot]" % slug if slug else ""


def repo_token(repo, deadline=None):
    """The maintainer's token for REPO, or None when no App is configured.

    Returns {"token", "expires", "actor", "lost", "installation"}: `actor` is
    the App's bot login (ceremony-maintain's CEREMONY_ACTOR), `lost` the
    wanted permissions the installation does not grant. Minted from a JWT,
    scoped to REPO alone, held in this process's memory until TOKEN_SLACK_S
    before its expiry, and never written anywhere. Raises EngineError, naming
    the fix, when the App is not installed there or lacks a required grant.
    DEADLINE (an epoch) caps every call it makes."""
    def left():
        return None if deadline is None else deadline - time.time()
    if not RE_REPO.match(repo or ""):
        raise EngineError("%r is not OWNER/NAME" % (repo,))
    app = load()
    if not app:
        return None
    k = repo.lower()
    with _LOCK:
        hit = _REPO_TOKENS.get(k)
        if hit and hit[1] - TOKEN_SLACK_S > time.time():
            return dict(hit[2], token=hit[0])
    _d, _meta, key = _paths()
    signed = jwt(app["id"], key, timeout=left())
    inst, granted = _installation_of_repo(app, repo, signed, timeout=left())
    want, missing, lost = maintain_permissions(granted)
    if missing:
        raise EngineError("the engine's App %s lacks %s on %s — add them on the App's settings page (%s), "
                          "then accept them on the installation"
                          % (app.get("slug") or app["id"], ", ".join(missing), repo,
                             app.get("html_url") or "Permissions & events"))
    st, js = _request("POST", "/app/installations/%d/access_tokens" % inst, bearer=signed,
                      body={"repositories": [repo.split("/", 1)[1]], "permissions": want}, timeout=left())
    if st != 201 or not isinstance(js, dict) or not js.get("token"):
        raise EngineError("GitHub would not mint a token for %s on installation %d (%s: %s) — "
                          "is the repository among the installation's repositories?"
                          % (repo, inst, st, _gh_message(js)))
    info = {"expires": _iso_epoch(js.get("expires_at")), "actor": bot_login(app),
            "lost": lost, "installation": inst}
    with _LOCK:
        _REPO_TOKENS[k] = (js["token"], info["expires"], info)
    return dict(info, token=js["token"])


def gh_env(owner):
    """The environment for a `gh` child reading OWNER's repositories: the
    App's token when one is configured, this process's own otherwise."""
    env = dict(os.environ)
    tok = token_for(owner)
    if tok:
        env["GH_TOKEN"] = tok
        env["GH_HOST"] = "github.com"
        env.pop("GITHUB_TOKEN", None)
    return env


# --------------------------------------------------------------------------
# Giving the engine an App
# --------------------------------------------------------------------------

def verify_and_save(app_id, pem, installations=None):
    """An existing App: check the key signs for it (GET /app as the App)
    BEFORE anything is stored. Returns status(); raises EngineError."""
    app_id = str(app_id or "").strip()
    if not RE_APP_ID.match(app_id):
        raise EngineError("the App ID is a number (the App's settings page, 'App ID')")
    if not isinstance(pem, str) or "PRIVATE KEY-----" not in pem or len(pem) > KEY_MAX:
        raise EngineError("that is not a GitHub App private key (a .pem that begins -----BEGIN RSA PRIVATE KEY-----)")
    d = engine_dir()
    os.makedirs(d, mode=0o700, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".verify-")
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(pem.strip() + "\n")
        st, js = _request("GET", "/app", bearer=jwt(app_id, tmp))
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass
    if st != 200 or not isinstance(js, dict) or str(js.get("id")) != app_id:
        raise EngineError("GitHub did not accept that key for App %s (%s: %s) — nothing stored"
                          % (app_id, st, _gh_message(js)))
    return save(js, pem.strip(), installations)


def manifest(base_url, org=""):
    """(action_url, manifest_json) for the floor's 'Create GitHub App' form.
    BASE_URL is the floor's own address as the browser reached it; GitHub
    sends the browser back to BASE_URL/engine/callback with a one-time code."""
    org = (org or "").strip()
    if org and not RE_OWNER.match(org):
        raise EngineError("%r is not a GitHub organization name" % org)
    if not re.match(r"^https?://[^/\s]+$", base_url or ""):
        raise EngineError("the floor's address is not usable as a redirect (%r)" % base_url)
    state = secrets.token_urlsafe(24)
    now = time.time()
    with _LOCK:
        for s, t in list(_STATES.items()):
            if now - t > MANIFEST_TTL_S:
                _STATES.pop(s, None)
        _STATES[state] = now
    host = (socket.gethostname() or "host").split(".")[0]
    name = ("crew engine %s" % host)[:34]
    man = {
        "name": name,
        "url": "https://github.com/heavy-duty/crew",
        "redirect_url": base_url + "/engine/callback",
        "description": "crew's engine on %s: reads the fleet's boards. Read-only; members use their own credentials." % host,
        "public": False,
        "default_permissions": PERMISSIONS,
        "default_events": [],
    }
    where = ("%s/organizations/%s/settings/apps/new" % (WEB, org)) if org else ("%s/settings/apps/new" % WEB)
    return "%s?state=%s" % (where, state), json.dumps(man)


def convert(code, state):
    """The redirect back: a state this process issued, then GitHub's code
    for the App and its key. Returns status(); raises EngineError."""
    with _LOCK:
        t = _STATES.pop(state or "", None)
    if t is None or time.time() - t > MANIFEST_TTL_S:
        raise EngineError("this link was not issued by this floor, or is more than an hour old — start again from Credentials → Engine")
    if not RE_CODE.match(code or ""):
        raise EngineError("GitHub sent back no usable code")
    st, js = _request("POST", "/app-manifests/%s/conversions" % code)
    if st != 201 or not isinstance(js, dict) or not js.get("pem") or not js.get("id"):
        raise EngineError("GitHub would not hand over the new App (%s: %s)" % (st, _gh_message(js)))
    pem = js.pop("pem")
    for secret in ("client_secret", "webhook_secret"):
        js.pop(secret, None)
    return save(js, pem)


# --------------------------------------------------------------------------
# The CLI's door: python3 engine.py token OWNER | status | set APP_ID | remove
# --------------------------------------------------------------------------

def main(argv):
    verb = argv[1] if len(argv) > 1 else "status"
    try:
        if verb == "token" and len(argv) == 3:
            tok = token_for(argv[2])
            if tok is None:
                return 3                      # no App: the caller uses gh's login
            sys.stdout.write(tok + "\n")
            return 0
        if verb == "status" and len(argv) == 2:
            print(json.dumps(status()))
            return 0
        if verb == "set" and len(argv) >= 3 and len(argv) % 2 == 1 \
                and all(a == "--installation" for a in argv[3::2]):
            pins = parse_installations(argv[4::2])
            st = verify_and_save(argv[2], sys.stdin.read(KEY_MAX + 1), pins)
            print("engine: GitHub App %s (id %s, owner %s) — install it on the fleet's repositories: %s"
                  % (st["slug"], st["id"], st["owner"] or "?", st["install_url"]))
            return 0
        if verb == "remove" and len(argv) == 2:
            print("engine: App removed — the engine reads with gh's own login" if remove()
                  else "engine: no App was configured")
            return 0
    except EngineError as e:
        sys.stderr.write("engine: %s\n" % e)
        return 1
    sys.stderr.write("usage: engine.py token OWNER | status | set APP_ID [--installation OWNER=ID]... (key on stdin) | remove\n")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
