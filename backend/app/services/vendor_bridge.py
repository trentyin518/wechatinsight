"""把 vendor 采集通道的输出写入自建数据模型（自有模型为权威）。

- 账号：按 ``(source_type, source_account_id)`` 复用，非空字段增量更新；
- 文章：按规范化 URL 去重；
- 指标：``add_metric_snapshot`` 写快照 + 各指标状态（不覆盖历史）；
- 原始记录：``store_raw_record`` 脱敏 + 保留期限。

仅写本地库；vendor 只是采集通道，产品读取的是自建模型。
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.collectors.base import (
    AuthorizedMetrics,
    DataProvider,
    DataProviderError,
    ProviderAccount,
    ProviderArticle,
)
from app.db.models import WechatAccount, WechatArticle
from app.db.models_selfhosted import AccountSourceMapping
from app.repositories import selfhosted as repo
from app.services.data_quality import normalize_url

__all__ = ["persist_vendor_collection", "collect_vendor_account"]

_ACCOUNT_FIELDS = (
    "wechat_id",
    "avatar_url",
    "description",
    "verification_subject",
    "account_type",
    "category",
    "region",
    "estimated_fans",
    "article_count",
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _apply_account_fields(acc: WechatAccount, account: ProviderAccount) -> None:
    for attr in _ACCOUNT_FIELDS:
        value = getattr(account, attr, None)
        if value is not None:
            setattr(acc, attr, value)
    acc.last_seen_at = _utcnow()


def _get_or_create_account(
    session: Session, vendor: str, account: ProviderAccount
) -> tuple[WechatAccount, bool]:
    mapping = session.scalar(
        select(AccountSourceMapping).where(
            AccountSourceMapping.source_type == vendor,
            AccountSourceMapping.source_account_id == account.source_account_id,
        )
    )
    if mapping is not None:
        acc = session.get(WechatAccount, mapping.account_id)
        if acc is not None:
            _apply_account_fields(acc, account)
            session.flush()
            return acc, False

    acc = WechatAccount(
        name=account.name or account.source_account_id,
        wechat_id=account.wechat_id,
        avatar_url=account.avatar_url,
        description=account.description,
        primary_provider=vendor,
        monitoring_tier="L2",
        first_seen_at=_utcnow(),
        last_seen_at=_utcnow(),
    )
    session.add(acc)
    session.flush()
    _apply_account_fields(acc, account)
    repo.upsert_source_mapping(
        session,
        account_id=acc.id,
        source_type=vendor,
        source_account_id=account.source_account_id,
    )
    return acc, True


def _get_or_create_article(
    session: Session, vendor: str, account_id: int, art: ProviderArticle
) -> tuple[WechatArticle, bool]:
    norm = normalize_url(art.article_url or "") or (art.content_hash or art.source_article_id)
    existing = (
        session.scalar(
            select(WechatArticle).where(
                WechatArticle.provider == vendor,
                WechatArticle.normalized_url == norm,
            )
        )
        if norm
        else None
    )
    if existing is not None:
        return existing, False
    article = WechatArticle(
        account_id=account_id,
        provider=vendor,
        provider_article_id=art.source_article_id,
        title=art.title or "(无标题)",
        article_url=art.article_url or "about:blank",
        normalized_url=norm or art.source_article_id,
        published_at=art.published_at,
        content_hash=art.content_hash,
    )
    session.add(article)
    session.flush()
    return article, True


def persist_vendor_collection(
    session: Session,
    *,
    vendor: str,
    account: ProviderAccount,
    articles: list[ProviderArticle],
    metrics_by_key: dict[str, AuthorizedMetrics] | None = None,
) -> dict[str, int]:
    """把一次 vendor 采集结果落库到自建模型。"""
    source = repo.get_or_create_source(session, vendor)
    raw = repo.store_raw_record(
        session,
        payload={
            "vendor": vendor,
            "account": account.source_account_id,
            "article_count": len(articles),
        },
        source_id=source.id,
    )
    acc, account_created = _get_or_create_account(session, vendor, account)

    created_articles = 0
    snapshots = 0
    metrics_by_key = metrics_by_key or {}
    observed_at = _utcnow()
    for art in articles:
        article, created = _get_or_create_article(session, vendor, acc.id, art)
        created_articles += int(created)
        m = metrics_by_key.get(art.source_article_id)
        if m is None and art.article_url:
            m = metrics_by_key.get(art.article_url)
        if m is not None:
            repo.add_metric_snapshot(
                session,
                article_id=article.id,
                provider=vendor,
                metrics={
                    "reads": m.reads,
                    "likes": m.likes,
                    "watching": m.watching,
                    "comments": m.comments,
                    "shares": m.shares,
                },
                observed_at=observed_at,
                source_id=source.id,
                raw_payload_id=raw.id,
            )
            snapshots += 1

    return {
        "account_created": int(account_created),
        "articles_created": created_articles,
        "snapshots": snapshots,
    }


async def collect_vendor_account(
    session: Session,
    adapter: DataProvider,
    account_key: str,
    *,
    page_size: int = 20,
    fetch_metrics: bool = True,
) -> dict[str, int]:
    """通过 vendor 采集通道采集一个账号（资料+文章+指标）并写入自建模型。"""
    account = await adapter.get_account_profile(account_key)
    if account is None:
        raise DataProviderError(f"{adapter.source} 未返回账号资料: {account_key}")

    articles = await adapter.discover_articles(
        account_key, page_size=page_size, account_name=account.name
    )

    metrics_by_key: dict[str, AuthorizedMetrics] = {}
    if fetch_metrics:
        for art in articles:
            key = art.article_url or art.source_article_id
            m = await adapter.get_authorized_metrics(account_key, key)
            if m is not None:
                metrics_by_key[art.source_article_id] = m
                if art.article_url:
                    metrics_by_key[art.article_url] = m

    return persist_vendor_collection(
        session, vendor=adapter.source, account=account, articles=articles, metrics_by_key=metrics_by_key
    )
