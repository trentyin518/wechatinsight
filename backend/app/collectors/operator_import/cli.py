"""命令行：把运营者/机构授权 CSV 导入本地库（自建数据源，无第三方 API，不调用任何 provider）。

导入后数据落入本地 ``wechat_accounts/wechat_articles/article_metrics``，搜索与详情页可直接看到。

用法（在服务器上运行）：
    python -m app.collectors.operator_import.cli \
        --csv samples/operator_import/demo.csv
"""
from __future__ import annotations

import argparse
import sys

from app.collectors.operator_import.csv_importer import import_csv
from app.db.session import SessionLocal
from app.services.import_pipeline import persist_operator_import


def run(csv_path: str) -> int:
    report = import_csv(csv_path)
    session = SessionLocal()
    try:
        result = persist_operator_import(session, report)
        session.commit()
    except Exception as exc:  # noqa: BLE001
        session.rollback()
        print(f"导入失败: {exc}", file=sys.stderr)
        return 1
    finally:
        session.close()

    print(
        f"导入完成：处理行 {len(report.rows)}，账号 {report.accounts}，"
        f"文章 {report.articles}，指标快照 {report.snapshots}，导入错误 {len(report.errors)}"
    )
    print(
        f"落库结果：新账号 {result['created_accounts']}，复用账号 {result['reused_accounts']}，"
        f"新文章 {result['created_articles']}，复用文章 {result['reused_articles']}，"
        f"快照 {result['snapshots']}，跳过快照 {result['skipped_snapshots']}"
    )
    for err in report.errors[:50]:
        print("  错误:", err)
    return 0 if not report.errors else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="导入运营者/机构授权 CSV 到本地库（自建数据源，无第三方 API）"
    )
    parser.add_argument("--csv", required=True, help="CSV 文件路径")
    args = parser.parse_args(argv)
    return run(args.csv)


if __name__ == "__main__":
    raise SystemExit(main())
