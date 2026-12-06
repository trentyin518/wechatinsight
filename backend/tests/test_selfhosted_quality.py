"""自建数据基础质量/授权/来源许可/采集管线单测。"""

from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta, timezone

import pytest

from app.db.models import JobStatus, SyncJob
from app.repositories import selfhosted as repo
from app.services.authorization import revoke_authorization, should_skip_authorized
from app.services.collection_pipeline import CollectionPipeline
from app.services.data_quality import SourceCircuitBreaker, is_stale, normalize_url
from app.services.data_sources import LicenseError, register_source, source_license_summary
from app.services.quality_report import build_quality_report
from test_selfhosted_foundation import _make_account, _make_article


def test_normalize_url_dedup() -> None:
    a = normalize_url("https://MP.weixin.qq.com/s/abc/")
    b = normalize_url("https://mp.weixin.qq.com/s/abc#frag")
    assert a == b == "https://mp.weixin.qq.com/s/abc"


def test_is_stale() -> None:
    now = datetime(2026, 1, 10, tzinfo=timezone.utc)
    assert is_stale(now - timedelta(hours=48), ttl_hours=24, now=now) is True
    assert is_stale(now - timedelta(hours=1), ttl_hours=24, now=now) is False
    assert is_stale(None, ttl_hours=24, now=now) is True


def test_circuit_breaker_opens_and_recovers() -> None:
    br = SourceCircuitBreaker(threshold=2, cooldown_seconds=60)
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    br.record_failure("op", now=now)
    assert br.is_open("op", now=now) is False
    br.record_failure("op", now=now)
    assert br.is_open("op", now=now) is True
    # 冷却后自动半开
    assert br.is_open("op", now=now + timedelta(seconds=61)) is False
    br.record_success("op")


def test_register_source_requires_evidence_for_authorized(session) -> None:
    with pytest.raises(LicenseError):
        register_source(session, "operator_import", is_authorized=True)

    register_source(
        session,
        "operator_import",
        license_basis="运营者授权协议",
        allowed_fields=["reads", "likes"],
        retention_days=90,
        is_authorized=True,
        evidence_reference="contract-2026-001",
    )
    summary = source_license_summary(session, "operator_import")
    assert summary["is_authorized"] is True
    assert summary["allowed_fields"] == ["reads", "likes"]
    assert summary["retention_days"] == 90


def test_authorization_revoke_then_skip(session) -> None:
    acc = _make_account(session)
    auth = repo.create_authorization(
        session, grantor="运营者A", source_type="operator_import", account_id=acc.id
    )
    assert should_skip_authorized(session, auth.id) is False
    revoke_authorization(session, auth)
    assert should_skip_authorized(session, auth.id) is True
    assert should_skip_authorized(session, None) is True


def test_pipeline_isolates_failures_and_retries() -> None:
    pipeline = CollectionPipeline(max_retries=1)
    calls: dict[str, int] = {}

    async def handler(name: str, _adapter) -> int:
        calls[name] = calls.get(name, 0) + 1
        if name == "bad":
            raise RuntimeError("boom")
        return 3

    results = asyncio.run(pipeline.run([("good", object()), ("bad", object())], handler))
    by_name = {r.source: r for r in results}
    assert by_name["good"].ok is True and by_name["good"].written == 3
    assert by_name["bad"].ok is False and by_name["bad"].attempts == 2  # 1 + 1 重试
    # 隔离：bad 失败不影响 good
    assert calls["good"] == 1


def test_pipeline_pause_and_breaker() -> None:
    breaker = SourceCircuitBreaker(threshold=1)
    pipeline = CollectionPipeline(breaker=breaker)
    pipeline.pause("paused_src")

    async def handler(name: str, _adapter) -> int:
        return 1

    results = asyncio.run(pipeline.run([("paused_src", object())], handler))
    assert results[0].ok is False and results[0].error == "paused"

    # 触发熔断后该来源被短路
    asyncio.run(pipeline.run([("flaky", object())], _raising))
    assert breaker.is_open("flaky") is True
    results = asyncio.run(pipeline.run([("flaky", object())], handler))
    assert results[0].error == "circuit_open"


async def _raising(_name: str, _adapter) -> int:
    raise RuntimeError("boom")


def test_quality_report(session) -> None:
    acc = _make_account(session)
    art = _make_article(session, acc.id)
    repo.upsert_source_mapping(
        session, account_id=acc.id, source_type="operator_import", source_account_id="acc_1"
    )
    repo.add_metric_snapshot(session, article_id=art.id, provider="op", metrics={"reads": 100})
    repo.compute_daily_metrics(session, acc.id, date(2026, 1, 2))
    session.add(SyncJob(job_type="SYNC_ARTICLES", target_type="ACCOUNT", target_id=acc.id, provider="op", status=JobStatus.SUCCESS))
    session.add(SyncJob(job_type="SYNC_METRICS", target_type="ARTICLE", target_id=art.id, provider="op", status=JobStatus.FAILED))
    session.flush()

    report = build_quality_report(session)
    assert report["accounts"] == 1
    assert report["source_mappings"] == 1
    assert report["metric_snapshots"] == 1
    assert report["daily_metric_rows"] == 1
    assert report["job_success_rate"] == 0.5
    assert report["job_failed"] == 1
