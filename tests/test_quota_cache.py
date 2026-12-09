import time
import unittest

from services.cache import EmbeddingCache, QueryCache
from services.quota import CircuitBreaker, CircuitState, DegradationTier, QuotaManager


class TestQuotaAndCache(unittest.TestCase):
    def test_quota_reservation_and_reconciliation(self):
        qm = QuotaManager(rpm_limit=5, tpm_limit=1000, rpd_limit=10)
        self.assertEqual(qm.current_tier(), DegradationTier.L0)

        res = qm.reserve(estimated_tokens=650)
        self.assertTrue(res.granted)
        self.assertEqual(qm.current_tier(), DegradationTier.L1)

        qm.reconcile(res, actual_tokens=600)
        self.assertEqual(qm.stats()["total_tokens_used"], 600)

        # Exceeding TPM should deny reservation
        res2 = qm.reserve(estimated_tokens=500)
        self.assertFalse(res2.granted)

    def test_circuit_breaker_transitions(self):
        cb = CircuitBreaker(failure_threshold=2, recovery_timeout=0.05)
        self.assertEqual(cb.state, CircuitState.CLOSED)
        self.assertTrue(cb.allow_request())

        cb.record_failure()
        cb.record_failure()
        self.assertEqual(cb.state, CircuitState.OPEN)
        self.assertFalse(cb.allow_request())

        time.sleep(0.06)
        self.assertEqual(cb.state, CircuitState.HALF_OPEN)
        self.assertTrue(cb.allow_request())

        cb.record_success()
        self.assertEqual(cb.state, CircuitState.CLOSED)

    def test_query_cache_hit_miss_and_invalidation(self):
        qc = QueryCache(max_size=2, ttl_seconds=10)
        k1 = qc.make_key("What is PagedAttention?", "vllm.pdf", "L0")
        self.assertIsNone(qc.get(k1))

        qc.set(k1, {"answer": "PagedAttention manages KV cache.", "sources": ["vllm.pdf:1"]})
        hit = qc.get(k1)
        self.assertIsNotNone(hit)
        self.assertEqual(hit["answer"], "PagedAttention manages KV cache.")
        self.assertEqual(qc.stats()["hits"], 1)
        self.assertEqual(qc.stats()["misses"], 1)

        qc.invalidate()
        self.assertIsNone(qc.get(k1))

    def test_embedding_cache(self):
        ec = EmbeddingCache(max_size=2)
        ec.set("Attention Is All You Need", [0.1, 0.2])
        self.assertEqual(ec.get("  attention is all you need "), [0.1, 0.2])


if __name__ == "__main__":
    unittest.main()
