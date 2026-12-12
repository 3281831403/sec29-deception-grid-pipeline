"""Eleven fixed keys in the finished form: what was taken, what was
refused and why, how many cells the batch covers, the counters, the
busiest cells and a version.

The text form is the same document with sorted keys.  Nothing here reads
the clock, so two runs over the same readings render identical text.
"""

from __future__ import annotations

import json


def _busiest(index):
    counts = {}
    for record in index["records"]:
        if record["state"] != "tripped":
            continue
        key = record["cell"]
        counts[key] = counts.get(key, 0) + 1
    return sorted(counts, key=lambda key: (-counts[key], key))[:3]


def build(state):
    """Collect the counters for a batch."""
    stats = state["stats"]
    store = state["memo"].stats()
    index = state["index"]
    accepted = int(stats.get("accepted", 0))
    return {
        "accepted": accepted,
        "rejected": int(stats.get("rejected", 0)),
        "reject_reasons": dict(sorted(stats.get("reject_reasons", {}).items())),
        "records": accepted,
        "cells": len(index["keys"]),
        "requests": int(stats.get("requests", 0)),
        "served": int(stats.get("served", 0)),
        "memo_hits": int(store["hits"]),
        "memo_misses": int(store["misses"]),
        "top_cells": _busiest(index),
        "version": "1",
    }


def render(report):
    """Render a summary as text."""
    return json.dumps(report, indent=1, sort_keys=True)
