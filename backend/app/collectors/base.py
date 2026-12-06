"""统一自建数据源适配器抽象接口（V1.1 自主数据建设优先版）。

第三方数据源（Qovia / 极媒等）**不再作为默认依赖**。所有数据获取统一通过本框架：

- ``public_sources``：合规公开信息采集（先做来源/许可审查，再绑定具体平台接口）
- ``official_authorized``：官方授权数据（占位，不默认启用）
- ``operator_import``：运营者 / 机构 CSV / 文件导入
- ``partner_import``：合作机构授权导入（占位）
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass(slots=True)
class ProviderMetric:
    reads: int | None = None
    likes: int | None = None
    watching: int | None = None
    comments: int | None = None
    shares: int | None = None
    article_count: int | None = None


@dataclass(slots=True)
class DataQuality:
    reads_status: str = "missing"
    likes_status: str = "missing"
    watching_status: str = "missing"
    comments_status: str = "missing"
    shares_status: str = "missing"
    article_count_status: str = "missing"


@dataclass(slots=True)
class ProviderAccount:
    source: str
    source_account_id: str
    name: str | None = None
    wechat_id: str | None = None
    avatar_url: str | None = None
    description: str | None = None
    verification_subject: str | None = None
    account_type: str | None = None
    category: str | None = None
    region: str | None = None
    estimated_fans: int | None = None
    article_count: int | None = None
    observed_at: datetime | None = None
    raw: dict[str, Any] | None = None


@dataclass(slots=True)
class ProviderArticle:
    source: str
    source_article_id: str
    account_id: str | None = None
    title: str | None = None
    article_url: str | None = None
    published_at: datetime | None = None
    content_hash: str | None = None
    is_original: bool | None = None
    observed_at: datetime | None = None


@dataclass(slots=True)
class AuthorizedMetrics:
    reads: int | None = None
    likes: int | None = None
    watching: int | None = None
    comments: int | None = None
    shares: int | None = None


class DataProviderError(Exception):
    """适配器内部错误，向上统一返回“数据源不可用”，不透传原始异常/密钥。"""


class DataProvider:
    """数据源适配器基类。每个来源类型实现一套，在 ``registry`` 注册后即可被业务层调用。"""

    source: str = "base"

    async def discover_accounts(self, **kwargs) -> list[ProviderAccount]:
        raise DataProviderError(f"{self.source}.discover_accounts 未实现")

    async def get_account_profile(self, account_key: str) -> ProviderAccount | None:
        raise DataProviderError(f"{self.source}.get_account_profile 未实现")

    async def discover_articles(self, account_key: str, cursor: str | None = None) -> list[ProviderArticle]:
        raise DataProviderError(f"{self.source}.discover_articles 未实现")

    async def get_authorized_metrics(self, account_key: str, article_key: str) -> AuthorizedMetrics | None:
        raise DataProviderError(f"{self.source}.get_authorized_metrics 未实现")
