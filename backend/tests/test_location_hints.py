"""Keyword-based inference of category/region (neither provider supplies them)."""

from __future__ import annotations

from app.providers.base import ProviderAccount
from app.repositories import accounts as accounts_repo


def _create(session, name: str):
    return accounts_repo.upsert_from_provider(
        session, ProviderAccount(provider="xmedi", provider_account_id=f"xm-{name}", name=name)
    )


def test_apply_location_hints_infers_region_and_flags(session):
    acc = _create(session, "广州美食探店")
    session.flush()

    accounts_repo.apply_location_hints(session, acc, "广州 美食 探店")
    assert acc.region == "广东"
    assert acc.region_inferred is True


def test_apply_location_hints_does_not_overwrite_existing(session):
    acc = _create(session, "某账号")
    acc.region = "北京"
    acc.category = "财经"
    session.flush()

    accounts_repo.apply_location_hints(session, acc, "广州 科技 资讯")
    assert acc.region == "北京"
    assert acc.region_inferred is False
    assert acc.category == "财经"
    assert acc.category_inferred is False


def test_apply_location_hints_no_keyword_is_noop(session):
    acc = _create(session, "无关键词账号")
    session.flush()

    accounts_repo.apply_location_hints(session, acc, "   ")
    assert acc.region is None
    assert acc.category is None
