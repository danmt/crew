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

import importlib.util
import json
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
    return "20261214T0900%02d.000001.1.ab" % seq[0]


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

    def __call__(self, method, path, token, body=None):
        self.calls.append((method, path, body))
        for (m, frag), st in list(self.fail.items()):
            if m == method and frag in path:
                return st, None
        p = path.split("?")[0]
        parts = p.split("/")
        repo = "/".join(parts[2:4])
        if (method, p) in self.lost:
            self.lost.discard((method, p))
            self.__call__(method, path, token, body)
            self.calls.pop()
            return 0, None
        if method == "GET" and p in self.lists:
            return 200, self.lists[p]
        if len(parts) < 6:
            return 404, None
        ref = "%s#%s" % (repo, parts[5])
        if method == "GET" and len(parts) == 6:
            return (200, self.issues[ref]) if ref in self.issues else (404, None)
        if method == "GET" and p.endswith("/comments"):
            return 200, list(self.comments.get(ref, []))
        if method == "POST" and p.endswith("/comments"):
            self.comments.setdefault(ref, []).append({"body": body["body"], "user": {"login": APP, "type": "Bot"}})
            return 201, {}
        if method == "POST" and p.endswith("/labels"):
            have = [x["name"] for x in self.issues[ref]["labels"]]
            self.issues[ref]["labels"] += [{"name": x} for x in body["labels"] if x not in have]
            return 200, []
        if method == "DELETE" and "/labels/" in p:
            self.issues[ref]["labels"] = [x for x in self.issues[ref]["labels"] if x["name"] != parts[-1]]
            return 200, []
        return 404, None

    def writes(self):
        return [c for c in self.calls if c[0] != "GET"]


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
    t("...ending with the planner's marker", True, posted[0]["body"].endswith("<!-- crew-planner P-2 -->"))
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
    t("needs-you-approve-of-a-number-is-refused", 400, queue.approve("planner", "12", "dan")[0])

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
    t("items-monday-after-the-hour", ["digest:2026-W51", "plan:2026-12-14", "request:1", "esc:acme/a#3 2026-12-14T08:00:00Z"], keys(its))
    t("...an escalation's body is cut", 4000, len(its[-1]["body"]))
    t("items-before-the-hour-owe-no-plan", ["request:1", "esc:acme/a#3 2026-12-14T08:00:00Z"],
      keys(plans.items(S2, REPOS, hour=6, now=mon_5, gh=hg, token_of=token)))
    t("items-a-digest-still-owed-on-tuesday", ["digest:2026-W51", "request:1", "esc:acme/a#3 2026-12-14T08:00:00Z"],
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

    # --- the MCP server and the engine agree ------------------------------------------------
    for s in ("fine", "two\nlines", "crew-action: x", "  CREW-ACTION : y", "<!-- crew-x -->", "a\x1bb", "x" * 301, "", "\ud800"):
        t("text-rule-agrees: %r" % s[:12], plans.text_problem(s, "x", 300, True), mcp.text_problem(s, "x", 300, True))
    for k in ("SUMMARY_MAX", "WHY_MAX", "PLAN_BODY_MAX", "COMMENT_MAX", "ANSWER_MAX", "TITLE_MAX", "READ_MAX",
              "PLAN_ITEMS_MAX", "ITEM_REFS_MAX", "OPTIONS_MIN", "OPTIONS_MAX", "PRIORITIES", "STATUSES"):
        t("bound-agrees: %s" % k, getattr(plans, k), getattr(mcp, k))
    t("the-server-s-act-classes-are-the-engine-s", set(plans.CLASSES), set(mcp.ACT_CLASS.values()))
finally:
    shutil.rmtree(TMP, ignore_errors=True)

print("plans: passed %d, failed %d" % (passed, len(failures)))
sys.exit(1 if failures else 0)
