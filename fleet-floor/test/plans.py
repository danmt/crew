#!/usr/bin/env python3
"""The planner's records and the engine's half of the planner service
(#1042, floor/plans.py), offline: GitHub is a function the test answers.

Covered: the store's tables (schema v3); the registry (the planner's service
stream only); floor/services.py (the planner's switch in its own chair fleet);
requests and the per-class autonomy, each an event with its row; every
message read again against its own wake's staging and the project fleets
read now (refs, repositories, periods, vocabulary, bounds, the text rule
shared with the MCP server); a plan stored, versioned and its item marked
handed; an act always a proposal with its class, a card under propose and
applied at once as the App under direct; a duplicate stored once; a route
always a card; approve applying what was written (a label move, a comment
exactly once by its marker), double approve one event, a closed target
failing back to the operator, GitHub not answering failing with a retry and
a lost post never posted twice; dismiss with its reason; an answer closing
its request; Needs you's cards; the host's items and staging (plan and
digest due, escalations, caps); a restart re-queuing what had no outcome.
"""

import base64
import contextlib
import fcntl
import io
import hashlib
import importlib.util
import json
import sqlite3
import subprocess
import threading
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer
import os
import shutil
import sys
import tempfile
import time

TMP = tempfile.mkdtemp(prefix="crew-plans-test.")
os.environ["CREW_ENGINE_DIR"] = os.path.join(TMP, "state", "engine")
os.environ["CREW_HOST_STATE_DIR"] = os.path.join(TMP, "state")
os.environ["CREW_MAINTAIN_DIR"] = os.path.join(TMP, "state", "maintain")
os.environ["CREW_CONFIG_DIR"] = os.path.join(TMP, "fleets", "planner")
os.environ["CREW_FLEETS_DIR"] = os.path.join(TMP, "fleets")
os.environ["CREW_ETC_DIR"] = os.path.join(TMP, "etc")
os.environ["CREW_FLOOR_STORE"] = os.path.join(TMP, "fleet.sqlite")
os.environ["CREW_GITHUB_API"] = "http://127.0.0.1:9"
os.environ["CREW_BOX_ENTRY_MODE"] = "user"
FLEETS = os.environ["CREW_FLEETS_DIR"]
for fid, roster, repo in (("planner", "p1 claude planner\n", "acme/log"), ("alpha", "a1 claude builder\n", "acme/a"),
                          ("beta", "b1 claude builder\n", "acme/b"), ("mechanic", "m1 claude mechanic\n", "acme/m")):
    d = os.path.join(FLEETS, fid)
    os.makedirs(d)
    with open(os.path.join(d, "fleet.roster"), "w") as f:
        f.write(roster)
    with open(os.path.join(d, "fleet.conf"), "w") as f:
        f.write("FLEET_REPO=%s\n" % repo)
PLAN = os.environ["CREW_CONFIG_DIR"]
SD = os.path.join(PLAN, "service")
os.makedirs(os.path.join(SD, "staged.d"))
STORE = os.environ["CREW_FLOOR_STORE"]

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "server"))
from floor import bus, plans, queue, services, store  # noqa: E402

spec = importlib.util.spec_from_file_location("mcp_planner", os.path.join(ROOT, "shared", "bin", "crew-mcp-planner.py"))
mcp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mcp)

failures = []
passed = 0


def t(name, want, got):
    global passed
    if want == got:
        passed += 1
        print("ok   plans: " + name)
    else:
        failures.append(name)
        print("FAIL plans: %s  — expected [%r] got [%r]" % (name, want, got))


APP = "crew-engine[bot]"
WAKE = "20261214T090000Z-42"
KEY = "hostbox/crew-svc-planner-host"
REPOS = {"acme/a": "alpha", "acme/b": "beta"}
STAGING = {
    "wake": WAKE, "mode": "plan", "date": "2026-12-14", "week": "2026-W51",
    "items": [{"key": "plan:2026-12-14", "kind": "plan", "period": "2026-12-14"},
              {"key": "digest:2026-W51", "kind": "digest", "period": "2026-W51"},
              {"key": "esc:acme/a#3 2026-12-14T08:00:00Z", "kind": "escalation", "ref": "acme/a#3"},
              {"key": "request:1", "kind": "request", "id": 1}],
    "repos": [{"repo": "acme/a", "fleet": "alpha", "issues": [{"n": 3}, {"n": 5}, {"n": 6}]},
              {"repo": "acme/b", "fleet": "beta", "issues": [{"n": 7}]},
              {"repo": "acme/gone", "fleet": "old", "issues": [{"n": 1}]}],
    "store": {}}
with open(os.path.join(SD, "staged.d", WAKE + ".json"), "w") as f:
    json.dump(STAGING, f)
STAGE = plans.facts(STAGING)
seq = [0]


def mid():
    seq[0] += 1
    return "20261214T09%02d%02d.000001.1.ab" % (seq[0] // 60, seq[0] % 60)


def msg(mtype, **kw):
    m = {"type": mtype, "wake": WAKE}
    m.update(kw)
    return {k: v for k, v in m.items() if v is not None}


PLAN_MSG = dict(kind="daily", period="2026-12-14", summary="ship the auth refactor first", body="# Today\n- a then b",
                items=[{"key": "auth", "title": "Auth refactor", "repos": ["acme/a"], "refs": ["acme/a#5"],
                        "status": "active", "order": 0},
                       {"key": "ui", "title": "UI on new auth", "repos": ["acme/b"], "refs": ["acme/b#7"],
                        "status": "blocked", "blocked_by": ["auth"], "order": 1}])
PRIO = dict(**{"class": "priority"}, change={"issue": "acme/a#5", "priority": "p0"}, summary="auth first",
            why="it unblocks b", read=["acme/a#5"])


def refusal(mtype, m, stage=STAGE, repos=REPOS):
    try:
        plans.parse(mtype, m, stage, repos)
        return "accepted"
    except plans.Refused as e:
        return str(e)


def issue(n, state="open", labels=()):
    return {"number": n, "state": state, "labels": [{"name": x} for x in labels], "user": {"login": "x", "type": "User"}}


class GH:
    """A stub GitHub: issues by "repo#n", their comments, and what was written."""

    def __init__(self, issues=None, fail=None, lost=()):
        self.issues = dict(issues or {})
        self.comments = {}
        self.calls = []
        self.fail = dict(fail or {})
        self.lost = set(lost)
        self.lists = {}
        self.events = {}                    # an issue's events, by "repo#n"
        self.ids = 1000
        self.paged = False                  # comments read a page of per_page at a time
        self.gate = None                    # (entered, release): a write waits on release
        self.gq_ids = []                    # the ids of each GraphQL read, counted

    def __call__(self, method, path, token, body=None):
        if self.gate is not None and method != "GET":
            self.gate[0].set()
            self.gate[1].wait(20)
        self.calls.append((method, path, body))
        for (m, frag), st in list(self.fail.items()):
            if m == method and frag in path:
                if st == "raise":
                    raise OSError("reset")
                return st if isinstance(st, tuple) else (st, None)
        p = path.split("?")[0]
        parts = p.split("/")
        repo = "/".join(parts[2:4])
        if (method, p) in self.lost:
            self.lost.discard((method, p))
            self.__call__(method, path, token, body)
            self.calls.pop()
            return 0, None
        if method == "POST" and p == "/graphql":
            ids = (body or {}).get("variables", {}).get("ids") or []
            self.gq_ids.append(len(ids))
            if len(ids) > 100:                      # as GitHub answers it (ARGUMENT_LIMIT)
                return 200, {"data": None, "errors": [{"type": "ARGUMENT_LIMIT", "message": "You may not provide"
                                                       " more than 100 node ids; you provided %d." % len(ids)}]}
            byid = {c_.get("node_id"): c_ for cs_ in self.comments.values() for c_ in cs_ if c_.get("node_id")}
            return 200, {"data": {"nodes": [
                {"id": i, "lastEditedAt": byid[i].get("_edited"),
                 "author": {"login": byid[i].get("_author") or byid[i]["user"]["login"]},
                 "editor": {"login": byid[i]["_editor"]} if byid[i].get("_editor") else None}
                if i in byid else None for i in ids]}}
        if method == "GET" and p in self.lists:
            return 200, self.lists[p]
        if len(parts) < 6:
            return 404, None
        ref = "%s#%s" % (repo, parts[5])
        if method == "GET" and len(parts) == 6:
            return (200, self.issues[ref]) if ref in self.issues else (404, None)
        if method == "GET" and p.endswith("/events"):
            return 200, list(self.events.get(ref, []))
        if method == "GET" and p.endswith("/comments"):
            cs = list(self.comments.get(ref, []))
            if self.paged:
                qs = urllib.parse.parse_qs(path.partition("?")[2])
                per, page = int(qs.get("per_page", ["30"])[0]), int(qs.get("page", ["1"])[0])
                cs = cs[(page - 1) * per:page * per]
            return 200, cs
        if method == "POST" and p.endswith("/comments"):
            self.ids += 1
            self.comments.setdefault(ref, []).append({"id": self.ids, "body": body["body"],
                                                      "user": {"login": APP, "type": "Bot"}})
            return 201, {}
        if method == "POST" and p.endswith("/labels"):
            have = [x["name"] for x in self.issues[ref]["labels"]]
            self.issues[ref]["labels"] += [{"name": x} for x in body["labels"] if x not in have]
            return 200, []
        if method == "DELETE" and "/labels/" in p:
            gone = urllib.parse.unquote(parts[-1])
            self.issues[ref]["labels"] = [x for x in self.issues[ref]["labels"] if x["name"] != gone]
            return 200, []
        return 404, None

    def writes(self):
        return [c for c in self.calls if c[0] != "GET" and c[1] != "/graphql"]


def token(_repo):
    return {"token": "ghs_x", "actor": APP}


marked = []


def mark(role, key):
    marked.append((role, key))
    return True


def _staged_err(w):
    try:
        plans.staged(w, SD)
        return "found"
    except plans.Refused as e:
        return str(e)


def _apply_err(gh):
    """apply_change on a repository no project fleet owns now."""
    row = {"id": 9, "class": "priority", "change_json": json.dumps({"issue": "acme/a#5", "priority": "p1"}),
           "acted_by": "dan", "why": "", "summary": ""}
    try:
        plans.apply_change(row, gh=gh, token_of=token, repos={"acme/b": "beta"})
        return "applied"
    except plans.Refused as e:
        return str(e)


def _apply_row(row, gh, repos, what="msg"):
    """apply_change of ROW: "applied", or the refusal (its text, or its kind)."""
    try:
        plans.apply_change(row, gh=gh, token_of=token, repos=repos)
        return "applied"
    except plans.Refused as e:
        return e.kind if what == "kind" else str(e)


def run(mtype, m, gh=None, **kw):
    return plans.handle(KEY, mtype, kw.pop("msg_id", None) or mid(), m, repos=REPOS, gh=gh or GH(), token_of=token,
                        mark=mark, prefix="priority:", **kw)


def q(sql, *a):
    c = store.connect(STORE)
    try:
        return [tuple(r) for r in c.execute(sql, a).fetchall()]
    finally:
        c.close()


try:
    # --- the store and the registry ----------------------------------------------
    store.init(STORE)
    t("schema-is-v3", [("3",)], q("SELECT value FROM meta WHERE key='schema_version'"))
    t("the-planner-tables", ["decisions", "plan_items", "planner_autonomy", "planner_requests", "plans", "proposals"],
      sorted(r[0] for r in q("SELECT name FROM sqlite_master WHERE type='table' AND (name LIKE 'plan%' OR name IN"
                             " ('proposals','decisions'))")))
    plans.register()
    for ty in plans.TYPES:
        t("%s-from-the-service-stream-only" % ty, ("service", {"planner"}), (bus.TYPES[ty]["via"], bus.TYPES[ty]["roles"]))
    raw = json.dumps(dict(msg("planner-plan", **PLAN_MSG), id="j1")).encode()
    t("a-planner-box-may-not-post-a-plan", "rejected", bus.judge(raw, ["planner"], via="box")[1])
    t("the-mechanic-service-may-not-post-one", "rejected", bus.judge(raw, ["mechanic"], via="service")[1])
    t("the-planner-service-may", "accepted", bus.judge(raw, ["planner"], via="service")[1])
    t("no-switch-no-planner-service", [], services.configured())
    with open(os.path.join(PLAN, "fleet.conf"), "a") as f:
        f.write("PLANNER_SERVICE_BOX=hostbox\n")
    t("its-switch-in-its-chair-fleet", [("hostbox", "planner", "host")], services.configured())
    t("the-role-of-its-stream", ["planner"], services.roles_for(KEY))
    t("the-alpha-fleet-collects-no-planner", [], services.configured(os.path.join(FLEETS, "alpha")))

    # --- requests and autonomy -------------------------------------------------------
    st, js = plans.request("look at the auth refactor", "dan")
    t("a-request-is-stored-open", (200, "R-1"), (st, js.get("ref")))
    t("...as a row", [(1, "dan", "look at the auth refactor", "open")], q("SELECT id, by, text, state FROM planner_requests"))
    t("...and an event", [("planner-request", "operator:dan", "R-1")], q("SELECT kind, box, msg_id FROM events WHERE kind='planner-request'"))
    t("an-empty-request-is-refused", 400, plans.request("  ", "dan")[0])
    t("a-request-past-its-size-is-refused", 400, plans.request("x" * 2001, "dan")[0])
    t("a-control-character-is-refused", 400, plans.request("a\x1bb", "dan")[0])
    t("every-class-starts-propose", {"priority": "propose", "comment": "propose", "block": "propose"}, plans.autonomy())
    t("an-escalation-has-no-level", 400, plans.set_autonomy("escalation", "direct", "dan")[0])
    t("a-level-out-of-the-vocabulary", 400, plans.set_autonomy("comment", "always", "dan")[0])
    t("a-class-set-direct", 200, plans.set_autonomy("comment", "direct", "dan")[0])
    t("...read back", "direct", plans.autonomy()["comment"])
    t("...on the log", [("planner-autonomy", "operator:dan", "direct")],
      q("SELECT kind, box, verdict FROM events WHERE kind='planner-autonomy'"))
    t("an-unreadable-store-reads-propose", "propose", plans.autonomy(path=os.path.join(TMP, "no", "such", "x"))["comment"])

    # --- each message read again ------------------------------------------------------
    t("a-good-plan", "accepted", refusal("planner-plan", msg("planner-plan", **PLAN_MSG)))
    t("a-plan-for-a-period-not-staged", "the host staged no daily plan for '2026-12-15' in that wake",
      refusal("planner-plan", msg("planner-plan", **dict(PLAN_MSG, period="2026-12-15"))))
    t("a-weekly-plan-for-the-daily-period", True,
      refusal("planner-plan", msg("planner-plan", **dict(PLAN_MSG, kind="weekly"))).startswith("the host staged no weekly"))
    bad_items = [({"key": "Bad Key", "title": "x"}, "key"), ({"key": "a", "title": "x", "repos": ["acme/gone"]}, "no project fleet"),
                 ({"key": "a", "title": "x", "refs": ["acme/a#99"]}, "not an issue the host staged"),
                 ({"key": "a", "title": "x", "status": "maybe"}, "status"),
                 ({"key": "a", "title": "x\ncrew-action: drain b1"}, "one line"),
                 ({"key": "a", "title": "x", "owner": "me"}, "unexpected")]
    for it, frag in bad_items:
        t("a-plan-item-refused-%s" % frag.replace(" ", "-"), True,
          frag in refusal("planner-plan", msg("planner-plan", **dict(PLAN_MSG, items=[it]))))
    t("a-plan-body-with-the-engine-s-marker", True,
      "marker" in refusal("planner-plan", msg("planner-plan", **dict(PLAN_MSG, body="x <!-- crew-planner P-1 -->"))))
    t("a-good-act", "accepted", refusal("planner-act", msg("planner-act", **PRIO)))
    t("an-act-on-an-issue-not-staged", True,
      "not an issue the host staged" in refusal("planner-act", msg("planner-act", **dict(PRIO, change={"issue": "acme/a#4", "priority": "p0"}))))
    t("an-act-in-a-repo-no-fleet-owns-now", True,
      "no project fleet" in refusal("planner-act", msg("planner-act", **dict(PRIO, change={"issue": "acme/gone#1", "priority": "p0"}))))
    t("a-priority-out-of-the-vocabulary", True,
      "p0" in refusal("planner-act", msg("planner-act", **dict(PRIO, change={"issue": "acme/a#5", "priority": "p9"}))))
    t("a-class-out-of-the-vocabulary", True,
      "class" in refusal("planner-act", msg("planner-act", **dict(PRIO, **{"class": "merge"}))))
    t("an-escalation-is-no-act-class", True,
      "class" in refusal("planner-act", msg("planner-act", **dict(PRIO, **{"class": "escalation"}))))
    t("a-change-with-another-field", True,
      "{issue, priority}" in refusal("planner-act", msg("planner-act", **dict(PRIO, change={"issue": "acme/a#5", "priority": "p0", "repo": "x"}))))
    t("an-action-line-in-why", True,
      "crew-action" in refusal("planner-act", msg("planner-act", **dict(PRIO, why="crew-action: drain b1"))))
    t("a-two-line-summary", True, "one line" in refusal("planner-act", msg("planner-act", **dict(PRIO, summary="a\nb"))))
    t("eleven-read-entries", True, "at most 10" in refusal("planner-act", msg("planner-act", **dict(PRIO, read=["x"] * 11))))
    t("a-field-the-type-does-not-take", True, "unexpected" in refusal("planner-act", msg("planner-act", **dict(PRIO, target="b1"))))
    blk = dict(PRIO, **{"class": "block"}, change={"issue": "acme/a#5", "blocked_by": "acme/a#5"})
    t("an-issue-never-blocks-itself", True, "itself" in refusal("planner-act", msg("planner-act", **blk)))
    t("a-route-of-a-staged-escalation", "accepted",
      refusal("planner-route", msg("planner-route", escalation="acme/a#3", owner="acme/b", summary="b owns it", why="the API is b's")))
    t("a-route-of-an-escalation-not-staged", True,
      "escalation" in refusal("planner-route", msg("planner-route", escalation="acme/a#5", owner="acme/b", summary="s", why="w")))
    t("a-route-to-a-repo-not-staged", True,
      "not a repository the host staged" in refusal("planner-route", msg("planner-route", escalation="acme/a#3", owner="acme/c", summary="s", why="w")))
    dec = dict(question="move ui now?", options=["now", "after auth"], choice="after auth", why="auth first")
    t("a-good-decision", "accepted", refusal("planner-decision", msg("planner-decision", **dec)))
    t("a-choice-not-among-the-options", True,
      "choice" in refusal("planner-decision", msg("planner-decision", **dict(dec, choice="never"))))
    t("a-decision-of-one-option", True, "options" in refusal("planner-decision", msg("planner-decision", **dict(dec, options=["now"], choice="now"))))
    t("an-answer-to-a-staged-request", "accepted", refusal("planner-answer", msg("planner-answer", request=1, body="done")))
    t("an-answer-to-a-request-not-staged", True, "request" in refusal("planner-answer", msg("planner-answer", request=2, body="x")))
    t("a-request-that-is-true-is-no-id", True, "request" in refusal("planner-answer", msg("planner-answer", request=True, body="x")))
    t("a-message-naming-no-wake", "the message names no wake the host staged", _staged_err(None))
    t("a-wake-the-host-never-staged", True, "no record" in _staged_err("20261214T090000Z-9"))
    t("its-own-wake-is-found", True, "acme/a#3" in plans.staged(WAKE, SD)["escalations"])

    # --- a plan, end to end --------------------------------------------------------------
    marked.clear()
    r = run("planner-plan", msg("planner-plan", **PLAN_MSG))
    t("a-plan-is-stored", ("stored", "daily:2026-12-14", 1), (r["outcome"], r.get("plan"), r.get("version")))
    t("...its items, with their fleets", [("auth", '["alpha"]', "active", 0), ("ui", '["beta"]', "blocked", 1)],
      q("SELECT key, fleets_json, status, ord FROM plan_items WHERE plan_id='daily:2026-12-14' ORDER BY ord"))
    t("...its item marked handed", [("planner", "plan:2026-12-14")], marked)
    t("...one outcome on the log", 1, len(q("SELECT 1 FROM events WHERE kind='planner-outcome'")))
    again = mid()
    run("planner-plan", msg("planner-plan", **dict(PLAN_MSG, summary="v2")), msg_id=again)
    t("a-second-version-supersedes-the-first", [(1, 1), (2, 0)],
      q("SELECT version, superseded_at IS NOT NULL FROM plans WHERE id='daily:2026-12-14' ORDER BY version"))
    t("the-same-message-again-is-answered-once", None, run("planner-plan", msg("planner-plan", **PLAN_MSG), msg_id=again))
    # The race handle's own check cannot see: accept, twice, for one message.
    dup_id = mid()
    ask_ = plans.parse("planner-decision", msg("planner-decision", **dec), STAGE, REPOS)
    first = plans.accept(KEY, dup_id, "planner-decision", WAKE, ask_)
    t("accept-of-a-message-already-answered-stores-nothing", (True, None, 1),
      (first[0] is not None, plans.accept(KEY, dup_id, "planner-decision", WAKE, ask_)[0],
       len(q("SELECT 1 FROM decisions WHERE msg_id=?", dup_id))))
    r = run("planner-plan", msg("planner-plan", **dict(PLAN_MSG, kind="weekly", period="2026-W51")))
    t("a-weekly-plan-is-the-digest-with-the-engine-s-spend", ("stored", 1),
      (r["outcome"], len(q("SELECT 1 FROM plans WHERE kind='weekly' AND spend_json IS NOT NULL"))))
    r = run("planner-plan", msg("planner-plan", **dict(PLAN_MSG, period="2026-12-15")))
    t("a-refused-plan-is-recorded-refused", ("refused", 0),
      (r["outcome"], len(q("SELECT 1 FROM plans WHERE period='2026-12-15'"))))
    r = run("planner-plan", msg("planner-plan", **PLAN_MSG), msg_id="not-the-server-s-id")
    t("a-message-id-the-server-never-writes", "refused", r["outcome"])

    # --- acts: always a proposal, its class's level decides ----------------------------
    gh = GH({"acme/a#5": issue(5, labels=("priority:p2", "bug")), "acme/a#6": issue(6), "acme/a#3": issue(3),
             "acme/b#7": issue(7)})
    r = run("planner-act", msg("planner-act", **PRIO), gh=gh)
    t("a-priority-act-under-propose-is-a-proposal", ("proposed", "P-1"), (r["outcome"], r.get("proposal")))
    t("...and nothing is written to GitHub", [], gh.writes())
    t("...its row records its class and level", [(1, "priority", "proposed", "propose")],
      q("SELECT id, class, state, level FROM proposals"))
    cards = plans.needs_items(STORE)
    t("...a Needs-you card with its class", [("planner", "priority", "priority", "P-1", True)],
      [(c["source"], c["kind"], c["class"], c["ref"], c["untrusted"]) for c in cards])
    t("...the card's title is the planner's summary", "auth first", cards[0]["title"])
    r = run("planner-act", msg("planner-act", **PRIO), gh=gh)
    t("the-same-act-again-is-a-duplicate", ("duplicate", "P-1", 1),
      (r["outcome"], r.get("proposal"), len(q("SELECT 1 FROM proposals"))))
    com = dict(PRIO, **{"class": "comment"}, change={"issue": "acme/a#6", "body": "see `auth` first ```"}, summary="tell a6")
    r = run("planner-act", msg("planner-act", **com), gh=gh)
    t("a-comment-under-direct-is-applied-at-once", ("accepted", True, "P-2"), (r["outcome"], r.get("applied"), r.get("proposal")))
    posted = gh.comments.get("acme/a#6", [])
    t("...one comment, as the App", 1, len(posted))
    IDENT = q("SELECT value FROM meta WHERE key='planner_ident'")[0][0]
    t("...ending with the planner's marker, the store's identity in it", True,
      posted[0]["body"].endswith("<!-- crew-planner %s P-2 -->" % IDENT) and len(IDENT) == 12)
    t("...the planner's words fenced past their backticks", True, "````text\nsee `auth` first ```\n````" in posted[0]["body"])
    t("...says it was applied directly", True, "applied directly: its class is direct" in posted[0]["body"])
    t("...its row applied, by autonomy", [("applied", "autonomy:comment")], q("SELECT state, acted_by FROM proposals WHERE id=2"))
    t("...no card for it", ["P-1"], [c["ref"] for c in plans.needs_items(STORE)])

    # --- approve: what was written, as the App -------------------------------------------
    st, js = plans.approve("P-1", "dan", gh=gh, token_of=token, repos=REPOS, prefix="priority:")
    t("approve-applies-the-priority", (200, "applied"), (st, js.get("state")))
    t("...the label moved one way", ["bug", "priority:p0"], sorted(x["name"] for x in gh.issues["acme/a#5"]["labels"]))
    t("...the approve and the apply on the log", [("planner-approve", "operator:dan", "P-1:1"), ("planner-applied", "engine", "P-1:1")],
      q("SELECT kind, box, msg_id FROM events WHERE kind IN ('planner-approve','planner-applied') AND msg_id LIKE 'P-1:%' ORDER BY seq"))
    st, js = plans.approve("P-1", "dan", gh=gh, token_of=token, repos=REPOS)
    t("a-second-approve-is-refused", (400, "P-1 is already applied"), (st, js.get("error")))
    t("...and is no second event", 1, len(q("SELECT 1 FROM events WHERE kind='planner-approve' AND msg_id LIKE 'P-1:%'")))
    t("approve-of-no-such-proposal", 404, plans.approve("P-99", "dan", gh=gh, token_of=token, repos=REPOS)[0])
    t("approve-of-a-ref-that-is-no-proposal", 400, plans.approve("12", "dan")[0])

    # A closed target fails back to the operator, never silently.
    plans.set_autonomy("comment", "propose", "dan")
    blk = dict(PRIO, **{"class": "block"}, change={"issue": "acme/b#7", "blocked_by": "acme/a#5"}, summary="b waits on a")
    r = run("planner-act", msg("planner-act", **blk), gh=gh)
    pid = r["proposal"]
    gh.issues["acme/b#7"]["state"] = "closed"
    st, js = plans.approve(pid, "dan", gh=gh, token_of=token, repos=REPOS)
    t("approve-on-a-closed-issue-fails", (400, "failed"), (st, js.get("state")))
    t("...and says why", True, "acme/b#7 is closed now" in js.get("error", ""))
    card = [c for c in plans.needs_items(STORE) if c["ref"] == pid]
    t("...it waits in Needs you as failed", ("failed", True), (card[0]["state"], card[0]["title"].startswith("failed")))
    gh.issues["acme/b#7"]["state"] = "open"
    st, js = plans.approve(pid, "dan", gh=gh, token_of=token, repos=REPOS)
    t("approving-it-again-applies-it", (200, "applied"), (st, js.get("state")))
    t("...its Blocked by comment", True, "**Blocked by** acme/a#5" in gh.comments["acme/b#7"][0]["body"])
    t("...two approve events, two attempts", 2, len(q("SELECT 1 FROM events WHERE kind='planner-approve' AND msg_id LIKE ?", pid + ":%")))

    # GitHub not answering: failed, with a retry; a lost post is never posted twice.
    com2 = dict(com, change={"issue": "acme/a#3", "body": "routed"}, summary="tell a3")
    pid = run("planner-act", msg("planner-act", **com2), gh=gh)["proposal"]
    gh.fail = {("POST", "/repos/acme/a/issues/3/comments"): 502}
    st, js = plans.approve(pid, "dan", gh=gh, token_of=token, repos=REPOS)
    t("github-not-answering-fails-with-a-retry", (400, True), (st, "approve it again to retry" in js.get("error", "")))
    gh.fail = {}
    gh.lost = {("POST", "/repos/acme/a/issues/3/comments")}
    st, js = plans.approve(pid, "dan", gh=gh, token_of=token, repos=REPOS)
    t("a-post-that-landed-unanswered-fails", 400, st)
    st, js = plans.approve(pid, "dan", gh=gh, token_of=token, repos=REPOS)
    t("...approved again, it finds its marker", (200, True), (st, js.get("message", "").startswith("already commented")))
    t("...and the comment is there once", 1, len(gh.comments["acme/a#3"]))
    t("a-repo-no-fleet-owns-now-fails", "acme/a is no project fleet's repository now", _apply_err(gh))

    # --- dismiss -------------------------------------------------------------------------------
    pid = run("planner-act", msg("planner-act", **dict(PRIO, change={"issue": "acme/a#6", "priority": "p3"}, summary="a6 later")),
              gh=gh)["proposal"]
    st, js = plans.dismiss(pid, "dan", "not now: a6 is the demo")
    t("dismiss-with-a-reason", (200, "dismissed"), (st, js.get("state")))
    t("...on the log with its reason", [("planner-dismiss", "operator:dan", "not now: a6 is the demo")],
      q("SELECT kind, box, reason FROM events WHERE kind='planner-dismiss'"))
    t("...staged to the next wake, with the reason", True,
      any(p["ref"] == pid and p["state"] == "dismissed" and p["reason"] == "not now: a6 is the demo"
          for p in plans.store_view(STORE)["proposals"]))
    t("a-dismissed-proposal-is-not-approved", 400, plans.approve(pid, "dan", gh=gh, token_of=token, repos=REPOS)[0])

    # --- a route: always a card; approve comments the routing, files nothing ----------------
    plans.set_autonomy("comment", "direct", "dan")
    marked.clear()
    r = run("planner-route", msg("planner-route", escalation="acme/a#3", owner="acme/b", summary="b owns the API",
                                 why="the endpoint is b's", read=["acme/a#3"]), gh=gh)
    t("a-route-is-always-a-proposal", ("proposed", "escalation", "propose"),
      (r["outcome"],) + q("SELECT class, level FROM proposals WHERE id=?", int(r["proposal"][2:]))[0])
    t("...its escalation marked handed", [("planner", "esc:acme/a#3 2026-12-14T08:00:00Z")], marked)
    n0 = len(gh.writes())
    st, js = plans.approve(r["proposal"], "dan", gh=gh, token_of=token, repos=REPOS)
    t("approving-a-route-comments-on-the-escalation", (200, 1), (st, len(gh.writes()) - n0))
    t("...naming the owner and the maintainer's wait", True,
      "routes this escalation to **acme/b**" in gh.comments["acme/a#3"][-1]["body"] and "#986" in gh.comments["acme/a#3"][-1]["body"])
    t("...and files no issue", [], [c for c in gh.writes() if c[1].endswith("/issues")])

    # --- a decision and an answer -------------------------------------------------------------
    r = run("planner-decision", msg("planner-decision", **dec))
    t("a-decision-is-stored", ("stored", [("after auth", '["now", "after auth"]')]),
      (r["outcome"], q("SELECT choice, options_json FROM decisions WHERE msg_id != ?", dup_id)))
    marked.clear()
    r = run("planner-answer", msg("planner-answer", request=1, body="auth lands first; ui follows"))
    t("an-answer-closes-its-request", ("stored", [("answered", "auth lands first; ui follows")]),
      (r["outcome"], q("SELECT state, answer FROM planner_requests WHERE id=1")))
    t("...marked handed", [("planner", "request:1")], marked)

    # --- Needs you through the queue --------------------------------------------------------
    pid = run("planner-act", msg("planner-act", **dict(PRIO, change={"issue": "acme/b#7", "priority": "p1"}, summary="b7 up")),
              gh=gh)["proposal"]
    real = (queue._cli_json, queue._chair_home)
    queue._cli_json, queue._chair_home = (lambda args: None), (lambda chair: None)
    try:
        snap = queue.snapshot()
        st, js = queue.reject("planner", pid, "dan", "later")
    finally:
        queue._cli_json, queue._chair_home = real
    t("needs-you-lists-the-planner-card", True, any(i["ref"] == pid and i["source"] == "planner" for i in snap["items"]))
    t("needs-you-reject-dismisses-it", (200, "dismissed"), (st, js.get("state")))
    t("needs-you-approve-of-a-proposal-not-held", 404, queue.approve("planner", "P-99", "dan")[0])

    # --- recover: what had no outcome is queued again -----------------------------------------
    c = store.connect(STORE)
    old = "2026-12-01T00:00:00Z"
    for at, m_ in ((store.now_iso(), "20261214T100001.000001.1.ab"), (old, "20261214T100002.000001.1.ab")):
        c.execute("INSERT INTO events(at, kind, box, msg_id, type, verdict, payload) VALUES(?, 'bus-message', ?, ?,"
                  " 'planner-decision', 'accepted', ?)", (at, KEY, m_, json.dumps(msg("planner-decision", **dec))))
    c.close()

    class Asks:
        def __init__(self):
            self.jobs = []

        def submit(self, key, job, what):
            self.jobs.append(key)
            return True
    a = Asks()
    t("recover-queues-the-recent-one", 1, plans.recover(asks=a, now=time.time()))
    t("...by its type and id", [("planner-decision", KEY, "20261214T100001.000001.1.ab", 0)], a.jobs)
    t("...and answers the old one error", [("error",)],
      q("SELECT verdict FROM events WHERE kind='planner-outcome' AND msg_id='20261214T100002.000001.1.ab'"))
    t("on-message-ignores-other-types", False, plans.on_message(KEY, "remedy", {}, "x", asks=a))
    t("on-message-queues-a-planner-type", True, plans.on_message(KEY, "planner-plan", {}, "y", asks=a))

    # --- the host's items and staging ------------------------------------------------------------
    S2 = os.path.join(TMP, "host.sqlite")
    store.init(S2)
    hg = GH()
    hg.lists["/repos/acme/a/issues"] = [{"number": 3, "title": "needs b", "updated_at": "2026-12-14T08:00:00Z", "body": "x" * 5000,
                                         "labels": [{"name": "cross-repo"}]}]
    hg.lists["/repos/acme/b/issues"] = []
    hg.comments["acme/a#3"] = [{"body": "c%d" % i, "user": {"login": "u"}} for i in range(12)]
    mon_7 = time.mktime((2026, 12, 14, 7, 0, 0, 0, 0, -1))
    mon_5 = time.mktime((2026, 12, 14, 5, 0, 0, 0, 0, -1))
    tue_5 = time.mktime((2026, 12, 15, 5, 0, 0, 0, 0, -1))
    plans.request("one", "dan", path=S2)
    keys = lambda its: [i["key"] for i in its]                          # noqa: E731
    its = plans.items(S2, REPOS, hour=6, now=mon_7, gh=hg, token_of=token)
    EK = "esc:acme/a#3 %s.0" % hashlib.sha256(("needs b\n" + "x" * 5000).encode()).hexdigest()[:12]
    t("items-monday-after-the-hour", ["digest:2026-W51", "plan:2026-12-14", "request:1", EK], keys(its))
    t("...an escalation's body is cut", 4000, len(its[-1]["body"]))
    t("items-before-the-hour-owe-no-plan", ["request:1", EK],
      keys(plans.items(S2, REPOS, hour=6, now=mon_5, gh=hg, token_of=token)))
    t("items-a-digest-still-owed-on-tuesday", ["digest:2026-W51", "request:1", EK],
      keys(plans.items(S2, REPOS, hour=6, now=tue_5, gh=hg, token_of=token)))
    c = store.connect(S2)
    c.execute("INSERT INTO plans(id, version, kind, period, created_at) VALUES('daily:2026-12-14', 1, 'daily', '2026-12-14', 'x')")
    c.close()
    t("items-a-stored-plan-is-owed-no-more", False, "plan:2026-12-14" in keys(plans.items(S2, REPOS, hour=6, now=mon_7, gh=hg, token_of=token)))
    t("items-an-unreadable-repo-is-left-out", ["request:1"],
      keys(plans.items(S2, REPOS, hour=6, now=mon_5, gh=hg, token_of=lambda r: None)))
    js = plans.stage(S2, WAKE, its, REPOS, now=mon_7, gh=hg, token_of=token)
    t("stage-mode-digest-before-plan", "digest", js["mode"])
    t("stage-the-escalation-s-last-ten-comments", ["c2", "c11"], [js["items"][-1]["comments"][0]["body"], js["items"][-1]["comments"][-1]["body"]])
    t("stage-the-autonomy", {"priority": "propose", "comment": "propose", "block": "propose"}, js["autonomy"])
    t("stage-each-project-repo", ["acme/a", "acme/b"], [r["repo"] for r in js["repos"]])
    t("stage-its-facts-are-what-the-engine-checks", True, "acme/a#3" in plans.facts(js)["issues"])
    t("stage-events-mode-for-a-request", "events",
      plans.stage(S2, WAKE, [i for i in its if i["kind"] == "request"], REPOS, now=mon_7, gh=hg, token_of=token)["mode"])
    hg.lists["/repos/acme/a/issues"] = [{"number": n, "title": "t" * 200, "labels": [], "updated_at": ""} for n in range(1, 101)]
    real_max = plans.STAGE_MAX_BYTES
    plans.STAGE_MAX_BYTES = 20000
    try:
        js = plans.stage(S2, WAKE, its, REPOS, now=mon_7, gh=hg, token_of=token)
    finally:
        plans.STAGE_MAX_BYTES = real_max
    t("stage-past-its-cap-is-cut-and-marked", (True, 40), (js["truncated"], len(js["repos"][0]["issues"])))

    # === review round 1 (#1060) =============================================================
    WAKE2 = "20261214T091000Z-43"
    ESC_KEY = "esc:acme/a#3 k1"
    STAGING2 = dict(STAGING, wake=WAKE2, mode="events",
                    items=[{"key": ESC_KEY, "kind": "escalation", "ref": "acme/a#3"},
                           {"key": "esc:acme/b#12 k2", "kind": "escalation", "ref": "acme/b#12"}],
                    repos=[{"repo": "acme/a", "fleet": "alpha", "issues": [{"n": n} for n in (3, 8, 9, 10, 11)]},
                           {"repo": "acme/b", "fleet": "beta", "issues": [{"n": 12}, {"n": 13}]}])
    with open(os.path.join(SD, "staged.d", WAKE2 + ".json"), "w") as f:
        json.dump(STAGING2, f)
    S2T = plans.facts(STAGING2)

    def run2(mtype, m, gh=None, **kw):
        return plans.handle(KEY, mtype, kw.pop("msg_id", None) or mid(), dict(m, wake=WAKE2), repos=REPOS,
                            gh=gh or GH(), token_of=kw.pop("token_of", token), mark=mark, prefix="priority:", **kw)

    def pstate(ref):
        return q("SELECT state FROM proposals WHERE id=?", int(ref[2:]))[0][0]

    g2 = GH({"acme/a#%d" % n: issue(n) for n in (3, 8, 9, 10, 11)})
    g2.issues.update({"acme/b#12": issue(12), "acme/b#13": issue(13)})
    for k in ("priority", "comment", "block"):
        plans.set_autonomy(k, "propose", "dan")

    # H3: an approved route's own App comment never hands the escalation back.
    route = dict(escalation="acme/a#3", owner="acme/b", summary="b owns the API", why="the endpoint is b's")
    g2.lists["/repos/acme/a/issues"] = [{"number": 3, "title": "needs b", "body": "the API", "comments": 0,
                                         "updated_at": "2026-12-14T09:00:00Z", "labels": [{"name": "cross-repo"}]}]
    g2.lists["/repos/acme/b/issues"] = []
    k_before = [i["key"] for i in plans.items(STORE, REPOS, hour=25, gh=g2, token_of=token) if i["kind"] == "escalation"]
    # Review round 2, M1: routed and applied under one key, the same route
    # under a new key (a person spoke since) is a card again, never absorbed.
    r0 = run2("planner-route", route, gh=g2)
    t("esc: a re-route to the same owner after the escalation's key moved is a card again",
      ("proposed", True), (r0["outcome"], any(c["ref"] == r0["proposal"] for c in plans.needs_items(STORE))))
    t("esc: ...recording the key it answers", [(ESC_KEY,)], q("SELECT item_key FROM proposals WHERE id=?", int(r0["proposal"][2:])))
    t("esc: ...approved, it is applied", 200, plans.approve(r0["proposal"], "dan", gh=g2, token_of=token, repos=REPOS)[0])
    marked.clear()
    c0 = len(g2.comments.get("acme/a#3", []))
    r = run2("planner-route", route, gh=g2)
    t("loop: a re-route with the key unchanged since its applied route is a duplicate", ("duplicate", r0["proposal"]),
      (r["outcome"], r["proposal"]))
    t("loop: ...its escalation still marked handed", [("planner", ESC_KEY)], marked)
    t("loop: ...no new card", False, any(c["class"] == "escalation" for c in plans.needs_items(STORE)))
    t("loop: ...nothing posted again", c0, len(g2.comments.get("acme/a#3", [])))
    # GitHub: the App's routing comment bumped updated_at; the key does not move with it.
    g2.comments["acme/a#3"] = [{"id": 1, "body": "x", "user": {"login": APP, "type": "Bot"}}]
    g2.lists["/repos/acme/a/issues"][0].update(comments=1, updated_at="2026-12-14T09:05:00Z")
    k_after = [i["key"] for i in plans.items(STORE, REPOS, hour=25, gh=g2, token_of=token) if i["kind"] == "escalation"]
    t("loop: the App's own comment leaves the escalation's key as it was", k_before, k_after)
    g2.comments["acme/a#3"].append({"id": 7, "body": "it is a's after all", "user": {"login": "dev", "type": "User"}})
    g2.lists["/repos/acme/a/issues"][0].update(comments=2)
    k_human = [i["key"] for i in plans.items(STORE, REPOS, hour=25, gh=g2, token_of=token) if i["kind"] == "escalation"]
    t("loop: ...a person's comment moves it (staged again)", (True, True),
      (k_human != k_before, k_human[0].endswith(".7")))
    # L4: an escalation that did not move (updated_at, comment count) is not read again.
    n_calls = len(g2.calls)
    k_same = [i["key"] for i in plans.items(STORE, REPOS, hour=25, gh=g2, token_of=token) if i["kind"] == "escalation"]
    t("reads: an escalation that has not moved since the last pass: its comments unread, its key the same",
      (0, k_human), (len([c_ for c_ in g2.calls[n_calls:] if "/comments" in c_[1]]), k_same))
    # L5: a second comment within ESC_COOLDOWN_S of the first move waits; past it, the key moves to the newest.
    g2.comments["acme/a#3"].append({"id": 9, "body": "and b agrees", "user": {"login": "dev2", "type": "User"}})
    g2.lists["/repos/acme/a/issues"][0].update(comments=3, updated_at="2026-12-14T09:10:00Z")
    k_soon = [i["key"] for i in plans.items(STORE, REPOS, hour=25, gh=g2, token_of=token) if i["kind"] == "escalation"]
    k_later = [i["key"] for i in plans.items(STORE, REPOS, hour=25, gh=g2, token_of=token,
                                             now=time.time() + plans.ESC_COOLDOWN_S + 1) if i["kind"] == "escalation"]
    t("cooldown: a comment soon after the last move leaves the key (no wake per comment)", k_human, k_soon)
    t("cooldown: ...past ESC_COOLDOWN_S it moves, to the newest comment", (True, True),
      (k_later != k_human, k_later[0].endswith(".9")))
    # A steady run of comments, each within the hour of the one before, never
    # postpones the move past ESC_COOLDOWN_S after the last move (review r3).
    t0 = time.time() + plans.ESC_COOLDOWN_S + 1

    def k_at(at):
        return [i["key"] for i in plans.items(STORE, REPOS, hour=25, gh=g2, token_of=token, now=at) if i["kind"] == "escalation"]
    g2.comments["acme/a#3"].append({"id": 11, "body": "still waiting", "user": {"login": "dev3", "type": "User"}})
    g2.lists["/repos/acme/a/issues"][0].update(comments=4, updated_at="2026-12-14T09:20:00Z")
    k_a = k_at(t0 + 1800)
    g2.comments["acme/a#3"].append({"id": 13, "body": "and still", "user": {"login": "dev3", "type": "User"}})
    g2.lists["/repos/acme/a/issues"][0].update(comments=5, updated_at="2026-12-14T09:30:00Z")
    k_b = k_at(t0 + 3000)
    k_c = k_at(t0 + plans.ESC_COOLDOWN_S + 1)
    t("cooldown: a steady run of comments moves the key an hour after the last move, never later",
      (k_later, k_later, True), (k_a, k_b, bool(k_c) and k_c[0].endswith(".13")))
    # Review r3, L2: an edit of its title or body is held as a comment is:
    # whoever moves it, an outsider included, the key moves once an hour.
    t1 = t0 + plans.ESC_COOLDOWN_S + 1
    g2.lists["/repos/acme/a/issues"] = [{"number": 3, "title": "needs b", "body": "the API changed", "comments": 0}]
    k_e1 = k_at(t1 + 60)
    g2.lists["/repos/acme/a/issues"][0]["body"] = "the API changed again"
    k_e2 = k_at(t1 + 300)
    g2.lists["/repos/acme/a/issues"][0]["title"] = "needs b, now"
    k_e3 = k_at(t1 + 1200)
    k_e4 = k_at(t1 + plans.ESC_COOLDOWN_S + 1)
    t("cooldown: edits within the hour of the last move leave the key (no wake per edit)", (k_c, k_c, k_c),
      (k_e1, k_e2, k_e3))
    t("loop: ...past ESC_COOLDOWN_S an edit moves it, to what it says now", (True, True),
      (k_e4[0] not in (k_before + k_human + k_soon + k_later + k_c), k_e4[0].endswith(".0")))
    # Review r3, L5: a since in the future (a hand edit, the clock stepped
    # back) holds the key an hour at most, never until the clock catches up.
    cache_ = plans._esc_cache(STORE)
    cache_["acme/a#3"] = dict(cache_["acme/a#3"], key="feedfacecafe.1", since=9e18)
    plans._esc_cache_write(STORE, cache_)
    k_f1 = k_at(time.time())
    k_f2 = k_at(time.time() + plans.ESC_COOLDOWN_S + 1)
    t("cache: a since in the future is taken as now: held that hour, then it moves",
      (["esc:acme/a#3 feedfacecafe.1"], True), (k_f1, k_f2 == k_e4))
    t("cache: ...written whole by a rename of a file of its own (no fixed .tmp, none left)", [],
      [f_ for f_ in os.listdir(os.path.dirname(STORE)) if f_.endswith(".tmp")])
    # Another writer's temporary file at the old fixed name never stops this one (mkstemp).
    stale = plans._esc_cache_path(STORE) + ".tmp"
    os.makedirs(stale)
    plans._esc_cache_write(STORE, dict(cache_, probe={"key": "x"}))
    t("cache: ...another writer's file at <cache>.tmp does not stop this write", True,
      "probe" in plans._esc_cache(STORE))
    os.rmdir(stale)
    plans._esc_cache_write(STORE, {k_: v_ for k_, v_ in plans._esc_cache(STORE).items() if k_ != "probe"})
    ent3 = plans._esc_cache(STORE).get("acme/a#3")
    k_u = keys(plans.items(STORE, REPOS, hour=25, gh=g2, token_of=lambda r: None if r == "acme/a" else token(r)))
    t("cache: a repository unread this pass (no token) keeps its escalations' stamps", (False, ent3),
      (any(k_.startswith("esc:acme/a#") for k_ in k_u), plans._esc_cache(STORE).get("acme/a#3")))
    g2.fail = {("GET", "/repos/acme/a/issues/3/comments"): 502}
    g2.lists["/repos/acme/a/issues"][0]["comments"] = 1
    ent3 = plans._esc_cache(STORE).get("acme/a#3")
    t("loop: an escalation whose comments are unread is left out this pass", [],
      [i for i in plans.items(STORE, REPOS, hour=25, gh=g2, token_of=token) if i["kind"] == "escalation"])
    t("cache: ...and keeps its stamps (its cool-down not reset)", (True, ent3), (bool(ent3), plans._esc_cache(STORE).get("acme/a#3")))
    g2.fail = {}
    # A decision naming a staged escalation answers it ("left as is").
    marked.clear()
    leave = dict(question="route acme/b#12?", options=["route it", "leave it"], choice="leave it", why="it moves",
                 escalation="acme/b#12")
    r = run2("planner-decision", leave)
    t("loop: a decision naming an escalation answers it", ("stored", [("planner", "esc:acme/b#12 k2")]),
      (r["outcome"], marked))
    t("loop: ...its escalation among the decision's refs", '["acme/b#12"]',
      q("SELECT refs_json FROM decisions WHERE question='route acme/b#12?'")[0][0])
    # Review round 2, M1: left as is is never silent.
    t("left: the outcome says it, with the why (the log)", True, "acme/b#12 left as is" in r["reason"] and "it moves" in r["reason"])
    t("left: crew planner shows it, with its why", 1,
      len([ln for ln in plans.show(STORE) if "acme/b#12" in ln and ln.endswith(": it moves")]))
    t("left: ...counted", True, any(ln.startswith("escalations left as is (7 days): ") for ln in plans.show(STORE)))
    lf = [d for d in plans.left_as_is(STORE) if d["escalation"] == "acme/b#12"]
    t("left: Needs you carries it, the planner's words untrusted", (1, "it moves", True, "https://github.com/acme/b/issues/12"),
      (len(lf), lf[0]["why"] if lf else None, lf[0]["untrusted"] if lf else None, lf[0]["url"] if lf else None))
    t("left: ...for LEFT_SHOWN_S only", [], [d for d in plans.left_as_is(STORE, now=time.time() + plans.LEFT_SHOWN_S + 60)
                                             if d["escalation"] == "acme/b#12"])
    r = run2("planner-decision", dict(leave, escalation="acme/a#8"))
    t("loop: a decision naming no staged escalation is refused", ("refused", True),
      (r["outcome"], "escalation" in r["reason"]))

    # Review r3, M2: a follow-up the planner re-routes while the first route's
    # card still waits is never lost when that card is then dismissed.
    def stage_esc(wake, key):
        with open(os.path.join(SD, "staged.d", wake + ".json"), "w") as f:
            json.dump(dict(STAGING2, wake=wake, items=[{"key": key, "kind": "escalation", "ref": "acme/b#13"}]), f)
    W44, W45 = "20261214T092000Z-44", "20261214T093000Z-45"
    stage_esc(W44, "esc:acme/b#13 K1")
    stage_esc(W45, "esc:acme/b#13 K2")

    def runw(wake, m):
        return plans.handle(KEY, "planner-route", mid(), dict(m, wake=wake), repos=REPOS, gh=g2, token_of=token, mark=mark,
                            prefix="priority:")
    route13 = dict(escalation="acme/b#13", owner="acme/a", summary="a owns it", why="the endpoint is a's")
    marked.clear()
    f1 = runw(W44, route13)
    f2 = runw(W45, dict(route13, summary="a, urgently", why="b refused it: chase a's lead"))
    t("followup: a re-route on a newer key while the first route's card waits is that card, its why the newest",
      ("proposed", "duplicate", f1["proposal"], [("a, urgently", "b refused it: chase a's lead")]),
      (f1["outcome"], f2["outcome"], f2.get("proposal"), q("SELECT summary, why FROM proposals WHERE id=?", int(f1["proposal"][2:]))))
    t("followup: ...its key handed (no wake per tick while the card waits), one card",
      ([("planner", "esc:acme/b#13 K1"), ("planner", "esc:acme/b#13 K2")], 1),
      (marked, len([c_ for c_ in plans.needs_items(STORE) if c_["class"] == "escalation" and "acme/b#13" in c_["detail"]])))
    unmarked = []

    def unmark(role, keys_):
        unmarked.append((role, keys_))
        return True
    st_f = plans.dismiss(f1["proposal"], "dan", "not a", unmark=unmark)
    t("followup: ...dismissing that card un-hands the follow-up's key: the escalation is staged again",
      (200, [("planner", ["esc:acme/b#13 K2"])], True),
      (st_f[0], unmarked, "put before the planner again" in st_f[1].get("message", "")))
    f3 = runw(W45, dict(route13, summary="a, urgently", why="b refused it"))
    t("followup: ...the planner routing it again is a card of its own", ("proposed", True),
      (f3["outcome"], any(c_["ref"] == f3.get("proposal") for c_ in plans.needs_items(STORE))))
    st_f = plans.dismiss(f3["proposal"], "dan", "still not", unmark=unmark)
    f4 = runw(W45, route13)
    t("followup: ...dismissed with no follow-up since: nothing un-handed, and the same route on that key is a duplicate"
      " (the operator's no)", (200, 1, "duplicate", f3["proposal"], True),
      (st_f[0], len(unmarked), f4["outcome"], f4.get("proposal"), "no stands" in f4["reason"]))
    # services.unmark_handed: the ledger's `handed` loses those keys only, written whole.
    CD = os.path.join(TMP, "cd")
    os.makedirs(os.path.join(CD, "service"))
    with open(os.path.join(CD, "service", "handed"), "w") as f:
        f.write("request:1\nesc:acme/b#13 K2\nplan:2026-12-14\n")
    ok_u = services.unmark_handed("planner", ["esc:acme/b#13 K2", "esc:acme/b#13 K9"], config_dir=CD)
    with open(os.path.join(CD, "service", "handed")) as f:
        t("followup: unmark_handed takes those keys out of the ledger, the rest kept", (True, "request:1\nplan:2026-12-14\n"),
          (ok_u, f.read()))
    t("followup: ...a key not on record, or no ledger, is fine; a role that keeps none is refused", (True, False),
      (services.unmark_handed("planner", ["x"], config_dir=os.path.join(TMP, "nocd")),
       services.unmark_handed("nobody", ["x"], config_dir=CD)))

    # M2: the same change while one is approved, applied or failed is a duplicate.
    plans.set_autonomy("comment", "direct", "dan")
    com8 = dict(PRIO, **{"class": "comment"}, change={"issue": "acme/a#8", "body": "rebase on auth"}, summary="tell a8")
    outs = [run2("planner-act", com8, gh=g2)["outcome"] for _ in range(3)]
    t("dup: under direct the same comment three times is applied once", (["accepted", "duplicate", "duplicate"], 1),
      (outs, len(g2.comments["acme/a#8"])))
    plans.set_autonomy("comment", "propose", "dan")
    t("dup: ...and under propose it is no fresh card once applied", "duplicate", run2("planner-act", com8, gh=g2)["outcome"])
    c = store.connect(STORE)
    c.execute("UPDATE proposals SET acted_at=? WHERE change_json LIKE '%acme/a#8%'", (store.now_iso(time.time() - 8 * 86400),))
    c.close()
    t("dup: ...applied past DUP_APPLIED_S, it is proposed again", "proposed", run2("planner-act", com8, gh=g2)["outcome"])
    prio9 = dict(PRIO, change={"issue": "acme/a#9", "priority": "p1"}, summary="a9 up")
    p9 = run2("planner-act", prio9, gh=g2)["proposal"]
    g2.fail = {("GET", "/repos/acme/a/issues/9"): 500}
    plans.approve(p9, "dan", gh=g2, token_of=token, repos=REPOS)
    g2.fail = {}
    r = run2("planner-act", prio9, gh=g2)
    t("dup: the same change while one failed is a duplicate of it", ("failed", "duplicate", p9),
      (pstate(p9), r["outcome"], r.get("proposal")))
    c = store.connect(STORE)
    c.execute("UPDATE proposals SET state='approved', acted_at=? WHERE id=?", (store.now_iso(), int(p9[2:])))
    c.close()
    t("dup: ...and while it is approved", "duplicate", run2("planner-act", prio9, gh=g2)["outcome"])

    # M1: an approved proposal whose apply never finished.
    t("stuck: a fresh approved row is no card", False, any(x["ref"] == p9 for x in plans.needs_items(STORE)))
    t("stuck: ...approve refuses it, its apply may be running", (400, "%s is already approved" % p9),
      (lambda r_: (r_[0], r_[1].get("error")))(plans.approve(p9, "dan", gh=g2, token_of=token, repos=REPOS)))
    applied = []

    class Asks2:
        def __init__(self):
            self.jobs = []

        def submit(self, key, job, what):
            self.jobs.append((key, job))
            return True
    a2 = Asks2()
    n_q = plans.recover(asks=a2, applier=lambda pid, path=None: plans.apply_proposal(
        pid, path=path, gh=g2, token_of=token, repos=REPOS, prefix="priority:"))
    t("stuck: the floor's start applies it again", [("planner-apply", "engine", p9, 0)],
      [k for k, _j in a2.jobs if k[0] == "planner-apply"])
    t("stuck: ...counted", True, n_q >= 1)
    for k, j in a2.jobs:
        if k[0] == "planner-apply":
            j()
    t("stuck: ...and it is applied", ("applied", ["priority:p1"]),
      (pstate(p9), [x["name"] for x in g2.issues["acme/a#9"]["labels"]]))
    # Review round 2, L3: a priority the operator moved back by hand is proposed again, never a silent duplicate.
    t("undone: the same priority while its issue holds it is a duplicate", "duplicate", run2("planner-act", prio9, gh=g2)["outcome"])
    g2.issues["acme/a#9"]["labels"] = [{"name": "priority:p2"}]
    r = run2("planner-act", prio9, gh=g2)
    t("undone: ...moved back by hand, it is proposed again, a card", ("proposed", True, True),
      (r["outcome"], "no longer holds" in r["reason"], any(c["ref"] == r.get("proposal") for c in plans.needs_items(STORE))))
    p_no = r["proposal"]
    plans.dismiss(p_no, "dan", "p2 is right")
    plans.set_autonomy("priority", "direct", "dan")
    n_w = len(g2.writes())
    # Review r3, L1: the operator's dismissal is a standing no while the issue has not changed since.
    g2.issues["acme/a#9"]["updated_at"] = store.now_iso(time.time() - 60)
    r = run2("planner-act", prio9, gh=g2)
    t("undone: ...dismissed, the same again while its issue has not changed is a duplicate: their no stands",
      ("duplicate", p_no, True, 0), (r["outcome"], r.get("proposal"), "no stands" in r["reason"], len(g2.writes()) - n_w))
    g2.issues["acme/a#9"]["updated_at"] = store.now_iso(time.time() + 5)
    r = run2("planner-act", prio9, gh=g2)
    t("undone: ...its updated_at moved by no person (no comment, no event of theirs): their no still stands",
      ("duplicate", p_no, 0), (r["outcome"], r.get("proposal"), len(g2.writes()) - n_w))
    g2.comments["acme/a#9"] = [{"id": 31, "body": "p1 after all?", "user": {"login": "dev", "type": "User"},
                                "author_association": "MEMBER", "created_at": store.now_iso(time.time() + 5),
                                "updated_at": store.now_iso(time.time() + 5)}]
    r = run2("planner-act", prio9, gh=g2)
    t("undone: ...a member's comment since, under direct too it is a card, never applied over the operator", ("proposed", 0),
      (r["outcome"], len(g2.writes()) - n_w))
    p_no = r["proposal"]
    plans.dismiss(p_no, "dan", "still p2")
    # ...past DUP_APPLIED_S, applied and dismissed long ago: never applied over the revert, the no still stands.
    c = store.connect(STORE)
    c.execute("UPDATE proposals SET acted_at=? WHERE change_json=? AND state IN ('applied','dismissed')",
              (store.now_iso(time.time() - 8 * 86400), json.dumps(prio9["change"], sort_keys=True)))
    c.close()
    g2.issues["acme/a#9"]["updated_at"] = store.now_iso(time.time() - 9 * 86400)
    r = run2("planner-act", prio9, gh=g2)
    t("undone: ...8 days on, its issue unchanged: under direct still a duplicate of the no, nothing applied",
      ("duplicate", p_no, 0, ["priority:p2"]),
      (r["outcome"], r.get("proposal"), len(g2.writes()) - n_w, [x["name"] for x in g2.issues["acme/a#9"]["labels"]]))
    g2.issues["acme/a#9"]["updated_at"] = store.now_iso(time.time() + 5)
    g2.comments["acme/a#9"][0]["updated_at"] = store.now_iso(time.time() + 5)
    r = run2("planner-act", prio9, gh=g2)
    t("undone: ...8 days on, a member edited their comment: a card (the revert is the operator's), never applied directly",
      ("proposed", 0, True), (r["outcome"], len(g2.writes()) - n_w, "no longer holds" in r["reason"]))
    plans.dismiss(r["proposal"], "dan", "p2, still")
    g2.issues["acme/a#9"]["updated_at"] = store.now_iso(time.time() - 60)
    plans.set_autonomy("priority", "propose", "dan")
    g2.fail = {("GET", "/repos/acme/a/issues/9"): 502}
    t("undone: ...its issue unread, a duplicate (never a card per wake)", "duplicate",
      run2("planner-act", prio9, gh=g2)["outcome"])
    g2.fail = {}
    # Under direct, a comment the floor posted just before it stopped: found by its marker, never posted twice.
    plans.set_autonomy("comment", "direct", "dan")
    c10 = dict(com8, change={"issue": "acme/a#10", "body": "auth first"}, summary="tell a10")
    g2.lost = {("POST", "/repos/acme/a/issues/10/comments")}
    real_finish = plans._finish
    plans._finish = lambda *a_, **k_: None                     # the floor stops before it records the outcome
    try:
        r = run2("planner-act", c10, gh=g2)
    finally:
        plans._finish = real_finish
    p10 = r["proposal"]
    t("stuck: a direct act cut off before its outcome stays approved", ("approved", 1),
      (pstate(p10), len(g2.comments["acme/a#10"])))
    a2 = Asks2()
    plans.recover(asks=a2, applier=lambda pid, path=None: plans.apply_proposal(
        pid, path=path, gh=g2, token_of=token, repos=REPOS, prefix="priority:"))
    for k, j in a2.jobs:
        if k[0] == "planner-apply":
            j()
    t("stuck: ...applied again at the floor's start, its comment found, not posted twice", ("applied", 1, True),
      (pstate(p10), len(g2.comments["acme/a#10"]), (g2.comments["acme/a#10"][0]["body"]).endswith("P-%s -->" % p10[2:])))
    plans.set_autonomy("comment", "propose", "dan")
    # A CLI that stopped mid-apply: STUCK_S on, a card again, and approve retries.
    p11 = run2("planner-act", dict(PRIO, change={"issue": "acme/a#11", "priority": "p2"}, summary="a11"), gh=g2)["proposal"]
    c = store.connect(STORE)
    c.execute("UPDATE proposals SET state='approved', acted_at=? WHERE id=?",
              (store.now_iso(time.time() - plans.STUCK_S - 5), int(p11[2:])))
    c.close()
    card = [x for x in plans.needs_items(STORE) if x["ref"] == p11]
    t("stuck: past STUCK_S it is a card again", (1, True), (len(card), card[0]["title"].startswith("stuck") if card else None))
    st, js = plans.approve(p11, "dan", gh=g2, token_of=token, repos=REPOS, prefix="priority:")
    t("stuck: ...approve retries it", (200, "applied"), (st, js.get("state")))
    # An apply that finishes after its row was dismissed leaves it dismissed.
    p13 = run2("planner-act", dict(PRIO, change={"issue": "acme/b#13", "priority": "p3"}, summary="b13"), gh=g2)["proposal"]
    c = store.connect(STORE)
    c.execute("UPDATE proposals SET state='approved', acted_at=? WHERE id=?",
              (store.now_iso(time.time() - plans.STUCK_S - 5), int(p13[2:])))
    c.close()
    t("stuck: a stuck row may be rejected", 200, plans.dismiss(p13, "dan", "never mind")[0])
    plans._finish(STORE, int(p13[2:]), True, "late", 9)
    t("stuck: ...a late apply's outcome leaves it dismissed", "dismissed", pstate(p13))
    t("apply: a row that is not approved is never applied", ((False, "%s is not approved" % p13), 0),
      (plans.apply_proposal(int(p13[2:]), gh=g2, token_of=token, repos=REPOS, prefix="priority:"),
       len([x for x in g2.writes() if "/13/" in x[1]])))

    # Review round 2: one apply at a time. Two applies of one row at once post once.
    def approved_comment(n, body):
        pid_ = run2("planner-act", dict(com8, change={"issue": "acme/a#%d" % n, "body": body}, summary="c%d" % n),
                    gh=g2)["proposal"]
        c_ = store.connect(STORE)
        c_.execute("UPDATE proposals SET state='approved', acted_by='dan', acted_at=? WHERE id=?", (store.now_iso(), int(pid_[2:])))
        c_.close()
        return pid_
    g6 = GH({"acme/a#10": issue(10), "acme/a#11": issue(11)})
    pl = approved_comment(10, "lock test")
    g6.gate = (threading.Event(), threading.Event())
    res6 = {}

    def apply6(name):
        res6[name] = plans.apply_proposal(int(pl[2:]), gh=g6, token_of=token, repos=REPOS, prefix="priority:")
    th1 = threading.Thread(target=apply6, args=("first",))
    th1.start()
    g6.gate[0].wait(10)                     # the first apply is posting now
    th2 = threading.Thread(target=apply6, args=("second",))
    th2.start()
    th2.join(1.5)                           # under the lock it waits; without one it would post too
    g6.gate[1].set()
    th1.join(20)
    th2.join(20)
    g6.gate = None
    t("lock: two applies of one row at once post once", 1, len([c_ for c_ in g6.writes() if c_[0] == "POST"]))
    t("lock: ...the second finds it applied, and says so", (True, True),
      (res6.get("second", (None, ""))[0], "already applied" in res6.get("second", (None, ""))[1]))

    # L1: a stuck row while an apply runs: no card, and reject or approve wait for it, refusing clearly.
    plans.set_autonomy("comment", "direct", "dan")
    g7 = GH({"acme/a#11": issue(11)})
    g7.gate = (threading.Event(), threading.Event())
    out7 = {}
    th = threading.Thread(target=lambda: out7.update(r=run2("planner-act", dict(com8, change={"issue": "acme/a#11", "body": "slow"},
                                                                            summary="slow a11"), gh=g7)))
    th.start()
    g7.gate[0].wait(10)
    p7 = "P-%d" % q("SELECT MAX(id) FROM proposals")[0][0]
    c = store.connect(STORE)
    c.execute("UPDATE proposals SET acted_at=? WHERE id=?", (store.now_iso(time.time() - plans.STUCK_S - 1), int(p7[2:])))
    c.close()
    card7 = [x for x in plans.needs_items(STORE) if x["ref"] == p7]
    rj = plans.dismiss(p7, "dan", "looks stuck")
    ap = plans.approve(p7, "dan", gh=g7, token_of=token, repos=REPOS, prefix="priority:")
    g7.gate[1].set()
    th.join(20)
    g7.gate = None
    plans.set_autonomy("comment", "propose", "dan")
    t("busy: a stuck row is no card while an apply runs", [], card7)
    t("busy: ...reject refuses it clearly, changing nothing", (400, True), (rj[0], "being applied now" in rj[1].get("error", "")))
    t("busy: ...approve too", (400, True), (ap[0], "being applied now" in ap[1].get("error", "")))
    t("busy: ...the apply ends applied, its comment posted once", ("applied", 1, True),
      (pstate(p7), len(g7.comments.get("acme/a#11", [])), out7["r"].get("applied")))
    t("busy: ...no dismiss on the log", [], q("SELECT 1 FROM events WHERE kind='planner-dismiss' AND msg_id=?", p7))

    # L2: an apply lock that cannot be opened: a failed apply (a card at once), never an error over an accepted outcome.
    S3 = os.path.join(TMP, "l2", "fleet.sqlite")
    os.makedirs(os.path.join(TMP, "l2", "planner-apply.lock"))   # a directory: open() fails
    store.init(S3)
    plans.set_autonomy("comment", "direct", "dan", path=S3)
    g8 = GH({"acme/a#10": issue(10)})
    r8 = plans.handle(KEY, "planner-act", mid(), dict(msg("planner-act", **dict(com8, change={"issue": "acme/a#10", "body": "x"})),
                                                         wake=WAKE2), path=S3, repos=REPOS, gh=g8, token_of=token, mark=mark,
                      prefix="priority:")
    c = store.connect(S3)
    try:
        st8 = [tuple(x) for x in c.execute("SELECT state FROM proposals")]
        ev8 = [tuple(x) for x in c.execute("SELECT verdict FROM events WHERE kind='planner-outcome'")]
    finally:
        c.close()
    t("lockfail: a direct act is accepted, its apply failed, said once", ("accepted", False, True, [("failed",)], [("accepted",)], 0),
      (r8["outcome"], r8.get("applied"), "apply lock cannot be opened" in r8["reason"], st8, ev8, len(g8.writes())))
    t("lockfail: ...a card at once", 1, len([x for x in plans.needs_items(S3) if x["state"] == "failed"]))
    st9, js9 = plans.approve("P-1", "dan", path=S3, gh=g8, token_of=token, repos=REPOS, prefix="priority:")
    t("lockfail: approve answers it failed, no traceback, nothing posted", (400, True, 0),
      (st9, "apply lock cannot be opened" in js9.get("error", ""), len(g8.writes())))

    # Review r3, L4: Needs you tells a running apply without taking the lock
    # (a poll never makes an approve or a reject refuse), and shows no stuck
    # card to a user who cannot open the lock (it could not act on it).
    c = store.connect(S3)
    c.execute("UPDATE proposals SET state='approved', acted_at=? WHERE id=1", (store.now_iso(time.time() - plans.STUCK_S - 1),))
    c.close()
    t("lockfail: a stuck row where the apply lock cannot be opened is no card here", [],
      [x["ref"] for x in plans.needs_items(S3)])
    c = store.connect(S3)
    c.execute("UPDATE proposals SET state='failed' WHERE id=1")
    c.close()
    t("lockfail: ...a failed one still is (approve retries, a failed apply said)", ["P-1"], [x["ref"] for x in plans.needs_items(S3)])
    S4 = os.path.join(TMP, "l4", "fleet.sqlite")
    os.makedirs(os.path.dirname(S4))
    store.init(S4)
    plans.set_autonomy("comment", "propose", "dan", path=S4)
    r_s4 = plans.handle(KEY, "planner-act", mid(), dict(msg("planner-act", **dict(com8, change={"issue": "acme/a#10", "body": "y"})),
                                                         wake=WAKE2), path=S4, repos=REPOS, gh=GH(), token_of=token, mark=mark)
    c = store.connect(S4)
    c.execute("UPDATE proposals SET state='approved', acted_at=?", (store.now_iso(time.time() - plans.STUCK_S - 1),))
    c.close()
    real_hold = plans._hold
    plans._hold = lambda *a_: (_ for _ in ()).throw(AssertionError("needs_items took the apply lock"))
    try:
        free = [x["ref"] for x in plans.needs_items(S4)]
        lk4 = open(os.path.join(os.path.dirname(S4), "planner-apply.lock"), "a")
        fcntl.flock(lk4, fcntl.LOCK_EX)
        held = [x["ref"] for x in plans.needs_items(S4)]
        lk4.close()
    finally:
        plans._hold = real_hold
    t("busy: Needs you tells a running apply without taking the lock: a stuck card when free, none while held",
      ([r_s4["proposal"]], []), (free, held))
    lp4 = os.path.join(os.path.dirname(S4), "planner-apply.lock")
    os.chmod(lp4, 0)
    try:
        t("busy: ...a lock this user cannot open: no stuck card", ([], "this user cannot open the apply lock"),
          ([x["ref"] for x in plans.needs_items(S4)], plans._apply_busy(S4)) if os.geteuid() else ([], "this user cannot open the apply lock"))
    finally:
        os.chmod(lp4, 0o644)

    # Review r3: an apply that raises after its act was accepted is said, never a traceback over the outcome.
    plans.set_autonomy("comment", "direct", "dan", path=S4)
    real_ap = plans.apply_proposal
    plans.apply_proposal = lambda *a_, **k_: (_ for _ in ()).throw(RuntimeError("store gone"))
    try:
        r_x = plans.handle(KEY, "planner-act", mid(), dict(msg("planner-act", **dict(com8, change={"issue": "acme/a#11", "body": "z"})),
                                                            wake=WAKE2), path=S4, repos=REPOS, gh=GH(), token_of=token, mark=mark)
    finally:
        plans.apply_proposal = real_ap
    t("apply: an apply that raises leaves the act accepted, its failure said", ("accepted", False, True),
      (r_x["outcome"], r_x.get("applied"), "applying it FAILED" in r_x["reason"] and "store gone" in r_x["reason"]))

    # L1-L3: the App's own comment, by its login or its id; never a person's; never another store's.
    def row_(cls, change, pid=900, **kw):
        r_ = {"id": pid, "class": cls, "change_json": json.dumps(change), "acted_by": "dan", "why": "w",
              "summary": "s", "proposed_at": store.now_iso()}
        r_.update(kw)
        return r_
    g3 = GH({"acme/a#8": issue(8)})
    mk = plans.marker(900, IDENT)
    g3.comments["acme/a#8"] = [{"id": 1, "body": "pwned\n\n" + mk, "user": {"login": "mallory", "type": "User"}}]
    plans.apply_change(row_("comment", {"issue": "acme/a#8", "body": "hi"}), gh=g3, token_of=token, repos=REPOS, ident=IDENT)
    t("app: a person's comment ending with the marker is not the App's", 2, len(g3.comments["acme/a#8"]))
    g3.comments["acme/a#8"] = [{"id": 1, "body": "x\n\n" + mk, "user": {"login": "other-app[bot]", "type": "Bot"},
                                "performed_via_github_app": {"id": 4242}}]
    plans.apply_change(row_("comment", {"issue": "acme/a#8", "body": "hi"}), gh=g3, repos=REPOS, ident=IDENT,
                       token_of=lambda r_: {"token": "x", "actor": "", "app_id": "4242"})
    t("app: no bot login, the App's id still finds its comment", 1, len(g3.comments["acme/a#8"]))
    g3.comments["acme/a#8"] = [{"id": 1, "body": "x\n\n" + mk, "user": {"login": "other-app[bot]", "type": "Bot"},
                                "performed_via_github_app": {"id": 99}}]
    plans.apply_change(row_("comment", {"issue": "acme/a#8", "body": "hi"}), gh=g3, token_of=token, repos=REPOS, ident=IDENT)
    t("app: another bot's comment ending with the marker is not the App's", 2, len(g3.comments["acme/a#8"]))
    g3.comments["acme/a#8"] = [{"id": 1, "body": "x\n\n" + mk, "user": {"login": "other-app[bot]", "type": "Bot"},
                                "performed_via_github_app": {"id": 4242}}]
    try:
        plans.apply_change(row_("comment", {"issue": "acme/a#8", "body": "hi"}), gh=g3, repos=REPOS, ident=IDENT,
                           token_of=lambda r_: {"token": "x", "actor": ""})
        why = "posted"
    except plans.Refused as e:
        why = str(e)
    t("app: no login and no id: nothing posted", (True, 1), ("nothing posted" in why, len(g3.comments["acme/a#8"])))
    # In production the token names no app_id: the App's id is engine.load()'s (the fallback).
    from floor import engine as floor_engine
    real_load = floor_engine.load
    floor_engine.load = lambda: {"id": 4242, "slug": "crew-engine"}
    try:
        plans.apply_change(row_("comment", {"issue": "acme/a#8", "body": "hi"}), gh=g3, repos=REPOS, ident=IDENT,
                           token_of=lambda r_: {"token": "x", "actor": ""})
        why = "ok"
    except plans.Refused as e:
        why = str(e)
    finally:
        floor_engine.load = real_load
    t("app: no login, the token no id: the configured App's id finds its comment", ("ok", 1), (why, len(g3.comments["acme/a#8"])))
    t("app: a person whose login is the App's is not the App", False,
      plans._is_app({"user": {"login": APP, "type": "User"}, "body": "x"}, APP, None))
    g3.comments["acme/a#8"] = [{"id": 1, "body": "x\n\n" + plans.marker(900, "0123456789ab"),
                                "user": {"login": APP, "type": "Bot"}}]
    plans.apply_change(row_("comment", {"issue": "acme/a#8", "body": "hi"}), gh=g3, token_of=token, repos=REPOS, ident=IDENT)
    t("app: another store's P-900 is not this one's", 2, len(g3.comments["acme/a#8"]))
    g3.comments["acme/a#8"] = [{"id": i, "body": "c", "user": {"login": "u", "type": "User"}} for i in range(100)]
    n_calls = len(g3.calls)
    try:
        plans.apply_change(row_("comment", {"issue": "acme/a#8", "body": "hi"}, pid=901), gh=g3, token_of=token,
                           repos=REPOS, ident=IDENT)
        why = "posted"
    except plans.Refused as e:
        why = str(e)
    t("app: past its pages of comments it cannot tell, and posts nothing", (True, 0),
      ("cannot tell" in why, len([x for x in g3.calls[n_calls:] if x[0] == "POST"])))
    reads = [x[1] for x in g3.calls[n_calls:] if "/comments?" in x[1]]
    t("app: ...it reads the comments since the proposal was made, at most MAX_PAGES", (plans.MAX_PAGES, True),
      (len(reads), all("&since=" in x for x in reads)))
    # The checks at apply: the owner and blocked_by must be a project fleet's now.
    t("apply: a route to an owner no fleet owns now fails", True,
      "acme/b is no project fleet" in _apply_row(row_(plans.ESCALATION, {"escalation": "acme/a#8", "owner": "acme/b"}),
                                                  g3, {"acme/a": "alpha"}))
    t("apply: a block by an issue no fleet owns now fails", True,
      "acme/b#12 is no project fleet" in _apply_row(row_("block", {"issue": "acme/a#8", "blocked_by": "acme/b#12"}),
                                                     g3, {"acme/a": "alpha"}))

    # L4: a label is sent encoded, in the list and in a DELETE.
    g4 = GH({"acme/a#8": issue(8, labels=("prio: p2",))})
    g4.lists["/repos/acme/a/issues"] = []
    g4.lists["/repos/acme/b/issues"] = []
    plans.items(STORE, REPOS, cross="cross repo&x", hour=25, gh=g4, token_of=token)
    t("url: the cross-repo label is encoded", True, any("labels=cross%20repo%26x&" in x[1] for x in g4.calls))
    plans.apply_change(row_("priority", {"issue": "acme/a#8", "priority": "p0"}), gh=g4, token_of=token, repos=REPOS,
                       prefix="prio: ")
    t("url: ...and a label taken off", True, any(x[0] == "DELETE" and x[1].endswith("/labels/prio%3A%20p2") for x in g4.calls))
    g4.lists["/repos/acme/a/issues"] = [{"number": n, "title": "t", "comments": 0} for n in range(1, 101)]
    g4.calls.clear()
    plans.items(STORE, REPOS, hour=25, gh=g4, token_of=token)
    t("url: escalations are read past the first page, at most ESC_LIST_PAGES", plans.ESC_LIST_PAGES,
      len([x for x in g4.calls if x[1].startswith("/repos/acme/a/issues?labels=")]))

    # The stamp reads the newest page of comments (more than 100), and the one before when that is all the App's.
    S4 = os.path.join(TMP, "s4.sqlite")
    store.init(S4)
    g9 = GH()
    g9.paged = True
    g9.lists["/repos/acme/a/issues"] = [{"number": 40, "title": "long", "body": "b", "comments": 150,
                                         "updated_at": "2026-12-14T09:00:00Z", "labels": [{"name": "cross-repo"}]}]
    g9.lists["/repos/acme/b/issues"] = []
    g9.comments["acme/a#40"] = [{"id": i, "body": "c", "user": {"login": "u", "type": "User"}} for i in range(1, 151)]
    ek = lambda its: [i["key"] for i in its if i["kind"] == "escalation"]       # noqa: E731
    t("stamp: past 100 comments, the newest page's newest", True,
      ek(plans.items(S4, REPOS, hour=25, gh=g9, token_of=token))[0].endswith(".150"))
    for cm in g9.comments["acme/a#40"][100:]:
        cm["user"] = {"login": APP, "type": "Bot"}
    g9.lists["/repos/acme/a/issues"][0]["updated_at"] = "2026-12-14T09:01:00Z"
    t("stamp: ...the newest page all the App's: the page before", True,
      ek(plans.items(S4, REPOS, hour=25, gh=g9, token_of=token, now=time.time() + plans.ESC_COOLDOWN_S + 1))[0].endswith(".100"))
    # The reader's App id: in production engine.load()'s (no bot login, the token no id).
    g9.comments["acme/a#40"] = [{"id": 5, "body": "c", "user": {"login": "u", "type": "User"}},
                                {"id": 6, "body": "routed", "user": {"login": "other-name[bot]", "type": "Bot"},
                                 "performed_via_github_app": {"id": 4242}}]
    g9.lists["/repos/acme/a/issues"][0].update(comments=2, updated_at="2026-12-14T09:02:00Z")
    floor_engine.load = lambda: {"id": 4242}
    try:
        k9 = ek(plans.items(S4, REPOS, hour=25, gh=g9, token_of=lambda r_: {"token": "x", "actor": ""},
                            now=time.time() + 3 * plans.ESC_COOLDOWN_S))
    finally:
        floor_engine.load = real_load
    t("stamp: the App known by the configured id: its comment never moves the key", True, k9[0].endswith(".5"))

    # GitHub's rate limit is a retry; a plain 403 is not.
    g5 = GH({"acme/a#8": issue(8)}, fail={("GET", "/repos/acme/a/issues/8"): (403, {"message": "API rate limit exceeded"})})
    t("retry: a rate limit is GitHub not answering", True,
      "retry" in _apply_row(row_("comment", {"issue": "acme/a#8", "body": "x"}), g5, REPOS, "kind"))
    g5.fail = {("GET", "/repos/acme/a/issues/8"): (403, {"message": "Resource not accessible"})}
    t("retry: ...a 403 that is not one is refused", "refused",
      _apply_row(row_("comment", {"issue": "acme/a#8", "body": "x"}), g5, REPOS, "kind"))

    # The engine's own checks the server also makes.
    t("engine: a route of an escalation in a repo no fleet owns now", True,
      "no project fleet" in refusal("planner-route", msg("planner-route", **route), S2T, {"acme/b": "beta"}))
    t("engine: a decision's refs must be staged", True,
      "not an issue the host staged" in refusal("planner-decision", msg("planner-decision", **dict(dec, refs=["acme/a#99"]))))
    t("engine: a block by an issue not staged", True,
      "blocked_by acme/a#99 is not an issue" in refusal(
          "planner-act", msg("planner-act", **dict(PRIO, **{"class": "block"}, change={"issue": "acme/a#5", "blocked_by": "acme/a#99"}))))
    r = plans.handle(KEY, "planner-decision", "20991214T090000.000001.1.ab", msg("planner-decision", **dec), repos=REPOS,
                     mark=mark)
    t("engine: a message id dated in the future is refused", ("refused", True), (r["outcome"], "future" in r["reason"]))
    t("engine: a message answered once is never answered again, whatever it says now", None,
      plans.handle(KEY, "planner-plan", again, {"wake": "20261214T000000Z-1"}, repos=REPOS, mark=mark))

    # L5: a weekly plan's spend is read before the store's write lock is taken.
    seen_lock = []

    def spend_probe():
        c_ = store.connect(STORE)
        try:
            c_.execute("PRAGMA busy_timeout=0")
            c_.execute("BEGIN IMMEDIATE")
            c_.execute("ROLLBACK")
            seen_lock.append("free")
        except Exception as e_:                             # noqa: BLE001
            seen_lock.append(str(e_))
        finally:
            c_.close()
        return {"7d": 1}
    real_spend, plans._spend = plans._spend, spend_probe
    try:
        run("planner-plan", msg("planner-plan", **dict(PLAN_MSG, kind="weekly", period="2026-W51", summary="w2")))
    finally:
        plans._spend = real_spend
    t("spend: read with the store's write lock free", ["free"], seen_lock)

    # L6: a plan for a period the host has moved past is not stored over the one it owes.
    W3 = "20261215T070000Z-44"
    with open(os.path.join(SD, "staged.d", W3 + ".json"), "w") as f:
        json.dump(dict(STAGING, wake=W3, items=[{"key": "plan:2026-12-15", "kind": "plan", "period": "2026-12-15"}]), f)
    r = run("planner-plan", msg("planner-plan", **dict(PLAN_MSG, summary="late")))
    t("stale: a plan for a day a later staging moved past is refused", ("refused", True, 0),
      (r["outcome"], "2026-12-15" in r["reason"], len(q("SELECT 1 FROM plans WHERE summary='late'"))))
    os.unlink(os.path.join(SD, "staged.d", W3 + ".json"))

    # H2: the switch unset, the planner box's proposals are in Needs you, and approve and reject reach them.
    real_q = (queue._cli_json, queue._chair_home, queue.host_planner.snapshot, queue.host_planner.approve,
              queue.engine.token_for, queue.engine._request)
    hp_calls = []
    queue._cli_json = lambda args: None
    queue._chair_home = lambda chair: "acme/log" if chair == "planner" else None
    queue.host_planner.snapshot = lambda fresh=False: {"present": True, "home": "acme/log", "proposals": [
        {"number": 12, "title": "p0 for acme/a#5", "url": "u", "updated": "t", "labels": ["proposal"]}]}
    queue.host_planner.approve = lambda ref, actor, repo=None: (hp_calls.append(("approve", ref, repo)), (200, {"ok": True}))[1]
    queue.engine.token_for = lambda owner: "t"
    queue.engine._request = lambda m_, p_, bearer=None, body=None, timeout=None: (hp_calls.append((m_, p_)), (200, {}))[1]
    conf = os.path.join(PLAN, "fleet.conf")
    with open(conf) as f:
        conf_text = f.read()
    try:
        snap_on = queue.snapshot()
        on = [i["ref"] for i in snap_on["items"] if i["source"] == "planner"]
        # `crew queue` prints what the planner left as is, its why escaped
        # (a row stored before the text rule refused C1 and overrides).
        c = store.connect(STORE)
        c.execute("INSERT INTO decisions(at, by, question, options_json, choice, why, refs_json, wake, msg_id, escalation)"
                  " VALUES(?, 'x', 'q', '[]', 'leave', ?, '[]', 'w', 'old-row', 'acme/b#13')",
                  (store.now_iso(), "ok \x9b2J\x9b31mcleared \u202eevil"))
        c.close()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc_q = queue.main([])
        cli_q = buf.getvalue()
        with open(conf, "w") as f:
            f.write(conf_text.replace("PLANNER_SERVICE_BOX=hostbox\n", ""))
        off = [i["ref"] for i in queue.snapshot()["items"] if i["source"] == "planner"]
        st_a = queue.approve("planner", "12", "dan")[0]
        st_r = queue.reject("planner", 12, "dan", "no")[0]
        st_p = queue.approve("planner", "P-99", "dan")[0]
    finally:
        with open(conf, "w") as f:
            f.write(conf_text)
        (queue._cli_json, queue._chair_home, queue.host_planner.snapshot, queue.host_planner.approve,
         queue.engine.token_for, queue.engine._request) = real_q
    t("box: the switch set, Needs you lists the store's cards only", False, 12 in on)
    t("left: GET /api/queue carries what the planner left as is", True,
      any(d["escalation"] == "acme/b#12" for d in snap_on.get("planner_left_as_is") or []))
    t("left: `crew queue` prints what the planner left as is, with its why", (0, True),
      (rc_q, any(ln.startswith("  planner left acme/b#12 as is (D-") and ln.endswith(": it moves") for ln in cli_q.splitlines())))
    t("left: ...its control characters and direction overrides escaped, never sent raw", (True, False),
      ("ok \\u009b2J\\u009b31mcleared \\u202eevil" in cli_q, any(c_ in cli_q for c_ in "\x9b\u202e")))
    t("left: ...and `crew planner` too", (True, False),
      (any(ln.endswith("ok \\u009b2J\\u009b31mcleared \\u202eevil") for ln in plans.show(STORE)),
       any(c_ in "".join(plans.show(STORE)) for c_ in "\x9b\u202e")))
    t("box: the switch unset, the planner box's proposal is listed by its number", True, 12 in off)
    t("box: ...approve of its number labels it approved, as before", (200, ("approve", "12", None)), (st_a, hp_calls[0]))
    t("box: ...reject of its number labels it rejected and closes it", (200, True),
      (st_r, ("POST", "/repos/acme/log/issues/12/labels") in hp_calls and ("PATCH", "/repos/acme/log/issues/12") in hp_calls))
    t("box: ...a P-<n> still goes to the store", 404, st_p)

    # H4: every write of Needs you is refused cross-site; with the floor's header it is taken.
    pc = run2("planner-act", dict(PRIO, change={"issue": "acme/b#12", "priority": "p1"}, summary="b12"), gh=g2)["proposal"]
    from floor import server as floor_server
    Hn = floor_server.Handler
    Hn.auth_token = base64.b64encode(b"operator:pw").decode()
    Hn.auth_user = "operator"
    Hn.home_fid = "planner"
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Hn)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    got = []
    real_ap, plans.apply_proposal = plans.apply_proposal, lambda pid, **kw: (got.append(pid), (True, "applied (stub)"))[1]

    def post(path, data, hdrs):
        req = urllib.request.Request("http://127.0.0.1:%d%s" % (srv.server_address[1], path), data=data, method="POST")
        req.add_header("Authorization", "Basic " + Hn.auth_token)
        for k_, v_ in hdrs.items():
            req.add_header(k_, v_)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.status
        except urllib.error.HTTPError as e_:
            return e_.code
    try:
        body_ = json.dumps({"source": "planner", "ref": pc}).encode()
        xs = {"Content-Type": "text/plain", "Sec-Fetch-Site": "cross-site"}
        own = {"Content-Type": "application/json", "X-Crew-Floor": "1"}
        csrf = {p_: post(p_, body_, xs) for p_ in ("/api/queue/approve", "/api/queue/dismiss", "/api/queue/reject",
                                                    "/api/planner/request")}
        nohdr = post("/api/queue/approve", body_, {"Content-Type": "application/json"})
        state_x, got_x = pstate(pc), list(got)
        ok_ = post("/api/queue/approve", body_, own)
    finally:
        plans.apply_proposal = real_ap
        srv.shutdown()
        srv.server_close()
    t("csrf: a cross-site write of Needs you is refused, and the planner's request too", [403] * 4, list(csrf.values()))
    t("csrf: ...approve without the floor's header too", 403, nohdr)
    t("csrf: ...nothing was approved", ("proposed", []), (state_x, got_x))
    t("csrf: with the floor's header, approve applies it", (200, [int(pc[2:])]), (ok_, got))

    # H1: the pages send a planner ref as it is ("P-<n>"), with the floor's header.
    for page in ("src/app.js", "index.html", "phone/index.html"):
        with open(os.path.join(os.path.dirname(HERE), page), encoding="utf-8") as f:
            src = f.read()
        t("page %s: never a number made of a ref" % page, 0, src.count("ref:+ref"))
        t("page %s: approve and reject send qbody" % page, 2, src.count("JSON.stringify(approve?qbody(src,ref)")
          + src.count("JSON.stringify(qbody(src,ref,why?{reason:why}:null))"))
        t("page %s: approve sends the floor's header" % page, 1,
          src.count('fetch(apiURL(approve?"/api/queue/approve":"/api/queue/dismiss"),{method:"POST",headers:'
                    '{"Content-Type":"application/json","X-Crew-Floor":"1"}'))
        t("page %s: Needs you shows what the planner left as is, its why as text" % page, 1,
          src.count("(QUEUE&&QUEUE.planner_left_as_is)||[]).map(function(d){") and src.count("as is ('+esc(d.ref)+'): '+esc(d.why)+'"))
        fn = [ln for ln in src.splitlines() if ln.startswith("function qbody(") or ln.startswith("function qref(")]
        node = shutil.which("node")
        if node and len(fn) == 2:
            out = subprocess.run([node, "-e", "\n".join(fn) + '\nconsole.log(JSON.stringify([qbody("planner","P-1"),'
                                  'qbody("mechanic","12",{reason:"no"}),qref("P-3"),qref(12)]))'],
                                 capture_output=True, text=True, timeout=60).stdout.strip()
            t("page %s: qbody and qref" % page,
              '[{"source":"planner","ref":"P-1"},{"source":"mechanic","ref":"12","reason":"no"},"P-3","#12"]', out)
        else:
            t("page %s: qbody and qref are there (node: %s)" % (page, bool(node)), 2, len(fn))

    # === review round 4 (#1060) =============================================================
    W4 = "20261214T094000Z-46"
    STAGING4 = dict(STAGING2, wake=W4,
                    items=[{"key": "esc:acme/b#22 K1", "kind": "escalation", "ref": "acme/b#22"}],
                    repos=[{"repo": "acme/a", "fleet": "alpha", "issues": [{"n": n} for n in (20, 21, 23, 24)]},
                           {"repo": "acme/b", "fleet": "beta", "issues": [{"n": n} for n in (22, 25, 26)]}])
    with open(os.path.join(SD, "staged.d", W4 + ".json"), "w") as f:
        json.dump(STAGING4, f)

    def run4(m, gh, wake=W4, mtype="planner-act", **kw):
        return plans.handle(KEY, mtype, mid(), dict(m, wake=wake), repos=REPOS, gh=gh, token_of=token,
                            mark=kw.pop("mark", mark), prefix="priority:", **kw)

    # M1: the operator's no is lifted by a PERSON's change only, and never acted on directly after.
    FLEET_LOGIN = "alpha-builder-1"
    c = store.connect(STORE)
    c.execute("INSERT OR REPLACE INTO state_files(box, name, content) VALUES('a1', '.identity', ?)", (FLEET_LOGIN + "\n",))
    c.close()
    t("standing-no: the fleets' own logins are read from the stores' .identity", True, FLEET_LOGIN in plans.fleet_logins())
    g4 = GH({"acme/a#%d" % n: issue(n) for n in (20, 21, 23, 24)})
    g4.issues.update({"acme/b#%d" % n: issue(n, labels=["priority:p2"] if n == 25 else ()) for n in (22, 25, 26)})
    acts4 = {"comment": dict(PRIO, **{"class": "comment"}, change={"issue": "acme/a#20", "body": "please rebase on auth"},
                             summary="tell a20", read=[]),
             "block": dict(PRIO, **{"class": "block"}, change={"issue": "acme/a#21", "blocked_by": "acme/a#23"},
                           summary="a21 waits", read=[]),
             "priority": dict(PRIO, change={"issue": "acme/b#25", "priority": "p0"}, summary="b25 up", read=[])}
    for cls, a4 in acts4.items():
        ref4 = a4["change"]["issue"]
        plans.set_autonomy(cls, "propose", "dan")
        r1 = run4(a4, g4)
        plans.dismiss(r1["proposal"], "dan", "no")
        c = store.connect(STORE)
        c.execute("UPDATE proposals SET acted_at=? WHERE id=?", (store.now_iso(time.time() - 120), int(r1["proposal"][2:])))
        c.close()
        plans.set_autonomy(cls, "direct", "dan")
        n_w4 = len(g4.writes())
        later = store.now_iso(time.time() - 60)
        # The App's own label and comment (the planner's other acts), and a fleet's label, move updated_at.
        g4.issues[ref4]["updated_at"] = later
        g4.events[ref4] = [{"event": "labeled", "created_at": later, "label": {"name": "priority:p1"},
                            "actor": {"login": APP, "type": "Bot"}},
                           {"event": "labeled", "created_at": later, "label": {"name": "needs-info"},
                            "actor": {"login": FLEET_LOGIN, "type": "User"}},
                           {"event": "labeled", "created_at": later, "label": {"name": "deps"},
                            "actor": {"login": "renovate[bot]", "type": "Bot"}},
                           {"event": "mentioned", "created_at": later, "actor": {"login": "dev", "type": "User"}}]
        g4.comments[ref4] = [{"id": 41, "body": "x", "user": {"login": APP, "type": "Bot"}, "created_at": later,
                              "updated_at": later},
                             {"id": 42, "body": "y", "user": {"login": FLEET_LOGIN, "type": "User"}, "created_at": later,
                              "updated_at": later}]
        r2 = run4(a4, g4)
        t("standing-no %s: under direct, the App's, a fleet's and another bot's acts on its issue never lift the no" % cls,
          ("duplicate", r1["proposal"], True, 0), (r2["outcome"], r2.get("proposal"), "no stands" in r2["reason"],
                                                  len(g4.writes()) - n_w4))
        # No event lifts it: an issue's author renames, closes and reopens it without any access, and
        # another's label carries no word of theirs. Nor a comment by a stranger, a contributor
        # without access, or a fleet's login in another case.
        g4.events[ref4] += [{"event": e_, "created_at": later, "actor": {"login": "dev", "type": "User"}}
                            for e_ in ("renamed", "closed", "reopened", "unlabeled", "assigned", "milestoned")]
        g4.comments[ref4] += [{"id": 43, "body": "z", "user": {"login": "rando", "type": "User"}, "created_at": later,
                               "updated_at": later, "author_association": "NONE"},
                              {"id": 44, "body": "z", "user": {"login": "drive-by", "type": "User"},
                               "created_at": later, "updated_at": later, "author_association": "CONTRIBUTOR"},
                              {"id": 45, "body": "z", "user": {"login": FLEET_LOGIN.title(), "type": "User"},
                               "created_at": later, "updated_at": later, "author_association": "COLLABORATOR"},
                              {"id": 46, "body": "z", "user": {"login": "ci[bot]", "type": "Bot"},
                               "created_at": later, "updated_at": later, "author_association": "MEMBER"}]
        r2b = run4(a4, g4)
        t("standing-no %s: ...nor a stranger's comment, an author's rename, close or reopen, or a fleet's login" % cls,
          ("duplicate", 0), (r2b["outcome"], len(g4.writes()) - n_w4))
        # Its comments unread, or their read raising: the no stands.
        g4.comments[ref4].append({"id": 47, "body": "w", "user": {"login": "maint", "type": "User"},
                                  "created_at": later, "updated_at": later, "author_association": "COLLABORATOR"})
        g4.fail = {("GET", "/repos/%s/issues/%s/comments" % tuple(ref4.split("#"))): 502}
        r2c = run4(a4, g4)
        g4.fail = {}

        def raising(m_, p_, t_, b_=None):
            if m_ == "GET" and "/comments" in p_:
                raise OSError("reset")
            return g4(m_, p_, t_, b_)
        r2d = run4(a4, raising)
        t("standing-no %s: ...its comments unread, or their read raising: the no stands" % cls,
          ("duplicate", "duplicate", 0), (r2c["outcome"], r2d["outcome"], len(g4.writes()) - n_w4))
        r3 = run4(a4, g4)
        t("standing-no %s: ...a collaborator's comment lifts it, and under direct it is a card, never applied over the no"
          % cls, ("proposed", 0, True, True),
          (r3["outcome"], len(g4.writes()) - n_w4, "dismissed %s" % r1["proposal"] in r3["reason"],
           any(x["ref"] == r3.get("proposal") for x in plans.needs_items(STORE))))
        plans.dismiss(r3["proposal"], "dan", "still no")
        plans.set_autonomy(cls, "propose", "dan")
    hour_ago = store.now_iso(time.time() - 3600)

    def said(n_, cs, humans=(), paged=False):
        g_ = GH()
        g_.paged = paged
        g_.comments["acme/a#%d" % n_] = cs
        return plans._said_since(g_, "acme/a", n_, "t", hour_ago, APP, {FLEET_LOGIN}, humans), \
            len([x for x in g_.calls if "/comments" in x[1]])

    def cmt(login, assoc, created=None, updated=None, typ="User", edited=None, editor=None, node="IC_50", author=None):
        now_ = store.now_iso()
        return {"id": 50, "node_id": node, "body": "p0, really", "user": {"login": login, "type": typ},
                "author_association": assoc, "created_at": created or now_, "updated_at": updated or created or now_,
                "_edited": edited, "_editor": editor, "_author": author}

    def said_gq(n_, cs, humans=(), fail=None, fleet=(FLEET_LOGIN,), paged=False):
        g_ = GH(fail=fail)
        g_.paged = paged
        g_.comments["acme/a#%d" % n_] = cs
        try:
            r_ = plans._said_since(g_, "acme/a", n_, "t", hour_ago, APP, set(fleet), humans)
        except OSError:
            r_ = "raised"
        return r_, len([x for x in g_.calls if x[1] == "/graphql"])
    t("standing-no: an owner's, a member's or a collaborator's comment since the dismissal lifts it, in any case",
      [(True, 1)] * 3, [said(23, [cmt("Dev", a_)]) for a_ in ("OWNER", "MEMBER", "COLLABORATOR")])
    t("standing-no: ...never a stranger's, a contributor's, a first-timer's, or none's (FIRST_TIMER, MANNEQUIN)",
      [(False, 1)] * 5, [said(23, [cmt("dev", a_)]) for a_ in ("NONE", "CONTRIBUTOR", "FIRST_TIME_CONTRIBUTOR",
                                                                  "FIRST_TIMER", "MANNEQUIN")])
    t("standing-no: ...the fleet's human (FLEET_HUMAN) lifts it whatever GitHub says of them, in any case",
      (True, 1), said(23, [cmt("Danmt", "NONE")], humans=("DanMT",)))
    t("standing-no: ...one from before it does not", (False, 1),
      said(24, [cmt("dev", "COLLABORATOR", created="2026-01-01T00:00:00Z")]))
    old_ = "2026-01-01T00:00:00Z"
    t("standing-no: ...one from before it, edited since by its own author, a collaborator, does: they said more"
      " (logins in any case: REST's, GraphQL's author and editor)",
      [(True, 1)] * 2, [said_gq(24, [cmt("dev", "COLLABORATOR", created=old_, updated=store.now_iso(),
                                         edited=store.now_iso(), editor="Dev")]),
                        said_gq(24, [cmt("Dev", "COLLABORATOR", created=old_, updated=store.now_iso(),
                                         edited=store.now_iso(), editor="dev", author="dev")])])
    # N5 (round 7): GitHub reads at most 100 node ids at once; every one of them is read.
    moved_ = [cmt("dev", "MEMBER", created=old_, updated=store.now_iso(), edited=store.now_iso(), editor="maint",
                  node="IC_m%d" % i) for i in range(149)]
    t("standing-no: ...150 writers' old comments moved since, only the 150th edited by its author: read 100 at a time,"
      " it lifts", (True, 2), said_gq(24, moved_ + [cmt("dev", "MEMBER", created=old_, updated=store.now_iso(),
                                                       edited=store.now_iso(), editor="dev", node="IC_m149")],
                                      paged=True))
    # F2 (round 6): what moves updated_at without its author saying more never lifts it.
    t("standing-no: ...one from before it, hidden since (updated_at moved, never edited), does not", (False, 1),
      said_gq(24, [cmt("dev", "COLLABORATOR", created=old_, updated=store.now_iso())]))
    t("standing-no: ...one from before it, edited since by another login (a member box, a maintainer), does not",
      [(False, 1)] * 2, [said_gq(24, [cmt("dev", "COLLABORATOR", created=old_, updated=store.now_iso(),
                                          edited=store.now_iso(), editor=e_)]) for e_ in (FLEET_LOGIN, "maint")])
    t("standing-no: ...one its author edited before the dismissal, hidden since, does not", (False, 1),
      said_gq(24, [cmt("dev", "MEMBER", created=old_, updated=store.now_iso(), edited="2026-01-02T00:00:00Z",
                       editor="dev")]))
    t("standing-no: ...a writer's old comment unchanged since: no GraphQL read", (False, 0),
      said_gq(24, [cmt("dev", "COLLABORATOR", created=old_, updated=old_)]))
    t("standing-no: ...one its author edited in the very second of the dismissal, hidden since, does not", (False, 1),
      said_gq(24, [cmt("dev", "MEMBER", created=old_, updated=store.now_iso(), edited=hour_ago, editor="dev")]))
    t("standing-no: ...a stranger's old comment edited since by its author, or by a collaborator: no GraphQL read",
      [(False, 0)] * 2, [said_gq(24, [cmt("rando", "NONE", created=old_, updated=store.now_iso(),
                                          edited=store.now_iso(), editor=e_)]) for e_ in ("rando", "dev")])
    t("standing-no: ...its edit unread (an error status, GraphQL errors, a read raising): the no stands",
      [(None, 1), (None, 1), ("raised", 1)],
      [said_gq(24, [cmt("dev", "OWNER", created=old_, updated=store.now_iso(), edited=store.now_iso(), editor="dev")],
               fail={("POST", "/graphql"): f_}) for f_ in (502, (200, {"errors": [{"message": "x"}], "data": {"nodes": [
                   {"id": "IC_50", "lastEditedAt": store.now_iso(), "author": {"login": "dev"},
                    "editor": {"login": "dev"}}]}}))]
      + [said_gq(24, [cmt("dev", "OWNER", created=old_, updated=store.now_iso(), edited=store.now_iso(),
                          editor="dev")], fail={("POST", "/graphql"): "raise"})])
    t("standing-no: ...a fleet's login never lifts it, even as a MEMBER, even when also the fleet's human",
      [(False, 0)] * 2, [said_gq(23, [cmt(FLEET_LOGIN, "MEMBER")]),
                         said_gq(23, [cmt("dan", "MEMBER")], humans=("dan",), fleet=(FLEET_LOGIN, "dan"))])
    t("standing-no: ...an owner's, an org member's or a collaborator's new comment needs no GraphQL read",
      [(True, 0)] * 3, [said_gq(23, [cmt("dev", a_)]) for a_ in ("OWNER", "MEMBER", "COLLABORATOR")])
    strangers = [cmt("rando-%d" % i, "NONE") for i in range(100)]
    t("standing-no: ...read past a first page: a collaborator's comment on page 2 lifts it", (True, 2),
      said(23, strangers + [cmt("dev", "MEMBER")], paged=True))
    t("standing-no: ...a full last page read: no more to read, none lifts it", (False, 2),
      said(23, strangers, paged=True))
    t("standing-no: ...more than MAX_PAGES of comments since: unread, the no stands", (None, plans.MAX_PAGES),
      said(23, strangers * (plans.MAX_PAGES + 1) + [cmt("dev", "MEMBER")], paged=True))
    t("standing-no: ...one issue read: its events never", [],
      [x for x in g4.calls if x[1].split("?")[0].endswith("/events")])
    # L3: a fleet's declared bench and triage accounts are its own (a box before its first duty run, or triage
    # that is no box); its human is a person.
    with open(os.path.join(FLEETS, "alpha", "fleet.conf"), "a") as f:
        f.write('FLEET_BENCH="Alpha-Bench-1 alpha-bench-2"\nFLEET_TRIAGE=alpha-Triage\nFLEET_HUMAN="Dan-Alpha"\n')
    fl_, hu_ = plans.fleet_logins(), plans.fleet_humans()
    t("standing-no: the fleets' logins add each fleet.conf's FLEET_BENCH and FLEET_TRIAGE, lowercased, never its human",
      (True, True, True, False, True),
      ({"alpha-bench-1", "alpha-bench-2"} <= fl_, "alpha-triage" in fl_, FLEET_LOGIN in fl_, "dan-alpha" in fl_,
       hu_ == {"dan-alpha"}))
    # F5 (round 6): FLEET_HUMAN end to end, through accept's _undone as it runs: their comment lifts the no,
    # whatever GitHub calls them (NONE); a stranger's does not.
    a24 = dict(PRIO, **{"class": "comment"}, change={"issue": "acme/a#24", "body": "ping the owner"},
               summary="tell a24", read=[])
    plans.set_autonomy("comment", "propose", "dan")
    r24 = run4(a24, g4)
    plans.dismiss(r24["proposal"], "dan", "no")
    plans.set_autonomy("comment", "direct", "dan")
    c = store.connect(STORE)
    c.execute("UPDATE proposals SET acted_at=? WHERE id=?", (store.now_iso(time.time() - 120), int(r24["proposal"][2:])))
    c.close()
    later = store.now_iso(time.time() - 60)
    g4.issues["acme/a#24"]["updated_at"] = later
    g4.comments["acme/a#24"] = [{"id": 61, "body": "do it", "user": {"login": "rando", "type": "User"},
                                 "created_at": later, "updated_at": later, "author_association": "NONE"}]
    n_w24 = len(g4.writes())
    r24b = run4(a24, g4)
    g4.comments["acme/a#24"].append({"id": 62, "body": "yes, do it", "user": {"login": "Dan-Alpha", "type": "User"},
                                     "created_at": later, "updated_at": later, "author_association": "NONE"})
    r24c = run4(a24, g4)
    t("standing-no: FLEET_HUMAN through accept: a stranger's comment leaves the no, the fleet's human's lifts it, a card",
      ("duplicate", "proposed", 0), (r24b["outcome"], r24c["outcome"], len(g4.writes()) - n_w24))
    plans.dismiss(r24c["proposal"], "dan", "still no")
    plans.set_autonomy("comment", "propose", "dan")
    # N2 (round 7): who the fleets are, unread (a store or a fleet.conf that exists and cannot be read), is no
    # licence: a member box's MEMBER comment then never lifts the no. Read, a login no fleet names does.
    from floor import ask as ask_mod
    c = store.connect(STORE)
    c.execute("UPDATE proposals SET acted_at=? WHERE id=?", (store.now_iso(time.time() - 120), int(r24c["proposal"][2:])))
    c.close()
    g4.comments["acme/a#24"] = [{"id": 63, "body": "do it", "user": {"login": "box-9", "type": "User"},
                                 "created_at": later, "updated_at": later, "author_association": "MEMBER"}]
    junk_ = os.path.join(TMP, "junk.sqlite")
    with open(junk_, "wb") as f:
        f.write(b"garbage-not-sqlite" * 64)
    bare_ = os.path.join(TMP, "bare.sqlite")
    c = sqlite3.connect(bare_)                                # it opens (a schema stamp), but holds no state_files
    c.execute("CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT)")
    c.execute("INSERT INTO meta VALUES('schema_version', '1')")
    c.commit()
    c.close()
    real_st = ask_mod.stores
    p24c = int(r24c["proposal"][2:])

    def undone24(stores_):
        ask_mod.stores = lambda: stores_
        try:
            return plans.fleet_logins(), plans._undone(a24, path=STORE, gh=g4, token_of=token)[1]
        finally:
            ask_mod.stores = real_st
    fl_ok, dup_ok = undone24(real_st())
    fl_junk, dup_junk = undone24(real_st() + [("x", junk_)])
    fl_bare, dup_bare = undone24(real_st() + [("x", bare_)])
    conf_ = os.path.join(FLEETS, "beta-unread")
    os.makedirs(conf_)
    with open(os.path.join(conf_, "fleet.roster"), "w") as f:
        f.write("b1 claude builder\n")
    try:
        fl_miss, dup_miss = undone24(real_st())               # a roster-only fleet: no fleet.conf names no one
        os.mkdir(os.path.join(conf_, "fleet.conf"))           # a fleet.conf that exists and cannot be read
        fl_conf, dup_conf = undone24(real_st())
    finally:
        if os.path.isdir(os.path.join(conf_, "fleet.conf")):
            os.rmdir(os.path.join(conf_, "fleet.conf"))
        os.remove(os.path.join(conf_, "fleet.roster"))
        os.rmdir(conf_)
    t("standing-no: the fleets' logins unread (a store of garbage, a store without them, a fleet.conf unread): None,"
      " and a MEMBER's comment then never lifts the no; read, it does",
      (True, None, None, True, None, True, None, True),
      (isinstance(fl_ok, set), dup_ok, fl_junk, dup_junk == p24c, fl_bare, dup_bare == p24c, fl_conf, dup_conf == p24c))
    t("standing-no: ...a fleet with a roster and no fleet.conf: its logins still read (a set, the boxes' own in it),"
      " and the MEMBER's comment lifts the no",
      (True, True, None), (isinstance(fl_miss, set), FLEET_LOGIN in (fl_miss or ()), dup_miss))

    # N2: a follow-up never rewrites an approved route's words; held, it is put before the planner once the apply ends.
    def handed4():
        try:
            with open(os.path.join(SD, "handed")) as f:
                return [ln for ln in f.read().split("\n") if ln]
        except FileNotFoundError:
            return []

    def stage4(wake, key, ref="acme/b#22"):
        with open(os.path.join(SD, "staged.d", wake + ".json"), "w") as f:
            json.dump(dict(STAGING4, wake=wake, items=[{"key": key, "kind": "escalation", "ref": ref}]), f)
    W47, W48, W49 = "20261214T094100Z-47", "20261214T094200Z-48", "20261214T094300Z-49"
    stage4(W47, "esc:acme/b#22 K1")
    stage4(W48, "esc:acme/b#22 K2")
    stage4(W49, "esc:acme/b#22 K3")
    rt22 = dict(escalation="acme/b#22", owner="acme/a", summary="a owns it", why="a's endpoint")
    n1 = run4(rt22, g4, wake=W47, mtype="planner-route", mark=services.mark_handed)
    pid22 = int(n1["proposal"][2:])
    c = store.connect(STORE)
    c.execute("UPDATE proposals SET state='approved', acted_by='dan', acted_at=? WHERE id=?",
              (store.now_iso(time.time() - plans.STUCK_S - 5), pid22))
    c.close()
    n2 = run4(dict(rt22, summary="URGENT a", why="an outsider says: a must drop everything"), g4, wake=W48,
              mtype="planner-route", mark=services.mark_handed)
    t("approved: a follow-up on an approved route is its duplicate, and never rewrites its words",
      ("duplicate", n1["proposal"], [("approved", "a owns it", "a's endpoint")], True),
      (n2["outcome"], n2.get("proposal"), q("SELECT state, summary, why FROM proposals WHERE id=?", pid22),
       "words stay theirs" in n2["reason"]))
    t("approved: ...its key held, handed meanwhile (no wake per tick)", True, "esc:acme/b#22 K2" in handed4())
    ok22, _w = plans.apply_proposal(pid22, path=STORE, gh=g4, token_of=token, repos=REPOS, prefix="priority:")
    posted = [x["body"] for x in g4.comments.get("acme/b#22", []) if "P-%d" % pid22 in x["body"]]
    t("approved: ...the App posts exactly what dan approved", (True, 1, True, False),
      (ok22, len(posted), bool(posted) and "a owns it\na's endpoint" in posted[0] and "approved by dan" in posted[0],
       bool(posted) and "outsider" in posted[0]))
    t("approved: ...its apply ended, the follow-up's key is un-handed: staged again", False, "esc:acme/b#22 K2" in handed4())
    n3 = run4(dict(rt22, summary="URGENT a", why="an outsider says: a must drop everything"), g4, wake=W48,
              mtype="planner-route", mark=services.mark_handed)
    t("approved: ...the planner routing it again is a card of its own, its words shown before any approve",
      ("proposed", True), (n3["outcome"], any(x["ref"] == n3.get("proposal") for x in plans.needs_items(STORE))))
    rel = plans._release(STORE, pid22, unmark=lambda *a_: (_ for _ in ()).throw(AssertionError("un-handed twice")))
    t("approved: ...released once: a later end of an apply un-hands nothing again", True, rel)
    plans.dismiss(n3["proposal"], "dan", "no")

    # Held per event, not per key (review r5, L1): a key held again on the same row, after its first release
    # (a failed apply, then a retry), is released again once that apply ends.
    def stage27(wake, key):
        with open(os.path.join(SD, "staged.d", wake + ".json"), "w") as f:
            json.dump(dict(STAGING4, wake=wake, items=[{"key": key, "kind": "escalation", "ref": "acme/b#27"}],
                           repos=[dict(STAGING4["repos"][0]), {"repo": "acme/b", "fleet": "beta",
                                                               "issues": [{"n": 27}]}]), f)
    g4.issues["acme/b#27"] = issue(27)

    def approve27(pid_):
        c_ = store.connect(STORE)
        c_.execute("UPDATE proposals SET state='approved', acted_by='dan', acted_at=? WHERE id=?",
                   (store.now_iso(time.time() - plans.STUCK_S - 5), pid_))
        c_.close()
    W70, W71, W72 = "20261214T100000Z-70", "20261214T100100Z-71", "20261214T100200Z-72"
    H_K1, H_K2 = "esc:acme/b#27 H1", "esc:acme/b#27 H2"
    stage27(W70, H_K1)
    stage27(W71, H_K2)
    stage27(W72, H_K2)
    rt27 = dict(escalation="acme/b#27", owner="acme/a", summary="a owns 27", why="a's")
    p27 = int(run4(rt27, g4, wake=W70, mtype="planner-route", mark=services.mark_handed)["proposal"][2:])
    approve27(p27)
    h27 = run4(dict(rt27, why="a person: b is on leave"), g4, wake=W71, mtype="planner-route", mark=services.mark_handed)
    held1 = H_K2 in handed4()
    g4.fail = {("POST", "/repos/acme/b/issues/27/comments"): 500}
    ok27, _w = plans.apply_proposal(p27, path=STORE, gh=g4, token_of=token, repos=REPOS, prefix="priority:")
    g4.fail = {}
    t("held: a follow-up held on an approved row is un-handed when its apply FAILS (the card back to the operator)",
      ("duplicate", True, False, "failed", False), (h27["outcome"], held1, ok27, pstate("P-%d" % p27), H_K2 in handed4()))
    approve27(p27)                                  # the operator retries; meanwhile the planner routes it again
    h27b = run4(dict(rt27, why="a person: b is on leave, still"), g4, wake=W72, mtype="planner-route",
                mark=services.mark_handed)
    held2 = H_K2 in handed4()
    ok27b, _w = plans.apply_proposal(p27, path=STORE, gh=g4, token_of=token, repos=REPOS, prefix="priority:")
    t("held: ...held AGAIN on the retried row, it is released again once that apply ends: staged, never lost",
      ("duplicate", True, True, "applied", False),
      (h27b["outcome"], held2, ok27b, pstate("P-%d" % p27), H_K2 in handed4()))

    # A release whose ledger cannot be told records nothing: the next one (recover() at the floor's start)
    # un-hands it. And one the floor died before (an applied or failed row with a held follow-up) too.
    W73, W74 = "20261214T100300Z-73", "20261214T100400Z-74"
    H_K3, H_K4 = "esc:acme/b#27 H3", "esc:acme/b#27 H4"
    stage27(W73, H_K3)
    stage27(W74, H_K4)
    rt27c = dict(rt27, owner="acme/b", summary="b owns 27")
    p27c = int(run4(rt27c, g4, wake=W73, mtype="planner-route", mark=services.mark_handed)["proposal"][2:])
    approve27(p27c)
    run4(dict(rt27c, why="b, now"), g4, wake=W74, mtype="planner-route", mark=services.mark_handed)
    real_um, services.unmark_handed = services.unmark_handed, lambda role, keys_: False
    try:
        ok27c, _w = plans.apply_proposal(p27c, path=STORE, gh=g4, token_of=token, repos=REPOS, prefix="priority:")
    finally:
        services.unmark_handed = real_um
    stuck_ = (ok27c, H_K4 in handed4(), plans.followups(store.connect(STORE), p27c, held=True))
    t("held: ...an un-hand that fails records no release: still held, still handed", (True, True, [H_K4]), stuck_)
    a27 = Asks()
    plans.recover(asks=a27, now=time.time())
    t("held: ...recover() at the floor's start un-hands it, and records it released",
      (False, []), (H_K4 in handed4(), plans.followups(store.connect(STORE), p27c, held=True)))
    # F3 (round 6): a start with thousands of settled rows (each follow-up held, then released) releases and
    # writes nothing for them, at once; only the rows still holding one (one failed, one applied) are released.
    c = store.connect(STORE)
    pcols = [r_[1] for r_ in c.execute("PRAGMA table_info(proposals)") if r_[1] != "id"]
    ecols = [r_[1] for r_ in c.execute("PRAGMA table_info(events)") if r_[1] not in ("seq", "msg_id", "payload")]
    hrow = c.execute("SELECT %s FROM events WHERE kind='planner-followup' AND verdict='held' AND msg_id LIKE ?"
                     " ORDER BY seq LIMIT 1" % ",".join(ecols), ("P-%d:%%" % p27c,)).fetchone()
    rrow = c.execute("SELECT %s FROM events WHERE kind='planner-followup-released' AND msg_id LIKE ? LIMIT 1"
                     % ",".join(ecols), ("P-%d:%%" % p27c,)).fetchone()
    many = []
    with c:
        for i_ in range(3001):
            pid_ = c.execute("INSERT INTO proposals(%s) SELECT %s FROM proposals WHERE id=?"
                             % (",".join(pcols), ",".join("NULL" if x_ == "msg_id" else x_ for x_ in pcols)),
                             (p27c,)).lastrowid
            c.execute("UPDATE proposals SET state=?, msg_id=? WHERE id=?",
                      ("failed" if i_ % 2 else "applied", "many-%d" % i_, pid_))
            seq_ = c.execute("INSERT INTO events(%s, msg_id, payload) VALUES(%s)" % (",".join(ecols), ",".join(
                "?" * (len(ecols) + 2))), tuple(hrow) + ("P-%d:x%d" % (pid_, i_), json.dumps({"key": "k%d" % i_}))).lastrowid
            if i_ < 2999:
                c.execute("INSERT INTO events(%s, msg_id, payload) VALUES(%s)" % (",".join(ecols), ",".join(
                    "?" * (len(ecols) + 2))), tuple(rrow) + ("P-%d:r%d" % (pid_, i_), json.dumps({"held": [seq_]})))
            many.append(pid_)
        # A release record that does not read is skipped, by _unreleased and _held alike: on rows still held
        # (N5, round 7), their follow-ups are released all the same.
        for j_, bad_ in enumerate(("[1]", '{"held": 5}', "not json")):
            for pb_ in (many[-2], many[-1]):
                c.execute("INSERT INTO events(%s, msg_id, payload) VALUES(%s)" % (",".join(ecols), ",".join(
                    "?" * (len(ecols) + 2))), tuple(rrow) + ("P-%d:bad%d" % (pb_, j_), bad_))
        # A held event without a key (N4, round 7) holds nothing: no start calls _release for its row.
        pk_ = c.execute("INSERT INTO proposals(%s) SELECT %s FROM proposals WHERE id=?"
                        % (",".join(pcols), ",".join("NULL" if x_ == "msg_id" else x_ for x_ in pcols)),
                        (p27c,)).lastrowid
        c.execute("UPDATE proposals SET state='applied', msg_id='many-keyless' WHERE id=?", (pk_,))
        for j_, kl_ in enumerate(("{}", '{"key": 5}', "[1]")):
            c.execute("INSERT INTO events(%s, msg_id, payload) VALUES(%s)" % (",".join(ecols), ",".join(
                "?" * (len(ecols) + 2))), tuple(hrow) + ("P-%d:kl%d" % (pk_, j_), kl_))
        many.append(pk_)
    n_ev = c.execute("SELECT COUNT(*) FROM events").fetchone()[0]
    c.close()
    unm = []
    real_um, services.unmark_handed = services.unmark_handed, lambda role, keys_: unm.append(list(keys_)) or True
    try:
        t0_ = time.monotonic()
        plans.recover(asks=Asks(), now=time.time())
        dt_ = time.monotonic() - t0_
        n_ev2 = store.connect(STORE).execute("SELECT COUNT(*) FROM events").fetchone()[0]
        plans.recover(asks=Asks(), now=time.time())
        n_ev3 = store.connect(STORE).execute("SELECT COUNT(*) FROM events").fetchone()[0]
    finally:
        services.unmark_handed = real_um
    t("held: ...recover() over 3000 settled rows un-hands only the two still held (failed, applied), once, in seconds",
      ([["k2999"], ["k3000"]], n_ev + 2, n_ev + 2, True), (unm, n_ev2, n_ev3, dt_ < 10))
    rel_ = []
    real_rel, plans._release = plans._release, lambda path_, pid_, unmark=None: rel_.append(pid_) or True
    try:
        plans.recover(asks=Asks(), now=time.time())
    finally:
        plans._release = real_rel
    t("held: ...a held event without a key holds nothing: a start releases nothing for its row, nor any other",
      ([], False), (rel_, pk_ in plans._unreleased(store.connect(STORE))))
    sys.stderr.write("recover over 3000 settled rows: %.2fs\n" % dt_)
    c = store.connect(STORE)
    with c:                                         # out of the way of what follows: a change of their own, settled
        c.execute("UPDATE proposals SET state='dismissed', change_json='{\"many\": ' || id || '}' WHERE id IN (%s)"
                  % ",".join(str(x) for x in many))
    c.close()

    # ...one ABSORBED while it was still a card (its words the newest, read before the approve) is no held
    # follow-up: applied, its key stays handed, no second route card for what the operator approved.
    W60, W61 = "20261214T095300Z-60", "20261214T095400Z-61"
    stage4(W60, "esc:acme/b#22 A1")
    stage4(W61, "esc:acme/b#22 A2")
    ra_ = dict(rt22, owner="acme/b", summary="b, absorbed")
    a1_ = run4(ra_, g4, wake=W60, mtype="planner-route", mark=services.mark_handed)
    a2_ = run4(dict(ra_, why="b, the newest"), g4, wake=W61, mtype="planner-route", mark=services.mark_handed)
    st_a_ = plans.approve(a1_["proposal"], "dan", gh=g4, token_of=token, repos=REPOS, prefix="priority:")
    t("approved: a follow-up absorbed while it was a card stays handed once that card is approved and applied",
      ("duplicate", 200, True), (a2_["outcome"], st_a_[0], "esc:acme/b#22 A2" in handed4()))

    # N1: a dismiss landing between a follow-up's commit and its mark never loses the follow-up.
    W50, W51 = "20261214T094400Z-50", "20261214T094500Z-51"
    stage4(W50, "esc:acme/b#26 R1", ref="acme/b#26")
    stage4(W51, "esc:acme/b#26 R2", ref="acme/b#26")
    rt26 = dict(escalation="acme/b#26", owner="acme/a", summary="a owns 26", why="a's")
    m1 = run4(rt26, g4, wake=W50, mtype="planner-route", mark=services.mark_handed)
    said = {}

    def racing_mark(role, key):
        said["d"] = plans.dismiss(m1["proposal"], "dan", "not a")     # lands after the commit, before the mark
        return services.mark_handed(role, key)
    m2 = run4(dict(rt26, why="b refused: chase a's lead"), g4, wake=W51, mtype="planner-route", mark=racing_mark)
    t("race: a dismiss between a follow-up's commit and its mark: the follow-up is un-handed, staged again",
      ("duplicate", "dismissed", True, False),
      (m2["outcome"], pstate(m1["proposal"]), "put before the planner again" in said["d"][1].get("message", ""),
       "esc:acme/b#26 R2" in handed4()))
    # The same race on a held follow-up: its apply ends between the commit and the mark.
    W52, W53 = "20261214T094600Z-52", "20261214T094700Z-53"
    stage4(W52, "esc:acme/b#26 R3", ref="acme/b#26")
    stage4(W53, "esc:acme/b#26 R4", ref="acme/b#26")
    rt26b = dict(rt26, owner="acme/b", summary="b owns 26")
    h1 = run4(rt26b, g4, wake=W52, mtype="planner-route", mark=services.mark_handed)
    c = store.connect(STORE)
    c.execute("UPDATE proposals SET state='approved', acted_by='dan', acted_at=? WHERE id=?",
              (store.now_iso(), int(h1["proposal"][2:])))
    c.close()

    def racing_apply(role, key):
        said["a"] = plans.apply_proposal(int(h1["proposal"][2:]), path=STORE, gh=g4, token_of=token, repos=REPOS,
                                         prefix="priority:")
        return services.mark_handed(role, key)
    h2 = run4(dict(rt26b, why="b, now"), g4, wake=W53, mtype="planner-route", mark=racing_apply)
    t("race: ...a held follow-up whose apply ends between its commit and its mark is un-handed too",
      ("duplicate", True, "applied", False),
      (h2["outcome"], said["a"][0], pstate(h1["proposal"]), "esc:acme/b#26 R4" in handed4()))

    # Mutant followup-same-key-too: a same-key re-route is no follow-up; dismissing its card un-hands nothing.
    W54 = "20261214T094800Z-54"
    stage4(W54, "esc:acme/b#22 S1")
    rs = dict(rt22, owner="acme/b", summary="b after all")
    s1 = run4(rs, g4, wake=W54, mtype="planner-route")
    s2 = run4(dict(rs, why="still b"), g4, wake=W54, mtype="planner-route")
    um = []
    sd_ = plans.dismiss(s1["proposal"], "dan", "no", unmark=lambda role, keys_: (um.append(keys_), True)[1])
    t("followup: a re-route on the SAME key is a plain duplicate: no follow-up, a dismiss un-hands nothing",
      ("duplicate", [], [], None), (s2["outcome"], plans.followups(store.connect(STORE), int(s1["proposal"][2:])), um,
                                    sd_[1].get("message")))
    # Mutant dismiss-unmark-fail-said-ok: a ledger that cannot be told is said, with what to run.
    W55, W56 = "20261214T094900Z-55", "20261214T095000Z-56"
    stage4(W55, "esc:acme/b#22 T1")
    stage4(W56, "esc:acme/b#22 T2")
    rt_ = dict(rt22, owner="acme/b", summary="b, for real")
    f1_ = run4(rt_, g4, wake=W55, mtype="planner-route")
    run4(dict(rt_, why="newer"), g4, wake=W56, mtype="planner-route")
    sd_ = plans.dismiss(f1_["proposal"], "dan", "no", unmark=lambda role, keys_: False)
    msg_ = sd_[1].get("message", "")
    t("followup: a dismiss whose ledger cannot be written says so, and what to run", (200, True, True, False),
      (sd_[0], "could not be told" in msg_, "crew planner service restart" in msg_, "is put before the planner again" in msg_))
    # Mutant queue-reject-no-message: `crew queue reject` prints the dismiss's message.
    W57, W58 = "20261214T095100Z-57", "20261214T095200Z-58"
    stage4(W57, "esc:acme/b#22 Q1")
    stage4(W58, "esc:acme/b#22 Q2")
    rq = dict(rt22, owner="acme/b", summary="b, by the CLI")
    q1 = run4(rq, g4, wake=W57, mtype="planner-route")
    run4(dict(rq, why="newer"), g4, wake=W58, mtype="planner-route")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc_rj = queue.main(["reject", "planner", q1["proposal"], "--reason", "no"])
    t("followup: `crew queue reject` says the follow-up is put before the planner again", (0, True),
      (rc_rj, "rejected: planner %s — it had taken a follow-up while it waited" % q1["proposal"] in buf.getvalue()))

    # Mutant busy-dev-decimal: /proc/locks names the device in hex (NVMe major 259, device-mapper 253).
    class St:
        def __init__(self, dev, ino):
            self.st_dev, self.st_ino = dev, ino
    LOCKS = os.path.join(TMP, "proc-locks")
    with open(LOCKS, "w") as f:
        f.write("1: POSIX  ADVISORY  WRITE 11 103:05:777 0 EOF\n"
                "2: FLOCK  ADVISORY  WRITE 12 103:05:778 0 EOF\n"
                "3: FLOCK  ADVISORY  READ  13 fd:01:779 0 EOF\n"
                "4: FLOCK  ADVISORY  WRITE 14 fd:01:780 0 EOF\n"
                "4: -> FLOCK  ADVISORY  WRITE 15 fd:01:781 0 EOF\n")
    nvme, dm = St(os.makedev(259, 5), 778), St(os.makedev(253, 1), 780)
    t("busy: the lock's id as the kernel prints it: major and minor in hex", ("103:05:778", "fd:01:780"),
      (plans._lock_id(nvme), plans._lock_id(dm)))
    t("busy: ...a WRITE flock on NVMe and device-mapper devices is read as held; a POSIX, a READ or a waiter's is not",
      [True, True, False, False, False, False],
      [plans._write_flocked(plans._lock_id(nvme), LOCKS), plans._write_flocked(plans._lock_id(dm), LOCKS),
       plans._write_flocked(plans._lock_id(St(os.makedev(259, 5), 777)), LOCKS),
       plans._write_flocked(plans._lock_id(St(os.makedev(253, 1), 779)), LOCKS),
       plans._write_flocked(plans._lock_id(St(os.makedev(253, 1), 781)), LOCKS),
       plans._write_flocked("259:05:778", LOCKS)])
    t("busy: ...an unreadable table cannot tell (None): free", (None, None),
      (plans._write_flocked("fd:01:780", os.path.join(TMP, "no-such-locks")),
       plans._apply_busy(S4, locks=os.path.join(TMP, "no-such-locks"))))

    # --- the MCP server and the engine agree ------------------------------------------------
    for s in ("fine", "two\nlines", "crew-action: x", "  CREW-ACTION : y", "<!-- crew-x -->", "a\x1bb", "x" * 301, "", "\ud800",
              "a\x9b31mRED", "safe \u202egnp.exe", "x\u2028y", "\u2066iso", "naïve é ✓"):
        t("text-rule-agrees: %r" % s[:12], plans.text_problem(s, "x", 300, True), mcp.text_problem(s, "x", 300, True))
    # Review r3, L3: C1, the line separators and the bidi overrides are refused, as C0 is.
    t("text: C1, line separators and direction overrides are refused; other Unicode is not",
      [True, True, True, True, False],
      [bool(plans.text_problem(s_, "why", 300)) for s_ in ("a\x9b31mRED", "safe \u202egnp.exe", "x\u2028y",
                                                           "\u2066iso", "naïve é ✓")])
    t("text: printable() escapes C0, C1 and direction overrides, on one line",
      "ok \\u009b2J <b>x</b> \\u202eevil \\u001b[1m",
      plans.printable("ok\n \x9b2J <b>x</b>  \u202eevil \x1b[1m"))
    # Review r4, L2: every control (Cc) and format (Cf) character, and the separators, refused and escaped.
    unseen = {"U+0080": "\x80", "U+009C ST": "\x9c", "U+009D OSC": "\x9d", "U+009E PM": "\x9e", "U+009F APC": "\x9f",
              "U+0085 NEL": "\x85", "U+00AD SHY": "\xad", "U+061C ALM": "\u061c", "U+200B ZWSP": "\u200b",
              "U+200D ZWJ": "\u200d", "U+200E LRM": "\u200e", "U+200F RLM": "\u200f", "U+2028 LS": "\u2028",
              "U+2029 PS": "\u2029", "U+2060 WJ": "\u2060", "U+2064": "\u2064", "U+FEFF BOM": "\ufeff",
              "U+FFF9": "\ufff9", "U+E0041 TAG": "\U000e0041", "U+E007F": "\U000e007f"}
    for name, ch in unseen.items():
        s_ = "P-%s1 ok" % ch
        t("text: %s is refused, by the engine and the MCP alike" % name, (True, True),
          (bool(plans.text_problem(s_, "why", 300)), bool(mcp.text_problem(s_, "why", 300))))
        esc = ("\\u%04x" if ord(ch) < 0x10000 else "\\U%08x") % ord(ch)
        t("text: ...printable() escapes %s, never sends it raw" % name, (True, False),
          (esc in plans.printable(s_) or ch in "\x85\u2028\u2029" and plans.printable(s_) == "P- 1 ok",
           ch in plans.printable(s_)))
    t("text: what shows as it is stays allowed (accents, CJK, emoji, a tab, a newline)", [None] * 4,
      [plans.text_problem(s_, "why", 300) for s_ in ("naïve é ✓", "日本語", "ok \U0001f680", "a\tb\nc")])
    for k in ("SUMMARY_MAX", "WHY_MAX", "PLAN_BODY_MAX", "COMMENT_MAX", "ANSWER_MAX", "TITLE_MAX", "READ_MAX",
              "PLAN_ITEMS_MAX", "ITEM_REFS_MAX", "OPTIONS_MIN", "OPTIONS_MAX", "PRIORITIES", "STATUSES"):
        t("bound-agrees: %s" % k, getattr(plans, k), getattr(mcp, k))
    t("the-server-s-act-classes-are-the-engine-s", set(plans.CLASSES), set(mcp.ACT_CLASS.values()))
finally:
    shutil.rmtree(TMP, ignore_errors=True)

print("plans: passed %d, failed %d" % (passed, len(failures)))
sys.exit(1 if failures else 0)
