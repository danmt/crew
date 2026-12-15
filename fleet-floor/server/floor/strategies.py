"""The concrete review strategies (#1085) behind contract/strategy.py's interface,
and a fleet's choice of one. Lane L4.

L0 declares this area's shape only (floor/areas.py): its routes, not live; its
bus types, not registered; the event families it records. The lane makes
them live here, and only here."""

from floor import areas


def register(reg):
    reg.route("GET", "fleets/{fid}/strategy", areas.not_live, "fleet", mutating=False)
    reg.route("PUT", "fleets/{fid}/strategy", areas.not_live, "fleet", mutating=True, guard="csrf")
