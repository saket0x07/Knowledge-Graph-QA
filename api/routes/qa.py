import json
import time
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import Dict, Any, Optional

from services.retrieval import hybrid_search, assemble_context
from services.generation import generate_answer, verify_groundedness
from services.cache import query_cache
from services.quota import DegradationTier, quota_manager
from services.telemetry import log_trace

router = APIRouter(prefix="/qa", tags=["QA Generation"])

class AskRequest(BaseModel):
    query: str
    top_k: int = 5
    filename: Optional[str] = None

@router.post("/ask", summary="Ask a question and get an LLM-generated answer based on the knowledge graph", response_model=Dict[str, Any])
async def ask_question(request: AskRequest):
    try:
        tier = quota_manager.current_tier()
        cache_key = query_cache.make_key(request.query, request.filename, tier.value)
        cached = query_cache.get(cache_key)
        if cached is not None:
            cached["cache_hit"] = True
            cached["tokens_used"] = 0
            return cached

        effective_k = request.top_k
        if tier in (DegradationTier.L1, DegradationTier.L2, DegradationTier.L3):
            effective_k = min(request.top_k, 3)

        results = hybrid_search(request.query, effective_k, request.filename)
        
        context_str = assemble_context(results)
        
        answer, tokens_used, used_tier = generate_answer(request.query, context_str)

        response_payload = {
            "query": request.query,
            "answer": answer,
            "context_used": context_str,
            "cypher_query": results.get("cypher_query", ""),
            "sources": results.get("sources", []),
            "cache_hit": False,
            "degradation_tier": used_tier,
            "tokens_used": tokens_used,
        }

        if verify_groundedness(answer, context_str) and used_tier != DegradationTier.L4.value:
            query_cache.set(cache_key, response_payload)

        log_trace({
            "query": request.query,
            "tier": used_tier,
            "cache_hit": False,
            "tokens_used": tokens_used,
            "sources_count": len(response_payload["sources"]),
        })
        return response_payload
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/ask/stream", summary="Stream QA answer via Server-Sent Events (SSE)")
async def ask_question_stream(request: AskRequest):
    t0 = time.perf_counter()
    result = await ask_question(request)
    latency_ms = round((time.perf_counter() - t0) * 1000, 1)

    def event_stream():
        for word in result["answer"].split(" "):
            yield f"data: {json.dumps({'token': word + ' '})}\n\n"
        meta = {
            "done": True,
            "cache_hit": result.get("cache_hit", False),
            "degradation_tier": result.get("degradation_tier", "L0"),
            "tokens_used": result.get("tokens_used", 0),
            "sources": result.get("sources", []),
            "latency_ms": latency_ms,
        }
        yield f"data: {json.dumps(meta)}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")
