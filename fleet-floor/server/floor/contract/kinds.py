"""The engine's event families (#1085, L0-frame §5): what it records, and
how a recorded row reads on /api/v1.

An engine write appends one `events` row in the transaction that changes
its projection: `kind` = the family, `type` = the op, `box` = the actor,
`msg_id` = a deterministic, never-NULL idempotency key. On /api/v1 the row
is an event of the feed kind with the family's name, its `payload.op` the
op, and its `subject` of the family's subject kind.

No family may take a feed kind the floor already emits (RESERVED_FEED,
floor/feed.py KINDS): `job` is the host's job slot, so the job record's
family is `work` (Q2). The test holds RESERVED_FEED equal to feed.KINDS.

Nothing emits these in L0. floor/feed.py still maps a store row inline;
lane L2c's C3 swaps feed.read_store to call feed_kind() below, which on
every row that exists today gives exactly the inline rule's answer.
"""

FAMILIES = {
    "goal": (("added", "edited", "placed", "closed"), "goal"),
    "board": (("created", "edited", "framed", "ready", "prioritized", "ordered", "split", "parked", "closed"), "item"),
    # granted = crew-world A22's claim.won, refused = claim.lost; refused
    # names the subject, the rest the lease. The payload carries both
    # members' member_uid.
    "lease": (("granted", "refused", "renewed", "released", "expired", "pr-held"), "lease"),
    "work": (("opened", "stage", "plan-round", "signoff", "order-issued", "order-done", "pr-opened", "ci",
              "round-opened", "round-closed", "cap-hit", "gate", "merge-card", "merged", "cancelled"), "job"),
    "finding": (("candidate", "routed", "fixed", "disputed", "followup"), "finding"),
    "verdict": (("confirmed", "refuted", "unproven"), "finding"),
    "proposal": (("proposed", "approved", "rejected", "withdrawn", "applied"), "proposal"),
    "memory": (("written", "stale", "verified", "compacted", "archived"), "memory"),
    "escalation": (("opened", "position", "recommended", "ruled", "withdrawn"), "escalation"),
    "capacity": (("allotted", "queued", "started"), "fleet"),
    "trail": (("posted", "failed"), "job"),
}

# The feed kinds the floor emits today (floor/feed.py KINDS), copied so this
# package imports nothing of the floor's.
RESERVED_FEED = ("unit", "queue", "alert", "job", "activity", "ask", "bus", "ci", "heartbeat", "reset")

# The store kinds today's bus and ask write (bus.collect, ask.answer).
LEGACY_STORE_KINDS = ("bus-message", "ask-answer")


def ops(family):
    return FAMILIES[family][0]


def subject_kind(family):
    return FAMILIES[family][1]


def feed_kind(store_kind, type_):
    """The /api/v1 kind of an `events` row of STORE_KIND and TYPE_.

    A family row reads as its family. Any other row reads as today's inline
    rule in feed.read_store says: `ask` for an ask or its answer, `bus` for
    everything else."""
    if store_kind in FAMILIES:
        return store_kind
    if type_ == "ask" or store_kind == "ask-answer":
        return "ask"
    return "bus"
