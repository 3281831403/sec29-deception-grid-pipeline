"""Hits on the deception grid, as the bait pods report them.

Stages exchange plain dicts; these shapes are the frozen contract:

    Record = {"id": int, "cell": str, "decoy": str, "beat": int,
              "mark": str, "soak": int, "claim": str, "state": str}
    Row    = {"decoy": str, "trips": int, "soak": int}
    Spec   = {"cell": str, "min_trips": int, "take": int}

A pod's mark is honest when it is the first ten hex digits of the
SHA-256 of ``<cell>/<pod>/<beat>`` in UTF-8; every other mark was
replayed by something that is not the pod.  What the pod claims is
advisory and never decides a reading.

Every stage charges abstract work units for what it touches; a caller may hand
in a :class:`Tally`, otherwise the stage keeps a throw-away counter.
"""

from __future__ import annotations

__all__ = ["Tally", "STATES", "CLAIMS", "__version__"]

__version__ = "1"

STATES = ("silent", "tripped")
CLAIMS = ("silent", "tripped")


class Tally:
    """Counts abstract work units charged by the stages that touch a cell."""

    __slots__ = ("units",)

    def __init__(self):
        self.units = 0

    def charge(self, amount=1):
        amount = int(amount)
        if amount > 0:
            self.units += amount

    def reset(self):
        self.units = 0

    def __repr__(self):  # pragma: no cover - debugging aid
        return "Tally(units=%d)" % self.units
