"""vendor 采集通道 -> 自建模型 的桥接测试（不触网、不调第三方）。"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from sqlalchemy import select

from app.collectors.vendor_sources.adapter import VendorCollectorAdapter
from app.db.models import WechatAccount, WechatArticle
from app.db.models_selfhosted import (
    AccountSourceMapping,
    MetricObservation,
    RawSourceRecord,
)
from app.providers.base import (
    ArticlePage,
    ProviderAccount as VendorAccount,
    ProviderArticle as VendorArticle,
    ProviderMetrics,
    SearchPage,
)
from app.services.vendor_bridge import collect_vendor_account


class FakeVendor:
    """最小 WeChatProvider 实现，返回固定数据。"""

    name = "xmedi"

    async def search_accounts(self, keyword: str, page: int = 1, page_size: int = 20) -> SearchPage:
        return SearchPage(
            items=[VendorAccount(provider="xmedi", provider_account_id="acc1", name="测试号")],
            next_cursor=None,
        )

    async def get_account(self, provider_account_id: str) -> VendorAccount | None:
        return VendorAccount(
            provider="xmedi",
            provider_account_id=provider_account_id,
            name="测试号",
            description="一个简介",
            avatar_url="https://img/avatar.png",
            region="北京",
            article_count=42,
        )

    async def get_articles(
        self,
        provider_account_id: str,
        cursor: str | None = None,
        page_size: int = 20,
        account_name: str | None = None,
    ) -> ArticlePage:
        return ArticlePage(
            items=[
                VendorArticle(
                    provider="xmedi",
                    title="文章1",
                    url="https://mp.weixin.qq.com/s/aaa",
                    provider_article_id="a1",
                    published_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
                ),
                VendorArticle(
                    provider="xmedi",
                    title="文章2",
                    url="https://mp.weixin.qq.com/s/bbb",
                    provider_article_id="a2",
                ),
            ],
            next_cursor=None,
        )

    async def get_article_metrics(self, article_url: str) -> ProviderMetrics | None:
        if article_url.endswith("aaa"):
            return ProviderMetrics(
                provider="xmedi",
                read_count=1000,
                like_count=10,
                wow_count=5,
                comment_count=2,
                share_count=3,
            )
        # 第二条缺在看/留言/分享，用于验证“缺失≠0”。
        return ProviderMetrics(provider="xmedi", read_count=500, like_count=1)


def _adapter() -> VendorCollectorAdapter:
    return VendorCollectorAdapter(vendor="xmedi", provider=FakeVendor())


def test_adapter_maps_to_unified_structure() -> None:
    adapter = _adapter()

    account = asyncio.run(adapter.get_account_profile("acc1"))
    assert account is not None
    assert account.source == "xmedi"
    assert account.source_account_id == "acc1"
    assert account.region == "北京"

    articles = asyncio.run(adapter.discover_articles("acc1"))
    assert len(articles) == 2
    assert articles[0].source == "xmedi"
    assert articles[0].article_url.endswith("aaa")

    metrics = asyncio.run(adapter.get_authorized_metrics("acc1", "https://mp.weixin.qq.com/s/aaa"))
    assert metrics is not None
    assert metrics.reads == 1000 and metrics.watching == 5


def test_collect_vendor_account_persists_into_selfhosted_model(session) -> None:
    result = asyncio.run(collect_vendor_account(session, _adapter(), "acc1"))
    session.commit()

    assert result["account_created"] == 1
    assert result["articles_created"] == 2
    assert result["snapshots"] == 2

    account = session.scalar(select(WechatAccount))
    assert account is not None
    assert account.name == "测试号"
    assert account.primary_provider == "xmedi"
    assert account.region == "北京"

    mapping = session.scalar(select(AccountSourceMapping))
    assert mapping is not None
    assert mapping.source_type == "xmedi"
    assert mapping.source_account_id == "acc1"

    assert len(list(session.scalars(select(WechatArticle)))) == 2
    assert session.scalar(select(RawSourceRecord)) is not None

    # 第二条文章缺在看/留言/分享 -> 状态应为 missing，且值不为 0。
    obs = {
        (o.metric_name, o.value_status, o.value_numeric)
        for o in session.scalars(select(MetricObservation))
    }
    assert ("reads", "exact", 1000) in obs
    assert ("watching", "missing", None) in obs


def test_collect_vendor_account_idempotent(session) -> None:
    asyncio.run(collect_vendor_account(session, _adapter(), "acc1"))
    session.commit()
    second = asyncio.run(collect_vendor_account(session, _adapter(), "acc1"))
    session.commit()

    assert second["account_created"] == 0
    assert second["articles_created"] == 0
    assert len(list(session.scalars(select(WechatAccount)))) == 1
    assert len(list(session.scalars(select(WechatArticle)))) == 2
