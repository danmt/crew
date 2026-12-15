"""The trail (#1085): what the engine posts to GitHub after its own acts, as mirror
attributes, never read back to decide (I1, I2). Lane L5.

L0 declares this area's shape only (floor/areas.py): its routes, not live; its
bus types, not registered; the event families it records. The lane makes
them live here, and only here."""

from floor import areas


def register(reg):
    reg.emits("trail")
