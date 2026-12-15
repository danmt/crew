"""Proposals (#1085): one primitive for rules, invariants, prompts, checks, memory,
splits and follow-ups; approved by the operator only (I6). Lane L7.

L0 declares this area's shape only (floor/areas.py): its routes, not live; its
bus types, not registered; the event families it records. The lane makes
them live here, and only here."""

from floor import areas


def register(reg):
    reg.route("GET", "fleets/{fid}/proposals", areas.not_live, "fleet", mutating=False)
    reg.route("POST", "fleets/{fid}/proposals", areas.not_live, "fleet", mutating=True, guard="csrf")
    reg.route("POST", "fleets/{fid}/proposals/{id}/decide", areas.not_live, "fleet", mutating=True, guard="csrf")
    reg.bus_type("proposal")
    reg.bus_type("split-propose")
    reg.bus_type("split-write")
    reg.bus_type("split-decide")
    reg.bus_type("followup-place")
    reg.emits("proposal")
