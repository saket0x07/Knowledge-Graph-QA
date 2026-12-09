import hashlib
import threading
import time
from collections import OrderedDict
from typing import Any, Dict, Optional, Tuple

from core.config import settings


class QueryCache:
    """Thread-safe TTL + LRU cache (`cache {}`) for verified QA responses."""

    def __init__(
        self,
        max_size: int = settings.CACHE_MAX_SIZE,
        ttl_seconds: int = settings.CACHE_TTL_SECONDS,
    ):
        self.max_size = max_size
        self.ttl_seconds = ttl_seconds
        self._cache: OrderedDict[str, Tuple[float, Dict[str, Any]]] = OrderedDict()
        self._lock = threading.Lock()
        self.hits = 0
        self.misses = 0

    @staticmethod
    def make_key(question: str, filename: Optional[str] = None, tier: str = "L0") -> str:
        norm_q = " ".join(question.lower().strip().split())
        raw = f"{norm_q}|{filename or '*'}|{tier}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def get(self, key: str) -> Optional[Dict[str, Any]]:
        now = time.monotonic()
        with self._lock:
            entry = self._cache.get(key)
            if entry is None:
                self.misses += 1
                return None
            expires_at, payload = entry
            if now >= expires_at:
                del self._cache[key]
                self.misses += 1
                return None
            self._cache.move_to_end(key)
            self.hits += 1
            return dict(payload)

    def set(self, key: str, payload: Dict[str, Any]) -> None:
        now = time.monotonic()
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
            self._cache[key] = (now + self.ttl_seconds, dict(payload))
            while len(self._cache) > self.max_size:
                self._cache.popitem(last=False)

    def invalidate(self) -> None:
        with self._lock:
            self._cache.clear()

    def stats(self) -> Dict[str, Any]:
        with self._lock:
            total = self.hits + self.misses
            return {
                "size": len(self._cache),
                "max_size": self.max_size,
                "ttl_seconds": self.ttl_seconds,
                "hits": self.hits,
                "misses": self.misses,
                "hit_rate": round(self.hits / total, 4) if total > 0 else 0.0,
            }


class EmbeddingCache:
    """In-memory LRU cache for query embeddings."""

    def __init__(self, max_size: int = 1024):
        self.max_size = max_size
        self._cache: OrderedDict[str, Any] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, text: str) -> Optional[Any]:
        key = " ".join(text.lower().strip().split())
        with self._lock:
            if key not in self._cache:
                return None
            self._cache.move_to_end(key)
            return self._cache[key]

    def set(self, text: str, vector: Any) -> None:
        key = " ".join(text.lower().strip().split())
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
            self._cache[key] = vector
            while len(self._cache) > self.max_size:
                self._cache.popitem(last=False)


query_cache = QueryCache()
embedding_cache = EmbeddingCache()
