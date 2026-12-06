"""ORM models for the MVP data loop.

Design invariants (see design.md / specs):
- Internal primary keys; provider ids live in a mapping table.
- Metrics are append-only snapshots (never overwritten); ``null`` means unknown.
- Every row that comes from a third party keeps its ``provider`` for provenance.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Float,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.types import bigint_pk, timestamptz


class JobStatus:
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    SUCCESS = "SUCCESS"
    RETRY = "RETRY"
    FAILED = "FAILED"

    ALL = {PENDING, RUNNING, SUCCESS, RETRY, FAILED}


class JobType:
    SYNC_ACCOUNT = "SYNC_ACCOUNT"
    SYNC_ARTICLES = "SYNC_ARTICLES"
    SYNC_METRICS = "SYNC_METRICS"


class Priority:
    A = "A"
    B = "B"
    C = "C"


class OnboardingStatus:
    NONE = "none"
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"

    ALL = {NONE, PENDING, APPROVED, REJECTED}


class User(Base):
    """A platform user. May authenticate by phone/password and/or WeChat."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(bigint_pk(), primary_key=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True, unique=True)
    password_hash: Mapped[str | None] = mapped_column(Text, nullable=True)

    wechat_unionid: Mapped[str | None] = mapped_column(String(128), nullable=True, unique=True)
    wechat_openid: Mapped[str | None] = mapped_column(String(128), nullable=True)

    display_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_admin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    onboarding_status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=OnboardingStatus.NONE
    )

    created_at: Mapped[datetime] = mapped_column(timestamptz(), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        timestamptz(), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    sessions: Mapped[list["UserSession"]] = relationship(back_populates="user")
    submissions: Mapped[list["OnboardingSubmission"]] = relationship(
        back_populates="user", foreign_keys="OnboardingSubmission.user_id"
    )

    __table_args__ = (
        Index("idx_users_phone", "phone"),
        Index("idx_users_wechat_openid", "wechat_openid"),
    )


class UserSession(Base):
    """A revocable server-side session. Only the token *hash* is stored."""

    __tablename__ = "user_sessions"

    id: Mapped[int] = mapped_column(bigint_pk(), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)

    expires_at: Mapped[datetime] = mapped_column(timestamptz(), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(timestamptz(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(timestamptz(), server_default=func.now(), nullable=False)

    user_agent: Mapped[str | None] = mapped_column(Text, nullable=True)
    ip: Mapped[str | None] = mapped_column(String(64), nullable=True)

    user: Mapped["User"] = relationship(back_populates="sessions")

    __table_args__ = (Index("idx_user_sessions_user", "user_id"),)


class OnboardingProof(Base):
    """A proof file uploaded by a user, linked to a submission on submit."""

    __tablename__ = "onboarding_proofs"

    id: Mapped[int] = mapped_column(bigint_pk(), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    stored_name: Mapped[str] = mapped_column(String(255), nullable=False)
    original_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    mime_type: Mapped[str] = mapped_column(String(128), nullable=False)
    size_bytes: Mapped[int] = mapped_column(nullable=False)
    created_at: Mapped[datetime] = mapped_column(timestamptz(), server_default=func.now(), nullable=False)

    __table_args__ = (Index("idx_onboarding_proofs_user", "user_id"),)


class OnboardingSubmission(Base):
    """A request for access with the review lifecycle. History is preserved."""

    __tablename__ = "onboarding_submissions"

    id: Mapped[int] = mapped_column(bigint_pk(), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default=OnboardingStatus.PENDING)

    source_channel: Mapped[str | None] = mapped_column(String(32), nullable=True)
    source_other: Mapped[str | None] = mapped_column(Text, nullable=True)
    user_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    user_type_other: Mapped[str | None] = mapped_column(Text, nullable=True)

    company_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    contact_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    contact_phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    needs: Mapped[str | None] = mapped_column(Text, nullable=True)

    proof_id: Mapped[int | None] = mapped_column(ForeignKey("onboarding_proofs.id"), nullable=True)

    reject_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    submitted_at: Mapped[datetime] = mapped_column(timestamptz(), server_default=func.now(), nullable=False)
    reviewed_at: Mapped[datetime | None] = mapped_column(timestamptz(), nullable=True)

    user: Mapped["User"] = relationship(back_populates="submissions", foreign_keys=[user_id])

    __table_args__ = (
        Index("idx_onboarding_submissions_user", "user_id"),
        Index("idx_onboarding_submissions_status", "status"),
    )


class WechatAccount(Base):
    __tablename__ = "wechat_accounts"

    id: Mapped[int] = mapped_column(bigint_pk(), primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    wechat_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    avatar_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    verification_subject: Mapped[str | None] = mapped_column(Text, nullable=True)
    account_type: Mapped[str | None] = mapped_column(Text, nullable=True)
    primary_provider: Mapped[str] = mapped_column(String(64), nullable=False)
    priority: Mapped[str] = mapped_column(String(1), nullable=False, default=Priority.B)

    # Optional account-level attributes / estimates supplied by a data source.
    # All nullable: unknown values stay NULL (never coerced to 0) so filtering
    # and display remain honest. Populated from the provider when available.
    category: Mapped[str | None] = mapped_column(Text, nullable=True)
    region: Mapped[str | None] = mapped_column(Text, nullable=True)
    # True when category/region were inferred from the search keyword (neither
    # xmedi nor qovia supply these fields), so the UI can label them as inferred.
    category_inferred: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    region_inferred: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    estimated_fans: Mapped[int | None] = mapped_column(nullable=True)
    avg_read: Mapped[int | None] = mapped_column(nullable=True)
    avg_like: Mapped[int | None] = mapped_column(nullable=True)
    avg_wow: Mapped[int | None] = mapped_column(nullable=True)
    avg_share: Mapped[int | None] = mapped_column(nullable=True)
    avg_comment: Mapped[int | None] = mapped_column(nullable=True)
    article_count: Mapped[int | None] = mapped_column(nullable=True)
    estimated_price: Mapped[int | None] = mapped_column(nullable=True)
    ad_count_30d: Mapped[int | None] = mapped_column(nullable=True)
    xigua_index: Mapped[float | None] = mapped_column(nullable=True)
    is_original: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    has_video: Mapped[bool | None] = mapped_column(Boolean, nullable=True)

    created_at: Mapped[datetime] = mapped_column(timestamptz(), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        timestamptz(), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    last_synced_at: Mapped[datetime | None] = mapped_column(timestamptz(), nullable=True)

    # V1.1 自建数据基础：内部稳定 UID、监测分层、首次/最近出现时间。
    account_uid: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True, default=uuid.uuid4)
    monitoring_tier: Mapped[str] = mapped_column(
        String(10), nullable=False, default="L1", server_default="L1"
    )
    first_seen_at: Mapped[datetime | None] = mapped_column(timestamptz(), nullable=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(timestamptz(), nullable=True)

    articles: Mapped[list["WechatArticle"]] = relationship(back_populates="account")
    mappings: Mapped[list["ProviderAccountMapping"]] = relationship(back_populates="account")

    __table_args__ = (
        Index("idx_wechat_accounts_name", "name"),
        Index("idx_wechat_accounts_wechat_id", "wechat_id"),
    )


class ProviderAccountMapping(Base):
    __tablename__ = "provider_account_mappings"

    id: Mapped[int] = mapped_column(bigint_pk(), primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("wechat_accounts.id"), nullable=False, index=True)
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    provider_account_id: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(timestamptz(), server_default=func.now(), nullable=False)

    account: Mapped[WechatAccount] = relationship(back_populates="mappings")

    __table_args__ = (UniqueConstraint("provider", "provider_account_id", name="uq_provider_account"),)


class WechatArticle(Base):
    __tablename__ = "wechat_articles"

    id: Mapped[int] = mapped_column(bigint_pk(), primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("wechat_accounts.id"), nullable=False)
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    provider_article_id: Mapped[str | None] = mapped_column(String(255), nullable=True)

    title: Mapped[str] = mapped_column(Text, nullable=False)
    article_url: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_url: Mapped[str] = mapped_column(Text, nullable=False)

    # V1.1：内部稳定 UID 与内容指纹，去重优先稳定 ID / 规范化 URL。
    article_uid: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True, default=uuid.uuid4)
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)

    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    author: Mapped[str | None] = mapped_column(Text, nullable=True)
    ip_region: Mapped[str | None] = mapped_column(Text, nullable=True)
    cover_url: Mapped[str | None] = mapped_column(Text, nullable=True)

    published_at: Mapped[datetime | None] = mapped_column(timestamptz(), nullable=True)
    is_original: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    is_paid: Mapped[bool | None] = mapped_column(Boolean, nullable=True)

    created_at: Mapped[datetime] = mapped_column(timestamptz(), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        timestamptz(), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    account: Mapped[WechatAccount] = relationship(back_populates="articles")
    metrics: Mapped[list["ArticleMetric"]] = relationship(
        back_populates="article", order_by="ArticleMetric.observed_at"
    )

    __table_args__ = (
        UniqueConstraint("provider", "normalized_url", name="uq_article_provider_url"),
        Index("idx_articles_account_published", "account_id", "published_at"),
    )


class ArticleMetric(Base):
    __tablename__ = "article_metrics"

    id: Mapped[int] = mapped_column(bigint_pk(), primary_key=True)
    article_id: Mapped[int] = mapped_column(ForeignKey("wechat_articles.id"), nullable=False)

    provider: Mapped[str] = mapped_column(String(64), nullable=False)

    # V1.1：来源追溯、授权引用与原始记录引用（授权指标）。
    source_id: Mapped[int | None] = mapped_column(ForeignKey("data_providers.id"), nullable=True)
    authorization_id: Mapped[int | None] = mapped_column(ForeignKey("data_authorizations.id"), nullable=True)
    raw_payload_id: Mapped[int | None] = mapped_column(ForeignKey("raw_source_records.id"), nullable=True)

    read_count: Mapped[int | None] = mapped_column(nullable=True)
    like_count: Mapped[int | None] = mapped_column(nullable=True)
    wow_count: Mapped[int | None] = mapped_column(nullable=True)
    comment_count: Mapped[int | None] = mapped_column(nullable=True)
    share_count: Mapped[int | None] = mapped_column(nullable=True)

    observed_at: Mapped[datetime] = mapped_column(timestamptz(), server_default=func.now(), nullable=False)
    raw_updated_at: Mapped[datetime | None] = mapped_column(timestamptz(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(timestamptz(), server_default=func.now(), nullable=False)

    article: Mapped[WechatArticle] = relationship(back_populates="metrics")

    __table_args__ = (Index("idx_article_metrics_article_time", "article_id", "observed_at"),)


class DataProvider(Base):
    __tablename__ = "data_providers"

    id: Mapped[int] = mapped_column(bigint_pk(), primary_key=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    config: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(timestamptz(), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        timestamptz(), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class SyncJob(Base):
    __tablename__ = "sync_jobs"

    id: Mapped[int] = mapped_column(bigint_pk(), primary_key=True)
    job_type: Mapped[str] = mapped_column(String(32), nullable=False)
    target_type: Mapped[str] = mapped_column(String(32), nullable=False)
    target_id: Mapped[int | None] = mapped_column(nullable=True)
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    priority: Mapped[str] = mapped_column(String(1), nullable=False, default=Priority.B)

    status: Mapped[str] = mapped_column(String(16), nullable=False, default=JobStatus.PENDING)
    retry_count: Mapped[int] = mapped_column(nullable=False, default=0)
    max_retries: Mapped[int] = mapped_column(nullable=False, default=3)

    cursor: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    api_calls: Mapped[int] = mapped_column(nullable=False, default=0)
    estimated_cost: Mapped[float] = mapped_column(nullable=False, default=0.0)

    created_at: Mapped[datetime] = mapped_column(timestamptz(), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        timestamptz(), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    started_at: Mapped[datetime | None] = mapped_column(timestamptz(), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(timestamptz(), nullable=True)

    __table_args__ = (
        Index("idx_sync_jobs_status_priority", "status", "priority"),
        Index("idx_sync_jobs_type_target", "job_type", "target_id"),
    )


class ApiUsageLog(Base):
    __tablename__ = "api_usage_logs"

    id: Mapped[int] = mapped_column(bigint_pk(), primary_key=True)
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    endpoint: Mapped[str] = mapped_column(String(128), nullable=False)
    request_time: Mapped[datetime] = mapped_column(timestamptz(), server_default=func.now(), nullable=False)
    success: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    returned_items: Mapped[int] = mapped_column(nullable=False, default=0)
    request_units: Mapped[int] = mapped_column(nullable=False, default=1)
    estimated_cost: Mapped[float] = mapped_column(nullable=False, default=0.0)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="USD")
    job_id: Mapped[int | None] = mapped_column(ForeignKey("sync_jobs.id"), nullable=True)

    __table_args__ = (
        Index("idx_api_usage_provider_time", "provider", "request_time"),
    )


class SearchCache(Base):
    """Keyword-level cache of provider search results (including empty ones).

    Cold-start searches are billed per call, so remembering "this keyword was
    already looked up" — even when it returned nothing — is what stops the same
    query from costing money twice.
    """

    __tablename__ = "search_cache"

    id: Mapped[int] = mapped_column(bigint_pk(), primary_key=True)
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    keyword: Mapped[str] = mapped_column(String(200), nullable=False)
    account_ids: Mapped[list[int]] = mapped_column(JSON, nullable=False, default=list)
    total: Mapped[int] = mapped_column(nullable=False, default=0)
    fetched_at: Mapped[datetime] = mapped_column(
        timestamptz(), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("provider", "keyword", name="uq_search_cache_provider_keyword"),
        Index("idx_search_cache_fetched_at", "fetched_at"),
    )


class SearchRetryStatus:
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    EXHAUSTED = "exhausted"

    ALL = {PENDING, RUNNING, SUCCEEDED, EXHAUSTED}


class SearchRetryQueue(Base):
    """Durable queue for retrying cold-start searches that hit an upstream busy.

    When a live search fails because the provider is busy, the keyword is queued
    here so a background worker keeps retrying with backoff. On success the
    results are ingested and cached, so the user's next search is answered from
    the local store instead of a live (and possibly still busy) call.
    """

    __tablename__ = "search_retry_queue"

    id: Mapped[int] = mapped_column(bigint_pk(), primary_key=True)
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    keyword: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=SearchRetryStatus.PENDING
    )
    attempts: Mapped[int] = mapped_column(nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(nullable=False, default=8)
    next_retry_at: Mapped[datetime] = mapped_column(
        timestamptz(), server_default=func.now(), nullable=False
    )
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        timestamptz(), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        timestamptz(), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("provider", "keyword", name="uq_search_retry_provider_keyword"),
        Index("idx_search_retry_status_next", "status", "next_retry_at"),
    )


class SelectionItem(Base):
    """A公众号 a user has added to their selection list (选号清单)."""

    __tablename__ = "selection_items"

    id: Mapped[int] = mapped_column(bigint_pk(), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    account_id: Mapped[int] = mapped_column(ForeignKey("wechat_accounts.id"), nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        timestamptz(), server_default=func.now(), nullable=False
    )

    account: Mapped[WechatAccount] = relationship()

    __table_args__ = (
        UniqueConstraint("user_id", "account_id", name="uq_selection_user_account"),
        Index("idx_selection_user", "user_id"),
    )


# 注册 V1.1 自建数据基础新增表（AccountSourceMapping / 授权 / 原始记录 / 指标状态 /
# 每日聚合 / 行业分类 / 基准 / 评分）。导入即向 Base.metadata 注册，供迁移与 create_all 使用。
from app.db import models_selfhosted  # noqa: E402,F401
