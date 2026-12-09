from fastapi import APIRouter
from typing import Any, Dict

from services.cache import query_cache
from services.quota import quota_manager

router = APIRouter(prefix="/metrics", tags=["Observability & Quota"])


@router.get("", summary="Get live quota utilization, degradation tier, and cache stats", response_model=Dict[str, Any])
async def get_metrics():
    return {
        "quota": quota_manager.stats(),
        "cache": query_cache.stats(),
    }
