"""A member's GitHub writes, as narrow engine tools (#1024 PR 2).

One bus type per tool. Each is a JSON body of typed fields, checked at the
judge (check=) and again when it is answered; the host builds gh's argv from
the tool's own template (values attached to a flag the template names, or a
fixed `--raw-field=key=…`, which gh never reads as a file), and runs gh as
the member's OWN pool entry (ghread.credential_of), never the App, in
ghread.run_gh's empty, minimal environment:

    pr-create       repo branch [base] title [body]   always a DRAFT (#981), its
                                                      head the member's fork as the
                                                      host resolves it (hostpush.fork_of)
    pr-edit         repo pr [title] [body]            the member's own open PR
    pr-ready        repo pr [head]                    the member's own open PR; at
                                                      HEAD when given (#981)
    pr-draft        repo pr                           the member's own open PR
    comment         repo number body                  an issue or PR of the member's
                                                      repository
    label-add       repo number labels                the labels the doctrine lets
    label-rm        repo number labels                the member touch (LABEL_POLICY)
    review-request  repo pr reviewers                 the member's own open PR
    issue-claim     repo number action [assignee]     claim-issue.sh's edits: claim,
                                                      withdraw, restore (CLAIM_RULES);
                                                      the assignee, when named, only
                                                      `@me` or the member's own login

Posted by the box's shim (shared/bin/crew-gh.sh), which maps `gh pr create`,
`gh pr edit`, `gh pr ready [--undo]`, `gh pr|issue comment`, `gh issue edit
--add-label|--remove-label|--add-assignee|--remove-assignee`, and the `gh api`
writes the duty scripts make (a comment, a review request, a PR body) onto
these; the duty scripts' writes are those same gh calls. A write the shim
cannot map still runs the box's own gh until #1024's PR 3.

THE MEMBER IS THE STREAM'S BOX, and every check reads GitHub as it: the
repository is one of the member's (ghread.member_repos), and "its own PR" is
a pull request whose author is the login of its pool entry.

The answer is a bus reply: {"outcome": "done", "url", "number"} or
{"outcome": "failed"|"refused", "reason"}. The bus keeps no payload of
these types: the log says a member wrote, not what.
"""

import json
import re
import threading
import urllib.parse

from floor import bus, ghread, hostpush

Refused = ghread.Refused
ROLES = ghread.ROLES
REQUIRED = ("body",)

TOOLS = {
    "pr-create": ("repo", "branch", "base", "title", "body"),
    "pr-edit": ("repo", "pr", "title", "body"),
    "pr-ready": ("repo", "pr", "head"),
    "pr-draft": ("repo", "pr"),
    "comment": ("repo", "number", "body"),
    "label-add": ("repo", "number", "labels"),
    "label-rm": ("repo", "number", "labels"),
    "review-request": ("repo", "pr", "reviewers"),
    "issue-claim": ("repo", "number", "action", "assignee"),
}
TITLE_MAX = 256
BODY_MAX = 48 * 1024
WORKERS = 2
DELIVERERS = 2
MAX_QUEUED = 8
RATE_MAX = 60
RE_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def label_names(config_dir=None):
    """The fleet's label names (fleet.conf over the shipped defaults)."""
    def v(key, default):
        return ghread._conf_value(key, config_dir) or default
    return {"ready": v("LABEL_READY", "ready"), "claimed": v("LABEL_CLAIMED", "claimed"),
            "needs_human": v("LABEL_NEEDS_HUMAN", "state:needs-human"),
            "bots_reviewing": v("LABEL_BOTS_REVIEWING", "state:bots-reviewing"),
            "addressing": v("LABEL_ADDRESSING", "state:addressing"), "rerun": "rerun-owed"}


def label_policy(op, names, roles):
    """(labels on the member's OWN pull request, labels on ANY pull request of
    its repository) a member with ROLES may add (op label-add) or remove
    (label-rm). Issue labels (ready, claimed) are issue-claim's alone."""
    own = {names["needs_human"], names["bots_reviewing"], names["rerun"]}
    if op == "label-rm":
        own = {names["rerun"], names["bots_reviewing"]}
    anyone = {names["addressing"]} if op == "label-add" and "reviewer" in roles else set()
    return own, anyone


# --------------------------------------------------------------------------
# the form
# --------------------------------------------------------------------------

def _text(req, key, cap, required=False, one_line=False):
    v = req.get(key)
    if v is None:
        if required:
            raise Refused("%s is required" % key)
        return None
    if not isinstance(v, str) or (required and not v.strip()):
        raise Refused("%s must be text" % key)
    if "\x00" in v or len(v.encode("utf-8", "replace")) > cap:
        raise Refused("%s is past %d bytes, or holds a NUL" % (key, cap))
    if one_line and (RE_CTRL.search(v) or "\n" in v or "\r" in v):
        raise Refused("%s is one line of text" % key)
    return v


def _num(req, key):
    return ghread._int(req, key, 1, 10 ** 9, required=True)


def _names(req, key, rx, what):
    v = req.get(key)
    if not isinstance(v, list) or not 1 <= len(v) <= 10 or not all(isinstance(x, str) and rx.match(x) for x in v):
        raise Refused("%s must be 1 to 10 %s" % (key, what))
    return list(dict.fromkeys(v))


def parse(mtype, msg):
    """The tool's typed fields, or Refused; nothing it does not name."""
    if mtype not in TOOLS:
        raise Refused("%r is not a write this host makes" % (mtype,))
    try:
        req = json.loads(msg.get("body") or "")
    except (ValueError, TypeError, RecursionError):
        raise Refused("body must be a JSON object")
    if not isinstance(req, dict):
        raise Refused("body must be a JSON object")
    extra = sorted(set(req) - set(TOOLS[mtype]))
    if extra:
        raise Refused("%s takes no %s" % (mtype, ", ".join(extra)))
    repo = req.get("repo")
    if repo is not None and not (isinstance(repo, str) and ghread.RE_REPO.match(repo)):
        raise Refused("repo must be OWNER/NAME")
    out = {"repo": repo}
    if mtype == "pr-create":
        if not hostpush.branch_ok(req.get("branch")):
            raise Refused("branch is not a branch name")
        if req.get("base") is not None and not hostpush.branch_ok(req.get("base")):
            raise Refused("base is not a branch name")
        out.update(branch=req["branch"], base=req.get("base"),
                   title=_text(req, "title", TITLE_MAX, required=True, one_line=True),
                   body=_text(req, "body", BODY_MAX) or "")
    elif mtype == "pr-edit":
        out.update(pr=_num(req, "pr"), title=_text(req, "title", TITLE_MAX, one_line=True),
                   body=_text(req, "body", BODY_MAX))
        if out["title"] is None and out["body"] is None:
            raise Refused("pr-edit changes a title or a body")
    elif mtype in ("pr-ready", "pr-draft"):
        out["pr"] = _num(req, "pr")
        head = req.get("head")
        if head is not None and not (isinstance(head, str) and hostpush.RE_SHA40.match(head)):
            raise Refused("head must be a full commit id")
        out["head"] = head
    elif mtype == "comment":
        out.update(number=_num(req, "number"), body=_text(req, "body", BODY_MAX, required=True))
    elif mtype in ("label-add", "label-rm"):
        out.update(number=_num(req, "number"), labels=_names(req, "labels", ghread.RE_LABEL, "label names"))
    elif mtype == "review-request":
        out.update(pr=_num(req, "pr"), reviewers=_names(req, "reviewers", ghread.RE_LOGIN, "logins"))
    else:
        out["number"] = _num(req, "number")
        if req.get("action") not in ("claim", "withdraw", "restore"):
            raise Refused("action must be claim, withdraw or restore")
        out["action"] = req["action"]
        who = req.get("assignee")
        if who is not None and not (isinstance(who, str) and (who == "@me" or ghread.RE_LOGIN.match(who))):
            raise Refused("assignee must be @me or a login")
        out["assignee"] = who
    return out


def make_check(mtype):
    def check(msg):
        try:
            if not ghread.enabled():
                return "this fleet does not write through the host (HOST_MIRROR is off)"
            parse(mtype, msg)
        except Refused as e:
            return str(e)
        return None
    return check


# --------------------------------------------------------------------------
# the writes, each checked against GitHub as the member
# --------------------------------------------------------------------------

class Failed(Exception):
    pass


def _gh(gh, argv, token):
    rc, out, err = gh(argv, token)
    if rc != 0:
        line = (err.decode("utf-8", "replace").strip().splitlines() or ["gh failed (rc %d)" % rc])[-1]
        raise Failed(line[:400])
    return out


def _get(gh, token, path):
    out = _gh(gh, ["api", "--method=GET", "--", path], token)
    try:
        v = json.loads(out.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise Failed("GitHub's answer for %s did not read as JSON" % path)
    if not isinstance(v, dict):
        raise Failed("GitHub's answer for %s is not an object" % path)
    return v


def _api(method, path, fields=(), typed=()):
    """gh api's argv: the host's own method and path, every value a fixed
    --raw-field (never read as a file), the few booleans --field=k=true."""
    return (["api", "--method=" + method] + ["--raw-field=%s=%s" % kv for kv in fields]
            + ["--field=%s=%s" % kv for kv in typed] + ["--", path])


def _own_pr(gh, token, repo, n, login):
    pr = _get(gh, token, "repos/%s/pulls/%d" % (repo, n))
    if str((pr.get("user") or {}).get("login", "")).lower() != login.lower():
        raise Refused("%s#%d is not %s's pull request" % (repo, n, login))
    if pr.get("state") != "open":
        raise Refused("%s#%d is not open" % (repo, n))
    return pr


def _issue(gh, token, repo, n):
    return _get(gh, token, "repos/%s/issues/%d" % (repo, n))


def _done(out=b""):
    try:
        v = json.loads(out.decode("utf-8")) if out.strip() else {}
    except (ValueError, UnicodeDecodeError):
        v = {}
    res = {"outcome": "done"}
    if isinstance(v, dict):
        if isinstance(v.get("html_url"), str):
            res["url"] = v["html_url"][:300]
        if isinstance(v.get("number"), int):
            res["number"] = v["number"]
    return res


def write(mtype, req, repo, login, token, roles, gh, config_dir=None, box=None):
    """Make one write; its result dict, or Refused / Failed."""
    if mtype == "pr-create":
        fork, _ = hostpush.fork_of(box, repo, token, login, gh)
        base = req["base"] or _get(gh, token, "repos/%s" % repo).get("default_branch")
        if not hostpush.branch_ok(base):
            raise Failed("%s's default branch could not be read" % repo)
        out = _gh(gh, _api("POST", "repos/%s/pulls" % repo,
                           [("title", req["title"]), ("body", req["body"]),
                            ("head", "%s:%s" % (fork.split("/", 1)[0], req["branch"])), ("base", base)],
                           [("draft", "true")]), token)
        return _done(out)
    if mtype == "pr-edit":
        _own_pr(gh, token, repo, req["pr"], login)
        fields = [(k, req[k]) for k in ("title", "body") if req[k] is not None]
        return _done(_gh(gh, _api("PATCH", "repos/%s/pulls/%d" % (repo, req["pr"]), fields), token))
    if mtype in ("pr-ready", "pr-draft"):
        pr = _own_pr(gh, token, repo, req["pr"], login)
        if req.get("head") and (pr.get("head") or {}).get("sha") != req["head"]:
            raise Refused("%s#%d's head is %s, not %s: it moved" % (
                repo, req["pr"], str((pr.get("head") or {}).get("sha", "?"))[:12], req["head"][:12]))
        res = {"outcome": "done", "url": str(pr.get("html_url", ""))[:300], "number": req["pr"]}
        if bool(pr.get("draft")) == (mtype == "pr-draft"):
            return res          # already so
        _gh(gh, ["pr", "ready", "--repo=" + repo] + (["--undo"] if mtype == "pr-draft" else [])
            + ["--", str(req["pr"])], token)
        return res
    if mtype == "comment":
        return _done(_gh(gh, _api("POST", "repos/%s/issues/%d/comments" % (repo, req["number"]),
                                  [("body", req["body"])]), token))
    if mtype in ("label-add", "label-rm"):
        names = label_names(config_dir)
        own, anyone = label_policy(mtype, names, roles)
        issue = _issue(gh, token, repo, req["number"])
        if "pull_request" not in issue:
            raise Refused("an issue's labels are issue-claim's (gh issue edit --add-assignee/--remove-assignee)")
        mine = str((issue.get("user") or {}).get("login", "")).lower() == login.lower()
        for lb in req["labels"]:
            if lb in anyone or (lb in own and mine):
                continue
            if lb in own:
                raise Refused("%s#%d is not %s's pull request" % (repo, req["number"], login))
            raise Refused("label %r is not one this member may %s" % (lb, "add" if mtype == "label-add" else "remove"))
        if mtype == "label-add":
            _gh(gh, _api("POST", "repos/%s/issues/%d/labels" % (repo, req["number"]),
                         [("labels[]", lb) for lb in req["labels"]]), token)
        else:
            have = {str(x.get("name")) for x in issue.get("labels") or [] if isinstance(x, dict)}
            for lb in req["labels"]:
                if lb in have:
                    _gh(gh, ["api", "--method=DELETE", "--", "repos/%s/issues/%d/labels/%s" % (
                        repo, req["number"], urllib.parse.quote(lb, safe=""))], token)
        return {"outcome": "done", "url": str(issue.get("html_url", ""))[:300], "number": req["number"]}
    if mtype == "review-request":
        _own_pr(gh, token, repo, req["pr"], login)
        if any(r.lower() == login.lower() for r in req["reviewers"]):
            raise Refused("a member does not request its own review")
        return _done(_gh(gh, _api("POST", "repos/%s/pulls/%d/requested_reviewers" % (repo, req["pr"]),
                                  [("reviewers[]", r) for r in req["reviewers"]]), token))
    return claim(req, repo, login, token, roles, gh, config_dir)


def claim(req, repo, login, token, roles, gh, config_dir=None):
    """CLAIM_RULES, claim-issue.sh's three edits, each only from the state
    that script makes it in:
      claim     an open issue with `ready`, without `claimed`, unassigned:
                the member assigned, `ready` off, `claimed` on;
      withdraw  the member unassigned (only itself);
      restore   an open issue without `ready`, unassigned (a claim that lost
                its race): `claimed` off when it is on, `ready` on — and,
                when `claimed` is not on (claim-issue.sh's
                restore_ready_if_unowned sends `--add-label ready` alone),
                only if the last hand to take `ready` off was the member's
                own (the issue's events), so a restore never mints `ready`.
    An assignee named is only ever the member itself (`@me`, its login)."""
    if "builder" not in roles:
        raise Refused("only a builder claims issues")
    who = req.get("assignee")
    if who is not None and who != "@me" and who.lower() != login.lower():
        raise Refused("issue-claim assigns and unassigns only %s itself, not %s" % (login, who))
    names = label_names(config_dir)
    issue = _issue(gh, token, repo, req["number"])
    if "pull_request" in issue:
        raise Refused("%s#%d is a pull request, not an issue" % (repo, req["number"]))
    labels = {str(x.get("name")) for x in issue.get("labels") or [] if isinstance(x, dict)}
    assignees = [str(a.get("login", "")).lower() for a in issue.get("assignees") or [] if isinstance(a, dict)]
    is_open = issue.get("state") == "open"
    base = ["issue", "edit", "--repo=" + repo]
    tail = ["--", str(req["number"])]
    act = req["action"]
    if act == "claim":
        if not (is_open and names["ready"] in labels and names["claimed"] not in labels and not assignees):
            raise Refused("%s#%d is not open, ready, unclaimed and unassigned" % (repo, req["number"]))
        argv = base + ["--add-assignee=" + login, "--remove-label=" + names["ready"],
                       "--add-label=" + names["claimed"]] + tail
    elif act == "withdraw":
        if login.lower() not in assignees:
            return {"outcome": "done", "number": req["number"]}
        argv = base + ["--remove-assignee=" + login] + tail
    else:
        if not (is_open and names["ready"] not in labels and not assignees):
            raise Refused("%s#%d is not a lost claim to restore (open, not ready, unassigned)" % (
                repo, req["number"]))
        if names["claimed"] in labels:
            argv = base + ["--remove-label=" + names["claimed"], "--add-label=" + names["ready"]] + tail
        else:
            if _last_unready_by(gh, token, repo, req["number"], names["ready"], names["claimed"]) != login.lower():
                raise Refused("%s#%d: the last to take `%s` off was not %s, or someone else has touched who owns"
                              " it since; a restore never adds it then" % (repo, req["number"], names["ready"], login))
            argv = base + ["--add-label=" + names["ready"]] + tail
    _gh(gh, argv, token)
    return {"outcome": "done", "url": str(issue.get("html_url", ""))[:300], "number": req["number"]}


def _last_unready_by(gh, token, repo, n, ready, claimed="claimed"):
    """The login (lower case) that last took the READY label off issue N, from
    its events as the member reads them; "" when none did, when `ready` went
    back on since, or when anyone else has since touched who owns it (an
    assignment, `claimed` or `ready` on or off): a human who parked the
    issue is never overridden (round 2, L-B)."""
    out = _gh(gh, ["api", "--method=GET", "--paginate", "--",
                   "repos/%s/issues/%d/events?per_page=100" % (repo, n)], token)
    try:
        pages = hostpush._json_values(out)
    except ValueError:
        raise Failed("GitHub's events for %s#%d did not read as JSON" % (repo, n))
    who = ""
    for e in (e for p in pages if isinstance(p, list) for e in p if isinstance(e, dict)):
        kind = e.get("event")
        label = (e.get("label") or {}).get("name")
        actor = str((e.get("actor") or {}).get("login", "")).lower()
        if kind == "unlabeled" and label == ready:
            who = actor
        elif kind == "labeled" and label == ready:
            who = ""
        elif who and actor != who and (kind in ("assigned", "unassigned")
                                       or (kind in ("labeled", "unlabeled") and label == claimed)):
            who = ""
    return who


def reply_body(msg_id, mtype, res):
    body = dict(res)
    body.update({"re": msg_id, "type": mtype, "at": bus.fleet_store.now_iso()})
    if "reason" in body:
        body["reason"] = str(body["reason"])[:hostpush.REASON_MAX]
    text = json.dumps(body, sort_keys=True)
    while not bus.reply_fits(text) and body.get("reason"):
        body["reason"] = body["reason"][:len(body["reason"]) // 2]
        text = json.dumps(body, sort_keys=True)
    return text


def answer(box, msg_id, msg, config_dir=None, roster=None, gh=None, roles=None):
    """("answer", 0, reply-json bytes, b"") whatever the outcome. Never raises."""
    mtype = msg.get("type") if isinstance(msg, dict) else None
    try:
        if not ghread.enabled(config_dir):
            raise Refused("this fleet does not write through the host (HOST_MIRROR is off)")
        req = parse(mtype, msg)
        token, login = ghread.credential_of(box, config_dir, roster)
        run = gh or ghread.run_gh
        login = hostpush.login_of(token, login, run)
        repo = ghread._repo({"repo": req["repo"]} if req["repo"] else {}, ghread.member_repos(box, config_dir))
        res = write(mtype, req, repo, login, token, roles if roles is not None else bus.roles_of(box), run,
                    config_dir, box)
    except Refused as e:
        res = {"outcome": "refused", "reason": str(e)}
    except Failed as e:
        res = {"outcome": "failed", "reason": str(e)}
    except Exception as e:                                  # noqa: BLE001
        res = {"outcome": "failed", "reason": "the host could not write: %s" % type(e).__name__}
    bus._log("%s: %s %s %s" % (box, mtype, msg_id, res["outcome"]))
    return ("answer", 0, reply_body(msg_id, mtype or "?", res).encode(), b"")


def refuse(box, msg_id, why):
    bus.reply(box, msg_id + ".reply", reply_body(msg_id, "gh-write", {"outcome": "refused", "reason": why}))


_pool = None
_pool_lock = threading.Lock()


def register():
    for mtype in TOOLS:
        bus.register_type(mtype, ROLES, REQUIRED, check=make_check(mtype), payload=False)


def pool():
    global _pool
    with _pool_lock:
        if _pool is None:
            _pool = ghread.Reads(run=lambda box, mid, msg: answer(box, mid, msg), deliver_fn=hostpush.deliver,
                                 refuse=refuse, workers=WORKERS, deliverers=DELIVERERS,
                                 max_queued=MAX_QUEUED, rate_max=RATE_MAX, name="gh-write", what="writes")
    return _pool


def on_box_down(box):
    if _pool is not None:
        _pool.forget(box)


def on_message(box, mtype, msg, msg_id=None, writes=None):
    if mtype not in TOOLS or not msg_id:
        return
    (writes or pool()).submit(box, msg_id, msg)
