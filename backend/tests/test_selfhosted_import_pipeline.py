"""端到端：运营者 CSV 导入 -> 落库 -> 可直接查询（无第三方 API）。"""

from __future__ import annotations

import io

from sqlalchemy import func, select

from app.collectors.operator_import.csv_importer import import_csv
from app.db.models import ArticleMetric, WechatAccount, WechatArticle
from app.services.import_pipeline import persist_operator_import

CSV = (
    "account_source_id,account_name,wechat_id,avatar_url,description,category,region,"
    "verification_subject,account_type,estimated_fans,article_count,"
    "article_id,title,article_url,published_at,content_hash,is_original,observed_at,"
    "authorization_id,reads,likes,watching,comments,shares\n"
    "op_acc_1,示例科技号,example_tech,https://img.example/logo.png,某科技媒体,科技,北京,"
    "示例科技有限公司,服务号,58000,128,"
    "art_1,示例文章一,https://mp.weixin.qq.com/s/ex1,2026-01-01 10:00:00,h1,true,2026-01-01 12:00:00,"
    "auth_1,3200,45,12,8,6\n"
)


def test_operator_csv_end_to_end(session):
    report = import_csv(io.StringIO(CSV))
    assert report.accounts == 1
    assert report.articles == 1
    assert report.snapshots == 1
    assert report.errors == []

    persisted = persist_operator_import(session, report, source_type="operator_import")
    session.commit()

    assert persisted["created_accounts"] == 1
    assert persisted["created_articles"] == 1

    account = session.scalar(select(WechatAccount).where(WechatAccount.wechat_id == "example_tech"))
    assert account is not None
    assert account.name == "示例科技号"
    assert account.region == "北京"
    assert account.category == "科技"
    assert account.monitoring_tier == "L2"

    articles = session.scalars(select(WechatArticle).where(WechatArticle.account_id == account.id)).all()
    assert len(articles) == 1
    assert session.scalar(select(func.count()).select_from(ArticleMetric)) == 1
    metric = session.scalar(select(ArticleMetric))
    assert metric.read_count == 3200
    assert metric.like_count == 45


def test_operator_csv_reimport_is_idempotent(session):
    report1 = import_csv(io.StringIO(CSV))
    persist_operator_import(session, report1)
    report2 = import_csv(io.StringIO(CSV))
    persist_operator_import(session, report2)
    session.commit()

    # 账号/文章不重复；同一观察时间的快照去重
    assert session.scalar(select(func.count()).select_from(WechatAccount)) == 1
    assert session.scalar(select(func.count()).select_from(WechatArticle)) == 1
    assert session.scalar(select(func.count()).select_from(ArticleMetric)) == 1
