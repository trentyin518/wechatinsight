"""官方授权数据客户端（占位）。

仅使用官方提供、符合接口规则且获得必要授权的能力；未配置凭据时显式“未启用”。
"""
from __future__ import annotations

from app.collectors.base import DataProviderError


class OfficialAuthorizedClient:
    def __init__(self, *, app_id: str | None = None, app_secret: str | None = None) -> None:
        self.app_id = app_id
        self.app_secret = app_secret

    @property
    def configured(self) -> bool:
        return bool(self.app_id and self.app_secret)

    async def fetch(self, *_args, **_kwargs):
        if not self.configured:
            raise DataProviderError("official_authorized 未配置官方授权凭据（未启用）")
        raise DataProviderError("official_authorized 官方接口尚未接入")
