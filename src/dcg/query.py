"""Question screening and row assembly.

A question names one grid cell, a floor on tripped touches and a cap on
rows.  Only tripped touches count.

Screening checks the cell name; the floor and the cap are read with their
documented defaults.  A row is one decoy of the named cell.
"""

from __future__ import annotations

import re

from . import Tally

_CELL = re.compile(r"^cell-[a-z]{3,7}$")


def valid(spec):
    """Return ``(ok, reason)`` for a question."""
    if not isinstance(spec, dict):
        return False, "spec_shape"
    if not set(spec) >= {"cell"}:
        return False, "spec_keys"
    cell = spec["cell"]
    if not isinstance(cell, str) or not _CELL.match(cell):
        return False, "spec_scope"
    return True, ""


def run(index, memo, spec, tally=None):
    """Assemble the rows for an already screened question."""
    tally = Tally() if tally is None else tally
    cell = spec.get("cell", "")
    floor = spec.get("min_trips", 0)
    take = spec.get("take", 0)
    key = (cell, floor, take)
    ready = memo.take(key)
    if ready is not None:
        return ready
    by_id = index["by_id"]
    rows = []
    for name, ids in index["groups"].get(cell, {}).items():
        tally.charge(2)
        count = 0
        deepest = 0
        for rid in ids:
            tally.charge(2)
            record = by_id[rid]
            count += 1
            if record["soak"] > deepest:
                deepest = record["soak"]
        if count < floor:
            continue
        rows.append({"decoy": name, "trips": count, "soak": deepest})
    rows = rows[:take]
    rows.sort(key=lambda row: row["decoy"])
    memo.hold(key, rows)
    return rows
