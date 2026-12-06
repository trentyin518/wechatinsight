"""按来源独立的采集管线（V1.1 §3.3 / §8）。

- 每个来源独立运行：单个来源失败不阻断其他来源（隔离）。
- 失败可重试；可暂停/恢复；可选熔断。
- 幂等由 handler 负责（仓库侧 upsert / 唯一键去重，重复运行不产生重复记录）。
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from app.collectors.base import DataProvider
from app.services.data_quality import SourceCircuitBreaker

__all__ = ["CollectionPipeline", "SourceResult"]

Handler = Callable[[str, DataProvider], Awaitable[int]]


@dataclass(slots=True)
class SourceResult:
    source: str
    ok: bool
    written: int = 0
    attempts: int = 0
    error: str | None = None


class CollectionPipeline:
    def __init__(
        self,
        *,
        max_retries: int = 2,
        breaker: SourceCircuitBreaker | None = None,
        retry_delay_seconds: float = 0.0,
    ) -> None:
        self.max_retries = max_retries
        self.breaker = breaker
        self.retry_delay_seconds = retry_delay_seconds
        self._paused: set[str] = set()

    def pause(self, source: str) -> None:
        self._paused.add(source)

    def resume(self, source: str) -> None:
        self._paused.discard(source)

    def is_paused(self, source: str) -> bool:
        return source in self._paused

    async def run(
        self, sources: list[tuple[str, DataProvider]], handler: Handler
    ) -> list[SourceResult]:
        results: list[SourceResult] = []
        for name, adapter in sources:
            results.append(await self._run_one(name, adapter, handler))
        return results

    async def _run_one(self, name: str, adapter: DataProvider, handler: Handler) -> SourceResult:
        if name in self._paused:
            return SourceResult(name, ok=False, error="paused")
        if self.breaker is not None and self.breaker.is_open(name):
            return SourceResult(name, ok=False, error="circuit_open")

        attempt = 0
        last_error: Exception | None = None
        while attempt <= self.max_retries:
            attempt += 1
            try:
                written = await handler(name, adapter)
                if self.breaker is not None:
                    self.breaker.record_success(name)
                return SourceResult(name, ok=True, written=written, attempts=attempt)
            except Exception as exc:  # 单来源失败，隔离并继续其他来源
                last_error = exc
                if self.breaker is not None:
                    self.breaker.record_failure(name)
                if self.retry_delay_seconds and attempt <= self.max_retries:
                    await asyncio.sleep(self.retry_delay_seconds)
        return SourceResult(name, ok=False, attempts=attempt, error=str(last_error))
