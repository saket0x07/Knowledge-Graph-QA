import json
import os
import threading
import time
from typing import Any, Dict

_TRACE_LOCK = threading.Lock()
DEFAULT_TRACE_PATH = "data/traces.jsonl"


def log_trace(event: Dict[str, Any], path: str = DEFAULT_TRACE_PATH) -> None:
    """Append a structured JSONL trace event for observability and eval."""
    record = {"timestamp": time.time(), **event}
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    line = json.dumps(record, ensure_ascii=False)
    with _TRACE_LOCK:
        with open(path, "a", encoding="utf-8") as f:
            f.write(line + "\n")
