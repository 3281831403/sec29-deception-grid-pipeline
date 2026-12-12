"""A question starts at one grid cell, so the table keeps that cell's
pods and, under each pod, the touch ids in arrival order.

The packed form keeps one flat list per reading: id, cell slot, decoy
slot, beat, soak and state slot, with the cell and decoy name tables
written alongside.  The packed form is deterministic and compact; the
groups are rebuilt from the readings on the way back in.
"""

from __future__ import annotations

import json

from . import STATES, Tally

_MAGIC = "DG2"


def build(records, tally=None):
    """Group admitted readings by cell, then by decoy."""
    tally = Tally() if tally is None else tally
    groups = {}
    by_id = {}
    for record in records:
        tally.charge(1)
        rid = record["id"]
        by_id[rid] = record
        buckets = groups.setdefault(record["cell"], {})
        buckets.setdefault(record["decoy"], []).append(rid)
    return {
        "records": records,
        "by_id": by_id,
        "groups": groups,
        "keys": sorted(groups),
    }


def serialize(index, tally=None):
    """Write the table out as bytes."""
    tally = Tally() if tally is None else tally
    names = index["keys"]
    place = {name: position for position, name in enumerate(names)}
    units = sorted({record["decoy"] for record in index["records"]})
    unit_place = {name: position for position, name in enumerate(units)}
    rows = []
    for record in index["records"]:
        tally.charge(1)
        rows.append(
            [
                record["id"],
                place[record["cell"]],
                unit_place[record["decoy"]],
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
    groups = {}
    by_id = {}
    for packed in payload["r"]:
        rid = int(packed[0])
        cell = names[packed[1]]
        unit = units[packed[2]]
        record = {
            "id": rid,
            "cell": cell,
            "decoy": unit,
            "beat": int(packed[3]),
            "mark": "",
            "soak": int(packed[4]),
            "claim": "",
            "state": STATES[packed[5]],
        }
        records.append(record)
        by_id[rid] = record
        groups.setdefault(cell, {}).setdefault(unit, []).append(rid)
    return {
        "records": records,
        "by_id": by_id,
        "groups": groups,
        "keys": sorted(groups),
    }
