"""数据来源登记与许可审核（V1.1 §3.1 / §9）。

复用既有 ``data_providers`` 表，把许可依据、可用字段、使用限制、保留期限、状态
存进其 ``config``。未提供可核验依据时不得标记「已授权」。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.repositories.selfhosted import get_or_create_source, get_source_id


class LicenseError(ValueError):
    pass


def register_source(
    session: Session,
    name: str,
    *,
    license_basis: str = "",
    allowed_fields: list[str] | None = None,
    usage_limits: str = "",
    retention_days: int | None = None,
    is_authorized: bool = False,
    evidence_reference: str = "",
    is_enabled: bool = True,
) -> Any:
    if is_authorized and not evidence_reference.strip():
        raise LicenseError("标记为「已授权」必须提供可核验依据（evidence_reference）")

    source = get_or_create_source(session, name, is_enabled=is_enabled)
    config = dict(source.config or {})
    config.update(
        {
            "license_basis": license_basis,
            "allowed_fields": allowed_fields or [],
            "usage_limits": usage_limits,
            "retention_days": retention_days,
            "is_authorized": bool(is_authorized),
            "evidence_reference": evidence_reference,
        }
    )
    source.config = config
    session.flush()
    return source


def source_license_summary(session: Session, name: str) -> dict[str, Any]:
    from app.db.models import DataProvider
    from sqlalchemy import select

    source = session.scalar(select(DataProvider).where(DataProvider.name == name))
    if source is None:
        return {}
    config = source.config or {}
    return {
        "name": source.name,
        "is_enabled": source.is_enabled,
        "license_basis": config.get("license_basis", ""),
        "allowed_fields": config.get("allowed_fields", []),
        "usage_limits": config.get("usage_limits", ""),
        "retention_days": config.get("retention_days"),
        "is_authorized": config.get("is_authorized", False),
        "evidence_reference": config.get("evidence_reference", ""),
    }


__all__ = ["LicenseError", "register_source", "source_license_summary", "get_source_id"]
