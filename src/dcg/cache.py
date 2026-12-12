"""Bounded store for answered row lists.

Keys are the triple a caller asks with.  The store keeps its own copy of
every answer, and hands out a fresh copy on every read, so a caller that
mutates the list it was given cannot disturb a later answer.
"""

from __future__ import annotations

from collections import OrderedDict


def clone(rows):
    """A shallow, mutable copy safe to hand to a caller."""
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
            self._items.move_to_end(key)
            return clone(self._items[key])
        self.misses += 1
        return None

    def hold(self, key, rows):
        if self.capacity <= 0:
            return
        self._items[key] = clone(rows)
        self._items.move_to_end(key)
        while len(self._items) > self.capacity:
            self._items.popitem(last=False)

    def stats(self):
        return {"hits": self.hits, "misses": self.misses, "size": len(self._items)}
