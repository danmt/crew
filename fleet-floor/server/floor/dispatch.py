"""Dispatch (#1085): work orders, the start queue, and the host's capacity. Lane L3.

L0 declares this area's shape only (floor/areas.py): its routes, not live; its
bus types, not registered; the event families it records. The lane makes
them live here, and only here."""

from floor import areas


def register(reg):
    reg.route("GET", "capacity", areas.not_live, "host", mutating=False)
    reg.route("PUT", "capacity", areas.not_live, "host", mutating=True, guard="csrf")
    reg.bus_type("goal-place")
    reg.bus_type("capacity-plan")
    reg.emits("capacity")
