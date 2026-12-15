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
                                                      `@me` or the member's own login;
                                                      and the operator's task orders'
                                                      (#1013): aside-on, aside-off,
                                                      hand-back, each only while the
                                                      host's own record names it (S8);
                                                      a hand-back it does not name is
                                                      the member's release of its own
                                                      claim (withdraw then restore)

#1024 PR 3b, the operations a box needs once it holds no token:

    review-submit   repo pr head event body           a reviewer's verdict: never its
                                                      own PR, at the live head, only as
                                                      a requested or prior reviewer,
                                                      and the round rule (REVIEW_RULES)
    pr-close        repo pr [comment]                 the member's own open PR
    branch-delete   [repo] fork branch                a branch of the member's own fork
                                                      whose last PR is the member's,
                                                      closed, unmerged
    notification-read thread                          a thread of the member's own,
                                                      about one of its repositories
    label-rm `attention`                              on an issue or PR assigned to the
                                                      member (L-ATT), any role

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
import os
import re
import threading
import time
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
    "review-submit": ("repo", "pr", "head", "event", "body"),
    "pr-close": ("repo", "pr", "comment"),
    "branch-delete": ("repo", "fork", "branch"),
    "notification-read": ("thread",),
}
# The tools that name no repository of the member's: the thread names its own.
NO_REPO = ("notification-read",)
CLAIM_ACTIONS = ("claim", "withdraw", "restore", "aside-on", "aside-off", "hand-back")
EVENTS = ("APPROVE", "REQUEST_CHANGES", "COMMENT")
# Write limiters (#1024 PR 3b, m2), in this floor process's memory, trimmed on
# use; a floor restart empties them (P's act; each write is idempotent or
# self-limiting at GitHub anyway).
REVIEW_EVERY_S = 60            # one landed review per (box, PR) a minute
BRANCH_DEL_MAX = 10            # branch deletes per box an hour
BRANCH_DEL_WINDOW_S = 3600
_limits_lock = threading.Lock()
_reviewed = {}                 # (box, repo lower, pr) -> when its last review landed
_branch_dels = {}              # box -> [when, ...] within BRANCH_DEL_WINDOW_S
RE_THREAD = re.compile(r"\A[0-9]{1,20}\Z")
# GitHub's answer to a DELETE of a ref that is not there: the one 422 that
# means the branch is already gone.
RE_REF_GONE = re.compile(r"Reference does not exist.*HTTP 422|HTTP 422.*Reference does not exist")
# A list the host reads to judge a write (an issue's events, a PR's reviews,
# the PRs with one head) is read page by page, never with gh's --paginate,
# which has no cap: at most READ_PAGES of READ_PER_PAGE, all in one
# RUN_TIMEOUT_S; a longer list is refused, never judged on a part (r1, I7).
READ_PAGES = 10
READ_PER_PAGE = 100
TASK_RECORD_MAX = 64 * 1024    # what of a task record the host reads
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
            "addressing": v("LABEL_ADDRESSING", "state:addressing"), "rerun": "rerun-owed",
            "attention": v("LABEL_ATTENTION", "attention"), "set_aside": v("LABEL_SET_ASIDE", "set-aside")}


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
    elif mtype == "review-submit":
        head = req.get("head")
        if not (isinstance(head, str) and hostpush.RE_SHA40.match(head)):
            raise Refused("head must be a full commit id")
        if req.get("event") not in EVENTS:
            raise Refused("event must be one of %s" % ", ".join(EVENTS))
        out.update(pr=_num(req, "pr"), head=head, event=req["event"],
                   body=_text(req, "body", BODY_MAX, required=True))
    elif mtype == "pr-close":
        out.update(pr=_num(req, "pr"), comment=_text(req, "comment", BODY_MAX))
    elif mtype == "branch-delete":
        if not hostpush.branch_ok(req.get("branch")):
            raise Refused("branch is not a branch name")
        fork = req.get("fork")
        if fork is not None and not (isinstance(fork, str) and ghread.RE_REPO.match(fork)):
            raise Refused("fork must be OWNER/NAME")
        out.update(branch=req["branch"], fork=fork)
    elif mtype == "notification-read":
        th = req.get("thread")
        if isinstance(th, int) and not isinstance(th, bool) and th > 0:
            th = str(th)
        if not (isinstance(th, str) and RE_THREAD.match(th)):
            raise Refused("thread must be a thread id (digits)")
        out["thread"] = th
    else:
        out["number"] = _num(req, "number")
        if req.get("action") not in CLAIM_ACTIONS:
            raise Refused("action must be one of %s" % ", ".join(CLAIM_ACTIONS))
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


def _pages(gh, token, path, what, clock=time.monotonic):
    """Every object of the list at PATH (READ_PAGES at most, in one
    RUN_TIMEOUT_S): Failed when a page does not answer or is not a list,
    Refused when the list runs past the cap."""
    sep = "&" if "?" in path else "?"
    items, t0 = [], clock()
    for page in range(1, READ_PAGES + 1):
        left = ghread.RUN_TIMEOUT_S - (clock() - t0)
        if left < 1:
            raise Failed("GitHub's %s did not answer within %ds" % (what, ghread.RUN_TIMEOUT_S))
        rc, out, err = gh(["api", "--method=GET", "--", "%s%sper_page=%d&page=%d" % (path, sep, READ_PER_PAGE, page)],
                          token, timeout=left)
        if rc != 0:
            raise Failed((err.decode("utf-8", "replace").strip().splitlines() or ["gh failed (rc %d)" % rc])[-1][:400])
        try:
            v = json.loads(out.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            v = None
        if not isinstance(v, list):
            raise Failed("GitHub's %s did not read as a list" % what)
        items += [x for x in v if isinstance(x, dict)]
        if len(v) < READ_PER_PAGE:
            return items
    raise Refused("%s run past %d entries: the host reads no further, and judges nothing on a part of them"
                  % (what, READ_PAGES * READ_PER_PAGE))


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


def _last_comment_is(gh, token, repo, n, pr, login, body):
    """Whether the last comment on PR N (one read: page COUNT of one, COUNT
    the PR's own comment count) is LOGIN's, with BODY (ends' blanks aside)."""
    count = pr.get("comments")
    if not isinstance(count, int) or isinstance(count, bool) or count < 1:
        return False
    out = _gh(gh, ["api", "--method=GET", "--", "repos/%s/issues/%d/comments?per_page=1&page=%d" % (repo, n, count)],
              token)
    try:
        last = json.loads(out.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise Failed("GitHub's comments of %s#%d did not read as JSON" % (repo, n))
    last = last[-1] if isinstance(last, list) and last and isinstance(last[-1], dict) else {}
    return (str((last.get("user") or {}).get("login", "")).lower() == login.lower()
            and str(last.get("body", "")).strip() == body.strip())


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


def write(mtype, req, repo, login, token, roles, gh, config_dir=None, box=None, repos=None):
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
        rest = req["labels"]
        if mtype == "label-rm" and names["attention"] in rest:
            # L-ATT: the ack of a demand parked on the member, any role, only
            # on an issue or PR assigned to it (attention.txt).
            if login.lower() not in _assignees(issue):
                raise Refused("%s#%d is not assigned to %s: only its assignee takes `%s` off"
                              % (repo, req["number"], login, names["attention"]))
            rest = [lb for lb in rest if lb != names["attention"]]
        if "pull_request" not in issue and rest:
            raise Refused("an issue's labels are issue-claim's (gh issue edit --add-assignee/--remove-assignee)")
        mine = str((issue.get("user") or {}).get("login", "")).lower() == login.lower()
        for lb in rest:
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
    if mtype == "review-submit":
        return review_submit(req, repo, login, token, roles, gh, box)
    if mtype == "pr-close":
        pr = _own_pr(gh, token, repo, req["pr"], login)
        # The comment first (gh pr close -c's order), but never twice: a retry
        # after a close that failed finds it as the PR's last comment (r1, I6).
        if req.get("comment") and not _last_comment_is(gh, token, repo, req["pr"], pr, login, req["comment"]):
            _gh(gh, _api("POST", "repos/%s/issues/%d/comments" % (repo, req["pr"]), [("body", req["comment"])]), token)
        _gh(gh, _api("PATCH", "repos/%s/pulls/%d" % (repo, req["pr"]), [("state", "closed")]), token)
        return {"outcome": "done", "url": str(pr.get("html_url", ""))[:300], "number": req["pr"]}
    if mtype == "branch-delete":
        return branch_delete(req, repo, login, token, gh, box)
    if mtype == "notification-read":
        return notification_read(req, repos, token, gh)
    if mtype == "review-request":
        _own_pr(gh, token, repo, req["pr"], login)
        if any(r.lower() == login.lower() for r in req["reviewers"]):
            raise Refused("a member does not request its own review")
        return _done(_gh(gh, _api("POST", "repos/%s/pulls/%d/requested_reviewers" % (repo, req["pr"]),
                                  [("reviewers[]", r) for r in req["reviewers"]]), token))
    return claim(req, repo, login, token, roles, gh, config_dir, box)


def claim(req, repo, login, token, roles, gh, config_dir=None, box=None):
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
    An assignee named is only ever the member itself (`@me`, its login).

    The operator's task orders (#1013; #1024 PR 3b, H3g), each only while the
    HOST's own record names it (`<config>/store/tasks/<box>.*`, read now, never
    the box's word: TASK_RULES), on an open issue (not a PR):
      aside-on   `set-aside` on: the claim is the member's (claimed, assigned),
                 and `.order` is the park of it, or `.parked` lists it;
      aside-off  `set-aside` off: the claim is the member's, and `.unboard`
                 lists it (an unpark's board half), or `.order` is its cancel;
      hand-back  `.order` is its cancel; `set-aside` already off; no one else
                 assigned: `claimed` off, the member unassigned, `ready` on, in
                 that order, each skipped when already so. A retry after the
                 unassign landed adds `ready` only when the member's own hand
                 unassigned it and no one has touched who owns it since.
    With no such order, a hand-back is the member's release of its own claim
    (release(): the attention session's one-command form, r1 I1)."""
    if "builder" not in roles:
        raise Refused("only a builder claims issues")
    who = req.get("assignee")
    if who is not None and who != "@me" and who.lower() != login.lower():
        raise Refused("issue-claim assigns and unassigns only %s itself, not %s" % (login, who))
    names = label_names(config_dir)
    act = req["action"]
    ref = "%s#%d" % (repo, req["number"])
    # A hand-back the host's record does not name is the member giving back
    # its OWN claim (attention.txt's release): release(), no wider than the
    # withdraw then restore it may send anyway (r1, I1).
    ordered = act != "hand-back" or task_names(config_dir, box, act, ref)
    if act in ("aside-on", "aside-off") and not task_names(config_dir, box, act, ref):
        raise Refused("no order of the operator's for %s names a %s of %s (crew park|unpark|cancel)"
                      % (box, act, ref))
    issue = _issue(gh, token, repo, req["number"])
    if "pull_request" in issue:
        raise Refused("%s#%d is a pull request, not an issue" % (repo, req["number"]))
    labels = {str(x.get("name")) for x in issue.get("labels") or [] if isinstance(x, dict)}
    assignees = _assignees(issue)
    is_open = issue.get("state") == "open"
    base = ["issue", "edit", "--repo=" + repo]
    tail = ["--", str(req["number"])]
    done = {"outcome": "done", "url": str(issue.get("html_url", ""))[:300], "number": req["number"]}
    if act in ("aside-on", "aside-off"):
        if not (is_open and names["claimed"] in labels and login.lower() in assignees):
            raise Refused("%s is not open, claimed and assigned to %s" % (ref, login))
        on = act == "aside-on"
        if (names["set_aside"] in labels) == on:
            return done                  # already so
        _gh(gh, base + ["--%s-label=%s" % ("add" if on else "remove", names["set_aside"])] + tail, token)
        return done
    if act == "hand-back":
        return (hand_back if ordered else release)(issue, labels, assignees, names, repo, req["number"], login,
                                                   token, gh, done)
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


def _assignees(issue):
    return [str(a.get("login", "")).lower() for a in issue.get("assignees") or [] if isinstance(a, dict)]


def _task_lines(config_dir, box, kind):
    """The host's record `<config>/store/tasks/<box>.<kind>` (shared/lib/host/
    tasks.sh), its lines split; [] when there is none. Never the box's copy."""
    if not (isinstance(box, str) and hostpush.RE_BOX.match(box)):
        return []
    path = os.path.join(config_dir or ghread._config_dir(), "store", "tasks", "%s.%s" % (box, kind))
    try:
        with open(path, encoding="utf-8") as f:
            return [ln.split() for ln in f.read(TASK_RECORD_MAX).splitlines() if ln.strip()]
    except OSError:
        return []


def task_names(config_dir, box, act, ref):
    """Whether the host's task records name ACT on REF (`owner/name#N`, the
    repository's case ignored) for BOX — TASK_RULES."""
    def same(r):
        a, _, n = r.rpartition("#")
        b, _, m = ref.rpartition("#")
        return a.lower() == b.lower() and n == m
    order = (_task_lines(config_dir, box, "order") or [[]])[0]
    verb, oref = (order[0], order[1]) if len(order) >= 2 else ("", "")
    if act == "aside-on":
        return (verb == "park" and same(oref)) or any(same(ln[0]) for ln in _task_lines(config_dir, box, "parked"))
    if act == "aside-off":
        return (verb == "cancel" and same(oref)) or any(same(ln[0]) for ln in _task_lines(config_dir, box, "unboard"))
    return verb == "cancel" and same(oref)


def hand_back(issue, labels, assignees, names, repo, n, login, token, gh, done):
    """A cancel's hand-back (task_order_cancel): `claimed` off while it is
    still the member's, then the member unassigned, then `ready` LAST, each a
    write of its own, each skipped when already so."""
    ref = "%s#%d" % (repo, n)
    if issue.get("state") != "open":
        raise Refused("%s is not open" % ref)
    if names["set_aside"] in labels:
        raise Refused("%s still carries `%s`: it goes first (aside-off)" % (ref, names["set_aside"]))
    if [a for a in assignees if a != login.lower()]:
        raise Refused("%s is assigned to someone else: not %s's to hand back" % (ref, login))
    base, tail = ["issue", "edit", "--repo=" + repo], ["--", str(n)]
    if login.lower() not in assignees:
        # A retry after the unassign landed: `ready` only when the member's own
        # hand unassigned it, and no one has touched who owns it since.
        if names["ready"] in labels:
            return done
        if names["claimed"] in labels or _last_unassign_by(gh, token, repo, n, login, names) != login.lower():
            raise Refused("%s is not %s's claim any more, and %s did not hand it back: a hand-back never adds"
                          " `%s` then" % (ref, login, login, names["ready"]))
    else:
        if names["claimed"] in labels:
            _gh(gh, base + ["--remove-label=" + names["claimed"]] + tail, token)
        _gh(gh, base + ["--remove-assignee=" + login] + tail, token)
    if names["ready"] not in labels:
        _gh(gh, base + ["--add-label=" + names["ready"]] + tail, token)
    return done


def release(issue, labels, assignees, names, repo, n, login, token, gh, done):
    """A member gives back its OWN claim, no order needed (attention.txt:
    unstarted work "unassigned and moved from claimed to ready"; r1, I1):
    exactly withdraw then restore, which CLAIM_RULES already let it send one
    by one. Open, `set-aside` off (a park is the operator's), no one else
    assigned, `claimed` on and `ready` off: the member unassigned, then
    `claimed` off and `ready` on as restore makes them. A retry after the
    unassign is restore's own state; one after it all is done."""
    ref = "%s#%d" % (repo, n)
    if issue.get("state") != "open":
        raise Refused("%s is not open" % ref)
    if names["set_aside"] in labels:
        raise Refused("%s carries `%s`: the operator's park, not %s's to give back" % (ref, names["set_aside"], login))
    if [a for a in assignees if a != login.lower()]:
        raise Refused("%s is assigned to someone else: not %s's claim to give back" % (ref, login))
    mine = login.lower() in assignees
    if not mine and names["ready"] in labels and names["claimed"] not in labels:
        return done                      # already given back
    if names["claimed"] not in labels or names["ready"] in labels:
        raise Refused("%s is not a claim of %s's to give back (`%s` on, `%s` off)"
                      % (ref, login, names["claimed"], names["ready"]))
    base, tail = ["issue", "edit", "--repo=" + repo], ["--", str(n)]
    if mine:
        _gh(gh, base + ["--remove-assignee=" + login] + tail, token)
    _gh(gh, base + ["--remove-label=" + names["claimed"], "--add-label=" + names["ready"]] + tail, token)
    return done


def _events(gh, token, repo, n):
    return _pages(gh, token, "repos/%s/issues/%d/events" % (repo, n), "events of %s#%d" % (repo, n))


def _last_unassign_by(gh, token, repo, n, login, names):
    """The login (lower case) that last unassigned LOGIN from issue N; "" when
    no one did, when anyone assigned it since, or when anyone else has since
    touched `ready` or `claimed`."""
    who = ""
    for e in _events(gh, token, repo, n):
        kind = e.get("event")
        actor = str((e.get("actor") or {}).get("login", "")).lower()
        label = (e.get("label") or {}).get("name")
        if kind == "unassigned" and str((e.get("assignee") or {}).get("login", "")).lower() == login.lower():
            who = actor
        elif kind == "assigned":
            who = ""
        elif who and actor != who and kind in ("labeled", "unlabeled") and label in (names["ready"], names["claimed"]):
            who = ""
    return who


def _limit_review(box, repo, pr, now, charge=False):
    """REVIEW_EVERY_S between two landed reviews of one PR by one box."""
    key = (box, repo.lower(), pr)
    with _limits_lock:
        for k in [k for k, at in _reviewed.items() if now - at >= REVIEW_EVERY_S or at > now]:
            del _reviewed[k]
        if charge:
            _reviewed[key] = now
        elif key in _reviewed:
            raise Refused("%s reviewed %s#%d less than %ds ago; one review a minute" % (box, repo, pr, REVIEW_EVERY_S))


def review_submit(req, repo, login, token, roles, gh, box, now=None):
    """REVIEW_RULES (#1024 PR 3b, H3a; operator ruling Q7). A reviewer's
    verdict on a pull request of its repository, made by the host only when:
      1. the PR is open;
      2. its author is not the member;
      3. HEAD is its live head (read now);
      4. the event is APPROVE, REQUEST_CHANGES or COMMENT;
      5. the member is a requested reviewer now, or has already reviewed it
         (an APPROVED or CHANGES_REQUESTED review of its own; a DISMISSED one
         gives no standing: the operator's ruling on r1, I8);
      6. the round rule (submit-verdict.sh's round_decision, on the host): an
         APPROVE or REQUEST_CHANGES when one of the member's already sits at
         HEAD only if a review request naming it is newer than that one.
    The body is a --raw-field, never a file the host reads."""
    now = time.time() if now is None else now
    if "reviewer" not in roles:
        raise Refused("only a reviewer submits a review")
    n, me = req["pr"], login.lower()
    _limit_review(box, repo, n, now)
    pr = _get(gh, token, "repos/%s/pulls/%d" % (repo, n))
    if pr.get("state") != "open":
        raise Refused("%s#%d is not open" % (repo, n))
    if str((pr.get("user") or {}).get("login", "")).lower() == me:
        raise Refused("%s#%d is %s's own pull request: a member never reviews its own" % (repo, n, login))
    live = str((pr.get("head") or {}).get("sha", ""))
    if live != req["head"]:
        raise Refused("%s#%d's head is %s, not %s: it moved; review the new head" % (repo, n, live[:12], req["head"][:12]))
    mine = [r for r in _pages(gh, token, "repos/%s/pulls/%d/reviews" % (repo, n), "reviews of %s#%d" % (repo, n))
            if str((r.get("user") or {}).get("login", "")).lower() == me]
    requested = me in [str(r.get("login", "")).lower() for r in pr.get("requested_reviewers") or [] if isinstance(r, dict)]
    if not requested and not [r for r in mine if r.get("state") in ("APPROVED", "CHANGES_REQUESTED")]:
        raise Refused("%s is not a requested reviewer of %s#%d and has not reviewed it" % (login, repo, n))
    if req["event"] != "COMMENT":
        at_head = [str(r.get("submitted_at") or "") for r in mine
                   if r.get("state") in ("APPROVED", "CHANGES_REQUESTED") and r.get("commit_id") == live]
        if at_head:
            mine_at = max(at_head)
            asked = [str(e.get("created_at") or "") for e in _events(gh, token, repo, n)
                     if e.get("event") == "review_requested"
                     and str((e.get("requested_reviewer") or {}).get("login", "")).lower() == me]
            if not asked or max(asked) <= mine_at:
                raise Refused("a verdict of %s already sits at %s on %s#%d, and no review request for it is newer:"
                              " the round is covered" % (login, live[:12], repo, n))
    res = _done(_gh(gh, _api("POST", "repos/%s/pulls/%d/reviews" % (repo, n),
                             [("commit_id", live), ("event", req["event"]), ("body", req["body"])]), token))
    _limit_review(box, repo, n, now, charge=True)
    return res


def branch_delete(req, repo, login, token, gh, box, now=None):
    """BRANCH_RULES (#1024 PR 3b, H3c): a branch of the member's OWN fork of
    REPO (the host resolves it; a fork the box names must be that one), never
    its default branch, and only when the newest pull request of REPO with it
    as its head is the member's, closed and unmerged, and none is open.
    A branch already gone is done. BRANCH_DEL_MAX an hour per box."""
    now = time.time() if now is None else now
    fork, default = hostpush.fork_of(box, repo, token, login, gh)
    if req.get("fork") and req["fork"].lower() != fork.lower():
        raise Refused("%s is not %s's fork of %s (%s is): the host deletes branches there only"
                      % (req["fork"], login, repo, fork))
    branch = req["branch"]
    if branch == default:
        raise Refused("%s is %s's default branch" % (branch, fork))
    owner = fork.split("/", 1)[0]
    prs = [p for p in _pages(gh, token, "repos/%s/pulls?%s" % (repo, urllib.parse.urlencode(
               [("state", "all"), ("head", "%s:%s" % (owner, branch))])), "pull requests of %s:%s" % (owner, branch))
           if (p.get("head") or {}).get("ref") == branch
           and str(((p.get("head") or {}).get("repo") or {}).get("full_name", "")).lower() == fork.lower()
           and isinstance(p.get("number"), int)]
    if any(p.get("state") == "open" for p in prs):
        raise Refused("an open pull request of %s still has %s:%s as its head" % (repo, owner, branch))
    last = max(prs, key=lambda p: p["number"]) if prs else None
    if (last is None or str((last.get("user") or {}).get("login", "")).lower() != login.lower()
            or last.get("merged_at")):
        raise Refused("%s:%s is not the head of a closed, unmerged pull request of %s's in %s"
                      % (owner, branch, login, repo))
    with _limits_lock:
        seen = [t for t in _branch_dels.get(box, []) if 0 <= now - t < BRANCH_DEL_WINDOW_S]
        if len(seen) >= BRANCH_DEL_MAX:
            _branch_dels[box] = seen
            raise Refused("%s deleted %d branches this hour, the most it may" % (box, BRANCH_DEL_MAX))
        _branch_dels[box] = seen + [now]
    rc, _, err = gh(["api", "--method=DELETE", "--", "repos/%s/git/refs/heads/%s" % (
        fork, urllib.parse.quote(branch, safe="/"))], token)
    text = err.decode("utf-8", "replace")
    if rc != 0 and not RE_REF_GONE.search(text):
        # Only "Reference does not exist" is gone. Any other 422 (a protected
        # branch, a rule of the repository) is GitHub's refusal, its reason
        # said; anything else, a 404 included, is a failure (r1, I3).
        why = (text.strip().splitlines() or ["gh failed (rc %d)" % rc])[-1][:400]
        if "HTTP 422" in text:
            raise Refused("GitHub refused to delete %s:%s: %s" % (owner, branch, why))
        raise Failed(why)
    return {"outcome": "done", "number": last["number"]}


def notification_read(req, repos, token, gh):
    """H3f: a thread of the member's own notifications (its own token) marked
    read, only when it is about one of the member's repositories."""
    th = _get(gh, token, "notifications/threads/%s" % req["thread"])
    full = str((th.get("repository") or {}).get("full_name", ""))
    if full.lower() not in {r.lower() for r in repos or ()}:
        raise Refused("thread %s is not about one of this member's repositories" % req["thread"])
    _gh(gh, ["api", "--method=PATCH", "--", "notifications/threads/%s" % req["thread"]], token)
    return {"outcome": "done"}


def _last_unready_by(gh, token, repo, n, ready, claimed="claimed"):
    """The login (lower case) that last took the READY label off issue N, from
    its events as the member reads them; "" when none did, when `ready` went
    back on since, or when anyone else has since touched who owns it (an
    assignment, `claimed` or `ready` on or off): a human who parked the
    issue is never overridden (round 2, L-B)."""
    who = ""
    for e in _events(gh, token, repo, n):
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
        repos = ghread.member_repos(box, config_dir)
        repo = None if mtype in NO_REPO else ghread._repo({"repo": req["repo"]} if req["repo"] else {}, repos)
        res = write(mtype, req, repo, login, token, roles if roles is not None else bus.roles_of(box), run,
                    config_dir, box, repos)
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
