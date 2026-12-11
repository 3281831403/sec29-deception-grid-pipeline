"""Print every counted target beside its limit for this repository.

Usage, from the repository root::

    python tools/bench.py

The material is generated here, so a reading moves only when the implementation
moves.  One line per target: value, comparison, limit, verdict.  The last line
repeats the readings as JSON.
"""

from __future__ import annotations

import hashlib
import gc
import json
import random
import re
import sys
import tracemalloc
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from dcg import Tally, cache, index, pipeline, query  # noqa: E402

CORPUS = 260
BAD = 12
QUERIES = 28
CAPACITY = 8

LARGE_CORPUS = 2600
LARGE_BAD = 120
LARGE_QUERIES = 280

ACCEPTED = CORPUS - BAD
LARGE_ACCEPTED = LARGE_CORPUS - LARGE_BAD

SCOPES = ('cell-alpha', 'cell-bravo', 'cell-cobalt', 'cell-delta', 'cell-ember', 'cell-flint')
UNITS = ('dns_sink', 'smb_bait', 'ssh_lure', 'telnet_trap', 'http_mirror', 'ftp_bait', 'rdp_shadow', 'sql_sink')
FLOORS = (0, 1, 2, 3, 4)
TAKES = (1, 2, 3, 4, 6)
CAPACITIES = (0, 1, 2, 8)

CODES = ('bad_shape', 'bad_cell', 'bad_decoy', 'bad_beat', 'bad_soak', 'bad_mark', 'bad_claim')
SCOPE_KEY = "cells"
TOPS = "top_cells"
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

LIMITS = {'bytes': 7436, 'intake': 1315, 'large': 118235, 'peak': 1542282, 'take1': 1085, 'units': 1365}

SEED = 3100

BAD_LINES = ['a|b|c', 'cell-alpha|dns_sink|1|0a1b2c3d4e', 'CELL-ALPHA|dns_sink|1|0a1b2c3d4e|12|silent', 'cell-alpha|DNS_SINK|1|0a1b2c3d4e|12|silent', 'cell-alpha|dns_sink|48|0a1b2c3d4e|12|silent', 'cell-alpha|dns_sink|1|0a1b2c3d4e|0|silent', 'cell-alpha|dns_sink|1|0A1B2C3D4E|12|silent', 'cell-alpha|dns_sink|1|0a1b2c3d4e|12|', 'cell-alpha|dns_sink||0a1b2c3d4e|12|silent', '', '   ', 'cell-alpha|dns_sink|1|0a1b2c3d4e|12|silent|x']

MALFORMED = ['a|b|c', '', '   ', 'cell-alpha|dns_sink|1|0a1b2c3d4e', 'cell-alpha|dns_sink|1|0a1b2c3d4e|12|silent|x', 'CELL-ALPHA|dns_sink|1|0a1b2c3d4e|12|silent', '|dns_sink|1|0a1b2c3d4e|12|silent', 'cell-alpha|DNS_SINK|1|0a1b2c3d4e|12|silent', 'cell-alpha|1dns_sink|1|0a1b2c3d4e|12|silent', 'cell-alpha|dns_sink|48|0a1b2c3d4e|12|silent', 'cell-alpha|dns_sink|-1|0a1b2c3d4e|12|silent', 'cell-alpha|dns_sink|١٢|0a1b2c3d4e|12|silent', 'cell-alpha|dns_sink||0a1b2c3d4e|12|silent', 'cell-alpha|dns_sink|1|0a1b2c3d4e|0|silent', 'cell-alpha|dns_sink|1|0a1b2c3d4e|513|silent', 'cell-alpha|dns_sink|1|0a1b2c3d4e|١٢|silent', 'cell-alpha|dns_sink|1|0a1b2c3d4e| 12|silent', 'cell-alpha|dns_sink|1|0A1B2C3D4E|12|silent', 'cell-alpha|dns_sink|1|0a1b2c3d4|12|silent', 'cell-alpha|dns_sink|1|0a1b2c3d4e0|12|silent', 'cell-alpha|dns_sink|1|0a1b2c3d4e|12|', 'cell-alpha|dns_sink|1|0a1b2c3d4e|12|clean', 'cell-alpha|dns_sink|1|0a1b2c3d4e|12|silent.', 'cell-alpha|dns_sink||0a1b2c3d4e|12|silent']


def honest(cell, decoy, beat):
    seed = "%s/%s/%d" % (cell, decoy, beat)
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()[:10]


def parse_reference(lines):
    """Independent reading of a batch, used as ground truth."""
    records = []
    for line in lines:
        parts = line.strip().split("|")
        if len(parts) != 6:
            continue
        cell, decoy, beat_text, mark, soak_text, claim = parts
        if not SCOPE_RE.match(cell):
            continue
        if not UNIT_RE.match(decoy):
            continue
        if not DEC_RE.match(beat_text):
            continue
        beat = int(beat_text)
        if beat < 0 or beat > 47:
            continue
        if not DEC_RE.match(soak_text):
            continue
        soak = int(soak_text)
        if soak < 1 or soak > 512:
            continue
        if not DIGEST_RE.match(mark):
            continue
        if claim not in ("silent", "tripped"):
            continue
        healthy = "silent" if mark == honest(cell, decoy, beat) else "tripped"
        records.append(
            {
                "id": len(records),
                "cell": cell,
                "decoy": decoy,
                "beat": beat,
                "mark": mark,
                "soak": soak,
                "claim": claim,
                "state": healthy,
            }
        )
    return records


def rank(row):
    return (-row["trips"], -row["soak"], row["decoy"])


def scope_of(records):
    return len({record["cell"] for record in records})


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


def top_of(records):
    counts = {}
    for record in records:
        if record["state"] != "tripped":
            continue
        counts[record["cell"]] = counts.get(record["cell"], 0) + 1
    return sorted(counts, key=lambda name: (-counts[name], name))[:3]


def spec_at(cell, floor, take):
    return {"cell": cell, "min_trips": floor, "take": take}


def make_specs(seed, n, take=None):
    rng = random.Random(seed)
    out = []
    for _ in range(n):
        out.append(
            spec_at(
                rng.choice(SCOPES),
                rng.choice(FLOORS),
                take if take is not None else rng.choice(TAKES),
            )
        )
    return out


def f1(got, want):
    got_items = {tuple(row[field] for field in ROW_FIELDS) for row in got}
    want_items = {tuple(row[field] for field in ROW_FIELDS) for row in want}
    if not want_items:
        return 1.0 if not got_items else 0.0
    if not got_items:
        return 0.0
    common = len(got_items & want_items)
    if not common:
        return 0.0
    precision = common / len(got_items)
    recall = common / len(want_items)
    return 2 * precision * recall / (precision + recall)


BAD_SPECS = [
    "not a question",
    None,
    9,
    {},
    {"cell": SCOPES[0], "min_trips": 1},
    {"cell": SCOPES[0], "min_trips": 1, "take": 3, "extra": 1},
    {"cell": "", "min_trips": 1, "take": 3},
    {"min_trips": 1, "take": 3},
    {"cell": SCOPES[0].upper(), "min_trips": 1, "take": 3},
    {"cell": SCOPES[0], "min_trips": -1, "take": 3},
    {"cell": SCOPES[0], "min_trips": 4 + 1, "take": 3},
    {"cell": SCOPES[0], "min_trips": 1, "take": 0},
    {"cell": SCOPES[0], "min_trips": 1, "take": 10 + 1},
    {"cell": SCOPES[0], "min_trips": True, "take": 3},
]


def bad_lines():
    return list(BAD_LINES)


def malformed_24():
    return list(MALFORMED)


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


def batch_with_rejects(seed, total, bad):
    good = make_lines(seed, total - bad)
    half = len(good) // 2
    noisy = (bad_lines() * (bad // len(bad_lines()) + 1))[:bad]
    return good[:half] + noisy + good[half:]


def readings():
    out = []
    lines = batch_with_rejects(SEED + 21, CORPUS, BAD)
    reference = parse_reference(lines)

    tally = Tally()
    state = pipeline.open_batch(lines, capacity=CAPACITY, tally=tally)
    out.append(("intake units", tally.units, "<=", LIMITS["intake"]))
    report = pipeline.summary(state)
    out.append(("accepted lines", report["accepted"], "==", ACCEPTED))
    out.append(("rejected lines", report["rejected"], "==", BAD))
    out.append(("summary keys", len(report), "==", len(EXPECTED_FIELDS)))
    data = index.serialize(state["index"])
    out.append(("payload bytes", len(data), "<=", LIMITS["bytes"]))
    out.append(("same payload", 1 if index.serialize(state["index"]) == data else 0, "==", 1))

    asked = pipeline.open_batch(lines, capacity=CAPACITY)
    scores = []
    for spec in make_specs(SEED + 31, QUERIES):
        scores.append(f1(pipeline.ask(asked, spec)["rows"], reference_rows(reference, spec)))
    out.append(("mean overlap", round(sum(scores) / len(scores), 4), ">=", 0.95))
    out.append(("question units", asked["tally"].units, "<=", LIMITS["units"]))

    tight = pipeline.open_batch(lines, capacity=CAPACITY)
    tight_scores = []
    for spec in make_specs(SEED + 32, QUERIES, take=1):
        tight_scores.append(f1(pipeline.ask(tight, spec)["rows"], reference_rows(reference, spec)))
    out.append(("take1 units", tight["tally"].units, "<=", LIMITS["take1"]))
    out.append(("take1 overlap", round(sum(tight_scores) / len(tight_scores), 4), ">=", 0.95))

    warm = pipeline.open_batch(lines, capacity=CAPACITY)
    warm_specs = [
        spec_at(SCOPES[position % 3], FLOORS[position % len(FLOORS)], 5)
        for position in range(max(1, CAPACITY - 1))
    ]
    before = warm["tally"].units
    first = [pipeline.ask(warm, spec)["rows"] for spec in warm_specs]
    first_cost = warm["tally"].units - before
    before = warm["tally"].units
    second = [pipeline.ask(warm, spec)["rows"] for spec in warm_specs]
    second_cost = warm["tally"].units - before
    out.append(
        ("warm ratio", round(0.0 if not first_cost else second_cost / first_cost, 3), "<=", 0.05)
    )
    wrong = sum(
        1
        for spec, rows in zip(warm_specs, second)
        if rows != reference_rows(reference, spec)
    )
    out.append(("warm mismatch", wrong + (0 if first == second else 1), "==", 0))

    large_lines = batch_with_rejects(SEED + 71, LARGE_CORPUS, LARGE_BAD)
    large_reference = parse_reference(large_lines)
    large = pipeline.open_batch(large_lines, capacity=CAPACITY)
    large_scores = []
    for spec in make_specs(SEED + 201, LARGE_QUERIES):
        large_scores.append(
            f1(pipeline.ask(large, spec)["rows"], reference_rows(large_reference, spec))
        )
    out.append(("tenfold overlap", round(sum(large_scores) / len(large_scores), 4), ">=", 0.95))
    out.append(("tenfold units", large["tally"].units, "<=", LIMITS["large"]))

    memory_lines = batch_with_rejects(SEED + 72, LARGE_CORPUS, LARGE_BAD)
    gc.collect()
    tracemalloc.start()
    memory_state = pipeline.open_batch(memory_lines, capacity=CAPACITY)
    for spec in make_specs(SEED + 202, 100):
        pipeline.ask(memory_state, spec)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    out.append(("tenfold peak", peak, "<=", LIMITS["peak"]))

    faulty = pipeline.open_batch(bad_lines())
    out.append(("faulty refused", pipeline.summary(faulty)["rejected"], "==", BAD))

    probe = pipeline.open_batch(make_lines(SEED + 22, 80), capacity=CAPACITY)
    leaked = 0
    for spec in BAD_SPECS[:12]:
        try:
            answer = pipeline.ask(probe, spec)
            if answer.get("ok"):
                leaked += 1
        except Exception:
            leaked += 1
    out.append(("invalid accepted", leaked, "==", 0))

    one = pipeline.open_batch(make_lines(SEED + 23, CORPUS), capacity=CAPACITY)
    two = pipeline.open_batch(make_lines(SEED + 23, CORPUS), capacity=CAPACITY)
    out.append(("same summary", 1 if pipeline.text(one) == pipeline.text(two) else 0, "==", 1))

    restored = index.deserialize(data)
    mismatch = 0
    for spec in make_specs(SEED + 33, 6):
        if query.run(restored, cache.Memo(4), spec) != reference_rows(reference, spec):
            mismatch += 1
    out.append(("roundtrip mismatch", mismatch, "==", 0))
    return out


def main():
    print("%-22s %14s   %-12s %s" % ("target", "value", "threshold", "verdict"))
    failures = 0
    try:
        measured = readings()
    except Exception as exc:  # pragma: no cover - a shipped build may raise
        print("measurement failed: %r" % (exc,))
        return 1
    metrics = {}
    for name, value, op, limit in measured:
        if op == "<=":
            ok = value <= limit
        elif op == ">=":
            ok = value >= limit
        else:
            ok = value == limit
        failures += 0 if ok else 1
        metrics[name] = value
        print("%-22s %14s   %-12s %s" % (name, value, op + " " + str(limit), "PASS" if ok else "FAIL"))
    print("\n%d/%d targets met" % (len(measured) - failures, len(measured)))
    print("METRICS " + json.dumps(metrics, sort_keys=True))
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
