"""Bounded store for answered row lists.

Keys are the triple a caller asks with.  Stored and handed-out lists are
private copies: a caller that edits an answer cannot reach the store, and a
later ask still sees the answer as it was first assembled.  A capacity of
zero stores nothing.
"""

from __future__ import annotations

from collections import OrderedDict


def _copy_rows(rows):
    return [dict(row) for row in rows]


class Memo:
    """A bounded store for assembled answers."""

    def __init__(self, capacity=8):
        self.capacity = max(0, int(capacity))
        self._items = OrderedDict()
        self.hits = 0
        self.misses = 0

    def take(self, key):
        if key in self._items:
            self.hits += 1
            rows = self._items[key]
            self._items.move_to_end(key)
            return _copy_rows(rows)
        self.misses += 1
        return None

    def hold(self, key, rows):
        if self.capacity <= 0:
            return
        self._items[key] = _copy_rows(rows)
        self._items.move_to_end(key)
        while len(self._items) > self.capacity:
            self._items.popitem(last=False)

    def stats(self):
        return {"hits": self.hits, "misses": self.misses, "size": len(self._items)}
