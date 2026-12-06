"""V1.1 自建数据基础：来源映射/授权/原始记录/指标状态/每日聚合/分类/评分骨架

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-01

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_BIGINT_PK = sa.BigInteger().with_variant(sa.Integer, "sqlite")
_TS = sa.DateTime(timezone=True)


def _now() -> sa.TextClause:
    return sa.text("now()")


def upgrade() -> None:
    # --- 既有表增量列 ---
    with op.batch_alter_table("wechat_accounts") as batch:
        batch.add_column(sa.Column("account_uid", sa.Uuid(), nullable=True))
        batch.add_column(
            sa.Column("monitoring_tier", sa.String(length=10), nullable=False, server_default="L1")
        )
        batch.add_column(sa.Column("first_seen_at", _TS, nullable=True))
        batch.add_column(sa.Column("last_seen_at", _TS, nullable=True))

    with op.batch_alter_table("wechat_articles") as batch:
        batch.add_column(sa.Column("article_uid", sa.Uuid(), nullable=True))
        batch.add_column(sa.Column("content_hash", sa.String(length=64), nullable=True))

    # --- 新表 ---
    op.create_table(
        "data_authorizations",
        sa.Column("id", _BIGINT_PK, primary_key=True),
        sa.Column("account_id", sa.BigInteger(), sa.ForeignKey("wechat_accounts.id"), nullable=True),
        sa.Column("grantor", sa.String(length=255), nullable=False),
        sa.Column("source_type", sa.String(length=32), nullable=False),
        sa.Column("authorization_type", sa.String(length=32), nullable=True),
        sa.Column("granted_scopes", sa.JSON(), nullable=False),
        sa.Column("granted_at", _TS, nullable=True),
        sa.Column("expires_at", _TS, nullable=True),
        sa.Column("revoked_at", _TS, nullable=True),
        sa.Column("evidence_reference", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="active"),
        sa.Column("created_at", _TS, server_default=_now(), nullable=False),
        sa.Column("updated_at", _TS, server_default=_now(), nullable=False),
    )
    op.create_index("idx_authorizations_account", "data_authorizations", ["account_id"])
    op.create_index("idx_authorizations_status", "data_authorizations", ["status"])

    op.create_table(
        "raw_source_records",
        sa.Column("id", _BIGINT_PK, primary_key=True),
        sa.Column("source_id", sa.BigInteger(), sa.ForeignKey("data_providers.id"), nullable=True),
        sa.Column("request_id", sa.String(length=128), nullable=True),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("fetched_at", _TS, server_default=_now(), nullable=False),
        sa.Column("payload_hash", sa.String(length=64), nullable=True),
        sa.Column("retention_until", _TS, nullable=True),
        sa.Column("created_at", _TS, server_default=_now(), nullable=False),
    )
    op.create_index("idx_raw_records_source", "raw_source_records", ["source_id"])
    op.create_index("idx_raw_records_fetched", "raw_source_records", ["fetched_at"])

    # article_metrics 增量列依赖 data_authorizations / raw_source_records，故在其后添加。
    # SQLite 批处理要求显式命名的约束，因此用 create_foreign_key 而非内联 ForeignKey。
    with op.batch_alter_table("article_metrics") as batch:
        batch.add_column(sa.Column("source_id", sa.BigInteger(), nullable=True))
        batch.add_column(sa.Column("authorization_id", sa.BigInteger(), nullable=True))
        batch.add_column(sa.Column("raw_payload_id", sa.BigInteger(), nullable=True))
        batch.create_foreign_key("fk_article_metrics_source", "data_providers", ["source_id"], ["id"])
        batch.create_foreign_key("fk_article_metrics_auth", "data_authorizations", ["authorization_id"], ["id"])
        batch.create_foreign_key("fk_article_metrics_raw", "raw_source_records", ["raw_payload_id"], ["id"])

    op.create_table(
        "account_source_mappings",
        sa.Column("id", _BIGINT_PK, primary_key=True),
        sa.Column("account_id", sa.BigInteger(), sa.ForeignKey("wechat_accounts.id"), nullable=False),
        sa.Column("source_type", sa.String(length=32), nullable=False),
        sa.Column("source_account_id", sa.String(length=255), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("verified_at", _TS, nullable=True),
        sa.Column("created_at", _TS, server_default=_now(), nullable=False),
        sa.UniqueConstraint("source_type", "source_account_id", name="uq_source_mapping_source_account"),
    )
    op.create_index("idx_source_mappings_account", "account_source_mappings", ["account_id"])

    op.create_table(
        "metric_observations",
        sa.Column("id", _BIGINT_PK, primary_key=True),
        sa.Column("snapshot_id", sa.BigInteger(), sa.ForeignKey("article_metrics.id"), nullable=False),
        sa.Column("metric_name", sa.String(length=32), nullable=False),
        sa.Column("value_numeric", sa.BigInteger(), nullable=True),
        sa.Column("value_status", sa.String(length=16), nullable=False, server_default="missing"),
        sa.Column("lower_bound", sa.BigInteger(), nullable=True),
        sa.Column("upper_bound", sa.BigInteger(), nullable=True),
        sa.Column("source_observed_at", _TS, nullable=True),
        sa.Column("created_at", _TS, server_default=_now(), nullable=False),
    )
    op.create_index("idx_metric_observations_snapshot", "metric_observations", ["snapshot_id"])
    op.create_index("idx_metric_observations_name", "metric_observations", ["metric_name"])

    op.create_table(
        "account_daily_metrics",
        sa.Column("id", _BIGINT_PK, primary_key=True),
        sa.Column("account_id", sa.BigInteger(), sa.ForeignKey("wechat_accounts.id"), nullable=False),
        sa.Column("metric_date", sa.Date(), nullable=False),
        sa.Column("article_count", sa.Integer(), nullable=True),
        sa.Column("total_reads", sa.BigInteger(), nullable=True),
        sa.Column("avg_reads", sa.BigInteger(), nullable=True),
        sa.Column("avg_likes", sa.BigInteger(), nullable=True),
        sa.Column("avg_watching", sa.BigInteger(), nullable=True),
        sa.Column("total_comments", sa.BigInteger(), nullable=True),
        sa.Column("total_shares", sa.BigInteger(), nullable=True),
        sa.Column("data_coverage", sa.Float(), nullable=True),
        sa.Column("created_at", _TS, server_default=_now(), nullable=False),
        sa.UniqueConstraint("account_id", "metric_date", name="uq_daily_metric_account_date"),
    )
    op.create_index("idx_daily_metrics_date", "account_daily_metrics", ["metric_date"])

    op.create_table(
        "categories",
        sa.Column("id", _BIGINT_PK, primary_key=True),
        sa.Column("code", sa.String(length=64), nullable=True, unique=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("parent_id", sa.BigInteger(), sa.ForeignKey("categories.id"), nullable=True),
        sa.Column("created_at", _TS, server_default=_now(), nullable=False),
    )

    op.create_table(
        "account_categories",
        sa.Column("id", _BIGINT_PK, primary_key=True),
        sa.Column("account_id", sa.BigInteger(), sa.ForeignKey("wechat_accounts.id"), nullable=False),
        sa.Column("category_id", sa.BigInteger(), sa.ForeignKey("categories.id"), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("source", sa.String(length=32), nullable=True),
        sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("verified_at", _TS, nullable=True),
        sa.Column("created_at", _TS, server_default=_now(), nullable=False),
        sa.UniqueConstraint("account_id", "category_id", name="uq_account_category"),
    )
    op.create_index("idx_account_categories_category", "account_categories", ["category_id"])

    op.create_table(
        "category_benchmarks",
        sa.Column("id", _BIGINT_PK, primary_key=True),
        sa.Column("category_id", sa.BigInteger(), sa.ForeignKey("categories.id"), nullable=False),
        sa.Column("period_type", sa.String(length=8), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("metric_name", sa.String(length=32), nullable=False),
        sa.Column("sample_size", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("p25", sa.Float(), nullable=True),
        sa.Column("p50", sa.Float(), nullable=True),
        sa.Column("p75", sa.Float(), nullable=True),
        sa.Column("p90", sa.Float(), nullable=True),
        sa.Column("p95", sa.Float(), nullable=True),
        sa.Column("p99", sa.Float(), nullable=True),
        sa.Column("algorithm_version", sa.String(length=32), nullable=False, server_default="v1"),
        sa.Column("calculated_at", _TS, server_default=_now(), nullable=False),
    )
    op.create_index("idx_benchmarks_category_period", "category_benchmarks", ["category_id", "period_start"])

    op.create_table(
        "account_scores",
        sa.Column("id", _BIGINT_PK, primary_key=True),
        sa.Column("account_id", sa.BigInteger(), sa.ForeignKey("wechat_accounts.id"), nullable=False),
        sa.Column("category_id", sa.BigInteger(), sa.ForeignKey("categories.id"), nullable=True),
        sa.Column("period_type", sa.String(length=8), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("overall_percentile", sa.Float(), nullable=True),
        sa.Column("reach_percentile", sa.Float(), nullable=True),
        sa.Column("engagement_percentile", sa.Float(), nullable=True),
        sa.Column("activity_percentile", sa.Float(), nullable=True),
        sa.Column("stability_percentile", sa.Float(), nullable=True),
        sa.Column("trend_percentile", sa.Float(), nullable=True),
        sa.Column("coverage_score", sa.Float(), nullable=True),
        sa.Column("confidence_level", sa.Float(), nullable=True),
        sa.Column("sample_size", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("algorithm_version", sa.String(length=32), nullable=False, server_default="v1"),
        sa.Column("calculated_at", _TS, server_default=_now(), nullable=False),
    )
    op.create_index("idx_scores_category_period", "account_scores", ["category_id", "period_start"])
    op.create_index("idx_scores_overall", "account_scores", ["overall_percentile"])
    op.create_index("idx_scores_account", "account_scores", ["account_id"])


def downgrade() -> None:
    op.drop_table("account_scores")
    op.drop_table("category_benchmarks")
    op.drop_table("account_categories")
    op.drop_table("categories")
    op.drop_table("account_daily_metrics")
    op.drop_table("metric_observations")
    op.drop_table("account_source_mappings")
    with op.batch_alter_table("article_metrics") as batch:
        batch.drop_constraint("fk_article_metrics_raw", type_="foreignkey")
        batch.drop_constraint("fk_article_metrics_auth", type_="foreignkey")
        batch.drop_constraint("fk_article_metrics_source", type_="foreignkey")
        batch.drop_column("raw_payload_id")
        batch.drop_column("authorization_id")
        batch.drop_column("source_id")
    op.drop_table("raw_source_records")
    op.drop_table("data_authorizations")
    with op.batch_alter_table("wechat_articles") as batch:
        batch.drop_column("content_hash")
        batch.drop_column("article_uid")
    with op.batch_alter_table("wechat_accounts") as batch:
        batch.drop_column("last_seen_at")
        batch.drop_column("first_seen_at")
        batch.drop_column("monitoring_tier")
        batch.drop_column("account_uid")
