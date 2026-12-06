"""把既有 ``WeChatProvider``（xmedi/qovia）适配为统一 ``DataProvider``。

设计要点（V1.1「可插拔、不改变核心数据模型」）：
- vendor 仅作为**采集通道**，输出统一内部结构（``collectors.base``）；
- 由 ``services.vendor_bridge`` 写入自建模型（来源映射 / 原始记录 / 指标快照+状态）；
- 业务层与产品数据模型不直接依赖 vendor 的字段，换 vendor 不改核心模型。
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.collectors.base import (
    AuthorizedMetrics,
    DataProvider,
    ProviderAccount,
    ProviderArticle,
)
from app.providers.base import ProviderAccount as VendorAccount
from app.providers.base import ProviderArticle as VendorArticle
from app.providers.base import WeChatProvider


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _map_account(pa: VendorAccount, source: str) -> ProviderAccount:
    return ProviderAccount(
        source=source,
        source_account_id=str(pa.provider_account_id),
        name=pa.name,
        wechat_id=pa.wechat_id,
        avatar_url=pa.avatar_url,
        description=pa.description,
        verification_subject=pa.verification_subject,
        account_type=pa.account_type,
        category=pa.category,
        region=pa.region,
        estimated_fans=pa.estimated_fans,
        article_count=pa.article_count,
        observed_at=_now(),
    )


def _map_article(a: VendorArticle, source: str, account_key: str) -> ProviderArticle:
    return ProviderArticle(
        source=source,
        source_article_id=str(a.provider_article_id or a.url or ""),
        account_id=account_key,
        title=a.title,
        article_url=a.url,
        published_at=a.published_at,
        is_original=a.is_original,
        observed_at=_now(),
    )


class VendorCollectorAdapter(DataProvider):
    """将一个 ``WeChatProvider`` 包装为统一采集适配器。"""

    def __init__(self, vendor: str, provider: WeChatProvider) -> None:
        self.source = vendor
        self._provider = provider

    async def discover_accounts(self, *, keyword: str, page: int = 1, page_size: int = 20, **_: Any) -> list[ProviderAccount]:
        result = await self._provider.search_accounts(keyword, page=page, page_size=page_size)
        return [_map_account(item, self.source) for item in result.items]

    async def get_account_profile(self, account_key: str) -> ProviderAccount | None:
        pa = await self._provider.get_account(account_key)
        return _map_account(pa, self.source) if pa is not None else None

    async def discover_articles(
        self,
        account_key: str,
        cursor: str | None = None,
        *,
        page_size: int = 20,
        account_name: str | None = None,
    ) -> list[ProviderArticle]:
        page = await self._provider.get_articles(
            account_key, cursor=cursor, page_size=page_size, account_name=account_name
        )
        return [_map_article(item, self.source, account_key) for item in page.items]

    async def get_authorized_metrics(self, account_key: str, article_key: str) -> AuthorizedMetrics | None:
        # vendor 的指标接口按文章 URL 查询；article_key 传文章 URL。
        m = await self._provider.get_article_metrics(article_key)
        if m is None:
            return None
        return AuthorizedMetrics(
            reads=m.read_count,
            likes=m.like_count,
            watching=m.wow_count,
            comments=m.comment_count,
            shares=m.share_count,
        )


def build_vendor_adapter(vendor: str) -> VendorCollectorAdapter:
    """按供应商名构建采集适配器（延迟导入 provider 注册表，避免循环依赖）。"""
    from app.providers.registry import get_provider

    return VendorCollectorAdapter(vendor=vendor, provider=get_provider(vendor))
