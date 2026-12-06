"""运营者/机构导入适配器。

数据以文件/CSV 形式提交，主入口是同步的 ``import_report``；四个 DataProvider
异步接口保留为接口一致性占位，指向文件导入流程。
"""
from __future__ import annotations

from app.collectors.base import (
    AuthorizedMetrics,
    DataProvider,
    DataProviderError,
    ProviderAccount,
    ProviderArticle,
)
from app.collectors.operator_import.csv_importer import ImportReport, import_csv


class OperatorImportAdapter(DataProvider):
    source = "operator_import"

    def import_report(self, source) -> ImportReport:  # noqa: ANN001 - path | file-like
        return import_csv(source)

    async def discover_accounts(self, **kwargs) -> list[ProviderAccount]:
        raise DataProviderError("operator_import 请使用 import_report 导入文件")

    async def get_account_profile(self, account_key: str) -> ProviderAccount | None:
        raise DataProviderError("operator_import 请使用 import_report 导入文件")

    async def discover_articles(self, account_key: str, cursor: str | None = None) -> list[ProviderArticle]:
        raise DataProviderError("operator_import 请使用 import_report 导入文件")

    async def get_authorized_metrics(self, account_key: str, article_key: str) -> AuthorizedMetrics | None:
        raise DataProviderError("operator_import 请使用 import_report 导入文件")
