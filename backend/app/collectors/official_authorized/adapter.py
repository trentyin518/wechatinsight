"""官方授权数据适配器（占位）。"""

from __future__ import annotations

from app.collectors.base import (
    AuthorizedMetrics,
    DataProvider,
    DataProviderError,
    ProviderAccount,
    ProviderArticle,
)
from app.collectors.official_authorized.client import OfficialAuthorizedClient


class OfficialAuthorizedAdapter(DataProvider):
    source = "official_authorized"

    def __init__(self, *, client: OfficialAuthorizedClient | None = None) -> None:
        self.client = client or OfficialAuthorizedClient()

    def _guard(self) -> None:
        if not self.client.configured:
            raise DataProviderError("official_authorized 未启用（需官方授权配置）")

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
