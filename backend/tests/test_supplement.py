"""Cross-provider profile backfill: fill blanks from qovia, never overwrite."""

from __future__ import annotations

import asyncio

from app.db.models import ProviderAccountMapping
from app.providers.base import ProviderAccount, SearchPage
from app.repositories import accounts as accounts_repo
from app.services import supplement


def _account(**kw) -> ProviderAccount:
    base = dict(provider="xmedi", provider_account_id="xm-1", name="示例科技观察")
    base.update(kw)
    return ProviderAccount(**base)


class _FakeProvider:
    name = "qovia"

    def __init__(self, items: list[ProviderAccount]) -> None:
        self._items = items

    async def search_accounts(self, keyword: str, page: int = 1, page_size: int = 20):
        return SearchPage(items=list(self._items))


def test_supplement_fills_missing_fields(session, monkeypatch):
    acc = accounts_repo.upsert_from_provider(
        session, _account(provider_account_id="xm-1", name="示例科技观察")
    )
    session.commit()

    qovia = ProviderAccount(
        provider="qovia",
        provider_account_id="qovia-1",
        name="示例科技观察",
        wechat_id="mock_tech",
        avatar_url="https://img.example/x.png",
        verification_subject="示例科技有限公司",
        category="科技",
        region="广东",
        description="示例简介",
    )
    fake = _FakeProvider([qovia])
    monkeypatch.setattr(supplement, "_resolve_secondary", lambda name: fake)

    filled = asyncio.run(supplement.supplement_account(session, acc))
    session.commit()

    assert filled is True
    assert acc.avatar_url == "https://img.example/x.png"
    assert acc.verification_subject == "示例科技有限公司"
    assert acc.category == "科技"
    assert acc.region == "广东"
    assert acc.description == "示例简介"
    assert acc.wechat_id == "mock_tech"

    mapping = (
        session.query(ProviderAccountMapping)
        .filter_by(provider="qovia", provider_account_id="qovia-1")
        .one_or_none()
    )
    assert mapping is not None and mapping.account_id == acc.id


def test_supplement_does_not_overwrite_known_fields(session, monkeypatch):
    acc = accounts_repo.upsert_from_provider(
        session,
        _account(
            provider_account_id="xm-2",
            name="示例科技观察",
            description="极媒已有简介",
            avatar_url="https://img.primary/a.png",
        ),
    )
    session.commit()

    qovia = ProviderAccount(
        provider="qovia",
        provider_account_id="qovia-2",
        name="示例科技观察",
        description="qovia 简介",
        avatar_url="https://img.qovia/b.png",
        category="财经",
    )
    fake = _FakeProvider([qovia])
    monkeypatch.setattr(supplement, "_resolve_secondary", lambda name: fake)

    asyncio.run(supplement.supplement_account(session, acc))
    session.commit()

    # Existing values are kept; only the blank field (category) is filled.
    assert acc.description == "极媒已有简介"
    assert acc.avatar_url == "https://img.primary/a.png"
    assert acc.category == "财经"


def test_supplement_skips_when_primary_is_secondary(session, monkeypatch):
    acc = accounts_repo.upsert_from_provider(
        session, _account(provider="qovia", provider_account_id="q-9", name="示例")
    )
    session.commit()
    monkeypatch.setattr(supplement, "_resolve_secondary", lambda name: _FakeProvider([]))

    assert asyncio.run(supplement.supplement_account(session, acc)) is False


def test_resolve_secondary_id_stores_and_reuses_mapping(session, monkeypatch):
    acc = accounts_repo.upsert_from_provider(
        session, _account(provider="xmedi", provider_account_id="xm-3", name="示例科技观察")
    )
    session.commit()

    qovia = ProviderAccount(
        provider="qovia",
        provider_account_id="qovia-3",
        name="示例科技观察",
        wechat_id="wx3",
    )
    fake = _FakeProvider([qovia])
    monkeypatch.setattr(supplement, "_resolve_secondary", lambda name: fake)

    first = asyncio.run(supplement.resolve_secondary_id(session, acc))
    session.commit()
    assert first == "qovia-3"

    from app.db.models import ProviderAccountMapping

    mapping = (
        session.query(ProviderAccountMapping)
        .filter_by(provider="qovia", provider_account_id="qovia-3")
        .one_or_none()
    )
    assert mapping is not None and mapping.account_id == acc.id

    # Second call reuses the stored mapping instead of calling the provider again.
    second = asyncio.run(supplement.resolve_secondary_id(session, acc))
    assert second == "qovia-3"

