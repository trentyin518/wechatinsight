"""自建数据基础 V1.1 新增表（增量，不破坏既有表）。

复用既有 ``data_providers``（作为数据来源登记）与 ``sync_jobs``（作为采集任务），
此处仅补充来源映射、授权、原始记录、指标状态、每日聚合、行业分类与评分骨架。
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import bigint_pk, timestamptz


class AccountSourceMapping(Base):
    __tablename__ = "account_source_mappings"

    id: Mapped[int] = mapped_column(bigint_pk(), primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("wechat_accounts.id"), nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    source_account_id: Mapped[str] = mapped_column(String(255), nullable=False)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(timestamptz(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(timestamptz(), server_default=func.now(), nullable=False)

    __table_args__ = (
        UniqueConstraint("source_type", "source_account_id", name="uq_source_mapping_source_account"),
        Index("idx_source_mappings_account", "account_id"),
    )


class DataAuthorization(Base):
    __tablename__ = "data_authorizations"

    id: Mapped[int] = mapped_column(bigint_pk(), primary_key=True)
    account_id: Mapped[int | None] = mapped_column(ForeignKey("wechat_accounts.id"), nullable=True)
    grantor: Mapped[str] = mapped_column(String(255), nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    authorization_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    granted_scopes: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    granted_at: Mapped[datetime | None] = mapped_column(timestamptz(), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(timestamptz(), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(timestamptz(), nullable=True)
    evidence_reference: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")
    created_at: Mapped[datetime] = mapped_column(timestamptz(), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        timestamptz(), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    __table_args__ = (
        Index("idx_authorizations_account", "account_id"),
        Index("idx_authorizations_status", "status"),
    )


class RawSourceRecord(Base):
    """经审核且允许保留的原始记录；不得含凭据/令牌，需设置保留期限。"""

    __tablename__ = "raw_source_records"

    id: Mapped[int] = mapped_column(bigint_pk(), primary_key=True)
    source_id: Mapped[int | None] = mapped_column(ForeignKey("data_providers.id"), nullable=True)
    request_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    fetched_at: Mapped[datetime] = mapped_column(timestamptz(), server_default=func.now(), nullable=False)
    payload_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    retention_until: Mapped[datetime | None] = mapped_column(timestamptz(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(timestamptz(), server_default=func.now(), nullable=False)

    __table_args__ = (
        Index("idx_raw_records_source", "source_id"),
        Index("idx_raw_records_fetched", "fetched_at"),
    )


class MetricObservation(Base):
    """单指标的精度/状态明细（exact/censored/...），与快照分离保存。"""

    __tablename__ = "metric_observations"

    id: Mapped[int] = mapped_column(bigint_pk(), primary_key=True)
    snapshot_id: Mapped[int] = mapped_column(ForeignKey("article_metrics.id"), nullable=False)
    metric_name: Mapped[str] = mapped_column(String(32), nullable=False)
    value_numeric: Mapped[int | None] = mapped_column(nullable=True)
    value_status: Mapped[str] = mapped_column(String(16), nullable=False, default="missing")
    lower_bound: Mapped[int | None] = mapped_column(nullable=True)
    upper_bound: Mapped[int | None] = mapped_column(nullable=True)
    source_observed_at: Mapped[datetime | None] = mapped_column(timestamptz(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(timestamptz(), server_default=func.now(), nullable=False)

    __table_args__ = (
        Index("idx_metric_observations_snapshot", "snapshot_id"),
        Index("idx_metric_observations_name", "metric_name"),
    )


class AccountDailyMetric(Base):
    __tablename__ = "account_daily_metrics"

    id: Mapped[int] = mapped_column(bigint_pk(), primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("wechat_accounts.id"), nullable=False)
    metric_date: Mapped[date] = mapped_column(Date, nullable=False)
    article_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_reads: Mapped[int | None] = mapped_column(nullable=True)
    avg_reads: Mapped[int | None] = mapped_column(nullable=True)
    avg_likes: Mapped[int | None] = mapped_column(nullable=True)
    avg_watching: Mapped[int | None] = mapped_column(nullable=True)
    total_comments: Mapped[int | None] = mapped_column(nullable=True)
    total_shares: Mapped[int | None] = mapped_column(nullable=True)
    data_coverage: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(timestamptz(), server_default=func.now(), nullable=False)

    __table_args__ = (
        UniqueConstraint("account_id", "metric_date", name="uq_daily_metric_account_date"),
        Index("idx_daily_metrics_date", "metric_date"),
    )


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(bigint_pk(), primary_key=True)
    code: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(timestamptz(), server_default=func.now(), nullable=False)


class AccountCategory(Base):
    __tablename__ = "account_categories"

    id: Mapped[int] = mapped_column(bigint_pk(), primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("wechat_accounts.id"), nullable=False)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"), nullable=False)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    source: Mapped[str | None] = mapped_column(String(32), nullable=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    verified_at: Mapped[datetime | None] = mapped_column(timestamptz(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(timestamptz(), server_default=func.now(), nullable=False)

    __table_args__ = (
        UniqueConstraint("account_id", "category_id", name="uq_account_category"),
        Index("idx_account_categories_category", "category_id"),
    )


class CategoryBenchmark(Base):
    __tablename__ = "category_benchmarks"

    id: Mapped[int] = mapped_column(bigint_pk(), primary_key=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"), nullable=False)
    period_type: Mapped[str] = mapped_column(String(8), nullable=False)
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    metric_name: Mapped[str] = mapped_column(String(32), nullable=False)
    sample_size: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    p25: Mapped[float | None] = mapped_column(Float, nullable=True)
    p50: Mapped[float | None] = mapped_column(Float, nullable=True)
    p75: Mapped[float | None] = mapped_column(Float, nullable=True)
    p90: Mapped[float | None] = mapped_column(Float, nullable=True)
    p95: Mapped[float | None] = mapped_column(Float, nullable=True)
    p99: Mapped[float | None] = mapped_column(Float, nullable=True)
    algorithm_version: Mapped[str] = mapped_column(String(32), nullable=False, default="v1")
    calculated_at: Mapped[datetime] = mapped_column(timestamptz(), server_default=func.now(), nullable=False)

    __table_args__ = (Index("idx_benchmarks_category_period", "category_id", "period_start"),)


class AccountScore(Base):
    __tablename__ = "account_scores"

    id: Mapped[int] = mapped_column(bigint_pk(), primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("wechat_accounts.id"), nullable=False)
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"), nullable=True)
    period_type: Mapped[str] = mapped_column(String(8), nullable=False)
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    overall_percentile: Mapped[float | None] = mapped_column(Float, nullable=True)
    reach_percentile: Mapped[float | None] = mapped_column(Float, nullable=True)
    engagement_percentile: Mapped[float | None] = mapped_column(Float, nullable=True)
    activity_percentile: Mapped[float | None] = mapped_column(Float, nullable=True)
    stability_percentile: Mapped[float | None] = mapped_column(Float, nullable=True)
    trend_percentile: Mapped[float | None] = mapped_column(Float, nullable=True)
    coverage_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    confidence_level: Mapped[float | None] = mapped_column(Float, nullable=True)
    sample_size: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    algorithm_version: Mapped[str] = mapped_column(String(32), nullable=False, default="v1")
    calculated_at: Mapped[datetime] = mapped_column(timestamptz(), server_default=func.now(), nullable=False)

    __table_args__ = (
        Index("idx_scores_category_period", "category_id", "period_start"),
        Index("idx_scores_overall", "overall_percentile"),
        Index("idx_scores_account", "account_id"),
    )
