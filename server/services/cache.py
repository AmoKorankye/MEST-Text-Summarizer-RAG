"""
In-memory TTL cache for Kwaks AI Assistant.

Thread-safe, no external dependencies — suitable for fly.io where ephemeral
filesystem means no DB or Redis is available. Each dyno gets its own process
cache; that's fine for this workload.
"""

import time
import threading
from typing import Any, Optional


class TTLCache:
    """
    A simple thread-safe in-memory cache with per-entry time-to-live.

    Usage::

        cache = TTLCache(ttl=3600, maxsize=256)
        cache.set("key", value)
        value = cache.get("key")          # None if missing or expired
        value = cache.get("key", default) # custom default
    """

    def __init__(self, ttl: int = 3600, maxsize: int = 256):
        """
        Args:
            ttl:     Seconds before an entry expires (default 1 hour).
            maxsize: Maximum number of entries. When full, the oldest entry
                     is evicted before inserting a new one.
        """
        self._ttl = ttl
        self._maxsize = maxsize
        self._store: dict[str, tuple[Any, float]] = {}  # key → (value, expires_at)
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get(self, key: str, default: Any = None) -> Any:
        """Return the cached value or *default* if missing/expired."""
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return default
            value, expires_at = entry
            if time.monotonic() > expires_at:
                del self._store[key]
                return default
            return value

    def set(self, key: str, value: Any) -> None:
        """Store *value* under *key* with the configured TTL."""
        with self._lock:
            # Evict expired entries first; if still at capacity, drop oldest.
            self._evict_expired()
            if len(self._store) >= self._maxsize:
                oldest_key = next(iter(self._store))
                del self._store[oldest_key]
            self._store[key] = (value, time.monotonic() + self._ttl)

    def delete(self, key: str) -> None:
        """Remove an entry manually (no-op if absent)."""
        with self._lock:
            self._store.pop(key, None)

    def clear(self) -> None:
        """Flush all entries."""
        with self._lock:
            self._store.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._store)

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    def _evict_expired(self) -> None:
        """Remove all expired entries. Must be called with _lock held."""
        now = time.monotonic()
        expired = [k for k, (_, exp) in self._store.items() if now > exp]
        for k in expired:
            del self._store[k]


# ---------------------------------------------------------------------------
# Module-level singletons — one cache per expensive resource.
# ---------------------------------------------------------------------------

# Caches scraped article content keyed by URL.  1-hour TTL, up to 512 URLs.
url_cache: TTLCache = TTLCache(ttl=3600, maxsize=512)
