"""运营者/机构导入字段映射。"""

from __future__ import annotations

from datetime import datetime, timezone

from app.collectors.base import DataQuality, ProviderAccount, ProviderArticle, ProviderMetric
from app.collectors.operator_import.validation import METRIC_STATUSES, get_field
from app.collectors.public_sources.mapper import parse_count, parse_time


def to_account(row: dict[str, str]) -> ProviderAccount:
    account_key = get_field(row, "account_key") or ""
    return ProviderAccount(
        source="operator_import",
        source_account_id=account_key,
        name=get_field(row, "name"),
        wechat_id=get_field(row, "wechat_id"),
        avatar_url=get_field(row, "avatar_url"),
        description=get_field(row, "description"),
        verification_subject=get_field(row, "verification_subject"),
        account_type=get_field(row, "account_type"),
        category=get_field(row, "category"),
        region=get_field(row, "region"),
        estimated_fans=parse_count(get_field(row, "estimated_fans"))[0],
        article_count=parse_count(get_field(row, "article_count"))[0],
        observed_at=parse_time(get_field(row, "observed_at")) or datetime.now(timezone.utc),
        raw=dict(row),
    )


def to_article(row: dict[str, str]) -> ProviderArticle:
    return ProviderArticle(
        source="operator_import",
        source_article_id=get_field(row, "article_key") or "",
        account_id=get_field(row, "account_key"),
        title=get_field(row, "title"),
        article_url=get_field(row, "article_url"),
        published_at=parse_time(get_field(row, "published_at")),
        content_hash=get_field(row, "content_hash"),
        is_original=_to_bool(get_field(row, "is_original")),
        observed_at=parse_time(get_field(row, "observed_at")) or datetime.now(timezone.utc),
    )


def to_metric(row: dict[str, str]) -> dict:
    """返回 metric 观测的规整结构（含状态、观察时间、授权引用）。"""
    reads, reads_status = parse_count(get_field(row, "reads"))
    likes, likes_status = parse_count(get_field(row, "likes"))
    watching, watching_status = parse_count(get_field(row, "watching"))
    comments, comments_status = parse_count(get_field(row, "comments"))
    shares, shares_status = parse_count(get_field(row, "shares"))
    return {
        "account_key": get_field(row, "account_key"),
        "article_key": get_field(row, "article_key"),
        "metric": ProviderMetric(
            reads=reads, likes=likes, watching=watching, comments=comments, shares=shares
        ),
        "quality": DataQuality(
            reads_status=_status(get_field(row, "reads_status"), reads_status),
            likes_status=_status(get_field(row, "likes_status"), likes_status),
            watching_status=_status(get_field(row, "watching_status"), watching_status),
            comments_status=_status(get_field(row, "comments_status"), comments_status),
            shares_status=_status(get_field(row, "shares_status"), shares_status),
        ),
        "observed_at": parse_time(get_field(row, "observed_at")) or datetime.now(timezone.utc),
        "authorization_id": int(get_field(row, "authorization_id") or 0),
    }


def _status(explicit: str | None, derived: str) -> str:
    if explicit and explicit in METRIC_STATUSES:
        return explicit
    return derived


def _to_bool(value: str | None) -> bool | None:
    if value is None:
        return None
    return value.strip().lower() in {"1", "true", "yes", "y", "是", "原创"}
