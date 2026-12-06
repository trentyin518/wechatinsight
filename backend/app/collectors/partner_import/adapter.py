"""合作机构授权导入适配器（占位）。"""

from __future__ import annotations

from app.collectors.base import (
    AuthorizedMetrics,
    DataProvider,
    DataProviderError,
    ProviderAccount,
    ProviderArticle,
)
from app.collectors.partner_import.contract_validation import validate_contract


class PartnerImportAdapter(DataProvider):
    source = "partner_import"

    def __init__(self, *, contract_ref: str | None = None, verified: bool = False) -> None:
        self.contract_ref = contract_ref
        self.verified = verified

    def _guard(self) -> None:
        check = validate_contract(self.contract_ref, verified=self.verified)
        if not check.valid:
            raise DataProviderError(f"partner_import 未启用：{check.reason}")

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
