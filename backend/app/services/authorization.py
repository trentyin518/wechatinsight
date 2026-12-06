"""授权边界（V1.1 §3 / §9）：撤销或过期后暂停该授权的数据采集。"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models_selfhosted import DataAuthorization
from app.repositories.selfhosted import authorization_active

__all__ = ["can_collect", "revoke_authorization", "should_skip_authorized"]


def can_collect(auth: DataAuthorization | None) -> bool:
    """该授权当前是否允许采集。"""
    return authorization_active(auth)


def revoke_authorization(session: Session, auth: DataAuthorization) -> DataAuthorization:
    auth.revoked_at = datetime.now(timezone.utc)
    auth.status = "revoked"
    session.flush()
    return auth


def should_skip_authorized(session: Session, authorization_id: int | None) -> bool:
    """没有授权、已撤销或已过期 => 跳过授权数据采集（暂停）。"""
    if authorization_id is None:
        return True
    auth = session.scalar(select(DataAuthorization).where(DataAuthorization.id == authorization_id))
    return not authorization_active(auth)
