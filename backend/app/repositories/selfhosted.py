"""自建数据基础仓库：来源登记、来源映射、授权、原始记录、指标快照/状态、每日聚合。

复用既有 ``data_providers``（数据来源）与 ``article_metrics``（指标快照）。
"""

from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, time, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.collectors.base import DataQuality
from app.collectors.status import MISSING, status_of
from app.db.models import ArticleMetric, WechatArticle
from app.db.models_selfhosted import (
    AccountDailyMetric,
    AccountSourceMapping,
    DataAuthorization,
    MetricObservation,
    RawSourceRecord,
)

# 原始记录中必须脱敏的字段（不区分大小写）
_SECRET_KEYS = {
    "token",
    "access_token",
    "refresh_token",
    "authorization",
    "cookie",
    "set-cookie",
    "secret",
    "app_secret",
    "api_key",
    "apikey",
    "x-xmedi-key",
    "password",
    "credential",
    "sessionid",
    "session_id",
}


def sanitize_payload(payload: Any) -> Any:
    """递归脱敏原始响应，过滤凭据/令牌/Cookie。"""
    if isinstance(payload, dict):
        cleaned: dict[str, Any] = {}
        for key, value in payload.items():
            if str(key).lower() in _SECRET_KEYS:
                cleaned[key] = "***"
            else:
                cleaned[key] = sanitize_payload(value)
        return cleaned
    if isinstance(payload, list):
        return [sanitize_payload(item) for item in payload]
    return payload


def get_or_create_source(session: Session, name: str, *, is_enabled: bool = True) -> Any:
    """复用 ``data_providers`` 作为数据来源登记。"""
    from app.db.models import DataProvider

    source = session.scalar(select(DataProvider).where(DataProvider.name == name))
    if source is None:
        source = DataProvider(name=name, is_enabled=is_enabled, config={})
        session.add(source)
        session.flush()
    return source


def get_source_id(session: Session, name: str) -> int | None:
    from app.db.models import DataProvider

    return session.scalar(select(DataProvider.id).where(DataProvider.name == name))


def upsert_source_mapping(
    session: Session,
    *,
    account_id: int,
    source_type: str,
    source_account_id: str,
    source_url: str | None = None,
) -> AccountSourceMapping:
    mapping = session.scalar(
        select(AccountSourceMapping).where(
            AccountSourceMapping.source_type == source_type,
            AccountSourceMapping.source_account_id == source_account_id,
        )
    )
    if mapping is None:
        mapping = AccountSourceMapping(
            account_id=account_id,
            source_type=source_type,
            source_account_id=source_account_id,
            source_url=source_url,
        )
        session.add(mapping)
    else:
        mapping.account_id = account_id
        if source_url:
            mapping.source_url = source_url
    session.flush()
    return mapping


def create_authorization(
    session: Session,
    *,
    grantor: str,
    source_type: str,
    account_id: int | None = None,
    authorization_type: str | None = None,
    granted_scopes: list[str] | None = None,
    granted_at: datetime | None = None,
    expires_at: datetime | None = None,
    evidence_reference: str | None = None,
) -> DataAuthorization:
    auth = DataAuthorization(
        account_id=account_id,
        grantor=grantor,
        source_type=source_type,
        authorization_type=authorization_type,
        granted_scopes=granted_scopes or [],
        granted_at=granted_at or datetime.now(timezone.utc),
        expires_at=expires_at,
        evidence_reference=evidence_reference,
        status="active",
    )
    session.add(auth)
    session.flush()
    return auth


def authorization_active(auth: DataAuthorization | None) -> bool:
    if auth is None:
        return False
    if auth.status != "active" or auth.revoked_at is not None:
        return False
    if auth.expires_at is not None and auth.expires_at < datetime.now(timezone.utc):
        return False
    return True


def store_raw_record(
    session: Session,
    *,
    payload: Any,
    source_id: int | None = None,
    request_id: str | None = None,
    retention_days: int = 90,
) -> RawSourceRecord:
    cleaned = sanitize_payload(payload)
    encoded = json.dumps(cleaned, ensure_ascii=False, sort_keys=True, default=str)
    digest = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
    record = RawSourceRecord(
        source_id=source_id,
        request_id=request_id,
        payload=cleaned,
        payload_hash=digest,
        retention_until=datetime.now(timezone.utc) + timedelta(days=retention_days),
    )
    session.add(record)
    session.flush()
    return record


_METRIC_COLUMNS = {
    "reads": "read_count",
    "likes": "like_count",
    "watching": "wow_count",
    "comments": "comment_count",
    "shares": "share_count",
}


def add_metric_snapshot(
    session: Session,
    *,
    article_id: int,
    provider: str,
    metrics: dict[str, int | None],
    observed_at: datetime | None = None,
    source_id: int | None = None,
    authorization_id: int | None = None,
    raw_payload_id: int | None = None,
    quality: DataQuality | None = None,
) -> ArticleMetric:
    """写入一条指标快照并落各指标状态明细（不覆盖历史）。"""
    obs = observed_at or datetime.now(timezone.utc)
    snapshot = ArticleMetric(
        article_id=article_id,
        provider=provider,
        read_count=metrics.get("reads"),
        like_count=metrics.get("likes"),
        wow_count=metrics.get("watching"),
        comment_count=metrics.get("comments"),
        share_count=metrics.get("shares"),
        observed_at=obs,
        source_id=source_id,
        authorization_id=authorization_id,
        raw_payload_id=raw_payload_id,
    )
    session.add(snapshot)
    session.flush()

    for name in _METRIC_COLUMNS:
        value = metrics.get(name)
        status = getattr(quality, f"{name}_status", None) if quality is not None else None
        status = status or status_of(value)
        session.add(
            MetricObservation(
                snapshot_id=snapshot.id,
                metric_name=name,
                value_numeric=value,
                value_status=status,
                source_observed_at=obs,
            )
        )
    session.flush()
    return snapshot


def is_suspicious(metrics: dict[str, int | None]) -> bool:
    """点赞数大于阅读数等异常。"""
    reads = metrics.get("reads")
    likes = metrics.get("likes")
    return bool(reads is not None and likes is not None and likes > reads)


def _mean(values: list[int]) -> int | None:
    return int(round(sum(values) / len(values))) if values else None


def _total(values: list[int], expected: int) -> int | None:
    # 只有全部 article 都有该指标时才给出总量，否则标记不完整(None)
    return sum(values) if values and len(values) == expected else None


def compute_daily_metrics(session: Session, account_id: int, metric_date: date) -> AccountDailyMetric:
    """从当日各文章最新快照计算账号每日聚合；缺失值不当作 0，记录覆盖度。"""
    day_start = datetime.combine(metric_date, time.min, tzinfo=timezone.utc)
    day_end = day_start + timedelta(days=1)

    rows = list(
        session.execute(
            select(ArticleMetric)
            .join(WechatArticle, WechatArticle.id == ArticleMetric.article_id)
            .where(
                WechatArticle.account_id == account_id,
                ArticleMetric.observed_at >= day_start,
                ArticleMetric.observed_at < day_end,
            )
            .order_by(ArticleMetric.article_id, ArticleMetric.observed_at)
        ).scalars()
    )
    latest: dict[int, ArticleMetric] = {}
    for row in rows:
        latest[row.article_id] = row  # observed_at 升序，最后一条即最新

    snaps = list(latest.values())
    article_count = len(snaps)

    reads = [s.read_count for s in snaps if s.read_count is not None]
    likes = [s.like_count for s in snaps if s.like_count is not None]
    watching = [s.wow_count for s in snaps if s.wow_count is not None]
    comments = [s.comment_count for s in snaps if s.comment_count is not None]
    shares = [s.share_count for s in snaps if s.share_count is not None]

    coverage = (len(reads) / article_count) if article_count else None

    existing = session.scalar(
        select(AccountDailyMetric).where(
            AccountDailyMetric.account_id == account_id,
            AccountDailyMetric.metric_date == metric_date,
        )
    )
    if existing is None:
        existing = AccountDailyMetric(account_id=account_id, metric_date=metric_date)
        session.add(existing)

    existing.article_count = article_count
    existing.avg_reads = _mean(reads)
    existing.avg_likes = _mean(likes)
    existing.avg_watching = _mean(watching)
    existing.total_reads = _total(reads, article_count)
    existing.total_comments = _total(comments, article_count)
    existing.total_shares = _total(shares, article_count)
    existing.data_coverage = coverage
    session.flush()
    return existing
