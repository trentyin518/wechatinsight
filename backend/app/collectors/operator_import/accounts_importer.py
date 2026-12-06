"""纯账号清单 CSV 导入（运营者/机构只提供账号、不含文章时使用）。"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TextIO

from app.collectors.base import ProviderAccount
from app.collectors.mapping import to_int

REQUIRED_HEADER = ("account_source_id",)


@dataclass(slots=True)
class AccountImportReport:
    accounts: list[ProviderAccount] = field(default_factory=list)
    errors: list[dict[str, Any]] = field(default_factory=list)


class AccountCsvError(ValueError):
    pass


def _open(source: str | Path | TextIO) -> tuple[TextIO, bool]:
    if isinstance(source, (str, Path)):
        handle = open(source, "r", encoding="utf-8-sig", newline="")
        return handle, True
    return source, False


def _opt(row: dict[str, Any], key: str) -> str | None:
    value = row.get(key)
    if value is None:
        return None
    value = value.strip()
    return value or None


def import_accounts_csv(source: str | Path | TextIO) -> AccountImportReport:
    handle, should_close = _open(source)
    report = AccountImportReport()
    try:
        reader = csv.DictReader(handle)
        headers = reader.fieldnames or []
        missing = [h for h in REQUIRED_HEADER if h not in headers]
        if missing:
            raise AccountCsvError(f"CSV 缺少表头: {', '.join(missing)}")
        for line_no, row in enumerate(reader, start=2):
            sid = (row.get("account_source_id") or "").strip()
            if not sid:
                report.errors.append({"line": line_no, "errors": ["缺少 account_source_id"]})
                continue
            report.accounts.append(
                ProviderAccount(
                    source="operator_import",
                    source_account_id=sid,
                    name=_opt(row, "account_name"),
                    wechat_id=_opt(row, "account_wechat_id"),
                    avatar_url=_opt(row, "account_avatar_url"),
                    description=_opt(row, "account_description"),
                    verification_subject=_opt(row, "account_verification_subject"),
                    account_type=_opt(row, "account_type"),
                    category=_opt(row, "account_category"),
                    region=_opt(row, "account_region"),
                    estimated_fans=to_int(row.get("account_estimated_fans")),
                    article_count=to_int(row.get("account_article_count")),
                )
            )
    finally:
        if should_close:
            handle.close()
    return report
