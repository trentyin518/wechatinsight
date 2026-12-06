"""运营者/机构 CSV 导入（统一内部结构）。

逐行校验：非法行被跳过并记录错误，合法行正常解析，整批不因个别行失败（V1.1 §3.6）。

行模型：
- 纯账号清单行（无 ``article_id``）：仅产出账号，允许无授权；
- 文章/指标行（有 ``article_id``）：必须有 ``authorization_id``（授权导入边界）。
"""
from __future__ import annotations

import csv
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, TextIO

from app.collectors.base import DataQuality, ProviderAccount, ProviderArticle, ProviderMetric
from app.collectors.mapping import parse_dt, to_bool, to_int
from app.collectors.status import EXACT, INVALID, MISSING

REQUIRED_HEADER = ("account_source_id",)

_METRIC_FIELDS = ("reads", "likes", "watching", "comments", "shares")


class CsvImportError(ValueError):
    pass


@dataclass(slots=True)
class ImportReport:
    rows: list[dict[str, Any]] = field(default_factory=list)
    errors: list[dict[str, Any]] = field(default_factory=list)
    accounts: int = 0
    articles: int = 0
    snapshots: int = 0


def _open(source: str | Path | TextIO) -> tuple[TextIO, bool]:
    if isinstance(source, (str, Path)):
        return open(source, "r", encoding="utf-8-sig", newline=""), True
    return source, False


def _opt(row: dict[str, Any], key: str) -> str | None:
    value = row.get(key)
    if value is None:
        return None
    text = value.strip()
    return text or None


def _metric(value: str | None) -> tuple[int | None, str]:
    if value is None:
        return None, MISSING
    parsed = to_int(value)
    if parsed is None:
        return None, INVALID
    return parsed, EXACT


def _parse_metrics(row: dict[str, Any]) -> tuple[ProviderMetric, DataQuality]:
    parsed: dict[str, tuple[int | None, str]] = {}
    for name in _METRIC_FIELDS:
        parsed[name] = _metric(_opt(row, name))
    metrics = ProviderMetric(
        reads=parsed["reads"][0],
        likes=parsed["likes"][0],
        watching=parsed["watching"][0],
        comments=parsed["comments"][0],
        shares=parsed["shares"][0],
    )
    quality = DataQuality(
        reads_status=parsed["reads"][1],
        likes_status=parsed["likes"][1],
        watching_status=parsed["watching"][1],
        comments_status=parsed["comments"][1],
        shares_status=parsed["shares"][1],
    )
    return metrics, quality


def _has_metrics(row: dict[str, Any]) -> bool:
    return any(_opt(row, name) is not None for name in _METRIC_FIELDS)


def _validate(row: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if not _opt(row, "account_source_id"):
        errors.append("缺少 account_source_id")
    article_id = _opt(row, "article_id")
    if article_id and not _opt(row, "authorization_id"):
        errors.append("带文章的行缺少 authorization_id")
    for name in _METRIC_FIELDS:
        value = _opt(row, name)
        if value is not None and to_int(value) is None:
            errors.append(f"指标 {name} 非法值: {value}")
    return errors


def import_csv(source: str | Path | TextIO) -> ImportReport:
    handle, should_close = _open(source)
    report = ImportReport()
    try:
        reader = csv.DictReader(handle)
        headers = reader.fieldnames or []
        missing = [h for h in REQUIRED_HEADER if h not in headers]
        if missing:
            raise CsvImportError(f"CSV 缺少表头: {', '.join(missing)}")
        for line_no, row in enumerate(reader, start=2):
            errs = _validate(row)
            if errs:
                report.errors.append({"line": line_no, "errors": errs})
                continue

            source_account_id = (_opt(row, "account_source_id") or "").strip()
            account = ProviderAccount(
                source="operator_import",
                source_account_id=source_account_id,
                name=_opt(row, "account_name"),
                wechat_id=_opt(row, "wechat_id"),
                avatar_url=_opt(row, "avatar_url"),
                description=_opt(row, "description"),
                verification_subject=_opt(row, "verification_subject"),
                account_type=_opt(row, "account_type"),
                category=_opt(row, "category"),
                region=_opt(row, "region"),
                estimated_fans=to_int(_opt(row, "estimated_fans")),
                article_count=to_int(_opt(row, "article_count")),
            )
            report.accounts += 1

            article_id = _opt(row, "article_id")
            observed_at = parse_dt(_opt(row, "observed_at"))
            metrics, quality = _parse_metrics(row)
            authorization_id = _opt(row, "authorization_id")

            if not article_id:
                # 纯账号清单行：仅计入账号，不产出文章/快照
                report.rows.append(
                    {
                        "account": account,
                        "article": None,
                        "metrics": metrics,
                        "data_quality": quality,
                        "observed_at": observed_at,
                        "authorization_id": authorization_id,
                    }
                )
                continue

            article = ProviderArticle(
                source="operator_import",
                source_article_id=article_id,
                account_id=source_account_id,
                title=_opt(row, "title"),
                article_url=_opt(row, "article_url"),
                published_at=parse_dt(_opt(row, "published_at")),
                content_hash=_opt(row, "content_hash"),
                is_original=to_bool(_opt(row, "is_original")),
                observed_at=observed_at or datetime.now().astimezone(),
            )
            report.articles += 1
            if _has_metrics(row):
                report.snapshots += 1
            report.rows.append(
                {
                    "account": account,
                    "article": article,
                    "metrics": metrics,
                    "data_quality": quality,
                    "observed_at": observed_at,
                    "authorization_id": authorization_id,
                }
            )
    finally:
        if should_close:
            handle.close()
    return report
