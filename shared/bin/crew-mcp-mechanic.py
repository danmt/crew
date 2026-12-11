#!/usr/bin/env python3
"""crew-mcp-mechanic — the mechanic's MCP server: its remedies and nothing else
(#994, ruling D1).

A stdio MCP server the mechanic's headless CLI is given as its ONLY tools
(shared/bin/crew-service-wake.sh builds the call). It offers two tools, the
mechanic's fixed `crew-action:` vocabulary (shared/prompts/mechanic.txt, run by
the host in shared/lib/host/sched.sh remedy_pass) and no other:

    remedy     one of hold | restart | restage | drain, on one staged diagnosis
    no_remedy  `crew-action: none`: no action fits, a person should look

It holds no credential and opens no connection. A call that passes every check
is written as ONE bus message (the outbox maildir crew-post.sh writes, #984):
the engine, which holds the tokens, reads it and does the GitHub writes (the
comment ending in the `crew-action:` line, the labels). The model only ever
sees what this server answers.

WHAT IT CHECKS, before anything is written (a refusal writes nothing):
  - the tool is one of the two; anything else is an unknown tool;
  - the issue is one of the diagnoses the engine staged for this wake
    (<dir>/diagnoses.json), and is answered at most once per wake;
  - the action is in the vocabulary, with exactly its own arguments: a hold
    names a lane (^[a-z][a-z-]{0,19}$) and a time `YYYY-MM-DDTHH:MMZ` in the
    next 8 days (remedy_pass's own bounds); the others name neither;
  - the target is one of the staged `boxes` (the project fleets' members;
    the host checks the rosters again before it runs). No list staged, or a
    list that is not all box names, refuses every box action: closed, not open;
  - the reason is plain text of bounded size, and no line of it starts with
    `crew-action:` (remedy_pass reads the LAST such line of the thread, so a
    reason carrying one could smuggle a second action);
  - at most MAX_CALLS accepted calls per wake;
  - no string anywhere in a request holds a lone surrogate (JSON lets one
    through; it cannot be written as UTF-8).

What it has answered and how many calls it took are kept in
<dir>/run/server-state.json, written before each message, so a server the
CLI restarts mid-wake still answers an issue once and stops at MAX_CALLS. The
wake clears it at its start.

It runs with an EMPTY environment: started with anything else in it, it
re-executes itself with PATH alone before reading a byte, so even its
/proc/<pid>/environ holds nothing the CLI's environment held.

The message never names a sender: the engine takes it from where it read the
message (bus.py SENDER_FIELDS), which is why the remedy's box travels as
`target`, never `box`.

Usage: crew-mcp-mechanic.py --dir <state dir>. Stdlib only.
"""

import datetime
import json
import os
import re
import sys
import time

PROTOCOL_DEFAULT = "2025-06-18"
SERVER_NAME = "crew-mechanic"
SERVER_VERSION = "1"
BUS_MAX_BYTES = 65536          # bus.py MAX_BYTES / crew-post.sh BUS_MAX_BYTES
REASON_MAX = 4000
MAX_CALLS = 20
HOLD_MAX_S = 8 * 86400
ACTIONS = ("hold", "restart", "restage", "drain")
LANE_RE = re.compile(r"\A[a-z][a-z-]{0,19}\Z")
WHEN_RE = re.compile(r"\A[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}Z\Z")
BOX_RE = re.compile(r"\A[a-z0-9][a-z0-9-]{0,62}\Z")
REPO_RE = re.compile(r"\A[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+\Z")
ACTION_LINE_RE = re.compile(r"^\s*crew-action\s*:", re.I | re.M)

TOOLS = [
    {
        "name": "remedy",
        "description": (
            "Answer one staged diagnosis with one remedy from the fixed vocabulary. The host, not you, "
            "runs it (after approval unless the policy says otherwise). hold <target> <lane> until <time>: "
            "stop dispatching that lane on that box until then (time YYYY-MM-DDTHH:MMZ, within 8 days). "
            "restart <target>: a graceful restart. restage <target>: send the box its fleet definition again. "
            "drain <target>: pull the box's evidence and memory into the store."),
        "inputSchema": {
            "type": "object",
            "properties": {
                "issue": {"type": "integer", "description": "the diagnosis issue's number"},
                "action": {"type": "string", "enum": list(ACTIONS)},
                "target": {"type": "string", "description": "the box the action is for"},
                "lane": {"type": "string", "description": "hold only: the lane to stop"},
                "until": {"type": "string", "description": "hold only: YYYY-MM-DDTHH:MMZ, within 8 days"},
                "reason": {"type": "string", "description": "why this remedy, for the person who approves it"},
            },
            "required": ["issue", "action", "target", "reason"],
            "additionalProperties": False,
        },
    },
    {
        "name": "no_remedy",
        "description": ("Answer one staged diagnosis with `crew-action: none`: no action from the vocabulary "
                        "fits. Say in the reason what a person should do."),
        "inputSchema": {
            "type": "object",
            "properties": {
                "issue": {"type": "integer", "description": "the diagnosis issue's number"},
                "reason": {"type": "string", "description": "why nothing fits, and what a person should do"},
            },
            "required": ["issue", "reason"],
            "additionalProperties": False,
        },
    },
]
TOOL_NAMES = tuple(t["name"] for t in TOOLS)


class Refused(Exception):
    """A call the server will not turn into a message; the text is the answer."""


CLEAN_ENV = {"PATH": "/usr/bin:/bin"}


def _clean_env(argv):
    """Re-execute with CLEAN_ENV alone unless the environment already is it.
    Deleting from os.environ would leave /proc/<pid>/environ as it was: only a
    new image starts from nothing."""
    # LC_CTYPE is Python's own: under the C locale it sets it (PEP 538) on
    # start, and counting it would re-execute forever.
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


class Mechanic:
    def __init__(self, state_dir, now=None):
        self.dir = state_dir
        self.now = now or time.time
        self.state_path = os.path.join(state_dir, "run", "server-state.json")
        self.answered, self.calls = self._load_state()
        staged = self._staged()
        self.home = staged["home"]
        self.issues = staged["issues"]
        self.boxes = staged["boxes"]

    def _staged(self):
        path = os.path.join(self.dir, "diagnoses.json")
        try:
            with open(path, encoding="utf-8") as f:
                js = json.load(f)
        except (OSError, ValueError):
            js = {}
        if not isinstance(js, dict):
            js = {}
        home = js.get("home") if isinstance(js.get("home"), str) and REPO_RE.match(js.get("home")) else None
        issues = set()
        for d in js.get("diagnoses") or []:
            if isinstance(d, dict) and isinstance(d.get("number"), int) and not isinstance(d.get("number"), bool) \
                    and d["number"] > 0:
                issues.add(d["number"])
        boxes = None
        lst = js.get("boxes")
        if isinstance(lst, list) and lst and all(isinstance(b, str) and BOX_RE.match(b) for b in lst):
            boxes = set(lst)
        return {"home": home, "issues": issues, "boxes": boxes}

    def _load_state(self):
        try:
            with open(self.state_path, encoding="utf-8") as f:
                js = json.load(f)
            answered = {n for n in js["answered"] if isinstance(n, int) and not isinstance(n, bool)}
            calls = js["calls"]
            if isinstance(calls, int) and not isinstance(calls, bool) and calls >= 0:
                return answered, calls
        except FileNotFoundError:
            return set(), 0
        except (OSError, ValueError, KeyError, TypeError):
            pass
        # A state file that is there and unreadable: answer nothing more.
        return set(), MAX_CALLS

    def _save_state(self, answered, calls):
        tmp = self.state_path + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        try:
            os.write(fd, json.dumps({"answered": sorted(answered), "calls": calls}).encode("ascii"))
            os.fsync(fd)
        finally:
            os.close(fd)
        os.rename(tmp, self.state_path)

    # -- the checks -----------------------------------------------------------

    def _issue(self, args):
        n = args.get("issue")
        if isinstance(n, bool) or not isinstance(n, int):
            raise Refused("issue must be the diagnosis's number")
        if self.home is None:
            raise Refused("no diagnoses were staged for this wake")
        if n not in self.issues:
            raise Refused("#%d is not one of this wake's diagnoses (%s)" % (
                n, ", ".join("#%d" % i for i in sorted(self.issues)) or "none"))
        if n in self.answered:
            raise Refused("#%d was already answered in this wake" % n)
        return n

    def _reason(self, args):
        r = args.get("reason")
        if not isinstance(r, str) or not r.strip():
            raise Refused("reason must say why, in plain text")
        if len(r) > REASON_MAX:
            raise Refused("reason is %d characters; at most %d" % (len(r), REASON_MAX))
        if ACTION_LINE_RE.search(r):
            raise Refused("reason may not carry a `crew-action:` line: the action is the tool's arguments")
        if any(ord(c) < 32 and c not in "\n\t" for c in r):
            raise Refused("reason may not carry control characters")
        return r.strip()

    def _only(self, args, allowed):
        extra = sorted(set(args) - set(allowed))
        if extra:
            raise Refused("unexpected argument(s): %s" % ", ".join(extra))

    def _hold_until(self, when):
        if not isinstance(when, str) or not WHEN_RE.match(when):
            raise Refused("a hold reads: hold <target> <lane> until <YYYY-MM-DDTHH:MMZ>")
        try:
            t = datetime.datetime.strptime(when, "%Y-%m-%dT%H:%MZ").replace(tzinfo=datetime.timezone.utc)
        except ValueError:
            raise Refused("'%s' is not a time" % when)
        epoch = t.timestamp()
        now = self.now()
        if not now < epoch < now + HOLD_MAX_S:
            raise Refused("the hold's time must be within the next 8 days")

    def remedy(self, args):
        self._only(args, ("issue", "action", "target", "lane", "until", "reason"))
        n = self._issue(args)
        act = args.get("action")
        if act not in ACTIONS:
            raise Refused("'%s' is not an action the host runs (%s)" % (act, ", ".join(ACTIONS)))
        target = args.get("target")
        if not isinstance(target, str) or not BOX_RE.match(target):
            raise Refused("target must be a box name")
        if self.boxes is None:
            raise Refused("the engine staged no list of boxes for this wake, so no box action can be checked")
        if target not in self.boxes:
            raise Refused("'%s' is no project fleet's member" % target)
        if act == "hold":
            lane = args.get("lane")
            if not isinstance(lane, str) or not LANE_RE.match(lane):
                raise Refused("a hold reads: hold <target> <lane> until <YYYY-MM-DDTHH:MMZ>")
            self._hold_until(args.get("until"))
            line = "crew-action: hold %s %s until %s" % (target, lane, args["until"])
        else:
            if "lane" in args or "until" in args:
                raise Refused("only a hold takes a lane and a time")
            line = "crew-action: %s %s" % (act, target)
        reason = self._reason(args)
        fields = {"action": act, "target": target}
        if act == "hold":
            fields.update({"lane": args["lane"], "until": args["until"]})
        return self._post(n, line, reason, fields)

    def no_remedy(self, args):
        self._only(args, ("issue", "reason"))
        n = self._issue(args)
        reason = self._reason(args)
        return self._post(n, "crew-action: none", reason, {"action": "none"})

    # -- the one write --------------------------------------------------------

    def _post(self, n, line, reason, fields):
        if self.calls >= MAX_CALLS:
            raise Refused("this wake has answered %d diagnoses, the most it may" % MAX_CALLS)
        now = self.now()
        stamp = time.strftime("%Y%m%dT%H%M%S", time.gmtime(now))
        mid = "%s.%06d.%d.%s" % (stamp, int((now % 1) * 1e6), os.getpid(), os.urandom(4).hex())
        msg = {"type": "remedy", "repo": self.home, "ref": "issue/%d" % n, "line": line, "body": reason}
        msg.update(fields)
        msg.update({"id": mid, "posted_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now))})
        data = json.dumps(msg, ensure_ascii=True, separators=(",", ":")) + "\n"
        if len(data) > BUS_MAX_BYTES:
            raise Refused("the answer is past the bus's %d bytes" % BUS_MAX_BYTES)
        box = os.path.join(self.dir, "outbox")
        for d in ("tmp", "new", "cur"):
            os.makedirs(os.path.join(box, d), mode=0o700, exist_ok=True)
        # Counted before it is written: a crash between the two loses one
        # answer, never answers twice.
        self._save_state(self.answered | {n}, self.calls + 1)
        tmp = os.path.join(box, "tmp", mid)
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        try:
            os.write(fd, data.encode("ascii"))
            os.fsync(fd)
        finally:
            os.close(fd)
        os.rename(tmp, os.path.join(box, "new", mid))
        self.answered.add(n)
        self.calls += 1
        return "Queued for the host: on #%d it comments your reason ending in `%s`, and labels it. You run nothing." % (
            n, line)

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


def handle(mech, req):
    """One request in, one response out (None for a notification)."""
    if not isinstance(req, dict) or req.get("jsonrpc") != "2.0" or not isinstance(req.get("method"), str):
        return _error(req.get("id") if isinstance(req, dict) else None, -32600, "invalid request")
    method, rid, params = req["method"], req.get("id"), req.get("params") or {}
    if "id" not in req:
        return None                                   # notifications/initialized and the like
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
            text = mech.call(name, params.get("arguments") or {})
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
        sys.stderr.write("usage: crew-mcp-mechanic.py --dir <state dir>\n")
        return 2
    _clean_env(argv)
    mech = Mechanic(state_dir)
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
                    resp = handle(mech, req)
                except Exception as e:                      # noqa: BLE001 — one bad request never ends the loop
                    rid = req.get("id") if isinstance(req, dict) else None
                    resp = _error(rid if isinstance(rid, (int, str)) else None, -32603,
                                  "internal error: %s" % type(e).__name__)
        if resp is not None:
            # ASCII on the wire: no string the request smuggled in can fail to encode.
            out.write((json.dumps(resp, ensure_ascii=True) + "\n").encode("ascii"))
            out.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
