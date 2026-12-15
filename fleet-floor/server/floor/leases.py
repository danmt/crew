"""Leases (#1085, #1068): one live holder per subject (I3). Lane L2.

L0 declares this area's shape only (floor/areas.py): its routes, not live; its
bus types, not registered; the event families it records. The lane makes
them live here, and only here."""

from floor import areas


def register(reg):
    reg.route("GET", "fleets/{fid}/leases", areas.not_live, "fleet", mutating=False)
    reg.bus_type("lease-request")
    reg.bus_type("lease-renew")
    reg.bus_type("lease-release")
    reg.emits("lease")
