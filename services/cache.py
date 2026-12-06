from datetime import datetime
import threading
import time

from config import IST, MAX_CACHE_AGE_SECONDS

class MemoryCache:
    """Thread-safe in-memory TTL cache storing response data and fetch timestamps."""

    def __init__(self):
        self._store = {}
        self._lock = threading.Lock()

    def get(self, key, ttl_seconds):
        now = time.time()
        with self._lock:
            entry = self._store.get(key)
            if not entry:
                return None
            age = now - entry["stored_at"]
            if age > ttl_seconds or age > MAX_CACHE_AGE_SECONDS:
                self._store.pop(key, None)
                return None
            remaining = max(0, int(round(ttl_seconds - age)))
            return {
                "data": entry["data"],
                "fetched_at": entry["fetched_at"],
                "age_seconds": int(round(age)),
                "expires_in_seconds": remaining,
            }

    def set(self, key, data):
        now = time.time()
        fetched_at = datetime.now(IST).isoformat(timespec="seconds")
        with self._lock:
            self._prune_expired_locked(now)
            self._store[key] = {
                "data": data,
                "stored_at": now,
                "fetched_at": fetched_at,
            }
        return fetched_at
    
    def clear(self):
        with self._lock:
            self._store.clear()

    def _prune_expired_locked(self, now):
        expired = [
            k for k, v in self._store.items()
            if (now - v["stored_at"]) > MAX_CACHE_AGE_SECONDS
        ]
        for k in expired:
            self._store.pop(k, None)

cache = MemoryCache()
    