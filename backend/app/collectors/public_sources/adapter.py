"""合规公开信息采集适配器（V1.1 L1/L2）。

在完成来源/许可审查并绑定具体平台接口之前，本适配器只提供结构与映射，
调用时显式返回「未启用」，不会静默回退到第三方 API。
"""
from __future__ import annotations

from app.collectors.base import (
    AuthorizedMetrics,
    DataProvider,
    DataProviderError,
    ProviderAccount,
    ProviderArticle,
)


class PublicSourceAdapter(DataProvider):
    source = "public_sources"

    def __init__(self, *, enabled: bool = False) -> None:
        self.enabled = enabled

    def _guard(self) -> None:
        if not self.enabled:
            raise DataProviderError("public_sources 尚未接入具体合规来源（待来源/许可审查）")

    async def discover_accounts(self, **kwargs) -> list[ProviderAccount]:
        self._guard()
        return []

    async def get_account_profile(self, account_key: str) -> ProviderAccount | None:
        self._guard()
        return None

    async def discover_articles(self, account_key: str, cursor: str | None = None) -> list[ProviderArticle]:
        self._guard()
        return []

    async def get_authorized_metrics(self, account_key: str, article_key: str) -> AuthorizedMetrics | None:
        self._guard()
        return None
