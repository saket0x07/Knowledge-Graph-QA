import json
import os
import tempfile
import unittest

from services.rrf import bm25_rank, reciprocal_rank_fusion
from services.telemetry import log_trace


class TestRRFAndTelemetry(unittest.TestCase):
    def test_bm25_and_rrf(self):
        docs = [
            "Attention Is All You Need introduces Scaled Dot-Product Attention.",
            "vLLM uses PagedAttention to manage KV cache memory efficiently.",
            "Knowledge graphs store entities and relationships in Neo4j.",
        ]
        bm25_res = bm25_rank("PagedAttention KV cache", docs)
        self.assertEqual(bm25_res[0][0], 1)

        fused = reciprocal_rank_fusion([["d1", "d2", "d3"], ["d2", "d1"]])
        self.assertEqual(fused[0][0], "d1")
        self.assertEqual(fused[1][0], "d2")

    def test_log_trace(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            trace_path = os.path.join(tmpdir, "traces.jsonl")
            log_trace({"query": "test", "tier": "L0", "cache_hit": True}, path=trace_path)
            with open(trace_path, "r", encoding="utf-8") as f:
                lines = f.readlines()
            self.assertEqual(len(lines), 1)
            parsed = json.loads(lines[0])
            self.assertEqual(parsed["tier"], "L0")
            self.assertTrue(parsed["cache_hit"])


if __name__ == "__main__":
    unittest.main()
