"""运营者/机构 CSV 导入落库管线（端到端）。

把 ``import_csv`` 解析出的统一结构写入本地库：
账号（按来源映射复用以避免重复）-> 文章（按规范化 URL 去重）-> 指标快照（按
article+provider+observed_at 去重，重跑同文件不产生重复快照）。
全程仅本地库，不调用任何第三方 provider。
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.collectors.operator_import.csv_importer import ImportReport
from app.db.models import ArticleMetric, WechatAccount, WechatArticle
from app.db.models_selfhosted import AccountSourceMapping
from app.repositories import selfhosted as repo
from app.services.data_quality import normalize_url

__all__ = ["persist_operator_import", "persist_operator_accounts"]

# 运营者导入可携带的账号资料字段；非空才增量更新（不覆盖已有值）。
_PROFILE_FIELDS = (
    "name",
    "wechat_id",
    "avatar_url",
    "description",
    "verification_subject",
    "account_type",
    "category",
    "region",
    "estimated_fans",
)


def _apply_profile(account: WechatAccount, data) -> None:
    """用导入的非空账号资料字段增量更新账号。"""
    for attr in _PROFILE_FIELDS:
        value = getattr(data, attr, None)
        if value is not None:
            setattr(account, attr, value)


def _snapshot_exists(session: Session, article_id: int, provider: str, observed_at: datetime) -> bool:
    existing = session.scalar(
        select(ArticleMetric.id).where(
            ArticleMetric.article_id == article_id,
            ArticleMetric.provider == provider,
            ArticleMetric.observed_at == observed_at,
        )
    )
    return existing is not None


def persist_operator_import(
    session: Session,
    report: ImportReport,
    *,
    source_type: str = "operator_import",
    provider: str = "operator_import",
) -> dict[str, int]:
    created_accounts = 0
    reused_accounts = 0
    created_articles = 0
    reused_articles = 0
    snapshots = 0
    skipped_snapshots = 0

    for row in report.rows:
        acc = row["account"]
        art = row.get("article")

        mapping = session.scalar(
            select(AccountSourceMapping).where(
                AccountSourceMapping.source_type == source_type,
                AccountSourceMapping.source_account_id == acc.source_account_id,
            )
        )
        if mapping is not None:
            account = session.get(WechatAccount, mapping.account_id)
            reused_accounts += 1
        else:
            account = WechatAccount(
                name=acc.name or acc.source_account_id,
                wechat_id=acc.wechat_id,
                avatar_url=acc.avatar_url,
                description=acc.description,
                primary_provider=provider,
                monitoring_tier="L2",
                first_seen_at=datetime.now(timezone.utc),
                last_seen_at=datetime.now(timezone.utc),
            )
            session.add(account)
            session.flush()
            repo.upsert_source_mapping(
                session,
                account_id=account.id,
                source_type=source_type,
                source_account_id=acc.source_account_id,
            )
            created_accounts += 1

        if account is not None:
            _apply_profile(account, acc)
            session.flush()

        if art is None:
            continue

        norm = normalize_url(art.article_url or "") or (art.content_hash or art.source_article_id)
        article = (
            session.scalar(
                select(WechatArticle).where(
                    WechatArticle.provider == provider,
                    WechatArticle.normalized_url == norm,
                )
            )
            if norm
            else None
        )
        if article is None:
            article = WechatArticle(
                account_id=account.id,
                provider=provider,
                provider_article_id=art.source_article_id,
                title=art.title or "(无标题)",
                article_url=art.article_url or "about:blank",
                normalized_url=norm or art.source_article_id,
                published_at=art.published_at,
                content_hash=art.content_hash,
            )
            session.add(article)
            session.flush()
            created_articles += 1
        else:
            reused_articles += 1

        observed_at = row.get("observed_at") or datetime.now(timezone.utc)
        if _snapshot_exists(session, article.id, provider, observed_at):
            skipped_snapshots += 1
            continue

        metrics: dict[str, Any] = {
            "reads": row["metrics"].reads,
            "likes": row["metrics"].likes,
            "watching": row["metrics"].watching,
            "comments": row["metrics"].comments,
            "shares": row["metrics"].shares,
        }
        repo.add_metric_snapshot(
            session,
            article_id=article.id,
            provider=provider,
            metrics=metrics,
            observed_at=observed_at,
            quality=row.get("data_quality"),
        )
        snapshots += 1

    return {
        "created_accounts": created_accounts,
        "reused_accounts": reused_accounts,
        "created_articles": created_articles,
        "reused_articles": reused_articles,
        "snapshots": snapshots,
        "skipped_snapshots": skipped_snapshots,
        "row_errors": len(report.errors),
    }


def persist_operator_accounts(
    session: Session,
    accounts: list[Any],
    *,
    source_type: str = "operator_import",
    provider: str = "operator_import",
) -> dict[str, int]:
    """纯账号清单落库：按来源映射复用，不重复创建。"""
    created = 0
    reused = 0
    for acc in accounts:
        mapping = session.scalar(
            select(AccountSourceMapping).where(
                AccountSourceMapping.source_type == source_type,
                AccountSourceMapping.source_account_id == acc.source_account_id,
            )
        )
        if mapping is not None:
            reused += 1
            continue
        account = WechatAccount(
            name=acc.name or acc.source_account_id,
            wechat_id=acc.wechat_id,
            avatar_url=acc.avatar_url,
            description=acc.description,
            primary_provider=provider,
            monitoring_tier="L1",
            first_seen_at=datetime.now(timezone.utc),
            last_seen_at=datetime.now(timezone.utc),
        )
        _apply_profile(account, acc)
        session.add(account)
        session.flush()
        repo.upsert_source_mapping(
            session,
            account_id=account.id,
            source_type=source_type,
            source_account_id=acc.source_account_id,
        )
        created += 1
    return {"created_accounts": created, "reused_accounts": reused}
