"""The job record (#1085, #1052): one item from lease to merged, its stages and rounds. Not
floor/jobs.py (the operator's verb jobs), and not the feed kind `job` (the
host's job slot): its family is `work`. Lane L4.

L0 declares this area's shape only (floor/areas.py): its routes, not live; its
bus types, not registered; the event families it records. The lane makes
them live here, and only here."""

from floor import areas


def register(reg):
    reg.route("GET", "fleets/{fid}/jobs", areas.not_live, "fleet", mutating=False)
    reg.route("GET", "fleets/{fid}/jobs/{id}", areas.not_live, "fleet", mutating=False)
    reg.bus_type("plan")
    reg.bus_type("plan-signoff")
    reg.bus_type("ready")
    reg.bus_type("blocked")
    reg.bus_type("cap-review")
    reg.bus_type("cap-decide")
    reg.emits("work")
