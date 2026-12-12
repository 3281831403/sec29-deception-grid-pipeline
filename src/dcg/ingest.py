"""Intake for the deception grid ledger.

Six fields separated by a pipe: the grid cell, the bait pod, the
heartbeat tick, the ten hex digit mark, how many seconds the visitor
stayed, and what the pod claims happened.

A line is taken whole or refused under the first rule it broke; a refused line
never reaches the table.  A mark is honest only when it is the first ten hex
digits of the SHA-256 of ``<cell>/<decoy>/<beat>``; what the pod claims is
advisory and never decides the state.  Each line costs one unit, each
admitted reading two more.
"""

from __future__ import annotations

import hashlib
import re

from . import CLAIMS, Tally

_CELL = re.compile(r"^cell-[a-z]{3,7}$")
_DECOY = re.compile(r"^[a-z][a-z0-9_]{2,15}$")
_DEC = re.compile(r"^[0-9]{1,4}$")
_MARK = re.compile(r"^[0-9a-f]{10}$")


def honest(cell, decoy, beat):
    """The mark a clean bait pod leaves behind."""
    seed = "%s/%s/%d" % (cell, decoy, beat)
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()[:10]


def read(lines, tally=None):
    """Split raw lines into records; returns ``(records, refused)``."""
    tally = Tally() if tally is None else tally
    records = []
    refused = {}

    def refuse(code):
        refused[code] = refused.get(code, 0) + 1

    for line in lines:
        tally.charge(1)
        parts = line.strip().split("|")
        if len(parts) != 6:
            refuse("bad_shape")
            continue
        cell, decoy, beat_text, mark, soak_text, claim = parts
        if not _CELL.match(cell):
            refuse("bad_cell")
            continue
        if not _DECOY.match(decoy):
            refuse("bad_decoy")
            continue
        if not _DEC.match(beat_text):
            refuse("bad_beat")
            continue
        beat = int(beat_text)
        if beat > 47:
            refuse("bad_beat")
            continue
        if not _DEC.match(soak_text):
            refuse("bad_soak")
            continue
        soak = int(soak_text)
        if soak < 1 or soak > 512:
            refuse("bad_soak")
            continue
        if not _MARK.match(mark):
            refuse("bad_mark")
            continue
        if claim not in CLAIMS:
            refuse("bad_claim")
            continue
        state = "silent" if mark == honest(cell, decoy, beat) else "tripped"
        tally.charge(2)
        records.append(
            {
                "id": len(records),
                "cell": cell,
                "decoy": decoy,
                "beat": beat,
                "mark": mark,
                "soak": soak,
                "claim": claim,
                "state": state,
            }
        )
    return records, refused
