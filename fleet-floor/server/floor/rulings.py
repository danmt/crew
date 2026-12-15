"""Escalations and rulings (#1085): the ladder, each side's position once, and the
operator's ruling, which is never deleted (I9). Lane L7.

L0 declares this area's shape only (floor/areas.py): its routes, not live; its
bus types, not registered; the event families it records. The lane makes
them live here, and only here."""

from floor import areas


def register(reg):
    reg.route("GET", "fleets/{fid}/escalations", areas.not_live, "fleet", mutating=False)
    reg.route("POST", "fleets/{fid}/escalations/{id}/rule", areas.not_live, "fleet", mutating=True, guard="csrf")
    reg.bus_type("position")
    reg.bus_type("ruling-recommend")
    reg.emits("escalation")
