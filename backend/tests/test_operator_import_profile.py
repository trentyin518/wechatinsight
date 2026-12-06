"""运营者 CSV 导入账号资料字段（头像/简介/主体/地区/行业/粉丝）回归测试。"""
from __future__ import annotations

import io

from sqlalchemy import select

from app.collectors.operator_import import import_csv
from app.db.models import WechatAccount
from app.services.import_pipeline import persist_operator_import

HEADER = (
    "account_source_id,account_name,wechat_id,avatar_url,description,"
    "verification_subject,account_type,category,region,estimated_fans,"
    "article_id,title,article_url,published_at,observed_at,"
    "reads,likes,watching,comments,shares,authorization_id\n"
)
ROW = (
    "acc_p,N条测试号,wx_p,https://a/x.png,权威财经,某报社,订阅号,财经,北京,1500000,"
    "art_p,标题p,https://mp/x,2026-01-01T08:00:00Z,2026-01-02T08:00:00Z,"
    "12000,320,180,40,55,auth_p\n"
)


def test_import_csv_maps_profile_fields() -> None:
    report = import_csv(io.StringIO(HEADER + ROW))
    acc = report.rows[0]["account"]
    assert acc.name == "N条测试号"
    assert acc.wechat_id == "wx_p"
    assert acc.avatar_url == "https://a/x.png"
    assert acc.description == "权威财经"
    assert acc.verification_subject == "某报社"
    assert acc.account_type == "订阅号"
    assert acc.category == "财经"
    assert acc.region == "北京"
    assert acc.estimated_fans == 1500000


def test_persist_operator_import_persists_profile(session) -> None:
    persist_operator_import(session, import_csv(io.StringIO(HEADER + ROW)))
    session.flush()
    stored = session.scalar(select(WechatAccount).where(WechatAccount.name == "N条测试号"))
    assert stored is not None
    assert stored.description == "权威财经"
    assert stored.verification_subject == "某报社"
    assert stored.account_type == "订阅号"
    assert stored.category == "财经"
    assert stored.region == "北京"
    assert stored.estimated_fans == 1500000
    assert stored.avatar_url == "https://a/x.png"
