#!/usr/bin/env python3
"""The bus type `ask` (#1016), offline.

Covered: the registry's two new forms (a `via` tuple, a `check`) and the old
form unchanged; who may send an ask (the judgment roles, from a box or a
role service's own stream; a builder never); the strict check (every field
bounded, options 2-3 with distinct ids, recommended and default among them,
expires a time in the window, a default only with an expires, no control or
format character, no field the type does not name); the `open` reply on
accept; Needs you's items (member text marked untrusted, fenced in
`markdown`); the answer (an option or the operator's words, recorded with
who and when, delivered as `<id>.answer`, refused twice, refused for an
option the ask does not offer, both or neither, text too long); `crew queue
answer`; expiry (a default applied once, no default left open, not before
its time, never after an answer); the race between a person and the
expiry, exactly one answer each time; maintain's OWN_SERVICE.
"""

import json
import os
import shutil
import sqlite3
import sys
import tempfile
import threading
import time

TMP = tempfile.mkdtemp(prefix="crew-ask-test.")
os.environ["CREW_ENGINE_DIR"] = os.path.join(TMP, "state", "engine")
os.environ["CREW_HOST_STATE_DIR"] = os.path.join(TMP, "state")
os.environ["CREW_MAINTAIN_DIR"] = os.path.join(TMP, "state", "maintain")
os.environ["CREW_CONFIG_DIR"] = os.path.join(TMP, "fleets", "site")
os.environ["CREW_FLEETS_DIR"] = os.path.join(TMP, "fleets")
os.environ["CREW_ETC_DIR"] = os.path.join(TMP, "etc")
STORE = os.path.join(TMP, "fleet.sqlite")
os.environ["CREW_FLOOR_STORE"] = STORE
os.environ["CREW_GITHUB_API"] = "http://127.0.0.1:9"
d = os.path.join(TMP, "fleets", "site")
os.makedirs(d)
with open(os.path.join(d, "fleet.roster"), "w") as f:
    f.write("m1 claude maintainer\nb1 claude builder\n")
open(os.path.join(d, "fleet.conf"), "w").close()
with open(os.path.join(d, "repos.txt"), "w") as f:
    f.write("acme/site\n")

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "server"))
from floor import ask, bus, maintain, queue, store  # noqa: E402

failures = []
passed = 0


def t(name, want, got):
    global passed
    if want == got:
        passed += 1
        print("ok   ask: " + name)
    else:
        failures.append(name)
        print("FAIL ask: %s  — expected [%r] got [%r]" % (name, want, got))


NOW = time.time()
SOON = time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime(NOW + 3600))
OPTS = [{"id": "a", "label": "Slice 3", "consequence": "slice 5 waits a week"},
        {"id": "b", "label": "Slice 5", "consequence": "slice 3 is re-drafted"}]


def msg(**kw):
    m = {"type": "ask", "id": "x", "posted_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(NOW)),
         "repo": "acme/site", "ref": "issue/12",
         "context": "Two slices both claim the auth refactor.", "question": "Which slice keeps it?",
         "options": OPTS, "recommended": "a", "why": "Slice 3 is already half built."}
    m.update(kw)
    return {k: v for k, v in m.items() if v is not None}


def raw(m):
    return json.dumps(m).encode()


def judged(m, roles=("maintainer",), via="box"):
    return bus.judge(raw(m), list(roles), via=via)[1:]


# --- the registry ------------------------------------------------------------
bus.TYPES.clear()
bus.register_type("one-box", ["maintainer"])
bus.register_type("one-svc", ["maintainer"], via="service")
bus.register_type("both", ["maintainer"], via=("box", "service"))
t("a single via still reads as before", ("box",), bus.vias_of(bus.TYPES["one-box"]))
t("a box-only type refuses a service stream",
  "rejected", bus.judge(b'{"type":"one-box"}', ["maintainer"], via="service")[1])
t("a service-only type refuses a box stream",
  "rejected", bus.judge(b'{"type":"one-svc"}', ["maintainer"], via="box")[1])
t("a tuple via takes a box stream", "accepted", bus.judge(b'{"type":"both"}', ["maintainer"], via="box")[1])
t("a tuple via takes a service stream", "accepted", bus.judge(b'{"type":"both"}', ["maintainer"], via="service")[1])
try:
    bus.register_type("bad", ["x"], via=("box", "carrier-pigeon"))
    t("an unknown via is refused at registration", "ValueError", "registered")
except ValueError:
    t("an unknown via is refused at registration", "ValueError", "ValueError")


def boom(m):
    raise RuntimeError("nope")


bus.register_type("checked-raises", ["maintainer"], check=boom)
bus.register_type("checked-false", ["maintainer"], check=lambda m: False)
bus.register_type("checked-why", ["maintainer"], check=lambda m: "no good")
bus.register_type("checked-ok", ["maintainer"], check=lambda m: None)
bus.register_type("checked-true", ["maintainer"], check=lambda m: True)
bus.register_type("checked-empty", ["maintainer"], check=lambda m: "")
bus.register_type("checked-zero", ["maintainer"], check=lambda m: 0)
t("a check that answers True passes", "accepted", bus.judge(b'{"type":"checked-true"}', ["maintainer"])[1])
t("a check that answers an empty reason rejects", ("rejected", "'checked-empty' failed its check"),
  bus.judge(b'{"type":"checked-empty"}', ["maintainer"])[1:])
t("a check that answers 0 rejects", ("rejected", "'checked-zero' failed its check"),
  bus.judge(b'{"type":"checked-zero"}', ["maintainer"])[1:])
t("a check that raises is a rejection, never a crash",
  ("rejected", "'checked-raises' could not be checked: RuntimeError"),
  bus.judge(b'{"type":"checked-raises"}', ["maintainer"])[1:])
t("a check that answers False is a rejection", ("rejected", "'checked-false' failed its check"),
  bus.judge(b'{"type":"checked-false"}', ["maintainer"])[1:])
t("a check's reason is the rejection's", ("rejected", "no good"), bus.judge(b'{"type":"checked-why"}', ["maintainer"])[1:])
t("a check that passes accepts", ("accepted", ""), bus.judge(b'{"type":"checked-ok"}', ["maintainer"])[1:])
# Collected whole: a raising check is stored, rejected, and owes its reply.
v, why, new = bus.collect("m1", "chk.1", b'{"type":"checked-raises"}', roles=["maintainer"])
t("a raising check is stored as a rejection with a reply", ("rejected", 1),
  (v, len([r for r in bus.owed_replies("m1") if r[0] == "chk.1.reply"])))
bus.TYPES.clear()

# --- who may ask ---------------------------------------------------------------
ask.register()
t("ask is registered from a box or a service stream", ("box", "service"), bus.vias_of(bus.TYPES["ask"]))
for role in ("planner", "sentinel", "mechanic", "maintainer", "triage", "quarantine"):
    t("%s may ask" % role, ("accepted", ""), judged(msg(), roles=(role,)))
t("a builder may not ask", "rejected", judged(msg(), roles=("builder",))[0])
t("a reviewer may not ask", "rejected", judged(msg(), roles=("reviewer",))[0])
t("the mechanic service may ask", ("accepted", ""), judged(msg(), roles=("mechanic",), via="service"))
t("a role the roster joins with builder still may", ("accepted", ""), judged(msg(), roles=("builder", "triage")))

# --- the check -------------------------------------------------------------------
def reason(**kw):
    return judged(msg(**kw))[1]


t("a well-formed ask passes", "", reason())
t("a full ask with expires and default passes", "", reason(expires=SOON, default="b"))
t("a missing field is refused", "'ask' requires why", judged({k: v for k, v in msg().items() if k != "why"})[1])
t("one option is too few", "options must be a list of 2 to 3 entries", reason(options=OPTS[:1]))
t("four options are too many", "options must be a list of 2 to 3 entries",
  reason(options=OPTS + [dict(OPTS[0], id="c"), dict(OPTS[0], id="d")]))
t("three options are fine", "", reason(options=OPTS + [dict(OPTS[0], id="c")]))
t("options must be a list", "options must be a list of 2 to 3 entries", reason(options="a,b"))
t("option ids are distinct", "option ids must be distinct ('a' twice)", reason(options=[OPTS[0], OPTS[0]]))
t("an option has exactly its three fields", "option 2 must be exactly {id, label, consequence}",
  reason(options=[OPTS[0], dict(OPTS[1], extra="x")]))
t("an option id is a short slug", True, reason(options=[OPTS[0], dict(OPTS[1], id="B C")]).startswith("option 2's id"))
t("recommended must be an option", "recommended must be one of the option ids (a, b)", reason(recommended="c"))
t("default must be an option", "default must be one of the option ids (a, b)", reason(expires=SOON, default="z"))
t("a default needs an expires", True, reason(default="a").startswith("a default needs an expires"))
t("an expires alone is fine (no default: it stays open)", "", reason(expires=SOON))
t("expires is a time", "expires must be a time, YYYY-MM-DDTHH:MMZ", reason(expires="tomorrow"))
t("expires is not before the ask was posted", "expires must be within 30 days after the ask was posted",
  reason(expires=time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime(NOW - 60))))
t("expires is not past the window", "expires must be within 30 days after the ask was posted",
  reason(expires=time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime(NOW + 31 * 86400))))
t("the question is bounded", "question is 201 characters; at most 200", reason(question="q" * 201))
t("the question is one line", "question is at most 1 line", reason(question="a\nb"))
t("the context may be two lines", "", reason(context="one\ntwo"))
t("the context may not be three", "context is at most 2 lines", reason(context="one\ntwo\nthree"))
t("a label is bounded", True, reason(options=[OPTS[0], dict(OPTS[1], label="l" * 61)]).startswith("option b: label is 61"))
t("a consequence is one line", "option b: consequence is at most 1 line",
  reason(options=[OPTS[0], dict(OPTS[1], consequence="x\ny")]))
t("an empty why is refused", "why must be non-empty text", reason(why="  "))
t("a control character is refused", "option a: label may not carry a control or format character (U+001B)",
  reason(options=[dict(OPTS[0], label="\x1b[31mred"), OPTS[1]]))
t("a bidi override is refused", "why may not carry a control or format character (U+202E)", reason(why="ok‮ko"))
t("a field the type does not name is refused", "ask takes no 'action'", reason(action="merge"))
t("an odd key is quoted safely in the reason", "ask takes no '\\x1b'", reason(**{"\x1b": 1}))
t("a sender-like field is ignored, not refused", "", reason(sender="r1", role="mechanic"))
t("a ref is one line", "ref is at most 1 line", reason(ref="issue/1\nfoo"))
t("a repo is owner/name", "repo must be owner/name", reason(repo="not a repo"))
# expires is measured from the member's posted_at, with the box's clock
# allowed SKEW_S ahead of the host's.
def iso_s(at):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(at))


def iso_m(at):
    return time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime(at))


t("an ask that expired before it arrived is refused, never defaulted", "expires must be at least 15 minutes after the host reads the ask",
  reason(posted_at=iso_s(NOW - 40 * 86400), expires=iso_m(NOW - 35 * 86400), default="a"))
t("a backdated posted_at cannot make an ask lapse on the next tick",
  "expires must be at least 15 minutes after the host reads the ask",
  reason(posted_at=iso_s(NOW - 86400), expires=iso_m(NOW + 300), default="a"))
t("an expires 15 minutes out on the host's clock is enough", "",
  reason(posted_at=iso_s(NOW - 86400), expires=iso_m(NOW + 20 * 60), default="a"))
t("...measured from posted_at, not from when the host read it", "expires must be within 30 days after the ask was posted",
  reason(posted_at=iso_s(NOW - 40 * 86400), expires=iso_m(NOW + 3600)))
t("a posted_at a little ahead (clock skew) is believed", "",
  reason(posted_at=iso_s(NOW + 300), expires=iso_m(NOW + 3600)))
t("a posted_at far ahead of the host is not", True,
  reason(posted_at=iso_s(NOW + 3 * 3600), expires=iso_m(NOW + 4 * 3600)).startswith("posted_at must be a time"))
t("a malformed posted_at is refused with an expires", True,
  reason(posted_at="yesterday", expires=SOON).startswith("posted_at must be a time"))
t("no posted_at reads as now", "", reason(posted_at=None, expires=SOON))

# --- collected: stored, open, and told so ------------------------------------------
def post(box, mid, roles=("maintainer",), **kw):
    v, why, new = bus.collect(box, mid, raw(msg(id=mid, **kw)), roles=list(roles))
    if v == "accepted" and new:
        ask.on_message(box, "ask", msg(id=mid, **kw), mid)
    return v, why


t("an ask is accepted and stored", ("accepted", ""), post("m1", "q1"))
reply = dict(bus.owed_replies("m1")).get("q1.reply")
t("an accepted ask is told it is open", ("q1", "open"), (json.loads(reply)["re"], json.loads(reply)["outcome"]))
t("a refused ask is told why", "rejected",
  (post("b1", "q-builder", roles=("builder",)), json.loads(dict(bus.owed_replies("b1"))["q-builder.reply"])["outcome"])[1])
t("on_message is not every type's", False, ask.on_message("m1", "rerun", {}, "zz"))
t("maintain does not run a pass for an ask", True, "ask" in maintain.OWN_SERVICE)
# The host died between storing the ask and admitting it: no `open` reply.
bus.collect("m9", "lost1", raw(msg(id="lost1")), roles=["maintainer"])
t("an ask stored but never admitted owes nothing yet", None, dict(bus.owed_replies("m9")).get("lost1.reply"))
t("...is not in Needs you", False, any(i["ref"] == "m9:lost1" for i in ask.needs_items()))
t("...cannot be answered", 404, ask.answer("m9:lost1", "dan", option="a")[0])
t("...says it is pending", "pending", ask.state("m9:lost1"))
t("recover admits it at the floor's start", 1, ask.recover())
t("...with its open reply", "open", json.loads(dict(bus.owed_replies("m9"))["lost1.reply"])["outcome"])
t("recover admits nothing twice", 0, ask.recover())
t("admit is once", None, ask.admit("m9", "lost1"))

# At most OPEN_MAX open asks per member: one more is refused, with a reply.
for n in range(ask.OPEN_MAX):
    post("cap", "c%d" % n)
post("cap", "c-over")
over = json.loads(dict(bus.owed_replies("cap"))["c-over.reply"])
t("one ask past the cap is refused with a reply saying why", ("refused", True),
  (over["outcome"], "%d open asks" % ask.OPEN_MAX in over["reason"]))
t("a refused-for-the-cap ask is not in Needs you", False, any(i["ref"] == "cap:c-over" for i in ask.needs_items()))
t("...and is never defaulted or answered", 409, ask.answer("cap:c-over", "dan", option="a")[0])
t("the cap counts only that member's asks", "open",
  (post("cap-other", "o1"), json.loads(dict(bus.owed_replies("cap-other"))["o1.reply"])["outcome"])[1])
# A sixth stored and not yet admitted is nobody's yet: recover refuses it,
# and nothing contradicts that refusal.
bus.collect("cap", "c-pending", raw(msg(id="c-pending", expires=SOON, default="a")), roles=["maintainer"])
t("a pending ask past the cap is not listed", False, any(i["ref"] == "cap:c-pending" for i in ask.needs_items()))
t("...nor answerable", 404, ask.answer("cap:c-pending", "dan", option="a")[0])
t("...nor defaulted", None, dict(ask.expire(now=NOW + 2 * 3600)).get("cap:c-pending"))
ask.recover()
t("...and recover refuses it, the one reply it ever gets", ("refused", None),
  (json.loads(dict(bus.owed_replies("cap"))["c-pending.reply"])["outcome"],
   dict(bus.owed_replies("cap")).get("c-pending.answer")))
ask.answer("cap:c0", "dan", option="a")
post("cap", "c-after")
t("an answered ask frees a place", "open", json.loads(dict(bus.owed_replies("cap"))["c-after.reply"])["outcome"])
for r in [x["ref"] for x in ask.needs_items() if x["from"] in ("cap", "cap-other", "m9")]:
    ask.answer(r, "dan", option="a")

# --- Needs you ---------------------------------------------------------------------
tricky = [dict(OPTS[0], label="```</details>@everyone"), OPTS[1]]
post("m1", "q2", options=tricky, expires=SOON, default="b")
items = ask.needs_items()
by = {i["ref"]: i for i in items}
t("Needs you lists every open ask", ["m1:q1", "m1:q2"], sorted(by))
i = by["m1:q2"]
t("an item is the ask's, to answer", ("ask", "ask", ["answer"], "Which slice keeps it?"),
  (i["source"], i["kind"], i["actions"], i["title"]))
t("an item says who asked", ("m1", "maintainer"), (i["from"], i["roles"]))
t("an item carries the ask, marked untrusted", (True, "```</details>@everyone", "b", SOON),
  (i["untrusted"], i["ask"]["options"][0]["label"], i["ask"]["default"], i["ask"]["expires"]))
t("an item not yet expired says so", False, i["expired"])
t("the member's text is named untrusted, the title with it", ["title", "ask", "markdown"], i["untrusted_fields"])
md = i["markdown"]
fence_line = md.split("\n")[2]
t("markdown fences the member's words longer than any backtick run in them", "````text", fence_line)
t("markdown closes its fence last", "````", md.rstrip().split("\n")[-1])
t("a refused ask is not in Needs you", False, any(r.endswith("q-builder") for r in by))

# --- the answer --------------------------------------------------------------------
st, body = ask.answer("m1:q1", "dan", option="b")
t("an option answers the ask", (200, "b", "dan", "operator"),
  (st, body["answer"]["option"], body["answer"]["by"], body["answer"]["how"]))
c = sqlite3.connect(STORE)
row = c.execute("SELECT kind, box, msg_id, verdict, payload FROM events WHERE kind='ask-answer' AND msg_id='q1'").fetchone()
t("the answer is in the event log, with who and when", ("ask-answer", "m1", "q1", "answered", "dan", "b"),
  row[:4] + (json.loads(row[4])["by"], json.loads(row[4])["option"]))
t("the answer has a time", True, bool(json.loads(row[4])["at"]))
ans = json.loads(dict(bus.owed_replies("m1"))["q1.answer"])
t("the answer is owed to the member's inbox", ("q1", "ask-answer", "b", "Slice 5", "dan", None),
  (ans["re"], ans["type"], ans["option"], ans["label"], ans["by"], ans["text"]))
t("an answered ask leaves Needs you", ["m1:q2"], [x["ref"] for x in ask.needs_items()])
st, body = ask.answer("m1:q1", "eve", option="a")
t("an ask is answered once", (409, "dan"), (st, (body.get("answer") or {}).get("by")))
t("the second answer is not recorded", 1,
  c.execute("SELECT COUNT(*) FROM events WHERE kind='ask-answer' AND msg_id='q1'").fetchone()[0])

post("m1", "q3")
t("an option the ask does not offer is refused", 400, ask.answer("m1:q3", "dan", option="c")[0])
t("both option and text is refused", 400, ask.answer("m1:q3", "dan", option="a", text="hm")[0])
t("neither is refused", 400, ask.answer("m1:q3", "dan")[0])
t("text is bounded", 400, ask.answer("m1:q3", "dan", text="w" * (ask.TEXT_MAX + 1))[0])
t("text that cannot fit the inbox is refused", 400, ask.answer("m1:q3", "dan", text="☃" * ask.TEXT_MAX)[0])
t("an unknown ask is 404", 404, ask.answer("m1:nope", "dan", option="a")[0])
t("a refused message is no ask", 404, ask.answer("b1:q-builder", "dan", option="a")[0])
t("a malformed ref is 400", 400, ask.answer("q3", "dan", option="a")[0])
t("nothing was recorded for q3 by those", 0,
  c.execute("SELECT COUNT(*) FROM events WHERE kind='ask-answer' AND msg_id='q3'").fetchone()[0])
st, body = ask.answer("m1:q3", "dan", text="Neither: fold both into slice 6.")
t("the operator's own words answer it", (200, None, "Neither: fold both into slice 6."),
  (st, body["answer"]["option"], body["answer"]["text"]))
t("the words reach the member as written", "Neither: fold both into slice 6.",
  json.loads(dict(bus.owed_replies("m1"))["q3.answer"])["text"])

# The reply cap is in UTF-8 bytes, not JSON escapes: 600 snowmen (1800 bytes)
# fit; escaped as \uXXXX they would not.
post("m1", "q5")
st, body = ask.answer("m1:q5", "dan", text="\u2603" * 600)
t("non-ASCII words up to the byte cap are answered", 200, st)
raw5 = dict(bus.owed_replies("m1"))["q5.answer"]
t("...and travel as UTF-8, within the reply cap", (True, True), ("\u2603" in raw5, bus.reply_fits(raw5)))
post("m1", "q6")
st, body = ask.answer("m1:q6", "dan", text="\u2603" * 700)
t("words past the byte cap are refused, naming the real limit", (400, True),
  (st, "at most %d" % bus.REPLY_MAX_BYTES in body["error"]))
# An item's fleet names the store it is in.
t("an answer for another fleet's store finds no ask", 404, ask.answer("m1:q6", "dan", option="a",
                                                                     paths=[("site", STORE)], fleet="other")[0])
t("an answer for its own fleet finds it", 200, ask.answer("m1:q6", "dan", option="a", paths=[("site", STORE)],
                                                          fleet="site")[0])
# admit() on an ask that already has an answer leaves it as it stands.
bus.collect("m9", "pre-answered", raw(msg(id="pre-answered")), roles=["maintainer"])
_c = store.connect(STORE)
_c.execute("INSERT INTO events(at, kind, box, roles, msg_id, type, verdict, reason, payload)"
           " VALUES('2026-12-12T00:00:00Z', 'ask-answer', 'm9', NULL, 'pre-answered', 'ask', 'answered', NULL, '{}')")
_c.close()
t("admit on an answered ask sends nothing", (None, None),
  (ask.admit("m9", "pre-answered"), dict(bus.owed_replies("m9")).get("pre-answered.reply")))
t("...and its state is answered", "answered", ask.state("m9:pre-answered"))

# Dismiss is not an ask's: today's page draws it for any action it does not know.
post("m1", "q7")
st, body = queue.dismiss("m1:q7", "dan")
t("dismissing an ask is a clear 400 pointing at the answer", (400, True),
  (st, "crew queue answer m1:q7" in body["error"]))
t("...and nothing was answered", True, any(x["ref"] == "m1:q7" for x in ask.needs_items()))
ask.answer("m1:q7", "dan", option="a")
st, body = queue.dismiss("m1:q7", "dan")
t("dismissing an answered ask says so", (400, "m1:q7 is an ask that was already answered"), (st, body["error"]))

# The answer route on a store newer than this crew: 503, never a dead request.
_answer = ask.answer


def newer_store(*a, **k):
    raise SystemExit("store.py: the store is schema 9; this crew reads up to 2 — upgrade crew")


ask.answer = newer_store
st, body = queue.answer("m1:q7", "dan", option="a")
ask.answer = _answer
t("an answer on a store this crew cannot open is 503", (503, True), (st, "schema 9" in body["error"]))

# crew --fleet X queue answer: that fleet's store only.
post("m1", "q9")
os.environ["CREW_QUEUE_FLEET"] = "elsewhere"
t("crew --fleet another queue answer finds no ask", 1, queue.main(["answer", "m1:q9", "--option", "a"]))
os.environ["CREW_QUEUE_FLEET"] = ""
t("...without a fleet it does", 0, queue.main(["answer", "m1:q9", "--option", "a"]))

# Needs you survives a store it cannot read (a store newer than this crew).
saved = (queue.host_planner.snapshot, queue._chair_home, queue._state_dir, queue._cli_json, ask.needs_items)
queue.host_planner.snapshot = lambda *a, **k: {}
queue._chair_home = lambda c: None
queue._state_dir = lambda: ""
queue._cli_json = lambda a: None


def newer(*a, **k):
    raise SystemExit("store.py: the store is schema 9; this crew reads up to 2 — upgrade crew")


ask.needs_items = newer
try:
    snap = queue.snapshot()
    t("a store newer than this crew is an error line, never a dead Needs you", True,
      any(e.startswith("ask: SystemExit") for e in snap["errors"]))
except SystemExit:
    t("a store newer than this crew is an error line, never a dead Needs you", True, False)
ask.needs_items = saved[4]
queue.host_planner.snapshot, queue._chair_home, queue._state_dir, queue._cli_json = saved[:4]

# crew queue's text shows an ask's option ids, the recommended one marked.
import contextlib  # noqa: E402
import io  # noqa: E402
post("m1", "q8")
queue.host_planner.snapshot = lambda *a, **k: {}
queue._chair_home = lambda c: None
queue._state_dir = lambda: ""
queue._cli_json = lambda a: None
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    queue.main([])
queue.host_planner.snapshot, queue._chair_home, queue._state_dir, queue._cli_json = saved[:4]
t("crew queue lists an ask's options, the recommended one marked", True,
  "options: a (recommended), b" in buf.getvalue())
ask.answer("m1:q8", "dan", option="a")

# crew queue answer: the CLI's face.
post("m1", "q4")
os.environ["CREW_ACTOR"] = "cli-op"
t("crew queue answer answers", 0, queue.main(["answer", "m1:q4", "--option", "a"]))
t("crew queue answer records the actor", "cli-op", json.loads(dict(bus.owed_replies("m1"))["q4.answer"])["by"])
t("crew queue answer twice is refused", 1, queue.main(["answer", "m1:q4", "--option", "a"]))
t("crew queue answer wants one of --option or --text", 2, queue.main(["answer", "m1:q4"]))
t("queue.answer is ask.answer", 404, queue.answer("m1:none", "x", option="a")[0])

# --- expiry ------------------------------------------------------------------------
LATER = NOW + 2 * 3600
post("m1", "e1", expires=SOON, default="b")
post("m1", "e2", expires=SOON)
post("m1", "e3", expires=time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime(NOW + 5 * 3600)), default="a")
t("nothing expires before its time", [], [r for r, _ in ask.expire(now=NOW) if r.startswith("m1:e")])
t("a dry pass changes nothing", ["m1:e1", "m1:q2"], sorted(r for r, _ in ask.expire(now=LATER, dry=True)))
t("...and says so", 0, c.execute("SELECT COUNT(*) FROM events WHERE kind='ask-answer' AND msg_id='e1'").fetchone()[0])
done = dict(ask.expire(now=LATER))
t("a past ask with a default is answered with it", "defaulted to b", done.get("m1:e1"))
t("an ask with no default is not touched", None, done.get("m1:e2"))
t("one not yet due is not touched", None, done.get("m1:e3"))
e1 = json.loads(dict(bus.owed_replies("m1"))["e1.answer"])
t("the default reaches the member, by default, on expiry", ("b", "default", "expired"), (e1["option"], e1["by"], e1["how"]))
t("the default is recorded as defaulted", "defaulted",
  c.execute("SELECT verdict FROM events WHERE kind='ask-answer' AND msg_id='e1'").fetchone()[0])
t("a default is never applied twice", {}, {r: w for r, w in ask.expire(now=LATER) if r == "m1:e1"})
t("still one answer for it", 1, c.execute("SELECT COUNT(*) FROM events WHERE kind='ask-answer' AND msg_id='e1'").fetchone()[0])
open_now = {x["ref"]: x for x in ask.needs_items(now=LATER)}
t("an expired ask with no default stays open, marked expired", True, open_now["m1:e2"]["expired"])
t("an answered ask is not defaulted after", 409, ask.answer("m1:e1", "dan", option="a")[0])
st, _ = ask.answer("m1:e3", "dan", option="b")
t("answered before its expiry, a default never lands", (200, {}),
  (st, {r: w for r, w in ask.expire(now=NOW + 6 * 3600) if r == "m1:e3"}))
t("the person's answer stands", "dan", json.loads(dict(bus.owed_replies("m1"))["e3.answer"])["by"])

# The race: a person and the tick at the same moment, many times. Exactly one
# answer each time, and exactly one `.answer` owed.
wins = {"operator": 0, "default": 0}
bad = 0
for n in range(20):
    mid = "race%d" % n
    post("m1", mid, expires=SOON, default="a")
    go = threading.Barrier(2)
    res = {}

    def person():
        go.wait()
        res["p"] = ask.answer("m1:" + mid, "dan", option="b")[0]

    def tick():
        go.wait()
        res["t"] = dict(ask.expire(now=LATER)).get("m1:" + mid)

    th = [threading.Thread(target=person), threading.Thread(target=tick)]
    for x in th:
        x.start()
    for x in th:
        x.join()
    rows = c.execute("SELECT COUNT(*) FROM events WHERE kind='ask-answer' AND msg_id=?", (mid,)).fetchone()[0]
    owed = c.execute("SELECT COUNT(*) FROM bus_replies WHERE name=?", (mid + ".answer",)).fetchone()[0]
    who = json.loads(dict(bus.owed_replies("m1"))[mid + ".answer"])["by"]
    consistent = (res["p"] == 200 and who == "dan" and res["t"] in (None, "already answered")) or \
                 (res["p"] == 409 and who == "default" and res["t"] == "defaulted to a")
    if rows != 1 or owed != 1 or not consistent:
        bad += 1
    wins["operator" if who == "dan" else "default"] += 1
t("a person and the tick racing: one answer each time, and the loser told", 0, bad)

# --- the host tick's door ------------------------------------------------------------
post("m1", "cli1", expires=SOON, default="a")
import subprocess  # noqa: E402
env = dict(os.environ)
env.pop("CREW_FLOOR_STORE")
p = subprocess.run([sys.executable, os.path.join(HERE, "..", "server", "floor", "ask.py"), "expire",
                    "--store", "site=" + STORE], capture_output=True, text=True, env=env)
t("ask.py expire runs from the tick, and nothing is due yet", (0, ""), (p.returncode, p.stdout))
p = subprocess.run([sys.executable, os.path.join(HERE, "..", "server", "floor", "ask.py"), "expire",
                    "--store", "site=" + os.path.join(TMP, "absent.sqlite")], capture_output=True, text=True, env=env)
t("a named store that is not there is no store, never every store", (0, ""), (p.returncode, p.stdout))
t("ask.py wants a verb", 2, subprocess.run([sys.executable, os.path.join(HERE, "..", "server", "floor", "ask.py")],
                                           capture_output=True, env=env).returncode)

c.close()
shutil.rmtree(TMP, ignore_errors=True)
print("ask: passed %d, failed %d" % (passed, len(failures)))
sys.exit(1 if failures else 0)
