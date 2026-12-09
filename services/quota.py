import threading
import time
from collections import deque
from dataclasses import dataclass
from enum import Enum
from typing import Deque, Dict, Tuple

from core.config import settings


class DegradationTier(str, Enum):
    L0 = "L0"  # <60% util: Full Hybrid GraphRAG
    L1 = "L1"  # 60-80% util: Reduced top_k
    L2 = "L2"  # 80-95% util: Context compression
    L3 = "L3"  # >95% util: Single-pass, strict token cap
    L4 = "L4"  # Circuit Open / RPD exhausted: Extractive Mode (0 LLM calls)
    L5 = "L5"  # Low confidence: Honest refusal


class CircuitState(str, Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitBreaker:
    """Thread-safe circuit breaker for upstream LLM API calls."""

    def __init__(self, failure_threshold: int = 3, recovery_timeout: float = 30.0):
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._last_failure_time = 0.0
        self._lock = threading.Lock()

    @property
    def state(self) -> CircuitState:
        with self._lock:
            if (
                self._state == CircuitState.OPEN
                and (time.monotonic() - self._last_failure_time) >= self.recovery_timeout
            ):
                self._state = CircuitState.HALF_OPEN
            return self._state

    def allow_request(self) -> bool:
        return self.state != CircuitState.OPEN

    def record_success(self) -> None:
        with self._lock:
            self._failure_count = 0
            self._state = CircuitState.CLOSED

    def record_failure(self) -> None:
        with self._lock:
            self._failure_count += 1
            self._last_failure_time = time.monotonic()
            if self._failure_count >= self.failure_threshold:
                self._state = CircuitState.OPEN


@dataclass
class Reservation:
    reservation_id: float
    estimated_tokens: int
    granted: bool


class QuotaManager:
    """Sliding-window RPM/TPM/RPD tracker with two-phase token reservation."""

    def __init__(
        self,
        rpm_limit: int = settings.RPM_LIMIT,
        tpm_limit: int = settings.TPM_LIMIT,
        rpd_limit: int = settings.RPD_LIMIT,
    ):
        self.rpm_limit = rpm_limit
        self.tpm_limit = tpm_limit
        self.rpd_limit = rpd_limit
        self._lock = threading.Lock()
        self._requests_minute: Deque[float] = deque()
        self._tokens_minute: Deque[Tuple[float, int]] = deque()
        self._requests_day: Deque[float] = deque()
        self._reserved_tokens: int = 0
        self._total_tokens_used: int = 0
        self.circuit_breaker = CircuitBreaker()

    def _prune(self, now: float) -> None:
        while self._requests_minute and now - self._requests_minute[0] >= 60.0:
            self._requests_minute.popleft()
        while self._tokens_minute and now - self._tokens_minute[0][0] >= 60.0:
            self._tokens_minute.popleft()
        while self._requests_day and now - self._requests_day[0] >= 86400.0:
            self._requests_day.popleft()

    def utilization(self) -> Dict[str, float]:
        now = time.monotonic()
        with self._lock:
            self._prune(now)
            rpm_util = len(self._requests_minute) / max(self.rpm_limit, 1)
            tpm_used = sum(t for _, t in self._tokens_minute) + self._reserved_tokens
            tpm_util = tpm_used / max(self.tpm_limit, 1)
            rpd_util = len(self._requests_day) / max(self.rpd_limit, 1)
            return {
                "rpm_util": round(rpm_util, 4),
                "tpm_util": round(tpm_util, 4),
                "rpd_util": round(rpd_util, 4),
                "max_util": round(max(rpm_util, tpm_util, rpd_util), 4),
            }

    def current_tier(self) -> DegradationTier:
        if not self.circuit_breaker.allow_request():
            return DegradationTier.L4
        util = self.utilization()
        if util["rpd_util"] >= 1.0:
            return DegradationTier.L4
        max_u = util["max_util"]
        if max_u >= 0.95:
            return DegradationTier.L3
        if max_u >= 0.80:
            return DegradationTier.L2
        if max_u >= 0.60:
            return DegradationTier.L1
        return DegradationTier.L0

    def reserve(self, estimated_tokens: int = 1500) -> Reservation:
        now = time.monotonic()
        with self._lock:
            self._prune(now)
            if not self.circuit_breaker.allow_request():
                return Reservation(now, 0, False)
            if len(self._requests_day) >= self.rpd_limit:
                return Reservation(now, 0, False)
            if len(self._requests_minute) >= self.rpm_limit:
                return Reservation(now, 0, False)
            tpm_used = sum(t for _, t in self._tokens_minute) + self._reserved_tokens
            if tpm_used + estimated_tokens > self.tpm_limit:
                return Reservation(now, 0, False)

            self._requests_minute.append(now)
            self._requests_day.append(now)
            self._reserved_tokens += estimated_tokens
            return Reservation(now, estimated_tokens, True)

    def reconcile(self, reservation: Reservation, actual_tokens: int) -> None:
        if not reservation.granted:
            return
        now = time.monotonic()
        with self._lock:
            self._reserved_tokens = max(0, self._reserved_tokens - reservation.estimated_tokens)
            self._tokens_minute.append((now, actual_tokens))
            self._total_tokens_used += actual_tokens

    def stats(self) -> Dict[str, object]:
        util = self.utilization()
        return {
            "tier": self.current_tier().value,
            "circuit_breaker": self.circuit_breaker.state.value,
            "total_tokens_used": self._total_tokens_used,
            "limits": {
                "rpm": self.rpm_limit,
                "tpm": self.tpm_limit,
                "rpd": self.rpd_limit,
            },
            "utilization": util,
        }


quota_manager = QuotaManager()
