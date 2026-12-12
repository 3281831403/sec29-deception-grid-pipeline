"""Question screening and row assembly.

A question names one grid cell, a floor on tripped touches and a cap on
rows.  Only tripped touches count.

Screening checks the cell name, the floor (0..4) and the cap (1..10),
rejecting anything outside those bounds or carrying extra keys.  A row is
one decoy of the named cell, ranked by trips, then deepest soak, then name.
"""

from __future__ import annotations

import re

from . import Tally

_CELL = re.compile(r"^cell-[a-z]{3,7}$")


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def valid(spec):
    """Return ``(ok, reason)`` for a question."""
    if not isinstance(spec, dict):
        return False, "spec_shape"
    keys = set(spec)
    wanted = {"cell", "min_trips", "take"}
    if not keys >= wanted or keys - wanted:
        return False, "spec_keys"
    cell = spec["cell"]
    if not isinstance(cell, str) or not _CELL.match(cell):
        return False, "spec_scope"
    floor = spec["min_trips"]
    if not _is_int(floor) or floor < 0 or floor > 4:
        return False, "spec_floor"
    take = spec["take"]
    if not _is_int(take) or take < 1 or take > 10:
        return False, "spec_take"
    return True, ""


def _rank(row):
    return (-row["trips"], -row["soak"], row["decoy"])


def run(index, memo, spec, tally=None):
    """Assemble the rows for an already screened question."""
    tally = Tally() if tally is None else tally
    cell = spec["cell"]
    floor = spec["min_trips"]
    take = spec["take"]
    key = (cell, floor, take)
    ready = memo.take(key)
    if ready is not None:
        return ready
    tally.charge(1)
    rows = []
    for name, slot in index["aggregate"].get(cell, {}).items():
        if slot["trips"] < floor:
            continue
        rows.append({"decoy": name, "trips": slot["trips"], "soak": slot["soak"]})
    rows.sort(key=_rank)
    rows = rows[:take]
    tally.charge(len(rows))
    memo.hold(key, rows)
    return rows
