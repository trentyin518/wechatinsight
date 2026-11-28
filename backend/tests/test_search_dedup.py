"""Search-result dedupe: collapse same-name duplicates, keep distinct ids."""

from __future__ import annotations

from app.db.models import WechatAccount
from app.repositories import accounts as accounts_repo


def _acc(**kw) -> WechatAccount:
    base = dict(name="汽车之家", primary_provider="xmedi", wechat_id=None)
    base.update(kw)
    return WechatAccount(**base)


def test_dedupe_collapses_same_name_same_provider():
    a = _acc()
    b = _acc(avatar_url="https://img.example/x.png")  # more complete
    deduped, removed = accounts_repo._dedupe_accounts([a, b])
    assert removed == 1
    assert len(deduped) == 1
    # The more complete record is the one kept.
    assert deduped[0] is b


def test_dedupe_keeps_distinct_wechat_ids():
    a = _acc(wechat_id="wx1")
    b = _acc(wechat_id="wx2")
    deduped, removed = accounts_repo._dedupe_accounts([a, b])
    assert removed == 0
    assert len(deduped) == 2


def test_dedupe_keeps_different_names():
    a = _acc(name="汽车之家")
    b = _acc(name="汽车之家说")
    deduped, removed = accounts_repo._dedupe_accounts([a, b])
    assert removed == 0
    assert len(deduped) == 2
