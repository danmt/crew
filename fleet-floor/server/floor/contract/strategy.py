"""The review-strategy interface (#1085, L0-frame §7.2), and the day-one
default with its caps. No behaviour: L4 implements `next`.

A strategy is a pure function over a read-only view of one job: given what
has happened, the next step, or an escalation. A job copies the resolved
strategy (name, version, params) when it opens and keeps it (I8), so a
fleet that swaps its strategy changes only new jobs, and metrics across
strategies stay comparable.

AUTO_MERGE is not a param: it stays a fleet.conf authority switch (D3).
"""

from dataclasses import dataclass, field

# split-final v1: frame -> plan -> signoff -> build -> pr -> ci -> inspect ->
# verify -> (fix -> verify)* -> final-inspect -> (fix -> verify)? -> gate ->
# merge-card | auto-merge. A repeat is the strategy's to decide (`next`),
# not a second entry in the list.
SPLIT_FINAL_STAGES = ("frame", "plan", "signoff", "build", "pr", "ci", "inspect", "verify", "fix",
                      "final-inspect", "gate", "merge-card", "auto-merge")

SPLIT_FINAL_CAPS = {
    "plan_rounds": 2,               # past it: split or reshape (the architect's split-propose)
    "fix_rounds": 3,                # past it: the architect's cap-review, then the maintainer's cap-decide
    "final_passes": 1,
    "final_extra_rounds": 1,        # after confirmed Medium+ at the final pass; forensics checks, no second pass
    "same_finding_back": 2,         # the same finding back after fixed: to the architect
    "dispute_exchanges": 1,         # then architect -> planner -> human
    "lows_block": False,            # Lows go to the maintainer as follow-ups (Q8)
    "unproven_blocks": False,       # #995
    "inspector_final_pass": True,   # D6
}


@dataclass(frozen=True)
class Strategy:
    name: str
    version: int
    params: dict = field(default_factory=dict)
    stages: tuple = ()

    @property
    def caps(self):
        return dict(self.params)

    def next(self, view):
        """The next Step for the job VIEW, or an Escalation. L4's."""
        raise NotImplementedError("strategy %s v%d: next() is L4's (L0 declares the interface only)"
                                  % (self.name, self.version))


STRATEGIES = {
    ("split-final", 1): Strategy("split-final", 1, dict(SPLIT_FINAL_CAPS), SPLIT_FINAL_STAGES),
}

DEFAULT = ("split-final", 1)


def default():
    return STRATEGIES[DEFAULT]
