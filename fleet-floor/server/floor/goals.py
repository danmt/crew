"""Goals (#1085): set by the operator through the API or the CLI only (I6), held at
host scope and placed in a fleet by the planner (QB). Lane L7.

L0 declares this area's shape only (floor/areas.py): its routes, not live; its
bus types, not registered; the event families it records. The lane makes
them live here, and only here."""

from floor import areas


def register(reg):
    reg.route("GET", "goals", areas.not_live, "host", mutating=False)
    reg.route("POST", "goals", areas.not_live, "host", mutating=True, guard="csrf")
    reg.route("GET", "goals/{id}", areas.not_live, "host", mutating=False)
    reg.route("PATCH", "goals/{id}", areas.not_live, "host", mutating=True, guard="csrf")
    reg.route("GET", "fleets/{fid}/goals", areas.not_live, "fleet", mutating=False)
    reg.emits("goal")
