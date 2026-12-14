#!/usr/bin/env python3
"""crew-mcp-planner — the planner's MCP server: its typed tools and nothing
else (#1042, on #994's ruling D1).

A stdio MCP server the planner's headless CLI is given as its ONLY tool
(shared/bin/crew-service-wake.sh builds the call). It holds no credential,
opens no connection and has no read tool: everything the planner may read is
in the prompt (the host's staging, planner.json). Each call that passes every
check is written as ONE bus message (the outbox maildir crew-post.sh writes,
#984); the engine, which holds the tokens, reads it, checks it again and acts
as its App (fleet-floor/server/floor/plans.py). The model only ever sees what
this server answers.

    write_plan        the daily plan, or the weekly one (the digest), for the
                      period the host staged
    set_priority      move a staged issue to p0-p3          (class priority)
    comment           comment on a staged issue             (class comment)
    block             mark a staged issue blocked by another (class block)
    route_escalation  answer a staged cross-repo escalation: which repository
                      owns it (always a card: filing waits for the maintainer)
    record_decision   a decision that acts on nothing ("left as is, because")
    answer_request    answer an operator's staged request

Whether an act of a class is applied at once or waits for the operator as a
Needs-you card is the engine's to decide, from the class's level at action
time (the staged `autonomy` says what it was at staging); this server never
acts and never decides that.

WHAT IT CHECKS, before anything is written (a refusal writes nothing): the
tool is one of the above, and takes no argument it does not name; every ref
(owner/repo#n) is one the host staged for this wake (an escalation, or an
open issue of a staged repository), every repository a staged one; a plan's
kind and period are a staged item's, once per wake; an escalation is routed
once (a route, or a decision naming it), and a request answered once; every text field is bounded plain text
with no control character, no `crew-action:` line and no `<!-- crew-`
marker (text_problem, floor/plans.py's own rule); at most MAX_ACTS acts and
MAX_CALLS calls a wake; no string in a request holds a lone surrogate.

What it has answered and how many calls it took are kept in
<dir>/run/server-state.json, written before each message, so a server the
CLI restarts mid-wake still answers each item once. The wake clears it.

It runs with an EMPTY environment: started with anything else in it, it
re-executes itself with PATH alone before reading a byte. The message never
names a sender: the engine takes it from where it read the message.

Usage: crew-mcp-planner.py --dir <state dir>. Stdlib only.
"""

import json
import os
import re
import sys
import time
import unicodedata

PROTOCOL_DEFAULT = "2025-06-18"
SERVER_NAME = "crew-planner"
SERVER_VERSION = "1"
BUS_MAX_BYTES = 65536
# floor/plans.py's bounds (a test holds them in agreement).
SUMMARY_MAX = 300
WHY_MAX = 300
PLAN_BODY_MAX = 12000
COMMENT_MAX = 4000
ANSWER_MAX = 6000
TITLE_MAX = 200
READ_MAX = 10
READ_ITEM_MAX = 200
PLAN_ITEMS_MAX = 40
ITEM_REFS_MAX = 20
OPTIONS_MIN, OPTIONS_MAX = 2, 4
OPTION_MAX = 200
MAX_ACTS = 10
MAX_CALLS = 30
PRIORITIES = ("p0", "p1", "p2", "p3")
STATUSES = ("active", "blocked", "done", "parked")
REPO_RE = re.compile(r"\A[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]{1,100}\Z")
REF_RE = re.compile(r"\A([A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]{1,100})#([1-9][0-9]{0,9})\Z")
KEY_RE = re.compile(r"\A[a-z0-9][a-z0-9-]{0,39}\Z")
WAKE_RE = re.compile(r"\A[0-9]{8}T[0-9]{6}Z-[0-9]{1,12}\Z")
ACTION_LINE_RE = re.compile(r"^\s*crew-action\s*:", re.I | re.M)
MARKER_RE = re.compile(r"<!--\s*crew-", re.I)

_TEXT = {"type": "string"}
_READ = {"type": "array", "items": {"type": "string"}, "maxItems": READ_MAX,
         "description": "what you read to decide: refs (owner/repo#n) or short notes, at most 10"}
_ACT = {"summary": dict(_TEXT, description="what this does and why, in one sentence an operator can approve"),
        "why": dict(_TEXT, description="the reason, one line"), "read": _READ}
TOOLS = [
    {"name": "write_plan",
     "description": "Write the plan for the period the host staged: kind daily (today's date) or weekly (the ISO week: "
                    "the digest). A summary line, a markdown body, and its items: each a short key, a title, the "
                    "repositories and staged issues it touches, its status and what blocks it, in order.",
     "inputSchema": {"type": "object", "additionalProperties": False,
                     "required": ["kind", "period", "summary", "body", "items"],
                     "properties": {
                         "kind": {"type": "string", "enum": ["daily", "weekly"]},
                         "period": dict(_TEXT, description="the staged date (daily) or ISO week (weekly)"),
                         "summary": _TEXT, "body": _TEXT,
                         "items": {"type": "array", "maxItems": PLAN_ITEMS_MAX, "items": {
                             "type": "object", "additionalProperties": False, "required": ["key", "title"],
                             "properties": {"key": _TEXT, "title": _TEXT,
                                            "repos": {"type": "array", "items": _TEXT},
                                            "refs": {"type": "array", "items": _TEXT},
                                            "status": {"type": "string", "enum": list(STATUSES)},
                                            "blocked_by": {"type": "array", "items": _TEXT},
                                            "order": {"type": "integer"}}}}}}},
    {"name": "set_priority",
     "description": "Move a staged issue to a priority (p0 first). Class `priority`.",
     "inputSchema": {"type": "object", "additionalProperties": False,
                     "required": ["issue", "priority", "summary", "why"],
                     "properties": dict(_ACT, issue=dict(_TEXT, description="owner/repo#n, staged"),
                                        priority={"type": "string", "enum": list(PRIORITIES)})}},
    {"name": "comment",
     "description": "Comment on a staged issue (the host posts it as the engine's App, fenced). Class `comment`.",
     "inputSchema": {"type": "object", "additionalProperties": False,
                     "required": ["issue", "body", "summary", "why"],
                     "properties": dict(_ACT, issue=dict(_TEXT, description="owner/repo#n, staged"), body=_TEXT)}},
    {"name": "block",
     "description": "Mark a staged issue blocked by another staged issue (a `Blocked by` comment). Class `block`.",
     "inputSchema": {"type": "object", "additionalProperties": False,
                     "required": ["issue", "blocked_by", "summary", "why"],
                     "properties": dict(_ACT, issue=dict(_TEXT, description="owner/repo#n, staged"),
                                        blocked_by=dict(_TEXT, description="owner/repo#n, staged"))}},
    {"name": "route_escalation",
     "description": "Answer a staged cross-repo escalation: the repository that owns the work. Always a card for the "
                    "operator: filing it there waits for that fleet's maintainer.",
     "inputSchema": {"type": "object", "additionalProperties": False,
                     "required": ["escalation", "owner", "summary", "why"],
                     "properties": dict(_ACT, escalation=dict(_TEXT, description="owner/repo#n, as staged"),
                                        owner=dict(_TEXT, description="owner/repo, a staged repository"))}},
    {"name": "record_decision",
     "description": "Record a decision that acts on nothing: the question, the options weighed (2-4, one line each), "
                    "the one chosen (as written among them), and why. Name a staged escalation (`escalation`) to "
                    "answer it by leaving it as it is: the operator is shown it with your why.",
     "inputSchema": {"type": "object", "additionalProperties": False,
                     "required": ["question", "options", "choice", "why"],
                     "properties": {"question": _TEXT, "options": {"type": "array", "items": _TEXT},
                                    "choice": _TEXT, "why": _TEXT,
                                    "refs": {"type": "array", "items": _TEXT},
                                    "escalation": dict(_TEXT, description="owner/repo#n, a staged escalation this "
                                                                          "decision answers (left as it is)")}}},
    {"name": "answer_request",
     "description": "Answer an operator's staged request (by its number), in plain text.",
     "inputSchema": {"type": "object", "additionalProperties": False, "required": ["request", "body"],
                     "properties": {"request": {"type": "integer"}, "body": _TEXT}}},
]
TOOL_NAMES = tuple(t["name"] for t in TOOLS)
ACT_CLASS = {"set_priority": "priority", "comment": "comment", "block": "block"}


class Refused(Exception):
    """A call the server will not turn into a message; the text is the answer."""


CLEAN_ENV = {"PATH": "/usr/bin:/bin"}


def _clean_env(argv):
    if {k: v for k, v in os.environ.items() if k != "LC_CTYPE"} == CLEAN_ENV:
        return
    os.execve(sys.executable, [sys.executable, "-I", os.path.abspath(argv[0])] + argv[1:], CLEAN_ENV)


def _has_surrogate(v):
    if isinstance(v, str):
        return any(0xD800 <= ord(c) <= 0xDFFF for c in v)
    if isinstance(v, dict):
        return any(_has_surrogate(k) or _has_surrogate(x) for k, x in v.items())
    if isinstance(v, list):
        return any(_has_surrogate(x) for x in v)
    return False


# Every control (Cc) and format (Cf) character, and the line separators:
# refused, as floor/plans.py refuses them (unshown).
UNSHOWN_CATEGORIES = ("Cc", "Cf")
UNSHOWN = "\u2028\u2029"


def unshown(c):
    return c in UNSHOWN or unicodedata.category(c) in UNSHOWN_CATEGORIES


def text_problem(s, what, limit, one_line=False):
    """floor/plans.py's rule (a test holds them in agreement)."""
    if not isinstance(s, str) or not s.strip():
        return "%s must say it, in plain text" % what
    if len(s) > limit:
        return "%s is %d characters; at most %d" % (what, len(s), limit)
    if one_line and "\n" in s.strip():
        return "%s is one line" % what
    if ACTION_LINE_RE.search(s):
        return "%s may not carry a `crew-action:` line" % what
    if MARKER_RE.search(s):
        return "%s may not carry a `<!-- crew-` marker: those are the engine's" % what
    if any(ord(c) < 32 and c not in "\n\t" for c in s) or "\x7f" in s:
        return "%s may not carry control characters" % what
    if any(c not in "\n\t" and unshown(c) for c in s):
        return "%s may not carry control characters or invisible format characters" % what
    if any(0xD800 <= ord(c) <= 0xDFFF for c in s):
        return "%s may not carry a lone surrogate" % what
    return None


def _need(s, what, limit, one_line=False):
    why = text_problem(s, what, limit, one_line)
    if why:
        raise Refused(why)
    return s.strip()


class Planner:
    def __init__(self, state_dir, now=None):
        self.dir = state_dir
        self.now = now or time.time
        self.state_path = os.path.join(state_dir, "run", "server-state.json")
        self.answered, self.calls, self.acts = self._load_state()
        self._staged()

    def _staged(self):
        try:
            with open(os.path.join(self.dir, "planner.json"), encoding="utf-8") as f:
                js = json.load(f)
        except (OSError, ValueError):
            js = {}
        if not isinstance(js, dict):
            js = {}
        self.wake = js.get("wake") if isinstance(js.get("wake"), str) and WAKE_RE.match(js["wake"]) else None
        self.plans = {"daily": set(), "weekly": set()}
        self.escalations, self.requests, self.repos, self.issues = set(), set(), set(), set()
        for it in js.get("items") or []:
            if not isinstance(it, dict):
                continue
            kind = it.get("kind")
            if kind == "plan" and isinstance(it.get("period"), str):
                self.plans["daily"].add(it["period"])
            elif kind == "digest" and isinstance(it.get("period"), str):
                self.plans["weekly"].add(it["period"])
            elif kind == "escalation" and isinstance(it.get("ref"), str) and REF_RE.match(it["ref"]):
                self.escalations.add(it["ref"])
                self.issues.add(it["ref"])
            elif kind == "request" and isinstance(it.get("id"), int) and not isinstance(it.get("id"), bool):
                self.requests.add(it["id"])
        for r in js.get("repos") or []:
            if not isinstance(r, dict) or not isinstance(r.get("repo"), str) or not REPO_RE.match(r["repo"]):
                continue
            self.repos.add(r["repo"])
            for i in r.get("issues") or []:
                n = i.get("n") if isinstance(i, dict) else None
                if isinstance(n, int) and not isinstance(n, bool) and n > 0:
                    self.issues.add("%s#%d" % (r["repo"], n))

    def _load_state(self):
        try:
            with open(self.state_path, encoding="utf-8") as f:
                js = json.load(f)
            answered = {n for n in js["answered"] if isinstance(n, str)}
            calls, acts = js["calls"], js["acts"]
            if all(isinstance(x, int) and not isinstance(x, bool) and x >= 0 for x in (calls, acts)):
                return answered, calls, acts
        except FileNotFoundError:
            return set(), 0, 0
        except (OSError, ValueError, KeyError, TypeError):
            pass
        # A state file that is there and unreadable: answer nothing more.
        return set(), MAX_CALLS, MAX_ACTS

    def _save_state(self, answered, calls, acts):
        tmp = self.state_path + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        try:
            os.write(fd, json.dumps({"answered": sorted(answered), "calls": calls, "acts": acts}).encode("ascii"))
            os.fsync(fd)
        finally:
            os.close(fd)
        os.rename(tmp, self.state_path)

    # -- the checks -----------------------------------------------------------
    def _args(self, args, allowed):
        extra = sorted(set(args) - set(allowed))
        if extra:
            raise Refused("unexpected argument(s): %s" % ", ".join(extra))

    def _ref(self, v, what):
        if not isinstance(v, str) or not REF_RE.match(v):
            raise Refused("%s must be an issue, owner/repo#n" % what)
        if v not in self.issues:
            raise Refused("%s %s is not an issue staged for this wake" % (what, v))
        return v

    def _repo(self, v, what):
        if not isinstance(v, str) or not REPO_RE.match(v):
            raise Refused("%s must be owner/repo" % what)
        if v not in self.repos:
            raise Refused("%s %s is not a repository staged for this wake" % (what, v))
        return v

    def _read(self, args):
        rd = args.get("read", [])
        if not isinstance(rd, list) or len(rd) > READ_MAX:
            raise Refused("read lists at most %d things you read" % READ_MAX)
        return [_need(x, "a read entry", READ_ITEM_MAX, True) for x in rd]

    # -- the tools ---------------------------------------------------------------
    def write_plan(self, args):
        self._args(args, ("kind", "period", "summary", "body", "items"))
        kind, period = args.get("kind"), args.get("period")
        if kind not in ("daily", "weekly"):
            raise Refused("kind is daily or weekly")
        if period not in self.plans[kind]:
            raise Refused("no %s plan is staged for %r (staged: %s)" % (
                kind, period if isinstance(period, str) and len(period) < 20 else "that",
                ", ".join(sorted(self.plans[kind])) or "none"))
        items = args.get("items")
        if not isinstance(items, list) or len(items) > PLAN_ITEMS_MAX:
            raise Refused("items is a list of at most %d" % PLAN_ITEMS_MAX)
        seen, out = set(), []
        for i, it in enumerate(items):
            if not isinstance(it, dict):
                raise Refused("item %d is not an object" % i)
            self._args(it, ("key", "title", "repos", "refs", "status", "blocked_by", "order"))
            key = it.get("key")
            if not isinstance(key, str) or not KEY_RE.match(key) or key in seen:
                raise Refused("item %d's key is a short distinct slug (a-z, 0-9, -)" % i)
            seen.add(key)
            o = {"key": key, "title": _need(it.get("title"), "item %s's title" % key, TITLE_MAX, True)}
            rs = it.get("repos", [])
            if not isinstance(rs, list) or len(rs) > ITEM_REFS_MAX:
                raise Refused("item %s's repos is a list" % key)
            o["repos"] = [self._repo(r, "item %s's repo" % key) for r in rs]
            refs = it.get("refs", [])
            if not isinstance(refs, list) or len(refs) > ITEM_REFS_MAX:
                raise Refused("item %s's refs is a list of at most %d" % (key, ITEM_REFS_MAX))
            o["refs"] = [self._ref(r, "item %s's ref" % key) for r in refs]
            o["status"] = it.get("status", "active")
            if o["status"] not in STATUSES:
                raise Refused("item %s's status is one of %s" % (key, ", ".join(STATUSES)))
            bb = it.get("blocked_by", [])
            if not isinstance(bb, list) or len(bb) > ITEM_REFS_MAX or \
                    not all(isinstance(b, str) and (KEY_RE.match(b) or REF_RE.match(b)) for b in bb):
                raise Refused("item %s's blocked_by lists item keys or owner/repo#n" % key)
            o["blocked_by"] = bb
            order = it.get("order", i)
            if not isinstance(order, int) or isinstance(order, bool) or not 0 <= order <= 999:
                raise Refused("item %s's order is 0-999" % key)
            o["order"] = order
            out.append(o)
        fields = {"kind": kind, "period": period,
                  "summary": _need(args.get("summary"), "the summary", SUMMARY_MAX, True),
                  "body": _need(args.get("body"), "the body", PLAN_BODY_MAX), "items": out}
        self._post("plan:%s:%s" % (kind, period), "planner-plan", fields, act=False)
        return "Stored by the host as the %s plan for %s. It is in crew's store, not on GitHub." % (kind, period)

    def _act(self, name, args, change):
        self._args(args, ("summary", "why", "read") + tuple(change))
        fields = {"class": ACT_CLASS[name], "change": change,
                  "summary": _need(args.get("summary"), "the summary", SUMMARY_MAX, True),
                  "why": _need(args.get("why"), "why", WHY_MAX, True), "read": self._read(args)}
        self._post(None, "planner-act", fields, act=True)
        return ("Queued for the host as a `%s` act. Its class's level decides: under propose it waits for the "
                "operator in Needs you; under direct the host applies it as its App." % ACT_CLASS[name])

    def set_priority(self, args):
        if args.get("priority") not in PRIORITIES:
            raise Refused("priority is one of %s" % ", ".join(PRIORITIES))
        return self._act("set_priority", args, {"issue": self._ref(args.get("issue"), "the issue"),
                                                "priority": args["priority"]})

    def comment(self, args):
        return self._act("comment", args, {"issue": self._ref(args.get("issue"), "the issue"),
                                           "body": _need(args.get("body"), "the comment", COMMENT_MAX)})

    def block(self, args):
        issue = self._ref(args.get("issue"), "the issue")
        by = self._ref(args.get("blocked_by"), "blocked_by")
        if by == issue:
            raise Refused("an issue never blocks itself")
        return self._act("block", args, {"issue": issue, "blocked_by": by})

    def route_escalation(self, args):
        self._args(args, ("escalation", "owner", "summary", "why", "read"))
        esc = args.get("escalation")
        if esc not in self.escalations:
            raise Refused("the escalation is one staged for this wake (%s)" % (", ".join(sorted(self.escalations))
                                                                              or "none"))
        if "esc:" + esc in self.answered:
            raise Refused("%s was already answered in this wake (routed, or left as it is)" % esc)
        fields = {"escalation": esc, "owner": self._repo(args.get("owner"), "the owner"),
                  "summary": _need(args.get("summary"), "the summary", SUMMARY_MAX, True),
                  "why": _need(args.get("why"), "why", WHY_MAX, True), "read": self._read(args)}
        self._post("esc:" + esc, "planner-route", fields, act=True)
        return ("Queued for the host: the routing of %s to %s is a card for the operator. Filing it there waits "
                "for that fleet's maintainer." % (esc, fields["owner"]))

    def record_decision(self, args):
        self._args(args, ("question", "options", "choice", "why", "refs", "escalation"))
        opts = args.get("options")
        if not isinstance(opts, list) or not OPTIONS_MIN <= len(opts) <= OPTIONS_MAX:
            raise Refused("options is %d to %d lines" % (OPTIONS_MIN, OPTIONS_MAX))
        opts = [_need(o, "an option", OPTION_MAX, True) for o in opts]
        choice = args.get("choice")
        if not isinstance(choice, str) or choice.strip() not in opts:
            raise Refused("the choice is one of the options, as written")
        refs = args.get("refs", [])
        if not isinstance(refs, list) or len(refs) > ITEM_REFS_MAX:
            raise Refused("refs is a list of at most %d issues" % ITEM_REFS_MAX)
        esc = args.get("escalation")
        if esc is not None:
            if esc not in self.escalations:
                raise Refused("the escalation is one staged for this wake (%s)"
                              % (", ".join(sorted(self.escalations)) or "none"))
            if "esc:" + esc in self.answered:
                raise Refused("%s was already answered in this wake (routed, or left as it is)" % esc)
        fields = {"question": _need(args.get("question"), "the question", SUMMARY_MAX, True), "options": opts,
                  "choice": choice.strip(), "why": _need(args.get("why"), "why", WHY_MAX, True),
                  "refs": [self._ref(r, "a ref") for r in refs]}
        if esc is not None:
            fields["escalation"] = esc
        self._post("esc:" + esc if esc is not None else None, "planner-decision", fields, act=False)
        return "Recorded by the host as a decision in crew's store%s." % (
            "; it answers %s, left as it is" % esc if esc is not None else "")

    def answer_request(self, args):
        self._args(args, ("request", "body"))
        rid = args.get("request")
        if not isinstance(rid, int) or isinstance(rid, bool) or rid not in self.requests:
            raise Refused("the request is one staged for this wake (%s)" % (
                ", ".join(str(r) for r in sorted(self.requests)) or "none"))
        if "request:%d" % rid in self.answered:
            raise Refused("request %d was already answered in this wake" % rid)
        self._post("request:%d" % rid, "planner-answer",
                   {"request": rid, "body": _need(args.get("body"), "the answer", ANSWER_MAX)}, act=False)
        return "Queued for the host: request %d is answered in crew's store." % rid

    # -- the message --------------------------------------------------------------
    def _post(self, once, mtype, fields, act):
        if self.wake is None:
            raise Refused("nothing was staged for this wake")
        if once is not None and once in self.answered:
            raise Refused("that was already written in this wake")
        if self.calls >= MAX_CALLS:
            raise Refused("this wake has made %d calls, the most it may" % self.calls)
        if act and self.acts >= MAX_ACTS:
            raise Refused("this wake has proposed %d acts, the most it may" % self.acts)
        now = self.now()
        stamp = time.strftime("%Y%m%dT%H%M%S", time.gmtime(now))
        mid = "%s.%06d.%d.%s" % (stamp, int((now % 1) * 1e6), os.getpid(), os.urandom(4).hex())
        msg = {"type": mtype, "wake": self.wake}
        msg.update(fields)
        msg.update({"id": mid, "posted_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now))})
        data = json.dumps(msg, ensure_ascii=True, separators=(",", ":")) + "\n"
        if len(data) > BUS_MAX_BYTES:
            raise Refused("the message is past the bus's %d bytes" % BUS_MAX_BYTES)
        box = os.path.join(self.dir, "outbox")
        for d in ("tmp", "new", "cur"):
            os.makedirs(os.path.join(box, d), mode=0o700, exist_ok=True)
        answered = self.answered | ({once} if once else set())
        # Counted before it is written: a crash between the two loses one
        # message, never writes two.
        self._save_state(answered, self.calls + 1, self.acts + (1 if act else 0))
        tmp = os.path.join(box, "tmp", mid)
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        try:
            os.write(fd, data.encode("ascii"))
            os.fsync(fd)
        finally:
            os.close(fd)
        os.rename(tmp, os.path.join(box, "new", mid))
        self.answered = answered
        self.calls += 1
        self.acts += 1 if act else 0

    def call(self, name, args):
        if name not in TOOL_NAMES:
            raise KeyError(name)
        if not isinstance(args, dict):
            raise Refused("arguments must be an object")
        return getattr(self, name)(args)


# -- JSON-RPC over stdio --------------------------------------------------------

def _result(rid, result):
    return {"jsonrpc": "2.0", "id": rid, "result": result}


def _error(rid, code, message):
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": message}}


def handle(srv, req):
    """One request in, one response out (None for a notification)."""
    if not isinstance(req, dict) or req.get("jsonrpc") != "2.0" or not isinstance(req.get("method"), str):
        return _error(req.get("id") if isinstance(req, dict) else None, -32600, "invalid request")
    method, rid, params = req["method"], req.get("id"), req.get("params") or {}
    if "id" not in req:
        return None
    if method == "initialize":
        proto = params.get("protocolVersion") if isinstance(params, dict) else None
        return _result(rid, {"protocolVersion": proto if isinstance(proto, str) else PROTOCOL_DEFAULT,
                             "capabilities": {"tools": {"listChanged": False}},
                             "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION}})
    if method == "ping":
        return _result(rid, {})
    if method == "tools/list":
        return _result(rid, {"tools": TOOLS})
    if method == "tools/call":
        if not isinstance(params, dict):
            return _error(rid, -32602, "invalid params")
        if _has_surrogate(params):
            return _error(rid, -32602, "invalid params: a string holds a lone surrogate")
        name = params.get("name")
        try:
            text = srv.call(name, params.get("arguments") or {})
        except KeyError:
            return _error(rid, -32602, "unknown tool: %s (this server offers %s)" % (name, ", ".join(TOOL_NAMES)))
        except Refused as e:
            return _result(rid, {"content": [{"type": "text", "text": "Refused: %s. Nothing was written." % e}],
                                 "isError": True})
        except OSError as e:
            return _result(rid, {"content": [{"type": "text", "text": "Not queued: %s" % e.strerror}],
                                 "isError": True})
        return _result(rid, {"content": [{"type": "text", "text": text}], "isError": False})
    return _error(rid, -32601, "method not found: %s" % method)


def main(argv):
    state_dir = None
    if len(argv) == 3 and argv[1] == "--dir":
        state_dir = argv[2]
    if not state_dir or not os.path.isdir(state_dir):
        sys.stderr.write("usage: crew-mcp-planner.py --dir <state dir>\n")
        return 2
    _clean_env(argv)
    srv = Planner(state_dir)
    out = sys.stdout.buffer
    for line in sys.stdin.buffer:
        try:
            raw = line.decode("utf-8").strip()
        except UnicodeDecodeError:
            raw, resp = None, _error(None, -32700, "parse error: not UTF-8")
        if raw == "":
            continue
        if raw is not None:
            try:
                req = json.loads(raw)
            except (ValueError, RecursionError):
                resp = _error(None, -32700, "parse error")
            else:
                try:
                    resp = handle(srv, req)
                except Exception as e:                      # noqa: BLE001 — one bad request never ends the loop
                    rid = req.get("id") if isinstance(req, dict) else None
                    resp = _error(rid if isinstance(rid, (int, str)) else None, -32603,
                                  "internal error: %s" % type(e).__name__)
        if resp is not None:
            out.write((json.dumps(resp, ensure_ascii=True) + "\n").encode("ascii"))
            out.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
