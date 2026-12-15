"""The bus message types of the day-one contract (#1085, L0-frame §4).

MESSAGES: role -> engine. Each Spec names the roles that send it, the
stream it arrives on, its required and optional fields, a bound for every
field, and the reply it gets: `standard` (the bus's own accepted/rejected
reply) or `outcome` (a request answered granted or refused, with why).

NOTICES: engine -> role, over the bus's reply path, so each one fits
REPLY_MAX_BYTES at the maximum of every bound.

Nothing here is registered with the bus. A lane registers its types through
floor/areas.py (`reg.bus_type(name, check, live=True)`), which reads the
senders, the stream and the required fields from here, so they cannot drift.

Rules the test holds (fleet-floor/test/contract.py, M1-M6):
- A type name is `[a-z0-9-]` only; crew-post.sh refuses anything else.
- No field claims an identity (bus.SENDER_FIELDS): the sender is the
  stream (I4). A message names a fleet by its name, never by a fleet_uid;
  only the engine resolves one.
- No type is an operator's act (I6): goals, approvals, rulings, merge
  presses, strategy and capacity are set through the API or the CLI only.
- Every field is bounded, and the bounds of a whole message add up to less
  than the bus's MAX_BYTES (64 KiB). A work order's pack never rides the
  bus: it is staged into the box, and the notice carries its sha256 (§4.3).

A bound is the most bytes the field's value takes as JSON-encoded UTF-8,
which is what the bus counts:
    ("id", n)        a system id (`i-42`), at most n bytes
    ("name", n)      a fleet or box name
    ("str", n)       text
    ("hex", n)       a digest or a commit sha
    ("enum", vals)   one of the closed set VALS
    ("bool",)        true or false
    ("int", max)     0..max
    ("list", n, b)   at most n items, each bounded by B
    ("obj", n)       a JSON object, at most n bytes
"""

from dataclasses import dataclass, field

# The bus's ceilings (bus.MAX_BYTES, bus.REPLY_MAX_BYTES), copied so this
# package imports nothing of the floor's; the test holds them equal.
MAX_BYTES = 65536
REPLY_MAX_BYTES = 2048
# What a message carries beyond its fields: its type, its msg_id and its
# punctuation.
OVERHEAD_BYTES = 256

ID = ("id", 64)
SHA = ("hex", 64)
PRIORITY = ("enum", ("attention", "normal", "low"))
ORD = ("int", 10 ** 9)
WHY = ("str", 2048)


@dataclass(frozen=True)
class Spec:
    senders: frozenset
    via: tuple
    required: tuple
    optional: tuple = ()
    bounds: dict = field(default_factory=dict)
    reply: str = "standard"


def _spec(senders, via, required, optional=(), reply="standard", **bounds):
    return Spec(frozenset(senders), tuple(via), tuple(required), tuple(optional), dict(bounds), reply)


SVC = ("service",)
BOX = ("box",)
BOTH = ("box", "service")

MESSAGES = {
    # The board (L7, L2).
    "item-want": _spec({"maintainer"}, SVC, ("goal", "intent"), ("priority",),
                       goal=ID, intent=("str", 4096), priority=PRIORITY),
    "item-write": _spec({"triage"}, SVC, ("title", "body", "acceptance", "out_of_scope"), ("want", "goal", "parent"),
                        title=("str", 800), body=("str", 16384), acceptance=("str", 8192),
                        out_of_scope=("str", 8192), want=ID, goal=ID, parent=ID),
    "item-priority": _spec({"maintainer"}, SVC, ("item", "priority"), ("ord", "why"),
                           item=ID, priority=PRIORITY, ord=ORD, why=WHY),
    "frame": _spec({"architect"}, SVC, ("item", "invariants", "areas", "risks", "tables"), ("split",),
                   item=ID, invariants=("str", 8192), areas=("str", 4096), risks=("str", 8192),
                   tables=("str", 12288), split=("list", 8, ("str", 800))),
    # Leases (L2; #1068).
    "lease-request": _spec({"builder", "forensics"}, BOX, ("subject_kind", "subject"), reply="outcome",
                           subject_kind=("enum", ("item", "case")), subject=ID),
    "lease-renew": _spec({"builder", "forensics"}, BOX, ("lease",), reply="outcome", lease=ID),
    "lease-release": _spec({"builder", "forensics"}, BOX, ("lease", "reason"), ("note",),
                           lease=ID, reason=("enum", ("done", "given-up")), note=WHY),
    # A job (L4).
    "plan": _spec({"builder"}, BOX, ("job", "round", "body"), job=ID, round=ID, body=("str", 32768)),
    "plan-signoff": _spec({"architect"}, SVC, ("job", "round", "result"), ("notes",),
                          job=ID, round=ID, result=("enum", ("approve", "revise")), notes=("str", 8192)),
    "ready": _spec({"builder"}, BOX, ("job", "head", "branch"), job=ID, head=SHA, branch=("str", 256)),
    "findings": _spec({"inspector"}, SVC, ("job", "head", "pass", "candidates", "triggers"),
                      **{"job": ID, "head": SHA, "pass": ("enum", ("full", "final")),
                         "candidates": ("list", 50, ("obj", 1100)), "triggers": ("list", 20, ("str", 128))}),
    "verdict": _spec({"forensics"}, BOX, ("job", "round", "head", "finding", "outcome", "severity", "evidence"),
                     ("evidence_ref", "preflight"),
                     job=ID, round=ID, head=SHA, finding=ID, outcome=("enum", ("confirmed", "refuted", "unproven")),
                     severity=("enum", ("high", "medium", "low")), evidence=("str", 16384),
                     evidence_ref=("str", 512), preflight=("str", 4096)),
    "round-done": _spec({"forensics"}, BOX, ("job", "round", "head", "clean", "preflight"),
                        job=ID, round=ID, head=SHA, clean=("bool",), preflight=("str", 4096)),
    "fixed": _spec({"builder"}, BOX, ("job", "head", "findings"), ("note",),
                   job=ID, head=SHA, findings=("list", 50, ID), note=WHY),
    "dispute": _spec({"builder"}, BOX, ("finding", "position"), finding=ID, position=("str", 8192)),
    # Splits (L7, L8).
    "split-propose": _spec({"architect", "builder"}, BOTH, ("subject", "parts", "keeps_scope", "why"),
                           subject=ID, parts=("list", 8, ("obj", 2048)), keeps_scope=("bool",),
                           why=("str", 4096)),
    "split-write": _spec({"triage"}, SVC, ("proposal", "items"), proposal=ID, items=("list", 8, ("obj", 6144))),
    "split-decide": _spec({"maintainer"}, SVC, ("proposal", "result"), ("why",),
                          proposal=ID, result=("enum", ("approve", "reject")), why=WHY),
    # Caps and the escalation ladder (L4, L7).
    "cap-review": _spec({"architect"}, SVC, ("job", "frame_is_problem", "why"), ("reframe",),
                        job=ID, frame_is_problem=("bool",), why=("str", 4096), reframe=("str", 8192)),
    "cap-decide": _spec({"maintainer"}, SVC, ("job", "action"), ("why",),
                        job=ID, action=("enum", ("split", "park", "reassign")), why=WHY),
    "followup-place": _spec({"maintainer"}, SVC, ("proposal", "result"), ("priority", "ord"),
                            proposal=ID, result=("enum", ("backlog", "drop")), priority=PRIORITY, ord=ORD),
    "position": _spec({"architect", "maintainer", "builder"}, BOTH, ("escalation", "text"),
                      escalation=ID, text=("str", 8192)),
    "ruling-recommend": _spec({"planner"}, SVC, ("escalation", "decision", "why"),
                              escalation=ID, decision=("str", 4096), why=("str", 8192)),
    "blocked": _spec({"builder"}, BOX, ("job", "why"), job=ID, why=("str", 4096)),
    # The planner (L3).
    "goal-place": _spec({"planner"}, SVC, ("goal", "fleet", "note"), goal=ID, fleet=("name", 64), note=WHY),
    "capacity-plan": _spec({"planner"}, SVC, ("allotments",), ("why",),
                           allotments=("list", 32, ("obj", 256)), why=("str", 4096)),
    # Memory (L8): an invariant comes through a proposal, never written here.
    "memory-write": _spec({"architect"}, SVC, ("kind", "title", "body", "refs", "source"), ("entry",),
                          kind=("enum", ("code-map", "ruling", "trap", "open-thread")), title=("str", 800),
                          body=("str", 2048), refs=("list", 20, ("str", 512)), source=("str", 512), entry=ID),
    # Proposals: one primitive for rules, invariants, prompts, checks, memory,
    # splits and follow-ups.
    "proposal": _spec({"planner", "maintainer", "triage", "architect", "inspector", "builder", "forensics"}, BOTH,
                      ("target_kind", "target", "diff", "evidence"), ("cases",),
                      target_kind=("enum", ("rule", "invariant", "prompt", "check", "memory", "split", "followup")),
                      target=("str", 512), diff=("str", 32768), evidence=("str", 16384),
                      cases=("list", 16, ("str", 512))),
}
WORK_KINDS = ("triage", "frame", "plan", "signoff", "build", "fix", "inspect", "verify", "final-inspect", "maintain")

NOTICES = {
    "work-order": {"order": ID, "kind": ("enum", WORK_KINDS), "item": ID, "job": ID, "lease": ID,
                   "pack_sha256": SHA, "pack_bytes": ("int", 512 * 1024)},
    "wake": {"job": ID, "reason": ("enum", ("findings", "ci-red", "merged", "signoff", "operator", "cancelled"))},
    "lease-granted": {"lease": ID, "subject": ID, "holder_if_refused": ("name", 128), "until": ("str", 32)},
    "lease-refused": {"lease": ID, "subject": ID, "holder_if_refused": ("name", 128), "until": ("str", 32)},
    "lease-expired": {"lease": ID, "subject": ID, "holder_if_refused": ("name", 128), "until": ("str", 32)},
}
# A work order's pack: staged into the box, never on the bus; its notice
# names the digest the box checks.
PACK_MAX_BYTES = 512 * 1024

# Types today's code registers, kept unchanged and owned elsewhere: `ask`
# (L7 widens its roles through this contract), `rerun` (builder), the host
# services' `diagnosis` and `remedy`, and L1's `gh-read`, `push` and narrow
# GitHub writes (floor/ghwrite.py TOOLS).
GH_WRITES = ("pr-create", "pr-edit", "pr-ready", "pr-draft", "comment", "label-add", "label-rm",
             "review-request", "issue-claim")
KEPT = frozenset({"ask", "rerun", "diagnosis", "remedy", "gh-read", "push", *GH_WRITES})
# Registered today and deleted by its lane: L4 removes `merge-approved` with
# merge.py's ceremony gate.
LEGACY = frozenset({"merge-approved"})

# Operator acts (I6): never a bus type a role may send.
OPERATOR_ACTS = frozenset({"goal-add", "goal-edit", "goal-close", "proposal-approve", "proposal-reject",
                           "proposal-decide", "rule", "escalation-rule", "merge-press", "strategy-set",
                           "capacity-set"})

NAME_RE = r"\A[a-z0-9-]+\Z"


def max_bytes(bound):
    """The most bytes a value bounded by BOUND takes as JSON."""
    kind = bound[0]
    if kind in ("id", "name", "str", "hex", "obj"):
        return bound[1]
    if kind == "enum":
        return max(len(v.encode("utf-8")) + 2 for v in bound[1])
    if kind == "bool":
        return 5
    if kind == "int":
        return len(str(bound[1]))
    if kind == "list":
        return 2 + bound[1] * (max_bytes(bound[2]) + 1)
    raise ValueError("unknown bound %r" % (bound,))


def fields_max_bytes(bounds):
    """The most bytes an object with these bounded fields takes as JSON."""
    return 2 + sum(len(k.encode("utf-8")) + 4 + max_bytes(b) for k, b in bounds.items())


def message_max_bytes(name):
    return OVERHEAD_BYTES + fields_max_bytes(MESSAGES[name].bounds)


def notice_max_bytes(name):
    return OVERHEAD_BYTES + fields_max_bytes(NOTICES[name])
