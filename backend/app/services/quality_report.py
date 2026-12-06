"""数据质量报告（V1.1 §10）：来源、映射、快照、覆盖度、授权与任务状态。"""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import ArticleMetric, DataProvider, JobStatus, SyncJob, WechatAccount
from app.db.models_selfhosted import (
    AccountDailyMetric,
    AccountSourceMapping,
    DataAuthorization,
)

__all__ = ["build_quality_report"]


def build_quality_report(session: Session) -> dict[str, Any]:
    def count(model) -> int:
        return int(session.scalar(select(func.count()).select_from(model)) or 0)

    avg_cov = session.scalar(select(func.avg(AccountDailyMetric.data_coverage)))

    auth_rows = session.execute(
        select(DataAuthorization.status, func.count()).group_by(DataAuthorization.status)
    ).all()
    auth_by_status = {status: int(n) for status, n in auth_rows}

    job_rows = session.execute(
        select(SyncJob.status, func.count()).group_by(SyncJob.status)
    ).all()
    jobs_by_status = {status: int(n) for status, n in job_rows}
    job_total = sum(jobs_by_status.values())
    success = jobs_by_status.get(JobStatus.SUCCESS, 0)
    failed = jobs_by_status.get(JobStatus.FAILED, 0)

    source_rows = session.scalars(select(DataProvider)).all()
    sources_license = {
        s.name: {
            "is_enabled": bool(s.is_enabled),
            "is_authorized": bool((s.config or {}).get("is_authorized", False)),
            "license_basis": (s.config or {}).get("license_basis", ""),
        }
        for s in source_rows
    }

    return {
        "sources": len(source_rows),
        "sources_license": sources_license,
        "accounts": count(WechatAccount),
        "source_mappings": count(AccountSourceMapping),
        "metric_snapshots": count(ArticleMetric),
        "daily_metric_rows": count(AccountDailyMetric),
        "avg_data_coverage": round(float(avg_cov), 4) if avg_cov is not None else None,
        "authorizations_by_status": auth_by_status,
        "jobs_by_status": jobs_by_status,
        "job_success_rate": round(success / job_total, 4) if job_total else None,
        "job_failed": failed,
    }
