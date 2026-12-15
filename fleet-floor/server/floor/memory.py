"""Fleet memory (#1085): versioned entries with their file refs, kept within a
budget. An invariant comes through a proposal, never written directly. Lane L8.

L0 declares this area's shape only (floor/areas.py): its routes, not live; its
bus types, not registered; the event families it records. The lane makes
them live here, and only here."""

from floor import areas


def register(reg):
    reg.route("GET", "fleets/{fid}/memory", areas.not_live, "fleet", mutating=False)
    reg.bus_type("memory-write")
    reg.emits("memory")
