"""The board (#1085): items, their frames, their order. Lane L2.

L0 declares this area's shape only (floor/areas.py): its routes, not live; its
bus types, not registered; the event families it records. The lane makes
them live here, and only here."""

from floor import areas


def register(reg):
    reg.route("GET", "fleets/{fid}/board", areas.not_live, "fleet", mutating=False)
    reg.route("POST", "fleets/{fid}/board", areas.not_live, "fleet", mutating=True, guard="csrf")
    reg.route("GET", "fleets/{fid}/board/{id}", areas.not_live, "fleet", mutating=False)
    reg.route("PATCH", "fleets/{fid}/board/{id}", areas.not_live, "fleet", mutating=True, guard="csrf")
    reg.route("POST", "fleets/{fid}/board/{id}/order", areas.not_live, "fleet", mutating=True, guard="csrf")
    reg.bus_type("item-want")
    reg.bus_type("item-write")
    reg.bus_type("item-priority")
    reg.bus_type("frame")
    reg.emits("board")
