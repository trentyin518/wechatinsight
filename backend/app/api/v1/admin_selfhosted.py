"""自建数据接入的管理端接口（不依赖任何第三方数据 API）。

- ``POST /admin/import/operator``：导入运营者/机构授权 CSV，落库为账号/文章/指标快照。
- ``GET  /admin/quality-report``：返回数据来源许可/授权/采集质量汇总。
"""
from __future__ import annotations

import io

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_admin
from app.collectors.base import DataProviderError
from app.collectors.operator_import.csv_importer import CsvImportError, import_csv
from app.collectors.vendor_sources.adapter import build_vendor_adapter
from app.db.models import User
from app.services.import_pipeline import persist_operator_import
from app.services.quality_report import build_quality_report
from app.services.vendor_bridge import collect_vendor_account

router = APIRouter(prefix="/admin", tags=["admin"])


class OperatorImportRequest(BaseModel):
    csv: str
    source_type: str = "operator_import"


@router.post("/import/operator")
def import_operator_csv(
    payload: OperatorImportRequest,
    _admin: User = Depends(require_admin),
    session: Session = Depends(get_db),
) -> dict:
    """导入运营者/机构授权 CSV（列见 ``REQUIRED_HEADER``）。非法行被跳过并记录，不使整批失败。"""
    try:
        report = import_csv(io.StringIO(payload.csv))
    except CsvImportError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    persisted = persist_operator_import(session, report, source_type=payload.source_type)
    session.commit()
    return {
        "rows": len(report.rows),
        "accounts": report.accounts,
        "articles": report.articles,
        "snapshots": report.snapshots,
        "errors": report.errors,
        "persisted": persisted,
    }


@router.get("/quality-report")
def quality_report(
    _admin: User = Depends(require_admin),
    session: Session = Depends(get_db),
) -> dict:
    """数据来源许可/授权/采集质量汇总（只读本地库）。"""
    return build_quality_report(session)


class VendorCollectRequest(BaseModel):
    vendor: str
    account_key: str
    page_size: int = 20
    fetch_metrics: bool = True


@router.post("/collect/vendor")
async def collect_vendor(
    payload: VendorCollectRequest,
    _admin: User = Depends(require_admin),
    session: Session = Depends(get_db),
) -> dict:
    """通过第三方采集通道采集一个账号（资料+文章+指标）并写入自建模型。

    vendor 仅作 acquisition channel：结果落到自建来源映射 / 原始记录 / 指标快照+状态。
    """
    adapter = build_vendor_adapter(payload.vendor)
    try:
        result = await collect_vendor_account(
            session,
            adapter,
            payload.account_key,
            page_size=payload.page_size,
            fetch_metrics=payload.fetch_metrics,
        )
    except DataProviderError as exc:
        session.rollback()
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    session.commit()
    return {"vendor": payload.vendor, "account_key": payload.account_key, **result}
