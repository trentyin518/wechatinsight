"""V1.1 自建数据基础单测：CSV 导入、脱敏、来源映射、授权、指标快照状态、每日聚合。"""

from __future__ import annotations

import io
from datetime import date, datetime, timedelta, timezone

from app.collectors.operator_import import import_csv
from app.collectors.registry import resolve, registered_sources
from app.collectors.base import DataProviderError
from app.collectors.status import EXACT, MISSING
from app.db.models import ArticleMetric, WechatAccount, WechatArticle
from app.repositories import selfhosted as repo


def _make_account(session, name="示例号", provider="operator_import") -> WechatAccount:
    acc = WechatAccount(name=name, primary_provider=provider)
    session.add(acc)
    session.flush()
    return acc


def _make_article(session, account_id, url="https://mp/1") -> WechatArticle:
    art = WechatArticle(
        account_id=account_id,
        provider="operator_import",
        title="标题",
        article_url=url,
        normalized_url=url,
    )
    session.add(art)
    session.flush()
    return art


CSV_HEADER = (
    "account_source_id,account_name,article_id,title,article_url,published_at,"
    "observed_at,reads,likes,watching,comments,shares,authorization_id\n"
)


def test_import_csv_skips_invalid_rows() -> None:
    text = CSV_HEADER + (
        "acc_1,示例号,a1,标题1,https://x/1,2026-01-01T08:00:00Z,2026-01-02T08:00:00Z,12000,320,180,,,auth_1\n"
        "acc_1,示例号,a2,标题2,https://x/2,2026-01-01T08:00:00Z,2026-01-02T08:00:00Z,abc,1,2,3,4,auth_1\n"
        "acc_2,号2,a3,缺授权,,,,1,2,3,4,5,\n"
    )
    report = import_csv(io.StringIO(text))
    assert report.accounts == 1
    assert report.articles == 1
    assert report.snapshots == 1
    assert len(report.errors) == 2
    row = report.rows[0]
    assert row["metrics"].reads == 12000
    assert row["metrics"].comments is None  # 缺失保持 None，不当作 0
    assert row["authorization_id"] == "auth_1"


def test_import_csv_article_without_authorization_is_rejected() -> None:
    """授权导入：带文章但缺 authorization_id 的行必须被拒；纯账号清单行允许。"""
    text = CSV_HEADER + (
        # 有文章、无指标、无授权 -> 拒绝
        "acc_1,示例号,a1,标题1,https://x/1,,,,,,,,\n"
        # 纯账号清单（无文章、无指标、无授权）-> 允许
        "acc_2,号2,,,,,,,,,,,,\n"
    )
    report = import_csv(io.StringIO(text))
    assert len(report.errors) == 1
    assert report.accounts == 1
    assert report.articles == 0
    assert report.snapshots == 0
    assert report.errors[0]["line"] == 2
    assert any("authorization_id" in e for e in report.errors[0]["errors"])


def test_registry_unknown_vs_builtin() -> None:
    assert "public_sources" in registered_sources()
    # 未实现的来源显式“未启用”，不会静默回退第三方
    try:
        resolve("public_sources").__class__  # 实例化成功
    except DataProviderError:
        pass
    try:
        resolve("totally_unknown")
        raised = False
    except KeyError:
        raised = True
    assert raised


def test_store_raw_record_sanitizes_and_sets_retention(session) -> None:
    rec = repo.store_raw_record(
        session,
        payload={"name": "示例号", "access_token": "SECRET", "nested": {"cookie": "c=1"}},
        request_id="req-1",
        retention_days=30,
    )
    assert rec.payload["access_token"] == "***"
    assert rec.payload["nested"]["cookie"] == "***"
    assert rec.payload["name"] == "示例号"
    assert rec.payload_hash is not None
    assert rec.retention_until is not None


def test_source_mapping_upsert_unique(session) -> None:
    acc = _make_account(session)
    m1 = repo.upsert_source_mapping(
        session, account_id=acc.id, source_type="operator_import", source_account_id="acc_1"
    )
    m2 = repo.upsert_source_mapping(
        session, account_id=acc.id, source_type="operator_import", source_account_id="acc_1"
    )
    assert m1.id == m2.id  # 幂等，不产生重复


def test_authorization_active(session) -> None:
    acc = _make_account(session)
    active = repo.create_authorization(
        session, grantor="运营者A", source_type="operator_import", account_id=acc.id
    )
    assert repo.authorization_active(active) is True

    expired = repo.create_authorization(
        session,
        grantor="运营者B",
        source_type="operator_import",
        account_id=acc.id,
        expires_at=datetime.now(timezone.utc) - timedelta(days=1),
    )
    assert repo.authorization_active(expired) is False

    revoked = repo.create_authorization(
        session, grantor="运营者C", source_type="operator_import", account_id=acc.id
    )
    revoked.revoked_at = datetime.now(timezone.utc)
    session.flush()
    assert repo.authorization_active(revoked) is False


def test_metric_snapshot_history_and_status(session) -> None:
    acc = _make_account(session)
    art = _make_article(session, acc.id)
    snap = repo.add_metric_snapshot(
        session,
        article_id=art.id,
        provider="operator_import",
        metrics={"reads": 100, "likes": 5, "watching": None, "comments": None, "shares": None},
    )
    obs = {o.metric_name: o for o in session.query(repo.MetricObservation).filter_by(snapshot_id=snap.id)}
    assert obs["reads"].value_status == EXACT
    assert obs["watching"].value_status == MISSING
    assert obs["watching"].value_numeric is None  # 缺失不当作 0

    # 第二条快照保留历史，不覆盖
    repo.add_metric_snapshot(
        session, article_id=art.id, provider="operator_import", metrics={"reads": 200}
    )
    count = session.query(ArticleMetric).filter_by(article_id=art.id).count()
    assert count == 2


def test_compute_daily_metrics_missing_not_zero(session) -> None:
    acc = _make_account(session)
    a1 = _make_article(session, acc.id, url="https://mp/a1")
    a2 = _make_article(session, acc.id, url="https://mp/a2")
    day = date(2026, 1, 2)
    early = datetime(2026, 1, 2, 1, tzinfo=timezone.utc)
    late = datetime(2026, 1, 2, 9, tzinfo=timezone.utc)
    repo.add_metric_snapshot(session, article_id=a1.id, provider="op", metrics={"reads": 100, "likes": 5}, observed_at=early)
    repo.add_metric_snapshot(session, article_id=a1.id, provider="op", metrics={"reads": 200, "likes": 8}, observed_at=late)
    repo.add_metric_snapshot(session, article_id=a2.id, provider="op", metrics={"reads": None, "likes": None}, observed_at=early)

    dm = repo.compute_daily_metrics(session, acc.id, day)
    assert dm.article_count == 2
    assert dm.avg_reads == 200  # 取 a1 最新快照
    assert dm.total_reads is None  # a2 缺失 -> 不完整总量为 None（不当作 0）
    assert dm.data_coverage == 0.5


def test_persist_operator_import_idempotent(session) -> None:
    from app.services.import_pipeline import persist_operator_import

    text = CSV_HEADER + (
        "acc_9,号9,a9,标题,https://mp/a9,2026-01-01T08:00:00Z,2026-01-02T08:00:00Z,1000,10,5,,,auth_9\n"
    )
    r1 = persist_operator_import(session, import_csv(io.StringIO(text)))
    assert r1["created_accounts"] == 1
    assert r1["created_articles"] == 1
    assert r1["snapshots"] == 1

    # 重跑同一份文件：账号/文章复用，快照去重，不产生重复入库
    r2 = persist_operator_import(session, import_csv(io.StringIO(text)))
    assert r2["created_accounts"] == 0
    assert r2["created_articles"] == 0
    assert r2["snapshots"] == 0
    assert r2["skipped_snapshots"] == 1


def test_persist_operator_accounts_idempotent(session) -> None:
    from app.collectors.operator_import.accounts_importer import import_accounts_csv
    from app.services.import_pipeline import persist_operator_accounts

    text = "account_source_id,account_name,account_category\nacc_a,号A,科技\nacc_b,号B,财经\n"
    r1 = persist_operator_accounts(session, import_accounts_csv(io.StringIO(text)).accounts)
    assert r1["created_accounts"] == 2
    r2 = persist_operator_accounts(session, import_accounts_csv(io.StringIO(text)).accounts)
    assert r2["created_accounts"] == 0
    assert r2["reused_accounts"] == 2
