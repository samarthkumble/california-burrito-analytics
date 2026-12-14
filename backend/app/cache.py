"""
A tiny thread-safe LRU cache that, unlike functools.lru_cache, can tell the
caller whether a lookup was a hit. That lets the API return an honest
`X-Cache: HIT|MISS` header and the UI show it.

Why in-process and not Redis: the data is immutable between deploys and the
app runs as one instance, so an in-memory cache is the simplest correct
choice. Keys include the data version, so a new dataset never serves stale
results. With several instances, a shared cache would be the next step.
"""
from __future__ import annotations

import threading
from collections import OrderedDict
from typing import Callable, Hashable, TypeVar

T = TypeVar("T")


class LRUCache:
    def __init__(self, maxsize: int = 512):
        self.maxsize = maxsize
        self._data: OrderedDict[Hashable, object] = OrderedDict()
        self._lock = threading.Lock()
        self.hits = 0
        self.misses = 0

    def get_or_compute(self, key: Hashable, compute: Callable[[], T]) -> tuple[T, bool]:
        with self._lock:
            if key in self._data:
                self._data.move_to_end(key)
                self.hits += 1
                return self._data[key], True  # type: ignore[return-value]
        value = compute()  # computed outside the lock; a rare duplicate compute is harmless
        with self._lock:
            self.misses += 1
            self._data[key] = value
            self._data.move_to_end(key)
            while len(self._data) > self.maxsize:
                self._data.popitem(last=False)
        return value, False

    def info(self) -> dict:
        with self._lock:
            return {"hits": self.hits, "misses": self.misses, "size": len(self._data), "max": self.maxsize}

    def clear(self) -> None:
        with self._lock:
            self._data.clear()
            self.hits = self.misses = 0
