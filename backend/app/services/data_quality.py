"""数据质量校验与来源熔断（V1.1 §9）。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit, urlunsplit

from app.repositories.selfhosted import is_suspicious

__all__ = ["SourceCircuitBreaker", "is_stale", "is_suspicious", "normalize_url"]


def is_stale(observed_at: datetime | None, *, ttl_hours: int, now: datetime | None = None) -> bool:
    """数据是否过期（用于标记 stale）。"""
    if observed_at is None:
        return True
    now = now or datetime.now(timezone.utc)
    return observed_at < now - timedelta(hours=ttl_hours)


def normalize_url(url: str) -> str:
    """规范化 URL 作为文章去重辅助键（去掉 fragment/trailing slash、主机小写）。"""
    raw = (url or "").strip()
    if not raw:
        return ""
    parts = urlsplit(raw)
    scheme = parts.scheme.lower() or "https"
    netloc = parts.netloc.lower()
    path = parts.path.rstrip("/")
    return urlunsplit((scheme, netloc, path, parts.query, ""))


@dataclass
class SourceCircuitBreaker:
    """来源连续失败熔断：达到阈值后在冷却窗口内暂停该来源。"""

    threshold: int = 5
    cooldown_seconds: int = 900
    _failures: dict[str, int] = field(default_factory=dict)
    _open_until: dict[str, datetime] = field(default_factory=dict)

    def record_failure(self, source: str, *, now: datetime | None = None) -> None:
        now = now or datetime.now(timezone.utc)
        count = self._failures.get(source, 0) + 1
        self._failures[source] = count
        if count >= self.threshold:
            self._open_until[source] = now + timedelta(seconds=self.cooldown_seconds)

    def record_success(self, source: str) -> None:
        self._failures.pop(source, None)
        self._open_until.pop(source, None)

    def is_open(self, source: str, *, now: datetime | None = None) -> bool:
        now = now or datetime.now(timezone.utc)
        until = self._open_until.get(source)
        if until is None:
            return False
        if now >= until:
            # 冷却结束，自动半开
            self._open_until.pop(source, None)
            self._failures.pop(source, None)
            return False
        return True

    def reset(self) -> None:
        self._failures.clear()
        self._open_until.clear()
