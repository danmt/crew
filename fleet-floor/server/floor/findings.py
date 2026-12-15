"""Findings and verdicts (#1085): the inspector's candidates, forensics' verdicts. They
are read inline in a job's route. Lane L4.

L0 declares this area's shape only (floor/areas.py): its routes, not live; its
bus types, not registered; the event families it records. The lane makes
them live here, and only here."""

from floor import areas


def register(reg):
    reg.bus_type("findings")
    reg.bus_type("verdict")
    reg.bus_type("round-done")
    reg.bus_type("fixed")
    reg.bus_type("dispute")
    reg.emits("finding")
    reg.emits("verdict")
