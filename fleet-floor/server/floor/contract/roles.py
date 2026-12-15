"""The role registry (#1085, L0-frame §7.1): every day-one role, its level,
its scope, how many of it a fleet or host runs, the stream its messages
arrive on, and the message types it sends.

The stream (`via`) is the sender's identity (bus.py, "the sender is the
stream"): `box` is a member's agent, `service` a role run as its own unix
user (services.py). A role sends only its own types (I5): `sends` here and
`messages.MESSAGES[t].senders` are two views of one relation, and
fleet-floor/test/contract.py holds them equal.

Nothing here is hireable. A role becomes hireable when its lane adds its
`shared/conf/roles/<role>.conf` (L0-frame decision 7); the test checks that
every such file names a role here or a legacy one.
"""

from dataclasses import dataclass

# The levels of #1085's chain: strategy (host), operations (one per fleet),
# tactics (N per fleet).
LEVELS = ("strategy", "operations", "tactics")
SCOPES = ("host", "fleet")
VIAS = ("box", "service")


@dataclass(frozen=True)
class Role:
    level: str
    scope: str
    count: str          # "1" or "N"
    via: str            # "box" or "service"
    sends: frozenset    # contract types (messages.MESSAGES) and kept types (messages.KEPT)


def _r(level, scope, count, via, *sends):
    return Role(level, scope, count, via, frozenset(sends))


# L1's narrow GitHub writes (floor/ghwrite.py TOOLS), sent by a builder
# through the host (#1024); kept, and owned by L1.
GH_WRITES = ("pr-create", "pr-edit", "pr-ready", "pr-draft", "comment", "label-add", "label-rm",
             "review-request", "issue-claim")

ROLES = {
    # Strategy: one each, on the host, as role services.
    "planner": _r("strategy", "host", "1", "service",
                  "goal-place", "capacity-plan", "ruling-recommend", "proposal", "ask"),
    "sentinel": _r("strategy", "host", "1", "service", "diagnosis", "ask"),
    "mechanic": _r("strategy", "host", "1", "service", "remedy", "ask"),
    # Operations: one each per fleet, as role services in the fleet's box
    # (operator ruling on Q5).
    "maintainer": _r("operations", "fleet", "1", "service",
                     "item-want", "item-priority", "split-decide", "cap-decide", "followup-place",
                     "position", "proposal", "ask"),
    "triage": _r("operations", "fleet", "1", "service", "item-write", "split-write", "proposal", "ask"),
    "architect": _r("operations", "fleet", "1", "service",
                    "frame", "plan-signoff", "split-propose", "cap-review", "memory-write", "position",
                    "proposal", "ask"),
    "inspector": _r("operations", "fleet", "1", "service", "findings", "proposal"),
    # Tactics: N per fleet, box members.
    "builder": _r("tactics", "fleet", "N", "box",
                  "lease-request", "lease-renew", "lease-release", "plan", "ready", "fixed", "dispute",
                  "split-propose", "blocked", "position", "proposal", "rerun", "push", "gh-read",
                  *GH_WRITES),
    "forensics": _r("tactics", "fleet", "N", "box",
                    "lease-request", "lease-renew", "lease-release", "verdict", "round-done", "proposal",
                    "gh-read"),
}

# Role names today's code still carries, accepted only until their lane
# deletes them: `reviewer` (L4), `quarantine` (later). The host chair's box
# role in ghread's and ask's lists is the string `planner`, which ROLES
# already holds (sign-off correction 6).
LEGACY = frozenset({"reviewer", "quarantine"})


def senders_of(mtype):
    """The roles that send MTYPE, as a sorted tuple."""
    return tuple(sorted(name for name, role in ROLES.items() if mtype in role.sends))


def roles_sending(via):
    """The roles whose messages arrive on stream VIA, as a sorted tuple."""
    return tuple(sorted(name for name, role in ROLES.items() if role.via == via))
