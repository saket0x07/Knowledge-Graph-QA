"""Curated evaluation harness for Attention Is All You Need & vLLM papers."""
import json
import time
import urllib.request

API_URL = "http://localhost:8000"

EVAL_QUERIES = [
    {"query": "What is Scaled Dot-Product Attention and its scaling factor?", "filename": "attention_is_all_you_need.pdf"},
    {"query": "How does PagedAttention manage KV cache memory in vLLM?", "filename": "vllm_paged_attention.pdf"},
    {"query": "What is the role of multi-head attention in the Transformer?", "filename": "attention_is_all_you_need.pdf"},
]


def run_eval() -> None:
    results = []
    for item in EVAL_QUERIES:
        t0 = time.perf_counter()
        req = urllib.request.Request(
            f"{API_URL}/qa/ask",
            data=json.dumps(item).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        latency_ms = round((time.perf_counter() - t0) * 1000, 1)
        results.append({
            "query": item["query"],
            "tier": data.get("degradation_tier"),
            "cache_hit": data.get("cache_hit"),
            "tokens_used": data.get("tokens_used"),
            "sources_count": len(data.get("sources", [])),
            "latency_ms": latency_ms,
        })
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    run_eval()
