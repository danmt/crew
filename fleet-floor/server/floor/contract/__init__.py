"""The day-one contract (#1085, L0): data and pure functions, nothing else.

    roles.py     the role registry: who exists, at what level and scope,
                 on which stream, and which message types each one sends
    messages.py  the bus message types the roles send the engine, and the
                 notices the engine sends back, each with its bounds
    kinds.py     the event families the engine records, their ops, and the
                 rule that maps a store row to an /api/v1 feed kind
    strategy.py  the review-strategy interface and the day-one caps

The package acts on nothing: it opens no file, reads no environment, and
imports nothing from the floor (fleet-floor/test/contract.py holds it to an
allowlist of standard modules). The engine, the area modules (floor/areas.py)
and the tests read it. Changing any of it takes a contract PR that every lane
using the changed item reviews (L0-frame I12).
"""
