"""运营者/机构导入的行级校验。

非法行被跳过并记录错误，绝不让整批失败（V1.1 3.6 / 采集验收）。
"""
from __future__ import annotations

from dataclasses import dataclass

from app.collectors.public_sources.mapper import parse_time

METRIC_STATUSES = {"exact", "censored", "missing", "unsupported", "unauthorized", "stale", "invalid"}

# 规范字段 -> 可接受别名
ALIASES: dict[str, tuple[str, ...]] = {
    "account_key": ("account_key", "account_id", "wechat_id", "gh_id"),
    "name": ("name", "account_name"),
    "article_key": ("article_key", "article_id", "app_msg_id"),
    "title": ("title", "article_title"),
    "article_url": ("article_url", "url", "link"),
    "published_at": ("published_at", "publish_time"),
    "observed_at": ("observed_at", "observed_time"),
    "authorization_id": ("authorization_id", "auth_id"),
}

REQUIRED: dict[str, tuple[str, ...]] = {
    "account": ("account_key", "name"),
    "article": ("account_key", "article_key"),
    "metric": ("account_key", "article_key", "observed_at", "authorization_id"),
}


@dataclass(slots=True)
class RowError:
    row_number: int
    field: str | None
    message: str


def get_field(row: dict[str, str], canonical: str) -> str | None:
    for alias in ALIASES.get(canonical, (canonical,)):
        if alias in row and row[alias] not in (None, ""):
            return str(row[alias]).strip()
    # 也允许直接用规范名
    value = row.get(canonical)
    return str(value).strip() if value not in (None, "") else None


def validate_row(row: dict[str, str], kind: str, row_number: int) -> list[RowError]:
    errors: list[RowError] = []
    for field in REQUIRED[kind]:
        if not get_field(row, field):
            errors.append(RowError(row_number, field, f"缺少必填字段 {field}"))
    if kind == "metric":
        observed = get_field(row, "observed_at")
        if observed and parse_time(observed) is None:
            errors.append(RowError(row_number, "observed_at", "observed_at 无法解析或缺少时区"))
        auth = get_field(row, "authorization_id")
        if auth and not auth.isdigit():
            errors.append(RowError(row_number, "authorization_id", "authorization_id 必须为整数"))
    # 若显式提供了状态，必须在允许集合内
    for status_field in ("reads_status", "likes_status", "watching_status", "comments_status", "shares_status"):
        value = get_field(row, status_field)
        if value and value not in METRIC_STATUSES:
            errors.append(RowError(row_number, status_field, f"非法状态 {value}"))
    return errors
