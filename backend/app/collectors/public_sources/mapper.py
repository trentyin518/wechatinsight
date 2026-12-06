"""公开来源字段映射。

统一规则：缺失字段一律 ``None``（绝不伪造 ``0``）。计数类字段若为「10万+」这类
展示值，标记为 ``censored`` 而不转换为精确整数。
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.collectors.base import DataQuality, ProviderAccount, ProviderArticle, ProviderMetric

_CENSORED_MARKERS = ("+", "万", "w", "W", "千", "k", "K")


def parse_count(value: Any) -> tuple[int | None, str]:
    """返回 (数值, 状态)。状态取 exact / censored / missing / unsupported。"""
    if value is None or value == "":
        return None, "missing"
    if isinstance(value, bool):
        return int(value), "exact"
    if isinstance(value, (int, float)):
        return int(value), "exact"
    text = str(value).strip()
    if not text:
        return None, "missing"
    # 「10万+」「1.2w」等展示值 -> 右删失，不伪造精确值
    if any(m in text for m in _CENSORED_MARKERS):
        try:
            base = float(text.replace("+", "").replace("万", "").replace("w", "").replace("W", ""))
        except ValueError:
            return None, "censored"
        multiplier = 10000 if ("万" in text or "w" in text.lower()) else 1000
        return int(base * multiplier), "censored"
    try:
        return int(float(text)), "exact"
    except ValueError:
        return None, "invalid"


def parse_time(value: Any) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    text = str(value).strip()
    if not text:
        return None
    normalized = text.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(normalized)
    except ValueError:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%Y/%m/%d %H:%M", "%Y/%m/%d"):
            try:
                dt = datetime.strptime(text, fmt)
                break
            except ValueError:
                dt = None
        if dt is None:
            return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def map_account(raw: dict[str, Any], *, source: str, source_account_id: str) -> ProviderAccount:
    fans, _fans_status = parse_count(raw.get("estimated_fans"))
    return ProviderAccount(
        source=source,
        source_account_id=source_account_id,
        name=_clean(raw.get("name")),
        wechat_id=_clean(raw.get("wechat_id") or raw.get("alias")),
        avatar_url=_clean(raw.get("avatar_url") or raw.get("avatar")),
        description=_clean(raw.get("description") or raw.get("signature")),
        verification_subject=_clean(raw.get("verification_subject")),
        account_type=_clean(raw.get("account_type")),
        category=_clean(raw.get("category")),
        region=_clean(raw.get("region") or raw.get("ip_wording")),
        estimated_fans=fans,
        article_count=parse_count(raw.get("article_count"))[0],
        observed_at=parse_time(raw.get("observed_at")) or datetime.now(timezone.utc),
        raw=raw,
    )


def map_article(raw: dict[str, Any], *, source: str, source_article_id: str) -> ProviderArticle:
    return ProviderArticle(
        source=source,
        source_article_id=source_article_id,
        account_id=_clean(raw.get("account_id")),
        title=_clean(raw.get("title")),
        article_url=_clean(raw.get("article_url") or raw.get("url")),
        published_at=parse_time(raw.get("published_at") or raw.get("publish_time")),
        content_hash=_clean(raw.get("content_hash")),
        is_original=raw.get("is_original") if isinstance(raw.get("is_original"), bool) else None,
        observed_at=parse_time(raw.get("observed_at")) or datetime.now(timezone.utc),
    )


def map_metrics(raw: dict[str, Any]) -> tuple[ProviderMetric, DataQuality]:
    reads, reads_status = parse_count(raw.get("reads"))
    likes, likes_status = parse_count(raw.get("likes"))
    watching, watching_status = parse_count(raw.get("watching"))
    comments, comments_status = parse_count(raw.get("comments"))
    shares, shares_status = parse_count(raw.get("shares"))
    article_count, ac_status = parse_count(raw.get("article_count"))
    metrics = ProviderMetric(
        reads=reads,
        likes=likes,
        watching=watching,
        comments=comments,
        shares=shares,
        article_count=article_count,
    )
    quality = DataQuality(
        reads_status=reads_status,
        likes_status=likes_status,
        watching_status=watching_status,
        comments_status=comments_status,
        shares_status=shares_status,
        article_count_status=ac_status,
    )
    return metrics, quality


def _clean(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None
