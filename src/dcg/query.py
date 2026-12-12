"""Question screening and row assembly.

A question names one grid cell, a floor on tripped touches and a cap on
rows.  Only tripped touches count toward a row; the longest stay is the
longest tripped stay.  Every decoy of the named cell is a candidate, so a
floor of zero keeps decoys that were never tripped.

Screening checks the shape, the exact key set, the cell name, and the
floor (0..4) and cap (1..10) as plain integers.  Rows are ranked before
the cap is applied, so a smaller take is always the head of a larger one.
"""

from __future__ import annotations

import re

from . import Tally

_CELL = re.compile(r"^cell-[a-z]{3,7}$")

_KEYS = frozenset(("cell", "min_trips", "take"))


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def valid(spec):
    """Return ``(ok, reason)`` for a question."""
    if not isinstance(spec, dict):
        return False, "spec_shape"
    if set(spec) != _KEYS:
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


def run(index, memo, spec, tally=None):
    """Assemble the rows for an already screened question."""
    tally = Tally() if tally is None else tally
    cell = spec.get("cell", "")
    floor = spec.get("min_trips", 0)
    take = spec.get("take", None)
    key = (cell, floor, take)
    ready = memo.take(key)
    if ready is not None:
        return ready
    by_id = index["by_id"]
    rows = []
    for name, ids in index["groups"].get(cell, {}).items():
        tally.charge(1)
        count = 0
        deepest = 0
        for rid in ids:
            tally.charge(1)
            record = by_id[rid]
            if record["state"] != "tripped":
                continue
            count += 1
            if record["soak"] > deepest:
                deepest = record["soak"]
        if count < floor:
            continue
        rows.append({"decoy": name, "trips": count, "soak": deepest})
    rows.sort(key=lambda row: (-row["trips"], -row["soak"], row["decoy"]))
    if take is not None:
        rows = rows[:take]
    memo.hold(key, rows)
    return [dict(row) for row in rows]
