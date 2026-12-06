"""自建数据基础验收脚本（V1.1 Sprint 1 / tasks 7.3 + 7.4）。

演示：100 个运营者授权账号的 CSV 导入落库 -> 重复导入验证幂等 -> 生成数据质量报告文件。
全程仅本地 SQLite，不调用任何第三方数据 API。

用法：
    cd backend && .venv/bin/python -m scripts.selfhosted_acceptance
或：
    cd backend && .venv/bin/python scripts/selfhosted_acceptance.py
"""
from __future__ import annotations

import io
import json
import os
import sys
import tempfile
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
for _p in (str(BACKEND_DIR), str(REPO_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# 必须在导入 app 模块前指定独立数据库，避免污染开发库。
_DB_FILE = Path(tempfile.gettempdir()) / "wechat_insight_acceptance.db"
if _DB_FILE.exists():
    _DB_FILE.unlink()
os.environ["DATABASE_URL"] = f"sqlite+pysqlite:///{_DB_FILE}"
os.environ.setdefault("DEFAULT_PROVIDER", "mock")

from datetime import datetime, timezone  # noqa: E402

from sqlalchemy import select  # noqa: E402

from app.db import models  # noqa: E402,F401  (register core models)
from app.db import models_selfhosted  # noqa: E402,F401  (register self-hosted models)
from app.db.base import Base  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.collectors.operator_import.csv_importer import import_csv  # noqa: E402
from app.services.import_pipeline import persist_operator_import  # noqa: E402
from app.services.quality_report import build_quality_report  # noqa: E402

N_ACCOUNTS = 100
REPORT_PATH = BACKEND_DIR / "scripts" / "selfhosted_quality_report.json"

HEADER = (
    "account_source_id,article_id,observed_at,authorization_id,account_name,title,"
    "article_url,reads,likes,watching,comments,shares\n"
)


def build_csv() -> str:
    lines = [HEADER]
    for i in range(N_ACCOUNTS):
        lines.append(
            f"acc_{i:03d},art_{i:03d},2026-01-01T00:00:00Z,auth_{i:03d},测试账号{i},"
            f"文章标题{i},https://mp.weixin.qq.com/s/art{i},{1000 + i},{10 + i},{5 + i},{1 + i},{2 + i}\n"
        )
    # 故意混入一条非法行（缺 authorization_id），验证“非法行跳过、不整批失败”。
    lines.append("acc_bad,art_bad,2026-01-01T00:00:00Z,,坏行,坏标题,https://x/y,,,,\n")
    return "".join(lines)


def run() -> dict:
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)

    csv_text = build_csv()

    session = SessionLocal()
    try:
        # 第一次导入
        report1 = import_csv(io.StringIO(csv_text))
        created1 = persist_operator_import(session, report1)
        session.commit()

        # 登记来源许可与一条运营者授权，使质量报告能体现“来源许可/授权状态”。
        acc0 = session.scalar(
            select(models.WechatAccount).where(models.WechatAccount.name == "测试账号0")
        )
        session.add(
            models.DataProvider(
                name="operator_import",
                is_enabled=True,
                config={"is_authorized": True, "license_basis": "运营者授权协议 v1"},
            )
        )
        session.add(
            models_selfhosted.DataAuthorization(
                account_id=acc0.id if acc0 else None,
                grantor="运营者A",
                source_type="operator_import",
                authorization_type="operator",
                granted_scopes=["reads", "likes", "watching", "comments", "shares"],
                status="active",
                granted_at=datetime.now(timezone.utc),
                evidence_reference="contract-001",
            )
        )
        session.commit()

        # 第二次导入同一文件（验证幂等：不产生重复账号/文章/快照）
        report2 = import_csv(io.StringIO(csv_text))
        created2 = persist_operator_import(session, report2)
        session.commit()

        # 每日聚合（Task 4.4）：按观察日计算账号日级指标与覆盖度。
        from datetime import date as _date

        from app.repositories import selfhosted as _repo
        for acc in session.scalars(select(models.WechatAccount)):
            _repo.compute_daily_metrics(session, acc.id, _date(2026, 1, 1))
        session.commit()

        quality = build_quality_report(session)
    finally:
        session.close()

    result = {
        "first_import": created1,
        "second_import": created2,
        "parsed_errors_first": len(report1.errors),
        "idempotent": (
            created2["created_accounts"] == 0
            and created2["created_articles"] == 0
            and created2["snapshots"] == 0
        ),
        "quality_report": quality,
    }
    return result


def main() -> int:
    result = run()
    REPORT_PATH.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    print("=== 首次导入 ===")
    print(json.dumps(result["first_import"], ensure_ascii=False))
    print(f"非法行跳过: {result['parsed_errors_first']} 行")
    print("=== 重复导入（应全部为 0，幂等）===")
    print(json.dumps(result["second_import"], ensure_ascii=False))
    print("幂等:", result["idempotent"])
    print("=== 数据质量报告 ===")
    print(json.dumps(result["quality_report"], ensure_ascii=False, indent=2))
    print(f"\n报告已写入: {REPORT_PATH}")

    ok = (
        result["idempotent"]
        and result["first_import"]["created_accounts"] == N_ACCOUNTS
        and result["first_import"]["snapshots"] == N_ACCOUNTS
        and result["parsed_errors_first"] == 1
        and result["quality_report"]["daily_metric_rows"] == N_ACCOUNTS
        and result["quality_report"]["avg_data_coverage"] is not None
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
