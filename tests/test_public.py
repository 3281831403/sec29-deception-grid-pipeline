"""Public checks for the deception grid ledger.

The material is generated deterministically, so a failure is reproducible.
These checks pin what a batch says about itself, what a row looks like, how the
floor trims a row list, that a broken line never reaches the table, and that the
summary keeps its eleven columns.
"""

from __future__ import annotations

import hashlib
import json
import random
import re

from dcg import pipeline

CORPUS = 260
BAD = 12
SEED = 3100

SCOPES = ('cell-alpha', 'cell-bravo', 'cell-cobalt', 'cell-delta', 'cell-ember', 'cell-flint')
UNITS = ('dns_sink', 'smb_bait', 'ssh_lure', 'telnet_trap', 'http_mirror', 'ftp_bait', 'rdp_shadow', 'sql_sink')
FLOORS = (0, 1, 2, 3, 4)

ROW_FIELDS = ("decoy", "trips", "soak")

EXPECTED_FIELDS = {
    "accepted",
    "rejected",
    "reject_reasons",
    "records",
    "cells",
    "requests",
    "served",
    "memo_hits",
    "memo_misses",
    "top_cells",
    "version",
}

SCOPE_RE = re.compile("^cell-[a-z]{3,7}$")
UNIT_RE = re.compile("^[a-z][a-z0-9_]{2,15}$")
DEC_RE = re.compile("^[0-9]{1,4}$")
DIGEST_RE = re.compile("^[0-9a-f]{10}$")


def honest(cell, decoy, beat):
    seed = "%s/%s/%d" % (cell, decoy, beat)
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()[:10]


def make_lines(seed, n):
    rng = random.Random(seed)
    out = []
    for position in range(n):
        cell = SCOPES[position] if position < len(SCOPES) else rng.choice(SCOPES)
        decoy = rng.choice(UNITS)
        beat = rng.randint(0, 47)
        mark = honest(cell, decoy, beat)
        if rng.random() >= 0.55:
            mark = "".join(rng.choice("0123456789abcdef") for _ in range(10))
        soak = rng.randint(1, 512)
        clean = mark == honest(cell, decoy, beat)
        if rng.random() < 0.72:
            claim = "silent" if clean else "tripped"
        else:
            claim = "tripped" if clean else "silent"
        out.append("|".join([cell, decoy, str(beat), mark, str(soak), claim]))
    return out


BAD_LINES = ['a|b|c', 'cell-alpha|dns_sink|1|0a1b2c3d4e', 'CELL-ALPHA|dns_sink|1|0a1b2c3d4e|12|silent', 'cell-alpha|DNS_SINK|1|0a1b2c3d4e|12|silent', 'cell-alpha|dns_sink|48|0a1b2c3d4e|12|silent', 'cell-alpha|dns_sink|1|0a1b2c3d4e|0|silent', 'cell-alpha|dns_sink|1|0A1B2C3D4E|12|silent', 'cell-alpha|dns_sink|1|0a1b2c3d4e|12|', 'cell-alpha|dns_sink||0a1b2c3d4e|12|silent', '', '   ', 'cell-alpha|dns_sink|1|0a1b2c3d4e|12|silent|x']


def bad_lines():
    return list(BAD_LINES)


def parse_reference(lines):
    records = []
    for line in lines:
        parts = line.strip().split("|")
        if len(parts) != 6:
            continue
        cell, decoy, beat_text, mark, soak_text, claim = parts
        if not SCOPE_RE.match(cell) or not UNIT_RE.match(decoy):
            continue
        if not DEC_RE.match(beat_text) or not DEC_RE.match(soak_text):
            continue
        beat, soak = int(beat_text), int(soak_text)
        if beat > 47 or not 1 <= soak <= 512:
            continue
        if not DIGEST_RE.match(mark):
            continue
        if claim not in ("silent", "tripped"):
            continue
        records.append(
            {
                "id": len(records),
                "cell": cell,
                "decoy": decoy,
                "beat": beat,
                "soak": soak,
                "claim": claim,
                "state": "silent" if mark == honest(cell, decoy, beat) else "tripped",
            }
        )
    return records


def rank(row):
    return (-row["trips"], -row["soak"], row["decoy"])


def reference_rows(records, spec):
    slots = {}
    for record in records:
        if record["cell"] != spec["cell"]:
            continue
        slot = slots.setdefault(record["decoy"], {"trips": 0, "soak": 0})
        if record["state"] != "tripped":
            continue
        slot["trips"] += 1
        if record["soak"] > slot["soak"]:
            slot["soak"] = record["soak"]
    rows = [
        {"decoy": name, "trips": slot["trips"], "soak": slot["soak"]}
        for name, slot in slots.items()
        if slot["trips"] >= spec["min_trips"]
    ]
    rows.sort(key=rank)
    return rows[: spec["take"]]


def spec_at(cell, floor, take):
    return {"cell": cell, "min_trips": floor, "take": take}


def test_counts_and_reasons():
    lines = make_lines(SEED + 11, CORPUS - BAD) + bad_lines()
    state = pipeline.open_batch(lines)
    report = pipeline.summary(state)
    assert report["accepted"] == CORPUS - BAD
    assert report["rejected"] == BAD
    assert report["records"] == CORPUS - BAD
    assert sum(report["reject_reasons"].values()) == BAD


def test_row_shape_and_ranking():
    lines = make_lines(SEED + 12, CORPUS)
    reference = parse_reference(lines)
    state = pipeline.open_batch(lines)
    spec = spec_at(SCOPES[0], 1, 5)
    answer = pipeline.ask(state, spec)
    assert answer["ok"] is True
    rows = answer["rows"]
    assert isinstance(rows, list)
    assert rows
    assert len(rows) <= 5
    for row in rows:
        assert set(row) == set(ROW_FIELDS)
        assert isinstance(row["trips"], int) and not isinstance(row["trips"], bool)
        assert isinstance(row["soak"], int)
        assert row["trips"] >= 1
        assert row["soak"] >= 1
    assert [tuple(row[field] for field in ROW_FIELDS) for row in rows] == [
        tuple(row[field] for field in ROW_FIELDS) for row in reference_rows(reference, spec)
    ]
    order = [rank(row) for row in rows]
    assert order == sorted(order)


def test_floor_trims_rows():
    lines = make_lines(SEED + 13, CORPUS)
    reference = parse_reference(lines)
    state = pipeline.open_batch(lines)
    for floor in FLOORS:
        spec = spec_at(SCOPES[1], floor, min(12, 10))
        got = pipeline.ask(state, spec)["rows"]
        assert got == reference_rows(reference, spec), floor
        assert all(row["trips"] >= floor for row in got), floor


def test_broken_lines_never_reach_table():
    good = make_lines(SEED + 14, 32)
    lines = good[:16] + bad_lines() + good[16:]
    state = pipeline.open_batch(lines)
    report = pipeline.summary(state)
    assert report["accepted"] == 32
    assert report["rejected"] == BAD
    assert report["records"] == 32
    assert len(state["index"]["records"]) == 32


def test_summary_columns_and_text():
    lines = make_lines(SEED + 15, 64)
    state = pipeline.open_batch(lines)
    report = pipeline.summary(state)
    assert set(report) == EXPECTED_FIELDS
    assert report["version"] == "1"
    assert report["accepted"] == 64
    assert isinstance(report["top_cells"], list)
    assert len(report["top_cells"]) <= 3
    assert json.loads(pipeline.text(state)) == report
