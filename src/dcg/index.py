"""A question starts at one grid cell, so the table keeps that cell's
pods and, for each pod, the counts a question needs: how many touch ids
tripped and the longest stay among them.

The packed form keeps one flat row per reading -- cell slot, decoy slot,
beat, soak and state slot -- with the cell and decoy name lists written
alongside.  Rows are positional, so the reading id is the row index.
"""

from __future__ import annotations

import json

from . import STATES, Tally

_MAGIC = "DG2"


def _assemble(records):
    """Group admitted readings by cell and decoy, with trip/soak totals."""
    by_id = {}
    groups = {}
    aggregate = {}
    for record in records:
        rid = record["id"]
        cell = record["cell"]
        unit = record["decoy"]
        by_id[rid] = record
        groups.setdefault(cell, {}).setdefault(unit, []).append(rid)
        slot = aggregate.setdefault(cell, {}).setdefault(unit, {"trips": 0, "soak": 0})
        if record["state"] == "tripped":
            slot["trips"] += 1
            if record["soak"] > slot["soak"]:
                slot["soak"] = record["soak"]
    return {
        "records": records,
        "by_id": by_id,
        "groups": groups,
        "aggregate": aggregate,
        "keys": sorted(groups),
    }


def build(records, tally=None):
    """Group admitted readings by cell, then by decoy."""
    tally = Tally() if tally is None else tally
    for _record in records:
        tally.charge(1)
    return _assemble(list(records))


def serialize(index, tally=None):
    """Write the table out as bytes."""
    tally = Tally() if tally is None else tally
    names = index["keys"]
    place = {name: position for position, name in enumerate(names)}
    units = sorted({record["decoy"] for record in index["records"]})
    slots = {name: position for position, name in enumerate(units)}
    rows = []
    for record in index["records"]:
        tally.charge(1)
        rows.append(
            [
                place[record["cell"]],
                slots[record["decoy"]],
                record["beat"],
                record["soak"],
                STATES.index(record["state"]),
            ]
        )
    payload = {"m": _MAGIC, "k": names, "u": units, "r": rows}
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")


def deserialize(data):
    """Rebuild a table from :func:`serialize` output."""
    payload = json.loads(data.decode("utf-8"))
    if payload.get("m") != _MAGIC:
        raise ValueError("unknown table payload")
    names = list(payload["k"])
    units = list(payload["u"])
    records = []
    for rid, packed in enumerate(payload["r"]):
        records.append(
            {
                "id": rid,
                "cell": names[packed[0]],
                "decoy": units[packed[1]],
                "beat": int(packed[2]),
                "mark": "",
                "soak": int(packed[3]),
                "claim": "",
                "state": STATES[packed[4]],
            }
        )
    return _assemble(records)
